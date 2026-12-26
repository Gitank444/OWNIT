# Good morning: OwnIt has a new look

Your project is now an atlas: folders are coloured islands, files are provinces, and proven code gets full colour.

![Map before and after](docs/screens/map.jpg)

## Start it
Close the old OwnIt window first. It still runs the old version. Then, in this folder:

    .\start.cmd --rebuild

Your saved projects and progress stay. I did not touch the `data` folder.

## Go back to the old look
    git switch main
    .\start.cmd --rebuild

`git switch ui-redesign` brings the new one back. Nothing was pushed.

## What changed (before and after)
| Screen | Now |
|---|---|
| [Start](docs/screens/start.jpg) | The real demo map colours itself once. Your projects are pictures of their own maps |
| [Map](docs/screens/map.jpg), [file chosen](docs/screens/map-file.jpg), [dark](docs/screens/map-dark.jpg), [half owned](docs/screens/half-owned.jpg) | Islands, calm routes between them, one yellow next step |
| [Watch](docs/screens/watch.jpg) | The way runs over the map. Long requests are split into parts you can skip |
| Break it: [choose](docs/screens/break-choose.jpg), [predict](docs/screens/break-predict.jpg), [result](docs/screens/break-result.jpg), [dark](docs/screens/break-result-dark.jpg) | The break spreads step by step over the grey map |
| Practice: [question](docs/screens/practice.jpg), [answer](docs/screens/practice-result.jpg), [the two big moments](docs/screens/moments.jpg) | The part of the map beside the question, and a real end screen |
| [Learn](docs/screens/learn.jpg) | A path of ideas in island colours, with four diagrams |
| Interview: [start](docs/screens/interview-start.jpg), [question](docs/screens/interview.jpg) | Calm. The result shows strengths and gaps |
| [Report](docs/screens/report.jpg) | Starts with your map, and prints cleanly |
| Phone: [before](docs/screens/phone-before.jpg), [after](docs/screens/phone-after.jpg) | One header row with the score, and a real picture for Watch and Break it |

All 16 problems from the brief are fixed. Browser tests cover 1, 2, 5, 7, 8, 12, 14, 15 and 16. I checked the others in the
running app and in screenshots.

## Checked
294 fast and 3 slow backend tests, 30 frontend tests and 17 browser tests pass, with the accessibility rules in both
themes. On this laptop the map of the two bigger projects appeared in about 0.03 to 0.1 s (0.3 s once), and zooming ran at
60 frames per second. `start.cmd --rebuild` was tested in a fresh copy of the project.

## Still weak
- Big projects hide detail. For example, `nsidnev/fastapi-realworld-example-app` has 17 folders. At 1440 px the map opens
  two, folds seven, and shows eight only in the list.
- At 1024 px and on phones, some long names on the map are cut with "…". The full name is in the panel or the list.
- There are six island colours, so a big project uses some twice.
- In narrow files, several failing requests become "2 start points". The names are in the table beside the map.
- File names in the picture on the start page are small (about 12 px), and thumbnails have no names.
- The steps were built together, so the commits are bigger than the brief asked for.
- I looked at everything in Chromium only, not in Firefox, Safari or on a real phone.
- AI screens were checked with a fake provider. No paid call was made.
