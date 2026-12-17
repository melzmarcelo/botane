"""Modelos do módulo de Reservas — por enquanto, só a configuração da loja."""

from datetime import date, time
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class HorarioDia(BaseModel):
    """Um dia da semana na janela de funcionamento.

    ⚠️ **`dia_semana` é ISO: 1 = segunda … 7 = domingo.** Igual a
    `parametros.fechamento_dia_semana`, que já existia, e igual ao que
    `extract(isodow from data)` devolve. NÃO é o `Date.getDay()` do JavaScript.
    """
    dia_semana: int = Field(ge=1, le=7)
    aberto: bool = False
    abre: time
    fecha: time
    ultima_reserva: time

    @model_validator(mode="after")
    def _janela_coerente(self):
        # ⚠️ A validação vale mesmo com o dia FECHADO. As horas continuam
        # gravadas — é assim que a casa fecha a segunda sem perder o horário
        # dela —, e deixar passar um par inválido enquanto está fechado só
        # adiaria o erro para o dia em que alguém reabrisse.
        if self.abre >= self.fecha:
            raise ValueError("A hora de abrir tem de ser antes da de fechar.")
        if self.ultima_reserva > self.fecha:
            raise ValueError(
                "A última reserva não pode ser depois do fechamento — seria prometer "
                "mesa para depois de a casa fechar.")
        if self.ultima_reserva < self.abre:
            raise ValueError("A última reserva não pode ser antes de a casa abrir.")
        return self


class FaixaPermanencia(BaseModel):
    """Quanto tempo a mesa fica ocupada, na faixa de horário que a casa definiu."""
    nome: str = Field(min_length=1, max_length=40)
    de: time
    ate: time
    minutos: int = Field(ge=5, le=720)

    @model_validator(mode="after")
    def _faixa_coerente(self):
        if self.de >= self.ate:
            raise ValueError(f'A faixa "{self.nome}" termina antes de começar.')
        return self


class OpcaoDuracao(BaseModel):
    """Uma opção de "quanto tempo vão ficar" (210, pedido do dono de 11/12/2026). `minutos` vazio = pelo horário."""
    id: int | None = None
    nome: str = Field(min_length=1, max_length=40)
    descricao: str | None = Field(default=None, max_length=80)
    minutos: int | None = Field(default=None, ge=5, le=720)
    padrao: bool = False


class ReservaCreate(BaseModel):
    """Uma reserva nova. O balcão preenche isto; o site, o mesmo com origem SITE."""
    data: date
    hora: time
    pessoas: int = Field(ge=1, le=99)
    # 🔑 Nome e telefone são DA RESERVA. Quem liga não tem cadastro, e exigir um
    # transformaria uma ligação de trinta segundos num cadastro completo — a
    # recepção deixaria de usar o sistema. `id_pessoa` liga à agenda quando a
    # casa quiser histórico.
    nome: str = Field(min_length=2, max_length=120)
    telefone: str | None = Field(default=None, max_length=30)
    id_pessoa: int | None = None
    origem: Literal["BALCAO", "SITE"] = "BALCAO"
    objetivo: str | None = Field(default=None, max_length=40)
    observacao_cliente: str | None = Field(default=None, max_length=2000)
    observacao_interna: str | None = Field(default=None, max_length=2000)
    # ⚠️ **Só o SITE herda a regra de confirmação da loja.** Quem marca no balcão
    # está falando com a casa: a reserva já nasce confirmada, porque a própria
    # casa acabou de aceitá-la. Pôr o balcão para esperar aprovação criaria uma
    # fila de reservas que a recepção teria de aprovar para si mesma.
    confirmacao_da_loja: Literal["AUTOMATICA", "MANUAL"] = "AUTOMATICA"
    # 🔑 (210) A opção de tempo escolhida; sem ela, vale a padrão da loja (se houver opções).
    id_duracao: int | None = None
    # 🔑 (211) O salão que o cliente prefere: a mesa sai SÓ dele. Nulo = sem preferência.
    id_salao: int | None = None

    def status_inicial(self) -> str:
        if self.origem == "SITE" and self.confirmacao_da_loja == "MANUAL":
            return "PENDENTE"
        return "CONFIRMADA"


class ReservaRemarcar(BaseModel):
    """Alterar a reserva — o que vier, fica; o resto não muda.

    🔑 (09/12/2026, pedido do dono: *"o cliente pode entrar em contato pedindo ajuste de data,
    horário, pessoas..."*) Além de dia, hora e pessoas, o contato (nome, telefone), a ocasião e as
    observações. ⚠️ Nos campos de texto, mandar `null` (ou vazio) APAGA; não mandar mantém — por isso
    o serviço olha `model_fields_set`, não o valor.

    🔑 **É a ligação mais comum depois de marcar.** Sem isto, a recepção teria de
    cancelar e recriar, perdendo o histórico da reserva.
    ⚠️ Os três são opcionais de propósito: quem só adia meia hora não precisa
    repetir a data nem o número de pessoas.
    """
    data: date | None = None
    hora: time | None = None
    pessoas: int | None = Field(default=None, ge=1, le=99)
    nome: str | None = Field(default=None, min_length=2, max_length=120)
    telefone: str | None = Field(default=None, max_length=30)
    objetivo: str | None = Field(default=None, max_length=40)
    observacao_cliente: str | None = Field(default=None, max_length=2000)
    observacao_interna: str | None = Field(default=None, max_length=2000)
    # 🔑 (210) Trocar o tempo de permanência: uma das opções da casa (`id_duracao`) ou um tempo qualquer em
    # minutos (`permanencia_min`, 11/12/2026, pedido do dono: "permitir alterar o tempo de permanência nas reservas
    # já realizadas"). Um ou outro, nunca os dois.
    id_duracao: int | None = None
    permanencia_min: int | None = Field(default=None, ge=5, le=720)

    @model_validator(mode="after")
    def _algo_mudou(self):
        if not self.model_fields_set:
            raise ValueError("Diga o que muda: dia, hora, pessoas, contato ou observações.")
        if "nome" in self.model_fields_set and not (self.nome or "").strip():
            raise ValueError("O nome de quem reserva não pode ficar em branco.")
        if self.id_duracao is not None and self.permanencia_min is not None:
            raise ValueError("Escolha uma opção de tempo OU digite os minutos, não os dois.")
        return self

    def mexe_na_mesa(self) -> bool:
        """Dia, hora ou pessoas: só esses realocam a mesa."""
        return any(c in self.model_fields_set and getattr(self, c) is not None
                   for c in ("data", "hora", "pessoas"))

    def mexe_no_tempo(self) -> bool:
        """O tempo de permanência: muda até quando a mesa fica presa."""
        return "id_duracao" in self.model_fields_set or "permanencia_min" in self.model_fields_set


ReservaAlterar = ReservaRemarcar


class MudarStatus(BaseModel):
    status: Literal["CONFIRMADA", "CHEGOU", "ENCERRADA", "CANCELADA", "NAO_COMPARECEU"]


class BloqueioCreate(BaseModel):
    de: date
    ate: date
    motivo: str = Field(min_length=1, max_length=120)

    @model_validator(mode="after")
    def _periodo(self):
        if self.de > self.ate:
            raise ValueError("O bloqueio termina antes de começar.")
        return self


class DiaExcecao(BaseModel):
    """O que vale numa data, por cima do padrão da semana.

    🔑 **Pedido do dono (24/09/2026):** *"12/10 abriremos e colocamos horário de
    sábado, ou tal dia não abriremos, motivo X."* Três respostas para o mesmo dia:
    `PADRAO` (volta a valer a semana), `ESPECIAL` (abre com estas horas) e
    `FECHADO` (bloqueio de um dia, com motivo — é o motivo que o site mostra).
    """
    modo: Literal["PADRAO", "ESPECIAL", "FECHADO"]
    abre: time | None = None
    fecha: time | None = None
    ultima_reserva: time | None = None
    motivo: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _coerente(self):
        self.motivo = (self.motivo or "").strip() or None
        if self.modo == "FECHADO" and not self.motivo:
            raise ValueError("Diga o motivo — é ele que o cliente vê ao escolher o dia.")
        if self.modo == "ESPECIAL":
            if not (self.abre and self.fecha and self.ultima_reserva):
                raise ValueError("Informe abre, fecha e última reserva do dia especial.")
            if self.abre >= self.fecha:
                raise ValueError("A hora de abrir tem de ser antes da de fechar.")
            if self.ultima_reserva > self.fecha:
                raise ValueError("A última reserva não pode ser depois do fechamento.")
            if self.ultima_reserva < self.abre:
                raise ValueError("A última reserva não pode ser antes de a casa abrir.")
        return self


class SalaoCreate(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    ativo: bool = True
    ordem: int = Field(default=0, ge=0, le=999)
    # 🔑 (211) O que o cliente lê ao escolher o salão no app ("ao ar livre, aceita pet").
    observacao: str | None = Field(default=None, max_length=160)


class SalaoUpdate(BaseModel):
    nome: str | None = Field(default=None, min_length=1, max_length=60)
    ativo: bool | None = None
    ordem: int | None = Field(default=None, ge=0, le=999)
    # 🔑 Os dias em que o salão atende (ISO, 1 = segunda) e se o site o oferece
    # (migração 109). ⚠️ Nunca vazio: salão que não abre dia nenhum é salão
    # DESLIGADO, e para isso existe o `ativo`.
    dias_semana: list[int] | None = Field(default=None, min_length=1, max_length=7)
    aceita_site: bool | None = None
    observacao: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def _dias(self):
        if self.dias_semana is not None:
            if any(d < 1 or d > 7 for d in self.dias_semana):
                raise ValueError("Dia da semana vai de 1 (segunda) a 7 (domingo).")
            self.dias_semana = sorted(set(self.dias_semana))
        return self


# 🔑 **As características da mesa são uma lista FIXA** (migração 106): é o que a
# recepção filtra, e texto livre viraria três grafias para a mesma janela.
Caracteristica = Literal["JANELA", "SOFA", "ACESSIVEL", "CADEIRAO", "TOMADA", "COBERTA"]

# 🔑 **O formato e a posição são só DESENHO** (migração 108, a planta do salão):
# a disponibilidade não lê nenhum dos dois.
FormatoDaMesa = Literal["REDONDA", "QUADRADA", "RETANGULAR"]
# O mesmo teto do `ck_mesa_posicao`: mesa arrastada não some para fora da planta.
_POSICAO_MAXIMA = 4000


class MesaCreate(BaseModel):
    id_salao: int
    nome: str = Field(min_length=1, max_length=20)
    # ⚠️ **Dois números, e o máximo nunca é menor que o confortável.** `lugares`
    # é quem senta bem; `capacidade_max` é com a cadeira extra, e é o que a
    # alocação usa.
    lugares: int = Field(default=2, ge=1, le=40)
    capacidade_max: int | None = Field(default=None, ge=1, le=60)
    ativo: bool = True
    caracteristicas: list[Caracteristica] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def _capacidade(self):
        # Não informado, o máximo é o confortável: quem não tem cadeira extra
        # não precisa dizer nada.
        if self.capacidade_max is None:
            self.capacidade_max = self.lugares
        if self.capacidade_max < self.lugares:
            raise ValueError(
                "A capacidade máxima não pode ser menor que os lugares — seria dizer "
                "que a cadeira extra tira lugar.")
        return self


class MesasEmLote(BaseModel):
    """Montar um salão inteiro de uma vez.

    🔑 **Pedido do dono (14/09/2026)**, depois de ver a tela: montar um salão de
    doze mesas era clicar "+ mesa" doze vezes e renomear cada uma. O trabalho
    real do cadastro é esse, e ele acontece uma vez, no dia em que a casa entra
    no sistema — justamente quando ninguém tem paciência.
    """
    id_salao: int
    quantidade: int = Field(ge=1, le=50)
    lugares: int = Field(default=2, ge=1, le=40)
    capacidade_max: int | None = Field(default=None, ge=1, le=60)
    # Prefixo opcional para separar salões na numeração: "V" dá V01, V02…
    # ⚠️ O nome é único por LOJA, não por salão — sem prefixo, a segunda varanda
    # continua a numeração da casa em vez de recomeçar do 01.
    prefixo: str = Field(default="", max_length=6)

    @model_validator(mode="after")
    def _capacidade(self):
        if self.capacidade_max is None:
            self.capacidade_max = self.lugares
        if self.capacidade_max < self.lugares:
            raise ValueError("A capacidade máxima não pode ser menor que os lugares.")
        return self


class MesaUpdate(BaseModel):
    id_salao: int | None = None
    nome: str | None = Field(default=None, min_length=1, max_length=20)
    lugares: int | None = Field(default=None, ge=1, le=40)
    capacidade_max: int | None = Field(default=None, ge=1, le=60)
    ativo: bool | None = None
    caracteristicas: list[Caracteristica] | None = Field(default=None, max_length=6)
    formato: FormatoDaMesa | None = None


class ConjuntoCreate(BaseModel):
    """De 2 a 4 mesas que se juntam, com capacidade PRÓPRIA (migração 109).

    ⚠️ **Sem `capacidade`, vale a soma dos máximos.** A casa baixa quando sabe
    que na prática cabem menos — juntar duas de 4 nem sempre dá 8.
    """
    mesas: list[int] = Field(min_length=2, max_length=4)
    capacidade: int | None = Field(default=None, ge=1, le=99)

    @model_validator(mode="after")
    def _distintas(self):
        if len(set(self.mesas)) != len(self.mesas):
            raise ValueError("Uma mesa não se junta com ela mesma.")
        return self


class ConjuntoUpdate(BaseModel):
    capacidade: int = Field(ge=1, le=99)


class PosicaoDaMesa(BaseModel):
    id: int
    pos_x: int = Field(ge=0, le=_POSICAO_MAXIMA)
    pos_y: int = Field(ge=0, le=_POSICAO_MAXIMA)


class PlantaDoSalao(BaseModel):
    """Onde cada mesa está no desenho — a planta gravada de uma vez.

    🔑 **Arrastar é rascunho; quem grava é o "Salvar planta"**, com todas as
    mesas mexidas no mesmo corpo. Um PUT por mesa a cada soltar do mouse seria
    o "grava ao sair do campo" que a primeira entrega tirou da tela.
    """
    posicoes: list[PosicaoDaMesa] = Field(min_length=1, max_length=300)


class ConfiguracaoReservas(BaseModel):
    """A tela inteira num corpo só — ela grava tudo de uma vez."""
    aceita_online: bool = False
    confirmacao: Literal["AUTOMATICA", "MANUAL"] = "AUTOMATICA"
    teto_online: int = Field(default=8, ge=1, le=99)
    tolerancia_min: int = Field(default=15, ge=0, le=240)
    folga_min: int = Field(default=15, ge=0, le=240)
    passo_min: int = Field(default=30, ge=5, le=240)
    antecedencia_min_horas: int = Field(default=2, ge=0, le=720)
    antecedencia_max_dias: int = Field(default=30, ge=1, le=365)
    cadastro_completo: bool = True
    # 🔑 **Esta loja participa da fidelidade** (migração 091, pedido do dono,
    # 24/09/2026: *"na configuração do Portal do Cliente criar a flag se utiliza
    # Fidelidade"*). Ligada, o site mostra o cartão e o QR da mesa vale aqui.
    fidelidade_ligada: bool = False
    # 🔑 **Visíveis no site** (migração 144, pedido do dono, 30/10/2026): desmarcado, o site não
    # mostra o botão. ⚠️ Esconder não desliga: a agenda e o QR da mesa continuam valendo.
    reservas_no_site: bool = True
    fidelidade_no_site: bool = True
    # 🔑 **O texto da mensagem de WhatsApp, da CASA** (migração 081, pedido do
    # dono, 21/09/2026: *"em configurações da reserva, colocar o texto padrão
    # configurável para o whatsapp"*). Estava escrito no site, e texto de
    # cliente escrito em código só muda quando alguém publica.
    # ⚠️ **São DOIS**: quem clica em "Entre em contato" ainda não escolheu nada;
    # quem vem da reserva já tem dia, hora e quantas pessoas. Uma frase só nos
    # dois lugares ou perde o que o cliente já disse, ou manda "reservar para
    # {pessoas}" sem pessoas nenhuma.
    # ⚠️ Nulo é "usa o padrão da casa" — o site tem um de reserva; apagar o
    # campo não pode deixar a mensagem em branco.
    whatsapp_texto: str | None = Field(default=None, max_length=400)
    whatsapp_texto_reserva: str | None = Field(default=None, max_length=400)
    horarios: list[HorarioDia]
    permanencias: list[FaixaPermanencia] = []
    # 🔑 (210) As opções que o cliente escolhe. Vazio = sem pergunta, só as faixas (como antes).
    duracoes: list[OpcaoDuracao] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def _coerente(self):
        dias = [h.dia_semana for h in self.horarios]
        if sorted(dias) != [1, 2, 3, 4, 5, 6, 7]:
            # ⚠️ A semana inteira, sempre. Aceitar uma lista parcial deixaria o
            # dia que faltou com o valor antigo sem ninguém notar — e um dia
            # invisível na tela é um dia que a casa acha que configurou.
            raise ValueError("A semana precisa vir inteira, um registro por dia (1 a 7).")

        # 🔑 **Faixas de permanência não podem se sobrepor.** Sobrepondo, duas
        # respostas valeriam para a mesma hora e o cálculo pegaria a primeira —
        # ou seja, a mesa liberaria num horário que depende da ORDEM das linhas.
        # É o tipo de erro que não aparece na tela, só no salão.
        ordenadas = sorted(self.permanencias, key=lambda f: f.de)
        for anterior, atual in zip(ordenadas, ordenadas[1:]):
            if atual.de < anterior.ate:
                raise ValueError(
                    f'As faixas "{anterior.nome}" e "{atual.nome}" se sobrepõem. '
                    "Cada horário do dia só pode ter uma permanência.")

        if self.duracoes:
            if sum(1 for d in self.duracoes if d.padrao) > 1:
                raise ValueError("Só uma opção de tempo pode ser a padrão.")
            nomes = [d.nome.strip().lower() for d in self.duracoes]
            if len(set(nomes)) != len(nomes):
                raise ValueError("Duas opções de tempo com o mesmo nome: o cliente não saberia qual é qual.")
        return self


class TelefoneDoSite(BaseModel):
    """A primeira tela da reserva pelo site: só o telefone.

    🔑 **Pedido do dono (21/09/2026):** *"clica em Reserve sua Mesa, abre uma tela
    com o número do telefone; caso não tenha cadastrada, realiza o cadastro."*
    ⚠️ **Vai no CORPO, não na URL.** Telefone é dado pessoal, e dado pessoal em
    query string entra em log de servidor, em histórico de navegador e no
    `Referer` de qualquer coisa que a página carregar depois.
    """
    # ⚠️ **Sem `min_length` aqui, de propósito.** O Pydantic dispara ANTES do
    # serviço e devolve "String should have at least 8 characters" — em inglês,
    # falando de caracteres, para quem só digitou o telefone errado. Quem
    # explica é `telefone_valido`, que sabe dizer que falta o DDD.
    telefone: str = Field(max_length=30)


class ClienteDoSite(BaseModel):
    """Quem pergunta pelas próprias reservas: telefone e nome, no CORPO.

    ⚠️ Os dois pelo mesmo motivo de `TelefoneDoSite`: dado pessoal fora da URL.
    """
    telefone: str = Field(max_length=30)
    # 🔑 **Opcional desde 24/09/2026** (pedido do dono: *"não solicitar a
    # confirmação do nome, somente com o telefone já confirmamos os dados"*).
    # Quem já tem cadastro é reconhecido pelo telefone; o nome só é exigido
    # de quem é NOVO — e, se vier, ainda é conferido.
    nome: str | None = Field(default=None, min_length=2, max_length=120)


class CancelamentoDoSite(ClienteDoSite):
    """Qual das próprias reservas o cliente quer cancelar.

    ⚠️ **Por data e hora, não por id**: o site não recebe id interno (regra de
    `routers/publico.py`). Dentro das reservas de UM cliente, data e hora já
    dizem qual é.
    """
    data: date
    hora: time


class PerfilDoSite(BaseModel):
    """🔑 (15/12/2026, pedido do dono) "Meus dados" no app: completar o nome e ajustar a data de nascimento.

    ⚠️ Telefone no CORPO, como `TelefoneDoSite`. Os dois campos são opcionais — o que não vier não muda.
    """
    telefone: str = Field(max_length=30)
    nome: str | None = Field(default=None, max_length=120)
    nascimento: date | None = None


class IdentificacaoDoSite(BaseModel):
    """Quem é a pessoa, sem reserva junto — a porta do catálogo que exige cadastro.

    🔑 Os mesmos campos do cadastro de `ReservaDoSite`, e a mesma regra: quem
    decide o que é obrigatório é `clientes.identificar`, pela configuração da loja.
    """
    telefone: str = Field(max_length=30)
    # 🔑 **Opcional desde 24/09/2026** (pedido do dono: *"não solicitar a
    # confirmação do nome, somente com o telefone já confirmamos os dados"*).
    # Quem já tem cadastro é reconhecido pelo telefone; o nome só é exigido
    # de quem é NOVO — e, se vier, ainda é conferido.
    nome: str | None = Field(default=None, min_length=2, max_length=120)
    genero: Literal["FEMININO", "MASCULINO", "OUTRO", "NAO_INFORMADO"] | None = None
    cidade: str | None = Field(default=None, max_length=80)
    nascimento: date | None = None
    # 🔑 **O aceite do termo de consentimento** (migração 090, pedido do dono,
    # 24/09/2026). Exigido de quem é NOVO — quem cobra é o serviço, como gênero e
    # cidade: quem já tem cadastro é reconhecido pelo telefone e não vê o termo.
    aceite_termo: bool = False


class ReservaDoSite(BaseModel):
    """A reserva que o cliente marca sozinho, com o cadastro junto.

    🔑 **Uma requisição só, não três.** Cadastrar, conferir a mesa e gravar a
    reserva em chamadas separadas deixaria a porta aberta para o cadastro nascer
    e a reserva falhar logo depois — e a casa ficaria com fichas de gente que
    nunca reservou. Aqui tudo acontece na mesma transação.

    ⚠️ **`genero` e `cidade` são opcionais AQUI e obrigatórios lá dentro**, se a
    loja pedir cadastro completo e a pessoa for nova. A regra é da configuração
    da casa (`reserva_config.cadastro_completo`), não do modelo — um campo
    obrigatório no Pydantic valeria igual para a casa que só quer o nome.
    """
    # ⚠️ **Sem `min_length` aqui, de propósito.** O Pydantic dispara ANTES do
    # serviço e devolve "String should have at least 8 characters" — em inglês,
    # falando de caracteres, para quem só digitou o telefone errado. Quem
    # explica é `telefone_valido`, que sabe dizer que falta o DDD.
    telefone: str = Field(max_length=30)
    # 🔑 **Opcional desde 24/09/2026** (pedido do dono: *"não solicitar a
    # confirmação do nome, somente com o telefone já confirmamos os dados"*).
    # Quem já tem cadastro é reconhecido pelo telefone; o nome só é exigido
    # de quem é NOVO — e, se vier, ainda é conferido.
    nome: str | None = Field(default=None, min_length=2, max_length=120)
    genero: Literal["FEMININO", "MASCULINO", "OUTRO", "NAO_INFORMADO"] | None = None
    cidade: str | None = Field(default=None, max_length=80)
    # 🔑 Migração 086 (pedido do dono, 24/09/2026). Obrigatória para quem é NOVO
    # quando a casa pede cadastro completo — quem exige é o serviço, pelo mesmo
    # motivo de gênero e cidade.
    nascimento: date | None = None
    # 🔑 **O aceite do termo de consentimento** (migração 090, pedido do dono,
    # 24/09/2026). Exigido de quem é NOVO — quem cobra é o serviço, como gênero e
    # cidade: quem já tem cadastro é reconhecido pelo telefone e não vê o termo.
    aceite_termo: bool = False
    data: date
    hora: time
    pessoas: int = Field(ge=1, le=99)
    observacao_cliente: str | None = Field(default=None, max_length=500)
    # 🔑 (210) "Quanto tempo vocês vão ficar" — opcional: sem ela, a padrão.
    id_duracao: int | None = None
    # 🔑 (211) Preferência de salão — opcional.
    id_salao: int | None = None
    # 🔑 1.5.02 (protótipo do app, 17/12/2026): "É uma ocasião especial?" — o mesmo `objetivo` que o balcão já grava
    # e a agenda já mostra. Opcional.
    objetivo: str | None = Field(default=None, max_length=40)


class AppDeReservas(BaseModel):
    """187 (05/12/2026): a configuração do app de reservas (o site) — ver `services/site_config.py`."""
    titulo_reserva: str | None = Field(default=None, max_length=40)
    subtitulo_reserva: str | None = Field(default=None, max_length=80)
    titulo_contato: str | None = Field(default=None, max_length=40)
    subtitulo_contato: str | None = Field(default=None, max_length=80)
    texto_avaliacao: str | None = Field(default=None, max_length=60)
    aviso_inicio: str | None = Field(default=None, max_length=280)
    mostrar_catalogos: bool | None = None
    mostrar_vales: bool | None = None
    mostrar_contato: bool | None = None
    mostrar_avaliacao: bool | None = None
    mostrar_wifi: bool | None = None
    mostrar_horarios: bool | None = None
    # 190: as cores do app (#RRGGBB; vazio = a de antes). A imagem do topo tem rota própria (envio de arquivo).
    cor_topo: str | None = Field(default=None, max_length=7)
    cor_principal: str | None = Field(default=None, max_length=7)
    cor_fundo: str | None = Field(default=None, max_length=7)


# ---------------------------------------------------------------- 192: métricas do app

class EventoDoApp(BaseModel):
    """Um evento do site do cliente. ⚠️ Sem dado pessoal: `alvo` é a tela, a seção, o prato ou o link."""

    tipo: Literal["visita", "tela", "catalogo", "secao", "prato", "clique",
                  "reserva_feita", "pedido_feito", "vale_comprado", "checkin", "cadastro"]
    alvo: str | None = Field(None, max_length=80)
    catalogo: int | None = Field(None, ge=1)
    # Só na visita:
    origem: str | None = Field(None, max_length=24, pattern=r"^[a-z-]+$")
    referencia: str | None = Field(None, max_length=120)
    novo: bool | None = None
    idioma: str | None = Field(None, pattern="^(pt|en|de)$")
    instalado: bool | None = None
    idade_ms: int | None = Field(None, ge=0)


class LoteDoApp(BaseModel):
    """O que o site manda em lote (`fetch keepalive` com `text/plain`, ver a rota)."""

    visitante: UUID
    sessao: UUID
    eventos: list[EventoDoApp] = Field(min_length=1, max_length=200)
    # 🔑 195: o telefone de quem se identificou nesta aba. Só serve para LIGAR o visitante ao cliente (com o termo
    # aceito na versão do histórico); não é gravado nos eventos.
    cliente: str | None = Field(default=None, max_length=20)


class NascimentoDoCliente(BaseModel):
    """🔑 (14/12/2026, pedido do dono: "permitir ajustar a data de nascimento do cliente") A correção feita pela
    casa na ficha. Nula apaga (o cliente não quis informar). Futuro ou antes de 1900 é recusado, como no site."""
    nascimento: date | None = None
