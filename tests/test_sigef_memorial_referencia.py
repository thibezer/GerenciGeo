"""Referência real: memoriais descritivos do SIGEF (matrículas 6713 e 6714, Francisco Alves-PR).

Garante que área (SGL, Gauss), distância horizontal (SGL) e azimute (minutos truncados) do
sistema reproduzem os valores publicados pelo SIGEF. Ver Manual Técnico INCRA, itens 3.8.1 a 3.8.5.
"""

import re
import unittest

from services.documentacao.cartorio.utils import calcular_azimute_e_distancia
from services.geodesia import calcular_area_sgl_m2
from services.processamento.sigef_validator import SigefValidator

# vértice, longitude, latitude, altitude, azimute vante, distância vante (m)
MEMORIAL_6713 = {
    "area_ha": 36.9863,
    "perimetro_m": 3129.25,
    "linhas": [
        ("XRXR-V-0009", "-53°52'55,071\"", "-24°06'10,597\"", 322.54, "107°30'", 1222.90),
        ("XRXR-V-0005", "-53°52'13,775\"", "-24°06'22,548\"", 259.30, "154°12'", 25.35),
        ("XRXR-P-0014", "-53°52'13,384\"", "-24°06'23,290\"", 258.76, "182°52'", 31.08),
        ("XRXR-P-0015", "-53°52'13,440\"", "-24°06'24,299\"", 259.48, "182°27'", 26.59),
        ("XRXR-P-0016", "-53°52'13,480\"", "-24°06'25,162\"", 259.59, "189°13'", 85.77),
        ("XRXR-P-0017", "-53°52'13,966\"", "-24°06'27,914\"", 258.47, "203°06'", 42.85),
        ("XRXR-P-0018", "-53°52'14,562\"", "-24°06'29,195\"", 259.14, "126°16'", 26.35),
        ("XRXR-P-0019", "-53°52'13,810\"", "-24°06'29,701\"", 258.63, "194°07'", 81.73),
        ("XRXR-V-0006", "-53°52'14,515\"", "-24°06'32,278\"", 258.07, "287°28'", 1294.46),
        ("XRXR-V-0010", "-53°52'58,232\"", "-24°06'19,638\"", 315.40, "17°47'", 292.17),
    ],
}

MEMORIAL_6714 = {
    "area_ha": 26.7489,
    "perimetro_m": 2955.99,
    "linhas": [
        ("XRXR-V-0010", "-53°52'58,232\"", "-24°06'19,638\"", 315.40, "107°29'", 1294.46),
        ("XRXR-V-0006", "-53°52'14,515\"", "-24°06'32,278\"", 258.07, "194°07'", 80.75),
        ("XRXR-P-0020", "-53°52'15,213\"", "-24°06'34,823\"", 257.53, "135°47'", 1.05),
        ("XRXR-P-0021", "-53°52'15,187\"", "-24°06'34,847\"", 257.50, "209°07'", 4.82),
        ("XRXR-P-0022", "-53°52'15,270\"", "-24°06'34,984\"", 257.62, "237°50'", 26.05),
        ("XRXR-P-0023", "-53°52'16,051\"", "-24°06'35,435\"", 257.47, "262°32'", 11.45),
        ("XRXR-P-0024", "-53°52'16,453\"", "-24°06'35,483\"", 257.07, "260°23'", 5.13),
        ("XRXR-P-0025", "-53°52'16,632\"", "-24°06'35,511\"", 257.04, "228°22'", 92.67),
        ("XRXR-P-0026", "-53°52'19,085\"", "-24°06'37,512\"", 257.12, "241°42'", 25.06),
        ("XRXR-P-0027", "-53°52'19,866\"", "-24°06'37,898\"", 257.18, "238°09'", 0.72),
        ("XRXR-V-0007", "-53°52'19,887\"", "-24°06'37,910\"", 257.17, "287°28'", 1202.96),
        ("XRXR-V-0011", "-53°53'00,515\"", "-24°06'26,164\"", 310.25, "17°47'", 210.88),
    ],
}

# Coordenadas completas (SIRGAS 2000) gravadas no banco para as mesmas matrículas: (vértice, lat, lon, alt)
BANCO_6713 = [
    ('XRXR-V-0009', -24.10294352081019, -53.881964061904945, 322.54),
    ('XRXR-V-0005', -24.106263296141957, -53.87049303265665, 259.3),
    ('XRXR-P-0014', -24.10646938041268, -53.870384567199785, 258.76),
    ('XRXR-P-0015', -24.10674966642391, -53.87039986561044, 259.48),
    ('XRXR-P-0016', -24.106989508247977, -53.870411115676134, 259.59),
    ('XRXR-P-0017', -24.107753874948166, -53.870546248582684, 258.47),
    ('XRXR-P-0018', -24.108109673086446, -53.870711593491, 259.14),
    ('XRXR-P-0019', -24.10825041334684, -53.87050266349298, 258.63),
    ('XRXR-V-0006', -24.10896598408785, -53.87069874883521, 258.07),
    ('XRXR-V-0010', -24.10545506642192, -53.88284232417808, 315.4),
]

BANCO_6714 = [
    ('XRXR-V-0010', -24.10545506642192, -53.88284232417808, 315.4),
    ('XRXR-V-0006', -24.10896598408785, -53.87069874883521, 258.07),
    ('XRXR-P-0020', -24.109673025235345, -53.870892483424235, 257.53),
    ('XRXR-P-0021', -24.109679839198623, -53.87088526161189, 257.5),
    ('XRXR-P-0022', -24.109717850047655, -53.87090832989915, 257.62),
    ('XRXR-P-0023', -24.109843002502654, -53.87112526087831, 257.47),
    ('XRXR-P-0024', -24.10985642430838, -53.87123695538747, 257.07),
    ('XRXR-P-0025', -24.109864152767976, -53.87128668045037, 257.04),
    ('XRXR-P-0026', -24.11041997625264, -53.87196795110797, 257.12),
    ('XRXR-P-0027', -24.11052716642764, -53.872184974774214, 257.18),
    ('XRXR-V-0007', -24.11053057359481, -53.872190949993154, 257.17),
    ('XRXR-V-0011', -24.107267758600937, -53.88347627821707, 310.25),
]


def _dms(texto: str) -> float:
    m = re.match(r"(-?)(\d+)°(\d+)'([\d,]+)\"", texto)
    valor = int(m[2]) + int(m[3]) / 60 + float(m[4].replace(",", ".")) / 3600
    return -valor if m[1] else valor


def _pontos(memorial: dict) -> list[dict]:
    return [
        {"nome_vertice": nome, "lat": _dms(lat), "lon": _dms(lon), "alt": alt}
        for nome, lon, lat, alt, _az, _d in memorial["linhas"]
    ]


class TestMemorialSigefReferencia(unittest.TestCase):
    def _verificar(self, memorial: dict):
        pontos = _pontos(memorial)
        res = SigefValidator.auditar_poligonal_matricula(pontos)
        self.assertTrue(res["sucesso"])

        # Coordenadas do memorial têm só 0,001" (~3 cm): a área pode variar até ~0,002 ha
        self.assertAlmostEqual(res["area_ha"], memorial["area_ha"], delta=0.002)
        self.assertAlmostEqual(
            calcular_area_sgl_m2([(p["lat"], p["lon"], p["alt"]) for p in pontos]) / 10000.0,
            memorial["area_ha"],
            delta=0.002,
        )
        # Perímetro no SGL (coordenadas do memorial têm precisão de 0,001")
        self.assertAlmostEqual(res["perimetro_m"], memorial["perimetro_m"], delta=0.05)

        for i, seg in enumerate(res["segmentos"]):
            dist_memorial = memorial["linhas"][i][5]
            self.assertAlmostEqual(seg["distancia_m"], dist_memorial, delta=0.05, msg=f"distância seg {i}")

    def _verificar_exato(self, banco: list, memorial: dict):
        """Com as coordenadas completas, área, distâncias, azimutes e perímetro batem exatamente com o SIGEF."""
        pontos = [{"nome_vertice": n, "lat": la, "lon": lo, "alt": al} for n, la, lo, al in banco]
        res = SigefValidator.auditar_poligonal_matricula(pontos)
        self.assertEqual(round(res["area_ha"], 4), memorial["area_ha"])
        self.assertEqual(round(res["perimetro_m"], 2), memorial["perimetro_m"])
        for i, seg in enumerate(res["segmentos"]):
            self.assertEqual(round(seg["distancia_m"], 2), memorial["linhas"][i][5], f"distância seg {i}")
            a, b = pontos[i], pontos[(i + 1) % len(pontos)]
            azimute, _ = calcular_azimute_e_distancia(a["lat"], a["lon"], b["lat"], b["lon"], a["alt"], b["alt"])
            self.assertEqual(azimute, memorial["linhas"][i][4], f"azimute seg {i}")

    def test_exato_6713(self):
        self._verificar_exato(BANCO_6713, MEMORIAL_6713)

    def test_exato_6714(self):
        self._verificar_exato(BANCO_6714, MEMORIAL_6714)

    def test_matricula_6713(self):
        self._verificar(MEMORIAL_6713)

    def test_matricula_6714(self):
        self._verificar(MEMORIAL_6714)

    def test_area_sgl_sem_altitude_e_poligono_invalido(self):
        self.assertEqual(calcular_area_sgl_m2([(-24.0, -53.0, 0.0), (-24.1, -53.0, None)]), 0.0)
        quadrado = [(-24.00, -53.00, None), (-24.00, -53.01, None), (-24.01, -53.01, None), (-24.01, -53.00, None)]
        self.assertGreater(calcular_area_sgl_m2(quadrado), 1_000_000.0)


if __name__ == "__main__":
    unittest.main()
