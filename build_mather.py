#!/usr/bin/env python3
"""Build Cotton Mather's Biblia Americana (CC BY-SA 4.0 volumes) for MyBible."""

import html
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request
from collections import Counter, OrderedDict

VOLUMES = [
    (
        1,
        "Biblia-1-Gen.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-1-Gen.pdf",
        "Reiner Smolinski (2010)",
    ),
    (
        2,
        "Biblia-2-Ex-to-Deut.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-2-Ex-to-Deut.pdf",
        "Reiner Smolinski (2019)",
    ),
    (
        3,
        "Biblia-3-Josh-to-2-Chron.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-3-Josh-to-2-Chron.pdf",
        "Kenneth P. Minkema (2013)",
    ),
    (
        4,
        "Biblia-4-Ezr-to-Psalms.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-4-Ezr-to-Psalms.pdf",
        "Harry Clark Maddux (2014)",
    ),
    (
        5,
        "Biblia-5-Prov-to-Jer.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-5-Prov-to-Jer.pdf",
        "Jan Stievermann (2015)",
    ),
    (
        9,
        "Biblia-9-Rom-Philem.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-9-Rom-Philem.pdf",
        "Robert E. Brown (2018)",
    ),
    (
        10,
        "Biblia-10-Heb-Rev.pdf",
        "https://reformedbooksonline.com/wp-content/uploads/2026/10/Biblia-10-Heb-Rev.pdf",
        "Jan Stievermann (2023)",
    ),
]

BOOK_NAME_TO_NUM = {
    "genesis": 10,
    "exodus": 20,
    "leviticus": 30,
    "numbers": 40,
    "deuteronomy": 50,
    "joshua": 60,
    "judges": 70,
    "ruth": 80,
    "1 samuel": 90,
    "2 samuel": 100,
    "1 kings": 110,
    "2 kings": 120,
    "1 chronicles": 130,
    "2 chronicles": 140,
    "ezra": 150,
    "nehemiah": 160,
    "esther": 190,
    "job": 220,
    "psalm": 230,
    "psalms": 230,
    "proverbs": 240,
    "ecclesiastes": 250,
    "canticles": 260,
    "song": 260,
    "isaiah": 290,
    "jeremiah": 300,
    "romans": 520,
    "1 corinthians": 530,
    "2 corinthians": 540,
    "galatians": 550,
    "ephesians": 560,
    "philippians": 570,
    "colossians": 580,
    "1 thessalonians": 590,
    "2 thessalonians": 600,
    "1 timothy": 610,
    "2 timothy": 620,
    "titus": 630,
    "philemon": 640,
    "hebrews": 650,
    "hebrewes": 650,
    "james": 660,
    "1 peter": 670,
    "2 peter": 680,
    "1 john": 690,
    "2 john": 700,
    "3 john": 710,
    "jude": 720,
    "revelation": 730,
}

SINGLE_CHAPTER_BOOKS = {640, 700, 710, 720}
ROMAN_CHAPS = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8}

# Linguist's Software HebraicaII visual-order glyph -> Unicode Hebrew (used in Vols. 1 & 3)
_HEB_CONSONANTS = {
    "a": "\u05D0", "b": "\u05D1", "B": "\u05D1\u05BC", "g": "\u05D2", "G": "\u05D2\u05BC",
    "d": "\u05D3", "D": "\u05D3\u05BC", "h": "\u05D4", "H": "\u05D4\u05BC",
    "w": "\u05D5", "W": "\u05D5\u05BC", "/": "\u05D5\u05B9",
    "z": "\u05D6", "Z": "\u05D6\u05BC", "j": "\u05D7", "f": "\u05D8", "F": "\u05D8\u05BC",
    "y": "\u05D9", "Y": "\u05D9\u05BC", "k": "\u05DB", "K": "\u05DB\u05BC",
    "$": "\u05DA", "\ue0f0": "\u05DA", "l": "\u05DC", "L": "\u05DC\u05BC",
    "m": "\u05DE", "M": "\u05DE\u05BC", "~": "\u05DD", "\u00b5": "\u05DD",
    "n": "\u05E0", "N": "\u05E0\u05BC", "!": "\u05DF", "\u02dc": "\u05DF",
    "s": "\u05E1", "S": "\u05E1\u05BC", "[": "\u05E2",
    "p": "\u05E4", "P": "\u05E4\u05BC", "@": "\u05E3", "\u00f3": "\u05E3",
    "x": "\u05E6", "X": "\u05E6\u05BC", "#": "\u05E5", "\u00e5": "\u05E5",
    "q": "\u05E7", "Q": "\u05E7\u05BC", "r": "\u05E8",
    "v": "\u05E9\u05C1", "V": "\u05E9\u05C1\u05BC", "c": "\u05E9\u05C2", "C": "\u05E9\u05C2\u05BC",
    "\u00e7": "\u05E9", "t": "\u05EA", "T": "\u05EA\u05BC",
    " ": " ", "-": "\u05BE",
}
_HEB_MARKS = {
    ":": "\u05B0", "]": "\u05B0",
    ",": "\u05B6", ";": "\u05B7", "\u00c6": "\u05B7",
    "'": "\u05B8", "\"": "\u05B8",
    "i": "\u05B4", "I": "\u05B4",
    "e": "\u05B5", "\u00b4": "\u05B5",
    "o": "\u05B9", "u": "\u05BB",
}


def _decode_hebraica(raw):
    """Convert visual-order HebraicaII ASCII span into logical-order Unicode Hebrew."""
    clusters = []
    for ch in raw:
        if ch in _HEB_CONSONANTS:
            clusters.append(_HEB_CONSONANTS[ch])
        elif ch in _HEB_MARKS:
            if clusters:
                clusters[-1] += _HEB_MARKS[ch]
            else:
                clusters.append(_HEB_MARKS[ch])
    return "".join(reversed(clusters))


def _norm_book(raw):
    s = re.sub(r"[{}\.,]+", " ", raw).strip().lower()
    s = re.sub(r"\s+", " ", s)
    return BOOK_NAME_TO_NUM.get(s)


def _download_pdf(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 100_000:
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)


def _detect_body_size(doc, p_start, p_end):
    """Detect dominant commentary body font size (>= 9.5pt) in Part 2."""
    counts = Counter()
    step = max(1, (p_end - p_start) // 40)
    for pno in range(p_start, p_end, step):
        pd = doc[pno].get_text("dict")
        for b in pd["blocks"]:
            if b["type"] != 0 or b["bbox"][1] < 72:
                continue
            for ln in b["lines"]:
                for sp in ln["spans"]:
                    sz = round(sp["size"], 1)
                    if 9.5 <= sz <= 12.0 and sp["text"].strip():
                        counts[sz] += len(sp["text"])
    return counts.most_common(1)[0][0] if counts else 10.1


def _parse_toc_sections(doc, vol_num):
    """Map Part 2 PDF TOC bookmarks into ordered (book_num, chap_num, label, start_page, end_page)."""
    toc = [(lvl, title.replace("\x00", "").strip(), pg) for lvl, title, pg in doc.get_toc()]
    in_p2 = False
    raw = []
    p2_end = len(doc) + 1
    for lvl, title, pg in toc:
        tl = title.lower()
        if "part 2" in tl:
            in_p2 = True
            continue
        if not in_p2:
            continue
        if (
            tl.startswith("appendix a")
            or tl == "bibliography"
            or (vol_num == 10 and tl in ("postscript", "coronis"))
            or tl.startswith("an eßay, for a further")
        ):
            p2_end = pg
            break
        raw.append((lvl, title, pg))

    sections = []
    cur_book = None
    in_second_canticles = False
    for idx, (lvl, title, pg) in enumerate(raw):
        next_pg = raw[idx + 1][2] if idx + 1 < len(raw) else p2_end
        tl = title.lower()

        if vol_num == 1 and pg < 328:
            if tl == "the old testament":
                sections.append((10, 0, "Introduction to the Old Testament & Genesis", pg, 323))
            continue

        m_ch = re.match(
            r"^\{?\s*((?:[123]\.?\s*)?[A-Za-z]+)[.,]?\s+Chap\.?\s*(\d+)\s*\.?\}?$",
            title,
            re.I,
        )
        if m_ch:
            bnum = _norm_book(m_ch.group(1))
            cnum = int(m_ch.group(2))
            if bnum:
                cur_book = bnum
                in_second_canticles = False
                sections.append((bnum, cnum, title.strip("{}"), pg, next_pg))
                continue

        if re.match(r"^Revelation\.?\s+Chap\.?\s*2\.?\s*&\s*3", title, re.I):
            cur_book = 730
            sections.append((730, 2, "Revelation Chapters 2 & 3 (General Observations)", pg, next_pg))
            continue

        m_ps = re.match(r"^Psalm\.?\s*(\d+)\.?$", title, re.I)
        if m_ps:
            cur_book = 230
            sections.append((230, int(m_ps.group(1)), title, pg, next_pg))
            continue

        if vol_num == 5 and tl == "the canticles":
            cur_book = 260
            in_second_canticles = True
            sections.append((260, 0, "The Canticles (Second Commentary — Introduction)", pg, next_pg))
            continue
        m_rom = re.match(r"^Chap\.?\s*([IVX]+)\.?$", title, re.I)
        if m_rom and in_second_canticles:
            cnum = ROMAN_CHAPS.get(m_rom.group(1).lower())
            if cnum:
                sections.append((260, cnum, f"Canticles Chap. {cnum} (Supplement)", pg, next_pg))
                continue

        b_single = _norm_book(title)
        if b_single in SINGLE_CHAPTER_BOOKS:
            cur_book = b_single
            sections.append((b_single, 1, title, pg, next_pg))
            continue

        intro_map = {
            "the book of job": (220, 0, "Introduction to Job"),
            "on the book of job": (220, 0, "Further Observations on the Book of Job"),
            "psalms": (230, 0, "Introduction to the Psalms"),
            "the psalms": (230, 0, "The Psalms (Preface)"),
            "the book of proverbs": (240, 0, "Introduction to Proverbs"),
            "canticles": (260, 0, "Introduction to Canticles (Song of Solomon)"),
            "the first epistle to the corinthians": (530, 0, "Introduction to 1 Corinthians"),
            "the epistle to the ephesians": (560, 0, "Introduction to Ephesians"),
            "the epistle to the hebrews": (650, 0, "Introduction to Hebrews"),
            "the book of the revelation": (730, 0, "Introduction to Revelation"),
        }
        if tl in intro_map:
            bnum, cnum, lbl = intro_map[tl]
            cur_book = bnum
            sections.append((bnum, cnum, lbl, pg, next_pg))
            continue

        m_app = re.match(
            r"^An Appendix to the Illustrations,?\s+on the Epistle to the\s+([A-Za-z]+)",
            title,
            re.I,
        )
        if m_app:
            bnum = _norm_book(m_app.group(1))
            if bnum:
                sections.append((bnum, 0, title, pg, next_pg))
                continue
        if vol_num == 10 and tl == "an appendix" and cur_book == 730:
            sections.append((730, 17, "Appendix to Revelation Chapter 17", pg, next_pg))
            continue

    return sections


def _extract_page_paragraphs(page, body_sz):
    """Extract clean body paragraphs (HTML with <i>/<b>) from one PDF page, dropping headers & footnotes."""
    pd = page.get_text("dict")
    sup_cutoff = body_sz * 0.72
    fn_cutoff = body_sz - 0.9
    paras = []

    for b in pd["blocks"]:
        if b["type"] != 0:
            continue
        y0 = b["bbox"][1]
        lines = b["lines"]
        if not lines:
            continue

        non_sup_sizes = []
        raw_plain_parts = []
        for ln in lines:
            for sp in ln["spans"]:
                t = sp["text"]
                if not t.strip():
                    continue
                sz = round(sp["size"], 1)
                raw_plain_parts.append(t)
                if sz >= sup_cutoff:
                    non_sup_sizes.append(sz)

        if not non_sup_sizes:
            continue
        dom_sz = Counter(non_sup_sizes).most_common(1)[0][0]
        raw_plain = " ".join(raw_plain_parts).strip()

        # Skip running headers at top of page
        if y0 < 66 and len(lines) <= 2:
            if re.match(r"^\d+\s+", raw_plain) or re.match(
                r"^(?:The (?:Old|New) Testament|[123]?\.?\s*[A-Z][a-z]+)", raw_plain
            ):
                continue

        # Skip scholarly footnotes, marginal folio markers ([1r]), and editorial item numbers (1774.)
        if dom_sz <= fn_cutoff:
            continue
        if re.match(r"^\[?[▽△\s]*\d+[rv]?\]?\.?$", raw_plain):
            continue

        is_heading = dom_sz >= body_sz + 0.7 and len(raw_plain) < 120

        line_frags = []
        for ln in lines:
            parts = []
            for sp in ln["spans"]:
                t = sp["text"]
                if not t:
                    continue
                sz = sp["size"]
                flags = sp["flags"]
                font = sp.get("font", "")
                if "Hebraica" in font:
                    if sz <= fn_cutoff:
                        continue
                    heb = _decode_hebraica(t)
                    if heb:
                        parts.append(html.escape(heb))
                    continue
                if sz < sup_cutoff:
                    st = t.strip()
                    if not st or re.match(r"^[\d,a-z†*]+$", st, re.I):
                        continue
                    if len(st) <= 3 and st.isalpha():
                        parts.append(html.escape(t))
                    continue
                if sz <= fn_cutoff:
                    continue
                t_esc = html.escape(t)
                is_italic = bool(flags & 2)
                is_bold = bool(flags & 16)
                if is_bold and is_italic:
                    parts.append(f"<b><i>{t_esc}</i></b>")
                elif is_italic:
                    parts.append(f"<i>{t_esc}</i>")
                elif is_bold:
                    parts.append(f"<b>{t_esc}</b>")
                else:
                    parts.append(t_esc)
            if parts:
                line_frags.append("".join(parts))

        if not line_frags:
            continue

        joined = line_frags[0]
        for nxt in line_frags[1:]:
            plain_prev = re.sub(r"<[^>]+>", "", joined)
            plain_nxt = re.sub(r"<[^>]+>", "", nxt)
            if (
                plain_prev.rstrip().endswith(("-", "\u2010", "\u00ad"))
                and not plain_prev.rstrip().endswith("--")
                and plain_nxt.lstrip()[:1].islower()
            ):
                joined = re.sub(r"[-\u2010\u00ad](\s*(?:</[ib]>)*)$", r"\1", joined.rstrip()) + nxt.lstrip()
            else:
                joined = joined.rstrip() + " " + nxt.lstrip()

        joined = re.sub(r"</i>(\s*)<i>", r"\1", joined)
        joined = re.sub(r"</b>(\s*)<b>", r"\1", joined)
        # Strip editorial manuscript insertion notices [▽Insert from 3r], [△Insert ends], stray triangles, page-turn bars |
        joined = re.sub(r"\[[▽△][^\]]*\]", "", joined)
        joined = joined.replace("▽", "").replace("△", "")
        joined = re.sub(r"(?:^|\s)\|\s*", " ", joined)
        joined = joined.replace("{", "").replace("}", "")
        joined = re.sub(r"[\u202f\u2009\u200a\u00a0]+", " ", joined)
        joined = re.sub(r"\s+", " ", joined).strip()

        plain_clean = re.sub(r"<[^>]+>", "", joined).strip()
        if not plain_clean:
            continue
        paras.append((is_heading, joined))

    return paras


def _heading_matches_section(plain, bnum, cnum, label):
    pl = re.sub(r"[.,{}]+", " ", plain).strip().lower()
    pl = re.sub(r"\s+", " ", pl)
    lbl = re.sub(r"[.,{}]+", " ", label).strip().lower()
    lbl = re.sub(r"\s+", " ", lbl)
    if pl == lbl or (len(pl) >= 6 and (pl in lbl or lbl in pl)):
        return True
    if cnum > 0 and re.search(rf"\b(?:chap|psalm)\s*{cnum}\b", pl):
        return True
    return False


def extract_all_volumes(cache_dir):
    """Extract all 7 CC BY-SA 4.0 PDFs into cached JSON files under cache_dir/mather/."""
    import fitz

    mdir = os.path.join(cache_dir, "mather")
    os.makedirs(mdir, exist_ok=True)
    for vol_num, fname, url, _editor in VOLUMES:
        out_json = os.path.join(mdir, f"extracted_v{vol_num}.json")
        if os.path.exists(out_json) and os.path.getsize(out_json) > 10_000:
            continue
        pdf_path = os.path.join(mdir, fname)
        _download_pdf(url, pdf_path)
        doc = fitz.open(pdf_path)
        sections = _parse_toc_sections(doc, vol_num)
        if not sections:
            raise RuntimeError(f"No Part 2 sections found in {fname}")
        body_sz = _detect_body_size(doc, sections[0][3] - 1, sections[-1][4] - 1)
        print(f"  Extracting Vol {vol_num} ({fname}): {len(sections)} sections, body_sz={body_sz}pt")

        page_cache = {}
        min_p = min(s[3] for s in sections)
        max_p = max(s[4] for s in sections)
        for pno in range(min_p, min(max_p, len(doc) + 1)):
            page_cache[pno] = _extract_page_paragraphs(doc[pno - 1], body_sz)

        out_secs = []
        for idx, (bnum, cnum, label, p_start, p_end) in enumerate(sections):
            sec_paras = []
            for pno in range(p_start, min(p_end + 1, len(doc) + 1)):
                pparas = page_cache.get(pno, [])
                if not pparas:
                    continue
                if pno == p_start and idx > 0 and sections[idx - 1][4] == p_start:
                    cut = 0
                    for k, (is_h, txt) in enumerate(pparas):
                        pt = re.sub(r"<[^>]+>", "", txt).strip()
                        if is_h and _heading_matches_section(pt, bnum, cnum, label):
                            cut = k
                            break
                    pparas = pparas[cut:]
                if pno == p_end and idx + 1 < len(sections):
                    nxt_b, nxt_c, nxt_lbl, nxt_ps, _ = sections[idx + 1]
                    if nxt_ps == p_end:
                        cut = len(pparas)
                        for k, (is_h, txt) in enumerate(pparas):
                            pt = re.sub(r"<[^>]+>", "", txt).strip()
                            if is_h and _heading_matches_section(pt, nxt_b, nxt_c, nxt_lbl):
                                cut = k
                                break
                        pparas = pparas[:cut]
                    else:
                        continue
                for is_h, txt in pparas:
                    pt = re.sub(r"<[^>]+>", "", txt).strip()
                    if is_h and _heading_matches_section(pt, bnum, cnum, label):
                        continue
                    sec_paras.append(txt)

            merged = []
            for p in sec_paras:
                plain = re.sub(r"<[^>]+>", "", p).strip()
                if (
                    merged
                    and plain
                    and plain[0].islower()
                    and not re.match(r"^(?:Q\.|A\.|v\.\s*\d)", plain)
                ):
                    prev_plain = re.sub(r"<[^>]+>", "", merged[-1]).rstrip()
                    if prev_plain.endswith(("-", "\u2010", "\u00ad")) and not prev_plain.endswith("--"):
                        merged[-1] = re.sub(r"[-\u2010\u00ad](\s*(?:</[ib]>)*)$", r"\1", merged[-1].rstrip()) + p.lstrip()
                    else:
                        merged[-1] = merged[-1].rstrip() + " " + p.lstrip()
                else:
                    merged.append(p)

            out_secs.append({
                "book": bnum,
                "chap": cnum,
                "label": label,
                "paras": merged,
            })

        with open(out_json, "w", encoding="utf-8") as f:
            json.dump({"vol": vol_num, "sections": out_secs}, f, ensure_ascii=False)
        doc.close()


_V_TAG_RE = re.compile(
    r"(?:\b(?:v|ver|vers|vv)\.?\s*(\d{1,3})(?:\s*[-–—,]\s*(\d{1,3}))?(?:\s*,\s*\d{1,3})*(?:\s*(?:&c\.?|etc\.?|sqq?\.?))?\.?)",
    re.I,
)
_TIT_RE = re.compile(r"\?\s*Tit(?:le)?\.?\s*(?:A\.|$)", re.I)


def _extract_verse_from_q(plain_q, max_v=176):
    """Extract (v1, v2) from a Mather Q. question text, or None if not explicitly stated."""
    if _TIT_RE.search(plain_q):
        return (0, 0)
    m_a = re.search(r"\bA\.\s", plain_q)
    q_head = plain_q[: m_a.start()] if m_a else plain_q
    matches = list(_V_TAG_RE.finditer(q_head))
    if matches:
        m = matches[-1]
        if len(q_head) - m.end() <= 45 or m.start() <= 15:
            v1 = int(m.group(1))
            v2 = int(m.group(2)) if m.group(2) else v1
            if 1 <= v1 <= max_v:
                if v2 < v1 or v2 > max_v:
                    v2 = v1
                return (v1, v2)
    return None


_Q_PREFIX_RE = re.compile(r"^(?:<b>)?Q\.\s*(?:</b>)?\s*")
_A_SPLIT_RE = re.compile(r"\s+(?:<b>)?A\.\s*(?:</b>)?\s+")
_A_PREFIX_RE = re.compile(r"^(?:<b>)?A\.\s*(?:</b>)?\s*")


def _format_qa_para(p_html):
    """Format a Mather paragraph, splitting inline '<b>Q.</b> ... <b>A.</b> ...' into crisp styled blocks."""
    if _Q_PREFIX_RE.match(p_html):
        rest = _Q_PREFIX_RE.sub("", p_html, count=1).strip()
        m_a = _A_SPLIT_RE.search(rest)
        if m_a:
            q_body = rest[: m_a.start()].strip()
            a_body = rest[m_a.end() :].strip()
            return (
                f"<p class='entry'><b><font color='%COLOR_RED%'>Q.</font></b> {q_body}</p>"
                f"<p><b>A.</b> {a_body}</p>"
            )
        return f"<p class='entry'><b><font color='%COLOR_RED%'>Q.</font></b> {rest}</p>"
    if _A_PREFIX_RE.match(p_html):
        a_body = _A_PREFIX_RE.sub("", p_html, count=1).strip()
        return f"<p><b>A.</b> {a_body}</p>"
    return f"<p>{p_html}</p>"


def _ensure_extracted(cache_dir):
    mdir = os.path.join(cache_dir, "mather")
    missing = [
        v for v, _, _, _ in VOLUMES
        if not (
            os.path.exists(os.path.join(mdir, f"extracted_v{v}.json"))
            and os.path.getsize(os.path.join(mdir, f"extracted_v{v}.json")) > 10_000
        )
    ]
    if not missing:
        return
    try:
        import fitz  # noqa: F401
        extract_all_volumes(cache_dir)
    except ImportError:
        script = os.path.abspath(__file__)
        subprocess.run(
            ["uv", "run", "--with", "pymupdf", "python3", script, "--extract", cache_dir],
            check=True,
        )


_CYR_TO_GREEK = str.maketrans({"\u0410": "\u0391", "\u0406": "\u0399"})
_MATHER_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufeff]")
_MATHER_EMPTY_TAG_RE = re.compile(r"<(i|b|em|strong|font|span)\b[^>]*>\s*</\1>", re.I)


def _normalize_mather_scripts(text):
    """Normalize control chars, empty inline tags, Hebrew presentation forms, and Cyrillic Greek capitals."""
    text = _MATHER_CTRL_RE.sub("", text)
    text = text.translate(_CYR_TO_GREEK)
    if any("\uFB1D" <= ch <= "\uFB4F" for ch in text):
        text = "".join(
            unicodedata.normalize("NFKC", ch) if "\uFB1D" <= ch <= "\uFB4F" else ch
            for ch in text
        )
    for _ in range(3):
        nxt = _MATHER_EMPTY_TAG_RE.sub(" ", text)
        if nxt == text:
            break
        text = nxt
    text = re.sub(r"  +", " ", text)
    return text


def build_mather(
    cache_dir,
    max_chaps,
    expand_ranges_with_fragments,
    write_module,
    fmt_heading,
    link_scripture_refs,
):
    print("Building Cotton Mather — Biblia Americana (CC BY-SA 4.0 Vols. 1–5, 9–10)...")
    _ensure_extracted(cache_dir)

    mdir = os.path.join(cache_dir, "mather")
    buckets = OrderedDict()

    for vol_num, _fname, _url, _editor in VOLUMES:
        with open(os.path.join(mdir, f"extracted_v{vol_num}.json"), encoding="utf-8") as f:
            data = json.load(f)

        for sec in data["sections"]:
            bnum = sec["book"]
            cnum = sec["chap"]
            label = sec["label"]
            paras = sec["paras"]
            if not paras:
                continue
            if cnum > 0 and cnum > max_chaps.get(bnum, 150):
                continue

            if cnum == 0:
                key = (bnum, 0, 0, 0)
                entry = buckets.setdefault(key, [])
                entry.append(fmt_heading(label))
                for p in paras:
                    entry.append(_format_qa_para(p))
                continue

            if label.startswith(("Revelation Chapters 2 & 3", "Appendix to Revelation")):
                key = (bnum, cnum, 0, 0)
                entry = buckets.setdefault(key, [])
                entry.append(fmt_heading(label))
                for p in paras:
                    entry.append(_format_qa_para(p))
                continue

            cur_v1, cur_v2 = 0, 0
            try:
                import build as _b
                chap_max_v = _b.get_max_verses().get((bnum, cnum), 176)
            except Exception:
                chap_max_v = 176
            is_supp = "(Supplement)" in label
            supp_headed = set()
            for p in paras:
                plain = re.sub(r"<[^>]+>", "", p).strip()
                if not plain:
                    continue
                if plain.startswith("Q."):
                    vt = _extract_verse_from_q(plain, max_v=chap_max_v)
                    if vt is not None:
                        cur_v1, cur_v2 = vt
                elif cur_v1 == 0:
                    m_lead = re.match(
                        r"^(?:v|ver|vers)\.?\s*(\d{1,3})(?:\s*[-–—,]\s*(\d{1,3}))?\b",
                        plain,
                        re.I,
                    )
                    if m_lead:
                        v1 = int(m_lead.group(1))
                        v2 = int(m_lead.group(2)) if m_lead.group(2) else v1
                        if 1 <= v1 <= chap_max_v:
                            cur_v1, cur_v2 = v1, (v2 if v1 <= v2 <= chap_max_v else v1)

                key = (bnum, cnum, cur_v1, cur_v2)
                entry = buckets.setdefault(key, [])
                if is_supp and key not in supp_headed:
                    entry.append(fmt_heading("Supplement on Canticles"))
                    supp_headed.add(key)
                entry.append(_format_qa_para(p))

    raw_rows = []
    for (bnum, cnum, v1, v2), parts in buckets.items():
        body = "".join(parts).strip()
        if not body:
            continue
        body = _normalize_mather_scripts(body)
        plain_body = re.sub(r"<[^>]+>", "", body).strip()
        if not plain_body or re.fullmatch(r"(?:\[blank\]|\[\*+\])", plain_body, re.I):
            continue
        body = link_scripture_refs(body)
        raw_rows.append((bnum, cnum, v1, cnum, v2, 0, body))

    rows, fragments = expand_ranges_with_fragments(raw_rows)

    detailed_info = (
        "Cotton Mather (1663–1728), Biblia Americana: America's First Bible Commentary "
        "(written 1693–1728), critical edition published by Mohr Siebeck (Tübingen, 2010–2023). "
        "Covers the 7 volumes licensed under Creative Commons Attribution-ShareAlike 4.0 "
        "International (CC BY-SA 4.0, relicensed May 2026): "
        "Vol. 1 Genesis (ed. Reiner Smolinski, 2010), "
        "Vol. 2 Exodus–Deuteronomy (ed. Reiner Smolinski, 2019), "
        "Vol. 3 Joshua–2 Chronicles (ed. Kenneth P. Minkema, 2013), "
        "Vol. 4 Ezra–Psalms (ed. Harry Clark Maddux, 2014), "
        "Vol. 5 Proverbs–Jeremiah (ed. Jan Stievermann, 2015), "
        "Vol. 9 Romans–Philemon (ed. Robert E. Brown, 2018), and "
        "Vol. 10 Hebrews–Revelation (ed. Jan Stievermann, 2023). "
        "46 biblical books (Gen–Jer, Rom–Rev); Vols. 6–8 (Lam–Mal, Gospels–Acts) are not yet under CC BY-SA 4.0. "
        "Adaptations: modern editorial introductions, appendices, and apparatus footnotes were omitted to present "
        "Mather's own commentary text formatted for MyBible verse lookup. "
        "License: CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). "
        "Source PDFs: Mohr Siebeck Open Access via Reformed Books Online "
        "(https://reformedbooksonline.com/mathers-whole-bible-commentary/)."
    )
    origin = (
        "CC BY-SA 4.0 — Cotton Mather, Biblia Americana, Vols. 1–5 & 9–10, "
        "ed. R. Smolinski, K. P. Minkema, H. C. Maddux, J. Stievermann & R. E. Brown "
        "(Mohr Siebeck, 2010–2023; relicensed CC BY-SA 4.0 May 2026), "
        "via Reformed Books Online (https://reformedbooksonline.com/mathers-whole-bible-commentary/)."
    )

    mod = write_module(
        "Mather-c",
        "Cotton Mather — Biblia Americana (Vols. 1–5, 9–10; CC BY-SA 4.0)",
        detailed_info,
        origin,
        rows,
        fragments=fragments,
    )
    mod["update_date"] = "2026-12-20"
    mod["update_info"] = (
        "(2026-12-20) Cleaned control chars, empty inline tags, editorial stubs, and out-of-range verses; "
        "CC BY-SA 4.0 Vols. 1–5 & 9–10 (46 books, Gen–Jer & Rom–Rev)"
    )
    return mod


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--extract":
        extract_all_volumes(sys.argv[2])
    else:
        import build
        mod = build_mather(
            build.CACHE_DIR,
            build.MAX_CHAPS,
            build.expand_ranges_with_fragments,
            build.write_module,
            build.fmt_heading,
            build.link_scripture_refs,
        )
        print(json.dumps(mod, indent=2))
