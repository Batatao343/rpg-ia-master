"""SPEC-423 Fase A: prologo ao vivo. A1: guard do texto parcial (R5), igual ao do final."""

import random

import pytest

from services import narrative_sink as sink
from services.prologue import (
    StartScenario,
    build_start_scenario,
    prologue_leak_risk,
)

CHAR = {
    "name": "Kaelen",
    "race": "Humano",
    "class_name": "Sangromante",
    "region": "Nova Arcádia",
    "level": 1,
    "backstory": "",
}
MENU = {"doors": [], "npcs": [], "source": "t"}  # so `is None` importa para o risco
LEAK = "O velho confessa o pacto com Valerius diante de todos."
CALM = (
    "A chuva fina cobre o cais de Nova Arcádia e o cheiro de sal sobe das tábuas. "
    "Você ajusta a capa e conta as moedas que restam no bolso. "
)


def _feed(guard: sink.StreamGuard, text: str, step: int = 5) -> str:
    out = ""
    for pos in range(0, len(text), step):
        out += guard.feed(text[pos : pos + step])
    return out + guard.finish()


class _StreamLLM:
    """`stream_structured` falso: entrega o campo `prologue` em deltas e devolve o cenario."""

    def __init__(self, text: str, step: int = 5, result=None):
        self.text, self.step, self.result = text, step, result

    def stream_structured(self, messages, schema, *, on_delta=None, on_reset=None, key=None):
        assert key == "prologue" or key is None
        for pos in range(0, len(self.text), self.step):
            on_delta(self.text[pos : pos + self.step])
        return self.result


def _run(text, *, menu=None, step=5, extra_risk="auto", max_chars=2000):
    base, _mock = build_start_scenario(CHAR)
    scenario = base.model_copy(update={"prologue": text})
    got: list[tuple[str, str]] = []
    token = sink.bind(lambda kind, piece: got.append((kind, piece)))
    risk = prologue_leak_risk(menu) if extra_risk == "auto" else extra_risk
    try:
        sink.narrate_structured(
            _StreamLLM(text, step, scenario),
            StartScenario,
            [],
            key="prologue",
            normalize="none",
            extra_risk=risk,
            max_chars=max_chars,
        )
    finally:
        sink.unbind(token)
    return "".join(p for k, p in got if k == "delta"), got


def test_guard_none_normalize_is_identity():
    raw = "Você chega  ao cais. [RESULTADO] ouro 5 Depois  segue.\n\nFim"
    assert _feed(sink.StreamGuard(normalize="none"), raw) == raw
    # o modo padrao limpa o recibo: so `none` e identidade
    assert _feed(sink.StreamGuard(), raw) != raw


def test_guard_none_has_no_initial_hold():
    g = sink.StreamGuard(normalize="none")
    assert g.feed("Você chega ao cais e ") == "Você chega ao cais e"  # sem o hold de 120 caracteres


def test_prologue_stream_leak_sentence_never_emitted():
    text = CALM + LEAK + " Mais uma frase depois do vazamento. Fim."
    shown, _ = _run(text, menu=MENU)
    assert "Valerius" not in shown and "pacto" not in shown and "depois do vazamento" not in shown
    assert shown == CALM.strip()  # so as frases completas e seguras antes da acusada


def test_prologue_stream_cap_2000():
    text = " ".join(f"Frase numero {i} do prologo longo." for i in range(120))
    assert len(text) > 2000
    shown, _ = _run(text, menu=None, step=7)
    assert shown == text.strip()[:2000].rstrip()
    assert len(shown) <= 2000


def _variants() -> list[str]:
    base = build_start_scenario(CHAR)[0].prologue
    sentences = [s for s in base.replace("\n", " ").split(". ") if s.strip()]
    rng = random.Random(423)
    out = [base]
    while len(out) < 30:
        picked = [sentences[i % len(sentences)] for i in rng.sample(range(40), rng.randint(2, 8))]
        text = ". ".join(p.strip(". ") for p in picked) + "."
        out.append(rng.choice(["", "  ", "\n"]) + text + rng.choice(["", " ", "\n"]))
    return out


@pytest.mark.parametrize("menu", [None, MENU])
def test_prologue_stream_final_extends_or_replaces(menu):
    for i, text in enumerate(_variants()):
        step = 1 + (i % 12)  # deltas de 1 a 12 caracteres
        leaky = i % 3 == 0 and menu is not None
        raw = text.rstrip() + (" " + LEAK + " Fim." if leaky else "")
        shown, _ = _run(raw, menu=menu, step=step)
        final = raw.strip()[:2000]
        assert "Valerius" not in shown
        if leaky:  # o final seria o template: o cliente troca em silencio (replace)
            assert "Valerius" in final and len(shown) < len(final)  # a frase acusada ficou retida
            assert raw.strip().startswith(shown)
        else:  # sem risco: o final estende o que saiu e o sufixo fecha exatamente
            assert final.startswith(shown) and sink.replace_reason(shown, final) == "none"
            assert shown == final.rstrip()


def test_leak_risk_only_with_menu():
    assert prologue_leak_risk(None) is None
    risk = prologue_leak_risk(MENU)
    assert risk(LEAK) == "prologue_leak" and risk(CALM) == ""
    shown, _ = _run(CALM + LEAK, menu=None)  # sem menu o final tambem nao checa: sai tudo
    assert "Valerius" in shown


def test_leak_checker_failure_holds_all():
    def boom(_sentence):
        raise RuntimeError("falha-do-checker")

    shown, _ = _run(CALM * 3, extra_risk=boom)
    assert shown == ""  # compose_risk falha fechada: nada sai, o final entrega


def test_leak_checker_build_failure_is_closed(monkeypatch):
    import services.prologue as prologue

    def broken(_text):
        raise ValueError("assinaturas-indisponiveis")

    monkeypatch.setattr(prologue, "_free_text_leaks", broken)
    shown, _ = _run(CALM * 3, menu=MENU)
    assert shown == ""
