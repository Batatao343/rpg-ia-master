import { useEffect, useRef, useState, type MutableRefObject } from "react";
import * as api from "../api";
import { isNativeApp, isAndroidClient } from "../native/platform";
import { playAdapter } from "../purchases";
import { installNativeLifecycle } from "../native/lifecycle";
import { decideBack } from "../native/backPolicy";
import { offChatSurface, returnToChat } from "../workspace/mobileSurface";
import { safeStorage } from "../safeStorage";
import { loadPending, clearPending, clearOwner as clearPendingOwner, type PendingOperation } from "../pendingOperation";
import { clearWorkspaceOwner } from "../workspace/workspaceStorage";
import { forgetAllChatSessions } from "../workspace/chatSessionStore";
import { forgetCreation } from "../creationId";
import { unlockTurn } from "../turnLock";
import { hasEmailActionLink } from "../components/AuthScreen";
import { authErrorMessage } from "../lib/authErrors";
import { errMsg, errRequestId } from "../lib/errorMessages";
import { LS_KEY, type AppCore, type Screen } from "./core";

/** Saldo da conta (SPEC-392 R1, extraído do `App`). Sem estado próprio: só os refs/setters do `core`. */
export function useAccountBalance(core: AppCore) {
  const { setAccountBalance, owner: ownerRef, session: sessionRef,
    accountBalanceGeneration: accountBalanceGenerationRef, accountBalanceAbort: accountBalanceAbortRef } = core;

  async function refreshBalance(expectedOwner: string, generation: number) {
    const balanceGeneration = ++accountBalanceGenerationRef.current;
    accountBalanceAbortRef.current?.abort();
    const abort = new AbortController();
    accountBalanceAbortRef.current = abort;
    try {
      const balance = await api.getAccountBalance(abort.signal);
      if (ownerRef.current === expectedOwner && sessionRef.current === generation
          && accountBalanceGenerationRef.current === balanceGeneration)
        setAccountBalance(balance.available_milli);
    } catch {
      if (ownerRef.current === expectedOwner && sessionRef.current === generation
          && accountBalanceGenerationRef.current === balanceGeneration) setAccountBalance(null);
    } finally {
      if (accountBalanceAbortRef.current === abort) accountBalanceAbortRef.current = null;
    }
  }

  function syncAccountBalance(availableMilli: string) {
    accountBalanceGenerationRef.current++;
    setAccountBalance(availableMilli);
  }

  return { refreshBalance, syncAccountBalance };
}

/** Logout/troca de dono: pendências, layout do workspace e rascunhos em memória (SPEC-204 R9). */
function clearOwner(owner: string) {
  forgetCreation();
  clearPendingOwner(owner);
  clearWorkspaceOwner(owner);
  forgetAllChatSessions();
}

const SIGNUP_NOTICE = "Se o endereço puder receber mensagens, enviamos um link de confirmação. "
  + "Abra o e-mail (confira também spam e a aba Atualizações) e clique no link para ativar a conta.";
const checkoutReturnRequested = () => ["success", "cancel"].includes(
  new URLSearchParams(window.location.search).get("checkout") || "");

export type NativeCtx = { screen: Screen; busy: boolean; pending: PendingOperation | null; hasSaves: boolean };

/** Sessão/autenticação (SPEC-392 R2, extraído do `App`): os 3 efeitos, login/logout/exclusão e o resume nativo. */
export function useAuthSession(core: AppCore, nativeCtx: MutableRefObject<NativeCtx>, deps: {
  resetImageQuote: () => void; resetTurn: () => void;
  loadHistory: (gid: string, generation: number) => Promise<void>;
  refreshBalance: (expectedOwner: string, generation: number) => Promise<void>;
}) {
  const { setScreen, setBusy, setThinking, setData, setLog, setAccountBalance, setPending, setSaves, setContinueData,
    setBanner, setAuthRequired, setAuthConfig, session: sessionRef, owner: ownerRef, gameId: gameIdRef,
    accountReturn: accountReturnRef, deletionInProgress: deletionInProgressRef,
    accountBalanceGeneration: accountBalanceGenerationRef, accountBalanceAbort: accountBalanceAbortRef } = core;
  const { resetImageQuote, resetTurn, loadHistory, refreshBalance } = deps;
  const [authError, setAuthError] = useState("");
  const [authErrorId, setAuthErrorId] = useState<string | undefined>(undefined);
  const [authNotice, setAuthNotice] = useState("");

  useEffect(() => {
    const expired = () => {
      if (deletionInProgressRef.current) return;
      sessionRef.current++;
      resetImageQuote();
      forgetCreation();
      setBusy(false); setThinking(false); setData(null); setLog([]); unlockTurn();
      setAccountBalance(null);
      setScreen("auth");
    };
    window.addEventListener('rpg:auth-expired', expired);
    return () => window.removeEventListener('rpg:auth-expired', expired);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- deps deliberadas: o efeito deve reexecutar só nestas chaves (callbacks/valores recriados a cada render não podem disparar de novo)
  }, []);

  const resumeBusy = useRef(false);

  // Resume never re-sends: it re-validates the cookie session and reconciles a persisted pending
  // operation by its operation_id (server idempotency, SPEC-111/141), exactly like a reload.
  async function resumeSession() {
    if (resumeBusy.current) return;
    resumeBusy.current = true;
    try {
      const config = await api.getAuthConfig();
      if (config.required && !config.authenticated) { window.dispatchEvent(new Event('rpg:auth-expired')); return; }
      // SPEC-194: re-send unconsumed Play purchases (idempotent /verify; recovers process death).
      if (isAndroidClient()) void playAdapter(api.googlePlayBackend).restorePending().catch(() => {});
      const gid = gameIdRef.current, user = ownerRef.current;
      if (nativeCtx.current.screen !== "play" || !gid || nativeCtx.current.busy) return;
      const saved = loadPending(user, gid);
      if (!saved) return;
      const status = await api.getOperation(gid, saved.operation_id);
      if (status.status === "completed") {
        clearPending(user, gid); setPending(null);
        setData(await api.getState(gid));
        await loadHistory(gid, sessionRef.current);
      }
    } catch { /* offline/transient: user can retry; pending stays persisted */ }
    finally { resumeBusy.current = false; }
  }

  useEffect(() => {
    let dispose: () => void = () => {};
    let cancelled = false;
    void installNativeLifecycle({
      onBack: () => decideBack(nativeCtx.current.screen, nativeCtx.current.busy, !!nativeCtx.current.pending, offChatSurface()),
      onBackToChat: () => { returnToChat(); },
      onBackNavigate: () => setScreen(nativeCtx.current.screen === "account" ? accountReturnRef.current : (nativeCtx.current.hasSaves ? "saves" : "create")),
      onResume: () => { void resumeSession(); },
    }).then(d => { if (cancelled) d(); else dispose = d; }).catch(() => {});
    return () => { cancelled = true; dispose(); };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- deps deliberadas: o efeito deve reexecutar só nestas chaves (callbacks/valores recriados a cada render não podem disparar de novo)
  }, []);

  // spec polish-sessao (R3): havendo campanhas salvas, a tela inicial as lista.
  useEffect(() => {
    let active = true;
    async function bootstrapSession() {
      try {
        let config = await api.getAuthConfig();
        // SPEC-193: native app restart drops session cookies; the persistent refresh cookie
        // revives it. Exactly ONE refresh attempt, then re-check config; never loops.
        if (isNativeApp() && config.required && !config.authenticated && await api.refreshSessionOnce()) {
          config = await api.getAuthConfig();
        }
        if (!active) return;
        setAuthRequired(config.required);
        setAuthConfig(config);
        ownerRef.current = config.user_id || "legacy";
        if (hasEmailActionLink) {
          clearOwner(ownerRef.current);
          safeStorage.remove(LS_KEY);
          gameIdRef.current = null;
          setPending(null);
          setScreen("auth");
          return;
        }
        if (config.required && !config.authenticated) {
          setScreen("auth");
          return; // não chama rotas protegidas antes do login
        }
        if (config.authenticated) {
          void refreshBalance(config.user_id || "legacy", sessionRef.current);
          // SPEC-194: cold start after process death — re-send unconsumed Play purchases (idempotent).
          if (isAndroidClient()) void playAdapter(api.googlePlayBackend).restorePending().catch(() => {});
        }
      } catch {
        // Compatibilidade com API legacy anterior à rota /auth/config.
      }
      try {
        const list = await api.getSaves();
        if (!active) return;
        setSaves(list);
        accountReturnRef.current = list.length > 0 ? "saves" : "create";
        setScreen(checkoutReturnRequested() ? "account" : accountReturnRef.current);
      } catch {
        // API antiga/sem saves — mantém o fluxo clássico de "continuar última".
        const saved = safeStorage.get(LS_KEY);
        if (!saved) { if (active) setScreen("create"); return; }
        try {
          const response = await api.getState(saved);
          if (active) { setContinueData(response); setScreen("create"); }
        } catch {
          safeStorage.remove(LS_KEY);
          if (active) setScreen("create");
        }
      }
    }
    void bootstrapSession();
    return () => { active = false; };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- deps deliberadas: o efeito deve reexecutar só nestas chaves (callbacks/valores recriados a cada render não podem disparar de novo)
  }, []);

  async function completeAuthenticatedSession() {
      deletionInProgressRef.current = false;
      const config = await api.getAuthConfig();
      if (!config.authenticated) throw new Error("Sessão não confirmada.");
      setAuthConfig(config);
      const nextOwner = config.user_id || "legacy";
      if (ownerRef.current !== nextOwner) clearOwner(ownerRef.current);
      ownerRef.current = nextOwner;
      sessionRef.current++;
      resetImageQuote();
      setPending(null);
      const list = await api.getSaves();
      setSaves(list);
      accountReturnRef.current = list.length ? "saves" : "create";
      setScreen(checkoutReturnRequested() ? "account" : accountReturnRef.current);
      void refreshBalance(nextOwner, sessionRef.current);
  }

  async function handleLogin(email: string, password: string, create: boolean, captchaToken?: string) {
    setBusy(true);
    setAuthError(""); setAuthErrorId(undefined); setAuthNotice("");
    try {
      const result = await (create ? api.signup(email, password, captchaToken) : api.login(email, password, captchaToken));
      if (!result.authenticated) {
        // Mesmo texto para conta nova ou existente (não enumera), mas diz o próximo passo.
        setAuthNotice(create ? SIGNUP_NOTICE
          : result.message || "Se o endereço puder receber mensagens, enviaremos as instruções.");
        return;
      }
      await completeAuthenticatedSession();
    } catch (error) {
      setAuthError(authErrorMessage(error, create ? "signup" : "login"));
      setAuthErrorId(errRequestId(error));
    } finally {
      setBusy(false);
    }
  }

  function handleDeletionStarted() {
    deletionInProgressRef.current = true;
    accountBalanceAbortRef.current?.abort();
    accountBalanceGenerationRef.current++;
    sessionRef.current++;
    resetImageQuote();
    clearOwner(ownerRef.current);
    ownerRef.current = "legacy";
    setPending(null);
    safeStorage.remove(LS_KEY);
    gameIdRef.current = null;
    setData(null); setContinueData(null); setLog([]);
    setBanner(null); resetTurn(); setThinking(false);
    setAccountBalance(null); setSaves([]);
    setAuthConfig(previous => previous ? { ...previous, authenticated: false, user_id: undefined } : previous);
    const url = new URL(window.location.href);
    url.searchParams.delete("checkout"); url.searchParams.delete("order_id");
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    setAuthError("");
  }

  function handleAccountDeleted() {
    setAuthNotice("Exclusão da conta iniciada. Seus dados de jogo não estão mais disponíveis.");
    setScreen("auth");
  }

  function handleDeletionRecoveryRequired() {
    deletionInProgressRef.current = false;
    setAuthNotice("Entre novamente para verificar ou retomar a exclusão da conta.");
    setScreen("auth");
  }

  async function handleLogout() {
    setBusy(true);
    try {
      await api.logout();
      deletionInProgressRef.current = false;
      sessionRef.current++;
      resetImageQuote();
      clearOwner(ownerRef.current);
      setPending(null);
      safeStorage.remove(LS_KEY);
      gameIdRef.current = null;
      setData(null);
      setLog([]);
      setAccountBalance(null);
      setSaves([]);
      setScreen("auth");
    } catch (error) {
      setBanner({ msg: "Não foi possível encerrar a sessão: " + errMsg(error), kind: "error", requestId: errRequestId(error) });
    } finally {
      setBusy(false);
    }
  }

  return { authError, authErrorId, authNotice, setAuthError, setAuthErrorId, setAuthNotice,
    handleLogin, completeAuthenticatedSession, handleDeletionStarted, handleAccountDeleted,
    handleDeletionRecoveryRequired, handleLogout };
}
