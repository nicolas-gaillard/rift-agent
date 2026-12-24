"""Parse the Core Rules PDFs into one item per numbered rule."""

import re

import pymupdf

from ..config import rules_pdf
from ..db import set_meta

# Rule ids look like 103, 103.2, 103.2.b, 103.2.b.1, 355.14.h.
_RULE_LINE = re.compile(r"^(\d{3}(?:\.(?:\d+|[a-z]))*)\.(?:\s+(.*))?$")


def parse_rules(pdf_path) -> list[tuple[str, int, str]]:
    """Split a rules PDF on numbered rules. Rule text spans lines and pages."""
    pages: dict[str, int] = {}
    texts: dict[str, list[str]] = {}
    current: str | None = None
    with pymupdf.open(pdf_path) as doc:
        for page_no, page in enumerate(doc, start=1):
            for raw in page.get_text().splitlines():
                line = raw.strip()
                if not line:
                    continue
                match = _RULE_LINE.match(line)
                if match:
                    rule_id = match.group(1)
                    if rule_id in pages:
                        raise ValueError(
                            f"Duplicate rule {rule_id} in {pdf_path} p.{page_no}"
                        )
                    pages[rule_id] = page_no
                    texts[rule_id] = [match.group(2) or ""]
                    current = rule_id
                elif current:
                    texts[current].append(line)
    return [
        (rule_id, page, " ".join(line for line in texts[rule_id] if line))
        for rule_id, page in pages.items()
    ]


def ingest_rules(con) -> dict:
    """Parse both PDFs, check they align on rule ids, load and index them."""
    en_pdf, fr_pdf = rules_pdf("en"), rules_pdf("fr")
    en, fr = parse_rules(en_pdf), parse_rules(fr_pdf)
    if {r[0] for r in en} != {r[0] for r in fr}:
        raise ValueError("EN/FR rule ids differ")

    con.execute(
        "CREATE TABLE IF NOT EXISTS rules ("
        "doc_id VARCHAR PRIMARY KEY, rule_id VARCHAR, lang VARCHAR, "
        "page INTEGER, text VARCHAR)"
    )
    con.execute("DELETE FROM rules")
    rows = [
        (f"{lang}:{rule_id}", rule_id, lang, page, text)
        for lang, rules in (("en", en), ("fr", fr))
        for rule_id, page, text in rules
    ]
    con.executemany("INSERT INTO rules VALUES (?, ?, ?, ?, ?)", rows)
    con.execute("PRAGMA create_fts_index('rules', 'doc_id', 'text', overwrite=1)")
    set_meta(con, rules_en=en_pdf.name, rules_fr=fr_pdf.name)
    return {"rules": len(en), "rows": len(rows)}
