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
          <span id="dash-resumo" class="text-[10px] font-mono text-white/40 hidden sm:inline" aria-live="polite"></span>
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
           <div id="map-estado" class="absolute inset-0 z-[500] flex items-center justify-center bg-[#111113]/70 backdrop-blur-[2px] pointer-events-none transition-opacity duration-300" role="status" aria-live="polite">
             <span id="map-estado-msg" class="px-3 py-1.5 rounded-technical bg-black/60 border border-white/10 text-[11px] font-mono text-white/70">Carregando imóveis...</span>
           </div>
        </div>

      </div>
    </div>
  `;
}
