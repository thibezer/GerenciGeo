"""Cálculo analítico puro para divisão e desmembramento de lotes por linha paralela (offset)."""

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import LinearRing, orient
from shapely.ops import split

from services.geodesia.constantes import FUSO_UTM_PADRAO
from services.geodesia.projecoes import latlon_to_utm, utm_to_latlon

SNAP_TOLERANCIA_METROS = 0.02  # 2 cm: tolerância de snap para vértices preexistentes


def _extrair_coordenadas_metricas(
    pontos: List[Dict[str, Any]],
) -> Tuple[List[Tuple[float, float, float]], int]:
    """
    Extrai coordenadas métricas (Este, Norte, Altitude) em UTM SIRGAS 2000.
    Garante conversão caso o ponto só possua coordenadas geográficas.
    """
    fuso = FUSO_UTM_PADRAO
    for p in pontos:
        if p.get("fuso_utm"):
            try:
                fuso = int(p["fuso_utm"])
                break
            except (ValueError, TypeError):
                pass

    coords_3d: List[Tuple[float, float, float]] = []
    for p in pontos:
        e = p.get("e_corrigido") or p.get("e_original")
        n = p.get("n_corrigido") or p.get("n_original")
        alt = p.get("alt_corrigido") or p.get("alt_original") or p.get("alt") or 0.0

        if e is None or n is None:
            lat = p.get("lat_corrigido") or p.get("lat")
            lon = p.get("lon_corrigido") or p.get("lon")
            if lat is not None and lon is not None:
                e_calc, n_calc, _ = latlon_to_utm(float(lat), float(lon), zona_utm=fuso, hemisferio="S")
                e, n = e_calc, n_calc
            else:
                raise ValueError(f"Vértice {p.get('nome_vertice', p.get('id'))} sem coordenadas válidas.")

        coords_3d.append((float(e), float(n), float(alt)))

    return coords_3d, fuso


def calcular_geometria_divisao(
    pontos: List[Dict[str, Any]],
    ponto_base_1_id: int,
    ponto_base_2_id: int,
    modo: str,
    alvo: str,
    area_alvo_m2: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Núcleo matemático: executa o corte paralelo com convergência exata de área.
    Retorna polígonos, distâncias e dados analíticos.
    """
    coords_3d, fuso = _extrair_coordenadas_metricas(pontos)
    n_pts = len(pontos)
    poly_coords_2d = [(c[0], c[1]) for c in coords_3d]
    poly = Polygon(poly_coords_2d)

    if not poly.is_valid:
        poly = poly.buffer(0)
        if not poly.is_valid or poly.geom_type != "Polygon":
            raise ValueError("O polígono da matrícula é autointerceptante ou inválido para cálculo de área.")

    area_total_m2 = poly.area
    if area_total_m2 <= 1.0:
        raise ValueError("Área total do polígono é insignificante ou nula.")

    idx1 = next((i for i, p in enumerate(pontos) if p["id"] == ponto_base_1_id), None)
    idx2 = next((i for i, p in enumerate(pontos) if p["id"] == ponto_base_2_id), None)

    if idx1 is None or idx2 is None:
        raise ValueError("Os pontos de apoio da divisa de referência não foram encontrados na matrícula.")

    eh_adjacente = (abs(idx1 - idx2) == 1) or (min(idx1, idx2) == 0 and max(idx1, idx2) == n_pts - 1)
    if not eh_adjacente:
        raise ValueError("Os dois vértices da divisa de referência devem ser adjacentes no perímetro.")

    p1_coords = np.array([coords_3d[idx1][0], coords_3d[idx1][1]])
    p2_coords = np.array([coords_3d[idx2][0], coords_3d[idx2][1]])

    delta = p2_coords - p1_coords
    comp_base = float(np.linalg.norm(delta))
    if comp_base < 0.1:
        raise ValueError("A distância entre os dois pontos da divisa de referência é inferior a 10 cm.")

    u = delta / comp_base
    n1 = np.array([-u[1], u[0]])
    n2 = np.array([u[1], -u[0]])
    mid_base = (p1_coords + p2_coords) / 2.0

    eps = min(1.0, comp_base * 0.05)
    test_pt = mid_base + eps * n1
    if poly.contains(Point(test_pt[0], test_pt[1])):
        n = n1
    else:
        n = n2

    if modo == "AREAS_IGUAIS":
        area_desejada_base_m2 = area_total_m2 / 2.0
    elif modo == "AREA_DEFINIDA":
        if area_alvo_m2 is None or area_alvo_m2 <= 0:
            raise ValueError("Informe uma área alvo válida e maior que zero.")
        if area_alvo_m2 >= area_total_m2:
            raise ValueError(
                f"A área informada ({area_alvo_m2:.2f} m²) é maior ou igual à área total do imóvel ({area_total_m2:.2f} m²)."
            )

        if alvo == "BASE":
            area_desejada_base_m2 = float(area_alvo_m2)
        else:
            area_desejada_base_m2 = area_total_m2 - float(area_alvo_m2)
    else:
        raise ValueError(f"Modo de divisão desconhecido: '{modo}'. Use 'AREAS_IGUAIS' ou 'AREA_DEFINIDA'.")
    if not 0.0 < area_desejada_base_m2 < area_total_m2:
        raise ValueError("A área desejada para o lote da base deve estar entre zero e a área total do imóvel.")

    min_x, min_y, max_x, max_y = poly.bounds
    diag = math.hypot(max_x - min_x, max_y - min_y) * 2.5
    d_max = max(float(np.dot(np.array(pt) - mid_base, n)) for pt in poly_coords_2d)
    if d_max <= 0.01:
        raise ValueError("Não foi possível projetar o polígono a partir da divisa base.")

    def _calcular_area_corte(d_val: float) -> float:
        center = mid_base + d_val * n
        c1 = center - diag * u
        c2 = center + diag * u
        c3 = c2 - 2.0 * diag * n
        c4 = c1 - 2.0 * diag * n
        clip_box = Polygon([c1, c2, c3, c4])
        inter = poly.intersection(clip_box)
        return float(inter.area)

    low, high = 0.0, d_max
    d_opt = low
    for _ in range(60):
        mid_d = (low + high) / 2.0
        cur_area = _calcular_area_corte(mid_d)
        if abs(cur_area - area_desejada_base_m2) < 1e-4:
            d_opt = mid_d
            break
        if cur_area < area_desejada_base_m2:
            low = mid_d
        else:
            high = mid_d
        d_opt = mid_d

    cut_center = mid_base + d_opt * n
    c1 = cut_center - diag * u
    c2 = cut_center + diag * u
    cut_line = LineString([c1, c2])

    split_result = split(poly, cut_line)
    geoms = list(split_result.geoms)

    polys_validos = [g for g in geoms if isinstance(g, Polygon) and g.area > 0.1]

    if len(polys_validos) != 2:
        raise ValueError(
            "A reta de corte intercepta reentrâncias côncavas do terreno, gerando mais de dois lotes isolados. "
            "Selecione outra divisa de referência ou execute o desmembramento em etapas."
        )

    base_candidates = [p for p in polys_validos if p.exterior.distance(Point(mid_base[0], mid_base[1])) < 0.05]
    if len(base_candidates) == 1:
        base_poly = base_candidates[0]
        rem_poly = [p for p in polys_validos if p != base_poly][0]
    else:
        if abs(polys_validos[0].area - area_desejada_base_m2) < abs(polys_validos[1].area - area_desejada_base_m2):
            base_poly, rem_poly = polys_validos[0], polys_validos[1]
        else:
            base_poly, rem_poly = polys_validos[1], polys_validos[0]

    inter_ext = cut_line.intersection(poly.exterior)
    if inter_ext.geom_type == "Point":
        brutos = [(float(inter_ext.x), float(inter_ext.y))]
    elif hasattr(inter_ext, "geoms"):
        brutos = [(float(g.x), float(g.y)) for g in inter_ext.geoms if g.geom_type == "Point"]
    else:
        brutos = []

    brutos.sort(key=lambda pt: float(np.dot(np.array(pt) - cut_center, u)))
    pontos_corte_coords: List[Tuple[float, float]] = []
    for pt in brutos:
        if not pontos_corte_coords or math.hypot(pt[0] - pontos_corte_coords[-1][0], pt[1] - pontos_corte_coords[-1][1]) > 1e-6:
            pontos_corte_coords.append(pt)
    if len(pontos_corte_coords) != 2:
        raise ValueError("A linha de corte não intersectou exatamente dois pontos do perímetro. Escolha outra divisa de referência.")

    def _snap_vertice(pt_2d: Tuple[float, float]) -> Tuple[Tuple[float, float], Optional[int], Optional[float]]:
        for i, c in enumerate(coords_3d):
            if math.hypot(pt_2d[0] - c[0], pt_2d[1] - c[1]) <= SNAP_TOLERANCIA_METROS:
                return (c[0], c[1]), pontos[i]["id"], c[2]
        return pt_2d, None, None

    p_corte_1, snap_id_1, snap_alt_1 = _snap_vertice(pontos_corte_coords[0])
    p_corte_2, snap_id_2, snap_alt_2 = _snap_vertice(pontos_corte_coords[1])

    def _interpolar_altitude(pt_2d: Tuple[float, float]) -> float:
        pt_geom = Point(pt_2d[0], pt_2d[1])
        for i in range(n_pts):
            c_a = coords_3d[i]
            c_b = coords_3d[(i + 1) % n_pts]
            seg = LineString([(c_a[0], c_a[1]), (c_b[0], c_b[1])])
            if seg.distance(pt_geom) < 0.05:
                l_seg = seg.length
                if l_seg < 1e-4:
                    return c_a[2]
                proj_dist = seg.project(pt_geom)
                t = max(0.0, min(1.0, proj_dist / l_seg))
                return c_a[2] + t * (c_b[2] - c_a[2])
        return float(np.mean([c[2] for c in coords_3d]))

    alt_corte_1 = snap_alt_1 if snap_alt_1 is not None else _interpolar_altitude(p_corte_1)
    alt_corte_2 = snap_alt_2 if snap_alt_2 is not None else _interpolar_altitude(p_corte_2)

    sentido = 1.0 if LinearRing(poly_coords_2d).is_ccw else -1.0
    base_poly = orient(base_poly, sentido)
    rem_poly = orient(rem_poly, sentido)

    lat_c1, lon_c1 = utm_to_latlon(p_corte_1[0], p_corte_1[1], zona_utm=fuso, hemisferio="S")
    lat_c2, lon_c2 = utm_to_latlon(p_corte_2[0], p_corte_2[1], zona_utm=fuso, hemisferio="S")

    def _coords_poly_to_geo(p_geom: Polygon):
        pts_utm = list(p_geom.exterior.coords)
        geo_list = []
        for e, n_val in pts_utm:
            la, lo = utm_to_latlon(e, n_val, zona_utm=fuso, hemisferio="S")
            geo_list.append([round(float(la), 7), round(float(lo), 7)])
        return geo_list

    coords_base_geo = _coords_poly_to_geo(base_poly)
    coords_rem_geo = _coords_poly_to_geo(rem_poly)

    area_base_m2 = float(base_poly.area)
    area_rem_m2 = float(rem_poly.area)

    return {
        "sucesso": True,
        "distancia_offset_m": round(float(d_opt), 3),
        "area_total_m2": round(area_total_m2, 2),
        "area_total_ha": round(area_total_m2 / 10000.0, 4),
        "fuso_utm": fuso,
        "lote_base": {
            "area_m2": round(area_base_m2, 2),
            "area_ha": round(area_base_m2 / 10000.0, 4),
            "percentual": round((area_base_m2 / area_total_m2) * 100.0, 2),
            "coordenadas_geo": coords_base_geo,
            "coordenadas_utm": [[round(c[0], 3), round(c[1], 3)] for c in list(base_poly.exterior.coords)],
            "polygon_geom": base_poly,
        },
        "lote_remanescente": {
            "area_m2": round(area_rem_m2, 2),
            "area_ha": round(area_rem_m2 / 10000.0, 4),
            "percentual": round((area_rem_m2 / area_total_m2) * 100.0, 2),
            "coordenadas_geo": coords_rem_geo,
            "coordenadas_utm": [[round(c[0], 3), round(c[1], 3)] for c in list(rem_poly.exterior.coords)],
            "polygon_geom": rem_poly,
        },
        "pontos_corte": [
            {
                "este": round(p_corte_1[0], 3),
                "norte": round(p_corte_1[1], 3),
                "altitude": round(alt_corte_1, 3),
                "lat": round(float(lat_c1), 8),
                "lon": round(float(lon_c1), 8),
                "vertice_existente_id": snap_id_1,
            },
            {
                "este": round(p_corte_2[0], 3),
                "norte": round(p_corte_2[1], 3),
                "altitude": round(alt_corte_2, 3),
                "lat": round(float(lat_c2), 8),
                "lon": round(float(lon_c2), 8),
                "vertice_existente_id": snap_id_2,
            },
        ],
    }
