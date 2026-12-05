# SlideKit deck spec (JSON) — schema v3 (blue-black, 16 pt floor, visual-first work done)

`slidekit.py build deck.json` renders a 16:9 (13.333 × 7.5 in) `.pptx`: Times New Roman, blue-black
palette (zero #000000), **every text run ≥ 16 pt**, speaker notes, automatic per-slide abbreviation strip,
visual progress bars/timelines/charts, and text fitting with WARN lines when content is too long.
Every deck must pass **19/19 Grade A+** (including Check 19: `>= 50%` visual body slides, `>= 1` content
figure/diagram, `<= 3` consecutive non-visual body slides). Fewer words, larger visuals.

Image paths: absolute or relative to the JSON file (PNG/JPG).

```json
{
  "meta": {
    "filename": "Output_File_Stem",
    "title": "Full deck title (<= 14 words)",
    "short_title": "Footer title (unused in v2 footer, keep short)",
    "subtitle": "One-sentence story of the deck (<= 25 words; expand acronyms here as Full Name (KEY))",
    "presenter": "Arpan Nishu",
    "presenter_role": "PhD Scholar, Department of Biosciences and Bioengineering",
    "supervisor": "Prof. Nanda Kishore",
    "supervisor_role": "Department of Chemical Engineering",
    "institute": "Indian Institute of Technology Guwahati",
    "event": "State-of-the-Art Seminar",
    "date": "December 2026",
    "logo": "assets/institute_logo.png",
    "sections": ["Introduction", "Literature Review", "..."],
    "glossary": {"RA": "Rheumatoid Arthritis"}
  },
  "slides": [ ... ]
}
```

- `meta.sections` (4–6 items) drives the chapter progress bar; each content slide sets `"section": <0-based index>`.
  If the `kicker` has no "·", the section name is appended automatically.
- `meta.glossary`: every acronym used. Any key that appears on a slide and is not written there as
  `Full Name (KEY)` is listed in the "Abbreviations:" strip (16 pt, so keep acronyms per slide few).
- Cover slide: no strip; expand acronyms in title/subtitle as `Full Name (KEY)`.

## Common fields

| field | rule |
|---|---|
| `kicker` | e.g. `"Chapter 2 · Section 2.3"` (<= 40 chars) |
| `headline` | full-sentence assertion with a verb and a number, 8–16 words |
| `notes` | speaker script 100–180 words; detail lives here, not on the slide |
| `source` | <= 70 chars, e.g. `"Report Table 2.7; Smith et al. (2024)"` |

## Slide types and hard limits

| type | fields and limits |
|---|---|
| `cover` | `kpis`: up to 4 `{value <= 8 chars, label <= 5 words}` |
| `roadmap` | `items`: 3–6 `{num, title <= 5 words, text <= 12 words}` (renders connected vertical node track) |
| `progress` | `items`: 3–6 `{label <= 5 words, pct (0–100), metric <= 12 chars, status done/doing/blocked/planned, detail <= 8 words (optional)}`, optional `banner <= 18 words` (horizontal completion bar dashboard) |
| `bars` | `items`: 3–7 `{label <= 5 words, value (number), display <= 12 chars, color navy/blue/steel/crimson}`, optional `max_value`, `threshold` `{value, label <= 18 chars}`, `tiles` (0–3 `{value, label}`), `banner <= 18 words` |
| `hero` | `image`, `fig_label`, `caption <= 10 words`, `explanation <= 28 words`, `tiles`: 0–3 `{value <= 8 chars, label <= 4 words, text <= 8 words (optional; omit with 3 tiles)}`. Square/portrait figures fill the full height on the left; caption+explanation go in the right column. |
| `gallery` | `images`: 2–3 `{path, badge e.g. "Fig. 2.2", caption <= 6 words}`, `explanation <= 28 words` |
| `flow` | `steps`: 3–4 `{title <= 4 words, text <= 14 words}`, `banner <= 18 words` |
| `cards` | `cards`: 2–4 `{tag <= 3 words, title <= 5 words, text <= 22 words (<= 10 with 4 cards)}`, optional `banner` |
| `table` | `columns` (<= 4), `rows` (<= 6), `col_widths`, each cell <= 10 words, optional `banner <= 18 words` |
| `formula` | `bands`: 1 (2 only if very short) `{title <= 7 words, cite "Author (Year), Venue", eq (one line), symbols "where … denotes …" <= 30 words, example <= 25 words}` |
| `kpi` | `metrics`: 3–4 `{value, label <= 4 words, text <= 14 words}`, optional `banner` |
| `gantt` | `columns` (periods), `rows`: `{label <= 3 words, cells: "done"/"doing"/"planned"/""}` (<= 13 rows), `legend` |
| `status` | `done`, `doing`, `blocked`: up to 4 items each, <= 12 words per item (renders visual stacked completion bar above the 3 columns) |
| `plan` | `tasks`: up to 6 `{task <= 12 words, owner, due, status planned/on-track/at-risk/done}`, optional `banner` (renders visual milestone timeline track above the table) |
| `asks` | `items`: 1–2 `{issue <= 16 words, impact <= 14 words, ask <= 14 words}` |
| `qa` | `pairs`: 2 `{q <= 18 words, a <= 40 words}`; second slide sets `"q_offset": 2` |
| `closing` | `points`: 3 `{title <= 4 words, text <= 18 words}`, `next <= 22 words` |
| `section` | full-bleed divider: `kicker`, `headline`, `text` (use rarely) |
