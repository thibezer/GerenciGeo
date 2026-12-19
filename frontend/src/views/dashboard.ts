/**
 * views/dashboard.ts — Controller do Panorama Operacional / Dashboard.
 */
import L from 'leaflet';
import type { RouteDef } from '../types';
import { showToast, escapeHtml } from '../utils';
import { renderDashboardTemplate } from './dashboard/dashboard_template';
import {
  fetchStatus,
  fetchGeometrias,
  downloadLocalShapefile,
  type ImovelGeo
} from './dashboard/dashboard_service';
import {
  NorthArrowControl,
  FullscreenControl,
  enquadrarTodosImoveis,
  criarPainelCamadasLocaisControl
} from './dashboard/dashboard_helpers';
import { consultarSigefNoMapa } from '../utils/sigef_popup';

let mapInstance: L.Map | null = null;

export const dashboardRoute: RouteDef = {
  render: () => renderDashboardTemplate(),
  setup: () => {
    // 1. Status da API
    fetchStatus()
      .then(data => {
        const el = document.getElementById('api-status');
        if (el) {
          el.textContent = data.status.toUpperCase();
          el.setAttribute('variante', 'sucesso');
        }
      })
      .catch(() => {
        const el = document.getElementById('api-status');
        if (el) {
          el.textContent = 'OFFLINE';
          el.setAttribute('variante', 'erro');
        }
      });

    // 2. Configuração Inicial do Mapa Leaflet
    let defaultCenter: [number, number] = [-23.7661, -53.3204];
    let defaultZoom = 14;
    const savedCenter = localStorage.getItem('gerencigeo_dashboard_center');
    const savedZoom = localStorage.getItem('gerencigeo_dashboard_zoom');
    let hasSavedPosition = false;

    if (savedCenter) {
      try {
        const c = JSON.parse(savedCenter);
        if (Array.isArray(c) && c.length === 2 && c.every(n => Number.isFinite(n))) {
          defaultCenter = [c[0], c[1]];
          hasSavedPosition = true;
        }
      } catch { /* posição inválida: usa padrão */ }
    }
    const zoomNum = parseInt(savedZoom ?? '', 10);
    if (Number.isFinite(zoomNum)) {
      defaultZoom = zoomNum;
      hasSavedPosition = true;
    }

    const map = L.map('map', {
      maxZoom: 24
    }).setView(defaultCenter, defaultZoom);
    mapInstance = map;

    // Salva a posição/zoom do mapa ao movimentar com proteção anti-desmontagem
    map.on('moveend', () => {
      try {
        if (!map || !(map as any)._mapPane) return;
        const center = map.getCenter();
        localStorage.setItem('gerencigeo_dashboard_center', JSON.stringify([center.lat, center.lng]));
      } catch (e) {}
    });
    map.on('zoomend', () => {
      try {
        if (!map || !(map as any)._mapPane) return;
        localStorage.setItem('gerencigeo_dashboard_zoom', map.getZoom().toString());
      } catch (e) {}
    });

    // Controles de escala, norte e tela cheia
    L.control.scale({ metric: true, imperial: false, position: 'bottomleft' }).addTo(map);
    new NorthArrowControl().addTo(map);
    new FullscreenControl().addTo(map);

    // Panes e Camadas Base
    map.createPane('overlayPane');
    const overlayPane = map.getPane('overlayPane');
    if (overlayPane) {
      overlayPane.style.zIndex = '650';
      overlayPane.style.pointerEvents = 'none';
    }

    // Tooltip e popup sempre acima da camada SIGEF (overlayPane = 650)
    const tooltipPane = map.getPane('tooltipPane');
    if (tooltipPane) tooltipPane.style.zIndex = '700';
    const popupPane = map.getPane('popupPane');
    if (popupPane) popupPane.style.zIndex = '710';

    // Google Satellite Hybrid
    L.tileLayer('https://{s}.google.com/vt/lyrs=s,h&x={x}&y={y}&z={z}', {
      maxZoom: 24,
      maxNativeZoom: 20,
      subdomains: ['mt0', 'mt1', 'mt2', 'mt3'],
      attribution: 'Google Maps',
      keepBuffer: 16,
      updateWhenZooming: false,
      updateWhenIdle: true
    }).addTo(map);

    // Camada WMS SIGEF/INCRA (Geoportal Oficial INCRA / GeoServer)
    const sigef = L.tileLayer.wms('https://geoportal.incra.gov.br/geoserver/wms', {
      layers: 'geonode:sigef_geo',
      format: 'image/png',
      transparent: true,
      version: '1.1.1',
      pane: 'overlayPane',
      attribution: 'INCRA/SIGEF',
      className: 'sigef-wms-layer',
      keepBuffer: 8,
      updateWhenZooming: false,
      updateWhenIdle: true
    }).addTo(map);

    const overlayMaps: { [key: string]: L.Layer } = {
      "Imóveis SIGEF (Oficial)": sigef
    };

    // Controle de camadas nativo do Leaflet inicia recolhido para não poluir visualmente
    const layersControl = L.control.layers(undefined, overlayMaps, { collapsed: true }).addTo(map);

    // 3. Consulta GetFeatureInfo do SIGEF (Módulo Unificado)
    map.on('click', async (e: L.LeafletMouseEvent) => {
      if (!map.hasLayer(sigef)) return;
      await consultarSigefNoMapa(map, e);
    });

    // 4. Geometrias dos Imóveis Locais e Camadas
    const localLayersGroup = L.layerGroup().addTo(map);
    layersControl.addOverlay(localLayersGroup, 'Nossos Imóveis');
    const poligonos = new Map<number, L.Polygon>();
    let painel: L.Control | null = null;

    const estadoEl = document.getElementById('map-estado');
    const estadoMsg = document.getElementById('map-estado-msg');
    const resumoEl = document.getElementById('dash-resumo');
    const mostrarEstado = (msg: string | null) => {
      if (!estadoEl || !estadoMsg) return;
      estadoEl.style.opacity = msg ? '1' : '0';
      if (msg) estadoMsg.textContent = msg;
    };

    const focarImovel = (id: number) => {
      const poly = poligonos.get(id);
      if (!poly) return;
      map.fitBounds(poly.getBounds(), { padding: [50, 50], maxZoom: 18 });
      poly.openPopup();
    };

    const montarPopup = (item: ImovelGeo): HTMLElement => {
      const areaHa = Number(item.area_ha);
      const area = Number.isFinite(areaHa) && areaHa > 0
        ? areaHa.toLocaleString('pt-BR', { minimumFractionDigits: 4, maximumFractionDigits: 4 })
        : '—';
      const local = [item.municipio, item.uf].filter(Boolean).map(v => escapeHtml(String(v))).join('/') || '—';
      const el = document.createElement('div');
      el.className = 'p-3 font-sans min-w-[220px] text-white';
      el.innerHTML = `
        <h4 class="text-xs font-mono uppercase tracking-widest text-mint-vibrant font-bold mb-1">${escapeHtml(item.nome_propriedade || '')}</h4>
        <div class="space-y-1 my-2 py-2 border-t border-b border-white/5 text-[11px]">
          <p class="text-white/60">Matrícula: <strong class="text-white font-mono font-medium">${escapeHtml(String(item.numero_matricula ?? ''))}</strong></p>
          <p class="text-white/60">Área CCIR: <strong class="text-white font-mono font-medium">${area} ha</strong></p>
          <p class="text-white/60">Local: <strong class="text-white font-medium">${local}</strong></p>
        </div>
        <button type="button" class="w-full bg-mint-vibrant/20 hover:bg-mint-vibrant/40 border border-mint-vibrant/40 text-mint-vibrant hover:text-white text-[10px] font-mono uppercase tracking-wider font-bold py-2 px-3 rounded shadow transition-all duration-300 flex items-center justify-center gap-1.5 cursor-pointer">
          <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
          Shapefile (.ZIP)
        </button>`;
      el.querySelector('button')?.addEventListener('click', () => baixarShapefile(item));
      return el;
    };

    const baixarShapefile = (m: ImovelGeo) => {
      downloadLocalShapefile(m.levantamento_id, m.id, String(m.numero_matricula));
      showToast(`Gerando Shapefile da matrícula ${m.numero_matricula}...`, 'info');
    };

    const estiloBase = { color: '#10b981', weight: 2, fillColor: '#10b981', fillOpacity: 0.15 };

    const processarGeometrias = (dados: ImovelGeo[]) => {
      if (mapInstance !== map) return; // tela já foi trocada
      const imoveis = (dados || []).filter(i => Array.isArray(i.coordenadas) && i.coordenadas.length >= 3);

      localLayersGroup.clearLayers();
      poligonos.clear();
      if (painel) { map.removeControl(painel); painel = null; }

      if (imoveis.length === 0) {
        if (resumoEl) resumoEl.textContent = '';
        mostrarEstado('Nenhum imóvel com poligonal cadastrado');
        return;
      }

      imoveis.forEach(item => {
        const latLons = item.coordenadas.map(c => [c.lat, c.lon] as [number, number]);
        const polygon = L.polygon(latLons, { ...estiloBase, className: 'local-parcel-polygon' });
        polygon.on('mouseover', () => polygon.setStyle({ fillOpacity: 0.35, weight: 3, color: '#059669' }));
        polygon.on('mouseout', () => polygon.setStyle({ fillOpacity: 0.15, weight: 2, color: '#10b981' }));
        polygon.bindTooltip(escapeHtml(item.nome_propriedade || ''), { sticky: true, direction: 'top' });
        polygon.bindPopup(montarPopup(item), { className: 'glass-popup', maxWidth: 300 });
        poligonos.set(item.id, polygon);
        localLayersGroup.addLayer(polygon);
      });

      const totalHa = imoveis.reduce((acc, i) => acc + (Number(i.area_ha) || 0), 0);
      if (resumoEl) {
        resumoEl.textContent = `${imoveis.length} ${imoveis.length === 1 ? 'imóvel' : 'imóveis'} · ${totalHa.toLocaleString('pt-BR', { maximumFractionDigits: 2 })} ha`;
      }
      mostrarEstado(null);

      // Sem posição memorizada pelo usuário, enquadra todos os imóveis
      if (!hasSavedPosition) enquadrarTodosImoveis(map, localLayersGroup);

      painel = criarPainelCamadasLocaisControl(map, imoveis, localLayersGroup, {
        onFocar: focarImovel,
        onShapefile: baixarShapefile
      });
      map.addControl(painel);
    };

    fetchGeometrias()
      .then(data => {
        localStorage.setItem('gerencigeo_cached_geometrias', JSON.stringify(data));
        processarGeometrias(data);
      })
      .catch(err => {
        console.error('[Dashboard] Erro ao carregar geometrias:', err);
        const cached = localStorage.getItem('gerencigeo_cached_geometrias');
        if (cached) {
          try {
            processarGeometrias(JSON.parse(cached));
            showToast('Modo offline: geometrias carregadas do cache local.', 'info');
            return;
          } catch (e) {
            console.error('Erro ao converter dados de cache:', e);
          }
        }
        mostrarEstado('Não foi possível carregar os imóveis');
        showToast('Falha ao carregar os imóveis do mapa.', 'error');
      });
  },
  cleanup: () => {
    if (mapInstance) {
      try {
        mapInstance.off();
        mapInstance.remove();
      } catch (e) {
        console.warn("[Dashboard] Erro ao remover mapa no cleanup:", e);
      }
      mapInstance = null;
    }
  }
};
