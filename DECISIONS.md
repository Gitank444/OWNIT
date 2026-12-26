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
13. *(Replaced by 22 to 25.)* **The map is a tiled "land sheet", not an automatic graph layout.** ELK made a whole-project graph tiny and unreadable. Files are plots, functions are parcels inside, and lines appear for the selected part. ELK is still used for the flow and break-it pictures. *Alternative:* one big node-link graph.
14. **Work that blocks during startup is not reported** as a blocking call in async code: nobody is waiting yet. *Alternative:* reporting it as "worth checking", which would teach people to ignore the cards.
15. **Self-assessed interview:** you answer first, and only then see the points and tick what you said. The rubric is not even sent to the browser before the answer. *Alternative:* showing points and answer box together.
16. **An AI mark needs a quote that is really in the answer.** Code checks this. A mark without a real quote counts as "no". This also stops an answer (or a comment in the repo) that asks for full marks. *Alternative:* trusting the model's score.
17. **Free AI feedback may only name code that already stands in the points or the answer**, because feedback sentences have no citations. Explanations and "better answers" are lists of claims, each with its own citations.
18. **AI is on by itself only when `ANTHROPIC_API_KEY` is set.** With a sign-in made by `ant auth login`, set `OWNIT_LLM=claude`. *Alternative:* searching for sign-ins, which could start costs nobody expects.
19. **If Claude declines a request, the API may answer with a fallback model** (`fallbacks="default"`, a beta feature). *Alternative:* showing the refusal at once.
20. **The export contains no code, no project name and no file paths**, but function names can stand in questions and answers. The screen says so.
21. **An answer you just saw is no proof.** After a miss the truth is on the screen. The same question counts again only after three answers to other questions. *Alternative:* counting an immediate retry, which would reward copying.

## UI redesign

22. **Our own small layout and line router, instead of ELK and React Flow nodes.** Islands are packed by the weight of their folders, and lines run only in the gaps, so they never cross a file. React Flow only moves and zooms the view. `elkjs` and `motion` are removed. *Alternative:* ELK, which put lines behind boxes and wasted the canvas.
23. **Order and colour of the islands depend only on the code**, never on progress or window size. A click does not move the map. There are six colours; from the seventh folder on they repeat, so every island also shows its name.
24. **Too much for the screen means less detail, not smaller text.** Small folders fold into islets, and files into "5 more files". Text on the map starts at 12 px or more.
25. **Phones get another drawing.** The map becomes one column, and "Watch" and "Break it" show the way from top to bottom. *Alternative:* a tiny map.
26. **Yellow only for the one next action, red only for failures.** The line under the current screen in the menu is therefore dark, not yellow as in the reference picture.
27. **Four new read-only API fields:** `steps` and `stops` per start point, `watch` (the request to show first), `dependents` per breakable function, `files` per lesson. The first request is the one with the most own files, where more than 40 steps count against it. Scoring, questions and analysis are unchanged.
28. **Before the prediction the drawing marks only the broken function and your own guesses.** Neither the layout nor the camera reacts to the answer.
29. **"Find it" questions show the whole map**, because the right island would be the answer.
30. **The map on the start page is the real map of the demo**, saved as a file. A test compares it with a fresh analysis. The colouring there shows the idea, not progress.
31. **Two open font packages** (Figtree and Bricolage Grotesque) are served locally and replace Barlow. No other package was added.
32. **A project that is too small for questions says "no score"**, not 0%.
33. **The app was not rebuilt in place at the end**, because an older OwnIt was still running from this folder. `start.cmd --rebuild` was tested in a fresh copy.

## Large projects

34. **An analysis can be cancelled, and stops by itself after 120 seconds.** The long loops call `checkpoint()` (`ownit/stop.py`), and nothing is saved after a stop. *Alternative:* a separate process that can be killed, which needs more memory and a copy of the whole graph.
35. **Keys in test files are a quiet note, not a red warning**, because they are nearly always made up. They are still listed, and still hidden.

## Clearer maps

36. **A box with several broken parts shows one real name and a count** ("POST /ask +1"), not "2 start points". The table beside the map has all names.
37. **"Break it" draws one line to each broken place:** the one on which the break arrives first. The way to the start point chosen in the table is thick. *Alternative:* every link, which covered the map in red. The numbers and the reasons are unchanged.
38. **Lines prefer open water to running along a file**, because a line close to a box looks connected to it. A dot shows where a line starts.
39. **On a phone the order is: next step, a real secret if there is one, the map, then the lists.** A button skips the map.

## Public website

40. **A public mode in the same app, off by default.** It closes folders, AI help and the pages that show something for everybody. *Alternative:* a second app, which would fall behind.
41. **A visitor is a random cookie, without an account.** The database holds only its hash. A project of somebody else looks the same as one that does not exist. *Alternative:* logins, which need passwords, mail and a privacy policy.
42. **Each visitor has a copy of a project,** even when two open the same one. Projects are small (under 0.5 MB), and separate copies cannot mix up answers.
43. **One analysis at a time, with a short queue.** The demo does not wait. Limits are for each browser and for all together, not for each internet address, because we cannot be sure which address is the real one behind a host.
44. **The patterns that find secrets may start only at the start of a word or have a limited length.** Before, one line of 400,000 letters could block the server for minutes, at home too. The results are the same on 6,000 real files.
45. **Render's free plan, not Hugging Face,** because Docker apps there need a paid plan.
