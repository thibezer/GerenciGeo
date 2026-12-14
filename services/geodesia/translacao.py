"""Operações determinísticas de translação 3D ECEF e cálculo de deltas milimétricos."""

import math
from typing import Optional

from services.geodesia.constantes import FUSO_UTM_PADRAO
from services.geodesia.projecoes import (
    ecef_to_geodesic,
    geodesic_to_ecef,
    latlon_to_utm,
    utm_to_latlon,
)


def calcular_deltas_mm(
    n_corr: float,
    e_corr: float,
    alt_corr: Optional[float],
    n_orig: float,
    e_orig: float,
    alt_orig: Optional[float],
) -> dict:
    """Calcula os deltas espaciais em milímetros (delta_n, delta_e, delta_h, delta_3d)."""
    dn = round((float(n_corr) - float(n_orig)) * 1000, 2)
    de = round((float(e_corr) - float(e_orig)) * 1000, 2)
    if alt_corr is not None and alt_orig is not None:
        dh = round((float(alt_corr) - float(alt_orig)) * 1000, 2)
    else:
        dh = 0.0
    d3d = round(math.sqrt(dn * dn + de * de + dh * dh), 2)
    return {
        "delta_n": dn,
        "delta_e": de,
        "delta_h": dh,
        "delta_3d": d3d,
    }


def calcular_delta_ecef_base(
    e_orig: Optional[float],
    n_orig: Optional[float],
    alt_orig: Optional[float],
    lat_corr: Optional[float],
    lon_corr: Optional[float],
    alt_corr: Optional[float],
    zona_utm: int,
    e_corr: Optional[float] = None,
    n_corr: Optional[float] = None,
) -> tuple[float, float, float]:
    """
    Calcula o vetor de translação 3D ECEF (dX, dY, dZ) entre a posição original
    de campo da base e sua posição corrigida.
    """
    if e_orig is not None and n_orig is not None:
        lat_base_orig, lon_base_orig = utm_to_latlon(float(e_orig), float(n_orig), zona_utm)
    elif lat_corr is not None and lon_corr is not None:
        lat_base_orig, lon_base_orig = float(lat_corr), float(lon_corr)
    else:
        lat_base_orig, lon_base_orig = 0.0, 0.0

    alt_base_orig = float(alt_orig) if alt_orig is not None else 0.0

    if e_corr and n_corr:
        base_lat_corr, base_lon_corr = utm_to_latlon(float(e_corr), float(n_corr), zona_utm)
    else:
        base_lat_corr = float(lat_corr or 0.0)
        base_lon_corr = float(lon_corr or 0.0)

    base_alt_corr = float(alt_corr) if alt_corr is not None else alt_base_orig

    x_orig, y_orig, z_orig = geodesic_to_ecef(lat_base_orig, lon_base_orig, alt_base_orig)
    x_corr, y_corr, z_corr = geodesic_to_ecef(base_lat_corr, base_lon_corr, base_alt_corr)

    return x_corr - x_orig, y_corr - y_orig, z_corr - z_orig


def transladar_rover_ecef(
    e_orig: Optional[float],
    n_orig: Optional[float],
    alt_orig: Optional[float],
    delta_ecef: tuple[float, float, float],
    zona_utm: int,
    lat_fallback: float = 0.0,
    lon_fallback: float = 0.0,
) -> dict:
    """
    Aplica translação 3D ECEF a um ponto rover e retorna coordenadas corrigidas
    (geodésicas e UTM) além dos deltas milimétricos.
    """
    tem_utm_orig = e_orig is not None and n_orig is not None
    if tem_utm_orig:
        e_o = float(e_orig)
        n_o = float(n_orig)
        lat_orig, lon_orig = utm_to_latlon(e_o, n_o, zona_utm)
    else:
        lat_orig = float(lat_fallback or 0.0)
        lon_orig = float(lon_fallback or 0.0)
        e_o, n_o, _ = latlon_to_utm(lat_orig, lon_orig, zona_utm=zona_utm)

    alt_o = float(alt_orig) if alt_orig is not None else 0.0
    x_orig, y_orig, z_orig = geodesic_to_ecef(lat_orig, lon_orig, alt_o)

    dx, dy, dz = delta_ecef
    lat_corr, lon_corr, alt_corr = ecef_to_geodesic(x_orig + dx, y_orig + dy, z_orig + dz)
    e_corr, n_corr, _ = latlon_to_utm(lat_corr, lon_corr, zona_utm=zona_utm)

    deltas = calcular_deltas_mm(n_corr, e_corr, alt_corr, n_o, e_o, alt_o)

    return {
        "lat": lat_corr,
        "lon": lon_corr,
        "alt": alt_corr,
        "e_corrigido": round(e_corr, 4),
        "n_corrigido": round(n_corr, 4),
        **deltas,
    }


def reverter_coordenada_bruta(
    e_orig: Optional[float],
    n_orig: Optional[float],
    alt_orig: Optional[float],
    zona_utm: int = FUSO_UTM_PADRAO,
    lat_fallback: Optional[float] = None,
    lon_fallback: Optional[float] = None,
) -> tuple[float, float, Optional[float]]:
    """
    Retroprojeta coordenadas originais UTM para geodésicas brutas (lat, lon, alt),
    usando fallback quando UTM original não estiver disponível.
    """
    if e_orig is not None and n_orig is not None:
        lat_bruta, lon_bruta = utm_to_latlon(float(e_orig), float(n_orig), zona_utm)
    elif lat_fallback is not None and lon_fallback is not None:
        lat_bruta, lon_bruta = float(lat_fallback), float(lon_fallback)
    else:
        lat_bruta, lon_bruta = 0.0, 0.0

    return lat_bruta, lon_bruta, alt_orig
