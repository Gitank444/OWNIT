# Put OwnIt online

At home OwnIt belongs to one person: it opens any folder, and there is no login. Online it runs in **public mode**, which
is safe to share. Never put the normal mode online.

| | At home | Public mode |
|---|---|---|
| Opens | Folders and public GitHub links | Public GitHub links and the demo |
| Projects belong to | You | The visitor's browser, with a cookie |
| AI help | Optional | Off, so nobody can spend your money |
| Size of a project | 1,500 Python files, 120 seconds | About 20,000 lines of Python, 240 seconds, 80 MB download |
| Projects kept | All | 5 for each visitor, 1,000 in all, 30 days |

## Render (free)

1. Push this repository to GitHub.
2. Make an account on [Render](https://render.com) and connect GitHub. Allow only this repository.
3. Choose **New > Blueprint** and pick the repository. Render reads `render.yaml` and builds the `Dockerfile`.
4. Check that the plan is **Free**, then start it.
5. Open the address that Render shows and try the demo.

Every push to `main` then updates the website.

What the free plan means ([Render's page](https://render.com/docs/free)):

- After 15 minutes without a visitor it sleeps. The next visit takes about a minute.
- When it sleeps, restarts or is updated, **all maps and answers are lost**. Keeping them needs a paid disk.
- It has a tenth of a processor, so a project that takes 3 seconds at home can take half a minute or more.

## Another host

Any host that runs a Dockerfile works. It must serve HTTPS, because browsers do not keep the cookie without it.

| Variable | Meaning |
|---|---|
| `OWNIT_PUBLIC=1` | Public mode. The `Dockerfile` sets it |
| `OWNIT_HOSTS` | The address without `https://`, like `ownit.example.com`. More than one: separate with commas. Render's own address is found by itself |
| `PORT` | The port to listen on. Most hosts set it |
| `OWNIT_DATA_DIR` | Where the database is. Point it at a lasting disk to keep the progress |

On Render, a domain of your own also has to be in `OWNIT_HOSTS`.

## What is not solved

- One person can still fill the short queue and make others wait. There is a limit for each browser, not for each person.
- Everything runs on one server. It is a demo for a portfolio, not a service for thousands of people.
