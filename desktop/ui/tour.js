// Debrief's first-run walkthrough, on the sample project. coach.js runs it.
'use strict';
const Tour = (() => {
  const card = (k) => document.querySelector(`#lanes .card[data-k="${k}"]`), mark = (k) => document.querySelector(`#notes .hl[data-k="${k}"]`);
  const part = (n) => (S.tab === 'follow' ? document.querySelectorAll('#follow .fs')[n] : null);
  // the notes, with one item open or none
  const notes = (open) => { if (S.tab !== 'notes') setTab('notes'); if (S.open !== open) { S.open = open; renderBoard(); } if (open) focusMark(open); else link(null); };
  const follow = () => { if (S.tab !== 'follow') setTab('follow'); };
  return Coach({
    welcome: { h: 'Your meeting notes, sorted in a minute', p: 'We\'ll go through a sample meeting together. You\'ll see what Debrief picks out, check it against the notes, and get the follow-ups ready to send.' },
    async begin() {
      S.scope = 'meeting'; document.querySelectorAll('#scope button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.s === 'meeting')));
      setState(await api().open_sample()); openLatest(); return !!S.meeting;
    },
    steps: [
      { at: () => $('notes'), before: () => notes(null), h: 'It goes over your notes with five pens', p: 'Each color is something a project manager has to track.',
        extra: `<ul class="pens5">${LANES.map(([k, , l]) => `<li><i style="background:var(--${k})"></i>${l}</li>`).join('')}</ul>` },
      { at: () => card('I-001'), click: true, before: () => { if (S.animate) finishSweep(); notes(null); }, h: 'Everything lands on this board', p: 'With the owner and due date, if someone said one. Click this issue.' },
      { at: () => [mark('I-001'), card('I-001')], before: () => notes('I-001'), h: 'See exactly where it came from', p: 'The line leads to the sentence in your notes. AI makes mistakes, so check here, then fix or delete anything that\'s wrong.' },
      { at: () => $('earlier'), click: () => document.querySelector('#earlier .btn.pri'), skip: () => !(S.meeting && S.meeting.updates && S.meeting.updates.length), before: () => notes(null), h: 'It remembers last week', p: 'Someone said an older action is finished. Debrief asks before it changes anything. Click Mark done.' },
      { at: () => document.querySelector('#tabs [data-v=follow]'), click: true, before: () => notes(null), h: 'Now get people moving', p: 'A log nobody follows up on doesn\'t help. Click Follow through.' },
      { at: () => part(0), before: follow, h: 'One email per person', p: 'Everyone gets only their own items. It opens in your email app, so you read it before it goes out.' },
      { at: () => part(1), before: follow, h: 'Skip the retyping', p: 'Save a file for Jira, Asana, Smartsheet or Planner, or put the due dates in your calendar.' },
      { at: () => $('model'), h: 'Your turn', last: 'Start my project', stay: 'Look around the sample',
        p: () => (S.model ? 'Debrief found an AI model on this computer, so you\'re ready to go. Start a project and paste your notes.' : 'Debrief needs a free AI model on your computer. Open LM Studio or Ollama, load a chat model, and press Check again. Your notes never leave this computer.') },
    ],
    open: () => $('new-project').click(),
  });
})();
$('tour').onclick = () => Tour.start();
