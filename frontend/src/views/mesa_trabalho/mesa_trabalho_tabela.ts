/**
 * Componente de Geração de HTML Dinâmico para as Tabelas da Mesa de Trabalho
 * 
 * Contém funções puras que formatam e montam a marcação HTML para os vértices,
 * divisas/segmentos, auditoria de translação geodésica e logs do histórico de campo.
 */

import { escapeHtml } from '../../utils';
import type { Ponto as PontoApp } from '../../types';
import { coordenadaPonto } from './coordenadas_mapa';

// Interface auxiliar para os pontos (campos comuns vêm do Ponto oficial de types.ts)
interface Ponto extends PontoApp {
  nome_vertice: string;
  nome_original?: string;
  alt?: number;
  alt_original?: number;
  e_original?: number;
  n_original?: number;
  e_corrigido?: number;
  n_corrigido?: number;
  lat_corrigido?: number;
  lon_corrigido?: number;
  alt_corrigido?: number;
  sigma_e?: number;
  sigma_n?: number;
  sigma_z?: number;
  status_ponto?: string;
  ponto_vizinho?: number;
}

export const obterCorArquivo = (nomeArquivo: string): string => {
  if (!nomeArquivo) return '#ffffff';
  let hash = 0;
  for (let i = 0; i < nomeArquivo.length; i++) {
    hash = nomeArquivo.charCodeAt(i) + ((hash << 5) - hash);
  }
  const hue = Math.abs(hash) % 360;
  return `hsl(${hue}, 75%, 55%)`;
};



/**
 * Renderiza uma linha de auditoria (Deltas horizontais em mm)
 */
export const renderAuditoriaTranslacaoHtml = (
  p: Ponto,
  latLonToUTM: (lat: number, lon: number) => { e: number; n: number }
): string => {
  let originalE = '-';
  let originalN = '-';
  let corrE = '-';
  let corrN = '-';
  
  let devE = '0.0';
  let devN = '0.0';
  let devH = '0.0';

  const altCorr = p.alt_corrigido ?? p.alt;
  const altOrig = p.alt_original;
  const calcularDevH = (): string => {
    if (altCorr == null || altOrig == null) return '0.0';
    const dH = (Number(altCorr) - Number(altOrig)) * 1000;
    return dH >= 0 ? '+' + dH.toFixed(1) : dH.toFixed(1);
  };

  if (p.e_corrigido !== undefined && p.e_corrigido !== null && p.n_corrigido !== undefined && p.n_corrigido !== null) {
     corrE = p.e_corrigido.toFixed(3);
     corrN = p.n_corrigido.toFixed(3);

     if (p.e_original != null && p.n_original != null) {
        originalE = p.e_original.toFixed(3);
        originalN = p.n_original.toFixed(3);

        const dE = (p.e_corrigido - p.e_original) * 1000;
        const dN = (p.n_corrigido - p.n_original) * 1000;

        devE = dE >= 0 ? '+' + dE.toFixed(1) : dE.toFixed(1);
        devN = dN >= 0 ? '+' + dN.toFixed(1) : dN.toFixed(1);
        devH = calcularDevH();
     }
  } else {
     const coord = coordenadaPonto(p);
     if (coord) {
       const utmCorr = latLonToUTM(coord.lat, coord.lon);
       corrE = utmCorr.e.toFixed(3);
       corrN = utmCorr.n.toFixed(3);

       if (p.e_original != null && p.n_original != null) {
          originalE = p.e_original.toFixed(3);
          originalN = p.n_original.toFixed(3);

          const dE = (utmCorr.e - p.e_original) * 1000;
          const dN = (utmCorr.n - p.n_original) * 1000;

          devE = dE >= 0 ? '+' + dE.toFixed(1) : dE.toFixed(1);
          devN = dN >= 0 ? '+' + dN.toFixed(1) : dN.toFixed(1);
          devH = calcularDevH();
       }
     }
  }

  return `
    <tr class="hover:bg-white/[0.02] border-b border-white/5 font-sans text-xs">
      <td class="px-4 py-2.5 text-white text-xs">${escapeHtml(p.nome_vertice)}</td>
      <td class="px-2 py-2.5 text-right text-xs text-white/40 tabular-nums">${originalE}<br/><span class="text-[10px]">${originalN}</span></td>
      <td class="px-2 py-2.5 text-right text-xs text-mint-vibrant/90 tabular-nums">${corrE}<br/><span class="text-[10px] text-mint-vibrant/70">${corrN}</span></td>
      <td class="px-2 py-2.5 text-right text-xs ${parseFloat(devE) === 0 ? 'text-white/30' : 'text-blue-400'} tabular-nums">${devE}mm</td>
      <td class="px-2 py-2.5 text-right text-xs ${parseFloat(devN) === 0 ? 'text-white/30' : 'text-blue-400'} tabular-nums">${devN}mm</td>
      <td class="px-2 py-2.5 text-right text-xs ${parseFloat(devH) === 0 ? 'text-white/30' : 'text-blue-400'} tabular-nums">${devH}mm</td>
    </tr>
  `;
};

/**
 * Renderiza um evento individual na linha do tempo do Histórico e Auditoria de Campo
 */
export const renderHistoricoTimelineHtml = (log: any): string => {
  let icone = 'info';
  let corIcone = 'text-blue-400 bg-blue-500/10 border-blue-500/20';
  
  if (log.tipo_evento === 'IMPORTACAO_TXT') {
    icone = 'file-up';
    corIcone = 'text-mint-vibrant bg-mint-vibrant/10 border-mint-vibrant/20';
  } else if (log.tipo_evento === 'EXCLUSAO_PONTO') {
    icone = 'trash-2';
    corIcone = 'text-red-400 bg-red-500/10 border-red-500/20';
  } else if (log.tipo_evento === 'CORRECAO_TRANSLACAO') {
    icone = 'refresh-cw';
    corIcone = 'text-blue-400 bg-blue-500/10 border-blue-500/20';
  } else if (log.tipo_evento === 'EDICAO_METODO') {
    icone = 'edit-3';
    corIcone = 'text-yellow-400 bg-yellow-500/10 border-yellow-500/20';
  } else if (log.tipo_evento === 'ALTERACAO_BASE') {
    icone = 'link-2';
    corIcone = 'text-purple-400 bg-purple-500/10 border-purple-500/20';
  } else if (log.tipo_evento === 'CORRECAO_PONTO') {
    icone = 'crosshair';
    corIcone = 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20';
  }

  const dataFormatada = new Date(log.timestamp).toLocaleString('pt-BR');
  let extraDetailsHtml = '';
  
  if (log.dados_detalhados && Object.keys(log.dados_detalhados).length > 0) {
     extraDetailsHtml = `
       <details class="mt-2 text-[10px] text-white/40 cursor-pointer outline-none">
         <summary class="hover:text-white/60 select-none font-medium">Ver detalhes estruturados</summary>
         <pre class="mt-1 p-2 bg-[#0c1510]/80 border border-white/5 rounded text-[10px] text-mint-vibrant/80 font-mono overflow-x-auto max-w-full">${JSON.stringify(log.dados_detalhados, null, 2)}</pre>
       </details>
     `;
  }

  return `
    <div class="flex items-start gap-4 p-4 border border-white/5 bg-white/[0.01] hover:bg-white/[0.02] rounded-technical transition-colors group text-left">
      <div class="w-8 h-8 rounded-full border flex items-center justify-center shrink-0 ${corIcone} transition-transform group-hover:scale-105">
        <i data-lucide="${icone}" class="w-4 h-4"></i>
      </div>
      <div class="flex-1 min-w-0">
        <div class="flex justify-between items-start gap-2">
          <span class="text-[10px] font-bold tracking-wider uppercase text-white/30 font-mono">${log.tipo_evento}</span>
          <span class="text-[9px] text-white/30 font-mono">${dataFormatada}</span>
        </div>
        <h5 class="text-xs font-bold text-white mt-1 leading-relaxed">${escapeHtml(log.descricao)}</h5>
        ${extraDetailsHtml}
      </div>
    </div>
  `;
};
