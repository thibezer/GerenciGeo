"""Projeções UTM SIRGAS 2000, transformações ECEF 3D (GRS80) e strings WKT oficiais."""

import math
from typing import Optional

from services.geodesia.constantes import (
    EPSG_SIRGAS2000_GEO,
    FUSO_UTM_PADRAO,
    GRS80_A,
    GRS80_F,
)
from utils.transformer_cache import get_transformer


def calcular_zona_utm_segura(lon) -> int:
    """
    Calcula dinamicamente a zona UTM a partir da longitude com fallback seguro para o fuso padrão (22).
    """
    if lon is None:
        return FUSO_UTM_PADRAO
    try:
        lon_f = float(lon)
        if -180.0 <= lon_f <= 180.0:
            return int((lon_f + 180) / 6) + 1
        return FUSO_UTM_PADRAO
    except (ValueError, TypeError):
        return FUSO_UTM_PADRAO


def epsg_utm_sirgas2000(zona: int, hemisferio: str = "S") -> str:
    """
    Retorna o código EPSG SIRGAS 2000 UTM correspondente à zona e hemisfério.
    Sul: 31960 + zona (ex: 22S -> epsg:31982).
    Norte: 31954 + zona (ex: 20N -> epsg:31974).
    """
    hemi = (hemisferio or "S").strip().upper()
    base = 31954 if hemi.startswith("N") else 31960
    return f"epsg:{base + int(zona)}"


def latlon_to_utm(
    lat: float,
    lon: float,
    zona_utm: Optional[int] = None,
    hemisferio: str = "S",
) -> tuple[float, float, int]:
    """
    Converte coordenadas Latitude/Longitude (SIRGAS 2000) para UTM (easting, northing, zona).
    """
    lat_f = float(lat)
    lon_f = float(lon)
    zona = int(zona_utm) if zona_utm is not None else calcular_zona_utm_segura(lon_f)
    transformer = get_transformer(
        EPSG_SIRGAS2000_GEO,
        epsg_utm_sirgas2000(zona, hemisferio),
        always_xy=True,
    )
    easting, northing = transformer.transform(lon_f, lat_f)
    return float(easting), float(northing), zona


def latlon_to_utm22s(lat, lon) -> tuple[float, float]:
    """
    Converte coordenadas Latitude/Longitude (SIRGAS 2000) para UTM Zona 22S (EPSG:31982).
    """
    easting, northing, _ = latlon_to_utm(lat, lon, zona_utm=FUSO_UTM_PADRAO, hemisferio="S")
    return easting, northing


def utm_to_latlon(
    easting: float,
    northing: float,
    zona_utm: int = FUSO_UTM_PADRAO,
    hemisferio: str = "S",
) -> tuple[float, float]:
    """
    Converte coordenadas UTM SIRGAS 2000 (easting, northing) para Latitude/Longitude (lat, lon).
    """
    transformer = get_transformer(
        epsg_utm_sirgas2000(zona_utm, hemisferio),
        EPSG_SIRGAS2000_GEO,
        always_xy=True,
    )
    lon, lat = transformer.transform(float(easting), float(northing))
    return float(lat), float(lon)


def geodesic_to_ecef(lat: float, lon: float, alt: float = 0.0) -> tuple[float, float, float]:
    """
    Converte coordenadas geodésicas (Latitude/Longitude em graus decimais, Altitude em metros)
    para cartesianas ECEF (X, Y, Z em metros) usando o elipsoide GRS80 (SIRGAS 2000).
    """
    a = GRS80_A
    f = GRS80_F
    e2 = 2 * f - f ** 2

    lat_r = math.radians(lat)
    lon_r = math.radians(lon)

    sin_lat = math.sin(lat_r)
    cos_lat = math.cos(lat_r)

    n_val = a / math.sqrt(1.0 - e2 * sin_lat ** 2)

    x = (n_val + alt) * cos_lat * math.cos(lon_r)
    y = (n_val + alt) * cos_lat * math.sin(lon_r)
    z = (n_val * (1.0 - e2) + alt) * sin_lat

    return x, y, z


def ecef_to_geodesic(x: float, y: float, z: float) -> tuple[float, float, float]:
    """
    Converte coordenadas cartesianas ECEF (X, Y, Z em metros) para geodésicas
    (Latitude/Longitude em graus decimais, Altitude em metros) usando o elipsoide GRS80 (Algoritmo de Bowring).
    """
    a = GRS80_A
    f = GRS80_F
    e2 = 2 * f - f ** 2

    b = a * (1.0 - f)
    e_prime2 = (a ** 2 - b ** 2) / (b ** 2)

    p = math.sqrt(x ** 2 + y ** 2)

    if p < 1e-10:
        lat = 90.0 if z > 0 else -90.0
        lon = 0.0
        alt = abs(z) - b
        return lat, lon, alt

    theta = math.atan2(z * a, p * b)

    lat_r = math.atan2(
        z + e_prime2 * b * (math.sin(theta) ** 3),
        p - e2 * a * (math.cos(theta) ** 3),
    )

    lon_r = math.atan2(y, x)

    sin_lat = math.sin(lat_r)
    n_val = a / math.sqrt(1.0 - e2 * sin_lat ** 2)

    alt = p / math.cos(lat_r) - n_val

    lat = math.degrees(lat_r)
    lon = math.degrees(lon_r)

    return lat, lon, alt


def obter_wkt_epsg_sirgas2000_south(zona: int = FUSO_UTM_PADRAO) -> str:
    """Retorna a string WKT oficial da EPSG UTM correspondente no Hemisfério Sul (ex: EPSG:31982)."""
    epsg = 31960 + int(zona)
    central_meridian = 6 * int(zona) - 183
    return (
        f'PROJCS["SIRGAS 2000 / UTM zone {int(zona)}S",GEOGCS["SIRGAS 2000",'
        'DATUM["Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",'
        'SPHEROID["GRS 1980",6378137,298.257222101],TOWGS84[0,0,0,0,0,0,0]],'
        'PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],'
        'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4674"]],'
        'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],'
        f'PARAMETER["central_meridian",{central_meridian}],PARAMETER["scale_factor",0.9996],'
        'PARAMETER["false_easting",500000],PARAMETER["false_northing",10000000],'
        f'UNIT["metre",1,AUTHORITY["EPSG","9001"]],AXIS["Easting",EAST],AXIS["Northing",NORTH],'
        f'AUTHORITY["EPSG","{epsg}"]]'
    )
