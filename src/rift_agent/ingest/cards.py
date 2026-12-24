"""Download the latest card snapshot from the riftbound-cards releases."""

import json
import urllib.request

from ..config import CARDS_DIR
from ..db import set_meta

RELEASES_URL = (
    "https://api.github.com/repos/LouisCourrian/riftbound-cards/releases/latest"
)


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
    con.execute(
        f"CREATE OR REPLACE TABLE cards AS SELECT * FROM read_json_auto('{path_sql}')"
    )
    count = con.execute("SELECT count(*) FROM cards").fetchone()[0]
    set_meta(con, cards_snapshot=release["tag_name"])
    return {"snapshot": release["tag_name"], "cards": count}
