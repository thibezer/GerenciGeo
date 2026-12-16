"""Testes unitários para o parser de cabeçalho .GNS (`gns_header.py`)."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gns_header import HEADER_SIGNATURE, HEADER_SIZE, ler_header_gns, parse_header_gns


def _montar_header_sintetico(
    *,
    lat_deg: float = -23.7782682,
    lon_deg: float = -53.38396929,
    alt_m: float = 431.789,
    intervalo_ms: int = 5000,
    serial_str: bytes = b"ID:1102125326- 6-16,16: 8\r\n",
) -> bytearray:
    buf = bytearray([0xFF] * HEADER_SIZE)
    buf[0x0000 : 0x0000 + len(HEADER_SIGNATURE) + 1] = HEADER_SIGNATURE + b"\x00"
    ver = b"ver 90.0\r\n\x00"
    buf[0x0019 : 0x0019 + len(ver)] = ver
    dt = b"Date:2026/6/16\x00"
    buf[0x0031 : 0x0031 + len(dt)] = dt

    struct.pack_into(
        "<ddf", buf, 0x005A, math.radians(lat_deg), math.radians(lon_deg), alt_m
    )
    struct.pack_into("<H", buf, 0x006E, intervalo_ms)
    struct.pack_into("<H", buf, 0x0082, 1948)

    modelo = b"HITV60\x00"
    buf[0x008C : 0x008C + len(modelo)] = modelo
    tag = b"[V60]"
    buf[0x00A0 : 0x00A0 + len(tag)] = tag
    buf[0x00B3 : 0x00B3 + len(serial_str)] = serial_str
    sub = b"V60"
    buf[0x00E0 : 0x00E0 + len(sub)] = sub
    fab = b"HITARGET"
    buf[0x00E8 : 0x00E8 + len(fab)] = fab
    return buf


class TestGnsHeader(unittest.TestCase):
    def test_header_sintetico_valido_com_espaco_no_minuto(self) -> None:
        buf = _montar_header_sintetico()
        h = parse_header_gns(bytes(buf), tamanho_arquivo=5116320)

        self.assertTrue(h.assinatura_valida)
        self.assertFalse(h.vazio_apenas_header)
        self.assertEqual(h.data_header, "2026-06-16")
        self.assertEqual(h.serial, "1102125326")
        self.assertEqual(h.timestamp_header, "2026-06-16T16:08:00")
        self.assertTrue(h.coordenadas_validas)
        self.assertAlmostEqual(h.latitude_deg or 0.0, -23.7782682, places=6)
        self.assertAlmostEqual(h.longitude_deg or 0.0, -53.38396929, places=6)
        self.assertAlmostEqual(h.altitude_m or 0.0, 431.789, places=2)
        self.assertEqual(h.intervalo_ms, 5000)
        self.assertEqual(h.modelo_curto, "HITV60")
        self.assertEqual(h.fabricante, "HITARGET")
        self.assertEqual(h.bytes_nao_ff_reservados, 0)
        self.assertAlmostEqual(h.altura_antena_estimada_m or 0.0, 1.9907, places=4)

    def test_altura_antena_estimada_v60(self) -> None:
        h_rover = parse_header_gns(
            bytes(_montar_header_sintetico(campo_0x82=107)) if False else bytes(self._header_com_0x82(107))
        )
        self.assertAlmostEqual(h_rover.altura_antena_estimada_m or 0.0, 0.0996, delta=0.0002)
        h_base = parse_header_gns(bytes(self._header_com_0x82(1938)))
        self.assertAlmostEqual(h_base.altura_antena_estimada_m or 0.0, 1.9807, places=4)

    def _header_com_0x82(self, valor: int) -> bytearray:
        buf = _montar_header_sintetico()
        struct.pack_into("<H", buf, 0x0082, valor)
        return buf

    def test_arquivo_vazio_672_bytes(self) -> None:
        buf = _montar_header_sintetico()
        h = parse_header_gns(bytes(buf), tamanho_arquivo=672)
        self.assertTrue(h.vazio_apenas_header)

    def test_arquivo_truncado_lanca_erro(self) -> None:
        with self.assertRaises(ValueError):
            parse_header_gns(b"ZHD" * 10, tamanho_arquivo=30)

    def test_coordenadas_invalidas_sao_marcadas(self) -> None:
        buf = _montar_header_sintetico(lat_deg=-229.1831, lon_deg=0.0)
        h = parse_header_gns(bytes(buf), tamanho_arquivo=1000)
        self.assertFalse(h.coordenadas_validas)
        self.assertIsNone(h.latitude_deg)
        self.assertIsNone(h.longitude_deg)
        self.assertIsNone(h.altitude_m)

    def test_serial_com_espaco_em_mes_e_dia(self) -> None:
        buf = _montar_header_sintetico(serial_str=b"ID:1102125326- 3- 7,13:51\r\n")
        h = parse_header_gns(bytes(buf), tamanho_arquivo=5221902)
        self.assertEqual(h.serial, "1102125326")
        self.assertEqual(h.timestamp_header, "2026-03-07T13:51:00")

    def test_arquivo_real_16062026(self) -> None:
        amostra = Path(
            r"D:\Programação\GerenciGeo\Arquivos de teste\16062026.GNS"
        )
        if not amostra.exists():
            self.skipTest("Arquivo de teste 16062026.GNS não encontrado.")
        h = ler_header_gns(amostra)
        self.assertTrue(h.assinatura_valida)
        self.assertEqual(h.serial, "1102125326")
        self.assertEqual(h.timestamp_header, "2026-06-16T16:08:00")
        self.assertTrue(h.coordenadas_validas)


if __name__ == "__main__":
    unittest.main()
