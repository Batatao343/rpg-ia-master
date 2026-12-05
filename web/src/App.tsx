import { useCallback, useRef, useState } from "react";
import { AnimatePresence, motion, MotionConfig, useReducedMotion } from "motion/react";
import * as api from "./api";
import type { PendingOperation } from "./pendingOperation";
import { safeStorage } from "./safeStorage";
import type { GameResponse, LogEntry, SaveSummary } from "./types";
import { Banner, type BannerState } from "./components/Banner";
import { CreateScreen } from "./components/CreateScreen";
import { PlayScreen } from "./components/PlayScreen";
import { SaveScreen } from "./components/SaveScreen";
import { EmberField } from "./components/EmberField";
import { DeathModal } from "./components/DeathModal";
import type { LevelUpPick } from "./components/LevelUpModal";
import { CombatSimulatorScreen } from "./components/CombatSimulatorScreen";
import { AuthScreen } from "./components/AuthScreen";
import { errMsg, errRequestId } from "./lib/errorMessages";
import { LS_KEY, type AppCore, type Screen } from "./hooks/core";
import { loadHistory as loadHistoryFor, useSaves } from "./hooks/useSaves";
import { useImageQuote } from "./hooks/useImageQuote";
import { useTurn } from "./hooks/useTurn";
import { useAccountBalance, useAuthSession, type NativeCtx } from "./hooks/useAuthSession";
import { GameActionsProvider } from "./context/GameActionsContext";
import { AccountScreen } from "./components/AccountScreen";
import { estilhasLabel } from "./lib/estilhas";

import { ImageQuoteDialog } from "./components/ImageQuoteDialog";
import { GeneratedArtCard } from "./components/GeneratedArtCard";

export function App() {
  const [screen, setScreen] = useState<Screen>("bootstrap");
  // reducedMotion="user" só desliga transform/layout; o fade de opacidade entre telas também para.
  const reduceMotion = useReducedMotion();
  const accountReturn = useRef<Screen>("saves");
  const [accountBalance, setAccountBalance] = useState<string | null>(null);
  const accountBalanceGeneration = useRef(0);
  const accountBalanceAbort = useRef<AbortController | null>(null);
  const deletionInProgress = useRef(false);
  const [data, setData] = useState<GameResponse | null>(null);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [busy, setBusy] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [banner, setBanner] = useState<BannerState | null>(null);
  const clearBanner = useCallback(() => setBanner(null), []);
  const [continueData, setContinueData] = useState<GameResponse | null>(null);
  const [saves, setSaves] = useState<SaveSummary[]>([]);
  const [authConfig, setAuthConfig] = useState<api.AuthConfig>();
  const [authRequired, setAuthRequired] = useState(false);
  const gameId = useRef<string | null>(safeStorage.get(LS_KEY));
  const logSeq = useRef(0);
  const session = useRef(0);
  const owner = useRef('legacy');
  const [pending, setPending] = useState<PendingOperation | null>(null);
  const core: AppCore = {
    screen, setScreen, data, setData, log, setLog, busy, setBusy, thinking, setThinking, banner, setBanner,
    pending, setPending, saves, setSaves, continueData, setContinueData, authRequired, setAuthRequired,
    authConfig, setAuthConfig, accountBalance, setAccountBalance,
    session, owner, gameId, logSeq, accountReturn, deletionInProgress, accountBalanceGeneration, accountBalanceAbort, pushLog,
  };
  const { refreshBalance, syncAccountBalance } = useAccountBalance(core);
  const { imageQuote, setImageQuote, imageBusy, imageError, resetImageQuote, openImageQuote,
    handleGeneratePortrait, confirmImageQuote, restorePortrait } = useImageQuote(core, refreshBalance);
  const loadHistory = (gid: string, generation: number) => loadHistoryFor(core, gid, generation);
  const { turn, resetTurn, onTurn, handleAction, retryTurn, discardPending } = useTurn(core, { loadHistory, refreshBalance });
  const { handleCreate, handleCreateSimulation, handleContinue, handleContinueSave, handleDeleteSave, handleNew } =
    useSaves(core, { onTurn, openImageQuote, resetImageQuote, resetTurn, loadHistory });
  // SPEC-193: Android back/resume. Latest-state ref so the listeners registered once never go stale.
  const nativeCtx = useRef<NativeCtx>({ screen: "bootstrap" as Screen, busy: false, pending: null as PendingOperation | null, hasSaves: false });
  // eslint-disable-next-line react-hooks/refs -- espelho do último render para listeners nativos (SPEC-193)
  nativeCtx.current = { screen, busy, pending, hasSaves: saves.length > 0 };
  const { authError, authErrorId, authNotice, setAuthError, setAuthErrorId, setAuthNotice, handleLogin,
    completeAuthenticatedSession, handleDeletionStarted, handleAccountDeleted, handleDeletionRecoveryRequired, handleLogout } =
    useAuthSession(core, nativeCtx, { resetImageQuote, resetTurn, loadHistory, refreshBalance });

  function pushLog(text: string, role: "player" | "narrator", type: LogEntry["type"]): number {
    const id = logSeq.current++;
    setLog((prev) => [...prev, { id, text, role, type }]);
    return id;
  }

  const handleUiError = useCallback((message: string, requestId?: string) => {
    setBanner({ msg: message, kind: "error", requestId });
  }, []);

  // Fase 4.3: equipar/desequipar e recarregar o estado completo (AC/ataque derivam).
  async function handleEquip(pick: { item_id?: string; unequip_slot?: string }) {
    if (busy || !gameId.current) return;
    const generation = session.current, gid = gameId.current;
    setBusy(true);
    try {
      await api.postEquip({ ...pick, game_id: gid });
      const r = await api.getState(gid);
      if (session.current !== generation) return;
      setData(r);
    } catch (err) {
      if (session.current !== generation) return;
      setBanner({ msg: "Não deu para equipar: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (session.current === generation) setBusy(false);
    }
  }

  // SPEC-333: espólio de Cartas / Forja. A regra mora no servidor; o estado canônico volta do GET
  // (os blocos `espolio_pendente`/`forja` somem sozinhos quando a ação é aceita).
  async function handleCardReward(request: api.CardRewardRequest): Promise<{ ok: boolean; message: string }> {
    if (busy || !gameId.current) return { ok: false, message: "Aguarde a ação em andamento." };
    const generation = session.current, gid = gameId.current;
    try {
      const done = await api.postCardReward(request, gid);
      try {
        const r = await api.getState(gid);
        if (session.current === generation) setData(r);
      } catch {
        // A ação já foi gravada: mescla o que a resposta trouxe em vez de fingir recusa.
        if (session.current === generation) setData((prev) => prev && prev.game_id === gid ? {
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
    if (busy || !gameId.current) return "Aguarde a ação em andamento.";
    const generation = session.current, gid = gameId.current;
    try {
      const done = await api.postPrepareCards({ prepared, game_id: gid });
      try {
        const r = await api.getState(gid);
        if (session.current === generation) setData(r);
      } catch {
        // A preparação já foi gravada: um GET falho não pode virar "recusado" (R13).
        if (session.current === generation) setData((prev) => prev && prev.game_id === gid ? {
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
    const generation = session.current;
    setBusy(true);
    try {
      const r = await api.postLevelUp({ choice_id: choiceId, ...pick, game_id: gameId.current });
      if (session.current !== generation) return;
      setData((prev) =>
        prev ? { ...prev, player_stats: { ...prev.player_stats, ...r.player_stats } } : prev
      );
    } catch (err) {
      if (session.current !== generation) return;
      setBanner({ msg: "Escolha recusada: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (session.current === generation) setBusy(false);
    }
  }

  // spec checkpoints-morte (D2): resolve a tela de morte (continuar / aceitar).
  async function handleDeathChoice(choice: "continue" | "accept") {
    if (busy) return;
    const generation = session.current;
    setBusy(true);
    try {
      const r = await api.resolveDeath(gameId.current, choice);
      if (session.current !== generation) return;
      setData(r);
      if (r.game_id) await loadHistory(r.game_id, generation);
    } catch (err) {
      if (session.current !== generation) return;
      setBanner({ msg: "A Roda hesitou: " + errMsg(err), kind: "error", requestId: errRequestId(err) });
    } finally {
      if (session.current === generation) setBusy(false);
    }
  }

  // SPEC-321 R6: cotação de retrato + imagens encomendadas moram no painel Personagem (não no topo da tela).
  const artPanel = screen === "play" && data?.game_id ? (
    <div className="art-orders">
      {!data.combat_simulation?.enabled && !data.game_over && (
        <button type="button" className="btn btn--ghost art-orders__quote" disabled={busy || imageBusy}
          onClick={() => void openImageQuote(data.game_id!, "player", Boolean(data.portrait_generation_id))}>
          {data.portrait_generation_id ? "Cotar reformulação" : "Cotar retrato"}
        </button>
      )}
      {(data.art_generations || []).some(row => row.type !== "player") && (
        <div className="image-generations" aria-label="Imagens encomendadas">
          {(data.art_generations || []).filter(row => row.type !== "player").map(row =>
            <GeneratedArtCard key={`${data.game_id}:${row.generation_id}`} gameId={data.game_id}
              generationId={row.generation_id} type={row.type as "npc" | "scene"} />)}
        </div>
      )}
    </div>
  ) : null;
  const confirmLeave = !!pending || turn.stage === "narrated" || turn.stage === "failed-after-narration";

  // eslint-disable-next-line react-hooks/refs -- dono/sessão do render que pintou a tela de Conta e a fila (SPEC-383, SPEC-427)
  const renderedOwner = owner.current;
  const renderedSession = session.current;
  return (
    <MotionConfig reducedMotion="user" transition={reduceMotion ? { duration: 0 } : undefined}>
      <div className="atmosphere" aria-hidden />
      <EmberField />
      {screen !== "play" && <Banner state={banner} onDone={clearBanner} />}
      {/* eslint-disable-next-line react-hooks/refs -- cotação só da sessão viva (SPEC-326) */}
      {imageQuote && imageQuote.session === session.current && screen === "play" &&
        <ImageQuoteDialog quote={imageQuote.quote} busy={imageBusy} error={imageError}
          onConfirm={() => void confirmImageQuote()} onCancel={() => { setImageQuote(null); if (imageQuote.enemyId) restorePortrait(); }} />}
      {screen === "play" && pending && turn.stage !== "waiting" && turn.stage !== "narrated" && <div className={"pending-operation" + (busy ? " is-busy" : "")} role="group" aria-label="Ação pendente">
        {/* SPEC-321: quando o turno falhou depois da narração, a linha de status do compositor já oferece
            "Tentar de novo" — não repete o mesmo botão aqui; fica só o descarte. */}
        {turn.stage !== "failed-after-narration" && (
          <button className="btn btn--primary" type="button" disabled={busy}
            onClick={() => void handleAction(pending.payload.input_text)}>
            Consultar / retomar ação pendente
          </button>
        )}
        <button className="btn btn--ghost pending-operation__discard" type="button" disabled={busy}
          onClick={discardPending}>
          Descartar ação pendente
        </button>
      </div>}
      {authRequired && screen !== "auth" && screen !== "play" && screen !== "account" && (
        <div className="shell-actions">
          {screen !== "bootstrap" && (
            <button className="account-shell-link btn btn--ghost" type="button" disabled={busy}
              onClick={() => { accountReturn.current = screen; setScreen("account"); }}>
              Conta{accountBalance !== null ? ` · ${estilhasLabel(accountBalance)}` : ""}
            </button>
          )}
          <button className="session-logout btn btn--ghost" disabled={busy}
            onClick={() => void handleLogout()}>
            Encerrar sessão
          </button>
        </div>
      )}
      {data?.death_pending && !data?.game_over && !data?.combat_simulation?.enabled && (
        <DeathModal
          busy={busy}
          death={data.death}
          onContinue={() => handleDeathChoice("continue")}
          onAccept={() => handleDeathChoice("accept")}
        />
      )}
      <AnimatePresence mode="wait">
        {screen === "bootstrap" ? (
          <motion.main key="bootstrap" className="create" aria-busy="true"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <p role="status" className="muted">Abrindo as Crônicas…</p>
          </motion.main>
        ) : screen === "auth" ? (
          <motion.div key="auth" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <AuthScreen busy={busy} onLogin={handleLogin} onAuthenticated={completeAuthenticatedSession}
              config={authConfig} error={authError} errorRequestId={authErrorId} notice={authNotice}
              onClearMessages={() => { setAuthError(""); setAuthErrorId(undefined); setAuthNotice(""); }} />
          </motion.div>
        ) : screen === "account" ? (
          <motion.div key="account" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <AccountScreen onBack={() => setScreen(accountReturn.current)}
              captcha={authConfig?.captcha} onBalanceChange={value => {
                if (owner.current === renderedOwner && session.current === renderedSession
                    && !deletionInProgress.current) syncAccountBalance(value);
              }} lifecycleAvailable={authConfig?.lifecycle_available ?? false}
              onDeletionStarted={handleDeletionStarted} onDeleted={handleAccountDeleted}
              onRecoveryRequired={handleDeletionRecoveryRequired} />
          </motion.div>
        ) : screen === "saves" ? (
          <motion.div
            key="saves"
            initial={{ opacity: 0, scale: 0.985 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 1.01 }}
            transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
          >
            <SaveScreen
              saves={saves}
              busy={busy}
              onContinue={handleContinueSave}
              onDelete={handleDeleteSave}
              onNew={handleNew}
              onSimulate={() => setScreen("simulator")}
              auditExport={authConfig?.lifecycle_available ?? false}
            />
          </motion.div>
        ) : screen === "create" ? (
          <motion.div
            key="create"
            initial={{ opacity: 0, scale: 0.985 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 1.01 }}
            transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
          >
            <CreateScreen
              busy={busy}
              continueData={continueData}
              onCreate={handleCreate}
              onContinue={handleContinue}
              onSimulate={() => setScreen("simulator")}
              onError={handleUiError}
            />
          </motion.div>
        ) : screen === "simulator" ? (
          <motion.div
            key="simulator"
            initial={{ opacity: 0, scale: 0.985 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0, scale: 1.01 }}
            transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
          >
            <CombatSimulatorScreen
              busy={busy}
              onStart={handleCreateSimulation}
              onBack={() => setScreen(saves.length > 0 ? "saves" : "create")}
              onError={handleUiError}
            />
          </motion.div>
        ) : (
          <motion.div className="play-shell"
            key="play"
            initial={{ y: 10 }}
            animate={{ y: 0 }}
            exit={{ y: 0 }}
            transition={{ duration: 0.55, ease: [0.16, 1, 0.3, 1] }}
          >
            {/* SPEC-383 R2.1: objeto novo a cada render (sem memo/ref/efeito): o handler é o do render que pintou o DOM. */}
            <GameActionsProvider value={{ onEquip: handleEquip, onPrepareCards: handlePrepareCards,
              onCardReward: handleCardReward, onGeneratePortrait: handleGeneratePortrait }}>
              <PlayScreen
                data={data}
                log={log}
                thinking={thinking}
                turn={turn}
                onRetryTurn={retryTurn}
                banner={<Banner state={banner} onDone={clearBanner} />}
                busy={busy}
                onAction={handleAction}
                onNew={handleNew}
                onLevelUp={handleLevelUp}
                onLogout={authRequired ? handleLogout : undefined}
                onAccount={authRequired ? () => { accountReturn.current = "play"; setScreen("account"); } : undefined}
                accountBalance={accountBalance}
                confirmLeave={confirmLeave}
                artPanel={artPanel}
                onQuoteOffer={offer => { if (data?.game_id) void openImageQuote(data.game_id, offer.type, false, offer.offer_id); }}
                offersDisabled={busy || imageBusy}
                imageBusy={imageBusy}
                owner={renderedOwner}
              />
            </GameActionsProvider>
          </motion.div>
        )}
      </AnimatePresence>
      {screen !== "play" && screen !== "bootstrap" && <LegalLinks />}
    </MotionConfig>
  );
}

/** SPEC-197 R3: static legal pages (RASCUNHO until published by the owner). Plain links, no script. */
function LegalLinks() {
  return (
    <footer className="legal-links" aria-label="Documentos legais">
      <a href="/privacidade/">Privacidade</a>
      <a href="/termos/">Termos</a>
      <a href="/reembolso/">Reembolso</a>
      <a href="/suporte/">Suporte</a>
      <a href="/creditos/">Créditos</a>
    </footer>
  );
}

