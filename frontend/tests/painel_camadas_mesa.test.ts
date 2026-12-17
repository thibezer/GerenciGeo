import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  MAPAS_BASE_CONFIG,
  construirFeicoesCamadas,
  corDoPonto
} from '../src/views/mesa_trabalho/painel_camadas_helpers';

test('painel_camadas_mesa: MAPAS_BASE_CONFIG possui todos os mapas base esperados', () => {
  for (const id of ['google_satelite', 'google_satelite_puro', 'satelite', 'osm', 'topografia', 'dark']) {
    assert.ok(MAPAS_BASE_CONFIG[id]?.url, `Falta URL para mapa base ${id}`);
  }
});

test('painel_camadas_mesa: construirFeicoesCamadas usa coordenadas corrigidas e agrupa vértices, divisas e confrontantes', () => {
  const feicoes = construirFeicoesCamadas({
    currentMatriculaId: 10,
    matriculasList: [{ id: 10, desenho_id: null }],
    pontosList: [
      { id: 1, nome_vertice: 'TST-P-0001', tipo_ponto: 'M', matricula_id: 10, lat: -23.1, lon: -53.1, lat_corrigido: -23.2, lon_corrigido: -53.2 },
      { id: 2, nome_vertice: 'TST-P-0002', tipo_ponto: 'P', matricula_id: 10, lat: -23.3, lon: -53.3 },
      { id: 3, nome_vertice: 'OUTRA-MAT', tipo_ponto: 'P', matricula_id: 99, lat: -23.4, lon: -53.4 }
    ],
    segmentosList: [
      { id: 11, ponto_inicio_id: 1, ponto_fim_id: 2, matricula_id: 10, tipo_limite_sigef: 'LA1' }
    ],
    confrontantesList: [
      { id: 21, nome: 'Vizinho A', nome_propriedade: 'Fazenda Vizinha' }
    ],
    pontosHomologadosList: [],
    bancoPontosList: [],
    bancoPontosExibido: false
  });

  const v1 = feicoes.find(f => f.id === 'ponto:1');
  assert.ok(v1);
  assert.equal(v1.layerId, 'vertices');
  assert.deepEqual(v1.coordinates, [-23.2, -53.2]);
  assert.equal(corDoPonto({ tipo_ponto: 'M' }), '#6366f1');

  assert.equal(feicoes.some(f => f.id === 'ponto:3'), false);

  const seg = feicoes.find(f => f.id === 'seg:11');
  assert.ok(seg);
  assert.equal(seg.layerId, 'perimetro');
  assert.equal(seg.name, 'TST-P-0001 → TST-P-0002');

  const conf = feicoes.find(f => f.id === 'conf:21');
  assert.ok(conf);
  assert.equal(conf.layerId, 'vizinhos');
  assert.equal(conf.name, 'Fazenda Vizinha');
});
