"""Modelos da empresa, das lojas e dos parâmetros de operação."""

from datetime import date

from typing import Literal

from pydantic import BaseModel, Field


class EmpresaUpdate(BaseModel):
    razao_social: str | None = Field(default=None, max_length=160)
    nome_fantasia: str | None = Field(default=None, max_length=160)
    cnpj: str | None = Field(default=None, max_length=18)
    inscricao_estadual: str | None = None
    inscricao_municipal: str | None = None
    cnae_principal: str | None = None
    regime_tributario: str | None = None      # SIMPLES | PRESUMIDO | REAL | MEI
    data_abertura: date | None = None
    telefone: str | None = None
    whatsapp: str | None = None
    email: str | None = None
    site: str | None = None
    instagram: str | None = None
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    uf: str | None = Field(default=None, max_length=2)
    codigo_ibge: str | None = None
    responsavel_nome: str | None = None
    responsavel_cpf: str | None = None
    responsavel_email: str | None = None
    contador_nome: str | None = None
    contador_crc: str | None = None
    contador_email: str | None = None
    contador_telefone: str | None = None
    logo_url: str | None = None
    cor_primaria: str | None = Field(default=None, max_length=9)


class EmpresaResponse(EmpresaUpdate):
    id: int


class WhatsappDaLoja(BaseModel):
    """Um dos WhatsApps da loja (migração 143). `id` nulo = número novo."""
    id: int | None = None
    rotulo: str | None = Field(default=None, max_length=60)
    numero: str = Field(max_length=30)
    principal: bool = False


class UnidadeCreate(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    apelido: str | None = Field(default=None, max_length=40)
    cnpj: str | None = None
    inscricao_estadual: str | None = None
    matriz: bool = False
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    uf: str | None = Field(default=None, max_length=2)
    codigo_ibge: str | None = None
    telefone: str | None = None
    # 🔑 **O WhatsApp DESTA loja** (migração 087): é o "Entre em contato" do site
    # quando o cliente escolhe esta casa. Em branco, vale o da empresa.
    whatsapp: str | None = Field(default=None, max_length=30)
    email: str | None = None
    # 🔑 Cardápio Vivo (114): os botões do Hub da mesa — "Avaliar no Google" e "Wi-Fi".
    # 186: 1000 caracteres — o link que o Google dá (`/maps/place/...`) passa de 400.
    google_avaliacao_url: str | None = Field(default=None, max_length=1000, pattern=r"^https://")
    # 🔑 186 (04/12/2026, pedido do dono): o link do LUGAR no Google Maps — o "Como chegar" do site usa ele antes do
    # ponto (latitude/longitude) e do endereço.
    maps_url: str | None = Field(default=None, max_length=1000, pattern=r"^https://")
    wifi_rede: str | None = Field(default=None, max_length=64)
    wifi_senha: str | None = Field(default=None, max_length=64)
    # 🔑 189 (05/12/2026, pedido do dono): a chave Pix da LOJA — vale para o vale-presente e os pedidos pelo app.
    # ⚠️ Os tamanhos de verdade (25 e 15, os do Pix) e a chave são conferidos em `pix.conferir_da_loja`, que explica
    # em português; aqui o limite é só contra lixo.
    pix_tipo_chave: Literal["CPF", "CNPJ", "TELEFONE", "EMAIL", "ALEATORIA"] | None = None
    pix_chave: str | None = Field(default=None, max_length=120)
    pix_recebedor: str | None = Field(default=None, max_length=60)
    pix_cidade: str | None = Field(default=None, max_length=60)
    timezone: str = "America/Sao_Paulo"
    horario_funcionamento: dict | None = None
    mesas: int | None = None
    ativo: bool = True


class UnidadeUpdate(UnidadeCreate):
    nome: str | None = Field(default=None, min_length=2, max_length=120)


class UnidadeGravar(UnidadeCreate):
    """O que a tela de Lojas envia ao CRIAR: a loja e a lista de WhatsApps (143).

    ⚠️ `whatsapps` não é coluna de `unidades`: fica fora de `_CAMPOS_UNIDADE` por estar só aqui.
    Nulo = não mexe na lista; o principal da lista vira `unidades.whatsapp`.
    """
    whatsapps: list[WhatsappDaLoja] | None = Field(default=None, max_length=20)


class UnidadeAtualizar(UnidadeUpdate):
    whatsapps: list[WhatsappDaLoja] | None = Field(default=None, max_length=20)


class UnidadeResponse(UnidadeCreate):
    id: int
    whatsapps: list[WhatsappDaLoja] = []


class ParametrosUpdate(BaseModel):
    # ⚠️ O ritmo do fechamento do CMV. Mensal é o padrão e o de sempre; a casa
    # que conta a despensa toda semana fecha em SEMANAL, e quem confere o caixa
    # toda noite, em DIARIO. Quem interpreta os três é `services/periodos.py`.
    ciclo_fechamento: Literal["DIARIO", "SEMANAL", "MENSAL"] | None = None
    # Dia em que a semana FECHA, no padrão ISO: 1 = segunda … 7 = domingo.
    fechamento_dia_semana: int | None = Field(default=None, ge=1, le=7)
    # ⚠️ Era campo MORTO — estava na tela de Lojas e ninguém lia. Agora é o dia
    # em que o mês do CMV COMEÇA: 1 dá o mês do calendário (o padrão, e o
    # comportamento de antes), 26 dá o ciclo 26/07–25/08. Limitado a 28 porque
    # dia 30 não existe em fevereiro.
    dia_fechamento_cmv: int | None = Field(default=None, ge=1, le=28)
    bloquear_retroativo: bool | None = None
    permitir_saldo_negativo: bool | None = None
    exigir_motivo_perda: bool | None = None
    exigir_local_movimento: bool | None = None
    casas_decimais_qtd: int | None = Field(default=None, ge=0, le=6)
    alerta_validade_dias: int | None = Field(default=None, ge=0, le=365)
    alerta_variacao_preco_pct: float | None = Field(default=None, ge=0, le=999)
    # 🔑 A meta de food cost (migração 102): a marca na régua do Início. Nulo = sem meta.
    meta_food_cost_pct: float | None = Field(default=None, ge=0, le=100)
    # 🔑 234 (17/12/2026, Lote 4 da análise de agilidade) — as duas nascem desligadas.
    ordem_aprovar_recorrentes: bool | None = None
    lancar_nota_ao_conciliar: bool | None = None
    # 235: produzir pela ficha em RASCUNHO quando o produto não tem homologada (desligada).
    produzir_ficha_rascunho: bool | None = None
    # 🔑 **`bloquear_saida_vencido` e `criar_produto_da_nota` saíram daqui**
    # (11/09/2026, decisão do dono: "tira os dois da tela"). Estavam na tela de
    # Lojas desde o começo e **ninguém os lia** — zero referências em serviço ou
    # rota. Configuração que não muda nada é pior que configuração ausente: a
    # casa desliga o bloqueio de vencido, continua vendendo vencido, e conclui
    # que o sistema está quebrado.
    # ⚠️ **As COLUNAS ficam no banco**, com os padrões delas. Apagar coluna é
    # irreversível e não é o que foi pedido; e no dia em que a regra for
    # implementada de verdade, o campo volta para cá e para a tela junto com
    # ela — que é a ordem certa.
    # ⚠️ Saindo do modelo, saem também do `_CAMPOS_PARAM` — a API deixa de
    # aceitá-los no PUT e de devolvê-los no GET. É isso que fecha a promessa.
    # 🔑 **Como o custo médio é apurado** (migração 064, pedido do dono).
    # `false` — o padrão — dá UM custo por produto na loja: a mesma mercadoria
    # não vale uma coisa na despensa e outra no bar, e prateleira nova já nasce
    # sabendo quanto custa. `true` volta ao médio por local, que faz sentido
    # para quem compra o mesmo item por preços diferentes em depósitos
    # diferentes.
    # ⚠️ Ligar a chave não reavalia nada: ela vale dali para a frente. O que já
    # está no estoque se unifica pelo botão em Estoque → Ajustes.
    custo_por_local: bool | None = None
    # 🔑 **O interruptor do módulo de Reservas** (migração 068, pedido do dono).
    # Uma loja de cada vez: liga o grupo no menu, libera as telas e faz as
    # chaves `reservas.*` aparecerem no catálogo de permissões.
    # ⚠️ Estar neste modelo é o que o põe em `_CAMPOS_PARAM`, e é por isso que
    # o GET e o PUT dos parâmetros já o conhecem sem uma linha a mais.
    reservas_ligado: bool | None = None


class ParametrosResponse(ParametrosUpdate):
    id_unidade: int


class CustoCentralGravar(BaseModel):
    """208: a loja cujo custo vale para todas; vazio = cada loja com o seu."""
    id_unidade: int | None = None


class ApagarOrfaos(BaseModel):
    """Os arquivos sem dono que a pessoa conferiu na lista e mandou apagar."""
    nomes: list[str] = Field(..., max_length=5000)
