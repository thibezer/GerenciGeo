"""
tests/test_cadastrar_matricula_ia.py — Testes unitários para o script de automação de matrículas e propriedades via IA.
"""

import os
import unittest
import tempfile
import json
from scripts.cadastrar_matricula_ia import (
    converter_area_para_hectares,
    processar_matricula_ia
)
from database.connection import execute_query


class TestCadastrarMatriculaIA(unittest.TestCase):

    def test_converter_area_para_hectares(self):
        # 1. Alqueire paulista (PR/SP) = 2,42 ha
        self.assertEqual(converter_area_para_hectares({"area_alqueires": 40.0, "tipo_alqueire": "paulista"}), 96.8)
        self.assertEqual(converter_area_para_hectares({"area_alqueires": 10.0}, uf="PR"), 24.2)
        
        # 2. Alqueire mineiro/goiano = 4,84 ha
        self.assertEqual(converter_area_para_hectares({"area_alqueires": 10.0, "tipo_alqueire": "mineiro"}), 48.4)
        
        # 3. Metros quadrados
        self.assertEqual(converter_area_para_hectares({"area_m2": 968000.0}), 96.8)
        
        # 4. Hectares direto
        self.assertEqual(converter_area_para_hectares({"area_ha": 150.55}), 150.55)

    def test_processar_matricula_nova_e_atualizacao(self):
        num_teste = "998877"
        
        # Limpa dados residuais se existirem
        m_antiga = execute_query("SELECT id, propriedade_id FROM matriculas WHERE numero_matricula = ?", params=(num_teste,), fetch_one=True)
        if m_antiga:
            execute_query("DELETE FROM matriculas WHERE id = ?", params=(m_antiga["id"],), commit=True)
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(m_antiga["propriedade_id"],), commit=True)

        payload = {
            "numero_matricula": num_teste,
            "nome_propriedade": "Fazenda Teste Matrícula IA",
            "municipio": "Iporã",
            "uf": "PR",
            "area_alqueires": 20.0,
            "codigo_ccir": "718.092.999.000-1",
            "codigo_itr": "1.234.567-8",
            "livro_registro": "2",
            "folha_registro": "1",
            "cri_comarca": "Iporã",
            "georreferenciamento": "Inicia no marco M1... segue até M2...",
            "proprietarios": [
                {
                    "nome": "Proprietário Teste",
                    "cpf": "52998224725",
                    "percentual": 100.0
                }
            ]
        }

        # 1. Criação
        res = processar_matricula_ia(payload)
        self.assertTrue(res["sucesso"], f"Falha no processamento: {res}")
        self.assertIn(res["acao_propriedade"], ["CRIADA", "EXISTENTE"])
        self.assertEqual(res["acao_matricula"], "CRIADA")
        self.assertEqual(res["area_registrada_ha"], 48.4) # 20 alqueires paulistas = 48.4 ha

        prop_id = res["propriedade_id"]
        mat_id = res["matricula_id"]

        # 2. Atualização enriquecida com anexo de PDF
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(b"%PDF-1.4 Fake PDF Content")
            tmp_path = tmp.name

        try:
            payload_upd = {
                "numero_matricula": num_teste,
                "propriedade_id": prop_id,
                "denominacao": "Lotes 1 e 2 - Gleba Teste Atualizada",
                "codigo_car": "PR-4110607-CAR-TESTE-123"
            }
            res_upd = processar_matricula_ia(payload_upd, caminho_pdf=tmp_path)
            self.assertTrue(res_upd["sucesso"])
            self.assertEqual(res_upd["acao_matricula"], "ATUALIZADA")
            self.assertIsNotNone(res_upd["arquivo_pdf_salvo"])
            self.assertTrue(os.path.exists(res_upd["arquivo_pdf_salvo"]))
            
            # Limpeza do arquivo salvo
            if os.path.exists(res_upd["arquivo_pdf_salvo"]):
                os.remove(res_upd["arquivo_pdf_salvo"])
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_cli_execution_matricula(self):
        import subprocess
        payload = json.dumps({
            "numero_matricula": "554433",
            "nome_propriedade": "Sítio Teste CLI",
            "municipio": "Cascavel",
            "uf": "PR",
            "area_ha": 35.5
        })
        cmd = [
            "python",
            "scripts/cadastrar_matricula_ia.py",
            "--json",
            payload
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__)))
        self.assertEqual(p.returncode, 0, f"Erro CLI: {p.stderr}")
        data = json.loads(p.stdout)
        self.assertTrue(data["sucesso"])
        self.assertEqual(data["numero_matricula"], "554433")
        self.assertEqual(data["area_registrada_ha"], 35.5)

    def test_desenho_tranca_readonly_enriquecimento_e_anti_colisao_comarca(self):
        num_comum = "112233"
        rows_old = execute_query(
            "SELECT id, propriedade_id FROM matriculas WHERE numero_matricula = ?",
            params=(num_comum,),
            fetch_all=True,
        ) or []
        for r in rows_old:
            execute_query("DELETE FROM levantamentos WHERE propriedade_id = ?", params=(r["propriedade_id"],), commit=True)
            execute_query("DELETE FROM matriculas WHERE id = ?", params=(r["id"],), commit=True)
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(r["propriedade_id"],), commit=True)

        # 1. Criação em Umuarama cria desenho_id automaticamente
        r_um = processar_matricula_ia({
            "numero_matricula": num_comum,
            "nome_propriedade": "Fazenda Umuarama",
            "municipio": "Umuarama",
            "cri_comarca": "Umuarama",
            "uf": "PR",
            "area_ha": 10.0,
        })
        self.assertTrue(r_um["sucesso"], r_um)
        self.assertIsNotNone(r_um["desenho_id"])

        # 2. Mesmo número em comarca diferente (Iporã) cria propriedade separada, sem colidir
        r_ip = processar_matricula_ia({
            "numero_matricula": num_comum,
            "nome_propriedade": "Fazenda Iporã",
            "municipio": "Iporã",
            "cri_comarca": "Iporã",
            "uf": "PR",
            "area_ha": 20.0,
        })
        self.assertTrue(r_ip["sucesso"], r_ip)
        self.assertNotEqual(r_ip["propriedade_id"], r_um["propriedade_id"])
        self.assertNotEqual(r_ip["matricula_id"], r_um["matricula_id"])

        # 3. Atualização sem sobrescrever preserva cri_comarca e reporta conflito; preenche folha vazia
        r_upd = processar_matricula_ia({
            "propriedade_id": r_um["propriedade_id"],
            "numero_matricula": num_comum,
            "cri_comarca": "Cruzeiro do Oeste",
            "folha_registro": "42",
        })
        self.assertTrue(r_upd["sucesso"], r_upd)
        self.assertEqual(r_upd["comarca"], "Umuarama")
        self.assertTrue(
            any(c["campo"] == "cri_comarca" and c["valor_atual"] == "Umuarama" for c in r_upd["campos_ignorados_por_conflito"]),
            r_upd["campos_ignorados_por_conflito"],
        )

        # 4. Atualização com sobrescrever=True altera e grava histórico
        r_over = processar_matricula_ia(
            {
                "propriedade_id": r_um["propriedade_id"],
                "numero_matricula": num_comum,
                "cri_comarca": "Umuarama 1º Ofício",
            },
            sobrescrever=True,
        )
        self.assertTrue(r_over["sucesso"], r_over)
        self.assertEqual(r_over["comarca"], "Umuarama 1º Ofício")
        hist = execute_query(
            "SELECT campo_alterado FROM matricula_historico_logs WHERE id_matricula = ?",
            params=(r_um["matricula_id"],),
            fetch_all=True,
        )
        self.assertTrue(any(h["campo_alterado"] == "cri_comarca" for h in hist), hist)

        # 5. Tranca Read-Only: levantamento ARQUIVADO bloqueia alteração via IA
        prof = execute_query("SELECT id FROM profissionais LIMIT 1", fetch_one=True)
        if not prof:
            prof_id = execute_query(
                "INSERT INTO profissionais (nome, registro) VALUES ('Prof Teste', '123')",
                commit=True,
            )
        else:
            prof_id = prof["id"]
        lev_id = execute_query(
            "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio, status) VALUES (?, ?, '2026-01-01', 'ARQUIVADO')",
            params=(r_um["propriedade_id"], prof_id),
            commit=True,
        )
        try:
            r_blk = processar_matricula_ia({
                "propriedade_id": r_um["propriedade_id"],
                "numero_matricula": num_comum,
                "codigo_itr": "9.999.999-9",
            })
            self.assertFalse(r_blk["sucesso"])
            self.assertEqual(r_blk.get("status_code"), 403)
        finally:
            execute_query("DELETE FROM levantamentos WHERE id = ?", params=(lev_id,), commit=True)

    def test_car_ccir_sem_matricula_confrontante_e_versionamento_pdf(self):
        # 1. CAR/CCIR sem número de matrícula
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f_car:
            f_car.write(b"%PDF-1.4 recibo car")
            car_path = f_car.name

        try:
            res_car = processar_matricula_ia(
                {
                    "tipo_documento": "car_ccir",
                    "nome_propriedade": "Sítio Recibo CAR IA",
                    "municipio": "Umuarama",
                    "uf": "PR",
                    "codigo_car": "PR-4128104-CAR-TESTE-999",
                },
                caminho_pdf=car_path,
            )
            self.assertTrue(res_car["sucesso"], res_car)
            self.assertEqual(res_car["acao_matricula"], "NAO_APLICAVEL_CAR_CCIR")
            self.assertTrue(res_car["arquivo_car_salvo"] and os.path.exists(res_car["arquivo_car_salvo"]))
            prop_car_id = res_car["propriedade_id"]
            if os.path.exists(res_car["arquivo_car_salvo"]):
                os.remove(res_car["arquivo_car_salvo"])
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(prop_car_id,), commit=True)
        finally:
            if os.path.exists(car_path):
                os.remove(car_path)

        # 2. Vínculo automático como confrontante + versionamento de PDF diferente
        prof = execute_query("SELECT id FROM profissionais LIMIT 1", fetch_one=True)
        prof_id = prof["id"] if prof else execute_query(
            "INSERT INTO profissionais (nome, registro) VALUES ('Prof Conf', '456')",
            commit=True,
        )
        prop_base = execute_query(
            "INSERT INTO propriedades (nome_propriedade, municipio, uf) VALUES ('Prop Base Conf', 'Umuarama', 'PR')",
            commit=True,
        )
        lev_id = execute_query(
            "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio, status) VALUES (?, ?, '2026-01-01', 'EM_ANDAMENTO')",
            params=(prop_base, prof_id),
            commit=True,
        )

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f1, \
             tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f2:
            f1.write(b"%PDF-1.4 certidao versao 1")
            f2.write(b"%PDF-1.4 certidao versao 2 atualizada")
            p1, p2 = f1.name, f2.name

        try:
            r1 = processar_matricula_ia(
                {
                    "numero_matricula": "445566",
                    "nome_propriedade": "Imóvel Confrontante Vizinho",
                    "municipio": "Umuarama",
                    "uf": "PR",
                    "proprietarios": [{"nome": "Vizinho Confrontante IA", "cpf": "52998224725"}],
                },
                caminho_pdf=p1,
                tipo_vinculo="confrontante",
                observacao="Confrontante Norte",
                levantamento_id=lev_id,
            )
            self.assertTrue(r1["sucesso"], r1)
            self.assertIsNotNone(r1["confrontante_vinculado"])
            self.assertTrue(r1["confrontante_vinculado"]["sucesso"])

            # Envia 2º PDF diferente: versiona sem sobrescrever o 1º
            r2 = processar_matricula_ia(
                {"propriedade_id": r1["propriedade_id"], "numero_matricula": "445566"},
                caminho_pdf=p2,
            )
            self.assertTrue(r2["sucesso"], r2)
            self.assertNotEqual(r1["arquivo_pdf_salvo"], r2["arquivo_pdf_salvo"])
            self.assertTrue(os.path.exists(r1["arquivo_pdf_salvo"]))
            self.assertTrue(os.path.exists(r2["arquivo_pdf_salvo"]))

            for arq in (r1["arquivo_pdf_salvo"], r2["arquivo_pdf_salvo"], r1.get("arquivo_pdf_limpo_salvo"), r2.get("arquivo_pdf_limpo_salvo")):
                if arq and os.path.exists(arq):
                    os.remove(arq)
            execute_query("DELETE FROM confrontantes WHERE levantamento_id = ?", params=(lev_id,), commit=True)
            execute_query("DELETE FROM matriculas WHERE id = ?", params=(r1["matricula_id"],), commit=True)
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(r1["propriedade_id"],), commit=True)
        finally:
            execute_query("DELETE FROM levantamentos WHERE id = ?", params=(lev_id,), commit=True)
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(prop_base,), commit=True)
            for tmp_p in (p1, p2):
                if os.path.exists(tmp_p):
                    os.remove(tmp_p)

    def test_alqueire_por_uf_divergencia_dry_run_e_extrair_texto_pdf(self):
        from scripts.cadastrar_matricula_ia import verificar_divergencia_area
        from scripts.verificar_arquivo_ia import extrair_texto_pdf

        # Alqueire inferido pela UF
        self.assertEqual(converter_area_para_hectares({"area_alqueires": 10.0}, uf="MG"), 48.4)
        self.assertEqual(converter_area_para_hectares({"area_alqueires": 10.0}, uf="BA"), 96.8)

        # Divergência de área
        aviso = verificar_divergencia_area({"area_ha": 50.0, "area_alqueires": 10.0}, uf="PR")
        self.assertIsNotNone(aviso)

        # Dry-run não grava propriedade/matrícula no banco
        num_dry = "77665544"
        res_dry = processar_matricula_ia({
            "numero_matricula": num_dry,
            "nome_propriedade": "Propriedade DryRun Teste",
            "municipio": "Umuarama",
            "uf": "PR",
            "area_ha": 24.2,
        }, dry_run=True)
        self.assertTrue(res_dry["sucesso"], res_dry)
        self.assertTrue(res_dry.get("dry_run"))
        row_chk = execute_query(
            "SELECT id FROM matriculas WHERE numero_matricula = ?",
            params=(num_dry,),
            fetch_one=True,
        )
        self.assertIsNone(row_chk)

        # Extração de texto nativo em PDF gerado com PyMuPDF
        import pymupdf as fitz
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            pdf_path = tmp.name
        try:
            doc = fitz.open()
            pg = doc.new_page()
            pg.insert_text((72, 72), "MEMORIAL DESCRITIVO SIGEF\nParcela: 12345678-1234-1234-1234-1234567890ab")
            doc.save(pdf_path)
            doc.close()

            res_txt = extrair_texto_pdf(pdf_path)
            self.assertTrue(res_txt["sucesso"], res_txt)
            self.assertTrue(res_txt["tem_texto_nativo"])
            self.assertIn("MEMORIAL DESCRITIVO SIGEF", res_txt["texto_completo"])
        finally:
            if os.path.exists(pdf_path):
                os.remove(pdf_path)


if __name__ == "__main__":
    unittest.main()
