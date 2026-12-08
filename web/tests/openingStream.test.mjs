// SPEC-423 B2 (R16): cliente da abertura ao vivo. O `action_id` é o MESMO no stream, no POST de
// fallback e no retry; `off` nunca toca a rota nova; 409 espera e repete até o recibo.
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
const ID = '11111111-1111-4111-8111-111111111111';
const PAYLOAD = { name: 'A' };
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
const stream = (text) => new Response(text, { status: 200, headers: { 'content-type': 'text/event-stream' } });

/** `fetch` roteado: `routes` devolve a resposta (ou lança) por rota, na ordem de chamada. */
function fakeFetch(routes) {
  const calls = [];
  globalThis.document = { cookie: 'rpg_csrf=abc' };
  globalThis.fetch = async (url, init) => {
    const path = String(url);
    const body = init?.body ? JSON.parse(init.body) : null;
    calls.push({ path, action_id: body?.action_id });
    const handler = routes[path.includes('/game/new/stream') ? 'stream' : 'post'];
    return typeof handler === 'function' ? handler(calls.filter((c) => c.path === path).length) : handler.clone();
  };
  return calls;
}

const noSleep = async () => {};

test('requestNewGame: servidor sem o campo ou em off nunca chama a rota do stream', async () => {
  const api = await load('api');
  for (const mode of [undefined, null, 'off', 'lixo']) {
    const calls = fakeFetch({ post: json(STATE) });
    assert.deepEqual(await api.requestNewGame(PAYLOAD, ID, mode, {}), STATE);
    assert.deepEqual(calls.map((c) => [c.path.includes('/stream'), c.action_id]), [[false, ID]], `modo ${mode}`);
  }
});

test('requestNewGame: com o stream ligado o state vem do stream, sem POST, e o action_id vai no corpo', async () => {
  const api = await load('api');
  const calls = fakeFetch({ stream: stream(sse('accepted', {}) + sse('narrative', { chunk: 'Olá', done: false, live: true })
    + sse('narrative', { chunk: '', done: true }) + sse('state', STATE)) });
  const chunks = [];
  const result = await api.requestNewGame(PAYLOAD, ID, 'on', { onChunk: (c, d, l) => chunks.push([c, d, l]) });
  assert.deepEqual(result, STATE);
  assert.deepEqual(chunks, [['Olá', false, true], ['', true, false]]);
  assert.deepEqual(calls, [{ path: '/game/new/stream', action_id: ID }]);
});

test('requestNewGame: 404 antes de accepted cai no POST com o MESMO action_id (e o 404 é lembrado)', async () => {
  const api = await load('api');
  const calls = fakeFetch({ stream: json({ detail: 'stream_disabled' }, 404), post: json(STATE) });
  let fallbacks = 0;
  await api.requestNewGame(PAYLOAD, ID, 'on', { onFallback: () => fallbacks++ });
  await api.requestNewGame(PAYLOAD, ID, 'on', { onFallback: () => fallbacks++ });
  assert.equal(fallbacks, 2);
  assert.deepEqual(calls.map((c) => [c.path, c.action_id]),
    [['/game/new/stream', ID], ['/game/new', ID], ['/game/new', ID]]);
});

test('requestNewGame: queda depois de accepted (sem state nem error) cai no POST com o mesmo action_id', async () => {
  const api = await load('api');
  const calls = fakeFetch({ stream: stream(sse('accepted', {}) + sse('narrative', { chunk: 'x', done: false, live: true })),
    post: json(STATE) });
  let dropped = 0;
  const realSet = globalThis.setTimeout;
  globalThis.setTimeout = (fn) => realSet(fn, 0);  // a espera de 2 s do 1o POST nao dorme de verdade
  try {
    assert.deepEqual(await api.requestNewGame(PAYLOAD, ID, 'on', { onFallback: () => dropped++ }), STATE);
  } finally { globalThis.setTimeout = realSet; }
  assert.equal(dropped, 1);
  assert.deepEqual(calls.map((c) => [c.path, c.action_id]), [['/game/new/stream', ID], ['/game/new', ID]]);
});

test('requestNewGame: error do servidor NÃO refaz a criação e preserva narrative_shown', async () => {
  const api = await load('api');
  const calls = fakeFetch({ stream: stream(sse('accepted', {}) + sse('narrative', { chunk: 'lido', done: false, live: true })
    + sse('error', { detail: 'Erro interno ao criar o jogo.', code: 500, error_code: 'internal_error', narrative_shown: true })),
  post: json(STATE) });
  await assert.rejects(api.requestNewGame(PAYLOAD, ID, 'on', {}), (e) => e.narrativeShown === true && e.status === 500);
  assert.equal(calls.length, 1, 'nenhum POST depois do error');
});

test('requestNewGame: 4xx definitivo antes de accepted (429) sobe sem POST', async () => {
  const api = await load('api');
  const calls = fakeFetch({ stream: json({ detail: 'rate_limited' }, 429), post: json(STATE) });
  await assert.rejects(api.requestNewGame(PAYLOAD, ID, 'on', {}), (e) => e.status === 429);
  assert.equal(calls.length, 1);
});

test('postNewGameReplay: 409 operation_in_progress espera (crescente) e repete até o recibo', async () => {
  const api = await load('api');
  const waits = [];
  const calls = fakeFetch({ post: (n) => (n < 4 ? json({ detail: 'operation_in_progress' }, 409) : json(STATE)) });
  assert.deepEqual(await api.postNewGameReplay(PAYLOAD, ID, async (ms) => { waits.push(ms); }), STATE);
  assert.deepEqual(waits, [2000, 4000, 8000]);
  assert.equal(calls.length, 4);
  assert.ok(calls.every((c) => c.action_id === ID));
});

test('postNewGameReplay: teto de 6 tentativas (~60 s) e outros erros não esperam', async () => {
  const api = await load('api');
  const waits = [];
  const calls = fakeFetch({ post: json({ detail: 'operation_in_progress' }, 409) });
  await assert.rejects(api.postNewGameReplay(PAYLOAD, ID, async (ms) => { waits.push(ms); }), (e) => e.status === 409);
  assert.equal(calls.length, 6);
  assert.equal(waits.reduce((a, b) => a + b, 0), 60000);
  const other = fakeFetch({ post: json({ detail: 'operation_request_mismatch' }, 409) });
  await assert.rejects(api.postNewGameReplay(PAYLOAD, ID, noSleep), (e) => e.status === 409);
  assert.equal(other.length, 1);
});

test('postNewGameReplay: 409, 409, 429 (retry_after 5), 200 -> state, esperas 2/4/5 s e o MESMO action_id', async () => {
  const api = await load('api');
  const waits = [];
  const answers = [() => json({ detail: 'operation_in_progress' }, 409), () => json({ detail: 'operation_in_progress' }, 409),
    () => json({ detail: 'rate_limited', retry_after_seconds: 5 }, 429), () => json(STATE)];
  const calls = fakeFetch({ post: (n) => answers[n - 1]() });
  assert.deepEqual(await api.postNewGameReplay(PAYLOAD, ID, async (ms) => { waits.push(ms); }), STATE);
  assert.deepEqual(waits, [2000, 4000, 5000]);
  assert.equal(calls.length, 4);
  assert.ok(calls.every((c) => c.action_id === ID));
});

test('postNewGameReplay: 429 sem retry_after usa a janela inteira (60 s) e o teto é de 2 esperas', async () => {
  const api = await load('api');
  const waits = [];
  const calls = fakeFetch({ post: json({ detail: 'rate_limited' }, 429) });
  await assert.rejects(api.postNewGameReplay(PAYLOAD, ID, async (ms) => { waits.push(ms); }), (e) => e.status === 429);
  assert.deepEqual(waits, [60000, 60000]);
  assert.equal(calls.length, 3, '1 tentativa por espera, sem martelar');
});

test('requestNewGame: queda depois de accepted espera 2 s antes do 1o POST; sem accepted não espera', async () => {
  const api = await load('api');
  const waits = [];
  const realSet = globalThis.setTimeout;
  globalThis.setTimeout = (fn, ms) => { waits.push(ms); return realSet(fn, 0); };
  try {
    fakeFetch({ stream: stream(sse('accepted', {})), post: json(STATE) });
    await api.requestNewGame(PAYLOAD, ID, 'on', {});
    assert.deepEqual(waits, [2000]);
  } finally { globalThis.setTimeout = realSet; }
});
