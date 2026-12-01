import { API_BASE } from '../../config';
import { customAlert, escapeHtml, initIcons, showToast } from '../../utils';
import { ordenarMatriculas } from '../propriedades/propriedades_helpers';

const isLocal = typeof window !== 'undefined' && (
  window.location.origin.includes('localhost') ||
  window.location.origin.includes('127.0.0.1') ||
  window.location.origin.includes('[::1]')
);

export interface AbrirModalDesenhosOpts {
  propriedadeId?: number | null;
  levantamentoId?: number | null;
  matriculaAtivaId?: number | null;
  onSaved?: (desenhoId?: number) => void | Promise<void>;
}

interface DesenhoItem {
  id: number;
  propriedade_id: number;
  nome?: string | null;
  matriculas: Array<{
    id: number;
    numero_matricula: string;
    denominacao?: string;
    area_ha?: number;
    desenho_id?: number;
  }>;
  qtd_pontos: number;
  qtd_segmentos: number;
  qtd_banco_pontos: number;
}

const MODAL_ID = 'modal-gerenciar-desenhos-compartilhados';

function garantirModal(): any {
  let modal = document.getElementById(MODAL_ID) as any;
  if (!modal) {
    modal = document.createElement('ui-modal');
    modal.id = MODAL_ID;
    modal.setAttribute('titulo', 'Ligação de Matrículas e Desenhos');
    modal.setAttribute('tamanho', 'grande');
    modal.style.cssText = 'z-index: 12000; --ui-modal-largura: 720px; max-width: 720px;';
    modal.innerHTML = `<div id="${MODAL_ID}-body" class="p-1 space-y-4 text-xs text-white/90"></div>`;
    document.body.appendChild(modal);
  }
  return modal;
}

export async function abrirModalGerenciarDesenhos(opts: AbrirModalDesenhosOpts): Promise<void> {
  const modal = garantirModal();
  const body = document.getElementById(`${MODAL_ID}-body`);
  if (!body) return;

  modal.aberto = true;
  body.innerHTML = `<div class="py-8 text-center text-white/50">Carregando desenhos e matrículas...</div>`;

  const carregarLista = async (): Promise<DesenhoItem[]> => {
    const url = opts.levantamentoId
      ? `${API_BASE}/levantamentos/${opts.levantamentoId}/desenhos`
      : `${API_BASE}/propriedades/${opts.propriedadeId}/desenhos`;
    const res = await fetch(url);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.error || 'Erro ao carregar desenhos.');
    }
    return await res.json();
  };

  let desenhos: DesenhoItem[] = [];
  let selecionadasIds = new Set<number>();
  let conflitoAtual: any[] | null = null;

  const todasMatriculas = () => ordenarMatriculas(desenhos.flatMap(d => d.matriculas || []));

  const inicializarSelecao = () => {
    selecionadasIds = new Set<number>();
    if (opts.matriculaAtivaId) {
      const desAtivo = desenhos.find(d => (d.matriculas || []).some(m => Number(m.id) === Number(opts.matriculaAtivaId)));
      if (desAtivo) {
        desAtivo.matriculas.forEach(m => selecionadasIds.add(Number(m.id)));
        return;
      }
      selecionadasIds.add(Number(opts.matriculaAtivaId));
    }
  };

  const render = () => {
    const mats = todasMatriculas();
    const gruposHtml = desenhos.length === 0
      ? `<div class="p-4 rounded border border-white/10 bg-white/[0.02] text-white/50 text-center">Nenhum desenho cadastrado nesta propriedade.</div>`
      : desenhos.map((d) => {
          const matsD = ordenarMatriculas(d.matriculas || []);
          const compartilhado = matsD.length > 1;
          const totalGeo = (d.qtd_pontos || 0) + (d.qtd_segmentos || 0) + (d.qtd_banco_pontos || 0);
          const tituloDesenho = d.nome
            ? escapeHtml(d.nome)
            : (compartilhado ? `Desenho Compartilhado #${d.id}` : `Desenho #${d.id}`);

          return `
            <div class="rounded-lg border ${compartilhado ? 'border-mint-vibrant/35 bg-mint-vibrant/[0.04]' : 'border-white/10 bg-white/[0.02]'} p-3 space-y-2">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-2 min-w-0">
                  <span class="font-bold text-white truncate">${tituloDesenho}</span>
                  ${compartilhado
                    ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-mint-vibrant/15 text-mint-vibrant border border-mint-vibrant/30 whitespace-nowrap">${matsD.length} matrículas ligadas</span>`
                    : `<span class="px-2 py-0.5 rounded-full text-[10px] bg-white/5 text-white/50 border border-white/10 whitespace-nowrap">Individual</span>`
                  }
                </div>
                <div class="flex items-center gap-2 text-[10px] font-mono text-white/60">
                  ${totalGeo > 0
                    ? `<span>${d.qtd_pontos} pts • ${d.qtd_segmentos} segs • ${d.qtd_banco_pontos} SIGEF</span>`
                    : `<span class="text-white/35">Sem geometria</span>`
                  }
                  <button type="button" class="btn-renomear-desenho px-1.5 py-0.5 rounded border border-white/10 hover:border-white/30 text-white/60 hover:text-white cursor-pointer" data-desenho-id="${d.id}" data-nome-atual="${escapeHtml(d.nome || '')}" title="Renomear desenho">
                    <i data-lucide="pencil" class="w-3 h-3"></i>
                  </button>
                </div>
              </div>

              <div class="space-y-1.5">
                ${matsD.map((m) => `
                  <div class="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded bg-black/25 border border-white/5">
                    <div class="min-w-0">
                      <span class="font-bold text-white">Matrícula nº ${escapeHtml(String(m.numero_matricula || m.id))}</span>
                      <span class="text-white/45 ml-1.5">${escapeHtml(String(m.denominacao || ''))}</span>
                      ${m.area_ha ? `<span class="text-white/40 font-mono ml-1.5">(${Number(m.area_ha).toFixed(4)} ha)</span>` : ''}
                    </div>
                    ${compartilhado ? `
                      <div class="flex items-center gap-1.5 shrink-0">
                        <button type="button" class="btn-desvincular-mat px-2 py-1 rounded text-[10px] font-semibold border border-amber-400/30 bg-amber-400/10 text-amber-200 hover:bg-amber-400/20 cursor-pointer whitespace-nowrap" data-mat-id="${m.id}" data-copiar="0" title="Separar esta matrícula para um novo desenho vazio">
                          Desvincular
                        </button>
                        ${isLocal ? `
                          <button type="button" class="btn-desvincular-mat px-2 py-1 rounded text-[10px] font-semibold border border-sky-400/30 bg-sky-400/10 text-sky-200 hover:bg-sky-400/20 cursor-pointer whitespace-nowrap" data-mat-id="${m.id}" data-copiar="1" title="Separar levando uma cópia dos pontos e divisas atuais">
                            Separar c/ cópia
                          </button>
                        ` : ''}
                      </div>
                    ` : ''}
                  </div>
                `).join('')}
              </div>
            </div>
          `;
        }).join('');

    const conflitoHtml = conflitoAtual ? `
      <div class="p-3 rounded-lg border border-amber-400/40 bg-amber-500/10 space-y-2">
        <p class="font-bold text-amber-200">Mais de um desenho selecionado já possui geometria cadastrada. Escolha qual manter:</p>
        <div class="flex flex-wrap gap-2">
          ${conflitoAtual.map((op: any) => {
            const nums = (op.matriculas || []).map((m: any) => m.numero_matricula).join(', ');
            return `
              <button type="button" class="btn-resolver-conflito px-3 py-1.5 rounded text-[11px] font-bold bg-amber-400/20 hover:bg-amber-400/30 border border-amber-400/40 text-amber-100 cursor-pointer" data-acao="usar_desenho:${op.desenho_id}">
                Manter Desenho #${op.desenho_id} (Mat. ${escapeHtml(nums)} — ${op.pontos} pts / ${op.segmentos} segs)
              </button>
            `;
          }).join('')}
          <button type="button" class="btn-resolver-conflito px-3 py-1.5 rounded text-[11px] font-bold bg-mint-vibrant/20 hover:bg-mint-vibrant/30 border border-mint-vibrant/40 text-mint-vibrant cursor-pointer" data-acao="mesclar">
            Mesclar pontos e divisas
          </button>
        </div>
      </div>
    ` : '';

    const selecaoHtml = mats.length >= 2 ? `
      <div class="rounded-lg border border-white/10 bg-white/[0.02] p-3 space-y-2.5">
        <div class="flex items-center justify-between gap-2">
          <span class="font-bold text-white uppercase tracking-wider text-[10px]">Ligar matrículas ao mesmo desenho</span>
          <span class="text-[10px] text-white/45">Marque 2 ou mais matrículas para compartilharem o mesmo perímetro</span>
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-1.5 max-h-40 overflow-y-auto pr-1">
          ${mats.map((m) => {
            const checked = selecionadasIds.has(Number(m.id)) ? 'checked' : '';
            return `
              <label class="flex items-center gap-2 px-2.5 py-1.5 rounded border border-white/10 bg-black/20 hover:border-mint-vibrant/40 cursor-pointer">
                <input type="checkbox" class="chk-mat-unir accent-[#00ff9d]" value="${m.id}" ${checked} />
                <span class="truncate">
                  <strong class="text-white">Mat. ${escapeHtml(String(m.numero_matricula))}</strong>
                  <span class="text-white/45 ml-1 text-[10px]">${escapeHtml(String(m.denominacao || ''))}</span>
                </span>
              </label>
            `;
          }).join('')}
        </div>
        ${conflitoHtml}
        <div class="flex justify-end gap-2 pt-1">
          <button type="button" id="btn-confirmar-ligar-desenho" class="px-4 py-1.5 rounded font-bold text-xs bg-mint-vibrant text-[#07110c] hover:brightness-110 cursor-pointer disabled:opacity-40" ${selecionadasIds.size < 2 ? 'disabled' : ''}>
            Ligar Matrículas Selecionadas (${selecionadasIds.size})
          </button>
        </div>
      </div>
    ` : '';

    body.innerHTML = `
      <div class="space-y-3 max-h-[72vh] overflow-y-auto pr-1">
        ${gruposHtml}
        ${selecaoHtml}
      </div>
    `;
    initIcons();

    body.querySelectorAll('.chk-mat-unir').forEach((chk) => {
      chk.addEventListener('change', (ev) => {
        const el = ev.target as HTMLInputElement;
        const mid = parseInt(el.value, 10);
        if (el.checked) selecionadasIds.add(mid);
        else selecionadasIds.delete(mid);
        conflitoAtual = null;
        const btn = document.getElementById('btn-confirmar-ligar-desenho') as HTMLButtonElement | null;
        if (btn) {
          btn.disabled = selecionadasIds.size < 2;
          btn.textContent = `Ligar Matrículas Selecionadas (${selecionadasIds.size})`;
        }
      });
    });

    const executarVinculo = async (acaoConflito?: string) => {
      const ids = Array.from(selecionadasIds);
      if (ids.length < 2) return;
      try {
        const res = await fetch(`${API_BASE}/desenhos/vincular`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            matricula_ids: ids,
            ...(acaoConflito ? { acao_conflito: acaoConflito } : {}),
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (res.status === 409 && data.conflito_desenhos) {
          conflitoAtual = data.conflito_desenhos;
          render();
          return;
        }
        if (!res.ok) {
          await customAlert(data.detail || data.error || 'Erro ao ligar matrículas.');
          return;
        }
        conflitoAtual = null;
        showToast('Matrículas ligadas ao mesmo desenho com sucesso!', 'success');
        desenhos = await carregarLista();
        render();
        await opts.onSaved?.(data.desenho_id);
      } catch (e: any) {
        showToast(e?.message || 'Erro de conexão ao ligar matrículas.', 'error');
      }
    };

    document.getElementById('btn-confirmar-ligar-desenho')?.addEventListener('click', () => {
      void executarVinculo();
    });

    body.querySelectorAll('.btn-resolver-conflito').forEach((btn) => {
      btn.addEventListener('click', () => {
        const acao = (btn as HTMLElement).dataset.acao;
        if (acao) void executarVinculo(acao);
      });
    });

    body.querySelectorAll('.btn-desvincular-mat').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const el = btn as HTMLElement;
        const mid = parseInt(el.dataset.matId || '0', 10);
        const copiar = el.dataset.copiar === '1';
        if (!mid) return;
        try {
          const res = await fetch(`${API_BASE}/matriculas/${mid}/desvincular-desenho`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ copiar_geometria: copiar }),
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) {
            await customAlert(data.detail || data.error || 'Erro ao desvincular matrícula.');
            return;
          }
          showToast(copiar ? 'Matrícula separada com cópia da geometria.' : 'Matrícula desvinculada para desenho próprio.', 'success');
          desenhos = await carregarLista();
          inicializarSelecao();
          render();
          await opts.onSaved?.(data.desenho_id);
        } catch (e: any) {
          showToast(e?.message || 'Erro de conexão ao desvincular matrícula.', 'error');
        }
      });
    });

    body.querySelectorAll('.btn-renomear-desenho').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const el = btn as HTMLElement;
        const did = parseInt(el.dataset.desenhoId || '0', 10);
        const atual = el.dataset.nomeAtual || '';
        const novoNome = window.prompt('Nome do desenho / gleba (deixe vazio para padrão):', atual);
        if (novoNome === null) return;
        try {
          const res = await fetch(`${API_BASE}/desenhos/${did}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ nome: novoNome }),
          });
          if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            await customAlert(err.detail || err.error || 'Erro ao renomear desenho.');
            return;
          }
          showToast('Nome do desenho atualizado.', 'success');
          desenhos = await carregarLista();
          render();
          await opts.onSaved?.(did);
        } catch (e: any) {
          showToast(e?.message || 'Erro ao renomear desenho.', 'error');
        }
      });
    });
  };

  try {
    desenhos = await carregarLista();
    inicializarSelecao();
    render();
  } catch (e: any) {
    body.innerHTML = `<div class="p-4 text-red-400 text-center">${escapeHtml(e?.message || 'Falha ao carregar desenhos.')}</div>`;
  }
}
