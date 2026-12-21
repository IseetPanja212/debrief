# RAID Log Builder

Paste your meeting notes and get a RAID log back: risks, assumptions, issues, decisions and actions, with owners, due dates and severity. The AI part runs on your own computer through LM Studio or Ollama, so your notes never go to a cloud service.

**Try it:** https://iseetpanja212.github.io/raid-log-builder/ (there's a sample you can view without installing anything)

![RAID Log Builder showing a log built from sample meeting notes](docs/screenshot.png)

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
| `js/app.js` | The interface. |

No build step and no dependencies. It's plain HTML, CSS and JavaScript modules.

## Running the tests

```
npm test                 # unit tests (Node 20+)
python3 tests/e2e.py     # full browser run against a fake model server (needs Playwright)
```

The end-to-end test starts a fake LM Studio server, connects the page to it, builds a log from the sample notes, checks that a made-up item gets flagged, edits a row, reloads to confirm it was saved, runs a second meeting to check numbering, and opens the Excel export.

## Run it yourself

Any static file server works:

```
python3 -m http.server 8080
```

Then open http://localhost:8080.

## License

MIT. Built by [Iseet Panja](https://www.linkedin.com/in/iseetpanja/).
