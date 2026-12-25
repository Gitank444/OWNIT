# Decisions

Each entry: what, why, and the alternative that was not taken.

1. **What "will break" means.** "Will break" = every request (or import) that works today would fail. "May break" = some would, or we cannot be sure. An early `raise` does not weaken a "will" (that request was failing already). An early `return`, a branch, a loop body, a `try/except` or an uncertain call does. *Alternative:* calling anything behind a guard clause "may", which would make almost every web handler "may".
2. **Start script is `start.cmd`, not a `.ps1`.** Default Windows settings block unsigned PowerShell scripts; `.cmd` works in PowerShell, cmd and by double click. *Alternative:* `start.ps1`.
3. **Readable ids for nodes** (`app/db.py::connect`, `GET /ask`). They make truth files, bugs and citations easy to read. *Alternative:* numeric ids.
4. **TypeScript 6, not 7.** `typescript-eslint` does not support 7 yet, and lint is part of the definition of done.
5. **An extra edge kind, `references`,** for a function that is used as a value (stored or passed) without being called there. Deleting the function breaks that line for certain, but whether it is ever called is only "possible". *Alternative:* treating it as a call, which gives false "will break" results.
6. **A fourth, held-out fixture** (`fixtures/holdout`), committed before the engine saw it. The brief asks for three; numbers from fixtures the engine was tuned on say little. It found real bugs.
7. **The mutation check runs many changes per process** (36), because starting Python with langgraph is the slow part. Compared with one process per change: 377 of 377 observations identical. `--isolated` keeps the slow mode available.
8. **"May break" has two causes that are kept apart**: a branch or loop we can see (a fact), and doubt about a link. Questions accept the first ("can fail") and are never asked when there is any of the second.
9. **`except A, B:` (Python 3.14) is rewritten in memory** so that our 3.12 parser can read newer repos. *Alternative:* reporting those files as broken, which lost whole apps.
10. **Core functions are only those that can be proven** (at least two kinds of question exist). Otherwise 100% would be impossible and the score would be unfair. *Alternative:* list all important functions and leave some stuck at "Practised".
11. **Crash questions are not asked about the endpoint's own function**, because the answer is in the question.
12. **"Delete" questions have an option "None. The error only comes later"**, because knowing when an error appears is half of understanding imports.
