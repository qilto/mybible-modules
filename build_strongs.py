#!/usr/bin/env python3
"""Build StrongPlus (symmetric OT+NT Strong's Lexicon) and BDB (standalone Unabridged BDB).

StrongPlus combines:
- Tyndale House STEPBible TBESH (BDB outlines + 1,392 Hebrew homograph splits)
  enriched with OpenScriptures concise BDB sense trees for brief entries
- Tyndale House STEPBible TBESG (full Abbott-Smith / LSJ Greek + LXX Hebrew links)
- Bidirectional OT <-> NT Septuagint (LXX) tappable S: bridges
- Exact KJV rendering counts & first-occurrence links from modules/KJV.zip
- Native Cognates, OT+NT Synonyms, Morphology decoding, and Grammar Guide topics

BDB provides the complete CC0 BibleAquifer Unabridged Brown-Driver-Briggs (1906)
with human-reviewed Arabic, Syriac, Ethiopic, Samaritan & Persian Unicode glyphs.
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
OPENSCRIPTURES_BDB_URL = "https://raw.githubusercontent.com/openscriptures/HebrewLexicon/master/BrownDriverBriggs.xml"
OPENSCRIPTURES_LEXINDEX_URL = "https://raw.githubusercontent.com/openscriptures/HebrewLexicon/master/LexicalIndex.xml"
GREEK_STRONG_URL = "https://raw.githubusercontent.com/morphgnt/strongs-dictionary-xml/master/strongsgreek.xml"
ABBOTT_SMITH_URL = "https://raw.githubusercontent.com/translatable-exegetical-tools/Abbott-Smith/master/abbott-smith.tei.xml"
AQUIFER_BDB_BASE = "https://raw.githubusercontent.com/BibleAquifer/BDBHebrewLexicon/main/eng/json"
AQUIFER_BDB_FILES = [f"{i:03d}.content.json" for i in range(23)]

# Standard 1..66 canonical book index -> (MyBible book_number, max_chapters)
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

_SKIP_GREEK_BRIDGES = {
    "G1", "G303", "G473", "G575", "G906", "G1223", "G1492", "G1510", "G1519", "G1537",
    "G1722", "G1909", "G2046", "G2192", "G2476", "G2532", "G2596", "G3004", "G3326",
    "G3588", "G3756", "G3844", "G4012", "G4160", "G4253", "G4314", "G4862", "G5228",
    "G5259", "G5342",
}

# Classic OT Hebrew theological synonym families (grounded in Girdlestone's Synonyms of the OT)
_OT_SYNONYM_GROUPS = [
    ("H2617", "H7356", "H2580"),                       # mercy/chesed, compassion/racham, grace/chen
    ("H1254", "H3335", "H6213"),                       # create/bara, form/yatsar, make/asah
    ("H2403", "H5771", "H6588", "H4604"),              # sin/chata, iniquity/avon, transgression/pesha, trespass/maal
    ("H6664", "H6666", "H4941", "H3476"),              # righteousness/tsedeq, tsedaqah, justice/mishpat, uprightness
    ("H8451", "H2706", "H4687", "H5715", "H6490"),     # Ps 119 law terms: torah, statute, command, testimony, precept
    ("H157", "H2836", "H7521", "H2654"),               # love/ahav, cling/chashaq, delight/ratsah, pleasure/chaphets
    ("H7307", "H5397", "H5315", "H3820"),              # spirit/ruach, breath/neshamah, soul/nephesh, heart/lev
    ("H3045", "H5234", "H995"),                        # know/yada, recognize/nakar, discern/bin
    ("H8104", "H5341", "H5186"),                       # keep/shamar, guard/natsar
    ("H1350", "H6299"),                                # kinsman-redeem/gaal, ransom/padah
    ("H3722", "H5375", "H5545"),                       # atone/kaphar, bear-away/nasa, pardon/salach
    ("H6918", "H2889", "H8549"),                       # holy/qadosh, clean/tahor, blameless/tamim
    ("H530", "H571"),                                  # faithfulness/emunah, truth/emeth
    ("H2451", "H998", "H1847", "H8394"),               # wisdom/chokmah, understanding/binah, knowledge/daath, insight
    ("H3519", "H1926", "H1935", "H8597"),              # glory/kavod, splendor/hadar, majesty/hod, beauty/tiphereth
    ("H1285", "H7621", "H423"),                        # covenant/berith, oath/shevuah, sworn-oath/alah
    ("H8605", "H8467", "H8426", "H6279"),              # prayer/tephillah, supplication/techinnah, thanksgiving/todah, entreat
    ("H1984", "H3034", "H2167", "H1288"),              # praise/halal, give-thanks/yadah, sing-psalm/zamar, bless/barak
    ("H7725", "H5162"),                                # return-repent/shuv, relent-grieve/nacham
    ("H3467", "H5337", "H4422", "H6403"),              # save/yasha, deliver/natsal, escape/malat, rescue/palat
    ("H3372", "H6342", "H1481", "H2729"),              # fear-revere/yare, dread/pachad, tremble
    ("H982", "H2620", "H6960", "H3176"),               # trust/batach, take-refuge/chasah, wait/qavah, hope/yachal
    ("H6035", "H6041", "H1800", "H34"),                # humble/anav, afflicted/ani, weak/dal, needy/evyon
    ("H7563", "H5766", "H7451", "H205"),               # wicked/rasha, unjust/avel, evil/ra, vanity-wickedness/aven
    ("H5030", "H7203", "H2374"),                       # prophet/nabi, seer/roeh, visionary/chozeh
    ("H5930", "H4503", "H8002", "H817", "H2077"),      # burnt-offering/olah, grain/minchah, peace/shelem, guilt/asham, sacrifice
    ("H120", "H376", "H582", "H1397"),                 # mankind/adam, man/ish, mortal/enosh, strong-man/gever
    ("H410", "H430", "H5945", "H7706", "H136"),        # divine names: El, Elohim, Elyon, Shaddai, Adonai
    ("H5712", "H6951"),                                # congregation/edah, assembly/qahal
    ("H7965", "H7962", "H4496"),                       # peace-wholeness/shalom, quietness/shalvah, rest/menuchah
]

# Concise exegetical grammar guides for MyBible's native morphology_topics table (⁂ prefix per spec)
_GRAMMAR_TOPICS = OrderedDict([
    ("⁂Qal", ("Hebrew Qal Stem", "Simple active stem — expresses the basic, uncolored action or state of the Hebrew root (e.g. <em>created</em>, <em>walked</em>).")),
    ("⁂Niphal", ("Hebrew Niphal Stem", "Simple passive or reflexive stem — the subject receives or acts upon itself (e.g. <em>was created</em>, <em>humbled himself</em>).")),
    ("⁂Piel", ("Hebrew Piel Stem", "Intensive or factitive active stem — heightens action, makes a state true, or declares a status (e.g. <em>shatter</em>, <em>declare righteous</em>, <em>sanctify</em>).")),
    ("⁂Pual", ("Hebrew Pual Stem", "Passive counterpart of Piel — expresses an intensive or factitive action received by the subject (e.g. <em>was blessed</em>, <em>was atoned</em>).")),
    ("⁂Hiphil", ("Hebrew Hiphil Stem", "Causative active stem — the subject causes another to perform the root action or enter a state (e.g. <em>cause to live</em>, <em>justify/acquit</em>).")),
    ("⁂Hophal", ("Hebrew Hophal Stem", "Passive counterpart of Hiphil — the subject is caused to undergo the root action.")),
    ("⁂Hithpael", ("Hebrew Hithpael Stem", "Reflexive, reciprocal, or iterative stem — the subject acts on itself or repeatedly (e.g. <em>walked continually with God</em>, <em>sanctified himself</em>).")),
    ("⁂AramaicStem", ("Aramaic Verb Stem (Peal/Aphel/etc.)", "Biblical Aramaic stem (Daniel & Ezra): <b>Peal</b> ≈ Hebrew Qal, <b>Pael</b> ≈ Piel, <b>Aphel/Haphel</b> ≈ Hiphil, <b>Hithpeel/Hithpaal</b> ≈ passive/reflexive.")),
    ("⁂KetivQere", ("Ketiv / Qere Marginal Note", "Traditional Masoretic textual note distinguishing what is written in the consonantal text (<em>Ketiv</em>) from what is read aloud in synagogue (<em>Qere</em>).")),
    ("⁂Aorist", ("Greek Aorist Tense", "Summary / undefined aspect — views an action as a complete whole without stressing duration or ongoing process (usually past time in the indicative; simple action in other moods).")),
    ("⁂Present", ("Greek Present Tense", "Continuous / progressive or habitual aspect — portrays action as ongoing, repeated, or characteristic (in commands, often <em>keep on doing</em>).")),
    ("⁂Imperfect", ("Greek Imperfect Tense", "Past-time continuous or repeated action — describes what was happening or habitually took place in the past (e.g. <em>was saying</em>, <em>used to go</em>).")),
    ("⁂Perfect", ("Greek Perfect Tense", "Completed action with abiding present results — emphasizes the enduring state produced by a past act (e.g. <em>it stands written</em>, <em>having been saved</em>).")),
    ("⁂Future", ("Greek Future Tense", "Prospective action expected to occur in the future, or used for solemn declarations and Old Testament covenant promises/commands.")),
    ("⁂Participle", ("Greek Participle", "Verbal adjective functioning either adjectivally (<em>the believing one</em>) or adverbially (expressing time, means, cause, or attendant circumstance).")),
    ("⁂Subjunctive", ("Greek Subjunctive Mood", "Mood of contingency, purpose, or exhortation — used in <em>in order that</em> (ἵνα) clauses, conditions, prohibitions, and hortatory appeals (<em>let us…</em>).")),
    ("⁂Imperative", ("Greek Imperative Mood", "Mood of command, entreaty, or prayer — Present imperative often urges ongoing habit; Aorist imperative urges decisive or summary action.")),
    ("⁂Infinitive", ("Greek Infinitive", "Verbal noun expressing purpose, result, indirect speech, or complementary action (<em>to do</em>, <em>in order to</em>).")),
])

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
    "p.lxx{margin:0.35em 0 0.55em 0;padding:0.32em 0.65em;border-left:3px solid %COLOR_BLUE%;font-size:0.94em;}"
    "p.etym{margin:0.4em 0 0.6em 0;color:%COLOR_GREY%;font-size:0.94em;}"
    "p.sense-head{margin:0.75em 0 0.25em 0;}"
    "p.def{margin:0.3em 0;}"
    "p.sub1{margin:0.22em 0 0.22em 0.9em;}"
    "p.sub2{margin:0.18em 0 0.18em 1.8em;}"
    "p.bdb{margin:0.35em 0;font-size:0.96em;}"
    "h4{margin:0.8em 0 0.35em 0;font-size:1.02em;color:%COLOR_RED%;"
    "border-bottom:1px solid %COLOR_RED%;padding-bottom:0.12em;}"
    ".orig{font-size:1.22em;font-weight:bold;color:%COLOR_PURPLE%;}"
    ".xlit{font-style:italic;color:%COLOR_GREY%;}"
    ".pos{font-size:0.88em;color:%COLOR_GREY%;}"
    ".gloss{font-weight:bold;color:%COLOR_GREEN%;}"
    "a{color:%COLOR_BLUE%;text-decoration:none;}"
    "hr{border:0;border-top:1px solid %COLOR_GREY%;margin:0.7em 0;}"
)

# Semitic TTF fonts (SIL OFL 1.1) packaged in BDB-Fonts.bundle.zip -> user/fonts/
BDB_FONT_SPECS = [
    (
        "NotoSansSyriac-Regular.ttf",
        "https://raw.githubusercontent.com/notofonts/noto-fonts/main/hinted/ttf/NotoSansSyriac/NotoSansSyriac-Regular.ttf",
        "BDBSyriac",
        "syr",
    ),
    (
        "NotoSansSamaritan-Regular.ttf",
        "https://raw.githubusercontent.com/notofonts/noto-fonts/main/hinted/ttf/NotoSansSamaritan/NotoSansSamaritan-Regular.ttf",
        "BDBSamaritan",
        "sam",
    ),
    (
        "NotoSansEthiopic-Regular.ttf",
        "https://raw.githubusercontent.com/notofonts/noto-fonts/main/hinted/ttf/NotoSansEthiopic/NotoSansEthiopic-Regular.ttf",
        "BDBEthiopic",
        "eth",
    ),
    (
        "NotoNaskhArabic-Regular.ttf",
        "https://raw.githubusercontent.com/notofonts/noto-fonts/main/hinted/ttf/NotoNaskhArabic/NotoNaskhArabic-Regular.ttf",
        "BDBArabic",
        "ara",
    ),
]

BDB_HTML_STYLE = LEXICON_HTML_STYLE + "".join(
    f'@font-face{{font-family:{fam};src:url("{fn}");}}.{cls}{{font-family:{fam},serif;}}'
    for fn, _, fam, cls in BDB_FONT_SPECS
)

_BDB_SCRIPT_CLASS = {
    "syriac": "syr",
    "samaritan": "sam",
    "ethiopic": "eth",
    "arabic": "ara",
    "persian": "ara",
}


def _make_interlinear_gloss(step_rows, base_meta, topic):
    """Crisp 1-3 word gloss for dictionary.short_definition (fits narrow MyBible MP interlinear columns)."""
    raw = next((r["gloss"].strip() for r in step_rows if r.get("gloss") and r["gloss"].strip()), "")
    if raw:
        # STEPBible sub-sense syntax "base: detail" -> keep base gloss
        if ":" in raw:
            base = raw.split(":", 1)[0].strip()
            if base:
                raw = base
        # Collapse STEP alternation "Feast|Festival" -> first form
        raw = re.sub(r"\|[^/\s]+", "", raw)
        # Drop parenthetical qualifiers like "(in)" or "(Hananel)" when they push width over budget
        if len(raw) > 20:
            noparen = re.sub(r"\s*\([^)]*\)\s*", " ", raw).strip(" -/;:,.")
            if noparen:
                raw = noparen
        gloss = re.sub(r"\s+", " ", raw).strip(" -/;:,.")
    else:
        m = (base_meta.get("meaning") or "").strip()
        gloss = re.split(r"[;(]", m, 1)[0].strip(" .,:;") if m else ""
    if not gloss:
        return topic
    if len(gloss) > 28:
        cut = gloss[:26]
        gloss = (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,;:/-") + "…"
    return gloss

_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
_STRONGS_INLINE_RE = re.compile(r"\b([HG])0*([1-9]\d{0,3})([A-Za-z])?\b")
_STEP_REF_RE = re.compile(r"<ref='([^']+)'>(.*?)</ref>", re.S)
_GREEK_HEB_RE = re.compile(r"([\u0370-\u03FF\u1F00-\u1FFF]+|[\u0590-\u05FF]+)")
_LXX_BLOCK_RE = re.compile(r"(\[in LXX[^\]]*\])")

_KJV_STOP_EDGE = {
    "a", "am", "an", "and", "are", "as", "at", "be", "because", "been", "being", "but", "by",
    "did", "do", "dost", "doth", "for", "from", "had", "has", "hast", "hath", "have",
    "he", "her", "him", "his", "i", "if", "in", "into", "is", "it", "its", "may", "me",
    "might", "mine", "my", "no", "nor", "not", "of", "on", "or", "our", "shall", "shalt",
    "she", "should", "so", "that", "the", "thee", "their", "them", "then", "there", "these",
    "they", "thine", "this", "those", "thou", "thy", "to", "unto", "upon", "us", "was",
    "wast", "we", "were", "what", "when", "where", "which", "who", "whom", "whose", "will",
    "wilt", "with", "would", "ye", "you", "your",
}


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


def _strip_heb_vowels(w):
    return "".join(c for c in unicodedata.normalize("NFD", w) if "\u05d0" <= c <= "\u05ea")


_STRONGS_MAX_VERSES = None


def _get_kjv_max_verses():
    global _STRONGS_MAX_VERSES
    if _STRONGS_MAX_VERSES is None:
        try:
            import build as _b
            _STRONGS_MAX_VERSES = _b.get_max_verses()
        except Exception:
            _STRONGS_MAX_VERSES = {}
    return _STRONGS_MAX_VERSES


def _osis_to_mybible_href(osis_ref):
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
    max_v = _get_kjv_max_verses().get((bnum, c1), 176)
    if not (1 <= c1 <= max_ch and 1 <= v1 <= max_v):
        return None
    c2 = int(m.group(4)) if m.group(4) else c1
    v2 = int(m.group(5)) if m.group(5) else None
    if v2 and c2 == c1 and v1 < v2 <= max_v:
        return f"B:{bnum} {c1}:{v1}-{v2}"
    return f"B:{bnum} {c1}:{v1}"


def _link_strongs_refs(html_str, valid_topics):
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


def _link_lxx_hebrew_in_greek(html_str, heb_to_h):
    """Turn Hebrew words inside Abbott-Smith '[in LXX ...]' notes into tappable S:H#### links."""
    def _repl_block(m):
        blk = m.group(1)
        parts = _TAG_SPLIT_RE.split(blk)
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
            elif in_a:
                out.append(part)
            else:
                def _repl_hw(hm):
                    w = hm.group(0)
                    cands = heb_to_h.get(_strip_heb_vowels(w))
                    if cands and len(cands) <= 2:
                        return f"<a href='S:{cands[0]}'>{w}</a>"
                    return w
                out.append(re.sub(r"[\u0590-\u05FF]+", _repl_hw, part))
        return "".join(out)

    return _LXX_BLOCK_RE.sub(_repl_block, html_str)


def _sanitize_step_html(raw, valid_topics, balance_fn, link_refs_fn, heb_to_h=None):
    if not raw:
        return ""
    s = raw.strip()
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
    s = re.sub(r"<\s*br\s*/?\s*>", "\n", s, flags=re.I)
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
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\u0457", "\u00ef")
    s = html.escape(s)
    for idx, tag_str in enumerate(allowed):
        s = s.replace(f"\x00T{idx}\x00", tag_str)
    for idx, lnk_str in enumerate(links):
        s = s.replace(f"\x00L{idx}\x00", lnk_str)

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
        if heb_to_h:
            line = _link_lxx_hebrew_in_greek(line, heb_to_h)
        line = _color_orig_script(line)
        paras.append(f"<p class='{cls}'>{line}</p>")
    return "".join(paras)


def _clean_kjv_phrase(words):
    i, j = 0, len(words)
    while i < j - 1 and words[i] in _KJV_STOP_EDGE:
        i += 1
    while j > i + 1 and words[j - 1] in _KJV_STOP_EDGE:
        j -= 1
    return " ".join(words[i:j])


def _extract_kjv_stats_and_morph(mod_dir, cache_dir):
    """Compute exact KJV rendering counts, first occurrence, morph table, and unique <m> tags."""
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

    counts = {}
    totals = Counter()
    first_occ = {}
    used_morphs = set()

    word_tag_re = re.compile(r"([A-Za-z][A-Za-z'’-]*)(?:</?(?:i|J)>|[.,;:?!\"'’)\]])*((?:<S>\d+</S>)+)")
    s_num_re = re.compile(r"<S>(\d+)</S>")
    m_tag_re = re.compile(r"<m>([^<]+)</m>")

    for b, c, v, txt in con.execute(
        "SELECT book_number, chapter, verse, text FROM verses ORDER BY book_number, chapter, verse"
    ):
        prefix = "H" if b < 470 else "G"
        used_morphs.update(m_tag_re.findall(txt))
        clean = re.sub(r"<[fm]>[^<]*</[fm]>|<pb/>|<br/>|</?[iJ]>", "", txt)
        active = {}
        last_pos = -1
        for m in word_tag_re.finditer(clean):
            word = m.group(1).lower()
            skeys = [f"{prefix}{int(n)}" for n in s_num_re.findall(m.group(2))]
            gap = clean[last_pos:m.start()] if last_pos >= 0 else ""
            adjacent = last_pos >= 0 and gap.strip() == ""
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
    return counts, totals, first_occ, morph_rows, used_morphs


def _format_kjv_renderings(counter, total):
    """Return top 12 clean KJV renderings (filtering stray stop-word singletons unless word is itself a particle)."""
    all_items = counter.most_common()
    content_items = [(w, n) for w, n in all_items if w not in _KJV_STOP_EDGE]
    # Keep content renderings if they account for at least 35% of uses (else it's a true particle/preposition)
    if content_items and sum(n for _, n in content_items) >= total * 0.35:
        top_items = content_items[:12]
    else:
        top_items = all_items[:12]
    rem = total - sum(n for _, n in top_items)
    render_str = ", ".join(f"{html.escape(w)} ({n})" for w, n in top_items)
    if rem > 0:
        render_str += f", <em>+{rem} other</em>"
    return render_str


def _parse_hebrew_strong(xml_path):
    root = ET.parse(xml_path).getroot()
    ns_prefix = root.tag.split("}")[0] + "}" if "}" in root.tag else ""
    out = {}
    edges = []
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


def _parse_openscriptures_concise_bdb(bdb_xml_path, lexindex_xml_path):
    """Parse OpenScriptures concise structured BDB -> dict[H# -> list of clean HTML sense blocks]."""
    li_txt = open(lexindex_xml_path, encoding="utf-8", errors="replace").read()
    li_root = ET.fromstring(re.sub(r'\s+xmlns="[^"]+"', "", li_txt, count=1))
    strong_to_bdb = OrderedDict()
    for e in li_root.iter("entry"):
        xs = e.find("xref")
        if xs is not None:
            s, b = xs.attrib.get("strong"), xs.attrib.get("bdb")
            if s and b and s.isdigit():
                strong_to_bdb.setdefault(f"H{int(s)}", []).append(b)

    bdb_txt = open(bdb_xml_path, encoding="utf-8", errors="replace").read()
    bdb_root = ET.fromstring(re.sub(r'\s+xmlns="[^"]+"', "", bdb_txt, count=1))
    bdb_by_id = {e.attrib["id"]: e for e in bdb_root.iter("entry") if e.attrib.get("id")}

    def render_inline(el):
        parts = []
        if el.text:
            parts.append(html.escape(el.text))
        for ch in el:
            if ch.tag in ("sense", "status"):
                continue
            inner = render_inline(ch)
            if not inner:
                pass
            elif ch.tag == "def":
                parts.append(f"<b>{inner}</b>")
            elif ch.tag == "stem":
                parts.append(f"<span class='gloss'><font color='%COLOR_GREEN%'>{inner}</font></span>")
            elif ch.tag == "w":
                parts.append(f"<font color='%COLOR_PURPLE%'>{inner}</font>")
            elif ch.tag in ("em", "i", "asp", "pos"):
                parts.append(f"<em>{inner}</em>")
            else:
                parts.append(inner)
            if ch.tail:
                parts.append(html.escape(ch.tail))
        return re.sub(r"\s+", " ", "".join(parts)).strip()

    def render_sense(s_el, depth=0):
        out = []
        num = s_el.attrib.get("n", "").strip()
        prefix = f"<b>{html.escape(num)}.</b> " if num else ""
        head_txt = render_inline(s_el)
        cls = "def" if depth == 0 else ("sub1" if depth == 1 else "sub2")
        if head_txt:
            out.append(f"<p class='{cls}'>{prefix}{head_txt}</p>")
        for sub in s_el.findall("sense"):
            out.extend(render_sense(sub, min(depth + 1, 2)))
        return out

    result = {}
    for hnum, bids in strong_to_bdb.items():
        blocks = []
        for bid in dict.fromkeys(bids):
            el = bdb_by_id.get(bid)
            if el is None:
                continue
            senses = el.findall("sense")
            if not senses:
                continue
            rendered = []
            for s_el in senses:
                rendered.extend(render_sense(s_el, 0))
            if rendered:
                blocks.append("".join(rendered))
        if blocks:
            result[hnum] = blocks
    return result


def _build_cognate_groups(h_edges, g_edges, valid_topics):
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
    w = unicodedata.normalize("NFD", word.strip().lower())
    w = "".join(ch for ch in w if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^α-ως]", "", w)


def _build_synonym_groups(as_xml_path, valid_topics, include_nt=True):
    """Build native MyBible synonym groups: curated OT Girdlestone groups + Abbott-Smith/Trench NT groups."""
    rows = []
    seen_sets = set()
    gid = 1

    # 1. OT Hebrew synonym families
    for grp in _OT_SYNONYM_GROUPS:
        valid = tuple(sorted((s for s in grp if s in valid_topics), key=lambda x: int(x[1:])))
        if len(valid) >= 2 and valid not in seen_sets:
            seen_sets.add(valid)
            for s in valid:
                rows.append((gid, s))
            gid += 1

    if not include_nt:
        return rows

    # 2. NT Greek synonym families (Abbott-Smith SYN. + Trench §)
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


def _build_lxx_reverse_map(tbesg, heb_to_h, valid_topics):
    """Reverse-index TBESG '[in LXX ...]' notes -> dict[H# -> list of (G#, greek_lexeme)]."""
    rev = OrderedDict()
    for gnum, srows in tbesg.items():
        if gnum not in valid_topics or not srows:
            continue
        g_lex = srows[0]["lexeme"]
        for sr in srows:
            for bm in _LXX_BLOCK_RE.finditer(sr["meaning"]):
                for hw in re.findall(r"[\u0590-\u05FF]+", bm.group(1)):
                    k = _strip_heb_vowels(hw)
                    cands = heb_to_h.get(k)
                    if len(k) >= 2 and cands and len(cands) <= 2:
                        for hn in cands:
                            lst = rev.setdefault(hn, [])
                            if not any(x[0] == gnum for x in lst):
                                lst.append((gnum, g_lex))
    return rev


def _build_morphology_topic_links(used_morphs, morph_rows):
    """Map full KJV morphology codes to concise ⁂ grammar guide topics."""
    meaning_by_ind = {ind: m for ind, app, _lang, m in morph_rows if not app}
    out = []
    for ind in sorted(used_morphs):
        topic = None
        if ind.startswith("TH"):
            desc = meaning_by_ind.get(ind, "").lower()
            if "ketiv" in desc or "marginal" in desc:
                topic = "⁂KetivQere"
            elif "hithpael" in desc or "hithpolel" in desc or "hishtaphel" in desc:
                topic = "⁂Hithpael"
            elif "hiphil" in desc:
                topic = "⁂Hiphil"
            elif "hophal" in desc:
                topic = "⁂Hophal"
            elif "piel" in desc or "polel" in desc or "poel" in desc:
                topic = "⁂Piel"
            elif "pual" in desc or "polal" in desc:
                topic = "⁂Pual"
            elif "niphal" in desc:
                topic = "⁂Niphal"
            elif "qal" in desc:
                topic = "⁂Qal"
            elif any(w in desc for w in ("peal", "pael", "aphel", "haphel", "ithpeel", "ithpaal", "peil", "shafel")):
                topic = "⁂AramaicStem"
        elif ind.startswith("V-"):
            parts = ind.split("-")
            tense_voice_mood = parts[1] if len(parts) > 1 else ""
            # Strip leading '2' for second aorist/future/perfect (e.g. '2AAI' -> 'AAI')
            tvm = tense_voice_mood.lstrip("2")
            if len(tvm) >= 3:
                mood = tvm[2]
                tense = tvm[0]
                if mood == "P":
                    topic = "⁂Participle"
                elif mood == "S":
                    topic = "⁂Subjunctive"
                elif mood == "M":
                    topic = "⁂Imperative"
                elif mood == "N":
                    topic = "⁂Infinitive"
                elif tense == "A":
                    topic = "⁂Aorist"
                elif tense == "P":
                    topic = "⁂Present"
                elif tense == "I":
                    topic = "⁂Imperfect"
                elif tense in ("R", "L"):
                    topic = "⁂Perfect"
                elif tense == "F":
                    topic = "⁂Future"
        if topic:
            out.append((ind, topic))
    return out


def _expand_strongs_list(raw_str):
    out = []
    for tok in re.split(r"[,;]+", raw_str):
        tok = tok.strip().rstrip("+")
        if not tok:
            continue
        m_rng = re.match(r"^(\d+)\s*[-–—]\s*(\d+)$", tok)
        if m_rng:
            a_str, b_str = m_rng.group(1), m_rng.group(2)
            a = int(a_str)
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
    aq_dir = os.path.join(cache_dir, "aquifer_bdb")
    os.makedirs(aq_dir, exist_ok=True)

    def _fetch_one(fn):
        return _fetch_cached(aq_dir, f"{AQUIFER_BDB_BASE}/{fn}", fn)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        paths = list(ex.map(_fetch_one, AQUIFER_BDB_FILES))

    by_strong = OrderedDict()
    cid_to_strong = {}
    p_block_re = re.compile(r"<p\b[^>]*>.*?</p>", re.S)
    str_re = re.compile(r'<span\s+class="strongs-number">([^<]+)</span>')

    for p in paths:
        for item in json.loads(open(p, encoding="utf-8").read()):
            cid = item.get("content_id", "")
            body = re.sub(r"<style>.*?</style>", "", item.get("content", ""), flags=re.S)
            cur_hnums, cur_ps = [], []

            def flush_sub():
                nonlocal cur_hnums, cur_ps
                if cur_hnums and cur_ps:
                    chunk = "".join(cur_ps)
                    if cid and cid not in cid_to_strong:
                        cid_to_strong[cid] = cur_hnums[0]
                    for hn in cur_hnums:
                        by_strong.setdefault(hn, []).append(chunk)
                cur_hnums, cur_ps = [], []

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


def _balance_inline_strict(frag):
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
            out.append(tok.replace("<", "&lt;").replace(">", "&gt;"))
    while stack:
        out.append(f"</{stack.pop()}>")
    return "".join(out)


def _split_long_bdb_para(line, threshold=1400, target=900):
    """Break long Aquifer BDB <p class='bdb'> blocks at top-level sense/clause boundaries."""
    if len(re.sub(r"<[^>]+>", "", line)) <= threshold:
        return [line]
    tokens = _TAG_SPLIT_RE.split(line)
    non_empty = [t for t in tokens if t]
    chunks = []
    cur = []
    cur_plain = 0
    depth = 0
    void_tags = {"br", "hr"}

    # Pass 1: split before top-level <b>1.</b>/<b>2.</b>/<b>a.</b>/<b>Qal</b> or after ';—' / '; ' / '. '
    split_re = re.compile(r"(;[—–-]?|\.)\s+")
    for idx, tok in enumerate(non_empty):
        if tok.startswith("<"):
            # Break cleanly before a top-level bold sense marker if cur_plain >= target
            if depth == 0 and cur_plain >= target and tok.lower() == "<b>" and idx + 1 < len(non_empty):
                nxt = non_empty[idx + 1]
                if re.match(r"^(?:\d+\.|[a-z]\.|[IVX]+\.|Qal|Niph|Pi|Pu|Hiph|Hoph|Hithp|Po|Pilp)\b", nxt):
                    chunks.append("".join(cur).strip())
                    cur = []
                    cur_plain = 0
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
        for m in split_re.finditer(tok):
            seg = tok[pos : m.end(1)]
            if cur_plain + len(seg) >= target:
                cur.append(seg)
                chunks.append("".join(cur).strip())
                cur = []
                cur_plain = 0
                pos = m.end()
        rem = tok[pos:]
        if rem:
            cur.append(rem)
            cur_plain += len(rem)

    tail = "".join(cur).strip()
    if tail:
        if chunks and len(re.sub(r"<[^>]+>", "", tail)) < 150:
            chunks[-1] = chunks[-1] + " " + tail
        else:
            chunks.append(tail)
    return chunks if len(chunks) > 1 else [line]


def _sanitize_aquifer_bdb_html(raw_html, cid_to_strong, valid_topics):
    s = raw_html.strip()
    s = re.sub(r'<abbr>\s*\[Str<span\s+class="strongs-number">[^<]+</span>\]\s*</abbr>\s*', "", s)
    mv = _get_kjv_max_verses()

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
            max_v = mv.get((bnum, c1), 176)
            if 1 <= c1 <= max_ch and 1 <= v1 <= max_v:
                href = f"B:{bnum} {c1}:{v1}-{v2}" if (b2 == b1 and c2 == c1 and v1 < v2 <= max_v) else f"B:{bnum} {c1}:{v1}"
                return f"<a href='{href}'>{label}</a>"
        return label

    s = _AQ_BIBLE_REF_RE.sub(_repl_bref, s)

    def _repl_rref(m):
        cid, inner = m.group(1), m.group(2).strip()
        target = cid_to_strong.get(cid)
        plain = re.sub(r"<[^>]+>", "", inner).strip()
        if target and target in valid_topics and plain:
            return f"<a href='S:{target}'>{plain}</a>"
        return inner

    s = _AQ_RES_REF_RE.sub(_repl_rref, s)
    def _repl_script_span(m):
        cls = _BDB_SCRIPT_CLASS.get(m.group(1).lower())
        if cls:
            return f"<font class='{cls}' color='%COLOR_PURPLE%'>"
        return "<font color='%COLOR_PURPLE%'>"

    s = re.sub(
        r'<span\s+class="(hebrew|arabic|syriac|ethiopic|greek|samaritan|persian)"[^>]*>',
        _repl_script_span,
        s,
        flags=re.I,
    )
    # Strip ALL remaining <span> tags (including style="color:blue" in H310)
    s = re.sub(r"<span\b[^>]*>", "", s, flags=re.I)
    s = s.replace("</span>", "</font>")
    s = re.sub(r"</?(?:abbr|data|blockquote)\b[^>]*>", "", s)
    s = re.sub(r"<i\b[^>]*>", "<em>", s)
    s = s.replace("</i>", "</em>")
    s = re.sub(r"</?p\b[^>]*>|<br\s*/?>", "\n", s, flags=re.I)

    out = []
    for raw_line in s.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or not re.sub(r"<[^>]+>", "", line).strip():
            continue
        bal = _balance_inline_strict(line)
        # Remove empty <font ...></font>, <b></b>, <em></em>
        for _ in range(3):
            nxt = re.sub(r"<(font|b|em|sup|sub)\b[^>]*>\s*</\1>", "", bal, flags=re.I)
            if nxt == bal:
                break
            bal = nxt
        if not re.sub(r"<[^>]+>", "", bal).strip():
            continue
        for chunk in _split_long_bdb_para(bal):
            out.append(f"<p class='bdb'>{chunk}</p>")
    return "".join(out)


def _write_strong_sqlite(
    mod_dir, cache_dir, abbr, info_items, dict_rows, cognate_rows, synonym_rows,
    morph_rows=None, morph_topic_rows=None
):
    db_name = f"{abbr}.dictionary.SQLite3"
    zip_name = f"{abbr}.dictionary.zip"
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
    cur.executemany("INSERT INTO info (name, value) VALUES (?, ?)", info_items)
    cur.executemany(
        "INSERT INTO dictionary (topic, definition, short_definition, lexeme, transliteration, pronunciation) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        dict_rows,
    )
    cur.execute("CREATE UNIQUE INDEX dictionary_topic ON dictionary(topic ASC)")

    if cognate_rows:
        cur.execute("CREATE TABLE cognate_strong_numbers (group_id NUMERIC, strong_number TEXT)")
        cur.executemany("INSERT INTO cognate_strong_numbers (group_id, strong_number) VALUES (?, ?)", cognate_rows)
        cur.execute("CREATE INDEX cognate_strong_numbers_group ON cognate_strong_numbers(group_id)")
        cur.execute("CREATE INDEX cognate_strong_numbers_number ON cognate_strong_numbers(strong_number)")

    if synonym_rows:
        cur.execute("CREATE TABLE synonymous_strong_numbers (group_id NUMERIC, strong_number TEXT)")
        cur.executemany("INSERT INTO synonymous_strong_numbers (group_id, strong_number) VALUES (?, ?)", synonym_rows)
        cur.execute("CREATE INDEX synonymous_strong_numbers_group ON synonymous_strong_numbers(group_id)")
        cur.execute("CREATE INDEX synonymous_strong_numbers_number ON synonymous_strong_numbers(strong_number)")

    if morph_rows:
        cur.execute(
            "CREATE TABLE morphology_indications ("
            "indication TEXT, applicable_to TEXT, language TEXT, meaning TEXT)"
        )
        cur.executemany(
            "INSERT INTO morphology_indications (indication, applicable_to, language, meaning) VALUES (?, ?, ?, ?)",
            morph_rows,
        )
        cur.execute("CREATE INDEX morphology_indications_index ON morphology_indications(indication)")

    if morph_topic_rows:
        cur.execute("CREATE TABLE morphology_topics (indication TEXT, topic TEXT)")
        cur.executemany("INSERT INTO morphology_topics (indication, topic) VALUES (?, ?)", morph_topic_rows)
        cur.execute("CREATE UNIQUE INDEX morphology_topics_index ON morphology_topics (indication ASC)")

    con.commit()
    cur.execute("VACUUM")
    con.close()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=db_name)

    size_kb = os.path.getsize(zip_path) / 1024
    print(
        f"Built {zip_name}: {len(dict_rows)} entries, {len(cognate_rows)} cognate links, "
        f"{len(synonym_rows)} synonym links, {len(morph_rows or [])} morph rules, "
        f"{len(morph_topic_rows or [])} grammar links, {size_kb:.1f} KB"
    )
    return zip_name


def build_strongs_plus(mod_dir, cache_dir, base_raw, update_date, link_refs_fn, balance_fn):
    """Build symmetric StrongPlus.dictionary.zip (OT TBESH+Concise BDB, NT Abbott-Smith, LXX bridge, grammar)."""
    scache = os.path.join(cache_dir, "strongs_src")
    tbesh_p = _fetch_cached(scache, TBESH_URL, "TBESH.txt")
    tbesg_p = _fetch_cached(scache, TBESG_URL, "TBESG.txt")
    hstrong_p = _fetch_cached(scache, HEBREW_STRONG_URL, "HebrewStrong.xml")
    os_bdb_p = _fetch_cached(scache, OPENSCRIPTURES_BDB_URL, "BrownDriverBriggs.xml")
    os_li_p = _fetch_cached(scache, OPENSCRIPTURES_LEXINDEX_URL, "LexicalIndex.xml")
    gstrong_p = _fetch_cached(scache, GREEK_STRONG_URL, "strongsgreek.xml")
    as_p = _fetch_cached(scache, ABBOTT_SMITH_URL, "abbott_smith.xml")

    tbesh = _parse_step_lexicon(tbesh_p, "H")
    tbesg = _parse_step_lexicon(tbesg_p, "G")
    hstrong, h_edges = _parse_hebrew_strong(hstrong_p)
    concise_bdb = _parse_openscriptures_concise_bdb(os_bdb_p, os_li_p)
    gstrong, g_edges = _parse_greek_strong(gstrong_p)
    kjv_counts, kjv_totals, kjv_first, morph_rows, used_morphs = _extract_kjv_stats_and_morph(mod_dir, cache_dir)

    # Drop unused Strong's Greek gaps (G2717, G3203-G3302) that have neither STEP nor Strong's data
    all_topics = [f"H{i}" for i in range(1, 8675)]
    for i in range(1, 5625):
        g = f"G{i}"
        if (g in tbesg) or gstrong.get(g, {}).get("meaning") or gstrong.get(g, {}).get("lexeme") or (g in kjv_totals):
            all_topics.append(g)
    valid_topics = set(all_topics)

    # Build consonantal Hebrew -> H# map for bidirectional LXX OT <-> NT links
    heb_to_h = {}
    for i in range(1, 8675):
        hn = f"H{i}"
        srows = tbesh.get(hn)
        lex = (srows[0]["lexeme"] if srows and srows[0]["lexeme"] else hstrong.get(hn, {}).get("lexeme", ""))
        k = _strip_heb_vowels(lex)
        if k:
            heb_to_h.setdefault(k, []).append(hn)
    lxx_rev = _build_lxx_reverse_map(tbesg, heb_to_h, valid_topics)

    dict_rows = []
    for topic in all_topics:
        is_heb = topic.startswith("H")
        step_rows = (tbesh if is_heb else tbesg).get(topic, [])
        base_meta = (hstrong if is_heb else gstrong).get(topic, {})

        lexeme = (step_rows[0]["lexeme"] if step_rows and step_rows[0]["lexeme"] else base_meta.get("lexeme", ""))
        xlit = (step_rows[0]["xlit"] if step_rows and step_rows[0]["xlit"] else base_meta.get("xlit", ""))
        pron = base_meta.get("pron", "")
        pos = _norm_pos(step_rows[0]["morph"]) if step_rows else base_meta.get("pos", "")

        short_def = _make_interlinear_gloss(step_rows, base_meta, topic)
        tot = kjv_totals.get(topic, 0)

        out = []
        # 1. Original script header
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

        # 2. Clean KJV rendering breakdown (stop-word singletons filtered) + first occurrence link
        if tot > 0:
            render_str = _format_kjv_renderings(kjv_counts[topic], tot)
            fb, fc, fv = kjv_first[topic]
            first_lbl = f"{NUM_TO_SHORT[fb]} {fc}:{fv}"
            out.append(
                f"<p class='kjv'><span class='gloss'><font color='%COLOR_GREEN%'>KJV ({tot}×):</font></span> "
                f"{render_str} · First: <a href='B:{fb} {fc}:{fv}'>{first_lbl}</a></p>"
            )

        # 3. OT -> NT Septuagint (LXX) Greek equivalents bridge
        if is_heb and topic in lxx_rev:
            lxx_links = ", ".join(
                f"<a href='S:{g}'>{html.escape(gl)} ({g})</a>"
                for g, gl in lxx_rev[topic][:8]
            )
            out.append(f"<p class='lxx'><b>LXX / NT:</b> {lxx_links}</p>")

        # 4. Etymology / root derivation
        src_txt = base_meta.get("source", "").strip()
        if src_txt:
            src_html = _color_orig_script(_link_strongs_refs(html.escape(src_txt), valid_topics))
            out.append(f"<p class='etym'><b>Origin:</b> {src_html}</p>")

        # 5. Symmetric lexical definition (OT: TBESH + concise OpenScriptures BDB when brief; NT: Abbott-Smith/LSJ)
        if step_rows:
            multi = len(step_rows) > 1
            out.append(f"<h4><font color='%COLOR_RED%'>{'Senses (' + str(len(step_rows)) + ')' if multi else 'Definition'}</font></h4>")
            total_step_len = sum(len(sr["meaning"]) for sr in step_rows)
            for sr in step_rows:
                if multi:
                    s_pos = _norm_pos(sr["morph"])
                    s_gloss = html.escape(sr["gloss"] or "")
                    s_lex = html.escape(sr["lexeme"]) if sr["lexeme"] and sr["lexeme"] != lexeme else ""
                    lex_bit = f" <font color='%COLOR_PURPLE%'>{s_lex}</font>" if s_lex else ""
                    pos_bit = f" <span class='pos'>({html.escape(s_pos)})</span>" if s_pos else ""
                    out.append(
                        f"<p class='sense-head'><b>[{html.escape(sr['sub_id'])}]</b>{lex_bit} "
                        f"<span class='gloss'><font color='%COLOR_GREEN%'>{s_gloss}</font></span>{pos_bit}</p>"
                    )
                elif sr["gloss"]:
                    out.append(
                        f"<p class='def'><span class='gloss'><font color='%COLOR_GREEN%'>"
                        f"{html.escape(sr['gloss'])}</font></span></p>"
                    )
                if sr["meaning"]:
                    out.append(
                        _sanitize_step_html(
                            sr["meaning"], valid_topics, balance_fn, link_refs_fn,
                            heb_to_h=(None if is_heb else heb_to_h),
                        )
                    )
            # Enrich brief OT STEPBible entries (e.g. H2617 chesed) with clean OpenScriptures BDB sense tree
            if is_heb and total_step_len <= 160 and topic in concise_bdb:
                out.append("<h4><font color='%COLOR_RED%'>BDB Sense Outline</font></h4>")
                out.append("<hr>".join(concise_bdb[topic]))
        elif base_meta.get("meaning"):
            out.append("<h4><font color='%COLOR_RED%'>Definition</font></h4>")
            m_html = _color_orig_script(_link_strongs_refs(html.escape(base_meta["meaning"]), valid_topics))
            out.append(f"<p class='def'>{m_html}</p>")

        dict_rows.append((topic, "".join(out), short_def, lexeme, xlit, pron))

    # 6. Append ⁂ Grammar Guide topics for native MyBible morphology_topics hyperlinks
    for g_topic, (title, body) in _GRAMMAR_TOPICS.items():
        g_html = f"<h4><font color='%COLOR_RED%'>{html.escape(title)}</font></h4><p class='def'>{body}</p>"
        dict_rows.append((g_topic, g_html, title, "", "", ""))

    cognate_rows = _build_cognate_groups(h_edges, g_edges, valid_topics)
    synonym_rows = _build_synonym_groups(as_p, valid_topics, include_nt=True)
    morph_topic_rows = _build_morphology_topic_links(used_morphs, morph_rows)

    description = "Enhanced Strong's Hebrew & Greek Lexicon (BDB, Abbott-Smith & KJV)"
    info_items = [
        ("language", "en"),
        ("type", "strong lexicon"),
        ("is_strong", "true"),
        ("description", description),
        (
            "detailed_info",
            "<h2>Enhanced Strong's Hebrew &amp; Greek Lexicon (StrongPlus)</h2>"
            "<p>Balanced, mobile-friendly OT &amp; NT Strong's lexicon (<b>14,197 lexical entries</b> + "
            "<b>18 grammar guides</b>) designed for daily study alongside KJV:</p>"
            "<p>• <b>Hebrew &amp; Aramaic (STEPBible TBESH + Concise BDB):</b> BDB-grounded outlines with "
            "<b>1,392 disambiguated homograph splits</b>, enriched with OpenScriptures structured BDB sense trees.</p>"
            "<p>• <b>Greek NT (STEPBible TBESG / Abbott-Smith &amp; LSJ):</b> Full scholarly definitions with "
            "tappable Scripture &amp; Septuagint Hebrew links.</p>"
            "<p>• <b>Bidirectional LXX Bridge (OT ↔ NT):</b> Tappable Greek NT equivalents on 1,800+ Hebrew "
            "entries and tappable Hebrew roots inside Greek LXX notes.</p>"
            "<p>• <b>Exact KJV Renderings, Cognates, OT+NT Synonyms &amp; Morphology Guides:</b> Clean KJV "
            "frequency counts from Pure Cambridge Edition KJV, 16,600+ root cognate links, OT Girdlestone + NT "
            "Abbott-Smith/Trench synonyms, and tap-to-explain Hebrew stem &amp; Greek tense/mood grammar guides.</p>"
            "<p><i>For full 1906 scholarly citations &amp; Semitic cognates (Arabic/Syriac/Ethiopic), also install "
            "the companion <b>BDB</b> module from this registry.</i></p>",
        ),
        (
            "origin",
            f"{update_date} Built from STEPBible TBESH/TBESG (CC BY 4.0), OpenScriptures HebrewStrong &amp; BDB "
            "(CC BY 4.0), MorphGNT Strong's Greek (PD), Abbott-Smith TEI, and Pure Cambridge Edition KJV counts.",
        ),
        (
            "history_of_changes",
            f"({update_date}) Crisp interlinear short_definition glosses for MyBible MP; symmetric OT/NT layout "
            "(concise BDB outline), bidirectional LXX OT↔NT links, OT Hebrew synonyms, clean KJV counts, grammar guides.",
        ),
        ("cognate_strong_numbers_info", "Cognates: %s"),
        ("synonymous_strong_numbers_info", "Synonyms: %s"),
        ("morphology_topic_reference", " — <a href='S:%s'>%s</a>"),
        ("morphology_topic_reference_en", " — <a href='S:%s'>%s</a>"),
        ("html_style", LEXICON_HTML_STYLE),
    ]

    zip_name = _write_strong_sqlite(
        mod_dir, cache_dir, "StrongPlus", info_items, dict_rows,
        cognate_rows, synonym_rows, morph_rows=morph_rows, morph_topic_rows=morph_topic_rows,
    )
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": (
            f"({update_date}) MyBible MP interlinear upgrade: crisp short_definition glosses (<=28 chars) for "
            "clean mobile interlinear columns, alongside concise BDB sense trees, LXX bridge & grammar guides"
        ),
    }


def build_bdb_unabridged(mod_dir, cache_dir, base_raw, update_date):
    """Build standalone BDB.dictionary.zip — CC0 Unabridged BDB (1906) w/ Arabic/Syriac/Ethiopic Unicode."""
    scache = os.path.join(cache_dir, "strongs_src")
    tbesh_p = _fetch_cached(scache, TBESH_URL, "TBESH.txt")
    hstrong_p = _fetch_cached(scache, HEBREW_STRONG_URL, "HebrewStrong.xml")

    tbesh = _parse_step_lexicon(tbesh_p, "H")
    hstrong, h_edges = _parse_hebrew_strong(hstrong_p)
    unabridged_bdb, cid_to_strong = _parse_aquifer_bdb(scache)
    kjv_counts, kjv_totals, kjv_first, _morph, _used = _extract_kjv_stats_and_morph(mod_dir, cache_dir)

    all_h = [f"H{i}" for i in range(1, 8675)]
    valid_h = set(all_h)

    dict_rows = []
    for topic in all_h:
        if topic not in unabridged_bdb:
            continue
        step_rows = tbesh.get(topic, [])
        base_meta = hstrong.get(topic, {})
        lexeme = (step_rows[0]["lexeme"] if step_rows and step_rows[0]["lexeme"] else base_meta.get("lexeme", ""))
        xlit = (step_rows[0]["xlit"] if step_rows and step_rows[0]["xlit"] else base_meta.get("xlit", ""))
        pron = base_meta.get("pron", "")
        pos = _norm_pos(step_rows[0]["morph"]) if step_rows else base_meta.get("pos", "")

        short_def = _make_interlinear_gloss(step_rows, base_meta, topic)
        tot = kjv_totals.get(topic, 0)

        out = []
        hdr = []
        if lexeme:
            hdr.append(f"<span class='orig' dir='rtl'><font color='%COLOR_PURPLE%'>{html.escape(lexeme)}</font></span>")
        if xlit:
            hdr.append(f"<span class='xlit'>{html.escape(xlit)}</span>")
        if pron:
            hdr.append(f"<span class='pos'>[{html.escape(pron)}]</span>")
        if pos:
            hdr.append(f"<span class='pos'>— {html.escape(pos)}</span>")
        if hdr:
            out.append(f"<p class='head'>{' '.join(hdr)}</p>")
        if tot > 0:
            render_str = _format_kjv_renderings(kjv_counts[topic], tot)
            fb, fc, fv = kjv_first[topic]
            out.append(
                f"<p class='kjv'><span class='gloss'><font color='%COLOR_GREEN%'>KJV ({tot}×):</font></span> "
                f"{render_str} · First: <a href='B:{fb} {fc}:{fv}'>{NUM_TO_SHORT[fb]} {fc}:{fv}</a></p>"
            )

        bdb_chunks = [
            _sanitize_aquifer_bdb_html(raw_entry, cid_to_strong, valid_h)
            for raw_entry in unabridged_bdb[topic]
        ]
        bdb_chunks = [c for c in bdb_chunks if c]
        if not bdb_chunks:
            continue
        out.append("<hr>".join(bdb_chunks))
        dict_rows.append((topic, "".join(out), short_def, lexeme, xlit, pron))

    cognate_rows = _build_cognate_groups(h_edges, [], valid_h)
    synonym_rows = _build_synonym_groups("", valid_h, include_nt=False)

    description = "Unabridged Brown-Driver-Briggs Hebrew Lexicon (1906, Full Unicode)"
    info_items = [
        ("language", "en"),
        ("type", "strong lexicon"),
        ("is_strong", "true"),
        ("description", description),
        (
            "detailed_info",
            "<h2>Unabridged Brown-Driver-Briggs Hebrew &amp; Aramaic Lexicon (1906)</h2>"
            "<p>Complete scholarly Old Testament lexicon (<b>7,980 Strong's entries</b>) built from "
            "CC0 <b>BibleAquifer/BDBHebrewLexicon</b> with human-reviewed Unicode transcriptions of "
            "<b>Arabic, Syriac, Ethiopic (Ge'ez), Samaritan &amp; Persian</b> cognates (zero missing placeholders).</p>"
            "<p>Includes 165,000+ tappable OT Scripture citations, Hebrew idioms, grammatical stem "
            "breakdowns, KJV rendering counts, and native Cognate &amp; OT Synonym links. Companion "
            "reference module to <b>StrongPlus</b> for deep Old Testament word study. Install the "
            "companion <b>BDB-Fonts</b> bundle for Syriac, Samaritan, Ethiopic &amp; Arabic font support "
            "on Android, iOS &amp; desktop (MyBible MP 6.1.2+).</p>",
        ),
        (
            "origin",
            f"{update_date} Public domain / CC0 (1906). Built from https://github.com/BibleAquifer/BDBHebrewLexicon "
            "(CC0) with OpenScriptures HebrewStrong &amp; Pure Cambridge Edition KJV counts.",
        ),
        (
            "history_of_changes",
            f"({update_date}) Crisp interlinear short_definition glosses and @font-face Semitic font hooks "
            "(Syriac, Samaritan, Ethiopic, Arabic via BDB-Fonts bundle) for MyBible MP 6.1.2+.",
        ),
        ("cognate_strong_numbers_info", "Cognates: %s"),
        ("synonymous_strong_numbers_info", "Synonyms: %s"),
        ("html_style", BDB_HTML_STYLE),
    ]

    zip_name = _write_strong_sqlite(
        mod_dir, cache_dir, "BDB", info_items, dict_rows, cognate_rows, synonym_rows
    )
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": description,
        "update_date": update_date,
        "update_info": (
            f"({update_date}) MyBible MP 6.1.2+ upgrade: crisp interlinear short_definition glosses and "
            "Semitic @font-face hooks (Syriac, Samaritan, Ethiopic, Arabic via companion BDB-Fonts bundle)"
        ),
    }


def build_bdb_fonts_bundle(mod_dir, cache_dir, base_raw, update_date):
    """Build BDB-Fonts.bundle.zip containing SIL OFL Noto Semitic TTF fonts in user/fonts/."""
    fcache = os.path.join(cache_dir, "fonts")
    zip_name = "BDB-Fonts.bundle.zip"
    zip_path = os.path.join(mod_dir, zip_name)

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fname, url, _fam, _cls in BDB_FONT_SPECS:
            fpath = _fetch_cached(fcache, url, fname)
            zf.write(fpath, arcname=f"user/fonts/{fname}")

    size_kb = os.path.getsize(zip_path) / 1024
    print(f"Built {zip_name}: {len(BDB_FONT_SPECS)} TTF fonts, {size_kb:.1f} KB")
    return {
        "download_url": f"{base_raw}/modules/{zip_name}",
        "file_name": zip_name,
        "language_code": "en",
        "description": "Semitic Fonts for BDB Lexicon (Noto Syriac, Samaritan, Ethiopic & Arabic)",
        "update_date": update_date,
        "update_info": (
            f"({update_date}) Initial release — SIL OFL Noto TTF fonts (Syriac, Samaritan, Ethiopic, "
            "Naskh Arabic) installed to user/fonts/ for BDB cognate rendering in MyBible MP 6.1.2+"
        ),
    }
