// Talks to a model running on the visitor's own computer through the
// OpenAI-compatible API that LM Studio and Ollama both serve.

export const PRESETS = {
  lmstudio: { label: 'LM Studio', url: 'http://localhost:1234/v1' },
  ollama: { label: 'Ollama', url: 'http://localhost:11434/v1' }
};

const LOCAL = /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i;
export const isLocalUrl = url => LOCAL.test(String(url || '').trim());

const trimUrl = url => String(url || '').trim().replace(/\/+$/, '').replace(/\/chat\/completions$/, '');

export class ModelError extends Error {
  constructor(message, kind) { super(message); this.kind = kind; }
}

async function call(url, opts = {}, timeoutMs = 8000) {
  if (!isLocalUrl(url)) throw new ModelError('This tool only connects to a model on your own computer (localhost).', 'not-local');
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  if (opts.signal) opts.signal.addEventListener('abort', () => ctrl.abort(), { once: true });
  try {
    const res = await fetch(url, { ...opts, signal: ctrl.signal });
    const text = await res.text();
    if (!res.ok) throw new ModelError(`The model server answered ${res.status}: ${text.slice(0, 300)}`, 'http');
    try { return JSON.parse(text); } catch { throw new ModelError('The model server sent something that is not JSON.', 'bad-json'); }
  } catch (e) {
    if (e instanceof ModelError) throw e;
    if (e.name === 'AbortError') {
      if (opts.signal?.aborted) throw new ModelError('Stopped.', 'cancelled');
      throw new ModelError('The model took too long to answer.', 'timeout');
    }
    throw new ModelError("Couldn't reach a model server at that address. Check that the server is running and that CORS is turned on.", 'unreachable');
  } finally {
    clearTimeout(timer);
  }
}

export async function listModels(baseUrl) {
  const data = await call(`${trimUrl(baseUrl)}/models`, { method: 'GET' });
  const ids = (data.data || data.models || []).map(m => m.id || m.name).filter(Boolean);
  return ids.filter(id => !/embed/i.test(id));
}

// Try LM Studio and Ollama at their default ports and report whichever answers.
export async function detect() {
  const tries = Object.entries(PRESETS).map(async ([key, p]) => ({ key, url: p.url, models: await listModels(p.url) }));
  const results = await Promise.allSettled(tries);
  return results.filter(r => r.status === 'fulfilled').map(r => r.value);
}

// Returns the reply text. Asks for structured JSON when a schema is given and quietly
// retries without it if the server doesn't support that option.
export async function chat(baseUrl, model, messages, { schema, signal, temperature = 0.1, timeoutMs = 300000 } = {}) {
  const url = `${trimUrl(baseUrl)}/chat/completions`;
  const body = { model, messages, temperature, stream: false };
  const send = b => call(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b), signal }, timeoutMs);
  let data;
  if (schema) {
    try {
      data = await send({ ...body, response_format: { type: 'json_schema', json_schema: { name: 'result', strict: true, schema } } });
    } catch (e) {
      if (e.kind !== 'http') throw e;
      data = await send(body);
    }
  } else {
    data = await send(body);
  }
  const msg = data.choices?.[0]?.message;
  const content = msg?.content || msg?.reasoning_content || '';
  if (!content) throw new ModelError('The model sent back an empty reply.', 'empty');
  return content;
}

// Work out why a connection fails, so the page can say exactly what to fix.
// 'ok' | 'nomodel' (running, nothing loaded) | 'cors' (running but blocking this page) | 'down' (not reachable)
export async function diagnose(baseUrl) {
  try {
    const models = await listModels(baseUrl);
    return { state: models.length ? 'ok' : 'nomodel', models, url: baseUrl };
  } catch (e) {
    if (e.kind === 'not-local') return { state: 'notlocal', models: [], url: baseUrl };
    // An opaque request still succeeds if a server is listening, even when CORS would block us.
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 3000);
    try {
      await fetch(`${trimUrl(baseUrl)}/models`, { mode: 'no-cors', signal: ctrl.signal });
      return { state: 'cors', models: [], url: baseUrl };
    } catch {
      return { state: 'down', models: [], url: baseUrl };
    } finally { clearTimeout(timer); }
  }
}

// Check LM Studio and Ollama together and return the most useful result, LM Studio first on a tie.
const RANK = { ok: 0, nomodel: 1, cors: 2, down: 3, notlocal: 4 };
export async function findAny() {
  const keys = Object.keys(PRESETS);
  const results = await Promise.all(keys.map(k => diagnose(PRESETS[k].url).then(r => ({ ...r, key: k }))));
  return results.sort((a, b) => RANK[a.state] - RANK[b.state])[0];
}

// What to tell the person for each state.
export function advice(state, appKey, pageOrigin) {
  const ollama = appKey === 'ollama';
  const app = ollama ? 'Ollama' : appKey === 'custom' ? 'Your model server' : 'LM Studio';
  switch (state) {
    case 'ok': return { title: `Connected to ${app}`, body: 'Pick a model below if you have more than one loaded.' };
    case 'nomodel': return { title: `${app} is running, but no model is loaded`,
      body: ollama ? 'Download one with a command like: ollama pull qwen3:8b' : 'In LM Studio, load a chat model from the bar at the top. A 7B to 14B instruct model works well.' };
    case 'cors': return { title: `${app} is running, but it's blocking this page`,
      body: ollama ? `Set OLLAMA_ORIGINS to ${pageOrigin} and restart Ollama.` : "In LM Studio, open the Developer tab, then Server Settings, and switch on Enable CORS." };
    case 'notlocal': return { title: 'Only addresses on this computer work', body: 'Use an address that starts with http://localhost or http://127.0.0.1.' };
    default: return { title: ollama ? "Can't find Ollama" : "Can't find LM Studio",
      body: ollama ? 'Make sure Ollama is running. If your browser asked whether this page can reach apps on your device, click Allow.'
        : 'Open LM Studio, go to the Developer tab and switch the server on. If your browser asked whether this page can reach apps on your device, click Allow.' };
  }
}
