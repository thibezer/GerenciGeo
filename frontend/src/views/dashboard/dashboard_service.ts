/**
 * dashboard_service.ts — Chamadas HTTP/API puras do Panorama Operacional.
 */
import { API_BASE } from '../../config';

export const fetchStatus = async (): Promise<{ status: string; version?: string }> => {
  const res = await fetch(`${API_BASE}/status`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

/** Imóvel local (matrícula com poligonal fechável) retornado pelo dashboard. */
export interface ImovelGeo {
  id: number;
  levantamento_id: number;
  numero_matricula: string | number;
  nome_propriedade: string;
  municipio?: string;
  uf?: string;
  area_ha?: number | string | null;
  coordenadas: { lat: number; lon: number; nome?: string }[];
}

export const fetchGeometrias = async (): Promise<ImovelGeo[]> => {
  const res = await fetch(`${API_BASE}/dashboard/matriculas-geometrias`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
};

export const downloadLocalShapefile = (levId: number, matId: number, numeroMatricula: string) => {
  const url = `${API_BASE}/levantamentos/${levId}/matriculas/${matId}/exportar-shapefile`;
  const a = document.createElement('a');
  a.href = url;
  a.download = `matricula_${numeroMatricula}_shapefile.zip`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
};

