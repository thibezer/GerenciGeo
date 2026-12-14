import unittest
import uuid
import tempfile
from database.connection import DatabaseManager, execute_query
from services.processamento.geoprocessamento import reordenar_perimetro_matricula


class TestReordenacaoComCoordenadasCorrigidas(unittest.TestCase):
    """Garante que a reordenação perimetral prioriza coordenadas corrigidas sobre brutas."""

    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO profissionais (nome, registro, codigo_credenciado) VALUES ('Eng Reord', 'CREA 8811', 'RDT')")
            self.prof_id = cursor.lastrowid
            cpf_teste = f"88{uuid.uuid4().int % 1000000000:09d}"
            cursor.execute("INSERT INTO pessoas (nome, cpf_cnpj) VALUES ('Proprietário Reord', ?)", (cpf_teste,))
            self.pessoa_id = cursor.lastrowid
            cursor.execute("INSERT INTO propriedades (nome_propriedade, municipio, uf) VALUES ('Fazenda Reord', 'Umuarama', 'PR')")
            self.prop_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio, status, pasta_projeto) VALUES (?, ?, '2026-10-01', 'EM_ANDAMENTO', ?)",
                (self.prop_id, self.prof_id, self.pasta.name)
            )
            self.lev_id = cursor.lastrowid
            cursor.execute("INSERT INTO matriculas (propriedade_id, numero_matricula, area_ha) VALUES (?, '9988', 10.0)", (self.prop_id,))
            self.mat_id = cursor.lastrowid
            conn.commit()

    def tearDown(self):
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM segmentos WHERE levantamento_id = ?", (self.lev_id,))
            cursor.execute("DELETE FROM pontos WHERE levantamento_id = ?", (self.lev_id,))
            cursor.execute("DELETE FROM matriculas WHERE id = ?", (self.mat_id,))
            cursor.execute("DELETE FROM levantamentos WHERE id = ?", (self.lev_id,))
            cursor.execute("DELETE FROM propriedades WHERE id = ?", (self.prop_id,))
            cursor.execute("DELETE FROM pessoas WHERE id = ?", (self.pessoa_id,))
            cursor.execute("DELETE FROM profissionais WHERE id = ?", (self.prof_id,))
            conn.commit()
        self.pasta.cleanup()

    def test_ponto_mais_ao_norte_usa_coordenada_corrigida(self):
        """Quando dois pontos estão próximos ao norte, o ajuste corrigido define qual é o mais ao norte."""
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            # P1: bruto mais ao norte (-23.580000), mas corrigido foi deslocado para sul (-23.580200)
            # P2: bruto mais ao sul (-23.580100), mas corrigido foi deslocado para norte (-23.579900)
            pontos = [
                ("RDT-P-0001", -23.580000, -53.470000, -23.580200, -53.470000, 1),
                ("RDT-P-0002", -23.580100, -53.469000, -23.579900, -53.469000, 2),
                ("RDT-P-0003", -23.581000, -53.469000, -23.581000, -53.469000, 3),
                ("RDT-P-0004", -23.581000, -53.470000, -23.581000, -53.470000, 4),
            ]
            for nome, lat, lon, lat_c, lon_c, ordem in pontos:
                cursor.execute(
                    """
                    INSERT INTO pontos (
                        levantamento_id, matricula_id, nome_vertice, tipo_ponto,
                        lat, lon, lat_corrigido, lon_corrigido, alt,
                        ordem_caminhamento, camada_ciclo_vida, status_ponto
                    ) VALUES (?, ?, ?, 'P', ?, ?, ?, ?, 300.0, ?, 'PERIMETRO', 'CORRIGIDO')
                    """,
                    (self.lev_id, self.mat_id, nome, lat, lon, lat_c, lon_c, ordem)
                )
            conn.commit()

        res = reordenar_perimetro_matricula(self.lev_id, self.mat_id)
        self.assertTrue(res["sucesso"], res.get("erro"))
        self.assertEqual(res["ponto_inicial"], "RDT-P-0002")

        primeiro = execute_query(
            "SELECT nome_vertice FROM pontos WHERE levantamento_id = ? AND ordem_caminhamento = 1",
            params=(self.lev_id,),
            fetch_one=True
        )
        self.assertEqual(primeiro["nome_vertice"], "RDT-P-0002")
