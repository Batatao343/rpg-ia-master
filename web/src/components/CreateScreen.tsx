import { errMsg, errRequestId } from "../lib/errorMessages";
import { useEffect, useMemo, useState } from "react";
import * as api from "../api";
import type {
  CreateOptions,
  CreatePayload,
  GameResponse,
  OnboardingData,
  RaceTrait,
  StartScenario,
} from "../types";
import { Frame, Divider } from "./ornaments";
import { Sigil } from "./Sigil";
import { VisualArtwork } from "./VisualArtwork";
import { Icon } from "../design/icons";

const LEVELS = [
  { v: 1, label: "Iniciante · 1" },
  { v: 3, label: "Aventureiro · 3" },
  { v: 5, label: "Veterano · 5" },
  { v: 10, label: "Herói · 10" },
  { v: 20, label: "Lenda · 20" },
];

// spec onboarding-valoria (R5): wizard de 5 passos com navegação livre
const STEPS = ["O Mundo", "Origem", "Vocação", "Região", "Identidade"];

const ATTR_LABELS: Record<string, string> = {
  str: "FOR", dex: "DES", con: "CON", int: "INT", wis: "SAB", cha: "CAR",
};

// Resume os efeitos mecânicos ativos de um trait em chips curtos.
function traitEffectChips(t: RaceTrait): string[] {
  const chips: string[] = [];
  const eff = t.effects || {};
  const attrs = eff["attr_bonus"] as Record<string, number> | undefined;
  if (attrs) for (const [k, v] of Object.entries(attrs)) chips.push(`+${v} ${ATTR_LABELS[k] || k.toUpperCase()}`);
  const saves = eff["save_bonus"] as Record<string, number> | undefined;
  if (saves) for (const [k, v] of Object.entries(saves)) chips.push(`+${v} save ${ATTR_LABELS[k] || k.toUpperCase()}`);
  if (typeof eff["mana_bonus"] === "number") chips.push(`+${eff["mana_bonus"]} Mana`);
  if (typeof eff["stamina_bonus"] === "number") chips.push(`+${eff["stamina_bonus"]} Vigor`);
  if (typeof eff["defense_bonus"] === "number") chips.push(`+${eff["defense_bonus"]} Defesa`);
  if (typeof eff["gold_bonus"] === "number") chips.push(`+${eff["gold_bonus"]} ouro`);
  const resists = eff["condition_resist"] as string[] | undefined;
  if (resists?.length) chips.push(`resiste: ${[...new Set(resists.map((r) => r.normalize("NFC")))].slice(0, 3).join(", ")}`);
  const items = eff["start_items"] as string[] | undefined;
  if (items?.length) chips.push(...items);
  return chips;
}

interface Props {
  busy: boolean;
  continueData: GameResponse | null;
  onCreate: (payload: CreatePayload) => void;
  onContinue: () => void;
  onSimulate: () => void;
  onError: (msg: string, requestId?: string) => void;
}

export function CreateScreen({ busy, continueData, onCreate, onContinue, onSimulate, onError }: Props) {
  const [opts, setOpts] = useState<CreateOptions>({ races: [], classes: [], regions: [] });
  const [lore, setLore] = useState<OnboardingData | null>(null);
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [race, setRace] = useState("");
  const [className, setClassName] = useState("");
  const [region, setRegion] = useState("");
  const [level, setLevel] = useState(1);
  const [backstory, setBackstory] = useState("");
  const [appearance, setAppearance] = useState("");
  const [visualExclusions, setVisualExclusions] = useState("");
  const [artBrief, setArtBrief] = useState("");
  const [artBriefBusy, setArtBriefBusy] = useState(false);
  const [generatePortrait, setGeneratePortrait] = useState(false);
  // spec inicio-personalizado (R9): passo 6 — prólogo confirmável
  const [scenario, setScenario] = useState<StartScenario | null>(null);
  const [scenarioToken, setScenarioToken] = useState<string | null>(null);
  const [prologueBusy, setPrologueBusy] = useState(false);
  // SPEC-423 R8: texto do prólogo que chega ao vivo, antes do evento `scenario`
  const [liveText, setLiveText] = useState("");

  useEffect(() => {
    Promise.all([api.getOptions(), api.getOnboarding().catch(() => null)])
      .then(([o, ob]) => {
        setOpts(o);
        setLore(ob);
        setRace((r) => r || o.races[0] || "");
        setClassName((c) => c || o.classes[0] || "");
        setRegion((rg) => rg || o.regions[0] || "");
      })
      .catch((e) =>
        onError("Não consegui carregar as opções. A API está rodando? (" + errMsg(e) + ")", errRequestId(e)),
      );
  }, [onError]);

  // Cards de raça na ordem canônica de origins.json (chaveados por id no lore)
  const raceCards = useMemo(() => {
    if (!lore) return [];
    return (opts.races_full || []).map((r) => ({ full: r, card: lore.races[r.id] }));
  }, [lore, opts]);

  const regionCards = useMemo(() => (lore ? Object.entries(lore.regions) : []), [lore]);

  function payload(): CreatePayload {
    return {
      name: name.trim() || "Herói",
      race,
      class_name: className,
      region,
      level,
      backstory: backstory.trim(),
      appearance: appearance.trim(),
      visual_exclusions: visualExclusions.trim(),
      generate_portrait: generatePortrait && !!artBrief,
    };
  }

  // Fallback: sem lore (arquivo/endpoint indisponível), mantém o formulário clássico
  const wizard = !!lore;

  // Passo 5 → 6: gera o prólogo (1 chamada SMART no servidor) e mostra a
  // tela de confirmação. Falha → volta ao passo 5 com aviso (nunca trava).
  async function requestPrologue() {
    setStep(5);
    setPrologueBusy(true);
    setScenario(null);
    setScenarioToken(null);
    setLiveText("");
    try {
      const r = await fetchPrologue();
      setScenario(r.scenario);
      setScenarioToken(r.scenario_token ?? null);
    } catch (e) {
      onError("O prólogo falhou: " + errMsg(e), errRequestId(e));
      setStep(4);
    } finally {
      setPrologueBusy(false);
    }
  }

  // SPEC-423 R8: tenta o stream. Sem `accepted` (404 `off`, rede antes do 1º byte) cai no POST de
  // sempre; depois de `accepted` o erro sobe e NUNCA se refaz o prólogo (seria um 2º SMART cobrado).
  async function fetchPrologue() {
    let text = "";
    try {
      return await api.postPrologueStream(payload(), {
        onChunk: (chunk) => { text += chunk; setLiveText(text); },
        onReset: () => { text = ""; setLiveText(""); },
      });
    } catch (e) {
      if (!(e instanceof api.StreamFailure)) throw e;
      if (e.accepted) throw e.cause;
    }
    setLiveText("");
    return api.postPrologue(payload());
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (wizard) {
      void requestPrologue();
    } else {
      onCreate(payload());
    }
  }

  async function reviewArtBrief() {
    setArtBriefBusy(true);
    try {
      const result = await api.postArtBrief({
        name: name.trim() || "Herói", race, class_name: className, region,
        appearance, visual_exclusions: visualExclusions,
      });
      setArtBrief(result.rendered_prompt);
    } catch (error) {
      onError("Não consegui montar o brief visual: " + errMsg(error), errRequestId(error));
    } finally {
      setArtBriefBusy(false);
    }
  }

  const canNext = step === 1 ? !!race : step === 2 ? !!className : step === 3 ? !!region : true;

  return (
    <main className="create">
      <Frame className={"create__frame" + (wizard && step >= 1 && step <= 3 ? " create__frame--wide" : "")}>
        <div className="create__seal"><Sigil size={48} /></div>
        <header className="create__head">
          <p className="kicker">Dark Fantasy · Narrado por um mestre artificial</p>
          <h1 className="create__title">Valoria te espera à beira do Abismo</h1>
          {(!wizard || step === 0) && (
            <p className="create__sub">
              Um mundo sombrio aguarda. Defina quem caminha nele — o resto, a história escreve.
            </p>
          )}
        </header>

        {wizard && step < 5 && (
          <nav className="wizard__steps" aria-label="Passos da criação">
            {STEPS.map((label, i) => (
              <button
                key={label}
                type="button"
                className="wizard__step"
                aria-current={step === i ? "step" : undefined}
                onClick={() => setStep(i)}
              >
                <span className="wizard__stepnum">{i + 1}</span>
                <span className="wizard__steplabel">{label}</span>
              </button>
            ))}
          </nav>
        )}

        <Divider />

        {wizard && step === 0 && (
          <section className="wizard__intro">
            <h2 className="wizard__title">{lore.world_intro.title}</h2>
            {lore.world_intro.paragraphs.map((p, i) => (
              <p key={i} className="wizard__para">{p}</p>
            ))}
            <div className="form__actions">
              <button type="button" className="btn btn--primary" onClick={() => setStep(1)}>
                Continuar
              </button>
              <button type="button" className="btn btn--ghost" onClick={() => setStep(1)}>
                Pular introdução
              </button>
              {continueData && (
                <button type="button" className="btn btn--ghost" onClick={onContinue}>
                  Continuar jornada anterior
                </button>
              )}
            </div>
          </section>
        )}

        {wizard && step === 1 && (
          <section>
            <h2 className="wizard__title">Quem você é?</h2>
            <div className="cards" role="radiogroup" aria-label="Origem (raça)">
              {raceCards.map(({ full, card }) => (
                <article
                  key={full.id}
                  className="card"
                  data-effect="choice.select"
                  data-effect-state={race === full.name ? "selected" : "idle"}
                  data-selected={race === full.name}
                >
                  <VisualArtwork asset={opts.visuals?.races?.[full.id] ?? null}
                    name={card?.name || full.name} className="card__art" variant="card" />
                  <button type="button" className="card__name card__select" aria-pressed={race === full.name}
                    onClick={() => setRace(full.name)}>{card?.name || full.name}</button>
                  <span className="card__tagline">{card?.tagline || full.desc}</span>
                  {card && <span className="card__desc">{card.description}</span>}
                  <span className="card__chips">
                    {(full.traits || []).map((t) => (
                      <span key={t.id} className="chip" title={t.desc}>{t.name}</span>
                    ))}
                    {(full.traits || []).flatMap(traitEffectChips).map((c, i) => (
                      <span key={"e" + i} className="chip chip--mech">{c}</span>
                    ))}
                  </span>
                </article>
              ))}
            </div>
          </section>
        )}

        {wizard && step === 2 && (
          <section>
            <h2 className="wizard__title">Como você sobrevive?</h2>
            {className && lore.classes[className] && (
              <div className="class-stage" aria-live="polite">
                <VisualArtwork asset={opts.visuals?.classes?.[className] ?? null}
                  name={className} className="class-stage__art" variant="card" />
                <div className="class-stage__detail">
                  <h3 className="class-stage__name">{className}</h3>
                  <p className="class-stage__tagline">{lore.classes[className].tagline}</p>
                  <p className="class-stage__desc">{lore.classes[className].description}</p>
                  <p className="class-stage__hook">{lore.classes[className].playstyle}</p>
                </div>
              </div>
            )}
            <div className={"cards" + (className ? " cards--staged" : "")} role="radiogroup" aria-label="Vocação (classe)">
              {opts.classes.map((cls) => {
                const card = lore.classes[cls];
                return (
                  <article
                    key={cls}
                    className="card"
                    data-effect="choice.select"
                    data-effect-state={className === cls ? "selected" : "idle"}
                    data-selected={className === cls}
                  >
                    <VisualArtwork asset={opts.visuals?.classes?.[cls] ?? null}
                      name={cls} className="card__art" variant="card" />
                    <button type="button" className="card__name card__select" aria-pressed={className === cls}
                      onClick={() => setClassName(cls)}>{cls}</button>
                    {card && (
                      <>
                        <span className="card__tagline">{card.tagline}</span>
                        <span className="card__desc">{card.description}</span>
                        <span className="card__hook">{card.playstyle}</span>
                      </>
                    )}
                  </article>
                );
              })}
            </div>
          </section>
        )}

        {wizard && step === 3 && (
          <section>
            <h2 className="wizard__title">De onde você vem?</h2>
            <div className="cards" role="radiogroup" aria-label="Região inicial">
              {regionCards.map(([rid, card]) => (
                <button
                  key={rid}
                  type="button"
                  className="card"
                  data-effect="choice.select"
                  data-effect-state={region === card.name ? "selected" : "idle"}
                  aria-pressed={region === card.name}
                  onClick={() => setRegion(card.name)}
                >
                  <span className="card__name">{card.name}</span>
                  <span className="card__tagline">{card.tagline}</span>
                  <span className="card__desc">{card.description}</span>
                  <span className="card__hook">{card.hook}</span>
                  <span className="card__chips"><span className="chip chip--mech">{card.bonus}</span></span>
                </button>
              ))}
            </div>
          </section>
        )}

        {(!wizard || step === 4) && (
          <form className="form" autoComplete="off" onSubmit={submit}>
            <div className="field">
              <label htmlFor="f-name">Nome do herói</label>
              <input
                id="f-name"
                type="text"
                placeholder="Ex.: Valerius"
                maxLength={40}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>

            {!wizard && (
              <>
                <div className="form__row">
                  <div className="field">
                    <label htmlFor="f-race">Origem (raça)</label>
                    <select id="f-race" value={race} onChange={(e) => setRace(e.target.value)}>
                      {opts.races.map((v) => (
                        <option key={v} value={v}>{v}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="f-class">Vocação (classe)</label>
                    <select id="f-class" value={className} onChange={(e) => setClassName(e.target.value)}>
                      {opts.classes.map((v) => (
                        <option key={v} value={v}>{v}</option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="f-region">Região inicial</label>
                  <select id="f-region" value={region} onChange={(e) => setRegion(e.target.value)}>
                    {opts.regions.map((v) => (
                      <option key={v} value={v}>{v}</option>
                    ))}
                  </select>
                </div>
              </>
            )}

            {wizard && (
              <p className="wizard__summary">
                {race} · {className} · {region}
              </p>
            )}

            <div className="field">
              <span className="field__label">Nível inicial</span>
              <div className="segmented" role="radiogroup" aria-label="Nível inicial">
                {LEVELS.map((l) => (
                  <button
                    type="button"
                    key={l.v}
                    className="seg"
                    aria-pressed={level === l.v}
                    onClick={() => setLevel(l.v)}
                  >
                    {l.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="field">
              <label htmlFor="f-back">
                Quem é você? <span className="muted">(opcional)</span>
              </label>
              <textarea
                id="f-back"
                rows={3}
                maxLength={2000}
                placeholder="De onde veio, o que busca, o que deixou para trás? Sua descrição molda o início da história."
                value={backstory}
                onChange={(e) => setBackstory(e.target.value)}
              />
            </div>

            <div className="field">
              <label htmlFor="f-appearance">
                Aparência visual <span className="muted">(opcional, não altera mecânica)</span>
              </label>
              <textarea id="f-appearance" rows={3} maxLength={1000}
                placeholder="Descreva idade adulta, pele, cabelo, corpo, roupas, cicatrizes e detalhes que devem ser preservados."
                value={appearance} onChange={(e) => { setAppearance(e.target.value); setArtBrief(""); setGeneratePortrait(false); }} />
            </div>
            <div className="field">
              <label htmlFor="f-visual-exclusions">O que não deve aparecer</label>
              <input id="f-visual-exclusions" maxLength={500}
                placeholder="Ex.: sem elmo, sem capa, sem pose acrobática"
                value={visualExclusions}
                onChange={(e) => { setVisualExclusions(e.target.value); setArtBrief(""); setGeneratePortrait(false); }} />
            </div>
            <button type="button" className="btn btn--ghost" disabled={artBriefBusy}
              onClick={() => void reviewArtBrief()}>
              {artBriefBusy ? "Adaptando…" : "Revisar brief visual (sem gerar/cobrar)"}
            </button>
            {artBrief && (
              <>
                <details className="field" open>
                  <summary>Brief adaptado às âncoras de Valoria</summary>
                  <pre className="wizard__para">{artBrief}</pre>
                </details>
                <label className="field">
                  <span>
                    <input type="checkbox" checked={generatePortrait}
                      onChange={(event) => setGeneratePortrait(event.target.checked)} />{" "}
                    Quero consultar o preço do retrato
                  </span>
                  <small className="muted">
                    Depois da criação, você verá o custo em Estilhas e poderá confirmar ou cancelar.
                  </small>
                </label>
              </>
            )}

            <div className="form__actions">
              {continueData && (
                <button type="button" className="btn btn--ghost" onClick={onContinue}>
                  Continuar jornada anterior
                </button>
              )}
              {wizard && (
                <button type="button" className="btn btn--ghost" onClick={() => setStep(3)}>
                  Voltar
                </button>
              )}
              <button type="submit" className="btn btn--primary" disabled={busy || prologueBusy}>
                {wizard
                  ? prologueBusy ? "Tecendo…" : "Tecer o prólogo"
                  : busy ? "Forjando…" : "Começar a jornada"}
              </button>
            </div>
          </form>
        )}

        {wizard && step === 5 && (
          <section className="prologue">
            {(prologueBusy || !scenario) && !liveText ? (
              <div className="prologue__loading" role="status">
                <p className="wizard__title">O destino tece seu prólogo…</p>
                <p className="wizard__para prologue__pulse">
                  {name.trim() || "Herói"} · {race} · {className} · {region}
                </p>
              </div>
            ) : (
              <>
                {/* SPEC-423 R8: título e chips esperam o `scenario`; o texto chega aos poucos */}
                <h2 className="wizard__title">
                  {scenario && !prologueBusy ? scenario.arc_title : "O destino tece seu prólogo…"}
                </h2>
                <p className="wizard__summary">
                  {name.trim() || "Herói"} · {race} · {className} · nível {level} · {region}
                </p>
                {(scenario && !prologueBusy ? scenario.prologue : liveText).split(/\n+/).map((p, i, all) => (
                  <p key={i} className="wizard__para prologue__text">
                    {p}
                    {prologueBusy && i === all.length - 1 && <span className="msg__cursor" aria-hidden="true" />}
                  </p>
                ))}
                {scenario && !prologueBusy && scenario.seeking && (
                  <p className="wizard__para prologue__seeking">
                    <strong>O que você busca:</strong> {scenario.seeking}
                  </p>
                )}
                {scenario && !prologueBusy && (scenario.seed_npcs.length > 0 || scenario.plot_npc_id) && (
                  <div className="prologue__npcs">
                    {scenario.seed_npcs.map((n) => (
                      <span key={n.name} className="chip" title={n.persona}>
                        {n.name} — {n.role}
                        {scenario.personal_npc && n.name === scenario.personal_npc.name
                          ? " (da sua história)"
                          : ""}
                      </span>
                    ))}
                    {scenario.plot_npc_id && scenario.plot_npc_name && (
                      <span className="chip" title={scenario.plot_npc_hook}>
                        {scenario.plot_npc_name}
                        {scenario.plot_npc_hook ? ` — ${scenario.plot_npc_hook}` : ""} (do mundo)
                      </span>
                    )}
                  </div>
                )}
                <div className="form__actions">
                  <button
                    type="button"
                    className="btn btn--primary"
                    disabled={busy || !scenario || prologueBusy}
                    onClick={() => scenario && onCreate({ ...payload(), scenario, scenario_token: scenarioToken })}
                  >
                    {busy ? "Forjando…" : "Começar a jornada"}
                  </button>
                  <button
                    type="button"
                    className="btn btn--ghost"
                    disabled={busy || !scenario || prologueBusy}
                    onClick={() => setStep(4)}
                  >
                    Refinar história
                  </button>
                </div>
              </>
            )}
          </section>
        )}

        {wizard && step > 0 && step < 4 && (
          <div className="form__actions wizard__nav">
            {continueData && (
              <button type="button" className="btn btn--ghost" onClick={onContinue}>
                Continuar jornada anterior
              </button>
            )}
            <button type="button" className="btn btn--ghost" onClick={() => setStep(step - 1)}>
              Voltar
            </button>
            <button
              type="button"
              className="btn btn--primary"
              disabled={!canNext}
              onClick={() => setStep(step + 1)}
            >
              Continuar
            </button>
          </div>
        )}

        <button type="button" className="btn btn--ghost simulator-link" disabled={busy} onClick={onSimulate}>
          <Icon name="combat" /> Arena de treino
        </button>
      </Frame>
    </main>
  );
}
