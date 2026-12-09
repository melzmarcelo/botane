"""O site do cliente que vai ao ar é a CÓPIA em `web/public/portal/index.html`, não `site/index.html`.

🔴 09/12/2026: a 1.3.65 (cartão do vale físico ou online) mudou só `site/index.html`. A cópia ficou na versão de 07/12,
o app dos clientes seguiu sem a escolha do cartão, e o vale 8 foi pedido sem ela — e ninguém percebeu, porque o
`verificar-vales-site` roda contra `site/` (porta 3200). Esta suíte trava a bateria quando as duas divergem.
Não precisa da API nem do banco.
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
fonte = (RAIZ / "site" / "index.html").read_bytes().replace(b"\r\n", b"\n")
copia = (RAIZ / "web" / "public" / "portal" / "index.html").read_bytes().replace(b"\r\n", b"\n")
if fonte == copia:
    print("  ok   web/public/portal/index.html é igual a site/index.html")
    print("\n1 passaram, 0 falharam")
    sys.exit(0)
print("  FALHA web/public/portal/index.html difere de site/index.html — copie o site para a pasta servida:")
print("        Copy-Item site/index.html web/public/portal/index.html")
print("\n0 passaram, 1 falharam")
sys.exit(1)
