"""D-61 G1: series match engine (pure). Rows follow design sections 3.1, 3.2, 3.6 and 11."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.targets.placement_name import parse_name
from app.targets.series_match import (
    BookFacts,
    Candidate,
    book_facts,
    decide,
    fold,
    judge,
    name_score,
    parse_part,
    strip_extra,
)

_ROWS = {
    r["id"]: r
    for r in json.loads(
        (Path(__file__).parent / "fixtures" / "series_probe_sample.json").read_text(
            encoding="utf-8"
        ),
    )["rows"]
}


def probe(pid: int) -> BookFacts:
    r = _ROWS[pid]
    return book_facts(
        r["title"],
        authors=r["circles"],
        parody=r["parodies"],
        characters=r["characters"],
        series_tag=r["multi_work_series"],
        page_count=r["page_count"],
        key=f"nhentai:{pid}",
    )


def book(
    title: str,
    key: str,
    pages: int | None = 30,
    authors: list[str] | None = None,
    parody: list[str] | None = None,
    characters: list[str] | None = None,
    series_tag: bool = False,
    md5: str = "",
) -> BookFacts:
    return book_facts(
        title,
        authors=authors,
        parody=parody or (),
        characters=characters or (),
        series_tag=series_tag,
        page_count=pages,
        md5=md5,
        key=key,
    )


def cand(key: str, *books: BookFacts) -> Candidate:
    return Candidate(key, tuple(books))


def nit(title: str, key: str, pages: int = 30) -> BookFacts:
    return book(f"[signo mandara] {title}", key, pages, authors=["signo mandara"])


# -- 3.1 Nitchoku -----------------------------------------------------------------

P1 = nit("Nicchoku wa Micro Bikini de ~Sukebe~ The Class Duty Is Done in Micro", "p1", 31)
P2 = nit("Nicchoku wa Micro Bikini de 2 ~x~ Day Duty 2", "p2", 32)
P3 = nit("Nitchoku wa Micro Bikini de 3 ~x~ On Duty 3", "p3", 33)
P4 = nit("Nitchoku wa Micro Bikini de 4 ~x~ On Duty 4", "p4", 34)


def test_fold_nitchoku_equals_nicchoku() -> None:
    assert fold("Nitchoku wa Micro Bikini de") == fold("Nicchoku wa Micro Bikini de")


def test_nitchoku_part1_numberless_is_unsure() -> None:
    m = judge(P1, cand("F3", P3, P4))
    assert m.verdict == "UNSURE"
    assert "no number" in m.reasons


def test_nitchoku_part2_sure_against_f3() -> None:
    m = judge(P2, cand("F3", P3, P4))
    assert m.verdict == "SURE"
    assert m.signals["L"] == 1.0


def test_nitchoku_part3_joins_f2() -> None:
    m = judge(P3, cand("F2", P2))
    assert m.verdict == "SURE"
    assert m.a1 == 1.0
    assert m.signals["L"] is None  # one book only


def test_nitchoku_part4_joins_series() -> None:
    assert judge(P4, cand("F3", P2, P3)).verdict == "SURE"


def test_nitchoku_two_folders_tie_is_unsure_v6() -> None:
    m = decide(P4, [cand("F2", P2), cand("F3", P3)])
    assert m is not None
    assert m.verdict == "UNSURE"
    assert "two similar series" in m.reasons


def test_v6_clear_winner_stays_sure() -> None:
    other = nit("Totally Different Name 1", "o1")
    m = decide(P4, [cand("F3", P3), cand("X", other)])
    assert m is not None
    assert m.verdict == "SURE"
    assert m.candidate_key == "F3"


# -- fold gate ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b"),
    [("House", "Hose"), ("Kiss", "Kis"), ("Hell", "Hel"), ("Room", "Rom"), ("Tall", "Tal")],
)
def test_english_one_token_roots_do_not_fold(a: str, b: str) -> None:
    assert fold(a) != fold(b)


def test_fold_hepburn_kunrei_and_long_vowels() -> None:
    assert fold("Shiawase na Kanojo") == fold("Siawase na Kanojo")
    assert fold("Yuuwaku Onna") == fold("Yuwaku Onna")


def test_fold_keeps_non_romaji_token() -> None:
    assert "micro" in fold("Nitchoku wa Micro Bikini")


# -- 3.2 false merges -------------------------------------------------------------------


def test_love_hotel_prefix_never_sure() -> None:
    a = book("[Cle] Love Hotel Nights 2", "a", authors=["cle"])
    m = judge(a, cand("S", book("[Cle] Love Hotel 1", "b", authors=["cle"])))
    assert m.verdict in ("UNSURE", "NONE")
    assert m.a1 == 0.70


def test_v1_other_author_similar_name() -> None:
    a = book("[A] Maid Cafe de Nights 2", "a", authors=["a"])
    m = judge(a, cand("S", book("[B] Maid Cafe de Night 1", "b", authors=["b"])))
    assert "V1" in m.vetoes
    assert m.verdict == "NONE"


def test_maid_cafe_same_number_two_circles_none() -> None:
    a = book("[A] Maid Cafe 1", "a", 30, authors=["a"])
    m = judge(a, cand("S", book("[B] Maid Cafe 1", "b", 55, authors=["b"])))
    assert m.verdict == "NONE"
    assert "V2" in m.vetoes


def test_exact_root_other_author_free_number_is_not_sure() -> None:
    a = book("[A] Maid Cafe 2", "a", authors=["a"])
    m = judge(a, cand("S", book("[B] Maid Cafe 1", "b", authors=["b"])))
    assert m.verdict == "UNSURE"
    assert "other author" in m.reasons


def test_v4_parody_conflict() -> None:
    a = book("[C] Hoshi no Shoujo 2", "a", authors=["c"], parody=["fate"])
    b = book("[C] Hoshi no Shoujyo 1", "b", authors=["c"], parody=["naruto"])
    m = judge(a, cand("S", b))
    assert m.verdict == "NONE"
    assert "V4" in m.vetoes


def test_v3_name_too_far() -> None:
    a = book("[C] Alpha Beta Gamma 2", "a", authors=["c"], parody=["x"])
    b = book("[C] Zzz Yyy Www 1", "b", authors=["c"], parody=["x"])
    assert "V3" in judge(a, cand("S", b)).vetoes


def test_v2_number_taken_different_page_count() -> None:
    a = book("[A] Yuuwaku 2", "a", 30, authors=["a"])
    m = judge(a, cand("S", book("[A] Yuuwaku 2", "b", 80, authors=["a"])))
    assert m.verdict == "NONE"
    assert "V2" in m.vetoes


def test_v2_same_part_again_second_translation_joins() -> None:
    a = book("[A] Yuuwaku 2", "a", 30, authors=["a"])
    m = judge(a, cand("S", book("[A] Yuuwaku 2", "b", 31, authors=["a"])))
    assert m.verdict == "SURE"


def test_v2_missing_page_count_vetoes() -> None:
    a = book("[A] Yuuwaku 2", "a", None, authors=["a"])
    assert "V2" in judge(a, cand("S", book("[A] Yuuwaku 2", "b", 30, authors=["a"]))).vetoes


def test_v5_rejected_pair() -> None:
    m = judge(P3, cand("F2", P2), rejected={("p3", "F2")})
    assert m.verdict == "NONE"
    assert "V5" in m.vetoes


def test_v7_sibling_series_unsure() -> None:
    a = book("[S] Kanojo no Mama ga Yoku Ugoku Hanashi 2", "a", authors=["s"])
    b = book("[S] Kanojo no Imouto ga Yoku Ugoku Hanashi 1", "b", authors=["s"])
    m = judge(a, cand("S", b))
    assert m.verdict == "UNSURE"
    assert "similar title" in m.reasons


def test_v7_ignores_spacing_variants() -> None:
    a = book("[S] Mesu Dachi 2", "a", authors=["s"])
    m = judge(a, cand("S", book("[S] Mesudachi 1", "b", authors=["s"])))
    assert "similar title" not in m.reasons


# -- floor and ordering rules (R4-1, section 3) --------------------------------------------


def test_floor_exact_root_without_authors_is_sure() -> None:
    a = book("Gal Mama Anna-san 2", "a")
    assert judge(a, cand("S", book("Gal Mama Anna-san", "b"))).verdict == "SURE"


def test_fold_difference_without_authors_is_unsure() -> None:
    a = book("Nicchoku wa Micro Bikini de 3", "a")
    assert judge(a, cand("S", book("Nitchoku wa Micro Bikini de 2", "b"))).verdict == "UNSURE"


def test_c_never_lifts_to_sure() -> None:
    a = book("[A] Foo Bar Baz 2", "a", authors=["a"], parody=["x"], characters=["y"])
    b = book("[B] Foo Bar Baz 1", "b", authors=["b"], parody=["x"], characters=["y"])
    assert judge(a, cand("S", b)).verdict != "SURE"


def test_h_needs_both_sides() -> None:
    a = book("[S] Sono Hana no Yukue 2", "a", authors=["s"], series_tag=True)
    both = judge(
        a, cand("S", book("[S] Sono Hana no Yukue 1", "b", authors=["s"], series_tag=True))
    )
    assert both.signals["H"] is True
    assert "marked as a series by the site" in both.reasons
    one = judge(a, cand("S", book("[S] Sono Hana no Yukue 1", "b", authors=["s"])))
    assert one.signals["H"] is False


# -- 3.6 probe groups ------------------------------------------------------------------------


def test_probe_futari_no_aishou() -> None:
    p1, p2, p3 = probe(339460), probe(417383), probe(426745)
    assert [b.part.sub_number for b in (p1, p2, p3)] == ["1", "2", "3.2"]
    assert judge(p2, cand("F", p1)).verdict == "SURE"
    assert judge(p3, cand("F", p1, p2)).verdict == "SURE"


def test_probe_bisque_doll_alias_cut() -> None:
    b2, b3, b4 = probe(401619), probe(415254), probe(439193)
    assert b3.parody == b2.parody
    assert judge(b3, cand("F", b2)).verdict == "SURE"
    assert judge(b4, cand("F", b2, b3)).verdict == "SURE"
    c = judge(b3, cand("F", b2)).signals["C"]
    assert isinstance(c, float)
    assert c > 0.85


def test_probe_kanojo_siblings_never_sure() -> None:
    assert judge(probe(670494), cand("F", probe(669135))).verdict != "SURE"


def test_probe_mesu_dachi() -> None:
    first = probe(228626)
    assert judge(probe(249743), cand("F", first)).verdict == "SURE"  # EX
    for pid in (322460, 397627, 272029):  # Go!, To., SUN
        assert judge(probe(pid), cand("F", first)).verdict == "UNSURE"


def test_probe_batsuichi_both_orders() -> None:
    a, b = probe(421751), probe(452766)
    assert judge(b, cand("F", a)).verdict == "SURE"
    assert judge(a, cand("F", b)).verdict == "SURE"
    assert a.part.part_word == "zenpen"
    assert b.part.part_word == "kouhen"


def test_probe_neighbour_other_circle_none() -> None:
    other = book("[sand] Sono Bisque Doll ni Boku wa Koi o Shita 2", "n", authors=["sand"])
    assert judge(other, cand("F", probe(401619))).verdict == "NONE"


# -- section 11 item list -------------------------------------------------------------------


def test_item1_roman_upper_case_only() -> None:
    p = parse_name("Kimochi Ii 2")
    assert (p.root, p.number) == ("Kimochi Ii", "2")
    assert parse_name("Kimochi Ii").number == ""
    assert parse_name("Omou II").number == "2"
    assert parse_name("Title Vol.3").number == "3"


@pytest.mark.parametrize(
    ("title", "root", "number"),
    [
        ("[S] Natsu no Yari Naoshi 3 -Inaka to Hanare- [English]", "Natsu no Yari Naoshi", "3"),
        ('[S] Boku no Harem Academia: 6-wa "Dou" | My Harem', "Boku no Harem Academia", "6"),
        ("[S] Nichijou 2-Jigenme | X", "Nichijou", "2"),
        ("[S] Nichijou 4.5-jigenme", "Nichijou", "4.5"),
        ("[S] Ninyousei no Takai 7-tsu Shita no Imouto", "Ninyousei no Takai", "7"),
        ("[S] Foo Bar 2.0", "Foo Bar", "2"),
    ],
)
def test_item2_and_14_number_forms(title: str, root: str, number: str) -> None:
    p = parse_part(title)
    assert (p.root, p.number) == (root, number)


def test_item3_range_is_compilation_never_sure() -> None:
    p = parse_part("[A] Iribitari Gal 1 - 3 | The Gyaru")
    assert p.range == (1, 3)
    assert p.number == ""
    rng = book("[A] Iribitari Gal 1-3", "r", authors=["a"])
    others = (
        book("[A] Iribitari Gal 4", "x", authors=["a"]),
        book("[A] Iribitari Gal 5", "y", authors=["a"]),
    )
    m = judge(rng, cand("S", *others))
    assert m.verdict == "UNSURE"
    assert "compilation" in m.reasons
    assert m.signals["L"] is None


@pytest.mark.parametrize("title", ["[A] Foo 1-16p", "[A] Foo Bar (COMIC X 2021-05)"])
def test_item3_page_range_and_dates_are_no_range(title: str) -> None:
    assert parse_part(title).range is None


def test_item3_range_never_fires_v2() -> None:
    rng = book("[A] Foo Bar 1-3", "r", 90, authors=["a"])
    assert "V2" not in judge(rng, cand("S", book("[A] Foo Bar 1", "x", 20, authors=["a"]))).vetoes


def test_item4_sub_number_forms() -> None:
    assert parse_part("[M] Momoka Warui Tsuma ~Momoka Yoitsuma 4~ | X").sub_number == "4"
    assert parse_part("[M] Futari ~Icha Love~ 3.2").sub_number == "3.2"


def test_item5_part_words_and_english_part_n() -> None:
    p = parse_part("[H] Batsuichi Komochi Kouhen | Divorced with a Child Part 2")
    assert (p.part_word, p.part_order, p.sub_number) == ("kouhen", "last", "2")
    assert parse_part("[H] Foo Bar Zenpen").part_order == "first"
    assert parse_part("[H] Foo Bar Omake").part_order == "after"


def test_item5_different_part_words_no_v2_same_word_is_v2() -> None:
    a = book("[H] Foo Bar Zenpen", "a", 30, authors=["h"])
    assert (
        "V2" not in judge(a, cand("S", book("[H] Foo Bar Kouhen", "b", 90, authors=["h"]))).vetoes
    )
    assert "V2" in judge(a, cand("S", book("[H] Foo Bar Zenpen", "c", 90, authors=["h"]))).vetoes


def test_item6_numberless_pair_needs_identity() -> None:
    a = book("[K] Kko to Yamioji Ha", "a", authors=["k"])
    m = judge(a, cand("S", book("[K] Kko to Yamioji Raku", "b", authors=["k"])))
    assert m.verdict != "SURE"
    same_sub = book("[K] Foo Bar ~Sweet Time~", "c", authors=["k"])
    m2 = judge(same_sub, cand("S", book("[K] Foo Bar ~Sweet Time~", "d", 80, authors=["k"])))
    assert m2.verdict == "UNSURE"
    assert "same subtitle" in m2.reasons


def test_item7_extra_word_strip() -> None:
    assert strip_extra("Mesu Dachi EX") == "Mesu Dachi"
    assert strip_extra("Foo Bar Side Story") == "Foo Bar"
    assert strip_extra("Mesudachi Go!") == "Mesudachi Go!"
    assert name_score(probe(249743), probe(228626)) == 1.0


def test_item8_sibling_guard_is_v7() -> None:
    test_v7_sibling_series_unsure()


def test_item9_authors_split() -> None:
    assert parse_name("[Clesta (Cle Masahiro)] Foo 2").authors == ("Clesta", "Cle Masahiro")
    assert parse_name("[Clesta] Foo 2").authors == ("Clesta",)
    a = book("[Clesta] Foo Bar 2", "a")
    assert judge(a, cand("S", book("[Clesta (Cle Masahiro)] Foo Bar 1", "b"))).signals["B"] == 1.0


def test_item10_alias_cut_on_tag_names() -> None:
    a = book("[A] Foo Bar 2", "a", authors=["a"], parody=["try | hougen"])
    b = book("[A] Foo Bar 1", "b", authors=["a"], parody=["try"])
    assert judge(a, cand("S", b)).signals["C"] == 1.0


def test_item11_c_absent_unless_both_sides() -> None:
    a = book("[A] Foo Bar 2", "a", authors=["a"], parody=["x"])
    assert judge(a, cand("S", book("[A] Foo Bar 1", "b", authors=["a"]))).signals["C"] is None


def test_item12_v4_after_alias_cut_is_no_conflict() -> None:
    a = book("[A] Foo Bar 2", "a", authors=["a"], parody=["sono bisque | my dress-up darling"])
    b = book("[A] Foo Bar 1", "b", authors=["a"], parody=["sono bisque"])
    assert "V4" not in judge(a, cand("S", b)).vetoes


def test_item13_v2_uses_md5_and_key() -> None:
    a = book("[A] Foo Bar 2", "k", 30, authors=["a"], md5="m")
    same_file = book("[A] Foo Bar 2", "other", 90, authors=["a"], md5="m")
    assert "V2" not in judge(a, cand("S", same_file)).vetoes
    same_key = book("[A] Foo Bar 2", "k", 90, authors=["a"])
    assert "V2" not in judge(a, cand("S", same_key)).vetoes


def test_fixture_is_small_and_clean() -> None:
    assert 30 <= len(_ROWS) <= 50
    assert set(next(iter(_ROWS.values()))) == {
        "id",
        "title",
        "page_count",
        "circles",
        "parodies",
        "characters",
        "multi_work_series",
    }


def test_floor_exact_root_with_shared_author_and_parody_miss_is_sure() -> None:
    a = book("[A] Foo Bar 3", "a", authors=["a"], parody=["x"])
    b = book("[A] Foo Bar 2", "b", authors=["a"], parody=["y"])
    assert judge(a, cand("S", b)).verdict == "SURE"
    a2 = book("Foo Bar 3", "a2", parody=["x"])
    b2 = book("Foo Bar 2", "b2", parody=["y"])
    assert judge(a2, cand("S", b2)).verdict == "SURE"
