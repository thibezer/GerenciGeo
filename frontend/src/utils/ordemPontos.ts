/** Valor usado quando um ponto ainda não tem `ordem_caminhamento` (vai para o fim da lista). */
export const ORDEM_SEM_VALOR = 999999;

/**
 * Comparador por `ordem_caminhamento`; ponto sem ordem (null/undefined) vai para o fim.
 * Mesma expressão antes repetida no ordenador manual, tabela e organizador: não mudar a semântica
 * (0 vale como ordem 0; strings numéricas são coagidas pela subtração).
 */
export const compararPorOrdem = (
  a: { ordem_caminhamento?: number | null },
  b: { ordem_caminhamento?: number | null }
): number => (a.ordem_caminhamento ?? ORDEM_SEM_VALOR) - (b.ordem_caminhamento ?? ORDEM_SEM_VALOR);

/**
 * Comparador por `ordem_caminhamento` positiva: `null`, `undefined`, `0`, vazio ou não positivo
 * vão para o fim (`ORDEM_SEM_VALOR`).
 */
export const compararPorOrdemPositiva = (
  a: { ordem_caminhamento?: number | string | null },
  b: { ordem_caminhamento?: number | string | null }
): number => {
  const na = Number(a.ordem_caminhamento);
  const nb = Number(b.ordem_caminhamento);
  const va = Number.isFinite(na) && na > 0 ? na : ORDEM_SEM_VALOR;
  const vb = Number.isFinite(nb) && nb > 0 ? nb : ORDEM_SEM_VALOR;
  return va - vb;
};

const ehIgnoradoOuBase = (p: {
  ignorar_poligono?: number | boolean | null;
  tipo_ponto?: string | null;
  tipo?: string | null;
}): boolean => p.ignorar_poligono === 1 || p.tipo_ponto === 'B' || p.tipo === 'B';

/**
 * Comparador da tabela de pontos e do organizador de perímetro:
 * bases e pontos ignorados vêm primeiro em ordem alfabética de `nome_vertice`;
 * depois vêm os pontos do perímetro em `compararPorOrdem` (sem ordem vai para o fim).
 */
export const compararPontosTabela = (
  a: {
    ignorar_poligono?: number | boolean | null;
    tipo_ponto?: string | null;
    tipo?: string | null;
    nome_vertice?: string | null;
    ordem_caminhamento?: number | null;
  },
  b: {
    ignorar_poligono?: number | boolean | null;
    tipo_ponto?: string | null;
    tipo?: string | null;
    nome_vertice?: string | null;
    ordem_caminhamento?: number | null;
  }
): number => {
  const isIgnA = ehIgnoradoOuBase(a) ? 1 : 0;
  const isIgnB = ehIgnoradoOuBase(b) ? 1 : 0;
  if (isIgnA !== isIgnB) return isIgnB - isIgnA;
  if (isIgnA === 1) return (a.nome_vertice || '').localeCompare(b.nome_vertice || '');
  return compararPorOrdem(a, b);
};
