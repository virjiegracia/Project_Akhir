"""Tes validator, parser CSV, FavoriteList, SearchHistory  -  OCEAN."""
from core.favorites import FavoriteList, SearchHistory
from core.models import ValidationError
from core.validators import parse_favorites_csv, validate_song


# ----------------------------------------------------------- validate_song --- #
def test_validate_song_trims_and_collapses_spaces():
    assert validate_song("  Holocene  ", "Bon   Iver") == ("Holocene", "Bon Iver")


def test_validate_song_rejects_empty_and_too_long_and_strips_control_chars():
    for args in (("", "A"), ("T", "  "), ("x" * 151, "A"), ("T", "y" * 151)):
        try:
            validate_song(*args)
        except ValidationError:
            continue
        raise AssertionError(f"harus ditolak: {args}")
    assert validate_song("Ju\x00dul\n", "Art\tis") == ("Ju dul", "Art is")


# --------------------------------------------------------------------- CSV --- #
def csv_bytes(text, encoding="utf-8"):
    return text.encode(encoding)


def test_csv_valid_comma_semicolon_tab_and_english_header():
    for delim, header in ((",", "judul,artis"), (";", "judul;artis"), ("\t", "title\tartist")):
        r = parse_favorites_csv(csv_bytes(f"{header}\nHolocene{delim}Bon Iver\nWeightless{delim}Marconi Union\n"))
        assert r.error is None and [s["title"] for s in r.valid] == ["Holocene", "Weightless"]
        assert r.valid[0]["key"] == "bon iver | holocene" and r.valid[0]["source"] == "csv"


def test_csv_utf8_bom_and_windows_encoding_and_case_insensitive_header():
    assert parse_favorites_csv(b"\xef\xbb\xbfJUDUL,Artis\nA,B\n").valid[0]["title"] == "A"
    r = parse_favorites_csv(csv_bytes("judul,artis\nCafé del Mar,Energy 52\n", "cp1252"))
    assert r.valid[0]["title"] == "Café del Mar"


def test_csv_file_level_errors():
    assert parse_favorites_csv(b"").error and parse_favorites_csv(b"   \n").error
    assert "Header" in parse_favorites_csv(csv_bytes("nama,band\nA,B\n")).error
    assert "header" in parse_favorites_csv(csv_bytes("judul,artis\n")).error.lower()
    assert "terlalu besar" in parse_favorites_csv(b"judul,artis\n" + b"a,b\n" * 400_000).error


def test_csv_bad_rows_reported_with_row_number_and_reason():
    r = parse_favorites_csv(csv_bytes("judul,artis\nOk,Satu\n,TanpaJudul\nTanpaArtis,\nKolomKurang\nOk2,Dua\n"))
    assert [s["title"] for s in r.valid] == ["Ok", "Ok2"]
    rows = {x["row"]: x["reason"] for x in r.rejected}
    assert set(rows) == {3, 4, 5}
    assert "Judul" in rows[3] and "artis" in rows[4].lower() and rows[5] == "Kolom kurang"


def test_csv_duplicates_within_file_and_against_existing_are_rejected():
    r = parse_favorites_csv(csv_bytes("judul,artis\nA,B\na , b\nC,D\n"), existing_keys={"d | c"})
    assert [s["title"] for s in r.valid] == ["A"]
    assert [x["reason"] for x in r.rejected] == ["Duplikat", "Duplikat"]


def test_csv_respects_max_total_with_existing_favorites():
    body = "judul,artis\n" + "".join(f"T{i},A{i}\n" for i in range(10))
    r = parse_favorites_csv(csv_bytes(body), existing_keys={f"k{i}" for i in range(18)}, max_total=20)
    assert len(r.valid) == 2 and len(r.rejected) == 8 and "Melebihi" in r.rejected[0]["reason"]


def test_csv_skips_blank_lines_and_row_limit():
    r = parse_favorites_csv(csv_bytes("judul,artis\n\nA,B\n\n,\nC,D\n"), max_total=500)
    assert [s["title"] for s in r.valid] == ["A", "C"] and r.rejected == []
    big = "judul,artis\n" + "".join(f"T{i},A{i}\n" for i in range(300))
    r = parse_favorites_csv(csv_bytes(big), max_total=500)
    assert len(r.valid) == 200 and "diabaikan" in r.rejected[-1]["reason"]


def test_sample_csv_in_repo_is_valid():
    from core.config import SAMPLE_CSV_PATH
    r = parse_favorites_csv(SAMPLE_CSV_PATH.read_bytes())
    assert r.error is None and len(r.valid) >= 1 and r.rejected == []


# ------------------------------------------------------------ FavoriteList --- #
def test_favorites_add_duplicate_case_insensitive_and_limit():
    f = FavoriteList(max_items=2)
    assert f.add({"title": "Holocene", "artist": "Bon Iver"})[0]
    ok, msg = f.add({"title": " holocene ", "artist": "BON IVER"})
    assert not ok and "sudah ada" in msg
    assert f.add({"title": "B", "artist": "B"})[0]
    ok, msg = f.add({"title": "C", "artist": "C"})
    assert not ok and "penuh" in msg and len(f) == 2
    assert not f.add({"title": "", "artist": "x"})[0]


def test_favorites_remove_updates_set_and_allows_readding():
    f = FavoriteList()
    f.add({"title": "A", "artist": "B"}); f.add({"title": "C", "artist": "D"})
    assert f.remove(0)["title"] == "A" and [s["title"] for s in f.items] == ["C"]
    assert "b | a" not in f.keys() and f.add({"title": "A", "artist": "B"})[0]
    assert f.remove(99) is None and f.remove(-1) is None


def test_favorites_keys_returns_copy():
    f = FavoriteList()
    f.add({"title": "A", "artist": "B"})
    f.keys().add("zzz")
    assert "zzz" not in f.keys()


# ----------------------------------------------------------- SearchHistory --- #
def test_history_newest_first_dedupe_and_size_limit():
    h = SearchHistory(size=3)
    assert h.is_empty()
    for q in ("a", "b", "c", "d"):
        h.push(q)
    assert h.to_list() == ["d", "c", "b"]
    h.push("  B "); assert h.to_list() == ["B", "d", "c"]           # duplikat naik ke atas
    h.push("   "); assert len(h.to_list()) == 3 and not h.is_empty()
