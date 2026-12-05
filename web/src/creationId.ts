// SPEC-423 R16: o `action_id` da criação é mantido enquanto DONO e CORPO forem os mesmos e só é
// trocado depois de `state`, de mudança de corpo, de troca de conta ou de logout. Assim um clique
// repetido depois de um resultado desconhecido (queda, 429/409 esgotados) cai no recibo/replay do
// servidor em vez de criar a 2ª partida. Sem usuário identificado ("legacy", perfil local) cada
// clique tem id novo, como antes desta spec.
let last: { owner: string; body: string; actionId: string } | null = null;

export function creationActionId(owner: string, body: string, fresh: () => string = () => crypto.randomUUID()): string {
  if (owner !== "legacy" && last && last.owner === owner && last.body === body) return last.actionId;
  const actionId = fresh();
  last = { owner, body, actionId };
  return actionId;
}

/** Criação concluída (`state`): o próximo clique é outra partida. */
export function forgetCreation() { last = null; }
