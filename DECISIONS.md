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
13. **The map is a tiled "land sheet", not an automatic graph layout.** ELK made a whole-project graph tiny and unreadable. Files are plots, functions are parcels inside, and lines appear for the selected part. ELK is still used for the flow and break-it pictures. *Alternative:* one big node-link graph.
14. **Work that blocks during startup is not reported** as a blocking call in async code: nobody is waiting yet. *Alternative:* reporting it as "worth checking", which would teach people to ignore the cards.
15. **Self-assessed interview:** you answer first, and only then see the points and tick what you said. The rubric is not even sent to the browser before the answer. *Alternative:* showing points and answer box together.
16. **An AI mark needs a quote that is really in the answer.** Code checks this. A mark without a real quote counts as "no". This also stops an answer (or a comment in the repo) that asks for full marks. *Alternative:* trusting the model's score.
17. **Free AI feedback may only name code that already stands in the points or the answer**, because feedback sentences have no citations. Explanations and "better answers" are lists of claims, each with its own citations.
18. **AI is on by itself only when `ANTHROPIC_API_KEY` is set.** With a sign-in made by `ant auth login`, set `OWNIT_LLM=claude`. *Alternative:* searching for sign-ins, which could start costs nobody expects.
19. **If Claude declines a request, the API may answer with a fallback model** (`fallbacks="default"`, a beta feature). *Alternative:* showing the refusal at once.
20. **The export contains no code, no project name and no file paths**, but function names can stand in questions and answers. The screen says so.
21. **An answer you just saw is no proof.** After a miss the truth is on the screen. The same question counts again only after three answers to other questions. *Alternative:* counting an immediate retry, which would reward copying.
