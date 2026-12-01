"""Юнит-тесты без Postgres: ZIP listing, CSV meta, shingle stability."""
from __future__ import annotations

import tempfile
from pathlib import Path

from app.services.archive_ingest import list_zip_members, parse_metadata_csv
from app.services.corpus import shingle_hashes
from tests.conftest import make_zip_with_texts, unique_essay


def test_list_zip_filters_macos_and_suffixes():
    raw = make_zip_with_texts([
        ("ok.txt", unique_essay(1)),
        ("skip.doc", "nope"),
        ("__MACOSX/._ok.txt", "x"),
        ("nested/paper.pdf", "%PDF-1.4 fake"),
    ])
    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as f:
        f.write(raw)
        path = f.name
    names = list_zip_members(path)
    assert "ok.txt" in names
    assert any(n.endswith("paper.pdf") for n in names)
    assert not any("__MACOSX" in n for n in names)
    assert not any(n.endswith(".doc") for n in names)
    Path(path).unlink(missing_ok=True)


def test_csv_metadata_parsing():
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
        f.write("filename,student,group,year,type\n")
        f.write("a.txt,Aliyev,EK-21,2024,kursovaya\n")
        path = f.name
    meta = parse_metadata_csv(path)
    assert "a.txt" in meta
    assert meta["a.txt"].student_name == "Aliyev"
    assert meta["a.txt"].group_name == "EK-21"
    assert meta["a.txt"].year == 2024
    Path(path).unlink(missing_ok=True)


def test_shingle_hashes_stable_and_nonempty():
    text = unique_essay(5)
    a = shingle_hashes(text)
    b = shingle_hashes(text)
    assert a == b
    assert len(a) > 10
