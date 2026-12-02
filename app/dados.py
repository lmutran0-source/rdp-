"""Importação e validação local da base experimental de Yates (aveia, 1931).

A base é uma cópia versionada do conjunto ``agridat::yates.oats``. O arquivo
só é obtido por comando explícito (``baixar`` ou ``importar``) e toda leitura
confere o SHA-256 fixado, de modo que o resultado fique vinculado a uma revisão
conhecida. Nenhuma operação de rede acontece ao importar este módulo.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BASE_PADRAO = RAIZ / "var" / "yates.oats.csv"

URL_BASE = (
    "https://raw.githubusercontent.com/vincentarelbundock/Rdatasets/"
    "15b1df32c909334abf6df5e5cb1758e82fbf37cc/csv/agridat/yates.oats.csv"
)
SHA256_BASE = "712a64792a0bd4462df5a8b4204c10d703a360c735896cc52706b3fe98fcc2b6"

CABECALHO = (
    "rownames",
    "row",
    "col",
    "yield",
    "nitro",
    "gen",
    "block",
    "grain",
    "straw",
)
BLOCOS = ("B1", "B2", "B3", "B4", "B5", "B6")
VARIEDADES = ("GoldenRain", "Marvellous", "Victory")
DOSES = ("0", "0.2", "0.4", "0.6")

LIMITE_BYTES = 64 * 1024
TEMPO_LIMITE = 15.0


class ErroDados(Exception):
    """Falha de obtenção ou de validação da base experimental."""


@dataclass(frozen=True)
class Parcela:
    """Uma parcela do ensaio, com valores exatos em quartos de libra."""

    bloco: str
    variedade: str
    tratamento: Fraction
    rendimento: Fraction


def _hash(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _conferir_sha(dados: bytes) -> None:
    encontrado = _hash(dados)
    if encontrado != SHA256_BASE:
        raise ErroDados(
            f"SHA-256 inesperado ({encontrado}); esperado {SHA256_BASE}. "
            "A base não foi substituída."
        )


def _interpretar(texto: str) -> tuple[Parcela, ...]:
    leitor = csv.reader(io.StringIO(texto))
    try:
        cabecalho = tuple(next(leitor))
    except StopIteration as exc:
        raise ErroDados("CSV vazio.") from exc
    if cabecalho != CABECALHO:
        raise ErroDados(
            f"Cabeçalho inesperado: {','.join(cabecalho)}. "
            f"Esperado: {','.join(CABECALHO)}."
        )

    parcelas: list[Parcela] = []
    combinacoes: set[tuple[str, str, str]] = set()
    for numero, linha in enumerate(leitor, start=2):
        if len(linha) != len(CABECALHO):
            raise ErroDados(f"Linha {numero}: {len(linha)} campos, esperado 9.")
        registro = dict(zip(CABECALHO, linha))
        bloco = registro["block"]
        variedade = registro["gen"]
        dose = registro["nitro"]
        if bloco not in BLOCOS:
            raise ErroDados(f"Linha {numero}: bloco desconhecido {bloco!r}.")
        if variedade not in VARIEDADES:
            raise ErroDados(f"Linha {numero}: variedade desconhecida {variedade!r}.")
        if dose not in DOSES:
            raise ErroDados(f"Linha {numero}: dose desconhecida {dose!r}.")
        try:
            rendimento = Fraction(registro["yield"])
        except (ValueError, ZeroDivisionError) as exc:
            raise ErroDados(f"Linha {numero}: rendimento inválido.") from exc
        if rendimento <= 0:
            raise ErroDados(f"Linha {numero}: rendimento não positivo.")
        combinacoes.add((bloco, variedade, dose))
        parcelas.append(
            Parcela(
                bloco=bloco,
                variedade=variedade,
                tratamento=Fraction(dose) / Fraction("0.2"),
                rendimento=rendimento,
            )
        )

    esperadas = {(b, v, d) for b in BLOCOS for v in VARIEDADES for d in DOSES}
    if len(parcelas) != len(esperadas) or combinacoes != esperadas:
        faltando = sorted(esperadas - combinacoes)
        repetidas = len(parcelas) - len(combinacoes)
        raise ErroDados(
            f"Combinações inválidas: {len(parcelas)} linhas, "
            f"{len(combinacoes)} combinações únicas, {repetidas} duplicata(s), "
            f"faltando {faltando}. Esperado exatamente {len(esperadas)} linhas."
        )
    return tuple(parcelas)


def _validar_bytes(dados: bytes) -> tuple[Parcela, ...]:
    if len(dados) > LIMITE_BYTES:
        raise ErroDados(f"Base com {len(dados)} bytes; limite {LIMITE_BYTES}.")
    _conferir_sha(dados)
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ErroDados("Base não está em UTF-8.") from exc
    return _interpretar(texto)


def ler(caminho: Path = BASE_PADRAO) -> tuple[Parcela, ...]:
    """Lê e valida a cópia local, conferindo o SHA-256 fixado."""
    try:
        dados = Path(caminho).read_bytes()
    except FileNotFoundError as exc:
        raise ErroDados(
            f"Base ausente em {caminho}. Execute "
            "`uv run python -m app.dados baixar` ou "
            "`uv run python -m app.dados importar CAMINHO`."
        ) from exc
    except OSError as exc:
        raise ErroDados(f"Não foi possível ler {caminho}: {exc}.") from exc
    return _validar_bytes(dados)


def _gravar_atomico(destino: Path, dados: bytes) -> None:
    destino = Path(destino)
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        descritor, temporario = tempfile.mkstemp(dir=destino.parent, prefix=".base-")
        try:
            with os.fdopen(descritor, "wb") as arquivo:
                arquivo.write(dados)
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(temporario, destino)
        except BaseException:
            Path(temporario).unlink(missing_ok=True)
            raise
    except OSError as exc:
        raise ErroDados(f"Não foi possível gravar {destino}: {exc}.") from exc


def importar(origem: Path, destino: Path = BASE_PADRAO) -> None:
    """Importa uma cópia local do mesmo arquivo, sem aceitar outra revisão."""
    try:
        dados = Path(origem).read_bytes()
    except OSError as exc:
        raise ErroDados(f"Não foi possível ler {origem}: {exc}.") from exc
    _validar_bytes(dados)
    _gravar_atomico(destino, dados)


def baixar(destino: Path = BASE_PADRAO) -> None:
    """Baixa apenas o URL fixado e substitui a cópia local atomicamente."""
    requisicao = urllib.request.Request(
        URL_BASE, headers={"User-Agent": "margem-aveia/1.0"}
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=TEMPO_LIMITE) as resposta:
            dados = resposta.read(LIMITE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ErroDados(
            f"Falha ao obter a base ({exc}). A cópia local existente foi mantida."
        ) from exc
    if len(dados) > LIMITE_BYTES:
        raise ErroDados("Resposta maior que o limite de 64 KiB.")
    _validar_bytes(dados)
    _gravar_atomico(destino, dados)


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(
        prog="python -m app.dados",
        description="Obtém e valida a base experimental de Yates.",
    )
    comandos = analisador.add_subparsers(dest="comando", required=True)
    comandos.add_parser("baixar", help="baixa o CSV fixado e valida o SHA-256")
    importar_cmd = comandos.add_parser(
        "importar", help="importa uma cópia local do mesmo CSV"
    )
    importar_cmd.add_argument("caminho", type=Path)
    argumentos = analisador.parse_args(argv)

    try:
        if argumentos.comando == "baixar":
            baixar()
        else:
            importar(argumentos.caminho)
    except ErroDados as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    destino = BASE_PADRAO if argumentos.comando == "baixar" else argumentos.caminho
    print(f"Base válida em {destino}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
