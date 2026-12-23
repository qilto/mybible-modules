#!/usr/bin/env python3
"""Build Reformed commentary modules and Extra Module Registry for MyBible."""

import concurrent.futures
import glob
import html
from html.parser import HTMLParser
import json
import os
import re
import sqlite3
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import OrderedDict

REPO_OWNER = "qilto"
REPO_NAME = "mybible-modules"
BRANCH = "main"
UPDATE_DATE = "2026-12-20"
BASE_RAW = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{BRANCH}"

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
MOD_DIR = os.path.join(OUT_DIR, "modules")
CACHE_DIR = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/mybible_build_cache"

# Official MyBible PalmBible+ book numbers: (book_number, usfm, short_name, max_chapters)
BOOKS = [
    (10, "GEN", "Gen", 50), (20, "EXO", "Exo", 40), (30, "LEV", "Lev", 27), (40, "NUM", "Num", 36),
    (50, "DEU", "Deu", 34), (60, "JOS", "Josh", 24), (70, "JDG", "Judg", 21), (80, "RUT", "Ruth", 4),
    (90, "1SA", "1Sam", 31), (100, "2SA", "2Sam", 24), (110, "1KI", "1Kin", 22), (120, "2KI", "2Kin", 25),
    (130, "1CH", "1Chr", 29), (140, "2CH", "2Chr", 36), (150, "EZR", "Ezr", 10), (160, "NEH", "Neh", 13),
    (190, "EST", "Esth", 10), (220, "JOB", "Job", 42), (230, "PSA", "Ps", 150), (240, "PRO", "Prov", 31),
    (250, "ECC", "Eccl", 12), (260, "SNG", "Song", 8), (290, "ISA", "Isa", 66), (300, "JER", "Jer", 52),
    (310, "LAM", "Lam", 5), (330, "EZK", "Ezek", 48), (340, "DAN", "Dan", 12), (350, "HOS", "Hos", 14),
    (360, "JOL", "Joel", 3), (370, "AMO", "Am", 9), (380, "OBA", "Oba", 1), (390, "JON", "Jona", 4),
    (400, "MIC", "Mic", 7), (410, "NAM", "Nah", 3), (420, "HAB", "Hab", 3), (430, "ZEP", "Zeph", 3),
    (440, "HAG", "Hag", 2), (450, "ZEC", "Zech", 14), (460, "MAL", "Mal", 4),
    (470, "MAT", "Mat", 28), (480, "MRK", "Mar", 16), (490, "LUK", "Luk", 24), (500, "JHN", "John", 21),
    (510, "ACT", "Acts", 28), (520, "ROM", "Rom", 16), (530, "1CO", "1Cor", 16), (540, "2CO", "2Cor", 13),
    (550, "GAL", "Gal", 6), (560, "EPH", "Eph", 6), (570, "PHP", "Phil", 4), (580, "COL", "Col", 4),
    (590, "1TH", "1Ths", 5), (600, "2TH", "2Ths", 3), (610, "1TI", "1Tim", 6), (620, "2TI", "2Tim", 4),
    (630, "TIT", "Tit", 3), (640, "PHM", "Phlm", 1), (650, "HEB", "Heb", 13), (660, "JAS", "Jam", 5),
    (670, "1PE", "1Pet", 5), (680, "2PE", "2Pet", 3), (690, "1JN", "1Jn", 5), (700, "2JN", "2Jn", 1),
    (710, "3JN", "3Jn", 1), (720, "JUD", "Jud", 1), (730, "REV", "Rev", 22),
]
APOC_BOOKS = [
    (165, "1ES", "1Esd", 9), (468, "2ES", "2Esd", 16), (170, "TOB", "Tob", 14),
    (180, "JDT", "Jdt", 16), (192, "ESG", "EsthGr", 7), (270, "WIS", "Wis", 19),
    (280, "SIR", "Sir", 51), (320, "BAR", "Bar", 5), (315, "LJE", "EpJer", 1),
    (323, "S3Y", "S3y", 1), (325, "SUS", "Sus", 1), (345, "BEL", "Bel", 1),
    (145, "MAN", "Man", 1), (462, "1MA", "1Mac", 16), (464, "2MA", "2Mac", 15),
]
USFM_TO_NUM = {code: num for num, code, _, _ in BOOKS + APOC_BOOKS}
USFM_TO_NUM.update({"SOS": 260, "NAH": 410, "SOL": 260, "EZE": 330, "JOE": 360, "PHL": 570})
NUM_TO_SHORT = {num: short for num, _, short, _ in BOOKS + APOC_BOOKS}
MAX_CHAPS = {num: chaps for num, _, _, chaps in BOOKS + APOC_BOOKS}

# Theme-aware CSS (MyBible substitutes %COLOR_*% for active Light/Dark/Sepia theme)
# Theme-aware 5-color CSS (MyBible substitutes %COLOR_*% for Light/Dark/Sepia themes)
# Flush-left uniform margins across all paragraphs (no jagged left-padding shifts)
DEFAULT_HTML_STYLE = (
    "body{line-height:1.58;}"
    "p{margin:0.48em 0;padding-left:0;margin-left:0;}"
    "p.entry{margin:0.85em 0 0.48em 0;padding-left:0;margin-left:0;}"
    "p.commentary_header{margin:1.0em 0 0.45em 0;padding:0;font-size:1.12em;color:%COLOR_RED%;}"
    "a.commentary_header{color:%COLOR_RED%;font-weight:bold;text-decoration:none;}"
    "p.break_between_articles{border-top:1px solid %COLOR_GREY%;margin:1.05em 0 0.65em 0;height:1px;}"
    "h4{margin:0.95em 0 0.4em 0;font-size:1.05em;color:%COLOR_RED%;"
    "border-bottom:1px solid %COLOR_RED%;padding-bottom:0.15em;}"
    ".lemma{font-weight:bold;color:%COLOR_GREEN%;}"
    ".verse-text{margin:0.3em 0 0.75em 0;padding:0.45em 0.7em;"
    "border-left:3px solid %COLOR_BLUE%;font-style:italic;color:%COLOR_GREY%;}"
    ".lang,.heb,.grk{color:%COLOR_PURPLE%;}"
    ".lang{font-style:italic;}"
    ".fn{font-size:0.78em;color:%COLOR_GREY%;}"
    ".footnotes{margin-top:0.85em;padding-top:0.45em;border-top:1px solid %COLOR_GREY%;"
    "font-size:0.9em;color:%COLOR_GREY%;}"
    ".footnotes p{margin:0.3em 0;}"
    "hr{border:0;border-top:1px solid %COLOR_GREY%;margin:0.85em 0;}"
    "a{color:%COLOR_BLUE%;text-decoration:none;}"
)


def fmt_lemma(text):
    """Render a lemma with both CSS class and native MyBible <font> color."""
    return f"<span class='lemma'><b><font color='%COLOR_GREEN%'>{text}</font></b></span>"


def fmt_heading(text):
    """Render a section heading with native MyBible <font> color."""
    return f"<h4><font color='%COLOR_RED%'>{text}</font></h4>"

# Scripture cross-reference aliases -> MyBible book_number
BOOK_ALIASES = {
    "Genesis": 10, "Gen": 10,
    "Exodus": 20, "Exod": 20, "Exo": 20,
    "Leviticus": 30, "Levit": 30, "Lev": 30,
    "Numbers": 40, "Numb": 40, "Num": 40,
    "Deuteronomy": 50, "Deut": 50, "Deu": 50,
    "Joshua": 60, "Josh": 60,
    "Judges": 70, "Judg": 70,
    "Ruth": 80,
    "1 Samuel": 90, "1 Sam": 90, "1Sam": 90, "I Samuel": 90, "I Sam": 90,
    "2 Samuel": 100, "2 Sam": 100, "2Sam": 100, "II Samuel": 100, "II Sam": 100,
    "1 Kings": 110, "1 King": 110, "1 Kin": 110, "1Kings": 110, "I Kings": 110, "I King": 110,
    "2 Kings": 120, "2 King": 120, "2 Kin": 120, "2Kings": 120, "II Kings": 120, "II King": 120,
    "1 Chronicles": 130, "1 Chron": 130, "1 Chr": 130, "1Chro": 130, "I Chron": 130, "I Chr": 130,
    "2 Chronicles": 140, "2 Chron": 140, "2 Chr": 140, "2Chro": 140, "II Chron": 140, "II Chr": 140,
    "Ezra": 150,
    "Nehemiah": 160, "Nehem": 160, "Neh": 160,
    "Esther": 190, "Esth": 190, "Est": 190,
    "Job": 220,
    "Psalms": 230, "Psalm": 230, "Psal": 230, "Psa": 230, "Ps": 230,
    "Proverbs": 240, "Prov": 240, "Pro": 240,
    "Ecclesiastes": 250, "Eccles": 250, "Eccl": 250,
    "Song of Solomon": 260, "Canticles": 260, "Cant": 260, "Song": 260,
    "Isaiah": 290, "Isai": 290, "Isa": 290, "Esay": 290, "Esa": 290,
    "Jeremiah": 300, "Jerem": 300, "Jer": 300,
    "Lamentations": 310, "Lam": 310,
    "Ezekiel": 330, "Ezek": 330, "Eze": 330,
    "Daniel": 340, "Dan": 340,
    "Hosea": 350, "Hos": 350,
    "Joel": 360,
    "Amos": 370,
    "Obadiah": 380, "Obad": 380,
    "Jonah": 390, "Jon": 390,
    "Micah": 400, "Mic": 400,
    "Nahum": 410, "Nah": 410,
    "Habakkuk": 420, "Hab": 420,
    "Zephaniah": 430, "Zeph": 430,
    "Haggai": 440, "Hag": 440,
    "Zechariah": 450, "Zech": 450, "Zach": 450,
    "Malachi": 460, "Mal": 460,
    "Matthew": 470, "Matth": 470, "Matt": 470, "Mat": 470,
    "Mark": 480, "Mar": 480,
    "Luke": 490, "Luk": 490,
    "John": 500, "Joh": 500,
    "Acts": 510, "Act": 510,
    "Romans": 520, "Rom": 520,
    "1 Corinthians": 530, "1 Corinth": 530, "1 Cor": 530, "1Cor": 530, "I Cor": 530,
    "2 Corinthians": 540, "2 Corinth": 540, "2 Cor": 540, "2Cor": 540, "II Cor": 540,
    "Galatians": 550, "Gal": 550,
    "Ephesians": 560, "Ephes": 560, "Eph": 560,
    "Philippians": 570, "Phil": 570,
    "Colossians": 580, "Col": 580,
    "1 Thessalonians": 590, "1 Thess": 590, "1 Thes": 590, "1Thess": 590,
    "2 Thessalonians": 600, "2 Thess": 600, "2 Thes": 600, "2Thess": 600,
    "1 Timothy": 610, "1 Tim": 610, "1Tim": 610,
    "2 Timothy": 620, "2 Tim": 620, "2Tim": 620,
    "Titus": 630, "Tit": 630,
    "Philemon": 640, "Philem": 640, "Phlm": 640,
    "Hebrews": 650, "Hebr": 650, "Heb": 650,
    "James": 660, "Jam": 660, "Jas": 660,
    "1 Peter": 670, "1 Pet": 670, "1Pet": 670,
    "2 Peter": 680, "2 Pet": 680, "2Pet": 680,
    "1 John": 690, "1 Joh": 690, "1John": 690,
    "2 John": 700, "2 Joh": 700, "2John": 700,
    "3 John": 710, "3 Joh": 710, "3John": 710,
    "Jude": 720,
    "Revelation": 730, "Revel": 730, "Rev": 730, "Apoc": 730,
    # Apocrypha / Deuterocanonical book aliases
    "1 Esdras": 165, "1 Esd": 165, "I Esdras": 165, "I Esd": 165,
    "2 Esdras": 468, "2 Esd": 468, "II Esdras": 468, "II Esd": 468,
    "Tobit": 170, "Tobias": 170, "Tob": 170,
    "Judith": 180, "Jdt": 180,
    "Wisdom of Solomon": 270, "Wisdom": 270, "Wisd": 270, "Wis": 270,
    "Ecclesiasticus": 280, "Ecclus": 280, "Sirach": 280, "Sir": 280,
    "Baruch": 320, "Bar": 320,
    "1 Maccabees": 462, "1 Macc": 462, "1 Mac": 462, "I Macc": 462, "I Mac": 462, "1Mach": 462, "1 Mach": 462,
    "2 Maccabees": 464, "2 Macc": 464, "2 Mac": 464, "II Macc": 464, "II Mac": 464, "2Mach": 464, "2 Mach": 464,
}

ROMAN_MAP = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

_MAX_VERSES_CACHE = None


def get_max_verses():
    """Return {(book_number, chapter): max_verse} from KJV.SQLite3 (or modules/KJV.zip)."""
    global _MAX_VERSES_CACHE
    if _MAX_VERSES_CACHE is not None:
        return _MAX_VERSES_CACHE
    mv = {}
    db_path = os.path.join(CACHE_DIR, "KJV.SQLite3")
    if os.path.exists(db_path):
        con = sqlite3.connect(db_path)
        for b, c, m in con.execute("SELECT book_number, chapter, MAX(verse) FROM verses GROUP BY 1, 2"):
            mv[(int(b), int(c))] = int(m)
        con.close()
    else:
        kjv_zip = os.path.join(MOD_DIR, "KJV.zip")
        if os.path.exists(kjv_zip):
            import tempfile
            with zipfile.ZipFile(kjv_zip) as zf, tempfile.TemporaryDirectory() as td:
                sn = [n for n in zf.namelist() if n.endswith(".SQLite3") and "commentaries" not in n][0]
                con = sqlite3.connect(zf.extract(sn, td))
                for b, c, m in con.execute("SELECT book_number, chapter, MAX(verse) FROM verses GROUP BY 1, 2"):
                    mv[(int(b), int(c))] = int(m)
                con.close()
    _MAX_VERSES_CACHE = mv
    return mv


def parse_roman_or_int(s):
    if s.isdigit():
        return int(s)
    if not re.fullmatch(r"[IVXLCDM]+", s, re.I):
        return 0
    total, prev = 0, 0
    for ch in reversed(s.upper()):
        val = ROMAN_MAP.get(ch, 0)
        total += -val if val < prev else val
        prev = val
    return total


# Sort longest alias first so '1 Corinthians' matches before '1 Cor'
_ALIAS_ALT = "|".join(re.escape(k) for k in sorted(BOOK_ALIASES.keys(), key=len, reverse=True))
# Matches e.g.: Gen. 1:1, Psal. 33.9, 1 Cor. 15:3-4, John 13, 16, 2 Pet. iii. 5, Rom. i. 19
SCRIPTURE_REF_RE = re.compile(
    rf"\b(?P<book>{_ALIAS_ALT})\.?\s+"
    rf"(?:"
    rf"(?P<ch_a>\d+)\s*(?:[:.]|,\s*)\s*(?P<v1_a>\d+)(?:\s*[-–—]\s*(?P<v2_a>\d+))?"
    rf"|"
    rf"(?P<ch_r>[ivxlc]+)\.\s*(?P<v1_r>\d+)(?:\s*[-–—]\s*(?P<v2_r>\d+))?"
    rf")\b"
)
_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")


def link_scripture_refs(html_str, hebrew_psalms=False):
    """Turn Bible references in text nodes into native MyBible B: hyperlinks.

    hebrew_psalms: the text cites titled Psalms by Hebrew verse, so links are moved to the KJV verse.
    """
    parts = _TAG_SPLIT_RE.split(html_str)
    in_anchor = False
    out = []
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            low = part.lower()
            if low.startswith("<a ") or low == "<a>":
                in_anchor = True
            elif low.startswith("</a"):
                in_anchor = False
            out.append(part)
            continue
        if in_anchor:
            out.append(part)
            continue

        def _repl(m):
            bnum = BOOK_ALIASES.get(m.group("book"))
            if not bnum:
                return m.group(0)
            if m.group("ch_a"):
                ch = int(m.group("ch_a"))
                v1 = int(m.group("v1_a"))
                v2 = int(m.group("v2_a")) if m.group("v2_a") else None
            else:
                ch = parse_roman_or_int(m.group("ch_r"))
                v1 = int(m.group("v1_r"))
                v2 = int(m.group("v2_r")) if m.group("v2_r") else None
            if ch < 1 or ch > MAX_CHAPS[bnum]:
                return m.group(0)
            max_v = get_max_verses().get((bnum, ch), 176)
            if hebrew_psalms and bnum == 230 and v1 > 0:
                shift = build_xref.HEBREW_PSALM_SHIFT.get(ch, 0)
                v1 = max(1, v1 - shift)
                v2 = v2 and v2 - shift
            if v1 < 1 or v1 > max_v:
                return m.group(0)
            if v2 is not None and v1 < v2 <= max_v:
                target = f"B:{bnum} {ch}:{v1}-{v2}"
            else:
                target = f"B:{bnum} {ch}:{v1}"
            return f"<a href='{target}'>{m.group(0)}</a>"

        out.append(SCRIPTURE_REF_RE.sub(_repl, part))
    return "".join(out)


_GREEK_HEB_RE = re.compile(
    r"([\u0370-\u03FF\u1F00-\u1FFF]+|[\u0590-\u05FF]+|[\u0600-\u06FF]+|[\u0700-\u074F]+|[\u1200-\u137F]+)"
)
_ABBREV_END_RE = re.compile(
    r"(?:\b(?:Gen|Exod|Exo|Lev|Levit|Num|Numb|Deut|Deu|Josh|Judg|Jud|Sam|Kin|King|Kings|"
    r"Chr|Chron|Neh|Nehem|Est|Esth|Ps|Psa|Psal|Prov|Pro|Eccl|Eccles|Cant|Isa|Isai|Esa|Jer|Jerem|"
    r"Lam|Ezek|Eze|Dan|Hos|Obad|Jon|Mic|Nah|Hab|Zeph|Hag|Zech|Zach|Mal|Mat|Matt|Matth|Mar|Luk|"
    r"Joh|Act|Rom|Cor|Corinth|Gal|Eph|Ephes|Phil|Col|Thes|Thess|Tim|Tit|Phlm|Philem|Heb|Hebr|"
    r"Jam|Jas|Pet|Rev|Revel|Apoc|ch|chap|chaps|ver|vers|vs|v|vv|St|Dr|Mr|Mrs|Ms|viz|etc|cf|"
    r"lib|cap|fol|tom|vol|vols|p|pp|ed|tr|Fr|Lat|Gr|Gk|Sept|LXX|Chald|Syr|Arab|MSS|MS|No|"
    r"A\.D|B\.C|i\.e|e\.g|[A-Z])\.)$",
    re.I,
)


def style_lang_and_orig(html_str):
    """Color linguistic labels (Heb., Greek:, Gr.) and Greek/Hebrew Unicode words in purple."""
    parts = _TAG_SPLIT_RE.split(html_str)
    skip_stack = []
    out = []
    label_pat = re.compile(r"\b(Heb\.|Greek:|Gr\.)")
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            low = part.lower()
            if low.startswith(("<a ", "<a>")):
                skip_stack.append("a")
            elif low.startswith("<font "):
                skip_stack.append("font")
            elif low.startswith(("<span class='heb'", "<span class='grk'", "<span class='lang'", '<span class="heb"', '<span class="grk"', '<span class="lang"')):
                skip_stack.append("span")
            elif low.startswith("</a") and skip_stack and skip_stack[-1] == "a":
                skip_stack.pop()
            elif low.startswith("</font") and skip_stack and skip_stack[-1] == "font":
                skip_stack.pop()
            elif low.startswith("</span") and skip_stack and skip_stack[-1] == "span":
                skip_stack.pop()
            out.append(part)
        elif skip_stack:
            out.append(part)
        else:
            s = label_pat.sub(r"<span class='lang'><font color='%COLOR_PURPLE%'>\1</font></span>", part)
            s = _GREEK_HEB_RE.sub(r"<font color='%COLOR_PURPLE%'>\1</font>", s)
            out.append(s)
    return "".join(out)


def _split_chunk_tokens(inner_html, split_pat, target, check_abbrev=True):
    """Split an HTML paragraph body at top-level regex matches (and text-node ends before inline tags)."""
    tokens = _TAG_SPLIT_RE.split(inner_html)
    chunks = []
    cur = []
    cur_plain = 0
    depth = 0
    void_tags = {"br", "hr", "img"}
    non_empty = [t for t in tokens if t]

    for idx, tok in enumerate(non_empty):
        if tok.startswith("<"):
            cur.append(tok)
            m_open = re.match(r"^<([a-zA-Z0-9]+)(?:\s[^>]*)?>$", tok)
            m_close = re.match(r"^</([a-zA-Z0-9]+)\s*>$", tok)
            if m_open and m_open.group(1).lower() not in void_tags:
                depth += 1
            elif m_close and depth > 0:
                depth -= 1
            continue

        if depth > 0:
            cur.append(tok)
            cur_plain += len(tok)
            continue

        pos = 0
        for m in split_pat.finditer(tok):
            seg = tok[pos : m.end(1)]
            before_space = "".join(cur) + seg
            plain_so_far = cur_plain + len(seg)
            if plain_so_far >= target and (
                not check_abbrev or not _ABBREV_END_RE.search(re.sub(r"<[^>]+>", "", before_space).strip())
            ):
                cur.append(seg)
                chunks.append("".join(cur).strip())
                cur = []
                cur_plain = 0
                pos = m.end()
        rem = tok[pos:]
        if rem:
            cur.append(rem)
            cur_plain += len(rem)
            # Also allow splitting when text node ends a sentence right before an opening inline tag
            if (
                check_abbrev
                and cur_plain >= target
                and idx + 1 < len(non_empty)
                and non_empty[idx + 1].startswith("<")
                and not non_empty[idx + 1].startswith("</")
                and re.search(r"[.!?][\"”’\)\]]*\s+$", rem)
            ):
                plain_before = re.sub(r"<[^>]+>", "", "".join(cur)).strip()
                if not _ABBREV_END_RE.search(plain_before):
                    chunks.append("".join(cur).strip())
                    cur = []
                    cur_plain = 0

    tail = "".join(cur).strip()
    if tail:
        if chunks and len(re.sub(r"<[^>]+>", "", tail)) < 140:
            chunks[-1] = chunks[-1] + " " + tail
        else:
            chunks.append(tail)
    return chunks


_SENT_SPLIT_RE = re.compile(r"([.!?][\"”’\)\]]*)\s+(?=[A-Z0-9“\"(\[‘'])")
_CLAUSE_SPLIT_RE = re.compile(r"([;:][\"”’\)\]]*)\s+")


def split_long_para_html(p_open_tag, inner_html, threshold=850, target=600):
    """Break overly long <p> blocks at safe top-level sentence/clause boundaries for mobile readability."""
    plain_total = len(re.sub(r"<[^>]+>", "", inner_html))
    if plain_total <= threshold:
        return f"{p_open_tag}{inner_html}</p>"

    chunks = _split_chunk_tokens(inner_html, _SENT_SPLIT_RE, target, check_abbrev=True)
    # Fallback pass for 17th-c marathon semicolon/colon sentences > 2000 plain chars
    final_chunks = []
    for c in chunks:
        if len(re.sub(r"<[^>]+>", "", c)) > 2000:
            sub = _split_chunk_tokens(c, _CLAUSE_SPLIT_RE, 900, check_abbrev=False)
            final_chunks.extend(sub if len(sub) > 1 else [c])
        else:
            final_chunks.append(c)

    if len(final_chunks) <= 1:
        return f"{p_open_tag}{inner_html}</p>"

    res = [f"{p_open_tag}{final_chunks[0]}</p>"]
    for c in final_chunks[1:]:
        res.append(f"<p>{c}</p>")
    return "".join(res)


_CTRL_STRIP_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufeff]")
_EMPTY_INLINE_RE = re.compile(r"<(i|b|em|strong|font|span)\b[^>]*>\s*</\1>", re.I)


def postprocess_article(html_str):
    """Apply cleanup, purple Greek/Hebrew coloring, and mobile paragraph chunking to a finished article."""
    html_str = _CTRL_STRIP_RE.sub("", html_str).replace("\t", " ")
    if any("\uFB1D" <= ch <= "\uFB4F" for ch in html_str):
        import unicodedata
        html_str = "".join(
            unicodedata.normalize("NFKC", ch) if "\uFB1D" <= ch <= "\uFB4F" else ch
            for ch in html_str
        )
    # Remove empty inline tags (e.g. <i> </i>, <em></em>, empty <font>) and empty <p></p>
    for _ in range(3):
        nxt = _EMPTY_INLINE_RE.sub(" ", html_str)
        if nxt == html_str:
            break
        html_str = nxt
    html_str = re.sub(r"<p(?:\s+class='entry')?>\s*</p>", "", html_str)
    html_str = style_lang_and_orig(html_str)
    # Chunk long <p> / <p class='entry'> blocks outside <div class='footnotes'>
    fn_idx = html_str.find("<div class='footnotes'>")
    body = html_str[:fn_idx] if fn_idx != -1 else html_str
    fn_tail = html_str[fn_idx:] if fn_idx != -1 else ""
    body = re.sub(
        r"(<p(?:\s+class='entry')?>)(.*?)</p>",
        lambda m: split_long_para_html(m.group(1), m.group(2)),
        body,
        flags=re.S,
    )
    return body + fn_tail


def style_lang_labels(html_str):
    """Backward-compatible alias; coloring now runs uniformly in postprocess_article."""
    return html_str


def fetch_cached(url, filename):
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, filename)
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            with open(path, "wb") as f:
                f.write(r.read())
    return path


def load_si_rows(code):
    zip_path = fetch_cached(
        f"https://www.sermonindex.net/modules/mybible/SI-{code}.commentaries.zip",
        f"SI-{code}.commentaries.zip",
    )
    db_path = os.path.join(CACHE_DIR, f"SI-{code}.sqlite3")
    if not os.path.exists(db_path):
        with zipfile.ZipFile(zip_path) as zf:
            db_name = [n for n in zf.namelist() if n.endswith(".SQLite3")][0]
            with open(db_path, "wb") as f:
                f.write(zf.read(db_name))
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT book_number, chapter_number_from, verse_number_from, "
        "chapter_number_to, verse_number_to, text "
        "FROM commentaries ORDER BY book_number, chapter_number_from, verse_number_from"
    ).fetchall()
    con.close()
    return rows


def clean_html(text):
    text = re.sub(r"<p>\s*!\[[^\]]*\]\([^)]*\)\s*</p>", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = text.replace("〈◊〉", "[…]")
    text = text.replace("&amp;amp;", "&amp;")
    text = text.replace("&lt;&gt;od", "God")
    text = re.sub(r"<p>\s*</p>", "", text)
    return text.strip()


def normalize_small_caps_start(text):
    """Fix 17th/19th-c drop-cap opening words like 'THESE verses' or 'THat walketh'."""
    keep_upper = {"GOD", "LORD", "CHRIST", "JESUS", "PAUL", "JEHOVAH", "SPIRIT", "I", "O"}

    def _fix_word(m):
        w = m.group(1)
        if w in keep_upper:
            return m.group(0)
        return w[0] + w[1:].lower() + m.group(2)

    # 'THat walketh' -> 'That walketh'
    text = re.sub(r"^([A-Z]{2})([a-z])", lambda m: m.group(1)[0] + m.group(1)[1].lower() + m.group(2), text)
    # 'THESE verses' / 'THE Gospel' -> 'These verses' / 'The Gospel'
    text = re.sub(r"^([A-Z]{2,})(\s+[A-Za-z][a-z])", _fix_word, text)
    # 'JOHN, after' -> 'John, after'
    text = re.sub(r"^([A-Z]{2,})(,\s+[a-z])", _fix_word, text)
    return text


def expand_ranges_with_fragments(rows):
    """Expand multi-verse passage rows (v1 < v2) into per-verse rows backed by content_fragments.

    Ensures MyBible shows the commentary on every individual verse (inline links & Verse mode)
    without duplicating passage text in the SQLite file.
    """
    fragments = OrderedDict()
    out_rows = []
    mv = get_max_verses()
    for b, c1, v1, c2, v2, _is_prec, txt in rows:
        if c1 > 0 and c1 == c2:
            max_v = mv.get((b, c1), 176)
            if v1 > max_v:
                v1 = max_v
            if v2 > max_v:
                v2 = max_v
        if v1 > 0 and c1 == c2 and v2 > v1 and (v2 - v1) <= 176:
            fid = f"p_{b}_{c1}_{v1}_{v2}"
            range_label = f"{NUM_TO_SHORT[b]} {c1}:{v1}–{v2}"
            frag_html = f"<p><b><font color='%COLOR_RED%'>{range_label}</font></b></p>" + txt
            fragments[fid] = frag_html
            inc = f"<!-- INCLUDE({fid}) TEXTUAL(true) -->"
            for v in range(v1, v2 + 1):
                out_rows.append((b, c1, v, c1, v, 0, inc))
        else:
            out_rows.append((b, c1, v1, c2, v2, 0, txt))
    return out_rows, fragments


def write_module(abbr, description, detailed_info, origin, rows, html_style=DEFAULT_HTML_STYLE, fragments=None):
    os.makedirs(MOD_DIR, exist_ok=True)
    db_name = f"{abbr}.commentaries.SQLite3"
    zip_name = f"{abbr}.commentaries.zip"
    db_path = os.path.join(CACHE_DIR, db_name)
    zip_path = os.path.join(MOD_DIR, zip_name)

    if os.path.exists(db_path):
        os.remove(db_path)

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute("CREATE TABLE info (name TEXT, value TEXT)")
    cur.execute("CREATE TABLE books (book_number NUMERIC, short_name TEXT)")
    cur.execute(
        "CREATE TABLE commentaries ("
        "book_number NUMERIC, "
        "chapter_number_from NUMERIC, "
        "verse_number_from NUMERIC, "
        "chapter_number_to NUMERIC, "
        "verse_number_to NUMERIC, "
        "is_preceding NUMERIC, "
        "text TEXT)"
    )

    info_items = [
        ("language", "en"),
        ("description", description),
        ("detailed_info", detailed_info),
        ("origin", origin),
        (
            "history_of_changes",
            f"({UPDATE_DATE}) Fixed per-verse lookup on passage commentaries and unified paragraph margins.\n"
            f"({UPDATE_DATE}) Initial release.",
        ),
        ("is_footnotes", "false"),
        ("html_style", html_style),
    ]
    cur.executemany("INSERT INTO info (name, value) VALUES (?, ?)", info_items)

    present_books = sorted({r[0] for r in rows if r[0] in NUM_TO_SHORT})
    cur.executemany(
        "INSERT INTO books (book_number, short_name) VALUES (?, ?)",
        [(b, NUM_TO_SHORT[b]) for b in present_books],
    )

    if fragments:
        # Include both 'fragment' (official MyBible spec) and 'text' (workaround for MyBible MP 6.1.2
        # querying 'SELECT id, text FROM content_fragments') so modules work on classic MyBible & MP.
        cur.execute("CREATE TABLE content_fragments (id TEXT, fragment TEXT, text TEXT)")
        cur.executemany(
            "INSERT INTO content_fragments (id, fragment, text) VALUES (?, ?, ?)",
            [
                (fid, processed, processed)
                for fid, fhtml in fragments.items()
                for processed in (postprocess_article(fhtml),)
            ],
        )
        cur.execute("CREATE UNIQUE INDEX content_fragments_index ON content_fragments (id)")

    rows_sorted = sorted(rows, key=lambda r: (r[0], r[1], r[2], r[3], r[4]))
    rows_processed = [
        (b, c1, v1, c2, v2, is_prec, txt if txt.startswith("<!-- INCLUDE(") else postprocess_article(txt))
        for (b, c1, v1, c2, v2, is_prec, txt) in rows_sorted
    ]
    cur.executemany(
        "INSERT INTO commentaries "
        "(book_number, chapter_number_from, verse_number_from, "
        "chapter_number_to, verse_number_to, is_preceding, text) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows_processed,
    )
    cur.execute(
        "CREATE INDEX commentaries_index ON commentaries "
        "(book_number, chapter_number_from, verse_number_from)"
    )
    con.commit()
    cur.execute("VACUUM")
    con.close()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=db_name)

    size_kb = os.path.getsize(zip_path) / 1024
    print(f"Built {zip_name}: {len(rows_sorted)} entries, {len(present_books)} books, {size_kb:.1f} KB")
    return {
        "download_url": f"{BASE_RAW}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": UPDATE_DATE,
        "update_info": f"({UPDATE_DATE}) Improved typography, lemma headers, and tappable Bible cross-reference links",
    }


def format_hodge_html(raw_html):
    cleaned = clean_html(raw_html)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    footnotes = []
    for idx, p in enumerate(paras):
        p = p.strip()
        if not p:
            continue
        plain = re.sub(r"<[^>]+>", "", p).strip()
        if plain.startswith("* "):
            footnotes.append(f"<p>{p}</p>")
            continue
        if len(plain) <= 180 and plain.isupper() and any(c.isalpha() for c in plain):
            out.append(fmt_heading(plain.rstrip(".").title()))
            continue
        if idx == 0:
            m_dash = re.match(r"^([^<]{3,160}?)\.?[—–-]{1,2}\s*(.+)$", p, re.S)
            if m_dash:
                out.append(f"<p class='entry'>{fmt_lemma(m_dash.group(1).strip())} — {m_dash.group(2).strip()}</p>")
                continue
            m_sent = re.match(r"^([^<]{3,140}?\.)\s+([A-Z].+)$", p, re.S)
            if m_sent and len(m_sent.group(1)) <= 120:
                out.append(f"<p class='entry'>{fmt_lemma(m_sent.group(1).rstrip('.'))} — {m_sent.group(2).strip()}</p>")
                continue
        out.append(f"<p>{p}</p>")
    if footnotes:
        out.append(f"<div class='footnotes'>{''.join(footnotes)}</div>")
    return link_scripture_refs("".join(out))


def build_hodge():
    raw = load_si_rows("HODGE")
    rows = []
    for b, c1, v1, c2, v2, txt in raw:
        formatted = format_hodge_html(txt)
        if not formatted:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))
    return write_module(
        abbr="Hodge-c",
        description="Charles Hodge — Commentaries on Romans, 1 Corinthians & Ephesians",
        detailed_info=(
            "<h2>Commentaries on Romans, 1 Corinthians, and Ephesians</h2>"
            "<p><b>Charles Hodge</b> (1797–1878), Princeton Theological Seminary.</p>"
            "<p>Classic Princeton Reformed exegetical commentaries (1856–1864) covering "
            "Romans (16 chapters), 1 Corinthians (16 chapters), and Ephesians (6 chapters).</p>"
            "<p>Public domain. Formatted for MyBible with styled verse lemmas, section headers, "
            "and tappable Scripture cross-references.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Built from public-domain texts of Charles Hodge (1856–1864) "
            "via SermonIndex public-domain archive (https://www.sermonindex.net/commentary/hodge/)."
        ),
        rows=rows,
    )


def format_ryle_html(raw_html):
    raw_html = (
        raw_html.replace("\ufeff", "")
        .replace("pr\ufffdtorium", "prætorium")
        .replace("Ζnon", "Ænon")
        .replace("Judζa", "Judæa")
        .replace("Cζsar", "Cæsar")
    )
    cleaned = clean_html(raw_html)
    cleaned = re.sub(
        r"<p>\((?:The Preface to this Volume|Mr\. Ryle's Preface|Note: Scroll down)[^<]*</p>",
        "",
        cleaned,
    ).strip()
    if not cleaned:
        return ""
    paras = re.findall(r"<(p|h4)>(.*?)</\1>", cleaned, re.S)
    if not paras:
        return link_scripture_refs(cleaned)
    out = []
    first_p = True
    for tag, body in paras:
        body = body.strip()
        if not body:
            continue
        if tag == "h4":
            out.append(fmt_heading(body))
            continue
        plain = re.sub(r"<[^>]+>", "", body).strip()
        if re.fullmatch(r"NOTES\.?(?:\s+[A-Z0-9.,\s:-]+)?", plain, re.I) and len(plain) <= 60:
            out.append(f"<hr>{fmt_heading(plain.rstrip('.').title())}")
            continue
        if first_p:
            body = normalize_small_caps_start(body)
            first_p = False
        # Style Ryle's bracketed textual notes like "[In the beginning.] ..."
        m_note = re.match(r"^\[([^\]]{2,100})\]\.?\s*(.+)$", body, re.S)
        if m_note:
            lemma = m_note.group(1).strip().rstrip(".")
            rest = m_note.group(2).strip()
            out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {rest}</p>")
            continue
        out.append(f"<p>{body}</p>")
    return link_scripture_refs("".join(out))


def build_ryle():
    mat_path = fetch_cached(
        "https://raw.githubusercontent.com/jdegreef/logia/main/library/comments/ryle-matthew/MAT.json",
        "logia_ryle_MAT.json",
    )
    mat_data = json.load(open(mat_path, encoding="utf-8"))
    grouped = OrderedDict()
    for e in mat_data["entries"]:
        key = (e["start"], e["end"])
        grouped.setdefault(key, []).append(e)

    rows = []
    for (start, end), items in grouped.items():
        _, c1, v1 = start.split(".")
        _, c2, v2 = end.split(".")
        c1, v1, c2, v2 = int(c1), int(v1), int(c2), int(v2)
        parts = []
        for it in items:
            if it.get("heading"):
                parts.append(f"<h4>{html.escape(it['heading'])}</h4>")
            for para in it["text"].split("\n\n"):
                para = para.strip()
                if para:
                    parts.append(f"<p>{html.escape(para)}</p>")
        formatted = format_ryle_html("".join(parts))
        is_prec = 1 if (c2 > c1 or v2 > v1) else 0
        rows.append((470, c1, v1, c2, v2, is_prec, formatted))

    for b, c1, v1, c2, v2, txt in load_si_rows("RYLE"):
        if b == 470:
            continue
        formatted = format_ryle_html(txt)
        if not formatted:
            continue
        is_prec = 1 if (c2 > c1 or v2 > v1) else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))

    expanded_rows, fragments = expand_ranges_with_fragments(rows)
    return write_module(
        abbr="Ryle-c",
        description="J.C. Ryle — Expository Thoughts on the Gospels",
        detailed_info=(
            "<h2>Expository Thoughts on the Gospels</h2>"
            "<p><b>J. C. Ryle</b> (1816–1900), Bishop of Liverpool.</p>"
            "<p>Complete four-Gospel devotional and expository Reformed commentary (1856–1873) "
            "covering all 89 chapters of Matthew, Mark, Luke, and John.</p>"
            "<p>Public domain. Matthew sourced from Logia/CCEL (all 28 chapters); "
            "Mark, Luke, and John from public-domain editions. Formatted with clean section "
            "dividers and tappable Scripture cross-references.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1856–1873). Matthew from https://github.com/jdegreef/logia "
            "(CC0 data / CCEL PD text); Mark, Luke, John from https://www.sermonindex.net/commentary/ryle-expository-thoughts/."
        ),
        rows=expanded_rows,
        fragments=fragments,
    )


BERITH_BOOKS = [
    (10, "genesis", ["genesis"], 50),
    (20, "exodus", ["exodus"], 40),
    (30, "leviticus", ["leviticus"], 27),
    (40, "numbers", ["numbers"], 36),
    (50, "deuteronomy", ["deuteronomy"], 34),
    (60, "joshua", ["joshua"], 24),
    (70, "judges", ["judges"], 21),
    (80, "ruth", ["ruth"], 4),
    (90, "1-samuel", ["1-samuel"], 31),
    (100, "2-samuel", ["2-samuel"], 24),
    (110, "1-kings", ["1-kings"], 22),
    (120, "2-kings", ["2-kings"], 25),
    (130, "1-chronicles", ["1-chronicles"], 29),
    (140, "2-chronicles", ["2-chronicles"], 36),
    (150, "ezra", ["ezra"], 10),
    (160, "nehemiah", ["nehemiah"], 13),
    (190, "esther", ["esther"], 10),
    (220, "job", ["job-1-19", "job-20-42"], 42),
    (230, "psalms", ["psalms-1-36", "psalms-37-72", "psalms-73-150"], 150),
    (240, "proverbs", ["proverbs"], 31),
    (250, "ecclesiastes", ["ecclesiastes"], 12),
    (260, "song-of-solomon", ["song-of-solomon"], 8),
    (290, "isaiah", ["isaiah-1-12", "isaiah-13-28", "isaiah-29-49", "isaiah-50-66"], 66),
    (300, "jeremiah", ["jeremiah-1-20", "jeremiah-21-52"], 52),
    (310, "lamentations", ["lamentations"], 5),
    (330, "ezekiel", ["ezekiel"], 48),
    (340, "daniel", ["daniel"], 12),
    (350, "hosea", ["hosea"], 14),
    (360, "joel", ["joel"], 3),
    (370, "amos", ["amos"], 9),
    (380, "obadiah", ["obadiah"], 1),
    (390, "jonah", ["jonah"], 4),
    (400, "micah", ["micah"], 7),
    (410, "nahum", ["nahum"], 3),
    (420, "habakkuk", ["habakkuk"], 3),
    (430, "zephaniah", ["zephaniah"], 3),
    (440, "haggai", ["haggai"], 2),
    (450, "zechariah", ["zechariah"], 14),
    (460, "malachi", ["malachi"], 4),
    (470, "matthew", ["matthew"], 28),
    (480, "mark", ["mark"], 16),
    (490, "luke", ["luke"], 24),
    (500, "john", ["john"], 21),
    (510, "acts", ["acts"], 28),
    (520, "romans", ["romans"], 16),
    (530, "1-corinthians", ["1-corinthians"], 16),
    (540, "2-corinthians", ["2-corinthians"], 13),
    (550, "galatians", ["galatians"], 6),
    (560, "ephesians", ["ephesians"], 6),
    (570, "philippians", ["philippians"], 4),
    (580, "colossians", ["colossians"], 4),
    (590, "1-thessalonians", ["1-thessalonians"], 5),
    (600, "2-thessalonians", ["2-thessalonians"], 3),
    (610, "1-timothy", ["1-timothy"], 6),
    (620, "2-timothy", ["2-timothy"], 4),
    (630, "titus", ["titus"], 3),
    (640, "philemon", ["philemon"], 1),
    (650, "hebrews", ["hebrews"], 13),
    (660, "james", ["james"], 5),
    (670, "1-peter", ["1-peter"], 5),
    (680, "2-peter", ["2-peter"], 3),
    (690, "1-john", ["1-john"], 5),
    (700, "2-john", ["2-john"], 1),
    (710, "3-john", ["3-john"], 1),
    (720, "jude", ["jude"], 1),
    (730, "revelation", ["revelation"], 22),
]

CHAP_RE = re.compile(r"^(?:CHAPTER|CHAP\.?|PSALM|PS\.?)\s+([0-9]+|[IVXLCDM]+)\b\.?$", re.I)
V_WORD_RE = re.compile(r"^(?:Verse|Verses|Vers\.?|Ver\.?|V\.?)\s*(\d+)(?:\s*[-–—,]\s*(\d+))?\.?\s+", re.I)
V_CH_RE = re.compile(r"^(\d+):(\d+)(?:\s*[-–—,]\s*(\d+))?\.?\s+")
V_NUM_RE = re.compile(r"^(\d+)(?:\s*[-–—]\s*(\d+))?\.\s+(?=\{)")
PAGE_NAV_RE = re.compile(r"^(?:Job|Psalms|Isaiah|Jeremiah)\s+\d+\s*[-–—]\s*\d+$", re.I)

# Matches leading {lemma} in Berith Press HTML (with arbitrary inline <em>/<i>/<strong>/<b> around/inside braces)
BERITH_LEMMA_RE = re.compile(
    r"^(?:<(?:em|i|strong|b)>\s*)*\{(?P<lemma>[^}]{1,450})\}(?:\s*</(?:em|i|strong|b)>)*[.,;:]?\s*(?P<rest>.*)$",
    re.S,
)


class BerithBlockParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_main = False
        self.blocks = []
        self.cur_tag = None
        self.cur_buf = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag == "main":
            self.in_main = True
            return
        if not self.in_main:
            return
        attr_dict = dict(attrs)
        cls = attr_dict.get("class", "")
        if tag in ("script", "style", "nav", "button") or "sqs-block-button" in cls:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in ("h1", "h2", "h3", "h4", "p", "li"):
            if self.cur_tag:
                self.blocks.append((self.cur_tag, "".join(self.cur_buf).strip()))
            self.cur_tag = tag
            self.cur_buf = []
        elif self.cur_tag and tag in ("em", "i", "strong", "b", "sup", "sub", "br"):
            self.cur_buf.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag == "main":
            self.in_main = False
        if not self.in_main:
            return
        if tag in ("script", "style", "nav", "button"):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            if tag == "div":
                self.skip = max(0, self.skip - 1)
            return
        if tag == self.cur_tag:
            self.blocks.append((self.cur_tag, "".join(self.cur_buf).strip()))
            self.cur_tag = None
            self.cur_buf = []
        elif self.cur_tag and tag in ("em", "i", "strong", "b", "sup", "sub"):
            self.cur_buf.append(f"</{tag}>")

    def handle_data(self, data):
        if self.in_main and not self.skip and self.cur_tag:
            self.cur_buf.append(html.escape(data))


def match_berith_verse(plain, cur_c):
    m = V_WORD_RE.match(plain)
    if m:
        v1 = int(m.group(1))
        v2 = int(m.group(2)) if m.group(2) and int(m.group(2)) >= v1 else v1
        return v1, v2, m.group(0)
    m = V_CH_RE.match(plain)
    if m and int(m.group(1)) == cur_c:
        v1 = int(m.group(2))
        v2 = int(m.group(3)) if m.group(3) and int(m.group(3)) >= v1 else v1
        return v1, v2, m.group(0)
    m = V_NUM_RE.match(plain)
    if m:
        v1 = int(m.group(1))
        v2 = int(m.group(2)) if m.group(2) and int(m.group(2)) >= v1 else v1
        return v1, v2, m.group(0)
    return None


def strip_leading_prefix_html(bhtml, prefix_plain):
    """Remove leading verse prefix (e.g. 'Vers. <strong>1</strong>. ') from block HTML."""
    tokens = "".join(
        r"(?:\s|<[^>]+>)*" + re.escape(ch) if not ch.isspace() else r"(?:\s|<[^>]+>)+"
        for ch in prefix_plain.strip()
    )
    pat = re.compile(r"^" + tokens + r"(?:\s|</(?:strong|b|em|i)>)*", re.I)
    stripped = pat.sub("", bhtml, count=1).strip()
    return stripped or bhtml


def balance_inline_tags(frag):
    """Ensure inline formatting tags inside a paragraph are strictly balanced."""
    inline_tags = {"em", "i", "b", "strong", "sup", "sub", "span"}
    stack = []
    out = []
    for tok in _TAG_SPLIT_RE.split(frag):
        if not tok:
            continue
        if tok.startswith("<"):
            m_open = re.match(r"^<([a-zA-Z0-9]+)(?:\s[^>]*)?>$", tok)
            m_close = re.match(r"^</([a-zA-Z0-9]+)\s*>$", tok)
            if m_open and m_open.group(1).lower() in inline_tags:
                stack.append(m_open.group(1).lower())
                out.append(tok)
            elif m_close and m_close.group(1).lower() in inline_tags:
                t = m_close.group(1).lower()
                if t in stack:
                    while stack and stack[-1] != t:
                        out.append(f"</{stack.pop()}>")
                    if stack:
                        stack.pop()
                        out.append(f"</{t}>")
                # else: drop orphan closing tag
            else:
                out.append(tok)
        else:
            out.append(tok)
    while stack:
        out.append(f"</{stack.pop()}>")
    return "".join(out)


_MID_BERITH_LEMMA_RE = re.compile(r"\s+(?=(?:<(?:em|i|strong|b)>\s*)*\{[^}]{1,200}\})")


def format_berith_para(bhtml):
    """Turn leading and inline '{phrase}' lemmas into styled green lemma entries and link refs."""
    bhtml = re.sub(r"<(/?)strong>", r"<\1b>", bhtml, flags=re.I)
    segs = _MID_BERITH_LEMMA_RE.split(bhtml.strip())
    rendered = []
    for seg in segs:
        seg = seg.strip()
        if not seg:
            continue
        m = BERITH_LEMMA_RE.match(seg)
        if m:
            lemma_plain = re.sub(r"<[^>]+>", "", m.group("lemma")).strip()
            rest = balance_inline_tags(m.group("rest").strip())
            if rest:
                rendered.append(f"<p class='entry'>{fmt_lemma(lemma_plain)} — {rest}</p>")
            else:
                rendered.append(f"<p class='entry'>{fmt_lemma(lemma_plain)}</p>")
        else:
            bal = balance_inline_tags(seg)
            if re.sub(r"<[^>]+>", "", bal).strip():
                rendered.append(f"<p>{bal}</p>")
    return link_scripture_refs("".join(rendered))


def build_english_annotations_1657():
    berith_cache = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/berith_cache"
    os.makedirs(berith_cache, exist_ok=True)
    all_slugs = [slug for _, _, slugs, _ in BERITH_BOOKS for slug in slugs]

    def fetch_page(slug):
        p = os.path.join(berith_cache, f"{slug}.html")
        if not os.path.exists(p) or os.path.getsize(p) < 5000:
            req = urllib.request.Request(
                f"https://www.berithpress.com/{slug}", headers={"User-Agent": "Mozilla/5.0"}
            )
            data = urllib.request.urlopen(req, timeout=45).read().decode("utf-8", errors="replace")
            with open(p, "w", encoding="utf-8") as f:
                f.write(data)
        return slug, open(p, encoding="utf-8").read()

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        pages_html = dict(ex.map(fetch_page, all_slugs))

    rows = []
    for book_num, book_slug, slugs, exp_chaps in BERITH_BOOKS:
        cur_c = 0
        book_intro = []
        chap_intro = []
        cur_v = None
        cur_v_parts = []
        verse_buckets = OrderedDict()

        def flush_verse():
            nonlocal cur_v, cur_v_parts
            if cur_v is not None and cur_v_parts:
                key = (cur_c, cur_v[0], cur_v[1])
                verse_buckets.setdefault(key, []).extend(cur_v_parts)
            cur_v = None
            cur_v_parts = []

        def flush_chap_intro():
            nonlocal chap_intro
            if cur_c > 0 and chap_intro:
                key = (cur_c, 0, 0)
                verse_buckets.setdefault(key, []).extend(chap_intro)
            chap_intro = []

        for idx, slug in enumerate(slugs):
            parser = BerithBlockParser()
            parser.feed(pages_html[slug])
            for tag, bhtml in parser.blocks:
                plain = re.sub(r"<[^>]+>", "", html.unescape(bhtml)).replace("\xa0", " ").strip()
                if not plain or PAGE_NAV_RE.match(plain):
                    continue
                if tag == "h1" and cur_c == 0 and idx == 0 and plain.lower().replace(" ", "-") == book_slug:
                    continue
                mc = CHAP_RE.match(plain)
                if mc:
                    flush_verse()
                    flush_chap_intro()
                    cur_c = parse_roman_or_int(mc.group(1))
                    continue
                if exp_chaps == 1 and cur_c == 0 and match_berith_verse(plain, 1):
                    cur_c = 1

                if cur_c == 0:
                    if tag in ("h1", "h2", "h3", "h4"):
                        book_intro.append(fmt_heading(plain))
                    else:
                        book_intro.append(format_berith_para(bhtml))
                else:
                    mv = match_berith_verse(plain, cur_c)
                    if mv:
                        flush_verse()
                        flush_chap_intro()
                        v1, v2, prefix = mv
                        cur_v = (v1, v2)
                        body = strip_leading_prefix_html(bhtml, prefix)
                        cur_v_parts.append(format_berith_para(body))
                    elif cur_v is not None:
                        if tag in ("h1", "h2", "h3", "h4"):
                            cur_v_parts.append(fmt_heading(plain))
                        else:
                            cur_v_parts.append(format_berith_para(bhtml))
                    else:
                        if tag in ("h1", "h2", "h3", "h4"):
                            chap_intro.append(fmt_heading(plain))
                        else:
                            chap_intro.append(format_berith_para(bhtml))

        flush_verse()
        flush_chap_intro()

        if book_intro:
            rows.append((book_num, 0, 0, 0, 0, 1, "".join(book_intro)))
        # Fix 4 upstream verse-number typos in Berith Press OCR (Num 2:43->34, Ps 130:28->8, Isa 44:38->28, Isa 48:28->21)
        _berith_vfix = {(40, 2, 43): 34, (230, 130, 28): 8, (290, 44, 38): 28, (290, 48, 28): 21}
        merged_buckets = OrderedDict()
        for (c, v1, v2), parts in verse_buckets.items():
            if (book_num, c, v1) in _berith_vfix:
                v1 = v2 = _berith_vfix[(book_num, c, v1)]
            merged_buckets.setdefault((c, v1, v2), []).extend(parts)
        for (c, v1, v2), parts in merged_buckets.items():
            is_prec = 1 if (v1 == 0 or v2 > v1) else 0
            rows.append((book_num, c, v1, c, v2, is_prec, "".join(parts)))

    return write_module(
        abbr="EngAnn1657-c",
        description="1657 English (Westminster) Annotations — 3rd Ed. (Berith Press)",
        detailed_info=(
            "<h2>The English Annotations on the Whole Bible (3rd Edition, 1657)</h2>"
            "<p>Commonly known as the <b>Westminster Annotations</b> or <b>English Annotations</b> "
            "(3rd and final enlarged edition, 1657), produced by leading 17th-century Reformed "
            "and Puritan divines (including Thomas Gataker, Meric Casaubon, Daniel Featley, "
            "John Downame, William Gouge, and others).</p>"
            "<p>Complete verse-by-verse annotations across all 66 books (1,189 chapters) with "
            "styled lemma headers, book arguments, modernized spelling, and tappable Scripture "
            "cross-references. Public domain; digitized online edition courtesy of Berith Press "
            "(https://www.berithpress.com/annotations).</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1657 3rd edition). Built from Berith Press "
            "free public-domain online edition (https://www.berithpress.com/annotations)."
        ),
        rows=rows,
    )


def format_dutch_verse(raw_text):
    """Split inline '[annotation]' blocks into clean verse quote + itemized lemma notes."""
    cleaned = re.sub(r"^\.\s+", "", raw_text.strip())
    # Split into alternating (phrase, [note]) segments
    tokens = re.split(r"(\[[^\]]+\])", cleaned)
    verse_words = []
    notes = []
    last_phrase = ""
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("[") and tok.endswith("]"):
            note_body = tok[1:-1].strip()
            if note_body:
                lemma = last_phrase.strip(" ,;:.!?\"'()")
                # Keep lemma concise if phrase segment was long
                if len(lemma) > 90:
                    words = lemma.split()
                    lemma = "… " + " ".join(words[-8:])
                notes.append((lemma, note_body))
            last_phrase = ""
        else:
            t = re.sub(r"\s+", " ", tok).strip()
            if t:
                verse_words.append(t)
                last_phrase = t

    if not notes:
        return ""

    parts = []
    verse_line = " ".join(verse_words)
    verse_line = re.sub(r"\s+([,.;:!?])", r"\1", verse_line).strip()
    if verse_line:
        parts.append(f"<div class='verse-text'>{html.escape(verse_line)}</div>")
    for lemma, note_body in notes:
        note_html = html.escape(note_body)
        if lemma:
            parts.append(f"<p class='entry'>{fmt_lemma(html.escape(lemma))} — {note_html}</p>")
        else:
            parts.append(f"<p class='entry'>{note_html}</p>")
    return link_scripture_refs("".join(parts), hebrew_psalms=True)


def build_dutch_1657():
    repo_dir = os.path.join(CACHE_DIR, "dutch_usfm")
    if not os.path.exists(os.path.join(repo_dir, "usfm")):
        subprocess.run(
            [
                "git", "clone", "--depth", "1", "--filter=blob:none", "--sparse",
                "https://github.com/teusbenschop/The-Dutch-Annotations-upon-the-Whole-Bible-1657.git",
                repo_dir,
            ],
            check=True,
        )
        subprocess.run(["git", "-C", repo_dir, "sparse-checkout", "set", "usfm"], check=True)

    rows = []
    for path in sorted(glob.glob(os.path.join(repo_dir, "usfm", "*.usfm"))):
        text = open(path, encoding="utf-8").read()
        m_id = re.search(r"^\\id\s+(\S+)", text, re.M)
        if not m_id:
            continue
        book_code = m_id.group(1).upper()
        book_num = USFM_TO_NUM.get(book_code)
        if not book_num:
            raise ValueError(f"Unknown USFM book code {book_code} in {path}")

        cur_chap = 0
        book_intro_parts = []
        chap_intro_parts = []
        cur_verse = None
        cur_verse_parts = []

        def flush_verse():
            nonlocal cur_verse, cur_verse_parts
            if cur_verse is not None and cur_verse_parts:
                joined = " ".join(p for p in cur_verse_parts if p).strip()
                if joined:
                    formatted = format_dutch_verse(joined)
                    if formatted:
                        mv = get_max_verses().get((book_num, cur_chap), 176)
                        shift = build_xref.HEBREW_PSALM_SHIFT.get(cur_chap, 0) if book_num == 230 else 0
                        kjv_verse = max(1, cur_verse - shift)
                        if shift and kjv_verse == 1 and cur_verse > 1 and rows and rows[-1][:3] == (230, cur_chap, 1):
                            # Psalm title notes and the first verse proper share KJV verse 1
                            rows[-1] = (*rows[-1][:6], rows[-1][6] + formatted)
                        elif cur_chap > 0 and kjv_verse > mv:
                            # 1637 Statenvertaling versification exceeds KJV chapter length: attach to final KJV verse
                            note = f"<p><b>(Statenvertaling v. {cur_verse})</b></p>{formatted}"
                            merged = False
                            for idx_r in range(len(rows) - 1, -1, -1):
                                rb, rc1, rv1, rc2, rv2, rp, rt = rows[idx_r]
                                if rb == book_num and rc1 == cur_chap and rv1 == mv:
                                    rows[idx_r] = (rb, rc1, rv1, rc2, rv2, rp, rt + note)
                                    merged = True
                                    break
                            if not merged:
                                rows.append((book_num, cur_chap, mv, cur_chap, mv, 0, note))
                        else:
                            rows.append((book_num, cur_chap, kjv_verse, cur_chap, kjv_verse, 0, formatted))
            cur_verse = None
            cur_verse_parts = []

        def flush_chap_intro():
            nonlocal chap_intro_parts
            if cur_chap > 0 and chap_intro_parts:
                joined = "".join(
                    f"<p>{link_scripture_refs(html.escape(p), hebrew_psalms=True)}</p>" for p in chap_intro_parts if p
                )
                if joined:
                    # Merge with any existing chapter-0 intro rather than emitting duplicate rows
                    merged = False
                    for idx_r in range(len(rows) - 1, -1, -1):
                        rb, rc1, rv1, rc2, rv2, rp, rt = rows[idx_r]
                        if rb == book_num and rc1 == cur_chap and rv1 == 0:
                            rows[idx_r] = (rb, rc1, rv1, rc2, rv2, rp, rt + joined)
                            merged = True
                            break
                    if not merged:
                        rows.append((book_num, cur_chap, 0, cur_chap, 0, 1, f"{fmt_heading(f'Chapter {cur_chap} Argument')}{joined}"))
            chap_intro_parts = []

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("\\id") or line.startswith("\\h") or line.startswith("\\toc") or line.startswith("\\mt"):
                continue
            if line.startswith("\\c "):
                flush_verse()
                flush_chap_intro()
                if cur_chap == 0 and book_intro_parts:
                    joined = "".join(
                        f"<p>{link_scripture_refs(html.escape(p), hebrew_psalms=True)}</p>" for p in book_intro_parts if p
                    )
                    rows.append((book_num, 0, 0, 0, 0, 1, f"{fmt_heading('Argument of the Book')}{joined}"))
                    book_intro_parts = []
                cur_chap = int(line.split()[1])
            elif line.startswith("\\s "):
                content = line[3:].strip()
                if not content or content.upper().startswith(("THE ARGUMENT OF THIS BOOK", "THE END OF ")):
                    continue
                if cur_chap == 0:
                    book_intro_parts.append(content)
                else:
                    flush_verse()
                    chap_intro_parts.append(content)
            elif line.startswith("\\v "):
                flush_verse()
                flush_chap_intro()
                m_v = re.match(r"^\\v\s+(\d+)\s*(.*)$", line)
                if m_v:
                    cur_verse = int(m_v.group(1))
                    if m_v.group(2).strip():
                        cur_verse_parts.append(m_v.group(2).strip())
            elif line.startswith("\\p"):
                content = line[2:].strip()
                if not content or content.startswith("The Dutch Annotations upon the whole Bib"):
                    continue
                if cur_chap == 0:
                    book_intro_parts.append(content)
                elif cur_verse is not None:
                    cur_verse_parts.append(content)
                else:
                    chap_intro_parts.append(content)
            elif line.startswith("\\cls "):
                content = line[5:].strip()
                if cur_verse is not None and content:
                    cur_verse_parts.append(content)
            elif not line.startswith("\\"):
                if cur_chap == 0:
                    book_intro_parts.append(line)
                elif cur_verse is not None:
                    cur_verse_parts.append(line)
                else:
                    chap_intro_parts.append(line)

        flush_verse()
        flush_chap_intro()

    mod = write_module(
        abbr="Dutch-c",
        description="1657 Dutch Annotations on the Whole Bible (Synod of Dort)",
        detailed_info=(
            "<h2>The Dutch Annotations upon the Whole Bible (1657)</h2>"
            "<p>Ordered by the <b>Synod of Dort</b> (1618), published in Dutch (1637), and "
            "translated into English by <b>Theodore Haak</b> (London, 1657). Formatted with "
            "the 1657 verse text followed by itemized phrase-by-phrase annotations and tappable "
            "Scripture cross-references across all 66 books. Psalm notes and links are placed on the "
            "KJV verse; the printed text cites titled Psalms by Hebrew verse, one or two higher.</p>"
            "<p>Underlying 1657 work is public domain. English electronic USFM transcription "
            "© 2009–2021 Teus Benschop, used and redistributed under the GNU Free Documentation "
            "License (GFDL) v1.2 or later: "
            "https://github.com/teusbenschop/The-Dutch-Annotations-upon-the-Whole-Bible-1657</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Built directly from USFM source by Teus Benschop "
            "(https://github.com/teusbenschop/The-Dutch-Annotations-upon-the-Whole-Bible-1657), "
            "licensed under GFDL v1.2+ (underlying 1657 text public domain)."
        ),
        rows=rows,
    )
    mod["update_date"], mod["update_info"] = build_tfr.PSALM_FIX_DATE, build_tfr.PSALM_FIX_INFO
    return mod


def format_diodati_html(raw_html):
    """Break Diodati's inline 'Lemma]' and '[Lemma]' entries into clean paragraphs."""
    cleaned = clean_html(raw_html)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    for p in paras:
        p = normalize_small_caps_start(p.strip())
        if not p:
            continue
        plain = re.sub(r"<[^>]+>", "", p).strip()
        if re.fullmatch(r":?CHAP\.?\s*[IVXLCDM0-9]+\.?", plain, re.I):
            continue
        # Split on '[Lemma]' markers (ignoring '[…]')
        chunks = re.split(r"(\[(?!…\])[^\]]{1,90}\])", p)
        # First chunk often starts with 'Lemma] note text' or 'Lemma) note text'
        first = chunks[0].strip()
        if first:
            m_first = re.match(r"^([^\]\)<]{1,90})[\]\)]\s*(.*)$", first, re.S)
            if m_first and "(" not in m_first.group(1):
                lemma = normalize_small_caps_start(m_first.group(1).strip())
                body = m_first.group(2).strip()
                out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {body}</p>")
            else:
                out.append(f"<p>{first}</p>")
        # Remaining pairs: '[Lemma]' + following note text
        i = 1
        while i < len(chunks):
            lemma = chunks[i][1:-1].strip()
            body = chunks[i + 1].strip() if i + 1 < len(chunks) else ""
            if body:
                out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {body}</p>")
            elif lemma:
                out.append(f"<p class='entry'>{fmt_lemma(lemma)}</p>")
            i += 2
    return link_scripture_refs("".join(out))


def build_diodati():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("DIODATI"):
        formatted = format_diodati_html(txt)
        if not formatted:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))
    return write_module(
        abbr="Diodati-c",
        description="Giovanni Diodati — Pious and Learned Annotations (1643)",
        detailed_info=(
            "<h2>Pious and Learned Annotations upon the Holy Bible (1643)</h2>"
            "<p><b>Giovanni Diodati</b> (1576–1649), Swiss-Italian Reformed theologian and "
            "professor of Hebrew at the Academy of Geneva (successor to Calvin and Beza).</p>"
            "<p>Concise verse-by-verse Reformed annotations across all 66 books, formatted with "
            "itemized lemma entries and tappable Scripture cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1643). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/diodati/)."
        ),
        rows=rows,
    )


def format_brown_html(raw_html):
    raw_html = re.sub(r"\*{2,}", "", raw_html)
    cleaned = clean_html(raw_html)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    for p in paras:
        p = p.strip()
        if not p:
            continue
        m_ref = re.match(r"^REFLECTIONS\s+UPON\s+CHAP\.?\s*[IVXLCDM0-9]+\.?[—–-]*\s*(.+)$", p, re.I | re.S)
        if m_ref:
            out.append(f"{fmt_heading('Reflections')}<p>{m_ref.group(1).strip()}</p>")
            continue
        m_ver = re.match(r"^(Ver\.?\s*\d+(?:\s*[-–—,]\s*\d+)*\.?)\s*(.+)$", p, re.S)
        if m_ver:
            out.append(f"<p class='entry'>{fmt_lemma(m_ver.group(1).strip())} {m_ver.group(2).strip()}</p>")
            continue
        out.append(f"<p>{p}</p>")
    return link_scripture_refs("".join(out))


def build_brown_sib():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("SIB"):
        formatted = format_brown_html(txt)
        if not formatted:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))
    return write_module(
        abbr="BrownSIB-c",
        description="John Brown of Haddington — The Self-Interpreting Bible",
        detailed_info=(
            "<h2>The Self-Interpreting Bible (1778)</h2>"
            "<p><b>John Brown of Haddington</b> (1722–1787), Scottish Secession Presbyterian "
            "minister and professor of divinity.</p>"
            "<p>Practical chapter reflections and verse-by-verse explanatory notes across all "
            "66 books, formatted with section headers and tappable Scripture cross-references. "
            "Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1778). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/self-interpreting-bible/)."
        ),
        rows=rows,
    )


CCEL_BOOK_MAP = {
    "Gen": 10, "Exod": 20, "Lev": 30, "Num": 40, "Deut": 50, "Josh": 60, "Judg": 70, "Ruth": 80,
    "1Sam": 90, "2Sam": 100, "1Kgs": 110, "2Kgs": 120, "1Chr": 130, "2Chr": 140, "Ezra": 150,
    "Neh": 160, "Esth": 190, "Job": 220, "Ps": 230, "Prov": 240, "Eccl": 250, "Song": 260,
    "Isa": 290, "Jer": 300, "Lam": 310, "Ezek": 330, "Dan": 340, "Hos": 350, "Joel": 360,
    "Amos": 370, "Obad": 380, "Jonah": 390, "Mic": 400, "Nah": 410, "Hab": 420, "Zeph": 430,
    "Hag": 440, "Zech": 450, "Mal": 460, "Matt": 470, "Mark": 480, "Luke": 490, "John": 500,
    "Acts": 510, "Rom": 520, "1Cor": 530, "2Cor": 540, "Gal": 550, "Eph": 560, "Phil": 570,
    "Col": 580, "1Thess": 590, "2Thess": 600, "1Tim": 610, "2Tim": 620, "Titus": 630,
    "Phlm": 640, "Heb": 650, "Jas": 660, "1Pet": 670, "2Pet": 680, "1John": 690,
    "2John": 700, "3John": 710, "Jude": 720, "Rev": 730,
}


def parse_ccel_parsed_attr(parsed):
    """Parse CCEL parsed='|Book|c1|v1|c2|v2' -> (book_num, c1, v1, c2, v2) or None."""
    parts = [x for x in (parsed or "").split("|") if x != ""]
    if len(parts) < 5:
        return None
    bnum = CCEL_BOOK_MAP.get(parts[0])
    if not bnum:
        return None
    try:
        c1, v1, c2, v2 = int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])
    except ValueError:
        return None
    if c1 < 0 or c1 > MAX_CHAPS[bnum]:
        return None
    if c2 == 0 and v2 == 0:
        c2, v2 = c1, v1
    elif c2 == 0:
        c2 = c1
    if c2 > MAX_CHAPS[bnum]:
        c2 = MAX_CHAPS[bnum]
    mv1 = get_max_verses().get((bnum, c1), 176)
    if c1 > 0 and v1 > mv1:
        return None
    if c2 == c1:
        if v2 > mv1:
            v2 = mv1
    elif c2 > 0:
        mv2 = get_max_verses().get((bnum, c2), 176)
        if v2 > mv2:
            v2 = mv2
    if c2 < c1 or (c2 == c1 and v2 < v1):
        c2, v2 = c1, v1
    return (bnum, c1, v1, c2, v2)


# SPIonic Beta-Code -> Unicode Greek (used for residual CCEL <span lang='el'> blocks in Calvin)
_SPIONIC_MAP = {
    "A": "Α", "B": "Β", "G": "Γ", "D": "Δ", "E": "Ε", "Z": "Ζ", "H": "Η", "Q": "Θ",
    "I": "Ι", "K": "Κ", "L": "Λ", "M": "Μ", "N": "Ν", "X": "Ξ", "O": "Ο", "P": "Π",
    "R": "Ρ", "S": "Σ", "T": "Τ", "U": "Υ", "F": "Φ", "C": "Χ", "Y": "Ψ", "W": "Ω",
    "a": "α", "b": "β", "g": "γ", "d": "δ", "e": "ε", "z": "ζ", "h": "η", "q": "θ",
    "i": "ι", "k": "κ", "l": "λ", "m": "μ", "n": "ν", "x": "ξ", "o": "ο", "p": "π",
    "r": "ρ", "s": "σ", "v": "ς", "t": "τ", "u": "υ", "f": "φ", "c": "χ", "y": "ψ", "w": "ω",
}
_SPIONIC_COMB = {
    ">": "\u0301", "<": "\u0300", "~": "\u0342", "j": "\u0313", "J": "\u0314",
    "|": "\u0345", "+": "\u0308", "{": "\u0314", "}": "\u0313", "]": "\u0313\u0301",
    "[": "\u0314\u0301", "%": "",
}


def _decode_spionic_fragment(txt):
    """Convert residual SPIonic ASCII Beta-Code inside CCEL Greek spans to clean NFC Unicode Greek."""
    import unicodedata
    txt = html.unescape(txt)
    out = []
    i = 0
    while i < len(txt):
        ch = txt[i]
        if ch in _SPIONIC_MAP:
            out.append(_SPIONIC_MAP[ch])
        elif ch in _SPIONIC_COMB:
            comb = _SPIONIC_COMB[ch]
            if comb and out:
                out[-1] = out[-1] + comb
        elif ch == "&" and i + 1 < len(txt) and txt[i + 1] == " ":
            pass
        else:
            out.append(ch)
        i += 1
    return unicodedata.normalize("NFC", "".join(out))


def _clean_ccel_text(s):
    """Normalize mojibake & pre-escaped angle brackets in CCEL ThML text nodes."""
    s = s.replace("â\x80\x9d", "”").replace("â\x80\x9c", "“").replace("â\x80\x99", "’")
    s = s.replace("&lt;&lt;", "«").replace("&gt;&gt;", "»")
    return html.escape(s)


def render_ccel_inline(el, footnotes, in_note=False):
    """Recursively render CCEL ThML inline/block node to strictly balanced HTML."""
    tag = el.tag
    if tag in ("pb", "scripCom", "index"):
        return ""
    if tag == "note" and not in_note:
        fn_num = (el.attrib.get("n") or str(len(footnotes) + 1)).strip()
        fn_body = render_ccel_children(el, footnotes, in_note=True).strip()
        fn_body = re.sub(r"</?p[^>]*>", " ", fn_body)
        fn_body = re.sub(r"\s+", " ", fn_body).strip()
        if fn_body:
            footnotes.append((fn_num, fn_body))
            return f"<sup class='fn'>[{html.escape(fn_num)}]</sup>"
        return ""
    if tag == "scripRef":
        inner = render_ccel_children(el, footnotes, in_note=in_note).strip()
        if not inner:
            return ""
        ref = parse_ccel_parsed_attr(el.attrib.get("parsed", ""))
        if ref and ref[1] >= 1 and ref[2] >= 1:
            b, c1, v1, c2, v2 = ref
            if c2 == c1 and v2 > v1:
                href = f"B:{b} {c1}:{v1}-{v2}"
            else:
                href = f"B:{b} {c1}:{v1}"
            return f"<a href='{href}'>{inner}</a>"
        return inner
    inner = render_ccel_children(el, footnotes, in_note=in_note)
    if not inner.strip():
        return ""
    if tag in ("i", "em", "cite"):
        return f"<em>{inner}</em>"
    if tag in ("b", "strong"):
        return f"<b>{inner}</b>"
    if tag in ("sup", "sub"):
        plain_in = re.sub(r"<[^>]+>", "", inner).strip()
        # Drop raw CCEL internal scripRef IDs like <sup>&amp;lt;19B601&amp;gt;</sup> or SPIonic scraps
        if re.fullmatch(r"&amp;lt;[0-9A-Za-z]+&amp;gt;|&amp;lt;|[A-Za-z]+&amp;gt;", plain_in):
            return ""
        return f"<{tag}>{inner}</{tag}>"
    if tag == "span":
        lang = el.attrib.get("lang", "").lower()
        if lang.startswith("he"):
            return f"<span class='heb' dir='rtl'><font color='%COLOR_PURPLE%'>{inner}</font></span>"
        if lang in ("el", "grc", "el-latn"):
            if "&amp;lt;" in inner or "&amp;gt;" in inner:
                inner = html.escape(_decode_spionic_fragment(inner))
            return f"<span class='grk'><font color='%COLOR_PURPLE%'>{inner}</font></span>"
        return inner
    if tag == "br":
        return "<br>"
    return inner


def render_ccel_children(el, footnotes, in_note=False):
    buf = []
    if el.text:
        buf.append(_clean_ccel_text(el.text))
    for ch in el:
        buf.append(render_ccel_inline(ch, footnotes, in_note=in_note))
        if ch.tail:
            buf.append(_clean_ccel_text(ch.tail))
    return "".join(buf)


# Matches leading verse number / book-ref prefix in Calvin paragraphs
_CALVIN_LEAD_PREFIX_RE = re.compile(
    r"^(?:"
    r"<b>\s*(?:<a href='B:[^']+'>[^<]+</a>|\d+(?::\d+)?(?:\s*[-–—]\s*\d+)?)\.?\s*</b>\s*"
    r"|"
    r"(?P<plain_num>\d+(?::\d+)?(?:\s*[-–—]\s*\d+)?\.)\s*(?=<em>)"
    r")",
    re.S,
)

# Matches a quoted lemma at the start of a paragraph (opening or sub-verse phrase)
_CALVIN_LEMMA_RE = re.compile(
    r"^(?P<lemma>(?:<em>[^<]{2,350}</em>(?:[,;.]?\s*)?)+)"
    r"(?P<fns>(?:<sup class='fn'>\[[^\]]+\]</sup>\s*)*)"
    r"(?P<sep>[—–-]+\s*|\.\s*|\s*)"
    r"(?P<rest>.+)$",
    re.S,
)

_CALVIN_CHAP_HEAD_RE = re.compile(r"^(?:CHAPTER|PSALM)\s+\d+\.?$", re.I)
_CALVIN_LECTURE_RE = re.compile(r"^Lecture\s+[A-Za-z0-9\- ]+\.?$", re.I)


def format_calvin_para(body, is_first=False):
    """Apply consistent verse-section and sub-lemma formatting to a Calvin paragraph."""
    plain = re.sub(r"<[^>]+>", "", body).strip()
    if not plain or _CALVIN_CHAP_HEAD_RE.match(plain):
        return ""
    if _CALVIN_LECTURE_RE.match(plain):
        return fmt_heading(plain.rstrip(".").title())
    if len(plain) <= 160 and plain.isupper() and any(c.isalpha() for c in plain):
        return fmt_heading(plain.rstrip(".").title())

    # Strip redundant leading verse number / book-ref (e.g. '<b>1.</b> ', '<b>Exodus 20:3.</b> ')
    stripped = _CALVIN_LEAD_PREFIX_RE.sub("", body, count=1).strip() if is_first else body
    had_prefix = stripped != body

    m = _CALVIN_LEMMA_RE.match(stripped)
    if m:
        raw_lemma = m.group("lemma")
        lemma = re.sub(r"</?em>", "", raw_lemma).strip()
        fns = m.group("fns").strip()
        sep = m.group("sep")
        rest = m.group("rest").strip()
        ends_punct = bool(re.search(r"[.:?!]$", lemma)) or "—" in sep or "–" in sep or "-" in sep
        if rest and (is_first or had_prefix or ends_punct):
            clean_lemma = lemma.rstrip(".") if not lemma.lower().endswith("etc.") else lemma
            if clean_lemma.endswith("etc"):
                clean_lemma += "."
            return f"<p class='entry'>{fmt_lemma(clean_lemma)}{fns} — {rest}</p>"

    return f"<p>{stripped}</p>"


def render_ccel_blocks(block_els):
    """Render a list of CCEL XML block elements into clean MyBible HTML with footnotes."""
    footnotes = []
    paras = []

    def emit_elem(el):
        tag = el.tag
        if tag in ("table", "pb", "scripCom", "index"):
            return
        if tag in ("div", "blockquote", "verse"):
            for sub in el:
                emit_elem(sub)
            return
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            txt = re.sub(r"\s+", " ", render_ccel_children(el, footnotes)).strip()
            if txt and not _CALVIN_CHAP_HEAD_RE.match(re.sub(r"<[^>]+>", "", txt).strip()):
                paras.append(("h4", txt))
            return
        if tag in ("p", "l", "li"):
            txt = re.sub(r"\s+", " ", render_ccel_children(el, footnotes)).strip()
            txt = txt.replace("\xa0", " ").strip()
            if txt:
                paras.append(("p", txt))

    for bel in block_els:
        emit_elem(bel)

    if not paras:
        return ""

    out = []
    first_p = True
    for tag, body in paras:
        if tag == "h4":
            out.append(fmt_heading(body))
            continue
        formatted = format_calvin_para(body, is_first=first_p)
        if formatted:
            out.append(formatted)
            if not formatted.startswith("<h4>"):
                first_p = False

    if footnotes:
        fn_items = [f"<p><b>[{html.escape(n)}]</b> {t}</p>" for n, t in footnotes]
        out.append(f"<div class='footnotes'>{''.join(fn_items)}</div>")

    return link_scripture_refs("".join(out))


def parse_harmony_title_refs(title):
    """Parse Gospel Harmony div2 title like 'Matthew 3:13-17;Mark 1:9-11;Luke 3:21-23'."""
    refs = []
    cur_book = None
    for part in re.split(r"[;]+", title or ""):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(Matthew|Mark|Luke)\s+(\d+):(\d+)(?:\s*[-–—,]\s*(\d+))?", part)
        if m:
            cur_book = {"Matthew": 470, "Mark": 480, "Luke": 490}[m.group(1)]
            c, v1 = int(m.group(2)), int(m.group(3))
            v2 = int(m.group(4)) if m.group(4) and int(m.group(4)) >= v1 else v1
            refs.append((cur_book, c, v1, c, v2, f"{m.group(1)} {c}:{v1}" + (f"-{v2}" if v2 > v1 else "")))
    return refs


def build_calvin_ccel():
    calvin_cache = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/calvin_ccel"
    os.makedirs(calvin_cache, exist_ok=True)

    def fetch_vol(n):
        p = os.path.join(calvin_cache, f"calcom{n:02d}.xml")
        if not os.path.exists(p) or os.path.getsize(p) < 10000:
            req = urllib.request.Request(
                f"https://www.ccel.org/ccel/calvin/calcom{n:02d}.xml",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                with open(p, "wb") as f:
                    f.write(r.read())
        return n, p

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        vol_paths = dict(ex.map(fetch_vol, range(1, 46)))

    buckets = OrderedDict()  # (b, c1, v1, c2, v2) -> list of HTML chunks
    harmony_pointers = []  # (target_tuple, primary_tuple, primary_label)

    skip_div1_types = {"back", "translation", "index", "toc"}
    skip_title_kw = (
        "translator's preface", "translators' preface", "dedication", "title page",
        "table of", "index", "dissertations", "appendix", "addenda", "scripture translations",
        "translation of ", "prefatory", "notice", "prayer", "sermon",
    )

    for n in range(1, 46):
        root = ET.parse(vol_paths[n]).getroot()
        body = root.find(".//ThML.body")
        if body is None:
            continue

        # Detect primary book of this volume (for Argument / Author's Preface at ch=0, v=0)
        vol_books = []
        for s in body.iter("scripCom"):
            if s.attrib.get("type", "Commentary") == "Commentary":
                t = parse_ccel_parsed_attr(s.attrib.get("parsed", ""))
                if t and t[0] not in vol_books:
                    vol_books.append(t[0])
        primary_vol_book = vol_books[0] if len(vol_books) == 1 else None

        current_targets = []
        pending_blocks = []

        def flush_pending():
            nonlocal pending_blocks
            if current_targets and pending_blocks:
                rendered = render_ccel_blocks(pending_blocks)
                if rendered:
                    plain_len = len(re.sub(r"<[^>]+>", "", rendered))
                    for t in current_targets:
                        body_no_head = re.sub(r"<h4>.*?</h4>", "", rendered, flags=re.S)
                        body_plain_len = len(re.sub(r"<[^>]+>", "", body_no_head).strip())
                        if body_plain_len == 0 or (t[2] == 0 and body_plain_len < 50):
                            continue
                        buckets.setdefault(t, []).append(rendered)
            pending_blocks = []

        def walk(el, depth=0):
            nonlocal current_targets
            tag = el.tag
            if tag in ("table", "pb", "index"):
                return
            if tag == "div1":
                flush_pending()
                dtype = el.attrib.get("type", "").lower()
                dtitle = el.attrib.get("title", "").strip()
                dtitle_low = dtitle.lower()
                has_sc = any(s.attrib.get("type", "Commentary") == "Commentary" for s in el.iter("scripCom"))
                if not has_sc:
                    # Capture Calvin's Book Argument / Author's Preface for single-book volumes
                    if primary_vol_book and (
                        "argument" in dtitle_low or "author's preface" in dtitle_low
                    ) and not any(k in dtitle_low for k in skip_title_kw):
                        current_targets = [(primary_vol_book, 0, 0, 0, 0)]
                        for ch in el:
                            if ch.tag != "table":
                                pending_blocks.append(ch)
                        flush_pending()
                    current_targets = []
                    return
                if dtype in skip_div1_types:
                    current_targets = []
                    return
                # Reset targets on new book/chapter div1 unless continuing a lecture across div1
                current_targets = []
                for ch in el:
                    walk(ch, depth + 1)
                flush_pending()
                return

            if tag in ("div2", "div3", "div4"):
                # In Gospel Harmony (calcom31-33), record parallel passage pointers
                if n in (31, 32, 33) and el.attrib.get("title"):
                    hrefs = parse_harmony_title_refs(el.attrib.get("title"))
                    if len(hrefs) >= 2:
                        div_scs = [
                            parse_ccel_parsed_attr(s.attrib.get("parsed", ""))
                            for s in el.iter("scripCom")
                            if s.attrib.get("type", "Commentary") == "Commentary"
                        ]
                        div_scs = [x for x in div_scs if x and x[2] > 0]
                        if div_scs:
                            covered_books = {x[0] for x in div_scs}
                            primary = div_scs[0]
                            primary_label = f"{NUM_TO_SHORT[primary[0]]} {primary[1]}:{primary[2]}"
                            for hb, hc1, hv1, hc2, hv2, _ in hrefs:
                                if hb not in covered_books:
                                    harmony_pointers.append(((hb, hc1, hv1, hc2, hv2), primary, primary_label))
                # Do NOT reset current_targets on lecture/scripture div2/div3 so lecture continuations
                # (like Eze 9:4, Mic 6:7, Psalm 108) attach cleanly to the active scripCom!
                for ch in el:
                    walk(ch, depth + 1)
                return

            if tag == "scripCom":
                if el.attrib.get("type", "Commentary") == "Commentary":
                    t = parse_ccel_parsed_attr(el.attrib.get("parsed", ""))
                    if t:
                        flush_pending()
                        current_targets = [t]
                return

            if tag == "p":
                scs = [s for s in el.iter("scripCom") if s.attrib.get("type", "Commentary") == "Commentary"]
                if scs:
                    targets = []
                    for s in scs:
                        t = parse_ccel_parsed_attr(s.attrib.get("parsed", ""))
                        if t and t not in targets:
                            targets.append(t)
                    if targets:
                        flush_pending()
                        current_targets = targets
                    # Also keep any non-empty prose text inside the same <p>
                    plain = "".join(el.itertext()).replace("\xa0", " ").strip()
                    if plain:
                        pending_blocks.append(el)
                    return
                if current_targets:
                    pending_blocks.append(el)
                return

            if tag == "div" and el.attrib.get("class") == "Commentary":
                if current_targets:
                    pending_blocks.append(el)
                    flush_pending()
                return

            if tag in ("div", "blockquote", "verse", "h1", "h2", "h3", "h4", "h5", "l", "li"):
                if current_targets:
                    pending_blocks.append(el)
                return

            for ch in el:
                walk(ch, depth + 1)

        for child in body:
            walk(child, 0)
        flush_pending()

    # Add native MyBible C:@ cross-links for Gospel Harmony parallel passages not directly tagged
    for target, primary, label in harmony_pointers:
        if target not in buckets:
            pb, pc, pv = primary[0], primary[1], primary[2]
            buckets[target] = [
                f"<div class='verse-text'>Harmony parallel — see Calvin’s exposition on "
                f"<a href='C:@{pb} {pc}:{pv}'>{label}</a>.</div>"
            ]

    rows = []
    for (b, c1, v1, c2, v2), chunks in buckets.items():
        dedup = list(dict.fromkeys(chunks))
        body_html = "<hr>".join(dedup)
        is_prec = 1 if (v1 == 0 or c2 > c1 or v2 > v1) else 0
        rows.append((b, c1, v1, c2, v2, is_prec, body_html))

    return write_module(
        abbr="Calvin",
        description="John Calvin — Complete Commentaries",
        detailed_info=(
            "<h2>Calvin's Commentaries — Complete (45 Volumes)</h2>"
            "<p><b>John Calvin</b> (1509–1564), Calvin Translation Society English edition "
            "(1840s–1850s). Complete coverage of all 48 biblical books and 912 chapters Calvin "
            "expounded (Pentateuch, Joshua, all 150 Psalms, all 66 chapters of Isaiah, Jeremiah–Malachi, "
            "Ezekiel 1–20, all 4 Gospels with Harmony cross-links, Acts–Jude).</p>"
            "<p>Formatted from CCEL ThML XML with consistent verse lemma headers, Unicode Greek and "
            "Hebrew, separated translator footnotes, and tappable Scripture cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (Calvin Translation Society, 1840s–1850s). "
            "Built directly from CCEL ThML XML (https://www.ccel.org/ccel/calvin/commentaries.html)."
        ),
        rows=rows,
    )


def format_hall_html(raw_html):
    cleaned = clean_html(raw_html)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    for idx, p in enumerate(paras):
        p = p.strip()
        if not p:
            continue
        if idx == 0 and len(paras) >= 2:
            # First paragraph in Bishop Hall is the KJV verse text being paraphrased
            quote = normalize_small_caps_start(p)
            out.append(f"<div class='verse-text'>{quote}</div>")
        else:
            out.append(f"<p>{normalize_small_caps_start(p) if idx == 0 else p}</p>")
    return link_scripture_refs("".join(out))


def _load_kjv_wordsets():
    """Load {(book_number, chapter, verse): set(words)} from KJV.SQLite3 for verse-alignment fixes."""
    db_path = os.path.join(CACHE_DIR, "KJV.SQLite3")
    if not os.path.exists(db_path):
        return {}
    con = sqlite3.connect(db_path)
    out = {}
    for b, c, v, t in con.execute("SELECT book_number, chapter, verse, text FROM verses"):
        plain = re.sub(r"<[Smf]>.*?</[Smf]>", "", t or "")
        plain = re.sub(r"<[^>]+>", "", plain)
        out[(int(b), int(c), int(v))] = set(re.findall(r"[a-z]{3,}", plain.lower()))
    con.close()
    return out


def build_hall():
    kjv_ws = _load_kjv_wordsets()
    book_order = sorted(MAX_CHAPS.keys())
    book_idx = {b: i for i, b in enumerate(book_order)}
    mv = get_max_verses()
    buckets = OrderedDict()

    for b, c1, v1, c2, v2, txt in load_si_rows("HALL"):
        formatted = format_hall_html(txt)
        if not formatted:
            continue
        # Fix known SI-HALL upstream misfiling: entries placed in adjacent book (e.g. Lev under Exod, Isa under Song)
        if kjv_ws and c1 > 0 and v1 > 0 and b in book_idx:
            # Specific typo: Job 34:38 -> Job 34:33 ("Should it be according to thy mind?")
            if (b, c1, v1) == (220, 34, 38):
                v1 = v2 = 33
            else:
                first_p = re.sub(r"<[^>]+>", "", txt.split("</p>")[0]).lower()
                words = set(re.findall(r"[a-z]{3,}", first_p))
                if len(words) >= 3:
                    cur_ws = kjv_ws.get((b, c1, v1))
                    cur_sc = len(words & cur_ws) if cur_ws else -1
                    idx = book_idx[b]
                    best_b, best_sc = b, cur_sc
                    for nb_i in (idx - 1, idx + 1):
                        if 0 <= nb_i < len(book_order):
                            nb = book_order[nb_i]
                            nws = kjv_ws.get((nb, c1, v1))
                            if nws:
                                nsc = len(words & nws)
                                # Relocate if current verse doesn't exist OR neighbor strongly outscores current
                                if (cur_ws is None and nsc >= 2) or (nsc >= cur_sc + 4 and nsc >= 4):
                                    if nsc > best_sc:
                                        best_b, best_sc = nb, nsc
                    b = best_b
            # Safety clamp if still out of range
            max_v = mv.get((b, c1), 176)
            if v1 > max_v:
                v1 = max_v
            if c2 == c1 and v2 > max_v:
                v2 = max_v

        key = (b, c1, v1, c2, v2)
        buckets.setdefault(key, []).append(formatted)

    rows = []
    for (b, c1, v1, c2, v2), parts in buckets.items():
        is_prec = 1 if (v1 == 0 or c2 > c1 or v2 > v1) else 0
        rows.append((b, c1, v1, c2, v2, is_prec, "".join(dict.fromkeys(parts))))

    return write_module(
        abbr="Hall",
        description="Joseph Hall — Explication of Hard Texts of Scripture (1633)",
        detailed_info=(
            "<h2>A Plain and Familiar Explication of All the Hard Texts of Scripture (1633)</h2>"
            "<p><b>Bishop Joseph Hall</b> (1574–1656), English Reformed bishop and delegate "
            "to the <b>Synod of Dort</b> (1618–1619).</p>"
            "<p>Clear verse-by-verse paraphrases and explanations of difficult passages across "
            "64 books of the Old and New Testaments. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1633). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/hall/)."
        ),
        rows=rows,
    )


_HENRY_OUTLINE_RE = re.compile(
    r"^(?P<mark>(?:[IVX]{1,4}\.|(?:\d{1,2})\.|\(\d{1,2}\)\.?|\[\d{1,2}\]\.?))\s+(?P<rest>.+)$",
    re.S,
)


def render_henry_blocks(block_els):
    """Render CCEL Matthew Henry XML blocks with red headings, verse quote box, and green outline markers."""
    footnotes = []
    out = []

    def emit(el):
        tag = el.tag
        if tag in ("pb", "scripCom", "index", "table"):
            return
        if tag in ("div", "blockquote", "verse"):
            for sub in el:
                emit(sub)
            return
        if tag in ("h1", "h2", "h3", "h4", "h5"):
            txt = re.sub(r"\s+", " ", render_ccel_children(el, footnotes)).strip()
            plain = re.sub(r"<[^>]+>", "", txt).strip()
            plain = re.sub(r"\bb\.\s*c\.", "B.C.", plain, flags=re.I)
            plain = re.sub(r"\ba\.\s*d\.", "A.D.", plain, flags=re.I)
            if plain and not re.fullmatch(r"(?:CHAPTER|PSALM)\s+[0-9IVXLCDM]+\.?", plain, re.I):
                out.append(fmt_heading(plain))
            return
        if tag in ("p", "l", "li"):
            cls = el.attrib.get("class", "").lower()
            txt = re.sub(r"\s+", " ", render_ccel_children(el, footnotes)).replace("\xa0", " ").strip()
            if not txt:
                return
            if "passage" in cls:
                out.append(f"<div class='verse-text'>{txt}</div>")
                return
            m = _HENRY_OUTLINE_RE.match(txt)
            if m:
                mark = m.group("mark").strip()
                rest = m.group("rest").strip()
                # Top-level Roman numeral gets green left-bar entry; sub-points get bold green marker
                if re.fullmatch(r"[IVX]{1,4}\.", mark):
                    out.append(f"<p class='entry'>{fmt_lemma(mark)} {rest}</p>")
                else:
                    out.append(f"<p>{fmt_lemma(mark)} {rest}</p>")
                return
            out.append(f"<p>{txt}</p>")

    for bel in block_els:
        emit(bel)

    if footnotes:
        fn_items = [f"<p><b>[{html.escape(n)}]</b> {t}</p>" for n, t in footnotes]
        out.append(f"<div class='footnotes'>{''.join(fn_items)}</div>")

    return link_scripture_refs("".join(out))


def build_henry_ccel():
    henry_cache = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/henry_ccel"
    os.makedirs(henry_cache, exist_ok=True)

    def fetch_vol(i):
        p = os.path.join(henry_cache, f"mhc{i}.xml")
        if not os.path.exists(p) or os.path.getsize(p) < 10000:
            req = urllib.request.Request(
                f"https://www.ccel.org/ccel/henry/mhc{i}.xml",
                headers={"User-Agent": "Mozilla/5.0"},
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                with open(p, "wb") as f:
                    f.write(r.read())
        return i, p

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        vol_paths = dict(ex.map(fetch_vol, range(1, 7)))

    buckets = OrderedDict()

    for i in range(1, 7):
        root = ET.parse(vol_paths[i]).getroot()
        body = root.find(".//ThML.body")
        if body is None:
            continue

        current_targets = []
        pending_blocks = []

        def fix_target(sc_el, t):
            sc_id = sc_el.attrib.get("id", "")
            # Fix CCEL mhc1.xml mislabeled Gen 19:15-23 commentary block tagged as Gen 19:24-25
            if t == (10, 19, 24, 19, 25) and sc_id == "Gen.xx-p14.2":
                return (10, 19, 15, 19, 23)
            # Fix CCEL mhc2.xml off-by-one typos on 2 Chronicles ch 28 (iiCh.xxix) & ch 29 (iiCh.xxx)
            if t and t[0] == 140:
                if t[1] == 27 and sc_id.startswith("iiCh.xxix-"):
                    return (140, 28, t[2], 28, t[4])
                if t[1] == 28 and sc_id.startswith("iiCh.xxx-"):
                    return (140, 29, t[2], 29, t[4])
            return t

        def flush():
            nonlocal pending_blocks
            if current_targets and pending_blocks:
                rendered = render_henry_blocks(pending_blocks)
                if rendered:
                    plain_len = len(re.sub(r"<[^>]+>", "", rendered))
                    for t in current_targets:
                        if t[2] == 0 and plain_len < 40:
                            continue
                        buckets.setdefault(t, []).append(rendered)
            pending_blocks = []

        def walk(el):
            nonlocal current_targets
            tag = el.tag
            if tag in ("pb", "index", "table"):
                return
            if tag in ("div1", "div2", "div3", "div4"):
                dtype = el.attrib.get("type", "").lower()
                if dtype in ("front", "back", "title", "toc", "index"):
                    flush()
                    current_targets = []
                    return
                if tag == "div1":
                    flush()
                    current_targets = []
                    book_scs = [
                        parse_ccel_parsed_attr(s.attrib.get("parsed", ""))
                        for s in el.iter("scripCom")
                        if s.attrib.get("type", "Commentary") == "Commentary"
                    ]
                    book_scs = [x for x in book_scs if x]
                    if book_scs:
                        bnum = book_scs[0][0]
                        current_targets = [(bnum, 0, 0, 0, 0)]
                for ch in el:
                    walk(ch)
                if tag == "div1":
                    flush()
                    current_targets = []
                return
            if tag == "scripCom":
                if el.attrib.get("type", "Commentary") == "Commentary":
                    t = fix_target(el, parse_ccel_parsed_attr(el.attrib.get("parsed", "")))
                    if t:
                        flush()
                        current_targets = [t]
                return
            if tag == "div" and el.attrib.get("class") == "Commentary":
                if current_targets:
                    pending_blocks.append(el)
                    flush()
                return
            if tag == "p":
                scs = [s for s in el.iter("scripCom") if s.attrib.get("type", "Commentary") == "Commentary"]
                if scs:
                    targets = []
                    for s in scs:
                        t = fix_target(s, parse_ccel_parsed_attr(s.attrib.get("parsed", "")))
                        if t and t not in targets:
                            targets.append(t)
                    if targets:
                        flush()
                        current_targets = targets
                    plain = "".join(el.itertext()).replace("\xa0", " ").strip()
                    if plain:
                        pending_blocks.append(el)
                    return
                if current_targets:
                    pending_blocks.append(el)
                return
            if tag in ("h1", "h2", "h3", "h4", "h5", "blockquote", "verse", "div", "l", "li"):
                if current_targets:
                    pending_blocks.append(el)
                return
            for ch in el:
                walk(ch)

        for ch in body:
            walk(ch)
        flush()

    rows = []
    for (b, c1, v1, c2, v2), chunks in buckets.items():
        dedup = list(dict.fromkeys(chunks))
        body_html = "<hr>".join(dedup)
        is_prec = 1 if (v1 == 0 or c2 > c1 or v2 > v1) else 0
        rows.append((b, c1, v1, c2, v2, is_prec, body_html))

    expanded_rows, fragments = expand_ranges_with_fragments(rows)
    return write_module(
        abbr="Henry",
        description="Matthew Henry — Complete Commentary on the Whole Bible",
        detailed_info=(
            "<h2>Commentary on the Whole Bible (6 Volumes, 1708–1710)</h2>"
            "<p><b>Matthew Henry</b> (1662–1714), English Nonconformist Reformed minister "
            "(finished Acts–Revelation after his death by colleagues from his notes).</p>"
            "<p>Built directly from CCEL ThML XML covering all 66 books (1,189 chapters), "
            "formatted with red section headings, green outline markers, verse quote boxes, "
            "and tappable Scripture cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1708–1710). Built directly from CCEL ThML XML "
            "(https://www.ccel.org/ccel/henry/mhc.i.html)."
        ),
        rows=expanded_rows,
        fragments=fragments,
    )


def format_poole_html(raw_html):
    cleaned = clean_html(raw_html)
    cleaned = re.sub(r"’\s+s\b", "’s", cleaned)
    cleaned = re.sub(r"'\s+s\b", "'s", cleaned)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    for p in paras:
        p = p.strip()
        if not p:
            continue
        plain = re.sub(r"<[^>]+>", "", p).strip()
        # Drop stray OCR headers like 'THE', 'BC 4004', 'Psalms 1', 'ROMANS CHAPTER 1'
        if plain in ("THE", "A") or re.fullmatch(r"(?:B\.?C\.?\s*\d+|A\.?D\.?\s*\d+)", plain, re.I):
            continue
        if re.fullmatch(r"[1-3]?\s*[A-Za-z ]+(?:CHAPTER\s+)?\d+", plain, re.I) and len(plain) < 35:
            continue
        # Drop dead empty cross-ref stubs left by upstream link stripping
        if re.fullmatch(
            r'(?:(?:Of\s+(?:this|which(?:\s+(?:place|custom|matter|text))?)|See|Compare|Note|Cf\.?)'
            r'(?:[,\s]+(?:and|or|also|Poole\s*""|""|\d+|:|&amp;c\.?))*[.,:;]*)',
            plain,
            re.I,
        ) or re.fullmatch(r"[,.;:\s]*(?:&amp;c\.?|etc\.?)[.,:;]*", plain, re.I):
            continue
        # Clean broken trailing/inline stripped cross-ref artifacts left by SI-POOLE upstream export
        p = re.sub(r'\s*\bSee\s+Poole\s*""\.?', "", p, flags=re.I)
        p = re.sub(
            r"(?:[,;—–-]\s*|\.\s*|\A)(?:of\s+(?:all\s+)?(?:which|whom|such)|for\s+(?:the\s+phrase|which))\s+(?:see|compare)\s*\.",
            ".",
            p,
            flags=re.I,
        )
        p = re.sub(r"(?:[.;:]\s*|\A)(?:See|Compare)\s*(?:,\s*and\s*)?\.", ".", p, flags=re.I)
        p = re.sub(r"([,;:])\s*(?:see|compare)\s*(?:,\s*and\s*)?\.", ".", p, flags=re.I)
        p = re.sub(r"\s*,\s*\.", ".", p)
        p = re.sub(r"\s+and\s+\.", ".", p)
        p = re.sub(r"\.{2,}(?!\.)", ".", p)
        p = p.lstrip(".,;: ").strip()
        if not re.sub(r"<[^>]+>", "", p).strip():
            continue
        # Highlight opening lemma before ';', ', i.e.', ', to wit,', or '—'
        m_lem = re.match(r"^([^<;,.]{2,75}?)(?:;\s+|,\s*(?=i\.e\.|to wit|that is|or,)|[—–-]{1,2}\s+)(.+)$", p, re.S)
        if m_lem:
            out.append(f"<p class='entry'>{fmt_lemma(m_lem.group(1).strip())} — {m_lem.group(2).strip()}</p>")
            continue
        out.append(f"<p>{p}</p>")
    return link_scripture_refs("".join(out))


def build_poole():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("POOLE"):
        formatted = format_poole_html(txt)
        if not formatted:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))
    return write_module(
        abbr="Poole",
        description="Matthew Poole — Annotations upon the Holy Bible",
        detailed_info=(
            "<h2>Annotations upon the Holy Bible (1683–1685)</h2>"
            "<p><b>Matthew Poole</b> (1624–1679), English Puritan scholar (completed from "
            "Isaiah 59 onward by fellow Puritan divines after his death).</p>"
            "<p>Concise, judicious Reformed verse-by-verse exposition across all 66 books "
            "(1,189 chapters), formatted with styled lemma entries and tappable Scripture "
            "cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1683–1685). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/poole/)."
        ),
        rows=rows,
    )


# Gill's signature verse-phrase delimiter: "Phrase,...." or "Phrase?...." or "Phrase...."
_GILL_LEMMA_RE = re.compile(r"^(?P<lemma>[^<]{2,220}?)(?:[,;?!:]?\.{3,4})\s+(?P<rest>.+)$", re.S)


def format_gill_html(raw_html):
    raw_html = (
        raw_html.replace("\x89", "ë")
        .replace("Cornelius \ufffdapide", "Cornelius à Lapide")
        .replace("<i>", "<em>")
        .replace("</i>", "</em>")
    )
    cleaned = clean_html(raw_html)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    for idx, p in enumerate(paras):
        p = p.strip()
        if not p:
            continue
        m = _GILL_LEMMA_RE.match(p)
        if m:
            lemma = re.sub(r"\[([^\]]+)\]", r"<em>\1</em>", m.group("lemma").strip().rstrip(",;:"))
            rest = m.group("rest").strip()
            out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {rest}</p>")
            continue
        if idx == 0:
            # Fallback for Gen 1:1 style opening sentence quote
            m_first = re.match(r"^([^<]{4,140}?\.)\s+([A-Z].+)$", p, re.S)
            if m_first and len(m_first.group(1)) <= 120:
                lemma = re.sub(r"\[([^\]]+)\]", r"<em>\1</em>", m_first.group(1).rstrip("."))
                out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {m_first.group(2).strip()}</p>")
                continue
        out.append(f"<p>{p}</p>")
    return link_scripture_refs("".join(out))


def build_gill():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("GILL"):
        formatted = format_gill_html(txt)
        if not formatted:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))
    return write_module(
        abbr="Gill",
        description="John Gill — Exposition of the Entire Bible",
        detailed_info=(
            "<h2>An Exposition of the Old and New Testaments (1746–1763)</h2>"
            "<p><b>John Gill</b> (1697–1771), English Particular (Reformed) Baptist pastor "
            "and Hebraist.</p>"
            "<p>Exhaustive verse-by-verse Reformed exposition across all 66 books (1,189 chapters), "
            "formatted with green lemma headers, purple Hebrew/Greek, mobile paragraph breaks, "
            "and tappable Scripture cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1746–1763). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/gill/)."
        ),
        rows=rows,
    )


_TRAPP_VER_PREFIX_RE = re.compile(
    r"^(?:.*?(?:<br\s*/?>|\.)\s*)?(?:Ver\.?\s*\d+(?:\s*[-–—,]\s*\d+)*\.?\s+)",
    re.S,
)


# Decode Trapp legacy Windows-1255 Hebrew bytes mis-decoded as Latin-1 (0xE0..0xFA) or CP1253 Greek
_TRAPP_CP1253_TO_HEB = {}
for _b in range(0xE0, 0xFB):
    _heb = chr(0x05D0 + (_b - 0xE0))
    _TRAPP_CP1253_TO_HEB[bytes([_b]).decode("cp1253")] = _heb
_TRAPP_CP1253_TO_HEB["\uFB2A"] = "\u05E9"  # shin
_TRAPP_LAT1_TO_HEB = {chr(_b): chr(0x05D0 + (_b - 0xE0)) for _b in range(0xE0, 0xFB)}
_TRAPP_LAT1_TO_HEB["\uFB2A"] = "\u05E9"


def _decode_trapp_corrupted_hebrew(text):
    """Convert words containing U+FB2A (shin) from CP1252/CP1253-corrupted Windows-1255 to Unicode Hebrew."""
    if "\uFB2A" not in text:
        return text

    def _fix_word(m):
        w = m.group(0)
        if any("\u0370" <= ch <= "\u03FF" for ch in w):
            return "".join(_TRAPP_CP1253_TO_HEB.get(ch, ch) for ch in w)
        return "".join(_TRAPP_LAT1_TO_HEB.get(ch, ch) for ch in w)

    return re.sub(r"[^\s<>().,;:]*\uFB2A[^\s<>().,;:]*", _fix_word, text)


def format_trapp_html(raw_html):
    raw_html = re.sub(r"\s*\ufffdD\b\.?", "", raw_html).replace("\ufffd", "")
    raw_html = _decode_trapp_corrupted_hebrew(raw_html)
    cleaned = clean_html(raw_html)
    cleaned = re.sub(r"’\s+s\b", "’s", cleaned)
    cleaned = re.sub(r"'\s+s\b", "'s", cleaned)
    cleaned = re.sub(r"\s*\\\s*", " ", cleaned)
    if not cleaned:
        return ""
    plain_all = re.sub(r"<[^>]+>", "", cleaned).strip()
    if re.fullmatch(r"(?:&amp;c\.?|&c\.?|etc\.?)[.,:;]*", plain_all, re.I):
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    for idx, p in enumerate(paras):
        p = p.strip()
        if not p:
            continue
        if idx == 0:
            # Strip redundant leading "Book ch:v <KJV text> Ver. N. " when present
            m_ver = re.search(r"(?:<br\s*/?>)?\s*Ver\.?\s*\d+(?:\s*[-–—,]\s*\d+)*\.?\s+", p)
            if m_ver and m_ver.start() < 450:
                p = p[m_ver.end() :].strip()
            else:
                # Handle Book-intro cases like "Psalms 1:1 ... The Book of Psalms] ..."
                m_bk = re.match(r"^[1-3]?\s*[A-Za-z ]+\d+:\d+\s+[^<]{5,320}?\.(?=[A-Z])", p)
                if m_bk:
                    p = p[m_bk.end() :].strip()
        if idx == 0 and len(paras) >= 2 and re.match(r"^\d+\s+[A-Z]", p) and "]" not in p:
            out.append(f"<div class='verse-text'>{p}</div>")
            continue
        p = re.sub(r"<br\s*/?>", " ", p).strip()
        # Strip leading 'Ver. N. ' prefix on any paragraph before lemma matching
        p = re.sub(r"^Ver\.?\s*\d+(?:\s*[-–—,]\s*\d+)*\.?\s+", "", p)
        # Split on inline '[Lemma]' markers (ignoring '[…]' and KJV '[was]' single-word italics)
        chunks = re.split(r"(\[(?!…\])[^\]]{4,90}\])", p)
        first = chunks[0].strip()
        if first:
            m_first = re.match(r"^([^\]<]{2,110}?)\.?\]\s*(.*)$", first, re.S)
            if m_first:
                lemma = m_first.group(1).strip().rstrip(".,;:")
                body = m_first.group(2).strip()
                if body:
                    out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {body}</p>")
            else:
                out.append(f"<p>{first}</p>")
        i = 1
        while i < len(chunks):
            lemma = chunks[i][1:-1].strip().rstrip(".,;:")
            body = chunks[i + 1].strip() if i + 1 < len(chunks) else ""
            if body:
                out.append(f"<p class='entry'>{fmt_lemma(lemma)} — {body}</p>")
            i += 2
    # Skip entries that ended up with only a verse-text quote and no commentary
    if out and all(x.startswith("<div class='verse-text'>") for x in out):
        return ""
    return link_scripture_refs("".join(out))


def build_trapp():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("TRAPP"):
        formatted = format_trapp_html(txt)
        if not formatted:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, formatted))
    return write_module(
        abbr="Trapp",
        description="John Trapp — Complete Commentary on the Old and New Testaments",
        detailed_info=(
            "<h2>A Commentary or Exposition upon All the Books of the New &amp; Old Testaments (1647–1662)</h2>"
            "<p><b>John Trapp</b> (1601–1669), English Puritan clergyman famed for pithy, "
            "epigrammatic Reformed exposition praised by C. H. Spurgeon.</p>"
            "<p>Covers 65 books (1,187 chapters), formatted with green lemma headers, purple "
            "Greek/Hebrew, mobile paragraph breaks, and tappable Scripture cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1647–1662). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/trapp/)."
        ),
        rows=rows,
    )


def fetch_eebo_xml(tcp_id):
    """Download & parse a CC0 EEBO-TCP TEI P5 XML file from textcreationpartnership."""
    path = fetch_cached(
        f"https://raw.githubusercontent.com/textcreationpartnership/{tcp_id}/master/{tcp_id}.xml",
        f"eebo_{tcp_id}.xml",
    )
    txt = open(path, encoding="utf-8", errors="replace").read()
    txt = re.sub(r'\s+xmlns="[^"]+"', "", txt, count=1)
    return ET.fromstring(txt)


def render_tei_inline(el):
    """Render an EEBO-TCP TEI P5 inline element to balanced HTML (normalizing long-s and EOL hyphens)."""
    tag = el.tag
    if tag in ("pb", "milestone", "fw"):
        return ""
    if tag == "g":
        ref = el.attrib.get("ref", "")
        if ref in ("char:EOLhyphen", "char:EOLunhyphen", "char:punc", "char:cmbAbbrStroke"):
            return ""
        return html.escape((el.text or "").replace("ſ", "s"))
    if tag == "gap":
        return "[…]"
    if tag == "note":
        inner = render_tei_children(el).strip()
        return f" ({inner})" if inner else ""
    inner = render_tei_children(el)
    if not inner:
        return ""
    if tag == "hi":
        return f"<em>{inner}</em>"
    if tag in ("sup", "sub"):
        return f"<{tag}>{inner}</{tag}>"
    return inner


def render_tei_children(el):
    buf = []
    if el.text:
        buf.append(html.escape(el.text.replace("ſ", "s")))
    for ch in el:
        buf.append(render_tei_inline(ch))
        if ch.tail:
            buf.append(html.escape(ch.tail.replace("ſ", "s")))
    return "".join(buf)


_DICKSON_Q_VERSE_RE = re.compile(
    r"^(?:Vers?e?s?|Ve\.?|V)(?:\[…\]|\s|[.:▪])*\s*(?P<nums>\d{1,3}(?:\s*(?:[-–—]|,|&|and)\s*\d{1,3})*)",
    re.I,
)
_DICKSON_Q_BARE_VER_RE = re.compile(r"^(?:Vers?e?s?|Ve)\.\s+[A-Z]", re.I)
# Normalize 17th-c I->J on common Bible names so Scripture cross-refs link properly
_DICKSON_IJ_RE = re.compile(
    r"\b(I)(esus|ohn|ames|ude|udas|acob|oseph|erusalem|eremiah|oel|onah|ob|oshua|udges)\b"
)


def _norm_dickson_text(s):
    s = _DICKSON_IJ_RE.sub(lambda m: "J" + m.group(2), s)
    return s.replace("IESUS", "JESUS")


def _parse_dickson_q_verses(plain, prev_v=0):
    s = plain.strip()
    m = _DICKSON_Q_VERSE_RE.match(s)
    scan_from = 0
    if m:
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group("nums"))]
        v1 = nums[0]
        v2 = max(n for n in nums if n <= 176) if any(n <= 176 for n in nums) else v1
        if v1 < 1 or v1 > 176:
            return None
        scan_from = m.end()
    else:
        m2 = re.match(r"^(\d{1,3})\.?\s+[A-Z]", s)
        if m2:
            v1 = int(m2.group(1))
            if v1 < 1 or v1 > 176 or (prev_v and (v1 < prev_v or v1 > prev_v + 25)):
                return None
            v2 = v1
            scan_from = m2.end()
        elif _DICKSON_Q_BARE_VER_RE.match(s):
            v1 = prev_v + 1 if prev_v < 176 else 1
            v2 = v1
        else:
            return None
    # Detect embedded subsequent verse numbers inside the same <q> (e.g. "... 2. But his delight ...")
    cur = v2
    for em in re.finditer(r"(?:^|\s)(\d{1,3})\.\s+[A-Z]", s[scan_from:]):
        nv = int(em.group(1))
        if cur < nv <= cur + 2 and nv <= 176:
            cur = nv
    return (v1, cur)


def _format_dickson_q(q_html):
    q = _norm_dickson_text(q_html.strip())
    # Fix 17th-c drop-cap words after leading "Ver. 1." (e.g. "<em>Ver. 1.</em> BLessed" -> "Blessed")
    q = re.sub(
        r"^((?:<em>)?(?:Vers?e?s?|Ve\.?|V)\.?\s*\d{1,3}\.?(?:</em>)?\s+)([A-Z]{2})([a-z])",
        lambda m: m.group(1) + m.group(2)[0] + m.group(2)[1].lower() + m.group(3),
        q,
    )
    return normalize_small_caps_start(q)


def _format_dickson_p(p_html):
    p = _norm_dickson_text(p_html.strip())
    if not p:
        return ""
    p = normalize_small_caps_start(p)
    # Epistles style: "<em>A Servant] Argument</em> 1. ..." or "A Servant] Argument 1. ..." -> green lemma entry
    m_lem = re.match(r"^(?P<open><em>)?(?P<lem>[^\]<]{2,95}?)\](?P<close></em>)?\s*(?P<rest>.+)$", p, re.S)
    if m_lem and "[" not in m_lem.group("lem"):
        lemma = normalize_small_caps_start(m_lem.group("lem").strip().rstrip(".,;:"))
        rest = m_lem.group("rest").strip()
        if m_lem.group("open") and not m_lem.group("close"):
            rest = "<em>" + rest
        rest = balance_inline_tags(rest)
        return f"<p class='entry'>{fmt_lemma(lemma)} — {rest}</p>"
    return f"<p>{p}</p>"


def _iter_dickson_chapter_blocks(chap_el):
    for ch in chap_el:
        t = ch.tag
        if t in ("pb", "trailer", "fw"):
            continue
        if t == "div":
            dt = ch.attrib.get("type", "").lower()
            if dt in ("section", "part", "verse", "body_of_epistle", "summary"):
                yield from _iter_dickson_chapter_blocks(ch)
            continue
        if t == "head":
            txt = re.sub(r"\s+", " ", render_tei_children(ch)).strip()
            if txt:
                yield ("head", txt)
        elif t == "argument":
            ps = ch.findall(".//p") or [ch]
            for p in ps:
                txt = re.sub(r"\s+", " ", render_tei_children(p)).strip()
                if txt:
                    yield ("arg", txt)
        elif t in ("epigraph", "q"):
            txt = re.sub(r"\s+", " ", render_tei_children(ch)).strip()
            plain = re.sub(r"<[^>]+>", "", html.unescape(txt)).strip()
            if plain:
                yield ("q", plain, txt)
        elif t == "p":
            txt = re.sub(r"\s+", " ", render_tei_children(ch)).strip()
            if txt:
                yield ("p", txt)
        elif t == "list":
            for it in ch.findall(".//item"):
                txt = re.sub(r"\s+", " ", render_tei_children(it)).strip()
                if txt:
                    yield ("p", txt)


def _collect_dickson_chapter(buckets, bnum, cnum, chap_el, heading_prefix=None):
    arg_parts = []
    cur_v = None
    cur_parts = []
    prev_v = 0
    acrostic_head = None

    def flush_v():
        nonlocal cur_v, cur_parts
        if cur_v and cur_parts:
            body = link_scripture_refs("".join(cur_parts))
            if heading_prefix:
                body = fmt_heading(heading_prefix) + body
            buckets.setdefault((bnum, cnum, cur_v[0], cnum, cur_v[1]), []).append(body)
        cur_v = None
        cur_parts = []

    for blk in _iter_dickson_chapter_blocks(chap_el):
        kind = blk[0]
        if kind == "head":
            plain_h = re.sub(r"<[^>]+>", "", html.unescape(blk[1])).strip()
            # Keep Psalm 119 Hebrew acrostics (ALEPH., BETH., ...) and meaningful subheads
            if re.fullmatch(r"(?:CHAP(?:TER)?|PSAL(?:M)?)\.?\s*[0-9IVXLCDM]+\.?.*", plain_h, re.I):
                continue
            if len(plain_h) <= 45 and plain_h.rstrip(".").isalpha() and plain_h.isupper():
                acrostic_head = fmt_heading(plain_h.rstrip("."))
            elif cur_v is None and len(plain_h) > 12 and not plain_h.upper().startswith(("A BRIEF EXPLIC", "THE EPISTLE")):
                arg_parts.append(fmt_heading(_norm_dickson_text(plain_h)))
        elif kind == "arg":
            arg_parts.append(_format_dickson_p(blk[1]))
        elif kind == "q":
            _, plain, q_html = blk
            vr = _parse_dickson_q_verses(plain, prev_v)
            q_clean = _format_dickson_q(q_html)
            if vr:
                flush_v()
                cur_v = vr
                prev_v = vr[1]
                if acrostic_head:
                    cur_parts.append(acrostic_head)
                    acrostic_head = None
                cur_parts.append(f"<div class='verse-text'>{q_clean}</div>")
            else:
                target = cur_parts if cur_v else arg_parts
                target.append(f"<div class='verse-text'>{q_clean}</div>")
        elif kind == "p":
            fp = _format_dickson_p(blk[1])
            if not fp:
                continue
            if cur_v:
                cur_parts.append(fp)
            else:
                arg_parts.append(fp)

    flush_v()
    if arg_parts:
        label = "Psalm Argument" if bnum == 230 else "Chapter Argument"
        if heading_prefix:
            label = f"{heading_prefix} — {label}"
        arg_html = link_scripture_refs(fmt_heading(label) + "".join(arg_parts))
        buckets.setdefault((bnum, cnum, 0, cnum, 0), []).append(arg_html)


def build_dickson():
    """Build David Dickson's Complete Commentaries (Psalms, Matthew, All 21 NT Epistles) from EEBO-TCP CC0 XML."""
    buckets = OrderedDict()

    # 1. Psalms (all 150 across 3 volumes: A35941, A35945, A35943)
    for tid in ("A35941", "A35945", "A35943"):
        root = fetch_eebo_xml(tid)
        if tid == "A35941":
            # General preface to the Book of Psalms (direct <p> children of <div type="text">)
            text_div = next((d for d in root.iter("div") if d.attrib.get("type") == "text"), None)
            if text_div is not None:
                intro_ps = [_format_dickson_p(re.sub(r"\s+", " ", render_tei_children(c)).strip())
                            for c in text_div if c.tag == "p"]
                intro_ps = [p for p in intro_ps if p]
                if intro_ps:
                    buckets.setdefault((230, 0, 0, 0, 0), []).append(
                        link_scripture_refs(fmt_heading("Preface to the Book of Psalms") + "".join(intro_ps))
                    )
        for d in root.iter("div"):
            if d.attrib.get("type", "").lower() == "psalm":
                cnum = int(d.attrib["n"])
                _collect_dickson_chapter(buckets, 230, cnum, d)

    # 2. Matthew (all 28 chapters in A35949; use sequential index because 1651 printer misprinted ch 26 as VI)
    r_mat = fetch_eebo_xml("A35949")
    mat_intro_div = next((d for d in r_mat.iter("div") if d.attrib.get("type") == "part"), None)
    if mat_intro_div is not None:
        intro_ps = [_format_dickson_p(re.sub(r"\s+", " ", render_tei_children(c)).strip())
                    for c in mat_intro_div if c.tag == "p"]
        intro_ps = [p for p in intro_ps if p]
        if intro_ps:
            buckets.setdefault((470, 0, 0, 0, 0), []).append(
                link_scripture_refs(fmt_heading("Argument of the Gospel of Matthew") + "".join(intro_ps))
            )
    mat_chs = [d for d in r_mat.iter("div") if d.attrib.get("type") == "chapter"]
    assert len(mat_chs) == 28, f"Expected 28 Matthew chapters in A35949, got {len(mat_chs)}"
    for cnum, cel in enumerate(mat_chs, 1):
        _collect_dickson_chapter(buckets, 470, cnum, cel)

    # 3. All 21 NT Epistles in A35951 (Rom-Jude; Hebrews appears twice: Analytical Exposition + Observations)
    epistle_specs = [
        (520, None), (530, None), (540, None), (550, None), (560, None),
        (570, None), (580, None), (590, None), (600, None), (610, None),
        (620, None), (630, None), (640, None),
        (650, "Analytical Exposition"), (650, "Observations"),
        (660, None), (670, None), (680, None), (690, None), (700, None),
        (710, None), (720, None),
    ]
    r_ep = fetch_eebo_xml("A35951")
    lets = [d for d in r_ep.iter("div") if d.attrib.get("type") == "letter"]
    assert len(lets) == len(epistle_specs), f"Expected {len(epistle_specs)} letters in A35951, got {len(lets)}"
    for (bnum, hprefix), lel in zip(epistle_specs, lets):
        chs = [d for d in lel.iter("div") if d.attrib.get("type") == "chapter"]
        if not chs:
            _collect_dickson_chapter(buckets, bnum, 1, lel, heading_prefix=hprefix)
        else:
            # Capture pre-chapter book contents/argument
            intro_ps = []
            for ch in lel:
                if ch.tag == "div" and ch.attrib.get("type") == "chapter":
                    break
                if ch.tag == "argument":
                    for p in ch.findall(".//p") or [ch]:
                        fp = _format_dickson_p(re.sub(r"\s+", " ", render_tei_children(p)).strip())
                        if fp:
                            intro_ps.append(fp)
                elif ch.tag == "p":
                    fp = _format_dickson_p(re.sub(r"\s+", " ", render_tei_children(ch)).strip())
                    if fp:
                        intro_ps.append(fp)
            if intro_ps:
                title = f"{hprefix} — Argument of the Epistle" if hprefix else "Argument of the Epistle"
                buckets.setdefault((bnum, 0, 0, 0, 0), []).append(
                    link_scripture_refs(fmt_heading(title) + "".join(intro_ps))
                )
            for cnum, cel in enumerate(chs, 1):
                _collect_dickson_chapter(buckets, bnum, cnum, cel, heading_prefix=hprefix)

    # Clamp any out-of-range verse (e.g. 3 John 1:15 -> 1:14, second half of v.14 in 1659 edition)
    mv = get_max_verses()
    clamped_buckets = OrderedDict()
    for (b, c1, v1, c2, v2), chunks in buckets.items():
        if c1 > 0 and c1 == c2:
            max_v = mv.get((b, c1), 176)
            if v1 > max_v:
                v1 = max_v
            if v2 > max_v:
                v2 = max_v
        clamped_buckets.setdefault((b, c1, v1, c2, v2), []).extend(chunks)

    rows = []
    for (b, c1, v1, c2, v2), chunks in clamped_buckets.items():
        dedup = list(dict.fromkeys(chunks))
        body_html = "<hr>".join(dedup)
        is_prec = 1 if (v1 == 0 or c2 > c1 or v2 > v1) else 0
        rows.append((b, c1, v1, c2, v2, is_prec, body_html))

    expanded_rows, fragments = expand_ranges_with_fragments(rows)
    return write_module(
        abbr="Dickson-c",
        description="David Dickson — Complete Commentaries (Psalms, Matthew & Epistles)",
        detailed_info=(
            "<h2>Complete Commentaries (Psalms, Matthew &amp; All 21 NT Epistles)</h2>"
            "<p><b>David Dickson</b> (1583–1663), Scottish Covenanter divine, Professor of "
            "Divinity at Glasgow and Edinburgh, and architect of the 1650s Scottish commentary series.</p>"
            "<p>Covers 23 biblical books: all 150 Psalms (3 vols, 1653–1655), Matthew (1651), "
            "and all 21 New Testament Epistles from Romans to Jude (1659, including both the "
            "Analytical Exposition and full Observations on Hebrews).</p>"
            "<p>Public domain (CC0). Built directly from EEBO-TCP TEI P5 XML "
            "(https://github.com/textcreationpartnership: A35941, A35945, A35943, A35949, A35951) "
            "with modernized long-s/hyphenation, styled lemma headers, and tappable Scripture cross-references.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1651–1659). Built from CC0 EEBO-TCP TEI P5 XML "
            "(https://github.com/textcreationpartnership: A35941, A35945, A35943, A35949, A35951)."
        ),
        rows=expanded_rows,
        fragments=fragments,
    )


def format_scott_html(raw_html):
    """Format Thomas Scott's Psalms notes with green verse lemmas, red headings, and clean spacing."""
    # Fix 14 upstream OCR angle-bracket corruptions in SI-TSCOTT (double-escaped &amp;lt;/&amp;gt;)
    raw_html = (
        raw_html.replace("&amp;lt;", "<")
        .replace("&amp;gt;", ">")
        .replace("Th< leaders", "The leaders")
        .replace("shadows >f", "shadows of")
        .replace("restored ti> prosperity", "restored to prosperity")
        .replace("(Mar<r.", "(Marg.")
        .replace('with n>"\'id', "with David")
        .replace("on >arth", "on earth")
        .replace("title, >rnn ,", "title, Ps. cx.,")
        .replace("our < ternal", "our eternal")
        .replace('particles >fi and ">', 'particles "if" and "not"')
        .replace("('>)", "(v. 5)")
        .replace("mo<t beautiful", "most beautiful")
    )
    raw_html = re.sub(r"\)\s*<\s+(?=[A-Z])", ") ", raw_html)
    cleaned = clean_html(raw_html)
    if not cleaned:
        return ""
    paras = re.findall(r"<p>(.*?)</p>", cleaned, re.S)
    if not paras:
        paras = [cleaned]
    out = []
    seen_notes = False
    for p in paras:
        # Collapse line-break OCR artifacts & fix spacing around punctuation
        p = re.sub(r"<br\s*/?>", " ", p)
        p = re.sub(r"\s+", " ", p).strip()
        plain = re.sub(r"<[^>]+>", "", p).strip()
        if not plain or plain in (".", ",", ":", ";"):
            if seen_notes and out and not out[-1].startswith("<h4>"):
                out.append(f"<hr>{fmt_heading('Practical Observations')}")
                seen_notes = False
            continue
        if re.fullmatch(r"NOTES\.?", plain, re.I):
            continue
        if re.fullmatch(r"PRACTICAL OBSERVATIONS\.?", plain, re.I):
            out.append(f"<hr>{fmt_heading('Practical Observations')}")
            seen_notes = False
            continue
        # Strip leading redundant "Psalms 1:1-6. " header before "V. 1-3." or "Title."
        p = re.sub(r"^Psalms?\s+\d+:\d+(?:\s*[-–—]\s*\d+)?\.?\s*", "", p)
        # Normalize OCR "V. 1- 3." / "V.I." / "Title." leading verse markers
        m_v = re.match(
            r"^(?P<lem>(?:V(?:ers?)?\.?\s*[0-9I]+(?:\s*[-–—,]\s*\d+)*|Title)\.?)\s+(?P<rest>.+)$",
            p,
            re.S,
        )
        if m_v:
            lem = re.sub(r"\s*-\s*", "–", m_v.group("lem").replace("V.I.", "V. 1.").strip())
            out.append(f"<p class='entry'>{fmt_lemma(lem)} {m_v.group('rest').strip()}</p>")
            seen_notes = True
            continue
        out.append(f"<p>{p}</p>")
    return link_scripture_refs("".join(out))


def build_scott_psalms():
    """Build Thomas Scott's Explanatory Notes on the Psalms (1788) from SermonIndex PD archive."""
    rows = []
    for b, c1, _v1, _c2, _v2, txt in load_si_rows("TSCOTT"):
        formatted = format_scott_html(txt)
        if not formatted:
            continue
        rows.append((b, c1, 0, c1, 0, 1, formatted))
    return write_module(
        abbr="ScottPs-c",
        description="Thomas Scott — Explanatory Notes on the Psalms (1788)",
        detailed_info=(
            "<h2>Explanatory Notes and Practical Observations on the Psalms (1788–1792)</h2>"
            "<p><b>Thomas Scott</b> (1747–1821), Reformed Anglican rector of Aston Sandford "
            "and successor to John Newton at Olney.</p>"
            "<p>Detailed verse-by-verse notes and Practical Observations covering 149 Psalms "
            "(Psalm 59 absent in upstream digitization), formatted with styled verse lemmas, "
            "section dividers, and tappable Scripture cross-references. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1788–1792). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/tscott/)."
        ),
        rows=rows,
    )


# Explicit chapter-to-Bible mapping for Christopher Ness's thematic volumes (Vol 1 & Vol 4 Part 1)
_NESS_VOL1_TARGETS = {
    1: [(10, 1)], 2: [(10, 2)], 4: [(10, 2)], 5: [(10, 2)], 6: [(10, 3)],
    7: [(10, 4)], 8: [(10, 5)], 9: [(10, 6)], 10: [(10, 12)], 11: [(10, 24)],
    12: [(10, 25)], 13: [(10, 37)], 14: [(10, 39)], 15: [(10, 45)],
    16: [(20, 1)], 17: [(20, 12)], 18: [(20, 15)], 19: [(40, 14)], 20: [(50, 34)],
}
_NESS_VOL4_P1_TARGETS = [
    (500, 1), (500, 1), (470, 1), (490, 2), (490, 2), (470, 11), (490, 3), (500, 2),
    (480, 1), (470, 11), (500, 3), (500, 4), (470, 12), (470, 5), (480, 7), (470, 13),
    (470, 13), (470, 8), (470, 9), (470, 9), (480, 6), (470, 14), (470, 10), (470, 16),
    (470, 17), (480, 9), (500, 10), (500, 11), (470, 25), (470, 26), (470, 27), (470, 27),
    (470, 27), (470, 27), (470, 27), (470, 28), (470, 28), (490, 24), (500, 20), (500, 21),
]
_NESS_HEAD_BOOK_RE = re.compile(
    r"\b(?P<book>1\s*Sam(?:uel)?|2\s*Sam(?:uel)?|1\s*Kin(?:gs)?|2\s*Kin(?:gs)?|"
    r"2\s*Chron(?:icles)?|Joshua|Judges|Ruth|Jonah|Nahum|Daniel|Dan|Ezra|Esther|"
    r"Nehemiah|Isa(?:iah)?|Haggai|Zechariah|Luke)\b\.?\s*"
    r"(?:CHAP(?:TER)?\.?\s*(?:the\s+first\b|(?P<ch>[0-9IVXLCDM]+(?:\s*(?:,|and|[-–—])\s*[0-9IVXLCDM]+)*)))?",
    re.I,
)
_NESS_BOOK_MAP = {
    "joshua": 60, "judges": 70, "ruth": 80,
    "1 sam": 90, "1 samuel": 90, "2 sam": 100, "2 samuel": 100,
    "1 kin": 110, "1 kings": 110, "2 kin": 120, "2 kings": 120,
    "2 chron": 140, "2 chronicles": 140, "ezra": 150, "nehemiah": 160,
    "esther": 190, "isa": 290, "isaiah": 290, "dan": 340, "daniel": 340,
    "jonah": 390, "nahum": 410, "haggai": 440, "zechariah": 450, "luke": 490,
}


def _parse_ness_head_targets(head_plain, default_book=None, n_attr=""):
    """Extract all (book_num, chapter_num) targets named in a Ness chapter heading."""
    targets = []
    for m in _NESS_HEAD_BOOK_RE.finditer(head_plain):
        bkey = re.sub(r"\s+", " ", m.group("book").lower().strip())
        bnum = _NESS_BOOK_MAP.get(bkey)
        if not bnum:
            continue
        ch_str = m.group("ch")
        if ch_str:
            for tok in re.findall(r"[0-9]+|[IVXLCDM]+", ch_str, re.I):
                c = parse_roman_or_int(tok)
                if 1 <= c <= MAX_CHAPS[bnum] and (bnum, c) not in targets:
                    targets.append((bnum, c))
        elif "the first" in m.group(0).lower():
            if (bnum, 1) not in targets:
                targets.append((bnum, 1))
        elif (bnum, 1) not in targets:
            targets.append((bnum, 1))
    if targets:
        return targets
    if default_book:
        # Handle multi-chapter n_attr like '14-19' or Roman lists like 'CHAP. XI, XII.'
        m_rng = re.fullmatch(r"(\d+)\s*-\s*(\d+)", n_attr.strip())
        if m_rng:
            c1, c2 = int(m_rng.group(1)), int(m_rng.group(2))
            return [(default_book, c) for c in range(c1, min(c2, MAX_CHAPS[default_book]) + 1)]
        m_ch = re.search(r"CHAP(?:TER)?\.?\s*([0-9IVXLCDM]+(?:\s*,\s*[0-9IVXLCDM]+)*)", head_plain, re.I)
        if m_ch:
            out = []
            for tok in re.findall(r"[0-9]+|[IVXLCDM]+", m_ch.group(1), re.I):
                c = parse_roman_or_int(tok)
                if 1 <= c <= MAX_CHAPS[default_book] and (default_book, c) not in out:
                    out.append((default_book, c))
            if out:
                return out
        if n_attr.strip().isdigit():
            c = int(n_attr.strip())
            if 1 <= c <= MAX_CHAPS[default_book]:
                return [(default_book, c)]
    return []


def _render_ness_div(div_el):
    """Render a Christopher Ness chapter/appendix TEI div to clean MyBible HTML."""
    parts = []
    for ch in div_el:
        t = ch.tag
        if t in ("pb", "trailer", "fw"):
            continue
        if t == "head":
            ht = _norm_dickson_text(re.sub(r"\s+", " ", render_tei_children(ch)).strip())
            if ht:
                parts.append(fmt_heading(ht))
        elif t == "div":
            sub = _render_ness_div(ch)
            if sub:
                parts.append(sub)
        elif t == "argument":
            for p in ch.findall(".//p") or [ch]:
                pt = _norm_dickson_text(re.sub(r"\s+", " ", render_tei_children(p)).strip())
                if pt:
                    parts.append(f"<div class='verse-text'>{normalize_small_caps_start(pt)}</div>")
        elif t in ("q", "epigraph"):
            qt = _norm_dickson_text(re.sub(r"\s+", " ", render_tei_children(ch)).strip())
            if qt:
                parts.append(f"<div class='verse-text'>{normalize_small_caps_start(qt)}</div>")
        elif t == "p":
            pt = _norm_dickson_text(re.sub(r"\s+", " ", render_tei_children(ch)).strip())
            if pt:
                parts.append(f"<p>{normalize_small_caps_start(pt)}</p>")
        elif t == "list":
            for it in ch.findall(".//item"):
                pt = _norm_dickson_text(re.sub(r"\s+", " ", render_tei_children(it)).strip())
                if pt:
                    parts.append(f"<p>{normalize_small_caps_start(pt)}</p>")
    return link_scripture_refs("".join(parts))


def build_ness():
    """Build Christopher Ness's History & Mystery of the OT & NT (1696) from EEBO-TCP CC0 XML (A52807)."""
    root = fetch_eebo_xml("A52807")
    buckets = OrderedDict()  # (bnum, cnum) -> list of HTML chunks
    fragments = OrderedDict()

    def add_target_html(targets, html_chunk, frag_key=None):
        if not html_chunk or not targets:
            return
        if len(targets) > 1 and frag_key:
            fid = f"n_{frag_key}"
            fragments[fid] = html_chunk
            inc = f"<!-- INCLUDE({fid}) TEXTUAL(true) -->"
            for b, c in targets:
                buckets.setdefault((b, c), []).append(inc)
        else:
            for b, c in targets:
                buckets.setdefault((b, c), []).append(html_chunk)

    frag_seq = 0

    def next_fkey():
        nonlocal frag_seq
        frag_seq += 1
        return str(frag_seq)

    # Vol 1: Creation to Moses (19 chapters)
    v1 = next(d for d in root.iter("div") if d.attrib.get("type") == "volume" and d.attrib.get("n") == "1")
    for c_el in (d for d in v1.iter("div") if d.attrib.get("type") == "chapter"):
        cn = int(c_el.attrib["n"]) if c_el.attrib.get("n", "").isdigit() else 0
        tgs = _NESS_VOL1_TARGETS.get(cn)
        if tgs:
            add_target_html(tgs, _render_ness_div(c_el))

    # Vol 2: Joshua, Judges, Ruth, 1 Samuel, 2 Samuel 1-11
    v2 = next(d for d in root.iter("div") if d.attrib.get("type") == "volume" and d.attrib.get("n") == "2")
    for ch in v2:
        if ch.tag != "div":
            continue
        dt = ch.attrib.get("type", "")
        if dt == "chapter":
            hd = " ".join("".join(ch.find("head").itertext()).replace("ſ", "s").split()) if ch.find("head") is not None else ""
            tgs = _parse_ness_head_targets(hd, default_book=60, n_attr=ch.attrib.get("n", ""))
            add_target_html(tgs, _render_ness_div(ch), next_fkey())
        elif dt in (
            "commentary_on_the_book_of_Judges", "commentary_on_the_book_of_Ruth",
            "commentary_on_n1_Samuel", "commentary_on_n2_Samuel",
        ):
            def_b = {
                "commentary_on_the_book_of_Judges": 70,
                "commentary_on_the_book_of_Ruth": 80,
                "commentary_on_n1_Samuel": 90,
                "commentary_on_n2_Samuel": 100,
            }[dt]
            for c_el in (d for d in ch.iter("div") if d.attrib.get("type") == "chapter"):
                hd = " ".join("".join(c_el.find("head").itertext()).replace("ſ", "s").split()) if c_el.find("head") is not None else ""
                tgs = _parse_ness_head_targets(hd, default_book=def_b, n_attr=c_el.attrib.get("n", ""))
                add_target_html(tgs, _render_ness_div(c_el), next_fkey())

    # Vol 3: 2 Sam 12-24, 1-2 Kings, Appendix (Jonah, Nahum, 2 Chron, Daniel, Esther, Ezra, Nehemiah)
    v3 = next(d for d in root.iter("div") if d.attrib.get("type") == "volume" and d.attrib.get("n") == "3")
    for sub_type, def_b in (
        ("continuation_of_commentary_on_n2_Samuel", 100),
        ("commentary_on_n1_and_2_Kings", 110),
        ("appendix", None),
    ):
        sub_div = next((d for d in v3.iter("div") if d.attrib.get("type") == sub_type), None)
        if sub_div is None:
            continue
        for c_el in (d for d in sub_div.iter("div") if d.attrib.get("type") == "chapter"):
            hd = " ".join("".join(c_el.find("head").itertext()).replace("ſ", "s").split()) if c_el.find("head") is not None else ""
            if "apocrypha" in hd.lower() and "luke" not in hd.lower():
                continue
            if "conclusion of daniel" in hd.lower() or "conelusion of daniel" in hd.lower():
                tgs = [(340, 12)]
            else:
                tgs = _parse_ness_head_targets(hd, default_book=def_b, n_attr=c_el.attrib.get("n", ""))
            add_target_html(tgs, _render_ness_div(c_el), next_fkey())

    # Ezekiel's Temple & City Appendix (between Vol 3 & Vol 4)
    for app in root.iter("div"):
        if app.attrib.get("type") == "appendix" and app.find("head") is not None:
            hd = " ".join("".join(app.find("head").itertext()).replace("ſ", "s").split())
            if "ezekiel" in hd.lower():
                add_target_html([(330, 40)], _render_ness_div(app))

    # Vol 4 Part 1: Life of Christ (40 chronological chapters mapped across the Gospels)
    p1 = next(d for d in root.iter("div") if d.attrib.get("type") == "part" and d.attrib.get("n") == "1")
    p1_chs = [d for d in p1.iter("div") if d.attrib.get("type") == "chapter"]
    for idx, c_el in enumerate(p1_chs):
        if idx < len(_NESS_VOL4_P1_TARGETS):
            add_target_html([_NESS_VOL4_P1_TARGETS[idx]], _render_ness_div(c_el))

    # Vol 4 Part 2: Acts 1-28 + Apostolic Epistles & Revelation
    p2 = next(d for d in root.iter("div") if d.attrib.get("type") == "part" and d.attrib.get("n") == "2")
    p2_chs = [d for d in p2.iter("div") if d.attrib.get("type") == "chapter"]
    for idx, c_el in enumerate(p2_chs, 1):
        if 1 <= idx <= 28:
            tgs = [(510, idx)]
        elif idx == 29:
            tgs = [(520, 1)]
        else:
            tgs = [(730, 1)]
        add_target_html(tgs, _render_ness_div(c_el))

    rows = []
    for (b, c), chunks in buckets.items():
        # If multiple chunks exist for same (b, c), inline any fragment references so MyBible INCLUDE stays pure
        resolved = []
        for ch in chunks:
            m_inc = re.match(r"^<!-- INCLUDE\(([^)]+)\) TEXTUAL\(true\) -->$", ch)
            if m_inc and len(chunks) > 1:
                resolved.append(fragments[m_inc.group(1)])
            else:
                resolved.append(ch)
        dedup = list(dict.fromkeys(resolved))
        body = dedup[0] if len(dedup) == 1 else "<hr>".join(dedup)
        rows.append((b, c, 0, c, 0, 1, body))

    # Drop any fragments that were inlined and are no longer referenced
    used_fids = {
        m.group(1)
        for r in rows
        for m in [re.match(r"^<!-- INCLUDE\(([^)]+)\) TEXTUAL\(true\) -->$", r[6])]
        if m
    }
    fragments = OrderedDict((k, v) for k, v in fragments.items() if k in used_fids)

    return write_module(
        abbr="Ness-c",
        description="Christopher Ness — History & Mystery of the OT & NT (1696)",
        detailed_info=(
            "<h2>A Compleat History and Mystery of the Old and New Testament (4 Vols, 1696)</h2>"
            "<p><b>Christopher Ness</b> (1621–1705), English Puritan Nonconformist minister "
            "and author of <i>An Antidote Against Arminianism</i>.</p>"
            "<p>Four-volume typological, historical, and practical Puritan commentary spanning "
            "Genesis through Revelation (284 chapters across 27+ biblical books, including complete "
            "chapter-by-chapter exposition of Joshua–Nehemiah, Esther, Jonah, the Life of Christ, "
            "and Acts 1–28).</p>"
            "<p>Public domain (CC0). Built directly from EEBO-TCP TEI P5 XML "
            "(https://github.com/textcreationpartnership/A52807) with normalized long-s/hyphenation "
            "and tappable Scripture cross-references.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1696). Built from CC0 EEBO-TCP TEI P5 XML "
            "(https://github.com/textcreationpartnership/A52807)."
        ),
        rows=rows,
        fragments=fragments,
    )


class TagBalanceChecker(HTMLParser):
    VOID = {"br", "hr", "img", "input", "meta", "link"}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"unexpected </{tag}> (stack={self.stack[-3:]})")
        else:
            self.stack.pop()


def check_balanced_html(html_str):
    p = TagBalanceChecker()
    p.feed(html_str)
    if p.errors or p.stack:
        return p.errors + ([f"unclosed {p.stack}"] if p.stack else [])
    return []


import build_kjv
import build_mather
import build_strongs
import build_tfr
import build_xref


def build_haydock_apoc():
    """Build HaydockApoc-c.commentaries.zip — George Leo Haydock's 1859 Apocrypha/Deuterocanon commentary."""
    apoc_cache = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/apoc_comm_cache"
    os.makedirs(apoc_cache, exist_ok=True)
    whl_path = os.path.join(apoc_cache, "the_catholic_bible.whl")
    if not os.path.exists(whl_path):
        whl_url = (
            "https://files.pythonhosted.org/packages/e5/df/"
            "adc6a3476b1ee2f59e58d41779f2bf1640f81d045958eb2a5fc93e5c0675/"
            "the_catholic_bible-2.0.0-py3-none-any.whl"
        )
        req = urllib.request.Request(whl_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=90) as r:
            open(whl_path, "wb").write(r.read())

    with zipfile.ZipFile(whl_path) as zf:
        entries = json.loads(zf.read("catholic_bible/data/commentary/haydock.json").decode("utf-8"))["entries"]

    mv = get_max_verses()
    direct_map = {"TOB": 170, "JDT": 180, "WIS": 270, "SIR": 280, "1MA": 462, "2MA": 464}
    grouped = OrderedDict()  # (bnum, ch, v) -> [html_para, ...]

    def fmt_haydock_note(body_html, vulgate_note=""):
        # Strip leaked verse-number/tag fragments at start (e.g. '7.</strong> ') & balance inline tags
        t = re.sub(r"\s+", " ", body_html).strip()
        t = re.sub(r"^(?:Ver\.?\s*)?\d+\.?\s*</strong>\s*", "", t, flags=re.I)
        t = re.sub(r"<strong>(.*?)</strong>", r"<b>\1</b>", t)
        t = re.sub(r"</?strong>", "", t)
        t = balance_inline_tags(t)
        t = re.sub(
            r"^(?:<em>([^<]{1,80})</em>)",
            lambda m: fmt_lemma(m.group(1)),
            t,
        )
        t = re.sub(
            r"—\s*<em>([^<]{1,80})</em>",
            lambda m: "— " + fmt_lemma(m.group(1)),
            t,
        )
        prefix = f"<em>({vulgate_note})</em> " if vulgate_note else ""
        return f"<p>{prefix}{link_scripture_refs(style_lang_and_orig(t))}</p>"

    for e in entries:
        b, c_s, v_s = e["start"].split(".")
        c, v = int(c_s), int(v_s)
        body = (e.get("body") or {}).get("en-US", "").strip()
        if not body:
            continue
        tb = tc = tv = None
        v_note = ""
        if b in direct_map:
            tb, tc, tv = direct_map[b], c, v
        elif b == "BAR":
            if 1 <= c <= 5:
                tb, tc, tv = 320, c, v
            elif c == 6:
                tb, tc, tv = 315, 1, v
        elif b == "EST":
            if (c == 10 and v >= 4) or (11 <= c <= 16):
                tb, tc, tv = 192, c - 9, v
                v_note = f"KJV/Vulg. Esth. {c}:{v}"
        elif b == "DAN":
            if c == 3 and 24 <= v <= 90:
                tb, tc, tv = 323, 1, v - 23
                v_note = f"Vulg. Dan. 3:{v}"
            elif c == 13:
                tb, tc, tv = 325, 1, v
            elif c == 14:
                tb, tc, tv = 345, 1, v
        if tb is None:
            continue
        max_v = mv.get((tb, tc), 176)
        if tv > max_v:
            v_note = f"Vulgate {c}:{v}"
            tv = max_v
        grouped.setdefault((tb, tc, tv), []).append(fmt_haydock_note(body, v_note))

    rows = [(b, c, v, c, v, 0, "".join(parts)) for (b, c, v), parts in grouped.items()]
    description = "George Leo Haydock — Apocrypha / Deuterocanonical Commentary (1859)"
    detailed_info = (
        "<h2>George Leo Haydock — Commentary on the Apocrypha / Deuterocanon (1859)</h2>"
        "<p>Verse-by-verse notes compiled by <b>Rev. George Leo Haydock</b> (1811–1859, drawing on Calmet, "
        "Menochius, Tirinus, and the Church Fathers) covering all <b>12 Deuterocanonical / Apocrypha books</b> "
        "in the Latin Vulgate: Tobit, Judith, Additions to Esther, Wisdom of Solomon, Ecclesiasticus (Sirach), "
        "Baruch, Epistle of Jeremy, Song of the Three, Susanna, Bel and the Dragon, 1 Maccabees, and 2 Maccabees "
        "(1–2 Esdras and Prayer of Manasses are outside the Vulgate canon).</p>"
        "<p><em>Note:</em> Catholic commentary tradition; included as a clean, non-OCR verse-by-verse companion "
        "for the Apocrypha books in <b>KJV</b>. Vulgate verses beyond KJV chapter lengths are preserved under the "
        "chapter's closing verse with a <em>(Vulgate c:v)</em> note.</p>"
    )
    origin = (
        f"{UPDATE_DATE} Public domain 1859 Edward Dunigan & Brother English transcription of Haydock's "
        "Catholic Bible Commentary (Deuterocanonical books), mapped to KJV Apocrypha versification."
    )
    return write_module("HaydockApoc-c", description, detailed_info, origin, rows)


def verify_bible_module(mod, zip_path):
    """Verify Bible + bundled Footnotes ZIP module against MyBible spec."""
    with zipfile.ZipFile(zip_path) as zf:
        names = sorted(zf.namelist())
        assert len(names) == 2, f"Expected Bible + Footnotes in {mod['file_name']}, got {names}"
        bible_name = [n for n in names if not n.endswith(".commentaries.SQLite3")][0]
        fn_name = [n for n in names if n.endswith(".commentaries.SQLite3")][0]
        tmp_b = os.path.join(CACHE_DIR, f"verify_{bible_name}")
        tmp_f = os.path.join(CACHE_DIR, f"verify_{fn_name}")
        open(tmp_b, "wb").write(zf.read(bible_name))
        open(tmp_f, "wb").write(zf.read(fn_name))

    con = sqlite3.connect(tmp_b)
    fcon = sqlite3.connect(tmp_f)
    binfo = dict(con.execute("SELECT name, value FROM info").fetchall())
    finfo = dict(fcon.execute("SELECT name, value FROM info").fetchall())
    assert binfo["strong_numbers"] == "true"
    assert finfo["is_footnotes"] == "true"

    vcnt = con.execute("SELECT COUNT(*) FROM verses").fetchone()[0]
    bcnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM verses").fetchone()[0]
    assert vcnt == 36825 and bcnt == 81, f"Expected 36825 verses / 81 books (66 + 15 Apocrypha), got {vcnt}/{bcnt}"

    # Verify gapless 1-based chapters and verses for all 81 books
    for (bnum,) in con.execute("SELECT book_number FROM books ORDER BY sorting_order"):
        chaps = [r[0] for r in con.execute("SELECT DISTINCT chapter FROM verses WHERE book_number=? ORDER BY chapter", (bnum,))]
        assert chaps == list(range(1, len(chaps) + 1)), f"Chapter gap in book {bnum}: {chaps}"
        for ch in chaps:
            vs = [r[0] for r in con.execute("SELECT verse FROM verses WHERE book_number=? AND chapter=? ORDER BY verse", (bnum, ch))]
            assert vs == list(range(1, len(vs) + 1)), f"Verse gap in book {bnum} ch {ch}: {vs[:10]}"

    # Verify footnote marker 1:1 correspondence & unique markers per verse
    fn_rows = fcon.execute(
        "SELECT book_number, chapter_number_from, verse_number_from, chapter_number_to, verse_number_to, marker, text "
        "FROM commentaries"
    ).fetchall()
    fn_keys = set()
    for b, c, v, c2, v2, mk, txt in fn_rows:
        assert c2 is None and v2 is None, f"Footnote must have NULL *_to: {(b, c, v, mk)}"
        assert (b, c, v, mk) not in fn_keys, f"Duplicate footnote marker: {(b, c, v, mk)}"
        fn_keys.add((b, c, v, mk))
        assert not check_balanced_html(txt), f"Unbalanced footnote HTML at {(b, c, v, mk)}"

    # Verify every <S> is 1-4 digits, every <f> has a matching footnote, and tags are balanced
    s_re = re.compile(r"<S>([^<]*)</S>")
    f_re = re.compile(r"<f>([^<]+)</f>")
    matched_fn = 0
    for b, c, v, txt in con.execute("SELECT book_number, chapter, verse, text FROM verses"):
        for sm in s_re.finditer(txt):
            assert re.fullmatch(r"\d{1,4}", sm.group(1)), f"Invalid <S> at {(b,c,v)}: {sm.group(1)}"
        for fm in f_re.finditer(txt):
            assert (b, c, v, fm.group(1)) in fn_keys, f"Missing footnote for {(b,c,v,fm.group(1))}"
            matched_fn += 1
        errs = check_balanced_html(txt.replace("<pb/>", "<br>").replace("<br/>", "<br>"))
        assert not errs, f"Unbalanced verse tags at {(b,c,v)}: {errs}"
    assert matched_fn == len(fn_keys), f"Footnote count mismatch: {matched_fn} in verses vs {len(fn_keys)} in DB"

    # Verify clean plain text spacing/punctuation & PCE alignment on canonical spot-checks
    g11 = con.execute("SELECT text FROM verses WHERE book_number=10 AND chapter=1 AND verse=1").fetchone()[0]
    g11_plain = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", g11).strip()
    assert g11_plain == "In the beginning God created the heaven and the earth.", f"Bad Gen 1:1: {g11_plain!r}"
    ex2323 = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", con.execute("SELECT text FROM verses WHERE book_number=20 AND chapter=23 AND verse=23").fetchone()[0])
    assert "and the Canaanites, and the Hivites" in ex2323, f"Missing PCE Exod 23:23: {ex2323}"
    c1622 = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", con.execute("SELECT text FROM verses WHERE book_number=530 AND chapter=16 AND verse=22").fetchone()[0])
    assert "Maran-atha" in c1622, f"Missing PCE 1 Cor 16:22: {c1622}"
    ps119_title = con.execute("SELECT title FROM stories WHERE book_number=230 AND chapter=119 AND verse=1 ORDER BY order_if_several").fetchall()
    assert any("ALEPH" in r[0] for r in ps119_title), f"Missing Ps 119:1 acrostic title: {ps119_title}"

    # Verify no punctuation is stranded after </S> or </m> (prevents orphan periods starting lines)
    bad_punct = con.execute(
        "SELECT COUNT(*) FROM verses WHERE text LIKE '%</S>.%' OR text LIKE '%</m>.%' "
        "OR text LIKE '%</S>,%' OR text LIKE '%</m>,%' OR text LIKE '%<J>.</J>%'"
    ).fetchone()[0]
    assert bad_punct == 0, f"Found {bad_punct} verses with punctuation after </S> or </m>"

    scnt = con.execute("SELECT COUNT(*) FROM stories").fetchone()[0]
    icnt = con.execute("SELECT COUNT(*) FROM introductions").fetchone()[0]
    mcnt = con.execute("SELECT COUNT(*) FROM morphology_indications").fetchone()[0]
    assert icnt == 82, f"Expected 82 introductions (module + 66 canonical + 15 Apocrypha), got {icnt}"
    assert scnt > 3500, f"Expected >3500 section subheadings, got {scnt}"
    for bnum, ihtml in con.execute("SELECT book_number, introduction FROM introductions"):
        assert not check_balanced_html(ihtml.replace("<br/>", "<br>")), f"Unbalanced intro HTML for book {bnum}"

    # Apocrypha spot-checks: text, italics, subheadings, Prologues intro, marginal & archaic notes
    esd11 = re.sub(r"<[Smf]>[^<]*</[Smf]>|<[^>]+>", "", con.execute("SELECT text FROM verses WHERE book_number=165 AND chapter=1 AND verse=1").fetchone()[0]).strip()
    assert "Josias held the feast of the passover" in esd11, f"Bad 1 Esdras 1:1: {esd11!r}"
    assert con.execute("SELECT COUNT(*) FROM verses WHERE book_number=145").fetchone()[0] == 15, "Prayer of Manasses must have 15 verses"
    assert con.execute("SELECT COUNT(DISTINCT chapter) FROM verses WHERE book_number=192").fetchone()[0] == 7, "Additions to Esther must have 7 chapters"
    assert con.execute("SELECT COUNT(DISTINCT chapter) FROM verses WHERE book_number=320").fetchone()[0] == 5, "Baruch must have 5 chapters"
    assert con.execute("SELECT COUNT(*) FROM verses WHERE book_number=315").fetchone()[0] == 73, "Epistle of Jeremy must have 73 verses"
    sir_intro = con.execute("SELECT introduction FROM introductions WHERE book_number=280").fetchone()[0]
    assert "Prologue of the Wisdom of Jesus" in sir_intro, "Missing 1611 Sirach Prologue in Sirach intro"
    apoc_ital = con.execute("SELECT COUNT(*) FROM verses WHERE book_number IN (165,468,170,180,192,270,280,320,315,323,325,345,145,462,464) AND text LIKE '%<i>%'").fetchone()[0]
    assert apoc_ital > 3000, f"Expected >3000 Apocrypha verses with italics, got {apoc_ital}"
    apoc_fn = fcon.execute("SELECT COUNT(*) FROM commentaries WHERE book_number IN (165,468,170,180,192,270,280,320,315,323,325,345,145,462,464)").fetchone()[0]
    assert apoc_fn > 6800, f"Expected >6800 Apocrypha footnotes (RV margin + archaic + [G] Greek Strong's), got {apoc_fn}"
    apoc_g_books = fcon.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries WHERE marker='[G]'").fetchone()[0]
    apoc_g_cnt = fcon.execute("SELECT COUNT(*) FROM commentaries WHERE marker='[G]'").fetchone()[0]
    assert apoc_g_books == 14 and apoc_g_cnt >= 4700, f"Expected 14 Greek Apocrypha books & >=4700 [G] notes, got {apoc_g_books}/{apoc_g_cnt}"
    for b, c, v, txt in fcon.execute("SELECT book_number, chapter_number_from, verse_number_from, text FROM commentaries WHERE marker='[G]'"):
        s_links = re.findall(r"href='S:([^']+)'", txt)
        assert all(re.fullmatch(r"G\d{1,4}", sl) for sl in s_links), f"Invalid S: link in [G] note at {(b,c,v)}: {s_links[:5]}"
    apoc_stories = con.execute("SELECT COUNT(*) FROM stories WHERE book_number IN (165,468,170,180,192,270,280,320,315,323,325,345,145,462,464)").fetchone()[0]
    assert apoc_stories >= 180, f"Expected >=180 Apocrypha subheadings, got {apoc_stories}"
    print(
        f"  Verified {mod['file_name']}: {vcnt} verses ({bcnt} books), {scnt} subheadings ({apoc_stories} apoc), "
        f"{icnt} intros, {mcnt} morph rules, {matched_fn} matched footnotes ({apoc_fn} apoc, {apoc_g_cnt} [G]), 0 tag errors"
    )
    con.close()
    fcon.close()
    os.remove(tmp_b)
    os.remove(tmp_f)


def verify_dictionary_module(mod, zip_path):
    """Verify MyBible Dictionary / Strong's Lexicon module against spec."""
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        assert len(names) == 1 and names[0].endswith(".dictionary.SQLite3"), names
        tmp_d = os.path.join(CACHE_DIR, f"verify_{names[0]}")
        open(tmp_d, "wb").write(zf.read(names[0]))
    con = sqlite3.connect(tmp_d)
    info = dict(con.execute("SELECT name, value FROM info").fetchall())
    assert info["language"] == "en" and info["type"] in ("explanatory", "strong lexicon")
    idx = con.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='dictionary_topic'").fetchone()
    assert idx is not None, f"Missing dictionary_topic index in {mod['file_name']}"
    cnt = con.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0]
    if info["type"] == "strong lexicon":
        assert info.get("is_strong") == "true"
        cog_cnt = con.execute("SELECT COUNT(*) FROM cognate_strong_numbers").fetchone()[0]
        syn_cnt = con.execute("SELECT COUNT(*) FROM synonymous_strong_numbers").fetchone()[0]
        if mod["file_name"] == "StrongPlus.dictionary.zip":
            assert cnt >= 14200, f"Expected >=14200 StrongPlus entries (OT+NT+grammar), got {cnt}"
            stub_cnt = con.execute("SELECT COUNT(*) FROM dictionary WHERE definition LIKE '%No definition available%'").fetchone()[0]
            assert stub_cnt == 0, f"Found {stub_cnt} empty stub entries in StrongPlus"
            morph_cnt = con.execute("SELECT COUNT(*) FROM morphology_indications").fetchone()[0]
            mtop_cnt = con.execute("SELECT COUNT(*) FROM morphology_topics").fetchone()[0]
            assert cog_cnt > 10000 and syn_cnt >= 350 and morph_cnt > 1000 and mtop_cnt > 400, (cog_cnt, syn_cnt, morph_cnt, mtop_cnt)
            h2617 = con.execute("SELECT definition FROM dictionary WHERE topic='H2617'").fetchone()[0]
            assert "H2617A" in h2617 and "H2617B" in h2617 and "BDB Sense Outline" in h2617, "Missing H2617 homograph/concise BDB"
            h6663 = con.execute("SELECT definition FROM dictionary WHERE topic='H6663'").fetchone()[0]
            assert "LXX / NT:" in h6663 and "href='S:G" in h6663, "Missing OT->NT LXX bridge on H6663"
            g1344 = con.execute("SELECT definition FROM dictionary WHERE topic='G1344'").fetchone()[0]
            assert "href='B:" in g1344 and "href='S:H" in g1344 and "KJV (" in g1344, "Missing G1344 links/LXX/KJV"
            assert ", he (" not in g1344 and ", is (" not in g1344, "Stop-word noise left in G1344 KJV list"
            max_sd = con.execute("SELECT MAX(LENGTH(short_definition)) FROM dictionary WHERE topic NOT LIKE '⁂%'").fetchone()[0]
            bad_sd = con.execute("SELECT COUNT(*) FROM dictionary WHERE short_definition LIKE '%· KJV%'").fetchone()[0]
            assert max_sd <= 28 and bad_sd == 0, (max_sd, bad_sd)
        elif mod["file_name"] == "BDB.dictionary.zip":
            assert cnt >= 7900, f"Expected >=7900 BDB entries, got {cnt}"
            h1254 = con.execute("SELECT definition FROM dictionary WHERE topic='H1254'").fetchone()[0]
            assert re.search(r"[\u0600-\u06FF]", h1254) and re.search(r"[\u0700-\u074F]", h1254), "Missing Arabic/Syriac Unicode in BDB H1254"
            assert "placeholder" not in h1254.lower(), "Leftover placeholder in BDB H1254"
            max_sd = con.execute("SELECT MAX(LENGTH(short_definition)) FROM dictionary").fetchone()[0]
            bad_sd = con.execute("SELECT COUNT(*) FROM dictionary WHERE short_definition LIKE '%· KJV%'").fetchone()[0]
            assert max_sd <= 28 and bad_sd == 0, (max_sd, bad_sd)
            style = info.get("html_style", "")
            for fn, _, _, cls in build_strongs.BDB_FONT_SPECS:
                assert fn in style and f".{cls}{{" in style, f"Missing font-face/class for {fn} in BDB html_style"
            for cls in ("syr", "sam", "eth", "ara"):
                cls_cnt = con.execute("SELECT COUNT(*) FROM dictionary WHERE definition LIKE ?", (f"%class='{cls}'%",)).fetchone()[0]
                assert cls_cnt > 0, f"Missing class='{cls}' spans in BDB"
            morph_cnt = 0
            mtop_cnt = 0
    else:
        assert cnt >= 400, f"Expected >=400 dictionary entries, got {cnt}"
        if mod["file_name"] == "KJVWords.dictionary.zip":
            w_cnt = con.execute("SELECT COUNT(*) FROM words").fetchone()[0]
            assert w_cnt >= 250, f"Expected >=250 KJVWords word-form mappings, got {w_cnt}"
            bad_std = con.execute(
                "SELECT COUNT(*) FROM words WHERE standard_form NOT IN (SELECT topic FROM dictionary)"
            ).fetchone()[0]
            assert bad_std == 0, f"Found {bad_std} KJVWords words rows pointing to missing topic"
            bad_noop = con.execute(
                "SELECT COUNT(*) FROM words WHERE variation = standard_form AND book_number = 0"
            ).fetchone()[0]
            assert bad_noop == 0, f"Found {bad_noop} redundant global identity rows in KJVWords words"
    for topic, defn in con.execute("SELECT topic, definition FROM dictionary"):
        errs = check_balanced_html(defn)
        assert not errs, f"Unbalanced dictionary HTML for topic {topic}: {errs[:3]}"
    if info["type"] == "strong lexicon":
        print(
            f"  Verified {mod['file_name']}: {cnt} topics, {cog_cnt} cognate links, "
            f"{syn_cnt} synonym links, {morph_cnt} morph rules, {mtop_cnt} grammar links, 0 unbalanced tags"
        )
    else:
        extra_w = f", {w_cnt} word-form mappings" if mod["file_name"] == "KJVWords.dictionary.zip" else ""
        print(f"  Verified {mod['file_name']}: {cnt} dictionary topics{extra_w}, 0 unbalanced tags")
    con.close()
    os.remove(tmp_d)


def verify_bundle_module(mod, zip_path):
    """Verify .bundle.zip module (e.g. user/fonts/*.ttf)."""
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        assert names, f"Empty bundle {mod['file_name']}"
        for n in names:
            assert n.startswith("user/fonts/") and n.endswith(".ttf"), f"Unexpected bundle entry: {n}"
            data = zf.read(n)
            assert len(data) > 5000 and data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true"), f"Invalid TTF {n}"
    print(f"  Verified {mod['file_name']}: {len(names)} TTF fonts in user/fonts/")


def verify_crossreferences_module(mod, zip_path):
    """Verify .crossreferences.zip module (MyBible cross_references table in KJV versification)."""
    db_name = mod["file_name"].replace(".zip", ".SQLite3")
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == [db_name], zf.namelist()
        tmp_db = zf.extract(db_name, os.path.join(CACHE_DIR, "xref_tmp"))
    con = sqlite3.connect(tmp_db)
    info = dict(con.execute("SELECT name, value FROM info"))
    assert info["description"] == mod["description"] and info["versification"] == "KJV+"
    assert "language" not in info and "language_code" not in mod, "Cross-references must be language-neutral"
    assert all(info.get(f"description_{lang}") for lang in ("de", "ru", "uk"))
    assert info["requires_reverse_processing"] == "true" and "CC BY-SA 4.0" in info["origin"]
    indexes = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert indexes == {"book_and_chapter", "book_and_chapter_to"}, indexes
    rows = con.execute(
        "SELECT book, chapter, verse, verse_end, book_to, chapter_to, verse_to_start, verse_to_end, votes "
        "FROM cross_references"
    ).fetchall()
    con.close()
    os.remove(tmp_db)

    mv = get_max_verses()
    for b, c, v, ve, tb, tc, tv, tve, votes in rows:
        assert 1 <= v <= mv.get((b, c), 0) and (ve == 0 or v < ve <= mv[(b, c)]), f"Bad source {b} {c}:{v}-{ve}"
        assert 1 <= tv <= mv.get((tb, tc), 0) and (tve == 0 or tv < tve <= mv[(tb, tc)]), f"Bad target {tb} {tc}:{tv}-{tve}"
        assert (b, c, v) != (tb, tc, tv) and votes >= 1, f"Bad link {b} {c}:{v}"
    votes_by_link = {(*r[:4], *r[4:7]): r[8] for r in rows}
    assert len(votes_by_link) == len(rows), "Duplicate cross-references"
    scores = {(r[:3], r[4:7]): r[8] for r in rows if r[3] == 0}
    uneven = sum(scores.get((to, src), score) != score for (src, to), score in scores.items())
    assert uneven == 0, f"{uneven} links score differently in each direction"
    assert len(rows) > 950000, f"Expected >950000 cross-references, got {len(rows)}"
    canon = {b[0] for b in BOOKS}
    assert {r[0] for r in rows} >= canon, "Canonical book without cross-references"
    linked = {r[:3] for r in rows if r[0] in canon}
    assert len(linked) > 30000, f"Only {len(linked)} canonical verses have cross-references"

    def votes(*link):
        return votes_by_link.get((*link[:3], 0, *link[3:]), 0)

    assert votes(500, 3, 16, 520, 5, 8) > 100, "John 3:16 -> Rom 5:8 missing or ranked low"
    assert votes(470, 4, 4, 50, 8, 3) >= 10, "Matt 4:4 -> Deut 8:3 missing"
    assert votes(270, 2, 18, 230, 22, 8) >= 10, "1611 Apocrypha margin Wis 2:18 -> Ps 22:8 missing"
    print(f"  Verified {mod['file_name']}: {len(rows)} links from {len(linked)} canonical verses")


# Hebrew-numbered sources: (psalm, KJV verse, words of the note that belongs there)
PSALM_NUMBERING_CHECKS = {
    "Dutch-c": (3, 1, "adversaries multiplied"),
    "PooleSyn-c": (51, 2, "Wash me thoroughly"),
    "Piscator-c": (22, 21, "Leonis"),
    "Cocceius-c": (22, 3, "O Holy One"),
    "DeDieu-c": (57, 4, "in the midst of lions"),
}


def verify_all(registry):
    assert registry["file_name"] == "reformed.registry.json"
    assert registry["url"].startswith("https://")
    link_re = re.compile(r"href='B:(\d+) (\d+):(\d+)(?:-(\d+))?'")
    for mod in registry["modules"]:
        zip_path = os.path.join(MOD_DIR, mod["file_name"])
        assert os.path.exists(zip_path), f"Missing {zip_path}"
        if mod["file_name"].endswith(".bundle.zip"):
            verify_bundle_module(mod, zip_path)
            continue
        if mod["file_name"].endswith(".crossreferences.zip"):
            verify_crossreferences_module(mod, zip_path)
            continue
        if mod["file_name"].endswith(".dictionary.zip"):
            verify_dictionary_module(mod, zip_path)
            continue
        if not mod["file_name"].endswith(".commentaries.zip"):
            verify_bible_module(mod, zip_path)
            continue
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            assert len(names) == 1 and names[0].endswith(".commentaries.SQLite3"), names
            tmp_db = os.path.join(CACHE_DIR, f"verify_{names[0]}")
            with open(tmp_db, "wb") as f:
                f.write(zf.read(names[0]))
        con = sqlite3.connect(tmp_db)
        info = dict(con.execute("SELECT name, value FROM info").fetchall())
        assert info["language"] == "en"
        assert info["is_footnotes"] == "false"
        assert info["description"] == mod["description"]
        idx = con.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name='commentaries_index'"
        ).fetchone()
        assert idx is not None, f"Missing index in {mod['file_name']}"
        cnt = con.execute("SELECT COUNT(*) FROM commentaries").fetchone()[0]
        assert cnt > 0
        bad_md = con.execute("SELECT COUNT(*) FROM commentaries WHERE text LIKE '%![%](%'").fetchone()[0]
        assert bad_md == 0, f"Markdown image left in {mod['file_name']}"
        bad_amp = con.execute("SELECT COUNT(*) FROM commentaries WHERE text LIKE '%&amp;amp;%'").fetchone()[0]
        assert bad_amp == 0, f"Double-escaped amp in {mod['file_name']}"
        psalm_check = PSALM_NUMBERING_CHECKS.get(mod["file_name"].split(".")[0])
        if psalm_check:
            notes = con.execute(
                "SELECT text FROM commentaries WHERE book_number=230 AND chapter_number_from=? AND verse_number_from=?",
                psalm_check[:2],
            ).fetchall()
            assert any(psalm_check[2] in t for (t,) in notes), f"Psalm note off its KJV verse in {mod['file_name']}"
        # Verify B: links, real commentary body (no verse-text-only / heading-only rows), and strict HTML balance
        link_count = 0
        unbalanced = []
        empty_body = []
        strip_non_body_re = re.compile(
            r"<div class='verse-text'>.*?</div>|<h4>.*?</h4>|<p><b><font color='%COLOR_RED%'>[^<]*</font></b></p>",
            re.S,
        )
        has_frags = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='content_fragments'"
        ).fetchone()
        frag_map = {}
        if has_frags:
            fcols = {r[1] for r in con.execute("PRAGMA table_info(content_fragments)")}
            assert {"id", "fragment", "text"}.issubset(fcols), f"content_fragments missing fragment/text in {mod['file_name']}: {fcols}"
            for fid, fhtml, ftxt in con.execute("SELECT id, fragment, text FROM content_fragments"):
                assert fhtml == ftxt, f"content_fragments fragment!=text for {fid} in {mod['file_name']}"
                frag_map[fid] = fhtml
                errs = check_balanced_html(fhtml)
                if errs:
                    unbalanced.append(("frag", fid, 0, errs[:2]))
                if "Harmony parallel" not in fhtml:
                    if not re.sub(r"<[^>]+>", "", strip_non_body_re.sub("", fhtml)).strip():
                        empty_body.append(("frag", fid))
                if "href='B:" in fhtml:
                    for m in link_re.finditer(fhtml):
                        lb, lc, lv1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
                        assert lb in MAX_CHAPS and 1 <= lc <= MAX_CHAPS[lb] and 1 <= lv1 <= 176
                        link_count += 1
        inc_re = re.compile(r"^<!-- INCLUDE\(([^)]+)\) TEXTUAL\(true\) -->$")
        mv = get_max_verses()
        bad_ctrl_re = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffd\ufeff\ue000-\uf8ff]")
        bad_dent_re = re.compile(r"&amp;(?:amp|lt|gt);")
        for b, c, v, txt in con.execute(
            "SELECT book_number, chapter_number_from, verse_number_from, text FROM commentaries"
        ):
            if c > 0:
                assert v <= mv.get((b, c), 176), f"Out-of-range verse {b}:{c}:{v} in {mod['file_name']}"
            m_inc = inc_re.match(txt)
            if m_inc:
                assert m_inc.group(1) in frag_map, f"Missing fragment {m_inc.group(1)} in {mod['file_name']}"
                continue
            assert not bad_ctrl_re.search(txt), f"Control/BOM/FFFD char at {b}:{c}:{v} in {mod['file_name']}"
            assert not bad_dent_re.search(txt), f"Double-escaped entity at {b}:{c}:{v} in {mod['file_name']}"
            errs = check_balanced_html(txt)
            if errs:
                unbalanced.append((b, c, v, errs[:2]))
            if "Harmony parallel" not in txt:
                if not re.sub(r"<[^>]+>", "", strip_non_body_re.sub("", txt)).strip():
                    empty_body.append((b, c, v))
            if "href='B:" in txt:
                for m in link_re.finditer(txt):
                    lb, lc, lv1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
                    assert lb in MAX_CHAPS and 1 <= lc <= MAX_CHAPS[lb] and 1 <= lv1 <= mv.get((lb, lc), 176)
                    link_count += 1
        assert not unbalanced, f"Unbalanced HTML in {mod['file_name']}: {unbalanced[:5]}"
        assert not empty_body, f"Rows with no actual commentary in {mod['file_name']} ({len(empty_body)}): {empty_body[:5]}"
        assert link_count >= 50, f"Too few Scripture links ({link_count}) in {mod['file_name']}"
        print(f"  Verified {mod['file_name']}: {cnt} rows ({len(frag_map)} frags), {link_count} B: links, 0 unbalanced tags")
        if mod["file_name"] == "Henry.commentaries.zip":
            chaps_cnt = con.execute(
                "SELECT COUNT(DISTINCT book_number || ':' || chapter_number_from) "
                "FROM commentaries WHERE chapter_number_from > 0 AND verse_number_from > 0"
            ).fetchone()[0]
            assert chaps_cnt == 1189, f"Expected 1189 chapters in Henry, got {chaps_cnt}"
            assert cnt > 30000, f"Expected per-verse rows in Henry (>30000), got {cnt}"
        if mod["file_name"] == "Calvin.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 48, f"Expected 48 books in Calvin, got {books_cnt}"
            ps_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries "
                "WHERE book_number=230 AND chapter_number_from > 0"
            ).fetchone()[0]
            assert ps_chaps == 150, f"Expected 150 Psalms in Calvin, got {ps_chaps}"
            isa_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries "
                "WHERE book_number=290 AND chapter_number_from > 0"
            ).fetchone()[0]
            assert isa_chaps == 66, f"Expected 66 Isaiah chapters in Calvin, got {isa_chaps}"
            for b, c, v in [(330, 9, 4), (400, 6, 7), (230, 108, 0)]:
                chk = con.execute(
                    "SELECT COUNT(*) FROM commentaries WHERE book_number=? AND chapter_number_from=? AND verse_number_from=?",
                    (b, c, v),
                ).fetchone()[0]
                assert chk > 0, f"Missing expected Calvin entry ({b} {c}:{v})"
        if mod["file_name"] == "Ryle-c.commentaries.zip":
            mat_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries WHERE book_number=470"
            ).fetchone()[0]
            assert mat_chaps == 28
        if mod["file_name"] == "Dutch-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 66 and cnt > 25000
        if mod["file_name"] == "EngAnn1657-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            chaps_cnt = con.execute(
                "SELECT COUNT(DISTINCT book_number || ':' || chapter_number_from) "
                "FROM commentaries WHERE chapter_number_from > 0 AND verse_number_from > 0"
            ).fetchone()[0]
            assert books_cnt == 66 and chaps_cnt == 1189
        if mod["file_name"] in ("Henry.commentaries.zip", "Poole.commentaries.zip", "Gill.commentaries.zip"):
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 66, f"Expected 66 books in {mod['file_name']}, got {books_cnt}"
        if mod["file_name"] == "Trapp.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt >= 65, f"Expected >=65 books in Trapp, got {books_cnt}"
        if mod["file_name"] == "Hall.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt >= 64, f"Expected >=64 books in Hall, got {books_cnt}"
        if mod["file_name"] == "Dickson-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 23, f"Expected 23 books in Dickson, got {books_cnt}"
            ps_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries "
                "WHERE book_number=230 AND chapter_number_from > 0 AND verse_number_from > 0"
            ).fetchone()[0]
            assert ps_chaps == 150, f"Expected 150 Psalms in Dickson, got {ps_chaps}"
            mat_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries "
                "WHERE book_number=470 AND chapter_number_from > 0 AND verse_number_from > 0"
            ).fetchone()[0]
            assert mat_chaps == 28, f"Expected 28 Matthew chapters in Dickson, got {mat_chaps}"
            ep_chaps = con.execute(
                "SELECT COUNT(DISTINCT book_number || ':' || chapter_number_from) FROM commentaries "
                "WHERE book_number BETWEEN 520 AND 720 AND chapter_number_from > 0 AND verse_number_from > 0"
            ).fetchone()[0]
            assert ep_chaps == 121, f"Expected all 121 NT Epistle chapters in Dickson, got {ep_chaps}"
        if mod["file_name"] == "ScottPs-c.commentaries.zip":
            ps_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries WHERE book_number=230"
            ).fetchone()[0]
            assert ps_chaps == 149, f"Expected 149 Psalms in ScottPs, got {ps_chaps}"
        if mod["file_name"] == "Ness-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt >= 25, f"Expected >=25 books in Ness, got {books_cnt}"
            acts_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries WHERE book_number=510"
            ).fetchone()[0]
            assert acts_chaps == 28, f"Expected 28 Acts chapters in Ness, got {acts_chaps}"
        if mod["file_name"] == "Mather-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            chaps_cnt = con.execute(
                "SELECT COUNT(DISTINCT book_number || ':' || chapter_number_from) "
                "FROM commentaries WHERE chapter_number_from > 0"
            ).fetchone()[0]
            assert books_cnt == 46, f"Expected 46 books in Mather, got {books_cnt}"
            assert chaps_cnt >= 900, f"Expected >=900 chapters in Mather, got {chaps_cnt}"
            assert "CC BY-SA 4.0" in info["detailed_info"] and "CC BY-SA 4.0" in info["origin"]
        if mod["file_name"] == "PooleSyn-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 66 and cnt > 25000, f"PooleSyn check failed: {books_cnt} books, {cnt} rows"
            assert "The Faith Received" in info["origin"]
        if mod["file_name"] == "Piscator-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 66 and cnt > 12500, f"Piscator check failed: {books_cnt} books, {cnt} rows"
            assert "The Faith Received" in info["origin"]
        if mod["file_name"] == "DeDieu-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt >= 45 and cnt > 2400, f"DeDieu check failed: {books_cnt} books, {cnt} rows"
            assert "The Faith Received" in info["origin"]
        if mod["file_name"] == "Cocceius-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt >= 50 and cnt > 4000, f"Cocceius check failed: {books_cnt} books, {cnt} rows"
            assert "The Faith Received" in info["origin"]
        if mod["file_name"] == "Beza-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 27 and cnt > 2000, f"Beza check failed: {books_cnt} books, {cnt} rows"
            assert "The Faith Received" in info["origin"]
        if mod["file_name"] == "HaydockApoc-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 12 and cnt > 2000, f"HaydockApoc check failed: {books_cnt} books, {cnt} rows"
            assert "Haydock" in info["origin"]
        con.close()
        os.remove(tmp_db)
    print("ALL VERIFICATION CHECKS PASSED!")


def main():
    # Build Henry first so KJV can reuse its 66 book introductions and section subheadings
    henry_mod = build_henry_ccel()
    kjv_mod = build_kjv.build_kjv_max(
        MOD_DIR, CACHE_DIR, BASE_RAW, UPDATE_DATE, DEFAULT_HTML_STYLE, link_scripture_refs, style_lang_and_orig
    )
    dict_mod = build_kjv.build_kjv_dictionary(
        MOD_DIR, CACHE_DIR, BASE_RAW, UPDATE_DATE, DEFAULT_HTML_STYLE
    )
    strong_mod = build_strongs.build_strongs_plus(
        MOD_DIR, CACHE_DIR, BASE_RAW, UPDATE_DATE, link_scripture_refs, balance_inline_tags
    )
    bdb_mod = build_strongs.build_bdb_unabridged(
        MOD_DIR, CACHE_DIR, BASE_RAW, UPDATE_DATE
    )
    bdb_fonts_mod = build_strongs.build_bdb_fonts_bundle(
        MOD_DIR, CACHE_DIR, BASE_RAW, UPDATE_DATE
    )
    modules = [
        kjv_mod,
        dict_mod,
        strong_mod,
        bdb_mod,
        bdb_fonts_mod,
        build_calvin_ccel(),
        henry_mod,
        build_poole(),
        build_gill(),
        build_trapp(),
        build_hall(),
        build_hodge(),
        build_ryle(),
        build_english_annotations_1657(),
        build_dutch_1657(),
        build_diodati(),
        build_brown_sib(),
        build_dickson(),
        build_ness(),
        build_scott_psalms(),
        build_mather.build_mather(
            CACHE_DIR, MAX_CHAPS, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
        ),
        *build_tfr.build_all_tfr(
            CACHE_DIR, MAX_CHAPS, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
        ),
        build_haydock_apoc(),
    ]
    # Reads the Scripture links out of the commentary modules built above
    modules.append(build_xref.build_xref(MOD_DIR, CACHE_DIR, BASE_RAW, get_max_verses(), USFM_TO_NUM))
    registry = {
        "url": f"{BASE_RAW}/reformed.registry.json",
        "file_name": "reformed.registry.json",
        "description": "Reformed Bible Commentaries",
        "modules": modules,
    }
    reg_path = os.path.join(OUT_DIR, "reformed.registry.json")
    with open(reg_path, "w", encoding="utf-8") as f:
        json.dump(registry, f, indent=2, ensure_ascii=False)
        f.write("\n")
    verify_all(registry)


if __name__ == "__main__":
    main()
