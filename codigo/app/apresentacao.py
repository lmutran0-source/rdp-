"""Demonstração e gráficos a partir do resultado salvo."""

from math import floor, isclose, log10

from app.contratos import Cenario
from app.modelo import FATOR_RENDIMENTO


def _plot(curva, marcas_x, escolhido, *, pontos=(), segunda=(), comparacao=None, zero=False):
    valores = [y for _, y in (*curva, *segunda, *pontos, escolhido)]
    if zero:
        valores.append(0)
    minimo, maximo = min(valores), max(valores)
    folga = (maximo - minimo) * 0.08 or 1
    baixo = minimo - folga
    if not zero and minimo >= 0:
        baixo = max(0, baixo)
    alto = maximo + folga
    inicio, fim = marcas_x[0], marcas_x[-1]

    def x(valor):
        return round(89 + 300 * (valor - inicio) / (fim - inicio), 2)

    def y(valor):
        return round(157 - 143 * (valor - baixo) / (alto - baixo), 2)

    def linha(serie):
        return " ".join(f"{x(a)},{y(b)}" for a, b in serie)

    def marcar(ponto):
        a, b = ponto
        return x(a), y(b), a, b

    marcas_y = [baixo, (baixo + alto) / 2, alto]
    if zero:
        nivel_zero = y(0)
        marcas_y = sorted([0, *(b for b in marcas_y if abs(y(b) - nivel_zero) >= 17)])
    amplitude = alto - baixo
    return {
        "linha": linha(curva),
        "segunda": linha(segunda),
        "pontos": [marcar(ponto) for ponto in pontos],
        "escolhido": marcar(escolhido),
        "comparacao": marcar(comparacao) if comparacao is not None else None,
        "zero": zero,
        "eixo_x": [(x(a), a) for a in marcas_x],
        "eixo_y": [(y(b), b) for b in marcas_y],
        "casas_y": max(2, 1 - floor(log10(amplitude))) if amplitude < 10 else 0,
    }


def apresentar_cenario(cenario: Cenario) -> dict:
    r = cenario.resultado
    preco = float(cenario.entrada.preco_aveia_rs_kg)
    custo = float(cenario.entrada.custo_tratamento_rs_kg)
    q, linear, constante = r.coeficientes_margem
    extremo = r.observados[-1]
    dose_por_t = extremo.dose_kg_ha / extremo.t
    # p·Y(t) = M(t) + custo·D(t); recuperar o ajuste do cenário, não refazê-lo.
    coeficientes_y = (q / preco, (linear + custo * dose_por_t) / preco, constante / preco)
    a, b, c = coeficientes_y
    raiz = -linear / (2 * q)
    raiz_na_fronteira = r.posicao != "interior" and isclose(raiz, r.t, rel_tol=0, abs_tol=1e-12)
    distancia_fronteira = min(abs(raiz), abs(raiz - extremo.t))
    inclinacao = 0.0 if raiz_na_fronteira or r.posicao == "interior" else 2 * q * r.t + linear
    doses = [o.dose_kg_ha for o in r.observados]
    otimo = r.dose_kg_ha
    margem, produtividade, receitas = [], [], []
    for t in sorted({extremo.t * i / 40 for i in range(41)} | {r.t}):
        dose = otimo if t == r.t else dose_por_t * t
        y = r.produtividade_kg_ha if t == r.t else (a * t + b) * t + c
        m = r.margem_rs_ha if t == r.t else (q * t + linear) * t + constante
        margem.append((dose, m))
        produtividade.append((dose, y))
        receitas.append((dose, preco * y))
    receita_otima = preco * r.produtividade_kg_ha
    custo_otimo = custo * otimo
    inclinacao_por_dose = inclinacao / dose_por_t
    derivada = [(otimo, inclinacao_por_dose)]
    for fronteira in (r.observados[0], extremo):
        if fronteira.t != r.t:
            derivada.append(
                (fronteira.dose_kg_ha, (2 * q * fronteira.t + linear) / dose_por_t)
            )
    derivada.sort()

    return {
        "dose_por_t": dose_por_t,
        "fator_rendimento": float(FATOR_RENDIMENTO),
        "coeficientes_y": coeficientes_y,
        "raiz": r.t if raiz_na_fronteira else raiz,
        "raiz_na_fronteira": raiz_na_fronteira,
        "casas_raiz": 12 if not raiz_na_fronteira and distancia_fronteira < 1e-6 else 6,
        "receita_otima": receita_otima,
        "custo_otimo": custo_otimo,
        "margem": _plot(
            margem, doses, (otimo, r.margem_rs_ha),
            pontos=[(c.dose_kg_ha, c.margem_rs_ha) for c in r.candidatos if c.t != r.t],
        ),
        "produtividade": _plot(
            produtividade, doses, (otimo, r.produtividade_kg_ha),
            pontos=[(o.dose_kg_ha, o.produtividade_kg_ha) for o in r.observados],
        ),
        "economia": _plot(
            receitas, doses, (otimo, receita_otima),
            segunda=[(dose, custo * dose) for dose in (doses[0], doses[-1])],
            comparacao=(otimo, custo_otimo),
        ),
        "derivada": _plot(derivada, doses, (otimo, inclinacao_por_dose), zero=True),
    }
