import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { statusPonto, pontoCorrigido } from '../src/views/mesa_trabalho/status_ponto.ts';
import { aplicarFiltrosMesa } from '../src/views/mesa_trabalho/pontos_visiveis.ts';
import type { MesaTrabalhoContext } from '../src/views/mesa_trabalho/mesa_trabalho_context.ts';

function ctxBase(filtro: MesaTrabalhoContext['filtroRapidoAtivo']): MesaTrabalhoContext {
  return {
    ocultarForaPoligono: false,
    filtroRapidoAtivo: filtro,
    searchFilterValue: '',
    arquivosDesativadosList: [],
    currentMatriculaId: 1,
    matriculasData: [{ id: 1, desenho_id: 1 }],
  } as unknown as MesaTrabalhoContext;
}

describe('status_ponto helper e filtros de status na mesa', () => {
  it('statusPonto prioriza status_ponto, usa fallback em status_correcao e assume BRUTO por padrão', () => {
    assert.equal(statusPonto(null), 'BRUTO');
    assert.equal(statusPonto({}), 'BRUTO');
    assert.equal(statusPonto({ status_ponto: 'CORRIGIDO' }), 'CORRIGIDO');
    assert.equal(statusPonto({ status_correcao: 'CORRIGIDO' }), 'CORRIGIDO');
    assert.equal(statusPonto({ status_ponto: 'HOMOLOGADO', status_correcao: 'CORRIGIDO' }), 'HOMOLOGADO');
  });

  it('pontoCorrigido considera corrigido se qualquer um dos dois campos for CORRIGIDO', () => {
    assert.equal(pontoCorrigido(null), false);
    assert.equal(pontoCorrigido({ status_ponto: 'BRUTO', status_correcao: 'BRUTO' }), false);
    assert.equal(pontoCorrigido({ status_ponto: 'CORRIGIDO', status_correcao: 'BRUTO' }), true);
    assert.equal(pontoCorrigido({ status_ponto: 'BRUTO', status_correcao: 'CORRIGIDO' }), true);
    assert.equal(pontoCorrigido({ status_ponto: 'CORRIGIDO', status_correcao: 'CORRIGIDO' }), true);
  });

  it('aplicarFiltrosMesa separa brutos e corrigidos de forma idêntica', () => {
    const pts = [
      { id: 1, status_ponto: 'BRUTO' },
      { id: 2, status_ponto: 'CORRIGIDO' },
      { id: 3, status_correcao: 'CORRIGIDO' },
      { id: 4 },
    ];
    assert.deepEqual(aplicarFiltrosMesa(ctxBase('brutos'), pts).map(p => p.id), [1, 4]);
    assert.deepEqual(aplicarFiltrosMesa(ctxBase('corrigidos'), pts).map(p => p.id), [2, 3]);
  });
});
