"""Testes unitários para o decodificador binário de observações .GNS (`gns_obs.py`)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gns_obs import decodificar_observacoes_gns, exportar_rinex_211


class TestGnsObs(unittest.TestCase):
    def setUp(self) -> None:
        self.raiz_teste = Path(__file__).resolve().parent / "Arquivos pra teste"

    def test_decodifica_b030710_13_epocas(self) -> None:
        arq = self.raiz_teste / "1. Base" / "B030710.GNS"
        if not arq.exists():
            self.skipTest("Arquivo B030710.GNS não encontrado.")

        obs = decodificar_observacoes_gns(arq)
        self.assertEqual(len(obs.epocas), 13)
        self.assertEqual(obs.intervalo_real_s, 1.0)
        self.assertIn("G", obs.constelacoes_presentes)
        self.assertIn("R", obs.constelacoes_presentes)
        self.assertIn("E", obs.constelacoes_presentes)
        self.assertIn("C", obs.constelacoes_presentes)
        self.assertEqual(obs.epocas[0].timestamp_gps.strftime("%Y-%m-%d %H:%M:%S"), "2026-03-07 13:47:20")
        self.assertEqual(obs.epocas[-1].timestamp_gps.strftime("%Y-%m-%d %H:%M:%S"), "2026-03-07 13:47:32")

    def test_decodifica_anibcat_com_doppler(self) -> None:
        arq = self.raiz_teste / "1. Base" / "anibcat.GNS"
        if not arq.exists():
            self.skipTest("Arquivo anibcat.GNS não encontrado.")

        obs = decodificar_observacoes_gns(arq)
        self.assertEqual(len(obs.epocas), 28)
        self.assertTrue(obs.tem_doppler)
        sv0 = obs.epocas[0].satelites[0]
        self.assertIsNotNone(sv0.sinais[0].doppler_hz)

    def test_decodifica_riio1_com_extensao_0x12(self) -> None:
        arq = self.raiz_teste / "2. Rover" / "riio1.GNS"
        if not arq.exists():
            self.skipTest("Arquivo riio1.GNS não encontrado.")

        obs = decodificar_observacoes_gns(arq)
        self.assertEqual(len(obs.epocas), 81)

    def test_exportar_rinex_211_gera_arquivo_valido(self) -> None:
        arq = self.raiz_teste / "1. Base" / "B030710.GNS"
        if not arq.exists():
            self.skipTest("Arquivo B030710.GNS não encontrado.")

        with tempfile.TemporaryDirectory() as tmpdir:
            saida = Path(tmpdir) / "B030710.26o"
            exportar_rinex_211(arq, saida, altura_antena_m=1.9807)
            texto = saida.read_text(encoding="ascii")
            self.assertIn("2.11           OBSERVATION DATA", texto)
            self.assertIn("END OF HEADER", texto)
            self.assertIn(" 26  3  7 13 47 20.0000000", texto)
            self.assertIn(" 26  3  7 13 47 32.0000000", texto)


if __name__ == "__main__":
    unittest.main()
