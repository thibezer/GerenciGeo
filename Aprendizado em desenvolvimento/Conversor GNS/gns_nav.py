"""Decodificador nativo de pacotes de navegação (.GNS -> RINEX .YYn / .YYg).

Decodifica os subtipos do pacote RT17 `0x55` observados no Hi-Target V60:
- `0x01`: Efemérides GPS (exporta RINEX 2.11 `.YYn`)
- `0x03`: Parâmetros Ionosféricos Klobuchar e UTC / Leap Seconds
- `0x09`: Efemérides GLONASS (exporta RINEX 2.11 `.YYg`)
- `0x0B`: Efemérides Galileo (estrutura decodificada para uso / RINEX 3.04)
- `0x15`: Efemérides BeiDou (estrutura decodificada para uso / RINEX 3.04)

Python puro (apenas biblioteca padrão), pronto para integração no GerenciGeo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import struct
from typing import Any, Optional, Union

from gns_obs import GPS_EPOCH_ZERO, LEAP_SECONDS_ATUAL, gps_week_tow_para_datetime, iterar_frames_rt17


def _fmt_d19(val: float) -> str:
    """Formata float em notação científica FORTRAN D19.12 padrão RINEX."""
    if val == 0.0:
        return " 0.000000000000D+00"
    s = f"{val: .12E}"
    # s tem forma ' 1.234567890123E+05' ou '-1.234567890123E-08'
    return s.replace("E", "D")


def _fmt_d12(val: float) -> str:
    """Formata float em notação FORTRAN D12.4 (ION ALPHA/BETA)."""
    if val == 0.0:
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


def _parse_0x01_gps(pl: bytes) -> Optional[EfemerideGps]:
    if len(pl) != 176 or pl[0] != 0x01:
        return None
    _, prn, week, iodc, iode, tow_tx, toe, toc = struct.unpack_from(">BBHHHIII", pl, 0)
    d = struct.unpack_from(">19d", pl, 20)
    sv_health = pl[172]
    codes_l2 = pl[173]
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
    toc = struct.unpack_from(">I", pl, 138)[0]
    af0, af1, af2 = struct.unpack_from(">3d", pl, 142)
    bgd_e5a = struct.unpack_from(">d", pl, 166)[0]
    bgd_e5b = struct.unpack_from(">d", pl, 175)[0]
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
    )


def _parse_0x15_beidou(pl: bytes) -> Optional[EfemerideBeidou]:
    if len(pl) != 176 or pl[0] != 0x15:
        return None
    _, prn, week, aode, aodc, tow_tx, toe, toc = struct.unpack_from(">BBHHHIII", pl, 0)
    d = struct.unpack_from(">19d", pl, 20)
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
) -> dict[str, Optional[Path]]:
    """Exporta arquivos RINEX 2.11 Navigation GPS (`.YYn`) e GLONASS (`.YYg`)."""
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


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Uso: python gns_nav.py <arquivo.GNS> [saida.26n] [saida.26g]")
        sys.exit(1)

    arq = Path(sys.argv[1])
    nav_info = decodificar_navegacao_gns(arq)
    print(json.dumps(nav_info.resumo_dict(), ensure_ascii=False, indent=2))
    if len(sys.argv) >= 3:
        gps_out = sys.argv[2]
        glo_out = sys.argv[3] if len(sys.argv) >= 4 else None
        res = exportar_rinex_nav_211(arq, gps_out, glo_out)
        print("Exportados:", {k: str(v) if v else None for k, v in res.items()})
