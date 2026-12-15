#!/usr/bin/env python3
"""Build StrongPlus — Enhanced Strong's Hebrew & Greek Lexicon for MyBible.

Combines Tyndale House STEPBible Extended Strong's (TBESH / TBESG, CC BY 4.0 —
BDB outlines + 1,392 Hebrew homograph splits + Abbott-Smith/LSJ Greek with LXX
Hebrew equivalents), Strong's original pronunciation & etymology, Abbott-Smith
NT synonyms, and exact KJV rendering frequencies computed from modules/KJV.zip.
"""

from collections import Counter, OrderedDict
import concurrent.futures
import html
import json
import os
import re
import sqlite3
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

TBESH_URL = (
    "https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/Lexicons/"
    "TBESH%20-%20Translators%20Brief%20lexicon%20of%20Extended%20Strongs%20for%20Hebrew%20-%20STEPBible.org%20CC%20BY.txt"
)
TBESG_URL = (
    "https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/Lexicons/"
    "TBESG%20-%20Translators%20Brief%20lexicon%20of%20Extended%20Strongs%20for%20Greek%20-%20STEPBible.org%20CC%20BY.txt"
)
HEBREW_STRONG_URL = "https://raw.githubusercontent.com/openscriptures/HebrewLexicon/master/HebrewStrong.xml"
GREEK_STRONG_URL = "https://raw.githubusercontent.com/morphgnt/strongs-dictionary-xml/master/strongsgreek.xml"
ABBOTT_SMITH_URL = "https://raw.githubusercontent.com/translatable-exegetical-tools/Abbott-Smith/master/abbott-smith.tei.xml"
AQUIFER_BDB_BASE = "https://raw.githubusercontent.com/BibleAquifer/BDBHebrewLexicon/main/eng/json"
AQUIFER_BDB_FILES = [f"{i:03d}.content.json" for i in range(23)]

# Standard 1..66 canonical book index -> (MyBible book_number, max_chapters) for BDB <ref b="...">
CANON66_TO_MYBIBLE = {
    1: (10, 50), 2: (20, 40), 3: (30, 27), 4: (40, 36), 5: (50, 34), 6: (60, 24),
    7: (70, 21), 8: (80, 4), 9: (90, 31), 10: (100, 24), 11: (110, 22), 12: (120, 25),
    13: (130, 29), 14: (140, 36), 15: (150, 10), 16: (160, 13), 17: (190, 10), 18: (220, 42),
    19: (230, 150), 20: (240, 31), 21: (250, 12), 22: (260, 8), 23: (290, 66), 24: (300, 52),
    25: (310, 5), 26: (330, 48), 27: (340, 12), 28: (350, 14), 29: (360, 3), 30: (370, 9),
    31: (380, 1), 32: (390, 4), 33: (400, 7), 34: (410, 3), 35: (420, 3), 36: (430, 3),
    37: (440, 2), 38: (450, 14), 39: (460, 4), 40: (470, 28), 41: (480, 16), 42: (490, 24),
    43: (500, 21), 44: (510, 28), 45: (520, 16), 46: (530, 16), 47: (540, 13), 48: (550, 6),
    49: (560, 6), 50: (570, 4), 51: (580, 4), 52: (590, 5), 53: (600, 3), 54: (610, 6),
    55: (620, 4), 56: (630, 3), 57: (640, 1), 58: (650, 13), 59: (660, 5), 60: (670, 5),
    61: (680, 3), 62: (690, 5), 63: (700, 1), 64: (710, 1), 65: (720, 1), 66: (730, 22),
}

# OSIS / STEPBible 3-4 letter book abbreviations -> (MyBible book_number, max_chapters)
OSIS_TO_MYBIBLE = {
    "Gen": (10, 50), "Exo": (20, 40), "Lev": (30, 27), "Num": (40, 36), "Deu": (50, 34),
    "Jos": (60, 24), "Jdg": (70, 21), "Rut": (80, 4), "1Sa": (90, 31), "2Sa": (100, 24),
    "1Ki": (110, 22), "2Ki": (120, 25), "1Ch": (130, 29), "2Ch": (140, 36),
    "Ezr": (150, 10), "Neh": (160, 13), "Est": (190, 10), "Job": (220, 42),
    "Psa": (230, 150), "Pss": (230, 150), "PSS": (230, 150), "Pro": (240, 31),
    "Ecc": (250, 12), "Sng": (260, 8), "Isa": (290, 66), "Jer": (300, 52),
    "Lam": (310, 5), "Ezk": (330, 48), "Dan": (340, 12), "Hos": (350, 14),
    "Jol": (360, 3), "Amo": (370, 9), "Oba": (380, 1), "Jon": (390, 4),
    "Mic": (400, 7), "Nam": (410, 3), "Hab": (420, 3), "Zep": (430, 3),
    "Hag": (440, 2), "Zec": (450, 14), "Mal": (460, 4),
    "Mat": (470, 28), "Matt": (470, 28), "Mrk": (480, 16), "Mark": (480, 16),
    "Luk": (490, 24), "Luke": (490, 24), "Jhn": (500, 21), "John": (500, 21),
    "Act": (510, 28), "Acts": (510, 28), "Rom": (520, 16),
    "1Co": (530, 16), "1Cor": (530, 16), "2Co": (540, 13), "2Cor": (540, 13),
    "Gal": (550, 6), "Eph": (560, 6), "Php": (570, 4), "Phil": (570, 4),
    "Col": (580, 4), "1Th": (590, 5), "2Th": (600, 3),
    "1Ti": (610, 6), "1Tim": (610, 6), "2Ti": (620, 4), "2Tim": (620, 4),
    "Tit": (630, 3), "Phm": (640, 1), "Heb": (650, 13), "Jas": (660, 5),
    "1Pe": (670, 5), "1Pet": (670, 5), "2Pe": (680, 3), "2Pet": (680, 3),
    "1Jn": (690, 5), "1Jo": (690, 5), "2Jn": (700, 1), "3Jn": (710, 1),
    "Jud": (720, 1), "Rev": (730, 22),
}

NUM_TO_SHORT = {
    10: "Gen", 20: "Exo", 30: "Lev", 40: "Num", 50: "Deu", 60: "Josh", 70: "Judg", 80: "Ruth",
    90: "1Sam", 100: "2Sam", 110: "1Kin", 120: "2Kin", 130: "1Chr", 140: "2Chr", 150: "Ezr",
    160: "Neh", 190: "Esth", 220: "Job", 230: "Ps", 240: "Prov", 250: "Eccl", 260: "Song",
    290: "Isa", 300: "Jer", 310: "Lam", 330: "Ezek", 340: "Dan", 350: "Hos", 360: "Joel",
    370: "Am", 380: "Oba", 390: "Jona", 400: "Mic", 410: "Nah", 420: "Hab", 430: "Zeph",
    440: "Hag", 450: "Zech", 460: "Mal", 470: "Mat", 480: "Mar", 490: "Luk", 500: "John",
    510: "Acts", 520: "Rom", 530: "1Cor", 540: "2Cor", 550: "Gal", 560: "Eph", 570: "Phil",
    580: "Col", 590: "1Ths", 600: "2Ths", 610: "1Tim", 620: "2Tim", 630: "Tit", 640: "Phlm",
    650: "Heb", 660: "Jam", 670: "1Pet", 680: "2Pet", 690: "1Jn", 700: "2Jn", 710: "3Jn",
    720: "Jud", 730: "Rev",
}

# High-fanout Greek prefixes/prepositions/particles excluded as union-find bridges so cognate groups stay focused
_SKIP_GREEK_BRIDGES = {
    "G1", "G303", "G473", "G575", "G906", "G1223", "G1492", "G1510", "G1519", "G1537",
    "G1722", "G1909", "G2046", "G2192", "G2476", "G2532", "G2596", "G3004", "G3326",
    "G3588", "G3756", "G3844", "G4012", "G4160", "G4253", "G4314", "G4862", "G5228",
    "G5259", "G5342",
}

_STEP_MORPH_MAP = {
    "H:N-M": "Masc. Noun", "H:N-F": "Fem. Noun", "H:N": "Noun", "H:V": "Verb",
    "H:A": "Adjective", "H:Adv": "Adverb", "H:Prep": "Preposition", "H:Conj": "Conjunction",
    "H:Intj": "Interjection", "H:Pron": "Pronoun", "H:Part": "Particle",
    "A:N-M": "Aramaic Masc. Noun", "A:N-F": "Aramaic Fem. Noun", "A:N": "Aramaic Noun",
    "A:V": "Aramaic Verb", "A:A": "Aramaic Adj.", "A:Adv": "Aramaic Adv.",
    "A:Prep": "Aramaic Prep.", "A:Conj": "Aramaic Conj.", "A:Pron": "Aramaic Pron.",
    "N:N-M-P": "Proper Name (M)", "N:N-F-P": "Proper Name (F)", "N:N--L": "Place Name",
    "N:N--G": "Gentilic", "N:N--T": "Title / Name",
    "G:N-M": "Masc. Noun", "G:N-F": "Fem. Noun", "G:N-N": "Neut. Noun", "G:N": "Noun",
    "G:V": "Verb", "G:A": "Adjective", "G:ADV": "Adverb", "G:PREP": "Preposition",
    "G:CONJ": "Conjunction", "G:PRT": "Particle", "G:PRON": "Pronoun", "G:INJ": "Interjection",
    "G:T": "Article", "G:N-M-P": "Proper Name (M)", "G:N-F-P": "Proper Name (F)",
    "G:N-N-L": "Place Name", "G:N-F-L": "Place Name", "G:N-M-L": "Place Name",
}

LEXICON_HTML_STYLE = (
    "body{line-height:1.55;}"
    "p{margin:0.42em 0;padding:0;}"
    "p.head{margin:0.15em 0 0.55em 0;font-size:1.06em;}"
    "p.kjv{margin:0.45em 0 0.65em 0;padding:0.4em 0.65em;border-left:3px solid %COLOR_GREEN%;}"
    "p.etym{margin:0.4em 0 0.6em 0;color:%COLOR_GREY%;font-size:0.94em;}"
    "p.sense-head{margin:0.75em 0 0.25em 0;}"
    "p.def{margin:0.3em 0;}"
    "p.sub1{margin:0.22em 0 0.22em 0.9em;}"
    "p.sub2{margin:0.18em 0 0.18em 1.8em;}"
    "p.bdb{margin:0.35em 0;font-size:0.96em;}"
    "p.bdb-pt{margin:0.25em 0 0.25em 0.85em;font-size:0.95em;}"
    "h4{margin:0.8em 0 0.35em 0;font-size:1.02em;color:%COLOR_RED%;"
    "border-bottom:1px solid %COLOR_RED%;padding-bottom:0.12em;}"
    ".orig{font-size:1.22em;font-weight:bold;color:%COLOR_PURPLE%;}"
    ".xlit{font-style:italic;color:%COLOR_GREY%;}"
    ".pos{font-size:0.88em;color:%COLOR_GREY%;}"
    ".gloss{font-weight:bold;color:%COLOR_GREEN%;}"
    "a{color:%COLOR_BLUE%;text-decoration:none;}"
    "hr{border:0;border-top:1px solid %COLOR_GREY%;margin:0.7em 0;}"
)

_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
_STRONGS_INLINE_RE = re.compile(r"\b([HG])0*([1-9]\d{0,3})([A-Za-z])?\b")
_STEP_REF_RE = re.compile(r"<ref='([^']+)'>(.*?)</ref>", re.S)
_GREEK_HEB_RE = re.compile(r"([\u0370-\u03FF\u1F00-\u1FFF]+|[\u0590-\u05FF]+)")


def _fetch_cached(cache_dir, url, filename):
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, filename)
    if not os.path.exists(path) or os.path.getsize(path) < 1000:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            with open(path, "wb") as f:
                f.write(r.read())
    return path


def _norm_pos(code):
    code = (code or "").strip()
    if code in _STEP_MORPH_MAP:
        return _STEP_MORPH_MAP[code]
    for k, v in _STEP_MORPH_MAP.items():
        if code.startswith(k):
            return v
    return code


def _osis_to_mybible_href(osis_ref):
    """Convert STEPBible OSIS ref like 'Ezk.16.51' or 'Mat.5.3-Mat.5.12' to 'B:330 16:51'."""
    m = re.match(
        r"^([1-4]?[A-Za-z]+)\.(\d+)\.(\d+)(?:-(?:[1-4]?[A-Za-z]+\.)?(?:(\d+)\.)?(\d+))?$",
        osis_ref.strip(),
    )
    if not m:
        return None
    bk_info = OSIS_TO_MYBIBLE.get(m.group(1))
    if not bk_info:
        return None
    bnum, max_ch = bk_info
    c1, v1 = int(m.group(2)), int(m.group(3))
    if not (1 <= c1 <= max_ch and 1 <= v1 <= 176):
        return None
    c2 = int(m.group(4)) if m.group(4) else c1
    v2 = int(m.group(5)) if m.group(5) else None
    if v2 and c2 == c1 and v1 < v2 <= 176:
        return f"B:{bnum} {c1}:{v1}-{v2}"
    return f"B:{bnum} {c1}:{v1}"


def _link_strongs_refs(html_str, valid_topics):
    """Turn inline H#### / G#### tokens (outside tags/anchors) into tappable S: links."""
    parts = _TAG_SPLIT_RE.split(html_str)
    in_a = False
    out = []
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            low = part.lower()
            if low.startswith("<a ") or low == "<a>":
                in_a = True
            elif low.startswith("</a"):
                in_a = False
            out.append(part)
            continue
        if in_a:
            out.append(part)
            continue

        def _repl(m):
            topic = f"{m.group(1)}{m.group(2)}"
            if topic not in valid_topics:
                return m.group(0)
            return f"<a href='S:{topic}'>{m.group(0)}</a>"

        out.append(_STRONGS_INLINE_RE.sub(_repl, part))
    return "".join(out)


def _color_orig_script(html_str):
    """Color inline Greek & Hebrew Unicode spans in %COLOR_PURPLE% outside anchors/fonts."""
    parts = _TAG_SPLIT_RE.split(html_str)
    skip = 0
    out = []
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            low = part.lower()
            if low.startswith(("<a ", "<a>", "<font ")):
                skip += 1
            elif low.startswith(("</a", "</font")) and skip > 0:
                skip -= 1
            out.append(part)
        elif skip > 0:
            out.append(part)
        else:
            out.append(_GREEK_HEB_RE.sub(r"<font color='%COLOR_PURPLE%'>\1</font>", part))
    return "".join(out)


def _sanitize_step_html(raw, valid_topics, balance_fn, link_refs_fn):
    """Convert STEPBible TBESH/TBESG meaning markup into strictly balanced MyBible HTML."""
    if not raw:
        return ""
    s = raw.strip()
    # Replace STEPBible <ref='OSIS'>label</ref> with temporary placeholders before escaping unknown tags
    links = []

    def _save_ref(m):
        href = _osis_to_mybible_href(m.group(1))
        label = html.escape(re.sub(r"<[^>]+>", "", m.group(2)).strip())
        if not label:
            return ""
        idx = len(links)
        links.append(f"<a href='{href}'>{label}</a>" if href else label)
        return f"\x00L{idx}\x00"

    s = _STEP_REF_RE.sub(_save_ref, s)
    # Normalize allowed formatting tags & <br> splits
    s = re.sub(r"<\s*br\s*/?\s*>", "\n", s, flags=re.I)
    # Preserve <b>, </b>, <i>, </i>, <em>, </em>, <sup>, </sup>, <sub>, </sub>; escape stray < / >
    allowed = []

    def _save_tag(m):
        tag = m.group(1).lower()
        close = "/" if m.group(0).startswith("</") else ""
        if tag == "i":
            tag = "em"
        idx = len(allowed)
        allowed.append(f"<{close}{tag}>")
        return f"\x00T{idx}\x00"

    s = re.sub(r"</?(b|i|em|sup|sub)>", _save_tag, s, flags=re.I)
    # Drop any remaining unknown XML tags from STEPBible notes
    s = re.sub(r"<[^>]+>", "", s)
    s = html.escape(s)
    for idx, tag_str in enumerate(allowed):
        s = s.replace(f"\x00T{idx}\x00", tag_str)
    for idx, lnk_str in enumerate(links):
        s = s.replace(f"\x00L{idx}\x00", lnk_str)

    # Split lines into clean indented paragraphs
    paras = []
    for line in s.splitlines():
        line = line.strip()
        if not line:
            continue
        cls = "def"
        if line.startswith("____"):
            cls = "sub2"
            line = line[4:].strip()
        elif line.startswith("__"):
            cls = "sub1"
            line = line[2:].strip()
        elif re.match(r"^\d+[a-z]\d+\)", line):
            cls = "sub2"
        elif re.match(r"^\d+[a-z]\)", line):
            cls = "sub1"
        line = balance_fn(line)
        line = link_refs_fn(line)
        line = _link_strongs_refs(line, valid_topics)
        line = _color_orig_script(line)
        paras.append(f"<p class='{cls}'>{line}</p>")
    return "".join(paras)


# English function words stripped from KJV phrase edges when a content word remains
_KJV_STOP_EDGE = {
    "a", "an", "and", "are", "as", "at", "be", "because", "been", "being", "but", "by",
    "did", "do", "dost", "doth", "for", "from", "had", "has", "hast", "hath", "have",
    "he", "her", "him", "his", "i", "if", "in", "into", "is", "it", "its", "may", "me",
    "might", "mine", "my", "no", "nor", "not", "of", "on", "or", "our", "shall", "shalt",
    "she", "should", "so", "that", "the", "thee", "their", "them", "then", "there", "these",
    "they", "thine", "this", "those", "thou", "thy", "to", "unto", "upon", "us", "was",
    "wast", "we", "were", "what", "when", "where", "which", "who", "whom", "whose", "will",
    "wilt", "with", "would", "ye", "you", "your",
}


def _clean_kjv_phrase(words):
    """Trim leading/trailing KJV function words so 'for his mercy' groups cleanly with 'mercy'."""
    i, j = 0, len(words)
    while i < j - 1 and words[i] in _KJV_STOP_EDGE:
        i += 1
    while j > i + 1 and words[j - 1] in _KJV_STOP_EDGE:
        j -= 1
    return " ".join(words[i:j])


def _extract_kjv_stats_and_morph(mod_dir, cache_dir):
    """Compute exact KJV rendering counts, first occurrence, and copy morphology_indications from KJV.zip."""
    kjv_zip = os.path.join(mod_dir, "KJV.zip")
    assert os.path.exists(kjv_zip), f"Missing {kjv_zip}; build KJV before StrongPlus"
    tmp_db = os.path.join(cache_dir, "tmp_kjv_for_strongs.sqlite3")
    with zipfile.ZipFile(kjv_zip) as zf:
        with open(tmp_db, "wb") as f:
            f.write(zf.read("KJV.SQLite3"))

    con = sqlite3.connect(tmp_db)
    morph_rows = con.execute(
        "SELECT indication, applicable_to, language, meaning FROM morphology_indications"
    ).fetchall()

    # Tokenize verse into (word_text, [strong_nums]) keeping contiguous phrases per Strong's number
    counts = {}       # "H1254" -> Counter({"created": 10, ...})
    totals = Counter()
    first_occ = {}    # "H1254" -> (b, c, v)

    word_tag_re = re.compile(r"([A-Za-z][A-Za-z'’-]*)(?:</?(?:i|J)>|[.,;:?!\"'’)\]])*((?:<S>\d+</S>)+)")
    s_num_re = re.compile(r"<S>(\d+)</S>")

    for b, c, v, txt in con.execute(
        "SELECT book_number, chapter, verse, text FROM verses ORDER BY book_number, chapter, verse"
    ):
        prefix = "H" if b < 470 else "G"
        # Strip footnotes, morphology tags, paragraph breaks so word+<S> stays adjacent
        clean = re.sub(r"<[fm]>[^<]*</[fm]>|<pb/>|<br/>|</?[iJ]>", "", txt)
        # Collect contiguous runs of words tagged with each Strong's number in this verse
        active = {}  # strong_key -> list of words in current contiguous run
        last_pos = -1
        for m in word_tag_re.finditer(clean):
            word = m.group(1).lower()
            skeys = [f"{prefix}{int(n)}" for n in s_num_re.findall(m.group(2))]
            gap = clean[last_pos:m.start()] if last_pos >= 0 else ""
            adjacent = last_pos >= 0 and gap.strip() == ""
            # Flush any active Strong's number not continuing on this adjacent word
            for k in list(active.keys()):
                if not (adjacent and k in skeys):
                    phrase = _clean_kjv_phrase(active.pop(k))
                    counts.setdefault(k, Counter())[phrase] += 1
                    totals[k] += 1
            for k in dict.fromkeys(skeys):
                if k not in first_occ:
                    first_occ[k] = (b, c, v)
                active.setdefault(k, []).append(word)
            last_pos = m.end()
        for k, words in active.items():
            phrase = _clean_kjv_phrase(words)
            counts.setdefault(k, Counter())[phrase] += 1
            totals[k] += 1

    con.close()
    os.remove(tmp_db)
    return counts, totals, first_occ, morph_rows


def _parse_hebrew_strong(xml_path):
    """Parse OpenScriptures HebrewStrong.xml -> pron, xlit, lexeme, source_html, meaning, roots."""
    root = ET.parse(xml_path).getroot()
    ns_prefix = root.tag.split("}")[0] + "}" if "}" in root.tag else ""
    out = {}
    edges = []  # (child, parent)
    for e in root.iter(f"{ns_prefix}entry"):
        eid = e.attrib.get("id", "").strip()
        if not re.fullmatch(r"H\d+", eid):
            continue
        w_el = e.find(f"{ns_prefix}w")
        lexeme = (w_el.text or "").strip() if w_el is not None else ""
        xlit = (w_el.attrib.get("xlit") or "").strip() if w_el is not None else ""
        pron = (w_el.attrib.get("pron") or "").strip() if w_el is not None else ""
        pos = (w_el.attrib.get("pos") or "").strip() if w_el is not None else ""

        src_el = e.find(f"{ns_prefix}source")
        src_txt = ""
        if src_el is not None:
            for ref_el in src_el.iter():
                src_ref = ref_el.attrib.get("src", "").strip()
                if re.fullmatch(r"H\d+", src_ref):
                    edges.append((eid, src_ref))
            buf = [src_el.text or ""]
            for ch in src_el:
                src_ref = ch.attrib.get("src", "").strip()
                if re.fullmatch(r"H\d+", src_ref):
                    buf.append(src_ref)
                elif ch.text:
                    buf.append(ch.text)
                if ch.tail:
                    buf.append(ch.tail)
            src_txt = re.sub(r"\s+", " ", "".join(buf)).strip()

        mean_el = e.find(f"{ns_prefix}meaning")
        mean_txt = re.sub(r"\s+", " ", "".join(mean_el.itertext())).strip() if mean_el is not None else ""
        out[eid] = {
            "lexeme": lexeme, "xlit": xlit, "pron": pron, "pos": pos,
            "source": src_txt, "meaning": mean_txt,
        }
    return out, edges


def _parse_greek_strong(xml_path):
    """Parse MorphGNT strongsgreek.xml -> pron, xlit, lexeme, derivation, def, roots."""
    root = ET.parse(xml_path).getroot()
    out = {}
    edges = []
    for e in root.iter("entry"):
        s_el = e.find("strongs")
        if s_el is None or not (s_el.text and s_el.text.strip().isdigit()):
            continue
        gid = f"G{int(s_el.text.strip())}"
        grk_el = e.find("greek")
        lexeme = (grk_el.attrib.get("unicode") or "").strip() if grk_el is not None else ""
        xlit = (grk_el.attrib.get("translit") or "").strip() if grk_el is not None else ""
        pron_el = e.find("pronunciation")
        pron = (pron_el.attrib.get("strongs") or "").strip() if pron_el is not None else ""

        deriv_el = e.find("strongs_derivation")
        deriv_txt = ""
        if deriv_el is not None:
            buf = [deriv_el.text or ""]
            for ch in deriv_el:
                if ch.tag == "strongsref":
                    lang = (ch.attrib.get("language") or "GREEK").upper()
                    num = (ch.attrib.get("strongs") or "").strip()
                    if num.isdigit():
                        pfx = "H" if lang == "HEBREW" else "G"
                        ref = f"{pfx}{int(num)}"
                        buf.append(ref)
                        if pfx == "G":
                            edges.append((gid, ref))
                elif ch.tag == "greek" and ch.attrib.get("unicode"):
                    buf.append(ch.attrib["unicode"])
                elif ch.text:
                    buf.append(ch.text)
                if ch.tail:
                    buf.append(ch.tail)
            deriv_txt = re.sub(r"\s+", " ", "".join(buf)).strip()

        def_el = e.find("strongs_def")
        def_txt = re.sub(r"\s+", " ", "".join(def_el.itertext())).strip() if def_el is not None else ""
        out[gid] = {
            "lexeme": lexeme, "xlit": xlit, "pron": pron,
            "source": deriv_txt, "meaning": def_txt,
        }
    return out, edges


def _parse_step_lexicon(path, prefix):
    """Parse STEPBible TBESH or TBESG TSV -> OrderedDict[base_strong -> list of row dicts]."""
    groups = OrderedDict()
    pat = re.compile(rf"^{prefix}(\d{{4}})([A-Za-z])?$")
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 8:
                continue
            m = pat.match(parts[0].strip())
            if not m:
                continue
            base = f"{prefix}{int(m.group(1))}"
            sub_id = parts[1].split()[0].strip() if parts[1].strip() else parts[0].strip()
            groups.setdefault(base, []).append({
                "sub_id": sub_id,
                "lexeme": parts[3].strip(),
                "xlit": parts[4].strip(),
                "morph": parts[5].strip(),
                "gloss": parts[6].strip(),
                "meaning": parts[7].strip(),
            })
    return groups


def _build_cognate_groups(h_edges, g_edges, valid_topics):
    """Build tight lexical cognate groups by immediate root (avoids transitive mega-chains via compounds)."""
    by_root = OrderedDict()
    for edges, skip in ((h_edges, set()), (g_edges, _SKIP_GREEK_BRIDGES)):
        for child, root in edges:
            if child in valid_topics and root in valid_topics and child != root and root not in skip:
                grp = by_root.setdefault(root, {root})
                grp.add(child)

    rows = []
    seen = set()
    gid = 1
    for members in by_root.values():
        if 2 <= len(members) <= 35:
            key = tuple(sorted(members, key=lambda x: (x[0], int(x[1:]))))
            if key not in seen:
                seen.add(key)
                for s in key:
                    rows.append((gid, s))
                gid += 1
    return rows


def _norm_greek_key(word):
    """Normalize polytonic Greek word to lowercase accent-stripped key for Abbott-Smith matching."""
    w = unicodedata.normalize("NFD", word.strip().lower())
    w = "".join(ch for ch in w if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^α-ως]", "", w)


def _build_synonym_groups(as_xml_path, valid_topics):
    """Extract NT Greek synonym groups from Abbott-Smith's explicit SYN. blocks."""
    txt = open(as_xml_path, encoding="utf-8", errors="replace").read()
    lemma_to_g = {}
    entry_syns = []

    trench_groups = {}
    for m in re.finditer(r'<entry\b[^>]*n="([^"]+)"[^>]*>(.*?)</entry>', txt, re.S):
        n_attr, body = m.group(1), m.group(2)
        parts = n_attr.split("|")
        gnums = [p for p in parts[1:] if re.fullmatch(r"G\d+", p) and p in valid_topics]
        if not gnums:
            continue
        key = _norm_greek_key(parts[0])
        if key and key not in lemma_to_g:
            lemma_to_g[key] = gnums[0]
        sm = re.search(r"SYN\.</emph>:?\s*(.*?)</re>", body, re.S)
        if sm:
            refs = re.findall(r'<ref[^>]*>\s*<foreign[^>]*xml:lang="grc"[^>]*>([^<]+)</foreign>\s*</ref>', sm.group(1))
            if refs:
                entry_syns.append((gnums[0], refs))
        for tm in re.finditer(r"Syn\.</emph>,?\s*§+\s*([ivxlc]+)\b", body, re.I):
            trench_groups.setdefault(tm.group(1).lower(), set()).add(gnums[0])

    rows = []
    seen_sets = set()
    gid = 1
    for g0, ref_words in entry_syns:
        grp = {g0}
        for rw in ref_words:
            target = lemma_to_g.get(_norm_greek_key(rw))
            if target and target in valid_topics:
                grp.add(target)
        if 2 <= len(grp) <= 12:
            key = tuple(sorted(grp, key=lambda x: int(x[1:])))
            if key not in seen_sets:
                seen_sets.add(key)
                for s in key:
                    rows.append((gid, s))
                gid += 1
    for members in trench_groups.values():
        if 2 <= len(members) <= 12:
            key = tuple(sorted(members, key=lambda x: int(x[1:])))
            if key not in seen_sets:
                seen_sets.add(key)
                for s in key:
                    rows.append((gid, s))
                gid += 1
    return rows


def _expand_strongs_list(raw_str):
    """Expand Aquifer Strong's strings like '251,256–57,740–41' into ['H251', 'H256', 'H257', ...]."""
    out = []
    for tok in re.split(r"[,;]+", raw_str):
        tok = tok.strip().rstrip("+")
        if not tok:
            continue
        m_rng = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", tok)
        if m_rng:
            a_str, b_str = m_rng.group(1), m_rng.group(2)
            a = int(a_str)
            # Handle abbreviated end numbers like '168–69' -> 168..169, '704–05' -> 704..705
            if len(b_str) < len(a_str):
                b = int(a_str[: len(a_str) - len(b_str)] + b_str)
            else:
                b = int(b_str)
            if 1 <= a <= b <= 8674 and (b - a) <= 20:
                out.extend(f"H{n}" for n in range(a, b + 1))
            elif 1 <= a <= 8674:
                out.append(f"H{a}")
        else:
            m_one = re.match(r"^(\d+)", tok)
            if m_one:
                n = int(m_one.group(1))
                if 1 <= n <= 8674:
                    out.append(f"H{n}")
    return list(dict.fromkeys(out))


def _parse_aquifer_bdb(cache_dir):
    """Download & parse all 23 CC0 BibleAquifer BDB JSON files (real Arabic/Syriac/Ethiopic Unicode)."""
    aq_dir = os.path.join(cache_dir, "aquifer_bdb")
    os.makedirs(aq_dir, exist_ok=True)

    def _fetch_one(fn):
        return _fetch_cached(aq_dir, f"{AQUIFER_BDB_BASE}/{fn}", fn)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        paths = list(ex.map(_fetch_one, AQUIFER_BDB_FILES))

    by_strong = OrderedDict()  # "H1254" -> list of raw sub-entry HTML strings
    cid_to_strong = {}         # "BDB01431" -> "H1254"

    p_block_re = re.compile(r"<p\b[^>]*>.*?</p>", re.S)
    str_re = re.compile(r'<span\s+class="strongs-number">([^<]+)</span>')

    for p in paths:
        for item in json.loads(open(p, encoding="utf-8").read()):
            cid = item.get("content_id", "")
            body = re.sub(r"<style>.*?</style>", "", item.get("content", ""), flags=re.S)
            # Split article into sub-entries keyed by each <p>'s <span class="strongs-number">
            cur_hnums = []
            cur_ps = []

            def flush_sub():
                nonlocal cur_hnums, cur_ps
                if cur_hnums and cur_ps:
                    chunk = "".join(cur_ps)
                    if cid and cid not in cid_to_strong:
                        cid_to_strong[cid] = cur_hnums[0]
                    for hn in cur_hnums:
                        by_strong.setdefault(hn, []).append(chunk)
                cur_hnums = []
                cur_ps = []

            for pm in p_block_re.finditer(body):
                p_html = pm.group(0)
                sm = str_re.search(p_html)
                if sm:
                    hnums = _expand_strongs_list(sm.group(1))
                    if hnums:
                        flush_sub()
                        cur_hnums = hnums
                        cur_ps = [p_html]
                        continue
                if cur_hnums:
                    cur_ps.append(p_html)
            flush_sub()

    return by_strong, cid_to_strong


_AQ_BIBLE_REF_RE = re.compile(
    r'<data\b[^>]*class="bible-ref"[^>]*data-start-ref="(\d{8})"[^>]*data-end-ref="(\d{8})"[^>]*>(.*?)</data>',
    re.S,
)
_AQ_RES_REF_RE = re.compile(
    r'<data\b[^>]*class="resource-ref"[^>]*data-content-id="(BDB\d+)"[^>]*>(.*?)</data>',
    re.S,
)


def _sanitize_aquifer_bdb_html(raw_html, cid_to_strong, valid_topics, balance_fn):
    """Convert CC0 BibleAquifer BDB HTML (w/ real Arabic/Syriac/Ethiopic Unicode) to balanced MyBible HTML."""
    s = raw_html.strip()
    # Strip redundant leading "[Str 1254]" tag since we're already inside the H1254 article
    s = re.sub(r'<abbr>\s*\[Str<span\s+class="strongs-number">[^<]+</span>\]\s*</abbr>\s*', "", s)

    # Convert <data class="bible-ref" data-start-ref="BBCCCVVV" ...>label</data> -> tappable B: links
    def _repl_bref(m):
        sref, eref = m.group(1), m.group(2)
        label = re.sub(r"<[^>]+>", "", m.group(3)).strip()
        if not label:
            return ""
        b1, c1, v1 = int(sref[:2]), int(sref[2:5]), int(sref[5:8])
        b2, c2, v2 = int(eref[:2]), int(eref[2:5]), int(eref[5:8])
        bk_info = CANON66_TO_MYBIBLE.get(b1)
        if bk_info:
            bnum, max_ch = bk_info
            if 1 <= c1 <= max_ch and 1 <= v1 <= 176:
                href = f"B:{bnum} {c1}:{v1}-{v2}" if (b2 == b1 and c2 == c1 and v1 < v2 <= 176) else f"B:{bnum} {c1}:{v1}"
                return f"<a href='{href}'>{label}</a>"
        return label

    s = _AQ_BIBLE_REF_RE.sub(_repl_bref, s)

    # Convert <data class="resource-ref" data-content-id="BDB...">inner</data> -> tappable S: links
    def _repl_rref(m):
        cid, inner = m.group(1), m.group(2).strip()
        target = cid_to_strong.get(cid)
        plain = re.sub(r"<[^>]+>", "", inner).strip()
        if target and target in valid_topics and plain:
            return f"<a href='S:{target}'>{plain}</a>"
        return inner

    s = _AQ_RES_REF_RE.sub(_repl_rref, s)

    # Color all non-Roman scripts (Hebrew, Arabic, Syriac, Ethiopic, Greek, Samaritan, Persian) in %COLOR_PURPLE%
    s = re.sub(
        r'<span\s+class="(?:hebrew|arabic|syriac|ethiopic|greek|samaritan|persian)"[^>]*>',
        "<font color='%COLOR_PURPLE%'>",
        s,
    )
    s = re.sub(r'<span\s+class="[^"]*"[^>]*>', "", s)
    s = s.replace("</span>", "</font>")  # unbalanced extra </font> cleaned by _balance_bdb_line
    s = re.sub(r"</?(?:abbr|data|blockquote)\b[^>]*>", "", s)
    s = re.sub(r"<i\b[^>]*>", "<em>", s)
    s = s.replace("</i>", "</em>")
    s = re.sub(r"</?p\b[^>]*>|<br\s*/?>", "\n", s, flags=re.I)

    out = []
    for raw_line in s.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or not re.sub(r"<[^>]+>", "", line).strip():
            continue
        line = _balance_bdb_line(line, balance_fn)
        out.append(f"<p class='bdb'>{line}</p>")
    return "".join(out)


def _balance_bdb_line(frag, _balance_fn):
    """Strictly balance inline tags (b, em, i, sup, sub, span, font, a) on a single BDB paragraph."""
    keep = {"b", "strong", "em", "i", "sup", "sub", "span", "font", "a"}
    stack = []
    out = []
    for tok in _TAG_SPLIT_RE.split(frag):
        if not tok:
            continue
        if tok.startswith("<"):
            mo = re.match(r"^<([a-zA-Z0-9]+)(?:\s[^>]*)?>$", tok)
            mc = re.match(r"^</([a-zA-Z0-9]+)\s*>$", tok)
            if mo:
                t = mo.group(1).lower()
                if t in keep:
                    # Never nest <a> inside <a>
                    if t == "a" and "a" in stack:
                        continue
                    stack.append(t)
                    out.append(tok)
            elif mc:
                t = mc.group(1).lower()
                if t in stack:
                    while stack and stack[-1] != t:
                        out.append(f"</{stack.pop()}>")
                    if stack:
                        stack.pop()
                        out.append(f"</{t}>")
        else:
            # Escape stray raw < or > in text nodes (entities already safe)
            out.append(tok.replace("<", "&lt;").replace(">", "&gt;"))
    while stack:
        out.append(f"</{stack.pop()}>")
    return "".join(out)


def build_strongs_plus(mod_dir, cache_dir, base_raw, update_date, link_refs_fn, balance_fn):
    """Build StrongPlus.dictionary.zip (Enhanced OT+NT Strong's Lexicon) and return registry metadata."""
    scache = os.path.join(cache_dir, "strongs_src")
    tbesh_p = _fetch_cached(scache, TBESH_URL, "TBESH.txt")
    tbesg_p = _fetch_cached(scache, TBESG_URL, "TBESG.txt")
    hstrong_p = _fetch_cached(scache, HEBREW_STRONG_URL, "HebrewStrong.xml")
    gstrong_p = _fetch_cached(scache, GREEK_STRONG_URL, "strongsgreek.xml")
    as_p = _fetch_cached(scache, ABBOTT_SMITH_URL, "abbott_smith.xml")

    tbesh = _parse_step_lexicon(tbesh_p, "H")
    tbesg = _parse_step_lexicon(tbesg_p, "G")
    hstrong, h_edges = _parse_hebrew_strong(hstrong_p)
    gstrong, g_edges = _parse_greek_strong(gstrong_p)
    unabridged_bdb, cid_to_strong = _parse_aquifer_bdb(scache)
    kjv_counts, kjv_totals, kjv_first, morph_rows = _extract_kjv_stats_and_morph(mod_dir, cache_dir)

    all_topics = [f"H{i}" for i in range(1, 8675)] + [f"G{i}" for i in range(1, 5625)]
    valid_topics = set(all_topics)

    dict_rows = []
    for topic in all_topics:
        is_heb = topic.startswith("H")
        step_rows = (tbesh if is_heb else tbesg).get(topic, [])
        base_meta = (hstrong if is_heb else gstrong).get(topic, {})

        lexeme = (step_rows[0]["lexeme"] if step_rows and step_rows[0]["lexeme"] else base_meta.get("lexeme", ""))
        xlit = (step_rows[0]["xlit"] if step_rows and step_rows[0]["xlit"] else base_meta.get("xlit", ""))
        pron = base_meta.get("pron", "")
        pos = _norm_pos(step_rows[0]["morph"]) if step_rows else base_meta.get("pos", "")

        # Crisp short_definition for MyBible tap balloon
        glosses = list(dict.fromkeys(r["gloss"] for r in step_rows if r.get("gloss")))
        if not glosses and base_meta.get("meaning"):
            glosses = [base_meta["meaning"][:75].rstrip(".,; ")]
        short_gloss = " / ".join(glosses[:3]) if glosses else topic
        if len(short_gloss) > 85:
            short_gloss = short_gloss[:82].rstrip(" ,;/") + "…"
        tot = kjv_totals.get(topic, 0)
        short_parts = [short_gloss]
        if pos:
            short_parts.append(f"({pos})")
        if tot:
            short_parts.append(f"· KJV {tot}×")
        short_def = " ".join(short_parts)

        # Build rich theme-aware HTML article
        out = []
        # 1. Header line: original word + transliteration + pronunciation + POS
        hdr = []
        if lexeme:
            dir_attr = " dir='rtl'" if is_heb else ""
            hdr.append(f"<span class='orig'{dir_attr}><font color='%COLOR_PURPLE%'>{html.escape(lexeme)}</font></span>")
        if xlit:
            hdr.append(f"<span class='xlit'>{html.escape(xlit)}</span>")
        if pron:
            hdr.append(f"<span class='pos'>[{html.escape(pron)}]</span>")
        if pos:
            hdr.append(f"<span class='pos'>— {html.escape(pos)}</span>")
        if hdr:
            out.append(f"<p class='head'>{' '.join(hdr)}</p>")

        # 2. KJV rendering frequencies & first occurrence link (computed directly from KJV.zip)
        if tot > 0:
            top_items = kjv_counts[topic].most_common(12)
            rem = tot - sum(n for _, n in top_items)
            render_str = ", ".join(f"{html.escape(w)} ({n})" for w, n in top_items)
            if rem > 0:
                render_str += f", <em>+{rem} other</em>"
            fb, fc, fv = kjv_first[topic]
            first_lbl = f"{NUM_TO_SHORT[fb]} {fc}:{fv}"
            out.append(
                f"<p class='kjv'><span class='gloss'><font color='%COLOR_GREEN%'>KJV ({tot}×):</font></span> "
                f"{render_str} · First: <a href='B:{fb} {fc}:{fv}'>{first_lbl}</a></p>"
            )

        # 3. Etymology / root derivation with tappable S: links
        src_txt = base_meta.get("source", "").strip()
        if src_txt:
            src_html = _color_orig_script(_link_strongs_refs(html.escape(src_txt), valid_topics))
            out.append(f"<p class='etym'><b>Origin:</b> {src_html}</p>")

        # 4. Lexical definition (STEPBible TBESH homographs/BDB or TBESG Abbott-Smith/LSJ; fallback to Strong's)
        if step_rows:
            multi = len(step_rows) > 1
            if multi:
                out.append(f"<h4><font color='%COLOR_RED%'>Senses ({len(step_rows)})</font></h4>")
            else:
                out.append("<h4><font color='%COLOR_RED%'>Definition</font></h4>")
            for idx, sr in enumerate(step_rows, 1):
                if multi:
                    tag_lbl = sr["sub_id"]
                    s_pos = _norm_pos(sr["morph"])
                    s_gloss = html.escape(sr["gloss"] or "")
                    s_lex = html.escape(sr["lexeme"]) if sr["lexeme"] and sr["lexeme"] != lexeme else ""
                    lex_bit = f" <font color='%COLOR_PURPLE%'>{s_lex}</font>" if s_lex else ""
                    pos_bit = f" <span class='pos'>({html.escape(s_pos)})</span>" if s_pos else ""
                    out.append(
                        f"<p class='sense-head'><b>[{html.escape(tag_lbl)}]</b>{lex_bit} "
                        f"<span class='gloss'><font color='%COLOR_GREEN%'>{s_gloss}</font></span>{pos_bit}</p>"
                    )
                elif sr["gloss"]:
                    out.append(
                        f"<p class='def'><span class='gloss'><font color='%COLOR_GREEN%'>"
                        f"{html.escape(sr['gloss'])}</font></span></p>"
                    )
                if sr["meaning"]:
                    out.append(_sanitize_step_html(sr["meaning"], valid_topics, balance_fn, link_refs_fn))
        elif base_meta.get("meaning"):
            out.append("<h4><font color='%COLOR_RED%'>Definition</font></h4>")
            m_html = _color_orig_script(_link_strongs_refs(html.escape(base_meta["meaning"]), valid_topics))
            out.append(f"<p class='def'>{m_html}</p>")
        else:
            out.append("<p class='def'><em>No definition available.</em></p>")

        # 5. Full Unabridged BDB (1906) from CC0 BibleAquifer (w/ real Arabic/Syriac/Ethiopic Unicode)
        if is_heb and topic in unabridged_bdb:
            bdb_chunks = [
                _sanitize_aquifer_bdb_html(raw_entry, cid_to_strong, valid_topics, balance_fn)
                for raw_entry in unabridged_bdb[topic]
            ]
            bdb_chunks = [c for c in bdb_chunks if c]
            if bdb_chunks:
                out.append("<h4><font color='%COLOR_RED%'>Unabridged BDB</font></h4>")
                out.append("<hr>".join(bdb_chunks))

        dict_rows.append((topic, "".join(out), short_def, lexeme, xlit, pron))

    cognate_rows = _build_cognate_groups(h_edges, g_edges, valid_topics)
    synonym_rows = _build_synonym_groups(as_p, valid_topics)

    db_name = "StrongPlus.dictionary.SQLite3"
    zip_name = "StrongPlus.dictionary.zip"
    db_path = os.path.join(cache_dir, db_name)
    zip_path = os.path.join(mod_dir, zip_name)
    if os.path.exists(db_path):
        os.remove(db_path)

    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute("CREATE TABLE info (name TEXT, value TEXT)")
    cur.execute(
        "CREATE TABLE dictionary ("
        "topic TEXT, definition TEXT NOT NULL, short_definition TEXT, "
        "lexeme TEXT, transliteration TEXT, pronunciation TEXT)"
    )
    cur.execute("CREATE TABLE cognate_strong_numbers (group_id NUMERIC, strong_number TEXT)")
    cur.execute("CREATE TABLE synonymous_strong_numbers (group_id NUMERIC, strong_number TEXT)")
    cur.execute(
        "CREATE TABLE morphology_indications ("
        "indication TEXT, applicable_to TEXT, language TEXT, meaning TEXT)"
    )

    description = "Enhanced Strong's Hebrew & Greek Lexicon (BDB, Abbott-Smith & KJV)"
    info_items = [
        ("language", "en"),
        ("type", "strong lexicon"),
        ("is_strong", "true"),
        ("description", description),
        (
            "detailed_info",
            "<h2>Enhanced Strong's Hebrew &amp; Greek Lexicon (StrongPlus)</h2>"
            "<p>Unified OT &amp; NT Strong's lexicon (<b>14,298 entries</b>: H1–H8674 &amp; G1–G5624) "
            "combining modern Tyndale House scholarship with classic lexicons:</p>"
            "<p>• <b>Hebrew &amp; Aramaic (STEPBible TBESH + Full Unabridged BDB):</b> Crisp summary "
            "glosses with <b>1,392 disambiguated homograph splits</b> at top, followed by complete "
            "<b>Unabridged Brown-Driver-Briggs (1906)</b> with 165,000+ tappable OT verse citations, "
            "idioms, stem breakdowns, and Semitic cognates.</p>"
            "<p>• <b>Greek NT (TBESG / Abbott-Smith):</b> Full Abbott-Smith &amp; LSJ definitions with "
            "<b>Septuagint (LXX) Hebrew equivalents</b> and tappable Scripture links.</p>"
            "<p>• <b>Exact KJV Renderings:</b> Translation frequency counts &amp; first-occurrence verse "
            "links computed directly from Pure Cambridge Edition KJV.</p>"
            "<p>• <b>Native Cognates, Synonyms &amp; Morphology:</b> Root-family cognate links, "
            "Abbott-Smith NT Greek synonyms, and 1,230 OT/NT morphology decoding rules.</p>"
            "<p>Sources: STEPBible.org / Tyndale House Cambridge (CC BY 4.0), OpenScriptures "
            "HebrewStrong (CC BY 4.0), MorphGNT Strong's Greek (PD), Abbott-Smith TEI (CC BY-SA / PD).</p>",
        ),
        (
            "origin",
            f"{update_date} Built from STEPBible TBESH/TBESG (CC BY 4.0, https://github.com/STEPBible/STEPBible-Data), "
            "BibleAquifer Unabridged BDB (CC0, https://github.com/BibleAquifer/BDBHebrewLexicon — with human-reviewed "
            "Arabic, Syriac, Ethiopic, Persian & Samaritan Unicode glyphs), OpenScriptures HebrewStrong (CC BY 4.0), "
            "MorphGNT Strong's Greek (PD), Abbott-Smith TEI, and Pure Cambridge Edition KJV counts.",
        ),
        ("history_of_changes", f"({update_date}) Initial release (14,298 OT+NT entries: STEPBible homographs, full Unabridged BDB, Abbott-Smith/LSJ + LXX, KJV counts, cognates, synonyms & morphology)."),
        ("cognate_strong_numbers_info", "Cognates: %s"),
        ("synonymous_strong_numbers_info", "Synonyms: %s"),
        ("html_style", LEXICON_HTML_STYLE),
    ]
    cur.executemany("INSERT INTO info (name, value) VALUES (?, ?)", info_items)
    cur.executemany(
        "INSERT INTO dictionary (topic, definition, short_definition, lexeme, transliteration, pronunciation) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        dict_rows,
    )
    cur.execute("CREATE UNIQUE INDEX dictionary_topic ON dictionary(topic ASC)")

    cur.executemany("INSERT INTO cognate_strong_numbers (group_id, strong_number) VALUES (?, ?)", cognate_rows)
    cur.execute("CREATE INDEX cognate_strong_numbers_group ON cognate_strong_numbers(group_id)")
    cur.execute("CREATE INDEX cognate_strong_numbers_number ON cognate_strong_numbers(strong_number)")

    cur.executemany("INSERT INTO synonymous_strong_numbers (group_id, strong_number) VALUES (?, ?)", synonym_rows)
    cur.execute("CREATE INDEX synonymous_strong_numbers_group ON synonymous_strong_numbers(group_id)")
    cur.execute("CREATE INDEX synonymous_strong_numbers_number ON synonymous_strong_numbers(strong_number)")

    cur.executemany(
        "INSERT INTO morphology_indications (indication, applicable_to, language, meaning) VALUES (?, ?, ?, ?)",
        morph_rows,
    )
    cur.execute("CREATE INDEX morphology_indications_index ON morphology_indications(indication)")

    con.commit()
    cur.execute("VACUUM")
    con.close()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=db_name)

    size_kb = os.path.getsize(zip_path) / 1024
    cog_groups = len({g for g, _ in cognate_rows})
    syn_groups = len({g for g, _ in synonym_rows})
    print(
        f"Built {zip_name}: {len(dict_rows)} entries, {cog_groups} cognate groups ({len(cognate_rows)} links), "
        f"{syn_groups} synonym groups ({len(synonym_rows)} links), {len(morph_rows)} morph rules, {size_kb:.1f} KB"
    )
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": (
            f"({update_date}) Initial release (14,298 OT+NT entries: STEPBible homographs + full Unabridged BDB, "
            "Abbott-Smith/LSJ + LXX Hebrew, exact KJV counts, cognates, synonyms & morphology)"
        ),
    }
