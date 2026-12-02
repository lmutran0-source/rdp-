"""Persistência em SQLite dos cenários de margem da aveia.

Só trafega `Path` e modelos do contrato. A leitura devolve o `Resultado` da
época da gravação — nunca recalcula — para que o histórico permaneça fiel ao
que o usuário viu. Falhas de `sqlite3.Error` sobem para a camada HTTP.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app.contratos import MODELO_VERSAO, Cenario, Entrada, Resultado

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS cenario (
  id INTEGER PRIMARY KEY,
  criado_em TEXT NOT NULL,
  modelo_versao TEXT NOT NULL,
  entrada_json TEXT NOT NULL,
  resultado_json TEXT NOT NULL
)
"""

_COLUNAS = "id, criado_em, modelo_versao, entrada_json, resultado_json"


def inicializar(db: Path) -> None:
    """Cria a tabela se ainda não existir. O diretório é responsabilidade do chamador."""
    with closing(sqlite3.connect(db)) as conexao, conexao:
        conexao.execute(_ESQUEMA)


def salvar(db: Path, entrada: Entrada, resultado: Resultado) -> Cenario:
    """Grava entrada e resultado sem arredondar e devolve o cenário com o id."""
    criado_em = datetime.now(timezone.utc)
    with closing(sqlite3.connect(db)) as conexao, conexao:
        cursor = conexao.execute(
            "INSERT INTO cenario (criado_em, modelo_versao, entrada_json, resultado_json)"
            " VALUES (?, ?, ?, ?)",
            (
                criado_em.isoformat(),
                MODELO_VERSAO,
                entrada.model_dump_json(),
                resultado.model_dump_json(),
            ),
        )
        novo_id = int(cursor.lastrowid)
    return Cenario(
        id=novo_id,
        criado_em=criado_em,
        modelo_versao=MODELO_VERSAO,
        entrada=entrada,
        resultado=resultado,
    )


def obter(db: Path, id: int) -> Cenario | None:
    """Devolve o cenário salvo ou `None`; o resultado vem do JSON da época."""
    with closing(sqlite3.connect(db)) as conexao:
        linha = conexao.execute(
            f"SELECT {_COLUNAS} FROM cenario WHERE id = ?", (id,)
        ).fetchone()
    return None if linha is None else _montar(linha)


def listar(db: Path) -> list[Cenario]:
    """Histórico completo, do mais recente para o mais antigo."""
    with closing(sqlite3.connect(db)) as conexao:
        linhas = conexao.execute(
            f"SELECT {_COLUNAS} FROM cenario ORDER BY id DESC"
        ).fetchall()
    return [_montar(linha) for linha in linhas]


def _montar(linha: tuple) -> Cenario:
    id_, criado_em, modelo_versao, entrada_json, resultado_json = linha
    return Cenario(
        id=id_,
        criado_em=datetime.fromisoformat(criado_em),
        modelo_versao=modelo_versao,
        entrada=Entrada.model_validate_json(entrada_json),
        resultado=Resultado.model_validate_json(resultado_json),
    )
