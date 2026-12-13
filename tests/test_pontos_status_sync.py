import unittest
import uuid
from database.connection import DatabaseManager
from database.models import migrar_restricao_unicidade_banco_pontos


class TestPontosStatusSync(unittest.TestCase):
    def test_sincronizacao_bidirecional_status_ponto_e_status_correcao(self):
        sufixo = uuid.uuid4().hex[:8]
        with DatabaseManager() as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO propriedades (nome_propriedade, municipio, uf) VALUES (?, 'Umuarama', 'PR')",
                (f"Prop Status {sufixo}",),
            )
            prop_id = cur.lastrowid
            cur.execute(
                "INSERT INTO profissionais (nome, registro, codigo_credenciado) VALUES (?, 'CREA-TEST', ?)",
                (f"Prof {sufixo}", f"C{sufixo}"),
            )
            prof_id = cur.lastrowid
            cur.execute(
                "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio) VALUES (?, ?, '2026-01-01')",
                (prop_id, prof_id),
            )
            lev_id = cur.lastrowid

            cur.execute(
                """
                INSERT INTO pontos (levantamento_id, nome_vertice, tipo_ponto, status_ponto, status_correcao)
                VALUES (?, ?, 'P', 'CORRIGIDO', 'BRUTO')
                """,
                (lev_id, f"P-A-{sufixo}"),
            )
            id_a = cur.lastrowid

            cur.execute(
                """
                INSERT INTO pontos (levantamento_id, nome_vertice, tipo_ponto, status_ponto, status_correcao)
                VALUES (?, ?, 'P', 'BRUTO', 'CORRIGIDO')
                """,
                (lev_id, f"P-B-{sufixo}"),
            )
            id_b = cur.lastrowid
            conn.commit()

            migrar_restricao_unicidade_banco_pontos(conn)

            row_a = cur.execute(
                "SELECT status_ponto, status_correcao FROM pontos WHERE id = ?",
                (id_a,),
            ).fetchone()
            row_b = cur.execute(
                "SELECT status_ponto, status_correcao FROM pontos WHERE id = ?",
                (id_b,),
            ).fetchone()

            self.assertEqual((row_a[0], row_a[1]), ("CORRIGIDO", "CORRIGIDO"))
            self.assertEqual((row_b[0], row_b[1]), ("CORRIGIDO", "CORRIGIDO"))
