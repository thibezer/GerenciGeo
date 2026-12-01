from database.connection import execute_query
from services.documentacao.erros import NaoEncontrado
from services.documentacao.cartorio.utils import (
    Html,
    calcular_azimute_e_distancia,
    calcular_distancia_sgl,
    esc,
    formatar_coord_gms,
    formatar_numero_br,
    renderizar_tabela_documento,
)

# Proprietários vinculados a uma propriedade. O gênero vem SEMPRE de pessoas.genero (NULL = não informado);
# `sexo` é mantido como alias para código legado, mas deixou de ler clientes.sexo (que tinha default 'M').
SQL_PROPRIETARIOS = """
    SELECT c.id as cliente_id, p.id as pessoa_id, p.nome as nome_completo, p.cpf_cnpj, p.rg as rg_ie,
           p.rg_orgao, p.rg_uf, p.estado_civil, p.regime_bens,
           p.nome_conjuge, p.cpf_conjuge, p.rg_conjuge, p.rg_orgao_conjuge, p.rg_uf_conjuge,
           p.genero_conjuge, p.nacionalidade_conjuge, p.profissao_conjuge,
           p.profissao, p.nacionalidade, p.endereco_completo, p.numero_endereco, p.endereco_sem_numero, p.bairro,
           p.genero, p.genero AS sexo,
           c.cidade, c.estado, c.cep, c.email, c.telefone,
           pc.percentual_participacao
    FROM propriedade_clientes pc
    JOIN clientes c ON pc.cliente_id = c.id
    JOIN pessoas p ON c.pessoa_id = p.id
    WHERE pc.propriedade_id = ?
    ORDER BY pc.percentual_participacao DESC, c.id ASC
"""


def obter_proprietarios(prop_id: int) -> list[dict]:
    rows = execute_query(SQL_PROPRIETARIOS, params=(prop_id,), fetch_all=True)
    return [dict(o) for o in rows]

def obter_dados_comuns(lev_id: int, matricula_id: int) -> dict:
    """Carrega profissional, propriedade, matricula e proprietários com dados qualificados"""
    # 1. Levantamento e Profissional (Inclusão de suporte a TRT persistente no banco)
    query_lev = """
        SELECT l.propriedade_id, l.profissional_id, l.numero_trt as lev_numero_trt, l.data_trt as lev_data_trt,
               p.nome as nome_profissional, p.registro as registro_profissional, 
               p.endereco as endereco_profissional, p.codigo_credenciado, p.formacao as formacao_profissional, p.conselho as conselho_profissional,
               p.nacionalidade as nacionalidade_profissional, p.cpf as cpf_profissional, p.rg as rg_profissional, p.endereco_residencial as endereco_residencial_profissional
        FROM levantamentos l
        JOIN profissionais p ON l.profissional_id = p.id
        WHERE l.id = ?
    """
    row_lev = execute_query(query_lev, params=(lev_id,), fetch_one=True)
    if not row_lev:
        raise NaoEncontrado(f"Levantamento ID {lev_id} não encontrado.")
    lev_data = dict(row_lev)
    prop_id = lev_data["propriedade_id"]

    # 2. Propriedade
    row_prop = execute_query(
        "SELECT id, nome_propriedade, municipio, uf, codigo_car, codigo_ccir FROM propriedades WHERE id = ?",
        params=(prop_id,),
        fetch_one=True
    )
    if not row_prop:
        raise NaoEncontrado(f"Propriedade com ID {prop_id} não encontrada.")
    prop_data = dict(row_prop)

    # 3. Matrícula e Resolução de Gleba Unificada / Desenho Compartilhado (Alternativa B: entidade `desenhos`)
    row_mat = execute_query(
        """
        SELECT m.id, m.desenho_id, m.numero_matricula, pr.codigo_ccir as ccir, m.itr, m.area_ha, m.area_sigef_ha, m.cri_comarca, m.cri_circunscricao, m.livro_registro, m.folha_registro,
               m.valor_itr, m.denominacao, m.georreferenciamento, m.matricula_origem_desenho_id
        FROM matriculas m
        JOIN propriedades pr ON m.propriedade_id = pr.id
        WHERE m.id = ? AND m.propriedade_id = ?
        """,
        params=(matricula_id, prop_id),
        fetch_one=True
    )
    if not row_mat:
        raise NaoEncontrado(f"Matrícula ID {matricula_id} não encontrada para esta propriedade.")
    mat_data = dict(row_mat)

    desenho_id = mat_data.get("desenho_id")
    desenho_data = None
    if desenho_id is not None:
        row_des = execute_query(
            "SELECT id, nome, codigo_sigef, area_sigef_ha, caminho_arquivo_memorial_sigef, caminho_arquivo_mapa_sigef FROM desenhos WHERE id = ?",
            params=(desenho_id,),
            fetch_one=True,
        )
        if row_des:
            desenho_data = dict(row_des)
        rows_grupo = execute_query(
            """
            SELECT m.id, m.desenho_id, m.numero_matricula, m.area_ha, m.area_sigef_ha, m.denominacao, m.georreferenciamento,
                   m.cri_comarca, m.cri_circunscricao, m.livro_registro, m.folha_registro, m.itr, m.valor_itr
            FROM matriculas m
            WHERE m.propriedade_id = ? AND m.desenho_id = ?
            ORDER BY m.id ASC
            """,
            params=(prop_id, desenho_id),
            fetch_all=True
        )
        mat_desenho_id = int(desenho_id)
    else:
        mat_desenho_id = mat_data.get("matricula_origem_desenho_id") or matricula_id
        rows_grupo = execute_query(
            """
            SELECT m.id, m.desenho_id, m.numero_matricula, m.area_ha, m.area_sigef_ha, m.denominacao, m.georreferenciamento,
                   m.cri_comarca, m.cri_circunscricao, m.livro_registro, m.folha_registro, m.itr, m.valor_itr
            FROM matriculas m
            WHERE m.propriedade_id = ?
              AND (m.id = ? OR m.matricula_origem_desenho_id = ?)
            ORDER BY m.id ASC
            """,
            params=(prop_id, mat_desenho_id, mat_desenho_id),
            fetch_all=True
        )
    matriculas_grupo = [dict(r) for r in rows_grupo] if rows_grupo else [mat_data]
    if not any(m["id"] == mat_data["id"] for m in matriculas_grupo):
        matriculas_grupo.insert(0, mat_data)

    is_unificada = len(matriculas_grupo) > 1
    comarca = str(mat_data.get("cri_comarca") or prop_data.get("municipio") or "").upper()

    nums_mats = [(str(m["numero_matricula"]).strip() if m.get("numero_matricula") and str(m["numero_matricula"]).strip() else "_____") for m in matriculas_grupo]
    if not is_unificada:
        numeros_matricula_str = nums_mats[0] if nums_mats and nums_mats[0] != "_____" else str(mat_data.get("numero_matricula") or "SEM MATRÍCULA")
        rotulo_matricula = "Matrícula nº"
    elif len(nums_mats) == 2:
        numeros_matricula_str = f"{nums_mats[0]} e {nums_mats[1]}"
        rotulo_matricula = "Matrículas nºs"
    else:
        numeros_matricula_str = ", ".join(nums_mats[:-1]) + f" e {nums_mats[-1]}"
        rotulo_matricula = "Matrículas nºs"

    denoms_raw = [str(m["denominacao"]).strip() for m in matriculas_grupo if m.get("denominacao") and str(m["denominacao"]).strip()]
    denoms = list(dict.fromkeys(denoms_raw))
    if len(denoms) == 1:
        denominacoes_str = denoms[0]
    elif len(denoms) == 2:
        denominacoes_str = f"{denoms[0]} e {denoms[1]}"
    elif len(denoms) > 2:
        denominacoes_str = ", ".join(denoms[:-1]) + f" e {denoms[-1]}"
    else:
        denominacoes_str = mat_data.get("denominacao") or prop_data.get("nome_propriedade")

    area_total_acumulada = sum((float(m["area_ha"]) if m.get("area_ha") is not None else 0.0) for m in matriculas_grupo)
    if area_total_acumulada <= 0 and mat_data.get("area_ha"):
        area_total_acumulada = float(mat_data["area_ha"])
    area_total_str = formatar_numero_br(area_total_acumulada, 4)

    # Flags para cláusula de unificação da anuência
    # (Desativados conforme solicitado; altere para True se desejar reativar no futuro)
    INCLUIR_DENOMINACOES_LOTES_UNIFICADOS = False
    INCLUIR_AREA_TOTAL_UNIFICADA = False

    texto_denominacoes = f" (compreendendo os imóveis denominados <em>{esc(denominacoes_str)}</em>)" if (INCLUIR_DENOMINACOES_LOTES_UNIFICADOS and denominacoes_str) else ""
    texto_area_total = f", totalizando a área registrada conjunta de <strong>{area_total_str} ha</strong>" if INCLUIR_AREA_TOTAL_UNIFICADA else ""

    if is_unificada:
        clausula_unificacao_html = f"""
        <div class="mt-2 p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-justify text-[11px] leading-snug text-slate-700 break-inside-avoid">
            <p><strong>Parágrafo Único – Da Unificação Territorial:</strong> A divisa comum descrita neste termo integra o perímetro único resultante da unificação das <strong>{esc(rotulo_matricula)} {esc(numeros_matricula_str)}</strong>{texto_denominacoes}{texto_area_total}, reconhecendo as partes a continuidade territorial da gleba e a exatidão dos vértices perimétricos perante o imóvel confrontante.</p>
        </div>
        """
    else:
        clausula_unificacao_html = ""

    # 4. Proprietários
    owners = obter_proprietarios(prop_id)

    return {
        "lev": lev_data,
        "prop": prop_data,
        "mat": mat_data,
        "desenho": desenho_data,
        "owners": owners,
        "grupo_matriculas": matriculas_grupo,
        "desenho_id": desenho_id,
        "matricula_desenho_id": mat_desenho_id,
        "is_unificada": is_unificada,
        "numeros_matricula_str": numeros_matricula_str,
        "rotulo_matricula": rotulo_matricula,
        "denominacoes_str": denominacoes_str,
        "area_total_ha": area_total_acumulada,
        "area_total_str": area_total_str,
        "clausula_unificacao_html": Html(clausula_unificacao_html)
    }


def obter_dados_matricula_sem_levantamento(matricula_id: int) -> dict:
    """Mesmo formato mínimo de `obter_dados_comuns` (prop, mat, owners), sem exigir levantamento técnico."""
    row_mat = execute_query("SELECT * FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
    if not row_mat:
        raise NaoEncontrado(f"Matrícula ID {matricula_id} não encontrada.")
    mat_data = dict(row_mat)
    prop_id = mat_data["propriedade_id"]
    row_prop = execute_query(
        "SELECT id, nome_propriedade, municipio, uf, codigo_car, codigo_ccir FROM propriedades WHERE id = ?",
        params=(prop_id,), fetch_one=True
    )
    if not row_prop:
        raise NaoEncontrado(f"Propriedade ID {prop_id} não encontrada.")
    return {"prop": dict(row_prop), "mat": mat_data, "owners": obter_proprietarios(prop_id)}


def resolver_desenho_da_matricula(matricula_id: int) -> int | None:
    """Retorna o `desenho_id` da matrícula (entidade `desenhos`)."""
    row = execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
    return int(row["desenho_id"]) if row and row["desenho_id"] is not None else None


def resolver_matricula_desenho(matricula_id: int) -> int:
    """Compatibilidade: retorna `desenho_id` se existir ou resolve pela origem legada."""
    row = execute_query("SELECT desenho_id, matricula_origem_desenho_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
    if row and row["desenho_id"] is not None:
        return int(row["desenho_id"])
    return row["matricula_origem_desenho_id"] if row and row["matricula_origem_desenho_id"] else matricula_id


# Regra do cartório: documentos usam SOMENTE os pontos/divisas do arquivo homologado (planilha SIGEF
# validada e lançada no sistema, origem_homologada = 1), nunca os pontos brutos de campo do levantamento.
_SQL_SEGMENTOS_DETALHADOS = """
    SELECT s.id AS seg_id, s.confrontante_id, s.ponto_inicio_id, s.ponto_fim_id, s.tipo_limite_sigef, s.metodo_posicionamento_sigef,
           pi.nome_vertice as ini_nome, COALESCE(pi.lat_corrigido, pi.lat) as ini_lat, COALESCE(pi.lon_corrigido, pi.lon) as ini_lon,
           COALESCE(pi.alt_corrigido, pi.alt) as ini_alt,
           pi.ordem_caminhamento as ini_ordem,
           pf.nome_vertice as fim_nome, COALESCE(pf.lat_corrigido, pf.lat) as fim_lat, COALESCE(pf.lon_corrigido, pf.lon) as fim_lon,
           COALESCE(pf.alt_corrigido, pf.alt) as fim_alt
    FROM segmentos s
    JOIN pontos pi ON s.ponto_inicio_id = pi.id
    JOIN pontos pf ON s.ponto_fim_id = pf.id
    WHERE {filtro_segs} AND s.confrontante_id IN ({marcas_confs})
      AND (s.origem_homologada = 1 OR (pi.origem_homologada = 1 AND pf.origem_homologada = 1))
    ORDER BY s.id ASC
"""


def _ordenar_segmentos(segs: list[dict]) -> list[dict]:
    segs.sort(key=lambda x: x["ini_ordem"] if x["ini_ordem"] is not None else 0)
    return segs


def obter_segmentos_detalhados_lote(
    matricula_desenho_id: int,
    confrontantes_ids: list[int],
    matricula_extra_id: int | None = None,
    desenho_id: int | None = None,
) -> dict[int, list[dict]]:
    """Segmentos de vários confrontantes em UMA consulta (coordenadas corrigidas quando existem).
    Usa `desenho_id` (resolvido da matrícula quando não passado diretamente)."""
    ids = list(confrontantes_ids)
    resultado: dict[int, list[dict]] = {cid: [] for cid in ids}
    if not ids:
        return resultado
    des_id = desenho_id
    if des_id is None:
        ref_mat = matricula_extra_id or matricula_desenho_id
        if ref_mat:
            des_id = resolver_desenho_da_matricula(int(ref_mat))
            if des_id is None and matricula_desenho_id:
                row_d = execute_query("SELECT id FROM desenhos WHERE id = ?", params=(matricula_desenho_id,), fetch_one=True)
                if row_d:
                    des_id = int(row_d["id"])
    marcas_confs = ",".join("?" * len(ids))
    if des_id is not None:
        sql = _SQL_SEGMENTOS_DETALHADOS.format(filtro_segs="s.desenho_id = ?", marcas_confs=marcas_confs)
        rows = execute_query(sql, params=tuple([des_id] + ids), fetch_all=True)
    else:
        mats = [matricula_desenho_id]
        if matricula_extra_id and matricula_extra_id not in mats:
            mats.append(matricula_extra_id)
        marcas_mats = ",".join("?" * len(mats))
        sql = _SQL_SEGMENTOS_DETALHADOS.format(filtro_segs=f"s.matricula_id IN ({marcas_mats})", marcas_confs=marcas_confs)
        rows = execute_query(sql, params=tuple(mats + ids), fetch_all=True)
    for r in rows:
        resultado[r["confrontante_id"]].append(dict(r))
    for cid in ids:
        _ordenar_segmentos(resultado[cid])
    return resultado


def obter_segmentos_detalhados_confrontante(matricula_id: int, confrontante_id: int) -> list[dict]:
    """Busca e retorna os segmentos de confrontação ordenados com dados topográficos e geométricos completos"""
    des_id = resolver_desenho_da_matricula(matricula_id)
    target_mat_id = resolver_matricula_desenho(matricula_id)
    return obter_segmentos_detalhados_lote(target_mat_id, [confrontante_id], matricula_extra_id=matricula_id, desenho_id=des_id)[confrontante_id]


def _fmt_coord(valor) -> str:
    return formatar_coord_gms(valor)


def gerar_tabela_divisas_html(matricula_id: int, confrontante_id: int, segmentos: list[dict] | None = None) -> str:
    """Gera uma `<ui-tabela modo="documento">` com os dados de caminhamento técnico da divisa lindeira.
    `segmentos` permite reaproveitar a consulta já feita (lote); `matricula_id` deve ser a do desenho."""
    if segmentos is None:
        segmentos = obter_segmentos_detalhados_confrontante(matricula_id, confrontante_id)
    if not segmentos:
        return '<p class="text-xs text-red-500 italic">Nenhum segmento de divisa mapeado para este confrontante.</p>'

    colunas = [
        {"id": "de", "rotulo": "De", "quebrarLinha": False},
        {"id": "para", "rotulo": "Para", "quebrarLinha": False},
        {"id": "azimute", "rotulo": "Azimute", "alinhamento": "direita", "quebrarLinha": False},
        {"id": "distancia", "rotulo": "Distância", "alinhamento": "direita", "quebrarLinha": False},
        {"id": "lat", "rotulo": "Lat. Inicial", "alinhamento": "direita", "quebrarLinha": False},
        {"id": "lon", "rotulo": "Lon. Inicial", "alinhamento": "direita", "quebrarLinha": False},
    ]

    dados = []
    dist_total = 0.0
    tem_dist = False
    for s in segmentos:
        lat_f = _fmt_coord(s["ini_lat"])
        lon_f = _fmt_coord(s["ini_lon"])

        # Calcular Azimute e Distância (padrão SIGEF: SGL com altitude)
        if None in (s["ini_lat"], s["ini_lon"], s["fim_lat"], s["fim_lon"]):
            azimute_f, dist_f = "-", "-"
        else:
            azimute_f, dist_f = calcular_azimute_e_distancia(
                s["ini_lat"], s["ini_lon"], s["fim_lat"], s["fim_lon"],
                s.get("ini_alt"), s.get("fim_alt"),
            )
            dist_seg = calcular_distancia_sgl(
                s["ini_lat"], s["ini_lon"], s["fim_lat"], s["fim_lon"],
                s.get("ini_alt"), s.get("fim_alt"),
            )
            dist_total += dist_seg
            tem_dist = True

        dados.append({
            "de": s["ini_nome"],
            "para": s["fim_nome"],
            "azimute": azimute_f,
            "distancia": dist_f,
            "lat": lat_f,
            "lon": lon_f,
        })

    ultimo = segmentos[-1]
    rodape = [{
        "de": "Vértice Final",
        "para": ultimo["fim_nome"],
        "azimute": f"{len(segmentos)} trecho(s)",
        "distancia": f"{dist_total:.2f}".replace(".", ",") + " m" if tem_dist else "",
        "lat": _fmt_coord(ultimo.get("fim_lat")),
        "lon": _fmt_coord(ultimo.get("fim_lon")),
    }]

    return renderizar_tabela_documento(colunas, dados, rodape=rodape, classe_wrapper="my-1.5 w-full")
