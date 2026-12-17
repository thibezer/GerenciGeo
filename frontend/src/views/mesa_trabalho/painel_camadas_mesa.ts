import L from 'leaflet';
import {
  converterCanvasLayerParaCamadaItem,
  MAPAS_BASE_PADRAO
} from '@thibezer/ui-components-kit/camadas';
import type { CamadaItem, FeicaoItem } from '@thibezer/ui-components-kit/camadas';
import type { MesaTrabalhoContext } from './mesa_trabalho_context';
import { coordenadasValidas } from './coordenadas_mapa';
import { bancoPontosDaMatricula, filtrarPorDesenhoAtivo, homologadosDaMatricula } from './pontos_visiveis';
import { showToast } from '../../utils';
import {
  CORES_PADRAO_CAMADA,
  MAPAS_BASE_CONFIG,
  construirFeicoesCamadas
} from './painel_camadas_helpers';

function atualizarEstiloCamadaNoMapa(layerManager: any, camadaId: string): void {
  const def = layerManager?.getLayerDef?.(camadaId);
  if (!def) return;
  if (def.tipo === 'grid') {
    layerManager.recriarCamadasDoTipo?.('grid');
    return;
  }
  layerManager.setLayerData?.(camadaId, def.dados ?? {});
}

export interface PainelCamadasMesaHandle {
  sincronizar: () => void;
  sincronizarSelecao: () => void;
  destruir: () => void;
}

export function inicializarPainelCamadasMesa(ctx: MesaTrabalhoContext): PainelCamadasMesaHandle {
  const painel = document.getElementById('painel-camadas-mesa') as any;
  const cad = ctx.mapaController;
  const layerManager = cad?.getLayerManager?.() || cad?.controller?.layerManager;

  if (!painel || !cad || !layerManager) {
    return {
      sincronizar: () => {},
      sincronizarSelecao: () => {},
      destruir: () => {}
    };
  }

  let sincronizando = false;
  let estadoInicialAplicado = false;
  let agendado = false;

  if (Array.isArray(MAPAS_BASE_PADRAO) && MAPAS_BASE_PADRAO.length > 0) {
    painel.mapasBase = MAPAS_BASE_PADRAO;
  }

  const aplicarMapaBaseNoCanvas = (mapaBaseId: string) => {
    if (!mapaBaseId) return;
    if (mapaBaseId === 'none') {
      cad.setLayerVisibility?.('satelite', false);
      return;
    }
    const cfg = MAPAS_BASE_CONFIG[mapaBaseId];
    if (cfg) {
      layerManager.setLayerData?.('satelite', cfg);
    }
    cad.setLayerVisibility?.('satelite', true);
  };

  const aplicarEstadoPersistidoInicial = () => {
    if (estadoInicialAplicado) return;
    estadoInicialAplicado = true;

    const camadasPainel: CamadaItem[] = Array.isArray(painel.camadas) ? painel.camadas : [];
    for (const c of camadasPainel) {
      const def = layerManager.getLayerDef?.(c.id);
      if (!def) continue;
      if (typeof c.visible === 'boolean' && c.visible !== def.visivel) {
        cad.setLayerVisibility?.(c.id, c.visible);
      }
      if (typeof c.opacity === 'number' && Number.isFinite(c.opacity) && Math.abs(c.opacity - def.opacidade) > 0.005) {
        cad.setLayerOpacity?.(c.id, c.opacity);
      }
      if (typeof c.locked === 'boolean' && c.locked !== def.bloqueada) {
        layerManager.setLayerBlocked?.(c.id, c.locked);
      }
      let estiloAlterado = false;
      if (c.color && c.color !== (def.estilo?.corPrimaria || CORES_PADRAO_CAMADA[c.id])) {
        def.estilo = { ...(def.estilo || {}), corPrimaria: c.color };
        estiloAlterado = true;
      }
      if (typeof c.strokeWidth === 'number' && Number.isFinite(c.strokeWidth) && c.strokeWidth !== def.estilo?.espessuraLinha) {
        def.estilo = { ...(def.estilo || {}), espessuraLinha: c.strokeWidth };
        estiloAlterado = true;
      }
      if (typeof c.dashArray === 'string' && c.dashArray !== (def.estilo?.dashArray ?? '')) {
        def.estilo = { ...(def.estilo || {}), dashArray: c.dashArray };
        estiloAlterado = true;
      }
      if (estiloAlterado) {
        atualizarEstiloCamadaNoMapa(layerManager, c.id);
      }
    }

    if (painel.mapaBaseAtivo && painel.mapaBaseAtivo !== 'google_satelite') {
      aplicarMapaBaseNoCanvas(painel.mapaBaseAtivo);
    }
  };

  const sincronizarSelecao = () => {
    const ids: string[] = (ctx.selectedPontoIds || []).map(id => `ponto:${id}`);
    if (ctx.selectedSegmentoId != null) {
      ids.push(`seg:${ctx.selectedSegmentoId}`);
    }
    if (typeof painel.selecionarFeicoes === 'function') {
      painel.selecionarFeicoes(ids, false);
    }
  };

  const sincronizar = () => {
    if (sincronizando) return;
    sincronizando = true;
    try {
      const layersRaw = (layerManager.getLayers?.() || [])
        .slice()
        .sort((a: any, b: any) => (b.zIndex ?? 0) - (a.zIndex ?? 0));

      const camadas: CamadaItem[] = layersRaw.map((layer: any) => {
        const item = converterCanvasLayerParaCamadaItem(layer);
        if (!layer.estilo?.corPrimaria && CORES_PADRAO_CAMADA[layer.id]) {
          item.color = CORES_PADRAO_CAMADA[layer.id];
        }
        if (typeof layer.estilo?.espessuraLinha === 'number') {
          item.strokeWidth = layer.estilo.espessuraLinha;
        }
        if (typeof layer.estilo?.dashArray === 'string') {
          item.dashArray = layer.estilo.dashArray;
        }
        return item;
      });

      const feicoes = construirFeicoesCamadas(ctx);
      if (typeof painel.definirCamadas === 'function') {
        painel.definirCamadas(camadas, feicoes);
      }
      aplicarEstadoPersistidoInicial();
      sincronizarSelecao();
    } finally {
      sincronizando = false;
    }
  };

  const agendarSincronizacao = () => {
    if (sincronizando || agendado) return;
    agendado = true;
    queueMicrotask(() => {
      agendado = false;
      sincronizar();
    });
  };

  const enquadrarCoordenadas = (coords: { lat: number; lon: number }[]) => {
    const map = ctx.triagemMap;
    if (!map || coords.length === 0) return;
    if (coords.length === 1) {
      map.setView([coords[0].lat, coords[0].lon], Math.max(map.getZoom(), 19), { animate: true });
      return;
    }
    const bounds = L.latLngBounds(coords.map(c => [c.lat, c.lon] as [number, number]));
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [45, 45], maxZoom: 20 });
    }
  };

  const onVisibilidade = (e: Event) => {
    const { camadaId, visivel } = (e as CustomEvent).detail || {};
    if (!camadaId || typeof visivel !== 'boolean') return;
    sincronizando = true;
    try {
      cad.setLayerVisibility?.(camadaId, visivel);
    } finally {
      sincronizando = false;
    }
  };

  const onBloqueio = (e: Event) => {
    const { camadaId, bloqueado } = (e as CustomEvent).detail || {};
    if (!camadaId || typeof bloqueado !== 'boolean') return;
    sincronizando = true;
    try {
      layerManager.setLayerBlocked?.(camadaId, bloqueado);
    } finally {
      sincronizando = false;
    }
  };

  const onOpacidade = (e: Event) => {
    const { camadaId, opacidade } = (e as CustomEvent).detail || {};
    if (!camadaId || typeof opacidade !== 'number') return;
    sincronizando = true;
    try {
      cad.setLayerOpacity?.(camadaId, opacidade);
    } finally {
      sincronizando = false;
    }
  };

  const onCor = (e: Event) => {
    const { camadaId, cor } = (e as CustomEvent).detail || {};
    if (!camadaId || !cor) return;
    const def = layerManager.getLayerDef?.(camadaId);
    if (!def) return;
    sincronizando = true;
    try {
      def.estilo = { ...(def.estilo || {}), corPrimaria: cor };
      atualizarEstiloCamadaNoMapa(layerManager, camadaId);
    } finally {
      sincronizando = false;
    }
  };

  const onTracado = (e: Event) => {
    const { camadaId, strokeWidth, dashArray } = (e as CustomEvent).detail || {};
    if (!camadaId) return;
    const def = layerManager.getLayerDef?.(camadaId);
    if (!def) return;
    sincronizando = true;
    try {
      def.estilo = {
        ...(def.estilo || {}),
        ...(typeof strokeWidth === 'number' ? { espessuraLinha: strokeWidth } : {}),
        ...(typeof dashArray === 'string' ? { dashArray } : {})
      };
      atualizarEstiloCamadaNoMapa(layerManager, camadaId);
    } finally {
      sincronizando = false;
    }
  };

  const onReordenadas = (e: Event) => {
    const camadasOrdenadas: CamadaItem[] = (e as CustomEvent).detail?.camadas || [];
    if (!Array.isArray(camadasOrdenadas) || camadasOrdenadas.length === 0) return;
    sincronizando = true;
    try {
      const total = camadasOrdenadas.length;
      camadasOrdenadas.forEach((c, idx) => {
        const z = 200 + (total - idx) * 40;
        layerManager.setLayerZIndex?.(c.id, z);
      });
    } finally {
      sincronizando = false;
    }
  };

  const onEnquadrarCamada = (e: Event) => {
    const { camadaId } = (e as CustomEvent).detail || {};
    if (!camadaId) return;
    if (camadaId === 'vizinhos') {
      const pts: any[] = [];
      (ctx.confrontantesList || []).forEach(c => {
        if (Array.isArray(c?.pontos)) pts.push(...c.pontos);
      });
      if (ctx.pontosVizinhosList?.length) pts.push(...ctx.pontosVizinhosList);
      enquadrarCoordenadas(coordenadasValidas(pts));
      return;
    }
    if (camadaId === 'homologados' || camadaId === 'homologados-pontos') {
      const hom = ctx.bancoPontosExibido ? bancoPontosDaMatricula(ctx) : homologadosDaMatricula(ctx);
      enquadrarCoordenadas(coordenadasValidas(hom));
      return;
    }
    const ptsAtivos = ctx.currentMatriculaId ? filtrarPorDesenhoAtivo(ctx, ctx.pontosList || []) : (ctx.pontosList || []);
    enquadrarCoordenadas(coordenadasValidas(ptsAtivos));
  };

  const onMapaBaseAlterado = (e: Event) => {
    const { mapaBaseId } = (e as CustomEvent).detail || {};
    if (!mapaBaseId) return;
    sincronizando = true;
    try {
      aplicarMapaBaseNoCanvas(mapaBaseId);
    } finally {
      sincronizando = false;
    }
  };

  const onFeicoesSelecionadas = (e: Event) => {
    const detail = (e as CustomEvent).detail || {};
    const feicoesSel: FeicaoItem[] = Array.isArray(detail.feicoes)
      ? detail.feicoes
      : detail.feicao
        ? [detail.feicao]
        : [];
    if (feicoesSel.length === 0) return;

    const pontoIds: number[] = [];
    let primeiroSegId: string | null = null;
    let outroId: string | null = null;

    for (const f of feicoesSel) {
      if (!f?.id) continue;
      if (f.id.startsWith('ponto:')) {
        const num = Number(f.id.slice(6));
        if (Number.isFinite(num)) pontoIds.push(num);
      } else if (f.id.startsWith('seg:') && !primeiroSegId) {
        primeiroSegId = f.id.slice(4);
      } else if (!outroId && (f.id.startsWith('conf:') || f.id.startsWith('hom:'))) {
        outroId = f.id.split(':')[1] || null;
      }
    }

    if (pontoIds.length === 1 && !primeiroSegId) {
      ctx.cliqueVerticeMapa?.(pontoIds[0]);
      return;
    }
    if (pontoIds.length > 1) {
      ctx.selectedSegmentoId = null;
      ctx.selectedSegmento = null;
      ctx.selectedPontoIds = pontoIds;
      ctx.lastSelectedPontoId = pontoIds[pontoIds.length - 1];
      if ('pontosSelecionados' in cad) cad.pontosSelecionados = pontoIds;
      ctx.atualizarDestaqueLinhasTabela();
      ctx.atualizarPainelPropriedades?.();
      return;
    }
    if (primeiroSegId) {
      const seg = (ctx.segmentosList || []).find(s =>
        String(s.id ?? `${s.ponto_inicio_id}-${s.ponto_fim_id}`) === primeiroSegId
      );
      if (seg) {
        ctx.selectSegmentoFromMapa?.(seg);
        return;
      }
    }
    if (outroId) {
      cad.destacarElemento?.(outroId, { pan: true, duracaoMs: 3000 });
    }
  };

  const onEnquadrarFeicao = (e: Event) => {
    const { feicaoId } = (e as CustomEvent).detail || {};
    if (!feicaoId || typeof feicaoId !== 'string') return;
    if (feicaoId.startsWith('ponto:') || feicaoId.startsWith('hom:') || feicaoId.startsWith('conf:')) {
      const rawId = feicaoId.split(':')[1];
      if (rawId) {
        cad.destacarElemento?.(rawId, { pan: true, zoom: 20, duracaoMs: 3500 });
      }
      return;
    }
    if (feicaoId.startsWith('seg:')) {
      const segId = feicaoId.slice(4);
      const seg = (ctx.segmentosList || []).find(s =>
        String(s.id ?? `${s.ponto_inicio_id}-${s.ponto_fim_id}`) === segId
      );
      if (seg) {
        const pIni = (ctx.pontosList || []).find(p => String(p.id) === String(seg.ponto_inicio_id));
        const pFim = (ctx.pontosList || []).find(p => String(p.id) === String(seg.ponto_fim_id));
        enquadrarCoordenadas(coordenadasValidas([pIni, pFim]));
      }
    }
  };

  const onCamadaExcluida = () => {
    showToast('As camadas padrão do levantamento não podem ser excluídas; oculte-as pelo ícone de olho.', 'info');
    agendarSincronizacao();
  };

  const onCamadaAdicionar = () => {
    showToast('As camadas da Mesa Geodésica são gerenciadas automaticamente pelo levantamento.', 'info');
    agendarSincronizacao();
  };

  painel.addEventListener('ui-camada-visibilidade', onVisibilidade);
  painel.addEventListener('ui-camada-bloqueio', onBloqueio);
  painel.addEventListener('ui-camada-opacidade', onOpacidade);
  painel.addEventListener('ui-camada-cor', onCor);
  painel.addEventListener('ui-camada-tracado', onTracado);
  painel.addEventListener('ui-camadas-reordenadas', onReordenadas);
  painel.addEventListener('ui-camada-enquadrar', onEnquadrarCamada);
  painel.addEventListener('ui-mapa-base-alterado', onMapaBaseAlterado);
  painel.addEventListener('ui-feicao-selecionada', onFeicoesSelecionadas);
  painel.addEventListener('ui-feicoes-selecionadas', onFeicoesSelecionadas);
  painel.addEventListener('ui-feicao-enquadrar', onEnquadrarFeicao);
  painel.addEventListener('ui-camada-excluida', onCamadaExcluida);
  painel.addEventListener('ui-camada-adicionar', onCamadaAdicionar);
  painel.addEventListener('ui-camada-grupo-adicionar', onCamadaAdicionar);

  const desinscreverLayerManager = typeof layerManager.onChange === 'function'
    ? layerManager.onChange(() => agendarSincronizacao())
    : () => {};

  sincronizar();

  return {
    sincronizar: agendarSincronizacao,
    sincronizarSelecao,
    destruir: () => {
      desinscreverLayerManager();
      painel.removeEventListener('ui-camada-visibilidade', onVisibilidade);
      painel.removeEventListener('ui-camada-bloqueio', onBloqueio);
      painel.removeEventListener('ui-camada-opacidade', onOpacidade);
      painel.removeEventListener('ui-camada-cor', onCor);
      painel.removeEventListener('ui-camada-tracado', onTracado);
      painel.removeEventListener('ui-camadas-reordenadas', onReordenadas);
      painel.removeEventListener('ui-camada-enquadrar', onEnquadrarCamada);
      painel.removeEventListener('ui-mapa-base-alterado', onMapaBaseAlterado);
      painel.removeEventListener('ui-feicao-selecionada', onFeicoesSelecionadas);
      painel.removeEventListener('ui-feicoes-selecionadas', onFeicoesSelecionadas);
      painel.removeEventListener('ui-feicao-enquadrar', onEnquadrarFeicao);
      painel.removeEventListener('ui-camada-excluida', onCamadaExcluida);
      painel.removeEventListener('ui-camada-adicionar', onCamadaAdicionar);
      painel.removeEventListener('ui-camada-grupo-adicionar', onCamadaAdicionar);
    }
  };
}
