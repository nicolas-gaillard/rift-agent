"""Ingest the official Core Rules PDFs and the latest card snapshot."""

import json
import re
import urllib.request

import pymupdf

from .config import CARDS_DIR, rules_pdf
from .db import set_meta

_RULE_LINE = re.compile(r"^(\d{3}(?:\.(?:\d+|[a-z]))*)\.(?:\s+(.*))?$")

RELEASES_URL = "https://api.github.com/repos/LouisCourrian/riftbound-cards/releases/latest"


def parse_rules(pdf_path) -> list[tuple[str, int, str]]:
    """Split a rules PDF on numbered rules. Rule text spans lines and pages."""
    rules: dict[str, tuple[int, list[str]]] = {}
    current = None
    with pymupdf.open(pdf_path) as doc:
        for page_no, page in enumerate(doc, start=1):
            for raw in page.get_text().splitlines():
                line = raw.strip()
                if not line:
                    continue
                if match := _RULE_LINE.match(line):
                    rule_id = match.group(1)
                    if rule_id in rules:
                        raise ValueError(f"Duplicate rule {rule_id} in {pdf_path} p.{page_no}")
                    rules[rule_id] = (page_no, [match.group(2) or ""])
                    current = rule_id
                elif current:
                    rules[current][1].append(line)
    return [(rid, page, " ".join(filter(None, lines))) for rid, (page, lines) in rules.items()]


def ingest_rules(con) -> dict:
    en_pdf, fr_pdf = rules_pdf("en"), rules_pdf("fr")
    en, fr = parse_rules(en_pdf), parse_rules(fr_pdf)
    if {r[0] for r in en} != {r[0] for r in fr}:
        raise ValueError("EN/FR rule ids differ")

    con.execute(
        "CREATE TABLE IF NOT EXISTS rules ("
        "doc_id VARCHAR PRIMARY KEY, rule_id VARCHAR, lang VARCHAR, page INTEGER, text VARCHAR)"
    )
    con.execute("DELETE FROM rules")
    rows = [
        (f"{lang}:{rid}", rid, lang, page, text)
        for lang, rules in (("en", en), ("fr", fr))
        for rid, page, text in rules
    ]
    con.executemany("INSERT INTO rules VALUES (?, ?, ?, ?, ?)", rows)
    con.execute("PRAGMA create_fts_index('rules', 'doc_id', 'text', overwrite=1)")
    set_meta(con, rules_en=en_pdf.name, rules_fr=fr_pdf.name)
    return {"rules": len(en), "rows": len(rows)}


def sync_cards(con) -> dict:
    headers = {"User-Agent": "rift-agent", "Accept": "application/vnd.github+json"}
    request = urllib.request.Request(RELEASES_URL, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.load(response)
    asset = next(a for a in release["assets"] if a["name"] == "cards.json")

    CARDS_DIR.mkdir(parents=True, exist_ok=True)
    target = CARDS_DIR / "cards.json"
    request = urllib.request.Request(asset["browser_download_url"], headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        target.write_bytes(response.read())

    path_sql = str(target).replace("'", "''")
    con.execute(f"CREATE OR REPLACE TABLE cards AS SELECT * FROM read_json_auto('{path_sql}')")
    count = con.execute("SELECT count(*) FROM cards").fetchone()[0]
    set_meta(con, cards_snapshot=release["tag_name"])
    return {"snapshot": release["tag_name"], "cards": count}
