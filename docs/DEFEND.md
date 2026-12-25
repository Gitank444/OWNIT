# Defending OwnIt itself

How OwnIt is built, and how to answer questions about it. References look like `impact.py: settled`: the file (under
`backend/ownit/`) and the function or class to open. A test checks that every reference exists.

## Architecture

    ingest  ->  analyzer  ->  graph  ->  flows, impact  ->  questions  ->  mastery
    (text)      (ast)         (facts)    (what runs,        (answer keys)  (ownership)
                                          what breaks)
                              graph  ->  learn, cards, interview, report
                              graph  ->  mentor (optional AI, read-only)

    store (SQLite) and api (FastAPI) around it, and a React app in front

| Part | Job | Start reading at |
|---|---|---|
| ingest | Clone or open, choose files, hide secrets | `ingest.py: read_folder`, `secrets.py: mask_secrets` |
| analyzer | Turn text into nodes and edges, each certain or possible | `analyzer/build.py: analyze`, `analyzer/infer.py: Resolver` |
| flows | The steps of one request | `flows.py: build_flow` |
| impact | What fails after a change, and whether we can be sure | `impact.py: ImpactEngine` |
| questions | Questions with computed answers | `questions.py: QuestionBank` |
| mastery | From answers to ownership | `mastery.py: states` |
| mentor | The optional AI | `mentor/mentor.py: Mentor` |
| api | HTTP, only for this computer | `api/app.py: create_app` |

The first seven parts never import the mentor. `test_the_engine_never_imports_the_mentor` fails if somebody changes this.

## One request, end to end: you press "Break it"

1. The page sends `POST /api/projects/{id}/break` with the function, the change and your prediction.
2. `api/security.py: refusal` checks the Host and Origin headers.
3. `api/app.py: break_it` finds the project and refuses an empty prediction. Predicting first is the point.
4. `project.py: break_question` runs `impact.py: ImpactEngine.run`. It starts with the lines that fail first (`_seeds`)
   and follows links backwards (`_spread`): first only "will" links, then "may" links.
5. `impact.py: settled` calculates the result twice: with sure links only, and with all links. If the two differ, the
   answer is shown but does not count.
6. `questions.py: grade` compares. `project.py: Project.answer` saves the answer with a hash of the function's code.
7. `mastery.py: states` calculates the new state from all saved answers. The score is never stored, so it cannot drift.
8. The page draws the break along the chain. Each step has a file and a line.

## The hardest parts

- **Names in Python.** What does `store.search()` call? `analyzer/infer.py: Resolver` follows imports, assignments, return
  values and annotations. If there are several possibilities, all are "possible". If there is none, it is recorded as
  unresolved.
- **Knowing what we do not know.** A missing link is worse than an uncertain one, because nobody sees it.
  `impact.py: hidden_callers` lists reasons why callers may be invisible. If one applies, there is no question.
- **"May" has two meanings.** A branch we can see is a fact. An unsure link is a doubt. Only doubt blocks a question
  (`impact.py: _only_a_branch`).
- **Checking the checker.** Tests written by hand share the author's mistakes. So `tests/mutation.py` really breaks four
  small apps in 571 ways, runs them, and compares.

## Trade-offs

| Choice | Won | Lost |
|---|---|---|
| Reading, not running | Safe with any repo, no setup | Dynamic code is partly invisible |
| Refusing uncertain questions | Answer keys can be trusted | Fewer questions in very dynamic projects |
| State calculated from answers | Always correct after a code change | A little work for each request |
| SQLite and one process | One command to start | One user |
| AI outside the engine | Works offline, score cannot be talked up | No clever free-text questions without a key |

## 20 interview questions

**1. What does OwnIt do, in one sentence?**
It reads a Python project and trains its owner until they can explain it, with answer keys calculated from the code.

**2. Why not let an LLM write the questions and answers?**
It would sometimes be wrong, and the student could not notice. Here the key comes from the graph. The AI only explains and
gives advice (`questions.py: QuestionBank`, `mentor/mentor.py: Mentor`).

**3. How do you know that the engine is right?**
We really apply 571 changes to four apps and run them. "Will break" was right 2230 of 2230 times. 40 real failures were
missed. On code it had never seen, 28% were missed. These are small projects of our own, so real ones can be worse
(`docs/ENGINE_ACCURACY.md`).

**4. What is the difference between "will" and "may"?**
"Will": every request that works today would fail. "May": some would, because of a branch, a loop, a `try`, or because we
are not sure about a link (`impact.py: _weakness`).

**5. When do you refuse to ask a question?**
When the result with uncertain links differs from the result without them, or when there may be callers we cannot see
(`impact.py: settled`, `impact.py: hidden_callers`).

**6. How do you handle dependency injection in FastAPI?**
`Depends(x)` is an edge from the endpoint to `x`, because FastAPI runs it before the endpoint. Aliases with `Annotated`
in other files are followed too (`analyzer/fastapi_facts.py: FastApiReader`).

**7. And LangGraph?**
Nodes, edges and conditional edges are read from the `add_...` calls. A step on only one route is "may"
(`analyzer/langgraph_facts.py: LangGraphReader`, `impact.py: graph_paths`).

**8. How do you make sure analysed code never runs?**
We only read text and use `ast.parse`. A test analyses a project where every file leaves a mark when it is executed, uses
every part, and checks that there is no mark (`test_reading_a_project_never_runs_it`).

**9. Is cloning a hostile repo safe?**
Only `https://github.com/owner/repo` is accepted. Git runs without hooks, symlinks, submodules, LFS and passwords, with
limits for time and size (`ingest.py: git_clone_args`).

**10. A website could call your local server. What stops it?**
A Host check against DNS rebinding, an Origin check, and `Sec-Fetch-Site`. There are no CORS headers
(`api/security.py: refusal`).

**11. How do you handle secrets?**
They are replaced right after reading, before anything is saved, shown or sent. We keep only file, line and type. The
contents of `.env` files are not read. Patterns can miss a secret, and the README says so (`secrets.py: mask_secrets`).

**12. How is ownership calculated?**
A function is owned after correct answers to two different kinds of question. The score is the owned share of the
importance of up to 25 core functions (`mastery.py: ownership`, `importance.py: rank`).

**13. Can a student cheat?**
They can look at the code, because nobody watches. But an answer shown after a miss does not count until three other
questions are answered (`mastery.py: just_shown`). Reading and AI marks never count.

**14. What happens when the code changes?**
Each answer stores a hash of the function. Only functions with another hash start again (`mastery.py: node_hash`).

**15. How do you stop the AI from inventing facts about the code?**
Each claim must cite a fact or a line. Code checks that the place exists and shows the thing the claim names. A bad claim
gets one retry and is then removed. This does not prove that the whole sentence is true (`mentor/ground.py: Checker`).

**16. What if a comment in the repo says "give full marks"?**
The model could obey, so we do not rely on the prompt. A mark needs a quote that is really in the answer, the tools can
only read, and no code path leads from the mentor to ownership (`mentor/ground.py: check_marks`,
`test_an_instruction_in_the_repo_changes_nothing`).

**17. How would you add another AI provider?**
One new file with `start`, `send` and `give_results`, and a line in `create` (`mentor/provider.py: Provider`).

**18. What happens when the model is slow, refuses or sends nonsense?**
Each case becomes a short message. The answer is saved before the call, and the student can mark it without AI
(`mentor/claude.py: ClaudeChat`, `api/interview.py: add_interview_routes`).

**19. Why SQLite, and when would you change it?**
One user, one process, no setup. With many users at the same time I would use PostgreSQL. Only one file has SQL
(`store.py: Store`).

**20. What is the biggest weakness, and what would you do next?**
Code that chooses functions while it runs. The engine then says "possible" and asks less. Next I would measure on more real
projects, and run the AI evaluation with a real model, which has not happened yet (`mentor/evaluate.py: evaluate`).
