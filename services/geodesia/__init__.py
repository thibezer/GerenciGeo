"""Pacote puro de geodesia do GerenciGeo (sem banco de dados, rotas HTTP ou I/O de disco)."""

from services.geodesia.constantes import (
    BORDER_LAT,
    BORDER_LON,
    EPSG_SIRGAS2000_GEO,
    FUSO_UTM_PADRAO,
    GRS80_A,
    GRS80_F,
    LIMITES_ALTIMETRICOS,
    LIMITES_PLANIMETRICOS,
)
from services.geodesia.divisao_geometria import (
    SNAP_TOLERANCIA_METROS,
    _extrair_coordenadas_metricas,
    calcular_geometria_divisao,
)
from services.geodesia.elipsoide import (
    GEOD_GRS80,
    calcular_distancia_elipsoidal_m,
    calcular_distancia_fronteira_km,
    calcular_distancia_sgl,
    calcular_geodesica_grs80,
    calcular_menor_distancia_fronteira_pontos,
    formatar_azimute_gms,
)
from services.geodesia.poligono import (
    calcular_area_sgl_m2,
    calcular_area_shoelace,
    encontrar_indice_extremo_norte,
    ordenar_perimetro_horario_extremo_norte,
)
from services.geodesia.projecoes import (
    calcular_zona_utm_segura,
    ecef_to_geodesic,
    epsg_utm_sirgas2000,
    geodesic_to_ecef,
    latlon_to_utm,
    latlon_to_utm22s,
    obter_wkt_epsg_sirgas2000_south,
    utm_to_latlon,
)
from services.geodesia.translacao import (
    calcular_delta_ecef_base,
    calcular_deltas_mm,
    reverter_coordenada_bruta,
    transladar_rover_ecef,
)

__all__ = [
    "BORDER_LAT",
    "BORDER_LON",
    "EPSG_SIRGAS2000_GEO",
    "FUSO_UTM_PADRAO",
    "GEOD_GRS80",
    "GRS80_A",
    "GRS80_F",
    "LIMITES_ALTIMETRICOS",
    "LIMITES_PLANIMETRICOS",
    "SNAP_TOLERANCIA_METROS",
    "_extrair_coordenadas_metricas",
    "calcular_area_sgl_m2",
    "calcular_area_shoelace",
    "calcular_delta_ecef_base",
    "calcular_deltas_mm",
    "calcular_distancia_elipsoidal_m",
    "calcular_distancia_fronteira_km",
    "calcular_distancia_sgl",
    "calcular_geodesica_grs80",
    "calcular_geometria_divisao",
    "calcular_menor_distancia_fronteira_pontos",
    "calcular_zona_utm_segura",
    "ecef_to_geodesic",
    "encontrar_indice_extremo_norte",
    "epsg_utm_sirgas2000",
    "formatar_azimute_gms",
    "geodesic_to_ecef",
    "latlon_to_utm",
    "latlon_to_utm22s",
    "obter_wkt_epsg_sirgas2000_south",
    "ordenar_perimetro_horario_extremo_norte",
    "reverter_coordenada_bruta",
    "transladar_rover_ecef",
    "utm_to_latlon",
]
