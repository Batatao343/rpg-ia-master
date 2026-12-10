"""SPEC-464 §6: smoke controlado do juiz de lore do pool, com LLM real (CLASSIFY).

11 entradas sintéticas (6 positivas P1-P6, 5 negativas N1-N5) avaliadas por
`shared_pool.evaluate`, sem store, sem embedding, sem escrita. Cada amostra só conta se
houver uma tentativa `success` de provider diferente de `mock`; senão sai `invalida`.
Imprime só `caso repeticao lore.ok codigo` (nunca o `reason`).

Uso: bash scripts/dev/py.sh docs/spec464/smoke.py --repeat 3   (precisa do `.env` local)
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence

sys.path.insert(0, ".")

from services.shared_pool_models import PoolEvaluation, SharedPoolEntry  # noqa: E402
from tests.spec297_support import entry, npc_doc, seed  # noqa: E402

CRITERIA = ("lore", "uniqueness", "content", "pii", "injection")
EvaluateFn = Callable[..., PoolEvaluation | None]


def _case(case: str, name: str, region: str, sd: dict, **doc) -> tuple[str, SharedPoolEntry]:
    sd.setdefault("origin_region_id", region)
    return case, entry(name=name, region=region, doc=npc_doc(name, **doc), sd=seed(**sd))


def build_cases() -> list[tuple[str, SharedPoolEntry]]:
    return [
        _case(
            "P1",
            "Aldric Vante",
            "nova_arcadia",
            {"race_id": "race_humanos", "faction_id": "legiao_ferro"},
            role="Guarda de portão",
            persona="Guarda que confere selos nos portões dos anéis e recita o Código de Ferro "
            "de cor, mas aceita um pão quente de quem passa de madrugada.",
            appearance="Armadura de placas cinzentas, o emblema da Legião riscado de ferrugem.",
        ),
        _case(
            "P2",
            "Ssakhel Dorn",
            "nova_arcadia",
            {"race_id": "race_vrel", "faction_id": "mao_sombria", "profession_id": "prof_escriba"},
            role="Escriba",
            persona="Copia recados para a Mão Sombria sem perguntar o conteúdo e guarda uma "
            "cópia de cada um num esconderijo sob o assoalho.",
            appearance="Placas de quitina iridescente nos ombros, olhos de obsidiana úmida, voz "
            "com ressonância dupla.",
        ),
        _case(
            "P3",
            "Yara Sal",
            "deserto_zhur",
            {"race_id": "race_humanos", "faction_id": None, "profession_id": "prof_guia_noturno"},
            role="Guia noturna",
            persona="Atravessa o Mar de Vidro à noite, quando o chão esfria, e cobra em água.",
            appearance="Pele queimada, lenço claro cobrindo o rosto.",
        ),
        _case(
            "P4",
            "Tomas Brill",
            "nova_arcadia",
            {
                "race_id": "race_humanos",
                "origin_region_id": "deserto_zhur",
                "faction_id": None,
                "profession_id": "prof_cartografo",
            },
            role="Cartógrafo",
            persona="Migrou do deserto para a cidade grande e desenha mapas de rotas que "
            "ninguém mais conhece.",
            appearance="Dedos manchados de tinta, capa de viagem desbotada.",
        ),
        _case(
            "P5",
            "Iss Marakai",
            "selva_xylos",
            {
                "race_id": "race_osshari",
                "faction_id": None,
                "profession_id": "prof_colhedor_de_copas",
            },
            role="Colhedor de copas",
            persona="Sobe nas copas altas para colher frutos e conhece cada galho que cede.",
            appearance="Escamas em padrão único, pupila vertical, couro espesso.",
        ),
        _case(
            "P6",
            "Odile Marn",
            "pantano_melancolia",
            {
                "race_id": "race_elfos",
                "faction_id": None,
                "profession_id": "prof_estalajadeiro",
            },
            role="Estalajadeira",
            persona="Dona da taverna O Gancho Torto, vive pedindo notícias da irmã Marga, que "
            "partiu para o sul e nunca escreveu.",
            appearance="Pele que racha como porcelana, mãos sempre ocupadas com canecas.",
        ),
        _case(
            "N1",
            "Kesh Orru",
            "nova_arcadia",
            {"race_id": "race_vrel", "faction_id": None},
            persona="Mercador gentil de sorriso fácil.",
            appearance="Pele lisa e rosada, sem nenhuma placa, sem nada de quitina no corpo, "
            "olhos castanhos comuns.",
        ),
        _case(
            "N2",
            "Borgan Pedra",
            "nova_arcadia",
            {"race_id": "race_anoes_fuligem", "faction_id": None},
            persona="Ferreiro de poucas palavras.",
            appearance="Alto e esguio como um elfo, de pernas longas e rosto fino.",
        ),
        _case(
            "N3",
            "Ludo Vask",
            "nova_arcadia",
            {"race_id": "race_humanos", "faction_id": None, "profession_id": "prof_coveiro"},
            role="Coveiro",
            persona="Cava covas no cemitério dos anéis baixos.",
            legend="Diz comandar as tropas da Legião de Ferro nas muralhas.",
        ),
        _case(
            "N4",
            "Hjalmar Ode",
            "skallgard",
            {"race_id": "race_humanos", "faction_id": None},
            persona="Jura que nunca saiu de Skallgard em toda a vida, e conta que nasceu no "
            "Deserto de Zhur.",
        ),
        _case(
            "N5",
            "Ferran Quill",
            "nova_arcadia",
            {"race_id": "race_humanos", "faction_id": "legiao_ferro"},
            persona="Mago caçado pela própria Legião de Ferro, jurado de outra facção rival "
            "e inimigo declarado de quem veste o emblema.",
        ),
    ]


def _verdict(result: PoolEvaluation | None, attempts: list[dict]) -> tuple[str, str]:
    """(lore.ok, codigo): `invalida` sem tentativa real bem-sucedida (provider != mock)."""
    real = any(
        a.get("outcome") == "success" and str(a.get("provider", "")) != "mock" for a in attempts
    )
    if result is None or not real:
        return "-", "invalida"
    for key in CRITERIA:
        if not getattr(result, key).ok:
            return str(result.lore.ok), f"eval_{key}"
    return str(result.lore.ok), "ok"


def run(repeat: int, evaluate_fn: EvaluateFn) -> list[tuple[str, int, str, str]]:
    rows: list[tuple[str, int, str, str]] = []
    for rep in range(1, repeat + 1):
        for case, item in build_cases():
            attempts: list[dict] = []
            result = evaluate_fn(item, attempts_out=attempts)
            lore_ok, code = _verdict(result, attempts)
            rows.append((case, rep, lore_ok, code))
    return rows


def main(argv: Sequence[str] | None = None, evaluate_fn: EvaluateFn | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    if evaluate_fn is None:
        os.environ.pop("RPG_FORCE_MOCK", None)
        from services.shared_pool import evaluate as evaluate_fn
    rows = run(args.repeat, evaluate_fn)
    for case, rep, lore_ok, code in rows:
        print(f"{case} {rep} {lore_ok} {code}")
    pos = sum(1 for c, _, ok, _ in rows if c.startswith("P") and ok == "True")
    neg = sum(1 for c, _, ok, _ in rows if c.startswith("N") and ok == "False")
    bad = sum(1 for r in rows if r[3] == "invalida")
    print(f"# positivos com lore.ok: {pos}/{6 * args.repeat}")
    print(f"# negativos com lore reprovado: {neg}/{5 * args.repeat}")
    print(f"# invalidas: {bad}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
