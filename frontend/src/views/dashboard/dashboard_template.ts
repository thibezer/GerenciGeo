/**
 * dashboard_template.ts — Marcação HTML da tela Panorama Operacional / Dashboard.
 */
export function renderDashboardTemplate(): string {
  return `
    <div class="space-y-2 animate-in fade-in slide-in-from-bottom-4 duration-500 flex flex-col h-full">
      <!-- Topo Comprimido (Ultra Baixo) -->
      <div class="flex justify-between items-center h-7 sm:h-8 border-b border-white/5 pb-1 sm:pb-1.5 order-first shrink-0">
        <div class="flex items-center gap-2">
          <h2 class="text-sm sm:text-base font-bold tracking-tight text-white leading-none">Panorama Operacional</h2>
        </div>
        <div class="flex items-center gap-2 text-right">
          <span class="text-[9px] font-mono text-white/20 uppercase tracking-widest hidden sm:inline">Status da API</span>
          <ui-badge id="api-status" variante="sucesso">Conectando...</ui-badge>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-2.5 sm:gap-3 flex-1 lg:h-[calc(100vh-80px)] lg:max-h-[calc(100vh-80px)] order-2">
        <!-- Leaflet Map Container -->
        <div class="glass-card bg-[#111113] h-[400px] sm:h-[450px] lg:h-full relative overflow-hidden border-white/5" id="map-container">
           <div id="map" class="w-full h-full"></div>
        </div>

      </div>
    </div>

    <!-- Modal de Detalhes de Parcela SIGEF -->
    <ui-modal id="parcel-modal" titulo="Informações da Parcela SIGEF" tamanho="medio">
      <div id="modal-content" class="p-4 text-xs space-y-4">
         <p class="text-white/40 text-center py-4">Carregando dados da parcela...</p>
      </div>
      <div id="modal-footer" slot="rodape" class="flex items-center justify-between w-full gap-2 hidden">
         <a id="sigef-shp-link" target="_blank" rel="noopener noreferrer" class="btn-secondary text-xs py-1.5 px-3 flex items-center gap-1.5 text-mint-vibrant border-mint-vibrant/30 hover:bg-mint-vibrant/10">
            <i data-lucide="download" class="w-3.5 h-3.5"></i>
            Shapefile (.ZIP)
         </a>
         <a id="sigef-link" target="_blank" rel="noopener noreferrer" class="btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5">
            <i data-lucide="external-link" class="w-3.5 h-3.5"></i>
            Abrir no SIGEF/INCRA
         </a>
      </div>
    </ui-modal>

  `;
}
