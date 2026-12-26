# Progress

Read this first when resuming. The full brief is the user's request (OwnIt v1); the milestones are listed below.

- [x] 1 Skeleton (start.cmd, dev.cmd, pytest/mypy/ruff, vitest/eslint/tsc)
- [x] 2 Fixtures (`fixtures/crud_app`, `demo_rag`, `tricky`, `probes.json`) and hand-written truth (`backend/tests/truth/`). All fixtures were run for real and every probe returns 2xx.
- [x] 3 Ingest and analyser (matches hand-written truth for all fixtures)
- [x] 4 Impact and flows. Mutation check: 571 real changes, 0 false "will", 0 silent misses; 7 real repos read (docs/ENGINE_ACCURACY.md)
- [x] 5 Questions and mastery. Keys checked against hand-written truth (fast tests) and against really mutated apps (`pytest -m slow`)
- [x] 6 Thin full journey
- [x] 7 Flow player, full map, visual design
- [x] 8 Learn packs, cards, report
- [x] 9 Mentor and interview. Tested with a fake provider and a fake SDK client only; no billed call was ever made
- [x] 10 Hardening, docs, fresh-clone check, final review

## UI redesign (branch `ui-redesign`, brief: OWNIT_UI_PROMPT.md)
- [x] 1 Tokens, fonts, icons, header, states (`styles.css`, `lib/palette.ts`, `components/ui.tsx`, `Icon.tsx`)
- [x] 2 Atlas map (`lib/mapModel.ts` what is drawn, `lib/atlas.ts` where, `lib/routes.ts` lines, `components/Atlas.tsx`)
- [x] 3 Break it and Watch a request on the map (`lib/chapters.ts` splits long requests)
- [x] 4 Practice with the "Owned" moment and a real end screen
- [x] 5 Start, Learn, Interview, Report
- [x] 6 Phone, 1024 px, empty and error states, dark theme
- [x] 7 Full check, pictures in `docs/screens`, UI_MORNING.md

Steps 1 to 6 depend on each other and were committed together, not one by one.
Pictures of all screens: `node e2e/shots.mjs <address> <folder> [filter] [sizes] [project id]` in `frontend`.

## Next step
The redesign is complete. See UI_MORNING.md. v1 is complete. See MORNING.md for what is weak, and README.md for ideas after v1.

## Last full check (26 December 2026)
After the fixes for large projects (Cancel, time limit, start page messages, keys in tests): 360 fast backend tests, 3 slow tests, 37 frontend tests, 21 browser tests (2 of them for the public website), types and lint, all passed.
A fresh clone in a folder with a space was installed with `start.cmd` and
served the demo. `dev.cmd` was tried on port 8392.

## Commands
- fast tests: `cd backend; ..\.venv\Scripts\python -m pytest` ; slow: add `-m slow` (about a minute)
- types and lint: `-m mypy`, `-m ruff check .`
- This machine is short of memory (other programs run on it), so keep worker counts low.

## Blocked
Nothing.
