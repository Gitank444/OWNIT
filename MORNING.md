# Good morning

OwnIt v1 works. Everything is committed on this computer. Nothing was pushed or published, and no paid AI call was made.

## Start

    cd C:\Users\Gitank\explainer
    .\start.cmd

It opens http://127.0.0.1:8321. Keep the window open. Closing it stops OwnIt. Your progress is saved.

## Try this first

1. **Try the demo project**, then **Watch a request** with `POST /ask`.
2. **Break it**: choose `retrieve` and predict. This is the heart of the app.
3. Then open your own project with a GitHub link or a folder path.

## What works

Map, Watch a request, Break it, Practice, Learn (11 lessons), Interview and Report, all without an AI key. Only
downloading a repo needs the internet.

## How right is it?

| Check | Result |
|---|---|
| "Will break", 571 real changes in four small test projects | right 2230 of 2230 times |
| Real failures it did not mention there | 40 of 2972. The app warned each time that the list may be incomplete |
| Real failures it did not mention in a project it had never seen | 28% |

So trust "will break", and expect real projects to have gaps. Details: `docs/ENGINE_ACCURACY.md`.

## Not finished or weak

- **AI was never tested with a real model.** Explanations, feedback and follow-up questions were tested with a fake one.
  To measure the grading: `python -m ownit.mentor.evaluate` (see README). It asks before it spends money.
- The check of AI claims proves that the cited place exists and shows the named code. It cannot prove the whole sentence.
- Long requests are hard to follow. In OwnIt's own code, one has 160 steps.
- On a phone the lists replace the pictures for requests and breaks.
- On this laptop, memory was almost full while `llama-server` was running. OwnIt and its tests were then very slow.

## Decisions to check (all in DECISIONS.md)

- **21:** an answer you just saw does not count until you answer three other questions. Too strict?
- **10:** the score uses at most 25 important functions, and only those we can ask about safely.
- **16:** the AI gives credit only with a real quote from the answer.
- **18:** AI turns on by itself only when `ANTHROPIC_API_KEY` is set.
- **19:** if Claude declines, another Claude model may answer.
