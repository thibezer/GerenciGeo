"""
services/processamento/divisao_lotes.py
Motor de cálculo analítico e topológico para Divisão e Desmembramento de Lotes.
Implementa corte por linha paralela (offset) a partir de uma divisa de referência com convergência exata de área
(via busca binária e Shapely 2.x), propagação de cotas, geração de vértices virtuais (Tipo V) e
autorregeneração topológica das matrículas resultantes (Opção A: Gleba A e Gleba B).
"""

import json
import math
import hashlib
import sqlite3
import logging
from typing import Dict, Any, List, Tuple, Optional
from shapely.geometry import Polygon

from database.connection import DatabaseManager, execute_query
from services.geodesia.divisao_geometria import (
    SNAP_TOLERANCIA_METROS,
    _extrair_coordenadas_metricas,
    calcular_geometria_divisao,
)
from services.processamento.topologia_segmentos import (
    CAMPOS_HERDADOS,
    COLUNAS_SELECT_SEGMENTOS,
    montar_info_segmentos,
    segmentos_antigos_para_dicts,
)

logger = logging.getLogger(__name__)


def _obter_pontos_perimetro_matricula(levantamento_id: int, matricula_id: int, desenho_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Recupera os pontos ativos do perímetro do desenho da matrícula ordenados por ordem_caminhamento."""
    if desenho_id is None:
        from services.gestores.desenho_manager import garantir_desenho_da_matricula
        desenho_id = garantir_desenho_da_matricula(int(matricula_id))
    query = """
        SELECT id, levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto,
               lat, lon, alt, lat_corrigido, lon_corrigido, alt_corrigido,
               e_original, n_original, alt_original, e_corrigido, n_corrigido,
               fuso_utm, ordem_caminhamento,
               sigma_e, sigma_n, sigma_z
        FROM pontos
        WHERE levantamento_id = ? AND desenho_id = ? AND tipo_ponto != 'B'
          AND (ignorar_poligono IS NULL OR ignorar_poligono = 0)
        ORDER BY CASE WHEN ordem_caminhamento IS NULL OR ordem_caminhamento = 0 THEN 999999 ELSE ordem_caminhamento END ASC, id ASC
    """
    rows = execute_query(query, params=(levantamento_id, desenho_id), fetch_all=True)
    if not rows:
        raise ValueError("A matrícula não possui pontos cadastrados no perímetro.")
    if len(rows) < 3:
        raise ValueError("A matrícula deve possuir no mínimo 3 vértices para formar um polígono.")
    return [dict(r) for r in rows]


def _resolver_contexto(
    levantamento_id: int,
    matricula_id: int,
    modo: str,
    alvo: str,
    area_alvo_m2: Optional[float],
    matricula_base_id: Optional[int],
) -> Dict[str, Any]:
    """
    Define o tipo de operação conforme o desenho da matrícula:
    - SIMPLES: uma matrícula com perímetro próprio vira duas (Gleba A + nova Gleba B).
    - SEPARACAO: perímetro unificado (2 matrículas no mesmo polígono, via matricula_origem_desenho_id)
      é cortado de volta em dois polígonos, um por matrícula, com área igual à área registrada.
    """
    row = execute_query(
        "SELECT id, propriedade_id, numero_matricula, desenho_id FROM matriculas WHERE id = ?",
        params=(matricula_id,), fetch_one=True
    )
    if not row:
        raise ValueError(f"Matrícula ID {matricula_id} não encontrada.")
    from services.gestores.desenho_manager import garantir_desenho_da_matricula
    desenho_id = int(row["desenho_id"]) if row["desenho_id"] is not None else garantir_desenho_da_matricula(int(matricula_id))
    # Sincroniza eventuais matrículas inseridas via SQL legado apontando para o mesmo grupo
    pendentes = execute_query(
        "SELECT id FROM matriculas WHERE propriedade_id = ? AND desenho_id IS NULL AND matricula_origem_desenho_id IS NOT NULL",
        params=(row["propriedade_id"],), fetch_all=True,
    )
    for pr in pendentes or []:
        garantir_desenho_da_matricula(int(pr["id"]))
    desenho_id = int(execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)["desenho_id"])
    grupo_rows = execute_query(
        "SELECT id, numero_matricula, area_ha, desenho_id FROM matriculas WHERE desenho_id = ? ORDER BY id",
        params=(desenho_id,), fetch_all=True
    )
    grupo = [dict(g) for g in (grupo_rows or [])]

    if modo == "SEPARAR_MATRICULAS":
        if len(grupo) != 2:
            raise ValueError(
                "A separação exige um perímetro unificado com exatamente 2 matrículas. "
                f"Este desenho possui {len(grupo)} matrícula(s)."
            )
        base_id = matricula_base_id or matricula_id
        mat_base = next((g for g in grupo if g["id"] == base_id), None)
        if not mat_base:
            raise ValueError("A matrícula escolhida para o lote da base não pertence ao perímetro unificado.")
        mat_fundo = next(g for g in grupo if g["id"] != mat_base["id"])
        area_reg_m2 = float(mat_base["area_ha"] or 0.0) * 10000.0
        if area_reg_m2 <= 0:
            raise ValueError(f"A matrícula {mat_base['numero_matricula']} não possui área registrada para orientar o corte.")
        return {
            "tipo": "SEPARACAO", "desenho_id": desenho_id, "propriedade_id": row["propriedade_id"],
            "mat_base": mat_base, "mat_fundo": mat_fundo,
            "modo_calc": "AREA_DEFINIDA", "alvo_calc": "BASE", "area_alvo_m2": area_reg_m2,
            "area_registrada_total_m2": sum(float(g["area_ha"] or 0.0) for g in grupo) * 10000.0,
        }

    if len(grupo) > 1:
        raise ValueError(
            "Esta matrícula faz parte de um perímetro unificado. Use o modo 'Separar matrículas' "
            "para dividir o polígono entre as matrículas."
        )
    return {
        "tipo": "SIMPLES", "desenho_id": desenho_id, "propriedade_id": row["propriedade_id"],
        "modo_calc": modo, "alvo_calc": alvo, "area_alvo_m2": area_alvo_m2,
    }


def _avisos_contexto(ctx: Dict[str, Any], area_total_m2: float) -> List[str]:
    avisos: List[str] = []
    if ctx["tipo"] == "SEPARACAO":
        soma = ctx["area_registrada_total_m2"]
        if soma > 0 and abs(soma - area_total_m2) / area_total_m2 > 0.01:
            avisos.append(
                f"A soma das áreas registradas ({soma / 10000.0:.4f} ha) difere da área do polígono "
                f"({area_total_m2 / 10000.0:.4f} ha) em mais de 1%. O corte segue a área registrada da matrícula da base."
            )
    return avisos


def simular_divisao_offset(
    levantamento_id: int,
    matricula_id: int,
    ponto_base_1_id: int,
    ponto_base_2_id: int,
    modo: str,
    alvo: str = "BASE",
    area_alvo_m2: Optional[float] = None,
    matricula_base_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Endpoint service: executa a simulação analítica do corte sem persistir dados no banco."""
    ctx = _resolver_contexto(levantamento_id, matricula_id, modo, alvo, area_alvo_m2, matricula_base_id)
    pontos = _obter_pontos_perimetro_matricula(levantamento_id, matricula_id, desenho_id=ctx["desenho_id"])
    resultado = calcular_geometria_divisao(
        pontos=pontos,
        ponto_base_1_id=ponto_base_1_id,
        ponto_base_2_id=ponto_base_2_id,
        modo=ctx["modo_calc"],
        alvo=ctx["alvo_calc"],
        area_alvo_m2=ctx["area_alvo_m2"],
    )
    # Remove objetos não-serializáveis
    resultado["lote_base"].pop("polygon_geom", None)
    resultado["lote_remanescente"].pop("polygon_geom", None)
    resultado["tipo_operacao"] = ctx["tipo"]
    resultado["avisos"] = _avisos_contexto(ctx, resultado["area_total_m2"])
    if ctx["tipo"] == "SEPARACAO":
        resultado["lote_base"]["matricula"] = ctx["mat_base"]["numero_matricula"]
        resultado["lote_remanescente"]["matricula"] = ctx["mat_fundo"]["numero_matricula"]
    return resultado


def _nome_matricula_livre(propriedade_id: int, nome: str, ignorar_id: Optional[int] = None) -> str:
    rows = execute_query(
        "SELECT id, numero_matricula FROM matriculas WHERE propriedade_id = ?",
        params=(propriedade_id,), fetch_all=True
    )
    ocupados = {str(r["numero_matricula"]).strip().upper() for r in (rows or []) if r["id"] != ignorar_id}
    final, n = nome, 2
    while final.upper() in ocupados:
        final = f"{nome} ({n})"
        n += 1
    return final


def _coord_ponto(pt: Dict[str, Any]) -> Tuple[float, float]:
    return (
        float(pt.get("e_corrigido") or pt.get("e_original") or 0.0),
        float(pt.get("n_corrigido") or pt.get("n_original") or 0.0),
    )



# ── Desfazer: retrato do estado anterior ─────────────────────────────────────

def _garantir_tabela_snapshots() -> None:
    with DatabaseManager() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS divisao_lotes_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                levantamento_id INTEGER NOT NULL,
                tipo TEXT NOT NULL,
                descricao TEXT,
                dados_antes TEXT NOT NULL,
                dados_depois TEXT NOT NULL,
                impressao_depois TEXT NOT NULL,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                desfeito INTEGER DEFAULT 0,
                desfeito_em TIMESTAMP
            )
            """
        )


def _placeholders(itens) -> str:
    return ",".join("?" for _ in itens)


def _capturar_estado(cursor, levantamento_id: int, mat_ids: List[int]) -> Dict[str, Any]:
    """Estado das matrículas, ordem dos pontos e segmentos que a divisão vai alterar."""
    ph = _placeholders(mat_ids)
    cursor.execute(
        f"SELECT id, numero_matricula, area_ha, desenho_id, matricula_origem_desenho_id FROM matriculas WHERE id IN ({ph})",
        tuple(mat_ids),
    )
    matriculas = [dict(r) for r in cursor.fetchall()]
    des_ids = list({m["desenho_id"] for m in matriculas if m.get("desenho_id") is not None})
    if des_ids:
        ph_d = _placeholders(des_ids)
        cursor.execute(
            f"SELECT id, matricula_id, desenho_id, ordem_caminhamento FROM pontos WHERE levantamento_id = ? AND (desenho_id IN ({ph_d}) OR matricula_id IN ({ph}))",
            (levantamento_id, *des_ids, *mat_ids),
        )
        pontos = [dict(r) for r in cursor.fetchall()]
        cursor.execute(
            f"SELECT * FROM segmentos WHERE levantamento_id = ? AND (desenho_id IN ({ph_d}) OR matricula_id IN ({ph}))",
            (levantamento_id, *des_ids, *mat_ids),
        )
        segmentos = [dict(r) for r in cursor.fetchall()]
    else:
        cursor.execute(
            f"SELECT id, matricula_id, desenho_id, ordem_caminhamento FROM pontos WHERE levantamento_id = ? AND matricula_id IN ({ph})",
            (levantamento_id, *mat_ids),
        )
        pontos = [dict(r) for r in cursor.fetchall()]
        cursor.execute(
            f"SELECT * FROM segmentos WHERE levantamento_id = ? AND matricula_id IN ({ph})",
            (levantamento_id, *mat_ids),
        )
        segmentos = [dict(r) for r in cursor.fetchall()]
    return {"matriculas": matriculas, "pontos": pontos, "segmentos": segmentos}


def _impressao_estado(cursor, levantamento_id: int, mat_ids: List[int]) -> str:
    """Hash do estado atual das matrículas envolvidas: se mudar, o desfazer não é mais seguro."""
    ph = _placeholders(mat_ids)
    cursor.execute(
        f"SELECT id, numero_matricula, area_ha, desenho_id, matricula_origem_desenho_id FROM matriculas WHERE id IN ({ph}) ORDER BY id",
        tuple(mat_ids),
    )
    mats_rows = cursor.fetchall()
    mats = [tuple(r) for r in mats_rows]
    des_ids = sorted({r[3] for r in mats_rows if r[3] is not None})
    if des_ids:
        ph_d = _placeholders(des_ids)
        cursor.execute(
            "SELECT id, matricula_id, desenho_id, ordem_caminhamento, nome_vertice, e_original, n_original, e_corrigido, n_corrigido, lat, lon "
            f"FROM pontos WHERE levantamento_id = ? AND (desenho_id IN ({ph_d}) OR matricula_id IN ({ph})) ORDER BY id",
            (levantamento_id, *des_ids, *mat_ids),
        )
        pts = [tuple(r) for r in cursor.fetchall()]
        cursor.execute(
            "SELECT matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id, confrontante_id, tipo_limite_sigef, anuencia_assinada "
            f"FROM segmentos WHERE levantamento_id = ? AND (desenho_id IN ({ph_d}) OR matricula_id IN ({ph})) ORDER BY desenho_id, ponto_inicio_id, ponto_fim_id",
            (levantamento_id, *des_ids, *mat_ids),
        )
        segs = [tuple(r) for r in cursor.fetchall()]
    else:
        cursor.execute(
            "SELECT id, matricula_id, desenho_id, ordem_caminhamento, nome_vertice, e_original, n_original, e_corrigido, n_corrigido, lat, lon "
            f"FROM pontos WHERE levantamento_id = ? AND matricula_id IN ({ph}) ORDER BY id",
            (levantamento_id, *mat_ids),
        )
        pts = [tuple(r) for r in cursor.fetchall()]
        cursor.execute(
            "SELECT matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id, confrontante_id, tipo_limite_sigef, anuencia_assinada "
            f"FROM segmentos WHERE levantamento_id = ? AND matricula_id IN ({ph}) ORDER BY matricula_id, ponto_inicio_id, ponto_fim_id",
            (levantamento_id, *mat_ids),
        )
        segs = [tuple(r) for r in cursor.fetchall()]
    return hashlib.sha256(json.dumps([mats, pts, segs], default=str).encode("utf-8")).hexdigest()


def obter_ultima_divisao(levantamento_id: int) -> Dict[str, Any]:
    """Última divisão ainda não desfeita do levantamento e se ela ainda pode ser revertida."""
    _garantir_tabela_snapshots()
    with DatabaseManager() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM divisao_lotes_snapshots WHERE levantamento_id = ? AND desfeito = 0 ORDER BY id DESC LIMIT 1",
            (levantamento_id,),
        )
        snap = cur.fetchone()
        if not snap:
            return {"disponivel": False}
        depois = json.loads(snap["dados_depois"])
        pode = _impressao_estado(cur, levantamento_id, depois["matriculas"]) == snap["impressao_depois"]
        return {
            "disponivel": True,
            "snapshot_id": snap["id"],
            "tipo": snap["tipo"],
            "descricao": snap["descricao"],
            "criado_em": snap["criado_em"],
            "pode_desfazer": pode,
            "motivo": None if pode else "As matrículas, vértices ou divisas envolvidos foram alterados depois da divisão.",
        }


def desfazer_divisao(levantamento_id: int, snapshot_id: int) -> Dict[str, Any]:
    """Restaura o estado anterior à divisão (somente se nada nas matrículas envolvidas mudou desde então)."""
    _garantir_tabela_snapshots()
    try:
        with DatabaseManager() as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT * FROM divisao_lotes_snapshots WHERE id = ? AND levantamento_id = ?",
                (snapshot_id, levantamento_id),
            )
            snap = cur.fetchone()
            if not snap:
                raise ValueError("Registro de divisão não encontrado para este levantamento.")
            if snap["desfeito"]:
                raise ValueError("Esta divisão já foi desfeita.")
            cur.execute(
                "SELECT id FROM divisao_lotes_snapshots WHERE levantamento_id = ? AND desfeito = 0 ORDER BY id DESC LIMIT 1",
                (levantamento_id,),
            )
            if cur.fetchone()["id"] != snapshot_id:
                raise ValueError("Existe uma divisão mais recente. Desfaça primeiro a mais recente.")

            antes = json.loads(snap["dados_antes"])
            depois = json.loads(snap["dados_depois"])
            mat_ids = depois["matriculas"]
            if _impressao_estado(cur, levantamento_id, mat_ids) != snap["impressao_depois"]:
                raise ValueError(
                    "Não é possível desfazer: as matrículas, vértices ou divisas envolvidos foram alterados depois da divisão."
                )

            ph = _placeholders(mat_ids)
            des_ids_depois = list({r[0] for r in cur.execute(f"SELECT desenho_id FROM matriculas WHERE id IN ({ph}) AND desenho_id IS NOT NULL", tuple(mat_ids)).fetchall()})
            if des_ids_depois:
                ph_d = _placeholders(des_ids_depois)
                cur.execute(f"DELETE FROM segmentos WHERE levantamento_id = ? AND (desenho_id IN ({ph_d}) OR matricula_id IN ({ph}))", (levantamento_id, *des_ids_depois, *mat_ids))
            else:
                cur.execute(f"DELETE FROM segmentos WHERE levantamento_id = ? AND matricula_id IN ({ph})", (levantamento_id, *mat_ids))
            criados = depois.get("pontos_criados") or []
            if criados:
                cur.execute(
                    f"DELETE FROM pontos WHERE levantamento_id = ? AND id IN ({_placeholders(criados)})",
                    (levantamento_id, *criados),
                )
            for pt in antes["pontos"]:
                cur.execute(
                    "UPDATE pontos SET matricula_id = ?, desenho_id = ?, ordem_caminhamento = ? WHERE id = ?",
                    (pt["matricula_id"], pt.get("desenho_id"), pt["ordem_caminhamento"], pt["id"]),
                )
            for m in antes["matriculas"]:
                cur.execute(
                    "UPDATE matriculas SET numero_matricula = ?, area_ha = ?, desenho_id = ?, matricula_origem_desenho_id = ? WHERE id = ?",
                    (m["numero_matricula"], m["area_ha"], m.get("desenho_id"), m.get("matricula_origem_desenho_id"), m["id"]),
                )
            if depois.get("matricula_criada_id"):
                cur.execute("DELETE FROM matriculas WHERE id = ?", (depois["matricula_criada_id"],))
            if depois.get("desenho_criado_id"):
                cur.execute("DELETE FROM desenhos WHERE id = ? AND NOT EXISTS (SELECT 1 FROM matriculas WHERE desenho_id = ?)", (depois["desenho_criado_id"], depois["desenho_criado_id"]))
            for sg in antes["segmentos"]:
                colunas = list(sg.keys())
                cur.execute(
                    f"INSERT INTO segmentos ({', '.join(colunas)}) VALUES ({_placeholders(colunas)})",
                    tuple(sg[c] for c in colunas),
                )
            cur.execute(
                "UPDATE divisao_lotes_snapshots SET desfeito = 1, desfeito_em = CURRENT_TIMESTAMP WHERE id = ?",
                (snapshot_id,),
            )
    except sqlite3.IntegrityError as e:
        raise ValueError(f"Não foi possível desfazer: há registros vinculados às matrículas criadas ({e}).")

    try:
        from services.documentacao.exportacao_service import ExportacaoService
        ExportacaoService.gerar_documento_cliente_workspace(levantamento_id)
    except Exception as e:
        logger.warning(f"[DIVISAO_LOTES] Divisão desfeita, mas falhou ao sincronizar o workspace: {e}")

    logger.info(f"[DIVISAO_LOTES] Divisão {snapshot_id} desfeita no levantamento {levantamento_id}.")
    return {"sucesso": True, "mensagem": "Divisão desfeita. O estado anterior foi restaurado.", "tipo": snap["tipo"]}


def executar_divisao_offset(
    levantamento_id: int,
    matricula_id: int,
    ponto_base_1_id: int,
    ponto_base_2_id: int,
    modo: str,
    alvo: str = "BASE",
    area_alvo_m2: Optional[float] = None,
    nome_gleba_a: Optional[str] = None,
    nome_gleba_b: Optional[str] = None,
    matricula_base_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Executa a divisão em uma única transação (tudo ou nada).

    SIMPLES: a matrícula de origem fica com o lote da base (Gleba A, número preservado salvo se
    `nome_gleba_a` for informado) e uma nova matrícula recebe o remanescente (Gleba B).
    SEPARACAO: o perímetro unificado é cortado entre as 2 matrículas; cada uma passa a ter desenho
    próprio (o vínculo matricula_origem_desenho_id é removido) e mantém número e área registrada.
    Em ambos os casos os segmentos são refeitos herdando confrontante/limite/anuência das divisas antigas.
    """
    ctx = _resolver_contexto(levantamento_id, matricula_id, modo, alvo, area_alvo_m2, matricula_base_id)
    desenho_id = ctx["desenho_id"]
    prop_id = ctx["propriedade_id"]

    pontos_originais = _obter_pontos_perimetro_matricula(levantamento_id, matricula_id, desenho_id=desenho_id)
    geo_res = calcular_geometria_divisao(
        pontos=pontos_originais,
        ponto_base_1_id=ponto_base_1_id,
        ponto_base_2_id=ponto_base_2_id,
        modo=ctx["modo_calc"],
        alvo=ctx["alvo_calc"],
        area_alvo_m2=ctx["area_alvo_m2"],
    )

    fuso = geo_res["fuso_utm"]
    base_poly = geo_res["lote_base"]["polygon_geom"]
    rem_poly = geo_res["lote_remanescente"]["polygon_geom"]
    cortes = geo_res["pontos_corte"]
    nomes_pontos = {p["id"]: p["nome_vertice"] for p in pontos_originais}
    pos_original = {p["id"]: i for i, p in enumerate(pontos_originais)}

    # Nomes para os vértices de corte novos (V-01, V-02...), únicos no levantamento
    rows_pts = execute_query(
        "SELECT nome_vertice FROM pontos WHERE levantamento_id = ?",
        params=(levantamento_id,), fetch_all=True
    )
    nomes_ocupados = {str(r["nome_vertice"]).strip().upper() for r in (rows_pts or [])}

    def _proximo_nome_v() -> str:
        num = 1
        while f"V-{num:02d}" in nomes_ocupados or f"V{num}" in nomes_ocupados:
            num += 1
        nome = f"V-{num:02d}"
        nomes_ocupados.add(nome)
        return nome

    nomes_corte = [
        nomes_pontos.get(c["vertice_existente_id"]) if c.get("vertice_existente_id") else _proximo_nome_v()
        for c in cortes
    ]

    metodo_padrao = "PG1" if (pontos_originais[0].get("sigma_n") or 0.0) > 0.0 else "MC1"

    _garantir_tabela_snapshots()
    ids_afetados = [matricula_id] if ctx["tipo"] == "SIMPLES" else [ctx["mat_base"]["id"], ctx["mat_fundo"]["id"]]
    pontos_criados: List[int] = []
    matricula_criada_id: Optional[int] = None
    desenho_criado_id: Optional[int] = None

    with DatabaseManager() as conn:  # commit no sucesso, rollback em qualquer exceção
        cursor = conn.cursor()
        estado_antes = _capturar_estado(cursor, levantamento_id, ids_afetados)

        # Segmentos antigos do desenho (herança de confrontante/limite/anuência)
        cursor.execute(
            f"SELECT {COLUNAS_SELECT_SEGMENTOS} FROM segmentos WHERE levantamento_id = ? AND desenho_id = ?",
            (levantamento_id, desenho_id)
        )
        segmentos_antigos = segmentos_antigos_para_dicts(cursor.fetchall())

        # 1. Define as matrículas e desenhos donos de cada lote
        cursor.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)", (prop_id,))
        desenho_rem = int(cursor.lastrowid)
        desenho_criado_id = desenho_rem
        desenho_base = int(desenho_id)

        if ctx["tipo"] == "SIMPLES":
            cursor.execute(
                "SELECT numero_matricula, denominacao, ccir, itr, cri_comarca, cri_circunscricao, "
                "livro_registro, folha_registro, georreferenciamento FROM matriculas WHERE id = ?",
                (matricula_id,)
            )
            row_mat = cursor.fetchone()
            num_orig = (row_mat["numero_matricula"] or "").strip()
            denom_orig = (row_mat["denominacao"] or "").strip()

            if nome_gleba_a and nome_gleba_a.strip():
                nome_a = nome_gleba_a.strip()
                if _nome_matricula_livre(prop_id, nome_a, ignorar_id=matricula_id) != nome_a:
                    raise ValueError(f"Já existe uma matrícula '{nome_a}' nesta propriedade.")
            else:
                nome_a = num_orig  # preserva o número oficial da matrícula de origem
            base_b = (nome_gleba_b or "").strip() or (f"{num_orig} - GLEBA B" if num_orig else "GLEBA B")
            nome_b = _nome_matricula_livre(prop_id, base_b)
            if nome_b.upper() == nome_a.upper():
                nome_b = _nome_matricula_livre(prop_id, f"{base_b} (2)")

            # Nova matrícula com desenho PRÓPRIO (`desenho_rem`)
            cursor.execute(
                """
                INSERT INTO matriculas (
                    propriedade_id, desenho_id, numero_matricula, denominacao, ccir, itr, area_ha,
                    cri_comarca, cri_circunscricao, livro_registro, folha_registro, georreferenciamento
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prop_id, desenho_rem, nome_b, f"Desmembramento de {denom_orig or num_orig}".strip(),
                    row_mat["ccir"], row_mat["itr"], geo_res["lote_remanescente"]["area_ha"],
                    row_mat["cri_comarca"], row_mat["cri_circunscricao"],
                    row_mat["livro_registro"], row_mat["folha_registro"], row_mat["georreferenciamento"],
                )
            )
            dono_base, dono_rem = matricula_id, cursor.lastrowid
            matricula_criada_id = dono_rem
            cursor.execute(
                "UPDATE matriculas SET numero_matricula = ?, area_ha = ? WHERE id = ?",
                (nome_a, geo_res["lote_base"]["area_ha"], matricula_id)
            )
            nome_resultado_a, nome_resultado_b = nome_a, nome_b
        else:
            dono_base, dono_rem = ctx["mat_base"]["id"], ctx["mat_fundo"]["id"]
            # Separa as duas matrículas em desenhos independentes (`desenho_base` e `desenho_rem`)
            cursor.execute("UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id = ?", (desenho_base, dono_base))
            cursor.execute("UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id = ?", (desenho_rem, dono_rem))
            nome_resultado_a = ctx["mat_base"]["numero_matricula"]
            nome_resultado_b = ctx["mat_fundo"]["numero_matricula"]

        desenho_por_dono = {dono_base: desenho_base, dono_rem: desenho_rem}

        # 2. Helpers de gravação de pontos
        def _inserir_vertice_corte(mat_id: int, des_id: int, nome: str, c: Dict[str, Any]) -> int:
            cursor.execute(
                """
                INSERT INTO pontos (
                    levantamento_id, matricula_id, desenho_id, nome_vertice, tipo_ponto,
                    lat, lon, alt, lat_corrigido, lon_corrigido, alt_corrigido,
                    e_original, n_original, alt_original, e_corrigido, n_corrigido,
                    fuso_utm, status_ponto, metodo_posicionamento,
                    camada_ciclo_vida, sigma_e, sigma_n, sigma_z
                ) VALUES (
                    ?, ?, ?, ?, 'V',
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, 'CORRIGIDO', 'PA1',
                    'PERIMETRO', 0.05, 0.05, 0.10
                )
                """,
                (
                    levantamento_id, mat_id, des_id, nome,
                    c["lat"], c["lon"], c["altitude"], c["lat"], c["lon"], c["altitude"],
                    c["este"], c["norte"], c["altitude"], c["este"], c["norte"],
                    fuso
                )
            )
            pontos_criados.append(cursor.lastrowid)
            return cursor.lastrowid

        def _clonar_ponto(pid: int, mat_id: int, des_id: int) -> int:
            cursor.execute("SELECT * FROM pontos WHERE id = ?", (pid,))
            dados = dict(cursor.fetchone())
            dados.pop("id", None)
            dados["matricula_id"] = mat_id
            dados["desenho_id"] = des_id
            colunas = list(dados.keys())
            cursor.execute(
                f"INSERT INTO pontos ({', '.join(colunas)}) VALUES ({', '.join('?' for _ in colunas)})",
                tuple(dados[c] for c in colunas)
            )
            pontos_criados.append(cursor.lastrowid)
            return cursor.lastrowid

        # 3. Monta o anel de cada lote
        def _montar_anel(poly_target: Polygon, dono: int, des_dono: int):
            coords_poly = list(poly_target.exterior.coords)[:-1]
            ids: List[int] = []
            remap: Dict[int, int] = {}   # id original -> clone usado neste anel
            movidos: List[int] = []
            for ce, cn in coords_poly:
                pid: Optional[int] = None
                for k, c in enumerate(cortes):
                    if math.hypot(ce - c["este"], cn - c["norte"]) < 0.01:
                        exist = c.get("vertice_existente_id")
                        if exist:
                            if des_dono == desenho_id:
                                pid = exist
                            else:
                                pid = _clonar_ponto(exist, dono, des_dono)
                                remap[exist] = pid
                        else:
                            pid = _inserir_vertice_corte(dono, des_dono, nomes_corte[k], c)
                        break
                if pid is None:
                    prox = min(pontos_originais, key=lambda pt: math.hypot(ce - _coord_ponto(pt)[0], cn - _coord_ponto(pt)[1]))
                    ex, ny = _coord_ponto(prox)
                    if math.hypot(ce - ex, cn - ny) < 0.01:
                        pid = prox["id"]
                        if des_dono != desenho_id or prox.get("matricula_id") != dono:
                            movidos.append(pid)
                if pid is not None and (not ids or ids[-1] != pid):
                    ids.append(pid)
            if len(ids) > 1 and ids[0] == ids[-1]:
                ids.pop()
            # Começa no vértice que vinha primeiro no caminhamento original
            inverso = {v: k for k, v in remap.items()}
            candidatos = [(pos_original[inverso.get(i, i)], idx) for idx, i in enumerate(ids) if inverso.get(i, i) in pos_original]
            if candidatos:
                ini = min(candidatos)[1]
                ids = ids[ini:] + ids[:ini]
            return ids, remap, movidos

        aneis: Dict[str, List[int]] = {}
        segs_novos: Dict[str, list] = {}
        for chave, poly_target, dono in (("base", base_poly, dono_base), ("rem", rem_poly, dono_rem)):
            des_dono = desenho_por_dono[dono]
            ids, remap, movidos = _montar_anel(poly_target, dono, des_dono)
            if len(ids) < 3:
                raise ValueError("Falha ao montar o perímetro de um dos lotes (menos de 3 vértices).")

            if movidos:
                cursor.execute(
                    f"UPDATE pontos SET matricula_id = ?, desenho_id = ? WHERE levantamento_id = ? AND id IN ({','.join('?' for _ in movidos)})",
                    (dono, des_dono, levantamento_id, *movidos)
                )
            for ordem_idx, pid in enumerate(ids, start=1):
                cursor.execute("UPDATE pontos SET ordem_caminhamento = ? WHERE id = ?", (ordem_idx, pid))

            # Herda metadados das divisas antigas (aplicando o mapa de clones deste anel)
            antigos = [
                {**sg, "ponto_inicio_id": remap.get(sg["ponto_inicio_id"], sg["ponto_inicio_id"]),
                 "ponto_fim_id": remap.get(sg["ponto_fim_id"], sg["ponto_fim_id"])}
                for sg in segmentos_antigos
            ] if remap else segmentos_antigos
            aneis[chave] = ids
            segs_novos[chave] = montar_info_segmentos(antigos, ids, metodo_padrao)

        query_seg = f"""
            INSERT INTO segmentos (
                levantamento_id, matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id,
                {", ".join(CAMPOS_HERDADOS)}
            ) VALUES (?, ?, ?, ?, ?, {", ".join("?" for _ in CAMPOS_HERDADOS)})
        """
        cursor.execute("DELETE FROM segmentos WHERE levantamento_id = ? AND desenho_id = ?", (levantamento_id, desenho_id))
        for chave, dono in (("base", dono_base), ("rem", dono_rem)):
            des_dono = desenho_por_dono[dono]
            cursor.execute("DELETE FROM segmentos WHERE levantamento_id = ? AND desenho_id = ?", (levantamento_id, des_dono))
            for pt_ini, pt_fim, info in segs_novos[chave]:
                cursor.execute(query_seg, (
                    levantamento_id, dono, des_dono, pt_ini, pt_fim,
                    *(info[campo] for campo in CAMPOS_HERDADOS)
                ))

        # Retrato para o "Desfazer" (mesma transação: ou grava tudo, ou nada)
        ids_depois = [dono_base, dono_rem]
        descricao_snap = (
            f"{'Desmembramento' if ctx['tipo'] == 'SIMPLES' else 'Separação de matrículas'}: "
            f"{nome_resultado_a} / {nome_resultado_b}"
        )
        cursor.execute(
            """
            INSERT INTO divisao_lotes_snapshots
                (levantamento_id, tipo, descricao, dados_antes, dados_depois, impressao_depois)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                levantamento_id, ctx["tipo"], descricao_snap,
                json.dumps(estado_antes, default=str),
                json.dumps({"matriculas": ids_depois, "pontos_criados": pontos_criados,
                            "matricula_criada_id": matricula_criada_id, "desenho_criado_id": desenho_criado_id}),
                _impressao_estado(cursor, levantamento_id, ids_depois),
            ),
        )
        snapshot_id = cursor.lastrowid

    # Sincroniza o workspace físico (fora da transação; falha aqui não desfaz a divisão)
    try:
        from services.documentacao.exportacao_service import ExportacaoService
        ExportacaoService.gerar_documento_cliente_workspace(levantamento_id)
    except Exception as e:
        logger.warning(f"[DIVISAO_LOTES] Divisão salva, mas falhou ao sincronizar o workspace: {e}")

    logger.info(
        f"[DIVISAO_LOTES] {ctx['tipo']} concluída: matrículas {dono_base} ({nome_resultado_a}) e {dono_rem} ({nome_resultado_b})."
    )

    if ctx["tipo"] == "SIMPLES":
        mensagem = f"Desmembramento realizado! Matrícula '{nome_resultado_a}' (Gleba A) e nova matrícula '{nome_resultado_b}' (Gleba B)."
    else:
        mensagem = f"Perímetro separado! Matrículas '{nome_resultado_a}' e '{nome_resultado_b}' agora possuem desenho próprio."

    return {
        "sucesso": True,
        "tipo_operacao": ctx["tipo"],
        "snapshot_id": snapshot_id,
        "mensagem": mensagem,
        "avisos": _avisos_contexto(ctx, geo_res["area_total_m2"]),
        "distancia_offset_m": geo_res["distancia_offset_m"],
        "gleba_a": {
            "matricula_id": dono_base,
            "numero_matricula": nome_resultado_a,
            "area_ha": geo_res["lote_base"]["area_ha"],
            "area_m2": geo_res["lote_base"]["area_m2"],
            "total_vertices": len(aneis["base"]),
        },
        "gleba_b": {
            "matricula_id": dono_rem,
            "numero_matricula": nome_resultado_b,
            "area_ha": geo_res["lote_remanescente"]["area_ha"],
            "area_m2": geo_res["lote_remanescente"]["area_m2"],
            "total_vertices": len(aneis["rem"]),
        },
        "vertices_divisao": nomes_corte,
    }
