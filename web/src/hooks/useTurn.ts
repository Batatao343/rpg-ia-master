import { useCallback, useRef, useState } from "react";
import * as api from "../api";
import { safeStorage } from "../safeStorage";
import { preparePendingWithOrigin, loadPending, clearPending, clearPendingIfOwn, shouldClearPending } from "../pendingOperation";
import { lockTurn, turnLocked, unlockTurn } from "../turnLock";
import { looksDegraded } from "../lib";
import { isMobileViewport } from "../workspace/mobileSurface";
import type { ActionOptions, GameResponse } from "../types";
import type { BannerState } from "../components/Banner";
import { TurnLatencyTracker, reportClientLatency } from "../lib/turnLatency";
import { errMsg, errRequestId } from "../lib/errorMessages";
import { publishRejectedPlay } from "../lib/rejectedPlay";
import {
  IDLE_TURN, PHASE_TEXTS, ROUTE_TEXTS, addPhase, nextOpening, nextStage,
  type OpeningMemo, type TurnWait,
} from "../turnWait";
import { LS_KEY, type AppCore } from "./core";

/** Turno (SPEC-392 R3, extraído do `App`): estado `turn`, stream, `handleAction`, retry e descarte. Refs privados. */
export function useTurn(core: AppCore, deps: {
  loadHistory: (gid: string, generation: number) => Promise<void>;
  refreshBalance: (expectedOwner: string, generation: number) => Promise<void>;
}) {
  const { busy, authRequired, setLog, setData, setPending, setBusy, setThinking, setBanner, pushLog,
    session: sessionRef, owner: ownerRef, gameId: gameIdRef, logSeq: logSeqRef } = core;
  const { loadHistory, refreshBalance } = deps;
  const [turn, setTurn] = useState<TurnWait>(IDLE_TURN);
  const turnToken = useRef(0);
  const retryBypass = useRef(false);
  const retrying = useRef(false);
  const openingMemo = useRef<OpeningMemo>({ gid: "", seen: false, loc: "" });
  const resetTurn = useCallback(() => setTurn(t => ({ ...IDLE_TURN, seq: t.seq })), []);
  const volatileWarned = useRef(false);
  const simNoticed = useRef(false);

  /** SPEC-320 R11: a narração abre capítulo (capitular)? 1ª da sessão ou 1ª após trocar de local. */
  function markOpening(r: GameResponse): boolean {
    const next = nextOpening(openingMemo.current, r.game_id || gameIdRef.current || "",
      r.world?.location_id || r.world?.location || "", r.message ?? "");
    openingMemo.current = next.memo;
    return next.opening;
  }

  /** Avisos de "Modo simulado"/"Modo degradado" (turno e abertura ao vivo, SPEC-423 P3-5). */
  function noteDegraded(r: GameResponse) {
    if (!r.combat_simulation?.enabled && r.simulated && !simNoticed.current) {
      simNoticed.current = true;
      setBanner({
        msg: isMobileViewport(window.innerWidth)
          ? "Modo simulado: história fictícia (sem IA real)."
          : "Modo simulado: história fictícia para testar a interface. Adicione GOOGLE_API_KEY no .env para a IA real.",
        kind: "warn",
      });
    } else if (!r.simulated && looksDegraded(r.message)) {
      setBanner({
        msg: "Modo degradado: defina GOOGLE_API_KEY no .env para o narrador responder de verdade.",
        kind: "warn",
      });
    }
  }

  function onTurn(r: GameResponse): number {
    const generation = sessionRef.current;
    const entryId = logSeqRef.current++;
    gameIdRef.current = r.game_id || gameIdRef.current;
    if (gameIdRef.current) safeStorage.set(LS_KEY, gameIdRef.current);

    const opening = markOpening(r);
    // Cria entrada com streaming=true, que ativa efeito typewriter
    setLog((prev) => [
      ...prev,
      { id: entryId, text: r.message, role: "narrator", type: r.message_type || "STORY", speaker: r.speaker ?? null,
        streaming: true, visual: r.visual?.cue, opening,
        // Fim REAL da animação (SPEC-235 R7), não um timer fixo que corta textos longos.
        onTypewriterDone: () => {
          if (sessionRef.current !== generation) return;
          setLog(p => p.map(entry => entry.id === entryId
            ? { ...entry, streaming: false, onTypewriterDone: undefined } : entry));
        } }
    ]);

    setData(r);
    noteDegraded(r);
    return entryId;
  }

  // spec streaming-turno-sse (R4): chunks do servidor alimentam UMA entrada
  // "streaming" do log; o typewriter revela o texto conforme ele cresce.
  const streamEntryId = useRef<number | null>(null);
  const pendingVisual = useRef<GameResponse["visual"] | null>(null);

  /** O id da entrada de stream é alocado de forma SÍNCRONA (o updater do setLog roda depois): evita perder
   *  `replace`/erro que chegam no mesmo tick do primeiro chunk. */
  function ensureStreamId(): number {
    if (streamEntryId.current === null) streamEntryId.current = logSeqRef.current++;
    return streamEntryId.current;
  }

  function attachStreamVisual(visual: GameResponse["visual"]) {
    pendingVisual.current = visual;
    if (!visual.cue) return;
    const id = ensureStreamId();
    setLog((prev) => {
      const idx = prev.findIndex((e) => e.id === id);
      if (idx >= 0) {
        const entry = prev[idx];
        return [...prev.slice(0, idx), { ...entry, visual: visual.cue }, ...prev.slice(idx + 1)];
      }
      return [...prev, { id, text: "", role: "narrator" as const,
        type: "STORY" as const, streaming: true, visual: visual.cue }];
    });
  }

  /** SPEC-316: `replace` traz o texto final INTEIRO (guard/recibo mudou a prosa); nunca anexa. */
  function replaceStreamText(text: string) {
    const id = streamEntryId.current;
    if (id === null) return;
    setLog((prev) => prev.map((e) => (e.id === id ? { ...e, text } : e)));
  }

  /** SPEC-319: o servidor pediu para descartar o parcial (fallback de provider): recomeça a entrada. */
  function resetStreamText() {
    const id = streamEntryId.current;
    if (id === null) return;
    setLog((prev) => prev.map((e) => (e.id === id ? { ...e, text: "" } : e)));
  }

  function appendChunk(chunk: string, done: boolean, live: boolean = false) {
    if (done) return;
    setTurn(t => (t.gotChunk ? t : { ...t, gotChunk: true }));
    const id = ensureStreamId();
    setLog((prev) => {
      const idx = prev.findIndex((e) => e.id === id);
      if (idx < 0) {
        return [...prev, { id, text: chunk, role: "narrator" as const,
          type: "STORY" as const, streaming: true, live, visual: pendingVisual.current?.cue }];
      }
      const entry = prev[idx];
      return [...prev.slice(0, idx),
        { ...entry, text: entry.text + chunk, live: entry.live || live }, ...prev.slice(idx + 1)];
    });
  }

  function finishStreamEntry(r: GameResponse): number | null {
    const id = streamEntryId.current;
    streamEntryId.current = null;
    const opening = id === null ? false : markOpening(r);
    setLog((prev) => {
      const idx = id === null ? -1 : prev.findIndex((e) => e.id === id);
      if (idx < 0) return prev; // nenhum chunk chegou — onTurn cuida
      const entry = prev[idx];
      return [
        ...prev.slice(0, idx),
        { ...entry, text: r.message, type: r.message_type || "STORY", speaker: r.speaker ?? null, streaming: false,
          visual: entry.visual ?? r.visual?.cue, opening, unsaved: false },
        ...prev.slice(idx + 1),
      ];
    });
    pendingVisual.current = null;
    return id;
  }

  /** SPEC-423 R16: a abertura ao vivo reaproveita a entrada de stream do turno (mesmos deltas, `reset`,
   *  `replace`, visual). O `gameId` só é atribuído aqui, quando o `state` (já salvo) chegou. */
  const opening = {
    appendChunk, resetStreamText, replaceStreamText, attachStreamVisual,
    finish(r: GameResponse, hadChunks: boolean): number | null {
      if (!hadChunks) return onTurn(r);
      gameIdRef.current = r.game_id || gameIdRef.current;
      if (gameIdRef.current) safeStorage.set(LS_KEY, gameIdRef.current);
      const id = finishStreamEntry(r);
      setData(r);
      noteDegraded(r);
      return id;
    },
    /** `error` depois do texto: a narração fica na tela com o selo "não salvo" (SPEC-320). */
    markUnsaved() {
      const shown = streamEntryId.current;
      streamEntryId.current = null; pendingVisual.current = null;
      if (shown !== null) setLog(prev => prev.map(e => (e.id === shown ? { ...e, streaming: false, unsaved: true } : e)));
    },
    /** Queda/fallback: some o texto parcial (o POST com o mesmo `action_id` devolve o estado). */
    dropPartial() {
      const orphan = streamEntryId.current;
      streamEntryId.current = null; pendingVisual.current = null;
      if (orphan !== null) setLog(prev => prev.filter(e => e.id !== orphan));
    },
  };

  async function refreshTurnCost(gid: string, operationId: string, entryId: number | null,
                                 generation: number, expectedOwner: string) {
    if (entryId === null || !authRequired) return;
    try {
      const result = await api.getTurnCost(gid, operationId);
      if (sessionRef.current !== generation || ownerRef.current !== expectedOwner || gameIdRef.current !== gid) return;
      if (result.history_id) setLog(prev => prev.map(entry => entry.id === entryId
        ? { ...entry, historyId: result.history_id ?? undefined, costMilli: result.cost_milli,
            technicalCostUsd: result.technical_cost_usd, technicalCostExact: result.technical_cost_exact } : entry));
    } catch { /* optional read model: story remains visible */ }
    void refreshBalance(expectedOwner, generation);
  }

  async function handleAction(text: string, options: ActionOptions = {}) {
    const bypass = retryBypass.current; retryBypass.current = false; // retry de stream pendurado: `busy` do closure é velho
    if (((busy || turnLocked()) && !bypass) || !text.trim() || !gameIdRef.current) return; // I2: trava síncrona
    const gid = gameIdRef.current, generation = sessionRef.current, user = ownerRef.current;
    const token = ++turnToken.current; // "Tentar de novo" que recupera o turno invalida este fluxo (sem duplicar)
    const active = () => sessionRef.current === generation && gameIdRef.current === gid && turnToken.current === token;
    setBusy(true); setThinking(true);
    setTurn(t => ({ ...IDLE_TURN, seq: t.seq + 1, stage: nextStage("idle", "submit") }));
    lockTurn(token); // solta no `finally` (toda saída passa por ele) e nos pontos que fazem `setBusy(false)` do turno
    let opId: string | null = null, echoId: number | null = null;
    try {
      const old = loadPending(user, gid);
      if (old && old.payload.input_text !== text) throw new Error("Resolva a ação pendente antes de enviar outra.");
      const { operation, created } = await preparePendingWithOrigin(user, gid, text, { ...options });
      opId = operation.operation_id;
      setPending(operation);
      if (operation.volatile && !volatileWarned.current) {
        volatileWarned.current = true;
        setBanner({ msg: "O armazenamento do navegador está bloqueado: sua retomada não sobrevive a recarga.", kind: "warn" });
      }
      const requestOptions = { ...operation.payload, action_id: operation.operation_id } as ActionOptions;
      if (!created) { // SPEC-420: operação recém-criada o servidor não conhece; só pending existente consulta.
        const status = await api.getOperation(gid, operation.operation_id);
        if (status.status === "completed") {
          clearPending(user, gid);
          if (active()) {
            setPending(null);
            const restored = await api.getState(gid);
            if (!active()) return;
            setData(restored);
            await loadHistory(gid, generation);
          }
          return;
        }
        if (status.status === "running") throw new Error("Esta ação ainda está sendo processada. Consulte novamente em instantes.");
      }
      pendingVisual.current = null;
      // Retry depois de "não salvo": remove a narração órfã e o eco da ação (o mesmo action_id volta a rodar).
      setLog(prev => {
        const at = prev.findIndex(e => e.unsaved);
        if (at < 0) return prev;
        const echo = at > 0 && prev[at - 1].role === "player" ? at - 1 : at;
        return [...prev.slice(0, echo), ...prev.slice(at + 1)];
      });
      // P1-1: um fluxo antigo (já invalidado) nunca apaga o pending de um turno mais novo.
      const clearOwnPending = () => { clearPendingIfOwn(user, gid, operation.operation_id); };
      echoId = pushLog(operation.payload.input_text, "player", "STORY");
      setTurn(t => ({ ...t, ledger: addPhase(t.ledger, PHASE_TEXTS.campaign_manager) }));
      let hadChunks = false, replaced = false;
      const latency = new TurnLatencyTracker(operation.operation_id, "stream");
      const reportLatency = () => void reportClientLatency(latency.summary(), api.sendClientLatency);
      try {
        latency.submit();
        const r = await api.sendActionStream(operation.payload.input_text, gid, {
          onAck: () => { latency.firstBytes(); if (active()) setTurn(t => ({ ...t, acked: true })); },
          onEvent: (name, payload) => latency.event(name, payload),
          onPhase: node => { if (active()) setTurn(t => ({ ...t, ledger: addPhase(t.ledger, PHASE_TEXTS[node] ?? null) })); },
          onRoute: route => {
            if (active()) setTurn(t => ({ ...t, ledger: addPhase(t.ledger, ROUTE_TEXTS[route] ?? PHASE_TEXTS.storyteller) }));
          },
          onVisual: visual => { if (active()) attachStreamVisual(visual); },
          onChunk: (chunk, done, live) => {
            if (active()) {
              if (!done) hadChunks = true;
              // SPEC-316: `done` = narração entregue, turno ainda NÃO salvo → selo "registrando…" até o `state`.
              else if (hadChunks) setTurn(t => ({ ...t, stage: nextStage(t.stage, "narrative-done") }));
              appendChunk(chunk, done, live);
            }
          },
          onReset: () => { if (active()) { replaced = true; resetStreamText(); } },
          onReplace: text => { if (active()) { replaced = true; replaceStreamText(text); } },
        }, requestOptions);
        clearOwnPending();
        reportLatency();
        if (!active()) return;
        setPending(null);
        setTurn(t => ({ ...t, delivered: hadChunks && !replaced })); // SPEC-427 R9
        const entryId = hadChunks ? finishStreamEntry(r) : onTurn(r);
        if (hadChunks) setData(r);
        void refreshTurnCost(gid, operation.operation_id, entryId, generation, user);
      } catch (error) {
        if (!active()) return;
        if (error instanceof api.HttpError && error.narrativeShown) {
          // SPEC-316 R5/SPEC-320 R13: a narração JÁ foi mostrada e o turno falhou depois — mantém o texto
          // ("não salvo"), preserva o pending e deixa "Tentar de novo" reenviar com o mesmo action_id.
          // Recusa definitiva (4xx) nunca passa: descarta o pending e esconde o retry.
          const definitive = error.status < 500 && shouldClearPending(error.status, error.code);
          const shown = streamEntryId.current;
          streamEntryId.current = null; pendingVisual.current = null;
          if (shown !== null) setLog(prev => prev.map(e => (e.id === shown ? { ...e, streaming: false, unsaved: true } : e)));
          if (definitive) { clearOwnPending(); setPending(null); }
          else setTurn(t => ({ ...t, stage: nextStage(t.stage, "error-after-narration") }));
          throw error;
        }
        // SPEC-437 R6: os provedores acabaram de esgotar; o fallback POST repetiria a rodada inteira.
        if (error instanceof api.HttpError && error.code === "narration_unavailable") throw error;
        if (error instanceof api.HttpError && error.status < 500) {
          // A definitive refusal can never be retried as-is: release the input (SPEC-235 R2).
          if (shouldClearPending(error.status, error.code)) {
            clearOwnPending(); setPending(null);
            // Preserva status/code (SPEC-205 R9: `invalid_target` refaz a mira com o estado novo).
            const refused = new api.HttpError(error.status, error.code,
              error.message + " A ação pendente foi descartada; você pode enviar uma nova.");
            refused.playIndex = error.playIndex; refused.cardId = error.cardId; // SPEC-363 R21
            throw refused;
          }
          throw error;
        }
        const orphan = streamEntryId.current;
        streamEntryId.current = null; pendingVisual.current = null;
        if (orphan !== null) setLog(prev => prev.filter(e => e.id !== orphan));
        const post = new TurnLatencyTracker(operation.operation_id, "post");
        post.submit();
        const r = await api.sendAction(operation.payload.input_text, gid, requestOptions);
        post.completePost();
        void reportClientLatency(post.summary(), api.sendClientLatency);
        clearOwnPending();
        if (active()) { setPending(null); const entryId = onTurn(r);
          void refreshTurnCost(gid, operation.operation_id, entryId, generation, user); }
      }
    } catch (error) {
      // SPEC-420 R5: erro sem narração com o pending ainda gravado → tira o eco que este fluxo empurrou (a retomada o refaz).
      const shown = error instanceof api.HttpError && error.narrativeShown;
      if (active() && echoId !== null && !shown && opId !== null && loadPending(user, gid)?.operation_id === opId) {
        const mine = echoId; setLog(prev => prev.filter(e => e.id !== mine));
      }
      if (active() && !shown && opId !== null && error instanceof api.HttpError && error.code === "narration_unavailable") {
        clearPendingIfOwn(user, gid, opId); setPending(null); // a ação volta ao campo; o pending a duplicaria
      }
      if (active()) {
        const failure: BannerState = { msg: "Ação não confirmada: " + errMsg(error), kind: "error", requestId: errRequestId(error),
          restoreInput: error instanceof api.HttpError && error.code === "narration_unavailable" && !shown ? text : undefined };
        setBanner(failure);
        setTurn(t => ({ ...t, error: failure })); // o último erro fica na linha de status até o próximo turno (R10)
      }
      // SPEC-205 R9: alvo velho — refaz a mira com o estado novo do servidor.
      if (error instanceof api.HttpError && error.code === "invalid_target" && active()) {
        publishRejectedPlay({ playIndex: error.playIndex, cardId: error.cardId });
        try { const fresh = await api.getState(gid); if (active()) setData(fresh); } catch { /* o banner já explica */ }
      }
    } finally {
      unlockTurn(token);
      if (active()) {
        setThinking(false); setBusy(false);
        // state (ou erro sem narração) destrava; só "falhou depois da narração" permanece para o retry.
        setTurn(t => (t.stage === "failed-after-narration" ? t : { ...IDLE_TURN, seq: t.seq, error: t.error, delivered: t.delivered }));
      }
    }
  }

  /** "Tentar de novo" (SPEC-320 R3/R13): reaproveita o pending por operation_id — nunca cria envio novo. */
  async function retryTurn() {
    const gid = gameIdRef.current;
    if (!gid || retrying.current) return; // F-2: duplo clique enquanto getOperation voa
    retrying.current = true;
    try { await retryTurnInner(gid); } finally { retrying.current = false; }
  }

  async function retryTurnInner(gid: string) {
    const pending = loadPending(ownerRef.current, gid);
    if (!pending) return;
    if (!busy) { void handleAction(pending.payload.input_text); return; }
    // Turno ainda em voo: pergunta ao servidor pelo mesmo operation_id em vez de reenviar.
    try {
      const status = await api.getOperation(gid, pending.operation_id);
      if (status.status === "completed") {
        const generation = sessionRef.current;
        turnToken.current++; // o fluxo SSE ainda em voo passa a ser ignorado
        streamEntryId.current = null; pendingVisual.current = null;
        clearPending(ownerRef.current, gid); setPending(null);
        const restored = await api.getState(gid);
        if (sessionRef.current !== generation || gameIdRef.current !== gid) return;
        setData(restored);
        await loadHistory(gid, generation); // só destrava depois do histórico (o setLog dele não pisa em ação nova)
        if (sessionRef.current === generation) { resetTurn(); setThinking(false); setBusy(false); unlockTurn(); }
      } else if (status.status === "running") {
        setBanner({ msg: "O turno ainda está em andamento no servidor; continue esperando.", kind: "info" });
      } else {
        // `unknown`/`failed`: o fluxo está pendurado. Abandona o SSE e repete o MESMO action_id (idempotente).
        turnToken.current++;
        streamEntryId.current = null; pendingVisual.current = null;
        // F-3: some a narração em voo e o eco do envio abandonado (o reenvio empurra o seu).
        setLog(prev => {
          const kept = prev.filter(e => e.role !== "narrator" || !e.streaming);
          const echo = kept.map(e => e.role === "player" && e.text === pending.payload.input_text).lastIndexOf(true);
          return echo < 0 ? kept : [...kept.slice(0, echo), ...kept.slice(echo + 1)];
        });
        setThinking(false); setBusy(false); resetTurn();
        setBanner({ msg: "O turno não respondeu; reenviando a mesma ação.", kind: "warn" });
        retryBypass.current = true;
        void handleAction(pending.payload.input_text);
      }
    } catch (error) {
      setBanner({ msg: "Não consegui consultar o turno: " + errMsg(error), kind: "warn", requestId: errRequestId(error) });
    }
  }

  function discardPending() {
    const gid = gameIdRef.current;
    if (!gid) return;
    clearPending(ownerRef.current, gid);
    setPending(null);
    resetTurn();
    setBanner({ msg: "Ação pendente descartada. Você pode enviar uma nova ação.", kind: "warn" });
  }

  return { turn, resetTurn, onTurn, handleAction, retryTurn, discardPending, opening };
}

/** Entrada de stream do turno, reaproveitada pela abertura ao vivo (SPEC-423 R16). */
export type OpeningStream = ReturnType<typeof useTurn>["opening"];
