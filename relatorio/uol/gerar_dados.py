"""Gera dados.tex a partir do resultado da validação, sem dependências externas."""

import json
from pathlib import Path


def main() -> None:
    pasta = Path(__file__).resolve().parent
    dados = json.loads((pasta.parent / "validacao.json").read_text(encoding="utf-8"))
    referencia, sem_custo, custo_alto = dados["cenarios"]
    entrada, resultado = referencia["entrada"], referencia["resultado"]
    inferior, otimo, superior = resultado["candidatos"]
    a, b, k = resultado["coeficientes_margem"]
    passo = superior["dose_kg_ha"] / superior["t"]
    _, b_produtividade, _ = sem_custo["resultado"]["coeficientes_margem"]
    comandos = []

    def macro(nome, corpo):
        comandos.append(rf"\newcommand{{\{nome}}}{{{corpo}}}")

    def tabela(nome, linhas):
        macro(nome, "\n" + "\n".join(" & ".join(linha) + r" \\" for linha in linhas) + "\n")

    def n(valor):
        return rf"\num{{{valor:.2f}}}"

    for nome, valor in {
        "PassoDose": passo,
        "CoefA": a,
        "CoefB": b,
        "CoefK": k,
        "CoefProd": b_produtividade,
        "PrecoGrao": entrada["preco_aveia_rs_kg"],
        "CustoRef": entrada["custo_tratamento_rs_kg"],
        "DoseOtima": otimo["dose_kg_ha"],
        "DoseSuperior": superior["dose_kg_ha"],
        "PassoOtimo": otimo["t"],
        "MargemOtima": otimo["margem_rs_ha"],
        "DiferencaCurva": otimo["margem_rs_ha"] - superior["margem_rs_ha"],
        "DiferencaMedida": otimo["margem_rs_ha"] - resultado["observados"][-1]["margem_rs_ha"],
        "ErroModelo": dados["mae_modelo_kg_ha"],
        "ErroBase": dados["mae_baseline_kg_ha"],
    }.items():
        macro(nome, f"{valor:.8f}")

    observados = resultado["observados"]
    macro("PontosObservados", " ".join(
        f"({o['dose_kg_ha']:.8f},{o['produtividade_kg_ha']:.8f})" for o in observados
    ))
    tabela("DadosObservados", [
        (n(o["dose_kg_ha"]), n(o["produtividade_kg_ha"]), n(o["margem_rs_ha"]))
        for o in observados
    ])
    tabela("DadosCandidatos", [
        (rotulo, n(c["dose_kg_ha"]), n(c["margem_rs_ha"]))
        for rotulo, c in zip(("Fronteira inferior", "Ponto crítico", "Fronteira superior"),
                             (inferior, otimo, superior), strict=True)
    ])
    tabela("DadosValidacao", [
        (f["bloco"], n(f["mae_modelo_kg_ha"]), n(f["mae_baseline_kg_ha"]))
        for f in dados["folds"]
    ] + [("Média dos blocos", n(dados["mae_modelo_kg_ha"]), n(dados["mae_baseline_kg_ha"]))])

    baixo, alto = resultado["sensibilidade"]
    tabela("DadosCustos", [
        (n(custo), n(r["dose_kg_ha"]), n(r["margem_rs_ha"]), posicao)
        for custo, r, posicao in (
            (sem_custo["entrada"]["custo_tratamento_rs_kg"], sem_custo["resultado"], "fronteira superior"),
            (baixo["custo_rs_kg"], baixo, "interior"),
            (entrada["custo_tratamento_rs_kg"], resultado, "interior"),
            (alto["custo_rs_kg"], alto, "interior"),
            (custo_alto["entrada"]["custo_tratamento_rs_kg"], custo_alto["resultado"], "fronteira inferior"),
        )
    ])
    (pasta / "dados.tex").write_text("% Gerado por gerar_dados.py.\n" + "\n".join(comandos) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
