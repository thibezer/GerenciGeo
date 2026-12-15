import { API_BASE } from '../../../config';
import { showToast } from '../../../utils';
import { avisoContinuidadeAlinhamento } from '../../../utils/continuidadeAlinhamento';
import { compararPorOrdemPositiva } from '../../../utils/ordemPontos';
import { coordenadaPonto, zonaUtmDoLevantamento } from '../coordenadas_mapa';
import type { MesaTrabalhoContext } from '../mesa_trabalho_context';

const CAMADA_OFFSET_TMP = 'offset-alinhamento';
const ID_ALINHAMENTO_TMP = 'alinhamento-selecionado';

const conectados = new WeakSet<HTMLElement>();
let contextoAtual: MesaTrabalhoContext | null = null;
let gravando = false;
let modoMultiplo = false;
/** Feições temporárias (alinhamento e offsets criados) a remover do canvas; o kit não tem "limpar camada de feições". */
const feicoesTmp = new Set<string>();

function obterCanvas(): any | null {
  return document.getElementById('mapa-triagem') as any;
}

function obterProximoIndiceVirtual(ctx: MesaTrabalhoContext): number {
  const todos = ctx.pontosList || [];
  const matId = ctx.currentMatriculaId;
  let maxNum = 0;
  for (const p of todos) {
    if (matId && String(p.matricula_id) !== String(matId)) continue;
    const match = String(p.nome_vertice || '').trim().match(/^V[-_]?(\d+)$/i);
    if (match) {
      const num = parseInt(match[1], 10);
      if (!isNaN(num) && num > maxNum) maxNum = num;
    }
  }
  return maxNum + 1;
}

function pontosDaSelecao(ctx: MesaTrabalhoContext): any[] {
  const todos = ctx.pontosList || [];
  if (!ctx.selectedPontoIds || ctx.selectedPontoIds.length < 2) return [];
  const matId = ctx.currentMatriculaId;
  return ctx.selectedPontoIds
    .map((id) => todos.find((p) => String(p.id) === String(id)))
    .filter((p): p is any => Boolean(p) && (!matId || String(p.matricula_id) === String(matId)))
    .sort(compararPorOrdemPositiva);
}

function pontosAtivosMatricula(ctx: MesaTrabalhoContext): any[] {
  const todos = ctx.pontosList || [];
  const matId = ctx.currentMatriculaId;
  return todos
    .filter((p) => (!matId || String(p.matricula_id) === String(matId)) && !p.ignorar_poligono && p.tipo_ponto !== 'B' && coordenadaPonto(p))
    .sort(compararPorOrdemPositiva);
}

/** Altitude elipsoidal média dos pontos (Manual SIGEF 3.3: altitude de referência da geometria analítica). */
function altitudeMedia(pontos: any[]): number {
  const alts = pontos
    .map((p) => {
      const v = p?.alt_corrigido ?? p?.alt;
      return v === null || v === undefined || v === '' ? NaN : Number(v);
    })
    .filter((v) => Number.isFinite(v));
  return alts.length > 0 ? alts.reduce((a, b) => a + b, 0) / alts.length : 0;
}

/** `[lat, lon, altitude]` de cada vértice de referência: o SGL do kit usa a altitude de cada um (Manual SIGEF 3.3). */
function referenciasAltitude(pontos: any[]): Array<[number, number, number]> {
  const refs: Array<[number, number, number]> = [];
  for (const p of pontos) {
    const c = coordenadaPonto(p);
    const v = p?.alt_corrigido ?? p?.alt;
    const alt = v === null || v === undefined || v === '' ? NaN : Number(v);
    if (c && Number.isFinite(alt)) refs.push([c.lat, c.lon, alt]);
  }
  return refs;
}

function limparCamadaTemporaria(canvas: any): void {
  feicoesTmp.add(`${CAMADA_OFFSET_TMP}\u0000${ID_ALINHAMENTO_TMP}`);
  for (const chave of feicoesTmp) {
    const [camadaId, id] = chave.split('\u0000');
    try {
      canvas?.removerFeicao?.(camadaId, id);
    } catch {
      // Feição já removida ou mapa destruído
    }
  }
  feicoesTmp.clear();
}

async function persistirOffsetDoKit(ctx: MesaTrabalhoContext, detalhe: any): Promise<void> {
  if (gravando) return;
  const levId = ctx.currentLevId;
  const matId = ctx.currentMatriculaId;
  if (!levId || !matId) {
    showToast('Selecione uma matrícula ativa para gravar os vértices virtuais.', 'info');
    return;
  }

  const { origem, criada, lado, metros } = detalhe || {};
  if (criada?.camadaId && criada?.id) feicoesTmp.add(`${criada.camadaId}\u0000${criada.id}`);
  const pontoIds: number[] | undefined = origem?.propriedades?.pontoIds;
  const ladoApi = lado === 'esquerda' ? 'ESQUERDA' : 'DIREITA';
  const startIdx = obterProximoIndiceVirtual(ctx);
  let fuso = zonaUtmDoLevantamento(ctx.pontosList) || 22;

  gravando = true;
  let inserido = false;
  try {
    showToast('Gravando vértices virtuais (padrão SIGEF)...', 'info');
    let verticesPayload: any[];

    if (Array.isArray(pontoIds) && pontoIds.length >= 2) {
      const resCalc = await fetch(`${API_BASE}/levantamentos/${levId}/matriculas/${matId}/vertices-virtuais/calcular-offset-lote`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ponto_ids: pontoIds,
          distancia: metros,
          lado: ladoApi,
          prefixo_nome: 'V',
          indice_inicial: startIdx
        })
      });
      const dataCalc = await resCalc.json().catch(() => ({}));
      if (!resCalc.ok) {
        throw new Error(typeof dataCalc.detail === 'string' ? dataCalc.detail : 'Erro ao calcular offset no servidor.');
      }
      // O fuso do cálculo é o dos pontos de apoio (único, validado no servidor): usar o mesmo ao gravar
      if (Number.isFinite(Number(dataCalc.fuso_utm)) && Number(dataCalc.fuso_utm) > 0) {
        fuso = Number(dataCalc.fuso_utm);
      }
      verticesPayload = dataCalc.resultados.map((r: any) => ({
        nome_vertice: r.nome,
        este: r.este,
        norte: r.norte,
        lat: r.lat ?? undefined,
        lon: r.lon ?? undefined,
        altitude: r.altitude,
        sigma_este: r.sigma_este,
        sigma_norte: r.sigma_norte,
        sigma_altitude: r.sigma_altitude,
        sigma_planimetrico: r.sigma_planimetrico,
        metodo: r.metodo
      }));
    } else {
      // Manual SIGEF 3.3: vértice por geometria analítica nasce de vértices posicionados diretamente. Sem pontos de
      // apoio não há incerteza nem altitude confiáveis para propagar; recusa e remove a feição criada no mapa.
      const canvasRecusa = obterCanvas();
      if (criada?.camadaId && criada?.id) canvasRecusa?.removerFeicao?.(criada.camadaId, criada.id);
      throw new Error('O offset precisa partir de vértices de apoio da matrícula (Manual SIGEF 3.3). Selecione os vértices e use Offset novamente.');
    }

    const resConf = await fetch(`${API_BASE}/levantamentos/${levId}/matriculas/${matId}/vertices-virtuais/confirmar-lote`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fuso_utm: fuso, vertices: verticesPayload })
    });
    const dataConf = await resConf.json().catch(() => ({}));
    if (!resConf.ok) {
      throw new Error(typeof dataConf.detail === 'string' ? dataConf.detail : 'Erro ao persistir vértices virtuais.');
    }

    showToast(`Sucesso! ${dataConf.total_inseridos} vértices virtuais criados com offset de ${Number(metros).toFixed(2)}m.`, 'success');
    if (Array.isArray(dataConf.renomeados) && dataConf.renomeados.length > 0) {
      const trocas = dataConf.renomeados.map((r: { de: string; para: string }) => `${r.de} → ${r.para}`).join(', ');
      showToast(`Nome já existente na matrícula, ajustado: ${trocas}`, 'info');
    }
    inserido = true;
  } catch (err: any) {
    showToast(err?.message || 'Falha ao gravar o offset.', 'error');
  } finally {
    gravando = false;
  }

  if (!inserido) return;
  const canvas = obterCanvas();
  if (canvas && !modoMultiplo) {
    canvas.definirFerramenta?.(null);
    limparCamadaTemporaria(canvas);
  }
  try {
    if (typeof ctx.loadLevantamentoDetails === 'function') {
      await ctx.loadLevantamentoDetails();
    }
  } catch {
    showToast('Vértices inseridos, mas não foi possível atualizar a tela. Recarregue o levantamento.', 'info');
  }
}

function conectarEventosKit(canvas: any): void {
  if (!canvas || conectados.has(canvas)) return;
  conectados.add(canvas);

  canvas.addEventListener('cad-feicao-offset', (ev: Event) => {
    const detalhe = (ev as CustomEvent).detail;
    if (contextoAtual) {
      void persistirOffsetDoKit(contextoAtual, detalhe);
    }
  });

  canvas.addEventListener('cad-offset-aviso', (ev: Event) => {
    const texto = (ev as CustomEvent)?.detail?.texto;
    if (texto) showToast(texto, 'info');
  });

  canvas.addEventListener('cad-offset-estado', (ev: Event) => {
    modoMultiplo = !!(ev as CustomEvent)?.detail?.multiplo;
  });

  canvas.addEventListener('cad-ferramenta', (ev: Event) => {
    const ferramenta = (ev as CustomEvent)?.detail?.ferramenta;
    if (ferramenta !== 'offset') {
      limparCamadaTemporaria(canvas);
    }
  });
}

export function desativarOffsetKit(): void {
  const canvas = obterCanvas();
  if (!canvas) return;
  if (canvas.ferramentaAtiva === 'offset') {
    canvas.definirFerramenta?.(null);
  }
  limparCamadaTemporaria(canvas);
}

function ativarFerramentaOffset(canvas: any): void {
  const r = canvas.definirFerramenta('offset');
  if (r && r.ok === false) showToast(`Não foi possível ativar o Offset${r.motivo ? ` (${r.motivo})` : ''}.`, 'info');
}

export function alternarOffsetKit(ctx: MesaTrabalhoContext): void {
  const canvas = obterCanvas();
  if (!canvas || typeof canvas.definirFerramenta !== 'function') {
    showToast('O mapa ainda não está pronto para a ferramenta de offset.', 'info');
    return;
  }

  contextoAtual = ctx;
  conectarEventosKit(canvas);

  if (canvas.ferramentaAtiva === 'offset') {
    desativarOffsetKit();
    return;
  }

  // Garante padrão oficial SIGEF (Elipsoide SGL) sempre ativo, na altitude média dos vértices de referência
  canvas.modoOffset = 'elipsoide';
  const pontosReferencia = pontosDaSelecao(ctx).length >= 2 ? pontosDaSelecao(ctx) : pontosAtivosMatricula(ctx);
  canvas.altitudeOffset = altitudeMedia(pontosReferencia);
  // Kit com altitude por vértice (propriedade ausente em versões anteriores: nesse caso vale só a média acima)
  canvas.referenciasAltitudeOffset = referenciasAltitude(pontosReferencia);

  const selecionados = pontosDaSelecao(ctx);
  if (selecionados.length >= 2) {
    const aviso = avisoContinuidadeAlinhamento(selecionados, ctx.pontosList || [], ctx.currentMatriculaId);
    if (aviso) showToast(aviso, 'info', 7000);

    const coords = selecionados.map(coordenadaPonto).filter((c): c is NonNullable<typeof c> => c !== null).map((c) => [c.lat, c.lon]);
    if (coords.length < 2) {
      showToast('Os vértices selecionados não possuem coordenadas válidas.', 'info');
      return;
    }

    canvas.definirFeicoes?.(CAMADA_OFFSET_TMP, [{
      id: ID_ALINHAMENTO_TMP,
      geometria: { tipo: 'LineString', coordenadas: coords },
      propriedades: { pontoIds: selecionados.map((p) => p.id) },
      estilo: { cor: '#10b981', espessura: 2, opacidade: 0.5 }
    }], { nome: 'Alinhamento Offset', visivel: true });

    canvas.selecionarFeicoes?.([{ camadaId: CAMADA_OFFSET_TMP, id: ID_ALINHAMENTO_TMP }]);
    ativarFerramentaOffset(canvas);
    return;
  }

  const perimetro = pontosAtivosMatricula(ctx);
  if (perimetro.length >= 2) {
    const coords = perimetro.map(coordenadaPonto).filter((c): c is NonNullable<typeof c> => c !== null).map((c) => [c.lat, c.lon]);
    canvas.definirFeicoes?.(CAMADA_OFFSET_TMP, [{
      id: ID_ALINHAMENTO_TMP,
      geometria: { tipo: 'LineString', coordenadas: coords },
      propriedades: { pontoIds: perimetro.map((p) => p.id) },
      estilo: { cor: '#10b981', espessura: 2, opacidade: 0.4 }
    }], { nome: 'Alinhamento Offset', visivel: true });
    ativarFerramentaOffset(canvas);
    return;
  }

  showToast('Selecione pelo menos 2 vértices (com Ctrl+Clique na tabela/mapa ou Caneta) para aplicar o Offset.', 'info');
}
