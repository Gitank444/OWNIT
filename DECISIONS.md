# Decisions

Each entry: what, why, and the alternative that was not taken.

1. **What "will break" means.** "Will break" = every request (or import) that works today would fail. "May break" = some would, or we cannot be sure. An early `raise` does not weaken a "will" (that request was failing already). An early `return`, a branch, a loop body, a `try/except` or an uncertain call does. *Alternative:* calling anything behind a guard clause "may", which would make almost every web handler "may".
2. **Start script is `start.cmd`, not a `.ps1`.** Default Windows settings block unsigned PowerShell scripts; `.cmd` works in PowerShell, cmd and by double click. *Alternative:* `start.ps1`.
3. **Readable ids for nodes** (`app/db.py::connect`, `GET /ask`). They make truth files, bugs and citations easy to read. *Alternative:* numeric ids.
4. **TypeScript 6, not 7.** `typescript-eslint` does not support 7 yet, and lint is part of the definition of done.
5. **An extra edge kind, `references`,** for a function that is used as a value (stored or passed) without being called there. Deleting the function breaks that line for certain, but whether it is ever called is only "possible". *Alternative:* treating it as a call, which gives false "will break" results.
