import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { fileURLToPath } from 'node:url';

async function load() {
  const { outputFiles } = await build({ entryPoints: [fileURLToPath(new URL('../src/fleeBanner.ts', import.meta.url))],
    bundle: true, write: false, format: 'esm', platform: 'neutral', logLevel: 'silent' });
  return import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}#${Math.random()}`);
}

test('SPEC-438 R8: escapou só com o desfecho "fled" do servidor', async () => {
  const { fleeBannerText } = await load();
  assert.equal(fleeBannerText({ fleeRound: 2, answered: true, fighting: false, resultOutcome: 'fled' }), 'Você escapou.');
});

test('SPEC-438 R8: fuga falha na rodada seguinte mostra "Não escapou"', async () => {
  const { fleeBannerText } = await load();
  const text = fleeBannerText({ fleeRound: 2, answered: true, fighting: true, round: 3 });
  assert.match(text, /^Não escapou/);
  assert.equal(fleeBannerText({ fleeRound: 2, answered: true, fighting: true, round: 4 }), null);
});

test('SPEC-438 R8: fuga falha seguida de abate não herda "Você escapou"', async () => {
  const { fleeBannerText, fleeRoundShouldReset } = await load();
  assert.equal(fleeBannerText({ fleeRound: 2, answered: true, fighting: false, resultOutcome: 'victory' }), null);
  assert.equal(fleeBannerText({ fleeRound: 2, answered: true, fighting: false, resultOutcome: 'defeat' }), null);
  assert.equal(fleeBannerText({ fleeRound: 2, answered: true, fighting: false }), null);
  assert.equal(fleeRoundShouldReset(false, 'victory'), true);
  assert.equal(fleeRoundShouldReset(false, 'fled'), false);
  assert.equal(fleeRoundShouldReset(true, 'victory'), false);
});

test('SPEC-438 R8: sem resposta nova do servidor não há faixa', async () => {
  const { fleeBannerText } = await load();
  assert.equal(fleeBannerText({ fleeRound: 2, answered: false, fighting: false, resultOutcome: 'fled' }), null);
});

test('SPEC-438 R8: a regra antiga (CombateTab) falhava no cenário do achado', () => {
  // cópia congelada de `fleeResult` antes da SPEC-438: sempre "Você escapou." sem combate ativo
  const old = ({ fleeRound, answered, fighting, round }) => fleeRound === null || !answered ? null
    : !fighting ? 'Você escapou.'
      : round === fleeRound + 1 ? 'Não escapou: o inimigo ainda está no seu encalço.' : null;
  assert.equal(old({ fleeRound: 2, answered: true, fighting: false }), 'Você escapou.'); // o bug
});
