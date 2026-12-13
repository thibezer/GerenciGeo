import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { construirCategoriasVertice } from '../src/views/mesa_trabalho/painel_propriedades/adaptador_vertice_categorias.ts';
import type { Ponto } from '../src/views/mesa_trabalho/painel_propriedades_helpers.ts';

describe('Painel de propriedades — precisões (sigmas) somente leitura', () => {
  it('mantém sigma_e, sigma_n e sigma_z sempre readonly mesmo com ponto editável', () => {
    const ponto: Ponto = {
      id: 1,
      nome_vertice: 'P-01',
      tipo_ponto: 'P',
      status_ponto: 'CORRIGIDO',
      sigma_e: 0.012,
      sigma_n: 0.015,
      sigma_z: 0.025,
    };

    const cats = construirCategoriasVertice({
      p: ponto,
      isDisabled: false,
      origemTexto: 'Caderneta',
      tipoSelecionadoId: 'P',
      opcoesTipo: [],
      opcoesMatricula: [],
      opcoesMetodo: [],
      opcoesLimite: [],
      eVal: 500000,
      nVal: 7000000,
      hVal: 400,
      latVal: -23.5,
      lonVal: -53.4,
      resultante: '19.2 mm',
      confNome: '',
      confMatricula: '',
      confCartorio: '',
      nomeBaseApoio: 'Nenhuma',
      tipoLimiteAtual: '',
      metodoAtual: 'PG1',
    });

    const catSigmas = cats.find(c => c.id === 'precisao_sigmas');
    assert.ok(catSigmas, 'categoria precisao_sigmas deve existir');

    for (const id of ['sigma_e', 'sigma_n', 'sigma_z']) {
      const prop = catSigmas.propriedades.find(pr => pr.id === id);
      assert.ok(prop, `propriedade ${id} deve existir`);
      assert.equal(prop.tipo, 'readonly', `${id} deve ser readonly`);
      assert.equal(prop.somenteLeitura, true, `${id} deve ter somenteLeitura=true`);
    }

    assert.equal(catSigmas.propriedades.find(pr => pr.id === 'sigma_e')?.valor, 0.012);
    assert.equal(catSigmas.propriedades.find(pr => pr.id === 'sigma_n')?.valor, 0.015);
    assert.equal(catSigmas.propriedades.find(pr => pr.id === 'sigma_z')?.valor, 0.025);
  });
});
