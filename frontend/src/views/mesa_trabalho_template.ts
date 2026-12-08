/**
 * Componente de Template Estático para a Mesa de Trabalho do GerenciGeo
 * 
 * Contém todo o layout HTML inicial, cabeçalho sticky, mapa Leaflet, dropzones,
 * barras de ferramentas, tabelas inferiores e modais de override e controle.
 */
export const METODOS_SIGEF_OPTIONS = `
    <option value="PG1">PG1 - Posicionamento GNSS - Relativo</option>
    <option value="PG2">PG2 - Posicionamento GNSS - Absoluto</option>
    <option value="PT1">PT1 - Poligonação</option>
    <option value="PT2">PT2 - Irradiação</option>
`;

export const REGIMES_BENS_OPTIONS = `
    <option value="Comunhão Parcial de Bens">Comunhão Parcial de Bens</option>
    <option value="Comunhão Universal de Bens">Comunhão Universal de Bens</option>
    <option value="Separação Total de Bens">Separação Total de Bens</option>
    <option value="Separação Obrigatória de Bens">Separação Obrigatória de Bens</option>
`;

export const renderMesaTrabalho = (): string => {
  return `
    <div class="workspace-wrapper animate-in fade-in duration-300">
      <header class="ribbon-master-container">
        <!-- Camada 1 — App Bar (Application Menu Bar) -->
        <div id="ribbon-layer1" class="ribbon-layer1">

          <div class="rl1-qat">
            <button class="rl1-btn" id="btn-voltar-lista" title="Voltar para levantamentos (Esc)" type="button">
              <i data-lucide="chevron-left"></i><span>Voltar</span>
            </button>
            <button class="rl1-btn" id="btn-salvar-rascunho" title="Salvar rascunho (Ctrl+S)" type="button">
              <i data-lucide="save"></i><span>Salvar</span>
            </button>
            
            <div class="rl1-separator"></div>
            
            <!-- Botões de Navegação Global -->
            <button class="rl1-btn" id="nav-btn-dashboard" title="Dashboard" type="button">
              <i data-lucide="layout-dashboard"></i><span>Dashboard</span>
            </button>
            <button class="rl1-btn" id="nav-btn-clientes" title="Clientes" type="button">
              <i data-lucide="users"></i><span>Clientes</span>
            </button>
            <button class="rl1-btn active" id="nav-btn-levantamentos" title="Levantamentos" type="button">
              <i data-lucide="map-pin"></i><span>Levantamentos</span>
            </button>
            <button class="rl1-btn" id="nav-btn-propriedades" title="Propriedades" type="button">
              <i data-lucide="home"></i><span>Propriedades</span>
            </button>
            <button class="rl1-btn" id="nav-btn-hgo" title="Organizador HGO" type="button">
              <i data-lucide="folder-tree"></i><span>HGO</span>
            </button>
            <button class="rl1-btn" id="nav-btn-fronteira" title="Área de Fronteira" type="button">
              <i data-lucide="file-check"></i><span>Fronteira</span>
            </button>
            <button class="rl1-btn" id="nav-btn-ccir" title="Banco CCIR" type="button">
              <i data-lucide="database"></i><span>CCIR</span>
            </button>
            <button class="rl1-btn" id="nav-btn-configuracoes" title="Configurações" type="button">
              <i data-lucide="settings"></i><span>Configurações</span>
            </button>
          </div>
          <div class="rl1-spacer"></div>
          <div class="rl1-context">
            <label class="rl1-select-label" for="select-fuso-ribbon">Fuso</label>
            <select id="select-fuso-ribbon" class="rl1-select bg-[#0c1510] text-white" title="Fuso UTM">
              <option value="21" class="bg-[#0c1510]">21S</option>
              <option value="22" class="bg-[#0c1510]" selected>22S</option>
              <option value="23" class="bg-[#0c1510]">23S</option>
              <option value="24" class="bg-[#0c1510]">24S</option>
              <option value="25" class="bg-[#0c1510]">25S</option>
            </select>
            <label class="rl1-select-label" for="select-matricula-ribbon">Matrícula</label>
            <select id="select-matricula-ribbon" class="rl1-select bg-[#0c1510] text-white" title="Matrícula Ativa">
              <option value="" class="bg-[#0c1510]">Selecione...</option>
            </select>
            <button id="btn-gerenciar-desenhos-ribbon" type="button" class="rl1-btn rl1-btn-desenhos" title="Ligar ou separar matrículas com o mesmo desenho">
              <i data-lucide="link-2" class="w-3.5 h-3.5 text-mint-vibrant"></i><span id="txt-btn-desenhos-ribbon">Desenhos</span>
            </button>
          </div>
          <div class="rl1-separator"></div>
          <div class="rl1-user">
            <div class="rl1-avatar" id="avatar-user" title="Administrador">AD</div>
          </div>
        </div>

        <!-- Camada 2 — Metadados do Projeto -->
        <div id="ribbon-layer2" class="ribbon-layer2">
          <span class="rl2-prop-name" id="txt-nome-propriedade">Carregando...</span>
          <span class="rl2-badge status-ativo text-[9px] px-2 py-0.5 rounded-full font-mono uppercase font-semibold tracking-wider border border-mint-vibrant/25 bg-mint-vibrant/10 text-mint-vibrant" id="badge-status-lev">—</span>
          <div class="rl2-sep"></div>
          <span class="rl2-meta-item">
            <span class="rl2-meta-label">Cliente:</span>
            <span class="rl2-meta-value" id="txt-nome-cliente">—</span>
          </span>
          <div class="rl2-sep"></div>
          <span class="rl2-meta-item">
            <span class="rl2-meta-label">CAR:</span>
            <span class="rl2-meta-value font-mono" id="txt-codigo-car">—</span>
          </span>
          <div class="rl2-sep"></div>
          <span class="rl2-meta-item">
            <span class="rl2-meta-label">Área medida:</span>
            <span class="rl2-meta-value font-mono" id="txt-area-medida">—</span>
          </span>
          <div class="rl2-sep"></div>
          <span class="rl2-meta-item">
            <span class="rl2-meta-label">TRT:</span>
            <span class="rl2-meta-value font-mono" id="txt-numero-trt">—</span>
          </span>
        </div>

        <!-- Camada 3 — Ribbon Oficial dos Componentes (@thibezer/ui-components-kit) -->
        <ui-ribbon id="mesa-ribbon" aba-ativa="geoprocessamento" class="mesa-ribbon-custom"></ui-ribbon>

        <!-- Elementos de ponte e compatibilidade de eventos/upload -->
        <div id="mesa-ribbon-compat-bridge" class="hidden" style="display: none !important;" aria-hidden="true">
          <input type="file" id="input-csv-vizinho" class="hidden" accept=".csv,.CSV,.ods,.ODS" multiple />
          <button type="button" id="btn-drop-arquivos"></button>
          <button type="button" id="btn-processar-lote"></button>
          <button type="button" id="btn-importar-csv-vizinho"></button>
          <button type="button" id="btn-toggle-vizinhos-mapa"></button>
          <button type="button" id="btn-limpar-vizinhos"></button>
          <button type="button" id="btn-modo-utm"></button>
          <button type="button" id="btn-modo-geo"></button>
          <button type="button" id="btn-download-rinex-zip"></button>
          <button type="button" id="btn-toggle-fonte-pontos">
            <span id="txt-fonte-pontos">Fonte: Campo</span>
            <i id="icon-fonte-pontos"></i>
          </button>
          <button type="button" id="btn-consolidar-pontos-utm"></button>
          <button type="button" id="btn-exportar-planilha-sigef"></button>
          <button type="button" id="btn-exportar-kml"></button>
          <button type="button" id="btn-unificar-sigef"></button>
          <button type="button" id="btn-exportar-tabela-csv"></button>
          <button type="button" id="btn-exportar-cad"></button>
          <button type="button" id="btn-importar-cad"></button>
          <button type="button" id="btn-reordenar-caminhamento"></button>
          <button type="button" id="btn-override-base-manual"></button>
          <button type="button" id="btn-sincronizar-nuvem"></button>
          <button type="button" id="btn-arquivar-projeto-seguro"></button>
          <button type="button" id="btn-calcular-confrontantes"></button>
          <button type="button" id="btn-ativar-reordenacao"></button>
          <button type="button" id="btn-verificar-sigmas"></button>
          <button type="button" id="btn-limpar-dados-levantamento"></button>
        </div>
      </header>

      <main class="workspace-body">
        <!-- PAINEL DE PROPRIEDADES LATERAL (AutoCAD Style) -->
        <aside class="props-panel" id="painel-propriedades">
          <div class="props-panel-header">
            <span class="props-panel-title"> Propriedades</span>
            <button class="props-panel-toggle" id="btn-toggle-props" title="Recolher painel" type="button">
              <i data-lucide="chevron-left"></i>
            </button>
          </div>
          
          <div class="props-panel-body" id="props-panel-content">
            <!-- Renderizado dinamicamente via JS de acordo com a seleção -->
          </div>

          <!-- ORDENADOR MANUAL (Exibido na barra lateral durante a etapa Organizador de Perímetro) -->
          <div class="props-panel-body" id="props-panel-ordenador" style="display: none; flex: 1; flex-direction: column; height: 100%; min-height: 0; overflow: hidden; padding: 8px;">
            <div class="flex flex-col flex-1 min-h-0" id="container-reordenar-manual" style="display: flex; flex-direction: column; height: 100%; min-height: 0; overflow: hidden;">
              
              <!-- Barra de Ações Rápidas: Desfazer / Refazer (Ctrl+Z) e Unificar Sobrepostos -->
              <div class="flex items-center justify-between gap-1 mb-1.5 shrink-0 text-[9px]">
                <div class="flex items-center gap-1">
                  <button class="flex items-center gap-1 bg-white/5 hover:bg-mint-vibrant/20 text-white/80 hover:text-mint-vibrant px-1.5 py-0.5 rounded transition-all font-mono text-[9px] border border-white/10 opacity-30 cursor-not-allowed" id="btn-historico-undo" type="button" title="Desfazer alteração (Ctrl+Z)">
                    <i data-lucide="rotate-ccw" class="w-3 h-3 text-mint-vibrant"></i>
                    <span>Desfazer</span>
                  </button>
                  <button class="flex items-center gap-1 bg-white/5 hover:bg-mint-vibrant/20 text-white/80 hover:text-mint-vibrant px-1.5 py-0.5 rounded transition-all font-mono text-[9px] border border-white/10 opacity-30 cursor-not-allowed" id="btn-historico-redo" type="button" title="Refazer alteração (Ctrl+Y)">
                    <i data-lucide="rotate-cw" class="w-3 h-3 text-mint-vibrant"></i>
                    <span>Refazer</span>
                  </button>
                </div>
                <button class="flex items-center gap-1 bg-amber-500/10 hover:bg-amber-500/20 text-amber-300 hover:text-amber-200 px-1.5 py-0.5 rounded transition-all font-mono text-[9px] border border-amber-500/20" id="btn-unificar-sobrepostos" type="button" title="Detectar e unificar vértices nas mesmas coordenadas">
                  <i data-lucide="layers" class="w-3 h-3 text-amber-400"></i>
                  <span>Sobrepostos</span>
                </button>
              </div>

              <div class="relative w-full mb-1.5 shrink-0">
                <input type="text" id="input-search-ordenador" placeholder="Pesquisar ponto..." class="w-full bg-white/5 border border-white/10 hover:border-mint-vibrant/30 focus:border-mint-vibrant focus:ring-mint-vibrant/20 rounded px-2 py-0.5 text-[11px] text-white placeholder-white/30 focus:outline-none transition-all font-mono" />
                <span class="absolute right-2 top-1/2 -translate-y-1/2 text-white/20 hover:text-mint-vibrant cursor-pointer transition-colors font-bold text-xs" id="btn-clear-search-ordenador" title="Limpar pesquisa">×</span>
              </div>

              <div class="mb-1.5 shrink-0 text-[9px]">
                <button class="flex items-center justify-center gap-1.5 w-full bg-white/5 hover:bg-mint-vibrant/10 text-white hover:text-mint-vibrant px-2 py-1 rounded transition-all font-bold border border-white/10" id="btn-toggle-clique-sequencial" type="button" title="Ativar clique sequencial no mapa para enfileirar pontos">
                  <i data-lucide="play" class="w-3 h-3 text-mint-vibrant" id="icon-clique-sequencial"></i>
                  <span id="txt-clique-sequencial" class="font-mono text-[8.5px]">Caminhar Clique</span>
                </button>
              </div>

              <div class="flex items-center justify-between gap-1.5 mb-1.5 shrink-0 text-[9px]">
                <button class="flex items-center gap-1 bg-white/5 hover:bg-mint-vibrant/10 text-white hover:text-mint-vibrant px-1.5 py-0.5 rounded transition-all font-bold border border-white/10 w-1/2 justify-center" id="btn-inverter-sentido-ordenador" type="button" title="Inverter a ordem de caminhamento do perímetro inteiro">
                  <i data-lucide="rotate-cw" class="w-3 h-3 text-mint-vibrant"></i>
                  <span class="font-mono text-[8.5px]">Inverter Sentido</span>
                </button>
                <button class="flex items-center gap-1 bg-white/5 hover:bg-mint-vibrant/10 text-white hover:text-mint-vibrant px-1.5 py-0.5 rounded transition-all font-bold border border-white/10 w-1/2 justify-center" id="btn-auto-ordenar-vizinho" type="button" title="Sugerir ordem automática baseada em distância (Nearest Neighbor)">
                  <i data-lucide="sparkles" class="w-3 h-3 text-mint-vibrant"></i>
                  <span class="font-mono text-[8.5px]">Sugerir Ordem</span>
                </button>
              </div>

              <div class="mb-1.5 shrink-0 text-[9px]">
                <button class="flex items-center justify-center gap-1 w-full bg-white/5 hover:bg-mint-vibrant/10 text-white hover:text-mint-vibrant px-1.5 py-0.5 rounded transition-all font-bold border border-white/10" id="btn-definir-inicio-norte" type="button" title="Rotaciona a numeração para começar no vértice mais ao Norte, sem alterar a ordem relativa">
                  <i data-lucide="compass" class="w-3 h-3 text-mint-vibrant"></i>
                  <span class="font-mono text-[8.5px]">Iniciar pelo Norte</span>
                </button>
              </div>
              
              <div class="flex items-center justify-between gap-1.5 mb-1.5 shrink-0 text-[9px]" id="painel-acoes-travamento">
                <button class="flex items-center gap-1 bg-amber-500/10 hover:bg-amber-500/20 text-amber-200 hover:text-amber-100 px-1.5 py-0.5 rounded transition-all font-bold border border-amber-500/20 w-1/2 justify-center" id="btn-travar-sequencia-pontos" type="button" title="Travar os pontos selecionados em uma sequência fixa contígua">
                  <i data-lucide="lock" class="w-3 h-3 text-amber-400"></i>
                  <span class="font-mono text-[8.5px]">Travar Sequência</span>
                </button>
                <button class="flex items-center gap-1 bg-white/5 hover:bg-white/10 text-white/60 hover:text-white px-1.5 py-0.5 rounded transition-all font-bold border border-white/10 w-1/2 justify-center" id="btn-destravar-sequencia-pontos" type="button" title="Destravar pontos selecionados de suas sequências">
                  <i data-lucide="unlock" class="w-3 h-3 text-white/50"></i>
                  <span class="font-mono text-[8.5px]">Destravar</span>
                </button>
              </div>
              
              <div class="overflow-y-auto space-y-0.5 pr-1 border border-white/5 bg-[#0c1510]/20 rounded p-1 flex-1 min-h-0" id="lista-reordenar-simplificada" style="flex: 1; overflow-y: auto; min-height: 120px;">
                <div class="text-white/20 p-4 text-center text-xs">Carregando pontos...</div>
              </div>

              <button class="btn-primary w-full py-1 mt-1.5 text-[11px] font-bold flex items-center justify-center gap-1 shrink-0" id="btn-salvar-ordem-simplificada" type="button">
                <i data-lucide="save" class="w-3.5 h-3.5"></i>
                Salvar Ordem
              </button>
            </div>
          </div>
          
          <div class="props-panel-footer hidden" id="props-panel-actions">
            <button class="btn-primary text-xs w-full" id="btn-props-salvar" type="button">Salvar Alterações</button>
            <button class="btn-secondary text-xs w-full" id="btn-props-descartar" type="button">Descartar</button>
          </div>
          <!-- Alça de Redimensionamento Lateral (Resizer) -->
          <div class="props-panel-resizer" id="props-panel-resizer"></div>
        </aside>

        <!-- ÁREA DE TRABALHO PRINCIPAL (Centro/Direita) -->
        <div class="workspace-main-content">

          <!-- Superior: Mapa Leaflet (Comum a Geoprocessamento e Cartório) -->
          <div class="map-container-wrapper relative" id="container-mapa-leaflet-parent">
             <!-- Banner de Numeração Sugerida INCRA -->
             <div id="banner-sugestao-numeracao" class="bg-forest-deep/40 border border-white/5 px-4 py-1.5 text-[10px] flex items-center justify-between text-xs hidden animate-in slide-in-from-top duration-300">
               <div class="flex items-center gap-2 text-white/80">
                 <i data-lucide="lightbulb" class="w-3.5 h-3.5 text-mint-vibrant animate-pulse"></i>
                 <span><strong>Próximos Vértices INCRA:</strong> Marcos: <span id="sugestao-m" class="font-mono text-mint-vibrant font-bold">-</span> | Pontos: <span id="sugestao-p" class="font-mono text-mint-vibrant font-bold">-</span> | Virtuais: <span id="sugestao-v" class="font-mono text-mint-vibrant font-bold">-</span></span>
               </div>
               <span class="text-[8px] font-mono text-white/20 uppercase tracking-widest">Baseado no Banco de Pontos</span>
             </div>
             <!-- Toolbar Flutuante do Mapa (Caneta de Seleção e Camadas de Cartório) -->
             <div class="absolute top-3 right-[58px] z-[400] flex items-center gap-1.5 bg-[#0c1510]/85 backdrop-blur-md border border-white/10 p-1 rounded-technical shadow-2xl" id="map-cad-floating-toolbar">
               <button id="btn-mapa-caneta-flutuante" class="btn-mapa-edicao px-2 py-1 text-white/70 hover:text-mint-vibrant hover:bg-white/10 rounded transition-all flex items-center gap-1.5 text-xs font-bold border border-white/5" type="button" title="Caneta de Seleção Poligonal (Atalho: P)">
                 <i data-lucide="pen-tool" class="w-3.5 h-3.5 text-mint-vibrant"></i>
                 <span>Caneta</span>
               </button>
                <button id="btn-mapa-offset-flutuante" class="btn-mapa-edicao px-2 py-1 text-white/70 hover:text-emerald-400 hover:bg-white/10 rounded transition-all flex items-center gap-1.5 text-xs font-bold border border-white/5" type="button" title="Offset CAD - Deslocamento Paralelo (Atalho: O)">
                  <i data-lucide="git-commit" class="w-3.5 h-3.5 text-emerald-400"></i>
                  <span>Offset</span>
                </button>
                 <button id="btn-mapa-divisao-flutuante" class="btn-mapa-edicao px-2 py-1 text-white/70 hover:text-amber-400 hover:bg-white/10 rounded transition-all flex items-center gap-1.5 text-xs font-bold border border-white/5" type="button" title="Divisão de Lotes por Área / Offset (Atalho: D)">
                   <i data-lucide="scissors" class="w-3.5 h-3.5 text-amber-400"></i>
                   <span>Dividir</span>
                 </button>
                <button id="btn-mapa-vvirtual-flutuante" class="btn-mapa-edicao px-2 py-1 text-white/70 hover:text-emerald-400 hover:bg-white/10 rounded transition-all flex items-center gap-1.5 text-xs font-bold border border-white/5" type="button" title="Assistente de Vértice Virtual (PA1 / PA2)">
                  <i data-lucide="plus-circle" class="w-3.5 h-3.5 text-emerald-400"></i>
                  <span>Virtual</span>
                </button>
                <button id="btn-mapa-toggle-vizinhos" class="btn-mapa-edicao px-2 py-1 text-white/70 hover:text-cyan-400 hover:bg-white/10 rounded transition-all flex items-center gap-1.5 text-xs font-bold border border-white/5" type="button" title="Exibir/Ocultar vértices vizinhos importados no mapa">
                  <i data-lucide="eye" class="w-3.5 h-3.5 text-cyan-400"></i>
                  <span>Vizinhos</span>
                </button>
               <!-- Camadas da etapa Peças de Cartório (visíveis só nela) -->
               <button id="btn-mapa-toggle-confrontantes" class="btn-mapa-cartorio hidden px-2 py-1 rounded transition-all items-center gap-1.5 text-xs font-bold border" type="button" title="Divisas coloridas por confrontante (preto/branco alternado)">
                 <i data-lucide="layers" class="w-3.5 h-3.5"></i>
                 <span>Confrontantes</span>
               </button>
               <button id="btn-mapa-toggle-sigef" class="btn-mapa-cartorio hidden px-2 py-1 rounded transition-all items-center gap-1.5 text-xs font-bold border" type="button" title="Imóveis certificados no SIGEF (vizinhos) para conferir os pontos">
                 <i data-lucide="map" class="w-3.5 h-3.5"></i>
                 <span>SIGEF</span>
               </button>
             </div>
             <!-- Mesa CAD via Web Component nativo do UI-Kit -->
             <ui-canvas-cad id="mapa-triagem" class="mapa-leaflet-canvas w-full h-full" sem-popup-sigef chave-grupo="matricula_id" canal-configuracao="gerencigeo_map_config"></ui-canvas-cad>
          </div>

          <!-- Splitter de redimensionamento -->
          <div class="row-splitter" id="splitter-mapa-tabela"></div>

          <!-- ABA 1: Mesa Geodésica (Tabela de Vértices) -->
          <div class="view-panel active-view" id="view-mesa-geodesica">
             <!-- Inferior: Tabela de Vértices Geodésicos -->
             <div class="table-container-wrapper" id="container-tabela-vertices">
                <div class="vtx-filter-bar">
                  <button class="vtx-filter-chip active" data-filtro="todos">Todos</button>
                  <button class="vtx-filter-chip" data-filtro="bases">Bases</button>
                  <button class="vtx-filter-chip" data-filtro="rovers">Rovers</button>
                  <button class="vtx-filter-chip" data-filtro="brutos">Brutos</button>
                  <button class="vtx-filter-chip" data-filtro="corrigidos">Corrigidos</button>
                  
                  <button class="text-[9px] px-2 py-0.5 font-bold bg-white/5 border border-white/10 hover:bg-white/10 hover:border-mint-vibrant/40 rounded transition-all text-mint-vibrant ml-2" id="btn-toggle-coordenadas" type="button" title="Alternar coordenadas (UTM / Geodésicas)">
                    Geodésico
                  </button>
                  <button class="text-[9px] px-2 py-0.5 font-bold bg-white/5 border border-white/10 hover:bg-white/10 hover:border-mint-vibrant/40 rounded transition-all text-mint-vibrant ml-1" id="btn-toggle-nome-ponto" type="button" title="Exibir o Código SIGEF no lugar do nome do vértice">
                    Nome Vértice
                  </button>
                  <button class="text-[9px] px-2 py-0.5 font-bold bg-white/5 border border-white/10 hover:bg-white/10 hover:border-mint-vibrant/40 rounded transition-all text-mint-vibrant ml-1" id="btn-toggle-ocultar-ignorados" type="button" title="Ocultar vértices fora da poligonal da matrícula">
                    Só Polígono
                  </button>
                  <div class="relative inline-block ml-1" id="dropdown-filtro-arquivos-parent">
                    <button class="text-[9px] px-2 py-0.5 font-bold bg-white/5 border border-white/10 hover:bg-white/10 hover:border-mint-vibrant/40 rounded transition-all text-mint-vibrant flex items-center gap-1" id="btn-filtro-arquivos" type="button" title="Filtrar por arquivos de origem">
                      <i data-lucide="filter" class="w-3 h-3"></i>
                      Arquivos
                    </button>
                    <!-- Popover flutuante absoluto -->
                    <div class="absolute left-0 mt-1 w-56 bg-[#0e1b14] border border-mint-vibrant/20 rounded shadow-2xl p-3 z-[var(--geo-z-dropdown)] hidden flex flex-col space-y-2 max-h-60 overflow-y-auto" id="popover-filtro-arquivos">
                      <!-- Checkboxes injetadas dinamicamente via JS -->
                    </div>
                  </div>
                  
                  <div class="vtx-filter-spacer"></div>

                  <div class="vtx-search">
                     <i data-lucide="search"></i>
                     <input type="text" id="input-search-ponto" placeholder="Buscar vértice..." />
                  </div>
                </div>

                <div id="banner-pontos-orfaos" class="hidden flex items-center justify-between gap-3 px-3 py-1.5 bg-amber-500/10 border-b border-amber-500/25 text-[11px] text-amber-200 shrink-0">
                  <div class="flex items-center gap-2 min-w-0">
                    <span class="inline-block w-2 h-2 rounded-full bg-amber-400 shrink-0"></span>
                    <span id="txt-banner-pontos-orfaos" class="truncate">Existem pontos sem matrícula vinculada neste levantamento.</span>
                  </div>
                  <div class="flex items-center gap-2 shrink-0">
                    <button id="btn-ver-pontos-orfaos" type="button" class="px-2 py-0.5 rounded bg-white/10 hover:bg-white/15 border border-white/15 text-white/90 text-[10px] font-medium transition-colors whitespace-nowrap">Ver sem matrícula</button>
                    <button id="btn-vincular-pontos-orfaos" type="button" class="px-2.5 py-0.5 rounded bg-emerald-500/25 hover:bg-emerald-500/35 border border-emerald-400/40 text-emerald-200 text-[10px] font-semibold transition-colors whitespace-nowrap">Vincular à matrícula atual</button>
                  </div>
                </div>

                <div class="vtx-table-container">
                  <ui-tabela id="ui-tbl-pontos-triagem" densidade="compacta" virtualizar="true" texto-vazio="Nenhum ponto carregado."></ui-tabela>
                </div>

                <!-- Batch Bar Flutuante na tabela -->
                <div class="vtx-batch-bar hidden" id="vtx-batch-bar">
                  <span class="text-[10px] text-white/70 font-mono"><strong id="vtx-batch-count">0</strong> selecionados</span>
                  <div class="rl1-separator"></div>
                  <button class="vtx-filter-chip hover:bg-yellow-500/10 hover:text-yellow-400 border-yellow-500/20" id="btn-batch-ignorar" type="button">Alternar Polígono</button>
                  <button class="vtx-filter-chip hover:bg-emerald-500/10 hover:text-emerald-400 border-emerald-500/20 font-bold" id="btn-batch-offset-v" type="button" title="Criar Vértices Virtuais paralelos (Offset CAD)">Offset (V)</button>
                  <button class="vtx-filter-chip hover:bg-emerald-500/10 hover:text-emerald-400 border-emerald-500/20" id="btn-batch-promover-v" type="button" title="Inserir no perímetro os vértices virtuais em rascunho selecionados">Inserir no perímetro</button>
                  <button class="vtx-filter-chip hover:bg-red-500/10 hover:text-red-400 border-red-500/20 font-bold" id="btn-batch-deletar" type="button">Apagar Pontos</button>
                  <button class="vtx-filter-chip" id="btn-batch-limpar" type="button">Cancelar</button>
                </div>
             </div>
          </div>

          <!-- ABA 3: Peças de Cartório (Gerador de Peças + Homologação INCRA / SIGEF) -->
          <div class="view-panel hidden" id="view-cartorio">
             <div class="p-4 overflow-y-auto h-full space-y-4" id="panel-homologacao-incra">

               <!-- Emissão de documentos (sempre no topo, quebra em linhas conforme a largura) -->
               <div class="space-y-3" id="container-pecas-cartorio">
                 <div class="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-white/[0.03] border border-white/10">
                   <div class="flex items-center gap-2 text-xs text-white/75">
                     <i data-lucide="folder-input" class="w-4 h-4 text-mint-vibrant shrink-0"></i>
                     <span>Precisa cadastrar uma matrícula do proprietário ou de um confrontante?</span>
                   </div>
                   <button
                     type="button"
                     id="btn-triagem-matriculas-cartorio"
                     class="btn-secondary py-1.5 px-3 text-xs font-bold flex items-center gap-1.5 border-mint-vibrant/30 bg-mint-vibrant/10 hover:bg-mint-vibrant/20 text-mint-vibrant rounded-lg transition-all active:scale-95 shrink-0"
                     title="Abrir tela de triagem para enviar certidões de matrícula com observação para a IA"
                   >
                     <i data-lucide="upload-cloud" class="w-3.5 h-3.5"></i>
                     <span>Triagem de Matrículas</span>
                   </button>
                 </div>
                 <!-- Central de documentos: peças agrupadas por finalidade + anuência de confrontante empilhados -->
                 <div class="grade-docs-conf grid grid-cols-1 gap-4">
                   <details class="doc-card doc-collapsible" data-persist="cartorio-docs" open>
                     <summary class="doc-card-title doc-summary"><i data-lucide="files"></i> Peças técnicas <span class="doc-summary-count">8 documentos</span><i data-lucide="chevron-down" class="doc-chevron"></i></summary>
                     <div id="barra-controle-dossie" class="flex flex-wrap items-center justify-between gap-2 mb-3 pb-2.5 border-b border-white/10">
                       <div class="flex items-center gap-2">
                         <span id="resumo-controle-dossie" class="geo-badge whitespace-nowrap">Verificando…</span>
                       </div>
                       <div class="flex flex-wrap items-center gap-1.5">
                         <button type="button" id="btn-imprimir-dossie-pendentes" class="btn-secondary py-1.5 px-2.5 text-[11px] font-bold flex items-center gap-1.5 border-amber-400/35 bg-amber-500/10 hover:bg-amber-500/20 text-amber-200 rounded-lg whitespace-nowrap hidden" title="Imprimir apenas as peças pendentes ou desatualizadas">
                           <i data-lucide="refresh-cw" class="w-3.5 h-3.5 shrink-0"></i>
                           <span data-qtd-pendentes>Só pendentes</span>
                         </button>
                         <button type="button" id="btn-imprimir-dossie-completo" class="btn-primary py-1.5 px-3 text-[11px] font-bold flex items-center gap-1.5 whitespace-nowrap" title="Abrir Dossiê Completo (Folha de Conferência + peças + anuências) para impressão em lote">
                           <i data-lucide="printer" class="w-3.5 h-3.5 shrink-0"></i>
                           <span>Imprimir Dossiê</span>
                         </button>
                         <button type="button" id="btn-toggle-historico-docs" aria-expanded="false" class="btn-secondary py-1.5 px-2.5 text-[11px] font-semibold flex items-center gap-1 border-white/10 hover:border-white/25 text-white/75 rounded-lg whitespace-nowrap" title="Ver últimas impressões e códigos gerados">
                           <i data-lucide="history" class="w-3.5 h-3.5 shrink-0"></i>
                           <span>Histórico</span>
                         </button>
                       </div>
                     </div>
                     <div id="painel-historico-docs" class="hidden mb-3 rounded-lg border border-white/10 bg-black/25 p-2.5 overflow-x-auto">
                       <table class="w-full text-left border-collapse">
                         <thead>
                           <tr class="text-[10px] uppercase tracking-wider text-white/40 border-b border-white/10">
                             <th class="py-1 px-2">Peça</th>
                             <th class="py-1 px-2">Código impresso</th>
                             <th class="py-1 px-2">Quando</th>
                             <th class="py-1 px-2 text-right">Ação</th>
                           </tr>
                         </thead>
                         <tbody id="tbody-historico-docs"></tbody>
                       </table>
                     </div>
                     <div class="flex flex-col gap-3">
                     <div class="doc-group">
                       <div class="doc-group-header">
                         <span class="doc-group-title">Retificação e registro</span>
                         <span class="doc-group-count">3 peças</span>
                       </div>
                       <button class="doc-row" id="btn-emitir-req-cartorio" type="button" title="Requerimento de Retificação">
                         <span class="doc-row-icon"><i data-lucide="file-edit"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Requerimento de Retificação</span>
                           <span class="doc-row-desc">Pedido ao Cartório de Registro de Imóveis</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                       <button class="doc-row" id="btn-emitir-laudo-tec" type="button" title="Laudo Técnico Descritivo">
                         <span class="doc-row-icon"><i data-lucide="file-signature"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Laudo Técnico Descritivo</span>
                           <span class="doc-row-desc">Descrição técnica do imóvel</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                       <button class="doc-row" id="btn-emitir-decl-resp" type="button" title="Declaração de Responsabilidade">
                         <span class="doc-row-icon"><i data-lucide="user-check"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Declaração de Responsabilidade</span>
                           <span class="doc-row-desc">Responsabilidade do profissional</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                     </div>
                     <div class="doc-group">
                       <div class="doc-group-header">
                         <span class="doc-group-title">SIGEF / INCRA</span>
                         <span class="doc-group-count">2 peças</span>
                       </div>
                       <button class="doc-row" id="btn-emitir-termo-sigef" type="button" title="Termo Resp. SIGEF">
                         <span class="doc-row-icon"><i data-lucide="file-check"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Termo Resp. SIGEF</span>
                           <span class="doc-row-desc">Termo de responsabilidade para o SIGEF</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                       <button class="doc-row" id="btn-emitir-manual-proprietario" type="button" title="Manual do Proprietário">
                         <span class="doc-row-icon"><i data-lucide="book-open"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Manual do Proprietário</span>
                           <span class="doc-row-desc">Guia de orientação ao proprietário</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                     </div>
                     <div class="doc-group">
                       <div class="doc-group-header">
                         <span class="doc-group-title">Averbações e desmembramento</span>
                         <span class="doc-group-count">2 peças</span>
                       </div>
                       <button class="doc-row" id="btn-emitir-anuencia-desmembramento" type="button" title="Anuência de Desmembramento">
                         <span class="doc-row-icon"><i data-lucide="scissors"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Anuência de Desmembramento</span>
                           <span class="doc-row-desc">Anuência para desmembrar a matrícula</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                       <button class="doc-row" id="btn-emitir-averbacao-casamento" type="button" title="Averbação de Casamento">
                         <span class="doc-row-icon"><i data-lucide="heart-handshake"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Averbação de Casamento</span>
                           <span class="doc-row-desc">Atualiza o estado civil na matrícula</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                     </div>
                     <div class="doc-group">
                       <div class="doc-group-header">
                         <span class="doc-group-title">Estradas e vias públicas</span>
                         <span class="doc-group-count">1 peça</span>
                       </div>
                       <button class="doc-row" id="btn-emitir-dispensa-via" type="button" title="Dispensa de Anuência de Estrada">
                         <span class="doc-row-icon"><i data-lucide="route"></i></span>
                         <span class="doc-row-text">
                           <span class="doc-row-title">Dispensa de Anuência de Estrada</span>
                           <span class="doc-row-desc">Declaração/laudo com faixa de domínio, para assinatura digital</span>
                         </span>
                         <i data-lucide="file-down" class="doc-row-go"></i>
                       </button>
                     </div>
                     </div>
                   </details>

                   <div class="doc-card">
                     <div class="doc-card-title justify-between">
                       <span class="flex items-center gap-2"><i data-lucide="users"></i> Confrontantes</span>
                       <span id="badge-resumo-anuencias" class="font-mono text-[9px] normal-case tracking-normal bg-white/5 border border-white/10 px-2 py-0.5 rounded text-white/50 whitespace-nowrap">—</span>
                     </div>
                     <div id="lista-resumo-confrontantes" class="lista-resumo-confrontantes max-h-[360px] overflow-auto pr-1">
                       <div class="text-white/20 italic py-4 text-center text-xs">Nenhum confrontante vinculado às divisas desta matrícula.</div>
                     </div>
                     <div class="flex items-center gap-2 mt-3">
                       <button class="btn-primary flex-1 py-2 px-3 text-xs font-bold flex items-center justify-center gap-1.5 active:scale-95" id="btn-anuencia-lote" type="button" title="Gera as anuências de todos os confrontantes em um único PDF">
                         <i data-lucide="file-down" class="w-4 h-4"></i>
                         <span>Gerar todas (PDF único)</span>
                       </button>
                       <button class="btn-secondary py-2 px-3 text-xs font-bold flex items-center justify-center gap-1.5 border-white/10 hover:border-mint-vibrant/30 hover:bg-mint-vibrant/10 text-mint-vibrant active:scale-95 shrink-0" id="btn-novo-confrontante-cartorio" type="button" title="Cadastrar Novo Confrontante">
                         <i data-lucide="user-plus" class="w-4 h-4"></i>
                         <span>Novo</span>
                       </button>
                     </div>
                     <!-- Controles legados usados pelos handlers de geração/pré-visualização (acionados pelas linhas acima) -->
                     <div class="hidden">
                       <select id="select-confrontante-anuencia"><option value=""></option></select>
                       <button id="btn-emitir-anuencia" type="button"></button>
                       <button id="btn-preview-anuencia" type="button"></button>
                     </div>
                   </div>
                 </div>

                  <!-- Formulário de Qualificação do Confrontante -->
                   <div id="container-form-confrontante" class="bg-forest-deep/20 border border-white/10 rounded-xl p-5 space-y-4 hidden animate-in fade-in slide-in-from-top-4 duration-300 shadow-xl" data-confrontante-id="">
                      <input type="hidden" id="input-conf-id" value="" />
                      <div class="flex justify-between items-center border-b border-white/10 pb-3">
                         <div class="flex items-center gap-2.5">
                            <div class="w-8 h-8 rounded-technical bg-mint-vibrant/10 border border-mint-vibrant/25 flex items-center justify-center shrink-0">
                               <i data-lucide="user-check" class="w-4 h-4 text-mint-vibrant"></i>
                            </div>
                            <div>
                               <h6 class="font-bold text-xs text-white uppercase tracking-wider flex items-center gap-2">
                                  Qualificação Completa do Confrontante
                                  <span id="badge-conf-status" class="text-[9px] font-mono font-bold px-2 py-0.5 rounded bg-mint-vibrant/10 text-mint-vibrant border border-mint-vibrant/20">EDIÇÃO</span>
                                  <span id="badge-conf-nao-salvo" role="status" aria-live="polite" class="hidden text-[9px] font-mono font-bold px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/30">● Alterações não salvas</span>
                               </h6>
                               <span class="text-[10px] text-white/40 block">Vínculo com matrícula, certidões e cartas de anuência expressa</span>
                            </div>
                         </div>
                         <div class="flex items-center gap-2">
                            <button type="button" id="btn-preview-divisa-form" class="btn-secondary py-1 px-2.5 text-[11px] font-bold flex items-center gap-1.5 border-blue-500/30 bg-blue-500/10 text-blue-400 hover:bg-blue-500/20 rounded transition-all active:scale-95" title="Pré-visualizar Pedaço da Propriedade no Mapa">
                               <i data-lucide="map" class="w-3.5 h-3.5"></i>
                               <span class="hidden sm:inline">Ver no Mapa</span>
                            </button>
                            <span class="text-[10px] font-mono font-semibold px-2.5 py-1 rounded bg-white/5 border border-white/10 text-white/60" id="txt-conf-id-edicao">ID: -</span>
                            <button type="button" id="btn-fechar-card-confrontante" class="text-white/40 hover:text-white p-1 hover:bg-white/10 rounded transition-all" title="Fechar formulário">
                               <i data-lucide="x" class="w-4 h-4"></i>
                            </button>
                         </div>
                      </div>
                      
                      <form id="form-edicao-confrontante" class="space-y-4 text-xs" onsubmit="event.preventDefault();">
                         <!-- Bloco 1: Identificação Principal (4 colunas) -->
                         <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
                            <div class="col-span-1">
                               <div class="flex justify-between items-center mb-1">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40">CPF / CNPJ</label>
                                  <span id="status-busca-cpf" class="text-[10px] text-mint-vibrant font-medium hidden"></span>
                               </div>
                               <ui-campo-texto type="text" id="input-conf-cpf" class="w-full" placeholder="000.000.000-00"></ui-campo-texto>
                            </div>
                            <div class="col-span-1 sm:col-span-2 lg:col-span-2">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Nome Completo / Razão Social *</label>
                               <ui-campo-texto type="text" id="input-conf-nome" class="w-full" placeholder="Nome completo do titular confrontante" required></ui-campo-texto>
                            </div>
                            <div class="col-span-1">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">RG / Inscrição Estadual</label>
                               <ui-campo-texto type="text" id="input-conf-rg" class="w-full" placeholder="RG ou I.E."></ui-campo-texto>
                            </div>
                         </div>
                         
                         <!-- Bloco 2: Qualificação Civil e Profissional (4 colunas) -->
                         <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
                            <div>
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Gênero</label>
                               <ui-lista-flutuante id="conf-genero" class="w-full">
                                  <option value="M">Homem</option>
                                  <option value="F">Mulher</option>
                               </ui-lista-flutuante>
                            </div>
                            <div>
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Nacionalidade</label>
                               <ui-campo-texto type="text" id="input-conf-nacionalidade" class="w-full" placeholder="brasileiro(a)" value="brasileiro(a)"></ui-campo-texto>
                            </div>
                            <div>
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Profissão</label>
                               <ui-campo-texto type="text" id="input-conf-profissao" class="w-full" placeholder="Ex: Pecuarista / Lavrador / Servidor"></ui-campo-texto>
                            </div>
                            <div>
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Estado Civil</label>
                               <ui-lista-flutuante id="conf-estado-civil" class="w-full">
                                  <option value="solteiro">Solteiro(a)</option>
                                  <option value="casado">Casado(a)</option>
                                  <option value="uniao_estavel">União Estável</option>
                                  <option value="divorciado">Divorciado(a)</option>
                                  <option value="viuvo">Viúvo(a)</option>
                               </ui-lista-flutuante>
                            </div>
                         </div>

                         <!-- Bloco 3: Regime de Bens, Lote, Matrícula e Endereço (Harmonioso 4 colunas) -->
                         <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
                            <div class="col-span-1">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Regime de Bens</label>
                               <ui-lista-flutuante id="conf-regime-bens" class="w-full">
                                  <option value="">Não se aplica</option>
                                  <option value="comunhao_parcial">Comunhão Parcial</option>
                                  <option value="comunhao_universal">Comunhão Universal</option>
                                  <option value="separacao_total">Separação Total</option>
                                  <option value="participacao_final">Participação Final nos Aquestos</option>
                               </ui-lista-flutuante>
                            </div>
                            <div class="col-span-1">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Nome do Lote / Imóvel Confrontante</label>
                               <ui-campo-texto type="text" id="input-conf-lote" class="w-full" placeholder="Ex: Lote nº 6-B / Fazenda Santa Maria"></ui-campo-texto>
                            </div>
                            <div class="col-span-1">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Matrícula (Nº / CRI / Comarca)</label>
                               <ui-campo-texto type="text" id="input-conf-matricula-imovel" class="w-full" placeholder="Ex: Mat. 12.345 - CRI Umuarama"></ui-campo-texto>
                            </div>
                            <div class="col-span-1">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Endereço de Correspondência</label>
                               <ui-campo-texto type="text" id="input-conf-endereco" class="w-full" placeholder="Rua, Número, Bairro, Cidade - UF"></ui-campo-texto>
                            </div>
                         </div>
                         
                         <!-- Bloco 4: Dados do Cônjuge (Reativo em 4 colunas equilibradas) -->
                         <div class="p-4 bg-white/[0.02] border border-white/10 rounded-technical space-y-3 hidden transition-all duration-300" id="box-conjuge">
                            <div class="flex items-center gap-2 border-b border-white/5 pb-2">
                               <i data-lucide="users" class="w-3.5 h-3.5 text-mint-vibrant"></i>
                               <span class="text-[10px] font-bold uppercase tracking-wider text-mint-vibrant">Qualificação do Cônjuge / Companheiro(a)</span>
                            </div>
                            <label id="box-conjuge-assina-separacao" class="hidden flex items-center gap-2 px-3 py-2 rounded-technical bg-mint-vibrant/5 border border-mint-vibrant/20 text-[11px] text-white/80 cursor-pointer">
                               <input type="checkbox" id="chk-conjuge-assina" class="accent-emerald-400 w-4 h-4" checked>
                               <span><strong>Incluir assinatura do cônjuge</strong> na anuência <span class="text-white/40">(na separação total de bens alguns cartórios ainda exigem)</span></span>
                            </label>
                            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 items-end">
                               <div class="col-span-1 sm:grid-cols-2 lg:col-span-2">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Nome do Cônjuge</label>
                                  <ui-campo-texto type="text" id="input-conf-conjuge-nome" class="w-full" placeholder="Nome completo"></ui-campo-texto>
                               </div>
                               <div class="col-span-1">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">CPF do Cônjuge</label>
                                  <ui-campo-texto type="text" id="input-conf-conjuge-cpf" class="w-full" placeholder="000.000.000-00"></ui-campo-texto>
                               </div>
                               <div class="col-span-1">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">RG do Cônjuge</label>
                                  <ui-campo-texto type="text" id="input-conf-conjuge-rg" class="w-full" placeholder="RG"></ui-campo-texto>
                               </div>
                               <div class="col-span-1">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Gênero do Cônjuge</label>
                                  <ui-lista-flutuante id="conf-conjuge-genero" class="w-full">
                                     <option value="M">Homem</option>
                                     <option value="F">Mulher</option>
                                  </ui-lista-flutuante>
                               </div>
                               <div class="col-span-1">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Nacionalidade do Cônjuge</label>
                                  <ui-campo-texto type="text" id="input-conf-conjuge-nacionalidade" class="w-full" placeholder="brasileiro(a)" value="brasileiro(a)"></ui-campo-texto>
                               </div>
                               <div class="col-span-1 sm:grid-cols-2 lg:col-span-2">
                                  <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-1">Profissão do Cônjuge</label>
                                  <ui-campo-texto type="text" id="input-conf-conjuge-profissao" class="w-full" placeholder="Ex: Do lar / Autônoma"></ui-campo-texto>
                               </div>
                            </div>
                         </div>
                         
                         <!-- Bloco 4.0: Representante legal (somente pessoa jurídica / CNPJ) -->
                         <div class="p-4 bg-white/[0.02] border border-white/10 rounded-technical space-y-3 hidden" id="box-representante">
                            <div class="flex items-center gap-2 border-b border-white/5 pb-2">
                               <i data-lucide="user-check" class="w-3.5 h-3.5 text-mint-vibrant"></i>
                               <span class="text-[10px] font-bold uppercase tracking-wider text-mint-vibrant">Representantes Legais da Empresa (assinam a anuência)</span>
                            </div>
                            <div id="lista-representantes" class="space-y-3"></div>
                            <button type="button" id="btn-add-representante" class="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-mint-vibrant hover:text-white border border-dashed border-mint-vibrant/30 hover:border-mint-vibrant/60 rounded-technical px-3 py-2 transition-all cursor-pointer">
                               <i data-lucide="plus" class="w-3.5 h-3.5"></i> Adicionar outro representante
                            </button>
                         </div>

                         <!-- Bloco 4.1: Condomínio / Coproprietários do Imóvel Confrontante (Opcional) -->
                         <div class="p-4 bg-white/[0.02] border border-white/10 rounded-technical space-y-3" id="box-coproprietarios">
                            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-white/5 pb-2.5">
                               <div class="flex items-center gap-2">
                                  <div class="w-6 h-6 rounded bg-mint-vibrant/10 border border-mint-vibrant/30 flex items-center justify-center text-mint-vibrant">
                                     <i data-lucide="users" class="w-3.5 h-3.5"></i>
                                  </div>
                                  <div>
                                     <span class="text-[11px] font-bold uppercase tracking-wider text-white">Coproprietários / Condôminos da Área Vizinha</span>
                                     <span class="text-[9px] text-white/40 block">Caso o imóvel lindeiro pertença a mais de um proprietário (Art. 213, § 10 da Lei 6.015/73)</span>
                                  </div>
                               </div>
                               <button type="button" id="btn-adicionar-coproprietario" class="inline-flex items-center gap-1.5 px-3 py-1.5 text-[11px] font-bold rounded-technical bg-mint-vibrant/10 text-mint-vibrant border border-mint-vibrant/30 hover:bg-mint-vibrant/20 transition-all cursor-pointer active:scale-95">
                                  <i data-lucide="user-plus" class="w-3.5 h-3.5"></i>
                                  Adicionar Coproprietário
                               </button>
                            </div>
                            
                            <label class="flex items-center gap-2 px-3 py-2 rounded-technical bg-mint-vibrant/5 border border-mint-vibrant/20 text-[11px] text-white/80 cursor-pointer">
                               <input type="checkbox" id="chk-titular-assina" class="accent-emerald-400 w-4 h-4" checked>
                               <span><strong>Titular acima assina</strong> a anuência <span class="text-white/40">(desmarque se o cartório aceitar apenas outro condômino)</span></span>
                            </label>

                            <!-- Lista dinâmica de Coproprietários -->
                            <div id="lista-coproprietarios-container" class="space-y-3">
                               <!-- Preenchido dinamicamente via JS -->
                            </div>
                         </div>

                         <!-- Bloco 4.2 (Anexo): Usufruto / Doação da Nua Propriedade -->
                         <!-- Recolhido por padrão (uso raro); abre sozinho quando o confrontante já tem envolvidos cadastrados -->
                         <details class="group border border-dashed border-white/15 open:border-amber-400/30 open:bg-amber-500/[0.03] rounded-technical transition-colors" id="box-usufruto-anexo">
                            <summary class="flex items-center gap-2 px-3.5 py-2.5 cursor-pointer select-none list-none [&::-webkit-details-marker]:hidden">
                               <i data-lucide="file-signature" class="w-3.5 h-3.5 text-white/40 group-open:text-amber-300"></i>
                               <span class="text-[10px] font-bold uppercase tracking-wider text-white/40 border border-white/15 rounded px-1.5 py-0.5">Avançado</span>
                               <span class="text-[11px] font-bold uppercase tracking-wider text-white/70">Usufruto / Doação da Nua Propriedade</span>
                               <span id="badge-usufruto-qtd" class="text-[9px] font-mono px-1.5 py-0.5 rounded bg-white/5 text-white/40 border border-white/10">0 envolvidos</span>
                               <i data-lucide="chevron-down" class="w-4 h-4 ml-auto text-white/40 transition-transform group-open:rotate-180"></i>
                            </summary>

                            <div class="px-4 pb-4 space-y-3 border-t border-white/5 pt-3">
                               <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                                  <span class="text-[10px] text-white/40">Só quando a matrícula confrontante tiver usufrutuários e donatários (nu-proprietários). Gera uma DRL própria no lugar da anuência comum: assinam apenas os envolvidos abaixo (o titular e os coproprietários acima não entram; inclua-os aqui se também assinam).</span>
                                  <button type="button" id="btn-adicionar-usufruto" class="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 text-[11px] font-bold rounded-technical bg-amber-400/10 text-amber-300 border border-amber-400/30 hover:bg-amber-400/20 transition-all cursor-pointer active:scale-95">
                                     <i data-lucide="user-plus" class="w-3.5 h-3.5"></i>
                                     Adicionar Envolvido
                                  </button>
                               </div>

                               <div id="lista-usufruto-container" class="space-y-3">
                                  <!-- Preenchido dinamicamente via JS -->
                               </div>

                               <div class="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-white/5">
                                  <span class="mr-auto text-[10px] text-white/40">Gravado ao clicar em "Salvar Qualificação".</span>
                                  <button type="button" id="btn-gerar-drl-usufruto" class="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-[11px] font-bold rounded-technical bg-amber-400 text-[#0c1510] hover:bg-amber-300 transition-all cursor-pointer active:scale-95">
                                     <i data-lucide="printer" class="w-3.5 h-3.5"></i>
                                     Gerar DRL (Usufruto/Donatários)
                                  </button>
                               </div>
                            </div>
                         </details>
                         
                         <!-- Upload de Matrícula PDF -->
                         <div class="p-3.5 bg-white/[0.02] border border-white/10 rounded-technical flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                            <div class="flex-grow">
                               <label class="block text-[11px] font-medium tracking-wider uppercase text-white/40 mb-0.5">Matrícula Anexada (PDF/IMG)</label>
                               <div id="status-matricula-anexo" class="text-xs text-white/60 font-mono">Nenhum arquivo anexado.</div>
                            </div>
                            <div class="shrink-0 flex items-center gap-2">
                               <label for="file-matricula-conf" class="cursor-pointer bg-white/10 hover:bg-white/20 border border-white/20 hover:border-white/30 text-white text-xs px-3.5 py-2 rounded-technical transition-all flex items-center gap-1.5 font-medium active:scale-95">
                                  <i data-lucide="upload" class="w-3.5 h-3.5"></i>
                                  Anexar Arquivo
                               </label>
                               <input type="file" id="file-matricula-conf" accept=".pdf,.png,.jpg,.jpeg" class="hidden" />
                               <button type="button" id="btn-ver-matricula-conf" class="hidden bg-mint-vibrant/20 text-mint-vibrant border border-mint-vibrant/30 hover:bg-mint-vibrant/30 px-3.5 py-2 rounded-technical text-xs transition-all flex items-center gap-1.5 font-medium active:scale-95">
                                  <i data-lucide="eye" class="w-3.5 h-3.5"></i>
                                  Visualizar
                               </button>
                               <button type="button" id="btn-remover-matricula-conf" class="hidden bg-red-500/20 text-red-400 border border-red-500/30 hover:bg-red-500/30 px-3.5 py-2 rounded-technical text-xs transition-all flex items-center gap-1.5 font-medium active:scale-95">
                                  <i data-lucide="trash-2" class="w-3.5 h-3.5"></i>
                                  Remover
                               </button>
                            </div>
                         </div>
                         
                         <!-- Ações do Rodapé -->
                         <div class="flex justify-end items-center gap-3 pt-3 border-t border-white/10">
                            <ui-botao-primario variante="secondary" id="btn-cancelar-confrontante-qualificacao" type="button" class="min-w-[120px]">
                               Cancelar
                            </ui-botao-primario>
                            <ui-botao-primario variante="secondary" id="btn-salvar-proximo-confrontante" type="button" class="min-w-[170px]" title="Salva e abre o próximo confrontante com cadastro incompleto">
                               Salvar e próximo
                            </ui-botao-primario>
                            <ui-botao-primario variante="primary" id="btn-salvar-confrontante-qualificacao" type="button" class="min-w-[190px]" title="Salvar (Ctrl+S)">
                               <i data-lucide="save" class="w-4 h-4 mr-2"></i> Salvar Qualificação
                            </ui-botao-primario>
                         </div>
                      </form>
                   </div>
               </div>

               <!-- Homologação (recolhível) + Planilha de Vértices e Confrontantes -->
               <div class="space-y-4 border-t border-white/5 pt-4">

                 <details id="painel-importacao" class="doc-card doc-collapsible" data-persist="cartorio-importacao" open>
                   <summary class="doc-card-title doc-summary"><i data-lucide="shield-check"></i> Homologação INCRA / SIGEF <span id="resumo-importacao" class="doc-summary-count">—</span><i data-lucide="chevron-down" class="doc-chevron"></i></summary>
                   <div class="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
                     <div class="space-y-3">
                   <div class="border-2 border-dashed border-white/10 hover:border-mint-vibrant/40 rounded-xl p-4 text-center cursor-pointer transition-colors flex flex-col justify-center items-center group relative overflow-hidden" id="homologacao-dropzone">
                     <input type="file" id="homologacao-file-input" class="hidden" accept=".txt,.csv,.ods" multiple />
                     <div class="w-9 h-9 bg-mint-vibrant/10 rounded-full flex items-center justify-center mb-2 group-hover:scale-110 transition-transform">
                       <i data-lucide="file-check" class="w-4 h-4 text-mint-vibrant"></i>
                     </div>
                     <p class="text-xs font-bold text-white">Lançar TXT/CSV/ODS Homologado</p>
                     <p class="text-[9px] text-white/30 mt-1 uppercase tracking-widest">Relatórios .TXT, .CSV ou planilhas .ODS (múltiplos)</p>
                   </div>

                   <!-- Container de Mapeamento de Abas/Arquivos -->
                   <div id="container-mapeamento-abas-homologacao" class="hidden space-y-2.5 bg-white/5 border border-white/10 rounded-xl p-3.5 overflow-hidden">
                     <h5 class="text-xs font-bold text-mint-vibrant uppercase tracking-wider flex items-center gap-1.5">
                       <i data-lucide="layers" class="w-4 h-4 shrink-0"></i>
                       <span>Mapeamento de Abas</span>
                     </h5>
                     <div id="lista-abas-mapeamento" class="space-y-2.5 max-h-[220px] overflow-y-auto overflow-x-hidden pr-1"></div>
                   </div>

                   <button class="btn-primary w-full py-2 text-xs font-bold flex items-center justify-center gap-1.5 whitespace-nowrap opacity-55 cursor-not-allowed" id="btn-processar-homologacao" disabled type="button">
                     <i data-lucide="upload" class="w-4 h-4"></i>
                     Importar Pontos no Banco
                   </button>
                     </div>
                   <div class="bg-forest-deep/20 border border-white/5 rounded-xl p-3 space-y-2">
                     <span class="block text-[10px] font-bold text-white/40 uppercase tracking-wider border-b border-white/5 pb-2">Arquivos / Planilhas Importadas</span>
                     <div id="container-planilhas-homologadas" class="overflow-x-auto text-xs">
                       <div class="text-white/20 italic py-2 text-center">Nenhuma planilha cadastrada.</div>
                     </div>
                   </div>
                   </div>
                 </details>

                 <!-- Direita: Planilha de vértices com confrontantes (editável) -->
                 <div class="bg-forest-deep/20 border border-white/5 rounded-xl p-4 space-y-3 min-w-0">
                   <div class="flex flex-wrap items-center justify-between gap-2">
                     <div class="flex items-center gap-2">
                       <span class="text-[10px] font-bold text-white/50 uppercase tracking-wider">Vértices e Confrontantes da Matrícula Ativa</span>
                       <span id="txt-qtd-homologados" class="text-[9px] font-mono bg-white/5 border border-white/10 px-2 py-0.5 rounded text-white/40">0 Pontos</span>
                       <span id="txt-qtd-pendentes-conf" class="hidden text-[9px] font-mono bg-amber-500/10 border border-amber-500/25 px-2 py-0.5 rounded text-amber-300"></span>
                     </div>
                     <div class="flex items-center gap-2">
                       <label class="flex items-center gap-1.5 text-[10px] text-white/50 cursor-pointer select-none">
                         <input type="checkbox" id="chk-vertices-so-pendentes" class="accent-emerald-400" /> Só sem confrontante
                       </label>
                       <input type="text" id="input-busca-vertices-cartorio" placeholder="Filtrar vértice / confrontante..." class="w-52 bg-white/5 border border-white/10 hover:border-mint-vibrant/30 focus:border-mint-vibrant rounded px-2 py-1 text-[11px] text-white placeholder-white/30 focus:outline-none transition-all font-mono" />
                     </div>
                   </div>

                   <!-- Alterações em relação ao que já está registrado no SIGEF (a replicar manualmente, ponto a ponto) -->
                   <details id="painel-alteracoes-sigef" class="hidden bg-amber-500/[0.04] border border-amber-500/25 rounded-lg" open>
                     <summary class="flex flex-wrap items-center gap-2 px-3 py-2 cursor-pointer select-none text-[11px]">
                       <i data-lucide="alert-circle" class="w-4 h-4 text-amber-400"></i>
                       <span class="font-bold text-amber-300 uppercase tracking-wider text-[10px]">Alterações a lançar no SIGEF</span>
                       <span id="badge-alteracoes-sigef" class="font-mono text-[9px] bg-amber-500/15 border border-amber-500/30 text-amber-300 px-2 py-0.5 rounded">0</span>
                       <span class="text-white/40 text-[10px]">A planilha importada é a registrada no SIGEF: o que mudou aqui precisa ser refeito lá.</span>
                     </summary>
                     <div class="px-3 pb-3 space-y-2">
                       <div class="flex flex-wrap items-center gap-2 text-[11px]">
                         <button type="button" id="btn-alt-marcar-lancadas" class="px-2.5 py-1 font-bold bg-mint-vibrant/15 text-mint-vibrant border border-mint-vibrant/30 hover:bg-mint-vibrant/25 rounded transition-all active:scale-95">Marcar selecionadas como lançadas</button>
                         <button type="button" id="btn-alt-copiar" class="px-2.5 py-1 bg-white/5 border border-white/10 hover:border-mint-vibrant/30 rounded text-white/80 transition-all">Copiar lista</button>
                         <button type="button" id="btn-alt-csv" class="px-2.5 py-1 bg-white/5 border border-white/10 hover:border-mint-vibrant/30 rounded text-white/80 transition-all">Baixar CSV</button>
                         <label class="flex items-center gap-1.5 text-white/50 cursor-pointer select-none ml-auto">
                           <input type="checkbox" id="chk-alt-mostrar-lancadas" class="accent-emerald-400" /> Mostrar já lançadas
                         </label>
                       </div>
                       <div id="lista-alteracoes-sigef" class="max-h-52 overflow-auto text-xs"></div>
                     </div>
                   </details>

                   <!-- Edição em lote (aparece com vértices marcados) -->
                   <div id="barra-edicao-lote-vertices" class="hidden flex flex-wrap items-center gap-2 bg-mint-vibrant/5 border border-mint-vibrant/20 rounded px-3 py-2 text-[11px]">
                     <span class="text-white/70 font-mono"><strong id="qtd-vertices-marcados" class="text-mint-vibrant">0</strong> marcados</span>
                     <input type="text" id="input-lote-confrontante" list="datalist-confrontantes-planilha" placeholder="Confrontante (descritivo)..." class="flex-1 min-w-[200px] bg-white/5 border border-white/10 focus:border-mint-vibrant rounded px-2 py-1 text-white placeholder-white/30 focus:outline-none" />
                     <input type="text" id="input-lote-matricula" placeholder="Matrícula conf." class="w-32 bg-white/5 border border-white/10 focus:border-mint-vibrant rounded px-2 py-1 text-white placeholder-white/30 focus:outline-none font-mono" />
                     <button type="button" id="btn-lote-aplicar" class="px-3 py-1 font-bold bg-mint-vibrant/15 text-mint-vibrant border border-mint-vibrant/30 hover:bg-mint-vibrant/25 rounded transition-all active:scale-95">Aplicar aos marcados</button>
                     <button type="button" id="btn-lote-limpar" class="px-2 py-1 text-white/50 hover:text-white">Limpar seleção</button>
                   </div>

                   <datalist id="datalist-confrontantes-planilha"></datalist>
                   <datalist id="datalist-tipo-limite-planilha"></datalist>
                   <datalist id="datalist-metodo-planilha"></datalist>

                   <div id="container-vertices-homologados" class="overflow-auto text-xs" style="max-height: calc(100vh - 360px); min-height: 260px;">
                     <div class="text-white/20 italic py-4 text-center">Selecione uma matrícula com pontos homologados para listar seus vértices.</div>
                   </div>
                   <p class="text-[10px] text-white/30">Os campos são editáveis: a alteração é salva ao sair da célula e atualiza a divisa correspondente. Cada confrontante vale para a divisa que parte do vértice.</p>
                 </div>
               </div>

             </div>
          </div>

          <!-- ABA 4: Histórico de Auditoria (Duplicatas e Logs do Banco de Pontos) -->
          <div class="view-panel hidden" id="view-auditoria">
             <div class="p-6 overflow-y-auto h-full space-y-6">
                <div class="bg-forest-deep/10 border border-white/5 rounded-xl p-5 space-y-4" id="container-auditoria-banco">
                   <div class="flex justify-between items-center border-b border-white/5 pb-3">
                      <h4 class="font-bold text-sm flex items-center gap-2">
                         <i data-lucide="scan" class="w-5 h-5 text-amber-400"></i>
                         Auditoria de Pontos no Banco (Controle de Duplicatas e Arquivos)
                      </h4>
                      <span class="text-[9px] font-mono bg-amber-500/10 text-amber-400 border border-amber-500/25 px-2.5 py-1 rounded-full font-bold uppercase tracking-wider">Módulo de Integridade</span>
                   </div>
                   
                   <div class="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                      <div class="bg-white/[0.02] border border-white/5 p-4 rounded-technical">
                         <span class="block text-[9px] text-white/40 uppercase tracking-wider mb-1 font-bold">Total Vértices Aprovados</span>
                         <span class="text-2xl font-bold font-mono text-mint-vibrant" id="auditoria-total-pontos">0</span>
                      </div>
                      <div class="bg-white/[0.02] border border-white/5 p-4 rounded-technical">
                         <span class="block text-[9px] text-white/40 uppercase tracking-wider mb-1 font-bold">Mapeados na Matrícula</span>
                         <span class="text-2xl font-bold font-mono text-blue-400" id="auditoria-total-matricula">0</span>
                      </div>
                      <div class="bg-white/[0.02] border border-white/5 p-4 rounded-technical">
                         <span class="block text-[9px] text-white/40 uppercase tracking-wider mb-1 font-bold">Inconsistências / Duplicatas</span>
                         <span class="text-2xl font-bold font-mono text-rose-400" id="auditoria-total-conflitos">0</span>
                      </div>
                   </div>
                   
                   <!-- Inconsistências de Duplicidade no Banco -->
                   <div class="space-y-2 mt-4">
                      <h5 class="text-xs font-bold text-rose-400 uppercase tracking-wider flex items-center gap-1">
                         <i data-lucide="shield-alert" class="w-4 h-4"></i>
                         Pontos Duplicados ou em Conflito
                      </h5>
                      <div id="container-lista-duplicidades-banco" class="max-h-[220px] overflow-y-auto space-y-2 pr-1 border border-white/5 bg-white/[0.01] rounded-technical p-3 text-xs">
                         <div class="text-white/20 italic py-4 text-center">Nenhum conflito de duplicidade detectado no banco.</div>
                      </div>
                   </div>
                </div>
             </div>
          </div>

        </div>
      </main>

      <!-- =========================================================
           MODAIS DO SISTEMA — fora do <main> para evitar
           conflitos de overflow e stacking context
           ========================================================= -->


      <!-- MODAL UNIFICAR SIGEF (1A) -->
      <div id="modal-unificar-sigef" class="fixed inset-0 bg-black/80 backdrop-blur-sm z-[var(--geo-z-modal)] hidden flex items-center justify-center p-4">
         <div class="glass-card w-full max-w-md overflow-hidden flex flex-col">
            <div class="p-5 border-b border-white/5 flex justify-between items-center bg-white/[0.02]">
               <h3 class="text-base font-bold flex items-center gap-2">
                  <i data-lucide="file-spreadsheet" class="w-5 h-5 text-mint-vibrant"></i>
                  Unificar Arquivos SIGEF (1A)
               </h3>
               <button class="text-white/40 hover:text-white" id="btn-fechar-modal-sigef" type="button">
                  <i data-lucide="x" class="w-5 h-5"></i>
               </button>
            </div>
            
            <form id="form-unificar-sigef" class="p-6 space-y-4">
               <div>
                  <label class="block text-[10px] text-white/40 uppercase font-bold mb-1.5">1. Arquivo de Vértices (.csv) *</label>
                  <input type="file" id="input-sigef-vertices" accept=".csv" required class="glass-input w-full text-xs" />
               </div>
               <div>
                  <label class="block text-[10px] text-white/40 uppercase font-bold mb-1.5">2. Arquivo de Limites (.csv) *</label>
                  <input type="file" id="input-sigef-limites" accept=".csv" required class="glass-input w-full text-xs" />
               </div>
               <div class="bg-mint-vibrant/5 border border-mint-vibrant/10 p-3 rounded-lg text-[10px] text-white/60 space-y-1">
                  <p class="font-bold text-mint-vibrant">Instruções:</p>
                  <p>• O arquivo de Vértices deve conter as colunas CODIGO, SIGMA_X, SIGMA_Y, SIGMA_Z, Z e GEOMETRIA_WKT.</p>
                  <p>• O arquivo de Limites deve conter as colunas DO_VERTICE e CONFRONTANTE_DESC.</p>
                  <p>• O sistema converte para UTM SIRGAS 2000 no fuso dos vértices e baixa o TXT consolidado (1A).</p>
               </div>
               <div class="flex justify-end gap-3 pt-2">
                  <button type="button" class="btn-secondary text-xs" id="btn-cancelar-sigef">Cancelar</button>
                  <button type="submit" class="btn-primary text-xs" id="btn-submit-sigef">Unificar e Salvar</button>
               </div>
            </form>
         </div>
      </div>

      <!-- BARRA DE AÇÕES EM LOTE FLUTUANTE DA MESA DE TRABALHO -->
      <div id="batch-action-bar-mesa" style="z-index: var(--geo-z-toast);" class="fixed bottom-4 left-1/2 -translate-x-1/2 glass-card border border-mint-vibrant/20 bg-[#0c1510]/95 backdrop-blur-md px-3 py-1.5 shadow-2xl flex items-center gap-3 hidden animate-in fade-in slide-in-from-bottom-4 duration-300">
         <span class="text-[10px] text-white/80 font-mono"><strong id="batch-selection-count-mesa" class="text-mint-vibrant">0</strong> selecionados</span>
         <div class="h-3 w-px bg-white/10"></div>
         <div class="flex gap-1.5">
            <button id="btn-batch-filter-mesa" class="bg-indigo-500/10 hover:bg-indigo-500 border border-indigo-500/30 hover:border-transparent text-indigo-300 hover:text-white px-2 py-1 rounded-technical text-[10px] font-bold transition-all flex items-center gap-1 cursor-pointer" type="button">
              <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></svg>
              Filtrar
            </button>
            <button id="btn-batch-ignorar-mesa" class="bg-yellow-500/10 hover:bg-yellow-500 border border-yellow-500/30 hover:border-transparent text-yellow-300 hover:text-white px-2 py-1 rounded-technical text-[10px] font-bold transition-all flex items-center gap-1 cursor-pointer" type="button" title="Alternar inclusão no polígono da matrícula">
              <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>
              <span id="txt-batch-ignorar-mesa">Tirar do Polígono</span>
            </button>
            <button id="btn-batch-integrate-mesa" class="bg-purple-500/10 hover:bg-purple-500 border border-purple-500/30 hover:border-transparent text-purple-300 hover:text-white px-2 py-1 rounded-technical text-[10px] font-bold transition-all flex items-center gap-1 cursor-pointer hidden" type="button">
              <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z"/><path d="M12 8v8"/><path d="M8 12h8"/></svg>
              Integrar
            </button>
            <button id="btn-batch-delete-mesa" class="bg-red-500/10 hover:bg-red-500 border border-red-500/30 hover:border-transparent text-red-400 hover:text-white px-2 py-1 rounded-technical text-[10px] font-bold transition-all flex items-center gap-1 cursor-pointer" type="button">
              <svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
              Excluir
            </button>
            <button id="btn-batch-cancel-mesa" class="btn-secondary py-1 px-2 text-[10px]" type="button">
              Cancelar
            </button>
         </div>
      </div>

      <!-- MODAL DE FILTRO ESTILO REVIT -->
      <div id="modal-filtro-revit-mesa" style="z-index: var(--geo-z-modal);" class="fixed inset-0 bg-black/80 backdrop-blur-sm hidden flex items-center justify-center p-4">
         <div class="glass-card w-full max-w-sm overflow-hidden flex flex-col border border-indigo-500/20 shadow-2xl">
            <div class="p-4 border-b border-white/5 flex justify-between items-center bg-white/[0.02]">
               <h3 class="text-sm font-bold flex items-center gap-2 text-white">
                  <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="text-indigo-400"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></svg>
                  Filtro de Seleção
               </h3>
               <button class="text-white/40 hover:text-white" id="btn-fechar-modal-filtro" type="button">
                  <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
               </button>
            </div>
            
            <div class="p-5 space-y-4">
               <span class="block text-[10px] text-white/40 uppercase font-bold tracking-wider">Selecione as categorias que deseja manter na seleção:</span>
               
               <div id="container-categorias-filtro" class="space-y-2 max-h-[200px] overflow-y-auto pr-1">
                  <!-- Inserido dinamicamente via JS -->
               </div>
               
               <div class="flex justify-between border-t border-white/5 pt-3">
                  <div class="flex gap-2">
                     <button type="button" class="px-2 py-1 text-[9px] font-bold bg-white/5 hover:bg-white/10 text-white/80 rounded transition-all" id="btn-filtro-selecionar-todos">Todos</button>
                     <button type="button" class="px-2 py-1 text-[9px] font-bold bg-white/5 hover:bg-white/10 text-white/80 rounded transition-all" id="btn-filtro-limpar-todos">Nenhum</button>
                  </div>
                  <div class="flex gap-2">
                     <button type="button" class="btn-secondary py-1 px-3 text-xs" id="btn-filtro-cancelar">Cancelar</button>
                     <button type="button" class="btn-primary py-1 px-3 text-xs bg-indigo-600 hover:bg-indigo-500 border-transparent text-white" id="btn-filtro-aplicar">OK</button>
                  </div>
               </div>
            </div>
          </div>
       </div>

      <!-- MODAL DE INGESTÃO E TRIAGEM DE ARQUIVOS GNSS -->
      <div id="container-ingestao-arquivos" class="fixed inset-0 bg-black/80 backdrop-blur-sm z-[var(--geo-z-modal)] hidden flex items-center justify-center p-4">
         <div class="glass-card w-full max-w-2xl rounded-technical shadow-2xl flex flex-col max-h-[85vh] overflow-hidden border border-mint-vibrant/20">
           <div class="px-6 py-4 border-b border-white/5 flex justify-between items-center shrink-0 bg-white/[0.02]">
             <h3 class="text-base font-bold text-white flex items-center gap-2">
               <i data-lucide="upload-cloud" class="w-5 h-5 text-mint-vibrant"></i>
               Triagem e Ingestão de Arquivos GNSS
             </h3>
             <button class="text-white/40 hover:text-white transition-colors" id="btn-fechar-modal-ingestao" type="button" title="Fechar">
               <i data-lucide="x" class="w-5 h-5"></i>
             </button>
           </div>
           
           <div class="p-6 overflow-y-auto flex-1 space-y-4">
             <p class="text-xs text-white/60 leading-relaxed">
               Defina os vínculos de base e configure a destinação para cada arquivo importado antes de processá-los na Mesa Geodésica.
             </p>

             <!-- Dropzone interna para clique/arraste adicional -->
             <div id="triagem-dropzone" class="border-2 border-dashed border-white/10 hover:border-mint-vibrant/40 rounded-xl p-6 text-center cursor-pointer transition-all flex flex-col justify-center items-center group relative overflow-hidden min-h-[120px]">
               <i id="triagem-dropzone-icon" data-lucide="upload-cloud" class="w-8 h-8 text-white/30 mb-2 group-hover:text-mint-vibrant transition-colors"></i>
               <span id="triagem-dropzone-title" class="text-xs font-bold text-white/70 group-hover:text-white transition-colors">Arraste múltiplos arquivos para triagem</span>
               <span id="triagem-dropzone-desc" class="text-[10px] text-white/40 mt-1">Suporta arquivos .GNS, .TXT, .CSV, .XLSX, .ODS</span>
             </div>
             
             <input type="file" id="triagem-file-input" class="hidden" multiple accept=".gns,.GNS,.txt,.TXT,.csv,.CSV,.xlsx,.XLSX,.ods,.ODS" />
             
             <!-- Fila de Arquivos -->
             <div id="triagem-fila-container" class="space-y-2 max-h-[300px] overflow-y-auto pr-1 hidden">
               <!-- Injetado dinamicamente via JS -->
             </div>
             
             <!-- Opções Globais -->
             <div class="bg-white/[0.02] border border-white/5 p-4 rounded flex flex-col md:flex-row gap-4 justify-between items-center hidden" id="triagem-opcoes-lote">
               <div class="flex items-center gap-2">
                 <input type="checkbox" id="chk-inverter-ne-mesa" class="rounded bg-white/5 border-white/10 text-mint-vibrant focus:ring-mint-vibrant" />
                 <label for="chk-inverter-ne-mesa" class="text-xs text-white/70 select-none font-bold cursor-pointer">Inverter coordenadas (Norte/Este) na importação</label>
               </div>
             </div>
           </div>
           
           <div class="px-6 py-4 border-t border-white/5 flex justify-end gap-3 shrink-0 bg-white/[0.01]">
             <button class="btn-secondary text-xs px-4 py-2" id="btn-cancelar-ingestao-modal" type="button">Cancelar</button>
             <button class="btn-primary text-xs px-5 py-2 flex items-center gap-2 font-bold hidden" id="btn-processar-lote-modal" type="button">
               <i data-lucide="play" class="w-4 h-4"></i>
               Iniciar Processamento
             </button>
           </div>
         </div>
      </div>

       <!-- MODAL DE PRÉ-VISUALIZAÇÃO DA DIVISA DE ANUÊNCIA -->
       <div id="modal-preview-divisa-anuencia" class="fixed inset-0 bg-black/85 backdrop-blur-md z-[var(--geo-z-modal)] hidden flex items-center justify-center p-3 md:p-6 animate-in fade-in duration-200">
          <div class="glass-card w-full max-w-5xl rounded-technical shadow-2xl flex flex-col max-h-[92vh] overflow-hidden border border-mint-vibrant/30 bg-[#0c1510]/95 text-white">
             
             <!-- Cabeçalho do Modal -->
             <div class="px-6 py-4 border-b border-white/10 flex justify-between items-center shrink-0 bg-white/[0.02]">
               <div class="flex items-center gap-3">
                 <div class="w-9 h-9 rounded-lg bg-mint-vibrant/10 border border-mint-vibrant/30 flex items-center justify-center shrink-0">
                   <i data-lucide="map-pin" class="w-5 h-5 text-mint-vibrant"></i>
                 </div>
                 <div>
                   <h3 class="text-sm md:text-base font-bold text-white flex items-center gap-2">
                     Pré-visualização da Divisa de Anuência
                     <span id="preview-anuencia-badge-conf" class="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-mint-vibrant/10 text-mint-vibrant border border-mint-vibrant/20 uppercase">
                       Carregando...
                     </span>
                   </h3>
                   <span id="preview-anuencia-subtitulo" class="text-[11px] text-white/50 block">
                     Confira exatamente qual pedaço da propriedade compõe a declaração antes de emiti-la.
                   </span>
                 </div>
               </div>
               <button class="text-white/40 hover:text-white p-1.5 hover:bg-white/10 rounded-lg transition-colors" id="btn-fechar-modal-preview-anuencia" type="button" title="Fechar Visualização">
                 <i data-lucide="x" class="w-5 h-5"></i>
               </button>
             </div>

             <!-- Corpo em Split-View (Mapa Interativo + Painel Técnico) -->
             <div class="flex-1 overflow-y-auto p-4 md:p-6 grid grid-cols-1 lg:grid-cols-12 gap-5">
               
               <!-- Coluna Esquerda: Mapa Interativo com Leaflet (7 colunas no LG) -->
               <div class="lg:col-span-7 flex flex-col gap-3">
                 <div class="relative w-full h-[360px] md:h-[460px] rounded-xl overflow-hidden border border-white/10 bg-[#070b09] shadow-inner group">
                   
                   <!-- Container do Leaflet -->
                   <div id="mapa-preview-anuencia-divisa" class="w-full h-full z-0"></div>

                   <!-- Overlay de Carregamento -->
                   <div id="loader-mapa-preview-anuencia" class="absolute inset-0 bg-[#0c1510]/80 backdrop-blur-sm flex flex-col items-center justify-center gap-3 z-20">
                     <i data-lucide="loader-2" class="w-8 h-8 text-mint-vibrant animate-spin"></i>
                     <span class="text-xs font-semibold text-white/70 tracking-wider uppercase">Carregando geometria da divisa...</span>
                   </div>

                   <!-- Legenda Flutuante sobre o Mapa -->
                   <div class="absolute bottom-3 left-3 bg-[#0c1510]/90 backdrop-blur-md border border-white/15 rounded-lg px-3 py-2 z-10 text-[10px] space-y-1.5 shadow-lg select-none">
                     <div class="flex items-center gap-2">
                       <div class="w-5 h-0.5 border-t-2 border-dashed border-slate-400"></div>
                       <span class="text-white/70">Contorno do Imóvel</span>
                     </div>
                     <div class="flex items-center gap-2">
                       <div class="w-5 h-1 bg-[#00f5a0] rounded-full shadow-[0_0_8px_#00f5a0]"></div>
                       <span class="text-mint-vibrant font-bold">Pedaço da Divisa (Anuência)</span>
                     </div>
                     <div class="flex items-center gap-2">
                       <div class="w-2.5 h-2.5 rounded-full border border-mint-vibrant bg-white"></div>
                       <span class="text-white/70">Vértices da Divisa</span>
                     </div>
                   </div>

                   <!-- Controle de Camadas / Basemap Rápido -->
                   <div class="absolute top-3 right-3 flex gap-1 bg-[#0c1510]/90 backdrop-blur-md border border-white/15 rounded-lg p-1 z-10 shadow-lg">
                     <button type="button" id="btn-preview-tile-satelite" class="px-2 py-1 text-[10px] font-bold rounded bg-mint-vibrant text-slate-900 transition-all shadow-sm">Satélite</button>
                     <button type="button" id="btn-preview-tile-escuro" class="px-2 py-1 text-[10px] font-bold rounded text-white/70 hover:text-white transition-all">Dark</button>
                   </div>
                 </div>

                 <!-- Dica no rodapé do mapa -->
                 <div class="text-[10px] text-white/40 flex items-center gap-1.5 italic px-1">
                   <i data-lucide="info" class="w-3.5 h-3.5 text-mint-vibrant/70 shrink-0"></i>
                   <span>Dica: Clique ou passe o cursor sobre os marcadores e a linha para inspecionar os vértices e medidas.</span>
                 </div>
               </div>

               <!-- Coluna Direita: Painel Técnico e Dados Topográficos (5 colunas no LG) -->
               <div class="lg:col-span-5 flex flex-col gap-4">
                 
                 <!-- Card de Métricas do Trecho -->
                 <div class="bg-white/[0.02] border border-white/10 rounded-xl p-4 space-y-3">
                   <div class="flex items-center justify-between border-b border-white/10 pb-2">
                     <span class="text-[11px] font-bold uppercase text-white/70 tracking-wider">Métricas do Trecho Lindeiro</span>
                     <span id="preview-anuencia-status-geo" class="text-[9px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 font-bold">VÁLIDO</span>
                   </div>

                   <div class="grid grid-cols-2 gap-3">
                     <div class="bg-white/5 border border-white/5 rounded-lg p-2.5">
                       <span class="text-[9px] text-white/40 uppercase block font-semibold">Extensão da Divisa</span>
                       <span id="preview-anuencia-extensao" class="text-sm font-bold font-mono text-mint-vibrant">-</span>
                     </div>
                     <div class="bg-white/5 border border-white/5 rounded-lg p-2.5">
                       <span class="text-[9px] text-white/40 uppercase block font-semibold">Caminhamento</span>
                       <span id="preview-anuencia-caminhamento" class="text-sm font-bold font-mono text-white">-</span>
                     </div>
                   </div>

                   <div class="grid grid-cols-2 gap-3 text-[11px]">
                     <div>
                       <span class="text-[9px] text-white/40 block">Vértices no Trecho:</span>
                       <strong id="preview-anuencia-qtd-vertices" class="text-white font-mono">-</strong>
                     </div>
                     <div>
                       <span class="text-[9px] text-white/40 block">Segmentos Lineares:</span>
                       <strong id="preview-anuencia-qtd-segmentos" class="text-white font-mono">-</strong>
                     </div>
                   </div>
                 </div>

                 <!-- Card do Confrontante & Imóvel -->
                 <div class="bg-white/[0.02] border border-white/10 rounded-xl p-4 space-y-2 text-xs">
                   <span class="text-[11px] font-bold uppercase text-white/70 tracking-wider block border-b border-white/10 pb-2">Dados da Anuência</span>
                   <div>
                     <span class="text-[10px] text-white/40 block">Confrontante Anuente:</span>
                     <strong id="preview-anuencia-nome-conf" class="text-white">-</strong>
                   </div>
                   <div class="grid grid-cols-2 gap-2 text-[11px]">
                     <div>
                       <span class="text-[9px] text-white/40 block">CPF / CNPJ:</span>
                       <span id="preview-anuencia-cpf-conf" class="font-mono text-white/80">-</span>
                     </div>
                     <div>
                       <span class="text-[9px] text-white/40 block">Lote / Matrícula:</span>
                       <span id="preview-anuencia-mat-conf" class="font-mono text-white/80">-</span>
                     </div>
                   </div>
                   <div class="pt-1">
                     <span class="text-[9px] text-white/40 block">Imóvel Requerente:</span>
                     <span id="preview-anuencia-imovel-req" class="text-white/80">-</span>
                   </div>
                 </div>

                 <!-- Tabela de Segmentos do Trecho -->
                 <div class="bg-white/[0.02] border border-white/10 rounded-xl p-3 flex-1 flex flex-col min-h-[160px] max-h-[220px]">
                   <span class="text-[10px] font-bold uppercase text-white/50 tracking-wider mb-2 block">Segmentos Mapeados no Trecho</span>
                   <div class="overflow-y-auto flex-1 pr-1">
                     <table class="w-full text-left border-collapse text-[10px]">
                       <thead>
                         <tr class="border-b border-white/10 text-white/40 uppercase font-semibold">
                           <th class="py-1 px-1.5">De ➔ Para</th>
                           <th class="py-1 px-1.5 text-right">Azimute</th>
                           <th class="py-1 px-1.5 text-right">Distância</th>
                         </tr>
                       </thead>
                       <tbody id="preview-anuencia-tbody-segmentos">
                         <tr>
                           <td colspan="3" class="py-4 text-center text-white/30 italic">Carregando segmentos...</td>
                         </tr>
                       </tbody>
                     </table>
                   </div>
                 </div>

               </div>

             </div>

             <!-- Rodapé com Ações -->
             <div class="px-6 py-3.5 border-t border-white/10 flex flex-wrap justify-between items-center gap-3 shrink-0 bg-white/[0.01]">
               <div class="flex items-center gap-2">
                 <button class="btn-secondary text-xs px-3.5 py-2 flex items-center gap-1.5 border-white/10 text-white/70 hover:text-white" id="btn-preview-cancelar" type="button">
                   Fechar
                 </button>
               </div>
               <div class="flex items-center gap-2.5">
                 <button class="btn-secondary text-xs px-3.5 py-2 flex items-center gap-1.5 border-white/10 hover:border-mint-vibrant/30 text-white active:scale-95" id="btn-preview-focar-cad" type="button" title="Destacar e centralizar este trecho no Canvas CAD principal">
                   <i data-lucide="locate" class="w-4 h-4 text-mint-vibrant"></i>
                   <span>Ver no CAD Principal</span>
                 </button>
                 <button class="btn-primary text-xs px-4 py-2 flex items-center gap-1.5 font-bold shadow-lg shadow-mint-vibrant/10 active:scale-95" id="btn-preview-gerar-anuencia" type="button">
                   <i data-lucide="file-check" class="w-4 h-4"></i>
                   <span>Gerar Anuência Oficial</span>
                 </button>
               </div>
             </div>

          </div>
       </div>

       <!-- Modal da Nuvem centralizado globalmente em principal.html -->

</div>
  `;
};