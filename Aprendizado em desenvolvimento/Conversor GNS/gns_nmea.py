"""Parser de sentenças NMEA embutidas em arquivos .GNS e triagem Base x Rover.

Complementa `gns_header.py` em Python puro (apenas biblioteca padrão),
projetado para reutilização direta no backend do GerenciGeo.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
from pathlib import Path
import re
from typing import Any, Iterable, Optional, Union

try:
    from .gns_header import GnsHeader, HEADER_SIZE, ler_header_gns, parse_header_gns
except ImportError:
    from gns_header import GnsHeader, HEADER_SIZE, ler_header_gns, parse_header_gns

NMEA_PATTERN = re.compile(
    rb"\$(?:GN|GP|GL|GA|GB|BD)[A-Z]{3}[^\r\n\*]{0,120}\*[0-9A-Fa-f]{2}"
)


def verificar_checksum_nmea(sentenca: bytes) -> bool:
    """Valida o checksum XOR hexadecimal (*XX) de uma sentença NMEA."""
    if not sentenca.startswith(b"$") or b"*" not in sentenca:
        return False
    try:
        corpo, cs_hex = sentenca[1:].split(b"*", 1)
        esperado = int(cs_hex[:2].decode("ascii"), 16)
    except (ValueError, UnicodeDecodeError):
        return False
    calc = 0
    for byte in corpo:
        calc ^= byte
    return calc == esperado


def _dm_para_graus(valor: str, hemisferio: str) -> Optional[float]:
    """Converte latitude (ddmm.mmmm) ou longitude (dddmm.mmmm) NMEA para graus."""
    if not valor or "." not in valor or hemisferio not in ("N", "S", "E", "W"):
        return None
    try:
        ponto = valor.index(".")
        if ponto < 2:
            return None
        graus = int(valor[: ponto - 2])
        minutos = float(valor[ponto - 2 :])
    except ValueError:
        return None
    dec = graus + minutos / 60.0
    if hemisferio in ("S", "W"):
        dec = -dec
    return dec


def _parse_zda(campos: list[str]) -> Optional[datetime]:
    """Extrai timestamp UTC de sentença $xxZDA."""
    if len(campos) < 5:
        return None
    hora_str, dia_s, mes_s, ano_s = campos[1], campos[2], campos[3], campos[4]
    if len(hora_str) < 6 or not (dia_s and mes_s and ano_s):
        return None
    try:
        hh = int(hora_str[0:2])
        mm = int(hora_str[2:4])
        ss_float = float(hora_str[4:])
        ss = int(ss_float)
        micro = int(round((ss_float - ss) * 1_000_000))
        if micro >= 1_000_000:
            micro = 999_999
        return datetime(
            int(ano_s),
            int(mes_s),
            int(dia_s),
            hh,
            mm,
            ss,
            micro,
            tzinfo=timezone.utc,
        )
    except ValueError:
        return None


@dataclass(frozen=True)
class _GgaAmostra:
    lat_deg: float
    lon_deg: float
    alt_msl: Optional[float]
    geoid_sep_m: Optional[float]
    fix_qualidade: int
    num_sats: int
    hdop: Optional[float]


def _parse_gga(campos: list[str]) -> Optional[_GgaAmostra]:
    """Extrai posição e métricas de qualidade de sentença $xxGGA."""
    if len(campos) < 10:
        return None
    lat = _dm_para_graus(campos[2], campos[3])
    lon = _dm_para_graus(campos[4], campos[5])
    if lat is None or lon is None:
        return None
    try:
        fix = int(campos[6]) if campos[6] else 0
        sats = int(campos[7]) if campos[7] else 0
        hdop = float(campos[8]) if campos[8] else None
        alt = float(campos[9]) if campos[9] else None
        geoid_sep = float(campos[11]) if len(campos) > 11 and campos[11] else None
    except ValueError:
        return None
    return _GgaAmostra(
        lat_deg=lat,
        lon_deg=lon,
        alt_msl=alt,
        geoid_sep_m=geoid_sep,
        fix_qualidade=fix,
        num_sats=sats,
        hdop=hdop,
    )


def latlon_para_utm22s(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Converte WGS84/SIRGAS2000 (graus) para UTM Zona 22S (metros)."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(-51.0)

    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)

    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    tan_lat = math.tan(lat)

    n = a / math.sqrt(1.0 - e2 * sin_lat * sin_lat)
    t = tan_lat * tan_lat
    c = ep2 * cos_lat * cos_lat
    a_coef = cos_lat * (lon - lon0)

    m = a * (
        (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0) * lat
        - (3.0 * e2 / 8.0 + 3.0 * e2**2 / 32.0 + 45.0 * e2**3 / 1024.0)
        * math.sin(2.0 * lat)
        + (15.0 * e2**2 / 256.0 + 45.0 * e2**3 / 1024.0) * math.sin(4.0 * lat)
        - (35.0 * e2**3 / 3072.0) * math.sin(6.0 * lat)
    )

    easting = 500000.0 + k0 * n * (
        a_coef
        + (1.0 - t + c) * a_coef**3 / 6.0
        + (5.0 - 18.0 * t + t**2 + 72.0 * c - 58.0 * ep2) * a_coef**5 / 120.0
    )
    northing = 10000000.0 + k0 * (
        m
        + n
        * tan_lat
        * (
            a_coef**2 / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c**2) * a_coef**4 / 24.0
            + (61.0 - 58.0 * t + t**2 + 600.0 * c - 330.0 * ep2)
            * a_coef**6
            / 720.0
        )
    )
    return round(easting, 3), round(northing, 3)


def distancia_haversine_m(
    lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float
) -> float:
    """Distância aproximada em metros na superfície esférica (triagem rápida)."""
    r = 6371000.0
    p1 = math.radians(lat1_deg)
    p2 = math.radians(lat2_deg)
    dp = math.radians(lat2_deg - lat1_deg)
    dl = math.radians(lon2_deg - lon1_deg)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


@dataclass(frozen=True)
class GnsNmeaResumo:
    """Estatísticas de tempo, satélites, falhas e posição extraídas do NMEA."""

    total_sentencas: int
    checksum_invalidos: int
    epocas_zda: int
    epocas_gga: int
    data_utc: Optional[str]
    inicio_utc: Optional[str]
    fim_utc: Optional[str]
    duracao_min: float
    gaps_count: int
    maior_gap_s: float
    sats_min: Optional[int]
    sats_med: Optional[float]
    sats_max: Optional[int]
    hdop_med: Optional[float]
    lat_med_deg: Optional[float]
    lon_med_deg: Optional[float]
    alt_med_m: Optional[float]
    utm_e: Optional[float]
    utm_n: Optional[float]
    geoid_sep_med_m: Optional[float] = None
    alt_elipsoidal_med_m: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def analisar_nmea_gns(
    dados: Union[bytes, bytearray, memoryview],
    *,
    nominal_s: float = 5.0,
    validar_checksum: bool = True,
) -> GnsNmeaResumo:
    """Varre o corpo de um arquivo .GNS e extrai métricas de tempo, qualidade e posição."""
    buf = bytes(dados)
    if len(buf) > HEADER_SIZE:
        buf = buf[HEADER_SIZE:]

    tempos_zda: list[datetime] = []
    amostras_gga: list[_GgaAmostra] = []
    total = 0
    invalidos = 0

    for match in NMEA_PATTERN.finditer(buf):
        sentenca = match.group(0)
        total += 1
        if validar_checksum and not verificar_checksum_nmea(sentenca):
            invalidos += 1
            continue

        corpo = sentenca[1:].split(b"*", 1)[0].decode("ascii", errors="replace")
        campos = corpo.split(",")
        tipo = campos[0][2:] if len(campos[0]) >= 5 else ""

        if tipo == "ZDA":
            dt = _parse_zda(campos)
            if dt is not None:
                tempos_zda.append(dt)
        elif tipo == "GGA":
            amostra = _parse_gga(campos)
            if amostra is not None:
                amostras_gga.append(amostra)

    inicio_dt = tempos_zda[0] if tempos_zda else None
    fim_dt = tempos_zda[-1] if tempos_zda else None
    duracao_min = (
        round((fim_dt - inicio_dt).total_seconds() / 60.0, 2)
        if inicio_dt and fim_dt and fim_dt >= inicio_dt
        else 0.0
    )

    gaps = 0
    maior_gap = 0.0
    limite_gap = (nominal_s if nominal_s > 0 else 5.0) + 1.5
    for i in range(1, len(tempos_zda)):
        dt_s = (tempos_zda[i] - tempos_zda[i - 1]).total_seconds()
        if dt_s > limite_gap or dt_s < 0:
            gaps += 1
            if dt_s > maior_gap:
                maior_gap = dt_s

    sats_lista = [a.num_sats for a in amostras_gga if a.num_sats > 0]
    hdops = [a.hdop for a in amostras_gga if a.hdop is not None and a.hdop > 0]
    validas_gga = [a for a in amostras_gga if a.fix_qualidade > 0]
    alts = [a.alt_msl for a in validas_gga if a.alt_msl is not None] or [
        a.alt_msl for a in amostras_gga if a.alt_msl is not None
    ]
    geoids = [a.geoid_sep_m for a in validas_gga if a.geoid_sep_m is not None] or [
        a.geoid_sep_m for a in amostras_gga if a.geoid_sep_m is not None
    ]

    lat_med = (
        round(sum(a.lat_deg for a in validas_gga) / len(validas_gga), 8)
        if validas_gga
        else None
    )
    lon_med = (
        round(sum(a.lon_deg for a in validas_gga) / len(validas_gga), 8)
        if validas_gga
        else None
    )
    alt_med = round(sum(alts) / len(alts), 3) if alts else None
    geoid_med = round(sum(geoids) / len(geoids), 3) if geoids else None
    alt_elip = (
        round(alt_med + geoid_med, 3)
        if alt_med is not None and geoid_med is not None
        else alt_med
    )

    utm_e, utm_n = (
        latlon_para_utm22s(lat_med, lon_med)
        if lat_med is not None and lon_med is not None
        else (None, None)
    )

    return GnsNmeaResumo(
        total_sentencas=total,
        checksum_invalidos=invalidos,
        epocas_zda=len(tempos_zda),
        epocas_gga=len(amostras_gga),
        data_utc=inicio_dt.date().isoformat() if inicio_dt else None,
        inicio_utc=inicio_dt.isoformat() if inicio_dt else None,
        fim_utc=fim_dt.isoformat() if fim_dt else None,
        duracao_min=duracao_min,
        gaps_count=gaps,
        maior_gap_s=round(maior_gap, 2),
        sats_min=min(sats_lista) if sats_lista else None,
        sats_med=round(sum(sats_lista) / len(sats_lista), 1) if sats_lista else None,
        sats_max=max(sats_lista) if sats_lista else None,
        hdop_med=round(sum(hdops) / len(hdops), 2) if hdops else None,
        lat_med_deg=lat_med,
        lon_med_deg=lon_med,
        alt_med_m=alt_med,
        utm_e=utm_e,
        utm_n=utm_n,
        geoid_sep_med_m=geoid_med,
        alt_elipsoidal_med_m=alt_elip,
    )


@dataclass(frozen=True)
class GnsTriagem:
    """Diagnóstico completo (header + NMEA) de um arquivo .GNS para triagem."""

    arquivo: str
    status: str
    header: GnsHeader
    nmea: GnsNmeaResumo

    def to_dict(self) -> dict[str, Any]:
        return {
            "arquivo": self.arquivo,
            "status": self.status,
            "header": self.header.to_dict(),
            "nmea": self.nmea.to_dict(),
        }


def analisar_arquivo_gns(caminho: Union[str, Path]) -> GnsTriagem:
    """Lê header + corpo NMEA de um arquivo .GNS e classifica sua integridade."""
    path = Path(caminho)
    raw = path.read_bytes()
    header = parse_header_gns(raw, tamanho_arquivo=len(raw))
    if header.vazio_apenas_header:
        nmea = analisar_nmea_gns(b"")
        status = "VAZIO_APENAS_HEADER"
    else:
        nominal = header.intervalo_s if header.intervalo_s > 0 else 5.0
        nmea = analisar_nmea_gns(raw, nominal_s=nominal)
        if nmea.epocas_zda == 0 and nmea.epocas_gga == 0:
            status = "SEM_NMEA"
        elif nmea.epocas_zda < 10:
            status = "MUITO_CURTO"
        else:
            status = "OK"

    return GnsTriagem(
        arquivo=str(path),
        status=status,
        header=header,
        nmea=nmea,
    )


def _obter_latlon(item: GnsTriagem) -> Optional[tuple[float, float]]:
    if item.nmea.lat_med_deg is not None and item.nmea.lon_med_deg is not None:
        return item.nmea.lat_med_deg, item.nmea.lon_med_deg
    if item.header.coordenadas_validas and item.header.latitude_deg is not None:
        return item.header.latitude_deg, item.header.longitude_deg  # type: ignore[return-value]
    return None


def _mesma_sessao_temporal(
    b_ini: datetime, b_fim: datetime, r_ini: datetime, r_fim: datetime
) -> bool:
    """Agrupa Base e Rover por sobreposição temporal real (suporta virada 00:00 UTC) ou mesmo dia UTC."""
    if b_ini <= r_fim and b_fim >= r_ini:
        return True
    return b_ini.date() == r_ini.date() or b_fim.date() == r_ini.date()


def cruzar_bases_e_rovers(
    bases: Iterable[GnsTriagem], rovers: Iterable[GnsTriagem]
) -> dict[str, Any]:
    """Cruza Bases x Rovers por janela UTC (com suporte a virada de dia), qualidade e distância."""
    bases_ok = [b for b in bases if b.status == "OK" and b.nmea.inicio_utc and b.nmea.fim_utc]
    rovers_ok = [r for r in rovers if r.status == "OK" and r.nmea.inicio_utc and r.nmea.fim_utc]

    ranking_bases: list[dict[str, Any]] = []
    for base in bases_ok:
        b_ini = datetime.fromisoformat(base.nmea.inicio_utc)  # type: ignore[arg-type]
        b_fim = datetime.fromisoformat(base.nmea.fim_utc)  # type: ignore[arg-type]
        rovers_dia = []
        for r in rovers_ok:
            r_ini = datetime.fromisoformat(r.nmea.inicio_utc)  # type: ignore[arg-type]
            r_fim = datetime.fromisoformat(r.nmea.fim_utc)  # type: ignore[arg-type]
            if _mesma_sessao_temporal(b_ini, b_fim, r_ini, r_fim):
                rovers_dia.append(r)

        cobertos: list[str] = []
        descobertos: list[str] = []
        distancias_m: list[float] = []
        b_coord = _obter_latlon(base)

        for rov in rovers_dia:
            r_ini = datetime.fromisoformat(rov.nmea.inicio_utc)  # type: ignore[arg-type]
            r_fim = datetime.fromisoformat(rov.nmea.fim_utc)  # type: ignore[arg-type]
            if b_ini <= r_ini and b_fim >= r_fim:
                cobertos.append(Path(rov.arquivo).name)
            else:
                descobertos.append(Path(rov.arquivo).name)
            r_coord = _obter_latlon(rov)
            if b_coord and r_coord:
                distancias_m.append(
                    distancia_haversine_m(b_coord[0], b_coord[1], r_coord[0], r_coord[1])
                )

        total_dia = len(rovers_dia)
        pct_cobertura = round((len(cobertos) / total_dia) * 100.0, 1) if total_dia else 0.0
        dist_med_m = round(sum(distancias_m) / len(distancias_m), 1) if distancias_m else None

        ranking_bases.append(
            {
                "base": Path(base.arquivo).name,
                "data_utc": base.nmea.data_utc,
                "inicio_utc": base.nmea.inicio_utc,
                "fim_utc": base.nmea.fim_utc,
                "duracao_min": base.nmea.duracao_min,
                "gaps": base.nmea.gaps_count,
                "sats_med": base.nmea.sats_med,
                "hdop_med": base.nmea.hdop_med,
                "rovers_no_dia": total_dia,
                "rovers_cobertos": len(cobertos),
                "pct_cobertura": pct_cobertura,
                "rovers_descobertos": descobertos,
                "distancia_media_m": dist_med_m,
            }
        )

    ranking_bases.sort(
        key=lambda x: (
            x["data_utc"] or "",
            -x["pct_cobertura"],
            x["gaps"],
            -x["duracao_min"],
            -(x["sats_med"] or 0.0),
            x["hdop_med"] or 99.0,
            x["distancia_media_m"] or 1e9,
        )
    )

    pareamento_rovers: list[dict[str, Any]] = []
    for rov in rovers_ok:
        r_ini = datetime.fromisoformat(rov.nmea.inicio_utc)  # type: ignore[arg-type]
        r_fim = datetime.fromisoformat(rov.nmea.fim_utc)  # type: ignore[arg-type]
        r_coord = _obter_latlon(rov)

        candidatas = []
        for base in bases_ok:
            b_ini = datetime.fromisoformat(base.nmea.inicio_utc)  # type: ignore[arg-type]
            b_fim = datetime.fromisoformat(base.nmea.fim_utc)  # type: ignore[arg-type]
            if not _mesma_sessao_temporal(b_ini, b_fim, r_ini, r_fim):
                continue
            cobre_100 = b_ini <= r_ini and b_fim >= r_fim
            b_coord = _obter_latlon(base)
            dist_m = (
                round(distancia_haversine_m(b_coord[0], b_coord[1], r_coord[0], r_coord[1]), 1)
                if b_coord and r_coord
                else None
            )
            candidatas.append(
                {
                    "base": Path(base.arquivo).name,
                    "cobre_100": cobre_100,
                    "gaps": base.nmea.gaps_count,
                    "duracao_min": base.nmea.duracao_min,
                    "distancia_m": dist_m,
                }
            )

        candidatas.sort(
            key=lambda c: (
                not c["cobre_100"],
                c["gaps"],
                -c["duracao_min"],
                c["distancia_m"] if c["distancia_m"] is not None else 1e9,
            )
        )
        pareamento_rovers.append(
            {
                "rover": Path(rov.arquivo).name,
                "data_utc": rov.nmea.data_utc,
                "inicio_utc": rov.nmea.inicio_utc,
                "fim_utc": rov.nmea.fim_utc,
                "duracao_min": rov.nmea.duracao_min,
                "melhor_base": candidatas[0] if candidatas else None,
            }
        )

    return {
        "ranking_bases": ranking_bases,
        "pareamento_rovers": pareamento_rovers,
    }


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Uso: python gns_nmea.py <pasta_ou_arquivo.GNS> [<pasta_rovers>]")
        sys.exit(1)

    p1 = Path(sys.argv[1])
    if len(sys.argv) >= 3:
        p2 = Path(sys.argv[2])
        bases = [analisar_arquivo_gns(a) for a in sorted(p1.glob("*.GNS"))]
        rovers = [analisar_arquivo_gns(a) for a in sorted(p2.glob("*.GNS"))]
        print(json.dumps(cruzar_bases_e_rovers(bases, rovers), ensure_ascii=False, indent=2))
    elif p1.is_dir():
        res = [analisar_arquivo_gns(a).to_dict() for a in sorted(p1.rglob("*.GNS"))]
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(analisar_arquivo_gns(p1).to_dict(), ensure_ascii=False, indent=2))
