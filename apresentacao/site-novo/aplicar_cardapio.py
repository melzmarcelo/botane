"""Aplicou, em 30/11/2026, o layout do cardápio na estrutura do LeadsFood (pedido do dono).

Fica como registro do que mudou no `site/index.html`, como o `aplicar.py` vizinho. ⚠️ NÃO roda
de novo: cada troca exige achar o trecho antigo exatamente uma vez, e para se não achar.
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SITE = RAIZ / "site" / "index.html"
COPIA = RAIZ / "web" / "public" / "portal" / "index.html"

bruto = SITE.read_bytes().decode("utf-8")
crlf = "\r\n" in bruto
s = bruto.replace("\r\n", "\n")


def trocar(velho: str, novo: str) -> None:
    global s
    assert s.count(velho) == 1, (s.count(velho), velho[:120])
    s = s.replace(velho, novo)


def trecho(de: str, ate: str, novo: str) -> None:
    """Troca de `de` (inclusive) até `ate` (exclusive)."""
    global s
    assert s.count(de) == 1, (s.count(de), de[:120])
    i = s.index(de)
    j = s.index(ate, i)
    s = s[:i] + novo + s[j:]


# ---------------------------------------------------------------- CSS
# O desenho antigo das seções, da tira e do prato sai inteiro: o novo está no bloco do layout.
trecho("/* A categoria, como no primeiro print: título, descrição e uma foto grande com\n",
       "/* 🔑 30/10/2026: destaque, esgotado,", "")
trecho(".secao { background: var(--superficie); border-radius: 22px; padding: 16px; gap: 8px; }\n",
       ".pilulas {\n", r"""/* 🔑 **A estrutura do LeadsFood, nas cores da casa** (pedido do dono, 30/11/2026: "deixar o
   layout parecido" com o cardápio que este substitui). Perguntado, escolheu as cores da casa.
   ⚠️ Texto sobre foto é sempre claro sobre o véu escuro, nos dois temas: quem garante a leitura
   é o véu, e não a foto que a casa subir. */
:root { --topo-fixo: 0px; }
body:has(.faixa-previa) { --topo-fixo: 34px; }
.so-leitor {
  position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
}
.heroi {
  position: relative; overflow: hidden; margin: -18px -18px 0; padding: 16px 18px 22px;
  background: var(--erva); color: #fff; display: flex; flex-direction: column;
  justify-content: space-between; gap: 24px; min-height: 290px;
}
.heroi > img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.heroi.com-foto::after {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(rgba(14, 22, 17, .4), rgba(14, 22, 17, .45) 35%, rgba(14, 22, 17, .88));
}
.heroi > .topo-cardapio, .heroi > .heroi-texto { position: relative; z-index: 1; }
.heroi-texto { display: flex; flex-direction: column; gap: 6px; }
.heroi-texto.centro { align-items: center; text-align: center; }
.heroi-texto .marca { width: 88px; height: 88px; margin-bottom: 8px; }
.heroi-rotulo {
  margin: 0; font: 600 12px/1.3 var(--sans); letter-spacing: .2em; text-transform: uppercase;
  color: rgba(255, 255, 255, .88);
}
.corpo .heroi h2 { color: #fff; font-size: 30px; overflow-wrap: anywhere; }
.heroi .sub-tela { color: rgba(255, 255, 255, .92); }
.heroi .contato-catalogo { align-self: flex-start; margin-top: 8px; }
.heroi .topo-cardapio .contato-catalogo { margin-top: 0; align-self: center; }
/* A seção: a capa passa POR BAIXO da barra fixa. */
#heroi-secao { min-height: 230px; margin-top: -78px; padding-top: 84px; justify-content: flex-end; }

/* Cada seção é um cartão inteiro de foto, com o número, o nome e a seta. */
.secao {
  position: relative; overflow: hidden; border-radius: 22px; min-height: 210px; padding: 16px;
  background: var(--erva); color: #fff; cursor: pointer;
  display: flex; align-items: flex-end; justify-content: space-between; gap: 14px;
}
.secao > img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.secao.com-foto::after {
  content: ""; position: absolute; inset: 0;
  background: linear-gradient(rgba(14, 22, 17, .4), rgba(14, 22, 17, .15) 35%, rgba(14, 22, 17, .86));
}
/* Sem foto, o cartão fica mais baixo: verde liso em 210px seria espaço vazio. */
.secao:not(.com-foto) { min-height: 132px; }
.secao .numero {
  position: absolute; z-index: 1; top: 16px; left: 16px;
  font: 700 12.5px/1 var(--sans); letter-spacing: .12em; font-variant-numeric: tabular-nums;
}
.secao .texto { position: relative; z-index: 1; min-width: 0; padding-top: 24px; }
.secao h3 { margin: 0; color: #fff; font: 600 22px/1.2 var(--serif); overflow-wrap: anywhere; }
.secao p { margin: 5px 0 0; font-size: 13.5px; line-height: 1.4; color: rgba(255, 255, 255, .92); }
.secao .acessar {
  position: relative; z-index: 1; flex: none; width: 44px; height: 44px; border-radius: 50%;
  display: grid; place-items: center; cursor: pointer; color: #fff;
  background: rgba(14, 22, 17, .45); border: 1px solid rgba(255, 255, 255, .6);
}
.acessar svg, .barra-secao svg, .subir svg {
  width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 2;
  stroke-linecap: round; stroke-linejoin: round;
}

/* A barra da seção: voltar, busca e as três visualizações. Fixa; passou da capa, ganha fundo
   e mostra embaixo as partes da seção. ⚠️ As partes são ABSOLUTAS: se ocupassem altura, a
   página daria um pulo no instante em que a barra muda. */
.barra-secao {
  position: sticky; top: var(--topo-fixo); z-index: 6; margin: -18px -18px 0; padding: 10px 18px;
  min-height: 64px; display: flex; align-items: center; gap: 8px;
}
.barra-secao.solida { background: var(--papel); border-bottom: 1px solid var(--linha); }
.barra-secao .voltar { align-self: center; flex: none; }
.barra-secao .espaco { flex: 1; }
.redondo {
  flex: none; width: 40px; height: 40px; border: 0; border-radius: 50%; cursor: pointer;
  display: grid; place-items: center; background: var(--superficie); color: var(--tinta);
}
.visoes { flex: none; display: flex; padding: 3px; border-radius: 999px; background: var(--superficie); }
.visoes button {
  width: 34px; height: 34px; border: 0; border-radius: 50%; cursor: pointer; padding: 0;
  display: grid; place-items: center; background: none; color: var(--tinta-suave);
}
.visoes button[aria-pressed="true"] { background: var(--erva); color: #fff; }
.barra-secao input {
  flex: 1; min-width: 0; height: 42px; padding: 0 16px; border-radius: 999px;
  /* ⚠️ 16px: abaixo disso o iPhone dá zoom na página ao tocar no campo. */
  border: 1px solid var(--linha-forte); background: var(--superficie); color: var(--tinta); font: 500 16px/1 var(--sans);
}
.barra-secao input:focus-visible { outline: 2px solid var(--erva-texto); outline-offset: 1px; }
.barra-secao:not(.procurando) .so-na-busca, .barra-secao.procurando .fora-da-busca { display: none; }
.barra-secao .pilulas.fixas {
  position: absolute; left: 0; right: 0; top: 100%; margin: 0; padding: 8px 18px;
  border-bottom: 1px solid var(--linha); display: none;
}
.barra-secao.solida:not(.procurando) .pilulas.fixas:not(:empty) { display: flex; }
.pilulas.fixas img { width: 28px; height: 28px; margin: 0 8px 0 -10px; border-radius: 50%; object-fit: cover; }
[data-tela="secao"].buscando #corpo-secao { display: none; }
#corpo-secao { display: flex; flex-direction: column; gap: 14px; }

""")
trocar("""  position: sticky; top: 0; z-index: 4; background: var(--papel);
  scrollbar-width: none; overscroll-behavior-x: contain;
""", """  background: var(--papel);
  scrollbar-width: none; overscroll-behavior-x: contain;
""")
trocar("""  flex: none; height: 40px; padding: 0 16px; border-radius: 999px; border: 0;
  background: var(--superficie); color: var(--tinta-suave); font: 700 14px/1 var(--sans); cursor: pointer;
""", """  flex: none; height: 40px; padding: 0 16px; border-radius: 999px; border: 0;
  display: inline-flex; align-items: center;
  background: var(--superficie); color: var(--tinta-suave); font: 700 14px/1 var(--sans); cursor: pointer;
""")
trecho(".tira .bolha { border-color: var(--linha); }\n", ".pedir .adicionar {\n", r"""
/* As partes da seção, em círculos; a que está na tela ganha o anel da casa. */
.tira {
  display: flex; gap: 12px; overflow-x: auto; margin: 0 -18px; padding: 4px 18px 6px;
  /* ⚠️ `contain`: chegar ao fim da tira com o dedo não pode arrastar a página. */
  overscroll-behavior-x: contain; scrollbar-width: none;
}
.tira::-webkit-scrollbar { display: none; }
.tira button {
  flex: none; width: 80px; background: none; border: 0; padding: 0; cursor: pointer;
  color: var(--tinta-suave); font: 500 12.5px/1.25 var(--sans);
  display: flex; flex-direction: column; align-items: center; gap: 7px;
}
.tira .bolha {
  width: 76px; height: 76px; padding: 3px; border-radius: 50%; border: 3px solid var(--linha);
}
.tira .bolha img, .tira .bolha i {
  display: block; width: 100%; height: 100%; border-radius: 50%; object-fit: cover; background: var(--erva-clara);
}
.tira button[aria-current="true"] { color: var(--tinta); font-weight: 700; }
.tira button[aria-current="true"] .bolha { border-color: var(--erva-texto); }
/* Nenhuma parte com foto: nomes em pílulas, e não uma fila de círculos vazios. */
.tira.sem-fotos { gap: 8px; }
.tira.sem-fotos button {
  width: auto; min-height: 40px; padding: 0 16px; justify-content: center;
  border: 1px solid var(--linha-forte); border-radius: 999px; font-size: 14px;
}
.tira.sem-fotos button[aria-current="true"] { border-color: var(--erva-texto); color: var(--erva-texto); }

/* ---- os pratos, nas três visualizações ---- */
#pratos, .grupo, #resultado-busca { display: flex; flex-direction: column; }
#pratos .cartao-site { margin: 14px 0; }
.grupo { margin-top: 14px; scroll-margin-top: calc(130px + var(--topo-fixo)); }
.rot-grupo {
  display: flex; align-items: center; gap: 10px; margin: 0; padding: 10px 0;
  font: 700 16px/1.25 var(--sans); color: var(--tinta);
}
/* O texto da parte ("a partir das 11:00"): com as seções reagrupadas, é aqui que ele aparece. */
.texto-grupo { margin: 0; padding-bottom: 10px; font-size: 14px; line-height: 1.5; color: var(--tinta-suave); white-space: pre-line; }
.rot-grupo img { width: 34px; height: 34px; border-radius: 50%; object-fit: cover; flex: none; }
.prato {
  position: relative; display: grid; grid-template-columns: minmax(0, 1fr);
  grid-template-areas: "f" "l" "d" "p"; padding: 16px 0; border-bottom: 1px solid var(--linha);
  scroll-margin-top: calc(130px + var(--topo-fixo));
}
.prato .linha1 {
  grid-area: l; display: flex; align-items: flex-start; justify-content: space-between; gap: 14px;
}
/* ⚠️ O nome sai como a casa cadastrou: "title case" automático erra em português. */
.prato .nome { font: 700 17px/1.35 var(--sans); color: var(--tinta); min-width: 0; overflow-wrap: anywhere; }
.prato .preco, .prato-aberto .preco {
  flex: none; padding: 6px 12px; border-radius: 999px; white-space: nowrap;
  background: var(--erva-clara); color: var(--erva-texto);
  font: 700 14.5px/1.2 var(--sans); font-variant-numeric: tabular-nums;
}
.prato .desc { grid-area: d; margin: 6px 0 0; font-size: 14px; line-height: 1.5; color: var(--tinta-suave); white-space: pre-line; }
.prato .foto {
  grid-area: f; display: block; width: auto; padding: 0; border: 0; cursor: pointer; overflow: hidden;
  background: var(--superficie-2); margin: -16px -18px 14px; aspect-ratio: 4 / 3;
}
.prato .foto img { width: 100%; height: 100%; object-fit: cover; display: block; }
.prato .pedir, .prato .esgotado { grid-area: p; justify-self: start; align-self: start; }
.prato .pedir { justify-content: flex-start; margin-top: 10px; }
/* O toque no quadro inteiro só existe na grade; nas outras, a foto já abre o prato. */
.prato .abrir-prato { display: none; }

[data-ver="lista"] .prato:has(.foto) {
  grid-template-columns: 116px minmax(0, 1fr); grid-template-rows: auto auto 1fr;
  grid-template-areas: "f l" "f d" "f p"; column-gap: 14px;
}
[data-ver="lista"] .prato .foto { margin: 0; width: 116px; height: 116px; aspect-ratio: auto; border-radius: 16px; align-self: start; }
[data-ver="lista"] .prato .nome { font-size: 15.5px; }
[data-ver="lista"] .prato .desc { font-size: 13px; }

[data-ver="grade"] :is(#pratos, .grupo) {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px;
}
[data-ver="grade"] :is(#pratos, .grupo) > :not(.prato) { grid-column: 1 / -1; }
[data-ver="grade"] .prato {
  display: block; padding: 0; border: 0; border-radius: 10px; overflow: hidden; aspect-ratio: 1;
  background: var(--superficie);
}
[data-ver="grade"] .prato .foto { margin: 0; height: 100%; aspect-ratio: auto; }
[data-ver="grade"] .prato:has(.foto) .linha1,
[data-ver="grade"] .prato :is(.desc, .pedir) { display: none; }
/* ⚠️ Sem foto, o quadro mostra o nome e o preço. O LeadsFood some com o item; aqui, com a
   maioria dos pratos ainda sem foto, sumir esconderia quase o cardápio inteiro. */
[data-ver="grade"] .prato .linha1 {
  height: 100%; flex-direction: column; justify-content: space-between; gap: 4px; padding: 10px;
}
[data-ver="grade"] .prato .nome {
  font-size: 13px; line-height: 1.25; display: -webkit-box; -webkit-box-orient: vertical;
  -webkit-line-clamp: 4; overflow: hidden;
}
[data-ver="grade"] .prato .preco { padding: 0; background: none; font-size: 12.5px; white-space: normal; }
[data-ver="grade"] .prato .esgotado {
  position: absolute; left: 6px; bottom: 6px; margin: 0; background: var(--superficie); font-size: 11.5px;
}
[data-ver="grade"] .prato .abrir-prato {
  display: block; position: absolute; inset: 0; width: 100%; border: 0; padding: 0; background: none; cursor: pointer;
}
[data-ver="grade"] .prato .abrir-prato:focus-visible { outline: 3px solid var(--erva-texto); outline-offset: -3px; border-radius: 10px; }

/* O prato aberto: a foto grande e o texto inteiro. */
.prato-aberto {
  width: min(var(--largura), 100vw); max-width: none; max-height: 100dvh; margin: auto; padding: 0;
  border: 0; border-radius: 22px; overflow-y: auto; background: var(--superficie); color: var(--tinta);
}
.prato-aberto::backdrop { background: rgba(14, 22, 17, .7); }
.prato-aberto .grande { display: block; width: 100%; aspect-ratio: 1; max-height: 62dvh; object-fit: cover; }
.prato-aberto .fechar-prato { position: sticky; top: 12px; z-index: 2; float: right; margin: 12px 12px -52px 0; box-shadow: var(--sombra); }
.prato-aberto .miolo { padding: 18px 18px calc(24px + env(safe-area-inset-bottom)); }
.prato-aberto:not(.com-foto) .miolo { padding-right: 64px; }
.prato-aberto .parte { margin: 0 0 6px; font: 600 13px/1.3 var(--sans); color: var(--tinta-suave); }
.prato-aberto .linha1 { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.prato-aberto h3 { margin: 0; font: 600 22px/1.25 var(--serif); overflow-wrap: anywhere; }
.prato-aberto .desc { margin: 10px 0 0; font-size: 15px; white-space: pre-line; color: var(--tinta-suave); }
.prato-aberto .esgotado { margin: 12px 0 0; font-weight: 700; }
.prato-aberto .pedir { justify-content: flex-start; margin-top: 16px; }

.subir {
  position: fixed; z-index: 5; bottom: calc(154px + env(safe-area-inset-bottom));
  left: max(14px, calc(50% - var(--largura) / 2 + 14px)); box-shadow: var(--sombra);
}
body:not([data-tela-atual="secao"]) .subir { display: none; }
""")

# ---------------------------------------------------------------- HTML
trecho("    <!-- ================= o cardápio: as categorias ================= -->\n",
       "    <!-- ================= o pedido pelo cardápio (101) ================= -->\n",
       """    <!-- ================= o cardápio: as categorias ================= -->
    <!-- 🔑 30/11/2026: a estrutura do LeadsFood nas cores da casa — a capa com a logo e, embaixo,
         um cartão de foto por seção. -->
    <section class="tela" data-tela="cardapio" aria-labelledby="t-cardapio">
      <div class="heroi" id="heroi-cardapio">
        <!-- 🔑 143: o "entre em contato" do catálogo, quando a casa o liga. -->
        <div class="topo-cardapio">
          <button class="voltar" data-ir="inicio">‹ voltar</button>
          <a class="contato-catalogo" target="_blank" rel="noopener" hidden>Fale conosco</a>
        </div>
        <div class="heroi-texto centro">
          <div class="marca" id="marca-cardapio" aria-hidden="true"></div>
          <p class="heroi-rotulo" id="casa-do-cardapio"></p>
          <h2 id="t-cardapio">Cardápio</h2>
        </div>
      </div>
      <div class="passos" id="secoes-do-cardapio"></div>
    </section>

    <!-- ================= o cardápio: dentro da categoria ================= -->
    <section class="tela" data-tela="secao" data-ver="foto" aria-labelledby="t-secao">
      <div class="barra-secao" id="barra-secao">
        <button class="voltar fora-da-busca" data-ir="cardapio">‹ cardápio</button>
        <span class="espaco fora-da-busca"></span>
        <input class="so-na-busca" id="busca-cardapio" type="search" autocomplete="off" enterkeyhint="search"
               placeholder="Buscar no cardápio…" aria-label="Buscar no cardápio">
        <button class="redondo so-na-busca" type="button" id="fechar-busca" aria-label="Fechar a busca">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
        <button class="redondo fora-da-busca" type="button" id="abrir-busca" aria-label="Buscar no cardápio">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg></button>
        <div class="visoes fora-da-busca" id="visoes" role="group" aria-label="Como ver os pratos">
          <button type="button" data-visao="grade" aria-pressed="false" aria-label="Grade de fotos">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5h5v5H5zM14 5h5v5h-5zM5 14h5v5H5zM14 14h5v5h-5z"/></svg></button>
          <button type="button" data-visao="foto" aria-pressed="true" aria-label="Fotos grandes">
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="5" width="14" height="14" rx="3"/></svg></button>
          <button type="button" data-visao="lista" aria-pressed="false" aria-label="Lista">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 7h11M9 12h11M9 17h11M4.5 7h.01M4.5 12h.01M4.5 17h.01"/></svg></button>
        </div>
        <div class="pilulas fixas" id="pilulas-fixas" role="group" aria-label="partes desta categoria"></div>
      </div>
      <div id="corpo-secao">
        <div class="heroi" id="heroi-secao">
          <div class="heroi-texto">
            <p class="heroi-rotulo" id="catalogo-da-secao"></p>
            <h2 id="t-secao">Categoria</h2>
            <p class="sub-tela" id="secao-descricao"></p>
            <a class="contato-catalogo" target="_blank" rel="noopener" hidden>Fale conosco</a>
          </div>
        </div>
        <!-- 🔑 Protótipo (05/11/2026): as seções do cardápio em pílulas, para trocar sem voltar. -->
        <div class="pilulas" id="pilulas-secoes" role="group" aria-label="seções do cardápio"></div>
        <div class="tira" id="tira-subcategorias" role="group"
             aria-label="partes desta categoria"></div>
        <div id="pratos"></div>
        <p class="pe-cardapio" id="pe-cardapio"></p>
      </div>
      <div id="resultado-busca" aria-live="polite" hidden></div>
    </section>

""")
trocar("""<dialog class="termo montar" id="montar" aria-labelledby="t-montar">
""", """<button class="redondo subir" type="button" id="subir" aria-label="Voltar ao topo" hidden>
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg></button>

<!-- 🔑 30/11/2026: o prato aberto. Vem ANTES do #montar: "Escolher" abre a montagem por cima. -->
<dialog class="prato-aberto" id="prato-aberto" aria-labelledby="t-prato-aberto"></dialog>

<dialog class="termo montar" id="montar" aria-labelledby="t-montar">
""")

# ---------------------------------------------------------------- textos
trocar("""  "Acessar ›": ["Open ›", "Öffnen ›"],
""", """  "Acessar ›": ["Open ›", "Öffnen ›"],
  "Buscar no cardápio": ["Search the menu", "Speisekarte durchsuchen"],
  "Buscar no cardápio…": ["Search the menu…", "Speisekarte durchsuchen…"],
  "Fechar a busca": ["Close search", "Suche schließen"],
  "Nada encontrado no cardápio.": ["Nothing found on the menu.", "Nichts auf der Speisekarte gefunden."],
  "Como ver os pratos": ["How to view the dishes", "Ansicht der Gerichte"],
  "Grade de fotos": ["Photo grid", "Fotoraster"],
  "Fotos grandes": ["Large photos", "Große Fotos"],
  "Lista": ["List", "Liste"],
  "Voltar ao topo": ["Back to top", "Nach oben"],
""")

# ---------------------------------------------------------------- JavaScript
trecho("/** As seções do cardápio em pílulas, no topo da seção", "/**\n * A tela de contato só aparece quando", """/** As seções do cardápio em pílulas, abaixo da capa — trocar sem voltar (protótipo). */
function desenharPilulas(atual) {
  const caixa = $("#pilulas-secoes");
  if (!caixa || !cardapio) return;
  if (cardapio.categorias.length < 2) { caixa.innerHTML = ""; return; }
  caixa.innerHTML = cardapio.categorias.map((c, i) =>
    `<button type="button" aria-pressed="${i === atual}" data-i="${i}">${esc(c.nome)}</button>`).join("");
  caixa.onclick = (e) => {
    const b = e.target.closest("button[data-i]");
    if (b && Number(b.dataset.i) !== atual) abrirSecao(Number(b.dataset.i));
  };
}

""")
trocar('.pilulas button[aria-selected="true"] {', '.pilulas button:is([aria-pressed="true"], [aria-current="true"]) {')

trecho("/** Uma foto do servidor, ou a moldura com o nome quando não há. */", "/**\n * 🔑 **O \"entre em contato\" do catálogo**",
       """/** A foto do servidor na largura da tela (`?w=`, em WebP): a original pode ter 2 MB. */
const imagem = (url, largura, alt = "", preguica = true) =>
  `<img src="${API}${esc(url)}?w=${largura}" alt="${esc(alt)}"${preguica ? ' loading="lazy"' : ""}>`;

/** A foto de uma parte: a que a casa pôs ou, sem ela, a do primeiro prato com foto. */
const fotoDaParte = (parte) => parte.foto || (parte.itens.find((i) => i.foto) || {}).foto || null;
const fotoDaSecao = (c) => fotoDaParte(c) || c.subcategorias.map(fotoDaParte).find(Boolean) || null;

/** Põe (ou tira) a foto de uma capa. Sem foto, fica o verde da casa. */
function pintarCapa(heroi, foto) {
  heroi.querySelectorAll(":scope > img").forEach((i) => i.remove());
  heroi.classList.toggle("com-foto", !!foto);
  if (foto) heroi.insertAdjacentHTML("afterbegin", imagem(foto, 960, "", false));
}

""")

trocar("""  $("#t-cardapio").textContent = nome;
  caixa.innerHTML = `<p class="vazio">Carregando o cardápio…</p>`;
""", """  $("#t-cardapio").textContent = nome;
  pintarCapa($("#heroi-cardapio"), null);
  $("#casa-do-cardapio").textContent = casa ? casa.casa : "";
  // A logo é a mesma do início, já resolvida (imagem, ou o nome quando não há).
  $("#marca-cardapio").className = $("#marca").className;
  $("#marca-cardapio").innerHTML = $("#marca").innerHTML;
  caixa.innerHTML = `<p class="vazio">Carregando o cardápio…</p>`;
""")
trecho("  // 🔑 30/10/2026: a ABERTURA (cartão sem seção) é a capa no topo, antes das seções.\n",
       "/** Desenha um item: nome e preço na mesma linha", """  // 🔑 30/10/2026: a ABERTURA (cartão sem seção) vem antes das seções. Desde 30/11/2026 a foto
  // da primeira com foto é a CAPA da tela, e o cartão dela fica só com o texto.
  const aberturas = (cardapio.cartoes || []).filter((k) => k.id_categoria === null);
  const daCapa = aberturas.find((k) => k.foto);
  pintarCapa($("#heroi-cardapio"), daCapa ? daCapa.foto : null);
  aberturas.forEach((k) => {
    const foto = k === daCapa ? null : k.foto;
    if (!foto && !k.titulo && !k.texto) return;
    const capa = document.createElement("div");
    capa.className = "capa-abertura" + (foto ? " com-foto" : "");
    capa.innerHTML = `${foto ? imagem(foto, 960) : ""}
      <div class="texto">${k.titulo ? `<h3>${esc(k.titulo)}</h3>` : ""}${k.texto ? `<p>${esc(k.texto)}</p>` : ""}</div>`;
    caixa.appendChild(capa);
  });
  cardapio.categorias.forEach((c, i) => {
    const foto = fotoDaSecao(c);
    const bloco = document.createElement("div");
    bloco.className = "secao" + (foto ? " com-foto" : "");
    // ⚠️ O botão continua com o TEXTO "Acessar ›", só para o leitor de tela: a seta é desenho.
    bloco.innerHTML = `${foto ? imagem(foto, 960) : ""}
      <span class="numero" aria-hidden="true">${String(i + 1).padStart(2, "0")}</span>
      <div class="texto"><h3>${esc(c.nome)}</h3>${c.descricao ? `<p>${esc(c.descricao)}</p>` : ""}</div>
      <button class="acessar" type="button"><span class="so-leitor">Acessar ›</span><svg
        viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>`;
    // 🔑 O cartão inteiro abre (o clique do botão sobe até aqui): no celular é o que o dedo acerta.
    bloco.addEventListener("click", () => abrirSecao(i));
    caixa.appendChild(bloco);
  });
}

""")

trecho("/** Desenha um item: nome e preço na mesma linha", "/**\n * Os pratos de uma lista e os CARTÕES dela", """/** O preço como o cliente lê — vazio quando o item não tem. */
const precoDoItem = (item) => item.preco !== null && item.preco !== undefined
  ? `<span class="preco">${item.escolhas ? t("a partir de") + " " : ""}${dinheiro(item.preco)}</span>` : "";

/**
 * O pé do item: "Esgotado", ou o controle do pedido. O mesmo na lista e no prato aberto.
 * 🔑 O carrinho só existe no cardápio que ACEITA pedido, e só para item com preço: sem
 * preço não há o que somar, e o servidor recusaria de qualquer jeito.
 * 🔑 30/10/2026: esgotado continua no cardápio, marcado, e sem o botão de pedir.
 */
function porControle(el, item) {
  if (item.esgotado) {
    el.insertAdjacentHTML("beforeend", `<span class="esgotado">${esc(t("Esgotado"))}</span>`);
    return;
  }
  // 🔑 150: a cesta que não cobra a embalagem vem SEM preço no cartão, e se pede igual.
  if (podePedir() && ((item.preco !== null && item.preco !== undefined) || item.nao_cobrar) && item.id) {
    const caixa = document.createElement("div");
    caixa.className = "pedir";
    caixa.dataset.chave = String(item.id);
    el.appendChild(caixa);
    desenharControle(caixa, item);
  }
}

/** Desenha um item. A visualização (grade, fotos, lista) é só CSS: o desenho é um só. */
function desenharPrato(item, parte = "") {
  const el = document.createElement("div");
  el.className = "prato";
  el.dataset.item = item.id;
  el.innerHTML = `
    <div class="linha1">
      <span class="nome">${item.destaque ? `<span class="estrela" title="${esc(t("Destaque"))}">★</span>` : ""}${esc(item.nome)}</span>
      ${precoDoItem(item)}
    </div>
    ${item.descricao ? `<p class="desc">${esc(item.descricao)}</p>` : ""}
    ${item.foto ? `<button type="button" class="foto">${imagem(item.foto, 960, item.nome)}</button>` : ""}`;
  porControle(el, item);
  el.insertAdjacentHTML("beforeend", `<button type="button" class="abrir-prato" aria-label="${esc(item.nome)}"></button>`);
  el.querySelectorAll(".foto, .abrir-prato").forEach((b) =>
    b.addEventListener("click", () => abrirPrato(item, parte)));
  return el;
}

/**
 * O prato aberto (30/11/2026): foto grande, texto inteiro e o pedido.
 * 🔑 Abrir entra no HISTÓRICO: o "voltar" do celular fecha o prato, e não a seção. Fechar pelo
 * X desfaz essa entrada; `fechandoPrato` impede esse passo de redesenhar a tela e subir tudo.
 */
let fechandoPrato = false;
function abrirPrato(item, parte) {
  const d = $("#prato-aberto");
  d.classList.toggle("com-foto", !!item.foto);
  d.innerHTML = `
    <button type="button" class="redondo fechar-prato" aria-label="Fechar"><svg viewBox="0 0 24 24" width="20"
      height="20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
    ${item.foto ? imagem(item.foto, 1280, item.nome, false).replace("<img ", '<img class="grande" ') : ""}
    <div class="miolo">
      ${parte ? `<p class="parte">${esc(parte)}</p>` : ""}
      <div class="linha1"><h3 id="t-prato-aberto">${esc(item.nome)}</h3>${precoDoItem(item)}</div>
      ${item.descricao ? `<p class="desc">${esc(item.descricao)}</p>` : ""}
    </div>`;
  porControle(d.querySelector(".miolo"), item);
  d.querySelector(".fechar-prato").addEventListener("click", () => d.close());
  history.pushState({ prato: item.id }, "", location.hash);
  d.showModal();
  d.scrollTop = 0;
}

""")
trocar("""function desenharLista(caixa, itens, idCategoria, idSubcategoria) {
""", """function desenharLista(caixa, itens, idCategoria, idSubcategoria, parte) {
""")
trocar("    caixa.appendChild(desenharPrato(i));\n", "    caixa.appendChild(desenharPrato(i, parte));\n")
trocar("""    el.innerHTML = `${k.foto ? `<img src="${API}${esc(k.foto)}" alt="" loading="lazy">` : ""}
      ${k.titulo ? `<h4>""", """    el.innerHTML = `${k.foto ? imagem(k.foto, 960) : ""}
      ${k.titulo ? `<h4>""")

trocar("""  if (aberto) { aberto.secao = indice; lembrar(); }
  $("#t-secao").textContent = c.nome;
""", """  if (aberto) { aberto.secao = indice; lembrar(); }
  fecharBusca();
  pintarCapa($("#heroi-secao"), fotoDaSecao(c));
  $("#catalogo-da-secao").textContent = cardapio.nome || $("#t-cardapio").textContent;
  $("#t-secao").textContent = c.nome;
""")
trecho("  // 🔑 **A tira de subcategorias**, como no segundo print",
       "  // ⚠️ **O aviso do preço só aparece se houver preço na tela.**", """  // 🔑 **As partes da seção**: círculos que levam ao grupo lá embaixo, e as mesmas na barra
  // fixa. ⚠️ Só quando HÁ subcategorias — categoria pode ter produto direto. Nesse caso a
  // barra fixa leva às outras SEÇÕES.
  const subs = c.subcategorias;
  const comFotos = subs.some(fotoDaParte);
  const tira = $("#tira-subcategorias");
  tira.hidden = !subs.length;
  tira.classList.toggle("sem-fotos", !comFotos);
  // ⚠️ Sem foto a bolha fica lisa, nunca com as letras do nome: "Pr" solto parece defeito.
  tira.innerHTML = subs.map((sc, i) => {
    const foto = fotoDaParte(sc);
    return `<button type="button" data-parte="${i}">${comFotos
      ? `<span class="bolha">${foto ? imagem(foto, 320) : "<i></i>"}</span>` : ""}<span>${esc(sc.nome)}</span></button>`;
  }).join("");
  const fixas = $("#pilulas-fixas");
  fixas.setAttribute("aria-label", t(subs.length ? "partes desta categoria" : "seções do cardápio"));
  fixas.innerHTML = subs.length
    ? subs.map((sc, i) => {
      const foto = fotoDaParte(sc);
      return `<button type="button" data-parte="${i}">${foto ? imagem(foto, 320) : ""}${esc(sc.nome)}</button>`;
    }).join("")
    : cardapio.categorias.length < 2 ? "" : cardapio.categorias.map((x, i) =>
      `<button type="button" data-secao="${i}" aria-current="${i === indice}">${esc(x.nome)}</button>`).join("");
  tira.onclick = fixas.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.secao !== undefined) {
      if (Number(b.dataset.secao) !== indice) abrirSecao(Number(b.dataset.secao));
      return;
    }
    const alvo = document.getElementById(`grupo-${b.dataset.parte}`);
    if (alvo) alvo.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const pratos = $("#pratos");
  pratos.innerHTML = "";
  // 🔑 **Os itens soltos vêm ANTES das subcategorias**: eles são da categoria
  // inteira, e mostrá-los depois faria parecer que pertencem à última parte.
  desenharLista(pratos, c.itens, c.id, null, c.nome);
  subs.forEach((sc, i) => {
    const grupo = document.createElement("div");
    grupo.className = "grupo";
    grupo.id = `grupo-${i}`;
    const foto = fotoDaParte(sc);
    grupo.innerHTML = `<h3 class="rot-grupo">${foto ? imagem(foto, 320) : ""}<span>${esc(sc.nome)}</span></h3>
      ${sc.descricao ? `<p class="texto-grupo">${esc(sc.descricao)}</p>` : ""}`;
    desenharLista(grupo, sc.itens, c.id, sc.id, sc.nome);
    pratos.appendChild(grupo);
  });

""")
trocar("""  pe.hidden = !temPreco;

  ir("secao");
}
""", """  pe.hidden = !temPreco;

  ir("secao");
  // As pílulas só têm largura com a tela visível: levar até a acesa vem depois do `ir`.
  mostrarNaFaixa($("#pilulas-secoes"), $('#pilulas-secoes [aria-pressed="true"]'));
  parteAcesa = null;
  acompanharSecao();
}

/* ---- a barra da seção: busca, visualização e a parte que está na tela (30/11/2026) ---- */

/** Rola SÓ a faixa, de lado. ⚠️ `scrollIntoView` rolaria a página junto. */
function mostrarNaFaixa(faixa, botao) {
  if (!faixa || !botao || !faixa.clientWidth) return;
  const f = faixa.getBoundingClientRect(), b = botao.getBoundingClientRect();
  faixa.scrollTo({ left: faixa.scrollLeft + b.left - f.left - (f.width - b.width) / 2 });
}

const VISOES = ["grade", "foto", "lista"];
/** A visualização escolhida vale enquanto a aba estiver aberta, como o idioma. */
function escolherVisao(visao) {
  const v = VISOES.includes(visao) ? visao : "foto";
  document.querySelector('[data-tela="secao"]').dataset.ver = v;
  document.querySelectorAll("#visoes button").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.visao === v)));
  try { sessionStorage.setItem("botane.visao", v); } catch { /* vale só nesta tela */ }
  acompanharSecao();
}

let parteAcesa = null;
/** Fundo da barra, botão de subir e qual parte acender — conforme a rolagem. */
function acompanharSecao() {
  if (document.body.dataset.telaAtual !== "secao") return;
  const barra = $("#barra-secao");
  const buscando = barra.classList.contains("procurando");
  const fim = barra.getBoundingClientRect().bottom;
  barra.classList.toggle("solida", buscando || $("#heroi-secao").getBoundingClientRect().bottom <= fim);
  $("#subir").hidden = window.scrollY < 700;
  if (buscando) return;
  const grupos = [...document.querySelectorAll("#pratos > .grupo")];
  if (!grupos.length) return;
  // A parte da tela é a última que já passou por baixo da barra e da faixa dela.
  let atual = 0;
  grupos.forEach((g, i) => { if (g.getBoundingClientRect().top <= fim + 80) atual = i; });
  // ⚠️ No fim da página a última parte, se curta, nunca chega lá em cima: vale a última.
  const raiz = document.documentElement;
  if (window.scrollY > 0 && raiz.scrollHeight - window.innerHeight - window.scrollY < 4) atual = grupos.length - 1;
  document.querySelectorAll("#tira-subcategorias button, #pilulas-fixas button").forEach((b) =>
    b.setAttribute("aria-current", String(Number(b.dataset.parte) === atual)));
  if (parteAcesa !== atual) mostrarNaFaixa($("#tira-subcategorias"), $(`#tira-subcategorias [data-parte="${atual}"]`));
  mostrarNaFaixa($("#pilulas-fixas"), $(`#pilulas-fixas [data-parte="${atual}"]`));
  parteAcesa = atual;
}

/** Sem acento e em minúsculas: "pao" acha "Pão". */
const semAcento = (s) => String(s || "").normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();

function abrirBusca() {
  $("#barra-secao").classList.add("procurando");
  acompanharSecao();
  $("#busca-cardapio").focus();
}

function fecharBusca() {
  $("#barra-secao").classList.remove("procurando");
  $("#busca-cardapio").value = "";
  buscarNoCardapio();
}

/**
 * Busca no cardápio INTEIRO, não só na seção aberta: quem procura não sabe onde o prato está.
 * Vale o nome, a descrição e o nome da parte ("tinto" acha os de Vinhos Tintos).
 */
function buscarNoCardapio() {
  const palavras = semAcento($("#busca-cardapio").value).split(/\\s+/).filter(Boolean);
  const caixa = $("#resultado-busca");
  const tela = document.querySelector('[data-tela="secao"]');
  const mudou = tela.classList.contains("buscando") !== !!palavras.length;
  tela.classList.toggle("buscando", !!palavras.length);
  caixa.hidden = !palavras.length;
  caixa.innerHTML = "";
  if (palavras.length && cardapio) {
    cardapio.categorias.forEach((c) => {
      [{ nome: "", itens: c.itens }, ...c.subcategorias].forEach((p) => {
        const onde = [c.nome, p.nome].filter(Boolean).join(" · ");
        const achados = p.itens.filter((i) => {
          const alvo = semAcento(`${i.nome} ${i.descricao || ""} ${onde}`);
          return palavras.every((x) => alvo.includes(x));
        });
        if (!achados.length) return;
        const grupo = document.createElement("div");
        grupo.className = "grupo";
        grupo.innerHTML = `<h3 class="rot-grupo"><span>${esc(onde)}</span></h3>`;
        achados.forEach((i) => grupo.appendChild(desenharPrato(i, onde)));
        caixa.appendChild(grupo);
      });
    });
    if (!caixa.children.length) caixa.innerHTML = `<p class="vazio">Nada encontrado no cardápio.</p>`;
  }
  // Entrar e sair da busca troca a tela inteira: a rolagem de antes não vale mais.
  if (mudou) window.scrollTo({ top: 0 });
  acompanharSecao();
}

function ligarBarraDaSecao() {
  let visao = null;
  try { visao = sessionStorage.getItem("botane.visao"); } catch { /* padrão */ }
  escolherVisao(visao);
  $("#visoes").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-visao]");
    if (b) escolherVisao(b.dataset.visao);
  });
  $("#abrir-busca").addEventListener("click", abrirBusca);
  $("#fechar-busca").addEventListener("click", () => { fecharBusca(); $("#abrir-busca").focus(); });
  $("#busca-cardapio").addEventListener("input", buscarNoCardapio);
  $("#busca-cardapio").addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); fecharBusca(); $("#abrir-busca").focus(); }
  });
  $("#subir").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
  let pedido = 0;
  window.addEventListener("scroll", () => {
    if (pedido) return;
    pedido = requestAnimationFrame(() => { pedido = 0; acompanharSecao(); });
  }, { passive: true });
  const prato = $("#prato-aberto");
  // Tocar fora do prato fecha: o toque no fundo chega como clique no próprio <dialog>.
  prato.addEventListener("click", (e) => { if (e.target === prato) prato.close(); });
  prato.addEventListener("close", () => {
    if (history.state && history.state.prato) { fechandoPrato = true; history.back(); }
  });
}
""")
trocar("""window.addEventListener("popstate", () => ir((location.hash || "#inicio").slice(1)));
""", """window.addEventListener("popstate", () => {
  // 🔑 O prato aberto entra no histórico: o "voltar" do celular fecha só ele.
  if (fechandoPrato) { fechandoPrato = false; return; }
  const prato = $("#prato-aberto");
  if (prato.open) { prato.close(); return; }
  ir((location.hash || "#inicio").slice(1));
});
""")
trocar("""  recordar();
  escolherLoja().then(carregarLoja);
""", """  ligarBarraDaSecao();
  recordar();
  escolherLoja().then(carregarLoja);
""")

assert "moldura(" not in s, "sobrou uso da moldura antiga"
assert not re.search(r"capa-secao|bolha-pequena", s), "sobrou classe antiga"

saida = (s.replace("\n", "\r\n") if crlf else s).encode("utf-8")
SITE.write_bytes(saida)
COPIA.write_bytes(saida)
print("aplicado:", len(s.splitlines()), "linhas")
