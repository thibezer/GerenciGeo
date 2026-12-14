import { test } from 'node:test';
import assert from 'node:assert/strict';
import { compararPorOrdem, compararPontosTabela, compararPorOrdemPositiva, ORDEM_SEM_VALOR } from '../src/utils/ordemPontos';

// Expressão antiga, repetida em ordenador_context.ts (5x) e ordenador_storage.ts (1x).
const legado = (a: any, b: any) => (a.ordem_caminhamento ?? 999999) - (b.ordem_caminhamento ?? 999999);

// Expressão antiga com Number(... ?? 999999), repetida em ordenador_ui_acoes, ordenador_ui_cards,
// ordenador_ui_dragdrop, geodesica_tabela e organizador_perimetro.
const legadoNumber = (a: any, b: any) => Number(a.ordem_caminhamento ?? 999999) - Number(b.ordem_caminhamento ?? 999999);

const legadoTabela = (a: any, b: any) => {
  const isIgnA = (a.ignorar_poligono === 1 || a.tipo_ponto === 'B' || a.tipo === 'B') ? 1 : 0;
  const isIgnB = (b.ignorar_poligono === 1 || b.tipo_ponto === 'B' || b.tipo === 'B') ? 1 : 0;
  if (isIgnA !== isIgnB) return isIgnB - isIgnA;
  if (isIgnA === 1) return (a.nome_vertice || '').localeCompare(b.nome_vertice || '');
  return Number(a.ordem_caminhamento ?? 999999) - Number(b.ordem_caminhamento ?? 999999);
};

const valores: unknown[] = [undefined, null, 0, 1, 2, 10, -1, 1.5, 999999, 1000000, '3', '10', '', 'x', NaN, Infinity];

test('Ordem: constante "sem ordem" continua 999999', () => {
  assert.equal(ORDEM_SEM_VALOR, 999999);
});

test('Ordem: compararPorOrdem é idêntico à expressão antiga para todos os pares de valores', () => {
  for (const va of valores) {
    for (const vb of valores) {
      const a = { ordem_caminhamento: va };
      const b = { ordem_caminhamento: vb };
      const esperado = legado(a, b);
      const obtido = compararPorOrdem(a as any, b as any);
      assert.ok(Object.is(esperado, obtido), `par (${String(va)}, ${String(vb)}): esperado ${esperado}, obtido ${obtido}`);
    }
  }
});

test('Ordem: compararPorOrdem é idêntico à expressão com Number(... ?? 999999) para todos os pares', () => {
  for (const va of valores) {
    for (const vb of valores) {
      const a = { ordem_caminhamento: va };
      const b = { ordem_caminhamento: vb };
      const esperado = legadoNumber(a, b);
      const obtido = compararPorOrdem(a as any, b as any);
      assert.ok(Object.is(esperado, obtido), `par (${String(va)}, ${String(vb)}): esperado ${esperado}, obtido ${obtido}`);
    }
  }
});

test('Ordem: objeto sem a propriedade se comporta como undefined (vai para o fim)', () => {
  assert.ok(Object.is(compararPorOrdem({} as any, { ordem_caminhamento: 5 }), legado({}, { ordem_caminhamento: 5 })));
  assert.ok(compararPorOrdem({} as any, { ordem_caminhamento: 5 }) > 0);
});

test('Ordem: sort resultante é igual ao do código antigo (inclui empates, null e 0)', () => {
  const base = [
    { id: 1, ordem_caminhamento: 3 }, { id: 2, ordem_caminhamento: undefined }, { id: 3, ordem_caminhamento: 0 },
    { id: 4, ordem_caminhamento: 3 }, { id: 5, ordem_caminhamento: null }, { id: 6, ordem_caminhamento: 1 },
    { id: 7, ordem_caminhamento: 2 }, { id: 8, ordem_caminhamento: 999999 }
  ] as any[];
  const antigo = [...base].sort(legado).map(p => p.id);
  const novo = [...base].sort(compararPorOrdem).map(p => p.id);
  assert.deepEqual(novo, antigo);
});

test('Ordem tabela: bases e ignorados vêm primeiro por nome; perímetro segue ordem com sem ordem no fim', () => {
  const lista = [
    { id: 1, nome_vertice: 'P-03', tipo_ponto: 'P', ignorar_poligono: 0, ordem_caminhamento: 3 },
    { id: 2, nome_vertice: 'P-SEM', tipo_ponto: 'P', ignorar_poligono: 0, ordem_caminhamento: null },
    { id: 3, nome_vertice: 'BASE-B', tipo_ponto: 'B', ignorar_poligono: 0, ordem_caminhamento: 1 },
    { id: 4, nome_vertice: 'IGN-A', tipo_ponto: 'M', ignorar_poligono: 1, ordem_caminhamento: 2 },
    { id: 5, nome_vertice: 'P-01', tipo_ponto: 'P', ignorar_poligono: 0, ordem_caminhamento: 1 },
    { id: 6, nome_vertice: 'BASE-A', tipo: 'B', ignorar_poligono: 0, ordem_caminhamento: 9 },
    { id: 7, nome_vertice: 'P-ZERO', tipo_ponto: 'P', ignorar_poligono: 0, ordem_caminhamento: 0 },
    { id: 8, nome_vertice: 'P-UNDEF', tipo_ponto: 'V', ignorar_poligono: 0 },
  ] as any[];

  const antigo = [...lista].sort(legadoTabela).map(p => p.id);
  const novo = [...lista].sort(compararPontosTabela).map(p => p.id);
  assert.deepEqual(novo, antigo);
  // Ordem esperada: BASE-A (6), BASE-B (3), IGN-A (4), P-ZERO (7), P-01 (5), P-03 (1), P-SEM (2), P-UNDEF (8)
  assert.deepEqual(novo, [6, 3, 4, 7, 5, 1, 2, 8]);
});

test('Ordem tabela: nome_vertice ausente em ponto ignorado não quebra a ordenação', () => {
  const lista = [
    { id: 1, nome_vertice: 'B2', tipo_ponto: 'B' },
    { id: 2, tipo_ponto: 'B' },
    { id: 3, nome_vertice: 'P1', tipo_ponto: 'P', ordem_caminhamento: 1 },
  ] as any[];
  const antigo = [...lista].sort(legadoTabela).map(p => p.id);
  const novo = [...lista].sort(compararPontosTabela).map(p => p.id);
  assert.deepEqual(novo, antigo);
});

test('Ordem positiva (KML/offset/virtuais): zero, null, undefined e inválidos vão para o fim', () => {
  const legadoOr = (a: any, b: any) => (a.ordem_caminhamento || 999999) - (b.ordem_caminhamento || 999999);
  const entrada = [
    { id: 1, ordem_caminhamento: 0 },
    { id: 2, ordem_caminhamento: 3 },
    { id: 3, ordem_caminhamento: null },
    { id: 4, ordem_caminhamento: 1 },
    { id: 5, ordem_caminhamento: undefined },
    { id: 6, ordem_caminhamento: 2 },
    { id: 7, ordem_caminhamento: '' },
  ] as any[];

  const esperadoOr = [...entrada].sort(legadoOr).map(p => p.id);
  const obtido = [...entrada].sort(compararPorOrdemPositiva).map(p => p.id);
  assert.deepEqual(obtido, esperadoOr);
  assert.deepEqual(obtido, [4, 6, 2, 1, 3, 5, 7]);
});

test('Ordem positiva (offset/virtuais): seleção mista mantém ordenados na frente e sem ordem no fim', () => {
  const pontosDisponiveis = [
    { id: 10, ordem_caminhamento: null },
    { id: 20, ordem_caminhamento: 5 },
    { id: 30, ordem_caminhamento: 0 },
    { id: 40, ordem_caminhamento: 2 },
  ];
  const porId = new Map(pontosDisponiveis.map(p => [p.id, p]));
  const idsIniciais = [10, 20, 30, 40, 99];
  const ordenados = [...idsIniciais].sort((a, b) =>
    compararPorOrdemPositiva(porId.get(a) ?? {}, porId.get(b) ?? {})
  );
  assert.deepEqual(ordenados, [40, 20, 10, 30, 99]);
});

test('Ordem positiva (compartilhado/virtuais): equivalência com sort numérico após filtro de ordem > 0', () => {
  const entrada = [
    { id: 1, ordem_caminhamento: 10 },
    { id: 2, ordem_caminhamento: 2 },
    { id: 3, ordem_caminhamento: '3' },
    { id: 4, ordem_caminhamento: 1 },
  ] as any[];
  const antigo = [...entrada].sort((a, b) => Number(a.ordem_caminhamento) - Number(b.ordem_caminhamento)).map(p => p.id);
  const novo = [...entrada].sort(compararPorOrdemPositiva).map(p => p.id);
  assert.deepEqual(novo, antigo);
  assert.deepEqual(novo, [4, 2, 3, 1]);
});
