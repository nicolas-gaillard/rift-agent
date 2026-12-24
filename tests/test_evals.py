from rift_agent.evals import check, load_cases


def test_golden_set_is_well_formed():
    cases = load_cases()
    assert len(cases) >= 25
    assert len({case["id"] for case in cases}) == len(cases)
    for case in cases:
        assert case["category"] in {"rules", "cards", "interactions", "clarify"}
        assert case["question"] and case["expect"]


def test_check_passes_and_reports_failures():
    case = {
        "cites_any": ["103.3.b"],
        "cards_any": ["ven-034-166"],
        "contains_any": ["3 copies"],
        "tools_any": ["get_rule"],
        "max_words": 20,
    }
    answer = "Up to 3 copies (§103.3.b, sub-rule 103.3.b.1), see ven-034-166."
    trace = [{"tool": "get_rule"}]
    assert check(case, answer, trace) == []

    failures = check(
        {
            "cites_any": ["103.3.b"],
            "cards_any": ["ven-034-166"],
            "tools_any": ["get_card"],
            "max_words": 3,
        },
        "Too many words here (§999).",
        [],
    )
    assert len(failures) == 4


def test_clarify_and_french_checks():
    assert check({"clarify": True}, "Which unit is it?", []) == []
    assert check({"clarify": True}, "Tell me both units.", []) == []
    assert check({"clarify": True}, "The attacker wins.", []) != []

    fr_answer = "Le deck peut contenir trois cartes, selon les règles."
    assert check({"lang": "fr"}, fr_answer, []) == []
    assert check({"lang": "fr"}, "The deck can contain three cards.", []) != []
