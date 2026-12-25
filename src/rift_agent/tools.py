"""Query helpers over the DuckDB store."""

from typing import Any, Literal

import duckdb

type Con = duckdb.DuckDBPyConnection
type Row = dict[str, Any]
type Lang = Literal["en", "fr"]

_CARD_FIELDS = (
    "cardCode AS card_code, fullName AS name, cardSet AS card_set, domains, cardType AS card_type, "
    "energy, power, might, abilityEffective AS ability, hasErrata AS has_errata"
)
_EXTRA_FIELDS = (
    "rarity, cardTypeLabels AS card_type_labels, tags, abilityOriginal AS ability_original, "
    "abilityCorrected AS ability_corrected, artist, imageUrl AS image_url, sourceUrl AS source_url"
)


def _query(con: Con, sql: str, params=()) -> list[Row]:
    """One cursor per call: the agent runs tool calls in parallel threads."""
    cur = con.cursor()
    try:
        cur = cur.execute(sql, list(params))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        cur.close()


def search_rules(con: Con, query: str, lang: Lang = "en", limit: int = 5) -> list[Row]:
    """BM25 full-text search over the official Core Rules."""
    return _query(
        con,
        """
        SELECT rule_id, page, text FROM (
            SELECT *, fts_main_rules.match_bm25(doc_id, ?) AS score
            FROM rules WHERE lang = ?
        )
        WHERE score IS NOT NULL ORDER BY score DESC LIMIT ?
        """,
        [query, lang, max(1, min(limit, 10))],
    )


def get_rule(con: Con, rule_id: str) -> Row | None:
    """Exact rule lookup by number, returning the official EN and FR wording."""
    rows = _query(con, "SELECT lang, text FROM rules WHERE rule_id = ?", [rule_id.strip()])
    return {"rule_id": rule_id.strip(), **{r["lang"]: r["text"] for r in rows}} if rows else None


def search_cards(
    con: Con,
    name: str | None = None,
    domain: str | None = None,
    card_type: str | None = None,
    max_energy: int | None = None,
    text: str | None = None,
    limit: int = 10,
) -> list[Row]:
    """Filter cards with SQL. All filters are optional and combined with AND."""
    filters = [
        (name, "lower(fullName) LIKE '%' || lower(?) || '%'"),
        (domain, "list_contains(list_transform(domains, lambda x: lower(x)), lower(?))"),
        (card_type, "lower(cardType) = lower(?)"),
        (max_energy, "energy <= ?"),
        (text, "lower(coalesce(abilityEffective, '')) LIKE '%' || lower(?) || '%'"),
    ]
    active = [(value, sql) for value, sql in filters if value is not None]
    where = " WHERE " + " AND ".join(sql for _, sql in active) if active else ""
    sql = f"SELECT {_CARD_FIELDS} FROM cards{where} ORDER BY fullName, energy NULLS LAST, cardCode LIMIT ?"
    return _query(con, sql, [v for v, _ in active] + [max(1, min(limit, 25))])


def get_card(con: Con, name_or_code: str) -> list[Row]:
    """Look up cards by card code, exact name ('Sona, Harmonious') or partial name."""
    q = name_or_code.strip()
    if not q:
        return []
    cards = _query(
        con,
        f"""
        SELECT {_CARD_FIELDS}, {_EXTRA_FIELDS} FROM cards
        WHERE lower(cardCode) = lower(?) OR lower(fullName) = lower(?)
           OR lower(name) = lower(?) OR lower(fullName) LIKE '%' || lower(?) || '%'
        ORDER BY lower(cardCode) = lower(?) DESC, lower(fullName) = lower(?) DESC,
                 lower(name) = lower(?) DESC, fullName
        LIMIT 10
        """,
        [q] * 7,
    )
    for card in cards:
        if not card["has_errata"]:
            card.pop("ability_original", None)
            card.pop("ability_corrected", None)
    return cards
