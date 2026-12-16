"""Modelos das mensagens por WhatsApp (migração 099; conexão por número na 146)."""

from typing import Literal

from pydantic import BaseModel, Field


class AvisoWhatsapp(BaseModel):
    evento: str = Field(max_length=30)
    ativo: bool = False
    # O NOME do modelo aprovado na Meta, e o idioma dele (pt_BR).
    modelo: str | None = Field(default=None, max_length=120)
    idioma: str = Field(default="pt_BR", max_length=10)
    # Horas antes (lembrete) ou dias antes (prêmio vencendo).
    antecedencia: int | None = Field(default=None, ge=0, le=720)
    # 187: a hora do dia em que os avisos de DATA saem (aniversário, prêmio vencendo), "HH:MM". Nulo = 09:00.
    hora_envio: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # 146: por qual número sai — a `chave` de um dos números enviados junto (ou o id dele,
    # em texto). Nulo = o principal da loja.
    whatsapp: str | None = Field(default=None, max_length=40)


class NumeroWhatsapp(BaseModel):
    """Um número da loja e a conexão dele com a Meta (146).

    ⚠️ Token e segredo em branco = mantém o que já está.
    `chave`: como a tela chama o número antes de ele ter id (é por ela que um aviso aponta para
    um número recém-criado); para um número que já existe, vale o id.
    """
    id: int | None = None
    chave: str | None = Field(default=None, max_length=40)
    rotulo: str | None = Field(default=None, max_length=60)
    numero: str = Field(default="", max_length=30)
    principal: bool = False
    conectado: bool = False
    modo: Literal["simulado", "real"] = "simulado"
    phone_number_id: str | None = Field(default=None, max_length=40)
    waba_id: str | None = Field(default=None, max_length=40)
    api_versao: str | None = Field(default=None, max_length=10, pattern=r"^(v\d+\.\d+)?$")
    token: str | None = Field(default=None, max_length=600)
    app_secret: str | None = Field(default=None, max_length=120)
    conta_do_principal: bool = False


class ConfigWhatsapp(BaseModel):
    """A aba WhatsApp da loja: os números (com a conexão de cada um) e os avisos.

    `numeros` ausente = não mexe nos números (só os avisos).
    """
    numeros: list[NumeroWhatsapp] | None = None
    avisos: list[AvisoWhatsapp] = []
    # 230: a loja de cujos números saem os avisos quando esta não tem número conectado. Ausente = não mexe.
    avisos_de: int | None = None


class TesteWhatsapp(BaseModel):
    telefone: str = Field(max_length=30)
    evento: str = Field(max_length=30)


class ReenvioWhatsapp(BaseModel):
    """O número por onde a mensagem sai de novo; vazio = o que o aviso usa HOJE."""
    id_whatsapp: int | None = None


class NotificacoesLoja(BaseModel):
    """184: as notificações para o WhatsApp da loja (o liga/desliga é o aviso ALERTA_LOJA)."""
    telefones: list[str] = Field(default_factory=list, max_length=10)
    tipos: list[str] = Field(default_factory=list, max_length=40)
    # 187: para cada tipo, os telefones que recebem (ausente = todos; 201: lista vazia = nenhum).
    destinos: dict[str, list[str]] = Field(default_factory=dict)
    # 201: os e-mails (até 5) e, por tipo, quais recebem (a mesma regra).
    emails: list[str] = Field(default_factory=list, max_length=10)
    destinos_email: dict[str, list[str]] = Field(default_factory=dict)
    # 206: a hora (HH:MM) de cada aviso agendado — resumo das reservas e das entregas do dia.
    horarios: dict[str, str] = Field(default_factory=dict)
    # 207: o nome de cada contato (chave = telefone ou e-mail).
    nomes: dict[str, str] = Field(default_factory=dict)
