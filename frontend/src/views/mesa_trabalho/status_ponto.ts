/**
 * Regra única de leitura de status do ponto na Mesa de Trabalho.
 * Prioriza o campo oficial `status_ponto` e mantém fallback em `status_correcao`
 * durante a transição do banco de dados.
 */
export function statusPonto(
  p: { status_ponto?: string | null; status_correcao?: string | null } | null | undefined,
): string {
  if (!p) return 'BRUTO';
  return p.status_ponto || p.status_correcao || 'BRUTO';
}

/**
 * Indica se o ponto já está corrigido (campo oficial ou legado).
 */
export function pontoCorrigido(
  p: { status_ponto?: string | null; status_correcao?: string | null } | null | undefined,
): boolean {
  if (!p) return false;
  return p.status_ponto === 'CORRIGIDO' || p.status_correcao === 'CORRIGIDO';
}
