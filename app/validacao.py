"""Validação por bloco do ajuste e geração de ``entregas/validacao.json``."""

from __future__ import annotations

import argparse
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from app.contratos import MODELO_VERSAO, Entrada
from app.dados import BASE_PADRAO, Parcela, ler
from app.modelo import FATOR_RENDIMENTO, ajustar_medias, carregar_modelo, otimizar

BLOCOS = ("B1", "B2", "B3", "B4", "B5", "B6")

CENARIOS = (
    (Decimal("1.00"), Decimal("8.00")),
    (Decimal("1.00"), Decimal("0.00")),
    (Decimal("1.00"), Decimal("30.00")),
)


def _medias(parcelas: list[Parcela]) -> dict[Fraction, Fraction]:
    acumulado: dict[Fraction, list[Fraction]] = {}
    for parcela in parcelas:
        acumulado.setdefault(parcela.tratamento, []).append(parcela.rendimento)
    return {
        tratamento: sum(valores, Fraction(0)) / len(valores)
        for tratamento, valores in acumulado.items()
    }


def _mae(predicoes: list[Fraction], observacoes: list[Fraction]) -> float:
    return float(
        sum(
            (abs(predicao - observacao) for predicao, observacao in zip(predicoes, observacoes)),
            Fraction(0),
        )
        / len(observacoes)
    )


def validar(parcelas: tuple[Parcela, ...]) -> dict[str, object]:
    """Retira cada bloco, ajusta nos cinco restantes e mede o erro de predição."""
    folds: list[dict[str, object]] = []
    for bloco in BLOCOS:
        treino = [parcela for parcela in parcelas if parcela.bloco != bloco]
        teste = [parcela for parcela in parcelas if parcela.bloco == bloco]
        coeficientes = ajustar_medias(_medias(treino))
        quad, lin, const = coeficientes
        medias_teste = _medias(teste)
        tratamentos = sorted(medias_teste)
        predicoes = [
            FATOR_RENDIMENTO * (quad * t * t + lin * t + const)
            for t in tratamentos
        ]
        observacoes = [FATOR_RENDIMENTO * medias_teste[t] for t in tratamentos]

        media_treino = sum(
            (parcela.rendimento for parcela in treino), Fraction(0)
        ) / len(treino)
        baseline = FATOR_RENDIMENTO * media_treino
        erros_baseline = [abs(baseline - observacao) for observacao in observacoes]

        folds.append(
            {
                "bloco": bloco,
                "mae_modelo_kg_ha": _mae(predicoes, observacoes),
                "mae_baseline_kg_ha": float(
                    sum(erros_baseline, Fraction(0)) / len(observacoes)
                ),
            }
        )

    globais = {
        "mae_modelo_kg_ha": sum(
            fold["mae_modelo_kg_ha"] for fold in folds
        ) / len(folds),
        "mae_baseline_kg_ha": sum(
            fold["mae_baseline_kg_ha"] for fold in folds
        ) / len(folds),
    }

    modelo = carregar_modelo()
    cenarios: list[dict[str, object]] = []
    for preco, custo in CENARIOS:
        entrada = Entrada(preco_aveia_rs_kg=preco, custo_tratamento_rs_kg=custo)
        resultado = otimizar(modelo, entrada)
        cenarios.append(
            {
                "entrada": {
                    "preco_aveia_rs_kg": float(preco),
                    "custo_tratamento_rs_kg": float(custo),
                },
                "resultado": resultado.model_dump(mode="json"),
            }
        )

    return {
        "modelo_versao": MODELO_VERSAO,
        "folds": folds,
        **globais,
        "cenarios": cenarios,
    }


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(
        prog="python -m app.validacao",
        description="Executa a validação por bloco e grava o JSON de evidências.",
    )
    analisador.add_argument("--saida", type=Path, default=Path("entregas/validacao.json"))
    argumentos = analisador.parse_args(argv)

    dados = validar(ler(BASE_PADRAO))
    argumentos.saida.parent.mkdir(parents=True, exist_ok=True)
    argumentos.saida.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Validação gravada em {argumentos.saida}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
