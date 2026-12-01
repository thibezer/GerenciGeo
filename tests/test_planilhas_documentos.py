import json
import re
import unittest
from unittest.mock import patch

from services.documentacao.cartorio.data_fetcher import gerar_tabela_divisas_html
from services.documentacao.cartorio.laudos_imovel import (
    gerar_declaracao_responsabilidade_html,
    gerar_laudo_tecnico_html,
    gerar_requerimento_cartorio_html,
    gerar_termo_responsabilidade_sigef_html,
)


def _extrair_tabelas_json(html: str) -> list[dict]:
    """Extrai os payloads JSON embutidos em `<ui-tabela modo="documento">`."""
    blocos = re.findall(r'<script type="application/json">(.*?)</script>', html, re.DOTALL)
    return [json.loads(b.replace("<\\/", "/")) if False else json.loads(b.replace("<\\/", "</")) for b in blocos]


def _dados_unificados_mock():
    mat1 = {
        "id": 10,
        "numero_matricula": "679",
        "denominacao": "Lote nº 6-A",
        "area_ha": 118.7490,
        "area_sigef_ha": 179.8138,
        "cri_comarca": "Umuarama",
        "georreferenciamento": "COD-SIGEF-UNICO",
    }
    mat2 = {
        "id": 11,
        "numero_matricula": "682",
        "denominacao": "Lote nº 5",
        "area_ha": 53.4000,
        "area_sigef_ha": 179.8138,
        "cri_comarca": "Umuarama",
        "georreferenciamento": "COD-SIGEF-UNICO",
    }
    return {
        "lev": {
            "id": 1,
            "numero_trt": "TRT-123",
            "data_quitacao_trt": "2026-01-10",
            "nome_profissional": "Eng. Teste",
            "registro_profissional": "CREA-PR 1234",
            "codigo_credenciado": "XYZ",
            "endereco_profissional": "Rua A, 100",
            "formacao_profissional": "Engenheiro Agrimensor",
            "nacionalidade_profissional": "brasileiro",
        },
        "prop": {
            "id": 1,
            "nome_propriedade": "Fazenda Teste Unificada",
            "municipio": "Umuarama",
            "uf": "PR",
            "codigo_incra": "123456",
            "registro_car": "PR-123",
        },
        "mat": mat1,
        "grupo_matriculas": [mat1, mat2],
        "is_unificada": True,
        "numeros_matricula_str": "679 e 682",
        "denominacoes_str": "Lote nº 6-A e Lote nº 5",
        "rotulo_matricula": "Matrículas nºs",
        "desenho_id": 5,
        "matricula_desenho_id": 10,
        "owners": [{
            "nome_completo": "João da Silva",
            "cpf_cnpj": "12345678900",
            "rg_ie": "1234567",
            "rg_orgao": "SSP",
            "rg_uf": "PR",
            "estado_civil": "solteiro",
            "nacionalidade": "brasileiro",
            "profissao": "agricultor",
            "endereco_completo": "Rua B, 200",
            "cidade": "Umuarama",
            "estado": "PR",
            "genero": "M",
        }],
    }


class TestPlanilhasDocumentos(unittest.TestCase):
    def test_laudo_tecnico_gleba_unificada_nao_repete_area_sigef_e_tem_rodape(self):
        dados = _dados_unificados_mock()
        pontos_mock = [
            {
                "codigo_completo": "TST-M-0001",
                "tipo_ponto": "M",
                "este": 250000.12,
                "norte": 7350000.34,
                "altitude": 320.50,
                "numero": 1,
                "matricula_id": 10,
                "numero_matricula": "679",
                "denominacao": "Lote nº 6-A",
            }
        ]
        with patch("services.documentacao.cartorio.laudos_imovel.obter_dados_comuns", return_value=dados), \
             patch("services.documentacao.cartorio.laudos_imovel.execute_query", side_effect=[pontos_mock, {"avg_lon": -53.3}]):
            html = gerar_laudo_tecnico_html(1, 10)

        tabelas = _extrair_tabelas_json(html)
        self.assertGreaterEqual(len(tabelas), 2)

        resumo = tabelas[0]
        self.assertEqual(resumo["dados"][0]["area_sigef"], "Unificada")
        self.assertEqual(resumo["dados"][1]["area_sigef"], "Unificada")
        self.assertEqual(resumo["rodape"][0]["denominacao"], "Total")
        self.assertEqual(resumo["rodape"][0]["matricula"], "2 matrículas")
        self.assertEqual(resumo["rodape"][0]["area_reg"], "172,1490 ha")
        self.assertEqual(resumo["rodape"][0]["area_sigef"], "179,8138 ha")

        pontos_tab = tabelas[1]
        self.assertEqual(pontos_tab["rodape"][0]["vertice"], "Total")
        self.assertEqual(pontos_tab["rodape"][0]["tipo"], "1 vértice(s)")

    def test_laudo_tecnico_gleba_unificada_sem_area_sigef_exibe_unificada(self):
        dados = _dados_unificados_mock()
        for m in dados["grupo_matriculas"]:
            m["area_sigef_ha"] = None
            m["georreferenciamento"] = None
        with patch("services.documentacao.cartorio.laudos_imovel.obter_dados_comuns", return_value=dados), \
             patch("services.documentacao.cartorio.laudos_imovel.execute_query", side_effect=[[], {"avg_lon": -53.3}]):
            html = gerar_laudo_tecnico_html(1, 10)

        tabelas = _extrair_tabelas_json(html)
        resumo = tabelas[0]
        self.assertEqual(resumo["dados"][0]["area_sigef"], "Unificada")
        self.assertEqual(resumo["dados"][1]["area_sigef"], "Unificada")
        self.assertEqual(resumo["rodape"][0]["area_sigef"], "172,1490 ha")

    def test_requerimento_declaracao_e_termo_rt_possuem_rodape_total(self):
        dados = _dados_unificados_mock()
        with patch("services.documentacao.cartorio.laudos_imovel.obter_dados_comuns", return_value=dados):
            req_html = gerar_requerimento_cartorio_html(1, 10)
            decl_html = gerar_declaracao_responsabilidade_html(1, 10)
            rt_html = gerar_termo_responsabilidade_sigef_html(1, 10)

        for html_doc in (req_html, decl_html, rt_html):
            tabelas = _extrair_tabelas_json(html_doc)
            self.assertEqual(len(tabelas), 1)
            rodape = tabelas[0]["rodape"]
            self.assertEqual(rodape[0]["denominacao"], "Total")
            self.assertEqual(rodape[0]["matricula"], "2 matrículas")

    def test_tabela_divisas_rodape_com_extensao_total(self):
        segmentos = [
            {
                "ini_nome": "XRXR-M-0001",
                "fim_nome": "XRXR-P-0001",
                "ini_lat": -23.980380792086,
                "ini_lon": -53.861554690638,
                "ini_alt": 329.01,
                "fim_lat": -23.989536328926,
                "fim_lon": -53.845838701306,
                "fim_alt": 271.24,
            },
            {
                "ini_nome": "XRXR-P-0001",
                "fim_nome": "XRXR-V-0001",
                "ini_lat": -23.989536328926,
                "ini_lon": -53.845838701306,
                "ini_alt": 271.24,
                "fim_lat": -23.989859988144,
                "fim_lon": -53.845282972940,
                "fim_alt": 254.47,
            },
        ]
        html = str(gerar_tabela_divisas_html(1, 1, segmentos=segmentos))
        tabelas = _extrair_tabelas_json(html)
        rodape = tabelas[0]["rodape"][0]
        self.assertEqual(rodape["azimute"], "2 trecho(s)")
        self.assertEqual(rodape["distancia"], "1960,75 m")


if __name__ == "__main__":
    unittest.main()
