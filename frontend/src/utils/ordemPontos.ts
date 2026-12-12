/** Valor usado quando um ponto ainda não tem `ordem_caminhamento` (vai para o fim da lista). */
export const ORDEM_SEM_VALOR = 999999;

/**
 * Comparador por `ordem_caminhamento`; ponto sem ordem (null/undefined) vai para o fim.
 * Mesma expressão antes repetida em ordenador_context.ts e ordenador_storage.ts: não mudar a semântica
 * (0 vale como ordem 0; strings numéricas são coagidas pela subtração).
 */
export const compararPorOrdem = (
  a: { ordem_caminhamento?: number | null },
  b: { ordem_caminhamento?: number | null }
): number => (a.ordem_caminhamento ?? ORDEM_SEM_VALOR) - (b.ordem_caminhamento ?? ORDEM_SEM_VALOR);
