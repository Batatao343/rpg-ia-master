// Cliente da API FastAPI. Mesma origem em produção; via proxy do Vite em dev.
import type {
  CreateOptions,
  CreatePayload,
  CombatSimulatorOptions,
  CombatSimulatorPayload,
  ActionOptions,
  GameResponse,
  Glossary,
  PreviewResult,
  OnboardingData,
  PlayerCodex,
  DossiersPayload,
  PrologueResponse,
  SaveSummary,
  WorldMapData,
  MapView,
  VisualResponse,
  ArtOffer,
} from "./types";

import { formatDetail, http, HttpError, playInfo, rateLimitNotice, uploadAudio } from "./http";
import { setClientLatencyReport } from "./lib/turnLatency";
import { setActionQueueEnabled } from "./queuedAction";
import { messageFor } from "./lib/errorMessages";
import { reportClientError } from "./lib/clientErrors";
import { readSse } from "./streamSse";
export { HttpError } from "./http";
export { refreshSessionOnce } from "./http";

export async function transcribeAudio(audio: Blob, signal: AbortSignal, uploaded: () => void): Promise<string> {
  const result = await uploadAudio(audio, crypto.randomUUID(), signal, uploaded);
  return result.text;
}

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await http(path, opts);
  return res.status === 204 ? undefined as T : res.json() as Promise<T>;
}

export interface AuthConfig {
  required: boolean;
  authenticated: boolean;
  user_id?: string;
  lifecycle_available?: boolean;
  client_latency_report?: boolean;
  action_queue?: boolean;
  email_confirmation_required?: boolean;
  captcha?: { required: boolean; site_key: string | null; provider: "turnstile"; mode?: "app" | "gotrue" };
}
export interface AuthResponse { authenticated: boolean; csrf_token?: string; message?: string }
export const getAuthConfig = () => req<AuthConfig>("/auth/config").then((config) => {
  setClientLatencyReport(config.client_latency_report === true);   // SPEC-200 R10
  setActionQueueEnabled(config.action_queue === true);             // SPEC-427 R3
  return config;
});
export const login = (email: string, password: string, captchaToken?: string) =>
  req<AuthResponse>("/auth/login", {
    method: "POST", body: JSON.stringify({ email, password,
      ...(captchaToken ? { captcha_token: captchaToken } : {}) }),
  });

export const signup = (email: string, password: string, captchaToken?: string) =>
  req<AuthResponse>("/auth/signup", {
    method: "POST",
    // SPEC-222 R9: a API recusa (422) cadastro sem a declaração de 18+ marcada no formulário.
    body: JSON.stringify({ email, password, age_confirmed: true,
      ...(captchaToken ? { captcha_token: captchaToken } : {}) }),
  });
// SPEC-220 R1: sob /auth/refresh para receber o cookie de refresh (path /auth/refresh)
// e revogá-lo no servidor mesmo com o access vencido.
export const logout = () => req<void>("/auth/refresh/logout", { method: "POST" });
export const requestPasswordReset = (email: string, captchaToken?: string) =>
  req<{ message: string }>("/auth/reset/request", { method: "POST",
    body: JSON.stringify({ email, ...(captchaToken ? { captcha_token: captchaToken } : {}) }) });
export const requestEmailVerification = (email: string, captchaToken?: string) =>
  req<{ message: string }>("/auth/verify/request", { method: "POST",
    body: JSON.stringify({ email, ...(captchaToken ? { captcha_token: captchaToken } : {}) }) });
export const confirmEmailVerification = (tokenHash: string) =>
  req<AuthResponse>("/auth/verify", { method: "POST",
    body: JSON.stringify({ token_hash: tokenHash, type: "signup" }) });
export const confirmPasswordReset = (tokenHash: string, newPassword: string) =>
  req<{ authenticated: false; message: string }>("/auth/reset/confirm", { method: "POST",
    body: JSON.stringify({ token_hash: tokenHash, new_password: newPassword }) });
export const reauthenticate = (password: string, captchaToken?: string) =>
  req<{ recent: boolean }>("/auth/reauth", { method: "POST", body: JSON.stringify({ password,
    ...(captchaToken ? { captcha_token: captchaToken } : {}) }) });
export const exportAccount = async (): Promise<Blob> => (await http("/account/export")).blob();
// SPEC-207: pacote ZIP de auditoria da campanha (owner-only, exige prova recente).
export const exportGameAudit = async (game_id: string): Promise<Blob> =>
  (await http("/game/" + encodeURIComponent(game_id) + "/audit-export", { method: "POST" })).blob();
export const deleteAccount = () => req<{ status: "deleted" | "deleting" }>("/account/delete", {
  method: "POST", body: JSON.stringify({ confirmation: "EXCLUIR" }),
});

/** `/data/options` + o campo aditivo da SPEC-423: ausente = stream do prólogo desligado. */
export type ServerOptions = CreateOptions & { prologue_stream?: "shadow" | "on"; opening_stream?: "shadow" | "on" };
export const getOptions = () => req<ServerOptions>("/data/options");

export const getCombatSimulatorOptions = () =>
  req<CombatSimulatorOptions>("/data/combat-simulator");

export const newCombatSimulator = (payload: CombatSimulatorPayload) =>
  req<GameResponse>("/game/combat-simulator", {
    method: "POST",
    body: JSON.stringify({ ...payload, action_id: crypto.randomUUID() }),
  });

// spec onboarding-valoria: lore curado do wizard de criação (estático)
export const getOnboarding = () => req<OnboardingData>("/data/onboarding");

// spec inicio-personalizado: prólogo confirmável (1 chamada SMART no servidor)
export const postPrologue = (payload: CreatePayload) =>
  req<PrologueResponse>("/game/prologue", {
    method: "POST",
    body: JSON.stringify(payload),
  });

// SPEC-210: com game_id o servidor devolve só o que o jogador descobriu (legado, mesmo formato).
export const getMap = (gameId?: string) =>
  req<WorldMapData>("/data/map" + (gameId ? "?game_id=" + encodeURIComponent(gameId) : ""));
export const getGameMap = (gameId: string) =>
  req<MapView>("/game/map?game_id=" + encodeURIComponent(gameId));

/** SPEC-423 R16: o `action_id` nasce UMA vez por clique (no chamador) e vale para stream, POST e retry. */
export const newGame = (payload: CreatePayload, actionId: string) =>
  req<GameResponse>("/game/new", {
    method: "POST",
    body: JSON.stringify({ ...payload, action_id: actionId }),
  });

export const sendAction = (input_text: string, game_id: string | null, options: ActionOptions = {}) =>
  req<GameResponse>("/game/action", {
    method: "POST",
    body: JSON.stringify({ input_text, game_id, ...options }),
  });

/** SPEC-334 R4: prévia pura (sem LLM, sem gravar). */
export const previewPlay = (game_id: string | null, card_id: string | null, target_id: string, signal?: AbortSignal) =>
  req<PreviewResult>("/game/combat/preview", {
    method: "POST", signal,
    body: JSON.stringify({ game_id, ...(card_id ? { card_id } : {}), target_id }),
  });

/** SPEC-334 R2: glossário de palavras-chave (estático, cacheado no cliente). */
let glossaryCache: Promise<Glossary> | null = null;
export const getGlossary = (): Promise<Glossary> => {
  glossaryCache ??= req<{ palavras_chave?: Glossary }>("/data/cards/glossario")
    .then((g) => g.palavras_chave ?? {}).catch(() => { glossaryCache = null; return {}; });
  return glossaryCache;
};

// spec checkpoints-morte (D2): resolve a tela de morte —
// "continue" restaura do checkpoint, "accept" encerra em memorial.
export const resolveDeath = (game_id: string | null, choice: "continue" | "accept") =>
  req<GameResponse>("/game/death", {
    method: "POST",
    body: JSON.stringify({ game_id, choice, action_id: crypto.randomUUID() }),
  });

// spec streaming-turno-sse (R4): turno via SSE — fases reais do grafo enquanto
// o LLM pensa. POST não funciona com EventSource nativo, então o parser de
// `event:`/`data:` é manual sobre fetch + ReadableStream. Qualquer falha antes
// do evento `state` deve levar o chamador ao fallback (POST clássico).
export interface StreamHandlers {
  onPhase?: (node: string) => void;
  onRoute?: (route: string) => void;
  /** `live` (SPEC-319) = delta de token real do narrador (o cursor acompanha, sem atraso artificial). */
  onChunk?: (chunk: string, done: boolean, live?: boolean) => void;
  /** SPEC-319: descarta o texto parcial já exibido (fallback de provider durante o stream). */
  onReset?: () => void;
  onVisual?: (visual: VisualResponse) => void;
  /** SPEC-316: texto final que substitui o já exibido (guard/recibo mudou a prosa). */
  onReplace?: (text: string) => void;
  /** SPEC-200: primeiro byte do corpo SSE lido (ack percebido). */
  onAck?: () => void;
  /** SPEC-200: TODOS os eventos decodificados, inclusive `accepted`. */
  onEvent?: (name: string, payload: unknown) => void;
}

type SsePayload = ReturnType<typeof JSON.parse>;

/** Evento SSE `error` -> HttpError tipado (compartilhado pelo turno e pelo prólogo). */
function sseError(payload: SsePayload): HttpError {
  const rid = typeof payload?.request_id === "string" ? payload.request_id : undefined;
  // SPEC-316 R5 / SPEC-320: `narrative_shown` = a prosa já apareceu; o chamador mantém o texto.
  const fail = (e: HttpError): HttpError => { if (payload.narrative_shown === true) e.narrativeShown = true; return e; };
  // SPEC-205: detail estruturado (ex.: invalid_target) preserva code/mensagem.
  if (payload.detail && typeof payload.detail === "object") {
    const formatted = formatDetail(payload.detail, "erro no stream");
    const err = fail(new HttpError(Number(payload.code || 500), formatted.code, messageFor(formatted.code, formatted.message), undefined, rid));
    return Object.assign(err, playInfo(payload));
  }
  if (typeof payload.detail === "string") {
    const notice = rateLimitNotice(payload.detail, payload.retry_after_seconds);   // SPEC-219
    if (notice) return fail(new HttpError(Number(payload.code || 429), payload.detail, notice, payload.retry_after_seconds, rid));
  }
  // SPEC-242 R5: ``error_code`` (string estavel) + ``request_id`` no evento de erro; ``code`` segue numerico.
  const errorCode = typeof payload.error_code === "string" ? payload.error_code : "stream_error";
  return fail(new HttpError(Number(payload.code || 500), errorCode, messageFor(errorCode, payload.detail), undefined, rid));
}

/** Despacho dos eventos SSE do turno (`phase`, `route`, `narrative`, `visual`, `state`, `error`);
 *  a abertura (`/game/new/stream`) usa o MESMO vocabulário e o mesmo despacho. */
function turnEventHandler(handlers: StreamHandlers, onState: (state: GameResponse) => void) {
  return (name: string, data: string) => {
    const payload = JSON.parse(data);
    handlers.onEvent?.(name, payload);
    if (name === "error") throw sseError(payload);
    if (name === "phase") handlers.onPhase?.(payload.node);
    else if (name === "route") handlers.onRoute?.(payload.route);
    else if (name === "narrative") {
      // SPEC-316: `replace` = texto final difere do antecipado; nunca é anexado como chunk.
      // SPEC-319: `reset` = o servidor trocou de provider no meio do stream; descarta o parcial.
      if (payload.reset) handlers.onReset?.();
      else if (payload.replace) handlers.onReplace?.(payload.chunk);
      else handlers.onChunk?.(payload.chunk, payload.done, payload.live === true);
    }
    else if (name === "visual") handlers.onVisual?.(payload as VisualResponse);
    else if (name === "state") onState(payload as GameResponse);
  };
}

export async function sendActionStream(
  input_text: string,
  game_id: string | null,
  handlers: StreamHandlers = {},
  options: ActionOptions = {},
): Promise<GameResponse> {
  const res = await http("/game/action/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ input_text, game_id, ...options }),
  });
  if (!res.ok || !res.body) throw new Error("stream indisponível: " + res.status);

  let finalState: GameResponse | null = null;
  const handleEvent = turnEventHandler(handlers, (state) => { finalState = state; });

  await readSse(res, handleEvent, { route: "/game/action/stream", onAck: handlers.onAck });
  if (!finalState) {
    reportClientError({ kind: "sse", code: "stream_no_final_state", route: "/game/action/stream",
      requestId: res.headers.get("X-Request-ID") || undefined });
    throw new Error("stream terminou sem estado final");
  }
  return finalState;
}

/** SPEC-423 R8: falha do stream do prólogo. `accepted=false` = a rota nem começou (404 `off`, rede
 *  antes do 1º byte): o chamador cai no POST. `accepted=true` = já houve `accepted`; NUNCA refazer
 *  (seria um 2º SMART cobrado). */
export class StreamFailure extends Error {
  /** `reported` = o servidor MANDOU um evento `error` (falha definitiva, não queda de conexão). */
  constructor(public cause: unknown, public accepted: boolean, public reported = false) {
    super(cause instanceof Error ? cause.message : "stream do prólogo falhou");
    this.name = "StreamFailure";
  }
}

export interface PrologueStreamHandlers {
  onAccepted?: () => void;
  /** Delta do texto do prólogo (sem atraso artificial). */
  onChunk?: (chunk: string) => void;
  /** Fallback de provider no meio do stream: descarta o parcial. */
  onReset?: () => void;
}

/** O 404 `stream_disabled` (flag `off`) vale pela sessão: sem isso cada abertura gastaria 1 requisição. */
let prologueStreamOff = false;

export async function postPrologueStream(
  payload: CreatePayload,
  handlers: PrologueStreamHandlers = {},
): Promise<PrologueResponse & { replace: boolean }> {
  if (prologueStreamOff) throw new StreamFailure(new Error("stream desligado"), false);
  let accepted = false;
  let result: (PrologueResponse & { replace: boolean }) | null = null;
  try {
    const res = await http("/game/prologue/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    await readSse(res, (name, data) => {
      const body = JSON.parse(data);
      if (name === "error") throw sseError(body);
      if (name === "accepted") { accepted = true; handlers.onAccepted?.(); }
      else if (name === "prologue") {
        if (body.reset) handlers.onReset?.();
        else handlers.onChunk?.(String(body.chunk ?? ""));
      }
      else if (name === "scenario") result = { ...body, replace: body.replace === true };
    }, { route: "/game/prologue/stream" });
    if (!result) throw new Error("stream terminou sem cenário");
    return result;
  } catch (error) {
    if (!accepted && error instanceof HttpError && error.status === 404) prologueStreamOff = true;
    throw new StreamFailure(error, accepted);
  }
}

/** O servidor diz em `/data/options` se o stream existe; ausente = `off` (servidor antigo/desligado). */
export const prologueStreamEnabled = (mode?: string | null) => mode === "on" || mode === "shadow";

/** Prólogo da criação: com o stream desligado o cliente NÃO toca a rota nova (cada pedido gasta cota
 *  `llm_aux`); sem `accepted` (404 tardio, rede antes do 1º byte) cai no POST de sempre; depois de
 *  `accepted` o erro sobe e o prólogo nunca se refaz (seria um 2º SMART cobrado). */
export async function requestPrologue(
  payload: CreatePayload,
  mode: string | null | undefined,
  handlers: PrologueStreamHandlers & { onFallback?: () => void } = {},
): Promise<PrologueResponse & { replace?: boolean }> {
  if (prologueStreamEnabled(mode)) {
    try {
      return await postPrologueStream(payload, handlers);
    } catch (e) {
      if (!(e instanceof StreamFailure)) throw e;
      if (e.accepted) throw e.cause;
    }
    handlers.onFallback?.();
  }
  return postPrologue(payload);
}

/** SPEC-423 R16/R17: `/data/options` anuncia a abertura ao vivo; ausente = `off` (o cliente nem tenta). */
export const openingStreamEnabled = (mode?: string | null) => mode === "on" || mode === "shadow";

/** O 404 `stream_disabled` vale pela sessão (rede; o normal é `/data/options` já ter dito `off`). */
let openingStreamOff = false;

/** Abertura ao vivo: mesmo corpo do `/game/new` e o MESMO `action_id`. Sem `accepted` a rota nem
 *  começou (404/5xx/rede): quem chama cai no POST. Com `accepted` e sem `error` do servidor, foi queda. */
export async function newGameStream(
  payload: CreatePayload,
  actionId: string,
  handlers: StreamHandlers & { onAccepted?: () => void } = {},
): Promise<GameResponse> {
  if (openingStreamOff) throw new StreamFailure(new Error("stream desligado"), false);
  let accepted = false, reported = false;
  let finalState: GameResponse | null = null;
  try {
    const res = await http("/game/new/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, action_id: actionId }),
    });
    const dispatch = turnEventHandler(handlers, (state) => { finalState = state; });
    await readSse(res, (name, data) => {
      if (name === "accepted") { accepted = true; handlers.onAccepted?.(); }
      if (name === "error") reported = true;
      dispatch(name, data);
    }, { route: "/game/new/stream", onAck: handlers.onAck });
    if (!finalState) throw new Error("stream terminou sem estado final");
    return finalState;
  } catch (error) {
    if (!accepted && error instanceof HttpError && error.status === 404) openingStreamOff = true;
    throw new StreamFailure(error, accepted, reported);
  }
}

/** Esperas do POST de fallback quando o servidor ainda executa a criação (409): ~60 s no total. */
export const NEW_GAME_REPLAY_WAITS_MS = [2000, 4000, 8000, 16000, 30000];
/** 429 `rate_limited` (6 chamadas `llm_aux` por dono por minuto, cada requisição gasta 1): espera o que o
 *  servidor mandou (teto 65 s) ou a janela inteira (60 s), no máximo 2 vezes, sem martelar. */
export const NEW_GAME_RATE_WAIT_DEFAULT_MS = 60000;
export const NEW_GAME_RATE_WAIT_CAP_MS = 65000;
const NEW_GAME_RATE_WAITS_MAX = 2;

/** POST com o mesmo `action_id` depois do stream: 409 `operation_in_progress` = o worker ainda
 *  roda; 429 = limite por minuto (o stream e cada tentativa gastam slot). Em ambos espera e repete
 *  (1 tentativa por espera) até o recibo (replay) ou o teto (SPEC-423 R16). `firstWaitMs`: queda
 *  depois de `accepted` = o worker quase nunca terminou em t0, então o 1º POST espera. */
export async function postNewGameReplay(
  payload: CreatePayload,
  actionId: string,
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
  firstWaitMs = 0,
): Promise<GameResponse> {
  if (firstWaitMs > 0) await sleep(firstWaitMs);
  let busyWaits = 0, rateWaits = 0;
  for (;;) {
    try {
      return await newGame(payload, actionId);
    } catch (error) {
      if (!(error instanceof HttpError)) throw error;
      let wait: number | undefined;
      if (error.status === 409 && error.code === "operation_in_progress") wait = NEW_GAME_REPLAY_WAITS_MS[busyWaits++];
      else if (error.status === 429 && error.code === "rate_limited" && rateWaits++ < NEW_GAME_RATE_WAITS_MAX) {
        const asked = error.retryAfterSeconds ? error.retryAfterSeconds * 1000 : NEW_GAME_RATE_WAIT_DEFAULT_MS;
        wait = Math.min(asked, NEW_GAME_RATE_WAIT_CAP_MS);
      }
      if (wait === undefined) throw error;
      await sleep(wait);
    }
  }
}

/** Criação do jogo. Com o stream desligado é o POST de hoje (1 chamada, sem espera nova). Ligado:
 *  stream; sem `accepted` (404/5xx/409/rede) ou queda depois dele cai no POST com o MESMO `action_id`
 *  (idempotente: 1 partida). Evento `error` do servidor e 4xx definitivos sobem como estão. */
export async function requestNewGame(
  payload: CreatePayload,
  actionId: string,
  mode: string | null | undefined,
  handlers: StreamHandlers & { onAccepted?: () => void; onFallback?: () => void } = {},
): Promise<GameResponse> {
  if (!openingStreamEnabled(mode)) return newGame(payload, actionId);
  let afterAccepted = false;
  try {
    return await newGameStream(payload, actionId, handlers);
  } catch (e) {
    if (!(e instanceof StreamFailure)) throw e;
    const status = e.cause instanceof HttpError ? e.cause.status : 0;
    const dropped = e.accepted ? !e.reported : status === 0 || status === 404 || status === 409 || status >= 500;
    if (!dropped) throw e.cause;
    afterAccepted = e.accepted;
  }
  handlers.onFallback?.();
  return postNewGameReplay(payload, actionId, undefined, afterAccepted ? 2000 : 0);
}

export const getState = (game_id: string) =>
  req<GameResponse>("/game/state?game_id=" + encodeURIComponent(game_id));

export interface HistoryEntry { id: string; turn: number; epoch: number; role: 'player' | 'narrator'; text: string; type: import('./types').LogEntry['type']; speaker_kind?: 'narrator' | 'npc' | 'system'; speaker_id?: string; speaker_name?: string; cost_milli?: string | null; technical_cost_usd?: string | null; technical_cost_basis?: string | null; technical_cost_exact?: boolean }
export const getHistory = (game: string, cursor?: string) => req<{
  entries: HistoryEntry[]; next_cursor: string | null; epoch: number; partial_history: boolean;
}>(`/game/history?game_id=${encodeURIComponent(game)}${cursor ? '&cursor=' + encodeURIComponent(cursor) : ''}`);
export const getOperation = (game: string, operation: string) => req<{
  status: string; response: GameResponse | null; request_hash?: string;
}>(`/game/${encodeURIComponent(game)}/operations/${encodeURIComponent(operation)}`);
export const getTurnCost = (game: string, operation: string) => req<{
  history_id: string | null; epoch?: number; cost_milli: string | null;
  technical_cost_usd: string | null; technical_cost_basis: string | null; technical_cost_exact: boolean;
}>(`/game/${encodeURIComponent(game)}/operations/${encodeURIComponent(operation)}/cost`);
export interface AccountBalance { available_milli: string; reserved_milli: string }
export interface AccountPoint { start: string; game: string; image: string; voice: string; total: string }
export interface AccountHistoryItem { id: string; created_at: string; category: 'game' | 'image' | 'voice'; operation: string }
export interface PurchaseItem { id: string; created_at: string; kind: 'purchase' | 'refund' | 'reversal'; amount_milli: string }
export interface AccountPage<T> { items: T[]; next_cursor: string | null }
export const getAccountBalance = (signal?: AbortSignal) => req<AccountBalance>('/account/balance', { signal });
export const getAccountSeries = (period: '24h' | '7d' | '30d', signal?: AbortSignal) => req<{ period: string; unit: 'milli_shard'; totals: Record<'game' | 'image' | 'voice', string>; points: AccountPoint[] }>(`/account/series?period=${period}`, { signal });
export const getAccountUsage = (cursor?: string, signal?: AbortSignal) => req<AccountPage<AccountHistoryItem>>(`/account/usage${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ''}`, { signal });
export const getAccountPurchases = (cursor?: string, signal?: AbortSignal) => req<AccountPage<PurchaseItem>>(`/account/purchases${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ''}`, { signal });
export interface CheckoutSku { sku_id: string; gross_brl: string; shard_milli: string }
export interface CheckoutOrder {
  order_id: string; status: 'created' | 'checkout_pending' | 'paid' | 'refunded' |
    'disputed' | 'reconciliation_required' | 'expired';
  sku_id: string; gross_brl: string; shard_milli: string;
}
export const getCheckoutSkus = (signal?: AbortSignal) => req<{ items: CheckoutSku[] }>('/account/checkout/skus', { signal });
export const createCheckout = (skuId: string, requestId: string) =>
  req<CheckoutOrder & { checkout_url: string | null }>('/account/checkout', {
    method: 'POST', body: JSON.stringify({ sku_id: skuId, request_id: requestId }),
  });
export const getCheckoutOrder = (orderId: string, signal?: AbortSignal) =>
  req<CheckoutOrder>(`/account/checkout/${encodeURIComponent(orderId)}`, { signal });
export const googlePlayBackend = {
  profile: () => req<{ obfuscated_account_id?: string; purchases_disabled?: boolean }>('/account/purchases/google/profile'),
  products: () => req<{ items: { product_id: string; sku_id: string; shard_milli: string }[] }>('/account/purchases/google/products'),
  verify: (b: { product_id: string; purchase_token: string; order_id?: string }) =>
    req<{ status: 'fulfilled' | 'pending'; shard_milli?: string; product_id?: string }>('/account/purchases/google/verify',
      { method: 'POST', body: JSON.stringify(b) }),
};
export interface ArtStatus { status: string; placeholder: boolean; financial_status?: string | null; credits_held?: boolean; assets?: Array<{
  asset_id: string; variant: string; url: string; width: number; height: number;
}> }
export const getArtStatus = (game: string, generation: string, signal?: AbortSignal) => req<ArtStatus>(
  `/game/${encodeURIComponent(game)}/art/${encodeURIComponent(generation)}`, { signal });

// SPEC-211: dossiês vivos (aditivo; o cliente cai para getCodex se falhar).
export const getDossiers = (game_id: string) =>
  req<DossiersPayload>("/game/codex/dossiers?game_id=" + encodeURIComponent(game_id));

export const getCodex = (game_id: string) =>
  req<PlayerCodex>("/game/codex?game_id=" + encodeURIComponent(game_id));

// spec polish-sessao (R1/R2): lista e exclusão de campanhas salvas.
export const getSaves = () => req<SaveSummary[]>("/game/saves");

export const deleteSave = (game_id: string) =>
  req<{ ok: boolean }>("/game/save/" + encodeURIComponent(game_id), {
    method: "DELETE",
    headers: { "Idempotency-Key": crypto.randomUUID() },
  });

export const searchChronicle = (
  payload: { game_id: string; query: string; top_k?: number },
  signal?: AbortSignal,
) => req<import("./types").ChronicleSearchResponse>("/game/chronicle/search", {
  method: "POST",
  body: JSON.stringify(payload),
  signal,
});

// Fase 4.1: aplica UMA escolha de level up (validação é server-side).
export interface LevelUpResult {
  ok: boolean;
  player_stats: Partial<import("./types").PlayerStats> & {
    attributes?: Record<string, number>;
  };
}

// Fase 4.3: equipar/desequipar (validação server-side).
export const postEquip = (payload: {
  item_id?: string;
  unequip_slot?: string;
  game_id?: string | null;
}) =>
  req<{ ok: boolean }>("/game/equip", {
    method: "POST",
    body: JSON.stringify({ ...payload, action_id: crypto.randomUUID() }),
  });

// SPEC-209 R4: preparar/trocar Cartas fora de combate (regra 100% no servidor).
export interface PrepareCardsResult {
  ok: boolean;
  prepared_cards: string[];
  cards: import("./types").CardView[];
  prepared_slots: number;
}
export const postPrepareCards = (payload: { prepared: string[]; game_id?: string | null }) =>
  req<PrepareCardsResult>("/game/cards/prepare", {
    method: "POST",
    body: JSON.stringify({ ...payload, action_id: crypto.randomUUID() }),
  });

// SPEC-333: espólio de Cartas (escolher 1 de 3 / recusar) e Forja do baralho.
export interface CardRewardResult {
  ok: boolean;
  log: string;
  player_stats: Partial<import("./types").PlayerStats>;
}
export type CardRewardRequest =
  | { kind: "espolio"; card_id: string | null }
  | { kind: "loja"; card_id: string }
  | { kind: "forja"; acao: "esquecer"; card_id: string; via: "descanso" | "templo" }
  | { kind: "forja"; acao: "afiar"; card_id: string }
  | { kind: "forja"; acao: "purgar"; scar_id: string; via: "templo" | "medico" };
export const postCardReward = (request: CardRewardRequest, gameId?: string | null) => {
  const { kind, ...body } = request;
  return req<CardRewardResult>(kind === "espolio" ? "/game/espolio" : kind === "loja" ? "/game/loja-cartas" : "/game/forja", {
    method: "POST",
    body: JSON.stringify({ ...body, game_id: gameId, action_id: crypto.randomUUID() }),
  });
};

export const postLevelUp = (payload: {
  choice_id: string;
  card_id?: string;
  evolve_card_id?: string;
  caminho?: "A" | "B";
  virtude?: string;
  subclass_id?: string;
  virtue_card_id?: string;
  game_id?: string | null;
}) =>
  req<LevelUpResult>("/game/levelup", {
    method: "POST",
    body: JSON.stringify({ ...payload, action_id: crypto.randomUUID() }),
  });

export const postArtBrief = (payload: {
  name: string; race: string; class_name: string; region: string;
  appearance: string; visual_exclusions: string;
}) => req<{ brief: Record<string, unknown>; rendered_prompt: string; provider_called: false }>(
  "/game/art/brief", { method: "POST", body: JSON.stringify(payload) },
);

export interface ImageQuote {
  quote_id: string;
  type: "player" | "npc" | "scene" | "monster";
  credits_milli: string;
  pricing_version: string;
  expires_at: string;
  reformulation: boolean;
}

export const requestImageQuote = (gameId: string, imageType: ImageQuote["type"] = "player", reformulation = false, offerId?: string, enemyId?: string) =>
  req<ImageQuote>(`/game/${encodeURIComponent(gameId)}/art/quote`, {
    method: "POST", body: JSON.stringify({ image_type: imageType, reformulation, offer_id: offerId,
      ...(imageType === "monster" && enemyId ? { enemy_id: enemyId } : {}) }),
  });

export const confirmPlayerArt = (gameId: string, actionId: string, quoteId: string) =>
  req<{ status: string; generation_id?: string; type: ImageQuote["type"]; placeholder: boolean;
    art_generations?: { generation_id: string; type: "player" | "npc" | "scene"; subject_id: string }[];
    art_offers?: ArtOffer[] }>(
    `/game/${encodeURIComponent(gameId)}/art/confirm`, {
      method: "POST",
      body: JSON.stringify({ action_id: actionId, quote_id: quoteId, confirmed: true }),
    },
  );

// SPEC-200 R10: beacon (so roda se /auth/config sinalizar `client_latency_report`).
export const sendClientLatency = (body: import("./lib/turnLatency").LatencySummary) =>
  http("/telemetry/client-latency", { method: "POST", body: JSON.stringify(body) });
