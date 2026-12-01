"""
services/gestores/desenho_manager.py — Gestor da entidade de primeira classe `desenhos`.

Um `desenho` representa uma geometria/perímetro (pontos, segmentos, banco_pontos) dentro de uma propriedade.
Múltiplas matrículas da mesma propriedade podem compartilhar simetricamente o mesmo `desenho_id` (gleba unificada),
sem hierarquia artificial Pai/Filha.
"""

import logging
from typing import Optional
from database.connection import DatabaseManager, execute_query
from services.gestores.matricula_manager import ordenar_matriculas

logger = logging.getLogger(__name__)


class DesenhoErro(Exception):
    """Erro de regra de negócio de desenhos; `status` segue o código HTTP equivalente."""

    def __init__(self, status: int, mensagem: str, detalhes: dict | None = None):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem
        self.detalhes = detalhes or {}


def _tem_levantamento_arquivado(propriedade_id: int) -> bool:
    rows = execute_query(
        "SELECT id FROM levantamentos WHERE propriedade_id = ? AND status = 'ARQUIVADO'",
        params=(propriedade_id,),
        fetch_all=True,
    )
    return bool(rows)


def obter_desenho_da_matricula(matricula_id: int) -> Optional[int]:
    """Retorna o `desenho_id` vinculado à matrícula (ou None se não encontrado)."""
    row = execute_query(
        "SELECT desenho_id FROM matriculas WHERE id = ?",
        params=(matricula_id,),
        fetch_one=True,
    )
    return row["desenho_id"] if row and row["desenho_id"] is not None else None


def garantir_desenho_da_matricula(matricula_id: int, conn=None) -> int:
    """
    Retorna o `desenho_id` da matrícula; se por legado (ex: INSERT SQL direto) ainda estiver NULL,
    cria/herda o desenho na mesma propriedade, vincula à matrícula e sincroniza pontos/segmentos/banco_pontos
    que tenham `matricula_id = matricula_id AND desenho_id IS NULL`.
    """
    if conn is not None:
        cur = conn.cursor()
        cur.execute("SELECT id, propriedade_id, desenho_id, matricula_origem_desenho_id FROM matriculas WHERE id = ?", (matricula_id,))
        row = cur.fetchone()
        if not row:
            raise DesenhoErro(404, f"Matrícula ID {matricula_id} não encontrada.")
        if row[2] is not None:
            des_id = int(row[2])
            # Backfill seguro para registros inseridos diretamente via SQL sem desenho_id
            for tbl in ("pontos", "segmentos", "banco_pontos"):
                cur.execute(f"UPDATE {tbl} SET desenho_id = ? WHERE matricula_id = ? AND desenho_id IS NULL", (des_id, matricula_id))
            return des_id

        # Se veio com matricula_origem_desenho_id legada (ex: fixture SQL antiga), herda o desenho da origem
        orig_legada = row[3]
        if orig_legada and orig_legada != matricula_id:
            cur.execute("SELECT propriedade_id FROM matriculas WHERE id = ?", (orig_legada,))
            orig_row = cur.fetchone()
            if orig_row and orig_row[0] == row[1]:
                novo_id = garantir_desenho_da_matricula(int(orig_legada), conn=conn)
                cur.execute(
                    "UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id = ?",
                    (novo_id, matricula_id),
                )
                return novo_id

        cur.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)", (row[1],))
        novo_id = int(cur.lastrowid)
        cur.execute("UPDATE matriculas SET desenho_id = ? WHERE id = ?", (novo_id, matricula_id))
        for tbl in ("pontos", "segmentos", "banco_pontos"):
            cur.execute(f"UPDATE {tbl} SET desenho_id = ? WHERE matricula_id = ? AND desenho_id IS NULL", (novo_id, matricula_id))
        return novo_id

    with DatabaseManager() as db_conn:
        des_id = garantir_desenho_da_matricula(matricula_id, conn=db_conn)
        db_conn.commit()
        return des_id


def contar_dados_desenho(desenho_id: int, levantamento_id: Optional[int] = None, conn=None) -> dict:
    """Retorna quantidades de pontos, segmentos e banco_pontos pertencentes ao desenho."""
    filtro_lev = " AND levantamento_id = ?" if levantamento_id is not None else ""
    params = (desenho_id, levantamento_id) if levantamento_id is not None else (desenho_id,)

    def _query(sql):
        if conn is not None:
            return conn.cursor().execute(sql, params).fetchone()[0]
        return execute_query(sql, params=params, fetch_one=True)[0]

    pts = _query(f"SELECT COUNT(*) FROM pontos WHERE desenho_id = ?{filtro_lev}")
    segs = _query(f"SELECT COUNT(*) FROM segmentos WHERE desenho_id = ?{filtro_lev}")
    bps = _query(f"SELECT COUNT(*) FROM banco_pontos WHERE desenho_id = ?{filtro_lev}")
    return {"pontos": int(pts or 0), "segmentos": int(segs or 0), "banco_pontos": int(bps or 0)}


def _tem_dados(contagem: dict) -> bool:
    return (contagem["pontos"] + contagem["segmentos"] + contagem["banco_pontos"]) > 0


def listar_matriculas_do_desenho(desenho_id: int) -> list[dict]:
    """Lista todas as matrículas que compartilham o desenho informado."""
    rows = execute_query(
        """
        SELECT id, propriedade_id, desenho_id, numero_matricula, denominacao, area_ha, area_sigef_ha
        FROM matriculas
        WHERE desenho_id = ?
        """,
        params=(desenho_id,),
        fetch_all=True,
    )
    return ordenar_matriculas([dict(r) for r in rows] if rows else [])


def listar_desenhos_da_propriedade(propriedade_id: int, levantamento_id: Optional[int] = None) -> list[dict]:
    """
    Lista todos os desenhos da propriedade, com suas matrículas e contagem de elementos geométricos.
    Se `levantamento_id` for informado, inclui também as contagens específicas daquele levantamento.
    """
    des_rows = execute_query(
        """
        SELECT id, propriedade_id, nome, codigo_sigef, area_sigef_ha,
               caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef, created_at
        FROM desenhos
        WHERE propriedade_id = ?
        ORDER BY id ASC
        """,
        params=(propriedade_id,),
        fetch_all=True,
    )
    mat_rows = execute_query(
        """
        SELECT id, propriedade_id, desenho_id, numero_matricula, denominacao, area_ha, area_sigef_ha, georreferenciamento
        FROM matriculas
        WHERE propriedade_id = ?
        ORDER BY id ASC
        """,
        params=(propriedade_id,),
        fetch_all=True,
    )

    mats_por_desenho: dict[int, list[dict]] = {}
    for mr in mat_rows or []:
        m = dict(mr)
        did = m.get("desenho_id")
        if did is not None:
            mats_por_desenho.setdefault(int(did), []).append(m)

    resultado = []
    for dr in des_rows or []:
        d = dict(dr)
        did = int(d["id"])
        contagem = contar_dados_desenho(did, levantamento_id=levantamento_id)
        d["matriculas"] = ordenar_matriculas(mats_por_desenho.get(did, []))
        d["qtd_matriculas"] = len(d["matriculas"])
        d["compartilhado"] = d["qtd_matriculas"] > 1
        d["qtd_pontos"] = contagem["pontos"]
        d["qtd_segmentos"] = contagem["segmentos"]
        d["qtd_banco_pontos"] = contagem["banco_pontos"]
        resultado.append(d)
    return resultado


def listar_desenhos_do_levantamento(levantamento_id: int) -> list[dict]:
    row = execute_query(
        "SELECT propriedade_id FROM levantamentos WHERE id = ?",
        params=(levantamento_id,),
        fetch_one=True,
    )
    if not row:
        raise DesenhoErro(404, "Levantamento não encontrado.")
    return listar_desenhos_da_propriedade(int(row["propriedade_id"]), levantamento_id=levantamento_id)


def atualizar_desenho(desenho_id: int, dados: dict) -> dict:
    """Atualiza metadados do desenho (nome, codigo_sigef, area_sigef_ha) e espelha nas matrículas quando unificado."""
    row = execute_query(
        "SELECT id, propriedade_id, nome, codigo_sigef, area_sigef_ha FROM desenhos WHERE id = ?",
        params=(desenho_id,),
        fetch_one=True,
    )
    if not row:
        raise DesenhoErro(404, "Desenho não encontrado.")
    prop_id = int(row["propriedade_id"])
    if _tem_levantamento_arquivado(prop_id):
        raise DesenhoErro(403, "Operação bloqueada: existe um levantamento ARQUIVADO nesta propriedade.")

    atual = dict(row)
    sets = []
    params: list = []

    nome_final = atual.get("nome")
    if "nome" in dados:
        raw_nome = dados.get("nome")
        nome_final = raw_nome.strip() if isinstance(raw_nome, str) and raw_nome.strip() else None
        sets.append("nome = ?")
        params.append(nome_final)

    cod_final = atual.get("codigo_sigef")
    if "codigo_sigef" in dados:
        raw_cod = dados.get("codigo_sigef")
        cod_final = raw_cod.strip() if isinstance(raw_cod, str) and raw_cod.strip() else None
        sets.append("codigo_sigef = ?")
        params.append(cod_final)

    area_final = atual.get("area_sigef_ha")
    if "area_sigef_ha" in dados:
        raw_area = dados.get("area_sigef_ha")
        if raw_area is not None and raw_area != "":
            try:
                num_a = round(float(raw_area), 4)
                area_final = num_a if num_a > 0 else None
            except (TypeError, ValueError):
                raise DesenhoErro(400, "Área SIGEF (Ha) inválida.")
        else:
            area_final = None
        sets.append("area_sigef_ha = ?")
        params.append(area_final)

    with DatabaseManager() as conn:
        cur = conn.cursor()
        if sets:
            cur.execute(f"UPDATE desenhos SET {', '.join(sets)} WHERE id = ?", (*params, desenho_id))

        # Espelha código e área SIGEF nas matrículas do desenho quando não há múltiplas certificações distintas
        cur.execute(
            "SELECT DISTINCT TRIM(georreferenciamento) FROM matriculas "
            "WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''",
            (desenho_id,),
        )
        cods_mats = [r[0] for r in (cur.fetchall() or []) if r[0] and len(r[0]) <= 64 and " " not in r[0]]
        if len(cods_mats) <= 1:
            if "codigo_sigef" in dados:
                cur.execute(
                    "UPDATE matriculas SET georreferenciamento = ? WHERE desenho_id = ?",
                    (cod_final, desenho_id),
                )
            if "area_sigef_ha" in dados:
                cur.execute(
                    "UPDATE matriculas SET area_sigef_ha = ? WHERE desenho_id = ?",
                    (area_final, desenho_id),
                )
        conn.commit()

    return {
        "id": desenho_id,
        "propriedade_id": prop_id,
        "nome": nome_final,
        "codigo_sigef": cod_final,
        "area_sigef_ha": area_final,
    }


def renomear_desenho(desenho_id: int, nome: Optional[str]) -> dict:
    return atualizar_desenho(desenho_id, {"nome": nome})


_COLUNAS_SIGEF_DESENHO = {
    "memorial": "caminho_arquivo_memorial_sigef",
    "memorial_sigef": "caminho_arquivo_memorial_sigef",
    "mapa": "caminho_arquivo_mapa_sigef",
    "mapa_sigef": "caminho_arquivo_mapa_sigef",
}


def obter_caminhos_sigef_desenho(desenho_id: int) -> dict:
    """Retorna os caminhos de memorial/mapa SIGEF no desenho (com fallback nas matrículas do desenho)."""
    row = execute_query(
        "SELECT caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef FROM desenhos WHERE id = ?",
        params=(desenho_id,),
        fetch_one=True,
    )
    mem = row["caminho_arquivo_memorial_sigef"] if row else None
    mp = row["caminho_arquivo_mapa_sigef"] if row else None
    if not mem or not mp:
        mats = execute_query(
            "SELECT caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef FROM matriculas WHERE desenho_id = ? ORDER BY id ASC",
            params=(desenho_id,),
            fetch_all=True,
        ) or []
        for m in mats:
            if not mem and m["caminho_arquivo_memorial_sigef"]:
                mem = m["caminho_arquivo_memorial_sigef"]
            if not mp and m["caminho_arquivo_mapa_sigef"]:
                mp = m["caminho_arquivo_mapa_sigef"]
    return {"memorial": mem or None, "mapa": mp or None}


def definir_documento_sigef_desenho(desenho_id: int, tipo: str, caminho: str | None) -> None:
    chave = (tipo or "").strip().lower()
    coluna = _COLUNAS_SIGEF_DESENHO.get(chave)
    if not coluna:
        raise DesenhoErro(400, f"Tipo de documento SIGEF inválido: {tipo}")
    execute_query(f"UPDATE desenhos SET {coluna} = ? WHERE id = ?", params=(caminho, desenho_id), commit=True)


def _mover_geometria_entre_desenhos(conn, origem_desenho_id: int, destino_desenho_id: int) -> None:
    """Move pontos, segmentos e banco_pontos de `origem_desenho_id` para `destino_desenho_id`."""
    if origem_desenho_id == destino_desenho_id:
        return
    cur = conn.cursor()
    cur.execute("UPDATE pontos SET desenho_id = ? WHERE desenho_id = ?", (destino_desenho_id, origem_desenho_id))
    cur.execute("UPDATE segmentos SET desenho_id = ? WHERE desenho_id = ?", (destino_desenho_id, origem_desenho_id))
    cur.execute("UPDATE banco_pontos SET desenho_id = ? WHERE desenho_id = ?", (destino_desenho_id, origem_desenho_id))


def vincular_matriculas_ao_desenho(
    matricula_ids: list[int],
    desenho_id: Optional[int] = None,
    nome: Optional[str] = None,
    acao_conflito: Optional[str] = None,
    sincronizar_sigef: bool = True,
) -> dict:
    """
    Liga uma ou mais matrículas ao mesmo `desenho` simetricamente.

    Proteção automática contra perda de dados:
    - Se apenas um dos desenhos que ficarão sem outras matrículas possui dados geométricos,
      esse desenho (ou seus dados) é preservado automaticamente, independente da ordem selecionada.
    - Se dois ou mais desenhos envolvidos possuem dados geométricos, exige `acao_conflito`:
      * "usar_desenho:<id>" -> mantém os dados do desenho escolhido e move as matrículas para ele
        (os dados do(s) outro(s) desenho(s) esvaziado(s) ficam preservados com `desenho_id = NULL` ou
         são descartados apenas se `acao_conflito` for "descartar_outros:<id>").
      * "mesclar" -> move todas as geometrias para o desenho alvo.
    """
    ids_unicos: list[int] = []
    for raw in matricula_ids or []:
        try:
            mid = int(raw)
        except (TypeError, ValueError):
            raise DesenhoErro(400, "ID de matrícula inválido.")
        if mid not in ids_unicos:
            ids_unicos.append(mid)

    if not ids_unicos:
        raise DesenhoErro(400, "Informe ao menos uma matrícula para vincular ao desenho.")

    with DatabaseManager() as conn:
        cur = conn.cursor()
        ph = ",".join("?" * len(ids_unicos))
        cur.execute(
            f"SELECT id, propriedade_id, desenho_id, numero_matricula FROM matriculas WHERE id IN ({ph})",
            tuple(ids_unicos),
        )
        rows = cur.fetchall()
        if len(rows) != len(ids_unicos):
            raise DesenhoErro(404, "Uma ou mais matrículas não foram encontradas.")

        propriedades = {int(r[1]) for r in rows}
        if len(propriedades) > 1:
            raise DesenhoErro(400, "Todas as matrículas vinculadas ao mesmo desenho devem pertencer à mesma propriedade.")
        propriedade_id = next(iter(propriedades))

        if _tem_levantamento_arquivado(propriedade_id):
            raise DesenhoErro(403, "Operação bloqueada: existe um levantamento ARQUIVADO nesta propriedade.")

        # Garante que todas as matrículas participantes já possuam um desenho_id
        desenhos_originais: dict[int, int] = {}
        for r in rows:
            mid_r = int(r[0])
            did_r = r[2] if r[2] is not None else garantir_desenho_da_matricula(mid_r, conn=conn)
            desenhos_originais[mid_r] = int(did_r)

        if desenho_id is not None:
            try:
                desenho_id = int(desenho_id)
            except (TypeError, ValueError):
                raise DesenhoErro(400, "desenho_id inválido.")
            cur.execute("SELECT id, propriedade_id FROM desenhos WHERE id = ?", (desenho_id,))
            d_row = cur.fetchone()
            if not d_row:
                raise DesenhoErro(404, "Desenho de destino não encontrado.")
            if int(d_row[1]) != propriedade_id:
                raise DesenhoErro(400, "O desenho deve pertencer à mesma propriedade das matrículas.")

        # Identifica quais desenhos envolvidos ficarão vazios após mover `ids_unicos`
        desenhos_envolvidos = set(desenhos_originais.values())
        if desenho_id is not None:
            desenhos_envolvidos.add(desenho_id)

        desenhos_que_esvaziam = set()
        for did in desenhos_envolvidos:
            cur.execute(
                f"SELECT COUNT(*) FROM matriculas WHERE desenho_id = ? AND id NOT IN ({ph})",
                (did, *ids_unicos),
            )
            outras_qtd = int(cur.fetchone()[0])
            if outras_qtd == 0:
                desenhos_que_esvaziam.add(did)

        contagens = {did: contar_dados_desenho(did, conn=conn) for did in desenhos_envolvidos}

        # Quais desenhos que *perderiam suas matrículas* têm dados geométricos?
        desenhos_com_dados_afetados = [
            did for did in sorted(desenhos_que_esvaziam) if _tem_dados(contagens[did])
        ]
        # Se o desenho_id alvo já tem outras matrículas fora de ids_unicos E tem dados, ele também entra na conta de conflito
        if desenho_id is not None and desenho_id not in desenhos_que_esvaziam and _tem_dados(contagens[desenho_id]):
            desenhos_com_dados_afetados.append(desenho_id)

        desenho_alvo: Optional[int] = desenho_id

        if len(desenhos_com_dados_afetados) == 0:
            if desenho_alvo is None:
                desenho_alvo = desenhos_originais[ids_unicos[0]]
        elif len(desenhos_com_dados_afetados) == 1:
            unico_com_dados = desenhos_com_dados_afetados[0]
            if desenho_alvo is None:
                desenho_alvo = unico_com_dados
            elif desenho_alvo != unico_com_dados:
                # Usuário apontou um destino vazio, mas a matrícula que está entrando era a única com dados!
                if desenho_alvo in desenhos_que_esvaziam:
                    # Promove o desenho que já tem os dados como alvo (preserva IDs e evita perda)
                    desenho_alvo = unico_com_dados
                else:
                    # O destino já tem outras matrículas e está vazio: transfere os dados para ele
                    _mover_geometria_entre_desenhos(conn, unico_com_dados, desenho_alvo)
        else:
            # 2 ou mais desenhos possuem dados geométricos!
            if not acao_conflito:
                opcoes = []
                for did in desenhos_com_dados_afetados:
                    cur.execute("SELECT id, numero_matricula FROM matriculas WHERE desenho_id = ? ORDER BY id", (did,))
                    mats_d = [{"id": mr[0], "numero_matricula": mr[1]} for mr in cur.fetchall()]
                    opcoes.append({"desenho_id": did, "matriculas": mats_d, **contagens[did]})
                raise DesenhoErro(
                    409,
                    "Mais de um desenho envolvido já possui pontos/segmentos cadastrados. Escolha qual geometria manter ou mesclar.",
                    detalhes={"conflito_desenhos": opcoes},
                )

            if acao_conflito == "mesclar":
                if desenho_alvo is None:
                    desenho_alvo = desenhos_com_dados_afetados[0]
                for did in desenhos_com_dados_afetados:
                    if did != desenho_alvo and did in desenhos_que_esvaziam:
                        _mover_geometria_entre_desenhos(conn, did, desenho_alvo)
            elif acao_conflito.startswith("usar_desenho:") or acao_conflito.startswith("descartar_outros:"):
                descartar = acao_conflito.startswith("descartar_outros:")
                try:
                    escolhido = int(acao_conflito.split(":", 1)[1])
                except (IndexError, ValueError):
                    raise DesenhoErro(400, "Parâmetro acao_conflito inválido.")
                if escolhido not in desenhos_envolvidos:
                    raise DesenhoErro(400, "O desenho escolhido na resolução de conflito não participa da operação.")
                # Se o destino original não era o escolhido e o escolhido esvaziava, podemos promover o escolhido se o destino esvaziava também
                if desenho_alvo is None or desenho_alvo in desenhos_que_esvaziam:
                    desenho_alvo = escolhido
                elif escolhido != desenho_alvo:
                    # Destino tem outras matrículas fixas; se usuário escolheu a geometria de `escolhido`, move para `desenho_alvo`
                    if descartar:
                        cur.execute("UPDATE pontos SET desenho_id = NULL WHERE desenho_id = ?", (desenho_alvo,))
                        cur.execute("UPDATE segmentos SET desenho_id = NULL WHERE desenho_id = ?", (desenho_alvo,))
                        cur.execute("UPDATE banco_pontos SET desenho_id = NULL WHERE desenho_id = ?", (desenho_alvo,))
                    _mover_geometria_entre_desenhos(conn, escolhido, desenho_alvo)

                for did in desenhos_que_esvaziam:
                    if did != desenho_alvo and _tem_dados(contagens[did]):
                        # Preserva sem apagar (desenho_id = NULL) ou descarta do desenho
                        cur.execute("UPDATE pontos SET desenho_id = NULL WHERE desenho_id = ?", (did,))
                        cur.execute("UPDATE segmentos SET desenho_id = NULL WHERE desenho_id = ?", (did,))
                        cur.execute("UPDATE banco_pontos SET desenho_id = NULL WHERE desenho_id = ?", (did,))
            else:
                raise DesenhoErro(400, f"acao_conflito desconhecida: {acao_conflito}")

        # Atualiza todas as matrículas selecionadas para apontarem para `desenho_alvo`
        cur.execute(
            f"UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id IN ({ph})",
            (desenho_alvo, *ids_unicos),
        )
        if nome is not None:
            nome_limpo = nome.strip() if isinstance(nome, str) and nome.strip() else None
            cur.execute("UPDATE desenhos SET nome = ? WHERE id = ?", (nome_limpo, desenho_alvo))

        # Remove desenhos antigos que ficaram completamente vazios (sem matrículas e sem dados)
        for did in desenhos_envolvidos:
            if did == desenho_alvo:
                continue
            cur.execute("SELECT COUNT(*) FROM matriculas WHERE desenho_id = ?", (did,))
            if cur.fetchone()[0] == 0:
                c_rest = contar_dados_desenho(did, conn=conn)
                if not _tem_dados(c_rest):
                    cur.execute("DELETE FROM desenhos WHERE id = ?", (did,))

        if sincronizar_sigef:
            from services.gestores.matricula_manager import sincronizar_area_sigef_no_desenho, sincronizar_sigef_no_desenho
            sincronizar_sigef_no_desenho(int(desenho_alvo), codigo_sigef=None, apenas_vazias=True, conn=conn)
            sincronizar_area_sigef_no_desenho(int(desenho_alvo), area_sigef_ha=None, apenas_vazias=True, conn=conn)

            # Sincroniza também os campos de `desenhos` com os dados da matrícula caso o desenho esteja vazio
            cur.execute(
                "SELECT codigo_sigef, area_sigef_ha FROM desenhos WHERE id = ?",
                (int(desenho_alvo),),
            )
            d_sig = cur.fetchone()
            if d_sig and (not d_sig[0] or d_sig[1] is None):
                cur.execute(
                    "SELECT DISTINCT TRIM(georreferenciamento) FROM matriculas "
                    "WHERE desenho_id = ? AND georreferenciamento IS NOT NULL AND TRIM(georreferenciamento) != ''",
                    (int(desenho_alvo),),
                )
                cods_d = [r[0] for r in (cur.fetchall() or []) if r[0] and len(r[0]) <= 64 and " " not in r[0]]
                cur.execute(
                    "SELECT area_sigef_ha FROM matriculas WHERE desenho_id = ? AND area_sigef_ha IS NOT NULL AND area_sigef_ha > 0",
                    (int(desenho_alvo),),
                )
                areas_d = []
                for ar in (cur.fetchall() or []):
                    v = round(float(ar[0]), 4)
                    if not any(abs(v - x) < 1e-4 for x in areas_d):
                        areas_d.append(v)
                if not d_sig[0] and len(cods_d) == 1:
                    cur.execute("UPDATE desenhos SET codigo_sigef = ? WHERE id = ?", (cods_d[0], int(desenho_alvo)))
                if d_sig[1] is None and len(cods_d) <= 1 and len(areas_d) == 1:
                    cur.execute("UPDATE desenhos SET area_sigef_ha = ? WHERE id = ?", (areas_d[0], int(desenho_alvo)))

        conn.commit()

    mats_atuais = listar_matriculas_do_desenho(int(desenho_alvo))
    contagem_final = contar_dados_desenho(int(desenho_alvo))
    return {
        "sucesso": True,
        "desenho_id": int(desenho_alvo),
        "propriedade_id": propriedade_id,
        "matriculas": mats_atuais,
        **contagem_final,
    }


def desvincular_matricula_do_desenho(matricula_id: int, copiar_geometria: bool = False) -> dict:
    """
    Separa uma matrícula de um desenho compartilhado criando um novo desenho próprio para ela.
    Se `copiar_geometria=True`, clona os pontos, segmentos e banco_pontos para o novo desenho.
    """
    with DatabaseManager() as conn:
        cur = conn.cursor()
        cur.execute("SELECT id, propriedade_id, desenho_id FROM matriculas WHERE id = ?", (matricula_id,))
        row = cur.fetchone()
        if not row:
            raise DesenhoErro(404, "Matrícula não encontrada.")
        propriedade_id = int(row[1])
        desenho_atual = row[2]

        if _tem_levantamento_arquivado(propriedade_id):
            raise DesenhoErro(403, "Operação bloqueada: existe um levantamento ARQUIVADO nesta propriedade.")

        if desenho_atual is None:
            novo_id = garantir_desenho_da_matricula(matricula_id, conn=conn)
            conn.commit()
            return {"sucesso": True, "matricula_id": matricula_id, "desenho_id": novo_id, "ja_individual": True, "copiado": False}

        cur.execute("SELECT COUNT(*) FROM matriculas WHERE desenho_id = ?", (desenho_atual,))
        qtd_grupo = int(cur.fetchone()[0])
        if qtd_grupo <= 1:
            return {
                "sucesso": True,
                "matricula_id": matricula_id,
                "desenho_id": int(desenho_atual),
                "ja_individual": True,
                "copiado": False,
            }

        cur.execute("INSERT INTO desenhos (propriedade_id, nome) VALUES (?, NULL)", (propriedade_id,))
        novo_desenho_id = int(cur.lastrowid)
        if not copiar_geometria:
            # Ao separar para um desenho vazio independente, evita levar o SIGEF da gleba unificada
            cur.execute(
                "SELECT codigo_sigef, area_sigef_ha FROM desenhos WHERE id = ?",
                (desenho_atual,),
            )
            d_ant = cur.fetchone()
            cur.execute(
                "SELECT georreferenciamento, area_sigef_ha FROM matriculas WHERE id = ?",
                (matricula_id,),
            )
            m_ant = cur.fetchone()
            novo_geo = m_ant[0] if m_ant else None
            nova_area_sig = m_ant[1] if m_ant else None
            if d_ant and d_ant[0] and novo_geo and str(novo_geo).strip() == str(d_ant[0]).strip():
                novo_geo = None
            if d_ant and d_ant[1] is not None and nova_area_sig is not None and abs(float(nova_area_sig) - float(d_ant[1])) < 1e-4:
                nova_area_sig = None
            cur.execute(
                "UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL, "
                "georreferenciamento = ?, area_sigef_ha = ? WHERE id = ?",
                (novo_desenho_id, novo_geo, nova_area_sig, matricula_id),
            )
        else:
            cur.execute(
                "UPDATE matriculas SET desenho_id = ?, matricula_origem_desenho_id = NULL WHERE id = ?",
                (novo_desenho_id, matricula_id),
            )

        if copiar_geometria:
            # Clona pontos do desenho atual (ajustando sufixo/matricula_id quando necessário para evitar colisão de UNIQUE legado)
            cur.execute("PRAGMA table_info(pontos)")
            cols_pts = [r[1] for r in cur.fetchall() if r[1] not in ("id", "created_at", "updated_at")]
            cur.execute(
                f"SELECT id, {', '.join(cols_pts)} FROM pontos WHERE desenho_id = ? ORDER BY id ASC",
                (desenho_atual,),
            )
            pts_orig = cur.fetchall()
            mapa_pontos: dict[int, int] = {}
            idx_des = cols_pts.index("desenho_id")
            idx_mat = cols_pts.index("matricula_id") if "matricula_id" in cols_pts else None

            ph_pts = ",".join("?" * len(cols_pts))
            cols_pts_str = ", ".join(cols_pts)
            for pr in pts_orig:
                old_pid = int(pr[0])
                vals = list(pr[1:])
                vals[idx_des] = novo_desenho_id
                if idx_mat is not None:
                    vals[idx_mat] = matricula_id
                cur.execute(f"INSERT INTO pontos ({cols_pts_str}) VALUES ({ph_pts})", tuple(vals))
                mapa_pontos[old_pid] = int(cur.lastrowid)

            # Atualiza auto-referências (ponto_base_id, ponto_origem_id) para os novos pontos clonados se estavam no mesmo desenho
            for old_pid, new_pid in mapa_pontos.items():
                cur.execute(
                    "SELECT ponto_base_id, ponto_origem_id FROM pontos WHERE id = ?",
                    (new_pid,),
                )
                ref_row = cur.fetchone()
                if ref_row:
                    nb = mapa_pontos.get(ref_row[0], ref_row[0])
                    no = mapa_pontos.get(ref_row[1], ref_row[1])
                    if nb != ref_row[0] or no != ref_row[1]:
                        cur.execute(
                            "UPDATE pontos SET ponto_base_id = ?, ponto_origem_id = ? WHERE id = ?",
                            (nb, no, new_pid),
                        )

            # Clona segmentos remapeando ponto_inicio_id e ponto_fim_id
            cur.execute("PRAGMA table_info(segmentos)")
            cols_segs = [r[1] for r in cur.fetchall() if r[1] not in ("id", "created_at", "updated_at")]
            cur.execute(f"SELECT {', '.join(cols_segs)} FROM segmentos WHERE desenho_id = ? ORDER BY id ASC", (desenho_atual,))
            segs_orig = cur.fetchall()
            s_idx_des = cols_segs.index("desenho_id")
            s_idx_mat = cols_segs.index("matricula_id") if "matricula_id" in cols_segs else None
            s_idx_ini = cols_segs.index("ponto_inicio_id")
            s_idx_fim = cols_segs.index("ponto_fim_id")
            ph_segs = ",".join("?" * len(cols_segs))
            cols_segs_str = ", ".join(cols_segs)
            for sr in segs_orig:
                vals = list(sr)
                vals[s_idx_des] = novo_desenho_id
                if s_idx_mat is not None:
                    vals[s_idx_mat] = matricula_id
                vals[s_idx_ini] = mapa_pontos.get(vals[s_idx_ini], vals[s_idx_ini])
                vals[s_idx_fim] = mapa_pontos.get(vals[s_idx_fim], vals[s_idx_fim])
                cur.execute(f"INSERT INTO segmentos ({cols_segs_str}) VALUES ({ph_segs})", tuple(vals))

            # Clona banco_pontos se não colidir com UNIQUE(levantamento_id, planilha_origem, codigo_completo)
            # (Nota: banco_pontos tem UNIQUE por planilha_origem; se existir mesma planilha no mesmo levantamento,
            # não podemos duplicar a mesma linha com mesma planilha_origem; clonamos apenas se não houver colisão ou com sufixo).
            cur.execute("PRAGMA table_info(banco_pontos)")
            cols_bp = [r[1] for r in cur.fetchall() if r[1] not in ("id", "created_at", "updated_at")]
            cur.execute(f"SELECT {', '.join(cols_bp)} FROM banco_pontos WHERE desenho_id = ? ORDER BY id ASC", (desenho_atual,))
            bps_orig = cur.fetchall()
            if bps_orig:
                b_idx_des = cols_bp.index("desenho_id")
                b_idx_mat = cols_bp.index("matricula_id") if "matricula_id" in cols_bp else None
                b_idx_plan = cols_bp.index("planilha_origem") if "planilha_origem" in cols_bp else None
                ph_bp = ",".join("?" * len(cols_bp))
                cols_bp_str = ", ".join(cols_bp)
                for br in bps_orig:
                    vals = list(br)
                    vals[b_idx_des] = novo_desenho_id
                    if b_idx_mat is not None:
                        vals[b_idx_mat] = matricula_id
                    if b_idx_plan is not None and vals[b_idx_plan]:
                        vals[b_idx_plan] = f"{vals[b_idx_plan]} (cópia mat {matricula_id})"
                    try:
                        cur.execute(f"INSERT INTO banco_pontos ({cols_bp_str}) VALUES ({ph_bp})", tuple(vals))
                    except Exception:
                        pass

        conn.commit()

    return {
        "sucesso": True,
        "matricula_id": matricula_id,
        "desenho_id": novo_desenho_id,
        "desenho_anterior_id": int(desenho_atual),
        "ja_individual": False,
        "copiado": copiar_geometria,
    }


def vincular_desenho_legado(matricula_id: int, origem_id_ou_desenho, sincronizar_sigef: bool = True) -> tuple[int, int]:
    """
    Compatibilidade para o endpoint legado `POST /matriculas/{mid}/vincular-desenho`.
    Se `origem_id_ou_desenho` for None ou igual a `matricula_id`, desvincula para um desenho próprio.
    Caso contrário, une `matricula_id` ao desenho da matrícula informada.
    Retorna `(propriedade_id, desenho_id_efetivo)`.
    """
    row = execute_query("SELECT propriedade_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
    if not row:
        raise DesenhoErro(404, "Matrícula não encontrada.")
    propriedade_id = int(row["propriedade_id"])

    if origem_id_ou_desenho is None or origem_id_ou_desenho == "":
        res = desvincular_matricula_do_desenho(matricula_id, copiar_geometria=False)
        return propriedade_id, int(res["desenho_id"])

    try:
        origem_mat_id = int(origem_id_ou_desenho)
    except (TypeError, ValueError):
        raise DesenhoErro(400, "Matrícula de origem do desenho inválida.")

    if origem_mat_id == matricula_id:
        res = desvincular_matricula_do_desenho(matricula_id, copiar_geometria=False)
        return propriedade_id, int(res["desenho_id"])

    orig_row = execute_query("SELECT id, propriedade_id, desenho_id FROM matriculas WHERE id = ?", params=(origem_mat_id,), fetch_one=True)
    if not orig_row:
        raise DesenhoErro(400, "Matrícula de origem do desenho não encontrada.")
    if int(orig_row["propriedade_id"]) != propriedade_id:
        raise DesenhoErro(400, "A matrícula de origem do desenho deve pertencer à mesma propriedade.")

    des_orig = orig_row["desenho_id"] or garantir_desenho_da_matricula(origem_mat_id)
    res = vincular_matriculas_ao_desenho([matricula_id], desenho_id=int(des_orig), sincronizar_sigef=sincronizar_sigef)
    return propriedade_id, int(res["desenho_id"])
