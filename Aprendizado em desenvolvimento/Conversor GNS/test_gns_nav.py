"""Testes unitários para decodificação de navegação (`gns_nav.py`) e fluxo unificado (`conversor_gns.py`)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conversor_gns import converter_gns_para_rinex
from gns_nav import decodificar_navegacao_gns, exportar_rinex_nav_211
from test_gns_header import _montar_header_sintetico


class TestGnsNav(unittest.TestCase):
    def setUp(self) -> None:
        self.raiz_teste = Path(__file__).resolve().parent / "Arquivos pra teste"

    def test_decodifica_navegacao_0703_multiconstelacao(self) -> None:
        arq = self.raiz_teste / "1. Base" / "0703.GNS"
        if not arq.exists():
            self.skipTest("Arquivo 0703.GNS não encontrado.")

        nav = decodificar_navegacao_gns(arq)
        self.assertIsNotNone(nav.ion_utc)
        self.assertEqual(nav.ion_utc.leap_seconds, 18)  # type: ignore[union-attr]
        self.assertEqual(len(nav.gps), 27)
        self.assertEqual(len(nav.glonass), 64)
        self.assertGreater(len(nav.galileo), 0)
        self.assertGreater(len(nav.beidou), 0)

    def test_ura_gps_anibal_bate_com_hgo(self) -> None:
        arq = self.raiz_teste / "1. Base" / "anibal.GNS"
        if not arq.exists():
            self.skipTest("Arquivo anibal.GNS não encontrado.")

        nav = decodificar_navegacao_gns(arq)
        self.assertEqual(len(nav.gps), 29)
        g23 = [e for e in nav.gps if e.prn == 23 and e.toe == 302400]
        self.assertEqual(len(g23), 1)
        self.assertEqual(g23[0].ura_m, 2.8)

    def test_fluxo_unificado_rejeita_vazio_672(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            vazio = Path(tmpdir) / "vazio.GNS"
            vazio.write_bytes(bytes(_montar_header_sintetico()))
            res = converter_gns_para_rinex(vazio, tmpdir)
            self.assertFalse(res.sucesso)
            self.assertEqual(res.status, "VAZIO_APENAS_HEADER")

    def test_fluxo_unificado_gera_o_n_g_completo(self) -> None:
        arq = self.raiz_teste / "1. Base" / "B030710.GNS"
        if not arq.exists():
            self.skipTest("Arquivo B030710.GNS não encontrado.")

        with tempfile.TemporaryDirectory() as tmpdir:
            res = converter_gns_para_rinex(arq, tmpdir, altura_antena_m=1.9807)
            self.assertTrue(res.sucesso)
            self.assertEqual(res.total_epocas, 13)
            self.assertTrue(Path(res.rinex_obs or "").exists())
            self.assertTrue(Path(res.rinex_nav_gps or "").exists())
            self.assertTrue(Path(res.rinex_nav_glo or "").exists())


if __name__ == "__main__":
    unittest.main()
