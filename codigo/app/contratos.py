"""Contratos compartilhados entre HTTP, cálculo, persistência e apresentação.

Este módulo é a única fonte de verdade sobre o formato dos dados que atravessam
as camadas. Não importa `sqlite3` nem SymPy: quem depende dele pode testar sem
base de dados e sem solver.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

#: Versão do modelo de aveia (ensaio de Rothamsted de 1931) que gerou o resultado.
MODELO_VERSAO = "yates-oats-v1"
ModeloVersao = Literal["yates-oats-v1"]

#: Onde a dose ótima caiu dentro do domínio fechado.
Posicao = Literal["interior", "limite_inferior", "limite_superior"]

#: Teto de qualquer valor monetário por quilo aceito na entrada (R$/kg).
VALOR_MAXIMO_RS_KG = Decimal("1000")

#: Casas decimais aceitas na entrada. Não é arredondamento: é recusa.
CASAS_DECIMAIS_MAX = 4

_PADRAO_DECIMAL = re.compile(r"\A\d+(?:[.,]\d+)?\Z")


def normalizar_decimal(valor: object) -> Decimal:
    """Converte texto ou número em `Decimal`, aceitando vírgula como separador.

    Recusa booleano (que é `int` em Python), sinal, expoente, separador de
    milhar, valor vazio, não finito e mais de `CASAS_DECIMAIS_MAX` casas. A
    recusa é intencional: o valor entra num modelo econômico, não num log.
    """
    if isinstance(valor, bool):
        raise ValueError("Informe um número; booleano não é aceito.")
    if isinstance(valor, Decimal):
        numero = valor
    elif isinstance(valor, int):
        numero = Decimal(valor)
    elif isinstance(valor, float):
        numero = Decimal(repr(valor))
    elif isinstance(valor, str):
        texto = valor.strip()
        if not _PADRAO_DECIMAL.match(texto):
            raise ValueError(
                "Use apenas dígitos e no máximo um separador decimal (`.` ou `,`)."
            )
        numero = Decimal(texto.replace(",", "."))
    else:
        raise ValueError("Informe um número.")
    if not numero.is_finite():
        raise ValueError("Informe um número finito.")
    if -numero.as_tuple().exponent > CASAS_DECIMAIS_MAX:
        raise ValueError("Use no máximo quatro casas decimais.")
    return numero


Numero = Annotated[Decimal, BeforeValidator(normalizar_decimal)]


class Entrada(BaseModel):
    """Dados informados pela persona, em R$/kg. Sem defaults: os dois são exigidos."""

    model_config = ConfigDict(extra="forbid")

    preco_aveia_rs_kg: Numero = Field(
        gt=0,
        le=VALOR_MAXIMO_RS_KG,
        description="Preço pago ao produtor por quilo de aveia colhida (R$/kg).",
    )
    custo_tratamento_rs_kg: Numero = Field(
        ge=0,
        le=VALOR_MAXIMO_RS_KG,
        description="Custo por quilo de tratamento nitrogenado aplicado (R$/kg).",
    )


class Candidato(BaseModel):
    """Um ponto da curva contínua de margem, avaliado no domínio fechado."""

    model_config = ConfigDict(extra="forbid")

    t: float
    dose_kg_ha: float
    margem_rs_ha: float


class Observado(BaseModel):
    """Um dos quatro pontos efetivamente medidos, para referência discreta."""

    model_config = ConfigDict(extra="forbid")

    t: float
    dose_kg_ha: float
    margem_rs_ha: float
    produtividade_kg_ha: float


class Sensibilidade(BaseModel):
    """Resultado da maximização com o custo perturbado em ±10%."""

    model_config = ConfigDict(extra="forbid")

    custo_rs_kg: float
    dose_kg_ha: float
    margem_rs_ha: float


class Resultado(BaseModel):
    """Saída completa do cálculo, pronta para render, JSON e persistência."""

    model_config = ConfigDict(extra="forbid")

    t: float
    dose_kg_ha: float
    produtividade_kg_ha: float
    margem_rs_ha: float
    posicao: Posicao
    coeficientes_margem: tuple[float, float, float]
    candidatos: tuple[Candidato, ...]
    observados: tuple[Observado, ...]
    melhor_observado_t: float
    sensibilidade: tuple[Sensibilidade, ...]


class Cenario(BaseModel):
    """Cenário persistido: identificação, entrada e o resultado da época."""

    model_config = ConfigDict(extra="forbid")

    id: int
    criado_em: datetime
    modelo_versao: ModeloVersao
    entrada: Entrada
    resultado: Resultado


__all__ = [
    "Candidato",
    "CASAS_DECIMAIS_MAX",
    "Cenario",
    "Entrada",
    "MODELO_VERSAO",
    "ModeloVersao",
    "Numero",
    "Observado",
    "Posicao",
    "Resultado",
    "Sensibilidade",
    "VALOR_MAXIMO_RS_KG",
    "normalizar_decimal",
]
