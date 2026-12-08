import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  formatarDataBr,
  listarPendenciasLev,
  filtrarPorSegmento,
  contarSegmentosLev,
  filtrarLevantamentos,
  ordenarLevantamentos,
  renderLinhasLevHtml,
  resumirProprietariosLev,
  filtrarPropriedadesOpcoes,
  filtrarPropriedadesSemLevantamento,
  formatarRotuloPropriedade,
  formatarRotuloProfissional,
  resumirProprietarioProp,
  validarDadosModalLevantamento
} from '../src/views/levantamentos/levantamentos_helpers';
import type { Levantamento, PropriedadeOpcao } from '../src/views/levantamentos/levantamentos_helpers';

const lev = (extra: Partial<Levantamento>): Levantamento => ({
  id: 1, nome_propriedade: 'Fazenda X', status: 'EM_ANDAMENTO', data_inicio: '2026-06-17',
  numero_trt: 'BR1', total_pontos: 10, clientes: [{ nome_completo: 'João da Silva' }], ...extra
});

const lista: Levantamento[] = [
  lev({ id: 1, nome_propriedade: 'Sítio Santa Terezinha', municipio: 'Iporã', uf: 'PR', data_inicio: '2026-06-01', total_pontos: 70 }),
  lev({ id: 2, nome_propriedade: 'Ágata', status: 'CONCLUIDO', data_inicio: '2026-08-05', total_pontos: 5, codigo_ccir: '12345678901' }),
  lev({ id: 3, nome_propriedade: 'Zeca', status: 'ARQUIVADO', numero_trt: null, clientes: [], total_pontos: 0, data_inicio: '2026-07-01' }),
  lev({ id: 4, nome_propriedade: 'Beto', numero_trt: '', clientes: [], total_pontos: 3, data_inicio: '2026-07-01' })
];
const ids = (l: Levantamento[]) => l.map(x => x.id);

test('data ISO vira dd/mm/aaaa sem depender de fuso', () => {
  assert.equal(formatarDataBr('2026-06-17'), '17/06/2026');
  assert.equal(formatarDataBr('2026-06-17T00:00:00'), '17/06/2026');
  assert.equal(formatarDataBr(''), '—');
});

test('pendências: sem proprietário, sem TRT e sem pontos; arquivado nunca tem pendência', () => {
  const cod = (l: Levantamento) => listarPendenciasLev(l).map(p => p.codigo);
  assert.deepEqual(cod(lista[3]), ['sem-proprietario', 'sem-trt']);
  assert.deepEqual(cod(lev({ total_pontos: 0 })), ['sem-pontos']);
  assert.deepEqual(cod(lista[2]), []);
  assert.deepEqual(cod(lista[0]), []);
});

test('segmentos filtram por status/pendência e a contagem cobre a lista inteira', () => {
  assert.deepEqual(ids(filtrarPorSegmento(lista, 'andamento')), [1, 4]);
  assert.deepEqual(ids(filtrarPorSegmento(lista, 'concluido')), [2]);
  assert.deepEqual(ids(filtrarPorSegmento(lista, 'arquivado')), [3]);
  assert.deepEqual(ids(filtrarPorSegmento(lista, 'pendencias')), [4]);
  assert.deepEqual(contarSegmentosLev(lista), { todos: 4, andamento: 2, concluido: 1, arquivado: 1, pendencias: 1 });
});

test('busca ignora acento/caixa e olha município, proprietário, TRT e CCIR com máscara', () => {
  assert.deepEqual(ids(filtrarLevantamentos(lista, 'agata')), [2]);
  assert.deepEqual(ids(filtrarLevantamentos(lista, 'ipora')), [1]);
  assert.deepEqual(ids(filtrarLevantamentos(lista, 'joao')), [1, 2]);
  assert.deepEqual(ids(filtrarLevantamentos(lista, 'br1')), [1, 2]);
  assert.deepEqual(ids(filtrarLevantamentos(lista, '123.456')), [2]);
  assert.deepEqual(ids(filtrarLevantamentos(lista, 'inexistente')), []);
});

test('ordenação: data desc, nome sem acento, pontos; empate por nome; não muta a entrada', () => {
  assert.deepEqual(ids(ordenarLevantamentos(lista, 'data', 'desc')), [2, 4, 3, 1]);
  assert.deepEqual(ids(ordenarLevantamentos(lista, 'nome', 'asc')), [2, 4, 1, 3]);
  assert.deepEqual(ids(ordenarLevantamentos(lista, 'pontos', 'desc')), [1, 2, 4, 3]);
  assert.deepEqual(ids(lista), [1, 2, 3, 4]);
});

test('linhas escapam o nome e arquivado ganha o botão de desarquivar', () => {
  const html = renderLinhasLevHtml([
    lev({ id: 9, nome_propriedade: '<img src=x onerror=alert(1)>' }),
    lev({ id: 10, status: 'ARQUIVADO' })
  ]);
  assert.ok(!html.includes('<img'));
  assert.ok(html.includes('&lt;img'));
  assert.equal(html.split('btn-desarquivar-lev').length - 1, 1);
});

test('proprietários: principal pela maior participação, "+N" para os demais e lista completa no tooltip', () => {
  assert.equal(resumirProprietariosLev(lev({ clientes: [] })), null);
  const resumo = resumirProprietariosLev(lev({
    clientes: [
      { nome_completo: 'Ana Paula Barreiros Pozzobom', percentual_participacao: 25 },
      { nome_completo: 'João Carlos Pozzobon', percentual_participacao: 50 },
      { nome_completo: 'Cezar Pozzobom Neto', percentual_participacao: 25 }
    ]
  }));
  assert.equal(resumo?.principal, 'João Carlos Pozzobon (50%)');
  assert.equal(resumo?.extras, 2);
  assert.ok(resumo?.completo.includes('Cezar Pozzobom Neto (25%)'));
});

test('linha com muitos proprietários mostra só o principal e a contagem; a lista inteira fica só no tooltip', () => {
  const html = renderLinhasLevHtml([lev({
    id: 5,
    clientes: Array.from({ length: 6 }, (_, i) => ({ nome_completo: `Dono Numero ${i + 1}`, percentual_participacao: 100 - i }))
  })]);
  const semAtributos = html.replace(/title="[^"]*"/g, '');
  assert.ok(html.includes('lp-celula-fixa'));
  assert.ok(semAtributos.includes('Dono Numero 1 (100%)'));
  assert.ok(semAtributos.includes('+5'));
  assert.ok(!semAtributos.includes('Dono Numero 6'), 'demais nomes não aparecem no texto visível');
  assert.ok(html.includes('Dono Numero 6 (95%)'), 'mas aparecem no tooltip');
});

test('ordenação por última alteração: usa ultima_alteracao/updated_at/created_at e deixa ausentes no fim', () => {
  const comAlt: Levantamento[] = [
    lev({ id: 1, nome_propriedade: 'Alfa', ultima_alteracao: '2026-11-20 10:00:00.000' }),
    lev({ id: 2, nome_propriedade: 'Beta', ultima_alteracao: null, updated_at: null, created_at: null }),
    lev({ id: 3, nome_propriedade: 'Gama', updated_at: '2026-11-24 09:30:00.000' }),
    lev({ id: 4, nome_propriedade: 'Delta', created_at: '2026-11-22 15:00:00' })
  ];
  assert.deepEqual(ids(ordenarLevantamentos(comAlt, 'ultima_alteracao', 'desc')), [3, 4, 1, 2]);
  assert.deepEqual(ids(ordenarLevantamentos(comAlt, 'ultima_alteracao', 'asc')), [1, 4, 3, 2]);
});

test('combobox de propriedades: ignora acentos, lida com campos nulos e busca por proprietário/CCIR', () => {
  const props: PropriedadeOpcao[] = [
    { id: 1, nome_propriedade: 'Fazenda São José', municipio: 'Umuarama', uf: 'PR', codigo_car: 'PR-4128104-ABC', codigo_ccir: '1234567890123', total_levantamentos: 1, clientes: [{ nome_completo: 'Maria Aparecida', percentual_participacao: 100 }] },
    { id: 2, nome_propriedade: 'Sítio Sem Local', municipio: null, uf: null, codigo_car: null, codigo_ccir: null, total_levantamentos: 0, clientes: null }
  ];
  assert.deepEqual(filtrarPropriedadesOpcoes(props, 'sao jose').map(p => p.id), [1]);
  assert.deepEqual(filtrarPropriedadesOpcoes(props, 'maria').map(p => p.id), [1]);
  assert.deepEqual(filtrarPropriedadesOpcoes(props, '123.456').map(p => p.id), [1]);
  assert.deepEqual(filtrarPropriedadesOpcoes(props, 'sem local').map(p => p.id), [2]);
  assert.deepEqual(filtrarPropriedadesSemLevantamento(props, new Set([1])).map(p => p.id), [2]);
  assert.deepEqual(filtrarPropriedadesSemLevantamento(props, new Set([1]), { propriedadeAtualId: 1 }).map(p => p.id), [1, 2]);
  assert.deepEqual(filtrarPropriedadesSemLevantamento(props, new Set([1]), { incluirComLevantamento: true }).map(p => p.id), [1, 2]);
  assert.equal(formatarRotuloPropriedade(props[0]), 'Fazenda São José (Umuarama/PR)');
  assert.equal(formatarRotuloPropriedade(props[1]), 'Sítio Sem Local');
  assert.equal(resumirProprietarioProp(props[0]), 'Maria Aparecida');
  assert.equal(resumirProprietarioProp(props[1]), null);
});

test('formatação de profissional e validação de formulário/TRT no modal', () => {
  assert.equal(formatarRotuloProfissional({ id: 1, nome: 'Dimas', registro: '12345', conselho: 'CFT' }), 'Dimas (CFT 12345)');
  assert.equal(formatarRotuloProfissional({ id: 2, nome: 'Dimas', registro: '12345', conselho: null }), 'Dimas (12345)');
  assert.equal(formatarRotuloProfissional({ id: 3, nome: 'Dimas', registro: '' }), 'Dimas (Sem registro)');

  assert.equal(validarDadosModalLevantamento({ propriedadeId: 0, profissionalId: 1, dataInicio: '2026-12-08', numeroTrt: null, dataTrt: null })?.campo, 'propriedade');
  assert.equal(validarDadosModalLevantamento({ propriedadeId: 1, profissionalId: 0, dataInicio: '2026-12-08', numeroTrt: null, dataTrt: null })?.campo, 'profissional');
  assert.equal(validarDadosModalLevantamento({ propriedadeId: 1, profissionalId: 1, dataInicio: '', numeroTrt: null, dataTrt: null })?.campo, 'data_inicio');
  assert.equal(validarDadosModalLevantamento({ propriedadeId: 1, profissionalId: 1, dataInicio: '2026-12-08', numeroTrt: null, dataTrt: '2026-12-08' })?.campo, 'numero_trt');
  assert.equal(validarDadosModalLevantamento({ propriedadeId: 1, profissionalId: 1, dataInicio: '2026-12-08', numeroTrt: 'TRT-01', dataTrt: null }), null);
});
