"""Decodificador nativo de pacotes de navegação (.GNS -> RINEX 2.11 e 3.04).

Decodifica os subtipos do pacote RT17 `0x55` observados no Hi-Target V60:
- `0x01`: Efemérides GPS (exporta RINEX 2.11 `.YYn` e RINEX 3.04 `.YYp`)
- `0x03`: Parâmetros Ionosféricos Klobuchar e UTC / Leap Seconds
- `0x09`: Efemérides GLONASS (exporta RINEX 2.11 `.YYg` e RINEX 3.04 `.YYp`)
- `0x0B`: Efemérides Galileo (exporta RINEX 3.04 `.YYp`)
- `0x15`: Efemérides BeiDou com conversão GPST -> BDT (-14s / -1356 sem, exporta RINEX 3.04 `.YYp`)

Python puro (apenas biblioteca padrão), pronto para integração no GerenciGeo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import struct
from typing import Any, Optional, Union

try:
    from .gns_header import HEADER_SIZE, parse_header_gns
    from .gns_obs import (
        GPS_EPOCH_ZERO,
        LEAP_SECONDS_ATUAL,
        gps_week_tow_para_datetime,
        iterar_frames_rt17,
    )
except ImportError:
    from gns_header import HEADER_SIZE, parse_header_gns
    from gns_obs import (
        GPS_EPOCH_ZERO,
        LEAP_SECONDS_ATUAL,
        gps_week_tow_para_datetime,
        iterar_frames_rt17,
    )

BDT_OFFSET_GPST_S = 14
BDT_WEEK_OFFSET = 1356
BDT_EPOCH_ZERO = GPS_EPOCH_ZERO + timedelta(weeks=BDT_WEEK_OFFSET, seconds=BDT_OFFSET_GPST_S)


def _fmt_d19(val: float) -> str:
    """Formata float em notação científica FORTRAN D19.12 padrão RINEX."""
    if not math.isfinite(val) or val == 0.0:
        return " 0.000000000000D+00"
    return f"{val: .12E}".replace("E", "D")


def _fmt_d12(val: float) -> str:
    """Formata float em notação FORTRAN D12.4 (ION ALPHA/BETA / RINEX 3)."""
    if not math.isfinite(val) or val == 0.0:
        return "  0.0000D+00"
    return f"{val:12.4E}".replace("E", "D")


@dataclass(frozen=True)
class IonUtcInfo:
    """Parâmetros ionosféricos e de correção UTC extraídos de `0x55/0x03`."""

    alpha: tuple[float, float, float, float]
    beta: tuple[float, float, float, float]
    a0: float
    a1: float
    tot: int
    wnt: int
    leap_seconds: int


@dataclass(frozen=True)
class EfemerideGps:
    """Efeméride GPS decodificada do pacote `0x55/0x01`."""

    prn: int
    gps_week: int
    iodc: int
    iode: int
    tow_tx: int
    toe: int
    toc: int
    timestamp_toc: datetime
    tgd: float
    af2: float
    af1: float
    af0: float
    crs: float
    delta_n: float
    m0: float
    cuc: float
    ecc: float
    cus: float
    sqrt_a: float
    cic: float
    omega0: float
    cis: float
    i0: float
    crc: float
    omega: float
    omega_dot: float
    idot: float
    sv_health: int
    codes_l2: int
    l2p_flag: int
    ura_m: float
    fit_interval_h: float


@dataclass(frozen=True)
class EfemerideGlonass:
    """Efeméride GLONASS decodificada do pacote `0x55/0x09`."""

    prn: int
    gps_week: int
    tow_tb_gps: int
    timestamp_tb_utc: datetime
    tk_s: float
    freq_slot: int
    health: int
    age_days: int
    x_km: float
    vx_kms: float
    ax_kms2: float
    y_km: float
    vy_kms: float
    ay_kms2: float
    z_km: float
    vz_kms: float
    az_kms2: float
    tau_c: float
    tau_n: float
    gamma_n: float


@dataclass(frozen=True)
class EfemerideGalileo:
    """Efeméride Galileo decodificada do pacote `0x55/0x0B`."""

    prn: int
    gps_week: int
    tow_tx: int
    iod_nav: int
    toe: int
    toc: int
    crs: float
    delta_n: float
    m0: float
    cuc: float
    ecc: float
    cus: float
    sqrt_a: float
    cic: float
    omega0: float
    cis: float
    i0: float
    crc: float
    omega: float
    omega_dot: float
    idot: float
    af0: float
    af1: float
    af2: float
    bgd_e5a: float
    bgd_e5b: float
    sisa: float = 0.0
    sv_health: int = 0
    data_sources: int = 0
    timestamp_toc: Optional[datetime] = None


@dataclass(frozen=True)
class EfemerideBeidou:
    """Efeméride BeiDou decodificada do pacote `0x55/0x15`."""

    prn: int
    gps_week: int
    aode: int
    aodc: int
    tow_tx: int
    toe: int
    toc: int
    tgd1: float
    af2: float
    af1: float
    af0: float
    crs: float
    delta_n: float
    m0: float
    cuc: float
    ecc: float
    cus: float
    sqrt_a: float
    cic: float
    omega0: float
    cis: float
    i0: float
    crc: float
    omega: float
    omega_dot: float
    idot: float
    bdt_week: int = 0
    toe_bdt: int = 0
    toc_bdt: int = 0
    tow_tx_bdt: int = 0
    timestamp_toc_bdt: Optional[datetime] = None
    ura_m: float = 2.0
    sv_health: int = 0
    tgd2: float = 0.0


def _parse_0x03_ion_utc(pl: bytes) -> Optional[IonUtcInfo]:
    if len(pl) < 114 or pl[0] != 0x03:
        return None
    d = struct.unpack_from(">14d", pl, 2)
    leap = int(round(d[11])) if 10 <= d[11] <= 50 else LEAP_SECONDS_ATUAL
    return IonUtcInfo(
        alpha=(d[0], d[1], d[2], d[3]),
        beta=(d[4], d[5], d[6], d[7]),
        a0=d[8],
        a1=d[9],
        tot=int(round(d[10])),
        wnt=int(round(d[13])),
        leap_seconds=leap,
    )


_GPS_URA_TABELA = (
    2.0,
    2.8,
    4.0,
    5.7,
    8.0,
    11.3,
    16.0,
    32.0,
    64.0,
    128.0,
    256.0,
    512.0,
    1024.0,
    2048.0,
    4096.0,
    9999.0,
)


def _gpst_para_bdt_week_sec(gps_week: int, sec_gpst: int) -> tuple[int, int, datetime]:
    """Converte (GPS Week, segundos GPST) para (BDT Week, segundos BDT, datetime BDT)."""
    dt_gpst = gps_week_tow_para_datetime(gps_week, sec_gpst * 1000)
    dt_bdt = dt_gpst - timedelta(seconds=BDT_OFFSET_GPST_S)
    delta = dt_gpst - BDT_EPOCH_ZERO
    bdt_week = delta.days // 7
    sec_bdt = (delta.days % 7) * 86400 + delta.seconds
    return bdt_week, sec_bdt, dt_bdt


def _parse_0x01_gps(pl: bytes) -> Optional[EfemerideGps]:
    if len(pl) != 176 or pl[0] != 0x01:
        return None
    _, prn, week, iodc, iode, tow_tx, toe, toc = struct.unpack_from(">BBHHHIII", pl, 0)
    d = struct.unpack_from(">19d", pl, 20)
    sv_health = pl[172]
    # No V60, pl[173] pode vir como 0x08 em Rovers para L2C; RINEX codes_l2 aceita 1..3.
    codes_raw = pl[173]
    codes_l2 = codes_raw if codes_raw in (1, 2, 3) else 1
    l2p_flag = 0
    ura_idx = (pl[174] >> 3) & 0x0F
    ura_m = _GPS_URA_TABELA[ura_idx]
    fit_h = 4.0

    # No formato GPS 0x55/0x01, ângulos e velocidades angulares vêm em semicírculos.
    ts_toc = gps_week_tow_para_datetime(week, toc * 1000)
    return EfemerideGps(
        prn=prn,
        gps_week=week,
        iodc=iodc,
        iode=iode,
        tow_tx=tow_tx,
        toe=toe,
        toc=toc,
        timestamp_toc=ts_toc,
        tgd=d[0],
        af2=d[1],
        af1=d[2],
        af0=d[3],
        crs=d[4],
        delta_n=d[5] * math.pi,
        m0=d[6] * math.pi,
        cuc=d[7] * math.pi,
        ecc=d[8],
        cus=d[9] * math.pi,
        sqrt_a=d[10],
        cic=d[11] * math.pi,
        omega0=d[12] * math.pi,
        cis=d[13] * math.pi,
        i0=d[14] * math.pi,
        crc=d[15],
        omega=d[16] * math.pi,
        omega_dot=d[17] * math.pi,
        idot=d[18] * math.pi,
        sv_health=sv_health,
        codes_l2=codes_l2,
        l2p_flag=l2p_flag,
        ura_m=ura_m,
        fit_interval_h=fit_h,
    )


def _parse_0x09_glonass(pl: bytes, leap_seconds: int = LEAP_SECONDS_ATUAL) -> Optional[EfemerideGlonass]:
    if len(pl) != 141 or pl[0] != 0x09:
        return None
    prn = pl[1]
    wk1, tow1 = struct.unpack_from(">HI", pl, 2)
    tk_s = float(struct.unpack_from(">I", pl, 19)[0])
    freq_slot = struct.unpack_from("b", pl, 25)[0]
    health = pl[26]
    age_days = pl[28]

    d = struct.unpack_from(">14d", pl, 29)
    ts_utc = gps_week_tow_para_datetime(wk1, tow1 * 1000) - timedelta(seconds=leap_seconds)
    return EfemerideGlonass(
        prn=prn,
        gps_week=wk1,
        tow_tb_gps=tow1,
        timestamp_tb_utc=ts_utc,
        tk_s=tk_s,
        freq_slot=freq_slot,
        health=health,
        age_days=age_days,
        x_km=d[0] / 1000.0,
        vx_kms=d[1] / 1000.0,
        ax_kms2=d[2] / 1000.0,
        y_km=d[3] / 1000.0,
        vy_kms=d[4] / 1000.0,
        ay_kms2=d[5] / 1000.0,
        z_km=d[6] / 1000.0,
        vz_kms=d[7] / 1000.0,
        az_kms2=d[8] / 1000.0,
        tau_c=d[9],
        tau_n=-d[10],
        gamma_n=d[11],
    )


def _parse_0x0b_galileo(pl: bytes) -> Optional[EfemerideGalileo]:
    if len(pl) != 184 or pl[0] != 0x0B:
        return None
    prn = pl[1]
    week, tow_tx, iod_nav, toe = struct.unpack_from(">HIHI", pl, 3)
    d = struct.unpack_from(">15d", pl, 15)
    sisa = float(pl[135])
    sv_health = struct.unpack_from(">H", pl, 136)[0]
    toc = struct.unpack_from(">I", pl, 138)[0]
    af0, af1, af2 = struct.unpack_from(">3d", pl, 142)
    bgd_e5a = struct.unpack_from(">d", pl, 166)[0]
    bgd_e5b = struct.unpack_from(">d", pl, 175)[0]
    ts_toc = gps_week_tow_para_datetime(week, toc * 1000)
    return EfemerideGalileo(
        prn=prn,
        gps_week=week,
        tow_tx=tow_tx,
        iod_nav=iod_nav,
        toe=toe,
        toc=toc,
        crs=d[0],
        delta_n=d[1] * math.pi,
        m0=d[2] * math.pi,
        cuc=d[3] * math.pi,
        ecc=d[4],
        cus=d[5] * math.pi,
        sqrt_a=d[6],
        cic=d[7] * math.pi,
        omega0=d[8] * math.pi,
        cis=d[9] * math.pi,
        i0=d[10] * math.pi,
        crc=d[11],
        omega=d[12] * math.pi,
        omega_dot=d[13] * math.pi,
        idot=d[14] * math.pi,
        af0=af0,
        af1=af1,
        af2=af2,
        bgd_e5a=bgd_e5a,
        bgd_e5b=bgd_e5b,
        sisa=sisa,
        sv_health=sv_health,
        data_sources=0,
        timestamp_toc=ts_toc,
    )


def _parse_0x15_beidou(pl: bytes) -> Optional[EfemerideBeidou]:
    if len(pl) != 176 or pl[0] != 0x15:
        return None
    _, prn, week, aode, aodc, tow_tx, toe, toc = struct.unpack_from(">BBHHHIII", pl, 0)
    d = struct.unpack_from(">19d", pl, 20)
    bdt_week, toe_bdt, _ = _gpst_para_bdt_week_sec(week, toe)
    _, toc_bdt, ts_toc_bdt = _gpst_para_bdt_week_sec(week, toc)
    _, tow_tx_bdt, _ = _gpst_para_bdt_week_sec(week, tow_tx)
    ura_idx = (pl[174] >> 3) & 0x0F
    ura_m = _GPS_URA_TABELA[ura_idx]
    sv_health = 1 if (pl[172] & 0x80) else 0
    return EfemerideBeidou(
        prn=prn,
        gps_week=week,
        aode=aode,
        aodc=aodc,
        tow_tx=tow_tx,
        toe=toe,
        toc=toc,
        tgd1=d[0],
        af2=d[1],
        af1=d[2],
        af0=d[3],
        crs=d[4],
        delta_n=d[5] * math.pi,
        m0=d[6] * math.pi,
        cuc=d[7] * math.pi,
        ecc=d[8],
        cus=d[9] * math.pi,
        sqrt_a=d[10],
        cic=d[11] * math.pi,
        omega0=d[12] * math.pi,
        cis=d[13] * math.pi,
        i0=d[14] * math.pi,
        crc=d[15],
        omega=d[16] * math.pi,
        omega_dot=d[17] * math.pi,
        idot=d[18] * math.pi,
        bdt_week=bdt_week,
        toe_bdt=toe_bdt,
        toc_bdt=toc_bdt,
        tow_tx_bdt=tow_tx_bdt,
        timestamp_toc_bdt=ts_toc_bdt,
        ura_m=ura_m,
        sv_health=sv_health,
        tgd2=0.0,
    )


@dataclass(frozen=True)
class GnsNavegacao:
    """Conjunto deduplicado de mensagens de navegação extraídas de um .GNS."""

    ion_utc: Optional[IonUtcInfo]
    gps: tuple[EfemerideGps, ...]
    glonass: tuple[EfemerideGlonass, ...]
    galileo: tuple[EfemerideGalileo, ...]
    beidou: tuple[EfemerideBeidou, ...]

    def resumo_dict(self) -> dict[str, Any]:
        return {
            "tem_ion_utc": self.ion_utc is not None,
            "leap_seconds": self.ion_utc.leap_seconds if self.ion_utc else LEAP_SECONDS_ATUAL,
            "gps_registros": len(self.gps),
            "glonass_registros": len(self.glonass),
            "galileo_registros": len(self.galileo),
            "beidou_registros": len(self.beidou),
        }


def decodificar_navegacao_gns(fonte: Union[str, Path, bytes, bytearray]) -> GnsNavegacao:
    """Decodifica todas as efemérides (`0x55`) de um arquivo .GNS deduplicadas por época."""
    raw = bytes(fonte) if isinstance(fonte, (bytes, bytearray)) else Path(fonte).read_bytes()
    if len(raw) < HEADER_SIZE:
        raise ValueError(f"Arquivo/buffer menor que {HEADER_SIZE} bytes ({len(raw)} bytes).")
    parse_header_gns(raw, tamanho_arquivo=len(raw))

    ion_utc: Optional[IonUtcInfo] = None
    gps_map: dict[tuple[int, int, int], EfemerideGps] = {}
    glo_raw: list[bytes] = []
    gal_map: dict[tuple[int, int, int], EfemerideGalileo] = {}
    bds_map: dict[tuple[int, int, int], EfemerideBeidou] = {}

    for fr in iterar_frames_rt17(raw):
        if fr.pkt_type != 0x55 or not fr.payload:
            continue
        sub = fr.payload[0]
        if sub == 0x03 and ion_utc is None:
            ion_utc = _parse_0x03_ion_utc(fr.payload)
        elif sub == 0x01:
            e = _parse_0x01_gps(fr.payload)
            if e is not None:
                gps_map.setdefault((e.toe, e.prn, e.iodc), e)
        elif sub == 0x09:
            glo_raw.append(fr.payload)
        elif sub == 0x0B:
            e_gal = _parse_0x0b_galileo(fr.payload)
            if e_gal is not None:
                gal_map.setdefault((e_gal.toe, e_gal.prn, e_gal.iod_nav), e_gal)
        elif sub == 0x15:
            e_bds = _parse_0x15_beidou(fr.payload)
            if e_bds is not None:
                bds_map.setdefault((e_bds.toe, e_bds.prn, e_bds.aode), e_bds)

    leap = ion_utc.leap_seconds if ion_utc else LEAP_SECONDS_ATUAL
    glo_map: dict[tuple[int, int], EfemerideGlonass] = {}
    for pl in glo_raw:
        e_glo = _parse_0x09_glonass(pl, leap_seconds=leap)
        if e_glo is not None:
            glo_map.setdefault((e_glo.tow_tb_gps, e_glo.prn), e_glo)

    return GnsNavegacao(
        ion_utc=ion_utc,
        gps=tuple(gps_map[k] for k in sorted(gps_map)),
        glonass=tuple(glo_map[k] for k in sorted(glo_map)),
        galileo=tuple(gal_map[k] for k in sorted(gal_map)),
        beidou=tuple(bds_map[k] for k in sorted(bds_map)),
    )


def exportar_rinex_nav_211(
    caminho_gns: Union[str, Path],
    destino_nav_gps: Optional[Union[str, Path]] = None,
    destino_nav_glo: Optional[Union[str, Path]] = None,
    *,
    nav: Optional[GnsNavegacao] = None,
) -> dict[str, Optional[Path]]:
    """Exporta arquivos RINEX 2.11 Navigation GPS (`.YYn`) e GLONASS (`.YYg`)."""
    if nav is None:
        nav = decodificar_navegacao_gns(caminho_gns)
    agora = datetime.now(timezone.utc).strftime("%Y%m%d %H%M%S UTC")
    leap = nav.ion_utc.leap_seconds if nav.ion_utc else LEAP_SECONDS_ATUAL
    out_gps: Optional[Path] = None
    out_glo: Optional[Path] = None

    if destino_nav_gps is not None and nav.gps:
        linhas_n: list[str] = [
            f"{'2.11':>9s}{'':11s}{'NAVIGATION DATA':<40s}RINEX VERSION / TYPE",
            f"{'GerenciGeo':<20s}{'HITARGET':<20s}{agora:<20s}PGM / RUN BY / DATE ",
        ]
        if nav.ion_utc is not None:
            a = "".join(_fmt_d12(x) for x in nav.ion_utc.alpha)
            b = "".join(_fmt_d12(x) for x in nav.ion_utc.beta)
            linhas_n.append(f"  {a:<58s}ION ALPHA           ")
            linhas_n.append(f"  {b:<58s}ION BETA            ")
        linhas_n.append(f"{leap:6d}{'':54s}LEAP SECONDS        ")
        linhas_n.append(f"{'':60s}END OF HEADER       ")

        for e in nav.gps:
            dt = e.timestamp_toc
            linhas_n.append(
                f"{e.prn:2d} {dt.year % 100:2d} {dt.month:2d} {dt.day:2d} {dt.hour:2d} {dt.minute:2d}{float(dt.second):5.1f}"
                f"{_fmt_d19(e.af0)}{_fmt_d19(e.af1)}{_fmt_d19(e.af2)}"
            )
            linhas_n.append(
                f"   {_fmt_d19(float(e.iode))}{_fmt_d19(e.crs)}{_fmt_d19(e.delta_n)}{_fmt_d19(e.m0)}"
            )
            linhas_n.append(
                f"   {_fmt_d19(e.cuc)}{_fmt_d19(e.ecc)}{_fmt_d19(e.cus)}{_fmt_d19(e.sqrt_a)}"
            )
            linhas_n.append(
                f"   {_fmt_d19(float(e.toe))}{_fmt_d19(e.cic)}{_fmt_d19(e.omega0)}{_fmt_d19(e.cis)}"
            )
            linhas_n.append(
                f"   {_fmt_d19(e.i0)}{_fmt_d19(e.crc)}{_fmt_d19(e.omega)}{_fmt_d19(e.omega_dot)}"
            )
            linhas_n.append(
                f"   {_fmt_d19(e.idot)}{_fmt_d19(float(e.codes_l2))}{_fmt_d19(float(e.gps_week))}{_fmt_d19(float(e.l2p_flag))}"
            )
            linhas_n.append(
                f"   {_fmt_d19(e.ura_m)}{_fmt_d19(float(e.sv_health))}{_fmt_d19(e.tgd)}{_fmt_d19(float(e.iodc))}"
            )
            linhas_n.append(
                f"   {_fmt_d19(float(e.tow_tx))}{_fmt_d19(e.fit_interval_h)}{_fmt_d19(0.0)}{_fmt_d19(0.0)}"
            )

        out_gps = Path(destino_nav_gps)
        out_gps.parent.mkdir(parents=True, exist_ok=True)
        out_gps.write_text("\n".join(linhas_n) + "\n", encoding="ascii")

    if destino_nav_glo is not None and nav.glonass:
        dt0 = nav.glonass[0].timestamp_tb_utc
        tau_c = nav.glonass[0].tau_c
        linhas_g: list[str] = [
            f"{'2.11':>9s}{'':11s}{'GLONASS NAV DATA':<40s}RINEX VERSION / TYPE",
            f"{'GerenciGeo':<20s}{'HITARGET':<20s}{agora:<20s}PGM / RUN BY / DATE ",
            f"  {dt0.year:4d}    {dt0.month:2d}    {dt0.day:2d}   {_fmt_d19(tau_c)}{'':<20s}CORR TO SYSTEM TIME ",
            f"{leap:6d}{'':54s}LEAP SECONDS        ",
            f"{'':60s}END OF HEADER       ",
        ]
        for eg in nav.glonass:
            dt = eg.timestamp_tb_utc
            linhas_g.append(
                f"{eg.prn:2d} {dt.year % 100:02d} {dt.month:02d} {dt.day:02d} {dt.hour:02d} {dt.minute:02d}{float(dt.second):5.1f}"
                f"{_fmt_d19(eg.tau_n)}{_fmt_d19(eg.gamma_n)}{_fmt_d19(eg.tk_s)}"
            )
            linhas_g.append(
                f"   {_fmt_d19(eg.x_km)}{_fmt_d19(eg.vx_kms)}{_fmt_d19(eg.ax_kms2)}{_fmt_d19(float(eg.health))}"
            )
            linhas_g.append(
                f"   {_fmt_d19(eg.y_km)}{_fmt_d19(eg.vy_kms)}{_fmt_d19(eg.ay_kms2)}{_fmt_d19(float(eg.freq_slot))}"
            )
            linhas_g.append(
                f"   {_fmt_d19(eg.z_km)}{_fmt_d19(eg.vz_kms)}{_fmt_d19(eg.az_kms2)}{_fmt_d19(float(eg.age_days))}"
            )

        out_glo = Path(destino_nav_glo)
        out_glo.parent.mkdir(parents=True, exist_ok=True)
        out_glo.write_text("\n".join(linhas_g) + "\n", encoding="ascii")

    return {"gps_nav": out_gps, "glonass_nav": out_glo}


def exportar_rinex_nav_304(
    caminho_gns: Union[str, Path],
    destino_nav_mixed: Union[str, Path],
    *,
    nav: Optional[GnsNavegacao] = None,
) -> Optional[Path]:
    """Exporta arquivo RINEX 3.04 Mixed Navigation (`.YYp` / `.rnx`) com G, R, E e C."""
    if nav is None:
        nav = decodificar_navegacao_gns(caminho_gns)
    if not (nav.gps or nav.glonass or nav.galileo or nav.beidou):
        return None

    agora = datetime.now(timezone.utc).strftime("%Y%m%d %H%M%S UTC")
    leap = nav.ion_utc.leap_seconds if nav.ion_utc else LEAP_SECONDS_ATUAL
    linhas: list[str] = [
        f"{'3.04':>9s}{'':11s}{'N: GNSS NAV DATA':<20s}{'M: Mixed':<20s}RINEX VERSION / TYPE",
        f"{'GerenciGeo':<20s}{'HITARGET':<20s}{agora:<20s}PGM / RUN BY / DATE ",
    ]
    if nav.ion_utc is not None:
        a = "".join(_fmt_d12(x) for x in nav.ion_utc.alpha)
        b = "".join(_fmt_d12(x) for x in nav.ion_utc.beta)
        linhas.append(f"GPSA {a:<55s}IONOSPHERIC CORR    ")
        linhas.append(f"GPSB {b:<55s}IONOSPHERIC CORR    ")
    if nav.glonass:
        tau_c = nav.glonass[0].tau_c
        glut_body = f"GLUT {tau_c:17.10E}{0.0:16.9E}{0:7d}{0:6d}"
        linhas.append(f"{glut_body:<60s}TIME SYSTEM CORR    ")
    linhas.append(f"{leap:6d}{'':54s}LEAP SECONDS        ")
    linhas.append(f"{'':60s}END OF HEADER       ")

    for e in nav.gps:
        dt = e.timestamp_toc
        linhas.append(
            f"G{e.prn:02d} {dt.year:4d} {dt.month:02d} {dt.day:02d} {dt.hour:02d} {dt.minute:02d} {dt.second:02d}"
            f"{_fmt_d19(e.af0)}{_fmt_d19(e.af1)}{_fmt_d19(e.af2)}"
        )
        linhas.append(f"    {_fmt_d19(float(e.iode))}{_fmt_d19(e.crs)}{_fmt_d19(e.delta_n)}{_fmt_d19(e.m0)}")
        linhas.append(f"    {_fmt_d19(e.cuc)}{_fmt_d19(e.ecc)}{_fmt_d19(e.cus)}{_fmt_d19(e.sqrt_a)}")
        linhas.append(f"    {_fmt_d19(float(e.toe))}{_fmt_d19(e.cic)}{_fmt_d19(e.omega0)}{_fmt_d19(e.cis)}")
        linhas.append(f"    {_fmt_d19(e.i0)}{_fmt_d19(e.crc)}{_fmt_d19(e.omega)}{_fmt_d19(e.omega_dot)}")
        linhas.append(f"    {_fmt_d19(e.idot)}{_fmt_d19(float(e.codes_l2))}{_fmt_d19(float(e.gps_week))}{_fmt_d19(float(e.l2p_flag))}")
        linhas.append(f"    {_fmt_d19(e.ura_m)}{_fmt_d19(float(e.sv_health))}{_fmt_d19(e.tgd)}{_fmt_d19(float(e.iodc))}")
        linhas.append(f"    {_fmt_d19(float(e.tow_tx))}{_fmt_d19(e.fit_interval_h)}{_fmt_d19(0.0)}{_fmt_d19(0.0)}")

    for eg in nav.glonass:
        dt = eg.timestamp_tb_utc
        linhas.append(
            f"R{eg.prn:02d} {dt.year:4d} {dt.month:02d} {dt.day:02d} {dt.hour:02d} {dt.minute:02d} {dt.second:02d}"
            f"{_fmt_d19(eg.tau_n)}{_fmt_d19(eg.gamma_n)}{_fmt_d19(eg.tk_s)}"
        )
        linhas.append(f"    {_fmt_d19(eg.x_km)}{_fmt_d19(eg.vx_kms)}{_fmt_d19(eg.ax_kms2)}{_fmt_d19(float(eg.health))}")
        linhas.append(f"    {_fmt_d19(eg.y_km)}{_fmt_d19(eg.vy_kms)}{_fmt_d19(eg.ay_kms2)}{_fmt_d19(float(eg.freq_slot))}")
        linhas.append(f"    {_fmt_d19(eg.z_km)}{_fmt_d19(eg.vz_kms)}{_fmt_d19(eg.az_kms2)}{_fmt_d19(float(eg.age_days))}")

    for egal in nav.galileo:
        dt = egal.timestamp_toc or gps_week_tow_para_datetime(egal.gps_week, egal.toc * 1000)
        linhas.append(
            f"E{egal.prn:02d} {dt.year:4d} {dt.month:02d} {dt.day:02d} {dt.hour:02d} {dt.minute:02d} {dt.second:02d}"
            f"{_fmt_d19(egal.af0)}{_fmt_d19(egal.af1)}{_fmt_d19(egal.af2)}"
        )
        linhas.append(f"    {_fmt_d19(float(egal.iod_nav))}{_fmt_d19(egal.crs)}{_fmt_d19(egal.delta_n)}{_fmt_d19(egal.m0)}")
        linhas.append(f"    {_fmt_d19(egal.cuc)}{_fmt_d19(egal.ecc)}{_fmt_d19(egal.cus)}{_fmt_d19(egal.sqrt_a)}")
        linhas.append(f"    {_fmt_d19(float(egal.toe))}{_fmt_d19(egal.cic)}{_fmt_d19(egal.omega0)}{_fmt_d19(egal.cis)}")
        linhas.append(f"    {_fmt_d19(egal.i0)}{_fmt_d19(egal.crc)}{_fmt_d19(egal.omega)}{_fmt_d19(egal.omega_dot)}")
        linhas.append(f"    {_fmt_d19(egal.idot)}{_fmt_d19(float(egal.data_sources))}{_fmt_d19(float(egal.gps_week))}{_fmt_d19(0.0)}")
        linhas.append(f"    {_fmt_d19(egal.sisa)}{_fmt_d19(float(egal.sv_health))}{_fmt_d19(egal.bgd_e5a)}{_fmt_d19(egal.bgd_e5b)}")
        linhas.append(f"    {_fmt_d19(float(egal.tow_tx))}{_fmt_d19(0.0)}{_fmt_d19(0.0)}{_fmt_d19(0.0)}")

    for eb in nav.beidou:
        dt = eb.timestamp_toc_bdt or (
            gps_week_tow_para_datetime(eb.gps_week, eb.toc * 1000) - timedelta(seconds=BDT_OFFSET_GPST_S)
        )
        linhas.append(
            f"C{eb.prn:02d} {dt.year:4d} {dt.month:02d} {dt.day:02d} {dt.hour:02d} {dt.minute:02d} {dt.second:02d}"
            f"{_fmt_d19(eb.af0)}{_fmt_d19(eb.af1)}{_fmt_d19(eb.af2)}"
        )
        linhas.append(f"    {_fmt_d19(float(eb.aode))}{_fmt_d19(eb.crs)}{_fmt_d19(eb.delta_n)}{_fmt_d19(eb.m0)}")
        linhas.append(f"    {_fmt_d19(eb.cuc)}{_fmt_d19(eb.ecc)}{_fmt_d19(eb.cus)}{_fmt_d19(eb.sqrt_a)}")
        linhas.append(f"    {_fmt_d19(float(eb.toe_bdt))}{_fmt_d19(eb.cic)}{_fmt_d19(eb.omega0)}{_fmt_d19(eb.cis)}")
        linhas.append(f"    {_fmt_d19(eb.i0)}{_fmt_d19(eb.crc)}{_fmt_d19(eb.omega)}{_fmt_d19(eb.omega_dot)}")
        linhas.append(f"    {_fmt_d19(eb.idot)}{_fmt_d19(0.0)}{_fmt_d19(float(eb.bdt_week))}{_fmt_d19(0.0)}")
        linhas.append(f"    {_fmt_d19(eb.ura_m)}{_fmt_d19(float(eb.sv_health))}{_fmt_d19(eb.tgd1)}{_fmt_d19(eb.tgd2)}")
        linhas.append(f"    {_fmt_d19(float(eb.tow_tx_bdt))}{_fmt_d19(float(eb.aodc))}{_fmt_d19(0.0)}{_fmt_d19(0.0)}")

    out = Path(destino_nav_mixed)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(linhas) + "\n", encoding="ascii")
    return out


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Uso: python gns_nav.py <arquivo.GNS> [saida.26n] [saida.26g] [saida.26p]")
        sys.exit(1)

    arq = Path(sys.argv[1])
    nav_info = decodificar_navegacao_gns(arq)
    print(json.dumps(nav_info.resumo_dict(), ensure_ascii=False, indent=2))
    if len(sys.argv) >= 3:
        gps_out = sys.argv[2]
        glo_out = sys.argv[3] if len(sys.argv) >= 4 else None
        res = exportar_rinex_nav_211(arq, gps_out, glo_out, nav=nav_info)
        print("Exportados 2.11:", {k: str(v) if v else None for k, v in res.items()})
    if len(sys.argv) >= 5:
        p_out = exportar_rinex_nav_304(arq, sys.argv[4], nav=nav_info)
        print("Exportado 3.04:", p_out)
