/**
 * 🔑 **A guarda do navegador antigo** (09/12/2026, pedido do dono: "o cliente tem um tablet que queria utilizar o
 * sistema, mas ele fica carregando e só — fica aparecendo a palavra Carregando").
 *
 * O Next 16 + React 19 pedem navegador recente (Chrome/Edge 111+, Safari 16.4+, Firefox 111+). Num aparelho mais
 * velho o JavaScript do sistema nem roda: a página fica para sempre no "carregando…" que veio pronto do servidor, e
 * NADA avisa — nem a pessoa, nem o suporte. Esta guarda é escrita em JavaScript ANTIGO (ES5: `var`, `function`,
 * sem crase nem seta), então roda em qualquer navegador; se o sistema não der sinal de vida (`SinalDeVida`) alguns
 * segundos depois de a página terminar de carregar, ela troca a tela por uma explicação com o navegador do aparelho
 * (para mandar ao suporte), o que fazer, e dois botões: tentar de novo e limpar o que ficou guardado (um service
 * worker velho prendendo arquivos de outra versão dá o mesmo sintoma).
 *
 * ⚠️ Não mexer no texto do script com sintaxe moderna: o motivo de ele existir é rodar onde o resto não roda.
 * ⚠️ A CSP do `next.config.mjs` não restringe script inline de propósito (o Next já injeta os dele).
 */
const SCRIPT = `
(function () {
  var vivo = false, erros = [], mostrada = false;
  window.__botaneVivo = function () { vivo = true; };
  function esc(t) {
    return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  window.addEventListener("error", function (e) {
    if (!vivo && e && e.message && erros.length < 3) erros.push(e.message);
  });
  function limpar() {
    var feitos = [];
    try {
      if (navigator.serviceWorker && navigator.serviceWorker.getRegistrations) {
        feitos.push(navigator.serviceWorker.getRegistrations().then(function (rs) {
          for (var i = 0; i < rs.length; i++) rs[i].unregister();
        }));
      }
      if (window.caches && caches.keys) {
        feitos.push(caches.keys().then(function (ks) {
          for (var i = 0; i < ks.length; i++) caches["delete"](ks[i]);
        }));
      }
    } catch (x) {}
    if (window.Promise && feitos.length) {
      Promise.all(feitos).then(function () { location.reload(); }, function () { location.reload(); });
    } else {
      location.reload();
    }
  }
  window.__botaneLimpar = limpar;
  function mostrar() {
    if (vivo || mostrada) return;
    mostrada = true;
    var b = "padding:12px 18px;border-radius:10px;font-size:16px;margin:6px 8px 0 0;border:0;cursor:pointer;";
    document.body.innerHTML =
      '<div style="max-width:600px;margin:32px auto;padding:24px;font-family:Arial,sans-serif;line-height:1.55;color:#1f2a24">' +
      '<h1 style="font-size:22px;margin:0 0 12px">Este navegador n\\u00e3o conseguiu abrir o sistema</h1>' +
      '<p>O sistema precisa de um navegador atualizado: <b>Chrome 111</b> ou mais novo, <b>Safari do iPad/iPhone com iOS 16.4</b> ou mais novo, ou Firefox, Edge e Samsung Internet atualizados.</p>' +
      '<p><b>O que fazer no tablet:</b></p>' +
      '<ol style="padding-left:20px">' +
      '<li>Na Play Store, atualize o <b>Chrome</b> e o <b>Android System WebView</b> (no iPad: Ajustes &rsaquo; Geral &rsaquo; Atualiza\\u00e7\\u00e3o de Software).</li>' +
      '<li>Abra o sistema pelo Chrome atualizado (n\\u00e3o pelo navegador que veio de f\\u00e1brica).</li>' +
      '<li>Se j\\u00e1 estiver atualizado, toque em <b>Limpar e recarregar</b>.</li>' +
      '</ol>' +
      '<p><button style="' + b + 'background:#2c6a4a;color:#fff" onclick="location.reload()">Tentar de novo</button>' +
      '<button style="' + b + 'background:#e8efe9;color:#1f2a24" onclick="window.__botaneLimpar()">Limpar e recarregar</button></p>' +
      '<p style="font-size:13px;color:#555;margin-top:20px">Para o suporte &mdash; o navegador deste aparelho:<br>' +
      '<code style="word-break:break-all">' + esc(navigator.userAgent) + '</code>' +
      (erros.length ? '<br>Erro: <code style="word-break:break-all">' + esc(erros.join(" | ")) + '</code>' : '') +
      '</p></div>';
  }
  function depoisDeCarregar() { setTimeout(mostrar, 8000); }
  if (document.readyState === "complete") depoisDeCarregar();
  else window.addEventListener("load", depoisDeCarregar);
  // Rede muito lenta e o "load" que nunca vem: um teto.
  setTimeout(mostrar, 45000);
})();
`;

/** O script da guarda — vai no `<head>` do layout raiz, antes de qualquer arquivo do sistema. */
export function ScriptDaGuarda() {
  return <script dangerouslySetInnerHTML={{ __html: SCRIPT }} />;
}
