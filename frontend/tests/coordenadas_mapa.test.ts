import { test } from 'node:test';
import assert from 'node:assert/strict';
import { coordenadaPonto, coordenadasValidas } from '../src/views/mesa_trabalho/coordenadas_mapa';
import { gerarPayloadCAD } from '../src/views/mesa_trabalho/exportacao_cad';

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

test('gerarPayloadCAD prioriza coordenada corrigida no fallback lat/lon e mantém formato AutoLISP', () => {
  const chamadas: Array<[number, number]> = [];
  const ctxMock: any = {
    latLonToUTM: (lat: number, lon: number) => {
      chamadas.push([lat, lon]);
      return { e: 300000.1234, n: 7300000.5678 };
    },
    segmentosList: [],
    confrontantesList: [],
    matriculasList: [],
  };
  const linhas = gerarPayloadCAD(
    [{ id: 1, nome_vertice: 'P-01', tipo_ponto: 'P', lat: -24.1, lon: -53.1, lat_corrigido: -24.2, lon_corrigido: -53.2 }],
    ctxMock
  );
  assert.deepEqual(chamadas, [[-24.2, -53.2]]);
  assert.equal(linhas.length, 1);
  assert.match(linhas[0], /^ACAO=NOVO;BLOCO=BL-MEMOVEP3;X=300000\.1234;Y=7300000\.5678;Z=0\.0000;ATRIB\(ID:P-01,TIPO:P,/);
});

test('coordenadasValidas filtra pontos sem coordenada e prioriza corrigidas', () => {
  const lista = [
    { id: 1, lat: -24.1, lon: -53.1, lat_corrigido: -24.2, lon_corrigido: -53.2 },
    { id: 2, lat: 0, lon: -53.1 },
    { id: 3, lat: null, lon: null },
    { id: 4, lat: -24.3, lon: -53.3 },
  ];
  assert.deepEqual(coordenadasValidas(lista), [
    { lat: -24.2, lon: -53.2 },
    { lat: -24.3, lon: -53.3 },
  ]);
  assert.deepEqual(coordenadasValidas(null), []);
});
