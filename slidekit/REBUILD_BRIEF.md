# Brief: rebuild one TeXPad deck with SlideKit (shared by all deck-rebuild agents)

The user (Arpan Nishu, PhD scholar, IIT Guwahati; supervisor Prof. Nanda Kishore) wants every TeXPad deck
rebuilt to the new standard: **blue-black palette, fewer words, large visuals, mandatory visual
representation of work done (>= 50% visual body slides, >= 1 content figure, <= 3 consecutive non-visual slides),
no text or equation below 16 pt, ultra-professional and self-explanatory**. The renderer enforces layout; you supply content.

Read first:
1. `~/.gemini/config/skills/weekly-meeting-ppt/SKILL.md`
2. `~/.local/share/texpad/slidekit/SPEC_SCHEMA.md` (slide types and hard word limits)
3. Reference spec that passed: `~/TeXPad Projects/SoAS Seminar Slides 2026/soas_deck.json` (look at 3–4 slides to copy the style)

Python: `/Library/Developer/CommandLineTools/usr/bin/python3` (never `/usr/bin/python3`).
SlideKit: `SK=~/.local/share/texpad/slidekit/slidekit.py`

## Steps
1. Extract the old deck: `python3 $SK extract "<old.pptx>" "<project>/deck_src/old"` → read `content.md`, view the images in `media/` you plan to reuse (read_file). Keep every authentic plot, photo, and number. If the deck is report-backed and the report `.tex` is in the project folder, follow the report's chapter structure and numbers instead.
2. Write `<project>/deck_src/deck.json` (use `meta.filename` = the old file stem so the output replaces it). Write it in several small chunks/files if long, then merge with a short script. Keep paragraphs plain and short; detail goes in `notes` (100–180 words each).
   - `meta.sections` = the deck's 4–6 main parts; every content slide gets `section` and a `kicker`.
   - Headlines: full-sentence assertions with a number where possible, 8–16 words.
   - Every acronym in `meta.glossary`. Formulas: closed form, `where … denotes …`, worked example, `Author (Year), Venue`.
   - End seminar/defence decks with one `closing` and two `qa` slides. Never a bare "Thank you".
   - Prefer `hero`, `gallery`, `flow`, `progress`, `bars`, `gantt`, and visual `status`/`plan`/`roadmap` over text-only `cards` or `table` slides (`>= 50%` visual body slides, `<= 3` consecutive non-visual slides). Max 1 band on `formula` slides unless both are short.
3. Before overwriting, copy the old `.pptx` into `<project>/_old_decks/` (create it).
4. Build: `python3 $SK build deck.json --audit --render`. Fix until there are **zero WARN lines** and the audit is **19/19 Grade A+** (except checks that the source material genuinely cannot support; never invent facts to pass a check, report it instead).
5. Open every `sheet_XX.png` printed by the build with read_file. Fix clipped text, empty-looking slides, squeezed figures, wrong numbers. Rebuild.
6. Copy the final `.pptx` (and the rendered `.pdf` next to it) to every other TeXPad location that held a copy of the old deck (listed in your task), after backing those up too.
7. Reply with: output paths, slide count, final grade line, and any facts or checks you could not satisfy. Keep the reply short.

If a response gets blocked by a content filter, retry with shorter chunks and plainer wording (avoid long clinical descriptions); do not stop at the first block.
