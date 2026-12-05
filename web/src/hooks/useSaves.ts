import { useRef, useState } from "react";
import * as api from "../api";
import { safeStorage } from "../safeStorage";
import { loadPending, clearPending } from "../pendingOperation";
import { resetBookScroll } from "../workspace/chatSessionStore";
import { speakerFromHistory } from "../lib";
import { errMsg, errRequestId } from "../lib/errorMessages";
import type { CombatSimulatorPayload, CreatePayload, GameResponse } from "../types";
import { LS_KEY, type AppCore } from "./core";
import type { OpeningStream } from "./useTurn";

/** Carrega o histórico paginado do save para o log. Sem estado próprio: só lê/escreve no `core`. */
export async function loadHistory(core: AppCore, gid: string, generation: number) {
  const { session, logSeq, setBanner, setLog } = core;
  const entries = new Map<string, api.HistoryEntry>();
  let cursor: string | undefined;
  do {
    const page = await api.getHistory(gid, cursor);
    if (session.current !== generation) return;
    page.entries.forEach(entry => entries.set(entry.id, entry));
    cursor = page.next_cursor || undefined;
    if (page.partial_history) setBanner({ msg: "Este save antigo contém apenas o trecho de histórico preservado.", kind: "warn" });
  } while (cursor);
  if (session.current === generation) setLog([...entries.values()].map(entry => ({
    ...entry, historyId: entry.id, costMilli: entry.cost_milli, speaker: speakerFromHistory(entry),
    technicalCostUsd: entry.technical_cost_usd, technicalCostExact: entry.technical_cost_exact,
    id: logSeq.current++,
  })));
}

/** Criar/continuar/excluir/nova jornada (SPEC-383 R1 item 2). Movido de `App.tsx` sem mudar corpo. */
export function useSaves(
  core: AppCore,
  deps: {
    onTurn: (r: GameResponse) => number;
    openImageQuote: (id: string, type?: api.ImageQuote["type"], reformulation?: boolean, offerId?: string) => Promise<void>;
    resetImageQuote: () => void;
    resetTurn: () => void;
    loadHistory: (gid: string, generation: number) => Promise<void>;
    opening: OpeningStream;
  },
) {
  const { busy, setBusy, session, owner, gameId, data, setData, continueData, setScreen, setLog, setThinking,
    setBanner, setPending, setSaves } = core;
  const { onTurn, openImageQuote, resetImageQuote, resetTurn, loadHistory, opening } = deps;
  // SPEC-423 R16: ficha + `action_id` do clique, vivos até o `state` (retry reusa os dois).
  const creation = useRef<{ payload: CreatePayload; actionId: string; mode?: string; body: string } | null>(null);
  const [creationFailed, setCreationFailed] = useState(false);

  async function handleCreate(payload: CreatePayload, openingStream?: string, reuseActionId?: string) {
    if (busy) return;
    setBusy(true);
    const generation = ++session.current;
    // UMA vez por clique (stream, POST e retry). Corpo idêntico ao da tentativa anterior que não terminou
    // (laço de replay esgotou, erro): mesmo `action_id` (recibo -> replay, em execução -> 409, falhou -> reexecuta).
    const last = creation.current;
    const body = JSON.stringify(payload);
    const actionId = reuseActionId ?? (last && last.body === body ? last.actionId : crypto.randomUUID());
    creation.current = { payload, actionId, mode: openingStream, body };
    setCreationFailed(false);
    resetImageQuote();
    setScreen("play");
    setLog([]);
    setThinking(true);
    const active = () => session.current === generation;
    let hadChunks = false;
    try {
      const r = await api.requestNewGame(payload, actionId, openingStream, {
        onChunk: (chunk, done, live) => { if (active()) { if (!done) hadChunks = true; opening.appendChunk(chunk, done, live); } },
        onReset: () => { if (active()) opening.resetStreamText(); },
        onReplace: text => { if (active()) opening.replaceStreamText(text); },
        onVisual: visual => { if (active()) opening.attachStreamVisual(visual); },
        onFallback: () => { if (active()) { hadChunks = false; opening.dropPartial(); } },
      });
      if (!active()) return;
      creation.current = null;
      opening.finish(r, hadChunks);
      if (payload.generate_portrait && r.game_id) {
        void openImageQuote(r.game_id);
      }
    } catch (err) {
      if (!active()) return;
      const banner = { msg: "Falha ao criar personagem: " + errMsg(err), kind: "error" as const, requestId: errRequestId(err) };
      if (err instanceof api.HttpError && err.narrativeShown) {
        // SPEC-423 R15/R16: o texto já foi lido e a partida NÃO existe: fica na tela com "não salvo" + retry (mesmo action_id).
        opening.markUnsaved();
        setCreationFailed(true);
        setBanner(banner);
        return;
      }
      opening.dropPartial();
      setScreen("create"); // `creation` fica: o mesmo corpo reusa o `action_id` no próximo clique
      setBanner(banner);
    } finally {
      if (active()) { setThinking(false); setBusy(false); resetTurn(); }
    }
  }

  /** "Tentar de novo" depois de "não salvo": mesma ficha e mesmo `action_id` (o servidor decide entre replay e reexecução). */
  function retryCreate() {
    const last = creation.current;
    if (last) void handleCreate(last.payload, last.mode, last.actionId);
  }

  /** "Voltar à criação": larga a tentativa e a narração órfã. */
  function abandonCreate() {
    setCreationFailed(false); // `creation` fica: sem edição do corpo, o próximo clique reusa o `action_id`
    handleNew();
  }

  async function handleCreateSimulation(payload: CombatSimulatorPayload) {
    if (busy) return;
    const generation = ++session.current;
    resetImageQuote();
    setBusy(true);
    setThinking(true);
    setScreen("play");
    setLog([]);
    try {
      const response = await api.newCombatSimulator(payload);
      if (session.current !== generation) return;
      onTurn(response);
    } catch (err) {
      if (session.current !== generation) return;
      setScreen("simulator");
      setBanner({ msg: "Falha ao abrir a arena: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (session.current === generation) { setThinking(false); setBusy(false); }
    }
  }

  function handleContinue() {
    if (continueData?.game_id) void handleContinueSave(continueData.game_id);
  }

  async function handleContinueSave(gid: string) {
    if (busy) return;
    const generation = ++session.current;
    resetImageQuote(); resetTurn();
    setBusy(true);
    try {
      const r = await api.getState(gid);
      if (session.current !== generation) return;
      gameId.current = gid;
      safeStorage.set(LS_KEY, gid);
      // SPEC-347 R11.2: a memória de rolagem serve à troca de superfície, não a reabrir o save — o Livro abre no fim.
      resetBookScroll(gid);
      setScreen("play"); setLog([]); setData(r);
      const saved = loadPending(owner.current, gid);
      setPending(saved);
      if (saved) {
        const status = await api.getOperation(gid, saved.operation_id);
        if (session.current !== generation) return;
        if (status.status === "completed") { clearPending(owner.current, gid); setPending(null); }
      }
      await loadHistory(gid, generation);
    } catch (err) {
      if (session.current === generation) setBanner({ msg: "Não consegui abrir a campanha: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (session.current === generation) setBusy(false);
    }
  }

  async function handleDeleteSave(gid: string) {
    if (busy) return;
    setBusy(true);
    try {
      await api.deleteSave(gid);
      if (gameId.current === gid) {
        gameId.current = null;
        safeStorage.remove(LS_KEY);
      }
      const list = await api.getSaves();
      setSaves(list);
      if (list.length === 0) setScreen("create");
    } catch (err) {
      setBanner({ msg: "Não consegui excluir: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      setBusy(false);
    }
  }

  function handleNew() {
    if (busy) return;
    session.current++;
    setCreationFailed(false);
    resetImageQuote(); resetTurn();
    setPending(null);
    setScreen(data?.combat_simulation?.enabled ? "simulator" : "create");
    setData(null);
  }

  return { handleCreate, handleCreateSimulation, handleContinue, handleContinueSave, handleDeleteSave, handleNew,
    creationFailed, retryCreate, abandonCreate };
}
