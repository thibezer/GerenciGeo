"""
Testes completos da entidade `desenhos` (Alternativa B):
- Criação automática e vínculo simétrico de múltiplas matrículas
- Proteção contra perda de pontos ao vincular na ordem "inversa"
- Conflito 409 quando ambos os desenhos têm geometria e resolução explícita
- Desvinculação com e sem cópia da geometria (pontos + segmentos remapeados)
- Exclusão simétrica de qualquer matrícula do grupo sem perder dados
- Resolução transparente por `desenho_id` em shapefile, ordenação, resumo-confrontantes e documentos
"""

import unittest
from fastapi.testclient import TestClient
from api import app
from database.connection import DatabaseManager, execute_query
from database.models import create_tables, migrar_entidade_desenhos


def _uma(sql, params=()):
    r = execute_query(sql, params=params, fetch_one=True)
    return dict(r) if r else None


class TestEntidadeDesenhos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with DatabaseManager() as conn:
            create_tables(conn)

    def setUp(self):
        self.client = TestClient(app)
        self.props = []
        self.profs = []

    def tearDown(self):
        for pid in self.props:
            execute_query("DELETE FROM propriedades WHERE id = ?", params=(pid,), commit=True)
        for pr_id in self.profs:
            execute_query("DELETE FROM profissionais WHERE id = ?", params=(pr_id,), commit=True)

    def _criar_cenario(self):
        prof_id = execute_query(
            "INSERT INTO profissionais (nome, registro, codigo_credenciado, conselho) VALUES ('Prof Desenho', '1234', 'DES', 'CFTA')",
            commit=True,
        )
        self.profs.append(prof_id)
        res_p = self.client.post("/propriedades", json={"nome_propriedade": "Fazenda B", "municipio": "Umuarama", "uf": "PR"})
        pid = res_p.json()["id"]
        self.props.append(pid)
        lev_id = execute_query(
            "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio) VALUES (?, ?, '2026-11-29')",
            params=(pid, prof_id),
            commit=True,
        )
        m1 = self.client.post(f"/propriedades/{pid}/matriculas", json={"numero_matricula": "1001", "denominacao": "Lote A", "area_ha": 10.0}).json()["id"]
        m2 = self.client.post(f"/propriedades/{pid}/matriculas", json={"numero_matricula": "1002", "denominacao": "Lote B", "area_ha": 15.0}).json()["id"]
        m3 = self.client.post(f"/propriedades/{pid}/matriculas", json={"numero_matricula": "1003", "denominacao": "Lote C", "area_ha": 20.0}).json()["id"]
        return pid, lev_id, m1, m2, m3

    def _inserir_poligono_4pts(self, lev_id, mat_id, prefixo="P"):
        coords = [(-23.50, -53.40), (-23.50, -53.39), (-23.51, -53.39), (-23.51, -53.40)]
        pids = []
        for idx, (lat, lon) in enumerate(coords, start=1):
            r = self.client.post(f"/levantamentos/{lev_id}/pontos", json={
                "nome_vertice": f"{prefixo}-{idx:04d}",
                "tipo_ponto": "P",
                "lat": lat,
                "lon": lon,
                "alt": 400.0,
                "matricula_id": mat_id,
                "status_ponto": "CORRIGIDO",
            })
            self.assertEqual(r.status_code, 200, r.text)
            pt = _uma("SELECT id FROM pontos WHERE levantamento_id = ? AND nome_vertice = ?", (lev_id, f"{prefixo}-{idx:04d}"))
            pids.append(pt["id"])
        ordem_payload = {"pontos_ordem": [{"id": pid, "ordem": i + 1} for i, pid in enumerate(pids)]}
        r_ord = self.client.post(f"/levantamentos/{lev_id}/matriculas/{mat_id}/salvar-ordem", json=ordem_payload)
        self.assertEqual(r_ord.status_code, 200, r_ord.text)
        return pids

    def test_vincular_protege_geometria_mesmo_na_ordem_inversa(self):
        pid, lev_id, m1, m2, _ = self._criar_cenario()
        # Matrícula 2 recebe o polígono (Matrícula 1 está vazia)
        self._inserir_poligono_4pts(lev_id, m2, "INV")
        des_m2 = _uma("SELECT desenho_id FROM matriculas WHERE id = ?", (m2,))["desenho_id"]

        # Usuário liga M2 -> M1 (ou [M1, M2] com M1 primeiro): os pontos de M2 NÃO podem sumir!
        res = self.client.post("/desenhos/vincular", json={"matricula_ids": [m1, m2], "nome": "Gleba Única"})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["desenho_id"], des_m2)
        self.assertEqual(body["pontos"], 4)
        self.assertEqual(body["segmentos"], 4)

        # Tanto M1 quanto M2 exportam shapefile idêntico (geometria igual) e salvam ordem normalmente
        r_shp1 = self.client.get(f"/levantamentos/{lev_id}/matriculas/{m1}/exportar-shapefile")
        r_shp2 = self.client.get(f"/levantamentos/{lev_id}/matriculas/{m2}/exportar-shapefile")
        self.assertEqual(r_shp1.status_code, 200)
        self.assertEqual(r_shp2.status_code, 200)
        import io, zipfile, shapefile
        with zipfile.ZipFile(io.BytesIO(r_shp1.content)) as z1, zipfile.ZipFile(io.BytesIO(r_shp2.content)) as z2:
            self.assertEqual(sorted(z1.namelist()), sorted(z2.namelist()))
            sf1 = shapefile.Reader(shp=io.BytesIO(z1.read("perimetro.shp")), dbf=io.BytesIO(z1.read("perimetro.dbf")))
            sf2 = shapefile.Reader(shp=io.BytesIO(z2.read("perimetro.shp")), dbf=io.BytesIO(z2.read("perimetro.dbf")))
            self.assertEqual(sf1.shapes()[0].points, sf2.shapes()[0].points)

        r_reord = self.client.post(f"/levantamentos/{lev_id}/matriculas/{m1}/reordenar")
        self.assertEqual(r_reord.status_code, 200, r_reord.text)

    def test_conflito_409_quando_dois_desenhos_tem_dados_e_resolucao(self):
        pid, lev_id, m1, m2, _ = self._criar_cenario()
        self._inserir_poligono_4pts(lev_id, m1, "A")
        self._inserir_poligono_4pts(lev_id, m2, "B")
        des_m1 = _uma("SELECT desenho_id FROM matriculas WHERE id = ?", (m1,))["desenho_id"]
        des_m2 = _uma("SELECT desenho_id FROM matriculas WHERE id = ?", (m2,))["desenho_id"]

        # Tentar unir sem acao_conflito deve retornar 409 com detalhes dos dois desenhos
        res_conf = self.client.post("/desenhos/vincular", json={"matricula_ids": [m1, m2]})
        self.assertEqual(res_conf.status_code, 409)
        conflitos = res_conf.json()["conflito_desenhos"]
        self.assertEqual({c["desenho_id"] for c in conflitos}, {des_m1, des_m2})

        # Escolhendo usar o desenho de M2
        res_ok = self.client.post("/desenhos/vincular", json={
            "matricula_ids": [m1, m2],
            "acao_conflito": f"usar_desenho:{des_m2}",
        })
        self.assertEqual(res_ok.status_code, 200, res_ok.text)
        self.assertEqual(res_ok.json()["desenho_id"], des_m2)
        self.assertEqual(res_ok.json()["pontos"], 4)

    def test_desvincular_com_e_sem_copia_e_exclusao_simetrica(self):
        pid, lev_id, m1, m2, m3 = self._criar_cenario()
        self._inserir_poligono_4pts(lev_id, m1, "GRP")
        self.client.post("/desenhos/vincular", json={"matricula_ids": [m1, m2, m3]})
        des_grupo = _uma("SELECT desenho_id FROM matriculas WHERE id = ?", (m1,))["desenho_id"]

        # Desvincular M2 com cópia da geometria
        res_cop = self.client.post(f"/matriculas/{m2}/desvincular-desenho", json={"copiar_geometria": True})
        self.assertEqual(res_cop.status_code, 200, res_cop.text)
        des_m2 = res_cop.json()["desenho_id"]
        self.assertNotEqual(des_m2, des_grupo)
        pts_m2 = execute_query("SELECT COUNT(*) AS c FROM pontos WHERE desenho_id = ?", params=(des_m2,), fetch_one=True)["c"]
        segs_m2 = execute_query("SELECT COUNT(*) AS c FROM segmentos WHERE desenho_id = ?", params=(des_m2,), fetch_one=True)["c"]
        self.assertEqual(pts_m2, 4)
        self.assertEqual(segs_m2, 4)

        # Desvincular M2 novamente sem precisar: retorna ja_individual=True
        res_noop = self.client.post(f"/matriculas/{m2}/desvincular-desenho", json={"copiar_geometria": False})
        self.assertTrue(res_noop.json()["ja_individual"])

        # No grupo original [M1, M3], excluir M1 (que originalmente inseriu os pontos!) deve funcionar e preservar tudo para M3!
        res_del_m1 = self.client.delete(f"/matriculas/{m1}")
        self.assertEqual(res_del_m1.status_code, 200, res_del_m1.text)
        pts_grupo = execute_query("SELECT COUNT(*) AS c FROM pontos WHERE desenho_id = ?", params=(des_grupo,), fetch_one=True)["c"]
        segs_grupo = execute_query("SELECT COUNT(*) AS c FROM segmentos WHERE desenho_id = ?", params=(des_grupo,), fetch_one=True)["c"]
        self.assertEqual(pts_grupo, 4)
        self.assertEqual(segs_grupo, 4)

        # Tentar excluir M3 (agora a última do grupo com dados) deve bloquear com 409!
        res_del_m3 = self.client.delete(f"/matriculas/{m3}")
        self.assertEqual(res_del_m3.status_code, 409)

    def test_renomear_e_listar_desenhos(self):
        pid, lev_id, m1, m2, _ = self._criar_cenario()
        res_v = self.client.post("/desenhos/vincular", json={"matricula_ids": [m1, m2]})
        did = res_v.json()["desenho_id"]

        res_ren = self.client.put(f"/desenhos/{did}", json={"nome": "Gleba Norte Unificada"})
        self.assertEqual(res_ren.status_code, 200)
        self.assertEqual(res_ren.json()["nome"], "Gleba Norte Unificada")

        lista_prop = self.client.get(f"/propriedades/{pid}/desenhos").json()
        alvo = next(d for d in lista_prop if d["id"] == did)
        self.assertEqual(alvo["nome"], "Gleba Norte Unificada")
        self.assertEqual(alvo["qtd_matriculas"], 2)

        lista_lev = self.client.get(f"/levantamentos/{lev_id}/desenhos").json()
        self.assertEqual(len(lista_lev), len(lista_prop))

    def test_migracao_preserva_desenho_principal_sem_misturar_residuo_derivada(self):
        pid, lev_id, m1, m2, _ = self._criar_cenario()
        # Simula cenário legado: m1 tem 4 segmentos, m2 apontava para m1 mas tinha 1 segmento residual oculto
        self._inserir_poligono_4pts(lev_id, m1, "ORIG")
        self._inserir_poligono_4pts(lev_id, m2, "RESID")
        with DatabaseManager() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE matriculas SET desenho_id = NULL, matricula_origem_desenho_id = NULL WHERE id = ?", (m1,))
            cur.execute("UPDATE matriculas SET desenho_id = NULL, matricula_origem_desenho_id = ? WHERE id = ?", (m1, m2))
            cur.execute("UPDATE pontos SET desenho_id = NULL WHERE matricula_id IN (?, ?)", (m1, m2))
            cur.execute("UPDATE segmentos SET desenho_id = NULL WHERE matricula_id IN (?, ?)", (m1, m2))
            conn.commit()
            migrar_entidade_desenhos(conn)

        d1 = _uma("SELECT desenho_id FROM matriculas WHERE id = ?", (m1,))["desenho_id"]
        d2 = _uma("SELECT desenho_id FROM matriculas WHERE id = ?", (m2,))["desenho_id"]
        self.assertEqual(d1, d2)
        # Apenas os 4 pontos/segmentos de m1 foram ligados ao desenho; os resíduos de m2 ficaram fora (sem misturar)
        self.assertEqual(execute_query("SELECT COUNT(*) AS c FROM pontos WHERE desenho_id = ?", params=(d1,), fetch_one=True)["c"], 4)
        self.assertEqual(execute_query("SELECT COUNT(*) AS c FROM segmentos WHERE desenho_id = ?", params=(d1,), fetch_one=True)["c"], 4)
        self.assertEqual(execute_query("SELECT COUNT(*) AS c FROM segmentos WHERE matricula_id = ? AND desenho_id IS NULL", params=(m2,), fetch_one=True)["c"], 4)

    def test_codigo_sigef_sincronizado_entre_matriculas_do_mesmo_desenho(self):
        pid, _, m1, m2, m3 = self._criar_cenario()
        # Liga M1 e M2 no mesmo desenho (M3 fica em desenho próprio separado)
        res_v = self.client.post("/desenhos/vincular", json={"matricula_ids": [m1, m2]})
        self.assertEqual(res_v.status_code, 200, res_v.text)
        des_comp = res_v.json()["desenho_id"]

        uuid_sigef = "a5b4c3d2-1111-2222-3333-444455556666"
        # 1. Preencher SIGEF em M1 deve preencher automaticamente em M2, sem alterar M3
        r_put = self.client.put(f"/matriculas/{m1}", json={
            "numero_matricula": "1001",
            "georreferenciamento": uuid_sigef,
        })
        self.assertEqual(r_put.status_code, 200, r_put.text)
        self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m1,))["georreferenciamento"], uuid_sigef)
        self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m2,))["georreferenciamento"], uuid_sigef)
        self.assertIsNone(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m3,))["georreferenciamento"])

        # Histórico da matrícula irmã (M2) deve registrar a sincronização
        hist_m2 = self.client.get(f"/matriculas/{m2}/historico").json()
        self.assertTrue(any(h["campo_alterado"] == "georreferenciamento" and h["valor_novo"] == uuid_sigef for h in hist_m2))

        # 2. Criar nova matrícula (M4) vinculada ao mesmo desenho sem informar SIGEF deve herdar o SIGEF existente
        r_m4 = self.client.post(f"/propriedades/{pid}/matriculas", json={
            "numero_matricula": "1004",
            "denominacao": "Lote D",
            "area_ha": 8.0,
            "desenho_id": des_comp,
        })
        self.assertEqual(r_m4.status_code, 200, r_m4.text)
        m4 = r_m4.json()["id"]
        self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m4,))["georreferenciamento"], uuid_sigef)

        # 3. Atualizar o código SIGEF em M2 deve atualizar todas as irmãs do desenho (M1, M2, M4)
        uuid_novo = "b6c5d4e3-9999-8888-7777-666655554444"
        r_put2 = self.client.put(f"/matriculas/{m2}", json={"numero_matricula": "1002", "georreferenciamento": uuid_novo})
        self.assertEqual(r_put2.status_code, 200, r_put2.text)
        for mid in (m1, m2, m4):
            self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (mid,))["georreferenciamento"], uuid_novo)
        self.assertIsNone(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m3,))["georreferenciamento"])

        # 4. Vincular M3 (vazia) ao grupo deve preencher M3 com o código único do desenho
        r_v3 = self.client.post("/desenhos/vincular", json={"matricula_ids": [m1, m2, m3, m4]})
        self.assertEqual(r_v3.status_code, 200, r_v3.text)
        self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m3,))["georreferenciamento"], uuid_novo)

        # 5. Texto longo de memorial descritivo (com espaços) não deve sobrescrever as irmãs
        texto_memorial = "Inicia no marco M-01 de coordenadas N=7000000 e segue ate o marco M-02."
        r_mem = self.client.put(f"/matriculas/{m3}", json={"numero_matricula": "1003", "georreferenciamento": texto_memorial})
        self.assertEqual(r_mem.status_code, 200, r_mem.text)
        self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m3,))["georreferenciamento"], texto_memorial)
        self.assertEqual(_uma("SELECT georreferenciamento FROM matriculas WHERE id = ?", (m1,))["georreferenciamento"], uuid_novo)


if __name__ == "__main__":
    unittest.main()
