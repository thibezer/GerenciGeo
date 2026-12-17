import { API_BASE } from '../../config';
import { escapeHtml, initIcons, showToast } from '../../utils';
import type { MesaTrabalhoContext } from './mesa_trabalho_context';
import { perguntarOmissaoCpfConfrontante, type PessoaSemCpf } from './dialogos_cartorio';

export interface RegistroImpressaoDoc {
  id: number;
  codigo_documento: string;
  hash_curto: string;
  lote_id?: string | null;
  emitido_em: string;
  emitido_em_curto: string;
}

export interface StatusPecaControle {
  tipo_peca: string;
  sigla: string;
  rotulo: string;
  botao_id: string | null;
  opcional: boolean;
  estado: 'nunca_impresso' | 'atualizado' | 'desatualizado' | 'impresso_nao_verificado';
  ultimo_registro: RegistroImpressaoDoc | null;
  hash_atual: string | null;
  hash_curto_atual: string | null;
}

export interface HistoricoImpressaoItem {
  id: number;
  tipo_peca: string;
  rotulo: string;
  confrontante_id: number | null;
  codigo_documento: string;
  hash_curto: string;
  lote_id: string | null;
  emitido_em: string;
  emitido_em_curto: string;
}

export interface PainelControleMatricula {
  levantamento_id: number;
  matricula_id: number;
  pecas: Record<string, StatusPecaControle>;
  confrontantes: Record<string, {
    confrontante_id: number;
    tipo_peca: string;
    estado: 'atualizado' | 'desatualizado' | 'impresso_nao_verificado';
    hash_curto_atual: string | null;
    ultimo_registro: RegistroImpressaoDoc;
  }>;
  historico: HistoricoImpressaoItem[];
}

const PECAS_DOSSIE_PADRAO = ['req_cartorio', 'laudo_tec', 'decl_resp', 'termo_sigef'];

export function criarControleDocumentosUI(ctx: MesaTrabalhoContext) {
  let painelAtual: PainelControleMatricula | null = null;
  let carregando = false;

  const aplicarBadgesPecas = (painel: PainelControleMatricula) => {
    const lista = Object.values(painel.pecas || {});
    let atualizadas = 0;
    let desatualizadas = 0;
    let pendentesPrincipais = 0;

    for (const peca of lista) {
      if (!peca.opcional) {
        if (peca.estado === 'atualizado') atualizadas++;
        else if (peca.estado === 'desatualizado') desatualizadas++;
        else pendentesPrincipais++;
      }
      if (!peca.botao_id) continue;
      const btn = document.getElementById(peca.botao_id);
      if (!btn) continue;
      let badge = btn.querySelector<HTMLElement>('.doc-row-status');
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'doc-row-status geo-badge';
        btn.insertBefore(badge, btn.querySelector('.doc-row-go'));
      }

      // Preserva bloqueios de pré-requisito definidos pelo passos_cartorio ("sem vértices", etc.)
      const textoAtual = (badge.textContent || '').trim();
      if (textoAtual === 'sem propriedade' || textoAtual === 'sem profissional' || textoAtual === 'sem vértices') {
        badge.dataset.controleEstado = '';
        continue;
      }

      if (peca.estado === 'atualizado' && peca.ultimo_registro) {
        badge.textContent = `#${peca.ultimo_registro.hash_curto}`;
        badge.className = 'doc-row-status geo-badge geo-badge--ok whitespace-nowrap';
        badge.dataset.controleEstado = 'atualizado';
        badge.title = `Impressa e atualizada em ${peca.ultimo_registro.emitido_em_curto} · Código: ${peca.ultimo_registro.codigo_documento}`;
      } else if (peca.estado === 'desatualizado' && peca.ultimo_registro) {
        badge.textContent = 'desatualizada';
        badge.className = 'doc-row-status geo-badge geo-badge--erro whitespace-nowrap';
        badge.dataset.controleEstado = 'desatualizado';
        badge.title = `Dados alterados após impressão de ${peca.ultimo_registro.emitido_em_curto} (${peca.ultimo_registro.codigo_documento}). Novo hash: #${peca.hash_curto_atual || ''}`;
      } else if (peca.estado === 'impresso_nao_verificado' && peca.ultimo_registro) {
        badge.textContent = `#${peca.ultimo_registro.hash_curto}`;
        badge.className = 'doc-row-status geo-badge geo-badge--acento whitespace-nowrap';
        badge.dataset.controleEstado = 'atualizado';
        badge.title = `Impressa em ${peca.ultimo_registro.emitido_em_curto} · Código: ${peca.ultimo_registro.codigo_documento}`;
      } else {
        badge.textContent = peca.opcional ? 'se aplicável' : 'não impressa';
        badge.className = 'doc-row-status geo-badge whitespace-nowrap';
        badge.dataset.controleEstado = '';
        badge.title = peca.opcional
          ? 'Peça condicional — emita quando aplicável ao caso'
          : 'Ainda não foi impressa nesta matrícula';
      }
    }

    // Atualiza barra do dossiê
    const resumoEl = document.getElementById('resumo-controle-dossie');
    if (resumoEl) {
      const partes: string[] = [];
      if (atualizadas > 0) partes.push(`${atualizadas} atualizada${atualizadas > 1 ? 's' : ''}`);
      if (desatualizadas > 0) partes.push(`${desatualizadas} desatualizada${desatualizadas > 1 ? 's' : ''}`);
      if (pendentesPrincipais > 0) partes.push(`${pendentesPrincipais} não impressa${pendentesPrincipais > 1 ? 's' : ''}`);
      resumoEl.textContent = partes.length ? partes.join(' · ') : 'Sem pendências';
      resumoEl.className = `geo-badge min-h-[26px] whitespace-nowrap ${
        desatualizadas > 0 ? 'geo-badge--erro' : pendentesPrincipais === 0 && atualizadas > 0 ? 'geo-badge--ok' : ''
      }`;
    }

    const btnPendentes = document.getElementById('btn-imprimir-dossie-pendentes') as HTMLButtonElement | null;
    if (btnPendentes) {
      const faltantes = PECAS_DOSSIE_PADRAO.filter(t => {
        const p = painel.pecas?.[t];
        return p && p.estado !== 'atualizado';
      });
      const qtd = faltantes.length;
      btnPendentes.disabled = qtd === 0;
      btnPendentes.classList.toggle('hidden', qtd === 0);
      btnPendentes.title = qtd > 0
        ? `Imprimir apenas as ${qtd} peça(s) ainda não impressas ou desatualizadas`
        : 'Todas as peças principais estão atualizadas';
      const lbl = btnPendentes.querySelector('[data-qtd-pendentes]');
      if (lbl) lbl.textContent = `Só pendentes (${qtd})`;
    }
  };

  const aplicarBadgesConfrontantes = (painel: PainelControleMatricula) => {
    const container = document.getElementById('lista-resumo-confrontantes');
    if (!container) return;
    const mapa = painel.confrontantes || {};
    container.querySelectorAll<HTMLElement>('[data-conf-id]').forEach(card => {
      const cid = card.dataset.confId;
      if (!cid) return;
      card.querySelector('.badge-controle-conf')?.remove();
      const info = mapa[cid];
      if (!info || !info.ultimo_registro) return;
      const linhaChips = card.querySelector('.flex.items-center.gap-2.flex-wrap');
      if (!linhaChips) return;

      const span = document.createElement('span');
      if (info.estado === 'desatualizado') {
        span.className = 'badge-controle-conf inline-flex items-center gap-1 px-2 min-h-[22px] text-[10px] font-mono font-bold rounded-full border border-amber-400/40 bg-amber-500/15 text-amber-300 whitespace-nowrap';
        span.textContent = `Desatualizada · #${info.ultimo_registro.hash_curto}`;
        span.title = `Anuência impressa em ${info.ultimo_registro.emitido_em_curto} (${info.ultimo_registro.codigo_documento}) ficou desatualizada após edição`;
      } else {
        span.className = 'badge-controle-conf inline-flex items-center gap-1 px-2 min-h-[22px] text-[10px] font-mono font-bold rounded-full border border-emerald-400/35 bg-emerald-500/10 text-emerald-300 whitespace-nowrap';
        span.textContent = `Impr. #${info.ultimo_registro.hash_curto}`;
        span.title = `Impressa em ${info.ultimo_registro.emitido_em_curto} · Código: ${info.ultimo_registro.codigo_documento}`;
      }
      linhaChips.appendChild(span);
    });
  };

  const renderizarHistorico = (painel: PainelControleMatricula) => {
    const tbody = document.getElementById('tbody-historico-docs');
    if (!tbody) return;
    const itens = painel.historico || [];
    if (!itens.length) {
      tbody.innerHTML = '<tr><td colspan="4" class="py-3 text-center text-white/40 text-xs italic">Nenhuma impressão registrada ainda para esta matrícula. Abrir para visualizar não gera código.</td></tr>';
      return;
    }
    tbody.innerHTML = itens.map(h => `
      <tr class="border-b border-white/5 hover:bg-white/[0.03]">
        <td class="py-1.5 px-2 text-xs text-white/85 font-medium">${escapeHtml(h.rotulo)}</td>
        <td class="py-1.5 px-2 font-mono text-[11px] text-mint-vibrant whitespace-nowrap">${escapeHtml(h.codigo_documento)}</td>
        <td class="py-1.5 px-2 text-[11px] text-white/55 whitespace-nowrap">${escapeHtml(h.emitido_em_curto)}</td>
        <td class="py-1.5 px-2 text-right whitespace-nowrap">
          <button type="button" class="btn-cancelar-registro-doc text-[11px] text-rose-300/80 hover:text-rose-200 underline cursor-pointer" data-reg-id="${h.id}" title="Remover registro (caso tenha cancelado na janela da impressora)">Desfazer</button>
        </td>
      </tr>`).join('');
  };

  const atualizar = async () => {
    if (!ctx.currentLevId || !ctx.currentMatriculaId || carregando) return;
    carregando = true;
    try {
      const res = await fetch(`${API_BASE}/levantamentos/${ctx.currentLevId}/matriculas/${ctx.currentMatriculaId}/documentos/status-controle`);
      if (!res.ok) return;
      const dados: PainelControleMatricula = await res.json();
      painelAtual = dados;
      aplicarBadgesPecas(dados);
      aplicarBadgesConfrontantes(dados);
      renderizarHistorico(dados);
    } catch (err) {
      console.warn('Falha ao atualizar controle de documentos:', err);
    } finally {
      carregando = false;
    }
  };

  const abrirDossie = async (apenasPendentes: boolean) => {
    if (!ctx.currentLevId || !ctx.currentMatriculaId) {
      showToast('Selecione uma matrícula para emitir o dossiê.', 'info');
      return;
    }
    const lev = ctx.currentLevantamento || {};
    const params = new URLSearchParams();
    if (lev.numero_trt) params.set('numero_trt', String(lev.numero_trt));
    if (lev.data_trt) params.set('data_trt', String(lev.data_trt));

    if (apenasPendentes && painelAtual) {
      const faltantes = PECAS_DOSSIE_PADRAO.filter(t => painelAtual?.pecas?.[t]?.estado !== 'atualizado');
      const confPendentes = Object.values(painelAtual.confrontantes || {}).some(c => c.estado !== 'atualizado');
      if (faltantes.length > 0) {
        params.set('pecas', faltantes.join(','));
      } else if (!confPendentes) {
        showToast('Todas as peças principais já estão atualizadas.', 'info');
        return;
      } else {
        params.set('pecas', '');
      }
      params.set('incluir_anuencias', 'true');
    } else {
      params.set('pecas', PECAS_DOSSIE_PADRAO.join(','));
      params.set('incluir_anuencias', 'true');
    }

    try {
      const resCpf = await fetch(
        `${API_BASE}/levantamentos/${ctx.currentLevId}/matriculas/${ctx.currentMatriculaId}/anuencia-verificar-cpf`
      );
      if (resCpf.ok) {
        const dataCpf = (await resCpf.json()) as { tem_sem_cpf?: boolean; pessoas_sem_cpf?: PessoaSemCpf[] };
        if (dataCpf?.tem_sem_cpf && dataCpf.pessoas_sem_cpf?.length) {
          const omitir = await perguntarOmissaoCpfConfrontante(dataCpf.pessoas_sem_cpf);
          if (omitir === null) return;
          if (omitir) params.set('omitir_cpf_vazio', '1');
        }
      }
    } catch {
      // Se a checagem falhar, segue com o comportamento padrão (lacuna).
    }

    const url = `${API_BASE}/levantamentos/${ctx.currentLevId}/matriculas/${ctx.currentMatriculaId}/dossie-lote-html?${params.toString()}`;
    window.open(url, '_blank');
  };

  const vincularEventos = () => {
    const btnCompleto = document.getElementById('btn-imprimir-dossie-completo');
    if (btnCompleto && btnCompleto.dataset.vinc !== '1') {
      btnCompleto.dataset.vinc = '1';
      btnCompleto.addEventListener('click', () => abrirDossie(false));
    }

    const btnPendentes = document.getElementById('btn-imprimir-dossie-pendentes');
    if (btnPendentes && btnPendentes.dataset.vinc !== '1') {
      btnPendentes.dataset.vinc = '1';
      btnPendentes.addEventListener('click', () => abrirDossie(true));
    }

    const btnHist = document.getElementById('btn-toggle-historico-docs');
    const painelHist = document.getElementById('painel-historico-docs');
    if (btnHist && painelHist && btnHist.dataset.vinc !== '1') {
      btnHist.dataset.vinc = '1';
      btnHist.addEventListener('click', () => {
        const oculto = painelHist.classList.toggle('hidden');
        btnHist.setAttribute('aria-expanded', String(!oculto));
        initIcons();
      });
    }

    const tbodyHist = document.getElementById('tbody-historico-docs');
    if (tbodyHist && tbodyHist.dataset.vinc !== '1') {
      tbodyHist.dataset.vinc = '1';
      tbodyHist.addEventListener('click', async (e) => {
        const btn = (e.target as HTMLElement).closest<HTMLElement>('.btn-cancelar-registro-doc');
        const regId = btn?.dataset.regId;
        if (!regId || !ctx.currentLevId || !ctx.currentMatriculaId) return;
        try {
          const res = await fetch(
            `${API_BASE}/levantamentos/${ctx.currentLevId}/matriculas/${ctx.currentMatriculaId}/documentos/registros/${regId}`,
            { method: 'DELETE' }
          );
          if (res.ok) {
            showToast('Registro de impressão desfeito.', 'info');
            await atualizar();
          }
        } catch {
          showToast('Não foi possível desfazer o registro.', 'error');
        }
      });
    }

    if (!(window as any).__gerencigeoControleMsgBound) {
      (window as any).__gerencigeoControleMsgBound = true;
      window.addEventListener('message', (ev) => {
        if (ev?.data?.tipo === 'gerencigeo:documento-impresso') {
          atualizar();
        }
      });
      window.addEventListener('focus', () => {
        if (ctx.etapaAtiva === 'documentos') {
          atualizar();
        }
      });
    }
  };

  return {
    vincularEventos,
    atualizar,
    reaplicarConfrontantes() {
      if (painelAtual) aplicarBadgesConfrontantes(painelAtual);
    },
  };
}
