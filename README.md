# OwnIt

OwnIt reads a Python project and trains you until you can defend it in an interview. You see your code as a map, watch
a request travel through it, predict what breaks, learn the techniques you used, and practise a mock interview.

The important part: **OwnIt knows the right answer.** The answers to the core questions are computed from your code, not
written by an AI. You predict first. Then you see the truth, the reason, and the file and line.

## Start it (Windows)

You need [Python 3.12](https://www.python.org/downloads/), [Node.js 22 or newer](https://nodejs.org/) and
[Git](https://git-scm.com/).

    start.cmd

In PowerShell, type `.\start.cmd`. The first start installs packages and builds the web app. This takes a few minutes and
needs the internet. Then OwnIt opens at http://127.0.0.1:8321. Press Ctrl+C in the window to stop it.

First thing to try: **Try the demo project**. Or paste a public GitHub link or the path of a folder.

| Command | What it does |
|---|---|
| `start.cmd --no-browser` | Starts without opening a tab |
| `start.cmd --rebuild` | Installs and builds everything again, for example after an update |
| `dev.cmd` | For working on OwnIt: hot reload at http://127.0.0.1:5173. Run `start.cmd` once before |

If the port is in use, choose another one: `set OWNIT_PORT=8400` (PowerShell: `$env:OWNIT_PORT=8400`).

An analysis stops after 120 seconds, not counting the download. For a very large project, open one smaller folder, or allow
more time with `OWNIT_ANALYSIS_SECONDS`.

Your progress is in the `data` folder. Delete the folder to start from zero.

## The screens

Your project is an atlas. Each folder is an island with its own colour, and each file is a province on it. A pale province
is not proven yet. A province in full colour with a check mark is yours. The bar at the top shows the same colours, so you
see where you are strong. There is a light and a dark theme.

![The map, half owned, in both themes](docs/screens/half-owned.jpg)

- **Map**: choose a file to see its links and functions. Choose it again to go inside. The list shows the same content.
- **Watch a request**: every step from the endpoint to the answer, drawn on your map. Long ones are split into parts.
- **Break it**: choose a function, predict what fails, then watch the break spread over the map.
- **Practice**: five computed questions, with the part of the map they are about. Missed ones come back in another form.
- **Learn**: a path through the techniques your project uses, with the place in your code.
- **Interview**: eight questions on your project. You compare your answer with the points of a strong one.
- **Report**: what you own, what is weak, choices you may have to defend. You can save it as Markdown or print it.

**Ownership** goes up only through correct answers to computed questions. A function is yours after correct answers to two
different kinds of question. When its code changes, it starts again. Looking, reading and AI marks never count.

## Put it online

OwnIt has a public mode, in which each visitor has their own projects and folders stay closed. See
[docs/DEPLOY.md](docs/DEPLOY.md). Never put the normal mode online: it can open every folder of the computer.

## AI help is optional

Everything above works without AI. With a Claude sign-in you can also ask questions about your code and get feedback on
interview answers.

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart

With `ANTHROPIC_API_KEY`, AI help is on at the next start. With `ant auth login`, also set `OWNIT_LLM=claude`.
`OWNIT_LLM=off` turns it off.

- You pay for the calls. OwnIt stops at 200,000 tokens per session (`OWNIT_SESSION_TOKENS`). Token use is shown.
- OwnIt asks once per project before any code is sent. Secrets it finds are hidden first.
- Text by the AI always has the label "AI explanation". A claim about your code is shown only if the place it cites exists
  and shows the thing it names. That does not prove that the whole sentence is true.
- The default model is `claude-opus-5-6` (`OWNIT_MODEL`). Anthropic keeps data for this model for 30 days.
- The start page links to a list of all AI calls: what was looked up, what was removed, tokens and time.

`python -m ownit.mentor.evaluate` (in `backend`, with the `.venv` Python) compares AI grades with 15 prepared answers. It
shows the number of calls and asks before it spends anything. **We have not run it with a real model yet**, so the
quality of AI grading is not measured.

## How the engine works

1. **Read.** A shallow Git clone or a folder. Only text is read. Your code is never run, imported or installed.
2. **Analyse.** Python's own `ast` module gives functions, classes, imports and calls. OwnIt links them, and understands
   FastAPI routes and dependencies, LangGraph graphs, settings, and common AI libraries. A link is *certain* or *possible*.
3. **Trace.** A change is followed backwards through the links: "will break" or "may break".
4. **Ask.** Questions are built from the result. If a link we are not sure about could change the answer, the question is
   not asked.

In 571 real changes to our four test projects, "will break" was right 2230 out of 2230 times, and 40 real failures were
not mentioned. On code the engine had never seen, it missed more: 28% of the real failures. See
[docs/ENGINE_ACCURACY.md](docs/ENGINE_ACCURACY.md).

## Limits

- Only Python is analysed. Other files are listed as "not analysed".
- Python can hide calls (`getattr`, plugins, magic methods). OwnIt says when a list may be incomplete.
- Errors are predicted, not wrong results. A function that quietly returns a wrong value is not noticed.
- Public GitHub repositories only. Very large projects are cut, and OwnIt tells you.
- Finding secrets works by patterns. It can miss some.
- One user, on this computer. The server listens on 127.0.0.1 only.

## Not in this version: next steps

- Running your code or installing its packages
- Links to deployed sites, private repositories, logins, hosting, payments, dashboards for teachers
- Training an own model
- JavaScript and TypeScript, voice, leaderboards, streaks

## Working on OwnIt

    .venv\Scripts\python -m pip install -r backend\requirements-dev.txt
    cd backend
    ..\.venv\Scripts\python -m pytest              fast tests
    ..\.venv\Scripts\python -m pytest -m slow      real mutation check, about a minute
    ..\.venv\Scripts\python -m mypy
    ..\.venv\Scripts\python -m ruff check .
    cd ..\frontend
    npm test
    npm run lint
    npx playwright install chromium
    npm run e2e                                     browser tests, one of them needs the internet

More: [DECISIONS.md](DECISIONS.md), [docs/DEFEND.md](docs/DEFEND.md).
