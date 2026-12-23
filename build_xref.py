#!/usr/bin/env python3
"""Build XRef.crossreferences — merged, ranked Scripture cross-references for MyBible.

Every source is reduced to verse -> verse links in KJV versification, then merged:
- OpenBible.info community-voted links and two Treasury of Scripture Knowledge editions
- 1611 KJV and 1637 Statenvertaling printed margins, BSB section parallels, NT quotation tables
- Scripture references in this repo's own commentaries plus public-domain / open commentaries
"""

from collections import Counter, defaultdict
import csv
import glob
import html
import json
import os
import re
import sqlite3
import urllib.request
import zipfile

XREF_DATE = "2026-12-23"

OPENBIBLE_URL = "https://a.openbible.info/data/cross-references.zip"
TSK_URL = (
    "https://raw.githubusercontent.com/CrossReferences-org/bible-cross-references/HEAD/tsv/crossreferences_kjv.tsv"
)
KJB1611_ZIP_URL = "https://codeload.github.com/Freely-Given-org/OpenBibleData/zip/refs/heads/main"
BSB_URL = "https://bereanbible.com/bsb_usfm.zip"
HELLOAO_URL = "https://bible.helloao.org/api/c/{}/complete.simple.json"
SERMONINDEX_URL = "https://www.sermonindex.net/modules/mybible/SI-{}.commentaries.zip"

# Printed reference apparatus outranks a passing citation inside a commentary.
WEIGHT_REFERENCE = 10
WEIGHT_COMMENTARY = 3
# A note on a longer passage than this says little about any single verse in it.
MAX_PASSAGE = 20
# Essay-length notes citing more than this only support links that another source also has.
MAX_CITATIONS = 60

REFERENCE_SOURCES = {"openbible", "tsk", "kjv1611", "statenvertaling", "bsb", "quotations"}

# Psalms whose Hebrew title counts as one or two verses, so Hebrew numbering runs ahead of the KJV.
HEBREW_PSALM_SHIFT = {
    **dict.fromkeys(
        [*range(3, 10), 12, *range(18, 23), 30, 31, 34, 36, *range(38, 43), *range(44, 50), 53, *range(55, 60),
         *range(61, 66), *range(67, 71), 75, 76, 77, 80, 81, 83, 84, 85, 88, 89, 92, 102, 108, 140, 142],
        1,
    ),
    51: 2, 52: 2, 54: 2, 60: 2,
}
# Measured against TSK/OpenBible: these cite Psalms by Hebrew verse, or by a mix of both that cannot be told apart.
HEBREW_PSALM_SOURCES = {"Cocceius", "DeDieu", "Dutch", "KeilDelitzsch", "Meyer", "Piscator"}
MIXED_PSALM_SOURCES = {"Bengel", "Beza", "ExpositorsGreek", "Kretzmann", "Mather", "PooleSyn"}
# These attach their own notes on the Psalms to Hebrew verse numbers.
HEBREW_PSALM_NOTES = {"statenvertaling"}

# helloao.org commentary id -> (source name, bare "3:16" means the current book)
HELLOAO_SOURCES = {
    "tsk": ("tsk", True),
    "dutkant": ("statenvertaling", False),
    "quotingpassages": ("quotations", False),
    "scofield": ("scofield", False),
    "adam-clarke": ("Clarke", False),
    "barnes": ("Barnes", False),
    "burkitt": ("Burkitt", False),
    "dtn": ("Darby", False),
    "family": ("FamilyBible", False),
    "geneva": ("Geneva", False),
    "jamieson-fausset-brown": ("JFB", False),
    "keil-delitzsch": ("KeilDelitzsch", False),
    "lightfoot": ("Lightfoot", False),
    "pnt": ("PNT", False),
    "tfg": ("FourfoldGospel", False),
    "tyndale": ("Tyndale", True),
}

# sermonindex.net module code -> source name; each measured at 25%+ agreement with TSK/OpenBible.
SERMONINDEX_SOURCES = {
    "ALFORD": "Alford",
    "BENSON": "Benson",
    "CAMBRIDGE": "CambridgeBible",
    "CAMGREEK": "CambridgeGreek",
    "COA1655": "ChoiceObservations",
    "COKE": "Coke",
    "EADIE": "Eadie",
    "ELLICOTT": "Ellicott",
    "EXPGR": "ExpositorsGreek",
    "GNOMON": "Bengel",
    "HENGSTENBERG": "Hengstenberg",
    "HMEYER": "Meyer",
    "ISAJAA": "Alexander",
    "LAPIDE": "Lapide",
    "POPULAR": "Kretzmann",
    "QUOTES2": "VerseQuotations",
    "SCHAFF": "Schaff",
}

# Full names (any prefix of 3+ letters that is unique also matches), then exact short forms.
_BOOK_FORMS = {
    10: "genesis|ge gn", 20: "exodus|ex", 30: "leviticus|le lv", 40: "numbers|nu nm", 50: "deuteronomy|de dt",
    60: "joshua josuah|jos jsh", 70: "judges|jdg jg jdgs", 80: "ruth|ru", 150: "ezra|ezr", 160: "nehemiah|ne",
    190: "esther hester|es est", 220: "job|jb", 230: "psalms|ps pss psl", 240: "proverbs|pr pro prv",
    250: "ecclesiastes|ec ecc eccl eccle eccles qoh", 260: "song canticles solomon|so sng ca ss",
    290: "isaiah esaias esay|is", 300: "jeremiah hieremiah|jr", 310: "lamentations|la",
    330: "ezekiel ezechiel|eze ezk ez", 340: "daniel|da dn", 350: "hosea osee|ho", 360: "joel|joe",
    370: "amos|am", 380: "obadiah abdias|ob", 390: "jonah jonas|jon", 400: "micah micheas|mic",
    410: "nahum|na", 420: "habakkuk abacuc|hab", 430: "zephaniah sophonias|zep", 440: "haggai aggeus|hag",
    450: "zechariah zachariah|zec", 460: "malachi|mal", 470: "matthew mathew|mt", 480: "mark marc marke|mr mk",
    490: "luke luc|lu lk", 500: "john joan|jn jhn joh io ioh", 510: "acts actes|ac act", 520: "romans|ro rm",
    550: "galatians|ga", 560: "ephesians|eph", 570: "philippians|php phi phil", 580: "colossians|col",
    630: "titus|ti tit", 640: "philemon|phm phlm", 650: "hebrews|he heb", 660: "james|jas jam ja jm",
    720: "jude|jde", 730: "revelation apocalypse reuelation|re rv",
    170: "tobit tobias|tob", 180: "judith|jdt", 270: "wisdom sapientia|wis", 320: "baruch|bar",
    280: "ecclesiasticus sirach syrach|sir ecclus ecclu", 325: "susanna|sus",
}
_NUMBERED_FORMS = {
    "samuel|sa sm": (90, 100), "kings|ki kg kgs": (110, 120), "chronicles|ch chr": (130, 140),
    "corinthians|co": (530, 540), "thessalonians|th thss": (590, 600), "timothy|ti tm": (610, 620),
    "peter|pe pt": (670, 680), "john|jo jn joh jhn io ioh": (690, 700, 710),
    "esdras|es esd": (165, 468), "maccabees machabees|ma mac": (462, 464),
}


def _index_forms(items):
    exact, full = {}, {}
    for forms, value in items:
        names, shorts = forms.split("|")
        full.update({n: value for n in names.split()})
        exact.update({n: value for n in names.split() + shorts.split()})
    return exact, full


_PLAIN = _index_forms((forms, num) for num, forms in _BOOK_FORMS.items())
_NUMBERED = _index_forms(_NUMBERED_FORMS.items())
_ORDINAL = {"1": 1, "2": 2, "3": 3, "4": 4, "I": 1, "II": 2, "III": 3}


def _find_form(index, word):
    exact, full = index
    if word in exact:
        return exact[word]
    if len(word) < 3:
        return None
    hits = {v for n, v in full.items() if n.startswith(word)}
    return hits.pop() if len(hits) == 1 else None


def resolve_book(ordinal, word, jud=70):
    """Return the MyBible book number for e.g. (None, 'Psal'), ('1', 'corin'), (None, 'Leuit')."""
    word = word.lower()
    # 1611 spelling: iohn, iudg, leuit, prou
    modern = re.sub(r"(?<=[aeo])u(?=[aeio]|$)", "v", re.sub(r"^i(?=[aeou])", "j", word))
    for w in (word, modern):
        if ordinal:
            series = _find_form(_NUMBERED, w)
            if series:
                n = _ORDINAL[ordinal]
                # 1611 margins cite 2 Esdras by its Vulgate name, 4 Esdras
                if series == (165, 468) and n > 2:
                    n -= 2
                return series[n - 1] if n <= len(series) else None
        elif w == "jud":
            return jud
        else:
            num = _find_form(_PLAIN, w)
            if num:
                return num
    return None


_BOOK_RE = re.compile(
    r"(?<![A-Za-z\d])(?:(?P<ord>[1-4](?=[\s.A-Za-z])|I{1,3}(?=[\s.]))\s?\.?\s?)?(?P<word>[A-Za-z]{2,15})\.?\s?(?=\d)"
    r"|(?<![\d:.,\-–])(?P<bare>)(?=\d{1,3}:\d)"
)
_CV_RE = re.compile(r"(\d{1,3})\s?[:.]\s?(\d{1,3})(?!\d)(?:\s?[-–]\s?(\d{1,3})(?![\d:]|\.\d))?")
# Further verses of the same chapter; "2 Cor" after a comma is a new book, "4:14" a new chapter.
_MORE_VERSES_RE = re.compile(
    r"(?:\s?,\s?|\.(?=\d))(\d{1,3})(?!\d|\s?:\s?\d)(?!(?<=\D[1-4])\s?\.?\s?[A-Za-z]{2})(?:\s?[-–]\s?(\d{1,3})(?![\d:]))?"
)
_NEXT_CV_RE = re.compile(r"[ \t]*(?:[;,.&][ \t]*|[ \t])(?:and[ \t]+|&[ \t]*)?(?=\d{1,3}\s?[:.]\s?\d)")
_CHAPTER_WORDS = {"chap", "cha", "chapter", "ch"}


def iter_refs(text, book, bare=False, jud=70):
    """Yield (book, chapter, verse, verse_end or 0) for each Scripture reference in plain text."""
    pos = 0
    while True:
        m = _BOOK_RE.search(text, pos)
        if not m:
            return
        pos = max(m.end(), m.start() + 1)
        if m.group("word") is None:
            if not bare:
                continue
            target = book
        elif m.group("word").lower() in _CHAPTER_WORDS and not m.group("ord"):
            target = book
        else:
            target = resolve_book(m.group("ord"), m.group("word"), jud)
        if not target:
            continue
        at = m.end()
        while True:
            cv = _CV_RE.match(text, at)
            if not cv:
                break
            chapter = int(cv.group(1))
            yield target, chapter, int(cv.group(2)), int(cv.group(3) or 0)
            at = pos = cv.end()
            while more := _MORE_VERSES_RE.match(text, at):
                yield target, chapter, int(more.group(1)), int(more.group(2) or 0)
                at = pos = more.end()
            sep = _NEXT_CV_RE.match(text, at)
            if not sep:
                break
            at = sep.end()


class LinkSet:
    """Collects evidence for verse -> verse links, dropping addresses the KJV does not have."""

    def __init__(self, max_verses):
        self.max_verses = max_verses
        self.links = defaultdict(set)  # (from, to) -> {source}
        self.ends = defaultdict(Counter)  # (from, to) -> {last verse of target passage: count}
        self.votes = {}  # (from, to) -> OpenBible votes
        self.passages = defaultdict(set)  # (book, chapter, first, last, to) -> {source}
        self.rejected = Counter()

    def valid(self, ref):
        return 1 <= ref[2] <= self.max_verses.get(ref[:2], 0)

    def add(self, source, src, to, end=0, src_end=0, kjv_psalms=False):
        """kjv_psalms: `to` is a link already moved to KJV numbering, not a verse as the source printed it."""
        shift = HEBREW_PSALM_SHIFT.get(to[1], 0) if to[0] == 230 else 0
        if shift and source in MIXED_PSALM_SOURCES:
            self.rejected[source] += 1
            return
        if shift and source in HEBREW_PSALM_SOURCES and not kjv_psalms:
            to = (*to[:2], max(1, to[2] - shift))
            end = max(0, end - shift)
        note_shift = HEBREW_PSALM_SHIFT.get(src[1], 0) if src[0] == 230 else 0
        if note_shift and source in HEBREW_PSALM_NOTES:
            src = (*src[:2], max(1, src[2] - note_shift))
            src_end = max(0, src_end - note_shift)
        if not self.valid(src) or not self.valid(to):
            self.rejected[source] += 1
            return
        if src == to:
            return
        if src_end > src[2]:
            if to[:2] != src[:2] and src_end - src[2] < MAX_PASSAGE and self.valid((*src[:2], src_end)):
                self.passages[(*src, src_end, to)].add(source)
            return
        self.links[src, to].add(source)
        if to[2] < end <= self.max_verses[to[:2]]:
            self.ends[src, to][end] += 1


def _fetch(cache_dir, url, filename):
    path = os.path.join(cache_dir, filename)
    if not os.path.exists(path):
        os.makedirs(cache_dir, exist_ok=True)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=300) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    return path


def _add_openbible(ls, cache):
    with zipfile.ZipFile(_fetch(cache, OPENBIBLE_URL, "openbible.zip")) as zf:
        lines = zf.read("cross_references.txt").decode("utf-8").splitlines()[1:]

    def parse(ref):
        name, chapter, verse = ref.split(".")
        ordinal, word = re.fullmatch(r"([1-3]?)([A-Za-z]+)", name).groups()
        return resolve_book(ordinal, word), int(chapter), int(verse)

    for line in lines:
        src, to, votes = line.split("\t")[:3]
        first, _, last = to.partition("-")
        src, first = parse(src), parse(first)
        last = parse(last) if last else first
        ls.add("openbible", src, first, last[2] if last[:2] == first[:2] else 0)
        ls.votes[src, first] = max(int(votes), ls.votes.get((src, first), -999))


def _add_tsk(ls, cache):
    with open(_fetch(cache, TSK_URL, "tsk_kjv.tsv"), encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            ordinal, word = re.fullmatch(r"([1-3]?) ?(.+)", row["book"]).groups()
            src = (resolve_book(ordinal, word), int(row["chapter"]), int(row["verse"]))
            for part in (row["references"] or "").split("|"):
                for *to, end in iter_refs(part, src[0]):
                    ls.add("tsk", src, tuple(to), end)


def _add_kjb1611(ls, cache, usfm_to_num):
    path = _fetch(cache, KJB1611_ZIP_URL, "openbibledata.zip")
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            m = re.search(r"/KJB-1611/\d\d_(\w{3})_KJB-1611\.USFM$", name)
            book = usfm_to_num.get(m.group(1)) if m else None
            if not book:
                continue
            chapter = verse = 0
            for tok in re.finditer(r"\\c (\d+)|\\v (\d+)|\\x .*?\\xt ([^\\]*)", zf.read(name).decode("utf-8")):
                if tok.group(1):
                    chapter, verse = int(tok.group(1)), 0
                elif tok.group(2):
                    verse = int(tok.group(2))
                else:
                    for *to, end in iter_refs(tok.group(3), book):
                        ls.add("kjv1611", (book, chapter, max(verse, 1)), tuple(to), end)
        quotes = next(n for n in zf.namelist() if n.endswith("/crossTestamentQuotes.tsv"))
        for line in zf.read(quotes).decode("utf-8").splitlines()[1:]:
            pair = []
            for ref in line.split("\t")[:2]:
                m = re.match(r"(\w{3})_(\d+):(\d+)", ref)
                if m and m.group(1) in usfm_to_num:
                    pair.append((usfm_to_num[m.group(1)], int(m.group(2)), int(m.group(3))))
            if len(pair) == 2:
                ls.add("quotations", *pair)


def _add_bsb(ls, cache, usfm_to_num):
    """BSB section headings name their parallel passages: \\r (\\ref Mark 1:1-8|MRK 1:1-8\\ref*; ...)."""
    with zipfile.ZipFile(_fetch(cache, BSB_URL, "bsb_usfm.zip")) as zf:
        for name in zf.namelist():
            text = zf.read(name).decode("utf-8-sig")
            m = re.match(r"\\id (\w{3})", text)
            book = usfm_to_num.get(m.group(1)) if m else None
            if not book:
                continue
            chapter, pending = 0, []
            for tok in re.finditer(r"\\c (\d+)|\\v (\d+)|\\r (.*)", text):
                if tok.group(1):
                    chapter = int(tok.group(1))
                elif tok.group(3):
                    for r in re.finditer(r"\|(\w{3}) (\d+):(\d+)(?:-(\d+)(?!:|\d))?", tok.group(3)):
                        to = (usfm_to_num[r.group(1)], int(r.group(2)), int(r.group(3)))
                        pending.append((to, int(r.group(4) or 0)))
                else:
                    # Parallels hang on the first verse after the heading
                    for to, end in pending:
                        ls.add("bsb", (book, chapter, int(tok.group(2))), to, end)
                    pending = []


def _add_helloao(ls, cache, usfm_to_num):
    for cid, (source, bare) in HELLOAO_SOURCES.items():
        with open(_fetch(cache, HELLOAO_URL.format(cid), f"helloao_{cid}.json"), encoding="utf-8") as f:
            raw = f.read()
        # Editions that write Judges as "Jdg" use "Jud" for Jude
        jud = 720 if "Jdg " in raw else 70
        for b in json.loads(raw)["books"]:
            book = usfm_to_num.get(b["id"])
            for ch in b["chapters"]:
                chapter = ch["chapter"]["number"]
                for item in ch["chapter"]["content"]:
                    if item.get("type") != "verse":
                        continue
                    text = item["text"]
                    if source == "statenvertaling":
                        # Its reference lines use KJV numbering (Ps 84.11); Dutch prose (Ps. 84:12) does not
                        text = re.sub(r"\d+:\d+", "", text)
                    for *to, end in iter_refs(text, book, bare, jud):
                        ls.add(source, (book, chapter, item["number"]), tuple(to), end)


_B_LINK_RE = re.compile(r"""href=['"]B:(\d+) (\d+):(\d+)(?:-(\d+))?['"]""")
_INLINE_TAG_RE = re.compile(r"</?(?:a|i|b|em|strong|span|font|sup)\b[^>]*>")


def _add_mybible_commentary(ls, source, zip_path, tmp_dir):
    """Add every reference in a MyBible commentary module, whether tappable (B: links) or plain text."""
    with zipfile.ZipFile(zip_path) as zf:
        tmp = zf.extract(next(n for n in zf.namelist() if n.endswith(".SQLite3")), tmp_dir)
    con = sqlite3.connect(tmp)
    rows = con.execute(
        "SELECT book_number, chapter_number_from, verse_number_from, chapter_number_to, verse_number_to, text "
        "FROM commentaries WHERE chapter_number_from > 0 AND verse_number_from > 0"
    ).fetchall()
    fragments = {}
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='content_fragments'").fetchone():
        fragments = dict(con.execute("SELECT id, fragment FROM content_fragments"))
    con.close()
    os.remove(tmp)

    def add_text(src, src_end, text):
        for b, c, v, end in _B_LINK_RE.findall(text):
            ls.add(source, src, (int(b), int(c), int(v)), int(end or 0), src_end, kjv_psalms=True)
        # Editions that write Judges as "Jdg" use "Jud" for Jude
        jud = 720 if "Jdg " in text else 70
        plain = html.unescape(re.sub(r"<[^>]+>", "\n", _INLINE_TAG_RE.sub("", text)))
        for *to, end in iter_refs(plain, src[0], jud=jud):
            ls.add(source, src, tuple(to), end, src_end)

    spans = {}  # fragment id -> [book, chapter, first, last]
    for b, c, v, c2, v2, text in rows:
        inc = re.match(r"<!-- INCLUDE\(([^)]+)\)", text)
        if inc:
            span = spans.setdefault(inc.group(1), [b, c, v, v])
            span[3] = max(span[3], v)
        elif not c2 or c2 == c:
            add_text((b, c, v), v2 or 0, text)
    for fid, (b, c, v, v2) in spans.items():
        add_text((b, c, v), v2, fragments[fid])


def _add_commentary_modules(ls, mod_dir, cache):
    tmp_dir = os.path.join(cache, "tmp")
    for path in sorted(glob.glob(os.path.join(mod_dir, "*.commentaries.zip"))):
        _add_mybible_commentary(ls, os.path.basename(path).split(".")[0].removesuffix("-c"), path, tmp_dir)
    for code, source in SERMONINDEX_SOURCES.items():
        path = _fetch(cache, SERMONINDEX_URL.format(code), f"SI-{code}.zip")
        _add_mybible_commentary(ls, source, path, tmp_dir)


def _weight(sources):
    return sum(WEIGHT_REFERENCE if s in REFERENCE_SOURCES else WEIGHT_COMMENTARY for s in sources)


def rank_links(ls):
    """Return cross_references rows; both directions of a link share the same combined score."""
    passage_support = defaultdict(set)
    passage_rows = []
    for (b, c, v1, v2, to), sources in ls.passages.items():
        known = [(b, c, v) for v in range(v1, v2 + 1) if ((b, c, v), to) in ls.links]
        for src in known:
            passage_support[src, to] |= sources
        if not known:
            passage_rows.append((b, c, v1, v2, *to, 0, _weight(sources)))

    citations = Counter((src, s) for (src, _), sources in ls.links.items() for s in sources)

    rows = []
    for (src, to), sources in ls.links.items():
        if all(s not in REFERENCE_SOURCES and citations[src, s] > MAX_CITATIONS for s in sources):
            continue
        both = sources | ls.links.get((to, src), set())
        both |= passage_support.get((src, to), set()) | passage_support.get((to, src), set())
        votes = max(ls.votes.get((src, to), 0), ls.votes.get((to, src), 0))
        # Links OpenBible readers voted down keep their negative vote and sink to the bottom
        votes = votes or min(ls.votes.get((src, to), 0), ls.votes.get((to, src), 0))
        ends = ls.ends.get((src, to))
        end = max(ends, key=lambda e: (ends[e], e)) if ends else 0
        rows.append((*src, 0, *to, end, max(1, votes + _weight(both))))
    return sorted(rows + passage_rows, key=lambda r: (r[0], r[1], r[2], -r[8], r[4:8]))


def collect_links(mod_dir, cache_dir, max_verses, usfm_to_num):
    cache = os.path.join(cache_dir, "xref")
    ls = LinkSet(max_verses)
    _add_openbible(ls, cache)
    _add_tsk(ls, cache)
    _add_kjb1611(ls, cache, usfm_to_num)
    _add_bsb(ls, cache, usfm_to_num)
    _add_helloao(ls, cache, usfm_to_num)
    _add_commentary_modules(ls, mod_dir, cache)
    return ls


def build_xref(mod_dir, cache_dir, base_raw, max_verses, usfm_to_num):
    """Build XRef.crossreferences.zip. Reads modules/*.commentaries.zip, so run it after them."""
    ls = collect_links(mod_dir, cache_dir, max_verses, usfm_to_num)
    rows = rank_links(ls)
    db_name, zip_name = "XRef.crossreferences.SQLite3", "XRef.crossreferences.zip"
    db_path, zip_path = os.path.join(cache_dir, db_name), os.path.join(mod_dir, zip_name)
    if os.path.exists(db_path):
        os.remove(db_path)

    description = "Comprehensive Bible Cross-References (TSK, OpenBible, 1611 margins & classic commentaries)"
    n_sources = len({s for sources in ls.links.values() for s in sources})
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE info (name TEXT, value TEXT)")
    con.executemany(
        "INSERT INTO info (name, value) VALUES (?, ?)",
        [
            # No "language": MyBible treats cross-references as language-neutral
            ("description", description),
            ("description_de", "Umfassende Querverweise zur Bibel (TSK, OpenBible, Randverweise von 1611 und klassische Kommentare)"),
            ("description_ru", "Полный сборник перекрёстных ссылок (TSK, OpenBible, ссылки на полях 1611 г. и классические комментарии)"),
            ("description_uk", "Повна збірка перехресних посилань (TSK, OpenBible, посилання на полях 1611 р. і класичні коментарі)"),
            (
                "detailed_info",
                f"<h2>Comprehensive Bible Cross-References</h2><p><b>{len(rows):,}</b> links merged from "
                f"<b>{n_sources}</b> sources, including the Apocrypha. The strongest links come first: OpenBible "
                f"reader votes, plus {WEIGHT_REFERENCE} for each reference work and {WEIGHT_COMMENTARY} for each "
                "commentary that makes the same link in either direction.</p>"
                "<p><b>Reference works:</b> OpenBible.info; Treasury of Scripture Knowledge (CrossReferences.org and "
                "CrossWire editions); 1611 King James margins; 1637 Statenvertaling margins; Berean Standard Bible "
                "section parallels; tables of Old Testament quotations.</p>"
                "<p><b>Commentaries:</b> every verse-by-verse commentary in this registry, plus Adam Clarke, Barnes, Burkitt, Darby, "
                "the Family Bible Notes, the Geneva Bible notes, Jamieson-Fausset-Brown, Keil &amp; Delitzsch, "
                "Lightfoot, the People's New Testament, Scofield (1917), the Fourfold Gospel, the Tyndale Open Study "
                "Notes, the Cambridge Bible for Schools, the Cambridge Greek Testament, Ellicott, Meyer, the "
                "Expositor's Greek Testament, Bengel, Alford, Coke, Schaff, Hengstenberg, Benson, Eadie, J. A. "
                "Alexander, Kretzmann, Lapide, Choice Observations (1655) and a table of verse quotations.</p>",
            ),
            (
                "origin",
                "Licensed CC BY-SA 4.0. Cross-references courtesy of OpenBible.info (CC BY) and CrossReferences.org "
                "(CC BY 4.0). 1611 margins and quotation table: Freely-Given.org OpenBibleData (CC0). Berean Standard "
                "Bible (public domain). Tyndale Open Study Notes (c) Tyndale House Publishers (CC BY-SA 4.0). Mather, "
                "Biblia Americana (CC BY-SA 4.0). Other commentaries public domain, via CrossWire, "
                "bible.helloao.org and SermonIndex.net, or as credited in this registry's own modules. Links were extracted, merged, "
                "deduplicated and ranked.",
            ),
            ("history_of_changes", f"({XREF_DATE}) Initial release."),
            ("versification", "KJV+"),
            ("requires_reverse_processing", "true"),
        ],
    )
    con.execute(
        "CREATE TABLE cross_references (book NUMERIC, chapter NUMERIC, verse NUMERIC, verse_end NUMERIC, "
        "book_to NUMERIC, chapter_to NUMERIC, verse_to_start NUMERIC, verse_to_end NUMERIC, votes NUMERIC)"
    )
    con.executemany("INSERT INTO cross_references VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute("CREATE INDEX book_and_chapter ON cross_references(book, chapter)")
    con.execute("CREATE INDEX book_and_chapter_to ON cross_references(book_to, chapter_to)")
    con.commit()
    con.execute("VACUUM")
    con.close()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=db_name)
    print(f"Built {zip_name}: {len(rows)} links, {n_sources} sources, {os.path.getsize(zip_path) / 1024:.1f} KB")
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "description": description,
        "update_date": XREF_DATE,
        "update_info": f"({XREF_DATE}) Initial release: {len(rows):,} ranked cross-references from {n_sources} sources",
    }


if __name__ == "__main__":
    # Parser self-check: python3 build_xref.py
    for sample, expected in {
        "Psal. 33.6. and 136.5. acts. 14.15.": [(230, 33, 6, 0), (230, 136, 5, 0), (510, 14, 15, 0)],
        "Isa 1:18 Jer 31:33 Eze 11:19 36:26": [(290, 1, 18, 0), (300, 31, 33, 0), (330, 11, 19, 0), (330, 36, 26, 0)],
        "I Sam. 3.4; 4.Esdr. 6.47.": [(90, 3, 4, 0), (468, 6, 47, 0)],
        "Num.14.6.7. Iosh. 14.13.": [(40, 14, 6, 0), (40, 14, 7, 0), (60, 14, 13, 0)],
        "Gen 1:2-4,9, 2 Cor 3:4": [(10, 1, 2, 4), (10, 1, 9, 0), (540, 3, 4, 0)],
        "Gen 5:1-6:8": [(10, 5, 1, 0)],
        "Chap. 5.1.": [(10, 5, 1, 0)],
    }.items():
        assert list(iter_refs(sample, 10)) == expected, (sample, list(iter_refs(sample, 10)))
    assert list(iter_refs("8:17; Ro 3:4\n9:1", 10, bare=True)) == [(10, 8, 17, 0), (520, 3, 4, 0), (10, 9, 1, 0)]
    print("Reference parser OK")
