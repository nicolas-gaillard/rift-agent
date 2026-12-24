from rift_agent import tools


def test_search_rules_en_and_fr(con):
    assert tools.search_rules(con, "mulligan")[0]["rule_id"] == "117"
    fr_hits = tools.search_rules(con, "piocher des cartes", lang="fr")
    assert fr_hits and "piocher" in fr_hits[0]["text"].lower()


def test_get_rule_returns_both_languages(con):
    rule = tools.get_rule(con, "103.3.b")
    assert set(rule) == {"rule_id", "en", "fr"}
    assert "3 copies" in rule["en"]
    assert "3 cartes" in rule["fr"]
    assert tools.get_rule(con, "999.999") is None


def test_search_cards_filters(con):
    cards = tools.search_cards(con, domain="Calm", card_type="Unit", max_energy=4)
    assert cards and all(
        "Calm" in c["domains"] and c["card_type"] == "Unit" for c in cards
    )
    assert all(c["energy"] <= 4 for c in cards)
    errata = tools.search_cards(con, text="Reaction")
    assert any(c["has_errata"] for c in errata)


def test_get_card_order_and_errata(con):
    names = [c["name"] for c in tools.get_card(con, "Sona")]
    assert names[:2] == ["Sona, Harmonious", "Sona, Harmonious"]
    card = tools.get_card(con, "ven-034-166")[0]
    assert card["has_errata"] is True
    assert card["ability"] == card["ability_corrected"]
    assert card["ability"] != card["ability_original"]
    no_errata = tools.get_card(con, "ven-sp2-006")[0]
    assert "ability_original" not in no_errata
    assert tools.get_card(con, "zzz-not-a-card") == []
