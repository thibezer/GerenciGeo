import sqlite3
import unittest
from database.models import migrar_remover_colunas_duplicadas_pontos


class TestPontosUnificacaoColunas(unittest.TestCase):
    def test_consolida_sigmas_e_status_antes_de_remover_colunas_duplicadas(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE pontos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_vertice TEXT NOT NULL,
                sigma_lat REAL,
                sigma_lon REAL,
                sigma_alt REAL,
                sigma_n REAL,
                sigma_e REAL,
                sigma_z REAL,
                status_ponto TEXT DEFAULT 'BRUTO',
                status_correcao TEXT DEFAULT 'BRUTO'
            )
        """)
        # Ponto 1: só tem sigmas antigos e status_correcao = CORRIGIDO
        cur.execute("""
            INSERT INTO pontos (nome_vertice, sigma_lat, sigma_lon, sigma_alt, sigma_n, sigma_e, sigma_z, status_ponto, status_correcao)
            VALUES ('P1', 0.011, 0.012, 0.025, NULL, NULL, NULL, 'BRUTO', 'CORRIGIDO')
        """)
        # Ponto 2: já tem sigmas novos preenchidos (não deve ser sobrescrito)
        cur.execute("""
            INSERT INTO pontos (nome_vertice, sigma_lat, sigma_lon, sigma_alt, sigma_n, sigma_e, sigma_z, status_ponto, status_correcao)
            VALUES ('P2', 0.099, 0.099, 0.099, 0.005, 0.006, 0.015, 'CORRIGIDO', 'BRUTO')
        """)
        conn.commit()

        # Primeira execução: consolida e remove as 4 colunas duplicadas
        migrar_remover_colunas_duplicadas_pontos(conn)

        cols = {r[1] for r in cur.execute("PRAGMA table_info(pontos)").fetchall()}
        for legada in ("sigma_lat", "sigma_lon", "sigma_alt", "status_correcao"):
            self.assertNotIn(legada, cols)
        for oficial in ("sigma_n", "sigma_e", "sigma_z", "status_ponto"):
            self.assertIn(oficial, cols)

        p1 = cur.execute("SELECT sigma_n, sigma_e, sigma_z, status_ponto FROM pontos WHERE nome_vertice = 'P1'").fetchone()
        self.assertAlmostEqual(p1["sigma_n"], 0.011, places=6)
        self.assertAlmostEqual(p1["sigma_e"], 0.012, places=6)
        self.assertAlmostEqual(p1["sigma_z"], 0.025, places=6)
        self.assertEqual(p1["status_ponto"], "CORRIGIDO")

        p2 = cur.execute("SELECT sigma_n, sigma_e, sigma_z, status_ponto FROM pontos WHERE nome_vertice = 'P2'").fetchone()
        self.assertAlmostEqual(p2["sigma_n"], 0.005, places=6)
        self.assertAlmostEqual(p2["sigma_e"], 0.006, places=6)
        self.assertAlmostEqual(p2["sigma_z"], 0.015, places=6)
        self.assertEqual(p2["status_ponto"], "CORRIGIDO")

        # Segunda execução: idempotente (sem erros)
        migrar_remover_colunas_duplicadas_pontos(conn)
        conn.close()
