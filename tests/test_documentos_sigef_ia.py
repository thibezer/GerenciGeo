"""
Testes para absorção por IA e armazenamento/apresentação de Memorial e Mapa SIGEF (oficiais).
"""
import os
import tempfile
import unittest
from fastapi.testclient import TestClient

from api import app
from database.connection import DatabaseManager, execute_query
from database.models import create_tables
from scripts.cadastrar_matricula_ia import processar_matricula_ia
from services.gestores.matricula_manager import obter_caminhos_sigef
from services.gestores.triagem_matriculas_service import (
    atualizar_observacao_triagem,
    listar_triagem_entrada,
    salvar_arquivo_triagem,
)


class TestDocumentosSigefIA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with DatabaseManager() as conn:
            create_tables(conn)

    def setUp(self):
        self.client = TestClient(app)
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.prop_id = None
        self.mat_id = None

        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO propriedades (nome_propriedade, municipio, uf) VALUES (?, ?, ?)",
                ("Fazenda SIGEF Teste", "Umuarama", "PR"),
            )
            self.prop_id = cursor.lastrowid
            cursor.execute(
                """
                INSERT INTO matriculas (propriedade_id, numero_matricula, denominacao, area_ha)
                VALUES (?, ?, ?, ?)
                """,
                (self.prop_id, "88.777", "Lote Teste SIGEF", 24.2),
            )
            self.mat_id = cursor.lastrowid
            conn.commit()

    def tearDown(self):
        if self.mat_id:
            execute_query(
                "DELETE FROM arquivos_enviados_ia WHERE entidade_tipo = 'matricula' AND entidade_id = ?",
                params=(self.mat_id,),
                commit=True,
            )
            execute_query("DELETE FROM matriculas WHERE id = ?", params=(self.mat_id,), commit=True)
        if self.prop_id:
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(self.prop_id,), commit=True)
        self.tmp_dir.cleanup()

    def test_upload_download_delete_memorial_e_mapa_sigef(self):
        # 1. Upload Memorial SIGEF
        res_mem = self.client.post(
            f"/matriculas/{self.mat_id}/sigef/memorial",
            files={"file": ("memorial_sigef.pdf", b"%PDF-1.4 memorial teste", "application/pdf")},
        )
        self.assertEqual(res_mem.status_code, 200, res_mem.text)
        self.assertTrue(res_mem.json().get("sucesso"))

        # 2. Upload Mapa SIGEF
        res_map = self.client.post(
            f"/matriculas/{self.mat_id}/sigef/mapa",
            files={"file": ("mapa_sigef.pdf", b"%PDF-1.4 mapa teste", "application/pdf")},
        )
        self.assertEqual(res_map.status_code, 200, res_map.text)
        self.assertTrue(res_map.json().get("sucesso"))

        caminhos = obter_caminhos_sigef(self.mat_id)
        self.assertIsNotNone(caminhos["memorial"])
        self.assertIsNotNone(caminhos["mapa"])
        self.assertTrue(os.path.exists(caminhos["memorial"]))
        self.assertTrue(os.path.exists(caminhos["mapa"]))

        # 3. Download
        dl_mem = self.client.get(f"/matriculas/{self.mat_id}/sigef/memorial")
        self.assertEqual(dl_mem.status_code, 200)
        self.assertIn(b"memorial teste", dl_mem.content)

        dl_map = self.client.get(f"/matriculas/{self.mat_id}/sigef/mapa")
        self.assertEqual(dl_map.status_code, 200)
        self.assertIn(b"mapa teste", dl_map.content)

        # 4. Delete
        del_mem = self.client.delete(f"/matriculas/{self.mat_id}/sigef/memorial")
        self.assertEqual(del_mem.status_code, 200)
        del_map = self.client.delete(f"/matriculas/{self.mat_id}/sigef/mapa")
        self.assertEqual(del_map.status_code, 200)

        caminhos_apos = obter_caminhos_sigef(self.mat_id)
        self.assertIsNone(caminhos_apos["memorial"])
        self.assertIsNone(caminhos_apos["mapa"])

    def test_processar_matricula_ia_com_memorial_e_mapa_sigef(self):
        mem_path = os.path.join(self.tmp_dir.name, "Memorial_SIGEF_88777.pdf")
        map_path = os.path.join(self.tmp_dir.name, "Mapa_SIGEF_88777.pdf")
        with open(mem_path, "wb") as f:
            f.write(b"%PDF-1.4 memorial ia")
        with open(map_path, "wb") as f:
            f.write(b"%PDF-1.4 mapa ia")

        uuid_sigef = "a1b2c3d4-e5f6-7890-abcd-1234567890ef"
        res = processar_matricula_ia(
            {
                "propriedade_id": self.prop_id,
                "numero_matricula": "88.777",
                "codigo_sigef": uuid_sigef,
                "area_sigef_ha": 24.3156,
            },
            caminho_memorial_sigef=mem_path,
            caminho_mapa_sigef=map_path,
        )
        self.assertTrue(res["sucesso"])
        self.assertEqual(res["matricula_id"], self.mat_id)
        self.assertAlmostEqual(res["area_sigef_ha"], 24.3156, places=4)
        self.assertTrue(os.path.exists(res["arquivo_memorial_sigef_salvo"]))
        self.assertTrue(os.path.exists(res["arquivo_mapa_sigef_salvo"]))

        row = execute_query(
            "SELECT georreferenciamento, area_sigef_ha, caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef FROM matriculas WHERE id = ?",
            params=(self.mat_id,),
            fetch_one=True,
        )
        self.assertEqual(row["georreferenciamento"], uuid_sigef)
        self.assertAlmostEqual(row["area_sigef_ha"], 24.3156, places=4)
        self.assertEqual(row["caminho_arquivo_memorial_sigef"], res["arquivo_memorial_sigef_salvo"])
        self.assertEqual(row["caminho_arquivo_mapa_sigef"], res["arquivo_mapa_sigef_salvo"])

        # Localiza matrícula existente apenas pelo UUID SIGEF na segunda chamada
        res2 = processar_matricula_ia(
            {"codigo_sigef": uuid_sigef, "area_sigef_ha": 24.3200}
        )
        self.assertTrue(res2["sucesso"])
        self.assertEqual(res2["matricula_id"], self.mat_id)

    def test_triagem_tipo_documento_sigef(self):
        pasta_inbox = os.path.join(self.tmp_dir.name, "inbox")
        salvo = salvar_arquivo_triagem(
            nome_original="memorial_parcela.pdf",
            conteudo_bytes=b"%PDF-1.4 triagem",
            tipo_vinculo="proprietario",
            tipo_documento="memorial_sigef",
            observacao="Parcela certificada",
            pasta=pasta_inbox,
        )
        self.assertEqual(salvo["tipo_documento"], "memorial_sigef")

        listagem = listar_triagem_entrada(pasta=pasta_inbox, verificar_historico=False)
        self.assertEqual(listagem["total"], 1)
        self.assertEqual(listagem["arquivos"][0]["tipo_documento"], "memorial_sigef")

        atualizado = atualizar_observacao_triagem(
            nome_arquivo=salvo["nome"],
            tipo_documento="mapa_sigef",
            pasta=pasta_inbox,
        )
        self.assertEqual(atualizado["tipo_documento"], "mapa_sigef")
