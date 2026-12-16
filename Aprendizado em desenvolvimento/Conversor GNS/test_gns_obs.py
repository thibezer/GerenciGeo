"""Testes unitários para o decodificador binário de observações .GNS (`gns_obs.py`)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gns_obs import (
    _arredondar_epoca_rinex,
    decodificar_observacoes_gns,
    exportar_rinex_211,
    exportar_rinex_304,
)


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

    def test_glonass_l2_ca_exportado_e_altura_automatica(self) -> None:
        arq_base = self.raiz_teste / "1. Base" / "0703.GNS"
        arq_rov = self.raiz_teste / "2. Rover" / "riio9.GNS"
        if not (arq_base.exists() and arq_rov.exists()):
            self.skipTest("Arquivos de teste 0703.GNS / riio9.GNS não encontrados.")

        with tempfile.TemporaryDirectory() as tmpdir:
            out_b = Path(tmpdir) / "0703.26o"
            exportar_rinex_211(arq_base, out_b)
            txt_b = out_b.read_text(encoding="ascii")
            self.assertIn("        1.9807        0.0000        0.0000                  ANTENNA: DELTA H/E/N", txt_b)
            self.assertIn("TIME OF LAST OBS", txt_b)

            out_r = Path(tmpdir) / "riio9.26o"
            exportar_rinex_211(arq_rov, out_r)
            txt_r = out_r.read_text(encoding="ascii")
            # R02 na época 12:22:55 possui apenas L2 C/A (codigo=0) e deve emitir L2 não nulo
            self.assertIn("87694385.576", txt_r)

    def test_doppler_sinal_consistente_com_derivada_fase(self) -> None:
        arq = self.raiz_teste / "1. Base" / "anibcat.GNS"
        if not arq.exists():
            self.skipTest("Arquivo anibcat.GNS não encontrado.")
        obs = decodificar_observacoes_gns(arq)
        ep0, ep1 = obs.epocas[0], obs.epocas[1]
        dt_s = (ep1.tow_ms - ep0.tow_ms) / 1000.0
        sats1 = {sv.sat_id: sv for sv in ep1.satelites}
        comparados = 0
        for sv0 in ep0.satelites:
            sv1 = sats1.get(sv0.sat_id)
            if not sv1:
                continue
            d0 = sv0.sinais[0].doppler_hz
            l0 = sv0.sinais[0].fase_ciclos
            l1 = sv1.sinais[0].fase_ciclos
            if d0 is not None and l0 is not None and l1 is not None and abs(d0) > 50:
                dl_dt = (l1 - l0) / dt_s
                self.assertEqual(d0 > 0, dl_dt > 0)
                comparados += 1
        self.assertGreater(comparados, 0)

    def test_arredondamento_epoca_rinex_evita_60_segundos(self) -> None:
        dt = datetime(2026, 3, 7, 13, 59, 59, 999_999, tzinfo=timezone.utc)
        dt_adj, sec = _arredondar_epoca_rinex(dt)
        self.assertLess(sec, 60.0)
        self.assertEqual(dt_adj.minute, 59)
        self.assertEqual(f"{sec:11.7f}".strip(), "59.9999990")

    def test_exportar_rinex_304_multiconstelacao(self) -> None:
        arq = self.raiz_teste / "1. Base" / "B030710.GNS"
        if not arq.exists():
            self.skipTest("Arquivo B030710.GNS não encontrado.")
        with tempfile.TemporaryDirectory() as tmpdir:
            saida = Path(tmpdir) / "B030710.26o"
            exportar_rinex_304(arq, saida)
            texto = saida.read_text(encoding="ascii")
            self.assertIn("     3.04           OBSERVATION DATA    M: Mixed", texto)
            self.assertIn("SYS / # / OBS TYPES", texto)
            self.assertIn("> 2026 03 07 13 47 20.0000000", texto)
            self.assertRegex(texto, r"(?m)^E\d{2}")
            self.assertRegex(texto, r"(?m)^C\d{2}")


if __name__ == "__main__":
    unittest.main()
