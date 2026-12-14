"""Testes de isolamento arquitetural (SRP) e unitários para o pacote puro `services/geodesia`."""

import ast
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import services.geodesia as geodesia
from services.geodesia.constantes import BORDER_LAT, BORDER_LON
from services.geodesia.divisao_geometria import calcular_geometria_divisao
from services.geodesia.elipsoide import (
    calcular_distancia_sgl,
    calcular_menor_distancia_fronteira_pontos,
    formatar_azimute_gms,
)
from services.geodesia.poligono import (
    calcular_area_shoelace,
    encontrar_indice_extremo_norte,
    ordenar_perimetro_horario_extremo_norte,
)
from services.geodesia.projecoes import (
    calcular_zona_utm_segura,
    ecef_to_geodesic,
    epsg_utm_sirgas2000,
    geodesic_to_ecef,
    latlon_to_utm,
    latlon_to_utm22s,
    obter_wkt_epsg_sirgas2000_south,
    utm_to_latlon,
)
from services.geodesia.translacao import (
    calcular_delta_ecef_base,
    calcular_deltas_mm,
    reverter_coordenada_bruta,
    transladar_rover_ecef,
)

PASTA_GEODESIA = Path(__file__).resolve().parents[1] / "services" / "geodesia"
MODULOS_PROIBIDOS = {
    "database",
    "sqlite3",
    "routes",
    "fastapi",
    "services.gestores",
    "flask",
    "starlette",
    "os",
    "shutil",
    "pathlib",
    "io",
    "tempfile",
}


class TestGeodesiaSRP(unittest.TestCase):
    def test_ast_zero_imports_proibidos(self):
        arquivos = sorted(PASTA_GEODESIA.glob("*.py"))
        self.assertGreaterEqual(len(arquivos), 6)

        for arq in arquivos:
            tree = ast.parse(arq.read_text(encoding="utf-8"), filename=str(arq))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        nome = alias.name
                        for proibido in MODULOS_PROIBIDOS:
                            self.assertFalse(
                                nome == proibido or nome.startswith(f"{proibido}."),
                                f"{arq.name} importa módulo proibido: {nome}",
                            )
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    for proibido in MODULOS_PROIBIDOS:
                        self.assertFalse(
                            mod == proibido or mod.startswith(f"{proibido}."),
                            f"{arq.name} importa de módulo proibido: {mod}",
                        )
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == "open":
                        self.fail(f"{arq.name} contém chamada proibida a open()")

    def test_isolamento_runtime_sem_database(self):
        with patch.dict(
            sys.modules,
            {"database": None, "database.connection": None},
        ):
            e, n, zona = latlon_to_utm(-23.9272, -53.5126)
            self.assertEqual(zona, 22)
            lat, lon = utm_to_latlon(e, n, zona_utm=zona)
            self.assertAlmostEqual(lat, -23.9272, places=6)
            self.assertAlmostEqual(lon, -53.5126, places=6)

            res_front = calcular_menor_distancia_fronteira_pontos([(-24.06, -54.28)])
            self.assertIsNotNone(res_front)
            self.assertLess(res_front[0], 2.0)

            delta = calcular_delta_ecef_base(
                e_orig=244238.2521,
                n_orig=7351557.4404,
                alt_orig=324.9632,
                lat_corr=None,
                lon_corr=None,
                alt_corr=324.9632,
                zona_utm=22,
                e_corr=244238.429,
                n_corr=7351558.064,
            )
            rov = transladar_rover_ecef(
                e_orig=244156.0117,
                n_orig=7351537.0072,
                alt_orig=331.9784,
                delta_ecef=delta,
                zona_utm=22,
            )
            self.assertAlmostEqual(rov["delta_n"], 623.6, delta=5.0)
            self.assertAlmostEqual(rov["delta_e"], 176.9, delta=5.0)

            area = calcular_area_shoelace([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)])
            self.assertAlmostEqual(area, 100.0)

            pts_div = [
                {"id": 1, "e_original": 1000.0, "n_original": 1000.0, "alt_original": 500.0},
                {"id": 2, "e_original": 1100.0, "n_original": 1000.0, "alt_original": 500.0},
                {"id": 3, "e_original": 1100.0, "n_original": 1100.0, "alt_original": 500.0},
                {"id": 4, "e_original": 1000.0, "n_original": 1100.0, "alt_original": 500.0},
            ]
            div = calcular_geometria_divisao(pts_div, 1, 2, "AREAS_IGUAIS", "BASE")
            self.assertTrue(div["sucesso"])
            self.assertAlmostEqual(div["lote_base"]["area_m2"], 5000.0, delta=1.0)

    def test_projecoes_e_wkt_oficiais(self):
        self.assertEqual(epsg_utm_sirgas2000(22, "S"), "epsg:31982")
        self.assertEqual(epsg_utm_sirgas2000(20, "N"), "epsg:31974")
        self.assertEqual(calcular_zona_utm_segura(-53.5), 22)
        e, n = latlon_to_utm22s(-23.9272, -53.5126)
        self.assertGreater(e, 200000.0)
        self.assertGreater(n, 7000000.0)
        wkt = obter_wkt_epsg_sirgas2000_south(22)
        self.assertIn('AUTHORITY["EPSG","31982"]', wkt)
        self.assertIn('PARAMETER["central_meridian",-51]', wkt)

        x, y, z = geodesic_to_ecef(-24.0, -54.0, 300.0)
        lat, lon, alt = ecef_to_geodesic(x, y, z)
        self.assertAlmostEqual(lat, -24.0, places=6)
        self.assertAlmostEqual(lon, -54.0, places=6)
        self.assertAlmostEqual(alt, 300.0, places=2)

    def test_ordenar_perimetro_horario_extremo_norte(self):
        # Quadrado em sentido anti-horário começando no vértice Sul-Oeste
        pontos_ccw = [
            {"id": 1, "nome_vertice": "SW", "lat": -23.5810, "lon": -53.4700},
            {"id": 2, "nome_vertice": "SE", "lat": -23.5810, "lon": -53.4690},
            {"id": 3, "nome_vertice": "NE", "lat": -23.5800, "lon": -53.4690},
            {"id": 4, "nome_vertice": "NW", "lat": -23.5800, "lon": -53.4700},
        ]
        # Empate de latitude entre NE (-53.4690) e NW (-53.4700): NE é mais a Leste
        self.assertEqual(encontrar_indice_extremo_norte(pontos_ccw), 2)

        res = ordenar_perimetro_horario_extremo_norte(pontos_ccw)
        self.assertTrue(res["sucesso"])
        self.assertEqual(res["orientacao_original"], "ANTI-HORÁRIO")
        self.assertEqual(res["ponto_inicial"], "NE")
        nomes = [p["nome_vertice"] for p in res["pontos_ordenados"]]
        self.assertEqual(nomes, ["NE", "SE", "SW", "NW"])

    def test_delta_ecef_translacao_e_reversao(self):
        delta = calcular_delta_ecef_base(
            e_orig=244238.2521,
            n_orig=7351557.4404,
            alt_orig=324.9632,
            lat_corr=None,
            lon_corr=None,
            alt_corr=325.4632,
            zona_utm=22,
            e_corr=244238.429,
            n_corr=7351558.064,
        )
        rov = transladar_rover_ecef(
            e_orig=244156.0117,
            n_orig=7351537.0072,
            alt_orig=331.9784,
            delta_ecef=delta,
            zona_utm=22,
        )
        self.assertAlmostEqual(rov["delta_n"], 623.6, delta=5.0)
        self.assertAlmostEqual(rov["delta_e"], 176.9, delta=5.0)
        self.assertAlmostEqual(rov["delta_h"], 500.0, delta=5.0)

        lat_b, lon_b, alt_b = reverter_coordenada_bruta(244156.0117, 7351537.0072, 331.9784, zona_utm=22)
        self.assertAlmostEqual(alt_b, 331.9784)
        self.assertAlmostEqual(lat_b, -23.927375, places=4)
        self.assertAlmostEqual(lon_b, -53.513446, places=4)

    def test_calcular_deltas_mm(self):
        d = calcular_deltas_mm(7351558.064, 244238.429, 325.4632, 7351557.4404, 244238.2521, 324.9632)
        self.assertEqual(d["delta_n"], 623.6)
        self.assertEqual(d["delta_e"], 176.9)
        self.assertEqual(d["delta_h"], 500.0)
        self.assertAlmostEqual(d["delta_3d"], 818.6, delta=0.5)

        d_sem_alt = calcular_deltas_mm(100.1, 200.2, None, 100.0, 200.0, 50.0)
        self.assertEqual(d_sem_alt["delta_h"], 0.0)

    def test_calcular_menor_distancia_fronteira_pontos(self):
        self.assertIsNone(calcular_menor_distancia_fronteira_pontos([]))
        res = calcular_menor_distancia_fronteira_pontos([
            (-23.5, -52.0),
            (BORDER_LAT, BORDER_LON),
            (-24.0, -54.0),
        ])
        self.assertIsNotNone(res)
        dist_km, lat, lon = res
        self.assertAlmostEqual(dist_km, 0.0, places=6)
        self.assertEqual(lat, BORDER_LAT)
        self.assertEqual(lon, BORDER_LON)

    def test_calcular_area_shoelace(self):
        ccw = [(0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0)]
        cw = [(0.0, 0.0), (0.0, 10.0), (20.0, 10.0), (20.0, 0.0)]
        self.assertAlmostEqual(calcular_area_shoelace(ccw), 200.0)
        self.assertAlmostEqual(calcular_area_shoelace(cw), 200.0)
        self.assertAlmostEqual(calcular_area_shoelace(ccw, sinalizada=True), 200.0)
        self.assertAlmostEqual(calcular_area_shoelace(cw, sinalizada=True), -200.0)

    def test_formatar_azimute_gms_e_sgl(self):
        self.assertEqual(formatar_azimute_gms(125.51255555555555), "125° 30' 45.20\"")
        # Cascata de arredondamento: 59.999" -> 00.00" do próximo minuto
        self.assertEqual(formatar_azimute_gms(359.999999), "0° 00' 00.00\"")
        with self.assertRaises(ValueError):
            formatar_azimute_gms(float("nan"))

        dist = calcular_distancia_sgl(
            -23.980380792086, -53.861554690638,
            -23.989536328926, -53.845838701306,
            329.01, 271.24,
        )
        self.assertAlmostEqual(dist, 1893.79, places=2)
        self.assertTrue(hasattr(geodesia, "calcular_geometria_divisao"))


if __name__ == "__main__":
    unittest.main()
