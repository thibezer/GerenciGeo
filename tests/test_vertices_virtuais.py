"""
tests/test_vertices_virtuais.py
Testes unitários rigorosos para o motor analítico de vértices virtuais (PA1/PA2).
Norma Técnica INCRA / SIGEF (3ª Edição) - SIRGAS 2000.
"""

import math
import unittest
import numpy as np

from services.processamento.vertices_virtuais import (
    MotorVerticesVirtuais,
    PontoApoio,
    LadoOffset,
    ResultadoVerticeVirtual,
)


class TestMotorVerticesVirtuais(unittest.TestCase):

    def setUp(self):
        # Eixo Norte-Sul ao longo de E = 500000.0, de N = 7000000.0 até N = 7001000.0
        self.eixo_1 = PontoApoio(
            nome="E01",
            este=500000.0,
            norte=7000000.0,
            altitude=500.0,
            sigma_este=0.02,
            sigma_norte=0.02,
            sigma_altitude=0.03,
        )
        self.eixo_2 = PontoApoio(
            nome="E02",
            este=500000.0,
            norte=7001000.0,
            altitude=510.0,
            sigma_este=0.02,
            sigma_norte=0.02,
            sigma_altitude=0.03,
        )

        # Divisa Leste-Oeste em N = 7000500.0, de E = 500200.0 até E = 500100.0 avançando em direção ao eixo
        self.divisa_1 = PontoApoio(
            nome="M01",
            este=500200.0,
            norte=7000500.0,
            altitude=520.0,
            sigma_este=0.015,
            sigma_norte=0.015,
            sigma_altitude=0.02,
        )
        self.divisa_2 = PontoApoio(
            nome="M02",
            este=500100.0,
            norte=7000500.0,
            altitude=510.0,
            sigma_este=0.015,
            sigma_norte=0.015,
            sigma_altitude=0.02,
        )

    def test_pa1_offset_lateralidade(self):
        """Valida que o offset lateral à direita e à esquerda é aplicado corretamente."""
        p1 = np.array([500000.0, 7000000.0])
        p2 = np.array([500000.0, 7001000.0])
        distancia = 20.0  # 20 metros de faixa

        # Direita: no sentido Sul->Norte, direita é Este positivo (+20m no E)
        off1_dir, off2_dir = MotorVerticesVirtuais._calcular_offset_pa1(p1, p2, distancia, LadoOffset.DIREITA)
        self.assertAlmostEqual(off1_dir[0], 500020.0, places=3)
        self.assertAlmostEqual(off1_dir[1], 7000000.0, places=3)
        self.assertAlmostEqual(off2_dir[0], 500020.0, places=3)
        self.assertAlmostEqual(off2_dir[1], 7001000.0, places=3)

        # Esquerda: no sentido Sul->Norte, esquerda é Este negativo (-20m no E)
        off1_esq, off2_esq = MotorVerticesVirtuais._calcular_offset_pa1(p1, p2, distancia, LadoOffset.ESQUERDA)
        self.assertAlmostEqual(off1_esq[0], 499980.0, places=3)
        self.assertAlmostEqual(off1_esq[1], 7000000.0, places=3)
        self.assertAlmostEqual(off2_esq[0], 499980.0, places=3)
        self.assertAlmostEqual(off2_esq[1], 7001000.0, places=3)

    def test_combo_pa1_pa2_calculo_ortogonal(self):
        """Valida cálculo conjugado PA1 + PA2 com ângulo ortogonal (90 graus)."""
        resultado = MotorVerticesVirtuais.calcular_combo_pa1_pa2(
            eixo_1=self.eixo_1,
            eixo_2=self.eixo_2,
            divisa_1=self.divisa_1,
            divisa_2=self.divisa_2,
            largura_faixa=25.0,  # 25 m à direita
            lado=LadoOffset.DIREITA,
            nome_vertice="V01",
        )

        self.assertEqual(resultado.nome, "V01")
        self.assertEqual(resultado.tipo_ponto, "V")
        self.assertEqual(resultado.metodo, "PA2")  # Manual SIGEF Tab. 7: interseção de retas

        # Ponto esperado: E = 500025.0, N = 7000500.0
        self.assertAlmostEqual(resultado.este, 500025.0, places=3)
        self.assertAlmostEqual(resultado.norte, 7000500.0, places=3)
        self.assertAlmostEqual(resultado.angulo_intersecao_graus, 90.0, places=1)

        # Interpolação altimétrica:
        # M01 (E=500200, alt=520) -> M02 (E=500100, alt=510)
        # Declividade: -10m em 100m = -0.1m/m
        # V01 está em E=500025, logo 75m além de M02 -> alt = 510 - 7.5 = 502.5
        self.assertAlmostEqual(resultado.altitude, 502.5, places=2)

        # Precisão deve estar dentro do limite do INCRA (<= 0.50m)
        self.assertTrue(resultado.conforme_norma_incra)
        self.assertLessEqual(resultado.sigma_planimetrico, 0.50)
        # Cálculo dentro da norma, mas a divisa é extrapolada (t=1.75): só o aviso de extrapolação
        self.assertIn("fora do segmento da divisa", resultado.alerta)
        self.assertNotIn("excede", resultado.alerta)

    def test_pa2_puro_sem_extrapolacao_nao_gera_alerta(self):
        """Cruzamento dentro dos dois segmentos não gera alerta."""
        r = MotorVerticesVirtuais.calcular_pa2_puro(
            PontoApoio("A1", 0.0, 0.0, 100.0, 0.02, 0.02, 0.03),
            PontoApoio("A2", 100.0, 100.0, 100.0, 0.02, 0.02, 0.03),
            PontoApoio("B1", 0.0, 100.0, 100.0, 0.02, 0.02, 0.03),
            PontoApoio("B2", 100.0, 0.0, 100.0, 0.02, 0.02, 0.03),
            nome_vertice="V-01",
        )
        self.assertEqual(r.alerta, "")

    def test_pa2_puro_extrapolado_gera_alerta(self):
        """Cruzamento fora dos segmentos medidos avisa sobre extrapolação."""
        r = MotorVerticesVirtuais.calcular_pa2_puro(
            PontoApoio("A1", 0.0, 0.0, 100.0, 0.02, 0.02, 0.03),
            PontoApoio("A2", 10.0, 10.0, 100.0, 0.02, 0.02, 0.03),
            PontoApoio("B1", 0.0, 100.0, 100.0, 0.02, 0.02, 0.03),
            PontoApoio("B2", 100.0, 0.0, 100.0, 0.02, 0.02, 0.03),
            nome_vertice="V-01",
        )
        self.assertIn("fora do segmento da Linha 1", r.alerta)

    def test_offset_canto_propaga_incerteza_dos_tres_pontos(self):
        """Canto de offset usa LPV dos 3 pontos de apoio, não só o σ do ponto central."""
        pts = [
            PontoApoio("P1", 0.0, 0.0, 10.0, 0.05, 0.05, 0.03),
            PontoApoio("P2", 100.0, 0.0, 10.0, 0.05, 0.05, 0.03),
            PontoApoio("P3", 100.0, 100.0, 10.0, 0.05, 0.05, 0.03),
        ]
        res = MotorVerticesVirtuais.calcular_offset_polilinha(pts, 10.0, LadoOffset.ESQUERDA)
        canto = res[1]
        self.assertEqual(canto.metodo, "PA1")  # Manual SIGEF Tab. 7: paralela; código único por vértice
        simples = math.hypot(0.05, 0.02)
        self.assertGreater(canto.sigma_este, 0.02)
        self.assertNotAlmostEqual(canto.sigma_este, simples, places=3)
        self.assertNotAlmostEqual(canto.sigma_norte, simples, places=3)

    def test_pa2_puro_intersecao(self):
        """Valida PA2 puro (cruzamento direto de 2 alinhamentos)."""
        # Reta 1: (0, 0) -> (100, 100)  [diagonal 45 graus]
        # Reta 2: (0, 100) -> (100, 0)  [diagonal cruzada]
        # Interseção esperada: (50, 50)
        r1_p1 = PontoApoio("A1", 0.0, 0.0, 100.0, 0.02, 0.02, 0.03)
        r1_p2 = PontoApoio("A2", 100.0, 100.0, 110.0, 0.02, 0.02, 0.03)
        r2_p1 = PontoApoio("B1", 0.0, 100.0, 100.0, 0.02, 0.02, 0.03)
        r2_p2 = PontoApoio("B2", 100.0, 0.0, 110.0, 0.02, 0.02, 0.03)

        res = MotorVerticesVirtuais.calcular_pa2_puro(
            r1_p1, r1_p2, r2_p1, r2_p2, nome_vertice="V_CRUZ"
        )

        self.assertAlmostEqual(res.este, 50.0, places=3)
        self.assertAlmostEqual(res.norte, 50.0, places=3)
        self.assertAlmostEqual(res.angulo_intersecao_graus, 90.0, places=1)
        self.assertEqual(res.metodo, "PA2")
        self.assertTrue(res.conforme_norma_incra)

    def test_alerta_tolerancia_incra_quando_precisao_ruim(self):
        """Verifica se o alerta do INCRA é disparado quando a precisão dos apoios é muito alta."""
        ruim_e1 = PontoApoio("E01", 500000.0, 7000000.0, 500.0, 0.85, 0.85, 0.90)
        ruim_e2 = PontoApoio("E02", 500000.0, 7001000.0, 510.0, 0.85, 0.85, 0.90)

        resultado = MotorVerticesVirtuais.calcular_combo_pa1_pa2(
            eixo_1=ruim_e1,
            eixo_2=ruim_e2,
            divisa_1=self.divisa_1,
            divisa_2=self.divisa_2,
            largura_faixa=20.0,
            lado=LadoOffset.DIREITA,
            nome_vertice="V_RUIM",
        )

        self.assertFalse(resultado.conforme_norma_incra)
        self.assertGreater(resultado.sigma_planimetrico, 0.50)
        self.assertIn("excede o limite regulamentar do INCRA", resultado.alerta)

    def test_rejeicao_retas_paralelas(self):
        """Valida que retas paralelas disparam ValueError."""
        paralela_1 = PontoApoio("P1", 500000.0, 7000000.0, 500.0, 0.02, 0.02, 0.02)
        paralela_2 = PontoApoio("P2", 500000.0, 7001000.0, 500.0, 0.02, 0.02, 0.02)
        paralela_3 = PontoApoio("P3", 500050.0, 7000000.0, 500.0, 0.02, 0.02, 0.02)
        paralela_4 = PontoApoio("P4", 500050.0, 7001000.0, 500.0, 0.02, 0.02, 0.02)

        with self.assertRaises(ValueError) as ctx:
            MotorVerticesVirtuais.calcular_pa2_puro(paralela_1, paralela_2, paralela_3, paralela_4)
        self.assertIn("paralelos ou coincidentes", str(ctx.exception))

    def test_rejeicao_angulo_muito_agudo(self):
        """Valida que ângulos de interseção < 1 grau disparam exceção de instabilidade numérica."""
        # Alinhamento 1: (0, 0) -> (1000, 0) [Eixo X]
        # Alinhamento 2: (0, 0.001) -> (1000, 0.005) [Quase colinear, angulo ~ 0.0002 rad << 1 grau]
        p1 = PontoApoio("A1", 0.0, 0.0, 100.0, 0.02, 0.02, 0.02)
        p2 = PontoApoio("A2", 1000.0, 0.0, 100.0, 0.02, 0.02, 0.02)
        p3 = PontoApoio("B1", 0.0, 0.01, 100.0, 0.02, 0.02, 0.02)
        p4 = PontoApoio("B2", 1000.0, 0.05, 100.0, 0.02, 0.02, 0.02)

        with self.assertRaises(ValueError) as ctx:
            MotorVerticesVirtuais.calcular_pa2_puro(p1, p2, p3, p4)
        self.assertIn("Ângulo de interseção muito agudo", str(ctx.exception))

    def test_rejeicao_eixo_coincidente(self):
        """Valida que eixo com vértices coincidentes dispara ValueError."""
        p_coincidente = PontoApoio("E01", 500000.0, 7000000.0, 500.0, 0.02, 0.02, 0.02)
        with self.assertRaises(ValueError) as ctx:
            MotorVerticesVirtuais.calcular_combo_pa1_pa2(
                eixo_1=p_coincidente,
                eixo_2=p_coincidente,
                divisa_1=self.divisa_1,
                divisa_2=self.divisa_2,
                largura_faixa=20.0,
                lado=LadoOffset.DIREITA,
            )
        self.assertIn("coincidentes", str(ctx.exception))

    def test_calcular_offset_polilinha_lote(self):
        """Valida deslocamento de polilinha com 3 vértices (estilo OFFSET AutoCAD com canto intermediário)."""
        # Traçado em "L": (500000, 7000000) -> (500000, 7000100) -> (500100, 7000100)
        p1 = PontoApoio("P1", 500000.0, 7000000.0, 500.0, 0.02, 0.02, 0.02)
        p2 = PontoApoio("P2", 500000.0, 7000100.0, 505.0, 0.02, 0.02, 0.02)
        p3 = PontoApoio("P3", 500100.0, 7000100.0, 510.0, 0.02, 0.02, 0.02)

        # Offset de 10m à direita (no sentido de avanço)
        resultados = MotorVerticesVirtuais.calcular_offset_polilinha(
            pontos=[p1, p2, p3],
            distancia=10.0,
            lado=LadoOffset.DIREITA,
            prefixo_nome="V",
        )

        self.assertEqual(len(resultados), 3)
        self.assertEqual(resultados[0].nome, "V-01")
        self.assertEqual(resultados[1].nome, "V-02")
        self.assertEqual(resultados[2].nome, "V-03")

        # P1: deslocado 10m para a direita (Este + 10): E=500010, N=7000000
        self.assertAlmostEqual(resultados[0].este, 500010.0, places=2)
        self.assertAlmostEqual(resultados[0].norte, 7000000.0, places=2)

        # P2: canto em 90 graus. A interseção das duas paralelas deve cair em E=500010, N=7000090
        self.assertAlmostEqual(resultados[1].este, 500010.0, places=2)
        self.assertAlmostEqual(resultados[1].norte, 7000090.0, places=2)

        # P3: final do segmento Leste com offset 10m à direita (Sul, Norte - 10): E=500100, N=7000090
        self.assertAlmostEqual(resultados[2].este, 500100.0, places=2)
        self.assertAlmostEqual(resultados[2].norte, 7000090.0, places=2)

        # Todos devem ser do tipo V e conformes com a norma INCRA
        for r in resultados:
            self.assertEqual(r.tipo_ponto, "V")
            self.assertTrue(r.conforme_norma_incra)
            self.assertLessEqual(r.sigma_planimetrico, 0.50)


    def test_offset_polilinha_miter_limit_em_curva_aguda(self):
        p1 = PontoApoio('P1', 500000.0, 7000000.0, 500.0, 0.02, 0.02, 0.02)
        p2 = PontoApoio('P2', 500000.0, 7000100.0, 505.0, 0.02, 0.02, 0.02)
        p3 = PontoApoio('P3', 500010.0, 7000000.0, 510.0, 0.02, 0.02, 0.02)

        distancia = 15.0
        resultados = MotorVerticesVirtuais.calcular_offset_polilinha(
            pontos=[p1, p2, p3],
            distancia=distancia,
            lado=LadoOffset.DIREITA,
        )

        canto = resultados[1]
        dist_do_original = math.hypot(canto.este - p2.este, canto.norte - p2.norte)
        self.assertLessEqual(dist_do_original, 2.5 * distancia + 1.0)


class TestOffsetSglSigef(unittest.TestCase):
    """Offset no SGL (Manual SIGEF 3.3 e 3.8.1 b) conferido contra geodésica independente (pyproj)."""

    @staticmethod
    def _ponto(nome, lat, lon, alt, fuso=22):
        from services.geodesia.projecoes import latlon_to_utm
        e, n, _ = latlon_to_utm(lat, lon, zona_utm=fuso)
        return PontoApoio(nome, e, n, alt, 0.02, 0.02, 0.03, lat=lat, lon=lon, fuso_utm=fuso)

    @staticmethod
    def _geod():
        from pyproj import Geod
        return Geod(a=6378137.0, f=1 / 298.257222101)

    def _linha(self, alt):
        g = self._geod()
        lon1, lat1, _ = g.fwd(-51.0, -25.0, 90.0, 200.0)
        return self._ponto("A", -25.0, -51.0, alt), self._ponto("B", lat1, lon1, alt)

    def test_distancia_offset_eh_a_do_sgl_na_altitude_dos_pontos(self):
        """30 m no SGL à altitude h valem 30·R/(R+h) no elipsoide (precisão de 1 mm)."""
        from services.geodesia.projecoes import utm_to_latlon
        g = self._geod()
        for alt in (0.0, 600.0, 1500.0):
            a, b = self._linha(alt)
            r = MotorVerticesVirtuais.calcular_offset_polilinha([a, b], 30.0, LadoOffset.DIREITA)[0]
            lat, lon = utm_to_latlon(r.este, r.norte, 22)
            _, _, d = g.inv(-51.0, -25.0, lon, lat)
            esperado = 30.0 * 6371000.0 / (6371000.0 + alt)
            self.assertAlmostEqual(d, esperado, delta=0.002, msg=f"alt={alt}")

    def test_lado_direita_vai_para_o_sul_quando_alinhamento_segue_leste(self):
        a, b = self._linha(600.0)
        dire = MotorVerticesVirtuais.calcular_offset_polilinha([a, b], 30.0, LadoOffset.DIREITA)[0]
        esq = MotorVerticesVirtuais.calcular_offset_polilinha([a, b], 30.0, LadoOffset.ESQUERDA)[0]
        self.assertLess(dire.norte, a.norte)
        self.assertGreater(esq.norte, a.norte)

    def test_resultado_traz_lat_lon_consistentes_com_utm(self):
        """O front grava lat/lon do servidor; E/N devem ser a projeção exata deles."""
        from services.geodesia.projecoes import latlon_to_utm
        a, b = self._linha(600.0)
        for r in MotorVerticesVirtuais.calcular_offset_polilinha([a, b], 30.0, LadoOffset.DIREITA):
            self.assertIsNotNone(r.lat)
            self.assertIsNotNone(r.lon)
            e, n, _ = latlon_to_utm(r.lat, r.lon, zona_utm=22)
            self.assertAlmostEqual(e, r.este, delta=0.001)
            self.assertAlmostEqual(n, r.norte, delta=0.001)

    def test_todos_os_vertices_do_offset_usam_codigo_pa1(self):
        pts = [self._ponto("P0", -25.0, -51.0, 600.0),
               self._ponto("P1", -25.0, -50.999, 600.0),
               self._ponto("P2", -25.001, -50.999, 600.0)]
        res = MotorVerticesVirtuais.calcular_offset_polilinha(pts, 20.0, LadoOffset.ESQUERDA)
        self.assertEqual({r.metodo for r in res}, {"PA1"})

    def test_borda_do_fuso_mantem_distancia(self):
        """A 3° do meridiano central a conversão para a grade UTM não altera a distância real."""
        from services.geodesia.projecoes import utm_to_latlon
        g = self._geod()
        lon1, lat1, _ = g.fwd(-54.0, -25.0, 90.0, 200.0)
        a, b = self._ponto("A", -25.0, -54.0, 600.0), self._ponto("B", lat1, lon1, 600.0)
        r = MotorVerticesVirtuais.calcular_offset_polilinha([a, b], 30.0, LadoOffset.DIREITA)[0]
        lat, lon = utm_to_latlon(r.este, r.norte, 22)
        _, _, d = g.inv(-54.0, -25.0, lon, lat)
        self.assertAlmostEqual(d, 30.0 * 6371000.0 / (6371000.0 + 600.0), delta=0.002)


class TestNormalizacaoMetodoSigef(unittest.TestCase):
    def test_legado_composto_vira_codigo_unico(self):
        from services.gestores.vertices_virtuais_manager import normalizar_metodo_sigef, _primeiro_valido
        self.assertEqual(normalizar_metodo_sigef("PA1+PA2"), "PA2")
        self.assertEqual(normalizar_metodo_sigef("pa1"), "PA1")
        self.assertEqual(normalizar_metodo_sigef(None, padrao="PA1"), "PA1")
        self.assertEqual(_primeiro_valido(None, 0.0, 5.0), 0.0)


if __name__ == "__main__":
    unittest.main()