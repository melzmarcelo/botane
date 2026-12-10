"""Modelos de entrada e saída do módulo de acesso. Nada de `body: dict`."""

from datetime import datetime

import re

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from config import SENHA_MINIMA


# ---------------------------------------------------------------- login


# 🔑 Nome de usuário (migração 203, 10/12/2026): letras, números e . _ - @ — o @ porque quem já existia
# nasceu com o próprio e-mail como usuário. Sem espaço e sem acento: é o que se digita no celular.
_LOGIN = re.compile(r"^[a-z0-9._@-]{3,160}$")


def validar_login(valor: str) -> str:
    v = (valor or "").strip().lower()
    if not _LOGIN.match(v):
        raise ValueError("Usuário: de 3 a 160 caracteres, só letras sem acento, números e . _ - @ (sem espaço).")
    return v


class LoginRequest(BaseModel):
    # 🔑 203: entra-se pelo NOME DE USUÁRIO. `email` continua aceito como o mesmo campo — página antiga
    # em cache, o service worker e as suítes mandam `email`; o que vale é o usuário digitado.
    usuario: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=160)
    senha: str = Field(min_length=1)
    # ⚠️ O padrão é **não** manter conectado: a escolha segura é a que vale para
    # quem não escolheu nada, e um cliente antigo que não mande o campo recebe
    # a sessão curta em vez da de 30 dias.
    manter_conectado: bool = False

    @model_validator(mode="after")
    def _quem(self):
        if not (self.usuario or self.email or "").strip():
            raise ValueError("Informe o usuário.")
        return self

    @property
    def login(self) -> str:
        return (self.usuario or self.email or "").strip().lower()


class RefreshRequest(BaseModel):
    refresh_token: str


class UsuarioResumo(BaseModel):
    id: int
    nome: str
    email: str
    login: str | None = None
    trocar_senha: bool = False


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    expira_em: int
    usuario: UsuarioResumo


class MeResponse(BaseModel):
    id: int
    nome: str
    email: str
    login: str | None = None
    telefone: str | None = None
    foto_url: str | None = None
    trocar_senha: bool
    permissoes: list[str]
    papeis: list[str]
    unidades: list[dict]
    todas_unidades: bool
    # De que parte da casa a pessoa cuida. ⚠️ **Lista vazia = TODOS**, e
    # `todos_setores` diz isso sem a tela ter de deduzir do tamanho da lista —
    # que é onde front e servidor passariam a discordar.
    setores: list[dict] = []
    todos_setores: bool = True
    # ⚠️ Dica de INTERFACE, não permissão. A marca "integrado com PDV" no
    # cadastro de produto, setor e categoria só faz sentido com o envio ligado —
    # e quem cadastra produto não tem `integracao.pdv` para perguntar ao
    # `/pdv/config`. Vem por aqui porque `/auth/me` é o que toda tela já
    # carrega uma vez, e assim o campo não custa uma requisição por tela.
    enviar_ao_pdv: bool = False
    # 🔑 **Quantas casas a loja quer ver na QUANTIDADE** (`parametros`, 0 a 6).
    # Vem pela mesma porta e pela mesma razão do `enviar_ao_pdv`: é ajuste da
    # loja ATUAL, toda tela precisa dele e `/auth/me` já é carregado uma vez.
    # ⚠️ O padrão é 3, o mesmo do banco — divergir aqui faria a tela mostrar uma
    # coisa antes da resposta e outra depois.
    casas_decimais_qtd: int = 3
    # 🔑 Todos os papéis da pessoa pedem a tela simples (172). Dica de INTERFACE: as rotas
    # continuam conferindo a permissão.
    tela_simples: bool = False
    # 🔑 **A loja ATUAL tem o módulo de Reservas** (migração 068). É o que abre
    # o grupo Reservas no menu, e vem pela mesma porta dos dois acima: é da loja
    # do seletor, e uma casa pode aceitar reserva enquanto a outra não.
    # ⚠️ **Campo que falta AQUI some da resposta, mesmo estando no dict** — o
    # `response_model` recorta o que não está no modelo. Foi assim que este
    # campo voltou nulo na primeira tentativa, e é a mesma armadilha que o
    # `porcao_qtd` da ficha já tinha pago.
    reservas_ligado: bool = False
    # 🔑 180: quem libera as telas da instalação (o usuário que o start criou), e as telas que
    # estão desligadas — o menu e a busca de telas as escondem.
    programador: bool = False
    telas_desligadas: list[str] = []


class PerfilUpdate(BaseModel):
    """O que a pessoa muda no PRÓPRIO cadastro.

    ⚠️ **O e-mail fica de fora, e não é esquecimento.** Ele é a identidade de
    quem entra: trocá-lo aqui derrubaria o login da própria pessoa no instante
    seguinte, e ainda esbarraria na unicidade sem que ela entendesse por quê.
    Quem muda e-mail de alguém é o administrador, na tela de Usuários.
    ⚠️ Papel e loja também ficam de fora — quem se dá permissão não tem
    permissão nenhuma.
    """

    nome: str = Field(min_length=2, max_length=120)
    telefone: str | None = Field(default=None, max_length=30)


class TrocarSenhaRequest(BaseModel):
    senha_atual: str
    senha_nova: str = Field(min_length=SENHA_MINIMA)


class EsqueciSenhaRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)


class RedefinirSenhaRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    senha: str = Field(min_length=SENHA_MINIMA)


# ---------------------------------------------------------------- usuários


class PessoaMinima(BaseModel):
    """O mínimo para a pessoa existir, criada de dentro do cadastro do usuário.

    ⚠️ **Nome e e-mail, e mais nada.** Quem está cadastrando um usuário não está
    cadastrando um fornecedor: pedir CNPJ, prazo de entrega e pedido mínimo ali
    seria um formulário inteiro no meio de outro. O resto se completa depois, na
    tela de Pessoas.
    """

    nome: str = Field(min_length=2, max_length=160)
    email: str | None = Field(default=None, max_length=160)


class PapelVinculo(BaseModel):
    id_papel: int
    id_unidade: int | None = None


class UsuarioCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    email: EmailStr
    # 203: vazio = o próprio e-mail.
    login: str | None = None

    @field_validator("login")
    @classmethod
    def _login(cls, v: str | None) -> str | None:
        return validar_login(v) if v is not None and v.strip() else None
    senha: str = Field(min_length=SENHA_MINIMA)
    telefone: str | None = None
    ativo: bool = True
    papeis: list[PapelVinculo] = []
    # ⚠️ **Vazio quer dizer TODOS os setores** — a mesma convenção do
    # `id_unidade` nulo. Quem não responde não fica sem nada; fica com tudo.
    setores: list[int] = []
    # 🔑 **Quem esta pessoa É** (04/09/2026, pedido do dono). O usuário é a
    # credencial; a pessoa é o cadastro. Sem o vínculo, o funcionário que compra
    # com desconto e o usuário que abre o sistema são dois registros que ninguém
    # liga — e a política de cupom não teria como achar a pessoa a partir de
    # quem está logado.
    id_pessoa: int | None = None
    # ⚠️ Alternativa a `id_pessoa`, não companheira: criar a pessoa a partir do
    # usuário, com nome e e-mail. Mandar os dois é ambíguo, e o servidor recusa.
    pessoa_nova: "PessoaMinima | None" = None


class UsuarioUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    # 203: só quem administra usuários troca (a rota inteira exige `admin.usuarios`; `PUT /auth/me` não tem o campo).
    login: str | None = None

    @field_validator("login")
    @classmethod
    def _login(cls, v: str | None) -> str | None:
        return validar_login(v) if v is not None and v.strip() else None
    telefone: str | None = None
    ativo: bool | None = None
    senha: str | None = Field(default=None, min_length=SENHA_MINIMA)
    papeis: list[PapelVinculo] | None = None
    # ⚠️ **Nulo NÃO é lista vazia aqui.** Nulo é "não mexi nos setores" — é o
    # que uma tela que ainda não conhece o campo manda —, e lista vazia é a
    # escolha explícita de "todos". Tratá-los igual faria qualquer PUT antigo
    # apagar em silêncio a restrição que alguém acabou de configurar.
    setores: list[int] | None = None
    # ⚠️ Nulo é "não mexi"; zero não existe aqui. Para DESVINCULAR, a tela manda
    # `id_pessoa: 0` — ver o router.
    id_pessoa: int | None = None
    pessoa_nova: PessoaMinima | None = None


class UsuarioResponse(BaseModel):
    id: int
    nome: str
    email: str
    login: str | None = None
    telefone: str | None = None
    ativo: bool
    ultimo_acesso: datetime | None = None
    bloqueado: bool = False
    papeis: list[dict] = []
    setores: list[dict] = []
    id_pessoa: int | None = None
    pessoa: str | None = None


# ---------------------------------------------------------------- papéis


class PapelCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=80)
    descricao: str | None = None
    permissoes: list[str] = []
    # Quem só tem papéis assim entra na tela de tarefas (172). Não muda permissão.
    tela_simples: bool = False


class PapelUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=80)
    descricao: str | None = None
    permissoes: list[str] | None = None
    # Nulo = não mexi: quem ainda não manda o campo não desliga a tela de ninguém.
    tela_simples: bool | None = None


class PapelResponse(BaseModel):
    id: int
    nome: str
    descricao: str | None = None
    sistema: bool
    tela_simples: bool = False
    permissoes: list[str] = []
    usuarios: int = 0


class PermissaoResponse(BaseModel):
    chave: str
    modulo: str
    descricao: str
    ordem: int


# ---------------------------------------------------------------- chave de API


class TokenApiCreate(BaseModel):
    """Uma chave de máquina nova para o usuário.

    ⚠️ **Validade obrigatória, e de no máximo um ano.** Chave que não vence é
    chave que alguém esquece num computador antigo e continua abrindo o sistema
    anos depois de ninguém lembrar que ela existe.
    """

    nome: str = Field(min_length=1, max_length=80)
    dias: int = Field(default=90, ge=1, le=365)
    # ⚠️ **Nasce só de leitura, e mudar isso é decisão explícita de quem gera.**
    # A conexão feita pelo claude.ai é SEMPRE só leitura; alterar exige uma chave
    # gerada aqui, à mão, para alguém que já pode conectar o Claude.
    somente_leitura: bool = True


class TokenApiResponse(BaseModel):
    id: int
    nome: str
    prefixo: str
    somente_leitura: bool
    expira_em: datetime
    criado_em: datetime
    criado_por: str | None = None
    ultimo_uso_em: datetime | None = None
    revogado_em: datetime | None = None
    # `manual` (gerada na tela) ou `oauth` (a pessoa conectou o Claude).
    origem: str = "manual"
    vence_em: datetime


class TokenApiCriado(TokenApiResponse):
    # ⚠️ A ÚNICA vez em que a chave em claro sai do servidor.
    token: str
