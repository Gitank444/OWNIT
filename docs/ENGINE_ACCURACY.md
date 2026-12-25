# How accurate is the engine?

Two different checks. Both can be repeated with one command each.

## 1. Real mutation check

For four small projects we wrote ourselves, we take every function and class, really apply each change in a
temporary copy (make it raise an error, delete it, add a required parameter), start the app in a separate process,
call every endpoint, load every file and run every script. Then we compare what really failed with what the engine
predicted from the text alone.

    cd backend
    ..\.venv\Scripts\python -m tests.mutation            (about a minute; prints every miss)
    ..\.venv\Scripts\python -m tests.mutation --write    (also updates the numbers below)

What counts as a failure: an endpoint answers with a different status code; a file does not import; a script stops
with an error; a function is left by an error. For "will break", *every* test request to that endpoint must fail.

<!-- numbers:start -->
| Change | What | Right when it says “will break” | Real failures it called “will” | Right when it says “will” or “may” | Real failures it called “will” or “may” |
|---|---|---|---|---|---|
| crash | endpoint | 100.0% (293/293) | 69.9% (293/419) | 96.7% (415/429) | 99.0% (415/419) |
| crash | file | 100.0% (59/59) | 100.0% (59/59) | 100.0% (59/59) | 100.0% (59/59) |
| crash | function | 100.0% (127/127) | 49.2% (127/258) | 88.1% (245/278) | 95.0% (245/258) |
| crash | script | 100.0% (23/23) | 56.1% (23/41) | 90.5% (38/42) | 92.7% (38/41) |
| delete | endpoint | 100.0% (796/796) | 88.7% (796/897) | 98.0% (896/914) | 99.9% (896/897) |
| delete | file | 100.0% (300/300) | 94.9% (300/316) | 100.0% (316/316) | 100.0% (316/316) |
| delete | function | 100.0% (93/93) | 54.7% (93/170) | 78.8% (164/208) | 96.5% (164/170) |
| delete | script | 100.0% (37/37) | 72.5% (37/51) | 92.6% (50/54) | 98.0% (50/51) |
| signature | endpoint | 100.0% (294/294) | 71.5% (294/411) | 96.9% (409/422) | 99.5% (409/411) |
| signature | file | 100.0% (59/59) | 100.0% (59/59) | 100.0% (59/59) | 100.0% (59/59) |
| signature | function | 100.0% (127/127) | 50.4% (127/252) | 88.4% (244/276) | 96.8% (244/252) |
| signature | script | 100.0% (22/22) | 56.4% (22/39) | 90.2% (37/41) | 94.9% (37/39) |
| **all** | **all** | **100.0% (2230/2230)** | **75.0% (2230/2972)** | **94.6% (2932/3098)** | **98.7% (2932/2972)** |

571 changes were applied and run.

- False “will break”: **0**
- Real failures the engine did not mention at all: **40**
- Of those, without a warning that the list may be incomplete: **0**
- Real failures it only called “may break”: **702**
- Endpoints that still answered but with a different result: 50, of which 13 were flagged as “will” or “may”
<!-- numbers:end -->

### Read these numbers with care

- Three projects (`crud_app`, `demo_rag`, `tricky`) were used while building the engine, so good results there are expected.
- `holdout` was written afterwards, in a different style, and committed before the engine saw it. **Its first,
  untouched run is the fairest number we have:** “will break” was right 668 out of 668 times (100%), but only 72%
  (859 of 1199) of the real failures were mentioned. We then fixed the general causes we found (dependencies written
  as `Annotated` aliases in another file, registries built by a comprehension, wrappers added by decorators, functions
  given to `sorted(key=...)`, properties on objects of unknown type), and two bugs in the check itself that had
  counted some correct silence as misses. So `holdout` is no longer unseen code.
- Expect real projects to look more like that first run: “will” can be trusted, the list can be incomplete. When the
  engine knows it may be missing callers, it says so in the app, and it never asks a question about that case.

### Known misses, and why

- **Calls Python makes by itself**: `a < b` calls `__lt__`, `len(x)` calls `__len__`. The engine does not follow
  them. It shows the warning “Python calls it in ways that are not visible as a call”.
- **An override is deleted and the parent's version then fails.** The callers are reported as “may break”, but the
  parent method itself is not listed.
- **HTTP middleware** that only passes on an error from the endpoint is not listed as broken. The check counts these
  separately and leaves them out of the table.
- **A different answer without an error.** The scenarios are about errors. A changed result that still returns 200
  is only noticed when the same path may also fail (see the last line of the numbers).

### Why so many real failures are only “may break”

This is on purpose. “Will break” means that every request that works today would fail. A line in a loop, a branch, a
`try`, or after an early `return` could be skipped by some request, so the engine says “may”, even when our few test
requests all failed. Graph steps on only one route of a LangGraph are treated the same way.

### How the special cases are treated

| Case | Treatment |
|---|---|
| Unknown decorator on a function | It may catch errors or change arguments, so callers are “may” |
| `functools.wraps`, `lru_cache`, `property`, FastAPI routes, Pydantic validators | Errors pass through, so they do not weaken a “will” |
| `Depends` | Runs before the endpoint. A crash or a new parameter there breaks the endpoint |
| Overridden methods | A call on a base type links to every version as “possible” |
| `__all__` and star imports | `from m import *` fails to load only when `__all__` lists the missing name; other uses fail when they run |
| `import x; x.f()` or an import inside a function | Fails only when that line runs |
| `if TYPE_CHECKING:` imports | Ignored, they never run |
| Annotations | Run when the function is defined, unless the file uses `from __future__ import annotations` |
| `async` function not awaited, generator not read | Its body may never run, so “may” |
| Startup code (`lifespan`, `on_event`) | A sure failure there stops every endpoint |
| Tests | Listed as affected, marked as tests, never used in questions |
| Route handler deleted | The route is gone (404). If you only rename it, the route keeps working |

## 2. Real public repositories

Static analysis only. Their code was downloaded and read, never run.

    cd backend
    ..\.venv\Scripts\python -m tests.real_repos

| Shape | Repo | Python files | Nodes | Edges | Endpoints | Entry points | Calls | Unresolved calls | Certain, of calls that may be project code | Files that do not parse | Download | Analysis | Impact runs |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FastAPI app | fastapi/full-stack-fastapi-template | 43 | 278 | 1655 | 23 | 29 | 898 | 0% | 98% | 0 | 4s | 0.7s | 244 |
| FastAPI, layered | nsidnev/fastapi-realworld-example-app | 95 | 425 | 3530 | 19 | 19 | 922 | 1% | 97% | 0 | 4s | 0.9s | 386 |
| LangGraph agent | langchain-ai/react-agent | 12 | 43 | 116 | 0 | 1 | 51 | 0% | 100% | 0 | 3s | 0.0s | 19 |
| RAG, Streamlit | alejandro-ao/ask-multiple-pdfs | 2 | 13 | 44 | 0 | 1 | 31 | 3% | 86% | 0 | 2s | 0.0s | 18 |
| Plain library and scripts | karpathy/minGPT | 9 | 90 | 415 | 0 | 3 | 456 | 7% | 61% | 0 | 2s | 0.2s | 154 |
| Agent product | assafelovic/gpt-researcher | 469 | 3553 | 14304 | 17 | 55 | 13383 | 6% | 67% | 0 | 15s | 9.5s | 2594 |
| Large | fastapi/fastapi | 1246 | 9167 | 46240 | 0 | 47 | 25220 | 2% | 90% | 0 | 33s | 27.1s | 2823 |

“Certain” is the share of links that resolve to exactly one definition, out of all calls that may be project code
(certain + possible + unresolved).

Read by hand: the login and article flows of `fastapi-realworld-example-app`, the login flow of
`full-stack-fastapi-template`, the agent loop of `react-agent`, and `ask-multiple-pdfs`. They matched the source.
Reading them also exposed real bugs, now fixed and covered by tests: Python 3.14's `except A, B:` syntax, a local
`alembic/` folder hiding the installed package, a graph or app passed to a helper function, and `torch.nn.Embedding`
being mistaken for a RAG step.

Limits seen here: analysing the source of FastAPI itself finds no endpoints, because there `fastapi` is project code and
not an outside package.
