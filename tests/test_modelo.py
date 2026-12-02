"""Modelo: base experimental, ajuste exato, otimização e validação."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from app.dados import BASE_PADRAO, ErroDados, importar, ler
from app.modelo import _margem, carregar_modelo, otimizar
from app.contratos import Entrada
from app.validacao import validar

TOL = 0.001


@pytest.fixture(scope="module")
def modelo():
    return carregar_modelo(BASE_PADRAO)


def entrada(preco: str, custo: str) -> Entrada:
    return Entrada(
        preco_aveia_rs_kg=Decimal(preco), custo_tratamento_rs_kg=Decimal(custo)
    )


def test_base_tem_72_parcelas_com_quatro_contagens_de_18():
    parcelas = ler(BASE_PADRAO)
    assert len(parcelas) == 72
    for tratamento in sorted({p.tratamento for p in parcelas}):
        assert sum(1 for p in parcelas if p.tratamento == tratamento) == 18


def test_csv_alterado_e_rejeitado_sem_substituir(tmp_path: Path):
    original = BASE_PADRAO.read_bytes()
    alterado = tmp_path / "alterado.csv"
    alterado.write_bytes(original.replace(b",80,0,GoldenRain", b",81,0,GoldenRain", 1))
    destino = tmp_path / "var" / "yates.oats.csv"
    destino.parent.mkdir()
    destino.write_bytes(original)
    with pytest.raises(ErroDados):
        importar(alterado, destino=destino)
    assert destino.read_bytes() == original


def test_maximo_interior(modelo):
    resultado = otimizar(modelo, entrada("1.00", "8.00"))
    assert resultado.posicao == "interior"
    assert resultado.dose_kg_ha == pytest.approx(65.71572, abs=TOL)
    assert resultado.margem_rs_ha == pytest.approx(2174.15996, abs=TOL)
    assert resultado.melhor_observado_t == pytest.approx(3.0, abs=TOL)
    quadratico, linear, _ = resultado.coeficientes_margem
    inclinacao = 2 * quadratico * resultado.t + linear
    assert abs(inclinacao) < 1e-6
    assert 2 * quadratico < 0

    for candidato in resultado.candidatos:
        assert candidato.margem_rs_ha <= resultado.margem_rs_ha + TOL
    assert [c.t for c in resultado.candidatos] == sorted(
        c.t for c in resultado.candidatos
    )
    assert [o.t for o in resultado.observados] == sorted(
        o.t for o in resultado.observados
    )
    assert resultado.melhor_observado_t == max(
        resultado.observados, key=lambda o: (o.margem_rs_ha, -o.t)
    ).t


def test_custo_zero_vai_para_limite_superior(modelo):
    resultado = otimizar(modelo, entrada("1.00", "0.00"))
    assert resultado.posicao == "limite_superior"
    assert resultado.dose_kg_ha == pytest.approx(75.32120, abs=TOL)
    assert resultado.sensibilidade == ()


def test_custo_alto_vai_para_limite_inferior(modelo):
    resultado = otimizar(modelo, entrada("1.00", "30.00"))
    assert resultado.posicao == "limite_inferior"
    assert resultado.dose_kg_ha == pytest.approx(0.0, abs=TOL)


def test_sensibilidade_ao_custo(modelo):
    resultado = otimizar(modelo, entrada("1.00", "8.00"))
    assert [s.custo_rs_kg for s in resultado.sensibilidade] == pytest.approx(
        [7.2, 8.8], abs=TOL
    )
    assert [s.dose_kg_ha for s in resultado.sensibilidade] == pytest.approx(
        [70.06977, 61.36167], abs=TOL
    )


def test_derivadas_primeira_e_segunda_nas_fronteiras(modelo):
    preco = Decimal("1.00")
    custo = Decimal("30.00")
    resultado = otimizar(modelo, entrada(str(preco), str(custo)))
    from fractions import Fraction

    coeficientes = _margem(
        modelo.coeficientes, Fraction(str(preco)), Fraction(str(custo))
    )
    quadratico, linear, _ = coeficientes
    # Fronteira inferior: inclinação negativa em t=0 empurra para fora do domínio.
    assert linear < 0
    assert 2 * quadratico < 0


def test_validacao_por_bloco(modelo):
    saida = validar(modelo.parcelas)
    folds = saida["folds"]
    assert [fold["bloco"] for fold in folds] == ["B1", "B2", "B3", "B4", "B5", "B6"]
    assert saida["mae_modelo_kg_ha"] == pytest.approx(319.06896, abs=TOL)
    assert saida["mae_baseline_kg_ha"] == pytest.approx(439.21798, abs=TOL)
    assert len(saida["cenarios"]) == 3
