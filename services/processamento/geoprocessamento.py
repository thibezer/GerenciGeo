from services.geodesia.poligono import ordenar_perimetro_horario_extremo_norte
from services.geodesia.projecoes import (
    calcular_zona_utm_segura,
    ecef_to_geodesic,
    geodesic_to_ecef,
    latlon_to_utm22s,
)
from services.geodesia.translacao import (
    calcular_delta_ecef_base,
    reverter_coordenada_bruta,
    transladar_rover_ecef,
)
from services.processamento.topologia_segmentos import (
    CAMPOS_HERDADOS,
    COLUNAS_SELECT_SEGMENTOS,
    montar_info_segmentos,
    segmentos_antigos_para_dicts,
)

def reordenar_perimetro_matricula(levantamento_id: int, matricula_id: int) -> dict:
    """
    Algoritmo rigoroso para reordenação de poligonal topológica perimetral (Norma INCRA / SIGEF).
    1. Identifica o ponto extremo norte (maior latitude, desempate maior longitude).
    2. Projetará em UTM para calcular a orientação via Shoelace (Área com sinal).
    3. Reverte para sentido horário se necessário.
    4. Rotaciona ciclicamente a lista para iniciar no ponto extremo norte.
    5. Recria os segmentos com fechamento estrito em transação isolada de banco de dados.
    """
    import logging
    from database.connection import DatabaseManager, execute_query

    logger = logging.getLogger(__name__)
    try:
        desenho_id = None
        if matricula_id is not None and matricula_id != 0:
            from services.gestores.desenho_manager import garantir_desenho_da_matricula
            desenho_id = garantir_desenho_da_matricula(int(matricula_id))

        colunas_pontos = """
            id, nome_vertice, tipo_ponto,
            CASE
                WHEN lat_corrigido IS NOT NULL AND lat_corrigido != 0
                 AND lon_corrigido IS NOT NULL AND lon_corrigido != 0
                THEN lat_corrigido ELSE lat
            END AS lat,
            CASE
                WHEN lat_corrigido IS NOT NULL AND lat_corrigido != 0
                 AND lon_corrigido IS NOT NULL AND lon_corrigido != 0
                THEN lon_corrigido ELSE lon
            END AS lon,
            COALESCE(alt_corrigido, alt) AS alt,
            ordem_caminhamento, sigma_n
        """

        # 1. Recupera todos os pontos cadastrados para o desenho da matrícula (ou avulsos)
        if desenho_id is None:
            query_pontos = f"""
                SELECT {colunas_pontos}
                FROM pontos
                WHERE levantamento_id = ? AND desenho_id IS NULL AND matricula_id IS NULL AND tipo_ponto != 'B' AND (ignorar_poligono IS NULL OR ignorar_poligono = 0)
                ORDER BY CASE WHEN ordem_caminhamento IS NULL OR ordem_caminhamento = 0 THEN 999999 ELSE ordem_caminhamento END ASC, id ASC
            """
            params_query = (levantamento_id,)
            msg_erro = "O levantamento precisa de pelo menos 3 pontos avulsos com coordenadas para ordenar."
        else:
            query_pontos = f"""
                SELECT {colunas_pontos}
                FROM pontos
                WHERE levantamento_id = ? AND desenho_id = ? AND tipo_ponto != 'B' AND (ignorar_poligono IS NULL OR ignorar_poligono = 0)
                ORDER BY CASE WHEN ordem_caminhamento IS NULL OR ordem_caminhamento = 0 THEN 999999 ELSE ordem_caminhamento END ASC, id ASC
            """
            params_query = (levantamento_id, desenho_id)
            msg_erro = "A matrícula precisa de pelo menos 3 pontos com coordenadas para ordenar a poligonal."

        rows = execute_query(query_pontos, params=params_query, fetch_all=True)
        pontos = [dict(r) for r in (rows or [])]

        # 2. Ordenação geométrica pura (extremo norte + sentido horário via Shoelace)
        res_ord = ordenar_perimetro_horario_extremo_norte(pontos)
        if not res_ord["sucesso"]:
            if desenho_id is not None:
                try:
                    with DatabaseManager() as conn_clean:
                        cursor_clean = conn_clean.cursor()
                        cursor_clean.execute("DELETE FROM segmentos WHERE levantamento_id = ? AND desenho_id = ?", (levantamento_id, desenho_id))
                        conn_clean.commit()
                except Exception as ex_clean:
                    logger.warning(f"Falha ao limpar segmentos para matrícula {matricula_id} com menos de 3 pontos: {ex_clean}")
            return {
                "sucesso": False,
                "erro": msg_erro
            }

        pontos_ordenados = res_ord["pontos_ordenados"]
        n = res_ord["total_vertices"]
        orientacao_original = res_ord["orientacao_original"]
        ponto_inicial_nome = res_ord["ponto_inicial"]
        logger.info(
            f"[TOPOLOGIA] Ponto mais ao norte: {ponto_inicial_nome}. "
            f"Área com sinal: {res_ord['area_sinalizada_m2']:.3f} m². Orientação original: {orientacao_original}"
        )
        
        # 7. Persistência em Transação de Banco de Dados Protegida
        try:
            with DatabaseManager() as conn:
                cursor = conn.cursor()
                
                try:
                
                    # A. Atualiza a nova ordem de caminhamento nos vértices
                    query_update_pt = "UPDATE pontos SET ordem_caminhamento = ? WHERE id = ?"
                    for nova_ordem, pt in enumerate(pontos_ordenados, start=1):
                        cursor.execute(query_update_pt, (nova_ordem, pt["id"]))

                    if desenho_id is not None:
                        # B. Obtém metadados dos segmentos anteriores (confrontante, limite, anuência) para preservá-los
                        cursor.execute(
                            f"SELECT {COLUNAS_SELECT_SEGMENTOS} FROM segmentos WHERE levantamento_id = ? AND desenho_id = ?",
                            (levantamento_id, desenho_id)
                        )
                        segmentos_antigos = segmentos_antigos_para_dicts(cursor.fetchall())

                        # C. Remove todos os segmentos anteriores do desenho
                        cursor.execute("DELETE FROM segmentos WHERE levantamento_id = ? AND desenho_id = ?", (levantamento_id, desenho_id))
                    
                        # D. Reconstroi a cadeia de segmentos herdando os metadados dos antigos
                        primeiro_pt = pontos_ordenados[0]
                        metodo_padrao = "PG1" if (primeiro_pt.get("sigma_n") or 0.0) > 0.0 else "MC1"

                        query_insert_seg = f"""
                            INSERT INTO segmentos (
                                levantamento_id, matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id,
                                {", ".join(CAMPOS_HERDADOS)}
                            ) VALUES (?, ?, ?, ?, ?, {", ".join("?" for _ in CAMPOS_HERDADOS)})
                        """

                        segmentos_criados = 0
                        for pt_ini_id, pt_fim_id, info in montar_info_segmentos(segmentos_antigos, [pt["id"] for pt in pontos_ordenados], metodo_padrao):
                            cursor.execute(query_insert_seg, (
                                levantamento_id, matricula_id, desenho_id, pt_ini_id, pt_fim_id,
                                *(info[campo] for campo in CAMPOS_HERDADOS)
                            ))
                            segmentos_criados += 1

                        conn.commit()
                        logger.info(f"[TOPOLOGIA] Perímetro ordenado com sucesso. {segmentos_criados} segmentos gravados.")
                    else:
                        conn.commit()
                        logger.info("[TOPOLOGIA] Pontos avulsos do levantamento ordenados com sucesso no banco.")
                except Exception as e:
                    conn.rollback()
                    raise e
                
            return {
                "sucesso": True,
                "total_vertices": n,
                "orientacao_original": orientacao_original,
                "ponto_inicial": ponto_inicial_nome,
                "mensagem": "Poligonal reordenada com sucesso para sentido horário iniciando no extremo norte."
            }
            
        except Exception as e_db:
            logger.error(f"[TOPOLOGIA] Falha no commit de reordenação: {e_db}")
            raise e_db
            
    except Exception as e:
        logger.error(f"[TOPOLOGIA] Falha crítica no algoritmo de reordenação perimetral: {e}")
        return {
            "sucesso": False,
            "erro": str(e)
        }

def corrigir_rovers_em_bloco(levantamento_id: int, base_id: int) -> int:
    """
    Propaga a correção da Base (base_id) para todos os rovers vinculados (ponto_base_id = base_id)
    utilizando translação rigorosa tridimensional no espaço geocêntrico cartesiano ECEF 
    para eliminar distorções de projeção e depois converte as coordenadas de volta 
    para geodésicas (Lat/Lon) no elipsoide GRS80 (SIRGAS 2000) para gravação.
    """
    import logging
    from database.connection import execute_query, DatabaseManager
    from services.processamento.historico_campo import HistoricoCampoLogger

    logger = logging.getLogger(__name__)
    
    # 1. Recupera as informações da Base
    row_base = execute_query(
        "SELECT id, nome_vertice, lat, lon, alt, e_original, n_original, alt_original, sigma_n, sigma_e, sigma_z, status_ponto, arquivo_origem, n_corrigido, e_corrigido, alt_corrigido FROM pontos WHERE id = ? AND levantamento_id = ?",
        params=(base_id, levantamento_id),
        fetch_one=True
    )
    if not row_base:
        logger.warning(f"[GEOPROCESSAMENTO] Base com ID {base_id} não encontrada no levantamento {levantamento_id}.")
        return 0
        
    base = dict(row_base)
    if (not base["lat"] or base["lat"] == 0.0) and not (base.get("n_corrigido") and base.get("e_corrigido")):
        logger.info(f"[GEOPROCESSAMENTO] A base {base['nome_vertice']} não possui coordenadas corrigidas. Translação adiada.")
        return 0
        
    if not base["e_original"] or not base["n_original"]:
        logger.warning(f"[GEOPROCESSAMENTO] A base {base['nome_vertice']} não possui coordenadas originais UTM de campo para referenciar a translação.")
        return 0
        
    try:
        # A. Determina o fuso com base na longitude da base
        longitude_base = base.get("lon")
        zona_utm = calcular_zona_utm_segura(longitude_base)

        base_alt_orig = base["alt_original"] if base["alt_original"] is not None else 0.0
        base_alt_corr = float(base.get("alt_corrigido") or base.get("alt") or base_alt_orig)

        delta_x, delta_y, delta_z = calcular_delta_ecef_base(
            e_orig=base["e_original"],
            n_orig=base["n_original"],
            alt_orig=base_alt_orig,
            lat_corr=base.get("lat"),
            lon_corr=base.get("lon"),
            alt_corr=base_alt_corr,
            zona_utm=zona_utm,
            e_corr=base.get("e_corrigido"),
            n_corr=base.get("n_corrigido"),
        )

        logger.info(f"[GEOPROCESSAMENTO] Vetor Delta ECEF 3D para Base {base['nome_vertice']}: dX={delta_x:.4f}m, dY={delta_y:.4f}m, dZ={delta_z:.4f}m")
    except Exception as e_trans:
        logger.error(f"[GEOPROCESSAMENTO] Falha ao calcular vetor Delta ECEF para Base {base['nome_vertice']}: {e_trans}")
        return 0
        
    # 3. Recupera todos os rovers ativos vinculados a essa Base ou do mesmo arquivo_origem
    if base.get("arquivo_origem"):
        query_rovers = """
            SELECT id, nome_vertice, e_original, n_original, alt_original, sigma_n, sigma_e, sigma_z 
            FROM pontos 
            WHERE levantamento_id = ? 
              AND (ponto_base_id = ? OR (ponto_base_id IS NULL AND arquivo_origem = ? AND id != ?))
              AND (ponto_vizinho IS NULL OR ponto_vizinho = 0)
              AND tipo_ponto != 'B'
        """
        rows_rovers = execute_query(query_rovers, params=(levantamento_id, base_id, base["arquivo_origem"], base_id), fetch_all=True)
    else:
        query_rovers = """
            SELECT id, nome_vertice, e_original, n_original, alt_original, sigma_n, sigma_e, sigma_z 
            FROM pontos 
            WHERE levantamento_id = ? AND ponto_base_id = ? AND (ponto_vizinho IS NULL OR ponto_vizinho = 0)
              AND tipo_ponto != 'B'
        """
        rows_rovers = execute_query(query_rovers, params=(levantamento_id, base_id), fetch_all=True)
    if not rows_rovers:
        logger.info(f"[GEOPROCESSAMENTO] Nenhum rover vinculado para a Base {base['nome_vertice']}.")
        return 0
        
    rovers = [dict(r) for r in rows_rovers]
    
    # 4. Transla e atualiza em transação atômica
    total_corrigidos = 0
    detalhamento_logs = []
    
    try:
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            
            for r in rovers:
                if not r["e_original"] or not r["n_original"]:
                    continue
                    
                try:
                    e_orig = float(r["e_original"])
                    n_orig = float(r["n_original"])
                    alt_orig = float(r["alt_original"]) if r.get("alt_original") is not None else 0.0

                    res_rover = transladar_rover_ecef(
                        e_orig=e_orig,
                        n_orig=n_orig,
                        alt_orig=alt_orig,
                        delta_ecef=(delta_x, delta_y, delta_z),
                        zona_utm=zona_utm,
                    )
                    lat_corr = res_rover["lat"]
                    lon_corr = res_rover["lon"]
                    alt_corr = res_rover["alt"]

                    # G. Atualiza no banco (coordenadas geodésicas, canônicas UTM, deltas e vínculo com a base;
                    # sigmas originais em sigma_n/sigma_e/sigma_z são preservados pois a base é absoluta)
                    cursor.execute(
                        """
                        UPDATE pontos 
                        SET lat = ?, lon = ?, alt = ?, 
                            lat_corrigido = ?, lon_corrigido = ?, alt_corrigido = ?,
                            n_corrigido = ?, e_corrigido = ?,
                            delta_n = ?, delta_e = ?, delta_h = ?, delta_3d = ?,
                            status_ponto = 'CORRIGIDO',
                            ponto_base_id = ?
                        WHERE id = ? AND levantamento_id = ?
                        """,
                        (lat_corr, lon_corr, alt_corr,
                         lat_corr, lon_corr, alt_corr,
                         res_rover["n_corrigido"], res_rover["e_corrigido"],
                         res_rover["delta_n"], res_rover["delta_e"], res_rover["delta_h"], res_rover["delta_3d"],
                         base_id, r["id"], levantamento_id)
                    )
                    total_corrigidos += 1
                    detalhamento_logs.append({
                        "id": r["id"],
                        "nome": r["nome_vertice"],
                        "original": {"E": e_orig, "N": n_orig, "H": alt_orig},
                        "corrigido": {"lat": lat_corr, "lon": lon_corr, "H": alt_corr}
                    })
                except (ValueError, TypeError) as e_pt:
                    logger.warning(f"[GEOPROCESSAMENTO] Ponto rover #{r.get('id')} ({r.get('nome_vertice')}) ignorado na translação em bloco devido a dados numéricos inválidos: {e_pt}")
                    continue
                    
            conn.commit()
            
        if total_corrigidos > 0:
            desc_auditoria = f"Translação rigorosa ECEF 3D em lote aplicada com sucesso para {total_corrigidos} rovers vinculados à Base {base['nome_vertice']}."
            HistoricoCampoLogger.registrar_evento(
                levantamento_id=levantamento_id,
                tipo_evento="CORRECAO_TRANSLACAO",
                descricao=desc_auditoria,
                dados_detalhados={
                    "base_id": base_id,
                    "base_nome": base["nome_vertice"],
                    "vetor_delta_utm": {"dX": delta_x, "dY": delta_y, "dZ": delta_z},
                    "rovers_corrigidos": detalhamento_logs
                }
            )
            
        logger.info(f"[GEOPROCESSAMENTO] Translação em bloco concluída. {total_corrigidos} rovers corrigidos com base no de {base['nome_vertice']}.")
    except Exception as e_db:
        logger.error(f"[GEOPROCESSAMENTO] Falha crítica ao persistir rovers corrigidos no banco: {e_db}")
        return 0
        
    return total_corrigidos


def reverter_rovers_para_bruto(levantamento_id: int, base_id: int) -> int:
    """
    Localiza todos os rovers órfãos vinculados à base (base_id) que foi excluída ou desassociada,
    e os reverte com segurança para o estado 'BRUTO', recalculando suas coordenadas lat/lon geodésicas
    cruas diretamente de suas coordenadas originais de campo (sem delta de translação).
    """
    import logging
    from database.connection import execute_query, DatabaseManager
    from services.processamento.historico_campo import HistoricoCampoLogger

    logger = logging.getLogger(__name__)
    logger.info(f"[REVERSAO_ORFÃOS] Iniciando reversão para bruto de rovers órfãos da base ID={base_id}")

    # 1. Recupera todos os rovers vinculados a essa base
    query_rovers = """
        SELECT id, nome_vertice, e_original, n_original, alt_original, sigma_n, sigma_e, sigma_z, tipo_ponto
        FROM pontos
        WHERE levantamento_id = ? AND ponto_base_id = ?
    """
    rows_rovers = execute_query(query_rovers, params=(levantamento_id, base_id), fetch_all=True)
    rovers = [dict(r) for r in rows_rovers]

    if not rovers:
        logger.info(f"[REVERSAO_ORFÃOS] Nenhum rover órfão localizado para a base ID={base_id}")
        return 0

    total_revertidos = 0
    detalhamento_logs = []

    try:
        # Tenta calcular a zona UTM correta com base na longitude da base original que está sendo desvinculada (Item 1)
        zona_utm = 22
        try:
            query_base_coords = "SELECT lon FROM pontos WHERE id = ? AND lon IS NOT NULL AND lon != 0.0"
            row_base = execute_query(query_base_coords, params=(base_id,), fetch_one=True)
            if row_base:
                zona_utm = calcular_zona_utm_segura(row_base["lon"])
                logger.info(f"[REVERSAO_ORFÃOS] Fuso UTM recuperado da base original: Zona {zona_utm}S (EPSG:319{60 + zona_utm})")
            else:
                query_any_p = "SELECT lon FROM pontos WHERE levantamento_id = ? AND lon IS NOT NULL AND lon != 0.0 LIMIT 1"
                row_any = execute_query(query_any_p, params=(levantamento_id,), fetch_one=True)
                if row_any:
                    zona_utm = calcular_zona_utm_segura(row_any["lon"])
                    logger.info(f"[REVERSAO_ORFÃOS] Fuso UTM inferido de outro ponto: Zona {zona_utm}S (EPSG:319{60 + zona_utm})")
        except Exception as e_fuso_orf:
            logger.warning(f"[REVERSAO_ORFÃOS] Falha ao recuperar fuso dinâmico para órfãos: {e_fuso_orf}")

        with DatabaseManager() as conn:
            cursor = conn.cursor()

            for r in rovers:
                if not r["e_original"] or not r["n_original"]:
                    continue

                # Retroprojeta de volta sem aplicar nenhum delta
                lat_bruta, lon_bruta, alt_bruta = reverter_coordenada_bruta(
                    r["e_original"], r["n_original"], r["alt_original"], zona_utm=zona_utm
                )

                # Coordenadas originais, desvios originais
                sig_lat = r["sigma_n"] or 0.0
                sig_lon = r["sigma_e"] or 0.0
                sig_alt = r["sigma_z"] or 0.0

                # Reverte rover. Se o tipo_ponto atual for 'B' (base orfã), reverte para 'P'
                novo_tipo = r["tipo_ponto"]
                if novo_tipo == 'B':
                    import re
                    nome_upper = r["nome_vertice"].strip().upper()
                    match_completo = re.search(r"\b([A-Z]{3,4})-(M|P|V)-(\d+)\b", nome_upper)
                    match_simples = re.search(r"\b(M|P|V)-(\d+)\b", nome_upper)
                    
                    if match_completo:
                        novo_tipo = match_completo.group(2)
                    elif match_simples:
                        novo_tipo = match_simples.group(1)
                    elif nome_upper.startswith("M"):
                        novo_tipo = "M"
                    elif nome_upper.startswith("V"):
                        novo_tipo = "V"
                    else:
                        novo_tipo = "P"

                cursor.execute(
                    """
                    UPDATE pontos
                    SET lat = ?, lon = ?, alt = ?,
                        lat_corrigido = NULL, lon_corrigido = NULL, alt_corrigido = NULL,
                        status_ponto = 'BRUTO',
                        ponto_base_id = NULL, tipo_ponto = ?
                    WHERE id = ?
                    """,
                    (lat_bruta, lon_bruta, alt_bruta,
                     novo_tipo, r["id"])
                )
                total_revertidos += 1
                detalhamento_logs.append({
                    "id": r["id"],
                    "nome": r["nome_vertice"],
                    "tipo_anterior": r["tipo_ponto"],
                    "tipo_atual": novo_tipo,
                    "lat_bruta": lat_bruta,
                    "lon_bruta": lon_bruta
                })

            conn.commit()

        # Registrar no histórico de campo
        desc_auditoria = f"Reversão para BRUTO executada com sucesso. {total_revertidos} rovers órfãos da base ID={base_id} perderam o vínculo de correção."
        HistoricoCampoLogger.registrar_evento(
            levantamento_id=levantamento_id,
            tipo_evento="REVERSAO_ROVERS_ORFÃOS",
            descricao=desc_auditoria,
            dados_detalhados={
                "base_id": base_id,
                "total_revertidos": total_revertidos,
                "detalhes": detalhamento_logs
            }
        )

        logger.info(f"[REVERSAO_ORFÃOS] Reversão de {total_revertidos} pontos órfãos para BRUTO concluída.")
        return total_revertidos

    except Exception as e:
        logger.error(f"[REVERSAO_ORFÃOS] Erro ao reverter rovers para bruto: {e}")
        raise e