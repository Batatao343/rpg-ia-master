// SPEC-423: leitor SSE genérico (fetch + ReadableStream), extraído de `sendActionStream`.
// POST não funciona com EventSource nativo, então o parser de `event:`/`data:` é manual.
// Quem chama decide o que cada evento significa; aqui só há o framing, o ack e o relato de
// queda de conexão (SPEC-244 R2).
import { reportClientError } from "./lib/clientErrors";

export interface SseReadOptions {
  /** Rota, só para o relato de erro de leitura. */
  route: string;
  /** Primeiro byte do corpo lido (ack percebido, SPEC-200). */
  onAck?: () => void;
}

/** Lê `res.body` até o fim e chama `onEvent(nome, data)` por evento, na ordem de chegada.
 *  Linhas vazias e comentários (`: ping`) são ignorados. Erro de `onEvent` interrompe a leitura. */
export async function readSse(
  res: Response,
  onEvent: (name: string, data: string) => void,
  options: SseReadOptions,
): Promise<void> {
  if (!res.body) throw new Error("stream indisponível: " + res.status);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "";
  let acked = false;
  for (;;) {
    let chunk: ReadableStreamReadResult<Uint8Array>;
    try {
      chunk = await reader.read();
    } catch (error) {
      // SPEC-244 R2: conexão SSE caiu no meio (o chamador decide o fallback).
      if (!(error instanceof Error && error.name === "AbortError")) {
        reportClientError({ kind: "sse", error, code: "stream_read_failed", route: options.route,
          requestId: res.headers.get("X-Request-ID") || undefined });
      }
      throw error;
    }
    const { done, value } = chunk;
    if (done) break;
    if (!acked) { acked = true; options.onAck?.(); }
    buffer += decoder.decode(value, { stream: true });
    let nl: number;
    while ((nl = buffer.indexOf("\n")) >= 0) {
      const line = buffer.slice(0, nl).replace(/\r$/, "");
      buffer = buffer.slice(nl + 1);
      if (line.startsWith("event: ")) eventName = line.slice(7).trim();
      else if (line.startsWith("data: ") && eventName) {
        onEvent(eventName, line.slice(6));
        eventName = "";
      }
    }
  }
}
