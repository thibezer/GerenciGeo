"""
scripts/cadastrar_matricula_ia.py — Utilitário de automação para cadastro e atualização
de propriedades e matrículas imobiliárias rurais via IA (OCR Multimodal de Certidões de Matrícula).

Invocado via linha de comando (CLI) passando JSON, arquivo ou via stdin:
    python scripts/cadastrar_matricula_ia.py --json '{...}' --pdf 'caminho/matricula.pdf'
"""

import os
import sys
import re
import json
import shutil
import logging
import argparse
from datetime import datetime
from typing import Dict, Any, Optional, List

# Adiciona raiz do projeto ao sys.path para garantir imports corretos
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from config import DB_PATH, EXPORT_BASE_FOLDER, MATRICULAS_INBOX_FOLDER
from database.connection import DatabaseManager, execute_query
from database.models import create_tables
from services.gestores.cliente_manager import limpar_documento, vincular_cliente_propriedade
from services.gestores.matricula_manager import (
    definir_caminho_documento_sigef,
    definir_caminhos_pdf,
    resolver_campos_matricula,
    COLUNAS_MATRICULA,
)
from services.processamento.pdf_limpeza import gerar_pdf_sem_marca
from services.gestores.historico_arquivos_service import (
    calcular_sha256_arquivo,
    registrar_arquivo_enviado,
    verificar_arquivo_enviado,
)

logger = logging.getLogger("cadastrar_matricula_ia")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def limpar_numero_matricula(num: Any) -> str:
    """Padroniza o número da matrícula preservando o formato oficial legível."""
    if not num:
        return ""
    s = str(num).strip()
    return s


def converter_area_para_hectares(dados: Dict[str, Any], uf: str = "PR") -> Optional[float]:
    """
    Calcula e normaliza a área em hectares a partir de diferentes unidades:
    - Se informado em hectares (ha), usa diretamente.
    - Se informado em metros quadrados (m²), converte dividindo por 10.000.
    - Se informado em alqueires, aplica o multiplicador regional:
      * Paulista (PR, SP, MS): 1 alqueire = 2,42 ha = 24.200 m²
      * Mineiro / Goiano / Norte: 1 alqueire = 4,84 ha = 48.400 m²
      * Baiano: 1 alqueire = 9,68 ha
    """
    if dados.get("area_ha") is not None and float(dados.get("area_ha")) > 0:
        return round(float(dados["area_ha"]), 4)

    if dados.get("area_m2") is not None and float(dados.get("area_m2")) > 0:
        return round(float(dados["area_m2"]) / 10000.0, 4)

    area_alq = dados.get("area_alqueires")
    if area_alq is not None and float(area_alq) > 0:
        tipo_alq = str(dados.get("tipo_alqueire") or "").lower()
        uf_upper = str(uf or "").upper()
        
        if "mineir" in tipo_alq or "goian" in tipo_alq or "norte" in tipo_alq:
            fator = 4.84
        elif "baian" in tipo_alq:
            fator = 9.68
        else:
            # Padrão Paraná / São Paulo / Sul
            fator = 2.42
            
        return round(float(area_alq) * fator, 4)

    return None


def anexar_arquivo_matricula(
    matricula_id: int,
    propriedade_id: int,
    caminho_pdf: str,
    num_matricula: str,
    nome_propriedade: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Arquiva o PDF original da matrícula, gera automaticamente a versão limpa (sem marca d'água),
    atualiza ambas as colunas no banco e registra o envio no histórico anti-repetição.
    """
    if not caminho_pdf or not os.path.exists(caminho_pdf):
        return None

    try:
        dest_dir = os.path.join(BASE_DIR, "uploads", "documentos_matriculas", str(matricula_id))
        os.makedirs(dest_dir, exist_ok=True)

        sha256_orig = calcular_sha256_arquivo(caminho_pdf)
        tam_orig = os.path.getsize(caminho_pdf)
        verificacao = verificar_arquivo_enviado(
            caminho=caminho_pdf,
            sha256=sha256_orig,
            nome_arquivo=os.path.basename(caminho_pdf),
            tamanho_bytes=tam_orig,
        )

        ext = os.path.splitext(caminho_pdf)[1].lower() or ".pdf"
        num_limpo = re.sub(r'[^0-9A-Za-z]', '_', str(num_matricula))
        nome_original = f"Matricula_{num_limpo}_Original{ext}"
        caminho_original = os.path.join(dest_dir, nome_original)

        shutil.copy2(caminho_pdf, caminho_original)

        caminho_sem_marca: Optional[str] = None
        res_limpeza: Optional[Dict[str, Any]] = None
        with open(caminho_original, "rb") as f_chk:
            cabecalho = f_chk.read(8)
        if ext == ".pdf" or cabecalho.lstrip().startswith(b"%PDF"):
            destino_limpo = os.path.join(dest_dir, f"Matricula_{num_limpo}_Sem_Marca.pdf")
            res_limpeza = gerar_pdf_sem_marca(caminho_original, destino_limpo)
            if res_limpeza.get("sucesso"):
                caminho_sem_marca = destino_limpo

        definir_caminhos_pdf(matricula_id, caminho_original, caminho_sem_marca)

        registro_hist = registrar_arquivo_enviado(
            nome_arquivo=os.path.basename(caminho_pdf),
            sha256=sha256_orig,
            tamanho_bytes=tam_orig,
            categoria="MATRICULA",
            tipo_documento="MATRICULA",
            entidade_tipo="matricula",
            entidade_id=matricula_id,
            entidade_nome=f"Matrícula {num_matricula} — {nome_propriedade or f'Propriedade #{propriedade_id}'}",
            origem_envio="IA_CHAT",
            caminho_origem=caminho_pdf,
            caminho_arquivado=caminho_original,
            resumo_extracao="Original + Sem marca d'água" if caminho_sem_marca else "Somente original",
        )

        return {
            "caminho_original": caminho_original,
            "caminho_limpo": caminho_sem_marca,
            "limpeza": res_limpeza,
            "ja_enviado_anteriormente": bool(verificacao.get("ja_enviado")),
            "correspondencias_anteriores": verificacao.get("correspondencias_hash") or [],
            "historico_id": registro_hist.get("id"),
        }
    except Exception as e:
        logger.error(f"Erro ao anexar PDF da matrícula {matricula_id}: {e}")
        return None


_SIGEF_DOC_CONFIG = {
    "memorial": {
        "sufixo": "Memorial_SIGEF",
        "tipo_hist": "MEMORIAL_SIGEF",
        "resumo": "Memorial Descritivo Oficial (SIGEF)",
    },
    "mapa": {
        "sufixo": "Mapa_SIGEF",
        "tipo_hist": "MAPA_SIGEF",
        "resumo": "Mapa / Planta Oficial (SIGEF)",
    },
}


def anexar_documento_sigef_matricula(
    matricula_id: int,
    propriedade_id: int,
    caminho_arquivo: str,
    tipo_doc: str,
    num_matricula: str,
    nome_propriedade: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Arquiva o Memorial Descritivo Oficial ou o Mapa/Planta Oficial do SIGEF na pasta da matrícula,
    atualiza a coluna correspondente no banco e registra no histórico anti-repetição.
    """
    chave = (tipo_doc or "").strip().lower()
    cfg = _SIGEF_DOC_CONFIG.get(chave)
    if not cfg or not caminho_arquivo or not os.path.exists(caminho_arquivo):
        return None

    try:
        dest_dir = os.path.join(BASE_DIR, "uploads", "documentos_matriculas", str(matricula_id))
        os.makedirs(dest_dir, exist_ok=True)

        sha256_orig = calcular_sha256_arquivo(caminho_arquivo)
        tam_orig = os.path.getsize(caminho_arquivo)
        verificacao = verificar_arquivo_enviado(
            caminho=caminho_arquivo,
            sha256=sha256_orig,
            nome_arquivo=os.path.basename(caminho_arquivo),
            tamanho_bytes=tam_orig,
        )

        ext = os.path.splitext(caminho_arquivo)[1].lower() or ".pdf"
        num_limpo = re.sub(r'[^0-9A-Za-z]', '_', str(num_matricula))
        nome_dest = f"Matricula_{num_limpo}_{cfg['sufixo']}{ext}"
        caminho_dest = os.path.join(dest_dir, nome_dest)

        shutil.copy2(caminho_arquivo, caminho_dest)
        definir_caminho_documento_sigef(matricula_id, chave, caminho_dest)

        registro_hist = registrar_arquivo_enviado(
            nome_arquivo=os.path.basename(caminho_arquivo),
            sha256=sha256_orig,
            tamanho_bytes=tam_orig,
            categoria="MATRICULA",
            tipo_documento=cfg["tipo_hist"],
            entidade_tipo="matricula",
            entidade_id=matricula_id,
            entidade_nome=f"Matrícula {num_matricula} — {nome_propriedade or f'Propriedade #{propriedade_id}'}",
            origem_envio="IA_CHAT",
            caminho_origem=caminho_arquivo,
            caminho_arquivado=caminho_dest,
            resumo_extracao=cfg["resumo"],
        )

        return {
            "caminho_salvo": caminho_dest,
            "ja_enviado_anteriormente": bool(verificacao.get("ja_enviado")),
            "correspondencias_anteriores": verificacao.get("correspondencias_hash") or [],
            "historico_id": registro_hist.get("id"),
        }
    except Exception as e:
        logger.error(f"Erro ao anexar {chave} SIGEF da matrícula {matricula_id}: {e}")
        return None


def listar_arquivos_entrada() -> Dict[str, Any]:
    """Garante a existência da pasta inbox de matrículas e lista arquivos pendentes com suas observações."""
    from services.gestores.triagem_matriculas_service import listar_triagem_entrada
    return listar_triagem_entrada(verificar_historico=False)


def _normalizar_texto_ou_json(valor: Any) -> Optional[str]:
    if valor is None:
        return None
    if isinstance(valor, (dict, list)):
        return json.dumps(valor, ensure_ascii=False)
    s = str(valor).strip()
    return s or None


def _remover_arquivo_entrada_se_aplicavel(caminho_origem: Optional[str], caminho_salvo: Optional[str]) -> bool:
    if (
        caminho_origem
        and caminho_salvo
        and os.path.exists(caminho_salvo)
        and os.path.exists(caminho_origem)
        and os.path.abspath(caminho_origem) != os.path.abspath(caminho_salvo)
    ):
        try:
            os.remove(caminho_origem)
            from services.gestores.triagem_matriculas_service import remover_metadata_arquivo
            remover_metadata_arquivo(os.path.basename(caminho_origem))
            return True
        except Exception as ex_rm:
            logger.warning(f"Não foi possível remover arquivo de entrada {caminho_origem}: {ex_rm}")
    return False


def processar_matricula_ia(
    dados_brutos: Dict[str, Any],
    caminho_pdf: Optional[str] = None,
    remover_origem: bool = False,
    caminho_memorial_sigef: Optional[str] = None,
    caminho_mapa_sigef: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Processa dados extraídos de certidão de matrícula e/ou documentos oficiais do SIGEF
    (Memorial Descritivo e Mapa/Planta) via IA, localizando ou criando a propriedade e
    a matrícula correspondentes, arquivando os documentos e associando os proprietários.
    """
    dados = dict(dados_brutos)
    num_matricula = limpar_numero_matricula(dados.get("numero_matricula") or dados.get("matricula"))
    uuid_sigef = _normalizar_texto_ou_json(
        dados.get("codigo_sigef") or dados.get("parcela_sigef") or dados.get("uuid_sigef")
    )
    if not num_matricula and dados.get("matricula_id"):
        row_mid = execute_query(
            "SELECT numero_matricula, propriedade_id FROM matriculas WHERE id = ?",
            params=(int(dados["matricula_id"]),),
            fetch_one=True,
        )
        if row_mid:
            num_matricula = limpar_numero_matricula(row_mid["numero_matricula"])
            if not dados.get("propriedade_id"):
                dados["propriedade_id"] = row_mid["propriedade_id"]

    if not num_matricula and (uuid_sigef or dados.get("georreferenciamento")):
        chave_sigef = uuid_sigef or str(dados.get("georreferenciamento")).strip()
        if len(chave_sigef) >= 8:
            row_sig = execute_query(
                "SELECT numero_matricula, propriedade_id FROM matriculas WHERE LOWER(TRIM(georreferenciamento)) = LOWER(?)",
                params=(chave_sigef,),
                fetch_one=True,
            )
            if row_sig:
                num_matricula = limpar_numero_matricula(row_sig["numero_matricula"])
                if not dados.get("propriedade_id"):
                    dados["propriedade_id"] = row_sig["propriedade_id"]

    if not num_matricula:
        return {"sucesso": False, "erro": "Número da matrícula não identificado."}

    municipio = (dados.get("municipio") or dados.get("cri_comarca") or dados.get("comarca") or "").strip()
    uf = (dados.get("uf") or "PR").strip().upper()[:2]
    if not municipio:
        municipio = "Não Informado"

    # CCIR / CAR / ITR
    codigo_ccir = dados.get("codigo_ccir") or dados.get("ccir")
    if codigo_ccir:
        codigo_ccir = str(codigo_ccir).strip()
    codigo_car = dados.get("codigo_car") or dados.get("car")
    if codigo_car:
        codigo_car = str(codigo_car).strip()
    codigo_itr = dados.get("codigo_itr") or dados.get("itr") or dados.get("nirf")
    if codigo_itr:
        codigo_itr = str(codigo_itr).strip()

    # Denominação do imóvel
    denominacao = dados.get("denominacao") or dados.get("nome_imovel") or dados.get("denominacao_gleba") or f"Matrícula {num_matricula}"
    nome_propriedade = dados.get("nome_propriedade") or denominacao

    # Cálculo da Área em Hectares
    area_ha = converter_area_para_hectares(dados, uf)

    # 1. Localização ou Criação da Propriedade
    propriedade_id = dados.get("propriedade_id")
    acao_propriedade = "EXISTENTE"

    if not propriedade_id:
        # Busca por CCIR se presente
        if codigo_ccir:
            ccir_limpo = re.sub(r'\D', '', codigo_ccir)
            if ccir_limpo:
                row_p = execute_query(
                    "SELECT id, nome_propriedade, municipio FROM propriedades WHERE REPLACE(REPLACE(REPLACE(codigo_ccir, '.', ''), '-', ''), '/', '') LIKE ?",
                    params=(f"%{ccir_limpo[:9]}%",),
                    fetch_one=True
                )
                if row_p:
                    propriedade_id = row_p["id"]

        # Busca por matrícula já existente com o mesmo número
        if not propriedade_id:
            num_busca = re.sub(r'\D', '', num_matricula)
            row_m = execute_query(
                """SELECT p.id FROM propriedades p 
                   JOIN matriculas m ON m.propriedade_id = p.id 
                   WHERE REPLACE(REPLACE(m.numero_matricula, '.', ''), '-', '') = ?""",
                params=(num_busca,),
                fetch_one=True
            )
            if row_m:
                propriedade_id = row_m["id"]

        # Se ainda não encontrada, busca pelo nome exato no mesmo município
        if not propriedade_id:
            row_nome = execute_query(
                "SELECT id FROM propriedades WHERE LOWER(nome_propriedade) = LOWER(?) AND LOWER(municipio) = LOWER(?)",
                params=(nome_propriedade, municipio),
                fetch_one=True
            )
            if row_nome:
                propriedade_id = row_nome["id"]

            if not propriedade_id:
                with DatabaseManager() as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO propriedades (nome_propriedade, codigo_car, codigo_ccir, municipio, uf)
                        VALUES (?, ?, ?, ?, ?)
                    """, (nome_propriedade, codigo_car, codigo_ccir, municipio, uf))
                    propriedade_id = cursor.lastrowid
                    conn.commit()
                acao_propriedade = "CRIADA"

    # Enriquece campos vazios da propriedade (mesmo quando propriedade_id já foi informado)
    cns_ri = _normalizar_texto_ou_json(dados.get("cns_ri"))
    oficio_ri = _normalizar_texto_ou_json(dados.get("oficio_ri"))
    if propriedade_id and acao_propriedade != "CRIADA":
        campos_up_p = []
        vals_up_p = []
        if codigo_ccir:
            campos_up_p.append("codigo_ccir = COALESCE(NULLIF(codigo_ccir, ''), ?)")
            vals_up_p.append(codigo_ccir)
        if codigo_car:
            campos_up_p.append("codigo_car = COALESCE(NULLIF(codigo_car, ''), ?)")
            vals_up_p.append(codigo_car)
        if cns_ri:
            campos_up_p.append("cns_ri = COALESCE(NULLIF(cns_ri, ''), ?)")
            vals_up_p.append(cns_ri)
        if oficio_ri:
            campos_up_p.append("oficio_ri = COALESCE(NULLIF(oficio_ri, ''), ?)")
            vals_up_p.append(oficio_ri)
        if campos_up_p:
            vals_up_p.append(propriedade_id)
            execute_query(f"UPDATE propriedades SET {', '.join(campos_up_p)} WHERE id = ?", params=tuple(vals_up_p), commit=True)
            acao_propriedade = "ATUALIZADA"

    # 2. Localização ou Criação da Matrícula
    matricula_id = None
    acao_matricula = "CRIADA"
    num_busca = re.sub(r'\D', '', num_matricula)
    
    row_mat = execute_query(
        "SELECT id, area_ha, caminho_arquivo_pdf FROM matriculas WHERE propriedade_id = ? AND REPLACE(REPLACE(numero_matricula, '.', ''), '-', '') = ?",
        params=(propriedade_id, num_busca),
        fetch_one=True
    )

    cri_comarca = dados.get("cri_comarca") or dados.get("comarca") or municipio
    cri_circ = dados.get("cri_circunscricao") or dados.get("cartorio") or f"Registro de Imóveis de {cri_comarca} - {uf}"
    livro = dados.get("livro_registro") or dados.get("livro") or "2"
    folha = dados.get("folha_registro") or dados.get("folha") or dados.get("ficha")
    memorial_georref = (
        dados.get("georreferenciamento")
        or dados.get("codigo_sigef")
        or dados.get("parcela_sigef")
        or dados.get("uuid_sigef")
        or dados.get("memorial_descritivo")
        or dados.get("divisas_confrontacoes")
    )
    area_sigef_raw = dados.get("area_sigef_ha")
    area_sigef_ha = float(area_sigef_raw) if area_sigef_raw not in (None, "") else None
    cnm = _normalizar_texto_ou_json(dados.get("cnm"))
    municipio_loc = _normalizar_texto_ou_json(dados.get("municipio_localizacao") or dados.get("municipio_imovel") or dados.get("municipio"))
    uf_loc = _normalizar_texto_ou_json(dados.get("uf_localizacao") or dados.get("uf_imovel") or uf)
    if uf_loc:
        uf_loc = uf_loc.upper()[:2]
    data_abertura = _normalizar_texto_ou_json(dados.get("data_abertura") or dados.get("data_registro"))
    data_emissao_certidao = _normalizar_texto_ou_json(dados.get("data_emissao_certidao") or dados.get("data_certidao"))
    tipo_certidao = _normalizar_texto_ou_json(dados.get("tipo_certidao"))
    onus_ativos = _normalizar_texto_ou_json(dados.get("onus_ativos") or dados.get("onus"))
    reserva_legal_raw = dados.get("reserva_legal_ha")
    reserva_legal_ha = float(reserva_legal_raw) if reserva_legal_raw not in (None, "") else None
    confrontantes_estruturados = _normalizar_texto_ou_json(dados.get("confrontantes_estruturados"))

    if row_mat:
        matricula_id = row_mat["id"]
        acao_matricula = "ATUALIZADA"
        
        # Atualiza a matrícula mantendo área registrada se existente
        sql_up_m = """
            UPDATE matriculas 
            SET
                cri_comarca = COALESCE(?, cri_comarca),
                cri_circunscricao = COALESCE(?, cri_circunscricao),
                livro_registro = COALESCE(?, livro_registro),
                folha_registro = COALESCE(?, folha_registro),
                ccir = COALESCE(?, ccir),
                itr = COALESCE(?, itr),
                denominacao = COALESCE(?, denominacao),
                georreferenciamento = COALESCE(?, georreferenciamento),
                area_ha = COALESCE(?, area_ha),
                area_sigef_ha = COALESCE(?, area_sigef_ha),
                cnm = COALESCE(?, cnm),
                municipio_localizacao = COALESCE(?, municipio_localizacao),
                uf_localizacao = COALESCE(?, uf_localizacao),
                data_abertura = COALESCE(?, data_abertura),
                data_emissao_certidao = COALESCE(?, data_emissao_certidao),
                tipo_certidao = COALESCE(?, tipo_certidao),
                onus_ativos = COALESCE(?, onus_ativos),
                reserva_legal_ha = COALESCE(?, reserva_legal_ha),
                confrontantes_estruturados = COALESCE(?, confrontantes_estruturados)
            WHERE id = ?
        """
        execute_query(sql_up_m, params=(
            cri_comarca, cri_circ, livro, folha, codigo_ccir, codigo_itr,
            denominacao, memorial_georref, area_ha, area_sigef_ha,
            cnm, municipio_loc, uf_loc, data_abertura, data_emissao_certidao,
            tipo_certidao, onus_ativos, reserva_legal_ha, confrontantes_estruturados,
            matricula_id
        ), commit=True)
    else:
        # Insere nova matrícula
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO matriculas (
                    propriedade_id, numero_matricula, cri_comarca, cri_circunscricao, livro_registro,
                    folha_registro, ccir, itr, denominacao, georreferenciamento, area_ha, area_sigef_ha,
                    cnm, municipio_localizacao, uf_localizacao, data_abertura, data_emissao_certidao,
                    tipo_certidao, onus_ativos, reserva_legal_ha, confrontantes_estruturados
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                propriedade_id, num_matricula, cri_comarca, cri_circ, livro,
                folha, codigo_ccir, codigo_itr, denominacao, memorial_georref, area_ha, area_sigef_ha,
                cnm, municipio_loc, uf_loc, data_abertura, data_emissao_certidao,
                tipo_certidao, onus_ativos, reserva_legal_ha, confrontantes_estruturados
            ))
            matricula_id = cursor.lastrowid
            conn.commit()

    # 3. Anexa o PDF da matrícula (original + versão sem marca d'água) se fornecido
    caminho_doc = caminho_pdf or dados.get("caminho_arquivo_pdf") or dados.get("arquivo_pdf")
    pdf_info = None
    pdf_salvo = None
    pdf_limpo_salvo = None
    arquivo_origem_removido = False
    if caminho_doc:
        pdf_info = anexar_arquivo_matricula(
            matricula_id,
            propriedade_id,
            caminho_doc,
            num_matricula,
            nome_propriedade=nome_propriedade,
        )
        if pdf_info:
            pdf_salvo = pdf_info.get("caminho_original")
            pdf_limpo_salvo = pdf_info.get("caminho_limpo")
            if remover_origem:
                arquivo_origem_removido = _remover_arquivo_entrada_se_aplicavel(caminho_doc, pdf_salvo)

    # 3b. Anexa Memorial Descritivo Oficial (SIGEF) e Mapa/Planta Oficial (SIGEF) se fornecidos
    caminho_mem = caminho_memorial_sigef or dados.get("caminho_arquivo_memorial_sigef") or dados.get("arquivo_memorial_sigef")
    memorial_sigef_info = None
    memorial_sigef_salvo = None
    if caminho_mem:
        memorial_sigef_info = anexar_documento_sigef_matricula(
            matricula_id,
            propriedade_id,
            caminho_mem,
            "memorial",
            num_matricula,
            nome_propriedade=nome_propriedade,
        )
        if memorial_sigef_info:
            memorial_sigef_salvo = memorial_sigef_info.get("caminho_salvo")
            if remover_origem:
                _remover_arquivo_entrada_se_aplicavel(caminho_mem, memorial_sigef_salvo)

    caminho_map = caminho_mapa_sigef or dados.get("caminho_arquivo_mapa_sigef") or dados.get("arquivo_mapa_sigef")
    mapa_sigef_info = None
    mapa_sigef_salvo = None
    if caminho_map:
        mapa_sigef_info = anexar_documento_sigef_matricula(
            matricula_id,
            propriedade_id,
            caminho_map,
            "mapa",
            num_matricula,
            nome_propriedade=nome_propriedade,
        )
        if mapa_sigef_info:
            mapa_sigef_salvo = mapa_sigef_info.get("caminho_salvo")
            if remover_origem:
                _remover_arquivo_entrada_se_aplicavel(caminho_map, mapa_sigef_salvo)

    # 4. Vínculo Inteligente com Proprietários (Clientes)
    proprietarios_input = dados.get("proprietarios") or []
    proprietarios_vinculados = []
    
    # Se só veio um proprietário isolado nas chaves
    if not proprietarios_input and (dados.get("proprietario_nome") or dados.get("proprietario_cpf")):
        proprietarios_input.append({
            "nome": dados.get("proprietario_nome"),
            "cpf": dados.get("proprietario_cpf"),
            "percentual": dados.get("proprietario_percentual", 100.0)
        })

    for prop in proprietarios_input:
        nome_prop = prop.get("nome") or prop.get("nome_completo")
        cpf_prop = limpar_documento(prop.get("cpf") or prop.get("cpf_cnpj"))
        part_prop = float(prop.get("percentual") or 0.0)

        cliente_id = None
        if cpf_prop:
            row_c = execute_query(
                "SELECT c.id FROM clientes c JOIN pessoas p ON c.pessoa_id = p.id WHERE REPLACE(REPLACE(REPLACE(p.cpf_cnpj, '.', ''), '-', ''), '/', '') = ?",
                params=(cpf_prop,),
                fetch_one=True
            )
            if row_c:
                cliente_id = row_c["id"]

        if not cliente_id and nome_prop:
            row_cn = execute_query(
                "SELECT c.id FROM clientes c JOIN pessoas p ON c.pessoa_id = p.id WHERE LOWER(p.nome) = LOWER(?)",
                params=(nome_prop.strip(),),
                fetch_one=True
            )
            if row_cn:
                cliente_id = row_cn["id"]

        if cliente_id:
            # Vincula ou atualiza percentual do cliente à propriedade
            vincular_cliente_propriedade(propriedade_id, cliente_id, part_prop)
            proprietarios_vinculados.append({
                "cliente_id": cliente_id,
                "nome": nome_prop,
                "cpf": cpf_prop,
                "percentual": part_prop,
                "status": "VINCULADO"
            })
        else:
            proprietarios_vinculados.append({
                "cliente_id": None,
                "nome": nome_prop,
                "cpf": cpf_prop,
                "percentual": part_prop,
                "status": "CLIENTE_NAO_ENCONTRADO_SUGERIR_CADASTRO"
            })

    return {
        "sucesso": True,
        "propriedade_id": propriedade_id,
        "matricula_id": matricula_id,
        "numero_matricula": num_matricula,
        "nome_propriedade": nome_propriedade,
        "comarca": cri_comarca,
        "uf": uf,
        "area_registrada_ha": area_ha,
        "area_sigef_ha": area_sigef_ha,
        "codigo_ccir": codigo_ccir,
        "codigo_itr": codigo_itr,
        "acao_propriedade": acao_propriedade,
        "acao_matricula": acao_matricula,
        "proprietarios": proprietarios_vinculados,
        "arquivo_pdf_salvo": pdf_salvo,
        "arquivo_pdf_limpo_salvo": pdf_limpo_salvo,
        "arquivo_memorial_sigef_salvo": memorial_sigef_salvo,
        "arquivo_mapa_sigef_salvo": mapa_sigef_salvo,
        "arquivo_origem_removido": arquivo_origem_removido,
        "limpeza_marca_dagua": pdf_info.get("limpeza") if pdf_info else None,
        "arquivo_ja_enviado": bool(pdf_info.get("ja_enviado_anteriormente")) if pdf_info else False,
        "correspondencias_anteriores": pdf_info.get("correspondencias_anteriores", []) if pdf_info else [],
        "historico_arquivo_id": pdf_info.get("historico_id") if pdf_info else None,
        "memorial_descritivo_extraido": bool(memorial_georref),
        "mensagem": f"Matrícula nº {num_matricula} ({acao_matricula}) processada com sucesso na Propriedade ID {propriedade_id} ({acao_propriedade})."
    }


def main():
    parser = argparse.ArgumentParser(description="Lançamento e Extração de Matrículas e Propriedades via IA - GerenciGeo")
    parser.add_argument("--json", type=str, help="Payload JSON com dados da matrícula.")
    parser.add_argument("--file", type=str, help="Arquivo .json com os dados.")
    parser.add_argument("--pdf", type=str, help="Caminho do arquivo PDF da certidão de matrícula.")
    parser.add_argument("--memorial-sigef", type=str, help="Caminho do PDF do Memorial Descritivo Oficial (SIGEF).")
    parser.add_argument("--mapa-sigef", type=str, help="Caminho do PDF do Mapa/Planta Oficial (SIGEF).")
    parser.add_argument("--remover-origem", action="store_true", help="Remove o arquivo de origem (ex.: da pasta Documentos_Entrada_IA) após arquivá-lo com sucesso.")
    parser.add_argument("--listar-entrada", action="store_true", help="Lista arquivos pendentes na pasta de entrada (Documentos_Entrada_IA) e encerra.")

    args = parser.parse_args()

    if args.listar_entrada:
        print(json.dumps(listar_arquivos_entrada(), indent=2, ensure_ascii=False))
        return

    payload_dict = None
    if args.json:
        try:
            payload_dict = json.loads(args.json)
        except Exception as e:
            print(json.dumps({"sucesso": False, "erro": f"JSON inválido fornecido via --json: {e}"}, ensure_ascii=False))
            sys.exit(1)
    elif args.file:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                payload_dict = json.load(f)
        except Exception as e:
            print(json.dumps({"sucesso": False, "erro": f"Erro ao ler arquivo {args.file}: {e}"}, ensure_ascii=False))
            sys.exit(1)
    elif not sys.stdin.isatty():
        try:
            stdin_data = sys.stdin.read().strip()
            if stdin_data:
                payload_dict = json.loads(stdin_data)
        except Exception as e:
            print(json.dumps({"sucesso": False, "erro": f"Erro ao decodificar JSON do stdin: {e}"}, ensure_ascii=False))
            sys.exit(1)

    if not payload_dict:
        print(json.dumps({
            "sucesso": False,
            "erro": "Nenhum dado fornecido. Use --json, --file ou envie JSON via stdin."
        }, ensure_ascii=False))
        sys.exit(1)

    with DatabaseManager() as conn:
        create_tables(conn)

    resultado = processar_matricula_ia(
        payload_dict,
        caminho_pdf=args.pdf,
        remover_origem=args.remover_origem,
        caminho_memorial_sigef=args.memorial_sigef,
        caminho_mapa_sigef=args.mapa_sigef,
    )
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
