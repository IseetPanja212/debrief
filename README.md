# Debrief: meeting notes to a RAID log

[![Tests](https://github.com/IseetPanja212/debrief/actions/workflows/tests.yml/badge.svg)](https://github.com/IseetPanja212/debrief/actions/workflows/tests.yml)

Paste your meeting notes and get a RAID log back: risks, assumptions, issues, decisions and actions, with owners, due dates and severity. The AI part runs on your own computer through LM Studio or Ollama, so your notes never go to a cloud service.

**Try it:** https://iseetpanja212.github.io/debrief/ (there's a sample you can view without installing anything)

![Debrief showing a log built from sample meeting notes](docs/screenshot.png)

## Why I built it

Pulling a RAID log out of meeting notes is one of the most repetitive parts of project management, and it's a natural job for an AI model. The catch is that meeting notes are full of things that shouldn't be pasted into ChatGPT: client names, budget problems, staffing issues, vendor disputes. Many companies ban it outright.

This tool gets you the same result with a model running on your own laptop. The website is just the interface. Every request goes to `localhost`, and nowhere else.

## What it does

- Reads raw notes, transcripts or bullet points and sorts each point into a Risk, Assumption, Issue, Decision or Action
- Fills in owners only when the notes name one, and turns "by Friday" into a real date based on the meeting date
- Shows the line from your notes that backs up each item, and flags any item it can't match to the notes. Local models sometimes make things up, and this makes it easy to catch.
- Builds up one log across many meetings, with IDs that keep counting (R-001, R-002...)
- Lets you edit everything in place, filter by type and search
- Exports to Excel (with a summary sheet), CSV, or Markdown for Confluence, Notion, Jira or GitHub
- Splits long notes into parts so smaller models with short context windows still work

## Windows app

![Debrief for Windows: meeting notes marked with highlighter colours next to a board of risks, assumptions, issues, decisions and actions, with a line linking one item to its sentence](docs/desktop-app.png)

**[Get Debrief from the Microsoft Store](https://apps.microsoft.com/detail/9N9KPC76TPDZ)**. It's free. Start LM Studio's server or Ollama with a model loaded, then open the app. Paste a meeting's notes and Debrief marks every risk, assumption, issue, decision and action in the notes and drops each one on the board. Hover an item to see the sentence it came from, and anything the model can't back up with a quote is flagged. Edit owners, dates and status on the board, keep several meetings per project, and save the whole log to Excel. The app talks to your model directly, so there's no browser setting to change.

The first time you open it, a one-minute tour walks you through a sample meeting. It shows once, and "Take the one-minute tour" in the sidebar brings it back.

Real projects have more than one meeting, so Debrief keeps up with them:

- **It checks the notes against earlier items.** If this week's notes say "the test import went through", it points to last week's action and offers to mark it done, with the sentence that shows it. Nothing changes until you say yes, and anything the notes don't back up word for word is left out.
- **It spots repeats.** A risk that comes up again can be folded into the original instead of being logged twice.
- **It works out dates itself.** "By Friday" is worked out from the meeting date in code, because small models often get this wrong.
- **It reads files,** including Word documents and Teams or Zoom transcripts (`.vtt`, `.srt`). Drop one on the window.
- **You stay in charge of the log:** edit any title or detail, add what the model missed, and undo anything you delete. An ID that has been used is never given to a different item.

Once the log exists, the **Follow through** tab covers what you'd do next:

- **Send the follow-ups.** Debrief drafts one email per person with only their items, or a recap for everyone, and opens it in your email app so you can read it before sending.
- **Put it where your team tracks work.** Files laid out for Jira's and Asana's CSV importers, an Excel file for Smartsheet, an Excel table for a Power Automate flow into Microsoft Planner (Planner has no import button of its own), and a calendar file of due dates.
- **See what changed since the last meeting:** new items, items closed, items still open and overdue actions, plus a draft agenda for the next meeting built from what's still open.
- **Score the risks** by likelihood and impact on a 5 by 5 grid, and copy a short status summary for your weekly report.

You don't need to install anything, Python included. Your projects stay on your computer.

## Batch mode in Python

For a backlog of meetings, `python/raid_batch.py` runs a whole folder of notes through your local model and writes one Excel RAID log, with a sheet for each of the log, a summary and the meetings processed.

```
pip install openpyxl
python python/raid_batch.py "Meeting notes/" --out raid-log.xlsx
```

- Reads `.txt`, `.md` and `.docx` files, including subfolders.
- Takes the meeting date from the file name (`2026-12-14 weekly sync.txt`), or else the file's modified date, and processes meetings in date order so IDs count up across the project.
- Uses the same prompt, quote check, duplicate merging and numbering as the web app. A test checks that the Python prompt matches the web app's word for word.
- Like the web app, it refuses to talk to anything but `localhost`.

Options: `--url` (Ollama is `http://localhost:11434/v1`), `--model` (defaults to the first chat model loaded), `--project`.

## Privacy, and how to check it

- The page's Content Security Policy only allows network requests to `localhost` and `127.0.0.1`. Your browser enforces that, so the page can't send your notes anywhere else, even by mistake. You can see the rule at the top of `index.html`.
- There's no analytics, no tracking and no server. GitHub Pages serves the files and that's it.
- Your log is saved in your browser's local storage, and nowhere else.

## Setup

**LM Studio**
1. Download and load any chat model. A 7B to 14B instruct model is a good fit.
2. In the Developer tab, start the server.
3. In the server settings, turn on **Enable CORS**.
4. Open the site and click **Connect**.

**Ollama**
1. Pull a model, for example `ollama pull qwen3:8b`.
2. Set `OLLAMA_ORIGINS=https://iseetpanja212.github.io` and restart Ollama.
3. Choose Ollama on the site and click **Connect**.

Your browser may ask whether the page can reach apps on your device. Click Allow. It works in Chrome, Edge and Firefox. Safari may block requests to your own computer from a website.

## How it works

| File | What it does |
| --- | --- |
| `js/llm.js` | Connects to any OpenAI-compatible local server (LM Studio and Ollama both qualify). Asks for structured JSON output and falls back to plain output if the server doesn't support it. |
| `js/raid.js` | The prompt, splitting long notes, reading the model's JSON (including replies from reasoning models), cleaning up fields, checking quotes against the notes, merging duplicates and numbering. |
| `js/export.js` | Excel, CSV and Markdown export. The Excel writer is about 100 lines with no libraries. CSV cells that start with `=`, `+`, `-` or `@` are escaped so a spreadsheet can't run them as formulas. |
| `try.html`, `web/` | The app in a browser tab. `try.html` is made from the app's own page by `tools/make-try.mjs`; `web/engine.js` gives the same answers as the Python side |

No build step and no dependencies. It's plain HTML, CSS and JavaScript modules.

## Running the tests

```
npm test                                                # unit tests (Node 20+)
cd python && python -m unittest discover -s tests       # batch script tests, with a fake model server
python3 tests/e2e.py                                    # full browser run against a fake model server (needs Playwright)
```

The unit and Python tests run on every push through GitHub Actions.

The end-to-end test starts a fake LM Studio server, connects the page to it, builds a log from the sample notes, checks that a made-up item gets flagged, edits a row, reloads to confirm it was saved, runs a second meeting to check numbering, and opens the Excel export.

## Run it yourself

Any static file server works:

```
python3 -m http.server 8080
```

Then open http://localhost:8080.

## License

MIT. Built by [Iseet Panja](https://www.linkedin.com/in/iseetpanja/).
