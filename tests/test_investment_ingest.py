import os
import tempfile

import pytest

import investment_statements as inv


def test_extract_positions_from_csv_parses_basic():
    csv_text = "Symbol,Quantity,Cost Basis\nAAPL,10,1500\nMSFT,5,750"
    rows = inv._extract_positions_from_csv(csv_text)
    assert len(rows) == 2
    assert rows[0]["symbol"] == "AAPL"
    assert rows[0]["quantity"] == 10
    assert rows[0]["cost_basis"] == 1500


def test_save_statement_rejects_invalid_csv(monkeypatch, tmp_path):
    tmp_dir = tmp_path / "statements"
    tmp_dir.mkdir()
    db_path = tmp_path / "kenzo.db"
    chroma_dir = tmp_path / "chroma"
    chroma_dir.mkdir()
    monkeypatch.setattr(inv, "get_chroma_dir", lambda: str(chroma_dir))
    monkeypatch.setattr(inv, "STATEMENTS_DIR", str(tmp_dir))
    monkeypatch.setattr(inv, "DB_PATH", str(db_path))
    inv._store = inv.InvestmentKnowledge()
    bad_csv = "Heading,Something\nfoo,bar"
    with pytest.raises(ValueError):
        inv.save_statement("bad.csv", bad_csv.encode("utf-8"), "Investment")
