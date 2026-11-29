import pytest

from core.validators import (
    ValidationError, parse_favorites_csv, validate_description, validate_request, validate_song,
    validate_top_n,
)


def test_validate_description():
    assert validate_description("  lagu   belajar  ") == "lagu belajar"
    assert validate_description(None) == ""
    with pytest.raises(ValidationError):
        validate_description("x" * 501)


def test_validate_song():
    assert validate_song(" Holocene ", " Bon Iver ") == ("Holocene", "Bon Iver")
    with pytest.raises(ValidationError):
        validate_song("", "Bon Iver")
    with pytest.raises(ValidationError):
        validate_song("Holocene", "  ")


def test_validate_top_n():
    assert validate_top_n(10) == 10
    for bad in (4, 31, "abc", None):
        with pytest.raises(ValidationError):
            validate_top_n(bad)


def test_validate_request_requires_input_and_dedups():
    with pytest.raises(ValidationError):
        validate_request("", [], 10)
    desc, favs, n = validate_request("", [{"title": "A", "artist": "B"}, {"title": "a", "artist": "b"}], 5)
    assert desc == "" and len(favs) == 1 and n == 5


def test_csv_indonesian_headers_trim_and_dedup():
    content = "judul,artis\n Holocene , Bon Iver \nholocene,bon iver\nWeightless,Marconi Union\n".encode()
    result = parse_favorites_csv(content)
    assert result.ok
    assert [(s["title"], s["artist"]) for s in result.valid] == [("Holocene", "Bon Iver"), ("Weightless", "Marconi Union")]
    assert len(result.rejected) == 1 and result.rejected[0]["row"] == 3


def test_csv_english_headers_semicolon_and_bom():
    content = "﻿Title;Artist\nNumb;Linkin Park\n;Queen\n".encode("utf-8")
    result = parse_favorites_csv(content)
    assert result.ok and len(result.valid) == 1
    assert result.rejected[0]["reason"].startswith("Judul")


def test_csv_existing_keys_and_max_total():
    rows = "\n".join(f"Lagu {i},Artis {i}" for i in range(25))
    content = f"judul,artis\n{rows}\n"
    result = parse_favorites_csv(content, existing_keys={"artis 0 | lagu 0"}, max_total=20)
    assert len(result.valid) == 19
    reasons = [r["reason"] for r in result.rejected]
    assert any("Duplikat" in r for r in reasons)
    assert sum("batas" in r for r in reasons) == 5


def test_csv_invalid_header_and_empty():
    assert not parse_favorites_csv(b"").ok
    assert not parse_favorites_csv("nama,umur\nA,1\n").ok


def test_csv_non_latin():
    result = parse_favorites_csv("judul,artis\n夜に駆ける,YOASOBI\n밤편지,IU\n".encode("utf-8"))
    assert [s["title"] for s in result.valid] == ["夜に駆ける", "밤편지"]


def test_sample_csv_file_is_valid():
    from core.config import SAMPLE_CSV_PATH

    result = parse_favorites_csv(SAMPLE_CSV_PATH.read_bytes())
    assert result.ok and len(result.valid) == 8 and not result.rejected
