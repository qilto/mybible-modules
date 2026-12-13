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

## Included Commentaries

| Module | Work | Coverage | Entries | License / Source |
|---|---|---|---|---|
| `CalvinCTS-c` | **John Calvin** — *Complete Commentaries (45 vols, CTS)* (fixed formatting, balanced italics, lecture continuations, Harmony links) | 48 books (all 912 ch Calvin wrote) | 13,768 | Public domain ([CCEL ThML XML](https://www.ccel.org/ccel/calvin/commentaries.html)) |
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
