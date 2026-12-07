"""Gera `db_scripts/197_cidades_e_bairros.sql` a partir dos arquivos do IBGE desta pasta (07/12/2026).

- `municipios.json` — `servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado` (5.571 municípios)
- `bairros_basico.zip` — Censo 2022, `Agregados_por_bairros_basico_BR_20260520.zip` (17.576 bairros oficiais)

🔑 Todas as cidades do Brasil; bairros só de SC (onde a casa entrega) — para outros estados, mude `UFS_COM_BAIRROS` e
gere de novo (a migração é idempotente: ON CONFLICT DO NOTHING).

    python -I gerar_197.py        (desta pasta)
"""

import csv
import io
import json
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DESTINO = AQUI.parent.parent / "db_scripts" / "197_cidades_e_bairros.sql"
UFS_COM_BAIRROS = {"42"}  # SC


def q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def nome_do_bairro(s: str) -> str:
    s = " ".join(s.split())
    # O IBGE escreve "da Glória", "do Salto": na lista do app a primeira letra vem maiúscula.
    return s[:1].upper() + s[1:]


def main() -> None:
    municipios = json.loads((AQUI / "municipios.json").read_text(encoding="utf-8"))
    cidades = sorted({(int(m["municipio-id"]), m["municipio-nome"], m["UF-sigla"]) for m in municipios})
    z = zipfile.ZipFile(AQUI / "bairros_basico.zip")
    texto = z.read("Agregados_por_bairros_basico_BR.csv").decode("latin-1")
    bairros = []
    vistos = set()
    for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
        if r["CD_UF"] not in UFS_COM_BAIRROS or not r["NM_BAIRRO"].strip():
            continue
        nome = nome_do_bairro(r["NM_BAIRRO"])
        chave = (int(r["CD_MUN"]), nome.lower())
        if chave in vistos:
            continue
        vistos.add(chave)
        bairros.append((int(r["CD_MUN"]), nome, int(r["CD_BAIRRO"])))
    bairros.sort()

    partes = [CABECALHO]
    for i in range(0, len(cidades), 500):
        bloco = cidades[i:i + 500]
        partes.append("INSERT INTO cidades (id, nome, uf) VALUES\n" + ",\n".join(
            f"({c[0]}, {q(c[1])}, {q(c[2])})" for c in bloco) + "\nON CONFLICT (id) DO NOTHING;\n")
    for i in range(0, len(bairros), 500):
        bloco = bairros[i:i + 500]
        partes.append("INSERT INTO bairros (id_cidade, nome, origem, id_ibge) VALUES\n" + ",\n".join(
            f"({b[0]}, {q(b[1])}, 'IBGE', {b[2]})" for b in bloco)
            + "\nON CONFLICT (id_cidade, busca_norm(nome)) DO NOTHING;\n")
    partes.append(RODAPE)
    DESTINO.write_text("\n".join(partes), encoding="utf-8", newline="\n")
    print(f"{DESTINO.name}: {len(cidades)} cidades, {len(bairros)} bairros")


CABECALHO = """-- 197 — Cidades e bairros OFICIAIS (pedido do dono, 07/12/2026): "no cadastro de pessoas está livre para colocar
-- qualquer cidade, podemos fazer uma busca fixa" e, na taxa de entrega, "caso eu selecione Blumenau, me lista os bairros".
--
-- 🔑 GERADO por `api/dados/ibge/gerar_197.py` (não editar à mão). Fontes: municípios da API de localidades do IBGE e
-- bairros do Censo 2022 (o arquivo "Agregados por bairros"; a API de localidades vai só até distritos — Blumenau tem
-- 3 distritos e 35 bairros). Todas as cidades do Brasil; bairros só de SC, onde a casa entrega.
-- 🔑 `bairros.origem`: IBGE (oficial), CASA (cadastrado na tabela de entrega) ou CEP (veio do ViaCEP num endereço).
-- ⚠️ A busca é por `busca_norm(nome)` (169): sem acento e sem caixa, a mesma regra do resto do sistema.
-- Ao fim, as cidades dos clientes (texto livre até aqui) são ligadas à lista — "blumenau" vira "Blumenau" com o
-- `id_cidade`; o que não bate fica como estava (sem `id_cidade`), para alguém corrigir.
-- Idempotente.

CREATE TABLE IF NOT EXISTS cidades (
    id    integer PRIMARY KEY,            -- o código do IBGE
    nome  varchar(80) NOT NULL,
    uf    char(2) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_cidade_busca ON cidades (busca_norm(nome));

CREATE TABLE IF NOT EXISTS bairros (
    id        serial PRIMARY KEY,
    id_cidade integer NOT NULL REFERENCES cidades(id),
    nome      varchar(100) NOT NULL,
    origem    varchar(8) NOT NULL DEFAULT 'IBGE',
    id_ibge   bigint,
    criado_em timestamptz NOT NULL DEFAULT now()
);
DO $$ BEGIN
    ALTER TABLE bairros ADD CONSTRAINT ck_bairro_origem CHECK (origem IN ('IBGE', 'CASA', 'CEP'));
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
CREATE UNIQUE INDEX IF NOT EXISTS ux_bairro_da_cidade ON bairros (id_cidade, busca_norm(nome));

ALTER TABLE reserva_clientes ADD COLUMN IF NOT EXISTS id_cidade integer REFERENCES cidades(id);
"""

RODAPE = """
-- As cidades que os clientes digitaram, ligadas à lista. "Blumenau/SC", "Blumenau - SC" e "blumenau" são a mesma.
-- Nome repetido em dois estados: fica o de SC (a casa é de SC); sem SC, o de menor código.
WITH alvo AS (
    SELECT c.id AS id_cliente,
           (SELECT ci.id FROM cidades ci
             WHERE busca_norm(ci.nome) = busca_norm(btrim(regexp_replace(c.cidade, '\\s*[-/,]\\s*[A-Za-z]{2}\\s*$', '')))
             ORDER BY (ci.uf = 'SC') DESC, ci.id LIMIT 1) AS id_cidade
      FROM reserva_clientes c
     WHERE c.id_cidade IS NULL AND nullif(btrim(c.cidade), '') IS NOT NULL
)
UPDATE reserva_clientes c
   SET id_cidade = a.id_cidade, cidade = ci.nome
  FROM alvo a JOIN cidades ci ON ci.id = a.id_cidade
 WHERE c.id = a.id_cliente;
"""

if __name__ == "__main__":
    main()
