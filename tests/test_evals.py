from rift_agent.evals import check, load_cases


def test_golden_set_is_well_formed():
    cases = load_cases()
    assert len(cases) >= 25 and len({c["id"] for c in cases}) == len(cases)
    assert all(c["category"] in {"rules", "cards", "interactions", "clarify"} for c in cases)
    assert all(c["question"] and c["expect"] for c in cases)


def test_check_passes_and_reports_failures():
    ok_case = {
        "cites_any": ["103.3.b"],
        "cards_any": ["ven-034-166"],
        "contains_any": ["3 copies"],
        "tools_any": ["get_rule"],
        "max_words": 20,
    }
    answer = "Up to 3 copies (§103.3.b, sub-rule 103.3.b.1), see ven-034-166."
    assert check(ok_case, answer, [{"tool": "get_rule"}]) == []
    bad_case = {
        "cites_any": ["103.3.b"],
        "cards_any": ["ven-034-166"],
        "tools_any": ["get_card"],
        "max_words": 3,
    }
    assert len(check(bad_case, "Too many words here (§999).", [])) == 4


def test_clarify_and_french_checks():
    assert check({"clarify": True}, "Which unit is it?", []) == []
    assert check({"clarify": True}, "Tell me both units.", []) == []
    assert check({"clarify": True}, "The attacker wins.", []) != []
    fr = "Le deck peut contenir trois cartes, selon les règles."
    assert check({"lang": "fr"}, fr, []) == []
    assert check({"lang": "fr"}, "The deck can contain three cards.", []) != []
