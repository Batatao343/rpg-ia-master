/** SPEC-438 R8: faixa da fuga lê o veredito do servidor (puro, testável em Node).
 *  "Você escapou." só com `combat_result.outcome == "fled"`; a fuga falha só vale na rodada seguinte. */
export interface FleeBannerInput {
  fleeRound: number | null;
  answered: boolean;
  fighting: boolean;
  round?: number | null;
  resultOutcome?: string | null;
}

export function fleeBannerText({ fleeRound, answered, fighting, round, resultOutcome }: FleeBannerInput): string | null {
  if (fleeRound === null || !answered) return null;
  if (!fighting) return resultOutcome === "fled" ? "Você escapou." : null;
  return round === fleeRound + 1 ? "Não escapou: o inimigo ainda está no seu encalço." : null;
}

/** O `fleeRound` zera também quando o combate termina por outro motivo (não "fled"). */
export function fleeRoundShouldReset(fighting: boolean, resultOutcome?: string | null): boolean {
  return !fighting && !!resultOutcome && resultOutcome !== "fled";
}
