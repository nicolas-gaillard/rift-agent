import pytest

from rift_agent.config import rules_pdf
from rift_agent.ingest.rules import parse_rules


def _texts(lang: str) -> dict[str, str]:
    return {rule_id: text for rule_id, _, text in parse_rules(rules_pdf(lang))}


def test_en_and_fr_rules_align():
    en = _texts("en")
    fr = _texts("fr")
    assert len(en) > 2000
    assert set(en) == set(fr)
    assert all(en.values()) and all(fr.values())


def test_rule_text_and_numbering():
    en, fr = _texts("en"), _texts("fr")
    assert "3 copies" in en["103.3.b"]
    assert "3 cartes" in fr["103.3.b"]
    assert "Mulligan" in en["117"]
    assert en["103.3.b.1"].startswith("This includes")


def test_duplicate_rule_id_is_rejected(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), "100. First\nsome text\n100. Again\n")
    path = tmp_path / "dup.pdf"
    doc.save(path)
    with pytest.raises(ValueError, match="Duplicate rule 100"):
        parse_rules(path)
