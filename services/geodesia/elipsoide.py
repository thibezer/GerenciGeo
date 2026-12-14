"""Cálculos geodésicos no elipsoide GRS80 (azimutes, distâncias elipsoidais, SGL e fronteira)."""

import math
from typing import Iterable, Optional

import pyproj

from services.geodesia.constantes import (
    BORDER_LAT,
    BORDER_LON,
    GRS80_A,
    GRS80_F,
)

GEOD_GRS80 = pyproj.Geod(ellps="GRS80")


def calcular_geodesica_grs80(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> tuple[float, float, float]:
    """Retorna (azimute_ida, azimute_volta, distancia_m) sobre o elipsoide GRS80."""
    az_fwd, az_back, dist_m = GEOD_GRS80.inv(
        float(lon1), float(lat1), float(lon2), float(lat2)
    )
    return float(az_fwd), float(az_back), float(dist_m)


def calcular_distancia_elipsoidal_m(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Retorna a distância geodésica em metros entre dois pontos sobre o elipsoide GRS80."""
    _, _, dist_m = calcular_geodesica_grs80(lat1, lon1, lat2, lon2)
    return dist_m


def calcular_distancia_fronteira_km(lat: float, lon: float) -> float:
    """Retorna a distância elipsoidal em km do ponto até o limite fixado de fronteira."""
    _, _, dist_m = calcular_geodesica_grs80(lat, lon, BORDER_LAT, BORDER_LON)
    return dist_m / 1000.0


def calcular_menor_distancia_fronteira_pontos(
    coords_lat_lon: Iterable[tuple[float, float]],
) -> Optional[tuple[float, float, float]]:
    """
    Retorna (menor_distancia_km, lat_mais_proximo, lon_mais_proximo) para uma coleção de (lat, lon).
    Retorna None caso nenhum ponto válido seja informado.
    """
    menor_dist = float("inf")
    mais_proximo: Optional[tuple[float, float]] = None

    for item in coords_lat_lon:
        if item is None:
            continue
        lat, lon = item
        if lat is None or lon is None:
            continue
        lat_f = float(lat)
        lon_f = float(lon)
        dist_km = calcular_distancia_fronteira_km(lat_f, lon_f)
        if dist_km < menor_dist:
            menor_dist = dist_km
            mais_proximo = (lat_f, lon_f)

    if mais_proximo is None or menor_dist == float("inf"):
        return None
    return menor_dist, mais_proximo[0], mais_proximo[1]


def calcular_distancia_sgl(
    ini_lat: float,
    ini_lon: float,
    fim_lat: float,
    fim_lon: float,
    ini_alt: Optional[float] = None,
    fim_alt: Optional[float] = None,
) -> float:
    """
    Calcula a distância horizontal no Sistema Geodésico Local (SGL) GRS80/SIRGAS 2000,
    considerando a altitude média dos vértices (padrão Memorial Descritivo do SIGEF).
    """
    _, _, dist_elip = GEOD_GRS80.inv(
        float(ini_lon), float(ini_lat), float(fim_lon), float(fim_lat)
    )

    alts = [float(a) for a in (ini_alt, fim_alt) if a is not None]
    if not alts:
        return float(dist_elip)

    h_med = sum(alts) / len(alts)
    e2 = 2 * GRS80_F - GRS80_F ** 2
    phi = math.radians((float(ini_lat) + float(fim_lat)) / 2.0)
    sin_phi2 = math.sin(phi) ** 2
    r_gauss = (GRS80_A * math.sqrt(1.0 - e2)) / (1.0 - e2 * sin_phi2)
    return float(dist_elip) * (1.0 + h_med / r_gauss)


def formatar_azimute_gms(az_deg: float, casas_segundos: int = 2) -> str:
    """Formata azimute em graus, minutos e segundos decimais (ex: 125° 30' 45.20\")."""
    if az_deg is None or math.isnan(az_deg) or math.isinf(az_deg):
        raise ValueError("Azimute inválido")

    az_norm = float(az_deg) % 360.0

    graus = int(az_norm)
    minutos_dec = (az_norm - graus) * 60.0
    minutos = int(minutos_dec)
    segundos = (minutos_dec - minutos) * 60.0

    segundos_arred = round(segundos, casas_segundos)

    if segundos_arred >= 60.0:
        segundos_arred -= 60.0
        minutos += 1

    if minutos >= 60:
        minutos -= 60
        graus += 1

    if graus >= 360:
        graus -= 360

    if casas_segundos <= 0:
        seg_str = f"{int(round(segundos_arred)):02d}"
    else:
        largura = 3 + casas_segundos
        seg_str = f"{segundos_arred:0{largura}.{casas_segundos}f}"

    return f"{graus}° {minutos:02d}' {seg_str}\""
