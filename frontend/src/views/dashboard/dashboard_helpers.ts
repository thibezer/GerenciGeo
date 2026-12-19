/**
 * dashboard_helpers.ts — Controles personalizados do Leaflet e manipuladores de UI do Dashboard.
 */
import L from 'leaflet';
import { escapeHtml } from '../../utils';
import type { ImovelGeo } from './dashboard_service';

const ICONE_TELA_CHEIA = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin: 7px;"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/></svg>`;
const ICONE_SAIR_TELA_CHEIA = `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin: 7px;"><path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"/></svg>`;
const ICONE_ESCUDO = `<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`;

/** Indicador de Norte Geográfico estilizado */
export const NorthArrowControl = L.Control.extend({
  options: { position: 'topright' },
  onAdd: function () {
    const div = L.DomUtil.create('div', 'leaflet-bar leaflet-control leaflet-north-arrow');
    div.style.cssText =
      'background:rgba(17,17,19,.82);backdrop-filter:blur(12px);border:1px solid rgba(255,255,255,.08);color:#00E08A;border-radius:6px;display:flex;align-items:center;justify-content:center;width:32px;height:32px;';
    div.title = 'Norte Geográfico';
    div.setAttribute('role', 'img');
    div.setAttribute('aria-label', 'Norte geográfico');
    div.innerHTML = `
      <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:9px;font-weight:bold;font-family:var(--geo-font-sans),sans-serif;gap:1px;">
        <span>N</span>
        <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="3" x2="12" y2="21"/><polyline points="19 10 12 3 5 10"/></svg>
      </div>`;
    return div;
  }
});

/** Controle de Tela Cheia (botão ou tecla Esc para sair) */
export const FullscreenControl = L.Control.extend({
  options: { position: 'topleft' },
  onAdd: function (map: L.Map) {
    const btn = L.DomUtil.create('a', 'leaflet-bar leaflet-control') as HTMLAnchorElement;
    btn.href = '#';
    btn.setAttribute('role', 'button');
    btn.style.cssText = 'display:flex;align-items:center;justify-content:center;background:rgba(12,21,16,.8);';

    const aplicar = (ativo: boolean) => {
      btn.innerHTML = ativo ? ICONE_SAIR_TELA_CHEIA : ICONE_TELA_CHEIA;
      btn.title = ativo ? 'Sair da Tela Cheia (Esc)' : 'Tela Cheia';
      btn.setAttribute('aria-label', btn.title);
    };
    const alternar = (forcar?: boolean) => {
      const container = document.getElementById('map-container');
      if (!container) return;
      const ativo = forcar ?? !container.classList.contains('map-fullscreen');
      container.classList.toggle('map-fullscreen', ativo);
      aplicar(ativo);
      setTimeout(() => {
        try { map.invalidateSize(); } catch { /* mapa já removido */ }
      }, 100);
    };

    aplicar(false);
    L.DomEvent.disableClickPropagation(btn);
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      alternar();
    });

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && document.getElementById('map-container')?.classList.contains('map-fullscreen')) {
        alternar(false);
      }
    };
    document.addEventListener('keydown', onKey);
    map.on('unload', () => document.removeEventListener('keydown', onKey));
    return btn;
  }
});

/** Enquadra o mapa para exibir todos os imóveis cadastrados simultaneamente */
export const enquadrarTodosImoveis = (map: L.Map, localLayersGroup: L.LayerGroup) => {
  const layers = localLayersGroup.getLayers();
  if (layers.length === 0) return;
  try {
    const bounds = L.featureGroup(layers).getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 17 });
  } catch (err) {
    console.warn('[Dashboard] Erro ao enquadrar todas as geometrias:', err);
  }
};

export interface PainelImoveisAcoes {
  onFocar: (id: number) => void;
  onShapefile: (m: ImovelGeo) => void;
}

/**
 * Painel flutuante de imóveis locais: recolhível, com busca, enquadramento global e atalho de Shapefile.
 * Sem handlers inline: os cliques usam delegação de eventos.
 */
export const criarPainelCamadasLocaisControl = (
  map: L.Map,
  imoveis: ImovelGeo[],
  localLayersGroup: L.LayerGroup,
  acoes: PainelImoveisAcoes
) => {
  const CamadasLocaisControl = L.Control.extend({
    options: { position: 'topright' },
    onAdd: function () {
      const container = L.DomUtil.create('div', 'leaflet-bar leaflet-control dashboard-camadas-control');
      container.style.cssText =
        'background:rgba(10,16,13,.92);border:1px solid rgba(255,255,255,.12);border-radius:8px;box-shadow:0 10px 25px -5px rgba(0,0,0,.4);backdrop-filter:blur(12px);overflow:hidden;';

      let recolhido = localStorage.getItem('gerencigeo_dashboard_camadas_collapsed') === 'true';
      let filtro = '';

      const linhas = (): string => {
        const f = filtro.trim().toLowerCase();
        const lista = f
          ? imoveis.filter(m => `${m.nome_propriedade} ${m.numero_matricula}`.toLowerCase().includes(f))
          : imoveis;
        if (lista.length === 0) {
          return `<p class="text-[10px] text-white/40 text-center py-3 m-0">Nenhum imóvel encontrado</p>`;
        }
        return lista.map(m => `
          <div class="flex justify-between items-center gap-2 hover:bg-white/[0.04] p-1.5 rounded transition-all">
            <button type="button" data-focar="${m.id}" class="text-left min-w-0 flex-1 cursor-pointer bg-transparent border-0 p-0" title="Focar no imóvel">
              <span class="block font-bold text-[10px] text-white/90 hover:text-mint-vibrant truncate">${escapeHtml(m.nome_propriedade)}</span>
              <span class="block text-[9px] text-white/40 truncate">Mat. ${escapeHtml(String(m.numero_matricula))}</span>
            </button>
            <button type="button" data-shp="${m.id}" class="bg-mint-vibrant/10 hover:bg-mint-vibrant text-mint-vibrant hover:text-forest-deep px-1.5 py-0.5 rounded text-[9px] font-mono border border-mint-vibrant/25 hover:border-transparent transition-all cursor-pointer shrink-0 font-bold" title="Exportar Shapefile (.ZIP)" aria-label="Exportar Shapefile de ${escapeHtml(m.nome_propriedade)}">SHP</button>
          </div>`).join('');
      };

      const render = () => {
        if (recolhido) {
          container.style.width = 'auto';
          container.style.padding = '4px 8px';
          container.innerHTML = `
            <button type="button" data-toggle class="flex items-center gap-1.5 text-mint-vibrant hover:text-white font-mono text-[10px] font-bold cursor-pointer py-1 bg-transparent border-0" title="Expandir lista de imóveis" aria-expanded="false">
              ${ICONE_ESCUDO}<span>Imóveis (${imoveis.length})</span>
            </button>`;
          return;
        }
        container.style.width = '250px';
        container.style.padding = '10px 12px';
        const busca = imoveis.length > 5
          ? `<input type="search" data-busca value="${escapeHtml(filtro)}" placeholder="Buscar nome ou matrícula" aria-label="Buscar imóvel" class="w-full mb-2 px-2 py-1 text-[10px] rounded bg-black/40 border border-white/10 text-white placeholder:text-white/30 outline-none focus:border-mint-vibrant/50" />`
          : '';
        container.innerHTML = `
          <div class="text-white text-xs font-mono select-none">
            <div class="flex items-center justify-between border-b border-white/10 pb-1.5 mb-2">
              <p class="text-[9px] uppercase tracking-widest text-mint-vibrant font-bold flex items-center gap-1 m-0">${ICONE_ESCUDO} Imóveis locais (${imoveis.length})</p>
              <div class="flex items-center gap-1">
                <button type="button" data-fit class="text-white/40 hover:text-mint-vibrant p-0.5 rounded cursor-pointer bg-transparent border-0" title="Enquadrar todos os imóveis" aria-label="Enquadrar todos os imóveis">
                  <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="3"/><line x1="12" y1="2" x2="12" y2="4"/><line x1="12" y1="20" x2="12" y2="22"/><line x1="2" y1="12" x2="4" y2="12"/><line x1="20" y1="12" x2="22" y2="12"/></svg>
                </button>
                <button type="button" data-toggle class="text-white/40 hover:text-white p-0.5 rounded cursor-pointer bg-transparent border-0" title="Minimizar painel" aria-label="Minimizar painel" aria-expanded="true">
                  <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>
                </button>
              </div>
            </div>
            ${busca}
            <div data-lista class="max-h-[220px] overflow-y-auto pr-1 flex flex-col gap-1">${linhas()}</div>
          </div>`;
      };

      container.addEventListener('click', (e) => {
        const alvo = (e.target as HTMLElement).closest<HTMLElement>('[data-toggle],[data-fit],[data-focar],[data-shp]');
        if (!alvo) return;
        e.preventDefault();
        if (alvo.hasAttribute('data-toggle')) {
          recolhido = !recolhido;
          localStorage.setItem('gerencigeo_dashboard_camadas_collapsed', String(recolhido));
          render();
        } else if (alvo.hasAttribute('data-fit')) {
          enquadrarTodosImoveis(map, localLayersGroup);
        } else if (alvo.hasAttribute('data-focar')) {
          acoes.onFocar(Number(alvo.getAttribute('data-focar')));
        } else {
          const m = imoveis.find(x => x.id === Number(alvo.getAttribute('data-shp')));
          if (m) acoes.onShapefile(m);
        }
      });

      // Busca: atualiza só a lista (mantém foco no campo)
      container.addEventListener('input', (e) => {
        const el = e.target as HTMLInputElement;
        if (!el.hasAttribute('data-busca')) return;
        filtro = el.value;
        const lista = container.querySelector('[data-lista]');
        if (lista) lista.innerHTML = linhas();
      });

      render();
      L.DomEvent.disableClickPropagation(container);
      L.DomEvent.disableScrollPropagation(container);
      return container;
    }
  });

  return new CamadasLocaisControl();
};
