"""Melhorias (migração 223): pedidos internos de ajuste, erro e processo novo."""
from typing import Literal

from pydantic import BaseModel, Field

Tipo = Literal["ERRO", "AJUSTE", "MELHORIA", "PROCESSO"]
Prioridade = Literal["BAIXA", "NORMAL", "ALTA", "URGENTE"]
Situacao = Literal["ABERTA", "EM_ANALISE", "FAZENDO", "AGUARDANDO", "NO_AR", "CONCLUIDA", "CANCELADA"]


class MelhoriaNova(BaseModel):
    tipo: Tipo
    titulo: str = Field(min_length=3, max_length=160)
    descricao: str = Field(min_length=3, max_length=20000)
    tela: str | None = Field(None, max_length=120)
    tela_nome: str | None = Field(None, max_length=120)
    prioridade: Prioridade = "NORMAL"


class MelhoriaCorrecao(BaseModel):
    tipo: Tipo | None = None
    titulo: str | None = Field(None, min_length=3, max_length=160)
    descricao: str | None = Field(None, min_length=3, max_length=20000)
    tela: str | None = Field(None, max_length=120)
    tela_nome: str | None = Field(None, max_length=120)


class MelhoriaComentario(BaseModel):
    texto: str = Field(min_length=1, max_length=20000)


class MelhoriaMudanca(BaseModel):
    situacao: Situacao | None = None
    prioridade: Prioridade | None = None
    versao: str | None = Field(None, max_length=20)
    texto: str | None = Field(None, max_length=20000)


class MelhoriaAnexoBase64(BaseModel):
    """Pelo conector (só fala JSON): a imagem em base64, ou o link."""
    imagem_base64: str | None = None
    imagem_url: str | None = None
    nome_arquivo: str | None = Field(None, max_length=200)
    id_evento: int | None = None
