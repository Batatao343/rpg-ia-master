// SPEC-423 A3: o parser SSE genérico (`streamSse.ts`) devolve a mesma sequência que o
// `sendActionStream` antigo para fixtures de turno, e entende os eventos do prólogo.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { fileURLToPath } from 'node:url';

async function load(name) {
  const { outputFiles } = await build({ entryPoints: [fileURLToPath(new URL(`../src/${name}.ts`, import.meta.url))],
    bundle: true, write: false, format: 'esm', platform: 'neutral', logLevel: 'silent' });
  return import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}#${Math.random()}`);
}

const sse = (name, data) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
const STATE = { game_id: 'g1', message: 'fim' };

/** Resposta SSE entregue em pedaços de `size` bytes (corta no meio de linhas e de UTF-8). */
function streamOf(text, size) {
  const bytes = new TextEncoder().encode(text);
  let pos = 0;
  return new Response(new ReadableStream({
    pull(controller) {
      if (pos >= bytes.length) return controller.close();
      controller.enqueue(bytes.slice(pos, pos + size));
      pos += size;
    },
  }), { status: 200, headers: { 'content-type': 'text/event-stream' } });
}

async function runTurn(api, text, size) {
  globalThis.document = { cookie: 'rpg_csrf=abc' };
  globalThis.fetch = async () => streamOf(text, size);
  const calls = [];
  const handlers = {
    onAck: () => calls.push('ack'),
    onEvent: (name) => calls.push('event:' + name),
    onPhase: (n) => calls.push('phase:' + n),
    onRoute: (r) => calls.push('route:' + r),
    onChunk: (c, d, l) => calls.push(`chunk:${c}:${d}:${l}`),
    onReset: () => calls.push('reset'),
    onReplace: (t) => calls.push('replace:' + t),
    onVisual: (v) => calls.push('visual:' + v.kind),
  };
  let outcome;
  try { outcome = { state: await api.sendActionStream('olho', 'g1', handlers) }; }
  catch (error) { outcome = { error: `${error.name}:${error.status ?? ''}:${error.narrativeShown ?? ''}:${error.message}` }; }
  return { calls, outcome };
}

const TURNS = {
  plain: sse('accepted', { game_id: 'g1' }) + sse('phase', { node: 'storyteller' }) + sse('route', { route: 'storyteller' })
    + sse('narrative', { chunk: 'Olá ', done: false }) + sse('narrative', { chunk: '', done: true })
    + sse('visual', { kind: 'scene' }) + sse('state', STATE),
  live_tokens: sse('accepted', { game_id: 'g1' }) + ': ping\n\n' + sse('narrative', { chunk: 'Vê', done: false, live: true })
    + sse('narrative', { chunk: '', done: false, reset: true }) + sse('narrative', { chunk: 'Você', done: false, live: true })
    + sse('narrative', { chunk: '', done: true }) + sse('state', STATE),
  replace: sse('accepted', {}) + sse('narrative', { chunk: 'a', done: false, live: true })
    + sse('narrative', { chunk: 'texto final', done: true, replace: true }) + sse('visual', { kind: 'x' }) + sse('state', STATE),
  error_after_text: sse('accepted', {}) + sse('narrative', { chunk: 'já lido', done: false, live: true })
    + sse('error', { detail: 'falhou', code: 500, error_code: 'internal_turn_error', narrative_shown: true }),
  no_state: sse('accepted', {}) + sse('narrative', { chunk: 'x', done: true }),
};

for (const [name, text] of Object.entries(TURNS)) {
  test(`sendActionStream: fixture "${name}" é igual em qualquer corte de bytes`, async () => {
    const api = await load('api');
    const whole = await runTurn(api, text, 1 << 20);
    for (const size of [1, 3, 7, 64]) {
      const cut = await runTurn(api, text, size);
      assert.deepEqual(cut, whole, `corte de ${size} bytes`);
    }
    GOLDEN[name](whole);
  });
}

const GOLDEN = {
  plain: ({ calls, outcome }) => {
    assert.deepEqual(calls, ['ack', 'event:accepted', 'event:phase', 'phase:storyteller', 'event:route', 'route:storyteller',
      'event:narrative', 'chunk:Olá :false:false', 'event:narrative', 'chunk::true:false', 'event:visual', 'visual:scene', 'event:state']);
    assert.deepEqual(outcome, { state: STATE });
  },
  live_tokens: ({ calls, outcome }) => {
    assert.deepEqual(calls, ['ack', 'event:accepted', 'event:narrative', 'chunk:Vê:false:true', 'event:narrative', 'reset',
      'event:narrative', 'chunk:Você:false:true', 'event:narrative', 'chunk::true:false', 'event:state']);
    assert.deepEqual(outcome, { state: STATE });
  },
  replace: ({ calls }) => {
    assert.deepEqual(calls.filter((c) => c.startsWith('replace') || c.startsWith('chunk')), ['chunk:a:false:true', 'replace:texto final']);
  },
  error_after_text: ({ outcome }) => {
    assert.match(outcome.error, /^Error:500:true:/);
  },
  no_state: ({ outcome }) => {
    assert.match(outcome.error, /stream terminou sem estado final/);
  },
};

// --- prólogo (SPEC-423 R3/R8) ---------------------------------------------------------------

const SCENARIO = { prologue: 'Você chega. Fim.', arc_title: 'O Chamado' };
const PROLOGUE = sse('accepted', {}) + sse('prologue', { chunk: 'Você ', done: false, live: true })
  + sse('prologue', { chunk: '', reset: true }) + sse('prologue', { chunk: 'Você chega.', done: false, live: true })
  + sse('scenario', { scenario: SCENARIO, mock: false, scenario_token: 'tok', replace: true });

async function runPrologue(api, text, size = 5) {
  globalThis.document = { cookie: 'rpg_csrf=abc' };
  globalThis.fetch = async () => streamOf(text, size);
  const calls = [];
  const result = await api.postPrologueStream({ name: 'A' }, {
    onAccepted: () => calls.push('accepted'),
    onChunk: (c) => calls.push('chunk:' + c),
    onReset: () => calls.push('reset'),
  });
  return { calls, result };
}

test('postPrologueStream: accepted, deltas, reset e scenario com replace', async () => {
  const api = await load('api');
  const { calls, result } = await runPrologue(api, PROLOGUE);
  assert.deepEqual(calls, ['accepted', 'chunk:Você ', 'reset', 'chunk:Você chega.']);
  assert.deepEqual(result, { scenario: SCENARIO, mock: false, scenario_token: 'tok', replace: true });
});

test('postPrologueStream: 404 antes de accepted vira StreamFailure(accepted=false) e não repete', async () => {
  const api = await load('api');
  globalThis.document = { cookie: '' };
  let requests = 0;
  globalThis.fetch = async () => { requests++; return new Response(JSON.stringify({ detail: 'stream_disabled' }), { status: 404 }); };
  for (let i = 0; i < 3; i++) {
    await assert.rejects(api.postPrologueStream({ name: 'A' }, {}), (e) => e.name === 'StreamFailure' && e.accepted === false);
  }
  assert.equal(requests, 1, 'o 404 é lembrado: só a 1a abertura gasta uma requisição');
});

test('postPrologueStream: queda depois de accepted vira StreamFailure(accepted=true)', async () => {
  const api = await load('api');
  await assert.rejects(runPrologue(api, sse('accepted', {}) + sse('prologue', { chunk: 'x', done: false })),
    (e) => e.name === 'StreamFailure' && e.accepted === true);
});

test('postPrologueStream: error depois de accepted preserva o código e marca accepted', async () => {
  const api = await load('api');
  const text = sse('accepted', {}) + sse('error', { detail: 'Erro interno ao gerar o prólogo.', code: 500, error_code: 'internal_error' });
  await assert.rejects(runPrologue(api, text), (e) => e.name === 'StreamFailure' && e.accepted === true
    && e.cause?.status === 500 && e.cause?.code === 'internal_error');
});

const POST_BODY = { scenario: SCENARIO, mock: true };

function countRoutes() {
  const urls = [];
  globalThis.document = { cookie: 'rpg_csrf=abc' };
  globalThis.fetch = async (url) => {
    urls.push(String(url));
    return String(url).includes('/game/prologue/stream')
      ? new Response(JSON.stringify({ detail: 'stream_disabled' }), { status: 404 })
      : new Response(JSON.stringify(POST_BODY), { status: 200, headers: { 'content-type': 'application/json' } });
  };
  return urls;
}

test('requestPrologue: servidor sem o campo ou em off nunca chama a rota do stream', async () => {
  const api = await load('api');
  for (const mode of [undefined, null, 'off', 'lixo']) {
    const urls = countRoutes();
    for (let i = 0; i < 3; i++) await api.requestPrologue({ name: 'A' }, mode, {});
    assert.equal(urls.filter((u) => u.includes('/game/prologue/stream')).length, 0, `modo ${mode}`);
    assert.equal(urls.length, 3);
  }
});

test('requestPrologue: on/shadow tentam o stream e o 404 tardio cai no POST uma só vez', async () => {
  const api = await load('api');
  const urls = countRoutes();
  let fallbacks = 0;
  for (let i = 0; i < 2; i++) await api.requestPrologue({ name: 'A' }, 'on', { onFallback: () => fallbacks++ });
  assert.equal(urls.filter((u) => u.includes('/game/prologue/stream')).length, 1);  // 404 lembrado
  assert.equal(fallbacks, 2);
  assert.equal(urls.filter((u) => u.endsWith('/game/prologue')).length, 2);
});
