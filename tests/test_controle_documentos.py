# -*- coding: utf-8 -*-
import re
import unittest
import uuid
from datetime import datetime
from fastapi.testclient import TestClient

from api import app
from database.connection import DatabaseManager, execute_query
from services.documentacao.cartorio.utils import obter_data_extenso
from services.documentacao.controle_documentos import (
    calcular_hash_conteudo_html,
    montar_codigo_documento,
)

client = TestClient(app)


class TestControleDocumentos(unittest.TestCase):
    def setUp(self):
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO profissionais (nome, registro, codigo_credenciado, conselho) VALUES ('Eng. Teste Controle', '12345', 'TST', 'CFTA')"
            )
            self.prof_id = cursor.lastrowid

            cpf = f"91{uuid.uuid4().int % 1000000000:09d}"
            cursor.execute(
                "INSERT INTO pessoas (nome, cpf_cnpj, rg, nacionalidade, profissao, estado_civil, endereco_completo) "
                "VALUES ('Proprietario Controle', ?, '123456', 'brasileiro', 'agricultor', 'Solteiro', 'Zona Rural')",
                (cpf,),
            )
            self.pessoa_id = cursor.lastrowid
            cursor.execute("INSERT INTO clientes (pessoa_id) VALUES (?)", (self.pessoa_id,))
            self.cliente_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO propriedades (nome_propriedade, municipio, uf, codigo_car) "
                "VALUES ('Fazenda Controle Hash', 'Umuarama', 'PR', 'PR-123456')"
            )
            self.prop_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO propriedade_clientes (propriedade_id, cliente_id, percentual_participacao) VALUES (?, ?, 100.0)",
                (self.prop_id, self.cliente_id),
            )

            cursor.execute(
                "INSERT INTO matriculas (propriedade_id, numero_matricula, area_ha, cri_comarca) VALUES (?, '99999', 50.0, 'Umuarama')",
                (self.prop_id,),
            )
            self.mat_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio, status, numero_trt, data_trt) "
                "VALUES (?, ?, '2026-11-30', 'EM_ANDAMENTO', 'TRT-2026-001', '2026-11-30')",
                (self.prop_id, self.prof_id),
            )
            self.lev_id = cursor.lastrowid
            conn.commit()

    def test_codigo_separado_por_tracos_sem_vxx(self):
        dt = datetime(2026, 11, 30, 8, 45, 12)
        cod = montar_codigo_documento("99.999", self.mat_id, "laudo_tec", "A3F9C2D1E0", momento=dt)
        self.assertEqual(cod, "99999-LAU-261130-084512-A3F9C2")
        self.assertNotRegex(cod, r"(?i)\bv\d+\b")

        cod_conf = montar_codigo_documento("99999", self.mat_id, "anuencia_ind", "99B10E00", confrontante_id=4, momento=dt)
        self.assertEqual(cod_conf, "99999-ANU04-261130-084512-99B10E")

    def test_hash_deterministico_ignora_barra_e_data_extenso(self):
        hoje = obter_data_extenso()
        html_a = f"""<html><body>
        <!-- BARRA_ACOES_INICIO --><div>Barra A</div><!-- BARRA_ACOES_FIM -->
        <p>Imóvel Fazenda X</p>
        <p>Umuarama-PR, {hoje}.</p>
        </body></html>"""
        html_b = """<html><body>
        <!-- BARRA_ACOES_INICIO --><div>Barra B diferente</div><!-- BARRA_ACOES_FIM -->
        <p>Imóvel   Fazenda X</p>
        <p>Umuarama-PR, {DATA_EXTENSO_EMISSAO}.</p>
        </body></html>"""
        html_c = html_a.replace("Fazenda X", "Fazenda Y")

        self.assertEqual(calcular_hash_conteudo_html(html_a), calcular_hash_conteudo_html(html_b))
        self.assertNotEqual(calcular_hash_conteudo_html(html_a), calcular_hash_conteudo_html(html_c))

    def test_preview_nao_registra_impressao_e_fluxo_completo(self):
        # 1. Preview da Declaração de Responsabilidade NÃO deve gravar no banco
        res_html = client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/declaracao-responsabilidade-html")
        self.assertEqual(res_html.status_code, 200)
        self.assertIn("data-controle-rodape", res_html.text)
        self.assertIn("__gerencigeoImprimir", res_html.text)

        rows = execute_query(
            "SELECT * FROM documentos_emitidos WHERE levantamento_id = ? AND matricula_id = ?",
            params=(self.lev_id, self.mat_id),
            fetch_all=True,
        )
        self.assertEqual(len(rows), 0)

        # 2. Status inicial deve ser nunca_impresso
        res_st1 = client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/status-controle")
        self.assertEqual(res_st1.status_code, 200)
        st1 = res_st1.json()
        self.assertEqual(st1["pecas"]["decl_resp"]["estado"], "nunca_impresso")

        # 3. Extrai o hash embutido no preview e simula o disparo da impressão
        m = re.search(r'"hashConteudo"\s*:\s*"([A-F0-9]{64})"', res_html.text)
        self.assertIsNotNone(m)
        hash_preview = m.group(1)

        res_reg = client.post(
            f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/registrar-impressao",
            json={"tipo_peca": "decl_resp", "hash_conteudo": hash_preview},
        )
        self.assertEqual(res_reg.status_code, 200)
        reg = res_reg.json()
        self.assertRegex(reg["codigo_documento"], r"^99999-DRL-\d{6}-\d{6}-[A-F0-9]{6}$")

        # 4. Status agora deve ser atualizado
        res_st2 = client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/status-controle")
        st2 = res_st2.json()
        self.assertEqual(st2["pecas"]["decl_resp"]["estado"], "atualizado")
        self.assertEqual(st2["pecas"]["decl_resp"]["ultimo_registro"]["codigo_documento"], reg["codigo_documento"])

        # 5. Altera um dado da propriedade -> peça já impressa vira desatualizada
        execute_query(
            "UPDATE propriedades SET nome_propriedade = 'Fazenda Controle Alterada' WHERE id = ?",
            params=(self.prop_id,),
            commit=True,
        )
        res_st3 = client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/status-controle")
        st3 = res_st3.json()
        self.assertEqual(st3["pecas"]["decl_resp"]["estado"], "desatualizado")
        self.assertNotEqual(
            st3["pecas"]["decl_resp"]["hash_curto_atual"],
            st3["pecas"]["decl_resp"]["ultimo_registro"]["hash_curto"],
        )

        # 6. Desfazer (cancelamento de impressão) retorna para nunca_impresso
        res_del = client.delete(
            f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/registros/{reg['id']}"
        )
        self.assertEqual(res_del.status_code, 200)
        res_st4 = client.get(f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/status-controle")
        self.assertEqual(res_st4.json()["pecas"]["decl_resp"]["estado"], "nunca_impresso")

    def test_dossie_lote_html_e_registro_itens(self):
        res_dos = client.get(
            f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/dossie-lote-html"
            "?pecas=decl_resp,termo_sigef&incluir_anuencias=false"
        )
        self.assertEqual(res_dos.status_code, 200)
        self.assertIn("Folha de Conferência do Dossiê", res_dos.text)
        self.assertIn("Declaração de Responsabilidade", res_dos.text)
        self.assertIn("Termo Resp. SIGEF", res_dos.text)
        self.assertIn("data-controle-rodape", res_dos.text)

        # Registra impressão do dossiê com itens filhos
        res_reg = client.post(
            f"/levantamentos/{self.lev_id}/matriculas/{self.mat_id}/documentos/registrar-impressao",
            json={
                "tipo_peca": "dossie_lote",
                "hash_conteudo": "A" * 64,
                "itens_lote": [
                    {"tipo_peca": "decl_resp", "hash_conteudo": "B" * 64},
                    {"tipo_peca": "termo_sigef", "hash_conteudo": "C" * 64},
                ],
            },
        )
        self.assertEqual(res_reg.status_code, 200)
        dados = res_reg.json()
        self.assertEqual(len(dados["itens_registrados"]), 2)
        self.assertIsNotNone(dados["lote_id"])


if __name__ == "__main__":
    unittest.main()
