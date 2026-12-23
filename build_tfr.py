#!/usr/bin/env python3
"""Build Reformed Bible commentary modules from The Faith Received (Mere Orthodoxy) AI translations."""

import concurrent.futures
import html
import json
import os
import re
import unicodedata
import urllib.request
from collections import OrderedDict

from build_xref import HEBREW_PSALM_SHIFT

TFR_BASE = "https://mo-tfr-library.mo-podcast-feed.workers.dev/v1/works"
TFR_HEADERS = {"User-Agent": "Mozilla/5.0", "Origin": "https://mereorthodoxy.com"}
TFR_ATTR = (
    "English AI translation from the public-domain Latin original by "
    "The Faith Received (Mere Orthodoxy, https://mereorthodoxy.com/the-faith-received/), "
    "included with permission."
)

UPDATE_DATE_TFR = "2026-12-20"
PSALM_FIX_DATE = "2026-12-23"
PSALM_FIX_INFO = (
    f"({PSALM_FIX_DATE}) Fixed Psalms: notes on titled psalms were one or two verses late (Hebrew numbering) "
    "and now sit on the matching KJV verse"
)
PSALM_NOTE = (
    "Psalm notes are placed on the KJV verse; the text itself cites titled Psalms by Hebrew verse, one or two higher. "
)

ROMAN_VALS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def parse_roman_or_int(s):
    s = s.strip().rstrip(".")
    if s.isdigit():
        return int(s)
    if not re.fullmatch(r"[IVXLCDM]+", s, re.I):
        return 0
    total, prev = 0, 0
    for ch in reversed(s.upper()):
        v = ROMAN_VALS.get(ch, 0)
        total += -v if v < prev else v
        prev = v
    return total


# Ordered longest/most-specific first so "2 Samuel" beats "Samuel", "1 John" beats "John", etc.
BOOK_PATTERNS = [
    (730, r"\b(?:revelation|apocalyp\w*)\b"),
    (720, r"\b(?:epistle\s+of\s+(?:st\.?\s*)?jude|\bjude\b|judas\s+the\s+apostle)\b"),
    (710, r"\b(?:3\.?\s*john|iii\.?\s*john|third\s+(?:epistle\s+)?(?:of\s+|to\s+)?(?:the\s+apostle\s+|st\.?\s*)?john|john\s*iii)\b"),
    (700, r"\b(?:2\.?\s*john|ii\.?\s*john|second\s+(?:epistle\s+)?(?:of\s+|to\s+)?(?:the\s+apostle\s+|st\.?\s*)?john|john\s*ii)\b"),
    (690, r"\b(?:1\.?\s*john|i\.?\s*john|first\s+(?:epistle\s+)?(?:of\s+|to\s+)?(?:the\s+apostle\s+|st\.?\s*)?john|john\s*i\b|catholic\s+epistles?\s+of\s+(?:st\.?\s*)?john)\b"),
    (680, r"\b(?:2\.?\s*pet\w*|ii\.?\s*pet\w*|second\s+(?:epistle\s+)?(?:of\s+)?(?:st\.?\s*)?peter|peter\s*(?:ii|2|latter)|latter\s+epistle\s+of\s+peter|peter\s+the\s+apostle\s+catholic\s+latter)\b"),
    (670, r"\b(?:1\.?\s*pet\w*|i\.?\s*pet\w*|first\s+(?:epistle\s+)?(?:of\s+)?(?:st\.?\s*)?peter|peter\s*(?:i\b|1\b))\b"),
    (660, r"\b(?:epistle\s+of\s+(?:st\.?\s*)?james|\bjames\b|jacobus)\b"),
    (650, r"\b(?:hebrews?|hebrae\w*)\b"),
    (640, r"\b(?:philemon)\b"),
    (630, r"\b(?:titus)\b"),
    (620, r"\b(?:2\.?\s*tim\w*|ii\.?\s*tim\w*|second\s+(?:epistle\s+)?(?:of\s+paul\s+)?(?:to\s+)?timothy|epistle\s+ii\.?\s+to\s+timothy|timothy,?\s*(?:the\s+)?(?:second|latter|ii|2))\b"),
    (610, r"\b(?:1\.?\s*tim\w*|i\.?\s*tim\w*|first\s+(?:epistle\s+)?(?:of\s+paul\s+)?(?:to\s+)?timothy|epistle\s+i\.?\s+to\s+timothy|timothy,?\s*(?:the\s+)?(?:first|i\b|1\b))\b"),
    (600, r"\b(?:2\.?\s*thess\w*|ii\.?\s*thess\w*|second\s+(?:epistle\s+)?(?:of\s+paul\s+)?(?:to\s+the\s+)?thessalonians?|epistle\s+ii\.?\s+to\s+the\s+thessalonians?|to\s+the\s+later\s+thessalonians?|thessalonians?\.?\s*(?:the\s+)?(?:second|latter|ii|2))\b"),
    (590, r"\b(?:1\.?\s*thess\w*|i\.?\s*thess\w*|first\s+(?:epistle\s+)?(?:of\s+paul\s+)?(?:to\s+the\s+)?thessalonians?|epistle\s+i\.?\s+to\s+the\s+thessalonians?|thessalonians?\.?\s*(?:the\s+)?(?:first|i\b|1\b))\b"),
    (580, r"\b(?:colossians?)\b"),
    (570, r"\b(?:philippians?)\b"),
    (560, r"\b(?:ephesians?)\b"),
    (550, r"\b(?:galatians?)\b"),
    (540, r"\b(?:2\.?\s*cor\w*|ii\.?\s*cor\w*|second\s+epistle\s+.*corinthians?|epistle\s+ii\.?\s+to\s+the\s+corinthians?)\b"),
    (530, r"\b(?:1\.?\s*cor\w*|i\.?\s*cor\w*|first\s+epistle\s+.*corinthians?|both\s+epistles\s+.*corinthians?)\b"),
    (520, r"\b(?:romans?)\b"),
    (510, r"\b(?:acts\s+of\s+the\s+apostles|\bacts\b)\b"),
    (500, r"(?:\bgospel\s+(?:according\s+to\s+)?(?:st\.?\s*)?john\b|\bst\.?\s*john\b|\bs\.\s*john\b|^john\b|\bon\s+john\b)"),
    (490, r"(?:\bgospel\s+(?:according\s+to\s+)?(?:st\.?\s*)?luke\b|\bst\.?\s*luke\b|\bs\.\s*luke\b|^luke\b|\bon\s+luke\b)"),
    (480, r"(?:\bgospel\s+(?:according\s+to\s+)?(?:st\.?\s*)?mark\b|\bst\.?\s*mark\b|\bs\.\s*mark\b|^mark\b|\bon\s+mark\b)"),
    (470, r"\b(?:matthew|matthae\w*|syriac\s+new\s+testament)\b"),
    (460, r"\b(?:malachi\w*)\b"),
    (450, r"\b(?:zechariah|zachariah|zacharias)\b"),
    (440, r"\b(?:haggai|aggaeus)\b"),
    (430, r"\b(?:zephaniah|sophonias)\b"),
    (420, r"\b(?:habakkuk|habacuc)\b"),
    (410, r"\b(?:nahum)\b"),
    (400, r"\b(?:micah|michaeas)\b"),
    (390, r"\b(?:jonah|jonas)\b"),
    (380, r"\b(?:obadiah|abdias)\b"),
    (370, r"\b(?:amos)\b"),
    (360, r"\b(?:joel)\b"),
    (350, r"\b(?:hosea|osee)\b"),
    (340, r"\b(?:daniel)\b"),
    (330, r"\b(?:ezekiel|ezechiel)\b"),
    (310, r"\b(?:lamentations?|threni)\b"),
    (300, r"\b(?:jeremiah|jeremias)\b"),
    (290, r"\b(?:isaiah|esaias|isaias)\b"),
    (260, r"\b(?:song\s+of\s+songs|song\s+of\s+solomon|canticles?)\b"),
    (250, r"\b(?:ecclesiastes)\b"),
    (240, r"\b(?:proverbs?)\b"),
    (230, r"\b(?:psalms?|psalter)\b"),
    (220, r"\b(?:book\s+of\s+job|\bjob\b)\b"),
    (190, r"\b(?:esther)\b"),
    (160, r"\b(?:nehemiah|nehemias)\b"),
    (150, r"\b(?:ezra|esdras)\b"),
    (140, r"\b(?:2\.?\s*chron\w*|ii\.?\s*chron\w*|second\s+(?:book\s+of\s+)?chronicles?|2\.?\s*paralip\w*|ii\.?\s*paralip\w*)\b"),
    (130, r"\b(?:1\.?\s*chron\w*|i\.?\s*chron\w*|first\s+(?:book\s+of\s+)?chronicles?|two\s+books\s+of\s+chronicles|1\.?\s*paralip\w*|i\.?\s*paralip\w*)\b"),
    (100, r"\b(?:2\.?\s*sam\w*|ii\.?\s*sam\w*|second\s+(?:book\s+of\s+)?samuel|2\.?\s*reg\w*|ii\.?\s*reg\w*)\b"),
    (90,  r"\b(?:1\.?\s*sam\w*|i\.?\s*sam\w*|first\s+(?:book\s+of\s+)?samuel|two\s+books\s+of\s+samuel|1\.?\s*reg\w*|i\.?\s*reg\w*)\b"),
    (120, r"\b(?:2\.?\s*kings?|ii\.?\s*kings?|second\s+(?:book\s+of\s+)?kings?|4\.?\s*reg\w*|iv\.?\s*reg\w*)\b"),
    (110, r"\b(?:1\.?\s*kings?|i\.?\s*kings?|first\s+(?:book\s+of\s+)?kings?|two\s+books\s+of\s+kings|3\.?\s*reg\w*|iii\.?\s*reg\w*)\b"),
    (80,  r"\b(?:ruth)\b"),
    (70,  r"\b(?:judges)\b"),
    (60,  r"\b(?:joshua|josue)\b"),
    (50,  r"\b(?:deuteronom\w*)\b"),
    (40,  r"\b(?:numbers)\b"),
    (30,  r"\b(?:leviticus)\b"),
    (20,  r"\b(?:exodus)\b"),
    (10,  r"\b(?:genesis)\b"),
]

APOCRYPHA_RE = re.compile(
    r"\b(?:tobit|tobias|judith|wisdom\s+of\s+solomon|ecclesiasticus|sirach|baruch|maccabees|apocrypha|bel\s+and\s+the\s+dragon|susanna|manasses)\b",
    re.I,
)

SKIP_SECTION_RE = re.compile(
    r"\b(?:catalogue\s+of\s+authors|index\s+of|triple\s+index|dedication|dedicatory\s+epistle|funeral\s+oration|to\s+the\s+christian\s+reader|to\s+the\s+benevolent\s+reader|chronology\s+of\s+the\s+judges|errata|corrigenda|synoptic\s+table)\b",
    re.I,
)


def detect_book(title, allow_jer_lam_first=False):
    t = title.strip().lower()
    if APOCRYPHA_RE.search(t) or SKIP_SECTION_RE.search(t):
        return None
    # "Commentary on the Prophet Jeremiah, and His Lamentations" -> starts with Jeremiah (300)
    # ("Lamentations of Jeremiah" -> Lamentations 310!)
    if allow_jer_lam_first and "jeremiah" in t and "lamentations" in t and not t.startswith("lamentations"):
        if "and his lamentations" in t or "and the lamentations" in t:
            return 300
    # "Esdras, Nehemiah, Esther" -> starts with Ezra (150)
    if ("esdras" in t or "ezra" in t) and "nehemiah" in t:
        return 150
    # "Jonah and Hosea" -> starts with Jonah (390) or Hosea (350); handle specifically
    for bnum, pat in BOOK_PATTERNS:
        if re.search(pat, t):
            return bnum
    return None


def _fetch_to(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 50:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers=TFR_HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    with open(path, "wb") as f:
        f.write(data)


def ensure_tfr_slugs(cache_dir, slugs):
    tdir = os.path.join(cache_dir, "tfr")
    tasks = []
    for s in slugs:
        mpath = os.path.join(tdir, s, "meta.json")
        _fetch_to(f"{TFR_BASE}/{s}/meta.json", mpath)
        with open(mpath, encoding="utf-8") as f:
            meta = json.load(f)
        for sh in meta.get("shards", []):
            rel = sh["file"]
            dest = os.path.join(tdir, s, rel)
            if not (os.path.exists(dest) and os.path.getsize(dest) > 50):
                tasks.append((f"{TFR_BASE}/{s}/{rel}", dest))
    if tasks:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            list(ex.map(lambda pair: _fetch_to(*pair), tasks))


def load_tfr_volume(cache_dir, slug):
    tdir = os.path.join(cache_dir, "tfr", slug)
    with open(os.path.join(tdir, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    pages = []
    for sh in meta.get("shards", []):
        with open(os.path.join(tdir, sh["file"]), encoding="utf-8") as f:
            pages.extend(json.load(f)["pages"])
    pages.sort(key=lambda p: p["n"])
    return meta, pages


_FN_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:\s*(.*)$")
_FN_REF_RE = re.compile(r"\[\^([^\]]+)\]")


def extract_page_footnotes(text):
    """Split a TFR page's Markdown into (body_lines, fn_dict)."""
    body_lines = []
    fns = {}
    last_fn = None
    for raw_ln in text.splitlines():
        m = _FN_DEF_RE.match(raw_ln.strip())
        if m:
            fid = m.group(1).strip()
            fns[fid] = m.group(2).strip()
            last_fn = fid
        elif last_fn is not None and raw_ln.startswith(("  ", "\t")) and raw_ln.strip():
            fns[last_fn] += " " + raw_ln.strip()
        else:
            last_fn = None
            body_lines.append(raw_ln)
    return body_lines, fns


def resolve_inline_footnotes(line, fns, mode="cite"):
    """Resolve [^id] markers cleanly so no raw Markdown footnote syntax leaks into MyBible."""
    def _repl(m):
        fid = m.group(1).strip()
        val = fns.get(fid, "").strip()
        if not val:
            return ""
        # Strip nested footnote refs or stray brackets
        val = _FN_REF_RE.sub("", val).strip()
        if not val:
            return ""
        if mode == "cite":
            # Poole Synopsis: short critic abbreviations like "V. Pi." or "Me. T. O."
            if len(val) <= 90:
                return f" [{val}]"
            return ""
        if mode == "note":
            if len(val) <= 120:
                return f" ({val})"
            return ""
        return ""
    return _FN_REF_RE.sub(_repl, line)


# 22-letter Semitic abjad -> standard Hebrew square script (fixes TFR OCR glitches that render as □ on mobile)
_HEB_22 = "אבגדהוזחטיכלמנסעפצקרשת"
_SEMITIC_TO_HEB = {}
for _i, _h in enumerate(_HEB_22):
    _SEMITIC_TO_HEB[0x10900 + _i] = _h  # Phoenician U+10900..U+10915
    _SEMITIC_TO_HEB[0x10840 + _i] = _h  # Imperial Aramaic U+10840..U+10855
    _SEMITIC_TO_HEB[0x0800 + _i] = _h   # Samaritan U+0800..U+0815
for _cp in range(0x0816, 0x083F):
    _SEMITIC_TO_HEB[_cp] = ""           # Strip Samaritan combining marks/punctuation

# OCR hallucination loop in De Dieu (e.g. Luke 11:42-53: "ﭐנּﭐﭐﭐ ﭐנּﭐﭐﭐ")
_OCR_ALEF_LOOP_RE = re.compile(r"(?:[\uFB50-\uFBFF][\u0590-\u05FF\uFB50-\uFBFF\s]*){2,}")
_TFR_CTRL_PUA_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufeff\ue000-\uf8ff]")
_TFR_OCR_CHAR_MAP = str.maketrans({
    "\u0474": "V",      # Cyrillic Izhitsa Ѵ -> V
    "\u0475": "v",      # Cyrillic izhitsa ѵ -> v
    "\u0470": "Ps",     # Cyrillic Psi Ѱ -> Ps
    "\u0471": "ps",
    "\u0473": "θ",      # Cyrillic fita ѳ -> Greek theta
    "\u0472": "Θ",
    "\u0431": "6",      # Cyrillic б -> 6 (footnote/verse numeral in PooleSyn)
    "\u043c": "μ",      # Cyrillic м -> Greek μ (DeDieu ἀτιм -> ἀτιμ)
    "\u043e": "ο",      # Cyrillic о -> Greek ο (PooleSyn Πεπо -> Πεπο)
    "\u0442": "τ",      # Cyrillic т -> Greek τ (PooleSyn тôтo -> τôтo)
    "\u0482": "",       # Cyrillic thousands sign ҂
    "\u0578": "n",      # Armenian ո -> n (Piscator)
    "\u058f": "׳",      # Armenian Dram ֏ -> Hebrew geresh ׳ (PooleSyn וגו֏)
})
_AI_LOOP_RE = re.compile(r"((?:,\s+|\s+)[^\s.,;!?]{2,}(?:[^\n]{4,100}?))\1{3,}")
_SUP_TRANS = str.maketrans("abcdefghijklmnopqrstuvwxyz0123456789", "ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖᑫʳˢᵗᵘᵛʷˣʸᶻ⁰¹²³⁴⁵⁶⁷⁸⁹")

_TFR_MAX_VERSES = None


def _get_max_verses():
    global _TFR_MAX_VERSES
    if _TFR_MAX_VERSES is None:
        try:
            import build as _b
            _TFR_MAX_VERSES = _b.get_max_verses()
        except Exception:
            _TFR_MAX_VERSES = {}
    return _TFR_MAX_VERSES


def _source_max_verse(bnum, cnum):
    """Last verse of a chapter as numbered in the Latin sources (Hebrew numbering in the Psalms)."""
    shift = HEBREW_PSALM_SHIFT.get(cnum, 0) if bnum == 230 else 0
    return _get_max_verses().get((bnum, cnum), 176) + shift


def sanitize_tfr_scripts(text):
    """Normalize TFR OCR script glitches (Phoenician/Aramaic/Samaritan/Fraktur/Cyrillic/PUA/DEL/raw HTML)."""
    if not text:
        return text
    # Specific OCR foreign-word glitches verified in TFR sources
    text = (
        text.replace("butやま follow", "but follow")
        .replace("τπ-выразити", "τπ-")
        .replace("παῖダ", "παῖδα")
        .replace("E продуктов,", "E.,")
    )
    # Collapse upstream AI translation repetition loops (e.g. Cocceius 44 KB repeating clause)
    if len(text) > 1200:
        text = _AI_LOOP_RE.sub(r"\1", text)
    # Strip raw inline HTML tags embedded in TFR markdown (PooleSyn <span ...>, <sup>q</sup>)
    text = re.sub(
        r"<sup>([a-z0-9]{1,3})</sup>",
        lambda m: m.group(1).translate(_SUP_TRANS),
        text,
        flags=re.I,
    )
    text = re.sub(r"</?span\b[^>]*>", "", text, flags=re.I)
    text = _TFR_CTRL_PUA_RE.sub("", text)
    # Replace repeated ﭐנּﭐ OCR-garbage loops first
    if "\uFB50" in text:
        text = _OCR_ALEF_LOOP_RE.sub("[Syriac/Arabic text illegible] ", text)
    # Map Phoenician / Imperial Aramaic / Samaritan -> standard Hebrew square script
    text = text.translate(_SEMITIC_TO_HEB)
    text = text.translate(_TFR_OCR_CHAR_MAP)
    # Normalize Mathematical Fraktur/Alnum (𝔤𝔢𝔥𝔢𝔫𝔫𝔞 -> gehenna) and Hebrew/Arabic Presentation Forms
    out = []
    for ch in text:
        cp = ord(ch)
        if (0x1D400 <= cp <= 0x1D7FF) or (0xFB1D <= cp <= 0xFB4F) or (0xFB50 <= cp <= 0xFDFF) or (0xFE70 <= cp <= 0xFEFF):
            out.append(unicodedata.normalize("NFKC", ch))
        else:
            out.append(ch)
    return "".join(out)


def md_inline_to_html(text):
    """Safely convert Markdown inline **bold** / *italic* to balanced HTML (escaping raw text first)."""
    text = sanitize_tfr_scripts(text)
    # Strip markdown image syntax ![alt](url) if any ever appears
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    # Strip markdown links [label](url) -> label
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    # Remove any leftover [^...] refs (including unclosed [^ artifacts)
    text = _FN_REF_RE.sub("", text)
    text = re.sub(r"\[\^[^\s\]<]*", "", text)
    # Unescape any pre-existing HTML entities (e.g. &amp;c.) before escaping to prevent &amp;amp;
    text = html.unescape(text)
    s = html.escape(text, quote=False)
    # Bold **...** then italic *...* (single-line, non-greedy, bounded so stray footnote * never italicizes whole pages)
    s = re.sub(r"\*\*([^\*\n]{1,300}?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)([^\*\n]{1,250}?)(?<!\s)\*(?!\*)", r"<i>\1</i>", s)
    # Remove empty inline tags (e.g. <i> </i>)
    s = re.sub(r"<([bi])>\s*</\1>", " ", s)
    # Clean stray unmatched asterisks only if standalone
    s = re.sub(r"\s+", " ", s).strip()
    return s


def render_paragraph_html(text, style_lemma=False):
    """Render a paragraph of prose into <p> (or <p class='entry'> with bold lemma])."""
    h = md_inline_to_html(text)
    if not h:
        return ""
    if style_lemma:
        # Highlight "¶ Lemma]" or "Lemma]" at start of paragraph
        m = re.match(r"^(?:¶\s*)?([^\]<]{1,90}\])(\s+.*)$", h)
        if m:
            return f"<p class='entry'><b>{m.group(1)}</b>{m.group(2)}</p>"
        if h.startswith("¶"):
            return f"<p class='entry'>{h[1:].lstrip()}</p>"
    return f"<p>{h}</p>"


_CHAP_WORD_MAP = {
    "one": 1, "first": 1, "two": 2, "second": 2, "three": 3, "third": 3,
    "four": 4, "fourth": 4, "five": 5, "fifth": 5, "six": 6, "sixth": 6,
    "seven": 7, "seventh": 7, "eight": 8, "eighth": 8, "nine": 9, "ninth": 9,
    "ten": 10, "tenth": 10,
}

_CHAP_HEAD_RE = re.compile(
    r"^(?:#{1,4}\s*)?(?:\*\*)?(?:CHAPTER|CHAP\.?|CAP\.?|CH\.?|PSALM|PS\.?)\s+"
    r"([IVXLCDM]+|\d{1,3}|One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten)\b",
    re.I,
)


def parse_chapter_heading(text):
    t = text.strip()
    m = _CHAP_HEAD_RE.match(t)
    if not m:
        return 0
    tok = m.group(1).strip()
    if tok.lower() in _CHAP_WORD_MAP:
        return _CHAP_WORD_MAP[tok.lower()]
    return parse_roman_or_int(tok)


def _merge_lines_into_paras(lines):
    """Group non-empty lines into clean paragraphs."""
    paras = []
    buf = []
    for ln in lines:
        s = ln.strip()
        if not s:
            if buf:
                paras.append(" ".join(buf))
                buf = []
        else:
            buf.append(s)
    if buf:
        paras.append(" ".join(buf))
    return paras


def _page_has_chap_heading(body_lines, target_c):
    """Return True if body_lines already contains an explicit in-page chapter heading for target_c."""
    prev_chap_word = False
    for raw_ln in body_lines:
        ls = raw_ln.strip()
        if not ls:
            continue
        if prev_chap_word:
            prev_chap_word = False
            m_pc = re.match(r"^([IVXLCDM]+|\d{1,3})\b", ls)
            if m_pc and parse_roman_or_int(m_pc.group(1)) == target_c:
                return True
        if re.fullmatch(r"(?:#{1,4}\s*)?(?:CHAPTER|CHAP\.?|CAP\.?)\.?", ls, re.I):
            prev_chap_word = True
            continue
        if len(ls) < 100:
            c = parse_chapter_heading(ls)
            if c == target_c:
                return True
    return False


_DEDIEU_STUB_RE = re.compile(
    r"^(?:[IVXLCDM]+\.?|VERS?E?S?\.?(?:\s*\d+\.?)?|HAP\.?\s*[IVXLCDM]+\.?|"
    r"S\.?\s*JOHN\.?\s*\*?|ch\.?|[IVXLCDM]+\.\*?\s*VERS?\.?)$",
    re.I,
)


def _finalize_buckets(
    buckets, link_scripture_refs, expand_ranges_with_fragments, drop_header_stubs=False, hebrew_psalm_links=False
):
    """Convert OrderedDict[(b, c, v1, v2) -> list[html]] into MyBible rows + fragments."""
    strip_non_body = re.compile(
        r"<div class='verse-text'>.*?</div>|<h4>.*?</h4>|<p><b><font color='%COLOR_RED%'>[^<]*</font></b></p>",
        re.S,
    )
    mv = _get_max_verses()
    cleaned_buckets = OrderedDict()
    for (bnum, cnum, v1, v2), parts in buckets.items():
        if bnum == 230 and v1 > 0:
            shift = HEBREW_PSALM_SHIFT.get(cnum, 0)
            v1, v2 = max(1, v1 - shift), max(1, v2 - shift)
        if cnum > 0:
            max_v = mv.get((bnum, cnum), 176)
            if v1 > max_v:
                # If trailing verse of previous chapter slipped through, relocate to cnum - 1
                if cnum > 1 and v1 <= mv.get((bnum, cnum - 1), 0):
                    cnum = cnum - 1
                    max_v = mv.get((bnum, cnum), 176)
                    v2 = min(v2, max_v)
                else:
                    v1 = v2 = max_v
            elif v2 > max_v:
                v2 = max_v
        cleaned_buckets.setdefault((bnum, cnum, v1, v2), []).extend(parts)

    raw_rows = []
    for (bnum, cnum, v1, v2), parts in cleaned_buckets.items():
        body = "".join(parts).strip()
        if not body:
            continue
        plain = re.sub(r"<[^>]+>", "", strip_non_body.sub("", body)).strip()
        if len(plain) < 3:
            continue
        if drop_header_stubs and _DEDIEU_STUB_RE.fullmatch(re.sub(r"\s+", " ", plain)):
            continue
        body = link_scripture_refs(body, hebrew_psalms=hebrew_psalm_links)
        raw_rows.append((bnum, cnum, v1, cnum, v2, 0, body))
    return expand_ranges_with_fragments(raw_rows)


# ---------------------------------------------------------------------------
# 1. Matthew Poole — Synopsis Criticorum (1669–1676, 5 vols, all 66 books)
# ---------------------------------------------------------------------------
POOLE_SYN_SLUGS = [
    ("poole-synopsis-criticorum-vol-1", [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 190]),
    ("poole-synopsis-criticorum-vol-2", [220, 230, 240, 250, 260]),
    ("poole-synopsis-criticorum-vol-3", [290, 300, 310, 330, 340, 350, 360, 370, 380, 390, 400, 410, 420, 430, 440, 450, 460]),
    ("poole-synopsis-criticorum-vol-4-pars-1", [470, 480, 490, 500, 510]),
    ("poole-synopsis-criticorum-vol-4-pars-2", [520, 530, 540, 550, 560, 570, 580, 590, 600, 610, 620, 630, 640, 650, 660, 670, 680, 690, 700, 710, 720, 730]),
]

_POOLE_SYN_BOOK_RE = re.compile(r"^#{1,4}\s*(?:SYNOPSIS\b|.*?\bON\s+(?:THE\s+)?[A-Z1-3])", re.I)
_POOLE_SYN_VERSE_RE = re.compile(
    r"^(?:\*\*)?(?:(?:Ver\.?|Verse|V\.?)\s+)?(\d{1,3})(?:\s*[-–—,]\s*(\d{1,3}))?\.\s*(?:\*\*)?\s*(.+)$",
    re.I,
)


def build_poole_synopsis(
    cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
):
    print("Building Matthew Poole — Synopsis Criticorum (The Faith Received)...")
    ensure_tfr_slugs(cache_dir, [s for s, _ in POOLE_SYN_SLUGS])
    buckets = OrderedDict()

    for slug, expected_books in POOLE_SYN_SLUGS:
        meta, pages = load_tfr_volume(cache_dir, slug)
        expected_set = set(expected_books)
        # Map page -> explicit book start from structure
        page_book_start = {}
        first_body_page = 999999
        for item in meta.get("structure", []):
            b = detect_book(item["title"])
            if b in expected_set and (
                item.get("depth", 2) == 1
                or "synopsis" in item["title"].lower()
                or "commentators on" in item["title"].lower()
            ):
                pg = item["page"]
                if pg not in page_book_start:
                    page_book_start[pg] = b
                if pg < first_body_page:
                    first_body_page = pg

        cur_book = None
        cur_chap = 0
        cur_v1, cur_v2 = 0, 0
        book_idx = -1

        def _set_book(bnum):
            nonlocal cur_book, cur_chap, cur_v1, cur_v2, book_idx
            cur_book = bnum
            cur_chap = 0
            cur_v1, cur_v2 = 0, 0
            if bnum in expected_books:
                book_idx = expected_books.index(bnum)

        for p in pages:
            pno = p["n"]
            if pno < first_body_page:
                continue
            if pno in page_book_start and page_book_start[pno] != cur_book:
                # Only jump on page start if no earlier heading on page sets it; check lines first
                pass

            body_lines, fns = extract_page_footnotes(p.get("en", ""))
            # Pre-check if structure starts a new book on this page and there's no ### SYNOPSIS line on page
            if pno in page_book_start and page_book_start[pno] != cur_book:
                has_syn_hdr = any(
                    ln.strip().startswith("#") and detect_book(ln.strip()) == page_book_start[pno]
                    for ln in body_lines
                )
                if not has_syn_hdr:
                    _set_book(page_book_start[pno])

            for raw_ln in body_lines:
                ls = raw_ln.strip()
                if not ls:
                    continue

                # Heading line (### ...)
                if ls.startswith("#"):
                    hdr_plain = ls.lstrip("#").strip()
                    if SKIP_SECTION_RE.search(hdr_plain) or APOCRYPHA_RE.search(hdr_plain):
                        continue
                    b_det = detect_book(hdr_plain)
                    # Check for explicit book heading ("SYNOPSIS ... ON DEUTERONOMY" etc.)
                    if b_det in expected_set and (
                        "synopsis" in hdr_plain.lower()
                        or "commentator" in hdr_plain.lower()
                        or "book of" in hdr_plain.lower()
                        or "epistle" in hdr_plain.lower()
                        or "gospel" in hdr_plain.lower()
                        or "prophet" in hdr_plain.lower()
                        or "lamentations" in hdr_plain.lower()
                        or len(hdr_plain) < 40
                    ):
                        # Only advance forward (or set initial) so cross-references don't jump backward
                        new_idx = expected_books.index(b_det)
                        if new_idx >= book_idx:
                            _set_book(b_det)
                            # Single-chapter books default to chap 1
                            if max_chaps.get(cur_book, 99) == 1:
                                cur_chap = 1
                            continue
                    c_det = parse_chapter_heading(hdr_plain)
                    if c_det > 0 and cur_book is not None:
                        # If chapter resets to 1 after we're past chap 1 and next expected book is waiting
                        # (e.g., Deut after Num, 2 Sam after 1 Sam, 2 Chr after 1 Chr), advance book!
                        if (
                            c_det == 1
                            and cur_chap >= max(2, max_chaps.get(cur_book, 1) - 3)
                            and book_idx + 1 < len(expected_books)
                        ):
                            _set_book(expected_books[book_idx + 1])
                        if 1 <= c_det <= max_chaps.get(cur_book, 150):
                            cur_chap = c_det
                            cur_v1, cur_v2 = 0, 0
                    continue

                if cur_book is None:
                    continue

                # Also catch non-markdown chapter headers like "CHAP. II." or "PSALM XXIII."
                if len(ls) < 45 and re.match(r"^(?:CHAP\.?|CHAPTER|CAP\.?|PSALM)\s+[IVXLCDM\d]+\.?\s*$", ls, re.I):
                    c_det = parse_chapter_heading(ls)
                    if (
                        c_det == 1
                        and cur_chap >= max(2, max_chaps.get(cur_book, 1) - 3)
                        and book_idx + 1 < len(expected_books)
                    ):
                        _set_book(expected_books[book_idx + 1])
                    if 1 <= c_det <= max_chaps.get(cur_book, 150):
                        cur_chap = c_det
                        cur_v1, cur_v2 = 0, 0
                    continue

                # Check for single-chapter book with cur_chap == 0
                if cur_chap == 0 and max_chaps.get(cur_book, 99) == 1:
                    cur_chap = 1

                # Check for verse start: "1. IN the beginning]" or "29. Behold..."
                m_v = _POOLE_SYN_VERSE_RE.match(ls)
                if m_v and cur_chap > 0:
                    cand_v1 = int(m_v.group(1))
                    cand_v2 = int(m_v.group(2)) if m_v.group(2) else cand_v1
                    rest = m_v.group(3).strip()
                    max_v = _source_max_verse(cur_book, cur_chap)
                    # Monotonic verse check: must advance forward within chapter (allow small jump <= 15)
                    # and look like a Poole lemma/verse note (not a numbered sub-point "1. Because...")
                    is_explicit_v = ls.lower().startswith(("ver", "v."))
                    if (
                        1 <= cand_v1 <= max_v
                        and (is_explicit_v or (cand_v1 > cur_v1 and cand_v1 - cur_v1 <= 12))
                        and (is_explicit_v or "]" in rest[:120] or "¶" in rest[:10] or cand_v1 == cur_v1 + 1)
                    ):
                        if cand_v2 < cand_v1 or cand_v2 > max_v or cand_v2 - cand_v1 > 20:
                            cand_v2 = cand_v1
                        cur_v1, cur_v2 = cand_v1, cand_v2
                        ls = rest

                resolved = resolve_inline_footnotes(ls, fns, mode="cite")
                # Split multiple ¶ lemma clauses within one line for clean reading
                if "¶" in resolved and len(resolved) > 250:
                    sub_parts = [sp.strip() for sp in resolved.split("¶") if sp.strip()]
                    html_parts = [
                        render_paragraph_html(("¶ " if idx > 0 else "") + sp, style_lemma=True)
                        for idx, sp in enumerate(sub_parts)
                    ]
                    out_h = "".join(html_parts)
                else:
                    out_h = render_paragraph_html(resolved, style_lemma=True)

                if out_h:
                    buckets.setdefault((cur_book, cur_chap, cur_v1, cur_v2), []).append(out_h)

    rows, fragments = _finalize_buckets(buckets, link_scripture_refs, expand_ranges_with_fragments)
    detailed_info = (
        "Matthew Poole (1624–1679), Synopsis Criticorum Aliorumque S. Scripturae Interpretum "
        "(London, 1669–1676; 5 folio volumes) — Poole's monumental Latin exegetical encyclopedia "
        "synthesizing 150+ Reformation, Puritan, Jewish, patristic, and scholastic interpreters "
        "across all 66 books of the Old and New Testaments (distinct from his shorter English Annotations). "
        f"{PSALM_NOTE}{TFR_ATTR}"
    )
    origin = f"Matthew Poole, Synopsis Criticorum (1669–1676, 5 vols). {TFR_ATTR}"
    mod = write_module(
        "PooleSyn-c",
        "Matthew Poole — Synopsis Criticorum (1669–1676; The Faith Received)",
        detailed_info,
        origin,
        rows,
        fragments=fragments,
    )
    mod["update_date"], mod["update_info"] = PSALM_FIX_DATE, PSALM_FIX_INFO
    return mod


# ---------------------------------------------------------------------------
# 2. Johannes Piscator — Commentarii in Omnes Libros VT & NT (1646, all 66)
# ---------------------------------------------------------------------------
PISCATOR_SLUGS = [
    ("piscator-commentarii-in-omnes-libros-veteris-testamenti-vol-1", [10, 20, 30, 40, 50]),
    ("piscator-commentarii-in-omnes-libros-veteris-testamenti-vol-2", [60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 190]),
    ("piscator-commentarii-in-omnes-libros-veteris-testamenti-vol-3", [220, 230, 240, 250, 260, 290, 300, 310, 330, 340, 350, 360, 370, 380, 390, 400, 410, 420, 430, 440, 450, 460]),
    ("piscator-commentarii-in-omnes-libros-novi-testamenti", [470, 480, 490, 500, 510, 520, 530, 540, 550, 560, 570, 580, 590, 600, 610, 620, 630, 640, 650, 660, 670, 680, 690, 700, 710, 720, 730]),
]

_PISC_OBS_V_RE = re.compile(
    r"^(?:\d{1,3}\.?\s+)?(?:Ex|On|From)\s+(?:v\.?|ver\.?|verses?)\s*(\d{1,3})(?:\s*(?:&|and|,|-|–)\s*(\d{1,3}))?\.?\s*(.*)$",
    re.I,
)
_PISC_SAME_V_RE = re.compile(r"^(?:\d{1,3}\.?\s+)?(?:Ex|On|From)\s+the\s+same\s+(?:v\.?|verse)\s*\.?\s*(.*)$", re.I)
_PISC_SCHOL_V_RE = re.compile(r"^(?:V\.|Ver\.?|v\.)\s*(\d{1,3})\.?\s+(.+)$")
_PISC_NUM_LEMMA_RE = re.compile(r"^(\d{1,3})\s+([^\]\n]{2,70}\])\s*(.*)$")


def build_piscator(
    cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
):
    print("Building Johannes Piscator — Commentaries on the Whole Bible (The Faith Received)...")
    ensure_tfr_slugs(cache_dir, [s for s, _ in PISCATOR_SLUGS])
    buckets = OrderedDict()

    for slug, expected_books in PISCATOR_SLUGS:
        meta, pages = load_tfr_volume(cache_dir, slug)
        expected_set = set(expected_books)
        # Build page-level TOC events from meta['structure']
        page_events = {}
        first_body_page = 999999
        cur_struct_book = None
        for item in meta.get("structure", []):
            pg = item["page"]
            t = item["title"]
            d = item.get("depth", 2)
            b = detect_book(t, allow_jer_lam_first=True)
            c = parse_chapter_heading(t)
            # Detect book transition at depth <= 3
            if b in expected_set and d <= 3 and not re.match(r"^(?:Chapter|Chap\.|Psalm|Analysis of Chapter|Scholia on Ch)", t, re.I):
                cur_struct_book = b
                page_events.setdefault(pg, []).append(("book", b, t))
                if pg < first_body_page:
                    first_body_page = pg
                if c > 0:
                    page_events.setdefault(pg, []).append(("chap", c, t))
            elif c > 0 and cur_struct_book is not None:
                page_events.setdefault(pg, []).append(("chap", c, t))

        cur_book = None
        cur_chap = 0
        cur_v1, cur_v2 = 0, 0
        book_idx = -1

        def _set_book(bnum):
            nonlocal cur_book, cur_chap, cur_v1, cur_v2, book_idx
            cur_book = bnum
            cur_chap = 1 if max_chaps.get(bnum, 99) == 1 else 0
            cur_v1, cur_v2 = 0, 0
            if bnum in expected_books:
                book_idx = expected_books.index(bnum)

        for p in pages:
            pno = p["n"]
            if pno < first_body_page:
                continue
            body_lines, fns = extract_page_footnotes(p.get("en", ""))
            for kind, val, title in page_events.get(pno, []):
                if kind == "book":
                    # Only advance forward along expected_books
                    if val in expected_books and expected_books.index(val) >= book_idx:
                        _set_book(val)
                elif kind == "chap" and cur_book is not None:
                    if 1 <= val <= max_chaps.get(cur_book, 150):
                        # Defer page-level chapter switch when an explicit in-page heading exists
                        if cur_chap > 0 and val != cur_chap and _page_has_chap_heading(body_lines, val):
                            continue
                        cur_chap = val
                        cur_v1, cur_v2 = 0, 0

            if cur_book is None:
                continue

            for raw_ln in body_lines:
                ls = raw_ln.strip()
                if not ls:
                    continue

                # Catch in-text chapter headings missed by structure (e.g. "CHAPTER IV.", "PSALM CXIX.")
                if len(ls) < 90 and re.match(
                    r"^(?:#{1,4}\s*)?(?:CHAPTER|CHAP\.?|CAP\.?|PSALM)\s+[IVXLCDM\d]+\b", ls, re.I
                ):
                    c_det = parse_chapter_heading(ls)
                    if c_det == 1 and cur_chap >= max(2, max_chaps.get(cur_book, 1) - 2) and book_idx + 1 < len(expected_books):
                        _set_book(expected_books[book_idx + 1])
                    if 1 <= c_det <= max_chaps.get(cur_book, 150):
                        cur_chap = c_det
                        cur_v1, cur_v2 = 0, 0
                        # Keep remaining text on the same line if it's e.g. "CHAPTER I. ARGUMENT. It is narrated..."
                        rest_after = re.sub(
                            r"^(?:#{1,4}\s*)?(?:CHAPTER|CHAP\.?|CAP\.?|PSALM)\s+[IVXLCDM\d]+\.?\s*",
                            "",
                            ls,
                            flags=re.I,
                        ).strip()
                        if not rest_after:
                            continue
                        ls = rest_after

                # Catch book transitions inside text for grouped books (Ezra -> Nehemiah -> Esther)
                if cur_book in (150, 160) and len(ls) < 90:
                    b_in = detect_book(ls)
                    if b_in in (160, 190) and expected_books.index(b_in) > book_idx and re.search(r"\b(?:book\s+of|nehemiah|esther)\b", ls, re.I):
                        if any(k in ls.lower() for k in ("commentary", "analysis", "argument", "book of")):
                            _set_book(b_in)
                            continue

                # Section subheadings (SCHOLIA, OBSERVATIONS, ANALYSIS) -> stay in current chap, reset verse if new section
                if re.match(r"^(?:#{1,4}\s*)?(?:SCHOLIA|OBSERVATIONS|LOGICAL\s+ANALYSIS|DOCTRINAL\s+OBSERVATIONS)\b", ls, re.I) and len(ls) < 85:
                    if re.match(r"^(?:#{1,4}\s*)?(?:SCHOLIA|OBSERVATIONS|DOCTRINAL)", ls, re.I):
                        cur_v1, cur_v2 = 0, 0
                    h = fmt_heading(md_inline_to_html(ls.lstrip("#").strip()))
                    buckets.setdefault((cur_book, cur_chap, cur_v1, cur_v2), []).append(h)
                    continue

                # Verse cues inside chapter
                if cur_chap > 0:
                    max_v = _source_max_verse(cur_book, cur_chap)
                    m_obs = _PISC_OBS_V_RE.match(ls)
                    m_same = _PISC_SAME_V_RE.match(ls)
                    m_sch = _PISC_SCHOL_V_RE.match(ls)
                    m_nl = _PISC_NUM_LEMMA_RE.match(ls)
                    if m_obs:
                        v1 = int(m_obs.group(1))
                        v2 = int(m_obs.group(2)) if m_obs.group(2) else v1
                        if 1 <= v1 <= max_v:
                            cur_v1 = v1
                            cur_v2 = v2 if v1 <= v2 <= max_v and (v2 - v1) <= 15 else v1
                    elif m_same:
                        pass  # keep cur_v1, cur_v2
                    elif m_sch:
                        v1 = int(m_sch.group(1))
                        if 1 <= v1 <= max_v:
                            cur_v1, cur_v2 = v1, v1
                    elif m_nl:
                        v1 = int(m_nl.group(1))
                        if 1 <= v1 <= max_v and (cur_v1 == 0 or (v1 >= cur_v1 and v1 - cur_v1 <= 12)):
                            cur_v1, cur_v2 = v1, v1

                resolved = resolve_inline_footnotes(ls, fns, mode="note")
                out_h = render_paragraph_html(resolved, style_lemma=True)
                if out_h:
                    buckets.setdefault((cur_book, cur_chap, cur_v1, cur_v2), []).append(out_h)

    rows, fragments = _finalize_buckets(
        buckets, link_scripture_refs, expand_ranges_with_fragments, hebrew_psalm_links=True
    )
    detailed_info = (
        "Johannes Piscator (1546–1625), Commentarii in Omnes Libros Veteris et Novi Testamenti "
        "(Herborn, 1646; 4 OT volumes + NT volume) — complete German Reformed whole-Bible commentary "
        "combining Ramist logical analysis, verse-by-verse scholia, and doctrinal observations on every chapter. "
        f"{PSALM_NOTE}{TFR_ATTR}"
    )
    origin = f"Johannes Piscator, Commentarii in Omnes Libros Veteris et Novi Testamenti (1646). {TFR_ATTR}"
    mod = write_module(
        "Piscator-c",
        "Johannes Piscator — Whole Bible Commentaries (1646; The Faith Received)",
        detailed_info,
        origin,
        rows,
        fragments=fragments,
    )
    mod["update_date"], mod["update_info"] = PSALM_FIX_DATE, PSALM_FIX_INFO
    return mod


# ---------------------------------------------------------------------------
# 3. Ludovicus de Dieu — Critica Sacra (1693, Whole Bible hard texts)
# ---------------------------------------------------------------------------
_DEDIEU_VERSE_RE = re.compile(
    r"^(?:\*\*)?(?:(?:VERS?E?S?\.?|V\.?)\s+([IVXLCDM]+|\d{1,3})|(\d{1,3})\.\s+(?=[\u0590-\u05FF\u0370-\u03FF\"'“A-Z]))\.?\s*(?:\*\*)?\s*(.*)$",
    re.I,
)


# Psalm headings the page scan lost: (page, start of the note's first line) -> psalm.
_DEDIEU_LOST_PSALMS = {
    (160, "XI. XII. XIV. XV. PSAL. XI. "): 11,
    (164, "VERS. 4. "): 27,
    (164, "VERS. 8. "): 28,
    (164, "VERS. 6. "): 29,
    (165, "Ver. 8. "): 32,
    (174, "VERS. 4. "): 57,
    (176, "8. "): 61,
    (176, "VERSE 10. "): 62,
    (176, "VERSE 7. "): 64,
    (182, "VERSE 11. "): 69,
    (182, "VERSE 16. "): 71,
    (183, "VERS. 5. "): 72,
    (193, "VERS. 10. "): 109,
    (194, "VERS. 5. "): 112,
    (195, "VERS. 2. "): 116,
}
# Misprinted or misread numerals: (page, numeral) -> psalm the note quotes.
_DEDIEU_WRONG_PSALMS = {(170, "LXVII"): 47, (171, "LXVII"): 47, (174, "LVI"): 55, (174, "LVII"): 56}


def _dedieu_psalm_lines(pno, lines):
    """Put each De Dieu psalm heading (often split over lines, e.g. 'PSAL.' / 'XVI. VERS.' / '1.') on its own line."""
    out = []
    for ln in (raw.strip() for raw in lines):
        psalm = next((n for (page, start), n in _DEDIEU_LOST_PSALMS.items() if page == pno and ln.startswith(start)), 0)
        if psalm:
            # A bare "VERSE" line belongs to the verse number after it
            out.insert(len(out) - bool(re.fullmatch(r"VERSE\.?", out[-1] if out else "")), f"PSALM {psalm}")
            ln = ln.removeprefix("XI. XII. XIV. XV. PSAL. XI. ")
        if ln:
            out.append(ln)
    text = "\n".join(out)
    text = re.sub(
        r"^(?:(?:PSALM|PSAL|Ps)\.?\s+([IVXLC]+)\b\.?|([IVXLC]+)\.(?= VERS))[ \n]?",
        lambda m: f"PSALM {_DEDIEU_WRONG_PSALMS.get((pno, m.group(1)), m.group(1) or m.group(2))}\n",
        text,
        flags=re.M,
    )
    text = re.sub(r"^(?:ON )?(?:PSALM|PSAL)\.?\n", "", text, flags=re.M)
    text = re.sub(r"^VERS?E?S?\.?\n(?=\d|[IVXLC]+\.)", "VERS. ", text, flags=re.M)
    # "Psalm 46:" ending a printed line is prose, not a heading
    text = re.sub(r"^(Psalm \d+:)\n", r"\1 ", text, flags=re.M)
    return text.split("\n")


def build_de_dieu(
    cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
):
    print("Building Ludovicus de Dieu — Critica Sacra (The Faith Received)...")
    slug = "ludovicus-de-dieu-critica-sacra-vol-1"
    ensure_tfr_slugs(cache_dir, [slug])
    meta, pages = load_tfr_volume(cache_dir, slug)
    pages_by_n = {p["n"]: p for p in pages}

    # Build ordered page->events from meta['structure'], inspecting the actual page top lines
    # when structure has a truncated title like "Animadversions" or "Annotations"
    page_events = {}
    first_body_page = 32
    cur_struct_b = None
    for item in meta.get("structure", []):
        pg = item["page"]
        if pg < first_body_page or pg >= 880:
            continue
        t = item["title"]
        d = item.get("depth", 2)
        b = detect_book(t)
        if b is None and d <= 2 and pg in pages_by_n:
            # Inspect first 6 non-empty lines on page to detect book title
            head_txt = " ".join(l.strip() for l in pages_by_n[pg].get("en", "").splitlines() if l.strip()[:1])[:400]
            b = detect_book(head_txt)
        c = parse_chapter_heading(t)
        if b is not None and d <= 2:
            # Only move forward in canon order (allow Rev 730 repeated at p.798 Syriac Apocalypse)
            if cur_struct_b is None or b >= cur_struct_b:
                cur_struct_b = b
                page_events.setdefault(pg, []).append(("book", b))
                if c > 0:
                    page_events.setdefault(pg, []).append(("chap", c))
        elif c > 0 and cur_struct_b is not None:
            page_events.setdefault(pg, []).append(("chap", c))

    buckets = OrderedDict()
    cur_book = 10
    cur_chap = 1
    cur_v = 0
    pending_chap_only = False

    for p in pages:
        pno = p["n"]
        if pno < first_body_page or pno >= 880:
            continue
        # Skip Syriac Apocalypse preface pages 794-797
        if 794 <= pno <= 797:
            continue
        body_lines, fns = extract_page_footnotes(p.get("en", ""))
        if 157 <= pno <= 201:
            body_lines = _dedieu_psalm_lines(pno, body_lines)
        for kind, val in page_events.get(pno, []):
            if kind == "book":
                # Only apply first book event on a page so two books sharing a page don't overwrite the first!
                cur_book = val
                cur_chap = 1
                cur_v = 0
                break
            elif kind == "chap" and 1 <= val <= max_chaps.get(cur_book, 150):
                if cur_book == 230 and any(ln.startswith("PSALM ") for ln in body_lines):
                    continue
                if cur_chap > 0 and val != cur_chap and _page_has_chap_heading(body_lines, val):
                    continue
                cur_chap = val
                cur_v = 0

        prev_ls = ""
        for raw_ln in body_lines:
            ls = raw_ln.strip()
            if not ls:
                continue

            # Catch mid-page or two-line book headers in De Dieu (e.g. "ANIMADVERSIONS" + "On the more difficult passages of LAMENTATIONS...")
            combo = (prev_ls + " " + ls).strip() if len(prev_ls) < 90 and len(ls) < 110 else ls
            if len(ls) < 120 and re.search(
                r"\b(?:ANIMADVERSIONS|OBSERVATIONS|ANNOTATIONS|COMMENTARY)\b.*\b(?:ON|UPON|IN|OF)\b|^On\s+the\s+more\s+difficult\s+(?:passages|places)\s+of\b|^In\s+Esdras\b|^Book\s+of\s+(?:Ruth|Job|Joshua|Judges|Esther)\b|^S\.\s*(?:MATTHEW|MARK|LUKE|JOHN)\b|^II?\.\s*(?:SAMUEL|KINGS|CHRONICLES)\b",
                combo,
                re.I,
            ):
                b_in = detect_book(combo)
                if b_in is not None and b_in != cur_book and b_in >= cur_book and b_in <= cur_book + 120:
                    cur_book = b_in
                    cur_chap = 1
                    cur_v = 0
                    c_in = parse_chapter_heading(ls)
                    if 1 <= c_in <= max_chaps.get(cur_book, 150):
                        cur_chap = c_in
                    prev_ls = ls
                    continue
            prev_ls = ls

            # Split-line "CHAPTER." followed by "V. VERS. 4."
            if re.fullmatch(r"(?:#{1,4}\s*)?(?:CHAPTER|CHAP\.?|CAP\.?)\.?", ls, re.I):
                pending_chap_only = True
                continue
            if pending_chap_only:
                pending_chap_only = False
                m_pc = re.match(r"^([IVXLCDM]+|\d{1,3})\.?\s*(.*)$", ls)
                if m_pc:
                    c_det = parse_roman_or_int(m_pc.group(1))
                    if 1 <= c_det <= max_chaps.get(cur_book, 150):
                        cur_chap = c_det
                        cur_v = 0
                        ls = m_pc.group(2).strip()
                        if not ls:
                            continue

            # Explicit chapter heading line
            if len(ls) < 75 and re.match(r"^(?:#{1,4}\s*)?(?:CHAPTER|CHAP\.?|CAP\.?|PSALM)\s+[IVXLCDM\d]+\b", ls, re.I):
                c_det = parse_chapter_heading(ls)
                if 1 <= c_det <= max_chaps.get(cur_book, 150):
                    cur_chap = c_det
                    cur_v = 0
                    continue

            # Verse heading line: "VERSE I.", "VER. 26.", "VERS. 8.", "18. אֵשׁ..."
            m_v = _DEDIEU_VERSE_RE.match(ls)
            if m_v:
                tok = m_v.group(1) or m_v.group(2)
                cand_v = parse_roman_or_int(tok)
                is_explicit = m_v.group(1) is not None
                rest = m_v.group(3).strip()
                max_v = _source_max_verse(cur_book, cur_chap)
                if 1 <= cand_v <= max_v and (is_explicit or (cand_v > cur_v and cand_v - cur_v <= 25)):
                    cur_v = cand_v
                    if not rest:
                        continue
                    ls = rest

            resolved = resolve_inline_footnotes(ls, fns, mode="note")
            out_h = render_paragraph_html(resolved, style_lemma=False)
            if out_h:
                buckets.setdefault((cur_book, cur_chap, cur_v, cur_v), []).append(out_h)

    rows, fragments = _finalize_buckets(
        buckets, link_scripture_refs, expand_ranges_with_fragments, drop_header_stubs=True, hebrew_psalm_links=True
    )
    detailed_info = (
        "Ludovicus de Dieu (1590–1642), Critica Sacra, sive Animadversiones in Loca Quaedam "
        "Difficiliora Veteris et Novi Testamenti (Amsterdam, 1693) — Dutch Reformed Orientalist "
        "commentary on difficult Old and New Testament passages using Hebrew, Syriac, Arabic, "
        "Aramaic, and Ethiopic philology (includes his Syriac Apocalypse notes). "
        f"{PSALM_NOTE}{TFR_ATTR}"
    )
    origin = f"Ludovicus de Dieu, Critica Sacra (Amsterdam, 1693). {TFR_ATTR}"
    mod = write_module(
        "DeDieu-c",
        "Ludovicus de Dieu — Critica Sacra (1693; The Faith Received)",
        detailed_info,
        origin,
        rows,
        fragments=fragments,
    )
    mod["update_date"], mod["update_info"] = PSALM_FIX_DATE, PSALM_FIX_INFO
    return mod


# ---------------------------------------------------------------------------
# 4. Johannes Cocceius — Biblical Commentaries (Opera Omnia Vols. 1–6)
# ---------------------------------------------------------------------------
COCCEIUS_SLUGS = [
    ("coccejus-opera-vol-1", 319, 625, [10, 20, 30, 40, 50, 60, 70]),
    ("coccejus-opera-vol-2", 24, 9999, [230, 240, 250, 260, 290]),
    ("coccejus-opera-vol-3", 10, 9999, [290, 300, 310, 330, 340]),
    ("coccejus-opera-vol-4", 25, 9999, [350, 360, 370, 380, 390, 400, 410, 420, 430, 440, 450, 460, 470, 480, 490, 500, 510]),
    ("coccejus-opera-vol-5", 20, 9999, [520, 530, 540, 550, 560, 570]),
    ("coccejus-opera-vol-6", 12, 9999, [580, 590, 600, 610, 620, 630, 640, 650, 660, 670, 680, 690, 700, 710, 720, 730]),
]

_COCC_V_RE = re.compile(
    r"^(?:§\.?\s*\d+\.?\s*)?(?:Ver\.?|Verse|v\.)\s*(\d{1,3})(?:\s*[-–—,]\s*(\d{1,3}))?\.?\s*(.*)$",
    re.I,
)


def build_cocceius(
    cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
):
    print("Building Johannes Cocceius — Biblical Commentaries (The Faith Received)...")
    ensure_tfr_slugs(cache_dir, [s for s, _, _, _ in COCCEIUS_SLUGS])
    buckets = OrderedDict()

    for slug, p_min, p_max, expected_books in COCCEIUS_SLUGS:
        meta, pages = load_tfr_volume(cache_dir, slug)
        expected_set = set(expected_books)
        page_events = {}
        cur_sb = None
        for item in meta.get("structure", []):
            pg = item["page"]
            if pg < p_min or pg > p_max:
                continue
            t = item["title"]
            d = item.get("depth", 2)
            tl = t.lower()
            if SKIP_SECTION_RE.search(t) or "preface" in tl or "kind reader" in tl or "friendly reader" in tl or "to the reader" in tl:
                continue
            b = detect_book(t, allow_jer_lam_first=True)
            c = parse_chapter_heading(t)
            # Vol 4: Hosea (p.25), Joel (p.91), Jonah (p.139), Malachi (p.276)
            forced_book = False
            if slug == "coccejus-opera-vol-4":
                if "jonah and hosea" in tl:
                    b = 350
                    forced_book = True
                elif pg == 91 and tl.startswith("chapter i"):
                    b, c, forced_book = 360, 1, True
                elif pg == 139 and tl.startswith("chapter i"):
                    b, c, forced_book = 390, 1, True
                elif pg == 276 and tl.startswith("chapter i"):
                    b, c, forced_book = 460, 1, True
            if b in expected_set and d <= 3 and (forced_book or not re.match(r"^(?:Chapter|Chap\.|cap\.)\s+[IVXLCDM\d]+", t, re.I)):
                cur_sb = b
                page_events.setdefault(pg, []).append(("book", b, t))
                if c > 0:
                    page_events.setdefault(pg, []).append(("chap", c, t))
            elif c > 0 and cur_sb is not None:
                page_events.setdefault(pg, []).append(("chap", c, t))

        cur_book = None
        cur_chap = 0
        cur_v1, cur_v2 = 0, 0
        for p in pages:
            pno = p["n"]
            if pno < p_min or pno > p_max:
                continue
            body_lines, fns = extract_page_footnotes(p.get("en", ""))
            for kind, val, title in page_events.get(pno, []):
                if kind == "book":
                    cur_book = val
                    cur_chap = 1 if max_chaps.get(val, 99) == 1 else (0 if val != 230 else cur_chap)
                    cur_v1, cur_v2 = 0, 0
                    # Add section subheading for multi-part commentaries (e.g. Later Cares on Genesis, Major Commentaries on Isaiah)
                    if any(k in title.lower() for k in ("later cares", "last words", "last things", "major commentaries", "new paraphrase", "temple of ezekiel", "comparison of")):
                        buckets.setdefault((cur_book, cur_chap, 0, 0), []).append(fmt_heading(md_inline_to_html(title)))
                elif kind == "chap" and cur_book is not None:
                    if 1 <= val <= max_chaps.get(cur_book, 150):
                        if cur_chap > 0 and val != cur_chap and _page_has_chap_heading(body_lines, val):
                            continue
                        cur_chap = val
                        cur_v1, cur_v2 = 0, 0

            # Cocceius vol 6 2 Peter lacks structure chapter sub-entries: p.577=ch1, p.589 mid-page=ch2, p.608=ch3
            if slug == "coccejus-opera-vol-6" and cur_book == 680:
                if pno == 577 and cur_chap == 0:
                    cur_chap, cur_v1, cur_v2 = 1, 0, 0
                elif pno == 608 and cur_chap < 3:
                    cur_chap, cur_v1, cur_v2 = 3, 0, 0

            if cur_book is None:
                continue

            for raw_ln in body_lines:
                ls = raw_ln.strip()
                if not ls:
                    continue

                if slug == "coccejus-opera-vol-6" and cur_book == 680 and pno == 589 and ls.startswith("In this chapter he deals with corrupters"):
                    cur_chap, cur_v1, cur_v2 = 2, 0, 0

                if len(ls) < 75 and re.match(r"^(?:#{1,4}\s*)?(?:COMMENTARY\s+)?(?:CHAPTER|CHAP\.?|CAP\.?|PSALM)\s+[IVXLCDM\d]+\b", ls, re.I):
                    c_det = parse_chapter_heading(re.sub(r"^COMMENTARY\s+", "", ls, flags=re.I))
                    if 1 <= c_det <= max_chaps.get(cur_book, 150):
                        cur_chap = c_det
                        cur_v1, cur_v2 = 0, 0
                        continue

                # Verse detection inside chapter
                if cur_chap > 0:
                    m_v = _COCC_V_RE.match(ls)
                    if m_v:
                        max_v = _source_max_verse(cur_book, cur_chap)
                        v1 = int(m_v.group(1))
                        v2 = int(m_v.group(2)) if m_v.group(2) else v1
                        if 1 <= v1 <= max_v:
                            cur_v1 = v1
                            cur_v2 = v2 if v1 <= v2 <= max_v and (v2 - v1) <= 15 else v1

                resolved = resolve_inline_footnotes(ls, fns, mode="note")
                out_h = render_paragraph_html(resolved, style_lemma=False)
                if out_h:
                    buckets.setdefault((cur_book, cur_chap, cur_v1, cur_v2), []).append(out_h)

    rows, fragments = _finalize_buckets(
        buckets, link_scripture_refs, expand_ranges_with_fragments, hebrew_psalm_links=True
    )
    detailed_info = (
        "Johannes Cocceius (1603–1669), Biblical Commentaries from Opera Omnia Theologica, "
        "Vols. 1–6 (Amsterdam, 1673–1675) — Dutch Reformed federal/covenant exegesis covering "
        "Genesis–Deuteronomy, Judges, Psalms–Malachi, and all 27 books of the New Testament. "
        f"{PSALM_NOTE}{TFR_ATTR}"
    )
    origin = f"Johannes Cocceius, Opera Omnia Vols. 1–6 (Amsterdam, 1673–1675). {TFR_ATTR}"
    mod = write_module(
        "Cocceius-c",
        "Johannes Cocceius — Biblical Commentaries (1673; The Faith Received)",
        detailed_info,
        origin,
        rows,
        fragments=fragments,
    )
    mod["update_date"], mod["update_info"] = PSALM_FIX_DATE, PSALM_FIX_INFO
    return mod


# ---------------------------------------------------------------------------
# 5. Theodore Beza — Annotations on the New Testament (1598, all 27 NT books)
# ---------------------------------------------------------------------------
_BEZA_SKIP_HDR_RE = re.compile(
    r"^\[(?:Greek|Beza(?:'s)?\s+Latin|Vulgate|Old\s+Version|Syriac)\b|^#{1,4}\s*(?:Chapter|Chap\.?|Cap\.?)\s+[IVXLCDM\d]+\.?\s*\[(?:Greek|Beza|Vulgate)",
    re.I,
)
_BEZA_ANN_HDR_RE = re.compile(r"^(?:#{1,4}\s*)?ANNOTATIONS?\b", re.I)
_BEZA_VERSE_RE = re.compile(r"^(\d{1,3})\s+(?!\d)(.+)$")


def build_beza_nt(
    cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
):
    print("Building Theodore Beza — New Testament Annotations (The Faith Received)...")
    slug = "beza-novum-testamentum-annotationes-1598"
    ensure_tfr_slugs(cache_dir, [slug])
    meta, pages = load_tfr_volume(cache_dir, slug)

    # Map structure events (27 NT books, 260 chapters)
    page_events = {}
    first_body_page = 35
    cur_sb = None
    for item in meta.get("structure", []):
        pg = item["page"]
        if pg < first_body_page:
            continue
        t = item["title"]
        d = item.get("depth", 1)
        if SKIP_SECTION_RE.search(t):
            continue
        b = detect_book(t)
        c = parse_chapter_heading(t)
        if d == 1 and b is not None and b >= 470:
            cur_sb = b
            page_events.setdefault(pg, []).append(("book", b))
            if max_chaps.get(b, 99) == 1:
                page_events.setdefault(pg, []).append(("chap", 1))
        elif d == 2 and c > 0 and cur_sb is not None:
            page_events.setdefault(pg, []).append(("chap", c))

    buckets = OrderedDict()
    cur_book = 470
    cur_chap = 1
    cur_v = 0
    in_annotations = False

    for p in pages:
        pno = p["n"]
        if pno < first_body_page or pno >= 1167:
            continue
        body_lines, fns = extract_page_footnotes(p.get("en", ""))
        pending_chap = None
        for kind, val in page_events.get(pno, []):
            if kind == "book":
                cur_book = val
                cur_chap = 1
                cur_v = 0
                in_annotations = False
                pending_chap = None
            elif kind == "chap" and 1 <= val <= max_chaps.get(cur_book, 150):
                if cur_chap > 0 and val != cur_chap:
                    # Defer chapter switch so trailing verses of cur_chap on this page stay in cur_chap
                    pending_chap = val
                else:
                    cur_chap = val
                    cur_v = 0

        for raw_ln in body_lines:
            ls = raw_ln.strip()
            if not ls:
                continue

            # Detect switching into/out of ANNOTATIONS vs parallel Greek/Latin/Vulgate Bible text
            if _BEZA_ANN_HDR_RE.match(ls):
                in_annotations = True
                continue
            if _BEZA_SKIP_HDR_RE.match(ls):
                # Also extract chapter number if it's a chapter header like "### Chapter 18. [Greek]"
                c_det = parse_chapter_heading(ls)
                if 1 <= c_det <= max_chaps.get(cur_book, 150) and c_det != cur_chap:
                    cur_chap = c_det
                    cur_v = 0
                    pending_chap = None
                in_annotations = False
                continue
            if ls.startswith("### ") and any(k in ls.lower() for k in ("[greek]", "[beza", "[vulgate]", "according to ", "epistle of ", "acts of the")):
                in_annotations = False
                continue
            # Also honor standalone in-page chapter headings like "### Chap. VI."
            if len(ls) < 55 and re.match(r"^(?:#{1,4}\s*)?(?:CHAP\.?|CHAPTER|CAP\.?)\s+[IVXLCDM\d]+\.?\s*$", ls, re.I):
                c_det = parse_chapter_heading(ls)
                if 1 <= c_det <= max_chaps.get(cur_book, 150) and c_det != cur_chap:
                    cur_chap = c_det
                    cur_v = 0
                    pending_chap = None
                continue

            if not in_annotations:
                continue

            # Inside ANNOTATIONS: detect verse start "9 One-eyed, μονόφθαλμον..."
            m_v = _BEZA_VERSE_RE.match(ls)
            if m_v:
                cand_v = int(m_v.group(1))
                rest = m_v.group(2).strip()
                # If a page-level chapter switch is pending and verse resets downward, apply it now!
                if pending_chap is not None and (cand_v < cur_v or (cur_v == 0 and cand_v <= 5)):
                    cur_chap = pending_chap
                    cur_v = 0
                    pending_chap = None
                max_v = _get_max_verses().get((cur_book, cur_chap), 176)
                if 1 <= cand_v <= max_v and (cur_v == 0 or (cand_v >= cur_v and cand_v - cur_v <= 15)):
                    cur_v = cand_v
                    ls = rest

            resolved = resolve_inline_footnotes(ls, fns, mode="note")
            # Split multiple ¶ lemma notes inside one line
            if "¶" in resolved and len(resolved) > 220:
                sub_parts = [sp.strip() for sp in resolved.split("¶") if sp.strip()]
                out_h = "".join(render_paragraph_html("¶ " + sp, style_lemma=True) for sp in sub_parts)
            else:
                out_h = render_paragraph_html(resolved, style_lemma=True)
            if out_h:
                buckets.setdefault((cur_book, cur_chap, cur_v, cur_v), []).append(out_h)

        # If pending_chap was never triggered by a verse reset on this page, apply it for the next page
        if pending_chap is not None:
            cur_chap = pending_chap
            cur_v = 0

    rows, fragments = _finalize_buckets(buckets, link_scripture_refs, expand_ranges_with_fragments)
    detailed_info = (
        "Theodore Beza (1519–1605), Novum Testamentum Annotationes (Geneva, 1598, 5th & final major edition) — "
        "Beza's complete Reformed textual, philological, and theological annotations on all 27 books of the "
        "New Testament, which heavily influenced the Geneva Bible and King James Version. "
        "Interleaved Greek, Beza Latin, and Vulgate Bible-text columns were omitted to present Beza's annotations cleanly. "
        f"{TFR_ATTR}"
    )
    origin = f"Theodore Beza, Novum Testamentum Annotationes (Geneva, 1598). {TFR_ATTR}"
    mod = write_module(
        "Beza-c",
        "Theodore Beza — New Testament Annotations (1598; The Faith Received)",
        detailed_info,
        origin,
        rows,
        fragments=fragments,
    )
    mod["update_date"] = UPDATE_DATE_TFR
    mod["update_info"] = (
        f"({UPDATE_DATE_TFR}) Initial release — 1598 New Testament Annotations in English "
        "(AI translation by The Faith Received / Mere Orthodoxy, used with permission)"
    )
    return mod


def build_all_tfr(
    cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs
):
    return [
        build_poole_synopsis(cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs),
        build_piscator(cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs),
        build_de_dieu(cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs),
        build_cocceius(cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs),
        build_beza_nt(cache_dir, max_chaps, expand_ranges_with_fragments, write_module, fmt_heading, link_scripture_refs),
    ]


if __name__ == "__main__":
    import build
    mods = build_all_tfr(
        build.CACHE_DIR,
        build.MAX_CHAPS,
        build.expand_ranges_with_fragments,
        build.write_module,
        build.fmt_heading,
        build.link_scripture_refs,
    )
    print(json.dumps(mods, indent=2))
