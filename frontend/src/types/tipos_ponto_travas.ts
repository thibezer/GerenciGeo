/**
 * Travas de tipo (só compilação, zero código em runtime) para as declarações de Ponto.
 * Se alguém mudar o formato de um Ponto sem querer, o `tsc` quebra aqui.
 */
import type { Ponto as PontoApp } from '../types';
import type { Ponto as PontoPainel } from '../views/mesa_trabalho/painel_propriedades_helpers';
import type { CoordenadaPonto } from '../views/mesa_trabalho/coordenadas_mapa';
import type { PontoSnapshot } from '../views/mesa_trabalho/mesa_trabalho_historico';
import type { Ponto2D } from '../utils/previewGeometria';
import type { PontoTopografico } from './verticesVirtuais';

type Igual<A, B> = (<T>() => T extends A ? 1 : 2) extends (<T>() => T extends B ? 1 : 2) ? true : false;
type Garantir<T extends true> = T;

// Ponto do painel: campos aceitos como null continuam null; os demais são os do Ponto oficial.
export type TravaPainelLat = Garantir<Igual<PontoPainel['lat'], number | null | undefined>>;
export type TravaPainelLon = Garantir<Igual<PontoPainel['lon'], number | null | undefined>>;
export type TravaPainelConfrontante = Garantir<Igual<PontoPainel['confrontante_id'], number | null | undefined>>;
export type TravaPainelMatricula = Garantir<Igual<PontoPainel['matricula_id'], number | null | undefined>>;
export type TravaPainelId = Garantir<Igual<PontoPainel['id'], number>>;
export type TravaPainelNome = Garantir<Igual<PontoPainel['nome_vertice'], string | undefined>>;
export type TravaPainelIgnorar = Garantir<Igual<PontoPainel['ignorar_poligono'], number | undefined>>;
export type TravaPainelArquivo = Garantir<Igual<PontoPainel['arquivo_origem'], string | undefined>>;
export type TravaPainelOrdem = Garantir<Igual<PontoPainel['ordem_caminhamento'], PontoApp['ordem_caminhamento']>>;

// Ponto2D = par este/norte do PontoTopografico.
export type TravaPonto2D = Garantir<Igual<Ponto2D, { este: number; norte: number }>>;
export type TravaPontoTopograficoTemPonto2D = Garantir<PontoTopografico extends Ponto2D ? true : false>;

// CoordenadaPonto = par lat/lon obrigatório do Ponto oficial.
export type TravaCoordenadaPonto = Garantir<Igual<CoordenadaPonto, { lat: number; lon: number }>>;

// PontoSnapshot = campos comuns do Ponto oficial + overrides que aceitam null e sequencia_travada_id.
export type TravaSnapshotId = Garantir<Igual<PontoSnapshot['id'], number>>;
export type TravaSnapshotTipoPonto = Garantir<Igual<PontoSnapshot['tipo_ponto'], string | undefined>>;
export type TravaSnapshotTipo = Garantir<Igual<PontoSnapshot['tipo'], string | undefined>>;
export type TravaSnapshotNome = Garantir<Igual<PontoSnapshot['nome_vertice'], string | undefined>>;
export type TravaSnapshotOrdem = Garantir<Igual<PontoSnapshot['ordem_caminhamento'], number | null | undefined>>;
export type TravaSnapshotIgnorar = Garantir<Igual<PontoSnapshot['ignorar_poligono'], number | null | undefined>>;
export type TravaSnapshotMatricula = Garantir<Igual<PontoSnapshot['matricula_id'], number | null | undefined>>;
export type TravaSnapshotSequencia = Garantir<Igual<PontoSnapshot['sequencia_travada_id'], string | null | undefined>>;
