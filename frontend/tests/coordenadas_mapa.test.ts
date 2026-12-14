import { test } from 'node:test';
import assert from 'node:assert/strict';
import { coordenadaPonto } from '../src/views/mesa_trabalho/coordenadas_mapa';

test('coordenadaPonto prioriza coordenada corrigida sobre a bruta em par completo', () => {
  const ponto = {
    lat: -24.1,
    lon: -53.1,
    lat_corrigido: -24.2,
    lon_corrigido: -53.2,
  };
  assert.deepEqual(coordenadaPonto(ponto), { lat: -24.2, lon: -53.2 });
});

test('coordenadaPonto não mistura lat_corrigido sem lon_corrigido e cai para o par bruto', () => {
  const ponto = {
    lat: -24.1,
    lon: -53.1,
    lat_corrigido: -24.2,
    lon_corrigido: null,
  };
  assert.deepEqual(coordenadaPonto(ponto), { lat: -24.1, lon: -53.1 });
});

test('coordenadaPonto trata zero, null, undefined, vazio e NaN/Infinity como sem coordenada', () => {
  assert.equal(coordenadaPonto(null), null);
  assert.equal(coordenadaPonto({ lat: 0, lon: -53.1 }), null);
  assert.equal(coordenadaPonto({ lat: -24.1, lon: 0 }), null);
  assert.equal(coordenadaPonto({ lat: '', lon: -53.1 }), null);
  assert.equal(coordenadaPonto({ lat: NaN, lon: -53.1 }), null);
  assert.equal(coordenadaPonto({ lat: Infinity, lon: -53.1 }), null);
});

test('coordenadaPonto aceita lng como alternativa a lon', () => {
  assert.deepEqual(coordenadaPonto({ lat: -24.1, lng: -53.1 }), { lat: -24.1, lon: -53.1 });
});
