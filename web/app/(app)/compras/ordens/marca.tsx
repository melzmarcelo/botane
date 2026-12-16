"use client";

/**
 * 🔑 Melhoria #2 (16/12/2026, pedido do dono): "Podemos adicionar no campo Observação. Marca: HHHHH — assim
 * utilizamos o mesmo campo." A marca preferida vai na observação do item; a lista destaca o trecho, e a API não
 * soma na mesma linha pedidos do mesmo produto com marcas diferentes (`ordens_compra.marca_da_observacao`).
 */
const MARCA = /(marca\s*:\s*[^·;,\n]+)/i;

/** Põe "Marca: " no começo da observação (se ainda não tem) — o cursor fica logo depois. */
export function comMarca(observacao: string): string {
  if (MARCA.test(observacao)) return observacao;
  const resto = observacao.trim();
  return resto ? `Marca:  · ${resto}` : "Marca: ";
}

/** A observação com o "Marca: X" em destaque. */
export function ObservacaoDoItem({ texto }: { texto: string | null }) {
  if (!texto) return <>—</>;
  const partes = texto.split(MARCA);
  return (
    <>
      {partes.map((p, i) => (i % 2 === 1
        ? <strong key={i} className="font-semibold text-tinta" data-marca>{p.trim()}</strong>
        : <span key={i}>{p}</span>))}
    </>
  );
}
