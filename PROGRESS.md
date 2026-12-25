# Progress

Read this first when resuming. The full brief is the user's request (OwnIt v1); the milestones are listed below.

- [x] 1 Skeleton (start.cmd, dev.cmd, pytest/mypy/ruff, vitest/eslint/tsc)
- [x] 2 Fixtures (`fixtures/crud_app`, `demo_rag`, `tricky`, `probes.json`) and hand-written truth (`backend/tests/truth/`). All fixtures were run for real and every probe returns 2xx.
- [x] 3 Ingest and analyser (matches hand-written truth for all fixtures)
- [ ] 4 Impact and flows, mutation check, real repos
- [ ] 5 Questions and mastery
- [ ] 6 Thin full journey
- [ ] 7 Flow player, full map, visual design
- [ ] 8 Learn packs, cards, report
- [ ] 9 Mentor and interview
- [ ] 10 Hardening, docs, fresh-clone check, final review

## Next step
Write `backend/ownit/impact.py` and `flows.py`, then the mutation check (`backend/scripts/mutation_check.py`).

## Blocked
Nothing.
