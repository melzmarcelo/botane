"""A configuração do app de reservas (o site do cliente), loja por loja — migração 187, 05/12/2026.

🔑 Pedido do dono: *"faz o app de reserva configurável pelo cliente por dentro do sistema"*. Portal de Clientes ▸ App de
reservas. O que já tinha lugar continua onde estava (e a tela aponta para lá): mostrar Reservas e Fidelidade
(Reservas ▸ Configuração), cores, fonte e logo (Cardápio Vivo ▸ Aparência), links de avaliação/mapa e Wi-Fi (cadastro da
loja), textos do WhatsApp (Reservas ▸ Configuração). Aqui: os TEXTOS das faixas do início, um AVISO no topo e o que
mais aparece ou não.

⚠️ Os padrões são os textos de antes: loja sem configuração vê o site igual. Texto vazio = o padrão (que o site traduz;
o texto próprio vai como a casa escreveu).
"""

import json

from fastapi import HTTPException

PADRAO: dict = {
    "titulo_reserva": "Reserve sua Mesa",
    "subtitulo_reserva": "Escolha o dia, o horário e quantas pessoas",
    "titulo_contato": "Fale com a gente",
    "subtitulo_contato": "WhatsApp, endereço e horários",
    "texto_avaliacao": "Avalie a gente no Google",
    "aviso_inicio": "",
    "mostrar_catalogos": True,
    "mostrar_vales": True,
    "mostrar_contato": True,
    "mostrar_avaliacao": True,
    "mostrar_wifi": True,
    "mostrar_horarios": True,
}
LIMITES = {"titulo_reserva": 40, "subtitulo_reserva": 80, "titulo_contato": 40, "subtitulo_contato": 80,
           "texto_avaliacao": 60, "aviso_inicio": 280}


def ler(cur, id_unidade: int) -> dict:
    cur.execute("SELECT config FROM site_config WHERE id_unidade = %s", (id_unidade,))
    r = cur.fetchone()
    gravado = dict((r or {}).get("config") or {})
    saida = {}
    for k, padrao in PADRAO.items():
        v = gravado.get(k)
        if isinstance(padrao, bool):
            saida[k] = padrao if v is None else bool(v)
        else:
            saida[k] = (str(v).strip() if v is not None else "") or padrao
    return saida


def salvar(cur, id_unidade: int, dados: dict, id_usuario: int) -> dict:
    limpo: dict = {}
    for k, padrao in PADRAO.items():
        if k not in dados:
            continue
        v = dados[k]
        if isinstance(padrao, bool):
            limpo[k] = bool(v)
            continue
        t = " ".join(str(v or "").split())
        if len(t) > LIMITES[k]:
            raise HTTPException(status_code=422, detail=f"Texto longo demais ({len(t)} de {LIMITES[k]} caracteres).")
        # Igual ao padrão = não grava (o site traduz o padrão; o texto próprio, não).
        if t and t != padrao:
            limpo[k] = t
    cur.execute(
        """INSERT INTO site_config (id_unidade, config, atualizado_por) VALUES (%s, %s, %s)
           ON CONFLICT (id_unidade) DO UPDATE SET config = EXCLUDED.config, atualizado_em = now(),
                                                  atualizado_por = EXCLUDED.atualizado_por""",
        (id_unidade, json.dumps(limpo, ensure_ascii=False), id_usuario))
    return ler(cur, id_unidade)


def publico(cur, id_unidade: int) -> dict:
    """O que o site recebe: a configuração, e quais textos são os PADRÕES (que ele pode traduzir)."""
    c = ler(cur, id_unidade)
    c["padroes"] = [k for k, v in PADRAO.items() if isinstance(v, str) and c[k] == v]
    return c
