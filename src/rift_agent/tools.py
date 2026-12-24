"""Query helpers over the DuckDB store."""

from typing import Any, Literal

import duckdb

_CARD_SEARCH_COLS = (
    "cardCode AS card_code, fullName AS name, cardSet AS card_set, domains, "
    "cardType AS card_type, energy, power, might, "
    "abilityEffective AS ability, hasErrata AS has_errata"
)

_CARD_FULL_COLS = (
    "cardCode AS card_code, fullName AS name, cardSet AS card_set, rarity, domains, "
    "cardType AS card_type, cardTypeLabels AS card_type_labels, tags, energy, power, might, "
    "abilityEffective AS ability, hasErrata AS has_errata, "
    "abilityOriginal AS ability_original, abilityCorrected AS ability_corrected, "
    "artist, imageUrl AS image_url, sourceUrl AS source_url"
)


def _query(con: duckdb.DuckDBPyConnection, sql: str, params=()) -> list[dict[str, Any]]:
    """One cursor per call: the agent runs tool calls in parallel threads."""
    cur = con.cursor()
    try:
        cur = cur.execute(sql, list(params))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        cur.close()


def search_rules(
    con: duckdb.DuckDBPyConnection,
    query: str,
    lang: Literal["en", "fr"] = "en",
    limit: int = 5,
) -> list[dict[str, Any]]:
    """BM25 full-text search over the official Core Rules. Returns matching rule sections."""
    return _query(
        con,
        """
        SELECT rule_id, page, text FROM (
            SELECT *, fts_main_rules.match_bm25(doc_id, ?) AS score
            FROM rules WHERE lang = ?
        )
        WHERE score IS NOT NULL
        ORDER BY score DESC
        LIMIT ?
        """,
        [query, lang, max(1, min(limit, 10))],
    )


def get_rule(con: duckdb.DuckDBPyConnection, rule_id: str) -> dict[str, Any] | None:
    """Exact rule lookup by number, returning the official EN and FR wording."""
    rows = _query(
        con, "SELECT lang, text FROM rules WHERE rule_id = ?", [rule_id.strip()]
    )
    if not rows:
        return None
    return {"rule_id": rule_id.strip(), **{row["lang"]: row["text"] for row in rows}}


def search_cards(
    con: duckdb.DuckDBPyConnection,
    name: str | None = None,
    domain: str | None = None,
    card_type: str | None = None,
    max_energy: int | None = None,
    text: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Filter cards with SQL. All filters are optional and combined with AND."""
    where: list[str] = []
    params: list[Any] = []
    if name:
        where.append("lower(fullName) LIKE '%' || lower(?) || '%'")
        params.append(name)
    if domain:
        where.append(
            "list_contains(list_transform(domains, lambda x: lower(x)), lower(?))"
        )
        params.append(domain)
    if card_type:
        where.append("lower(cardType) = lower(?)")
        params.append(card_type)
    if max_energy is not None:
        where.append("energy <= ?")
        params.append(max_energy)
    if text:
        where.append(
            "lower(coalesce(abilityEffective, '')) LIKE '%' || lower(?) || '%'"
        )
        params.append(text)
    sql = f"SELECT {_CARD_SEARCH_COLS} FROM cards"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY fullName, energy NULLS LAST, cardCode LIMIT ?"
    params.append(max(1, min(limit, 25)))
    return _query(con, sql, params)


def get_card(con: duckdb.DuckDBPyConnection, name_or_code: str) -> list[dict[str, Any]]:
    """Look up cards by card code, exact name ('Sona, Harmonious') or partial name."""
    q = name_or_code.strip()
    if not q:
        return []
    cards = _query(
        con,
        f"""
        SELECT {_CARD_FULL_COLS} FROM cards
        WHERE lower(cardCode) = lower(?)
           OR lower(fullName) = lower(?)
           OR lower(name) = lower(?)
           OR lower(fullName) LIKE '%' || lower(?) || '%'
        ORDER BY (lower(cardCode) = lower(?)) DESC,
                 (lower(fullName) = lower(?)) DESC,
                 (lower(name) = lower(?)) DESC,
                 fullName
        LIMIT 10
        """,
        [q] * 7,
    )
    for card in cards:
        if not card["has_errata"]:
            card.pop("ability_original", None)
            card.pop("ability_corrected", None)
    return cards
