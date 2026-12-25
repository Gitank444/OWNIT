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
- [ ] 10 Hardening, docs, fresh-clone check, final review

## Next step
Milestone 10: more e2e tests, 1024 and 390 px, accessibility, performance, OwnIt on its own backend, documents, fresh clone.

## Commands
- fast tests: `cd backend; ..\.venv\Scripts\python -m pytest` ; slow: add `-m slow` (about a minute)
- types and lint: `-m mypy`, `-m ruff check .`
- This machine is short of memory (other programs run on it), so keep worker counts low.

## Blocked
Nothing.
