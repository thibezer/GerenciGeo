import type { FeicaoItem } from '@thibezer/ui-components-kit/camadas';
import type { MesaTrabalhoContext } from './mesa_trabalho_context';
import { coordenadaPonto } from './coordenadas_mapa';
import { bancoPontosDaMatricula, filtrarPorDesenhoAtivo, homologadosDaMatricula } from './pontos_visiveis';

export interface ConfigMapaBase {
  url: string;
  subdomains: string[];
  attribution: string;
}

export const MAPAS_BASE_CONFIG: Record<string, ConfigMapaBase> = {
  google_satelite: {
    url: 'https://{s}.google.com/vt/lyrs=s,h&x={x}&y={y}&z={z}',
    subdomains: ['mt0', 'mt1', 'mt2', 'mt3'],
    attribution: 'Google Satélite'
  },
  google_satelite_puro: {
    url: 'https://{s}.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
    subdomains: ['mt0', 'mt1', 'mt2', 'mt3'],
    attribution: 'Google Satélite'
  },
  satelite: {
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    subdomains: [],
    attribution: 'Esri World Imagery'
  },
  osm: {
    url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    subdomains: ['a', 'b', 'c'],
    attribution: 'OpenStreetMap'
  },
  topografia: {
    url: 'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png',
    subdomains: ['a', 'b', 'c'],
    attribution: 'OpenTopoMap'
  },
  dark: {
    url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
    subdomains: ['a', 'b', 'c', 'd'],
    attribution: 'CartoDB Dark'
  }
};

export const CORES_PADRAO_CAMADA: Record<string, string> = {
  satelite: '#38bdf8',
  sigef: '#10b981',
  homologados: '#f59e0b',
  'homologados-pontos': '#f59e0b',
  perimetro: '#00f5a0',
  vizinhos: '#a855f7',
  vertices: '#00f5a0',
  grade: '#2dd4bf'
};

export function corDoPonto(p: any): string {
  const tipo = String(p?.tipo_ponto || p?.tipo || '').toUpperCase();
  if (tipo === 'M') return '#6366f1';
  if (tipo === 'B') return '#f43f5e';
  if (tipo === 'V') return '#fbbf24';
  return '#00f5a0';
}

export function construirFeicoesCamadas(ctx: Partial<MesaTrabalhoContext>): FeicaoItem[] {
  const feicoes: FeicaoItem[] = [];
  const desativados = ctx.arquivosDesativadosList || [];

  let pontosMat = (ctx.currentMatriculaId && ctx.obterPontosParaOrdenacao)
    ? ctx.obterPontosParaOrdenacao()
    : (ctx.pontosList || []).filter(p => p && !desativados.includes(p.arquivo_origem));
  if (ctx.currentMatriculaId) {
    pontosMat = filtrarPorDesenhoAtivo(ctx as MesaTrabalhoContext, pontosMat);
  }

  const mapaPontos = new Map<string, any>();
  for (const p of (ctx.pontosList || [])) {
    if (p && p.id != null) mapaPontos.set(String(p.id), p);
  }

  for (const p of pontosMat) {
    const coord = coordenadaPonto(p);
    if (!coord || p?.id == null) continue;
    feicoes.push({
      id: `ponto:${p.id}`,
      name: p.nome_vertice || p.codigo_completo || `Ponto ${p.id}`,
      layerId: 'vertices',
      type: 'Point',
      color: corDoPonto(p),
      coordinates: [coord.lat, coord.lon],
      properties: {
        tipo: p.tipo_ponto || p.tipo || 'P',
        status: p.status_ponto || 'BRUTO'
      }
    });
  }

  const segmentosMat = ctx.currentMatriculaId
    ? filtrarPorDesenhoAtivo(ctx as MesaTrabalhoContext, ctx.segmentosList || [])
    : (ctx.segmentosList || []);

  for (const seg of segmentosMat) {
    if (!seg) continue;
    const pIni = mapaPontos.get(String(seg.ponto_inicio_id));
    const pFim = mapaPontos.get(String(seg.ponto_fim_id));
    const cIni = coordenadaPonto(pIni);
    const cFim = coordenadaPonto(pFim);
    if (!cIni || !cFim) continue;
    const segId = seg.id != null ? seg.id : `${seg.ponto_inicio_id}-${seg.ponto_fim_id}`;
    const nomeIni = pIni?.nome_vertice || String(seg.ponto_inicio_id);
    const nomeFim = pFim?.nome_vertice || String(seg.ponto_fim_id);
    feicoes.push({
      id: `seg:${segId}`,
      name: `${nomeIni} → ${nomeFim}`,
      layerId: 'perimetro',
      type: 'LineString',
      color: seg.tipo_limite_sigef === 'LN1' ? '#3b82f6' : '#00f5a0',
      coordinates: [[cIni.lat, cIni.lon], [cFim.lat, cFim.lon]]
    });
  }

  for (const conf of (ctx.confrontantesList || [])) {
    if (!conf || conf.id == null) continue;
    feicoes.push({
      id: `conf:${conf.id}`,
      name: conf.nome_propriedade || conf.nome || `Confrontante ${conf.id}`,
      layerId: 'vizinhos',
      type: 'Polygon',
      color: '#a855f7'
    });
  }

  const bancoMat = bancoPontosDaMatricula(ctx as MesaTrabalhoContext);
  const homologados = (ctx.bancoPontosExibido && bancoMat.length > 0)
    ? bancoMat
    : homologadosDaMatricula(ctx as MesaTrabalhoContext);

  homologados.forEach((bp: any, idx: number) => {
    if (!bp) return;
    const coord = coordenadaPonto(bp);
    const bpId = bp.id ?? idx;
    feicoes.push({
      id: `hom:${bpId}`,
      name: bp.codigo_completo || bp.nome_vertice || `Marco ${bpId}`,
      layerId: 'homologados-pontos',
      type: 'Point',
      color: '#f59e0b',
      coordinates: coord ? [coord.lat, coord.lon] : undefined
    });
  });

  return feicoes;
}
