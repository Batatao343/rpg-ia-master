// SPEC-459: regra de orçamento do perf e2e (effects.spec.ts) como função pura.
// Oráculo de equivalência: com amostras repetidas a decisão nova é igual à regra antiga.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { fileURLToPath } from 'node:url';

const here = (rel) => fileURLToPath(new URL(rel, import.meta.url));

async function load(entry) {
  const { outputFiles } = await build({ entryPoints: [here(entry)], bundle: true, write: false,
    format: 'esm', platform: 'neutral', logLevel: 'silent' });
  return import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}#${Math.random()}`);
}

const mod = await load('../e2e/perf-budget.ts');

// Regra antiga, copiada de web/e2e/effects.spec.ts (antes da SPEC-459): q em :489, frames em :514, checkPerf em :521-532.
const q = (sorted, p) => Math.round((sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] ?? 0) * 10) / 10;
function oldRule(offFrames, offLong, onFrames, onLong, strict) {
  const on = [...onFrames].sort((a, b) => a - b);
  const off = [...offFrames].sort((a, b) => a - b);
  const fails = [];
  if (strict) {
    if (!(onLong <= 50)) fails.push('long');
    if (!(q(on, 0.95) <= 16.7)) fails.push('p95');
  } else {
    if (!(onLong <= Math.max(250, offLong + 100))) fails.push('long');
    if (!(q(on, 0.9) <= Math.max(33.4, q(off, 0.9) * 2.1))) fails.push('p90');
  }
  return fails;
}

const sample = (effects, frames, maxLongTaskMs = 0) => ({
  flow: 'f', effects, frameMs: [...frames].sort((a, b) => a - b), maxLongTaskMs,
});
const kind = (violations) => violations.map((v) => (v.includes('long task') ? 'long' : v.includes('p95') ? 'p95' : 'p90'));
const fill = (n, base, slowCount = 0, slow = 50) => Array.from({ length: n }, (_, i) => (i < slowCount ? slow : base));

test('constantes_iguais_as_de_hoje (I1)', () => {
  assert.equal(mod.DEV_LONG_TASK_FLOOR_MS, 250);
  assert.equal(mod.DEV_LONG_TASK_SLACK_MS, 100);
  assert.equal(mod.DEV_P90_FLOOR_MS, 33.4);
  assert.equal(mod.DEV_P90_FACTOR, 2.1);
  assert.equal(mod.STRICT_LONG_TASK_MS, 50);
  assert.equal(mod.STRICT_P95_MS, 16.7);
  assert.equal(mod.CPU_THROTTLE, 4);
});

// [descricao, off frames, off long, on frames, on long, strict]
const casos = [
  ['dev: piso 33.4 ativo, on igual ao piso passa', fill(20, 10), 0, fill(20, 33.4), 0, false],
  ['dev: piso 33.4 ativo, on acima do piso falha', fill(20, 10), 0, fill(20, 33.5), 0, false],
  ['dev: multiplicador 2.1 ativo, igual ao limite passa', fill(20, 20), 0, fill(20, 42), 0, false],
  ['dev: multiplicador 2.1 ativo, limite + 0.1 falha', fill(20, 20), 0, fill(20, 42.1), 0, false],
  ['dev: piso de long task 250 igual passa', fill(20, 10), 0, fill(20, 10), 250, false],
  ['dev: piso de long task 250 + 1 falha', fill(20, 10), 0, fill(20, 10), 251, false],
  ['dev: off long 300 sobe limite para 400, igual passa', fill(20, 10), 300, fill(20, 10), 400, false],
  ['dev: off long 300, on 401 falha', fill(20, 10), 300, fill(20, 10), 401, false],
  ['dev: 16.8 off x 2.1 = 35.28, on 33.3 passa', fill(15, 16.8), 0, fill(15, 33.3), 0, false],
  ['dev: 16.8 off, on 50 falha (assinatura do CI)', fill(15, 16.8), 0, fill(15, 16.8, 2, 50), 0, false],
  ['estrito: p95 16.7 passa', fill(10, 10), 0, fill(10, 16.7), 0, true],
  ['estrito: p95 16.8 falha', fill(10, 10), 0, fill(10, 16.8), 0, true],
  ['estrito: long task 50 passa', fill(10, 10), 0, fill(10, 10), 50, true],
  ['estrito: long task 51 falha', fill(10, 10), 0, fill(10, 10), 51, true],
  ['lista de 101 quadros, dev, p90 no limite', fill(101, 16.7), 0, fill(101, 33.4), 0, false],
  ['lista de 101 quadros com 11 lentos falha', fill(101, 16.7), 0, fill(101, 16.7, 11, 50), 0, false],
  ['lista de 101 quadros com 10 lentos passa no p90', fill(101, 16.7), 0, fill(101, 16.7, 10, 50), 0, false],
  ['lista de 15 quadros estrito', fill(15, 10), 0, fill(15, 16.7, 1, 16.8), 0, true],
];

test('equivalencia_tabela (I2): amostras repetidas decidem como a regra antiga', () => {
  assert.ok(casos.length >= 12);
  for (const [nome, offF, offL, onF, onL, strict] of casos) {
    const novo = kind(mod.perfVerdict([sample('off', offF, offL), sample('off', offF, offL)],
      [sample('on', onF, onL), sample('on', onF, onL)], strict));
    assert.deepEqual([...new Set(novo)].sort(), oldRule(offF, offL, onF, onL, strict).sort(), nome);
  }
});

test('mensagem: nomeia o fluxo, a metrica e o limite', () => {
  const v = mod.perfVerdict([sample('off', fill(15, 16.8))], [sample('on', fill(15, 16.8, 2, 50))], false);
  assert.deepEqual(v, ['f: frame p90 (dev) 50 > 35.28']);
});

test('abba_soma_quadros: p90 sobre os quadros somados das duas amostras', () => {
  const off = [sample('off', fill(100, 16.7)), sample('off', fill(100, 16.7))];
  const um = [sample('on', fill(100, 16.7, 15)), sample('on', fill(100, 16.7))];
  assert.deepEqual(mod.perfVerdict(off, um, false), []);
  const dois = [sample('on', fill(100, 16.7, 15)), sample('on', fill(100, 16.7, 15))];
  assert.deepEqual(mod.perfVerdict(off, dois, false), ['f: frame p90 (dev) 50 > 35.07']);
});

test('estrito_toda_amostra_on: uma amostra on com p95 16.8 falha', () => {
  const off = [sample('off', fill(20, 10)), sample('off', fill(20, 10))];
  const on = [sample('on', fill(20, 16.7)), sample('on', fill(20, 16.8))];
  assert.equal(mod.perfVerdict(off, on, true).length, 1);
  const ok = [sample('on', fill(20, 16.7)), sample('on', fill(20, 16.7))];
  assert.deepEqual(mod.perfVerdict(off, ok, true), []);
});

test('long task dev: maior das on contra maior das off', () => {
  const off = [sample('off', fill(20, 10), 0), sample('off', fill(20, 10), 300)];
  const on = [sample('on', fill(20, 10), 400), sample('on', fill(20, 10), 0)];
  assert.deepEqual(mod.perfVerdict(off, on, false), []);
  const on2 = [sample('on', fill(20, 10), 401), sample('on', fill(20, 10), 0)];
  assert.equal(mod.perfVerdict(off, on2, false).length, 1);
});
