import { test } from 'node:test';
import assert from 'node:assert/strict';
import { compararPorOrdem, ORDEM_SEM_VALOR } from '../src/utils/ordemPontos';

// Expressão antiga, repetida em ordenador_context.ts (5x) e ordenador_storage.ts (1x).
const legado = (a: any, b: any) => (a.ordem_caminhamento ?? 999999) - (b.ordem_caminhamento ?? 999999);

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
