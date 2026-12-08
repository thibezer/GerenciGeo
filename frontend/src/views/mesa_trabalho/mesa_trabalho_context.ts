import L from 'leaflet';

export interface MesaTrabalhoContext {
  currentLevId: number | null;
  currentMatriculaId: number | null;
  currentProfissionalId: number | null;
  currentLevantamento: any;

  matriculasList: any[];
  pontosList: any[];
  segmentosList: any[];
  confrontantesList: any[];
  triagemMap: L.Map | null;
  mapaController: any; // MesaTrabalhoMapa
  canvasInteracao?: any;
  ferramentaCaneta?: any;
  ferramentaOffsetMapa?: any;
  ferramentaDivisaoLotes?: any;
  filesQueue: { file: File; destination: string; matricula_id?: number | null; base_escolhida_id?: number | null }[];
  modoCoordenadas: string;
  /** Nome exibido na coluna de identificação da tabela de pontos: nome do vértice ou código SIGEF. */
  modoNomePonto: 'vertice' | 'sigef';
  etapaAtiva: string;
  modoReordenarAtivo: boolean;

  selectedPontoIds: number[];
  selectedVizinhoPontoIds: number[];
  lastSelectedPontoId: number | null;
  selectedSegmentoId?: string | number | null;
  selectedSegmento?: any | null;
  selectSegmentoFromMapa?: (segmento: any) => void;
  limparSelecaoSegmento?: () => void;
  currentSortColumn: string;
  currentSortDirection: 'asc' | 'desc';
  searchFilterValue: string;
  searchFilterOrdenadorValue: string;
  filtroRapidoAtivo: string;
  ocultarForaPoligono: boolean;
  modoCliqueSequencialAtivo: boolean;
  bancoPontosExibido: boolean;
  /** Poligonal homologada desenhada no mapa em Peças de Cartório (não troca a fonte da tabela de vértices) */
  poligonalHomologadaVisivel?: boolean;
  bancoPontosList: any[];
  /** Pontos homologados da tabela `pontos` (/pontos-homologados) — outro formato/ids que bancoPontosList (tabela banco_pontos). Só para a poligonal de Peças de Cartório. */
  pontosHomologadosList?: any[];
  pontosVizinhosList: any[];
  /** Controla se os vértices de vizinhos importados devem ser renderizados no mapa (true por padrão) */
  exibirVizinhosNoMapa?: boolean;
  travamentoInicio: number;
  travamentoFim: number;
  travamentoInicioPontoId: number | null;
  travamentoFimPontoId: number | null;
  sequenciaCliqueProximoIndice: number | null;
  arquivosDesativadosList?: string[];
  lastFittedLevId?: number | null;

  // Funções centrais e callbacks
  loadLevantamentoDetails: () => Promise<void>;
  loadWorkspaceArquivos: () => Promise<void>;
  carregarHomologacaoDados: (profissionalId: number) => Promise<void>;
  renderMatriculaDados: () => void;
  atualizarPolilinhaMapaTemp: () => void;
  atualizarDestaqueLinhasTabela: () => void;
  renderListaReordenarSimplificada: () => void;
  alternarEtapa: (etapa: string) => void;
  /** Hook opcional chamado a cada troca de etapa (ex.: camada de confrontantes no mapa). */
  aoMudarEtapa?: (etapa: string) => void;
  switchMatriculaTab: (matriculaId: number | null) => void;
  renderFilaArquivos: () => void;
  inicializarEventosCartorio: () => void;
  inicializarEventosOrdenador?: () => void;
  carregarSugestoesNumeracao: () => void;
  carregarConfrontantesAtivosSelect: () => Promise<void>;
  selectPontoFromTabela: (pontoId: number) => void;
  /** Clique num vértice do mapa: numera no "Caminhar Clique" ou seleciona o ponto */
  cliqueVerticeMapa?: (pontoId: number | string, evOrig?: MouseEvent) => void;
  aplicarLargurasSplitters: () => void;

  // Funções utilitárias e de reordenação
  latLonToUTM: (lat: number, lon: number) => { e: number; n: number; zone: number };
  subirPonto: (pontoId: number) => void;
  descerPonto: (pontoId: number) => void;
  moverPontoPosicao: (pontoId: number, novaPosicao: number) => void;
  salvarRascunhoLocal: () => void;
  verificarRascunhoLocal: () => void;
  subirPontoSimplificado: (pontoId: number) => void;
  descerPontoSimplificado: (pontoId: number) => void;
  inverterOrdemPerimetral: () => void;
  definirInicioMaisAoNorte: () => void;
  lidarCliqueMarcadorSequencial: (pontoId: number | string) => void;
  obterPontosParaOrdenacao: () => any[];
  alternarModoReordenarManual: (ativo: boolean) => void;
  gerenciadorHistorico?: any;
  salvarEstadoHistorico?: (descricao: string) => void;
  desfazerHistorico?: () => boolean;
  refazerHistorico?: () => boolean;
  abrirModalUnificacaoSobrepostos?: () => Promise<void>;
  expandirIngestao?: () => void;
  colapsarIngestao?: () => void;
  atualizarPainelPropriedades?: () => void;
  /** Área calculada pelos vértices da matrícula ativa (null enquanto não carregada ou sem vértices suficientes) */
  areaMedida?: import('./area_medida').AreaMedida | null;
}
