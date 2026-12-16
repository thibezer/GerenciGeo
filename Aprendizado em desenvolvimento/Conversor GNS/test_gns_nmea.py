"""Testes unitários para o leitor NMEA e triagem Base x Rover (`gns_nmea.py`)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gns_nmea import (
    GnsTriagem,
    _dm_para_graus,
    analisar_arquivo_gns,
    analisar_nmea_gns,
    cruzar_bases_e_rovers,
    latlon_para_utm22s,
    verificar_checksum_nmea,
)
from gns_header import parse_header_gns
from test_gns_header import _montar_header_sintetico


class TestGnsNmea(unittest.TestCase):
    def test_checksum_nmea_valido_e_invalido(self) -> None:
        valida = b"$GNZDA,135117.02,07,03,2026,00,00*78"
        invalida = b"$GNZDA,135117.02,07,03,2026,00,00*00"
        self.assertTrue(verificar_checksum_nmea(valida))
        self.assertFalse(verificar_checksum_nmea(invalida))

    def test_utm22s_bate_com_referencia_anibal(self) -> None:
        e, n = latlon_para_utm22s(-24.1639176, -53.8133672)
        self.assertAlmostEqual(e, 214136.11, delta=0.1)
        self.assertAlmostEqual(n, 7324750.81, delta=0.1)

    def test_detecta_gaps_e_metricas(self) -> None:
        def _nmea(corpo: bytes) -> bytes:
            cs = 0
            for b in corpo:
                cs ^= b
            return b"$" + corpo + f"*{cs:02X}\r\n".encode("ascii")

        header = bytes(_montar_header_sintetico())
        # 3 sentenças ZDA: 10:00:00 -> 10:00:05 (ok) -> 10:00:25 (gap de 20s)
        s1 = _nmea(b"GNZDA,100000.00,18,02,2026,00,00")
        s2 = _nmea(b"GNZDA,100005.00,18,02,2026,00,00")
        s3 = _nmea(b"GNZDA,100025.00,18,02,2026,00,00")
        gga = _nmea(
            b"GNGGA,100000.00,2409.83018960,S,05348.54472430,W,1,22,0.6,279.612,M,2.440,M,,"
        )
        resumo = analisar_nmea_gns(header + s1 + gga + s2 + s3, nominal_s=5.0)

        self.assertEqual(resumo.epocas_zda, 3)
        self.assertEqual(resumo.epocas_gga, 1)
        self.assertEqual(resumo.gaps_count, 1)
        self.assertEqual(resumo.maior_gap_s, 20.0)
        self.assertEqual(resumo.sats_med, 22.0)
        self.assertEqual(resumo.hdop_med, 0.6)
        self.assertEqual(resumo.geoid_sep_med_m, 2.44)
        self.assertAlmostEqual(resumo.alt_elipsoidal_med_m or 0.0, 282.052, places=3)

    def test_dm_para_graus_rejeita_string_curta(self) -> None:
        self.assertIsNone(_dm_para_graus("1.5", "S"))
        self.assertIsNone(_dm_para_graus(".5", "W"))

    def test_pareamento_atravessa_meia_noite_utc(self) -> None:
        def _nmea(corpo: bytes) -> bytes:
            cs = 0
            for b in corpo:
                cs ^= b
            return b"$" + corpo + f"*{cs:02X}\r\n".encode("ascii")

        hdr = bytes(_montar_header_sintetico())
        base_nmea = b"".join(
            _nmea(f"GNZDA,23{50+i:02d}00.00,10,04,2026,00,00".encode("ascii"))
            for i in range(6)
        ) + b"".join(
            _nmea(f"GNZDA,00{i*2:02d}00.00,11,04,2026,00,00".encode("ascii"))
            for i in range(6)
        )
        rov_nmea = b"".join(
            _nmea(f"GNZDA,000{i}00.00,11,04,2026,00,00".encode("ascii"))
            for i in range(1, 6)
        ) * 2
        b_tri = GnsTriagem(
            arquivo="base_noite.GNS",
            status="OK",
            header=parse_header_gns(hdr, 2000),
            nmea=analisar_nmea_gns(hdr + base_nmea),
        )
        r_tri = GnsTriagem(
            arquivo="rov_madrugada.GNS",
            status="OK",
            header=parse_header_gns(hdr, 2000),
            nmea=analisar_nmea_gns(hdr + rov_nmea),
        )
        cruz = cruzar_bases_e_rovers([b_tri], [r_tri])
        self.assertEqual(cruz["ranking_bases"][0]["rovers_cobertos"], 1)
        self.assertTrue(cruz["pareamento_rovers"][0]["melhor_base"]["cobre_100"])

    def test_cruzamento_real_arquivos_pra_teste(self) -> None:
        raiz = Path(__file__).resolve().parent / "Arquivos pra teste"
        if not raiz.exists():
            self.skipTest("Pasta 'Arquivos pra teste' não encontrada.")

        bases = [analisar_arquivo_gns(a) for a in sorted((raiz / "1. Base").glob("*.GNS"))]
        rovers = [analisar_arquivo_gns(a) for a in sorted((raiz / "2. Rover").glob("*.GNS"))]
        cruzamento = cruzar_bases_e_rovers(bases, rovers)

        por_base = {b["base"]: b for b in cruzamento["ranking_bases"]}
        self.assertEqual(por_base["0703.GNS"]["pct_cobertura"], 100.0)
        self.assertEqual(por_base["0703.GNS"]["rovers_cobertos"], 15)
        self.assertEqual(por_base["anibal.GNS"]["rovers_cobertos"], 18)
        self.assertEqual(por_base["anibal.GNS"]["rovers_descobertos"], ["m8552gxh.GNS"])


if __name__ == "__main__":
    unittest.main()
