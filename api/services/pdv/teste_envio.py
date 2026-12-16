"""Teste REAL da criação de produto no PDV (passo 5 do preparo do envio, 15/12/2026, autorizado pelo dono).

🔑 Até aqui o envio só tinha sido testado contra simulação, e duas coisas só se descobrem gravando: se o PDV aceita o
corpo do produto como o Botané monta, e se `tabelapreco/save` cria a linha com os impostos do perfil (ou se o PDV já
cria uma linha sozinho ao cadastrar o produto).

⚠️ O que este teste faz no PDV da casa, e só isto:
1. `produtos/save` com o corpo que o envio montaria para o produto escolhido, mas com o nome "TESTE BOTANE – NÃO
   VENDER", **`status: false` desde o início** e **sem `codRefExterna`** (o item de teste não reivindica o produto
   real: a fila não o confunde com nada).
2. A linha da tabela de preço da filial com o preço e os impostos do perfil (ou, se o PDV já criou uma, ela é
   completada com o perfil).
3. Relê os dois e compara campo a campo com o que foi mandado.
Nada é gravado no produto daqui (nem o código do PDV); o resultado fica na auditoria. "Excluir" no PDV é desativar,
então o item de teste fica lá, inativo, para sempre — foi o combinado.
"""
from __future__ import annotations

from services.pdv import envio
from services.pdv.cliente import ErroPdv

NOME_TESTE = "TESTE BOTANE - NAO VENDER"


def _compara(mandado: dict, lido: dict | None) -> list[dict]:
    saida = []
    for k, v in mandado.items():
        if k == "codigo":
            continue
        achado = None if lido is None else next((lido[c] for c in lido if c.lower() == k.lower()), "(ausente)")
        igual = str(v).strip().lower() == str(achado).strip().lower() if not isinstance(v, dict) else (
            isinstance(achado, dict) and all(str(achado.get(a)) == str(b) for a, b in v.items()))
        saida.append({"campo": k, "mandado": v, "gravado": achado, "igual": igual})
    return saida


def rodar(cur, cliente, filial: int, id_produto: int, id_unidade: int) -> dict:
    linha = envio.linha_do_produto(cur, id_produto, id_unidade)
    if not linha:
        raise LookupError("Produto não encontrado.")
    from services.pdv import preparo
    impedimento = preparo.impedimento_para_criar(linha)
    if impedimento:
        raise ValueError(impedimento)
    corpo = envio.corpo_do_produto(linha)
    corpo.pop("codRefExterna", None)
    corpo.pop("codGrupoExterno", None)
    corpo.pop("codigoEAN", None)        # o EAN é do produto real; repetido, o PDV acharia dois itens no leitor
    corpo.update({"codigo": 0, "descricaoCupom": NOME_TESTE, "descricaoDetalhada": NOME_TESTE,
                  "descrTabletQrCodeMesa": NOME_TESTE, "status": False})
    try:
        corpo["codigoVenda"] = envio.proximo_codigo_venda(cliente)   # único na conta; sem ele o PDV usa o 0 e recusa
    except ErroPdv as e:
        return {"ok": False, "codigo_pdv": None, "produto_base": linha["nome"], "corpo": corpo,
                "etapas": [{"etapa": "ler o próximo código de venda", "ok": False, "resposta": str(e)}],
                "message": f"Não deu para ler os códigos de venda do PDV: {e}. Nada foi criado lá."}
    perfil = envio.perfil_da_linha(linha)
    preco = float(linha.get("preco_venda") or 0)

    etapas: list[dict] = []
    try:
        resposta = cliente.enviar("POST", "/produtos/save", corpo)
    except ErroPdv as e:
        # ⚠️ A recusa é o RESULTADO do teste (o que o PDV não aceita no corpo), não um erro da rota: volta com o
        # corpo mandado e vai para a auditoria. Como 502 ela era engolida pelo gateway (ver main._http_erro).
        etapas.append({"etapa": "produtos/save", "ok": False, "resposta": str(e)})
        return {"ok": False, "codigo_pdv": None, "produto_base": linha["nome"], "etapas": etapas, "corpo": corpo,
                "message": f"O PDV recusou criar o produto: {e}. Nada foi criado lá."}
    codigo = str((resposta if isinstance(resposta, dict) else {}).get("id") or "")
    etapas.append({"etapa": "produtos/save", "ok": bool(codigo), "resposta": resposta})
    if not codigo:
        return {"ok": False, "codigo_pdv": None, "etapas": etapas, "corpo": corpo,
                "message": "O PDV não devolveu o código do produto criado."}

    # O PDV criou uma linha de preço sozinho?
    try:
        tabela = cliente.get(f"/tabelapreco/get/{filial}") or []
    except ErroPdv as e:
        tabela = []
        etapas.append({"etapa": "ler a tabela de preço", "ok": False, "resposta": str(e)})
    auto = next((l for l in tabela if str(l.get("codProduto")) == codigo), None)
    etapas.append({"etapa": "linha de preço automática", "ok": True,
                   "resposta": auto if auto else "não — o PDV não cria a linha sozinho"})
    preco_mandado = {"codProduto": int(codigo), "codFilial": int(filial), "valor": preco, **(perfil or {})}
    try:
        if auto:
            r = cliente.enviar("PUT", "/tabelapreco/update", {**auto, **preco_mandado})
            etapas.append({"etapa": "tabelapreco/update (completar a automática)", "ok": True, "resposta": r})
        else:
            r = envio.enviar_preco(cliente, filial, codigo, preco, perfil)
            etapas.append({"etapa": "tabelapreco/save", "ok": True, "resposta": r})
    except ErroPdv as e:
        etapas.append({"etapa": "linha de preço", "ok": False, "resposta": str(e)})

    # Relê o que ficou gravado.
    try:
        produtos = cliente.get("/produtos/get") or []
        tabela = cliente.get(f"/tabelapreco/get/{filial}") or []
    except ErroPdv as e:
        # O item JÁ existe lá: devolver o código é o que importa (sem ele, ninguém acha o item de teste).
        etapas.append({"etapa": "reler", "ok": False, "resposta": str(e)})
        return {"ok": False, "codigo_pdv": codigo, "produto_base": linha["nome"], "etapas": etapas, "corpo": corpo,
                "message": f"Item de teste {codigo} criado no PDV, mas a releitura falhou: {e}."}
    lido = next((p for p in produtos if str(p.get("codigo")) == codigo), None)
    lido_preco = next((l for l in tabela if str(l.get("codProduto")) == codigo), None)
    cmp_prod = _compara(corpo, lido)
    cmp_preco = _compara({k: v for k, v in preco_mandado.items() if k not in ("codProduto",)}, lido_preco)
    diferentes = [c for c in cmp_prod + cmp_preco if not c["igual"]]
    return {"ok": all(e["ok"] for e in etapas) and lido is not None and lido_preco is not None,
            "codigo_pdv": codigo, "produto_base": linha["nome"], "etapas": etapas, "corpo": corpo,
            "produto": cmp_prod, "preco": cmp_preco, "diferentes": diferentes,
            "inativo_la": bool(lido) and not lido.get("status"),
            "message": (f"Item de teste {codigo} criado no PDV (inativo). "
                        f"{len(diferentes)} campo(s) diferente(s) do que foi mandado.")}
