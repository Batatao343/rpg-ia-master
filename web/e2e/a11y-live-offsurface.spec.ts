// SPEC-470: fora da Crônica no celular, a região viva do turno (`.ws-composer > .sr-only[aria-live]`, SPEC-320 R1)
// continua na árvore de acessibilidade, enquanto o resto do compositor segue fora da vista e do foco.
// Helpers locais no padrão de action-queue.spec.ts (openGame, composer, live, toNarrated, closeTurn, a11y).
import AxeBuilder from "@axe-core/playwright";
import { test, expect } from "./fixtures";
import type { Locator, Page } from "@playwright/test";
import { installControlledSse, ev, push, closeSse, waitSseReqs, finalState } from "./sseControl";

test.beforeEach(async ({ backend }) => {
  backend.allowFailure(/fonts\.(googleapis|gstatic)\.com/);
  backend.allowConsole(/ERR_CONNECTION_CLOSED|Failed to load resource/);
});

async function openGame(page: Page, name = "Ayla") {
  await page.goto("/");
  await page.getByRole("heading", { name: "Continuar jornada" }).waitFor();
  await page.getByRole("button", { name: new RegExp(`^${name}`) }).click();
  await expect(page.getByText(name, { exact: true }).first()).toBeVisible();
}

const composer = (page: Page) => page.getByRole("textbox", { name: "Sua ação" });
const live = (page: Page) => page.locator(".ws-composer > .sr-only[aria-live]");
const surfaceBar = (page: Page) => page.getByRole("navigation", { name: "Superfícies" });
const goTo = (page: Page, name: string) => surfaceBar(page).getByRole("button", { name, exact: true }).click();
const NARRATION = ": ack\n\n" + ev("narrative", { chunk: "A névoa sobe do porto.", done: false }) + ev("narrative", { chunk: "", done: true });

/** Verdadeiro quando o elemento está na árvore de acessibilidade: renderizado (sem `display: none` nem
 *  `visibility: hidden` no caminho) e sem ancestral `aria-hidden`, `inert` ou `hidden`. `.sr-only` passa. */
const exposedToAT = (loc: Locator) =>
  loc.evaluate((el) => el.checkVisibility({ visibilityProperty: true }) && !el.closest('[aria-hidden="true"], [inert], [hidden]'));

async function a11y(page: Page, label: string) {
  const result = await new AxeBuilder({ page }).analyze();
  const blocking = result.violations.filter((v) => v.impact === "critical" || v.impact === "serious");
  expect(blocking, `${label}: ` + blocking.map((v) => `${v.id}: ${v.help}`).join("\n")).toEqual([]);
}

async function toNarrated(page: Page) {
  await composer(page).fill("olho ao redor");
  await composer(page).press("Enter");
  await waitSseReqs(page, 1);
  await push(page, NARRATION);
  await expect(live(page)).toContainText("registrando…");
}

const closeTurn = async (page: Page) => {
  await push(page, ev("state", await finalState(page, "A névoa sobe do porto.")));
  await closeSse(page);
};

for (const [width, height] of [[390, 844], [320, 568]] as const) {
  test.describe(`${width}x${height}`, () => {
    test.use({ viewport: { width, height } });

    test("fora da Crônica: a fase do turno chega à região viva exposta", async ({ page }) => {
      await installControlledSse(page);
      await openGame(page);
      await composer(page).fill("olho ao redor");
      await composer(page).press("Enter");
      await waitSseReqs(page, 1);
      await goTo(page, "Personagem");
      await expect(page.getByTestId("surface-title")).toHaveText("Personagem");
      await push(page, NARRATION);
      await expect(live(page)).toHaveCount(1);
      await expect(live(page)).toContainText("registrando…");
      expect(await exposedToAT(live(page))).toBe(true);
      const exposed = await page.locator("form.ws-composer [aria-live]").evaluateAll(
        (els) => els.filter((el) => (el as HTMLElement).checkVisibility({ visibilityProperty: true })
          && !el.closest('[aria-hidden="true"], [inert], [hidden]')).length);
      expect(exposed).toBe(1);
      await a11y(page, "Personagem com turno em voo");
      await closeTurn(page);
    });

    test("fora da Crônica: o compositor continua fora da vista e do foco", async ({ page }) => {
      await openGame(page);
      await goTo(page, "Personagem");
      await expect(page.getByTestId("surface-title")).toHaveText("Personagem");
      await expect(composer(page)).toBeHidden();
      await expect(page.locator("form.ws-composer").getByRole("button")).toHaveCount(0);
      for (const sel of [".turn-status", ".queued-action", ".voice-status", ".composer-hint"]) {
        await expect(page.locator(`form.ws-composer ${sel}`)).toBeHidden();
      }
      await expect(live(page)).toHaveCount(1);
      await page.getByTestId("surface-title").focus();
      for (let i = 0; i < 10; i++) {
        await page.keyboard.press("Tab");
        expect(await page.evaluate(() => document.activeElement?.closest("form.ws-composer") ?? null)).toBeNull();
      }
      const h = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--composer-h").trim());
      expect(h).toBe("0px");
      const box = await page.locator("form.ws-composer").boundingBox();
      expect(box?.height ?? 0).toBe(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
      await goTo(page, "Crônica");
      await expect(composer(page)).toBeVisible();
      const back = await page.evaluate(() => parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--composer-h")));
      expect(back).toBeGreaterThan(0);
    });
  });
}

test.describe("390x844", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("celular: devolução por combate anunciada na superfície Combate", async ({ page, backend }) => {
    backend.actionQueue = true;
    await installControlledSse(page);
    await openGame(page);
    await toNarrated(page);
    await composer(page).fill("olho o céu");
    await composer(page).press("Enter");
    await expect(page.locator(".queued-action")).toBeVisible();
    backend.armCombat("game-a");
    await closeTurn(page);
    await expect(page.getByTestId("surface-title")).toHaveText("Combate");
    await expect(live(page)).toContainText("A ação na fila não foi enviada: começou um combate");
    expect(await exposedToAT(live(page))).toBe(true);
    await a11y(page, "Combate com devolução da fila");
  });
});

test.describe("1440x900", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("desktop: nada muda", async ({ page }) => {
    await openGame(page);
    await expect(page.locator("form.ws-composer")).not.toHaveClass(/is-offsurface/);
    await expect(composer(page)).toBeVisible();
    expect(await exposedToAT(live(page))).toBe(true);
  });
});
