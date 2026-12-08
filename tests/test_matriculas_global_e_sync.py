import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from api import app
from database.connection import DatabaseManager


class TestMatriculasGlobalESync(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        with DatabaseManager() as conn:
            cur = conn.execute(
                "INSERT INTO propriedades (nome_propriedade, municipio, uf) VALUES (?, ?, ?)",
                ("Fazenda Teste Matrículas", "Umuarama", "PR"),
            )
            self.prop_id = cur.lastrowid
            cur_m = conn.execute(
                """
                INSERT INTO matriculas (propriedade_id, numero_matricula, cri_comarca, area_ha, caminho_arquivo_pdf)
                VALUES (?, ?, ?, ?, ?)
                """,
                (self.prop_id, "88123", "1º CRI Umuarama", 42.5, "/tmp/fake_mat_88123.pdf"),
            )
            self.mat_id = cur_m.lastrowid
            conn.commit()

    def tearDown(self):
        with DatabaseManager() as conn:
            conn.execute("DELETE FROM matriculas WHERE id = ?", (self.mat_id,))
            conn.execute("DELETE FROM propriedades WHERE id = ?", (self.prop_id,))
            conn.commit()

    def test_get_matriculas_global_retorna_propriedade_e_flags(self):
        res = self.client.get("/matriculas")
        self.assertEqual(res.status_code, 200)
        dados = res.json()
        alvo = next((m for m in dados if m["id"] == self.mat_id), None)
        self.assertIsNotNone(alvo)
        self.assertEqual(alvo["numero_matricula"], "88123")
        self.assertEqual(alvo["nome_propriedade"], "Fazenda Teste Matrículas")
        self.assertTrue(alvo["tem_pdf"])
        self.assertFalse(alvo["tem_pdf_limpo"])

    def test_sincronizar_arquivos_matriculas_sem_sessao(self):
        import asyncio
        from services.gestores.nuvem_sync import sincronizar_arquivos_matriculas

        with patch("services.gestores.nuvem_sync.carregar_sessao", return_value={}):
            res = asyncio.run(sincronizar_arquivos_matriculas())
        self.assertFalse(res["sucesso"])
        self.assertEqual(res["enviados"], 0)
        self.assertEqual(res["baixados"], 0)

    def test_sincronizar_arquivos_matriculas_upload_e_download(self):
        import asyncio
        from services.gestores.nuvem_sync import sincronizar_arquivos_matriculas

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_local = os.path.join(tmpdir, "certidao_local.pdf")
            with open(pdf_local, "wb") as f:
                f.write(b"%PDF-1.4 TESTE")

            with DatabaseManager() as conn:
                conn.execute(
                    "UPDATE matriculas SET caminho_arquivo_pdf = ? WHERE id = ?",
                    (pdf_local, self.mat_id),
                )
                conn.commit()

            status_resp = MagicMock()
            status_resp.status_code = 200
            status_resp.json.return_value = {"arquivos": {}}

            upload_resp = MagicMock()
            upload_resp.status_code = 200

            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.__aexit__.return_value = False
            mock_client.get.return_value = status_resp
            mock_client.post.return_value = upload_resp

            with patch("services.gestores.nuvem_sync.carregar_sessao", return_value={"token": "tok_teste"}), \
                 patch("services.gestores.nuvem_sync.httpx.AsyncClient", return_value=mock_client):
                res = asyncio.run(sincronizar_arquivos_matriculas())

            self.assertTrue(res["sucesso"])
            self.assertEqual(res["enviados"], 1)
            self.assertEqual(res["baixados"], 0)
            mock_client.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
