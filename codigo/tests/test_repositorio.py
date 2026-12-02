"""Repositório SQLite: histórico vazio, ordem, snapshot e id ausente."""

from __future__ import annotations

from datetime import timezone
from decimal import Decimal
from pathlib import Path

import pytest

from app.contratos import Candidato, Entrada, Observado, Resultado, Sensibilidade
from app.repositorio import inicializar, listar, obter, salvar

ENTRADA = Entrada(preco_aveia_rs_kg=Decimal("1.00"), custo_tratamento_rs_kg=Decimal("8.00"))


def resultado(dose: float, margem: float) -> Resultado:
    candidatos = (
        Candidato(t=0.0, dose_kg_ha=0.0, margem_rs_ha=0.0),
        Candidato(t=1.0, dose_kg_ha=75.3212, margem_rs_ha=2174.15996),
        Candidato(t=2.0, dose_kg_ha=150.6424, margem_rs_ha=1000.0),
    )
    observados = tuple(
        Observado(
            t=c.t,
            dose_kg_ha=c.dose_kg_ha,
            margem_rs_ha=c.margem_rs_ha,
            produtividade_kg_ha=c.margem_rs_ha + 1000.0,
        )
        for c in candidatos
    )
    return Resultado(
        t=1.0,
        dose_kg_ha=dose,
        produtividade_kg_ha=2500.0,
        margem_rs_ha=margem,
        posicao="interior",
        coeficientes_margem=(-1234.5, 678.9, 10.25),
        candidatos=candidatos,
        observados=observados,
        melhor_observado_t=1.0,
        sensibilidade=(
            Sensibilidade(custo_rs_kg=7.2, dose_kg_ha=70.06977, margem_rs_ha=2200.0),
        ),
    )


@pytest.fixture
def banco(tmp_path: Path) -> Path:
    caminho = tmp_path / "cenarios.sqlite3"
    inicializar(caminho)
    return caminho


def test_banco_novo_tem_historico_vazio(banco: Path) -> None:
    assert listar(banco) == []
    assert obter(banco, 1) is None


def test_gravacoes_listadas_em_ordem_decrescente(banco: Path) -> None:
    primeiro = salvar(banco, ENTRADA, resultado(65.71572, 2174.15996))
    segundo = salvar(banco, ENTRADA, resultado(0.0, 500.0))

    assert (primeiro.id, segundo.id) == (1, 2)
    assert [c.id for c in listar(banco)] == [2, 1]


def test_recuperacao_por_nova_conexao_preserva_snapshot(banco: Path) -> None:
    salvo = salvar(banco, ENTRADA, resultado(65.71572, 2174.15996))

    lido = obter(banco, salvo.id)

    assert lido is not None
    assert lido.id == salvo.id
    assert lido.criado_em == salvo.criado_em
    assert lido.criado_em.tzinfo is not None
    assert lido.criado_em.utcoffset() == timezone.utc.utcoffset(None)
    assert lido.modelo_versao == "yates-oats-v1"
    assert lido.entrada == ENTRADA
    assert lido.resultado == salvo.resultado
    assert lido.resultado.dose_kg_ha == pytest.approx(65.71572)


def test_id_ausente_devolve_none(banco: Path) -> None:
    salvar(banco, ENTRADA, resultado(10.0, 20.0))
    assert obter(banco, 999) is None
