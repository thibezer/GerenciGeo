"""Parser determinístico do cabeçalho binário (672 bytes) de arquivos .GNS (Hi-Target / ZHD).

Projetado em Python puro (apenas biblioteca padrão) para ser reutilizado
diretamente no backend do GerenciGeo (ex.: `services/parsers/`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
import math
from pathlib import Path
import re
import struct
from typing import Any, Optional, Union

HEADER_SIZE = 672
HEADER_SIGNATURE = b"ZHD COLLECTED DATA FILE2"

# Geometria do receptor Hi-Target V60 (altura inclinada -> centro de fase L1).
# Validada contra 11 conjuntos HGO (rovers 0.107 m -> 0.0996 m e bases 1.898..2.108 m)
# com erro residual maximo de 0.056 mm.
_V60_RAIO_INCLINADO_M = 0.0919
_V60_OFFSET_VERT_L1_M = 0.044853

_RE_DATE = re.compile(r"Date:\s*(\d{4})/(\d{1,2})/(\d{1,2})")
_RE_SERIAL_TS = re.compile(
    r"ID:\s*([^-]+)-\s*(\d{1,2})-\s*(\d{1,2}),\s*(\d{1,2}):\s*(\d{1,2})"
)


def _limpar_texto(raw: bytes) -> str:
    """Decodifica campos ASCII/Latin-1 do cabeçalho removendo padding 0x00/0xFF."""
    # Corta no primeiro byte nulo ou 0xFF, pois o header mistura ambos como padding.
    corte = len(raw)
    for marcador in (0x00, 0xFF):
        idx = raw.find(bytes((marcador,)))
        if idx != -1 and idx < corte:
            corte = idx
    return raw[:corte].decode("latin-1", errors="replace").strip(" \r\n\t")


def _parse_data_header(texto: str) -> Optional[date]:
    match = _RE_DATE.search(texto)
    if not match:
        return None
    try:
        ano, mes, dia = (int(g) for g in match.groups())
        return date(ano, mes, dia)
    except ValueError:
        return None


def _parse_serial_e_timestamp(
    texto: str, ano_referencia: Optional[int]
) -> tuple[Optional[str], Optional[datetime]]:
    match = _RE_SERIAL_TS.search(texto)
    if not match:
        return None, None
    serial = match.group(1).strip() or None
    if ano_referencia is None:
        return serial, None
    try:
        mes, dia, hora, minuto = (int(g) for g in match.groups()[1:])
        return serial, datetime(ano_referencia, mes, dia, hora, minuto)
    except ValueError:
        return serial, None


@dataclass(frozen=True)
class GnsHeader:
    """Metadados extraídos dos 672 bytes iniciais de um arquivo .GNS."""

    tamanho_arquivo: Optional[int]
    vazio_apenas_header: bool
    assinatura: str
    assinatura_valida: bool
    versao: str
    data_bruta: str
    data_header: Optional[str]
    latitude_rad: float
    longitude_rad: float
    latitude_deg: Optional[float]
    longitude_deg: Optional[float]
    altitude_m: Optional[float]
    coordenadas_validas: bool
    intervalo_ms: int
    intervalo_s: float
    campo_0x82: int
    modelo_curto: str
    tag_modelo: str
    serial_bruto: str
    serial: Optional[str]
    timestamp_header: Optional[str]
    submodelo: str
    fabricante: str
    bytes_nao_ff_reservados: int
    altura_antena_estimada_m: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        """Retorna representação serializável em JSON."""
        return asdict(self)


def estimar_altura_antena_m(
    campo_0x82: int,
    modelo_curto: str = "",
    submodelo: str = "",
) -> Optional[float]:
    """Converte a altura inclinada em mm (`campo_0x82`) para altura vertical até o centro de fase L1."""
    if campo_0x82 <= 0:
        return None
    mod = (modelo_curto or "").upper()
    sub = (submodelo or "").upper()
    if "V60" not in mod and sub != "V60":
        return None
    s_m = campo_0x82 / 1000.0
    if s_m <= _V60_RAIO_INCLINADO_M:
        return None
    return round(math.sqrt(s_m * s_m - _V60_RAIO_INCLINADO_M ** 2) + _V60_OFFSET_VERT_L1_M, 4)


def parse_header_gns(
    dados: Union[bytes, bytearray, memoryview],
    tamanho_arquivo: Optional[int] = None,
) -> GnsHeader:
    """Decodifica os primeiros 672 bytes de um arquivo .GNS.

    Args:
        dados: Buffer contendo pelo menos 672 bytes do início do arquivo.
        tamanho_arquivo: Tamanho total do arquivo em bytes (quando conhecido).

    Raises:
        ValueError: Se o buffer tiver menos de 672 bytes.
    """
    if len(dados) < HEADER_SIZE:
        raise ValueError(
            f"Arquivo/buffer menor que {HEADER_SIZE} bytes ({len(dados)} bytes)."
        )

    buf = memoryview(dados)[:HEADER_SIZE]

    assinatura_raw = bytes(buf[0x0000:0x0019])
    assinatura = _limpar_texto(assinatura_raw)
    assinatura_valida = assinatura_raw.startswith(HEADER_SIGNATURE + b"\x00")

    versao = _limpar_texto(bytes(buf[0x0019:0x0030]))
    data_bruta = _limpar_texto(bytes(buf[0x0031:0x0050]))
    data_obj = _parse_data_header(data_bruta)

    lat_rad, lon_rad, alt_raw = struct.unpack_from("<ddf", buf, 0x005A)
    intervalo_ms = struct.unpack_from("<H", buf, 0x006E)[0]
    campo_0x82 = struct.unpack_from("<H", buf, 0x0082)[0]

    lat_deg_raw = math.degrees(lat_rad) if math.isfinite(lat_rad) else math.nan
    lon_deg_raw = math.degrees(lon_rad) if math.isfinite(lon_rad) else math.nan

    coords_ok = (
        math.isfinite(lat_deg_raw)
        and math.isfinite(lon_deg_raw)
        and math.isfinite(alt_raw)
        and -90.0 <= lat_deg_raw <= 90.0
        and -180.0 <= lon_deg_raw <= 180.0
        and not (lat_deg_raw == 0.0 and lon_deg_raw == 0.0)
        and -1000.0 < alt_raw < 20000.0
    )

    modelo_curto = _limpar_texto(bytes(buf[0x008C:0x00A0]))
    tag_modelo = _limpar_texto(bytes(buf[0x00A0:0x00B0]))
    serial_bruto = _limpar_texto(bytes(buf[0x00B3:0x00DC]))
    serial, ts_header = _parse_serial_e_timestamp(
        serial_bruto, data_obj.year if data_obj else None
    )
    submodelo = _limpar_texto(bytes(buf[0x00E0:0x00E8]))
    fabricante = _limpar_texto(bytes(buf[0x00E8:0x00FC]))

    reservado = bytes(buf[0x00FC:0x02A0])
    bytes_nao_ff_reservados = len(reservado) - reservado.count(0xFF)
    altura_antena = estimar_altura_antena_m(campo_0x82, modelo_curto, submodelo)

    vazio = tamanho_arquivo == HEADER_SIZE if tamanho_arquivo is not None else False

    return GnsHeader(
        tamanho_arquivo=tamanho_arquivo,
        vazio_apenas_header=vazio,
        assinatura=assinatura,
        assinatura_valida=assinatura_valida,
        versao=versao,
        data_bruta=data_bruta,
        data_header=data_obj.isoformat() if data_obj else None,
        latitude_rad=lat_rad,
        longitude_rad=lon_rad,
        latitude_deg=round(lat_deg_raw, 8) if coords_ok else None,
        longitude_deg=round(lon_deg_raw, 8) if coords_ok else None,
        altitude_m=round(float(alt_raw), 3) if coords_ok else None,
        coordenadas_validas=coords_ok,
        intervalo_ms=intervalo_ms,
        intervalo_s=intervalo_ms / 1000.0,
        campo_0x82=campo_0x82,
        modelo_curto=modelo_curto,
        tag_modelo=tag_modelo,
        serial_bruto=serial_bruto,
        serial=serial,
        timestamp_header=ts_header.isoformat() if ts_header else None,
        submodelo=submodelo,
        fabricante=fabricante,
        bytes_nao_ff_reservados=bytes_nao_ff_reservados,
        altura_antena_estimada_m=altura_antena,
    )


def ler_header_gns(caminho: Union[str, Path]) -> GnsHeader:
    """Lê apenas os 672 bytes iniciais de um arquivo .GNS no disco."""
    path = Path(caminho)
    tamanho = path.stat().st_size
    with path.open("rb") as fh:
        cabecalho = fh.read(HEADER_SIZE)
    return parse_header_gns(cabecalho, tamanho_arquivo=tamanho)


if __name__ == "__main__":
    import json
    import sys

    alvos = sys.argv[1:]
    if not alvos:
        print("Uso: python gns_header.py <arquivo_ou_pasta.GNS> [...]")
        sys.exit(1)

    for alvo in alvos:
        p = Path(alvo)
        arquivos = sorted(p.glob("*.GNS")) if p.is_dir() else [p]
        for arq in arquivos:
            try:
                header = ler_header_gns(arq)
                print(f"=== {arq.name} ===")
                print(json.dumps(header.to_dict(), ensure_ascii=False, indent=2))
            except Exception as exc:
                print(f"=== {arq.name} (ERRO: {exc}) ===")
