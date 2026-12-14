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
5. Return to **Modules → Commentaries** — the modules below appear with an asterisk (`*`) ready to download.

## Included Bible & Dictionary Modules

| Module | Type | Description | Size | License / Source |
|---|---|---|---|---|
| `KJV` | Bible | **King James Version — Pure Cambridge Edition (PCE)** with per-word Strong's (OT & NT), English-decoded Hebrew (`TH8xxx`) & Greek (Robinson) morphology, Words of Christ in Red, translator italics, 66 book introductions, 3,365 section subheadings + Psalm titles & Psalm 119 Hebrew acrostics, paragraphs, 6,959 original KJV marginal notes (`[1]`), **4,800+ archaic & verse-specific shifted-meaning word definitions (`[a]`)**, and 14 Epistle colophons (`[*]`) | 4.2 MB | Public domain ([CrossWire KJV2006](https://www.crosswire.org/~dmsmith/kjv2006/), Matthew Henry) |
| `KJVWords` | Dictionary | **KJV Archaic & Obsolete Word Glossary** — 400+ obsolete and shifted-meaning KJV words with tappable Scripture example links (double-tap any word in MyBible to look up) | 30 KB | Public domain / CC0 |

## Included Commentaries

| Module | Work | Coverage | Entries | License / Source |
|---|---|---|---|---|
| `Calvin` | **John Calvin** — *Complete Commentaries* (45 vols, Calvin Translation Society) | 48 books (all 912 ch Calvin wrote) | 13,765 | Public domain ([CCEL ThML XML](https://www.ccel.org/ccel/calvin/commentaries.html)) |
| `Henry` | **Matthew Henry** — *Complete Commentary on the Whole Bible* (6 vols, 1708–1710) | 66 books (all 1,189 ch) | 4,327 | Public domain ([CCEL ThML XML](https://www.ccel.org/ccel/henry/mhc.i.html)) |
| `Poole` | **Matthew Poole** — *Annotations upon the Holy Bible* (1683–1685) | 66 books (all 1,189 ch) | 26,014 | Public domain |
| `Gill` | **John Gill** — *Exposition of the Entire Bible* (1746–1763) | 66 books (all 1,189 ch) | 32,139 | Public domain |
| `Trapp` | **John Trapp** — *Complete Commentary on the Old and New Testaments* (1647–1662) | 65 books (1,187 ch) | 27,584 | Public domain |
| `Hall` | **Bishop Joseph Hall** — *Explication of Hard Texts of Scripture* (1633) | 64 books | 7,065 | Public domain |
| `Hodge-c` | **Charles Hodge** — *Commentaries on Romans, 1 Corinthians & Ephesians* (1856–1864) | 3 books (Rom, 1 Cor, Eph) | 842 | Public domain |
| `Ryle-c` | **J.C. Ryle** — *Expository Thoughts on the Gospels* (1856–1873) | 4 books (All 89 chapters: Matt–John) | 415 | Public domain ([Logia](https://github.com/jdegreef/logia)/CCEL + PD editions) |
| `EngAnn1657-c` | **1657 English (Westminster) Annotations (3rd Ed.)** — *Annotations upon All the Books of the Old and New Testament* | 66 books (all 1,189 ch) | 27,252 | Public domain ([Berith Press](https://www.berithpress.com/annotations)) |
| `Dutch-c` | **1657 Dutch Annotations (Synod of Dort)** — Theodore Haak English translation of the 1637 *Kanttekeningen* | 66 books | 32,429 | Underlying 1657 text public domain; USFM transcription © 2009–2021 Teus Benschop ([GFDL 1.2+](https://github.com/teusbenschop/The-Dutch-Annotations-upon-the-Whole-Bible-1657)) |
| `Diodati-c` | **Giovanni Diodati** — *Pious and Learned Annotations upon the Holy Bible* (1643) | 66 books | 15,646 | Public domain |
| `BrownSIB-c` | **John Brown of Haddington** — *The Self-Interpreting Bible* (1778) | 66 books | 4,740 | Public domain |

## Rebuilding

```bash
python3 build.py
```

Requires only Python 3 standard library (`sqlite3`, `zipfile`, `urllib`, `json`) and `git`.
