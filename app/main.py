"""Camada HTTP: conecta contrato, domínio, repositório e templates.

Nenhuma regra de otimização, validação de entrada ou SQL vive aqui — só o
encanamento entre as quatro camadas e a tradução de falhas para o formato de
cada rota.
"""

from __future__ import annotations

import csv
import io
import logging
import sqlite3
from contextlib import asynccontextmanager
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from latex2mathml.converter import convert as latex_para_mathml
from markupsafe import Markup
from pydantic import ValidationError

from app import repositorio
from app.apresentacao import apresentar_cenario
from app.contratos import Cenario, Entrada
from app.dados import BASE_PADRAO
from app.modelo import carregar_modelo, otimizar

logger = logging.getLogger("margem_aveia")

DIRETORIO = Path(__file__).resolve().parent

ROTULOS = {
    "preco_aveia_rs_kg": "preço da aveia",
    "custo_tratamento_rs_kg": "custo do tratamento",
}

INDISPONIVEL = "Armazenamento temporariamente indisponível."

CABECALHO_CSV = (
    "id",
    "criado_em",
    "preco_aveia_rs_kg",
    "custo_tratamento_rs_kg",
    "dose_kg_ha",
    "margem_rs_ha",
    "posicao",
)


def numero_pt(valor: object, casas: int = 2) -> str:
    """Formata com separador de milhar `.` e decimal `,`; `—` para ausente."""
    if valor is None or valor == "":
        return "—"
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return str(valor)
    if not numero.is_finite():
        return "—"
    quantizado = numero.quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
    return f"{quantizado:,.{casas}f}".replace(",", "\x00").replace(".", ",").replace(
        "\x00", "."
    )


def _renderizar_latex(latex: str) -> Markup:
    return Markup(latex_para_mathml(latex.strip(), display="block"))


def _mensagem(campo: str, erro: dict[str, object]) -> str:
    """Traduz um erro do Pydantic em frase acionável para o campo."""
    tipo = str(erro.get("type", ""))
    if tipo == "value_error":
        return str(erro.get("msg", "")).removeprefix("Value error, ")
    if tipo == "greater_than":
        return "Informe um preço acima de zero."
    if tipo == "greater_than_equal":
        return "Informe um custo de zero ou mais."
    if tipo == "less_than_equal":
        return "Informe um valor de até 1.000,00 [R$/kg]."
    return f"Valor inválido para o {ROTULOS.get(campo, 'campo')}."


def _pagina_nao_encontrada() -> HTMLResponse:
    return HTMLResponse(
        "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
        "<title>Cenário não encontrado</title>"
        "<link rel='stylesheet' href='/static/estilo.css'></head><body>"
        "<main><h1>Cenário não encontrado.</h1>"
        "<p><a href='/'>Voltar aos cenários</a></p></main></body></html>",
        status_code=404,
    )


def criar_app(*, caminho_base: Path, caminho_db: Path) -> FastAPI:
    """Monta a aplicação. Sem rede: base ausente derruba o startup com instrução."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            app.state.modelo = carregar_modelo(caminho_base)
            repositorio.inicializar(caminho_db)
        except Exception:
            logger.exception(
                "Startup abortado. Importe a base com "
                "`uv run python -m app.dados baixar` (esperado em %s) e confirme "
                "escrita em %s.",
                caminho_base,
                caminho_db,
            )
            raise
        yield
        app.state.modelo = None

    app = FastAPI(
        title="Margem da aveia",
        description="Dose de tratamento nitrogenado que maximiza a margem parcial da aveia.",
        version="1.0.0",
        lifespan=lifespan,
    )

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # Não ecoar valores rejeitados: números não finitos não são JSON.
        detalhes = [
            {"loc": erro["loc"], "msg": erro["msg"], "type": erro["type"]}
            for erro in exc.errors()
        ]
        return JSONResponse({"detail": detalhes}, status_code=422)

    app.mount("/static", StaticFiles(directory=DIRETORIO / "static"), name="static")

    templates = Jinja2Templates(directory=DIRETORIO / "templates")
    templates.env.filters["numero_pt"] = numero_pt
    templates.env.filters["latex"] = _renderizar_latex

    def calcular_e_salvar(entrada: Entrada) -> Cenario:
        return repositorio.salvar(caminho_db, entrada, otimizar(app.state.modelo, entrada))

    @app.get("/", response_class=HTMLResponse)
    def inicio(request: Request, reusar: int | None = None, cenario: int | None = None):
        if cenario is not None:
            return RedirectResponse(f"/cenarios/{cenario}", status_code=303)
        try:
            cenarios = repositorio.listar(caminho_db)
        except sqlite3.Error:
            logger.exception("Falha ao listar cenários.")
            return PlainTextResponse(INDISPONIVEL, status_code=503)
        anterior = next((c for c in cenarios if c.id == reusar), None)
        valores = (
            {campo: format(valor, "f").replace(".", ",") for campo, valor in anterior.entrada}
            if anterior is not None
            else {}
        )
        return templates.TemplateResponse(
            request,
            "index.html",
            {"cenarios": cenarios, "valores": valores, "erros": {}},
        )

    @app.post("/cenarios")
    def salvar_pelo_formulario(
        request: Request,
        preco_aveia_rs_kg: str | None = Form(None),
        custo_tratamento_rs_kg: str | None = Form(None),
    ):
        brutos = {
            "preco_aveia_rs_kg": (preco_aveia_rs_kg or "").strip(),
            "custo_tratamento_rs_kg": (custo_tratamento_rs_kg or "").strip(),
        }
        try:
            entrada = Entrada(**brutos)
        except ValidationError as exc:
            erros = {}
            for erro in exc.errors():
                campo = str(erro["loc"][0])
                erros[campo] = (
                    _mensagem(campo, erro) if brutos[campo] else f"Informe o {ROTULOS[campo]}."
                )
        else:
            try:
                cenario = calcular_e_salvar(entrada)
            except sqlite3.Error:
                logger.exception("Falha ao gravar cenário.")
                return PlainTextResponse(INDISPONIVEL, status_code=503)
            return RedirectResponse(f"/cenarios/{cenario.id}", status_code=303)
        try:
            cenarios = repositorio.listar(caminho_db)
        except sqlite3.Error:
            logger.exception("Falha ao listar cenários.")
            return PlainTextResponse(INDISPONIVEL, status_code=503)
        return templates.TemplateResponse(
            request,
            "index.html",
            {"cenarios": cenarios, "valores": brutos, "erros": erros},
            status_code=422,
        )

    @app.get("/cenarios/{cenario_id}", response_class=HTMLResponse)
    def ver_cenario(request: Request, cenario_id: int):
        try:
            cenario = repositorio.obter(caminho_db, cenario_id)
        except sqlite3.Error:
            logger.exception("Falha ao ler cenário %s.", cenario_id)
            return PlainTextResponse(INDISPONIVEL, status_code=503)
        if cenario is None:
            return _pagina_nao_encontrada()
        return templates.TemplateResponse(
            request, "cenario.html", {"cenario": cenario, "exibicao": apresentar_cenario(cenario)}
        )

    @app.get("/cenarios.csv")
    def exportar_csv():
        try:
            cenarios = repositorio.listar(caminho_db)
        except sqlite3.Error:
            logger.exception("Falha ao listar cenários para exportação.")
            return PlainTextResponse(INDISPONIVEL, status_code=503)
        saida = io.StringIO()
        escritor = csv.writer(saida, lineterminator="\n")
        escritor.writerow(CABECALHO_CSV)
        for cenario in cenarios:
            escritor.writerow(
                [
                    cenario.id,
                    cenario.criado_em.isoformat(),
                    cenario.entrada.preco_aveia_rs_kg,
                    cenario.entrada.custo_tratamento_rs_kg,
                    cenario.resultado.dose_kg_ha,
                    cenario.resultado.margem_rs_ha,
                    cenario.resultado.posicao,
                ]
            )
        return Response(
            content=saida.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="cenarios.csv"'},
        )

    @app.post("/api/cenarios", response_model=Cenario, status_code=201)
    def api_criar(entrada: Entrada, response: Response):
        try:
            cenario = calcular_e_salvar(entrada)
        except sqlite3.Error:
            logger.exception("Falha ao gravar cenário pela API.")
            raise HTTPException(503, INDISPONIVEL) from None
        response.headers["Location"] = f"/api/cenarios/{cenario.id}"
        return cenario

    @app.get("/api/cenarios/{cenario_id}", response_model=Cenario)
    def api_obter(cenario_id: int):
        try:
            cenario = repositorio.obter(caminho_db, cenario_id)
        except sqlite3.Error:
            logger.exception("Falha ao ler cenário %s pela API.", cenario_id)
            raise HTTPException(503, INDISPONIVEL) from None
        if cenario is None:
            raise HTTPException(404, "Cenário não encontrado.")
        return cenario

    return app


app = criar_app(
    caminho_base=BASE_PADRAO,
    caminho_db=BASE_PADRAO.with_name("cenarios.sqlite3"),
)
