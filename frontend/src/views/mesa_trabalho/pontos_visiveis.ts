import type { MesaTrabalhoContext } from './mesa_trabalho_context';
import { ehVerticeVirtualRascunho } from './modal_promover_virtuais';

/**
 * Filtros que decidem quais vértices a Mesa Geodésica mostra (tabela E mapa): "ocultar fora da poligonal",
 * filtro rápido, busca por texto e arquivos de origem desativados. Fonte única — a tabela
 * (renderTabelaMesaGeodesica) e a Caneta de Seleção usam esta função, para a caneta só selecionar o que o
 * usuário está vendo.
 */
export function aplicarFiltrosMesa<T extends Record<string, any>>(ctx: MesaTrabalhoContext, pontos: T[]): T[] {
  let lista = pontos;

  if (ctx.ocultarForaPoligono) {
    lista = lista.filter(p => p.ignorar_poligono !== 1);
  }

  if (ctx.filtroRapidoAtivo !== 'todos') {
    if (ctx.filtroRapidoAtivo === 'bases') {
      lista = lista.filter(p => p.tipo_ponto === 'B' || p.tipo === 'B');
    } else if (ctx.filtroRapidoAtivo === 'rovers') {
      lista = lista.filter(p => p.tipo_ponto !== 'B' && p.tipo !== 'B');
    } else if (ctx.filtroRapidoAtivo === 'brutos') {
      lista = lista.filter(p => p.status_ponto !== 'CORRIGIDO' && p.status_correcao !== 'CORRIGIDO');
    } else if (ctx.filtroRapidoAtivo === 'corrigidos') {
      lista = lista.filter(p => p.status_ponto === 'CORRIGIDO' || p.status_correcao === 'CORRIGIDO');
    }
  }

  if (ctx.searchFilterValue) {
    const busca = ctx.searchFilterValue;
    lista = lista.filter(p =>
      (p.nome_vertice && p.nome_vertice.toLowerCase().includes(busca)) ||
      (p.codigo_sigef && String(p.codigo_sigef).toLowerCase().includes(busca)) ||
      (p.tipo_ponto && p.tipo_ponto.toLowerCase().includes(busca)) ||
      (p.tipo && p.tipo.toLowerCase().includes(busca)) ||
      (p.arquivo_origem && p.arquivo_origem.toLowerCase().includes(busca)) ||
      (p.ordem_caminhamento && String(p.ordem_caminhamento).includes(busca))
    );
  }

  const desativados = ctx.arquivosDesativadosList || [];
  if (desativados.length > 0) {
    lista = lista.filter(p => !desativados.includes(p.arquivo_origem));
  }

  return lista;
}

export function obterDesenhoIdAtivo(ctx: MesaTrabalhoContext): number | null {
  if (!ctx.currentMatriculaId) return null;
  const mat = (ctx.matriculasList || []).find((m: any) => String(m.id) === String(ctx.currentMatriculaId));
  return mat && mat.desenho_id != null ? Number(mat.desenho_id) : null;
}

export function obterMatriculasDoDesenhoAtivo(ctx: MesaTrabalhoContext): any[] {
  if (!ctx.currentMatriculaId) return [];
  const lista = ctx.matriculasList || [];
  const desId = obterDesenhoIdAtivo(ctx);
  if (desId != null) {
    return lista.filter((m: any) => m && m.desenho_id != null && Number(m.desenho_id) === desId);
  }
  const atual = lista.find((m: any) => String(m.id) === String(ctx.currentMatriculaId));
  return atual ? [atual] : [];
}

export function pertenceAoDesenhoAtivo(ctx: MesaTrabalhoContext, item: any): boolean {
  if (!ctx.currentMatriculaId) return true;
  if (!item) return false;
  const desId = obterDesenhoIdAtivo(ctx);
  if (desId != null) {
    if (item.desenho_id != null) {
      return Number(item.desenho_id) === desId;
    }
    // Fallback legado caso item antigo não tenha desenho_id carregado
    const idsGrupo = new Set(obterMatriculasDoDesenhoAtivo(ctx).map((m: any) => String(m.id)));
    return item.matricula_id != null && idsGrupo.has(String(item.matricula_id));
  }
  return String(item.matricula_id) === String(ctx.currentMatriculaId);
}

/**
 * Vértices que o usuário vê na Mesa Geodésica (desenho da matrícula ativa + mesmos filtros da tabela), usados pela
 * Caneta. Os pontos de banco homologado (fonte "Planilha SIGEF") não entram: não existem em ctx.pontosList.
 */
export function pontosVisiveisParaSelecao(ctx: MesaTrabalhoContext): any[] {
  let base: any[] = (ctx.currentMatriculaId && ctx.obterPontosParaOrdenacao)
    ? ctx.obterPontosParaOrdenacao()
    : [...(ctx.pontosList || [])];

  if (ctx.currentMatriculaId) {
    base = base.filter(p => pertenceAoDesenhoAtivo(ctx, p));
  }
  return aplicarFiltrosMesa(ctx, base.filter(p => !!p));
}

/**
 * Pontos homologados (banco SIGEF) do desenho da matrícula ativa. `ctx.bancoPontosList` guarda TODAS as matrículas do
 * levantamento; plotar/listar tudo junto desenha um anel único cruzando desenhos diferentes.
 */
export function bancoPontosDaMatricula(ctx: MesaTrabalhoContext): any[] {
  return filtrarPorDesenhoAtivo(ctx, ctx.bancoPontosList || []);
}

/** Pontos homologados (tabela `pontos`) do desenho da matrícula ativa, para a poligonal de Peças de Cartório. */
export function homologadosDaMatricula(ctx: MesaTrabalhoContext): any[] {
  return filtrarPorDesenhoAtivo(ctx, ctx.pontosHomologadosList || []);
}

/** Pontos (X) do perímetro oficial do desenho da matrícula ativa usados como referência em Peças de Cartório (sem bases, ignorados ou rascunhos). */
export function pontosOficiaisDaMatricula(ctx: MesaTrabalhoContext): any[] {
  const base: any[] = (ctx.currentMatriculaId && ctx.obterPontosParaOrdenacao)
    ? ctx.obterPontosParaOrdenacao()
    : (ctx.pontosList || []).filter(p => p && (!ctx.arquivosDesativadosList || !ctx.arquivosDesativadosList.includes(p.arquivo_origem)));

  return filtrarPorDesenhoAtivo(ctx, base).filter(p =>
    p &&
    p.ignorar_poligono !== 1 &&
    p.tipo_ponto !== 'B' &&
    p.tipo !== 'B' &&
    !ehVerticeVirtualRascunho(p)
  );
}

export function filtrarPorDesenhoAtivo(ctx: MesaTrabalhoContext, todos: any[]): any[] {
  if (!ctx.currentMatriculaId) return todos;
  return todos.filter((item: any) => pertenceAoDesenhoAtivo(ctx, item));
}
