"""Decodificador nativo dos blocos binários de observação (.GNS -> Python / RINEX 2.11).

Formato interno identificado no Hi-Target V60 (ZHD / Trimble RT17):
- Stream encapsulado em frames `0x02 <status> <pkt_type> <len> <payload> <cs> 0x03`,
  onde `<cs> = sum(status..payload) & 0xFF`.
- Pacotes `pkt_type = 0x57`, `rec_type = 0x06`: observações GNSS paginadas por época.
- Pacotes `pkt_type = 0x55`: efemérides/almanaque (`0x01` GPS, `0x09` GLONASS,
  `0x0B` Galileo, `0x15` BeiDou, `0x03/0x0D` ionosfera/UTC, `0x17` SBAS).

Projetado em Python puro (biblioteca padrão) para integração direta ao GerenciGeo.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import re
import struct
from typing import Any, Iterator, Optional, Union

from gns_header import HEADER_SIZE, GnsHeader, parse_header_gns
from gns_nmea import analisar_nmea_gns

GPS_EPOCH_ZERO = datetime(1980, 1, 6, 0, 0, 0, tzinfo=timezone.utc)
LEAP_SECONDS_ATUAL = 18

CONSTELACOES = {
    0x00: "G",  # GPS
    0x01: "S",  # SBAS
    0x02: "R",  # GLONASS
    0x03: "E",  # Galileo
    0x0A: "C",  # BeiDou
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

    # Localiza o primeiro bloco de satélite de forma robusta mesmo quando o header varia 23/24 B.
    match = _RE_MARCA_SV.search(ep)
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
        dop1 = _int24_be(ep, off + 29) / 256.0 if (flags1 & 0x04) and len_sig1 >= 20 else None

        sinais: list[SinalObs] = [
            SinalObs(
                indice=1,
                banda=0,
                codigo=0,
                pseudorange_m=c1,
                fase_ciclos=l1,
                snr_dbhz=s1,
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
            dopk = _int24_be(ep, off + 15) / 256.0 if (flagsk & 0x04) and len_k >= 18 else None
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

    def resumo_dict(self) -> dict[str, Any]:
        return {
            "header": self.header.to_dict(),
            "total_epocas": len(self.epocas),
            "inicio_gps": self.epocas[0].timestamp_gps.isoformat() if self.epocas else None,
            "fim_gps": self.epocas[-1].timestamp_gps.isoformat() if self.epocas else None,
            "constelacoes_presentes": list(self.constelacoes_presentes),
            "tem_doppler": self.tem_doppler,
            "intervalo_real_s": self.intervalo_real_s,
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

    for ep_bytes in _remontar_epocas_brutas(iterar_frames_rt17(raw)):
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
    )


def _fmt_obs_211(val: Optional[float]) -> str:
    """Formata um valor RINEX 2.11 em campo de 16 caracteres (F14.3 + LLI + SSI)."""
    if val is None:
        return " " * 16
    return f"{val:14.3f}  "


def exportar_rinex_211(
    caminho_gns: Union[str, Path],
    destino_obs: Union[str, Path],
    *,
    marker_name: Optional[str] = None,
    altura_antena_m: float = 0.0,
    incluir_constelacoes: tuple[str, ...] = ("G", "R"),
    intervalo_s: Optional[float] = None,
) -> Path:
    """Gera arquivo RINEX 2.11 Observation (.YYo) nativo a partir de um .GNS."""
    src = Path(caminho_gns)
    raw = src.read_bytes()
    dados = decodificar_observacoes_gns(raw)
    if not dados.epocas:
        raise ValueError(f"Nenhuma época binária decodificada em {src.name}.")

    epocas_filtradas = list(dados.epocas)
    if intervalo_s and intervalo_s > 0:
        step_ms = int(round(intervalo_s * 1000))
        epocas_filtradas = [
            ep for ep in epocas_filtradas if ep.tow_ms % step_ms == 0
        ]
        if not epocas_filtradas:
            epocas_filtradas = list(dados.epocas)

    # Posição aproximada XYZ a partir do NMEA (mais preciso) ou do header.
    nmea = analisar_nmea_gns(raw)
    lat = nmea.lat_med_deg if nmea.lat_med_deg is not None else (dados.header.latitude_deg or 0.0)
    lon = nmea.lon_med_deg if nmea.lon_med_deg is not None else (dados.header.longitude_deg or 0.0)
    alt = nmea.alt_med_m if nmea.alt_med_m is not None else (dados.header.altitude_m or 0.0)
    x_ecef, y_ecef, z_ecef = latlon_alt_para_ecef(lat, lon, alt)

    marker = (marker_name or src.stem)[:60]
    serial = (dados.header.serial or "")[:20]
    rec_type = (dados.header.submodelo or "V60")[:20]
    ant_type = (dados.header.modelo_curto or "HITV60")[:20]
    agora = datetime.now(timezone.utc).strftime("%Y%m%d %H%M%S UTC")
    t0 = epocas_filtradas[0].timestamp_gps
    iv_out = intervalo_s or dados.intervalo_real_s or dados.header.intervalo_s or 5.0

    # Decide se inclui Doppler D1/D2 quando disponível em todas/algumas épocas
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
        f"{altura_antena_m:14.4f}{0.0:14.4f}{0.0:14.4f}{'':<18s}ANTENNA: DELTA H/E/N",
        f"{1:6d}{1:6d}{0:6d}{'':<42s}WAVELENGTH FACT L1/2",
    ]
    obs_str = "".join(f"{t:>6s}" for t in obs_types)
    linhas.append(f"{len(obs_types):6d}{obs_str:<54s}# / TYPES OF OBSERV ")
    linhas.extend(
        [
            f"{iv_out:10.3f}{'':<50s}INTERVAL            ",
            f"  {t0.year:4d}    {t0.month:2d}    {t0.day:2d}    {t0.hour:2d}    {t0.minute:2d}{t0.second + t0.microsecond / 1e6:13.7f}     {'GPS':<12s}TIME OF FIRST OBS   ",
            f"{0:6d}{'':<54s}RCV CLOCK OFFS APPL ",
            f"{LEAP_SECONDS_ATUAL:6d}{'':<54s}LEAP SECONDS        ",
            f"{'':<60s}END OF HEADER       ",
        ]
    )

    for ep in epocas_filtradas:
        svs = [sv for sv in ep.satelites if sv.constelacao in incluir_constelacoes]
        if not svs:
            continue
        dt = ep.timestamp_gps
        sec_f = dt.second + dt.microsecond / 1e6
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
                if sv.constelacao == "G" and sub.banda == 1 and sub.codigo in (5, 2):
                    p2, l2, s2, d2 = sub.pseudorange_m, sub.fase_ciclos, sub.snr_dbhz, sub.doppler_hz
                elif sv.constelacao == "R" and sub.banda == 0 and sub.codigo == 1:
                    p1 = sub.pseudorange_m
                elif sv.constelacao == "R" and sub.banda == 1 and sub.codigo == 1:
                    p2, l2, s2, d2 = sub.pseudorange_m, sub.fase_ciclos, sub.snr_dbhz, sub.doppler_hz

            valores = [c1, p1, p2, l1, l2, s1, s2]
            if incluir_doppler:
                valores.extend([d1, d2])

            for i in range(0, len(valores), 5):
                linhas.append("".join(_fmt_obs_211(v) for v in valores[i : i + 5]))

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
