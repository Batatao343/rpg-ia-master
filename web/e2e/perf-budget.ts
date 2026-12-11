// SPEC-459: regra de orçamento do perf e2e (effects.spec.ts) como função pura, sem importar o Playwright
// para a suíte Node (web/tests/perf-budget.test.mjs) carregá-la. Os números são os de sempre (SPEC-345/443).
export const DEV_LONG_TASK_FLOOR_MS = 250;
export const DEV_LONG_TASK_SLACK_MS = 100;
export const DEV_P90_FLOOR_MS = 33.4;
export const DEV_P90_FACTOR = 2.1;
export const STRICT_LONG_TASK_MS = 50;
export const STRICT_P95_MS = 16.7;
export const CPU_THROTTLE = 4;

export type FlowSample = {
  flow: string; effects: "on" | "off"; frames: number; frameP50Ms: number; frameP90Ms: number;
  frameP95Ms: number; maxFrameMs: number; slowFrames: number; longTasks: string[]; maxLongTaskMs: number;
  /** quadros ordenados, já sem os 2 primeiros (como o p90 por amostra) */
  frameMs: number[];
};

export const q = (sorted: number[], p: number) =>
  Math.round((sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))] ?? 0) * 10) / 10;

const pooled = (samples: FlowSample[], p: number) => q(samples.flatMap((s) => s.frameMs).sort((a, b) => a - b), p);
const maxLong = (samples: FlowSample[]) => Math.max(0, ...samples.map((s) => s.maxLongTaskMs));
const fmt = (n: number) => String(Math.round(n * 100) / 100);

/** Violações (lista vazia = passa). Dev: p90 dos quadros somados e maior long task; estrito: toda amostra `on`. */
export function perfVerdict(off: FlowSample[], on: FlowSample[], strict: boolean): string[] {
  const flow = on[0]?.flow ?? off[0]?.flow ?? "?";
  const out: string[] = [];
  if (strict) {
    for (const s of on) {
      if (!(s.maxLongTaskMs <= STRICT_LONG_TASK_MS)) out.push(`${flow}: long task com efeitos ${s.maxLongTaskMs} > ${STRICT_LONG_TASK_MS}`);
      const p95 = q(s.frameMs, 0.95);
      if (!(p95 <= STRICT_P95_MS)) out.push(`${flow}: frame p95 com efeitos ${fmt(p95)} > ${STRICT_P95_MS}`);
    }
    return out;
  }
  const longLimit = Math.max(DEV_LONG_TASK_FLOOR_MS, maxLong(off) + DEV_LONG_TASK_SLACK_MS);
  if (!(maxLong(on) <= longLimit)) out.push(`${flow}: long task (dev) ${maxLong(on)} > ${fmt(longLimit)}`);
  const p90Limit = Math.max(DEV_P90_FLOOR_MS, pooled(off, 0.9) * DEV_P90_FACTOR);
  const p90 = pooled(on, 0.9);
  if (!(p90 <= p90Limit)) out.push(`${flow}: frame p90 (dev) ${fmt(p90)} > ${fmt(p90Limit)}`);
  return out;
}

/** Resumo do p90 somado de cada lado, para o log EFFECTS_PERF. */
export const pooledP90 = (samples: FlowSample[]) => pooled(samples, 0.9);
