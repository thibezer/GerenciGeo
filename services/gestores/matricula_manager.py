"""
Regras de domínio para os campos editáveis de uma matrícula.
"""
import json
import re
from database.connection import execute_query

# Coluna gravada -> chaves aceitas no payload, em ordem de prioridade
_ALIASES_MATRICULA = {
    "numero_matricula": ("numero_matricula",),
    "desenho_id": ("desenho_id",),
    "ccir": ("codigo_ccir", "ccir"),
    "itr": ("codigo_itr", "itr"),
    "denominacao": ("denominacao_gleba", "denominacao"),
    "cri_comarca": ("cri_comarca", "comarca"),
    "cri_circunscricao": ("cri_circunscricao", "cartorio"),
    "livro_registro": ("livro_registro", "livro"),
    "folha_registro": ("folha_registro", "folha", "ficha"),
    "valor_itr": ("valor_itr",),
    "georreferenciamento": ("georreferenciamento",),
    "matricula_origem_desenho_id": ("matricula_origem_desenho_id",),
    "cnm": ("cnm",),
    "municipio_localizacao": ("municipio_localizacao", "municipio_imovel"),
    "uf_localizacao": ("uf_localizacao", "uf_imovel"),
    "data_abertura": ("data_abertura", "data_registro"),
    "data_emissao_certidao": ("data_emissao_certidao", "data_certidao"),
    "tipo_certidao": ("tipo_certidao",),
    "onus_ativos": ("onus_ativos", "onus"),
    "confrontantes_estruturados": ("confrontantes_estruturados",),
}

COLUNAS_MATRICULA = (*_ALIASES_MATRICULA.keys(), "area_ha", "area_sigef_ha", "reserva_legal_ha")


def _vazio(valor) -> bool:
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _limpar(valor):
    if isinstance(valor, str):
        valor = valor.strip()
        return valor or None
    return valor


def resolver_campos_matricula(enviados: dict, atual: dict | None = None) -> dict:
    """
    Converte o payload de matrícula (com aliases) nos valores das colunas.
    Com `atual`, faz atualização parcial: colunas cujas chaves não vieram no payload
    mantêm o valor gravado. Sem `atual` (criação), colunas ausentes ficam nulas.
    """
    atual = atual or {}
    resolvidos = {}

    for coluna, chaves in _ALIASES_MATRICULA.items():
        presentes = [enviados[k] for k in chaves if k in enviados]
        if not presentes:
            resolvidos[coluna] = atual.get(coluna)
            continue
        preenchido = next((v for v in presentes if not _vazio(v)), None)
        resolvidos[coluna] = _limpar(preenchido)

    # Área: a área registrada (> 0) tem prioridade sobre area_ha
    area_registrada = enviados.get("area_registrada_ha")
    if area_registrada is not None and area_registrada > 0:
        resolvidos["area_ha"] = area_registrada
    elif "area_ha" in enviados or "area_registrada_ha" in enviados:
        resolvidos["area_ha"] = enviados.get("area_ha") or 0.0
    else:
        resolvidos["area_ha"] = atual.get("area_ha")

    # Área exata vinda do SIGEF (opcional; valores <= 0 são normalizados para None)
    if "area_sigef_ha" in enviados:
        val_sigef = enviados.get("area_sigef_ha")
        if not _vazio(val_sigef):
            num_sigef = float(val_sigef)
            resolvidos["area_sigef_ha"] = round(num_sigef, 4) if num_sigef > 0 else None
        else:
            resolvidos["area_sigef_ha"] = None
    else:
        resolvidos["area_sigef_ha"] = atual.get("area_sigef_ha")

    # Área de Reserva Legal averbada na matrícula (opcional)
    if "reserva_legal_ha" in enviados:
        val_rl = enviados.get("reserva_legal_ha")
        resolvidos["reserva_legal_ha"] = float(val_rl) if not _vazio(val_rl) else None
    else:
        resolvidos["reserva_legal_ha"] = atual.get("reserva_legal_ha")

    # Normaliza campos JSON estruturados quando enviados como dict/list
    for campo_json in ("onus_ativos", "confrontantes_estruturados"):
        if isinstance(resolvidos.get(campo_json), (dict, list)):
            resolvidos[campo_json] = json.dumps(resolvidos[campo_json], ensure_ascii=False)

    return resolvidos


_RE_MILHAR = re.compile(r"(?<=\d)\.(?=\d{3}(?:\D|$))")
_RE_TOKENS_MATRICULA = re.compile(r"\d+|\D+")


def chave_ordenacao_matricula(numero_matricula, matricula_id: int = 0) -> tuple:
    """
    Chave de ordenação natural crescente para números de matrícula.
    Remove pontos separadores de milhar (ex.: '19.798' -> 19798) para ordenar
    corretamente junto a números sem formatação.
    """
    bruto = str(numero_matricula or "").strip()
    if not bruto:
        return (((2, ""),), "", int(matricula_id or 0))
    normalizado = _RE_MILHAR.sub("", bruto)
    tokens = tuple(
        (0, int(tok)) if tok.isdigit() else (1, tok.casefold())
        for tok in _RE_TOKENS_MATRICULA.findall(normalizado)
    )
    return (tokens, bruto.casefold(), int(matricula_id or 0))


def ordenar_matriculas(lista: list[dict]) -> list[dict]:
    """Retorna uma nova lista de matrículas em ordem crescente por `numero_matricula`."""
    return sorted(
        lista,
        key=lambda m: chave_ordenacao_matricula(
            m.get("numero_matricula") or m.get("numero"),
            m.get("id") or 0,
        ),
    )


def listar_matriculas_derivadas(matricula_id: int) -> list[dict]:
    """Matrículas irmãs que compartilham o mesmo desenho da matrícula informada."""
    row = execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
    if not row or row["desenho_id"] is None:
        return []
    rows = execute_query(
        "SELECT id, numero_matricula FROM matriculas WHERE desenho_id = ? AND id != ?",
        params=(row["desenho_id"], matricula_id),
        fetch_all=True,
    )
    return ordenar_matriculas([dict(r) for r in rows] if rows else [])


def resolver_desenho_para_nova_matricula(propriedade_id: int, desenho_id=None, origem_legada_id=None) -> tuple[int | None, str | None]:
    """
    Valida `desenho_id` ou `matricula_origem_desenho_id` na criação de uma matrícula.
    Retorna `(desenho_id_resolvido, mensagem_erro)`.
    """
    if desenho_id is not None and desenho_id != "":
        try:
            did = int(desenho_id)
        except (TypeError, ValueError):
            return None, "desenho_id inválido."
        d_row = execute_query("SELECT id, propriedade_id FROM desenhos WHERE id = ?", params=(did,), fetch_one=True)
        if not d_row:
            return None, "Desenho informado não encontrado."
        if d_row["propriedade_id"] != propriedade_id:
            return None, "O desenho informado deve pertencer à mesma propriedade."
        return did, None

    if origem_legada_id is not None and origem_legada_id != "":
        try:
            oid = int(origem_legada_id)
        except (TypeError, ValueError):
            return None, "Matrícula de origem do desenho inválida."
        o_row = execute_query(
            "SELECT id, propriedade_id, desenho_id FROM matriculas WHERE id = ?",
            params=(oid,),
            fetch_one=True,
        )
        if not o_row:
            return None, "Matrícula de origem do desenho não encontrada."
        if o_row["propriedade_id"] != propriedade_id:
            return None, "A matrícula de origem do desenho deve pertencer à mesma propriedade."
        from services.gestores.desenho_manager import garantir_desenho_da_matricula
        did = o_row["desenho_id"] or garantir_desenho_da_matricula(oid)
        return int(did), None

    return None, None


def validar_origem_desenho(matricula_id: int | None, origem_id, propriedade_id: int | None = None) -> str | None:
    """Compatibilidade legada: valida apenas se a matrícula origem pertence à mesma propriedade."""
    if origem_id is None or (matricula_id is not None and origem_id == matricula_id):
        return None
    if matricula_id is not None:
        atual = execute_query("SELECT id, propriedade_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
        if not atual:
            return "Matrícula não encontrada."
        propriedade_id = atual["propriedade_id"]
    _, err = resolver_desenho_para_nova_matricula(propriedade_id, origem_legada_id=origem_id)
    return err


# ── Persistência e regras de CRUD de matrículas (extraídas de routes/levantamento/pontos.py) ──

class MatriculaErro(Exception):
    """Erro de regra de negócio de matrícula; `status` segue o código HTTP equivalente."""

    def __init__(self, status: int, mensagem: str):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem


_MSG_ARQUIVADO = "Operação bloqueada: A matrícula pertence a um levantamento arquivado (Tranca Read-Only ativa)."
_MSG_PROP_ARQUIVADA = "Operação Bloqueada: Existe um levantamento ARQUIVADO vinculado a esta propriedade."
_CAMPOS_MONITORADOS = (
    ("numero_matricula", str), ("ccir", str), ("itr", str), ("area_ha", float),
    ("area_sigef_ha", float), ("valor_itr", float), ("denominacao", str), ("georreferenciamento", str),
    ("cri_comarca", str), ("cri_circunscricao", str), ("livro_registro", str), ("folha_registro", str),
    ("desenho_id", int),
)


def _tem_levantamento_arquivado(propriedade_id: int) -> bool:
    rows = execute_query(
        "SELECT id FROM levantamentos WHERE propriedade_id = ? AND status = 'ARQUIVADO'",
        params=(propriedade_id,), fetch_all=True
    )
    return bool(rows)


def listar_levantamentos_ativos(propriedade_id: int) -> list[int]:
    """Ids dos levantamentos EM_ANDAMENTO da propriedade (cujos documentos precisam ser regenerados)."""
    rows = execute_query(
        "SELECT id FROM levantamentos WHERE propriedade_id = ? AND status = 'EM_ANDAMENTO'",
        params=(propriedade_id,), fetch_all=True
    )
    return [r["id"] for r in rows or []]


def listar_matriculas_do_levantamento(levantamento_id: int) -> list[dict]:
    rows = execute_query(
        """
        SELECT m.*, d.nome AS desenho_nome,
               d.codigo_sigef AS desenho_codigo_sigef,
               d.area_sigef_ha AS desenho_area_sigef_ha,
               d.caminho_arquivo_memorial_sigef AS desenho_memorial_sigef,
               d.caminho_arquivo_mapa_sigef AS desenho_mapa_sigef
        FROM matriculas m
        LEFT JOIN desenhos d ON m.desenho_id = d.id
        JOIN propriedades p ON m.propriedade_id = p.id
        JOIN levantamentos l ON l.propriedade_id = p.id
        WHERE l.id = ?
        """,
        params=(levantamento_id,), fetch_all=True
    )
    return ordenar_matriculas([dict(r) for r in rows or []])


def _parece_codigo_sigef(valor) -> bool:
    """Identifica códigos/UUIDs SIGEF (sem espaços e curtos), evitando propagar textos longos de memorial."""
    if not isinstance(valor, str):
        return False
    limpo = valor.strip()
    return bool(limpo) and len(limpo) <= 64 and " " not in limpo


def sincronizar_sigef_no_desenho(
    desenho_id: int | None,
    codigo_sigef: str | None = None,
    excluir_matricula_id: int | None = None,
    apenas_vazias: bool = False,
    conn=None,
) -> int:
    """
    Compartilha o código SIGEF (`georreferenciamento`) entre todas as matrículas do mesmo `desenho_id`.
    - Com `codigo_sigef`: propaga o código para as demais matrículas do desenho (ou apenas para as vazias).
    - Sem `codigo_sigef`: se o desenho tiver um único código SIGEF distinto já cadastrado, preenche as vazias.
    Registra alterações em `matricula_historico_logs`. Retorna a quantidade de matrículas atualizadas.
    """
    if desenho_id is None:
        return 0

    def _executar(db_conn) -> int:
        cur = db_conn.cursor()
        codigo_alvo = codigo_sigef.strip() if isinstance(codigo_sigef, str) and codigo_sigef.strip() else None

        if codigo_alvo is None:
            cur.execute(
                "SELECT DISTINCT TRIM(georreferenciamento) AS cod FROM matriculas "
                "WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''",
                (int(desenho_id),),
            )
            codigos_validos = [r[0] for r in cur.fetchall() or [] if _parece_codigo_sigef(r[0])]
            if len(codigos_validos) != 1:
                return 0
            codigo_alvo = codigos_validos[0]
            apenas_vazias_eff = True
        else:
            if not _parece_codigo_sigef(codigo_alvo):
                return 0
            apenas_vazias_eff = apenas_vazias

        sql_sel = "SELECT id, georreferenciamento FROM matriculas WHERE desenho_id = ?"
        params_sel: list = [int(desenho_id)]
        if excluir_matricula_id is not None:
            sql_sel += " AND id != ?"
            params_sel.append(int(excluir_matricula_id))

        cur.execute(sql_sel, tuple(params_sel))
        candidatas = cur.fetchall() or []
        atualizadas = 0
        logs_sync = []

        for row in candidatas:
            mid_irm = int(row[0])
            atual_raw = row[1]
            atual_limpo = atual_raw.strip() if isinstance(atual_raw, str) and atual_raw.strip() else None
            if apenas_vazias_eff and atual_limpo is not None:
                continue
            if atual_limpo == codigo_alvo:
                continue
            cur.execute("UPDATE matriculas SET georreferenciamento = ? WHERE id = ?", (codigo_alvo, mid_irm))
            logs_sync.append((mid_irm, "georreferenciamento", atual_limpo, codigo_alvo))
            atualizadas += 1

        if logs_sync:
            cur.executemany(
                "INSERT INTO matricula_historico_logs (id_matricula, campo_alterado, valor_antigo, valor_novo) VALUES (?, ?, ?, ?)",
                logs_sync,
            )
        if not apenas_vazias_eff or atualizadas > 0:
            cur.execute("UPDATE desenhos SET codigo_sigef = ? WHERE id = ?", (codigo_alvo, int(desenho_id)))
            atualizadas += 1
        return atualizadas

    if conn is not None:
        return _executar(conn)

    from database.connection import DatabaseManager
    with DatabaseManager() as db_conn:
        total = _executar(db_conn)
        if total > 0:
            db_conn.commit()
        return total


def sincronizar_area_sigef_no_desenho(
    desenho_id: int | None,
    area_sigef_ha: float | None = None,
    excluir_matricula_id: int | None = None,
    apenas_vazias: bool = True,
    conn=None,
) -> int:
    """
    Compartilha `area_sigef_ha` entre matrículas do mesmo `desenho_id` somente quando o desenho
    possui no máximo 1 código SIGEF distinto (gleba unificada em uma única parcela SIGEF).
    Registra alterações em `matricula_historico_logs`.
    """
    if desenho_id is None:
        return 0

    def _executar(db_conn) -> int:
        cur = db_conn.cursor()
        cur.execute(
            "SELECT DISTINCT TRIM(georreferenciamento) AS cod FROM matriculas "
            "WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''",
            (int(desenho_id),),
        )
        codigos = [r[0] for r in cur.fetchall() or [] if _parece_codigo_sigef(r[0])]
        if len(codigos) > 1:
            return 0

        area_alvo = round(float(area_sigef_ha), 4) if area_sigef_ha is not None and float(area_sigef_ha) > 0 else None
        if area_alvo is None:
            cur.execute(
                "SELECT area_sigef_ha FROM matriculas "
                "WHERE desenho_id = ? AND area_sigef_ha IS NOT NULL AND area_sigef_ha > 0",
                (int(desenho_id),),
            )
            vals_distintos: list[float] = []
            for r in cur.fetchall() or []:
                v = round(float(r[0]), 4)
                if not any(abs(v - x) < 1e-4 for x in vals_distintos):
                    vals_distintos.append(v)
            if len(vals_distintos) != 1:
                return 0
            area_alvo = vals_distintos[0]
            apenas_vazias_eff = True
        else:
            apenas_vazias_eff = apenas_vazias

        sql_sel = "SELECT id, area_sigef_ha FROM matriculas WHERE desenho_id = ?"
        params_sel: list = [int(desenho_id)]
        if excluir_matricula_id is not None:
            sql_sel += " AND id != ?"
            params_sel.append(int(excluir_matricula_id))

        cur.execute(sql_sel, tuple(params_sel))
        candidatas = cur.fetchall() or []
        atualizadas = 0
        logs_sync = []

        for row in candidatas:
            mid_irm = int(row[0])
            atual_val = float(row[1]) if row[1] is not None else None
            if apenas_vazias_eff and atual_val is not None and atual_val > 0:
                continue
            if atual_val is not None and abs(atual_val - area_alvo) < 1e-4:
                continue
            cur.execute("UPDATE matriculas SET area_sigef_ha = ? WHERE id = ?", (area_alvo, mid_irm))
            logs_sync.append((mid_irm, "area_sigef_ha", str(row[1]) if atual_val is not None else None, str(area_alvo)))
            atualizadas += 1

        if logs_sync:
            cur.executemany(
                "INSERT INTO matricula_historico_logs (id_matricula, campo_alterado, valor_antigo, valor_novo) VALUES (?, ?, ?, ?)",
                logs_sync,
            )
        if not apenas_vazias_eff or atualizadas > 0:
            cur.execute("UPDATE desenhos SET area_sigef_ha = ? WHERE id = ?", (area_alvo, int(desenho_id)))
            atualizadas += 1
        return atualizadas

    if conn is not None:
        return _executar(conn)

    from database.connection import DatabaseManager
    with DatabaseManager() as db_conn:
        total = _executar(db_conn)
        if total > 0:
            db_conn.commit()
        return total


def adotar_registros_orfaos_para_matricula(
    conn,
    propriedade_id: int | None,
    matricula_id: int,
    desenho_id: int,
    levantamento_id: int | None = None,
) -> dict:
    """
    Vincula pontos, segmentos e banco_pontos órfãos (matricula_id IS NULL e desenho_id IS NULL)
    à matrícula e desenho informados, respeitando a restrição UNIQUE de vértices.
    """
    cur = conn.cursor()
    if levantamento_id is not None:
        lev_ids = [int(levantamento_id)]
    elif propriedade_id is not None:
        cur.execute("SELECT id FROM levantamentos WHERE propriedade_id = ?", (int(propriedade_id),))
        lev_ids = [int(r[0]) for r in cur.fetchall()]
    else:
        lev_ids = []

    if not lev_ids:
        return {"pontos_vinculados": 0, "segmentos_vinculados": 0, "banco_pontos_vinculados": 0, "ignorados_conflito": 0}

    placeholders = ", ".join("?" for _ in lev_ids)
    cur.execute(
        f"""
        SELECT id, levantamento_id, nome_vertice, tipo_ponto
        FROM pontos
        WHERE levantamento_id IN ({placeholders})
          AND matricula_id IS NULL
          AND desenho_id IS NULL
        """,
        tuple(lev_ids),
    )
    pontos_orfaos = cur.fetchall()

    pontos_vinculados = 0
    ignorados_conflito = 0
    for row in pontos_orfaos:
        pid = int(row[0])
        lid = int(row[1])
        nome = row[2]
        tipo = row[3]
        cur.execute(
            """
            SELECT id FROM pontos
            WHERE levantamento_id = ? AND matricula_id = ? AND nome_vertice = ? AND tipo_ponto = ?
            """,
            (lid, int(matricula_id), nome, tipo),
        )
        if cur.fetchone():
            ignorados_conflito += 1
            continue
        cur.execute(
            """
            UPDATE pontos
            SET matricula_id = ?,
                desenho_id = ?,
                camada_ciclo_vida = CASE
                    WHEN tipo_ponto != 'B' AND (camada_ciclo_vida IS NULL OR camada_ciclo_vida = 'CAMPO')
                    THEN 'PERIMETRO'
                    ELSE camada_ciclo_vida
                END
            WHERE id = ?
            """,
            (int(matricula_id), int(desenho_id), pid),
        )
        pontos_vinculados += 1

    cur.execute(
        f"""
        UPDATE segmentos
        SET matricula_id = ?, desenho_id = ?
        WHERE levantamento_id IN ({placeholders})
          AND matricula_id IS NULL
          AND desenho_id IS NULL
        """,
        (int(matricula_id), int(desenho_id), *lev_ids),
    )
    segmentos_vinculados = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0

    cur.execute(
        f"""
        UPDATE banco_pontos
        SET matricula_id = ?, desenho_id = ?
        WHERE levantamento_id IN ({placeholders})
          AND matricula_id IS NULL
          AND desenho_id IS NULL
        """,
        (int(matricula_id), int(desenho_id), *lev_ids),
    )
    banco_vinculados = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0

    return {
        "pontos_vinculados": pontos_vinculados,
        "segmentos_vinculados": segmentos_vinculados,
        "banco_pontos_vinculados": banco_vinculados,
        "ignorados_conflito": ignorados_conflito,
    }


def criar_matricula_propriedade(propriedade_id: int, dados: dict) -> int:
    """Cria a matrícula diretamente na propriedade, garantindo seu `desenho_id`. Retorna o `id` da matrícula criada."""
    from database.connection import DatabaseManager
    if _tem_levantamento_arquivado(propriedade_id):
        raise MatriculaErro(403, _MSG_PROP_ARQUIVADA)

    campos = resolver_campos_matricula(dados)
    des_id, erro_vinculo = resolver_desenho_para_nova_matricula(
        propriedade_id,
        desenho_id=campos.get("desenho_id"),
        origem_legada_id=campos.get("matricula_origem_desenho_id"),
    )
    if erro_vinculo:
        raise MatriculaErro(400, erro_vinculo)

    with DatabaseManager() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM matriculas WHERE propriedade_id = ?", (propriedade_id,))
        qtd_matriculas_antes = int(cur.fetchone()[0] or 0)

        if des_id is None:
            cur.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)", (propriedade_id,))
            des_id = int(cur.lastrowid)
        campos["desenho_id"] = des_id
        campos["matricula_origem_desenho_id"] = None

        colunas = ", ".join(COLUNAS_MATRICULA)
        marcadores = ", ".join("?" for _ in COLUNAS_MATRICULA)
        cur.execute(
            f"INSERT INTO matriculas (propriedade_id, {colunas}) VALUES (?, {marcadores})",
            (propriedade_id, *(campos[c] for c in COLUNAS_MATRICULA)),
        )
        nova_id = int(cur.lastrowid)
        if qtd_matriculas_antes == 0:
            adotar_registros_orfaos_para_matricula(conn, propriedade_id, nova_id, des_id)
        if _parece_codigo_sigef(campos.get("georreferenciamento")):
            sincronizar_sigef_no_desenho(
                des_id,
                codigo_sigef=campos["georreferenciamento"],
                excluir_matricula_id=nova_id,
                apenas_vazias=False,
                conn=conn,
            )
        elif _vazio(campos.get("georreferenciamento")):
            sincronizar_sigef_no_desenho(des_id, codigo_sigef=None, apenas_vazias=True, conn=conn)
        sincronizar_area_sigef_no_desenho(
            des_id,
            area_sigef_ha=campos.get("area_sigef_ha"),
            excluir_matricula_id=nova_id if campos.get("area_sigef_ha") else None,
            apenas_vazias=True,
            conn=conn,
        )
        conn.commit()
    return nova_id


def criar_matricula(levantamento_id: int, dados: dict) -> int:
    """Cria a matrícula na propriedade do levantamento. Retorna o `propriedade_id`."""
    row = execute_query("SELECT propriedade_id FROM levantamentos WHERE id = ?", params=(levantamento_id,), fetch_one=True)
    if not row:
        raise MatriculaErro(404, "Levantamento não encontrado")
    propriedade_id = row["propriedade_id"]
    criar_matricula_propriedade(propriedade_id, dados)
    return propriedade_id


def _normalizar_para_historico(valor, tipo):
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    return str(valor).strip() if tipo is str else tipo(valor)


def atualizar_matricula(mid: int, dados: dict) -> int:
    """Atualização parcial com histórico de alterações. Retorna o `propriedade_id`."""
    from database.connection import DatabaseManager
    from services.gestores.desenho_manager import (
        DesenhoErro,
        desvincular_matricula_do_desenho,
        garantir_desenho_da_matricula,
        vincular_desenho_legado,
        vincular_matriculas_ao_desenho,
    )

    antigo = execute_query("SELECT * FROM matriculas WHERE id = ?", params=(mid,), fetch_one=True)
    if not antigo:
        raise MatriculaErro(404, "Matrícula não encontrada")
    propriedade_id = antigo["propriedade_id"]
    if _tem_levantamento_arquivado(propriedade_id):
        raise MatriculaErro(403, _MSG_ARQUIVADO)

    # Campos ausentes do payload mantêm o valor gravado (o vínculo de desenho não se perde ao editar)
    campos = resolver_campos_matricula(dados, dict(antigo))
    desenho_antes = antigo["desenho_id"] or garantir_desenho_da_matricula(mid)

    # Trata mudança explícita de desenho_id ou matricula_origem_desenho_id (legado)
    if "desenho_id" in dados:
        novo_des = dados.get("desenho_id")
        if novo_des in ("", None):
            try:
                res_des = desvincular_matricula_do_desenho(mid, copiar_geometria=False)
                campos["desenho_id"] = res_des["desenho_id"]
            except DesenhoErro as e_d:
                raise MatriculaErro(e_d.status, e_d.mensagem)
        else:
            try:
                novo_des_int = int(novo_des)
            except (TypeError, ValueError):
                raise MatriculaErro(400, "desenho_id inválido.")
            if novo_des_int != desenho_antes:
                try:
                    res_des = vincular_matriculas_ao_desenho([mid], desenho_id=novo_des_int, sincronizar_sigef=False)
                    campos["desenho_id"] = res_des["desenho_id"]
                except DesenhoErro as e_d:
                    raise MatriculaErro(e_d.status, e_d.mensagem)
            else:
                campos["desenho_id"] = desenho_antes
    elif "matricula_origem_desenho_id" in dados:
        orig_leg = dados.get("matricula_origem_desenho_id")
        try:
            _, novo_des_ef = vincular_desenho_legado(mid, orig_leg, sincronizar_sigef=False)
            campos["desenho_id"] = novo_des_ef
        except DesenhoErro as e_d:
            raise MatriculaErro(e_d.status, e_d.mensagem)
    else:
        campos["desenho_id"] = desenho_antes

    campos["matricula_origem_desenho_id"] = None

    colunas = ", ".join(f"{c} = ?" for c in COLUNAS_MATRICULA)
    execute_query(
        f"UPDATE matriculas SET {colunas} WHERE id = ?",
        params=(*(campos[c] for c in COLUNAS_MATRICULA), mid),
        commit=True
    )

    logs = []
    for campo, tipo in _CAMPOS_MONITORADOS:
        antes = _normalizar_para_historico(antigo[campo], tipo)
        depois = _normalizar_para_historico(campos[campo], tipo)
        if antes != depois:
            logs.append((
                mid, campo,
                str(antigo[campo]) if antes is not None else None,
                str(campos[campo]) if depois is not None else None,
            ))
    if logs:
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO matricula_historico_logs (id_matricula, campo_alterado, valor_antigo, valor_novo) VALUES (?, ?, ?, ?)",
                logs
            )
            conn.commit()

    desenho_final = campos.get("desenho_id")
    if desenho_final is not None:
        if "georreferenciamento" in dados and _parece_codigo_sigef(campos.get("georreferenciamento")):
            sincronizar_sigef_no_desenho(
                int(desenho_final),
                codigo_sigef=campos["georreferenciamento"],
                excluir_matricula_id=mid,
                apenas_vazias=False,
            )
        elif desenho_final != desenho_antes and _vazio(campos.get("georreferenciamento")):
            sincronizar_sigef_no_desenho(int(desenho_final), codigo_sigef=None, apenas_vazias=True)

        if "area_sigef_ha" in dados and campos.get("area_sigef_ha"):
            # Quando já há uma única certificação SIGEF compartilhada no desenho, sincroniza também as irmãs
            sincronizar_area_sigef_no_desenho(
                int(desenho_final),
                area_sigef_ha=campos["area_sigef_ha"],
                excluir_matricula_id=mid,
                apenas_vazias=False,
            )
        elif desenho_final != desenho_antes and not campos.get("area_sigef_ha"):
            sincronizar_area_sigef_no_desenho(int(desenho_final), area_sigef_ha=None, apenas_vazias=True)

    return propriedade_id


def vincular_desenho(mid: int, origem_id) -> tuple[int, int | None]:
    """Compatibilidade legada: delega para `desenho_manager.vincular_desenho_legado`."""
    from services.gestores.desenho_manager import DesenhoErro, vincular_desenho_legado
    try:
        return vincular_desenho_legado(mid, origem_id)
    except DesenhoErro as e:
        raise MatriculaErro(e.status, e.mensagem)


def excluir_matricula(mid: int) -> int | None:
    """
    Exclui a matrícula de forma simétrica (Alternativa B).
    - Se outras matrículas compartilham o mesmo `desenho_id`, exclui apenas esta matrícula
      preservando intactos os pontos, segmentos e banco_pontos no desenho compartilhado.
    - Se for a última matrícula do desenho, bloqueia (409) se houver dados geométricos no desenho
      (ou vinculados à matrícula); caso esteja vazio, remove a matrícula e o desenho órfão.
    """
    from database.connection import DatabaseManager

    row = execute_query("SELECT propriedade_id, desenho_id FROM matriculas WHERE id = ?", params=(mid,), fetch_one=True)
    if not row:
        return None
    propriedade_id = row["propriedade_id"]
    desenho_id = row["desenho_id"]
    if _tem_levantamento_arquivado(propriedade_id):
        raise MatriculaErro(403, _MSG_ARQUIVADO)

    outras_no_desenho = []
    if desenho_id is not None:
        outras_no_desenho = execute_query(
            "SELECT id FROM matriculas WHERE desenho_id = ? AND id != ? ORDER BY id ASC",
            params=(desenho_id, mid),
            fetch_all=True,
        ) or []

    if outras_no_desenho:
        # Outras matrículas continuam donas do desenho: desassocia referências legadas de matricula_id
        # antes de deletar a matrícula (evita ON DELETE CASCADE em segmentos/banco_pontos legados).
        substituta_id = int(outras_no_desenho[0]["id"])
        with DatabaseManager() as conn:
            cur = conn.cursor()
            cur.execute("UPDATE pontos SET matricula_id = ? WHERE matricula_id = ? AND desenho_id = ?", (substituta_id, mid, desenho_id))
            cur.execute("UPDATE segmentos SET matricula_id = ? WHERE matricula_id = ? AND desenho_id = ?", (substituta_id, mid, desenho_id))
            cur.execute("UPDATE banco_pontos SET matricula_id = ? WHERE matricula_id = ? AND desenho_id = ?", (substituta_id, mid, desenho_id))
            # Se houver algum dado órfão com desenho_id NULL mas matricula_id = mid, também limpa para evitar bloqueio se compartilhado
            cur.execute("DELETE FROM matriculas WHERE id = ?", (mid,))
            conn.commit()
        return propriedade_id

    # Última matrícula do desenho: verifica se o desenho (ou a matrícula) possui dados geométricos
    if desenho_id is not None:
        qtd_pontos = execute_query("SELECT COUNT(*) AS c FROM pontos WHERE desenho_id = ? OR matricula_id = ?", params=(desenho_id, mid), fetch_one=True)["c"]
        qtd_segs = execute_query("SELECT COUNT(*) AS c FROM segmentos WHERE desenho_id = ? OR matricula_id = ?", params=(desenho_id, mid), fetch_one=True)["c"]
        qtd_banco = execute_query("SELECT COUNT(*) AS c FROM banco_pontos WHERE desenho_id = ? OR matricula_id = ?", params=(desenho_id, mid), fetch_one=True)["c"]
    else:
        qtd_pontos = execute_query("SELECT COUNT(*) AS c FROM pontos WHERE matricula_id = ?", params=(mid,), fetch_one=True)["c"]
        qtd_segs = execute_query("SELECT COUNT(*) AS c FROM segmentos WHERE matricula_id = ?", params=(mid,), fetch_one=True)["c"]
        qtd_banco = execute_query("SELECT COUNT(*) AS c FROM banco_pontos WHERE matricula_id = ?", params=(mid,), fetch_one=True)["c"]

    if qtd_pontos or qtd_segs or qtd_banco:
        raise MatriculaErro(
            409,
            f"Não é possível excluir a matrícula pois existem dados vinculados ({qtd_pontos} ponto(s), "
            f"{qtd_segs} segmento(s), {qtd_banco} ponto(s) homologado(s)). Remova ou transfira os dados antes."
        )

    with DatabaseManager() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM matriculas WHERE id = ?", (mid,))
        if desenho_id is not None:
            cur.execute("DELETE FROM desenhos WHERE id = ? AND NOT EXISTS (SELECT 1 FROM matriculas WHERE desenho_id = ?)", (desenho_id, desenho_id))
        conn.commit()
    return propriedade_id


def obter_propriedade_e_numero(mid: int) -> dict | None:
    row = execute_query("SELECT propriedade_id, numero_matricula FROM matriculas WHERE id = ?", params=(mid,), fetch_one=True)
    return dict(row) if row else None


def obter_caminho_pdf(mid: int) -> str | None:
    row = execute_query("SELECT caminho_arquivo_pdf FROM matriculas WHERE id = ?", params=(mid,), fetch_one=True)
    return row["caminho_arquivo_pdf"] if row and row["caminho_arquivo_pdf"] else None


def obter_caminhos_pdf(mid: int) -> dict:
    """Retorna os caminhos do PDF original e da versão sem marca d'água da matrícula."""
    row = execute_query(
        "SELECT caminho_arquivo_pdf, caminho_arquivo_pdf_limpo FROM matriculas WHERE id = ?",
        params=(mid,),
        fetch_one=True,
    )
    if not row:
        return {"original": None, "limpo": None}
    return {
        "original": row["caminho_arquivo_pdf"] or None,
        "limpo": row["caminho_arquivo_pdf_limpo"] or None,
    }


def definir_caminho_pdf(mid: int, caminho: str | None) -> None:
    execute_query("UPDATE matriculas SET caminho_arquivo_pdf = ? WHERE id = ?", params=(caminho, mid), commit=True)


def definir_caminhos_pdf(mid: int, caminho_original: str | None, caminho_limpo: str | None) -> None:
    """Atualiza simultaneamente o caminho do PDF original e o caminho do PDF sem marca d'água."""
    execute_query(
        "UPDATE matriculas SET caminho_arquivo_pdf = ?, caminho_arquivo_pdf_limpo = ? WHERE id = ?",
        params=(caminho_original, caminho_limpo, mid),
        commit=True,
    )


_COLUNAS_SIGEF_DOC = {
    "memorial": "caminho_arquivo_memorial_sigef",
    "memorial_sigef": "caminho_arquivo_memorial_sigef",
    "mapa": "caminho_arquivo_mapa_sigef",
    "mapa_sigef": "caminho_arquivo_mapa_sigef",
}


def obter_caminhos_sigef(mid: int) -> dict:
    """Retorna os caminhos dos documentos oficiais do SIGEF (memorial e mapa) da matrícula ou do seu desenho."""
    row = execute_query(
        """
        SELECT m.caminho_arquivo_memorial_sigef, m.caminho_arquivo_mapa_sigef,
               d.caminho_arquivo_memorial_sigef AS des_memorial, d.caminho_arquivo_mapa_sigef AS des_mapa
        FROM matriculas m
        LEFT JOIN desenhos d ON m.desenho_id = d.id
        WHERE m.id = ?
        """,
        params=(mid,),
        fetch_one=True,
    )
    if not row:
        return {"memorial": None, "mapa": None}
    return {
        "memorial": row["caminho_arquivo_memorial_sigef"] or row["des_memorial"] or None,
        "mapa": row["caminho_arquivo_mapa_sigef"] or row["des_mapa"] or None,
    }


def definir_caminho_documento_sigef(mid: int, tipo: str, caminho: str | None) -> None:
    """Atualiza o caminho do memorial ou mapa oficial do SIGEF na matrícula e no desenho associado."""
    chave = (tipo or "").strip().lower()
    coluna = _COLUNAS_SIGEF_DOC.get(chave)
    if not coluna:
        raise ValueError(f"Tipo de documento SIGEF inválido: {tipo}")
    execute_query(
        f"UPDATE matriculas SET {coluna} = ? WHERE id = ?",
        params=(caminho, mid),
        commit=True,
    )
    row = execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(mid,), fetch_one=True)
    if row and row["desenho_id"] is not None:
        execute_query(
            f"UPDATE desenhos SET {coluna} = ? WHERE id = ?",
            params=(caminho, int(row["desenho_id"])),
            commit=True,
        )


def listar_historico(mid: int) -> list[dict]:
    rows = execute_query(
        "SELECT campo_alterado, valor_antigo, valor_novo, data_alteracao FROM matricula_historico_logs WHERE id_matricula = ? ORDER BY data_alteracao DESC",
        params=(mid,), fetch_all=True
    )
    return [dict(r) for r in rows or []]
