"""Decodificador nativo dos blocos binários de observação (.GNS -> Python / RINEX 2.11 e 3.04).

Formato interno identificado no Hi-Target V60 (ZHD / Trimble RT17):
- Stream encapsulado em frames `0x02 <status> <pkt_type> <len> <payload> <cs> 0x03`,
  onde `<cs> = sum(status..payload) & 0xFF`.
- Pacotes `pkt_type = 0x57`, `rec_type = 0x06`: observações GNSS paginadas por época.
- Pacotes `pkt_type = 0x55`: efemérides/almanaque (`0x01` GPS, `0x09` GLONASS,
  `0x0B` Galileo, `0x15` BeiDou, `0x03/0x0D` ionosfera/UTC, `0x17` SBAS).

Projetado em Python puro (biblioteca padrão) para integração direta ao GerenciGeo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import re
import struct
from typing import Any, Iterator, Optional, Union

try:
    from .gns_header import HEADER_SIZE, GnsHeader, parse_header_gns
    from .gns_nmea import GnsNmeaResumo, analisar_nmea_gns
except ImportError:
    from gns_header import HEADER_SIZE, GnsHeader, parse_header_gns
    from gns_nmea import GnsNmeaResumo, analisar_nmea_gns

GPS_EPOCH_ZERO = datetime(1980, 1, 6, 0, 0, 0, tzinfo=timezone.utc)
LEAP_SECONDS_ATUAL = 18

CONSTELACOES = {
    0x00: "G",  # GPS
    0x01: "S",  # SBAS
    0x02: "R",  # GLONASS
    0x03: "E",  # Galileo
    0x0A: "C",  # BeiDou
}

# Mapeamento (constelacao, banda, codigo) -> base do código RINEX 3 (2 caracteres, ex: '1C' -> C1C/L1C/D1C/S1C)
_MAPA_SINAL_RINEX3: dict[tuple[str, int, int], str] = {
    ("G", 0, 0): "1C",
    ("G", 0, 1): "1P",
    ("G", 1, 2): "2L",
    ("G", 1, 5): "2W",
    ("G", 2, 0): "5Q",
    ("R", 0, 0): "1C",
    ("R", 0, 1): "1P",
    ("R", 1, 0): "2C",
    ("R", 1, 1): "2P",
    ("E", 0, 0): "1C",
    ("E", 2, 11): "5Q",
    ("E", 3, 11): "7Q",
    ("E", 4, 14): "8Q",
    ("C", 0, 0): "2I",
    ("C", 3, 28): "7I",
    ("S", 0, 0): "1C",
}

_RE_MARCA_SV = re.compile(rb"[\x40\x42]\x00\x00\x00")


@dataclass(frozen=True)
class FrameRt17:
    """Frame binário válido delimitado por STX (0x02) e ETX (0x03)."""

    status: int
    pkt_type: int
    payload: bytes


@dataclass(frozen=True)
class SinalObs:
    """Medição individual de um sinal/frequência de um satélite."""

    indice: int
    banda: int
    codigo: int
    pseudorange_m: Optional[float]
    fase_ciclos: Optional[float]
    snr_dbhz: Optional[float]
    doppler_hz: Optional[float]
    flags: int


@dataclass(frozen=True)
class SateliteObs:
    """Observações de um satélite em uma época."""

    constelacao: str
    prn: int
    sat_id: str
    canal: int
    elevacao_deg: int
    azimute_deg: int
    sinais: tuple[SinalObs, ...]


@dataclass(frozen=True)
class EpocaObs:
    """Época GNSS completa decodificada dos pacotes 0x57 (rec_type 0x06)."""

    gps_week: int
    tow_ms: int
    timestamp_gps: datetime
    clock_bias_raw: int
    satelites: tuple[SateliteObs, ...]


def gps_week_tow_para_datetime(gps_week: int, tow_ms: int) -> datetime:
    """Converte (GPS Week, Time-of-Week em ms) para datetime em GPS Time."""
    return GPS_EPOCH_ZERO + timedelta(weeks=gps_week, milliseconds=tow_ms)


def latlon_alt_para_ecef(lat_deg: float, lon_deg: float, alt_m: float) -> tuple[float, float, float]:
    """Converte coordenadas geodésicas WGS84/SIRGAS2000 para XYZ geocêntrico (ECEF)."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = f * (2.0 - f)
    lat = math.radians(lat_deg)
    lon = math.radians(lon_deg)
    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    n = a / math.sqrt(1.0 - e2 * sin_lat * sin_lat)
    x = (n + alt_m) * cos_lat * math.cos(lon)
    y = (n + alt_m) * cos_lat * math.sin(lon)
    z = (n * (1.0 - e2) + alt_m) * sin_lat
    return x, y, z


def iterar_frames_rt17(dados: Union[bytes, bytearray, memoryview]) -> Iterator[FrameRt17]:
    """Varre o corpo de um arquivo .GNS e emite todos os frames RT17 com checksum válido."""
    buf = memoryview(dados)
    pos = HEADER_SIZE if len(buf) >= HEADER_SIZE and bytes(buf[:3]) == b"ZHD" else 0
    n = len(buf)

    while pos < n:
        if buf[pos] == 0x02 and pos + 4 <= n:
            status = buf[pos + 1]
            pkt_type = buf[pos + 2]
            plen = buf[pos + 3]
            fim = pos + 4 + plen + 2
            if fim <= n and buf[fim - 1] == 0x03:
                if (sum(buf[pos + 1 : pos + 4 + plen]) & 0xFF) == buf[fim - 2]:
                    yield FrameRt17(
                        status=status,
                        pkt_type=pkt_type,
                        payload=bytes(buf[pos + 4 : pos + 4 + plen]),
                    )
                    pos = fim
                    continue
        pos += 1


def _remontar_epocas_brutas(frames: Iterator[FrameRt17]) -> Iterator[bytes]:
    """Agrupa páginas (1..N) dos pacotes 0x57 rec_type=0x06 em épocas completas."""
    atual: Optional[bytearray] = None
    seq_esperada: Optional[int] = None
    pag_esperada = 1
    total_paginas = 0

    for frame in frames:
        if frame.pkt_type != 0x57 or len(frame.payload) < 4:
            continue
        pl = frame.payload
        if pl[0] != 0x06:
            continue
        page_idx = (pl[1] >> 4) & 0x0F
        page_tot = pl[1] & 0x0F
        seq = pl[2]

        if page_idx == 1:
            if atual is not None and pag_esperada > total_paginas > 0:
                yield bytes(atual)
            atual = bytearray(pl[4:])
            seq_esperada = seq
            total_paginas = page_tot
            pag_esperada = 2
            if total_paginas == 1:
                yield bytes(atual)
                atual = None
        elif (
            atual is not None
            and seq == seq_esperada
            and page_tot == total_paginas
            and page_idx == pag_esperada
        ):
            atual.extend(pl[4:])
            pag_esperada += 1
            if pag_esperada > total_paginas:
                yield bytes(atual)
                atual = None

    if atual is not None and pag_esperada > total_paginas > 0:
        yield bytes(atual)


def _int24_be(buf: bytes, off: int) -> int:
    return int.from_bytes(buf[off : off + 3], "big", signed=True)


def _int48_be(buf: bytes, off: int) -> int:
    return int.from_bytes(buf[off : off + 6], "big", signed=True)


def _parse_epoca_binaria(ep: bytes) -> Optional[EpocaObs]:
    """Decodifica uma época remontada (header variável + N satélites TLV)."""
    if len(ep) < 24:
        return None
    week, tow_ms = struct.unpack_from(">HI", ep, 1)
    if week == 0 or tow_ms > 604_800_000:
        return None

    clock_bias_raw = _int24_be(ep, 7)
    num_sv = ep[10]

    # Inicia busca a partir do byte 14 para evitar falso match em clock_bias_raw.
    match = _RE_MARCA_SV.search(ep, 14)
    if not match or match.start() < 7:
        return None
    off = match.start() - 7

    satelites: list[SateliteObs] = []
    for _ in range(num_sv):
        if off + 13 > len(ep) or ep[off] != 0x0C:
            return None

        prn = ep[off + 1]
        const_code = ep[off + 2]
        const = CONSTELACOES.get(const_code, f"U{const_code:02X}")
        canal = struct.unpack_from("b", ep, off + 3)[0]
        nsig = ep[off + 4]
        elev = ep[off + 5]
        azimute = ep[off + 6] * 2
        len_sig1 = ep[off + 12]

        if off + 12 + len_sig1 > len(ep) or len_sig1 < 17:
            return None

        s1 = struct.unpack_from(">H", ep, off + 15)[0] / 10.0
        c1_raw = struct.unpack_from(">I", ep, off + 17)[0] / 128.0
        # Satélites SBAS/GEO (~39.800 km) sofrem wrap no uint32/128 (range 33.554.432 m).
        c1 = c1_raw * 2.0 if const == "S" and ep[off + 7] == 0x40 else c1_raw
        l1 = -_int48_be(ep, off + 21) / 32768.0
        flags1 = ep[off + 28]
        # Doppler segue a mesma convenção de sinal da taxa da fase portadora (-dL/dt -> sinal invertido do int24).
        dop1 = -_int24_be(ep, off + 29) / 256.0 if (flags1 & 0x04) and len_sig1 >= 20 else None

        sinais: list[SinalObs] = [
            SinalObs(
                indice=1,
                banda=0,
                codigo=0,
                pseudorange_m=c1,
                fase_ciclos=l1 if l1 != 0.0 else None,
                snr_dbhz=s1 if s1 > 0.0 else None,
                doppler_hz=dop1,
                flags=flags1,
            )
        ]

        off += 12 + len_sig1
        for k in range(nsig - 1):
            if off + 15 > len(ep):
                return None
            len_k = ep[off]
            if off + len_k > len(ep) or len_k < 15:
                return None
            band = ep[off + 1]
            code = ep[off + 2]
            sk = struct.unpack_from(">H", ep, off + 3)[0] / 10.0
            dp = struct.unpack_from(">h", ep, off + 5)[0] / 256.0
            lk = -_int48_be(ep, off + 7) / 32768.0
            flagsk = ep[off + 14]
            dopk = -_int24_be(ep, off + 15) / 256.0 if (flagsk & 0x04) and len_k >= 18 else None
            sinais.append(
                SinalObs(
                    indice=k + 2,
                    banda=band,
                    codigo=code,
                    pseudorange_m=c1 + dp,
                    fase_ciclos=lk if lk != 0.0 else None,
                    snr_dbhz=sk if sk > 0.0 else None,
                    doppler_hz=dopk,
                    flags=flagsk,
                )
            )
            off += len_k

        satelites.append(
            SateliteObs(
                constelacao=const,
                prn=prn,
                sat_id=f"{const}{prn:02d}",
                canal=canal,
                elevacao_deg=elev,
                azimute_deg=azimute,
                sinais=tuple(sinais),
            )
        )

    if off != len(ep):
        return None

    return EpocaObs(
        gps_week=week,
        tow_ms=tow_ms,
        timestamp_gps=gps_week_tow_para_datetime(week, tow_ms),
        clock_bias_raw=clock_bias_raw,
        satelites=tuple(satelites),
    )


@dataclass(frozen=True)
class GnsObservacoes:
    """Resultado completo da decodificação de observações de um arquivo .GNS."""

    header: GnsHeader
    epocas: tuple[EpocaObs, ...]
    constelacoes_presentes: tuple[str, ...]
    tem_doppler: bool
    intervalo_real_s: Optional[float]
    leap_seconds: int = LEAP_SECONDS_ATUAL

    def resumo_dict(self) -> dict[str, Any]:
        return {
            "header": self.header.to_dict(),
            "total_epocas": len(self.epocas),
            "inicio_gps": self.epocas[0].timestamp_gps.isoformat() if self.epocas else None,
            "fim_gps": self.epocas[-1].timestamp_gps.isoformat() if self.epocas else None,
            "constelacoes_presentes": list(self.constelacoes_presentes),
            "tem_doppler": self.tem_doppler,
            "intervalo_real_s": self.intervalo_real_s,
            "leap_seconds": self.leap_seconds,
            "satelites_ultima_epoca": (
                len(self.epocas[-1].satelites) if self.epocas else 0
            ),
        }


def decodificar_observacoes_gns(fonte: Union[str, Path, bytes, bytearray]) -> GnsObservacoes:
    """Decodifica header + todas as épocas binárias de observação de um .GNS."""
    if isinstance(fonte, (bytes, bytearray)):
        raw = bytes(fonte)
    else:
        raw = Path(fonte).read_bytes()

    header = parse_header_gns(raw, tamanho_arquivo=len(raw))
    epocas: list[EpocaObs] = []
    consts: set[str] = set()
    tem_doppler = False
    leap_seconds = LEAP_SECONDS_ATUAL

    def _frames_com_leap() -> Iterator[FrameRt17]:
        nonlocal leap_seconds
        achou_leap = False
        for fr in iterar_frames_rt17(raw):
            if (
                not achou_leap
                and fr.pkt_type == 0x55
                and len(fr.payload) >= 114
                and fr.payload[0] == 0x03
            ):
                d11 = struct.unpack_from(">d", fr.payload, 2 + 11 * 8)[0]
                if 10 <= d11 <= 50:
                    leap_seconds = int(round(d11))
                achou_leap = True
            yield fr

    for ep_bytes in _remontar_epocas_brutas(_frames_com_leap()):
        ep = _parse_epoca_binaria(ep_bytes)
        if ep is None:
            continue
        epocas.append(ep)
        for sv in ep.satelites:
            consts.add(sv.constelacao)
            if sv.sinais and sv.sinais[0].doppler_hz is not None:
                tem_doppler = True

    intervalo_real = None
    if len(epocas) >= 2:
        deltas = [
            round((epocas[i].tow_ms - epocas[i - 1].tow_ms) / 1000.0, 3)
            for i in range(1, min(len(epocas), 20))
            if epocas[i].tow_ms > epocas[i - 1].tow_ms
        ]
        if deltas:
            deltas.sort()
            intervalo_real = deltas[len(deltas) // 2]

    return GnsObservacoes(
        header=header,
        epocas=tuple(epocas),
        constelacoes_presentes=tuple(sorted(consts)),
        tem_doppler=tem_doppler,
        intervalo_real_s=intervalo_real,
        leap_seconds=leap_seconds,
    )


def _arredondar_epoca_rinex(dt: datetime) -> tuple[datetime, float]:
    """Arredonda o timestamp para 1e-7 s com carry seguro (nunca gera 60.0000000)."""
    total_us = dt.microsecond
    sec_rounded = round(dt.second + total_us / 1_000_000.0, 7)
    if sec_rounded >= 60.0:
        dt_adj = dt.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return dt_adj, 0.0
    return dt, sec_rounded


def _fmt_obs(val: Optional[float]) -> str:
    """Formata um valor RINEX em campo de 16 caracteres (F14.3 + LLI + SSI)."""
    if val is None or not math.isfinite(val) or abs(val) >= 1e9:
        return " " * 16
    return f"{val:14.3f}  "


def _resolver_contexto_exportacao(
    caminho_gns: Union[str, Path],
    altura_antena_m: Optional[float],
    incluir_constelacoes: tuple[str, ...],
    intervalo_s: Optional[float],
    dados: Optional[GnsObservacoes],
    nmea_resumo: Optional[GnsNmeaResumo],
) -> tuple[GnsObservacoes, list[EpocaObs], tuple[float, float, float], float, float]:
    """Prepara épocas filtradas, posição elipsoidal ECEF, altura de antena e intervalo."""
    src = Path(caminho_gns)
    raw: Optional[bytes] = None
    if dados is None:
        raw = src.read_bytes()
        dados = decodificar_observacoes_gns(raw)
    if not dados.epocas:
        raise ValueError(f"Nenhuma época binária decodificada em {src.name}.")

    epocas_filtradas = list(dados.epocas)
    if intervalo_s and intervalo_s > 0:
        step_ms = int(round(intervalo_s * 1000))
        if step_ms > 0:
            sub = [ep for ep in epocas_filtradas if ep.tow_ms % step_ms == 0]
            if sub:
                epocas_filtradas = sub

    # Filtra épocas que possuem ao menos 1 satélite nas constelações selecionadas antes de gerar header.
    epocas_ativas = [
        ep for ep in epocas_filtradas if any(sv.constelacao in incluir_constelacoes for sv in ep.satelites)
    ]
    if not epocas_ativas:
        raise ValueError(f"Nenhuma época com constelações {incluir_constelacoes} em {src.name}.")

    if nmea_resumo is None:
        if raw is None:
            raw = src.read_bytes()
        nmea_resumo = analisar_nmea_gns(raw)

    if nmea_resumo.lat_med_deg is not None and nmea_resumo.lon_med_deg is not None:
        lat = nmea_resumo.lat_med_deg
        lon = nmea_resumo.lon_med_deg
        alt = (
            nmea_resumo.alt_elipsoidal_med_m
            if nmea_resumo.alt_elipsoidal_med_m is not None
            else (nmea_resumo.alt_med_m or 0.0)
        )
        xyz_ecef = latlon_alt_para_ecef(lat, lon, alt)
    elif dados.header.coordenadas_validas and dados.header.latitude_deg is not None:
        lat = dados.header.latitude_deg
        lon = dados.header.longitude_deg or 0.0
        alt = dados.header.altitude_m or 0.0
        xyz_ecef = latlon_alt_para_ecef(lat, lon, alt)
    else:
        xyz_ecef = (0.0, 0.0, 0.0)

    ant_h = (
        float(altura_antena_m)
        if altura_antena_m is not None
        else (
            dados.header.altura_antena_estimada_m
            if dados.header.altura_antena_estimada_m is not None
            else 0.0
        )
    )
    iv_out = intervalo_s or dados.intervalo_real_s or dados.header.intervalo_s or 5.0
    return dados, epocas_ativas, xyz_ecef, ant_h, iv_out


def exportar_rinex_211(
    caminho_gns: Union[str, Path],
    destino_obs: Union[str, Path],
    *,
    marker_name: Optional[str] = None,
    altura_antena_m: Optional[float] = None,
    incluir_constelacoes: tuple[str, ...] = ("G", "R"),
    intervalo_s: Optional[float] = None,
    dados: Optional[GnsObservacoes] = None,
    nmea_resumo: Optional[GnsNmeaResumo] = None,
) -> Path:
    """Gera arquivo RINEX 2.11 Observation (.YYo) nativo a partir de um .GNS."""
    src = Path(caminho_gns)
    dados, epocas_ativas, (x_ecef, y_ecef, z_ecef), ant_h, iv_out = _resolver_contexto_exportacao(
        src, altura_antena_m, incluir_constelacoes, intervalo_s, dados, nmea_resumo
    )

    marker = (marker_name or src.stem)[:60]
    serial = (dados.header.serial or "")[:20]
    rec_type = (dados.header.submodelo or "V60")[:20]
    ant_type = (dados.header.modelo_curto or "HITV60")[:20]
    agora = datetime.now(timezone.utc).strftime("%Y%m%d %H%M%S UTC")
    t0, sec0 = _arredondar_epoca_rinex(epocas_ativas[0].timestamp_gps)
    t_last, sec_last = _arredondar_epoca_rinex(epocas_ativas[-1].timestamp_gps)

    incluir_doppler = dados.tem_doppler
    obs_types = ["C1", "P1", "P2", "L1", "L2", "S1", "S2"]
    if incluir_doppler:
        obs_types.extend(["D1", "D2"])

    linhas: list[str] = [
        f"{'2.11':>9s}{'':11s}{'OBSERVATION DATA':<20s}{'M (MIXED)':<20s}RINEX VERSION / TYPE",
        f"{'GerenciGeo':<20s}{'HITARGET':<20s}{agora:<20s}PGM / RUN BY / DATE ",
        f"{marker:<60s}MARKER NAME         ",
        f"{'':<60s}MARKER NUMBER       ",
        f"{'GerenciGeo':<20s}{'HITARGET':<40s}OBSERVER / AGENCY   ",
        f"{serial:<20s}{rec_type:<20s}{'':<20s}REC # / TYPE / VERS ",
        f"{'':<20s}{ant_type:<40s}ANT # / TYPE        ",
        f"{x_ecef:14.4f}{y_ecef:14.4f}{z_ecef:14.4f}{'':<18s}APPROX POSITION XYZ ",
        f"{ant_h:14.4f}{0.0:14.4f}{0.0:14.4f}{'':<18s}ANTENNA: DELTA H/E/N",
        f"{1:6d}{1:6d}{0:6d}{'':<42s}WAVELENGTH FACT L1/2",
    ]
    obs_str = "".join(f"{t:>6s}" for t in obs_types)
    linhas.append(f"{len(obs_types):6d}{obs_str:<54s}# / TYPES OF OBSERV ")
    linhas.extend(
        [
            f"{iv_out:10.3f}{'':<50s}INTERVAL            ",
            f"  {t0.year:4d}    {t0.month:2d}    {t0.day:2d}    {t0.hour:2d}    {t0.minute:2d}{sec0:13.7f}     {'GPS':<12s}TIME OF FIRST OBS   ",
            f"  {t_last.year:4d}    {t_last.month:2d}    {t_last.day:2d}    {t_last.hour:2d}    {t_last.minute:2d}{sec_last:13.7f}     {'GPS':<12s}TIME OF LAST OBS    ",
            f"{0:6d}{'':<54s}RCV CLOCK OFFS APPL ",
            f"{dados.leap_seconds:6d}{'':<54s}LEAP SECONDS        ",
            f"{'':<60s}END OF HEADER       ",
        ]
    )

    for ep in epocas_ativas:
        svs = [sv for sv in ep.satelites if sv.constelacao in incluir_constelacoes]
        if not svs:
            continue
        dt, sec_f = _arredondar_epoca_rinex(ep.timestamp_gps)
        sat_ids = [sv.sat_id for sv in svs]
        primeiro_bloco = "".join(sat_ids[:12])
        linhas.append(
            f" {dt.year % 100:02d} {dt.month:2d} {dt.day:2d} {dt.hour:2d} {dt.minute:2d}{sec_f:11.7f}  0{len(svs):3d}{primeiro_bloco}"
        )
        for i in range(12, len(sat_ids), 12):
            linhas.append(f"{'':32s}{''.join(sat_ids[i:i+12])}")

        for sv in svs:
            sig1 = sv.sinais[0]
            c1 = sig1.pseudorange_m
            l1 = sig1.fase_ciclos
            s1 = sig1.snr_dbhz
            d1 = sig1.doppler_hz

            p1 = p2 = l2 = s2 = d2 = None
            for sub in sv.sinais[1:]:
                if sv.constelacao == "G":
                    if sub.banda == 0 and sub.codigo == 1:
                        p1 = sub.pseudorange_m
                    elif sub.banda == 1 and sub.codigo == 5:
                        p2, l2, s2, d2 = sub.pseudorange_m, sub.fase_ciclos, sub.snr_dbhz, sub.doppler_hz
                    elif sub.banda == 1 and sub.codigo == 2 and p2 is None and l2 is None:
                        p2, l2, s2, d2 = sub.pseudorange_m, sub.fase_ciclos, sub.snr_dbhz, sub.doppler_hz
                elif sv.constelacao == "R":
                    if sub.banda == 0 and sub.codigo == 1:
                        p1 = sub.pseudorange_m
                    elif sub.banda == 1 and sub.codigo == 1:
                        # P2 tem prioridade sobre C2C quando ambos estão presentes.
                        p2, l2, s2, d2 = sub.pseudorange_m, sub.fase_ciclos, sub.snr_dbhz, sub.doppler_hz
                    elif sub.banda == 1 and sub.codigo == 0 and l2 is None:
                        # GLONASS L2 C/A (codigo=0): emite fase/SNR/Doppler sem preencher P2.
                        l2, s2, d2 = sub.fase_ciclos, sub.snr_dbhz, sub.doppler_hz

            valores = [c1, p1, p2, l1, l2, s1, s2]
            if incluir_doppler:
                valores.extend([d1, d2])

            for i in range(0, len(valores), 5):
                linhas.append("".join(_fmt_obs(v) for v in valores[i : i + 5]))

    out = Path(destino_obs)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(linhas) + "\n", encoding="ascii")
    return out


def exportar_rinex_304(
    caminho_gns: Union[str, Path],
    destino_obs: Union[str, Path],
    *,
    marker_name: Optional[str] = None,
    altura_antena_m: Optional[float] = None,
    incluir_constelacoes: tuple[str, ...] = ("G", "R", "E", "C"),
    intervalo_s: Optional[float] = None,
    dados: Optional[GnsObservacoes] = None,
    nmea_resumo: Optional[GnsNmeaResumo] = None,
) -> Path:
    """Gera arquivo RINEX 3.04 Observation (.YYo/.rnx) multi-constelação (G/R/E/C)."""
    src = Path(caminho_gns)
    dados, epocas_ativas, (x_ecef, y_ecef, z_ecef), ant_h, iv_out = _resolver_contexto_exportacao(
        src, altura_antena_m, incluir_constelacoes, intervalo_s, dados, nmea_resumo
    )

    # Descobre todas as bases de sinal presentes por constelação na ordem de aparição.
    bases_por_const: dict[str, list[str]] = {}
    for ep in epocas_ativas:
        for sv in ep.satelites:
            if sv.constelacao not in incluir_constelacoes:
                continue
            lista = bases_por_const.setdefault(sv.constelacao, [])
            for sig in sv.sinais:
                base_code = _MAPA_SINAL_RINEX3.get((sv.constelacao, sig.banda, sig.codigo))
                if base_code and base_code not in lista:
                    lista.append(base_code)

    obs_por_const: dict[str, list[str]] = {}
    incluir_doppler = dados.tem_doppler
    for const in ("G", "R", "E", "C", "S"):
        if const not in bases_por_const:
            continue
        codigos: list[str] = []
        for bc in bases_por_const[const]:
            codigos.extend([f"C{bc}", f"L{bc}", f"S{bc}"])
            if incluir_doppler:
                codigos.append(f"D{bc}")
        obs_por_const[const] = codigos

    marker = (marker_name or src.stem)[:60]
    serial = (dados.header.serial or "")[:20]
    rec_type = (dados.header.submodelo or "V60")[:20]
    ant_type = (dados.header.modelo_curto or "HITV60")[:20]
    agora = datetime.now(timezone.utc).strftime("%Y%m%d %H%M%S UTC")
    t0, sec0 = _arredondar_epoca_rinex(epocas_ativas[0].timestamp_gps)
    t_last, sec_last = _arredondar_epoca_rinex(epocas_ativas[-1].timestamp_gps)

    linhas: list[str] = [
        f"{'3.04':>9s}{'':11s}{'OBSERVATION DATA':<20s}{'M: Mixed':<20s}RINEX VERSION / TYPE",
        f"{'GerenciGeo':<20s}{'HITARGET':<20s}{agora:<20s}PGM / RUN BY / DATE ",
        f"{marker:<60s}MARKER NAME         ",
        f"{'':<60s}MARKER NUMBER       ",
        f"{'GerenciGeo':<20s}{'HITARGET':<40s}OBSERVER / AGENCY   ",
        f"{serial:<20s}{rec_type:<20s}{'':<20s}REC # / TYPE / VERS ",
        f"{'':<20s}{ant_type:<40s}ANT # / TYPE        ",
        f"{x_ecef:14.4f}{y_ecef:14.4f}{z_ecef:14.4f}{'':<18s}APPROX POSITION XYZ ",
        f"{ant_h:14.4f}{0.0:14.4f}{0.0:14.4f}{'':<18s}ANTENNA: DELTA H/E/N",
    ]
    for const, codigos in obs_por_const.items():
        primeiro = codigos[:13]
        bloco0 = "".join(f" {c}" for c in primeiro)
        linhas.append(f"{const}  {len(codigos):3d}{bloco0:<54s}SYS / # / OBS TYPES ")
        for idx in range(13, len(codigos), 13):
            chunk = "".join(f" {c}" for c in codigos[idx : idx + 13])
            linhas.append(f"{'':6s}{chunk:<54s}SYS / # / OBS TYPES ")

    linhas.extend(
        [
            f"{iv_out:10.3f}{'':<50s}INTERVAL            ",
            f"  {t0.year:4d}    {t0.month:2d}    {t0.day:2d}    {t0.hour:2d}    {t0.minute:2d}{sec0:13.7f}     {'GPS':<12s}TIME OF FIRST OBS   ",
            f"  {t_last.year:4d}    {t_last.month:2d}    {t_last.day:2d}    {t_last.hour:2d}    {t_last.minute:2d}{sec_last:13.7f}     {'GPS':<12s}TIME OF LAST OBS    ",
            f"{dados.leap_seconds:6d}{'':<54s}LEAP SECONDS        ",
            f"{'':<60s}END OF HEADER       ",
        ]
    )

    for ep in epocas_ativas:
        svs = [sv for sv in ep.satelites if sv.constelacao in obs_por_const]
        if not svs:
            continue
        dt, sec_f = _arredondar_epoca_rinex(ep.timestamp_gps)
        linhas.append(
            f"> {dt.year:4d} {dt.month:02d} {dt.day:02d} {dt.hour:02d} {dt.minute:02d}{sec_f:11.7f}  0{len(svs):3d}"
        )
        for sv in svs:
            mapa_sig: dict[str, Optional[float]] = {}
            for sig in sv.sinais:
                bc = _MAPA_SINAL_RINEX3.get((sv.constelacao, sig.banda, sig.codigo))
                if not bc:
                    continue
                mapa_sig[f"C{bc}"] = sig.pseudorange_m
                mapa_sig[f"L{bc}"] = sig.fase_ciclos
                mapa_sig[f"S{bc}"] = sig.snr_dbhz
                if incluir_doppler:
                    mapa_sig[f"D{bc}"] = sig.doppler_hz
            codigos = obs_por_const[sv.constelacao]
            campos = "".join(_fmt_obs(mapa_sig.get(c)) for c in codigos)
            linhas.append(f"{sv.sat_id}{campos}")

    out = Path(destino_obs)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(linhas) + "\n", encoding="ascii")
    return out


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Uso: python gns_obs.py <arquivo.GNS> [saida.26o]")
        sys.exit(1)

    arq = Path(sys.argv[1])
    obs = decodificar_observacoes_gns(arq)
    print(json.dumps(obs.resumo_dict(), ensure_ascii=False, indent=2))
    if len(sys.argv) >= 3:
        out = exportar_rinex_211(arq, sys.argv[2])
        print(f"RINEX 2.11 gerado em: {out}")
