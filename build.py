#!/usr/bin/env python3
"""Build Reformed commentary modules and Extra Module Registry for MyBible."""

import glob
import html
import io
import json
import os
import re
import sqlite3
import subprocess
import urllib.request
import zipfile
from collections import OrderedDict

REPO_OWNER = "qilto"
REPO_NAME = "mybible-modules"
BRANCH = "main"
UPDATE_DATE = "2026-12-13"
BASE_RAW = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{BRANCH}"

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
MOD_DIR = os.path.join(OUT_DIR, "modules")
CACHE_DIR = "/private/var/folders/sn/40d613qx7q96qpdz0dpw1q8r0000gq/T/opencode/mybible_build_cache"

# Official MyBible PalmBible+ book numbers (66 canonical books)
BOOKS = [
    (10, "GEN", "Gen"), (20, "EXO", "Exo"), (30, "LEV", "Lev"), (40, "NUM", "Num"),
    (50, "DEU", "Deu"), (60, "JOS", "Josh"), (70, "JDG", "Judg"), (80, "RUT", "Ruth"),
    (90, "1SA", "1Sam"), (100, "2SA", "2Sam"), (110, "1KI", "1Kin"), (120, "2KI", "2Kin"),
    (130, "1CH", "1Chr"), (140, "2CH", "2Chr"), (150, "EZR", "Ezr"), (160, "NEH", "Neh"),
    (190, "EST", "Esth"), (220, "JOB", "Job"), (230, "PSA", "Ps"), (240, "PRO", "Prov"),
    (250, "ECC", "Eccl"), (260, "SNG", "Song"), (290, "ISA", "Isa"), (300, "JER", "Jer"),
    (310, "LAM", "Lam"), (330, "EZK", "Ezek"), (340, "DAN", "Dan"), (350, "HOS", "Hos"),
    (360, "JOL", "Joel"), (370, "AMO", "Am"), (380, "OBA", "Oba"), (390, "JON", "Jona"),
    (400, "MIC", "Mic"), (410, "NAM", "Nah"), (420, "HAB", "Hab"), (430, "ZEP", "Zeph"),
    (440, "HAG", "Hag"), (450, "ZEC", "Zech"), (460, "MAL", "Mal"),
    (470, "MAT", "Mat"), (480, "MRK", "Mar"), (490, "LUK", "Luk"), (500, "JHN", "John"),
    (510, "ACT", "Acts"), (520, "ROM", "Rom"), (530, "1CO", "1Cor"), (540, "2CO", "2Cor"),
    (550, "GAL", "Gal"), (560, "EPH", "Eph"), (570, "PHP", "Phil"), (580, "COL", "Col"),
    (590, "1TH", "1Ths"), (600, "2TH", "2Ths"), (610, "1TI", "1Tim"), (620, "2TI", "2Tim"),
    (630, "TIT", "Tit"), (640, "PHM", "Phlm"), (650, "HEB", "Heb"), (660, "JAS", "Jam"),
    (670, "1PE", "1Pet"), (680, "2PE", "2Pet"), (690, "1JN", "1Jn"), (700, "2JN", "2Jn"),
    (710, "3JN", "3Jn"), (720, "JUD", "Jud"), (730, "REV", "Rev"),
]
USFM_TO_NUM = {code: num for num, code, _ in BOOKS}
# Alternate USFM IDs used in some files
USFM_TO_NUM.update({"SOS": 260, "NAH": 410, "SOL": 260, "EZE": 330, "JOE": 360, "PHL": 570})
NUM_TO_SHORT = {num: short for num, _, short in BOOKS}

DEFAULT_HTML_STYLE = (
    "p{margin-top:0.35em;margin-bottom:0.45em;}"
    "h4{margin-top:0.5em;margin-bottom:0.3em;color:%COLOR_BLUE%;}"
    ".dutch-note{color:%COLOR_GREY%;}"
)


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
    # Remove stray markdown image embeds from OCR
    text = re.sub(r"<p>\s*!\[[^\]]*\]\([^)]*\)\s*</p>", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    # Replace EEBO illegible glyph placeholder with readable ellipsis
    text = text.replace("〈◊〉", "[…]")
    # Fix double-escaped ampersand
    text = text.replace("&amp;amp;", "&amp;")
    # Fix known 1645EAB OCR glitch "&lt;&gt;od" -> "God"
    text = text.replace("&lt;&gt;od", "God")
    # Drop empty paragraphs
    text = re.sub(r"<p>\s*</p>", "", text)
    return text.strip()


def write_module(abbr, description, detailed_info, origin, rows, html_style=DEFAULT_HTML_STYLE):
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
        ("history_of_changes", f"({UPDATE_DATE}) Initial release."),
        ("is_footnotes", "false"),
        ("html_style", html_style),
    ]
    cur.executemany("INSERT INTO info (name, value) VALUES (?, ?)", info_items)

    present_books = sorted({r[0] for r in rows if r[0] in NUM_TO_SHORT})
    cur.executemany(
        "INSERT INTO books (book_number, short_name) VALUES (?, ?)",
        [(b, NUM_TO_SHORT[b]) for b in present_books],
    )

    # Sort cleanly by canonical position
    rows_sorted = sorted(rows, key=lambda r: (r[0], r[1], r[2], r[3], r[4]))
    cur.executemany(
        "INSERT INTO commentaries "
        "(book_number, chapter_number_from, verse_number_from, "
        "chapter_number_to, verse_number_to, is_preceding, text) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows_sorted,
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
        "update_info": f"({UPDATE_DATE}) Initial release",
    }


def build_hodge():
    raw = load_si_rows("HODGE")
    rows = []
    for b, c1, v1, c2, v2, txt in raw:
        cleaned = clean_html(txt)
        if not cleaned:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, cleaned))
    return write_module(
        abbr="Hodge-c",
        description="Charles Hodge — Commentaries on Romans, 1 Corinthians & Ephesians",
        detailed_info=(
            "<h2>Commentaries on Romans, 1 Corinthians, and Ephesians</h2>"
            "<p><b>Charles Hodge</b> (1797–1878), Princeton Theological Seminary.</p>"
            "<p>Classic Princeton Reformed exegetical commentaries (1856–1864) covering "
            "Romans (16 chapters), 1 Corinthians (16 chapters), and Ephesians (6 chapters).</p>"
            "<p>Public domain. Packaged for MyBible with cleaned HTML and verse index.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Built from public-domain texts of Charles Hodge (1856–1864) "
            "via SermonIndex public-domain archive (https://www.sermonindex.net/commentary/hodge/)."
        ),
        rows=rows,
    )


def build_ryle():
    # Matthew (ALL 28 chapters) from Logia CC0/PD dataset (CCEL source)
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
        is_prec = 1 if (c2 > c1 or v2 > v1) else 0
        rows.append((470, c1, v1, c2, v2, is_prec, "".join(parts)))

    # Mark (16 ch), Luke (24 ch), John (21 ch) from cleaned SermonIndex PD module
    for b, c1, v1, c2, v2, txt in load_si_rows("RYLE"):
        if b == 470:
            continue  # Replaced by complete 28-chapter Matthew above
        cleaned = clean_html(txt)
        cleaned = re.sub(
            r'<p>\(The Preface to this Volume can be found below, after "Notes"\.\)</p>',
            "",
            cleaned,
        ).strip()
        if not cleaned:
            continue
        is_prec = 1 if (c2 > c1 or v2 > v1) else 0
        rows.append((b, c1, v1, c2, v2, is_prec, cleaned))

    return write_module(
        abbr="Ryle-c",
        description="J.C. Ryle — Expository Thoughts on the Gospels",
        detailed_info=(
            "<h2>Expository Thoughts on the Gospels</h2>"
            "<p><b>J. C. Ryle</b> (1816–1900), Bishop of Liverpool.</p>"
            "<p>Complete four-Gospel devotional and expository Reformed commentary (1856–1873) "
            "covering all 89 chapters of Matthew, Mark, Luke, and John.</p>"
            "<p>Public domain. Matthew sourced from Logia/CCEL (all 28 chapters); "
            "Mark, Luke, and John from public-domain editions.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1856–1873). Matthew from https://github.com/jdegreef/logia "
            "(CC0 data / CCEL PD text); Mark, Luke, John from https://www.sermonindex.net/commentary/ryle-expository-thoughts/."
        ),
        rows=rows,
    )


def build_westminster_1645():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("1645EAB"):
        cleaned = clean_html(txt)
        if not cleaned:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, cleaned))
    return write_module(
        abbr="Westm-c",
        description="1645 Westminster (English) Annotations on the Bible",
        detailed_info=(
            "<h2>Annotations upon All the Books of the Old and New Testament (1645)</h2>"
            "<p>Commonly known as the <b>Westminster Annotations</b> or <b>English Annotations</b> "
            "(1st edition, 1645; later enlarged in 1651 and 1657). Produced by a committee of "
            "Puritan and Reformed divines of the Westminster Assembly era.</p>"
            "<p>Covers all 66 books verse by verse. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1645). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/1645eng/)."
        ),
        rows=rows,
    )


def format_dutch_verse(raw_text):
    """Format inline [annotations] cleanly alongside the translated phrases."""
    cleaned = re.sub(r"^\.\s+", "", raw_text.strip())
    escaped = html.escape(cleaned)
    # Highlight bracketed annotations cleanly
    formatted = re.sub(
        r"\[([^\]]+)\]",
        lambda m: f" <span class='dutch-note'>[{m.group(1).strip()}]</span>",
        escaped,
    )
    formatted = re.sub(r"\s{2,}", " ", formatted)
    return f"<p>{formatted}</p>"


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
                    rows.append((book_num, cur_chap, cur_verse, cur_chap, cur_verse, 0, format_dutch_verse(joined)))
            cur_verse = None
            cur_verse_parts = []

        def flush_chap_intro():
            nonlocal chap_intro_parts
            if cur_chap > 0 and chap_intro_parts:
                joined = "".join(f"<p>{html.escape(p)}</p>" for p in chap_intro_parts if p)
                if joined:
                    rows.append((book_num, cur_chap, 0, cur_chap, 0, 1, f"<h4>Chapter {cur_chap} Argument</h4>{joined}"))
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
                    joined = "".join(f"<p>{html.escape(p)}</p>" for p in book_intro_parts if p)
                    rows.append((book_num, 0, 0, 0, 0, 1, f"<h4>Argument of the Book</h4>{joined}"))
                    book_intro_parts = []
                cur_chap = int(line.split()[1])
            elif line.startswith("\\s "):
                content = line[3:].strip()
                if not content or content.upper().startswith("THE ARGUMENT OF THIS BOOK"):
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
                if not content:
                    continue
                # Skip Genesis title-page boilerplate paragraph
                if content.startswith("The Dutch Annotations upon the whole Bib"):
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

    return write_module(
        abbr="Dutch-c",
        description="1657 Dutch Annotations on the Whole Bible (Synod of Dort)",
        detailed_info=(
            "<h2>The Dutch Annotations upon the Whole Bible (1657)</h2>"
            "<p>Ordered by the <b>Synod of Dort</b> (1618), published in Dutch (1637), and "
            "translated into English by <b>Theodore Haak</b> (London, 1657). Annotations appear "
            "in brackets beside the phrases they explain across all 66 books.</p>"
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


def build_diodati():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("DIODATI"):
        cleaned = clean_html(txt)
        if not cleaned:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, cleaned))
    return write_module(
        abbr="Diodati-c",
        description="Giovanni Diodati — Pious and Learned Annotations (1643)",
        detailed_info=(
            "<h2>Pious and Learned Annotations upon the Holy Bible (1643)</h2>"
            "<p><b>Giovanni Diodati</b> (1576–1649), Swiss-Italian Reformed theologian and "
            "professor of Hebrew at the Academy of Geneva (successor to Calvin and Beza).</p>"
            "<p>Concise verse-by-verse Reformed annotations across all 66 books. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1643). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/diodati/)."
        ),
        rows=rows,
    )


def build_brown_sib():
    rows = []
    for b, c1, v1, c2, v2, txt in load_si_rows("SIB"):
        cleaned = clean_html(txt)
        if not cleaned:
            continue
        is_prec = 1 if v1 == 0 else 0
        rows.append((b, c1, v1, c2, v2, is_prec, cleaned))
    return write_module(
        abbr="BrownSIB-c",
        description="John Brown of Haddington — The Self-Interpreting Bible",
        detailed_info=(
            "<h2>The Self-Interpreting Bible (1778)</h2>"
            "<p><b>John Brown of Haddington</b> (1722–1787), Scottish Secession Presbyterian "
            "minister and professor of divinity.</p>"
            "<p>Practical chapter reflections and verse-by-verse explanatory notes across all "
            "66 books. Public domain.</p>"
        ),
        origin=(
            f"{UPDATE_DATE} Public domain (1778). Built from SermonIndex public-domain archive "
            "(https://www.sermonindex.net/commentary/self-interpreting-bible/)."
        ),
        rows=rows,
    )


def verify_all(registry):
    assert registry["file_name"] == "reformed.registry.json"
    assert registry["url"].startswith("https://")
    for mod in registry["modules"]:
        zip_path = os.path.join(MOD_DIR, mod["file_name"])
        assert os.path.exists(zip_path), f"Missing {zip_path}"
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
        if mod["file_name"] == "Ryle-c.commentaries.zip":
            mat_chaps = con.execute(
                "SELECT COUNT(DISTINCT chapter_number_from) FROM commentaries WHERE book_number=470"
            ).fetchone()[0]
            assert mat_chaps == 28, f"Expected 28 Matthew chapters in Ryle, got {mat_chaps}"
        if mod["file_name"] == "Dutch-c.commentaries.zip":
            books_cnt = con.execute("SELECT COUNT(DISTINCT book_number) FROM commentaries").fetchone()[0]
            assert books_cnt == 66, f"Expected 66 books in Dutch, got {books_cnt}"
            assert cnt > 25000, f"Expected verse-level rows in Dutch, got {cnt}"
        con.close()
        os.remove(tmp_db)
    print("ALL VERIFICATION CHECKS PASSED!")


def main():
    modules = [
        build_hodge(),
        build_ryle(),
        build_westminster_1645(),
        build_dutch_1657(),
        build_diodati(),
        build_brown_sib(),
    ]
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
