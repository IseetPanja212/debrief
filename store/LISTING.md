# Debrief: answers for the Microsoft Store form

Copy each answer into the matching box in Partner Center.

## Name
Reserved: **Debrief**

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

> Paste your meeting notes. Get every risk, issue, decision and action, sorted and ready to send.

**Description**

```
You need LM Studio or Ollama to read your own notes. They're free apps from other companies that run AI models on your computer, and you'll need a model downloaded. The tour and the sample project work without one.

Nobody wants to type up meeting notes. Paste yours in and Debrief highlights every risk, assumption, issue, decision and action, then sorts them onto a board with owners and due dates.

First time here? A one-minute tour takes you through a sample meeting, from messy notes to follow-up emails.

Check it, don't just trust it
Debrief uses live generative AI, and AI makes mistakes. Every item links to the sentence it came from, and anything the notes don't back up is flagged. Read the log before you share it. If the AI says something harmful or wrong, press "Report a bad AI result" in the sidebar.

Stop chasing last week's actions
Keep one log across all your meetings. Debrief notices when an older item is finished or comes up again, and asks before it changes anything.

Follow up before the coffee gets cold
Write one email per person with only their items. It opens in your own email app, so you read it before you send it. You also get a draft agenda, a status summary and a 5 by 5 risk grid.

Skip the retyping
Save files for Excel, Jira, Asana, Smartsheet and Microsoft Planner, plus a calendar file of due dates.

Works with pasted text, Word files, and transcripts from Teams or Zoom.

Your notes go only to the AI model on your own computer. No account, no server, no tracking. Projects are stored inside the app, so uninstalling it removes them. Save anything you need to Excel first.
```

**Product features** (one per box)

- Messy notes in, clean log out: risks, assumptions, issues, decisions and actions
- No mystery answers: every item links to the sentence it came from
- Know who owes what, and by when
- Catch finished and repeated items from earlier meetings
- Send each person only their own follow-ups
- Skip the retyping: save files for Excel, Jira, Asana, Smartsheet and Planner
- Walk into the next meeting with the agenda already drafted
- Bring notes as they are: pasted text, Word files, Teams or Zoom transcripts
- New here? A one-minute tour gets you going
- Private by design: the AI runs on your own computer

**Search terms** (one per box)

- meeting notes
- RAID log
- action items
- risk register
- project management
- meeting minutes
- local AI

**Screenshots**, from `store/listing`, with captions

1. `1-notes-to-log.png`: Messy notes in, clean log out
2. `2-first-tour.png`: New here? Learn it in a minute
3. `3-check-the-source.png`: See the exact sentence behind every item
4. `4-follow-through.png`: Follow-ups and tracker files, ready to go
5. `5-day-look.png`: Prefer it bright? Switch to the day look

**Store logos:** `box-art-1080x1080.png`, `poster-720x1080.png`, `logo-300x300.png`

**Copyright:** Copyright 2026 Iseet Panja

## Notes for certification

> No sign-in needed. The first launch plays a five-second intro (press "Skip" to pass it), then offers a one-minute tour on a built-in sample project, and it works without an AI model: press "Show me" and follow the steps. To skip it, choose "Skip", then press "Or open the sample project". Highlights, the board, "Follow through", editing and all exports work on the sample. The tour shows once and can be replayed from the sidebar. To test the live AI: install Ollama from ollama.com, run "ollama pull qwen3:8b", reopen Debrief, press "Add meeting notes", paste any notes and build the log. The app uses live generative AI from a model the user installs on their own computer. Users can report content with "Report a bad AI result" in the sidebar, which emails me.

