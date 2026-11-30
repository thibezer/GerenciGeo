"""Testes de coerência, clareza e ausência de redundância/ambiguidade em documentos de glebas com mais de uma matrícula."""
import unittest
import uuid
from fastapi.testclient import TestClient

from api import app
from database.connection import DatabaseManager
from services.documentacao.cartorio.laudos_imovel import _area_total_sigef


class TestAreaTotalSigefUnificada(unittest.TestCase):
    def test_mesmo_sigef_e_area_igual_nas_duas_matriculas_nao_duplica(self):
        mats = [
            {"area_ha": 10.0, "area_sigef_ha": 25.1234, "georreferenciamento": "COD-UNICO"},
            {"area_ha": 15.0, "area_sigef_ha": 25.1234, "georreferenciamento": "COD-UNICO"},
        ]
        self.assertAlmostEqual(_area_total_sigef(mats), 25.1234, places=4)

    def test_sigef_preenchido_em_uma_matricula_nao_soma_area_registrada_da_outra(self):
        mats = [
            {"area_ha": 10.0, "area_sigef_ha": 25.1234, "georreferenciamento": "COD-UNICO"},
            {"area_ha": 15.0, "area_sigef_ha": None, "georreferenciamento": ""},
        ]
        self.assertAlmostEqual(_area_total_sigef(mats), 25.1234, places=4)

    def test_sem_area_sigef_faz_fallback_para_soma_registrada(self):
        mats = [
            {"area_ha": 10.0, "area_sigef_ha": None},
            {"area_ha": 15.0, "area_sigef_ha": None},
        ]
        self.assertAlmostEqual(_area_total_sigef(mats), 25.0, places=4)


class TestDocumentosGlebaMultiplaMatricula(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        uid = uuid.uuid4().hex[:6]
        with DatabaseManager() as conn:
            c = conn.cursor()
            c.execute(
                """
                INSERT INTO profissionais (nome, registro, conselho, formacao, codigo_credenciado, cpf, rg, endereco, endereco_residencial)
                VALUES ('Eng. Teste Unificado', 'CFTA 12345', 'CFTA', 'Técnico em Agrimensura', 'INCRA-77', ?, '99.888.777-6', 'Rua A, 10', 'Rua B, 20')
                """,
                (f"222.{uid[:3]}.{uid[3:6]}-11",),
            )
            cls.prof_id = c.lastrowid

            c.execute(
                """
                INSERT INTO propriedades (nome_propriedade, municipio, uf, codigo_car, codigo_ccir)
                VALUES ('Fazenda Unificada Teste', 'Umuarama', 'PR', 'PR-CAR-999', '1234567890123')
                """
            )
            cls.prop_id = c.lastrowid

            c.execute(
                """
                INSERT INTO pessoas (nome, cpf_cnpj, rg, estado_civil, genero, nacionalidade, profissao, endereco_completo)
                VALUES ('Carlos Proprietário Único', ?, '112233-PR', 'Solteiro', 'M', 'Brasileiro', 'Agricultor', 'Estrada Rural, s/n')
                """,
                (f"333.{uid[:3]}.{uid[3:6]}-22",),
            )
            pessoa_id = c.lastrowid
            c.execute("INSERT INTO clientes (pessoa_id) VALUES (?)", (pessoa_id,))
            cliente_id = c.lastrowid
            c.execute(
                "INSERT INTO propriedade_clientes (propriedade_id, cliente_id, percentual_participacao) VALUES (?, ?, 100.0)",
                (cls.prop_id, cliente_id),
            )

            c.execute(
                "INSERT INTO levantamentos (propriedade_id, profissional_id, status, data_inicio, numero_trt, data_trt) VALUES (?, ?, 'EM_ANDAMENTO', '2026-06-01', 'TRT-UNI-01', '2026-06-02')",
                (cls.prop_id, cls.prof_id),
            )
            cls.lev_id = c.lastrowid

            c.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, 'Gleba Unificada')", (cls.prop_id,))
            cls.desenho_id = c.lastrowid

            c.execute(
                """
                INSERT INTO matriculas (propriedade_id, desenho_id, numero_matricula, area_ha, area_sigef_ha, cri_comarca, denominacao, georreferenciamento)
                VALUES (?, ?, '1001', 12.0, 27.5, 'Umuarama', 'Gleba A', 'SIGEF-UNICO-999')
                """,
                (cls.prop_id, cls.desenho_id),
            )
            cls.mat1_id = c.lastrowid
            c.execute(
                """
                INSERT INTO matriculas (propriedade_id, desenho_id, numero_matricula, area_ha, area_sigef_ha, cri_comarca, denominacao, georreferenciamento)
                VALUES (?, ?, '1002', 15.0, NULL, 'Umuarama', 'Gleba B', '')
                """,
                (cls.prop_id, cls.desenho_id),
            )
            cls.mat2_id = c.lastrowid

            # Pontos homologados e segmentos para anuência e dispensa de via
            c.execute(
                "INSERT INTO pontos (levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto, lat, lon, alt, status_ponto, origem_homologada, ordem_caminhamento) VALUES (?, ?, ?, 'M-01', 'M', -23.75, -53.30, 400.0, 'CORRIGIDO', 1, 1)",
                (cls.lev_id, cls.mat1_id, cls.desenho_id),
            )
            p1 = c.lastrowid
            c.execute(
                "INSERT INTO pontos (levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto, lat, lon, alt, status_ponto, origem_homologada, ordem_caminhamento) VALUES (?, ?, ?, 'M-02', 'M', -23.75, -53.29, 400.0, 'CORRIGIDO', 1, 2)",
                (cls.lev_id, cls.mat1_id, cls.desenho_id),
            )
            p2 = c.lastrowid
            c.execute(
                "INSERT INTO pontos (levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto, lat, lon, alt, status_ponto, origem_homologada, ordem_caminhamento) VALUES (?, ?, ?, 'M-03', 'M', -23.76, -53.29, 400.0, 'CORRIGIDO', 1, 3)",
                (cls.lev_id, cls.mat1_id, cls.desenho_id),
            )
            p3 = c.lastrowid

            c.execute(
                "INSERT INTO banco_pontos (levantamento_id, matricula_id, desenho_id, profissional_id, codigo_completo, norte, este, altitude, tipo_ponto, numero) VALUES (?, NULL, ?, ?, 'M-01', 7370000.0, 265000.0, 400.0, 'M', 1)",
                (cls.lev_id, cls.desenho_id, cls.prof_id),
            )

            c.execute(
                """
                INSERT INTO confrontantes (levantamento_id, nome, cpf_cnpj, rg, estado_civil, nacionalidade, profissao, endereco_completo, matricula_imovel, lote)
                VALUES (?, 'Vizinho Lindeiro Teste', ?, '556677-PR', 'Solteiro', 'Brasileiro', 'Produtor', 'Sitio Vizinho', '2001', 'Lote 10')
                """,
                (cls.lev_id, f"444.{uid[:3]}.{uid[3:6]}-33"),
            )
            cls.conf_id = c.lastrowid

            c.execute(
                "INSERT INTO confrontantes (levantamento_id, nome) VALUES (?, 'Estrada Municipal Teste')",
                (cls.lev_id,),
            )
            cls.via_id = c.lastrowid

            c.execute(
                "INSERT INTO segmentos (levantamento_id, matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id, confrontante_id, origem_homologada) VALUES (?, ?, ?, ?, ?, ?, 1)",
                (cls.lev_id, cls.mat1_id, cls.desenho_id, p1, p2, cls.conf_id),
            )
            c.execute(
                "INSERT INTO segmentos (levantamento_id, matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id, confrontante_id, origem_homologada) VALUES (?, ?, ?, ?, ?, ?, 1)",
                (cls.lev_id, cls.mat1_id, cls.desenho_id, p2, p3, cls.via_id),
            )
            conn.commit()

    def test_requerimento_cartorio_unificado(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/requerimento-cartorio-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("1001", html)
        self.assertIn("1002", html)
        self.assertIn("27,0000 ha", html)
        self.assertIn("27,5000 ha", html)
        self.assertIn("retificação e unificação dos registros", html)
        self.assertIn("Fazenda Unificada Teste", html)

    def test_declaracao_responsabilidade_sem_redundancia_e_singular(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/declaracao-responsabilidade-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("O abaixo assinado", html)
        self.assertNotIn("Declaramos, para todos os fins de direito", html)
        self.assertIn("Assume integral responsabilidade", html)
        self.assertIn("firma a presente", html)

    def test_laudo_tecnico_area_medida_sem_soma_errada(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/laudo-tecnico-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("27,5000 ha", html)
        self.assertNotIn("42,5000 ha", html)
        self.assertIn("Fazenda Unificada Teste", html)
        self.assertNotIn("Lote / Matrícula", html)
        self.assertIn("Latitude", html)
        self.assertIn("Longitude", html)
        self.assertRegex(html, r"-?\d+°\d{2}'\d{2},\d{3}")

    def test_termo_sigef_unificado_coerente(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/termo-responsabilidade-sigef-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertNotIn("certificados individualmente", html)
        self.assertNotIn("Não Certificado", html)
        self.assertNotIn("<strong>DECLARA</strong>", html)
        self.assertIn("<strong>DECLARO</strong> que sou responsável técnico", html)
        self.assertIn("27,50 ha", html)

    def test_anuencia_sem_redundancia_comarca(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/confrontantes/{self.conf_id}/anuencia-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("gleba contínua objeto das", html)
        self.assertIn("1001 e 1002", html)
        self.assertNotIn("as divisas e limites perimétricos objeto do presente reconhecimento confrontam com", html)

    def test_dispensa_via_concordancia_e_sigef(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/declaracao-dispensa-via-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("relativo às Matrículas nºs", html)
        self.assertNotIn("relativo à Matrículas", html)
        self.assertIn("SIGEF-UNICO-999", html)

    def test_fronteira_e_ratificacao_tratam_multiplas_matriculas(self):
        rf = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/laudo-fronteira-html?numero_trt=TRT-UNI-01&data_trt=2026-06-02")
        self.assertEqual(rf.status_code, 200)
        self.assertIn("1001 e 1002", rf.text)
        self.assertIn("27,0000 hectares", rf.text)

        rr = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/requerimento-ratificacao-html")
        self.assertEqual(rr.status_code, 200)
        self.assertIn("1001 e 1002", rr.text)
        self.assertIn("27,0000 ha", rr.text)
        self.assertIn("nas matrículas indicadas", rr.text)

    def test_manual_proprietario_dinamico_gleba_unificada(self):
        r = self.client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat1_id}/manual-proprietario-html")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertIn("gleba contínua e unificada em um único polígono", html)
        self.assertNotIn("áreas/glebas separadas", html)
        self.assertNotIn("**Nota de Exigência**", html)


if __name__ == "__main__":
    unittest.main()
