# Reformed Bible Commentaries for MyBible

Custom Extra Module Registry providing classic Reformed Bible commentaries for [MyBible](https://mybible.zone/) (Android 5.5.0+ and MyBible MP).

## Add to MyBible (Android)

1. Copy the registry URL:
   ```
   https://raw.githubusercontent.com/qilto/mybible-modules/main/reformed.registry.json
   ```
2. Open **MyBible** → tap the **menu (⋮)** → **Modules**.
3. Tap the **menu (⋮)** in the Modules window → **Extra module registries**.
4. Tap **+** and paste the URL above.
5. Return to **Modules → Commentaries** (or **Cross references** for `XRef`) — the modules below appear with an asterisk (`*`) ready to download.

## Included Bible & Dictionary Modules

| Module | Type | Description | Size | License / Source |
|---|---|---|---|---|
| `KJV` | Bible | **King James Version with Apocrypha — Pure Cambridge Edition (PCE)** — **81 books (66 canonical + 15 Apocrypha)** in traditional 1611 order (OT, Apocrypha, NT; toggleable via MyBible's *Apocrypha, if present* setting), per-word Strong's & English-decoded Hebrew (`TH8xxx`) / Greek (Robinson) morphology across OT & NT + **4,792 tappable `[G]` Rahlfs LXX Greek Strong's & morphology footnotes (81,890 `S:Gxxxx` links to `StrongPlus`)** across all 14 Greek Apocrypha books, Words of Christ in Red, translator italics across all 81 books, 81 book introductions (66 Matthew Henry + 15 Apocrypha incl. 1611 Sirach Prologues), 3,561 section subheadings + Psalm titles & Psalm 119 Hebrew acrostics, 1873 CPB paragraphs & poetry breaks, 8,258 marginal notes (`[1]`: 6,959 1611/1769 KJV + 1,299 RV 1895 Apocrypha), **5,751 archaic & verse-specific shifted-meaning word definitions (`[a]`)**, and 14 Epistle colophons (`[*]`) | 6.1 MB | Public domain + CC BY 4.0 LXX morph ([CrossWire KJV2006](https://www.crosswire.org/~dmsmith/kjv2006/), 1873 CPB, 1895 RV, Rahlfs LXX / [OpenBible.info](https://github.com/openbibleinfo/Apocrypha-Interlinear-Alignment-Data) / [OpenScriptorium](https://github.com/OpenScriptorium/lxx-morph), Matthew Henry) |
| `KJVWords` | Dictionary | **KJV Archaic & Obsolete Word Glossary** — 600 obsolete and shifted-meaning KJV & Apocrypha words with tappable Scripture example links and a `words` lookup table (inflected KJV forms + verse-scoped shifted meanings for MyBible MP Both Faces Lookup) | 52 KB | Public domain / CC0 |
| `StrongPlus` | Strong's Lexicon | **Enhanced Strong's Hebrew & Greek Lexicon** — balanced OT & NT daily lexicon (14,215 entries + 18 grammar guides): crisp `short_definition` glosses for MyBible MP Interlinear mode, Tyndale House STEPBible glosses with 1,392 disambiguated Hebrew homographs + concise OpenScriptures BDB sense trees, Abbott-Smith/LSJ Greek, **bidirectional LXX OT ↔ NT tappable `S:` links**, clean KJV rendering counts, native Cognates (16,696 links), OT + NT Synonyms (408 links), 1,230 morphology rules, and 831 tap-to-explain grammar guide links | 3.7 MB | CC BY 4.0 / PD ([STEPBible](https://github.com/STEPBible/STEPBible-Data), OpenScriptures, Abbott-Smith) |
| `BDB` | Strong's Lexicon | **Unabridged Brown-Driver-Briggs Hebrew Lexicon (1906)** — standalone scholarly OT lexicon (7,980 entries) with crisp Interlinear `short_definition` glosses, **human-reviewed Arabic, Syriac, Ethiopic, Samaritan & Persian Unicode glyphs** with `@font-face` hooks (pair with `BDB-Fonts`), 165,000+ tappable OT verse citations, KJV counts, and native Cognate & OT Synonym links | 4.9 MB | Public domain / CC0 ([BibleAquifer BDB](https://github.com/BibleAquifer/BDBHebrewLexicon)) |
| `BDB-Fonts` | Font Bundle | **Semitic Fonts for BDB Lexicon** — installs SIL OFL Noto TTF fonts (Syriac, Samaritan, Ethiopic, Naskh Arabic) into `user/fonts/` for MyBible MP 6.1.2+ on Android, iOS & desktop | 322 KB | SIL OFL 1.1 ([notofonts/noto-fonts](https://github.com/notofonts/noto-fonts)) |
| `XRef` | Cross-References | **Comprehensive Bible Cross-References** — **1,066,665 ranked links from 56 sources**, covering 30,923 of the KJV's 31,102 verses plus the Apocrypha: OpenBible.info votes, two *Treasury of Scripture Knowledge* editions, the 1611 KJV and 1637 Statenvertaling margins, BSB section parallels, OT quotation tables, and the Scripture references in this registry's verse-by-verse commentaries plus the Cambridge Bible, Ellicott, Meyer, Alford, Bengel, Clarke, Barnes, JFB, Keil & Delitzsch, Geneva, Scofield, Tyndale and others. Links shown strongest first | 15.3 MB | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) ([OpenBible.info](https://www.openbible.info/labs/cross-references/) CC BY, [CrossReferences.org](https://crossreferences.org/project/data) CC BY 4.0, [OpenBibleData](https://github.com/Freely-Given-org/OpenBibleData) CC0, [BSB](https://berean.bible/) PD, Tyndale Open Study Notes CC BY-SA 4.0, [bible.helloao.org](https://bible.helloao.org/) / CrossWire / [SermonIndex](https://www.sermonindex.net/modules/) PD) |

## Included Commentaries

| Module | Work | Coverage | Entries | License / Source |
|---|---|---|---|---|
| `Calvin` | **John Calvin** — *Complete Commentaries* (45 vols, Calvin Translation Society) | 48 books (all 912 ch Calvin wrote) | 13,755 | Public domain ([CCEL ThML XML](https://www.ccel.org/ccel/calvin/commentaries.html)) |
| `Henry` | **Matthew Henry** — *Complete Commentary on the Whole Bible* (6 vols, 1708–1710) | 66 books (all 1,189 ch) | 4,327 | Public domain ([CCEL ThML XML](https://www.ccel.org/ccel/henry/mhc.i.html)) |
| `Poole` | **Matthew Poole** — *Annotations upon the Holy Bible* (1683–1685) | 66 books (all 1,189 ch) | 25,987 | Public domain |
| `Gill` | **John Gill** — *Exposition of the Entire Bible* (1746–1763) | 66 books (all 1,189 ch) | 32,139 | Public domain |
| `Trapp` | **John Trapp** — *Complete Commentary on the Old and New Testaments* (1647–1662) | 65 books (1,187 ch) | 27,339 | Public domain |
| `Hall` | **Bishop Joseph Hall** — *Explication of Hard Texts of Scripture* (1633) | 64 books | 7,065 | Public domain |
| `Hodge-c` | **Charles Hodge** — *Commentaries on Romans, 1 Corinthians & Ephesians* (1856–1864) | 3 books (Rom, 1 Cor, Eph) | 842 | Public domain |
| `Ryle-c` | **J.C. Ryle** — *Expository Thoughts on the Gospels* (1856–1873) | 4 books (All 89 chapters: Matt–John) | 415 | Public domain ([Logia](https://github.com/jdegreef/logia)/CCEL + PD editions) |
| `EngAnn1657-c` | **1657 English (Westminster) Annotations (3rd Ed.)** — *Annotations upon All the Books of the Old and New Testament* | 66 books (all 1,189 ch) | 27,252 | Public domain ([Berith Press](https://www.berithpress.com/annotations)) |
| `Dutch-c` | **1657 Dutch Annotations (Synod of Dort)** — Theodore Haak English translation of the 1637 *Kanttekeningen* | 66 books | 26,278 | Underlying 1657 text public domain; USFM transcription © 2009–2021 Teus Benschop ([GFDL 1.2+](https://github.com/teusbenschop/The-Dutch-Annotations-upon-the-Whole-Bible-1657)) |
| `Diodati-c` | **Giovanni Diodati** — *Pious and Learned Annotations upon the Holy Bible* (1643) | 66 books | 15,645 | Public domain |
| `BrownSIB-c` | **John Brown of Haddington** — *The Self-Interpreting Bible* (1778) | 66 books | 4,740 | Public domain |
| `Dickson-c` | **David Dickson** — *Complete Commentaries* (Psalms, Matthew & All 21 NT Epistles, 1651–1659) | 23 books (150 Ps, Matt, Rom–Jude) | 6,533 | Public domain / CC0 ([EEBO-TCP](https://github.com/textcreationpartnership)) |
| `Ness-c` | **Christopher Ness** — *A Compleat History and Mystery of the Old and New Testament* (4 vols, 1696) | 29 books (Gen–Rev, 271 ch) | 271 | Public domain / CC0 ([EEBO-TCP A52807](https://github.com/textcreationpartnership/A52807)) |
| `ScottPs-c` | **Thomas Scott** — *Explanatory Notes on the Psalms* (1788–1792) | Psalms (149 ch) | 149 | Public domain |
| `Mather-c` | **Cotton Mather** — *Biblia Americana* (1693–1728; Mohr Siebeck critical ed., Vols. 1–5 & 9–10) | 46 books (Gen–Jer, Rom–Rev; 908 ch; Vols. 6–8 Lam–Mal & Gospels–Acts pending) | 5,857 | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) (relicensed May 2026; ed. R. Smolinski, K. P. Minkema, H. C. Maddux, J. Stievermann & R. E. Brown, Mohr Siebeck, via [Reformed Books Online](https://reformedbooksonline.com/mathers-whole-bible-commentary/); modern editorial apparatus footnotes omitted) |
| `PooleSyn-c` | **Matthew Poole** — *Synopsis Criticorum* (5 vols, 1669–1676) | 66 books (1,115 ch) | 25,287 | Underlying Latin PD; English AI translation by [The Faith Received](https://mereorthodoxy.com/the-faith-received/) (Mere Orthodoxy), used with permission |
| `Piscator-c` | **Johannes Piscator** — *Commentarii in Omnes Libros VT & NT* (5 vols, 1646) | 66 books (1,097 ch) | 12,951 | Underlying Latin PD; English AI translation by [The Faith Received](https://mereorthodoxy.com/the-faith-received/) (Mere Orthodoxy), used with permission |
| `DeDieu-c` | **Ludovicus de Dieu** — *Critica Sacra* (1693) | 49 books (OT & NT difficult texts) | 2,530 | Underlying Latin PD; English AI translation by [The Faith Received](https://mereorthodoxy.com/the-faith-received/) (Mere Orthodoxy), used with permission |
| `Cocceius-c` | **Johannes Cocceius** — *Biblical Commentaries* (*Opera Omnia* Vols. 1–6, 1673–1675) | 53 books (Gen–Deut, Judg, Ps–Mal, all 27 NT; 736 ch) | 4,186 | Underlying Latin PD; English AI translation by [The Faith Received](https://mereorthodoxy.com/the-faith-received/) (Mere Orthodoxy), used with permission |
| `Beza-c` | **Theodore Beza** — *Novum Testamentum Annotationes* (1598) | 27 books (Whole NT; 247 ch) | 2,576 | Underlying Latin PD; English AI translation by [The Faith Received](https://mereorthodoxy.com/the-faith-received/) (Mere Orthodoxy), used with permission |
| `HaydockApoc-c` | **George Leo Haydock** — *Apocrypha / Deuterocanonical Commentary* (1859, Catholic) | 12 Apocrypha books (Tob, Jdt, EsthGr, Wis, Sir, Bar, EpJer, S3y, Sus, Bel, 1–2 Mac) | 2,269 | Public domain (1859 Edward Dunigan & Brother English transcription via [the-catholic-bible](https://pypi.org/project/the-catholic-bible/)) |

## Rebuilding

```bash
python3 build.py
```

Requires Python 3 standard library (`sqlite3`, `zipfile`, `urllib`, `json`) and `git` (rebuilding `Mather-c` from raw PDFs uses PyMuPDF via `uv`).
