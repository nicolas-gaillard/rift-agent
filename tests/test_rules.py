import pymupdf
import pytest

from rift_agent.config import rules_pdf
from rift_agent.ingest import parse_rules


def _texts(lang: str) -> dict[str, str]:
    return {rule_id: text for rule_id, _, text in parse_rules(rules_pdf(lang))}


def test_en_and_fr_rules_align():
    en, fr = _texts("en"), _texts("fr")
    assert len(en) > 2000 and set(en) == set(fr)
    assert all(en.values()) and all(fr.values())


def test_rule_text_and_numbering():
    en, fr = _texts("en"), _texts("fr")
    assert "3 copies" in en["103.3.b"] and "3 cartes" in fr["103.3.b"]
    assert "Mulligan" in en["117"] and en["103.3.b.1"].startswith("This includes")


def test_duplicate_rule_id_is_rejected(tmp_path):
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "100. First\nsome text\n100. Again\n")
    path = tmp_path / "dup.pdf"
    doc.save(path)
    with pytest.raises(ValueError, match="Duplicate rule 100"):
        parse_rules(path)
