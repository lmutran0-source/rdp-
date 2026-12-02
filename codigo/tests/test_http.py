"""Integração HTTP: formulário, API JSON, CSV, 404, 422 e 503."""

from __future__ import annotations

from pathlib import Path
from re import DOTALL, findall
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from app.dados import BASE_PADRAO, ErroDados
from app.main import criar_app

CABECALHO = (
    "id,criado_em,preco_aveia_rs_kg,custo_tratamento_rs_kg,"
    "dose_kg_ha,margem_rs_ha,posicao"
)

VALIDO = {"preco_aveia_rs_kg": "1,00", "custo_tratamento_rs_kg": "8,00"}


def montar(tmp_path: Path) -> TestClient:
    return TestClient(
        criar_app(caminho_base=BASE_PADRAO, caminho_db=tmp_path / "cenarios.sqlite3")
    )


def test_formulario_cria_e_exibe_resultado(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        resposta = cliente.post("/cenarios", data=VALIDO, follow_redirects=False)
        assert resposta.status_code == 303
        destino = resposta.headers["location"]
        assert destino.startswith("/cenarios/")

        detalhe = cliente.get(destino)
        assert detalhe.status_code == 200
        assert "65,72 <small>[kg/ha]" in detalhe.text
        assert "2.174,16 [R$/ha]" in detalhe.text
        assert "Como a solução foi escolhida" in detalhe.text
        formulas = [
            ElementTree.fromstring(html)
            for html in findall(r"<math\b.*?</math>", detalhe.text, flags=DOTALL)
        ]
        fracionarias = [formula for formula in formulas if formula.find(".//{*}mfrac") is not None]
        assert fracionarias and all(formula.get("display") == "block" for formula in fracionarias)
        assert any("[R$/ha]" in "".join(formula.itertext()) for formula in formulas)


@pytest.mark.parametrize(
    ("preco", "custo", "rotulo_margem", "rotulo_raiz", "sinal"),
    [
        ("1,00", "8,00", "65,72 [kg/ha]; 2.174,16 [R$/ha]", "interior", 0),
        ("1,00", "0,00", "75,32 [kg/ha]; 2.768,25 [R$/ha]", "fora do intervalo", 1),
        ("1,00", "30,00", "0,00 [kg/ha]; 1.777,42 [R$/ha]", "fora do intervalo", -1),
        ("0,0336", "0,6745", "0,00 [kg/ha]; 59,72 [R$/ha]", "na fronteira", 0),
        ("0,0336", "0,2095", "75,32 [kg/ha]; 77,23 [R$/ha]", "na fronteira", 0),
    ],
)
def test_graficos_exibem_o_otimo_salvo(tmp_path, preco, custo, rotulo_margem, rotulo_raiz, sinal):
    with montar(tmp_path) as cliente:
        dados = {"preco_aveia_rs_kg": preco, "custo_tratamento_rs_kg": custo}
        pagina = cliente.post("/cenarios", data=dados)
        assert pagina.status_code == 200

    figuras = {
        svg.findtext("title"): svg
        for html in findall(r"<svg\b.*?</svg>", pagina.text, flags=DOTALL)
        for svg in [ElementTree.fromstring(html)]
    }
    margem = figuras["Margem parcial por dose"]
    produtividade = figuras["Produtividade por dose"]
    economia = figuras["Receita e custo por dose"]
    derivada = figuras["Derivada da margem por dose"]
    assert margem.findtext("path/title") == f"Maior margem: {rotulo_margem}"
    assert len(margem.findall("circle/title")) == (2 if rotulo_raiz == "interior" else 1)
    assert len(produtividade.findall("circle/title")) == 4
    assert rotulo_raiz in pagina.text

    otimo_dose = margem.find("path[@transform]").attrib["transform"].split()[0]
    assert derivada.find("path[@transform]").attrib["transform"].split()[0] == otimo_dose
    assert economia.find("path[@transform]").attrib["transform"].split()[0] == otimo_dose
    zero = float(derivada.find("line[@class='grafico-zero']").attrib["y1"])
    curva = derivada.find("polyline").attrib["points"].split()
    inicio, fim = (float(ponto.split(",")[1]) for ponto in (curva[0], curva[-1]))
    if sinal > 0:
        assert inicio < fim < zero
    elif sinal < 0:
        assert zero < inicio < fim
    elif rotulo_raiz == "interior":
        assert inicio < zero < fim
        assert economia.findtext("path/title") == "Receita na dose escolhida: 65,72 [kg/ha]; 2.699,89 [R$/ha]"
        assert economia.findtext("circle/title") == "Custo do tratamento: 65,72 [kg/ha]; 525,73 [R$/ha]"
    else:
        assert zero in (inicio, fim)
    if sinal == 0:
        marca = derivada.find("path[@transform]").attrib["transform"]
        assert float(marca.split()[1].removesuffix(")")) == zero


def test_seletor_abre_cenario_salvo(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        assert "Nenhum cenário salvo." in cliente.get("/").text
        cliente.post("/cenarios", data=VALIDO)
        pagina = cliente.get("/").text
        assert 'name="cenario"' in pagina
        assert 'value="1"' in pagina
        assert "65,72 [kg/ha]" in pagina and "2.174,16 [R$/ha]" in pagina
        resposta = cliente.get("/", params={"cenario": 1}, follow_redirects=False)
        assert resposta.status_code == 303
        assert resposta.headers["location"] == "/cenarios/1"
        assert cliente.get(resposta.headers["location"]).status_code == 200


def test_simular_novamente_preserva_entradas_sem_gravar(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        dados = {"preco_aveia_rs_kg": "0,0336", "custo_tratamento_rs_kg": "0,6745"}
        cenario = cliente.post("/cenarios", data=dados)
        destino, = findall(r'href="(/\?reusar=\d+#simular)"', cenario.text)
        formulario = cliente.get(destino)
        assert formulario.status_code == 200
        assert 'value="0,0336"' in formulario.text
        assert 'value="0,6745"' in formulario.text
        assert cliente.get("/cenarios.csv").text.count("\n") == 2


def test_reinicio_preserva_resultado_e_exporta_csv(tmp_path: Path) -> None:
    banco = tmp_path / "cenarios.sqlite3"
    with TestClient(criar_app(caminho_base=BASE_PADRAO, caminho_db=banco)) as cliente:
        resposta = cliente.post("/cenarios", data=VALIDO, follow_redirects=False)
        destino = resposta.headers["location"]

    with TestClient(criar_app(caminho_base=BASE_PADRAO, caminho_db=banco)) as cliente:
        detalhe = cliente.get(destino)
        assert detalhe.status_code == 200
        assert "65,72" in detalhe.text

        exportado = cliente.get("/cenarios.csv")
        assert exportado.status_code == 200
        linhas = exportado.text.splitlines()
        assert linhas[0] == CABECALHO
        assert len(linhas) == 2
        assert destino.rsplit("/", 1)[1] in linhas[1]


def test_api_custo_alto_vai_para_limite_inferior(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        resposta = cliente.post(
            "/api/cenarios",
            json={"preco_aveia_rs_kg": "1.00", "custo_tratamento_rs_kg": "30.00"},
        )
        assert resposta.status_code == 201
        assert resposta.headers["location"] == "/api/cenarios/1"

        corpo = resposta.json()
        assert corpo["resultado"]["posicao"] == "limite_inferior"
        assert corpo["resultado"]["dose_kg_ha"] == 0.0

        assert cliente.get("/api/cenarios/1").json()["id"] == 1


def test_ids_inexistentes_dao_404(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        api = cliente.get("/api/cenarios/999")
        assert api.status_code == 404
        assert api.json()["detail"] == "Cenário não encontrado."

        pagina = cliente.get("/cenarios/999")
        assert pagina.status_code == 404
        assert "Cenário não encontrado." in pagina.text
        assert "href='/'" in pagina.text


def test_csv_vazio_tem_apenas_cabecalho(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        exportado = cliente.get("/cenarios.csv")
        assert exportado.status_code == 200
        assert exportado.text == f"{CABECALHO}\n"


@pytest.mark.parametrize(
    "dados",
    [
        {"custo_tratamento_rs_kg": "8,00"},
        {"preco_aveia_rs_kg": "", "custo_tratamento_rs_kg": "8,00"},
        {"preco_aveia_rs_kg": "0", "custo_tratamento_rs_kg": "8,00"},
        {"preco_aveia_rs_kg": "1,00", "custo_tratamento_rs_kg": "-1,00"},
        {"preco_aveia_rs_kg": "1e5", "custo_tratamento_rs_kg": "8,00"},
        {"preco_aveia_rs_kg": "1,00001", "custo_tratamento_rs_kg": "8,00"},
        {"preco_aveia_rs_kg": "1000,01", "custo_tratamento_rs_kg": "8,00"},
        {"preco_aveia_rs_kg": "1.000,01", "custo_tratamento_rs_kg": "8,00"},
    ],
)
def test_formulario_invalido_422_sem_gravar(tmp_path: Path, dados: dict) -> None:
    with montar(tmp_path) as cliente:
        resposta = cliente.post("/cenarios", data=dados, follow_redirects=False)
        assert resposta.status_code == 422
        assert cliente.get("/cenarios.csv").text.count("\n") == 1


@pytest.mark.parametrize(
    "corpo",
    [
        {"preco_aveia_rs_kg": "1.00"},
        {"preco_aveia_rs_kg": "0", "custo_tratamento_rs_kg": "8.00"},
        {"preco_aveia_rs_kg": "1.00", "custo_tratamento_rs_kg": "-8.00"},
        {"preco_aveia_rs_kg": "nan", "custo_tratamento_rs_kg": "8.00"},
        {"preco_aveia_rs_kg": True, "custo_tratamento_rs_kg": "8.00"},
        {"preco_aveia_rs_kg": "1.00", "custo_tratamento_rs_kg": 1000.01},
        {"preco_aveia_rs_kg": "1.00", "custo_tratamento_rs_kg": "8.00", "extra": "1"},
    ],
)
def test_api_invalida_422_sem_gravar(tmp_path: Path, corpo: dict) -> None:
    with montar(tmp_path) as cliente:
        resposta = cliente.post("/api/cenarios", json=corpo)
        assert resposta.status_code == 422
        assert cliente.get("/cenarios.csv").text.count("\n") == 1


def test_api_rejeita_numero_nao_finito_sem_gravar(tmp_path: Path) -> None:
    with montar(tmp_path) as cliente:
        resposta = cliente.post(
            "/api/cenarios",
            content='{"preco_aveia_rs_kg":1,"custo_tratamento_rs_kg":1e999}',
            headers={"Content-Type": "application/json"},
        )
        assert resposta.status_code == 422
        assert cliente.get("/cenarios.csv").text == f"{CABECALHO}\n"


def test_base_ausente_sem_rede_aborta_sem_csv_parcial(tmp_path, monkeypatch):
    def sem_rede(*args, **kwargs):
        raise OSError("sem conexão")

    monkeypatch.setattr("urllib.request.urlopen", sem_rede)
    destino = tmp_path / "Dados da apresentação" / "ensaio.csv"
    app = criar_app(
        caminho_base=destino,
        caminho_db=tmp_path / "cenarios.sqlite3",
    )
    with pytest.raises(ErroDados, match="Falha ao obter a base"):
        with TestClient(app):
            pass
    assert not destino.exists()


def test_banco_inacessivel_responde_503(tmp_path: Path) -> None:
    banco = tmp_path / "cenarios.sqlite3"
    with TestClient(criar_app(caminho_base=BASE_PADRAO, caminho_db=banco)) as cliente:
        assert (
            cliente.post("/cenarios", data=VALIDO, follow_redirects=False).status_code
            == 303
        )
        banco.rename(banco.with_suffix(".salvo"))
        banco.mkdir()
        formulario = cliente.post("/cenarios", data=VALIDO, follow_redirects=False)
        assert formulario.status_code == 503
        assert formulario.text == "Armazenamento temporariamente indisponível."

        api = cliente.post("/api/cenarios", json=VALIDO)
        assert api.status_code == 503
        assert api.json()["detail"] == "Armazenamento temporariamente indisponível."
