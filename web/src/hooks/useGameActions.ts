import { useCallback } from "react";
import * as api from "../api";
import type { LevelUpPick } from "../components/LevelUpModal";
import { errMsg, errRequestId } from "../lib/errorMessages";
import type { AppCore } from "./core";

/** Ações de jogo fora do turno (SPEC-392 R4, extraído do `App`): equipar, espólio, Cartas, level up e morte. */
export function useGameActions(core: AppCore, deps: { loadHistory: (gid: string, generation: number) => Promise<void> }) {
  const { busy, setBusy, setData, setBanner, session: sessionRef, gameId: gameIdRef } = core;
  const { loadHistory } = deps;
  const handleUiError = useCallback((message: string, requestId?: string) => {
    setBanner({ msg: message, kind: "error", requestId });
  }, [setBanner]); // setBanner é o setter estável do useState: identidade igual à de `[]` (SPEC-392)

  // Fase 4.3: equipar/desequipar e recarregar o estado completo (AC/ataque derivam).
  async function handleEquip(pick: { item_id?: string; unequip_slot?: string }) {
    if (busy || !gameIdRef.current) return;
    const generation = sessionRef.current, gid = gameIdRef.current;
    setBusy(true);
    try {
      await api.postEquip({ ...pick, game_id: gid });
      const r = await api.getState(gid);
      if (sessionRef.current !== generation) return;
      setData(r);
    } catch (err) {
      if (sessionRef.current !== generation) return;
      setBanner({ msg: "Não deu para equipar: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (sessionRef.current === generation) setBusy(false);
    }
  }

  // SPEC-333: espólio de Cartas / Forja. A regra mora no servidor; o estado canônico volta do GET
  // (os blocos `espolio_pendente`/`forja` somem sozinhos quando a ação é aceita).
  async function handleCardReward(request: api.CardRewardRequest): Promise<{ ok: boolean; message: string }> {
    if (busy || !gameIdRef.current) return { ok: false, message: "Aguarde a ação em andamento." };
    const generation = sessionRef.current, gid = gameIdRef.current;
    try {
      const done = await api.postCardReward(request, gid);
      try {
        const r = await api.getState(gid);
        if (sessionRef.current === generation) setData(r);
      } catch {
        // A ação já foi gravada: mescla o que a resposta trouxe em vez de fingir recusa.
        if (sessionRef.current === generation) setData((prev) => prev && prev.game_id === gid ? {
          ...prev, player_stats: { ...prev.player_stats, ...done.player_stats } } : prev);
      }
      return { ok: true, message: done.log };
    } catch (err) {
      return { ok: false, message: errMsg(err) };
    }
  }

  // SPEC-209 R4/R7: preparar Cartas. Devolve a mensagem do servidor (ou null) para a aba
  // desfazer a mudança otimista; o estado canônico volta sempre do GET.
  async function handlePrepareCards(prepared: string[]): Promise<string | null> {
    if (busy || !gameIdRef.current) return "Aguarde a ação em andamento.";
    const generation = sessionRef.current, gid = gameIdRef.current;
    try {
      const done = await api.postPrepareCards({ prepared, game_id: gid });
      try {
        const r = await api.getState(gid);
        if (sessionRef.current === generation) setData(r);
      } catch {
        // A preparação já foi gravada: um GET falho não pode virar "recusado" (R13).
        if (sessionRef.current === generation) setData((prev) => prev && prev.game_id === gid ? {
          ...prev, player_stats: { ...prev.player_stats, cards: done.cards, prepared_slots: done.prepared_slots } } : prev);
      }
      return null;
    } catch (err) {
      return errMsg(err);
    }
  }

  // Fase 4.1: aplica escolha de level up e mescla o player atualizado no estado.
  async function handleLevelUp(choiceId: string, pick: LevelUpPick) {
    if (busy) return;
    const generation = sessionRef.current;
    setBusy(true);
    try {
      const r = await api.postLevelUp({ choice_id: choiceId, ...pick, game_id: gameIdRef.current });
      if (sessionRef.current !== generation) return;
      setData((prev) =>
        prev ? { ...prev, player_stats: { ...prev.player_stats, ...r.player_stats } } : prev
      );
    } catch (err) {
      if (sessionRef.current !== generation) return;
      setBanner({ msg: "Escolha recusada: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (sessionRef.current === generation) setBusy(false);
    }
  }

  // spec checkpoints-morte (D2): resolve a tela de morte (continuar / aceitar).
  async function handleDeathChoice(choice: "continue" | "accept") {
    if (busy) return;
    const generation = sessionRef.current;
    setBusy(true);
    try {
      const r = await api.resolveDeath(gameIdRef.current, choice);
      if (sessionRef.current !== generation) return;
      setData(r);
      if (r.game_id) await loadHistory(r.game_id, generation);
    } catch (err) {
      if (sessionRef.current !== generation) return;
      setBanner({ msg: "A Roda hesitou: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (sessionRef.current === generation) setBusy(false);
    }
  }

  return { handleUiError, handleEquip, handleCardReward, handlePrepareCards, handleLevelUp, handleDeathChoice };
}
