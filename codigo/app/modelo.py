"""Modelo agronômico-econômico: ajuste exato e otimização da margem parcial."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Iterable

from sympy import Matrix, Rational, Symbol, diff

from app.contratos import (
    Candidato,
    Entrada,
    Observado,
    Resultado,
    Sensibilidade,
)
from app.dados import BASE_PADRAO, Parcela, ler

# 1 cwt = 112 lb; 1 lb = 0,45359237 kg; 1 acre = 0,40468564224 ha.
FATOR_K = Fraction(Rational("112") * Rational("0.45359237") / Rational("0.40468564224"))
# Dose em kg/ha por unidade de t: 0,2 cwt/acre convertido.
FATOR_DOSE = Fraction(Rational("0.2")) * FATOR_K
# Quartos de libra por subparcela de 1/80 acre convertidos em kg/ha.
FATOR_RENDIMENTO = Fraction(20) * FATOR_K / 112

T_MINIMO = Fraction(0)
T_MAXIMO = Fraction(3)
T = Symbol("t")


@dataclass(frozen=True)
class ModeloAveia:
    """Base ajustada uma única vez e imutável durante a execução."""

    parcelas: tuple[Parcela, ...]
    medias: tuple[tuple[Fraction, Fraction], ...]
    coeficientes: tuple[Fraction, Fraction, Fraction]


def _racional(valor: object) -> Fraction:
    numero = Rational(valor)
    return Fraction(int(numero.p), int(numero.q))


def ajustar_medias(
    medias: dict[Fraction, Fraction],
) -> tuple[Fraction, Fraction, Fraction]:
    """Mínimos quadrados exatos de Y(t) = a*t² + b*t + c sobre as médias."""
    if not medias:
        raise ValueError("Sem médias para ajustar.")
    tratamentos = sorted(medias)
    matriz = Matrix(
        [
            [
                Rational(t.numerator, t.denominator) ** 2,
                Rational(t.numerator, t.denominator),
                Rational(1),
            ]
            for t in tratamentos
        ]
    )
    alvo = Matrix(
        [
            Rational(medias[t].numerator, medias[t].denominator)
            for t in tratamentos
        ]
    )
    solucao = (matriz.T * matriz).LUsolve(matriz.T * alvo)
    return tuple(_racional(valor) for valor in solucao)  # type: ignore[return-value]


def _medias(parcelas: Iterable[Parcela]) -> dict[Fraction, Fraction]:
    acumulado: dict[Fraction, list[Fraction]] = {}
    for parcela in parcelas:
        acumulado.setdefault(parcela.tratamento, []).append(parcela.rendimento)
    return {
        tratamento: sum(valores, Fraction(0)) / len(valores)
        for tratamento, valores in acumulado.items()
    }


def carregar_modelo(caminho: Path = BASE_PADRAO) -> ModeloAveia:
    parcelas = ler(caminho)
    medias = _medias(parcelas)
    coeficientes = ajustar_medias(medias)
    return ModeloAveia(
        parcelas=parcelas,
        medias=tuple(sorted(medias.items())),
        coeficientes=coeficientes,
    )


def _margem(
    coeficientes: tuple[Fraction, Fraction, Fraction],
    preco: Fraction,
    custo: Fraction,
) -> tuple[Fraction, Fraction, Fraction]:
    """Coeficientes (quadrático, linear, constante) de M(t) em R$/ha."""
    a, b, c = coeficientes
    return (
        preco * FATOR_RENDIMENTO * a,
        preco * FATOR_RENDIMENTO * b - custo * FATOR_DOSE,
        preco * FATOR_RENDIMENTO * c,
    )


def _avaliar(
    coeficientes: tuple[Fraction, Fraction, Fraction], t: Fraction
) -> Fraction:
    quadratico, linear, constante = coeficientes
    return quadratico * t * t + linear * t + constante


def _melhor_tratamento(
    coeficientes: tuple[Fraction, Fraction, Fraction],
) -> tuple[Fraction, str]:
    """Compara a raiz interior viável com as duas fronteiras do domínio."""
    quadratico, linear, constante = map(Rational, coeficientes)
    margem = quadratico * T**2 + linear * T + constante
    candidatos: list[tuple[Fraction, str]] = [
        (T_MINIMO, "limite_inferior"),
        (T_MAXIMO, "limite_superior"),
    ]
    primeira = diff(margem, T)
    segunda = diff(margem, T, 2)
    if segunda < 0:
        raiz = _racional(-primeira.subs(T, 0) / segunda)
        if T_MINIMO < raiz < T_MAXIMO:
            candidatos.append((raiz, "interior"))
    # Em empate, o menor t vence.
    escolhido, posicao = max(
        candidatos,
        key=lambda item: (_avaliar(coeficientes, item[0]), -item[0]),
    )
    return escolhido, posicao


def otimizar(modelo: ModeloAveia, entrada: Entrada) -> Resultado:
    preco = Fraction(Rational(str(entrada.preco_aveia_rs_kg)))
    custo = Fraction(Rational(str(entrada.custo_tratamento_rs_kg)))
    coeficientes = _margem(modelo.coeficientes, preco, custo)

    escolhido, posicao = _melhor_tratamento(coeficientes)

    pontos = [(T_MINIMO, "limite_inferior"), (T_MAXIMO, "limite_superior")]
    if posicao == "interior":
        pontos.append((escolhido, "interior"))
    candidatos = tuple(
        Candidato(
            t=float(t),
            dose_kg_ha=float(FATOR_DOSE * t),
            margem_rs_ha=float(_avaliar(coeficientes, t)),
        )
        for t, _ in sorted(pontos)
    )

    observados = tuple(
        Observado(
            t=float(t),
            dose_kg_ha=float(FATOR_DOSE * t),
            margem_rs_ha=float(
                preco * FATOR_RENDIMENTO * media - custo * FATOR_DOSE * t
            ),
            produtividade_kg_ha=float(FATOR_RENDIMENTO * media),
        )
        for t, media in modelo.medias
    )
    melhor_observado = max(
        observados, key=lambda item: (item.margem_rs_ha, -item.t)
    )

    sensibilidade: list[Sensibilidade] = []
    if custo != 0:
        for fator in (Fraction(9, 10), Fraction(11, 10)):
            custo_alternativo = custo * fator
            alternativos = _margem(modelo.coeficientes, preco, custo_alternativo)
            t_alternativo, _ = _melhor_tratamento(alternativos)
            sensibilidade.append(
                Sensibilidade(
                    custo_rs_kg=float(custo_alternativo),
                    dose_kg_ha=float(FATOR_DOSE * t_alternativo),
                    margem_rs_ha=float(_avaliar(alternativos, t_alternativo)),
                )
            )
    sensibilidade.sort(key=lambda item: item.custo_rs_kg)

    return Resultado(
        t=float(escolhido),
        dose_kg_ha=float(FATOR_DOSE * escolhido),
        produtividade_kg_ha=float(
            FATOR_RENDIMENTO * _avaliar(modelo.coeficientes, escolhido)
        ),
        margem_rs_ha=float(_avaliar(coeficientes, escolhido)),
        posicao=posicao,  # type: ignore[arg-type]
        coeficientes_margem=tuple(float(valor) for valor in coeficientes),  # type: ignore[arg-type]
        candidatos=candidatos,
        observados=observados,
        melhor_observado_t=melhor_observado.t,
        sensibilidade=tuple(sensibilidade),
    )
