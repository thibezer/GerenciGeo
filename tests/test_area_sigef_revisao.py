"""Testes de regressão para área SIGEF, fallbacks nos documentos, auditoria e sincronização de desenho."""
import unittest
import uuid
from unittest.mock import patch
from fastapi.testclient import TestClient

from api import app
from database.connection import DatabaseManager, execute_query
from scripts.cadastrar_matricula_ia import _parse_float_br, processar_matricula_ia
from services.documentacao.cartorio.laudos_imovel import (
    _analisar_area_sigef,
    _area_total_sigef,
    gerar_laudo_tecnico_html,
    gerar_termo_responsabilidade_sigef_html,
)


class TestAnaliseAreaSigef(unittest.TestCase):
    def test_unificada_divergente_nao_soma_e_sinaliza_divergencia(self):
        mats = [
            {"id": 1, "numero_matricula": "10", "area_ha": 12.0, "area_sigef_ha": 27.5000, "georreferenciamento": "COD-U"},
            {"id": 2, "numero_matricula": "11", "area_ha": 15.0, "area_sigef_ha": 27.1000, "georreferenciamento": "COD-U"},
        ]
        analise = _analisar_area_sigef(mats, mats[0])
        self.assertAlmostEqual(analise["area_efetiva"], 27.5000, places=4)
        self.assertAlmostEqual(_area_total_sigef(mats), 27.5000, places=4)
        self.assertEqual(len(analise["divergencia_unificada"]), 2)

    def test_multiplos_codigos_sigef_sem_area_em_uma_matricula_nao_descarta_area(self):
        mats = [
            {"id": 1, "numero_matricula": "10", "area_ha": 10.0, "area_sigef_ha": 10.2500, "georreferenciamento": "COD-1"},
            {"id": 2, "numero_matricula": "11", "area_ha": 15.0, "area_sigef_ha": None, "georreferenciamento": "COD-2"},
        ]
        analise = _analisar_area_sigef(mats)
        self.assertFalse(analise["eh_unificada"])
        self.assertTrue(analise["usou_fallback_registrada"])
        self.assertEqual(analise["matriculas_sem_sigef"], ["11"])
        self.assertAlmostEqual(analise["area_efetiva"], 25.2500, places=4)
        self.assertAlmostEqual(_area_total_sigef(mats), 25.2500, places=4)


class TestDocumentosAvisoFaltaSigef(unittest.TestCase):
    def _dados_mock(self, mats):
        return {
            "lev": {
                "id": 1,
                "numero_trt": "TRT-1",
                "data_quitacao_trt": "2026-01-10",
                "nome_profissional": "Eng. Teste",
                "registro_profissional": "CREA-PR 123",
                "codigo_credenciado": "XYZ",
                "endereco_profissional": "Rua A, 1",
                "endereco_residencial_profissional": "Rua B, 2",
                "cpf_profissional": "12345678900",
                "formacao_profissional": "Engenheiro Agrimensor",
            },
            "prop": {
                "id": 1,
                "nome_propriedade": "Fazenda Douradina Teste",
                "municipio": "Umuarama",
                "uf": "PR",
            },
            "mat": mats[0],
            "grupo_matriculas": mats,
            "is_unificada": len(mats) > 1,
            "numeros_matricula_str": " e ".join(m["numero_matricula"] for m in mats),
            "denominacoes_str": " e ".join(m["denominacao"] for m in mats),
            "rotulo_matricula": "Matrículas nºs" if len(mats) > 1 else "Matrícula nº",
            "desenho_id": 5,
            "matricula_desenho_id": mats[0]["id"],
            "owners": [{"nome_completo": "João Teste", "genero": "M"}],
        }

    def test_laudo_e_termo_unificados_sem_area_sigef_exibem_aviso_e_nao_mentem_sigef(self):
        mats = [
            {"id": 1, "numero_matricula": "7720", "denominacao": "Lote 5/B", "area_ha": 12.1000, "area_sigef_ha": None, "georreferenciamento": None},
            {"id": 2, "numero_matricula": "4980", "denominacao": "Lote 7-C", "area_ha": 12.1000, "area_sigef_ha": None, "georreferenciamento": None},
        ]
        dados = self._dados_mock(mats)
        with patch("services.documentacao.cartorio.laudos_imovel.obter_dados_comuns", return_value=dados), \
             patch("services.documentacao.cartorio.laudos_imovel.execute_query", side_effect=[[], {"avg_lon": -53.3}]):
            laudo = gerar_laudo_tecnico_html(1, 1)
        with patch("services.documentacao.cartorio.laudos_imovel.obter_dados_comuns", return_value=dados):
            termo = gerar_termo_responsabilidade_sigef_html(1, 1)

        self.assertIn("no-print", laudo)
        self.assertIn("Área SIGEF não informada", laudo)
        self.assertIn("Sem SIGEF", laudo)
        self.assertIn("24,2000 ha", laudo)

        self.assertIn("no-print", termo)
        self.assertIn("Área SIGEF não informada", termo)
        self.assertIn("24,20 ha", termo)

    def test_laudo_multiplos_codigos_sigef_mostra_areas_individuais(self):
        mats = [
            {"id": 1, "numero_matricula": "101", "denominacao": "Gleba 1", "area_ha": 10.0, "area_sigef_ha": 10.5000, "georreferenciamento": "COD-A"},
            {"id": 2, "numero_matricula": "102", "denominacao": "Gleba 2", "area_ha": 20.0, "area_sigef_ha": 20.2500, "georreferenciamento": "COD-B"},
        ]
        dados = self._dados_mock(mats)
        with patch("services.documentacao.cartorio.laudos_imovel.obter_dados_comuns", return_value=dados), \
             patch("services.documentacao.cartorio.laudos_imovel.execute_query", side_effect=[[], {"avg_lon": -53.3}]):
            laudo = gerar_laudo_tecnico_html(1, 1)

        self.assertIn("10,5000 ha", laudo)
        self.assertIn("20,2500 ha", laudo)
        self.assertIn("30,7500 ha", laudo)
        self.assertNotIn('"area_sigef": "Unificada"', laudo)


class TestAuditoriaApiESincronizacaoSigef(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_auditoria_desenho_compartilhado_usa_corrigido_e_calcula_diff_sigef(self):
        uid = uuid.uuid4().hex[:6]
        with DatabaseManager() as conn:
            c = conn.cursor()
            c.execute(
                "INSERT INTO profissionais (nome, registro, conselho, codigo_credenciado, cpf) VALUES ('Prof Aud', '123', 'CFTA', 'AUD1', ?)",
                (f"555.{uid[:3]}.{uid[3:6]}-00",),
            )
            prof_id = c.lastrowid
            c.execute("INSERT INTO propriedades (nome_propriedade, municipio, uf) VALUES ('Prop Aud', 'Umuarama', 'PR')")
            prop_id = c.lastrowid
            c.execute("INSERT INTO levantamentos (propriedade_id, profissional_id, status, data_inicio) VALUES (?, ?, 'EM_ANDAMENTO', '2026-06-01')", (prop_id, prof_id))
            lev_id = c.lastrowid
            c.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, 'Desenho Aud')", (prop_id,))
            des_id = c.lastrowid
            c.execute(
                "INSERT INTO matriculas (propriedade_id, desenho_id, numero_matricula, area_ha, area_sigef_ha, georreferenciamento) VALUES (?, ?, 'A-1', 10.0, 12.0, 'SIGEF-AUD')",
                (prop_id, des_id),
            )
            mat1_id = c.lastrowid
            c.execute(
                "INSERT INTO matriculas (propriedade_id, desenho_id, numero_matricula, area_ha, area_sigef_ha, georreferenciamento) VALUES (?, ?, 'A-2', 5.0, 12.0, 'SIGEF-AUD')",
                (prop_id, des_id),
            )
            mat2_id = c.lastrowid

            # Quadrado de ~12.3 ha ligado apenas a mat1_id, mas com desenho_id compartilhado e coordenadas corrigidas
            coords = [
                (-23.7500, -53.3000, 1),
                (-23.7500, -53.2965, 2),
                (-23.7530, -53.2965, 3),
                (-23.7530, -53.3000, 4),
            ]
            for idx, (lat_c, lon_c, ord_i) in enumerate(coords, 1):
                c.execute(
                    """
                    INSERT INTO pontos (levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto,
                                        lat, lon, lat_corrigido, lon_corrigido, alt, ordem_caminhamento)
                    VALUES (?, ?, ?, ?, 'M', 0.0, 0.0, ?, ?, 400.0, ?)
                    """,
                    (lev_id, mat1_id, des_id, f"M-{idx}", lat_c, lon_c, ord_i),
                )
            # Ponto vizinho que deve ser ignorado na auditoria
            c.execute(
                """
                INSERT INTO pontos (levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto,
                                    lat, lon, lat_corrigido, lon_corrigido, alt, ponto_vizinho, ordem_caminhamento)
                VALUES (?, ?, ?, 'VIZ-1', 'V', -23.90, -53.90, -23.90, -53.90, 400.0, 1, 5)
                """,
                (lev_id, mat1_id, des_id),
            )
            conn.commit()

        # Consulta pela matrícula irmã mat2_id (sem pontos com matricula_id = mat2_id)
        res = self.client.get(f"/matriculas/{mat2_id}/auditoria")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertTrue(data["sucesso"], data)
        self.assertEqual(data["total_vertices"], 4)
        self.assertGreater(data["area_ha"], 10.0)
        self.assertAlmostEqual(data["area_declarada_ha"], 15.0, places=4)
        self.assertAlmostEqual(data["area_sigef_ha"], 12.0, places=4)
        self.assertIsNotNone(data["discrepancia_sigef_ha"])
        self.assertIsNotNone(data["discrepancia_sigef_perc"])

    def test_put_parcial_sem_numero_matricula_normaliza_zero_e_sincroniza_desenho(self):
        r_prop = self.client.post("/propriedades", json={"nome_propriedade": "Prop Sync Sigef", "municipio": "Umuarama", "uf": "PR"})
        self.assertEqual(r_prop.status_code, 200)
        prop_id = r_prop.json()["id"]

        r1 = self.client.post(f"/propriedades/{prop_id}/matriculas", json={
            "numero_matricula": "9001", "area_ha": 10.0, "area_sigef_ha": 0.0, "georreferenciamento": "UUID-SYNC-1"
        })
        self.assertEqual(r1.status_code, 200)
        m1_id = r1.json()["id"]
        des_id = execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(m1_id,), fetch_one=True)["desenho_id"]
        # Zero foi normalizado para None
        self.assertIsNone(execute_query("SELECT area_sigef_ha FROM matriculas WHERE id = ?", params=(m1_id,), fetch_one=True)["area_sigef_ha"])

        r2 = self.client.post(f"/propriedades/{prop_id}/matriculas", json={
            "numero_matricula": "9002", "area_ha": 12.0, "desenho_id": des_id
        })
        self.assertEqual(r2.status_code, 200)
        m2_id = r2.json()["id"]

        # PUT parcial enviando apenas area_sigef_ha (sem numero_matricula)
        r_put = self.client.put(f"/matriculas/{m1_id}", json={"area_sigef_ha": 23.4567})
        self.assertEqual(r_put.status_code, 200, r_put.text)

        m1_row = execute_query("SELECT area_sigef_ha FROM matriculas WHERE id = ?", params=(m1_id,), fetch_one=True)
        m2_row = execute_query("SELECT area_sigef_ha, georreferenciamento FROM matriculas WHERE id = ?", params=(m2_id,), fetch_one=True)
        self.assertAlmostEqual(m1_row["area_sigef_ha"], 23.4567, places=4)
        self.assertAlmostEqual(m2_row["area_sigef_ha"], 23.4567, places=4)
        self.assertEqual(m2_row["georreferenciamento"], "UUID-SYNC-1")

    def test_parse_br_e_processar_matricula_ia_com_virgula_e_alias(self):
        self.assertAlmostEqual(_parse_float_br("1.234,5678"), 1234.5678, places=4)
        r_prop = self.client.post("/propriedades", json={"nome_propriedade": "Prop IA BR", "municipio": "Umuarama", "uf": "PR"})
        prop_id = r_prop.json()["id"]
        res = processar_matricula_ia({
            "propriedade_id": prop_id,
            "numero_matricula": "77.888",
            "area_ha": "1.200,5000",
            "area_certificada_ha": "1.205,1234",
        })
        self.assertTrue(res["sucesso"], res)
        self.assertAlmostEqual(res["area_registrada_ha"], 1200.5, places=4)
        self.assertAlmostEqual(res["area_sigef_ha"], 1205.1234, places=4)

    def test_desenho_como_fonte_unica_e_desvincular_nao_vaza_sigef(self):
        r_prop = self.client.post("/propriedades", json={"nome_propriedade": "Prop Desenho Sigef", "municipio": "Umuarama", "uf": "PR"})
        prop_id = r_prop.json()["id"]

        r1 = self.client.post(f"/propriedades/{prop_id}/matriculas", json={"numero_matricula": "D-1", "area_ha": 10.0})
        m1_id = r1.json()["id"]
        des_id = execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(m1_id,), fetch_one=True)["desenho_id"]
        r2 = self.client.post(f"/propriedades/{prop_id}/matriculas", json={"numero_matricula": "D-2", "area_ha": 15.0, "desenho_id": des_id})
        m2_id = r2.json()["id"]

        # Salva código e área SIGEF diretamente no desenho
        r_put_des = self.client.put(f"/desenhos/{des_id}", json={"codigo_sigef": "UUID-GLEBA-1", "area_sigef_ha": 25.4321})
        self.assertEqual(r_put_des.status_code, 200, r_put_des.text)

        des_row = execute_query("SELECT codigo_sigef, area_sigef_ha FROM desenhos WHERE id = ?", params=(des_id,), fetch_one=True)
        self.assertEqual(des_row["codigo_sigef"], "UUID-GLEBA-1")
        self.assertAlmostEqual(des_row["area_sigef_ha"], 25.4321, places=4)

        # Upload de Memorial SIGEF direto no desenho fica acessível também pela matrícula irmã
        r_up = self.client.post(f"/desenhos/{des_id}/sigef/memorial", files={"file": ("mem_gleba.pdf", b"%PDF-1.4 gleba", "application/pdf")})
        self.assertEqual(r_up.status_code, 200, r_up.text)
        r_dl_m2 = self.client.get(f"/matriculas/{m2_id}/sigef/memorial")
        self.assertEqual(r_dl_m2.status_code, 200)
        self.assertIn(b"gleba", r_dl_m2.content)

        # Desvincular m2 sem copiar geometria não deve vazar o SIGEF da gleba para m2
        r_desv = self.client.post(f"/matriculas/{m2_id}/desvincular-desenho", json={"copiar_geometria": False})
        self.assertEqual(r_desv.status_code, 200, r_desv.text)
        m2_apos = execute_query("SELECT desenho_id, georreferenciamento, area_sigef_ha FROM matriculas WHERE id = ?", params=(m2_id,), fetch_one=True)
        self.assertNotEqual(m2_apos["desenho_id"], des_id)
        self.assertIsNone(m2_apos["georreferenciamento"])
        self.assertIsNone(m2_apos["area_sigef_ha"])

        # Limpeza do arquivo gerado
        self.client.delete(f"/desenhos/{des_id}/sigef/memorial")


if __name__ == "__main__":
    unittest.main()
