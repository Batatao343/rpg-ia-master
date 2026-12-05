// SPEC-423 A3: o prólogo aparece enquanto é escrito. O corpo SSE do stream é controlado pelo teste
// (um `ReadableStream` no `fetch` da página), porque `route.fulfill` entrega o corpo de uma vez.
import { test, expect, gameState } from "./fixtures";
import type { Page } from "@playwright/test";

const frame = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
const SCENARIO = {
  prologue: "Você chega ao cais. A névoa chama pelo seu nome.", opening_scene_brief: "No cais", arc_title: "O Chamado",
  beats: ["Ouvir o sino"], climax: "Encontrar a torre", seed_npcs: [], seeking: "", thread_refs: [], plot_npc_id: "",
};

/** Troca o `fetch` de `/game/prologue/stream` por um corpo que o teste alimenta aos poucos. */
async function controlStream(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __push?: (text: string) => void; __close?: () => void; __streamCalls?: number };
    const original = window.fetch.bind(window);
    w.__streamCalls = 0;
    window.fetch = (input, init) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      if (!url.includes("/game/prologue/stream")) return original(input, init);
      w.__streamCalls = (w.__streamCalls ?? 0) + 1;
      let controller!: ReadableStreamDefaultController<Uint8Array>;
      const body = new ReadableStream<Uint8Array>({ start(c) { controller = c; } });
      w.__push = (text) => controller.enqueue(new TextEncoder().encode(text));
      w.__close = () => controller.close();
      return Promise.resolve(new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } }));
    };
  });
}

const push = (page: Page, text: string) => page.evaluate((t) => (window as unknown as { __push: (x: string) => void }).__push(t), text);

const close = (page: Page) => page.evaluate(() => (window as unknown as { __close: () => void }).__close());  // o servidor fecha após `scenario`

async function toPrologueStep(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: /Origem/ }).click();
  await page.getByRole("button", { name: "Humano" }).click();
  await page.getByRole("button", { name: /Vocação/ }).click();
  await page.getByRole("button", { name: "Devoto do Abismo" }).click();
  await page.getByRole("button", { name: /Região/ }).click();
  await page.getByRole("button", { name: /Porto Cinzento/ }).click();
  await page.getByRole("button", { name: /Identidade/ }).click();
  await page.getByLabel("Nome do herói").fill("Mira");
  await page.getByRole("button", { name: "Tecer o prólogo" }).click();
}

const count = (backend: { requests: Array<{ path: string }> }, path: string) =>
  backend.requests.filter((r) => r.path === path).length;

test("prólogo aparece aos poucos e os botões só ligam no scenario", async ({ page, backend }) => {
  backend.saves = [];
  backend.prologueStreamMode = "on";
  await controlStream(page);
  await toPrologueStep(page);
  await push(page, frame("accepted", {}));
  await push(page, frame("prologue", { chunk: "Você chega ao cais.", done: false, live: true }));
  await expect(page.getByText("Você chega ao cais.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Começar a jornada" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Refinar história" })).toBeDisabled();
  await expect(page.getByRole("heading", { name: "O Chamado" })).toHaveCount(0);  // título espera o scenario
  await push(page, frame("prologue", { chunk: " A névoa chama pelo seu nome.", done: false, live: true }));
  await expect(page.getByText(/A névoa chama pelo seu nome\./)).toBeVisible();
  await push(page, frame("scenario", { scenario: SCENARIO, mock: false, replace: false }));
  await close(page);
  await expect(page.getByRole("heading", { name: "O Chamado" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Começar a jornada" })).toBeEnabled();
  expect(count(backend, "/game/prologue")).toBe(0);  // o POST de fallback nunca rodou
});

test("replace troca o texto parcial pelo do scenario", async ({ page, backend }) => {
  backend.saves = [];
  backend.prologueStreamMode = "on";
  await controlStream(page);
  await toPrologueStep(page);
  await push(page, frame("accepted", {}));
  await push(page, frame("prologue", { chunk: "Texto parcial que o guard cortou.", done: false, live: true }));
  await expect(page.getByText("Texto parcial que o guard cortou.")).toBeVisible();
  await push(page, frame("scenario", { scenario: { ...SCENARIO, prologue: "Prólogo seguro do modelo." }, mock: false, replace: true }));
  await close(page);
  await expect(page.getByText("Prólogo seguro do modelo.")).toBeVisible();
  await expect(page.getByText("Texto parcial que o guard cortou.")).toHaveCount(0);
});

test("servidor off: o cliente nem chama a rota do stream e usa o POST de hoje", async ({ page, backend }) => {
  backend.saves = [];  // `/data/options` sem `prologue_stream` = off
  await toPrologueStep(page);
  await expect(page.getByText("O Chamado")).toBeVisible();
  expect(count(backend, "/game/prologue/stream")).toBe(0);
  expect(count(backend, "/game/prologue")).toBe(1);
  await expect(page.getByRole("button", { name: "Começar a jornada" })).toBeEnabled();
});

test("404 tardio do stream (servidor desligou depois das opções) cai no POST", async ({ page, backend }) => {
  backend.saves = [];
  backend.prologueStreamMode = "on";
  backend.prologueStreamGone = true;
  await toPrologueStep(page);
  await expect(page.getByText("O Chamado")).toBeVisible();  // o POST da fixture respondeu
  expect(count(backend, "/game/prologue/stream")).toBe(1);
  expect(count(backend, "/game/prologue")).toBe(1);
  await expect(page.getByRole("button", { name: "Começar a jornada" })).toBeEnabled();
});

test("erro depois de accepted volta ao passo 5 sem 2º POST", async ({ page, backend }) => {
  backend.saves = [];
  backend.prologueStreamMode = "on";
  await controlStream(page);
  await toPrologueStep(page);
  await push(page, frame("accepted", {}));
  await push(page, frame("prologue", { chunk: "Você chega", done: false, live: true }));
  await push(page, frame("error", { detail: "Erro interno ao gerar o prólogo.", code: 500, error_code: "internal_error" }));
  await expect(page.getByText(/O prólogo falhou/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Tecer o prólogo" })).toBeVisible();  // passo 5 do wizard (Identidade)
  expect(count(backend, "/game/prologue")).toBe(0);  // nunca refaz sozinho
  expect(await page.evaluate(() => (window as unknown as { __streamCalls: number }).__streamCalls)).toBe(1);
});


// --- SPEC-423 B2: a abertura (POST /game/new/stream) ---------------------------------------------

type OpeningWindow = { __oPush?: (t: string) => void; __oClose?: () => void; __oBodies?: Array<{ action_id?: string }> };

/** Troca o `fetch` de `/game/new/stream` por um corpo que o teste alimenta; cada chamada abre um corpo novo. */
async function controlOpening(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as OpeningWindow;
    const original = window.fetch.bind(window);
    w.__oBodies = [];
    window.fetch = (input, init) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      if (!url.endsWith("/game/new/stream")) return original(input, init);
      w.__oBodies!.push(JSON.parse(String(init?.body ?? "{}")));
      let controller!: ReadableStreamDefaultController<Uint8Array>;
      const body = new ReadableStream<Uint8Array>({ start(c) { controller = c; } });
      w.__oPush = (text) => controller.enqueue(new TextEncoder().encode(text));
      w.__oClose = () => controller.close();
      return Promise.resolve(new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } }));
    };
  });
}

const pushOpening = (page: Page, text: string) => page.evaluate((t) => (window as unknown as OpeningWindow).__oPush!(t), text);
const closeOpening = (page: Page) => page.evaluate(() => (window as unknown as OpeningWindow).__oClose!());
const openingBodies = (page: Page) => page.evaluate(() => (window as unknown as OpeningWindow).__oBodies ?? []);
const newState = (message: string) => ({ ...gameState("game-created", "Mira"), message });
const SERVER_ERROR = { detail: "Erro interno ao criar o jogo.", code: 500, error_code: "internal_error", narrative_shown: true };

async function startJourney(page: Page) {
  await toPrologueStep(page);
  const begin = page.getByRole("button", { name: "Começar a jornada" });
  await expect(begin).toBeEnabled();
  await begin.click();
}

const posts = (backend: { requests: Array<{ path: string; body: Record<string, unknown> | null }> }, path: string) =>
  backend.requests.filter((r) => r.path === path);

test("narração inicial aparece aos poucos e o state só chega depois", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  await controlOpening(page);
  await startJourney(page);
  await pushOpening(page, frame("accepted", {}));
  await pushOpening(page, frame("narrative", { chunk: "Você acorda no cais.", done: false, live: true }));
  await expect(page.getByText("Você acorda no cais.")).toBeVisible();  // antes de existir partida
  expect(posts(backend, "/game/new")).toHaveLength(0);
  await pushOpening(page, frame("narrative", { chunk: "", done: true }));
  await pushOpening(page, frame("state", newState("Você acorda no cais. A maré sobe.")));
  await closeOpening(page);
  await expect(page.getByText(/A maré sobe\./)).toBeVisible();
  expect(posts(backend, "/game/new")).toHaveLength(0);  // o POST de fallback nunca rodou
  expect(posts(backend, "/game/new/stream")).toHaveLength(0);  // (a rota do stream é interceptada no fetch da página)
});

test("queda depois de accepted → POST com o mesmo action_id", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  await controlOpening(page);
  await startJourney(page);
  await pushOpening(page, frame("accepted", {}));
  await pushOpening(page, frame("narrative", { chunk: "Trecho que cai.", done: false, live: true }));
  await expect(page.getByText("Trecho que cai.")).toBeVisible();
  await closeOpening(page);  // sem `state` nem `error`
  await expect.poll(() => posts(backend, "/game/new").length).toBe(1);
  const [streamed] = await openingBodies(page);
  expect(posts(backend, "/game/new")[0].body?.action_id).toBe(streamed.action_id);
  await expect(page.getByText("Trecho que cai.")).toHaveCount(0);  // o parcial sai; o POST devolve o estado
});

test("409 do POST de fallback → espera → replay com o mesmo action_id", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  backend.newGameBusy = 1;  // o worker do stream ainda roda: 1º POST = 409, 2º = recibo
  await controlOpening(page);
  await startJourney(page);
  await pushOpening(page, frame("accepted", {}));
  await closeOpening(page);
  await expect.poll(() => posts(backend, "/game/new").length, { timeout: 15_000 }).toBe(2);
  const [streamed] = await openingBodies(page);
  expect(posts(backend, "/game/new").map((r) => r.body?.action_id)).toEqual([streamed.action_id, streamed.action_id]);
});

test("não salvo + tentar de novo reusa o action_id e tira a narração órfã", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  await controlOpening(page);
  await startJourney(page);
  await pushOpening(page, frame("accepted", {}));
  await pushOpening(page, frame("narrative", { chunk: "Primeira versão do texto.", done: false, live: true }));
  await pushOpening(page, frame("narrative", { chunk: "", done: true }));
  await pushOpening(page, frame("error", SERVER_ERROR));
  await expect(page.getByText("Primeira versão do texto.")).toBeVisible();
  await expect(page.getByText("não salvo")).toBeVisible();
  await expect(page.getByRole("button", { name: "Voltar à criação" })).toBeVisible();
  expect(posts(backend, "/game/new")).toHaveLength(0);  // erro do servidor nunca refaz sozinho
  await page.getByRole("button", { name: "Tentar de novo" }).click();
  await expect.poll(async () => (await openingBodies(page)).length).toBe(2);
  const [first, second] = await openingBodies(page);
  expect(second.action_id).toBe(first.action_id);
  await expect(page.getByText("Primeira versão do texto.")).toHaveCount(0);  // a órfã sai antes do novo texto
  await pushOpening(page, frame("accepted", {}));
  await pushOpening(page, frame("narrative", { chunk: "Segunda versão.", done: false, live: true }));
  await pushOpening(page, frame("state", newState("Segunda versão.")));
  await closeOpening(page);
  await expect(page.getByText("Segunda versão.")).toBeVisible();
  await expect(page.getByText("não salvo")).toHaveCount(0);
});

test("404 do stream (desligou depois das opções) → POST com o mesmo action_id", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  backend.openingStreamGone = true;
  await startJourney(page);
  await expect.poll(() => posts(backend, "/game/new").length).toBe(1);
  const tried = posts(backend, "/game/new/stream");
  expect(tried).toHaveLength(1);
  expect(posts(backend, "/game/new")[0].body?.action_id).toBe(tried[0].body?.action_id);
});

test("servidor off: o cliente nem chama a rota da abertura e usa o POST de hoje", async ({ page, backend }) => {
  backend.saves = [];  // `/data/options` sem `opening_stream` = off
  await startJourney(page);
  await expect.poll(() => posts(backend, "/game/new").length).toBe(1);
  expect(posts(backend, "/game/new/stream")).toHaveLength(0);
});

test("duplo clique em Começar a jornada gera 1 só requisição de criação", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  await controlOpening(page);
  await toPrologueStep(page);
  const begin = page.getByRole("button", { name: "Começar a jornada" });
  await expect(begin).toBeEnabled();
  await begin.dblclick();
  await pushOpening(page, frame("accepted", {}));
  await pushOpening(page, frame("narrative", { chunk: "Texto.", done: false, live: true }));
  await expect(page.getByText("Texto.")).toBeVisible();
  expect(await openingBodies(page)).toHaveLength(1);
  expect(posts(backend, "/game/new")).toHaveLength(0);
});

test("abertura pelo stream mostra o aviso de modo simulado (state.simulated)", async ({ page, backend }) => {
  backend.saves = [];
  backend.openingStreamMode = "on";
  await controlOpening(page);
  await startJourney(page);
  await pushOpening(page, frame("accepted", {}));
  await pushOpening(page, frame("narrative", { chunk: "Você acorda.", done: false, live: true }));
  await pushOpening(page, frame("state", { ...newState("Você acorda."), simulated: true }));
  await closeOpening(page);
  await expect(page.getByText(/Modo simulado/)).toBeVisible();
});
