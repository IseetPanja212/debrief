export default {
  name: 'Debrief', title: 'Debrief, running in your browser', site: 'https://iseetpanja212.github.io/debrief/try.html', icon: 'favicon.svg',
  description: 'The Debrief app in a browser tab. Meeting notes to a RAID log, using the AI model on your own computer. Your notes never leave it.',
  store: 'https://apps.microsoft.com/detail/9N9KPC76TPDZ', ui: 'desktop/ui/',
  csp: "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' http://localhost:* http://127.0.0.1:*; base-uri 'none'; form-action 'none'",
  words: [['>Check again</button>', '>Look for LM Studio or Ollama</button>']],
};
