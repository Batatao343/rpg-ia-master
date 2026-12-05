// SPEC-423 R16: regra do `action_id` estável da criação (dono + corpo).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { fileURLToPath } from 'node:url';

async function load() {
  const { outputFiles } = await build({ entryPoints: [fileURLToPath(new URL('../src/creationId.ts', import.meta.url))],
    bundle: true, write: false, format: 'esm', platform: 'neutral', logLevel: 'silent' });
  return import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}#${Math.random()}`);
}
const counter = () => { let n = 0; return () => `id-${++n}`; };

test('mesmo dono + mesmo corpo depois de resultado desconhecido: mesmo id', async () => {
  const m = await load(); const fresh = counter();
  assert.equal(m.creationActionId('u1', '{"a":1}', fresh), m.creationActionId('u1', '{"a":1}', fresh));
});

test('corpo diferente: id novo', async () => {
  const m = await load(); const fresh = counter();
  assert.notEqual(m.creationActionId('u1', '{"a":1}', fresh), m.creationActionId('u1', '{"a":2}', fresh));
});

test('dono diferente com o mesmo corpo: id novo', async () => {
  const m = await load(); const fresh = counter();
  assert.notEqual(m.creationActionId('u1', 'x', fresh), m.creationActionId('u2', 'x', fresh));
});

test('depois de state (forgetCreation): a próxima criação tem id novo (também com flag off)', async () => {
  const m = await load(); const fresh = counter();
  const a = m.creationActionId('u1', 'x', fresh);
  m.forgetCreation();
  assert.notEqual(m.creationActionId('u1', 'x', fresh), a);
});

test('logout/troca de conta zera: mesmo dono e corpo depois de forgetCreation têm id novo', async () => {
  const m = await load(); const fresh = counter();
  const a = m.creationActionId('u1', 'x', fresh);
  m.forgetCreation();  // `clearOwner` (logout, troca de dono) e `rpg:auth-expired` chamam isto
  assert.notEqual(m.creationActionId('u1', 'x', fresh), a);
});

test('sem usuário identificado (legacy) cada clique tem id novo', async () => {
  const m = await load(); const fresh = counter();
  assert.notEqual(m.creationActionId('legacy', 'x', fresh), m.creationActionId('legacy', 'x', fresh));
});
