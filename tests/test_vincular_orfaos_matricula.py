import unittest
from fastapi.testclient import TestClient

from api import app
from database.connection import DatabaseManager, execute_query
from services.gestores.matricula_manager import criar_matricula_propriedade


class TestVincularOrfaosMatricula(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        with DatabaseManager() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM segmentos")
            cur.execute("DELETE FROM pontos")
            cur.execute("DELETE FROM banco_pontos")
            cur.execute("DELETE FROM matriculas")
            cur.execute("DELETE FROM desenhos")
            cur.execute("DELETE FROM levantamentos")
            cur.execute("DELETE FROM propriedades")
            cur.execute("DELETE FROM profissionais")

            cur.execute("INSERT INTO profissionais (id, nome, registro, codigo_credenciado, conselho) VALUES (1, 'RT Teste', '12345', 'TST', 'CFTA')")
            cur.execute("INSERT INTO propriedades (id, nome_propriedade, municipio, uf) VALUES (10, 'Fazenda Sem Matrícula Inicial', 'Umuarama', 'PR')")
            cur.execute("INSERT INTO levantamentos (id, propriedade_id, profissional_id, data_inicio, status) VALUES (100, 10, 1, '2026-01-01', 'EM_ANDAMENTO')")

            # 4 vértices órfãos (matricula_id=NULL, desenho_id=NULL) formando um quadrado
            pts = [
                (1001, 'P-0001', 'P', -23.50, -53.40, 1),
                (1002, 'P-0002', 'P', -23.50, -53.39, 2),
                (1003, 'P-0003', 'P', -23.51, -53.39, 3),
                (1004, 'P-0004', 'P', -23.51, -53.40, 4),
            ]
            for pid, nome, tipo, lat, lon, ordem in pts:
                cur.execute(
                    """
                    INSERT INTO pontos (id, levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto, lat, lon, alt, ordem_caminhamento, status_ponto, camada_ciclo_vida)
                    VALUES (?, 100, NULL, NULL, ?, ?, ?, ?, 300.0, ?, 'CORRIGIDO', 'CAMPO')
                    """,
                    (pid, nome, tipo, lat, lon, ordem),
                )
            cur.execute(
                """
                INSERT INTO segmentos (id, levantamento_id, matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id, tipo_limite_sigef, metodo_posicionamento_sigef)
                VALUES (2001, 100, NULL, NULL, 1001, 1002, 'LA1', 'PG1')
                """
            )
            conn.commit()

    def test_primeira_matricula_adota_pontos_e_segmentos_orfaos(self):
        mat_id = criar_matricula_propriedade(10, {"numero_matricula": "9001", "area_ha": 110.0})

        pts = execute_query("SELECT matricula_id, desenho_id, camada_ciclo_vida FROM pontos WHERE levantamento_id = 100", fetch_all=True)
        self.assertEqual(len(pts), 4)
        for p in pts:
            self.assertEqual(p["matricula_id"], mat_id)
            self.assertIsNotNone(p["desenho_id"])
            self.assertEqual(p["camada_ciclo_vida"], "PERIMETRO")

        seg = execute_query("SELECT matricula_id, desenho_id FROM segmentos WHERE id = 2001", fetch_one=True)
        self.assertEqual(seg["matricula_id"], mat_id)
        self.assertIsNotNone(seg["desenho_id"])

        res = self.client.get(f"/matriculas/{mat_id}/auditoria")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertGreater(data["area_ha"], 0)
        self.assertGreater(data["perimetro_m"], 0)

    def test_endpoint_vincular_orfaos_em_lote_quando_ja_existe_matricula(self):
        # Cria primeira matrícula (adota 1001..1004) e depois segunda matrícula
        mat1_id = criar_matricula_propriedade(10, {"numero_matricula": "9001", "area_ha": 110.0})
        mat2_id = criar_matricula_propriedade(10, {"numero_matricula": "9002", "area_ha": 50.0})

        # Insere novo ponto órfão após já existirem matrículas
        with DatabaseManager() as conn:
            conn.execute(
                """
                INSERT INTO pontos (id, levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto, lat, lon, alt, ordem_caminhamento, status_ponto, camada_ciclo_vida)
                VALUES (1005, 100, NULL, NULL, 'P-0005', 'P', -23.52, -53.40, 300.0, 1, 'CORRIGIDO', 'CAMPO')
                """
            )
            conn.commit()

        # Terceira matrícula NÃO deve roubar o órfão automaticamente porque já havia matrícula
        mat3_id = criar_matricula_propriedade(10, {"numero_matricula": "9003", "area_ha": 25.0})
        pt_orfao = execute_query("SELECT matricula_id FROM pontos WHERE id = 1005", fetch_one=True)
        self.assertIsNone(pt_orfao["matricula_id"])

        # Endpoint vincula o órfão à matrícula 2
        res = self.client.post("/levantamentos/100/pontos/vincular-orfaos", json={"matricula_id": mat2_id})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["sucesso"])
        self.assertEqual(body["pontos_vinculados"], 1)

        pt_vinculado = execute_query("SELECT matricula_id, desenho_id, camada_ciclo_vida FROM pontos WHERE id = 1005", fetch_one=True)
        self.assertEqual(pt_vinculado["matricula_id"], mat2_id)
        self.assertIsNotNone(pt_vinculado["desenho_id"])
        self.assertEqual(pt_vinculado["camada_ciclo_vida"], "PERIMETRO")
        self.assertNotEqual(mat1_id, mat3_id)


if __name__ == "__main__":
    unittest.main()
