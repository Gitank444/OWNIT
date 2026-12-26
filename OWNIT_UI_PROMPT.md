# Redesign OwnIt's interface

You are the lead product designer and frontend engineer for OwnIt, the working app in this folder. The engine is good and tested. The interface works, but it is grey, flat and empty, and I am not happy with it. Make it colourful, attractive and enjoyable to use, without breaking anything that works.

I may be asleep, so don't stop to ask me questions. Pick the simplest option that fits this brief, record it in `DECISIONS.md`, and continue until the "Definition of done" at the end is met.

## 1. Before you write code

1. Read `README.md`, `DECISIONS.md` and `MORNING.md`, then all of `frontend/src`.
2. Open `design/ui-reference.html` in a browser through Playwright. Look at the Map and the Break it view, in light and dark. **This is the look I want.** Match its colour, type, shapes and mood. It is a static sketch with made-up progress, so don't copy its code or its fixed positions.
3. Start the app on a spare port with an empty data folder (`OWNIT_PORT`, `OWNIT_DATA_DIR`), never with my `data` folder. Take "before" screenshots with `frontend/e2e/shots.mjs` and look at every one.
4. Create a branch called `ui-redesign`.

`OWNIT_V1_PROMPT.md` is the original brief. Its three principles still hold:
- Ownership is proven by correct answers, never by viewing.
- Computed facts and AI text never look alike.
- The app says "I can't tell" instead of guessing.

Its visual section is replaced by this document. The rule against coins, badges, XP and streaks stays.

## 2. The idea: your project is an atlas you conquer

Today every box on a fresh map has the same grey fill, so a new user sees no colour at all until they have earned it. Change that:

- The canvas is the **sea**. Each folder is an **island** with its own colour, an uneven coastline and shallow water around it. Files are provinces on the island. Functions appear when a province is opened.
- A new project is already colourful, in pale tints. Proving code turns a province from pale to **full, strong colour** with a check mark. The difference between 0% and 100% must be obvious from across a room.
- The ownership meter in the header is made of the same island colours, so progress shows *where* you are strong, not only how much.
- Break it and Watch a request happen **on this same map**, not on a separate small diagram. The user learns one picture of their project and keeps it.

### Colour has one job per screen

| Where | What colour means |
|---|---|
| Map, Practice, Learn, Report | Hue = which island. Strength of fill = how well it is proven |
| Break it, result | Islands turn neutral grey. Only red (fails) and its lighter dashed version (may fail) have colour |
| Watch a request | Islands stay pale. Only the current path is strong |
| Everywhere | Yellow = the one next action. Never use it for anything else |

Red is only for failure and real errors. An empty state or a "no questions here" message is not an error and must not be red.

### Starting palette

I checked the contrast of these pairs. White on each light "full" colour and dark ink on each dark "full" colour is at least 4.5:1, and ink on every light tint is above 12:1. Check any pair you add.

| Island | Light: full / tint | Dark: full / tint |
|---|---|---|
| Teal | `#0B7F78` / `#CDF1EB` | `#4FD6C6` / `#12433F` |
| Blue | `#2563D9` / `#DCE7FF` | `#7FA8FF` / `#1D3260` |
| Orange | `#B8500B` / `#FFE3CC` | `#FFA866` / `#4E2E14` |
| Violet | `#6D4AE0` / `#E8E1FF` | `#B39DFF` / `#33285F` |
| Pink | `#C2357A` / `#FFDDEB` | `#FF8FBE` / `#51223B` |
| Moss | `#5B7413` / `#E8F2C4` | `#BEDB5A` / `#36401A` |

Sea `#CBE7F5` / dark `#0B1B38`. Ink `#15203B` / `#EEF3FF`. Muted text `#51607F` / `#A9B7D6`. Yellow `#FFC629` with ink text, in both themes. Red `#D7263D` / `#FF7C88`. The reference file has the rest.

- The same folder always gets the same colour, on every screen and after a restart. Neighbouring islands get different colours. With more than six folders, reuse colours far apart.
- Some of these colours look alike to colour-blind people. So colour is never the only signal: islands always show their name, and states always differ by pattern, outline and icon too.
- "From your code" and "AI explanation" keep two clearly different treatments that don't use island colours.

### Type and shape

- Headings: Bricolage Grotesque. Text: Figtree. Code only: the current mono font or JetBrains Mono. All exist as `@fontsource` packages. Don't load fonts, scripts or images from a CDN: the app works offline and its security policy blocks them.
- File and folder names on the map use the text font, not the mono font. They read better at small sizes.
- Rounded provinces, organic coasts, solid flat colour. No gradients, glass, glows, floating blobs, emoji as icons, or rows of identical cards.
- Draw one small, consistent icon set as SVG for the seven screens and the states.
- Decoration such as waves stays quiet, never sits behind text, and is hidden from screen readers.

## 3. Problems I found by testing: fix all of them

I tested the final v1 commit. All 291 backend, 13 frontend and 10 browser tests passed, and bad links, secrets, cross-site requests and three real projects behaved correctly. These are the problems.

**Wrong or misleading**
1. **The request player starts on the wrong side.** In `frontend/src/components/Canvas.tsx`, `drawPlaces` marks every endpoint as `last`, which is right for Break it but wrong for Watch a request. On `nsidnev/fastapi-realworld-example-app`, `POST /api/users/login` opened with 13 of 16 boxes to the *left* of the start and 9 off-screen. A request must start at a clear beginning and move forward.
2. **The first suggestion shows the most boring path.** "Watch a request" opens the first endpoint in the list, `GET /health` in the demo, which has only two boxes. Open the most instructive request by default: one that passes through many of the project's own files, without being so long that nobody can follow it.
3. **Lines on the map pass behind other files.** They are straight lines from centre to centre. A line from `store.py` disappears behind `embeddings.py` and seems to come out of it, which tells the user something false. A line must never look as if it starts or ends at the wrong place.
4. **Too many lines.** The same real project draws 146 lines and OwnIt's own backend draws 177, which is an unreadable tangle. By default show only calm, bundled routes between islands. Show a file's own lines when it is selected, hovered or focused, and fade the rest.
5. **The zoom buttons cover boxes** on the map and in the small Practice picture.
6. "1 more folders" is wrong grammar (`frontend/src/lib/mapModel.ts`).
7. A path to a file, not a folder, says "That folder does not exist". Say that it is a file and ask for its folder.

**Hard to read or empty**
8. Text on a real project's map is about 10.5 px, about 10 px in the request player, and 8 px on a phone. Target at least 12 px at the default zoom. Show less at first and let people zoom in, instead of shrinking everything.
9. Break it and Watch a request use a thin strip of a large empty canvas.
10. Code in the side panels is cut off at the right on most lines. Give code more room, or wrap it in a way that stays readable.
11. Practice results, the Interview start, Break it's chooser and "page not found" are a few lines of text on an empty grey page.
12. The 5-question Practice session ends with plain text such as "0 of 5 correct". It doesn't show which questions were missed, what changed on the map, or what to do about it.
13. Report shows progress as a number and two long lists. The map, which is the whole point, is missing from it.

**On a phone (390 px)**
14. The ownership score disappears completely.
15. The menu takes two rows, and the header is 135 px high.
16. Watch a request and Break it lose their picture. Break it still shows a legend for a drawing that isn't there. Give phones a real visual: a vertical, step-by-step path works better than a tiny map.

## 4. Screen by screen

Keep the seven screens and their addresses. For each one, decide the single most important thing and make it clearly the largest.

- **Start:** show the idea in three seconds. A real, colourful sample map that inks itself once as the page opens, the link field, and the demo as an equally easy choice. "Your maps" shows each project as a small picture of its own map with its real progress, not as a text row.
- **Loading:** the analysis is short, but show it with real steps. Islands may appear as the real data arrives. Never fake progress or add waiting time.
- **Map:** the hero of the app, filling the screen. The side panel leads with one yellow next step chosen from real progress, then the islands with their progress, then requests to watch. Move "How your score works" and "What OwnIt could not see" behind a clear link, but show a possible secret in the code prominently.
- **Watch a request:** the path is drawn across the map and the view follows it smoothly. The current code is beside it, with the calling line marked. Long requests (one in OwnIt's own backend has 160 steps) are grouped into a few chapters by file or stage, so the user can skip or open them. Show where the request leaves the project: database, model, other server.
- **Break it:** this is the signature moment, so give it the most care. Choosing: pick a function on the map or from a short list that says why each one is interesting. Predicting: tap the endpoints you think will fail, shown as real objects and not as a plain checkbox list. Reveal: the break spreads step by step from the function to the endpoints, then your prediction is compared with the truth. A correct prediction must feel great, and a wrong one must feel like learning, not punishment. Never let the drawing give away the answer before the user commits.
- **Practice:** one question at a time, large, with the related part of the map beside it. Show progress through the five questions and give immediate, clear feedback. The final screen shows what changed on the map, lists missed questions with their reasons, and offers one next step.
- **Learn:** a visible path through the concepts in order, not a plain list. Show which ones the project uses, where, and use the colour of the island where each is used. Explain with small diagrams where they help: a RAG pipeline, a LangGraph loop, a request and response. Diagrams must be correct.
- **Interview:** calm and focused, with fewer things on the screen than anywhere else. It should feel like sitting in front of an interviewer. Show the stage of the interview and the result as strengths and gaps.
- **Report:** starts with the user's own map at its current state, then strong areas, weak areas, choices they may have to defend, and next steps. It should look good enough to show someone. Keep the Markdown download, and make the page print cleanly.

## 5. Motion

- Motion explains something: a province filling when it is owned, a break spreading, a request travelling. Nothing loops or moves while the user is reading.
- The strongest moment is a province becoming Owned. The colour floods in from one side, the check mark lands, and the meter grows. It plays once, takes under a second, and never blocks the next action.
- Everything works with "reduce motion": the same information, without movement.

## 6. Rules

- **Frontend only.** Don't change the analyser, impact, flows, questions, mastery or scoring logic. You may add small read-only fields to API views if a screen really needs them, with tests. Problem 7 needs a small change in the error message.
- Never invent data for the design. Every number, state and line comes from the API.
- Keep the interface text in simple English and short sentences.
- Keep the list view, full keyboard use, visible focus, screen-reader names, both themes, and saved theme choice.
- Keep it fast. On this laptop the map is ready in under 0.3 s and zooms at 60 frames per second, even with 40 boxes and 177 lines. Coastlines must not make that worse.
- Coastlines are drawn from the real layout and stay the same between visits. Provinces must not overlap the coast or each other for any project, including one file, one folder, 40 boxes, very long names, and no folders.
- Use design tokens for all colours, type sizes and spacing. No loose colour values in components. Delete the styles and code you replace.
- Add no UI kit. New packages only if they clearly save work, recorded in `DECISIONS.md`.
- Don't push, deploy, publish or make billed AI calls. Don't touch the `data` folder.
- Update tests when a label or layout really changed, but never weaken what they check. Add tests for problems 1, 2 and 7.

## 7. Order of work

Commit after each step, with tests passing. Keep a short "UI redesign" section in `PROGRESS.md`, so a new session can continue from it.

1. Tokens, fonts, icons, header with the coloured meter, buttons, panels and states
2. The atlas map: islands, provinces, routes, zoom levels, selection. *Compare it with the reference in both themes before you continue*
3. Break it on the map, then Watch a request on the map
4. Practice, with the "Owned" moment
5. Start, Learn, Interview, Report
6. Phone and small-laptop layouts, empty and error states, dark theme polish
7. Full check, screenshots, documents

If you run out of room, cut from the bottom of section 4: print styling, then the drawn project thumbnails on Start, then the extra Learn diagrams. Never cut problems 1 to 5, accessibility or the Break it moment.

## 8. How to check your work

Passing tests don't prove that it looks good. After each step:

1. Take screenshots at 1440, 1024 and 390 px, in both themes. Check with the demo **at 0%, about 50% and 100%**, with `nsidnev/fastapi-realworld-example-app`, with OwnIt's own `backend` folder, and with a project of one or two files.
2. **Look at every screenshot** as a demanding designer. Write down what is weak, fix it, and look again. Do at least two full rounds. Look for text over lines, cut-off words, crowded or empty areas, weak contrast, uneven spacing, two things fighting for attention, and anything that could come from a template.
3. Ask of each screen: does a student know what to do in five seconds? Would they show it to a friend? Can they still find the truth, with its file and line?
4. Use the app by hand through Playwright: demo, Break it with a wrong and a right prediction, a full Practice session, a whole Interview, and the Report.
5. Record a short video or a few frames of the break spreading and of a province becoming Owned, and check that they are smooth and understandable.

## 9. Definition of done

- [ ] The app clearly matches the mood of `design/ui-reference.html`, in both themes
- [ ] A new project is colourful at 0%, and 0%, 50% and 100% look clearly different
- [ ] All 16 problems in section 3 are fixed, each checked in the running app
- [ ] Break it and Watch a request happen on the same map the user already knows
- [ ] No text on the desktop map is below 12 px at the default zoom, for all test projects
- [ ] Every screen looks designed at 1440, 1024 and 390 px, and the ownership score is always visible
- [ ] Keyboard, screen-reader, contrast and reduced-motion checks pass on every screen
- [ ] Map speed is not worse than before
- [ ] All backend, frontend and browser tests, type checks and lint pass, and `start.cmd --rebuild` works
- [ ] The README describes the new look correctly
- [ ] Everything is committed on `ui-redesign`, and nothing was pushed

When this is true, write `UI_MORNING.md`: one page, plain words. Include before and after screenshots of each screen (saved in `docs/screens`), what changed, what is still weak, how to start it, and how to go back to the old look. Then stop.
