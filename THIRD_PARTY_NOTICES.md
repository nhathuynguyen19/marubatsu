# Third-Party Notices

Marubatsu itself is proprietary; see [LICENSE](LICENSE). The
components, fonts, and data below belong to their respective owners
and remain subject to their own licenses. Listing them here does not
transfer ownership to Marubatsu or grant rights beyond each license.
License texts and copyright notices supplied with a component must be
retained when that component is redistributed.

## Data

- **KanjiVG** — kana/kanji stroke data (including derived stroke
  paths/medians in this repository and seeded stroke data):
  © Ulrich Apel and contributors, <https://kanjivg.tagaini.net/> and
  <https://github.com/KanjiVG/kanjivg>, licensed under the Creative
  Commons Attribution-ShareAlike 3.0 Unported License (CC BY-SA 3.0),
  <https://creativecommons.org/licenses/by-sa/3.0/>. Attribution is
  also shown in the site footer. Adapted KanjiVG data must be shared
  under the same license as required by CC BY-SA 3.0.
- **CVDICT via OpenCidian** and **Kanjikey/jlpt-kanji** — sources used
  for Vietnamese kanji meanings as recorded in
  `scripts/data/kanji-meaning-vi.json` and `scripts/seed_kanji.py`:
  CC BY-SA 4.0, <https://creativecommons.org/licenses/by-sa/4.0/>.
  The same scripts record a CC0 source (Thiều Chửu) for the single
  character 檎. Adapted data remains subject to CC BY-SA 4.0 where it
  applies.
- **Marugoto / JF Japanese e-learning (Minato)** — Marubatsu is a
  study tool organized around the Marugoto curriculum. "Marugoto" and
  related names/materials belong to their respective owners (The
  Japan Foundation). No ownership of Japan Foundation materials is
  claimed, and no license to redistribute their original materials is
  granted by this repository. Vocabulary/grammar content in Marubatsu
  was compiled, normalized, and organized for the project; users must
  respect the rights of the original publishers.

## Frontend

- **Tailwind CSS** v3.4.17 (generated `frontend/assets/app.css`
  retains its banner): MIT License, <https://tailwindcss.com>.
- **ALTCHA** (`frontend/assets/altcha.min.js`, Python `altcha`
  package): MIT License, <https://altcha.org> /
  <https://github.com/altcha-org/altcha>.
- **Fonts** bundled/subset in `frontend/assets/fonts/` and referenced
  by the site — Be Vietnam Pro, Fraunces, Noto Sans JP, Shippori
  Mincho B1, and Klee One (study-card font): SIL Open Font License
  1.1, <https://openfontlicense.org>, via Google Fonts
  (<https://fonts.google.com>). Font software remains under the OFL;
  it is not covered by the proprietary Marubatsu license.

## Python runtime dependencies (`requirements.txt`)

Each package is used under its own license; see its project page for
the full text and notices:

| Package | License |
| --- | --- |
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| SQLAlchemy | MIT |
| asyncpg | Apache-2.0 |
| Alembic | MIT |
| Pydantic / pydantic-settings | MIT |
| python-dotenv | BSD-3-Clause |
| bcrypt | Apache-2.0 |
| PyJWT | MIT |
| HTTPX | BSD-3-Clause |
| slowapi | MIT |
| ALTCHA | MIT |
| python-multipart | Apache-2.0 |

Transitive dependencies pulled in by the packages above are likewise
governed by their own licenses and notices.

## Assets not verified as third-party

Project icons, mascot GIF/PNG artwork, and introduction images in
`frontend/assets/img/` are treated as Marubatsu project assets under
[LICENSE](LICENSE) unless a file or accompanying record states
otherwise. If any asset is later identified as third-party work, its
owner's license and attribution will be added here and will prevail
for that asset.
