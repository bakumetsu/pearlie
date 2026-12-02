"""Series match engine (D-61 G1): pure decision of "does this book belong to that series?".

No I/O, no db, no server call. ``parse_part`` reads the extra title forms, ``fold`` makes the
romaji compare key, ``judge`` scores one candidate series, ``decide`` picks among several.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher

from app.library.move_suggest import title_score
from app.targets.placement_name import parse_name

SURE = 0.80
UNSURE = 0.55
A_MIN = 0.90
A_MIN_H = 0.85
GAP = 0.15
A_FLOOR = 0.60  # below this the name family is 0 and V3 fires
PREFIX_VALUE = 0.70
W_A, W_B, W_C, W_L = 0.55, 0.20, 0.20, 0.05
PAGES_TOLERANCE = 0.10
PAGES_SLACK = 3

V_SURE, V_UNSURE, V_NONE = "SURE", "UNSURE", "NONE"

# part word -> order (first, middle, last, after); one constant, longest words first
_PART_WORDS: dict[str, str] = {
    "extra story": "after",
    "side story": "after",
    "bangaihen": "after",
    "zenpen": "first",
    "chuuhen": "middle",
    "kouhen": "last",
    "kanketsu": "last",
    "gaiden": "after",
    "omake": "after",
    "extra": "after",
    "final": "last",
    "jou": "first",
    "chuu": "middle",
    "ge": "last",
    "ex": "after",
}
_EXTRA_WORDS = frozenset(
    (
        "omake",
        "extra",
        "extra story",
        "bangaihen",
        "ex",
        "kanketsu",
        "final",
        "gaiden",
        "side story",
    ),
)
_RISKY_WORDS = frozenset(("jou", "chuu", "ge"))  # short words that need 2+ tokens left
_PART_WORD_TOKENS = frozenset(w for word in _PART_WORDS for w in word.split())

_ENGLISH = frozenset(
    (
        "the of and in to my our love house hell kiss room hotel maid night me i a an is it "
        "you he she we be so on at as by do hose tall girl boy sex ex mom"
    ).split(),
)

_SYLLABLES_RE = re.compile(
    r"^(?:(?:ky|gy|sh|ch|ts|ny|hy|by|py|my|ry|dy|[kgsztdnhbpmrwfjy])?[aiueo]|n(?![aiueoy]))+$",
)
_WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_KUNREI = (
    ("shi", "si"), ("chi", "ti"), ("tsu", "tu"), ("fu", "hu"), ("ji", "zi"),
    ("sha", "sya"), ("shu", "syu"), ("sho", "syo"),
    ("cha", "tya"), ("chu", "tyu"), ("cho", "tyo"),
    ("ja", "zya"), ("ju", "zyu"), ("jo", "zyo"),
)  # fmt: skip


# -- text helpers -------------------------------------------------------------------


def _plain_tokens(text: str) -> list[str]:
    """NFKD, marks stripped, casefold; words only."""
    nfkd = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).casefold()
    return _WORD_RE.findall(stripped)


def _collapse(token: str) -> str:
    t = token.replace("tch", "cch")
    return re.sub(r"([kgsztdpbc])\1", r"\1", t)


def _is_romaji(token: str) -> bool:
    if token in _ENGLISH or not re.fullmatch(r"[a-z']+", token):
        return False
    return _SYLLABLES_RE.match(_collapse(token.replace("'", ""))) is not None


def _fold_token(token: str) -> str:
    t = token.replace("'", "")
    t = re.sub(r"ou|oo", "o", t).replace("uu", "u")
    t = _collapse(t)
    for hepburn, kunrei in _KUNREI:
        t = t.replace(hepburn, kunrei)
    return t


def fold_tokens(root: str) -> tuple[str, ...]:
    """Tokens of *root* with the romaji variants folded (only when 2+ tokens are romaji)."""
    tokens = _plain_tokens(root)
    if sum(1 for t in tokens if _is_romaji(t)) < 2:
        return tuple(t.replace("'", "") for t in tokens)
    return tuple(_fold_token(t) if _is_romaji(t) else t.replace("'", "") for t in tokens)


def fold(root: str) -> str:
    """Space-less compare key: ``Nitchoku`` and ``Nicchoku`` give the same key (2.1)."""
    return "".join(fold_tokens(root))


def _raw_key(root: str) -> str:
    return "".join(t.replace("'", "") for t in _plain_tokens(root))


def _normalise_number(num: str) -> str:
    try:
        value = float(num)
    except ValueError:
        return num
    return str(int(value)) if value == int(value) else num.lstrip("0") or "0"


def _name_key(name: str) -> str:
    return "".join(_plain_tokens(name.split(" | ", 1)[0]))


def _names(values: Iterable[str]) -> frozenset[str]:
    return frozenset(k for k in (_name_key(v) for v in values) if k)


def _tag_names(values: Iterable[str]) -> frozenset[str]:
    """Parody/character names: cut at ` | `, casefold; ``original`` is no parody."""
    return frozenset(_names(values) - {"original"})


# -- part words and parse_part ------------------------------------------------------


def split_part_word(root: str, words: Collection[str] | None = None) -> tuple[str, str, str]:
    """Cut one trailing part word off *root*: (root, word, order); word is "" when none."""
    text = root.strip()
    while True:
        low = text.casefold().rstrip(" .!,")
        for word, order in _PART_WORDS.items():
            if words is not None and word not in words:
                continue
            if not low.endswith(" " + word):
                continue
            rest = text[: len(low) - len(word)].strip()
            if len(_plain_tokens(rest)) < (2 if word in _RISKY_WORDS else 1):
                continue
            return rest, word, order
        return text, "", ""


def strip_extra(root: str) -> str:
    """Drop trailing extra words (Omake, Extra, EX, Final, ...) for the A1 compare."""
    return split_part_word(root, _EXTRA_WORDS)[0]


@dataclass(frozen=True)
class PartInfo:
    root: str
    number: str = ""
    range: tuple[int, int] | None = None
    part_word: str = ""
    part_order: str = ""
    sub_number: str = ""
    sub: str = ""  # tilde subtitle without its number, "" when none

    @property
    def identity(self) -> str:
        """number, else sub_number, else part_word; "" for a numberless book or a range."""
        if self.range:
            return ""
        if self.number:
            return "n:" + self.number
        if self.sub_number:
            return "s:" + self.sub_number
        return "w:" + self.part_word if self.part_word else ""

    @property
    def numeric(self) -> float | None:
        raw = self.number or self.sub_number
        try:
            return float(raw) if raw and not self.range else None
        except ValueError:
            return None


_SAVED_SUFFIX_RE = re.compile(r"\s+-\s+[A-Za-z0-9_]+-\d+$")
_TRAIL_BRACKET_RE = re.compile(r"(\[[^\]]*\]|\([^()]*\))$")
_AUTHOR_TAG_RE = re.compile(r"\[[^\]]+\]")
_CUT_RE = re.compile(r"~|〜| \| ")
_NUM = r"\d+(?:\.\d+)?"
_RANGE_RE = re.compile(
    r"^(?P<root>.+?)\s+(?:(?:vol(?:ume)?|ch(?:apter)?)\.?\s*)?(?P<a>\d{1,3})\s*-\s*(?P<b>\d{1,3})"
    r"(?!\d|p\b)(?:\s.*)?$",
    re.IGNORECASE,
)
_NAMED_RE = re.compile(
    rf"^(?P<root>.+?)[\s:]+(?P<num>{_NUM})-(?:wa|jigenme|tsu)\b",
    re.IGNORECASE,
)
_NUM_SUBTITLE_RE = re.compile(rf"^(?P<root>.+?)\s+(?P<num>{_NUM})\s+-\S")
_TRAILING_NUM_RE = re.compile(rf"^(?P<text>.*?)\s*(?P<num>{_NUM})$")
_PART_N_RE = re.compile(r"\bpart\s+(\d+)\s*$", re.IGNORECASE)


def _core(title: str) -> tuple[str, str, str]:
    """(title part cut at ~ and ` | `, the cut-off text, kind of the first cut)."""
    s = _SAVED_SUFFIX_RE.sub("", title.strip())
    while (m := _TRAIL_BRACKET_RE.search(s)) is not None:
        s = s[: m.start()].strip()
    am = _AUTHOR_TAG_RE.search(s)
    part = s[am.end() :].strip() if am else s
    cm = _CUT_RE.search(part)
    if cm is None:
        return part, "", ""
    kind = "pipe" if cm.group(0) == " | " else "tilde"
    return part[: cm.start()].strip(), part[cm.end() :].strip(), kind


def _tidy_root(root: str) -> str:
    return root.strip().rstrip(" :-,")


def parse_part(title: str) -> PartInfo:
    """Read part number, range, part word and subtitle number of a title (2.2)."""
    core, rest, kind = _core(title)
    pn = parse_name(title)
    number = sub_number = sub = ""
    rng: tuple[int, int] | None = None
    root = pn.root

    rm = _RANGE_RE.match(core)
    if rm and int(rm["a"]) < int(rm["b"]) and not 1900 <= int(rm["a"]) <= 2099:
        rng, root = (int(rm["a"]), int(rm["b"])), rm["root"]
    elif pn.number:
        number = _normalise_number(pn.number)
    else:
        for rx in (_NAMED_RE, _NUM_SUBTITLE_RE):
            fm = rx.match(core)
            if fm:
                number, root = _normalise_number(fm["num"]), fm["root"]
                break

    if kind == "tilde":
        jp = pn.sub.split(" | ", 1)[0].replace("~", " ").replace("〜", " ")
        jp = re.sub(r"\s+", " ", jp).strip()
        nm = _TRAILING_NUM_RE.match(jp)
        if nm:
            sub = nm["text"].strip()
            if not number and rng is None:
                sub_number = _normalise_number(nm["num"])
        else:
            sub = jp
    if not number and not sub_number and rng is None:
        english = pn.sub if kind == "pipe" else pn.sub.partition(" | ")[2]
        pm = _PART_N_RE.search(english or "")
        if pm:
            sub_number = _normalise_number(pm[1])

    root, word, order = split_part_word(_tidy_root(root))
    return PartInfo(_tidy_root(root), number, rng, word, order, sub_number, sub)


# -- facts, candidates, result -------------------------------------------------------


@dataclass(frozen=True)
class BookFacts:
    key: str  # "source:post_id" (new save) or a Stump book id (scan)
    title: str
    part: PartInfo
    names: frozenset[str] = frozenset()  # circle + artist, after the alias cut
    parody: frozenset[str] = frozenset()
    characters: frozenset[str] = frozenset()
    series_tag: bool = False  # site tag `multi-work series` (H)
    page_count: int | None = None
    md5: str = ""
    raw_key: str = field(default="", compare=False)
    fold_key: str = field(default="", compare=False)
    raw_tokens: tuple[str, ...] = field(default=(), compare=False)
    fold_toks: tuple[str, ...] = field(default=(), compare=False)


def book_facts(
    title: str,
    *,
    authors: Iterable[str] | None = None,
    parody: Iterable[str] = (),
    characters: Iterable[str] = (),
    series_tag: bool = False,
    page_count: int | None = None,
    md5: str = "",
    key: str = "",
) -> BookFacts:
    part = parse_part(title)
    names = authors if authors is not None else parse_name(title).authors
    root = strip_extra(part.root)
    return BookFacts(
        key=key,
        title=title,
        part=part,
        names=_names(names),
        parody=_tag_names(parody),
        characters=_tag_names(characters),
        series_tag=series_tag,
        page_count=page_count,
        md5=md5,
        raw_key=_raw_key(root),
        fold_key=fold(root),
        raw_tokens=tuple(_plain_tokens(root)),
        fold_toks=fold_tokens(root),
    )


@dataclass(frozen=True)
class Candidate:
    key: str  # folder or series id
    books: tuple[BookFacts, ...]


@dataclass(frozen=True)
class Match:
    candidate_key: str
    verdict: str
    score: float
    a1: float
    signals: dict[str, float | bool | None]
    reasons: tuple[str, ...] = ()
    vetoes: tuple[str, ...] = ()


# -- signals ------------------------------------------------------------------------


def _is_prefix(short: tuple[str, ...], long: tuple[str, ...]) -> bool:
    return 0 < len(short) < len(long) and long[: len(short)] == short


def name_score(a: BookFacts, b: BookFacts) -> float:
    """A1 for two books: 1.0 same key, 0.70 whole-word prefix, else title_score >= 0.60."""
    if a.raw_key and (a.raw_key == b.raw_key or a.fold_key == b.fold_key):
        return 1.0
    for ta, tb in ((a.raw_tokens, b.raw_tokens), (a.fold_toks, b.fold_toks)):
        if _is_prefix(ta, tb) or _is_prefix(tb, ta):
            return PREFIX_VALUE
    best = max(
        title_score(" ".join(a.fold_toks), " ".join(b.fold_toks)),
        title_score(" ".join(a.raw_tokens), " ".join(b.raw_tokens)),
    )
    if best >= 1.0:  # character prefix inside a word ("hose" / "hosetta")
        return PREFIX_VALUE
    return best if best >= A_FLOOR else 0.0


def _b_signal(book: BookFacts, cand: Candidate) -> float | None:
    theirs = frozenset().union(*(b.names for b in cand.books)) if cand.books else frozenset()
    if not book.names or not theirs:
        return None
    return 1.0 if book.names & theirs else 0.0


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b)


def _union(cand: Candidate, attr: str) -> frozenset[str]:
    return frozenset().union(*(getattr(b, attr) for b in cand.books)) if cand.books else frozenset()


def _c_signal(book: BookFacts, cand: Candidate) -> float | None:
    """Parody x 0.7 + character x 0.3; only the parts both sides have; None when neither."""
    parts: list[tuple[float, float]] = []
    for attr, weight in (("parody", 0.7), ("characters", 0.3)):
        ours, theirs = getattr(book, attr), _union(cand, attr)
        if ours and theirs:
            parts.append((weight, _jaccard(ours, theirs)))
    if not parts:
        return None
    return sum(w * v for w, v in parts) / sum(w for w, _ in parts)


def _pages_close(a: int | None, b: int | None) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= max(PAGES_SLACK, PAGES_TOLERANCE * max(a, b))


def _number_taken(book: BookFacts, cand: Candidate) -> bool:
    """Some candidate book has this part identity (a different file)."""
    ident = book.part.identity
    return bool(ident) and any(
        o.part.identity == ident and o.key != book.key and not (o.md5 and o.md5 == book.md5)
        for o in cand.books
    )


def _v2(book: BookFacts, cand: Candidate) -> bool:
    """V2: same part, different book (page counts differ or are missing)."""
    ident = book.part.identity
    if not ident:
        return False
    for o in cand.books:
        same_file = o.key == book.key or bool(o.md5 and o.md5 == book.md5)
        if o.part.identity != ident or same_file:
            continue
        if not _pages_close(book.page_count, o.page_count):
            return True
    return False


def _l_signal(book: BookFacts, cand: Candidate) -> float | None:
    if len(cand.books) < 2 or book.part.range:
        return None
    if _number_taken(book, cand):
        return 0.0
    nums = sorted(n for o in cand.books if (n := o.part.numeric) is not None)
    if not nums:
        return None
    n = book.part.numeric
    if n is not None:
        return 1.0 if nums[0] - 1 <= n <= nums[-1] + 1 else 0.0
    order = book.part.part_order
    if order == "first":
        return 1.0 if nums[0] > 1 else 0.0
    if order in ("last", "after"):
        return 1.0
    if order == "middle":
        return 1.0
    return 1.0 if nums[0] > 1 else 0.0  # numberless: part 1 fills the gap


def _v7(book: BookFacts, other: BookFacts, a1: float, b: float | None) -> bool:
    """V7: one or two whole tokens differ in a long title (sibling series)."""
    if b != 1.0 or not 0.80 <= a1 < 1.0:
        return False
    if book.raw_key == other.raw_key or book.fold_key == other.fold_key:
        return False
    ta, tb = book.fold_toks, other.fold_toks
    if len(ta) < 3 or len(tb) < 3 or ta[-1] != tb[-1]:
        return False
    dist, changed = 0, []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if tag != "equal":
            dist += max(i2 - i1, j2 - j1)
            changed += [*ta[i1:i2], *tb[j1:j2]]
    if not 1 <= dist <= 2:
        return False
    return not any(t.isdigit() or t in _PART_WORD_TOKENS for t in changed)


# -- verdict ------------------------------------------------------------------------


def judge(
    book: BookFacts,
    cand: Candidate,
    rejected: Collection[tuple[str, str]] = frozenset(),
) -> Match:
    """Score *book* against one candidate series and give SURE, UNSURE or NONE (section 3)."""
    scored = [(name_score(book, o), o) for o in cand.books]
    a1, best = max(scored, key=lambda p: p[0], default=(0.0, None))
    b = _b_signal(book, cand)
    c = _c_signal(book, cand)
    ours_par, theirs_par = book.parody, _union(cand, "parody")
    h = book.series_tag and any(o.series_tag for o in cand.books)
    l_val = _l_signal(book, cand)
    signals: dict[str, float | bool | None] = {"A1": a1, "B": b, "C": c, "L": l_val, "H": h}

    vetoes = []
    if (book.key, cand.key) in rejected:
        vetoes.append("V5")
    if a1 < A_FLOOR:
        vetoes.append("V3")
    if b == 0.0 and a1 < 1.0:
        vetoes.append("V1")
    if ours_par and theirs_par and not ours_par & theirs_par and a1 < 1.0:
        vetoes.append("V4")
    if _v2(book, cand):
        vetoes.append("V2")
    if vetoes:
        return Match(cand.key, V_NONE, 0.0, a1, signals, (), tuple(vetoes))

    weights = [(W_A, a1), (W_B, b), (W_C, c), (W_L, l_val)]
    present = [(w, v) for w, v in weights if v is not None]
    score = sum(w * v for w, v in present) / sum(w for w, _ in present)

    reasons: list[str] = []
    capped = False
    if book.part.range:
        capped = True
        reasons.append("compilation")
    if best is not None and _v7(book, best, a1, b):
        capped = True
        reasons.append("similar title")
    if b == 0.0:
        capped = True
        reasons.append("other author")
    ident = book.part.identity
    if not ident and not book.part.range:
        capped = True
        same_sub = bool(book.part.sub) and any(o.part.sub == book.part.sub for o in cand.books)
        reasons.append("same subtitle" if same_sub else "no number")
    if h:
        reasons.append("marked as a series by the site")

    exact = any(o.raw_key == book.raw_key for o in cand.books) and book.raw_key != ""
    floor = exact and b != 0.0 and bool(ident) and not capped
    a_min = A_MIN_H if h else A_MIN
    sure = (not capped and score >= SURE and a1 >= a_min and b == 1.0 and bool(ident)) or floor
    if sure:
        verdict = V_SURE
    elif score >= UNSURE:
        verdict = V_UNSURE
    else:
        verdict = V_NONE
    return Match(cand.key, verdict, score, a1, signals, tuple(reasons))


def decide(
    book: BookFacts,
    cands: Iterable[Candidate],
    rejected: Collection[tuple[str, str]] = frozenset(),
) -> Match | None:
    """Best candidate for *book*, or None. V6: a close second series caps the best at UNSURE."""
    pool = list(cands)
    size = {c.key: len(c.books) for c in pool}
    matches = [m for m in (judge(book, c, rejected) for c in pool) if m.verdict != V_NONE]
    if not matches:
        return None
    matches.sort(key=lambda m: (m.score, size[m.candidate_key]), reverse=True)
    best = matches[0]
    strong = [m for m in matches if m.score >= SURE]
    if best.verdict == V_SURE and len(strong) > 1 and best.score - strong[1].score < GAP:
        return replace(best, verdict=V_UNSURE, reasons=(*best.reasons, "two similar series"))
    return best
