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
