import { API_BASE } from '../config';
import type { RouteDef } from '../types';
import { initIcons, customAlert, escapeHtml } from '../utils';
import { renderBotoesPaginacaoHtml } from '../utils/lista_padrao';

const ehAmbienteLocal = (): boolean =>
  typeof window !== 'undefined' && (
    window.location.origin.includes('localhost') ||
    window.location.origin.includes('127.0.0.1') ||
    window.location.origin.includes('[::1]')
  );

type SegmentoMatricula = 'todas' | 'com_pdf' | 'sem_pdf' | 'com_sigef' | 'sem_marca';
type CampoOrdemMat = 'numero' | 'propriedade' | 'cartorio' | 'area' | 'documentos';
type DirecaoOrdemMat = 'asc' | 'desc';

interface MatriculaGlobal {
  id: number;
  propriedade_id: number;
  levantamento_id?: number | null;
  numero_matricula?: string | null;
  numero?: string | null;
  cnm?: string | null;
  denominacao?: string | null;
  nome_propriedade?: string | null;
  proprietarios_nomes?: string | null;
  cri_comarca?: string | null;
  cartorio?: string | null;
  municipio_localizacao?: string | null;
  propriedade_municipio?: string | null;
  uf_localizacao?: string | null;
  propriedade_uf?: string | null;
  livro_registro?: string | null;
  livro?: string | null;
  folha_registro?: string | null;
  folha?: string | null;
  area_ha?: number | string | null;
  area_sigef_ha?: number | string | null;
  ccir?: string | null;
  itr?: string | null;
  georreferenciamento?: string | null;
  data_abertura?: string | null;
  data_emissao_certidao?: string | null;
  tem_pdf?: boolean;
  tem_pdf_limpo?: boolean;
  tem_memorial_sigef?: boolean;
  tem_mapa_sigef?: boolean;
}

interface UiModalElement extends HTMLElement {
  abrir?: () => void;
  fechar?: () => void;
}

let atalhoBuscaMat: ((e: KeyboardEvent) => void) | null = null;

export const matriculasRoute: RouteDef = {
  render: () => `
    <div class="gap-2 animate-in fade-in slide-in-from-bottom-4 duration-500 flex flex-col h-full min-h-0 flex-1">
      <div class="lp-bar">
        <div class="lp-bar-left">
          <h2 class="lp-titulo">Matrículas</h2>
          <div class="lp-seg" role="tablist" aria-label="Filtrar matrículas">
            <button type="button" class="lp-seg-btn is-active" data-seg-mat="todas" role="tab" aria-selected="true">Todas <span class="lp-seg-n" id="matriculas-total-badge">0</span></button>
            <button type="button" class="lp-seg-btn" data-seg-mat="com_pdf" role="tab" aria-selected="false">Com PDF</button>
            <button type="button" class="lp-seg-btn" data-seg-mat="sem_pdf" role="tab" aria-selected="false">Sem PDF</button>
            <button type="button" class="lp-seg-btn" data-seg-mat="com_sigef" role="tab" aria-selected="false">Com SIGEF</button>
            <button type="button" class="lp-seg-btn" data-seg-mat="sem_marca" role="tab" aria-selected="false">Sem Marca</button>
          </div>
        </div>
        <div class="lp-bar-right">
          <label class="lp-busca" style="width:clamp(180px,22vw,340px)">
            <i data-lucide="search"></i>
            <input type="text" id="busca-matriculas" placeholder="Buscar por nº, CNM, propriedade, proprietário, CRI..." autocomplete="off">
            <span class="lp-busca-fim">
              <kbd class="lp-kbd" title="Atalho: pressione / para buscar">/</kbd>
            </span>
          </label>
          <button type="button" id="btn-recarregar-matriculas" class="lp-btn-sec" title="Atualizar lista">
            <i data-lucide="refresh-cw" class="w-4 h-4"></i>
            <span class="hidden sm:inline">Atualizar</span>
          </button>
        </div>
      </div>

      <div class="lp-card">
        <div class="lp-wrap overflow-x-auto overflow-y-auto flex-1 min-h-0">
          <table class="lp-tabela" id="tbl-matriculas">
            <thead>
              <tr>
                <th class="w-44 lp-ordenavel" data-ordem="numero" aria-sort="ascending" tabindex="0">Matrícula / CNM<span class="lp-sort-ico"></span></th>
                <th class="lp-ordenavel" data-ordem="propriedade" tabindex="0">Propriedade / Proprietário(s)<span class="lp-sort-ico"></span></th>
                <th class="w-56 lp-ordenavel" data-ordem="cartorio" tabindex="0">Cartório (CRI) / Local<span class="lp-sort-ico"></span></th>
                <th class="w-32 text-right lp-ordenavel" data-ordem="area" tabindex="0">Área (ha)<span class="lp-sort-ico"></span></th>
                <th class="w-52 lp-ordenavel" data-ordem="documentos" tabindex="0">Documentos<span class="lp-sort-ico"></span></th>
              </tr>
            </thead>
            <tbody id="tbl-matriculas-corpo"></tbody>
          </table>
          <div id="tabela-matriculas-status" class="hidden" role="status" aria-live="polite"></div>
        </div>

        <div class="lp-rodape">
          <div class="flex items-center gap-2">
            <span>Linhas por página</span>
            <ui-select id="paginacao-matriculas-limite" value="25" class="w-16 h-7">
              <option value="10">10</option>
              <option value="25">25</option>
              <option value="50">50</option>
              <option value="100">100</option>
            </ui-select>
            <span id="paginacao-matriculas-info">Mostrando 0–0 de 0 matrículas</span>
          </div>
          <div class="flex items-center gap-1" id="paginacao-matriculas"></div>
        </div>
      </div>
    </div>

    <!-- Modal de Detalhes, Abertura Rápida de Arquivos e Edição Permissiva (sem exclusão) -->
    <ui-modal id="modal-matricula-geral" tamanho="lg" titulo="Detalhes da Matrícula">
      <div class="p-3 sm:p-4 space-y-3 max-h-[78vh] overflow-y-auto custom-scrollbar">
        <!-- Cabeçalho contextual e ações rápidas -->
        <div class="rounded-xl bg-white/[0.03] border border-white/10 p-3 space-y-2.5">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div class="text-[11px] uppercase tracking-wider text-white/40 font-semibold">Propriedade vinculada</div>
              <div class="text-sm font-bold text-white flex items-center gap-2" id="mat-geral-prop-nome">—</div>
              <div class="text-[11px] text-white/55" id="mat-geral-proprietarios">—</div>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <button type="button" id="btn-mat-ir-propriedade" class="px-3 py-1.5 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/30 text-sky-300 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer">
                <i data-lucide="home" class="w-3.5 h-3.5"></i>
                Ir para Propriedade
              </button>
              <button type="button" id="btn-mat-ir-mesa" class="hidden px-3 py-1.5 rounded-lg bg-mint-vibrant/15 hover:bg-mint-vibrant/25 border border-mint-vibrant/30 text-mint-vibrant text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer">
                <i data-lucide="map" class="w-3.5 h-3.5"></i>
                Abrir na Mesa
              </button>
            </div>
          </div>

          <!-- Botões de abertura rápida de arquivos -->
          <div class="pt-2 border-t border-white/10 flex flex-wrap items-center gap-2">
            <span class="text-[11px] text-white/45 font-medium mr-1">Abrir arquivo:</span>
            <button type="button" id="btn-mat-abrir-pdf-original" class="px-2.5 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed">
              <i data-lucide="file-text" class="w-3.5 h-3.5 text-amber-300"></i>
              Certidão (PDF Original)
            </button>
            <button type="button" id="btn-mat-abrir-pdf-limpo" class="px-2.5 py-1.5 rounded-lg bg-mint-vibrant/15 hover:bg-mint-vibrant/25 border border-mint-vibrant/30 text-mint-vibrant text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed">
              <i data-lucide="sparkles" class="w-3.5 h-3.5"></i>
              Sem Marca d'Água
            </button>
            <button type="button" id="btn-mat-abrir-memorial" class="px-2.5 py-1.5 rounded-lg bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/30 text-sky-300 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed">
              <i data-lucide="file-check-2" class="w-3.5 h-3.5"></i>
              Memorial SIGEF
            </button>
            <button type="button" id="btn-mat-abrir-mapa" class="px-2.5 py-1.5 rounded-lg bg-purple-500/15 hover:bg-purple-500/25 border border-purple-500/30 text-purple-300 text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed">
              <i data-lucide="map-pin" class="w-3.5 h-3.5"></i>
              Mapa SIGEF
            </button>
          </div>
        </div>

        <!-- Formulário de edição permissiva -->
        <form id="form-matricula-geral" class="space-y-3">
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Nº Matrícula *</label>
              <input type="text" name="numero_matricula" required class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">CNM (Código Nacional)</label>
              <input type="text" name="cnm" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Denominação / Gleba</label>
              <input type="text" name="denominacao" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Área Registrada (ha)</label>
              <input type="number" step="0.0001" name="area_ha" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Área SIGEF (ha)</label>
              <input type="number" step="0.0001" name="area_sigef_ha" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Livro</label>
              <input type="text" name="livro_registro" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Folha</label>
              <input type="text" name="folha_registro" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Comarca do CRI</label>
              <input type="text" name="cri_comarca" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Município de Localização</label>
              <input type="text" name="municipio_localizacao" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">UF</label>
              <input type="text" maxlength="2" name="uf_localizacao" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white uppercase focus:border-mint-vibrant outline-none" />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">CCIR</label>
              <input type="text" name="ccir" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">ITR / NIRF</label>
              <input type="text" name="itr" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Certificação SIGEF / Georref.</label>
              <input type="text" name="georreferenciamento" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Data de Abertura</label>
              <input type="text" name="data_abertura" placeholder="DD/MM/AAAA" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
            <div>
              <label class="block text-[11px] font-semibold text-white/60 mb-1">Data de Emissão da Certidão</label>
              <input type="text" name="data_emissao_certidao" placeholder="DD/MM/AAAA" class="w-full px-2.5 py-1.5 rounded-lg bg-black/30 border border-white/15 text-xs text-white focus:border-mint-vibrant outline-none" />
            </div>
          </div>

          <!-- Upload / Substituição rápida de arquivos -->
          <div class="pt-2 border-t border-white/10">
            <div class="text-[11px] font-semibold text-white/55 mb-2">Anexar ou substituir arquivos (sincronizados na nuvem)</div>
            <div class="flex flex-wrap gap-2">
              <label class="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-white/80 cursor-pointer flex items-center gap-1.5 transition-colors">
                <i data-lucide="upload" class="w-3.5 h-3.5 text-amber-300"></i>
                <span>Enviar PDF da Matrícula</span>
                <input type="file" id="inp-mat-geral-pdf" accept=".pdf,.png,.jpg,.jpeg,.webp" class="hidden" />
              </label>
              <label class="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-white/80 cursor-pointer flex items-center gap-1.5 transition-colors">
                <i data-lucide="upload" class="w-3.5 h-3.5 text-sky-300"></i>
                <span>Enviar Memorial SIGEF</span>
                <input type="file" id="inp-mat-geral-memorial" accept=".pdf,.png,.jpg,.jpeg,.webp" class="hidden" />
              </label>
              <label class="px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-xs text-white/80 cursor-pointer flex items-center gap-1.5 transition-colors">
                <i data-lucide="upload" class="w-3.5 h-3.5 text-purple-300"></i>
                <span>Enviar Mapa SIGEF</span>
                <input type="file" id="inp-mat-geral-mapa" accept=".pdf,.png,.jpg,.jpeg,.webp" class="hidden" />
              </label>
            </div>
          </div>
        </form>
      </div>

      <div slot="footer" class="flex items-center justify-between gap-2 p-3 border-t border-white/10">
        <span class="text-[11px] text-white/40">Edição rápida habilitada (exclusão apenas na tela da propriedade)</span>
        <div class="flex items-center gap-2">
          <ui-botao variante="secundario" id="btn-fechar-modal-mat-geral" dismiss-modal>Fechar</ui-botao>
          <ui-botao variante="primario" id="btn-salvar-modal-mat-geral">Salvar Alterações</ui-botao>
        </div>
      </div>
    </ui-modal>
  `,
  setup: () => {
    initIcons();

    let todasMatriculas: MatriculaGlobal[] = [];
    let termoBusca = '';
    let segmentoAtual: SegmentoMatricula = 'todas';
    let campoOrdem: CampoOrdemMat = 'numero';
    let direcaoOrdem: DirecaoOrdemMat = 'asc';
    let paginaAtual = 1;
    let limitePorPagina = 25;
    let matriculaAberta: MatriculaGlobal | null = null;
    let salvandoModal = false;

    const inputBusca = document.getElementById('busca-matriculas') as HTMLInputElement | null;
    const corpoTabela = document.getElementById('tbl-matriculas-corpo');
    const elStatus = document.getElementById('tabela-matriculas-status');
    const elPaginacao = document.getElementById('paginacao-matriculas');
    const modalEl = document.getElementById('modal-matricula-geral') as UiModalElement | null;
    const formEl = document.getElementById('form-matricula-geral') as HTMLFormElement | null;

    const abrirUrlAutenticada = async (url: string) => {
      try {
        const res = await fetch(url);
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          await customAlert(err.detail || err.error || 'Arquivo não encontrado ou ainda não sincronizado.', 'Aviso');
          return;
        }
        const blob = await res.blob();
        const blobUrl = URL.createObjectURL(blob);
        window.open(blobUrl, '_blank', 'noopener');
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      } catch (e) {
        await customAlert('Falha ao abrir o arquivo da matrícula.', 'Erro');
      }
    };

    const formatarArea = (v: number | string | null | undefined): string => {
      const n = Number(v);
      if (!Number.isFinite(n) || n <= 0) return '—';
      return n.toLocaleString('pt-BR', { minimumFractionDigits: 4, maximumFractionDigits: 4 }) + ' ha';
    };

    const filtrarLista = (): MatriculaGlobal[] => {
      const q = termoBusca.trim().toLowerCase();
      return todasMatriculas.filter((m) => {
        if (segmentoAtual === 'com_pdf' && !m.tem_pdf) return false;
        if (segmentoAtual === 'sem_pdf' && m.tem_pdf) return false;
        if (segmentoAtual === 'com_sigef' && !m.tem_memorial_sigef && !m.tem_mapa_sigef) return false;
        if (segmentoAtual === 'sem_marca' && !m.tem_pdf_limpo) return false;

        if (!q) return true;
        const campos = [
          m.numero_matricula,
          m.numero,
          m.cnm,
          m.denominacao,
          m.nome_propriedade,
          m.proprietarios_nomes,
          m.cri_comarca,
          m.cartorio,
          m.municipio_localizacao,
          m.propriedade_municipio,
          m.ccir,
          m.itr,
          m.georreferenciamento,
        ];
        return campos.some((c) => String(c || '').toLowerCase().includes(q));
      });
    };

    const setTotal = (filtradasCount: number, totalCount: number) => {
      const badge = document.getElementById('matriculas-total-badge');
      if (badge) {
        badge.textContent = filtradasCount === totalCount ? String(totalCount) : `${filtradasCount} / ${totalCount}`;
      }
    };

    const mostrarEstado = (_tipo: 'carregando' | 'vazio' | 'busca-vazia' | 'erro', titulo: string, descricao = '', comLimpar = false) => {
      if (!elStatus) return;
      elStatus.classList.remove('hidden');
      const btnLimpar = comLimpar
        ? `<button type="button" data-estado-acao="limpar" class="mt-2 px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/15 text-white text-xs font-semibold cursor-pointer">Limpar filtros</button>`
        : '';
      elStatus.innerHTML = `
        <div class="py-10 text-center space-y-1.5">
          <div class="text-sm font-semibold text-white/80">${escapeHtml(titulo)}</div>
          ${descricao ? `<div class="text-xs text-white/45">${escapeHtml(descricao)}</div>` : ''}
          ${btnLimpar}
        </div>
      `;
    };

    const contarDocs = (m: any): number =>
      (m.tem_pdf ? 1 : 0) + (m.tem_pdf_limpo ? 1 : 0) + (m.tem_memorial_sigef ? 1 : 0) + (m.tem_mapa_sigef ? 1 : 0);

    const ordenarLista = (lista: any[]): any[] => {
      const fator = direcaoOrdem === 'asc' ? 1 : -1;
      return [...lista].sort((a, b) => {
        let cmp = 0;
        if (campoOrdem === 'area') {
          cmp = (Number(a.area_ha) || 0) - (Number(b.area_ha) || 0);
        } else if (campoOrdem === 'documentos') {
          cmp = contarDocs(a) - contarDocs(b);
        } else if (campoOrdem === 'propriedade') {
          cmp = String(a.nome_propriedade || '').localeCompare(String(b.nome_propriedade || ''), 'pt-BR', { numeric: true, sensitivity: 'base' });
        } else if (campoOrdem === 'cartorio') {
          cmp = String(a.cri_comarca || a.cartorio || '').localeCompare(String(b.cri_comarca || b.cartorio || ''), 'pt-BR', { numeric: true, sensitivity: 'base' });
        } else {
          cmp = String(a.numero_matricula || a.numero || '').localeCompare(String(b.numero_matricula || b.numero || ''), 'pt-BR', { numeric: true, sensitivity: 'base' });
        }
        return cmp !== 0 ? cmp * fator : (Number(b.id) - Number(a.id));
      });
    };

    const atualizarHeadersOrdem = () => {
      document.querySelectorAll<HTMLElement>('#tbl-matriculas th[data-ordem]').forEach((th) => {
        if (th.getAttribute('data-ordem') === campoOrdem) {
          th.setAttribute('aria-sort', direcaoOrdem === 'asc' ? 'ascending' : 'descending');
        } else {
          th.removeAttribute('aria-sort');
        }
      });
    };

    const renderTabela = () => {
      if (!corpoTabela || !elStatus || !elPaginacao) return;

      atualizarHeadersOrdem();
      const filtradas = ordenarLista(filtrarLista());
      setTotal(filtradas.length, todasMatriculas.length);

      const elInfoPag = document.getElementById('paginacao-matriculas-info');
      if (todasMatriculas.length === 0) {
        corpoTabela.innerHTML = '';
        elPaginacao.innerHTML = '';
        if (elInfoPag) elInfoPag.textContent = 'Mostrando 0–0 de 0 matrículas';
        mostrarEstado('vazio', 'Nenhuma matrícula cadastrada', 'As matrículas cadastradas nas propriedades aparecerão aqui para acesso rápido.');
        initIcons();
        return;
      }

      if (filtradas.length === 0) {
        corpoTabela.innerHTML = '';
        elPaginacao.innerHTML = '';
        if (elInfoPag) elInfoPag.textContent = 'Mostrando 0–0 de 0 matrículas';
        mostrarEstado('busca-vazia', 'Nenhuma matrícula encontrada', 'Ajuste os termos de busca ou os filtros acima.', true);
        initIcons();
        return;
      }

      elStatus.innerHTML = '';
      elStatus.classList.add('hidden');
      const total = filtradas.length;
      const totalPaginas = Math.max(1, Math.ceil(total / limitePorPagina));
      if (paginaAtual > totalPaginas) paginaAtual = totalPaginas;
      const inicioIdx = (paginaAtual - 1) * limitePorPagina;
      const fimIdx = Math.min(inicioIdx + limitePorPagina, total);
      const itens = filtradas.slice(inicioIdx, fimIdx);

      if (elInfoPag) {
        elInfoPag.textContent = `Mostrando ${inicioIdx + 1}–${fimIdx} de ${total} matrículas`;
      }

      corpoTabela.innerHTML = itens
        .map((m: MatriculaGlobal) => {
          const numMat = escapeHtml(m.numero_matricula || m.numero || `#${m.id}`);
          const livro = m.livro_registro || m.livro;
          const folha = m.folha_registro || m.folha;
          const livroFolha = livro || folha ? `Lv. ${escapeHtml(livro || '—')} • Fls. ${escapeHtml(folha || '—')}` : '';
          const cnmTxt = m.cnm ? `CNM: ${escapeHtml(m.cnm)}` : '';
          const subLinha1 = [cnmTxt, livroFolha].filter(Boolean).join(' • ') || (m.denominacao ? escapeHtml(m.denominacao) : '—');

          const propNome = escapeHtml(m.nome_propriedade || `Propriedade #${m.propriedade_id}`);
          const proprietarios = escapeHtml(m.proprietarios_nomes || 'Sem proprietário vinculado');

          const cri = escapeHtml(m.cri_comarca || m.cartorio || 'CRI não informado');
          const mun = m.municipio_localizacao || m.propriedade_municipio || '';
          const uf = m.uf_localizacao || m.propriedade_uf || '';
          const localTxt = mun ? `${escapeHtml(mun)}${uf ? '/' + escapeHtml(uf) : ''}` : 'Local não informado';

          const areaReg = formatarArea(m.area_ha);
          const areaSigef = Number(m.area_sigef_ha) > 0 ? `<div class="text-[10px] text-sky-300/80 font-mono">SIGEF: ${formatarArea(m.area_sigef_ha)}</div>` : '';

          const badges: string[] = [];
          if (m.tem_pdf) badges.push(`<span class="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/25 text-[10px] font-semibold">PDF</span>`);
          if (m.tem_pdf_limpo) badges.push(`<span class="px-1.5 py-0.5 rounded bg-mint-vibrant/15 text-mint-vibrant border border-mint-vibrant/25 text-[10px] font-semibold">Sem Marca</span>`);
          if (m.tem_memorial_sigef) badges.push(`<span class="px-1.5 py-0.5 rounded bg-sky-500/15 text-sky-300 border border-sky-500/25 text-[10px] font-semibold">Memorial</span>`);
          if (m.tem_mapa_sigef) badges.push(`<span class="px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 border border-purple-500/25 text-[10px] font-semibold">Mapa</span>`);
          if (badges.length === 0) badges.push(`<span class="text-[11px] text-white/30">Sem arquivos</span>`);

          return `
            <tr data-id="${m.id}" tabindex="0" class="cursor-pointer hover:bg-white/[0.04] transition-colors">
              <td>
                <div class="font-bold text-white text-xs font-mono">Mat. ${numMat}</div>
                <div class="text-[10px] text-white/45 truncate max-w-[180px]" title="${subLinha1}">${subLinha1}</div>
              </td>
              <td>
                <div class="font-semibold text-white/90 text-xs truncate max-w-[260px]" title="${propNome}">${propNome}</div>
                <div class="text-[11px] text-white/45 truncate max-w-[260px]" title="${proprietarios}">${proprietarios}</div>
              </td>
              <td>
                <div class="text-xs text-white/80 truncate max-w-[210px]" title="${cri}">${cri}</div>
                <div class="text-[10px] text-white/45 truncate max-w-[210px]">${localTxt}</div>
              </td>
              <td class="text-right font-mono text-xs text-white/85">
                <div>${areaReg}</div>
                ${areaSigef}
              </td>
              <td>
                <div class="flex flex-wrap gap-1">${badges.join('')}</div>
              </td>
            </tr>
          `;
        })
        .join('');

      elPaginacao.innerHTML = renderBotoesPaginacaoHtml(paginaAtual, totalPaginas);
      elPaginacao.querySelectorAll<HTMLButtonElement>('button[data-pagina]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const p = Number(btn.getAttribute('data-pagina') || 1);
          if (p >= 1 && p <= totalPaginas) {
            paginaAtual = p;
            renderTabela();
          }
        });
      });
      initIcons();
    };

    const atualizarEstadoBotoesArquivoModal = (m: MatriculaGlobal) => {
      const btnOrig = document.getElementById('btn-mat-abrir-pdf-original') as HTMLButtonElement | null;
      const btnLimpo = document.getElementById('btn-mat-abrir-pdf-limpo') as HTMLButtonElement | null;
      const btnMem = document.getElementById('btn-mat-abrir-memorial') as HTMLButtonElement | null;
      const btnMapa = document.getElementById('btn-mat-abrir-mapa') as HTMLButtonElement | null;

      if (btnOrig) btnOrig.disabled = !m.tem_pdf;
      if (btnLimpo) btnLimpo.disabled = !m.tem_pdf_limpo;
      if (btnMem) btnMem.disabled = !m.tem_memorial_sigef;
      if (btnMapa) btnMapa.disabled = !m.tem_mapa_sigef;
    };

    const abrirModalMatricula = (id: number) => {
      const m = todasMatriculas.find((x) => Number(x.id) === Number(id));
      if (!m || !formEl) return;
      matriculaAberta = m;

      if (modalEl) {
        modalEl.setAttribute('titulo', `Matrícula ${m.numero_matricula || m.numero || `#${m.id}`}`);
      }

      const propNomeEl = document.getElementById('mat-geral-prop-nome');
      const propsEl = document.getElementById('mat-geral-proprietarios');
      if (propNomeEl) propNomeEl.textContent = m.nome_propriedade || `Propriedade #${m.propriedade_id}`;
      if (propsEl) propsEl.textContent = m.proprietarios_nomes || 'Sem proprietário vinculado';

      const btnMesa = document.getElementById('btn-mat-ir-mesa');
      if (btnMesa) {
        if (ehAmbienteLocal() && m.levantamento_id) btnMesa.classList.remove('hidden');
        else btnMesa.classList.add('hidden');
      }

      const setVal = (name: string, val: string | number | null | undefined) => {
        const inp = formEl.elements.namedItem(name) as HTMLInputElement | null;
        if (inp) inp.value = val !== null && val !== undefined ? String(val) : '';
      };

      setVal('numero_matricula', m.numero_matricula || m.numero || '');
      setVal('cnm', m.cnm || '');
      setVal('denominacao', m.denominacao || '');
      setVal('area_ha', m.area_ha ?? '');
      setVal('area_sigef_ha', m.area_sigef_ha ?? '');
      setVal('livro_registro', m.livro_registro || m.livro || '');
      setVal('folha_registro', m.folha_registro || m.folha || '');
      setVal('cri_comarca', m.cri_comarca || m.cartorio || '');
      setVal('municipio_localizacao', m.municipio_localizacao || m.propriedade_municipio || '');
      setVal('uf_localizacao', m.uf_localizacao || m.propriedade_uf || '');
      setVal('ccir', m.ccir || '');
      setVal('itr', m.itr || '');
      setVal('georreferenciamento', m.georreferenciamento || '');
      setVal('data_abertura', m.data_abertura || '');
      setVal('data_emissao_certidao', m.data_emissao_certidao || '');

      atualizarEstadoBotoesArquivoModal(m);

      if (modalEl?.abrir) modalEl.abrir();
      else modalEl?.classList.remove('hidden');
      initIcons();
    };

    const fecharModal = () => {
      if (modalEl?.fechar) modalEl.fechar();
      else modalEl?.classList.add('hidden');
      matriculaAberta = null;
    };

    const loadMatriculas = async () => {
      mostrarEstado('carregando', 'Carregando matrículas...');
      try {
        const res = await fetch(`${API_BASE}/matriculas`);
        if (!res.ok) throw new Error('Falha ao buscar matrículas');
        const data = await res.json();
        todasMatriculas = Array.isArray(data) ? data : [];
        renderTabela();
      } catch (err) {
        mostrarEstado('erro', 'Erro ao carregar matrículas', 'Verifique a conexão com o servidor e tente novamente.');
      }
    };

    // Eventos de busca e segmentos
    inputBusca?.addEventListener('input', () => {
      termoBusca = inputBusca.value;
      paginaAtual = 1;
      renderTabela();
    });

    if (inputBusca) {
      atalhoBuscaMat = (e: KeyboardEvent) => {
        if (e.key === '/' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
          e.preventDefault();
          inputBusca.focus();
        }
      };
      document.addEventListener('keydown', atalhoBuscaMat);
    }

    document.querySelectorAll('[data-seg-mat]').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-seg-mat]').forEach((b) => {
          b.classList.remove('is-active');
          b.setAttribute('aria-selected', 'false');
        });
        btn.classList.add('is-active');
        btn.setAttribute('aria-selected', 'true');
        segmentoAtual = (btn.getAttribute('data-seg-mat') as SegmentoMatricula) || 'todas';
        paginaAtual = 1;
        renderTabela();
      });
    });

    const alternarOrdem = (th: HTMLElement) => {
      const campo = th.getAttribute('data-ordem') as CampoOrdemMat | null;
      if (!campo) return;
      if (campo === campoOrdem) {
        direcaoOrdem = direcaoOrdem === 'asc' ? 'desc' : 'asc';
      } else {
        campoOrdem = campo;
        direcaoOrdem = campo === 'area' || campo === 'documentos' ? 'desc' : 'asc';
      }
      paginaAtual = 1;
      renderTabela();
    };

    document.querySelectorAll<HTMLElement>('#tbl-matriculas th[data-ordem]').forEach((th) => {
      th.addEventListener('click', () => alternarOrdem(th));
      th.addEventListener('keydown', (e: KeyboardEvent) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          alternarOrdem(th);
        }
      });
    });

    document.getElementById('paginacao-matriculas-limite')?.addEventListener('change', (e: Event) => {
      const target = e.target as HTMLSelectElement | null;
      limitePorPagina = Number(target?.value || 25) || 25;
      paginaAtual = 1;
      renderTabela();
    });

    document.getElementById('btn-recarregar-matriculas')?.addEventListener('click', loadMatriculas);

    elStatus?.addEventListener('click', (e: MouseEvent) => {
      const acao = (e.target as HTMLElement).closest<HTMLElement>('[data-estado-acao]')?.getAttribute('data-estado-acao');
      if (acao === 'limpar') {
        termoBusca = '';
        if (inputBusca) inputBusca.value = '';
        segmentoAtual = 'todas';
        document.querySelectorAll('[data-seg-mat]').forEach((b) => {
          const ativo = b.getAttribute('data-seg-mat') === 'todas';
          b.classList.toggle('is-active', ativo);
          b.setAttribute('aria-selected', ativo ? 'true' : 'false');
        });
        paginaAtual = 1;
        renderTabela();
      }
    });

    corpoTabela?.addEventListener('click', (e: MouseEvent) => {
      const tr = (e.target as HTMLElement).closest<HTMLElement>('tr[data-id]');
      const id = Number(tr?.getAttribute('data-id') || 0);
      if (id) abrirModalMatricula(id);
    });

    corpoTabela?.addEventListener('keydown', (e: KeyboardEvent) => {
      if (e.key !== 'Enter') return;
      const tr = (e.target as HTMLElement).closest<HTMLElement>('tr[data-id]');
      const id = Number(tr?.getAttribute('data-id') || 0);
      if (id) abrirModalMatricula(id);
    });

    // Ações do Modal
    document.getElementById('btn-mat-abrir-pdf-original')?.addEventListener('click', () => {
      if (!matriculaAberta) return;
      abrirUrlAutenticada(`${API_BASE}/matriculas/${matriculaAberta.id}/download-pdf?versao=original`);
    });

    document.getElementById('btn-mat-abrir-pdf-limpo')?.addEventListener('click', () => {
      if (!matriculaAberta) return;
      abrirUrlAutenticada(`${API_BASE}/matriculas/${matriculaAberta.id}/download-pdf?versao=limpo`);
    });

    document.getElementById('btn-mat-abrir-memorial')?.addEventListener('click', () => {
      if (!matriculaAberta) return;
      abrirUrlAutenticada(`${API_BASE}/matriculas/${matriculaAberta.id}/sigef/memorial`);
    });

    document.getElementById('btn-mat-abrir-mapa')?.addEventListener('click', () => {
      if (!matriculaAberta) return;
      abrirUrlAutenticada(`${API_BASE}/matriculas/${matriculaAberta.id}/sigef/mapa`);
    });

    document.getElementById('btn-mat-ir-propriedade')?.addEventListener('click', () => {
      if (!matriculaAberta?.propriedade_id) return;
      const propId = matriculaAberta.propriedade_id;
      fecharModal();
      localStorage.setItem('gerencigeo_foco_propriedade_id', String(propId));
      localStorage.setItem('gerencigeo_foco_propriedade_aba', 'tab-prop-matriculas');
      window.location.hash = '#propriedades';
    });

    document.getElementById('btn-mat-ir-mesa')?.addEventListener('click', () => {
      if (!matriculaAberta?.levantamento_id) return;
      const levId = matriculaAberta.levantamento_id;
      fecharModal();
      window.location.hash = `#mesa_trabalho/${levId}`;
    });

    const btnSalvarModal = document.getElementById('btn-salvar-modal-mat-geral') as HTMLButtonElement | null;
    btnSalvarModal?.addEventListener('click', async () => {
      if (salvandoModal || !matriculaAberta || !formEl) return;
      if (!formEl.reportValidity()) return;

      const fd = new FormData(formEl);
      const num = String(fd.get('numero_matricula') || '').trim();
      const parseNum = (campo: string): number | null => {
        const raw = String(fd.get(campo) ?? '').trim();
        if (!raw) return null;
        const val = Number(raw);
        return Number.isFinite(val) ? val : null;
      };
      const payload: Record<string, string | number | null> = {
        numero_matricula: num,
        numero: num,
        cnm: String(fd.get('cnm') || '').trim() || null,
        denominacao: String(fd.get('denominacao') || '').trim() || null,
        area_ha: parseNum('area_ha'),
        area_sigef_ha: parseNum('area_sigef_ha'),
        livro_registro: String(fd.get('livro_registro') || '').trim() || null,
        folha_registro: String(fd.get('folha_registro') || '').trim() || null,
        cri_comarca: String(fd.get('cri_comarca') || '').trim() || null,
        municipio_localizacao: String(fd.get('municipio_localizacao') || '').trim() || null,
        uf_localizacao: String(fd.get('uf_localizacao') || '').trim().toUpperCase() || null,
        ccir: String(fd.get('ccir') || '').trim() || null,
        itr: String(fd.get('itr') || '').trim() || null,
        georreferenciamento: String(fd.get('georreferenciamento') || '').trim() || null,
        data_abertura: String(fd.get('data_abertura') || '').trim() || null,
        data_emissao_certidao: String(fd.get('data_emissao_certidao') || '').trim() || null,
      };

      salvandoModal = true;
      if (btnSalvarModal) btnSalvarModal.setAttribute('disabled', 'true');
      try {
        const res = await fetch(`${API_BASE}/matriculas/${matriculaAberta.id}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          await customAlert(err.detail || err.error || 'Erro ao salvar matrícula.', 'Erro');
          return;
        }
        fecharModal();
        await loadMatriculas();
      } catch (e) {
        await customAlert('Falha de comunicação ao salvar matrícula.', 'Erro');
      } finally {
        salvandoModal = false;
        if (btnSalvarModal) btnSalvarModal.removeAttribute('disabled');
      }
    });

    const bindUpload = (
      inputId: string,
      endpointBuilder: (mid: number) => string,
      onDone: (m: MatriculaGlobal, data: Record<string, unknown>) => void,
    ) => {
      const inp = document.getElementById(inputId) as HTMLInputElement | null;
      inp?.addEventListener('change', async () => {
        if (!matriculaAberta || !inp.files || inp.files.length === 0) return;
        const matIdAtual = matriculaAberta.id;
        const fd = new FormData();
        fd.append('file', inp.files[0]);
        inp.disabled = true;
        try {
          const res = await fetch(endpointBuilder(matIdAtual), {
            method: 'POST',
            body: fd,
          });
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            await customAlert(err.detail || err.error || 'Erro ao enviar arquivo.', 'Erro');
            return;
          }
          const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
          onDone(matriculaAberta, data);
          atualizarEstadoBotoesArquivoModal(matriculaAberta);
          renderTabela();
        } catch (e) {
          await customAlert('Falha ao enviar arquivo.', 'Erro');
        } finally {
          inp.disabled = false;
          inp.value = '';
        }
      });
    };

    bindUpload('inp-mat-geral-pdf', (id) => `${API_BASE}/matriculas/${id}/upload-pdf`, (m, data) => {
      m.tem_pdf = true;
      const limpeza = data.limpeza as { sucesso?: boolean } | undefined;
      if (limpeza?.sucesso || data.caminho_limpo) {
        m.tem_pdf_limpo = true;
      }
    });
    bindUpload('inp-mat-geral-memorial', (id) => `${API_BASE}/matriculas/${id}/sigef/memorial`, (m) => {
      m.tem_memorial_sigef = true;
    });
    bindUpload('inp-mat-geral-mapa', (id) => `${API_BASE}/matriculas/${id}/sigef/mapa`, (m) => {
      m.tem_mapa_sigef = true;
    });

    loadMatriculas();
  },
  cleanup: () => {
    if (atalhoBuscaMat) {
      document.removeEventListener('keydown', atalhoBuscaMat);
      atalhoBuscaMat = null;
    }
  },
};
