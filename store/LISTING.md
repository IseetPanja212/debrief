# Debrief: answers for the Microsoft Store form

Copy each answer into the matching box in Partner Center.

## Name
First choice: **Debrief**. If it's taken: Debrief Notes, Debrief Log. The Store rejects names with extra keywords in them, so keep it short.

## Pricing and availability
All markets, public, **Free**.

## Properties
- **Category:** Business
- **Does it access, collect or transmit personal information?** Yes (it opens files that can contain it, even though it never sends them to you)
- **Privacy policy:** https://iseetpanja212.github.io/debrief/privacy.html
- **Website:** https://iseetpanja212.github.io/debrief/
- **Support contact:** iseetpanja.work@gmail.com
- **Uses live generative AI?** Yes

## Age ratings
Choose the utility or productivity type. No violence, no sexual content, no gambling, no purchases, no chat between users, no sharing of location. It does generate text with an AI model, so answer yes if asked about AI content.

## Packages
Upload `Debrief.msix`. Desktop only.

**Why it needs runFullTrust:**

> This is a standard desktop app (Win32, written in Python) packaged as MSIX, so it needs runFullTrust to start. It opens notes and transcripts people choose, talks to an AI model running on the same computer at localhost, and saves reports to Documents. It installs no drivers or services and never asks for administrator rights.

## Store listing (English, United States)
**Short description**

> Turn meeting notes into a log of risks, issues, decisions and actions, on your own computer.

**Description**

```
Requires LM Studio or Ollama, free apps from other companies that run AI models on your computer, with a model downloaded. Without one you can still explore the sample project.

Debrief uses live generative AI to read your meeting notes and sort them into risks, assumptions, issues, decisions and actions. AI makes mistakes, so every item shows the sentence it came from, and anything the notes don't back up is flagged. Read the log before you share it. "Report a bad AI result" in the sidebar tells me about anything harmful or wrong.

What you get:
Your notes with each point highlighted, next to a board you can edit.
Owners and due dates, with "by Friday" turned into a real date.
One log across many meetings. Debrief spots when an earlier item is finished or comes up again, and asks before it changes anything.
Follow-up emails with only each person's items, opened in your own email app so you can read them first.
A 5 by 5 risk grid, a draft agenda and a status summary.
Files for Excel, Jira, Asana, Smartsheet and Microsoft Planner, plus a calendar file of due dates.

It reads pasted text, Word files, and transcripts from Teams or Zoom.

Your notes go only to the model on your own computer. There is no account, no server and no tracking. Projects are stored inside the app, so uninstalling it removes them. Save anything you need to Excel first.
```

**Product features** (one per box)

- Finds risks, assumptions, issues, decisions and actions in meeting notes
- Shows the sentence behind every item
- Runs with an AI model on your own computer
- Spots finished and repeated items across meetings
- Follow-up emails, agenda and status summary
- Exports to Excel and common project trackers
- Reads Word files and meeting transcripts

**Search terms** (one per box)

- meeting notes
- RAID log
- action items
- risk register
- project management
- meeting minutes
- local AI

**Screenshots**, from `store/listing`, with captions

1. `1-notes-to-log.png`: Each point in the notes, and the log it becomes
2. `2-follow-through.png`: Follow-ups and files for your tracker
3. `3-day-look.png`: The day look

**Store logos:** `box-art-1080x1080.png`, `poster-720x1080.png`, `logo-300x300.png`

**Copyright:** Copyright 2026 Iseet Panja

## Notes for certification

> No sign-in needed. To test without an AI model: open the app and press "Or open the sample project". Highlights, the board, "Follow through", editing and all exports work on the sample. To test the live AI: install Ollama from ollama.com, run "ollama pull qwen3:8b", reopen Debrief, press "Add meeting notes", paste any notes and build the log. The app uses live generative AI from a model the user installs on their own computer. Users can report content with "Report a bad AI result" in the sidebar, which emails me.
