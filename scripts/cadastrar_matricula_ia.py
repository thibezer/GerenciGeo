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
import unicodedata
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
    MatriculaErro,
    _tem_levantamento_arquivado,
    atualizar_matricula,
    criar_matricula_propriedade,
    definir_caminho_documento_sigef,
    definir_caminhos_pdf,
)
from services.processamento.pdf_limpeza import gerar_pdf_sem_marca
from services.gestores.historico_arquivos_service import (
    calcular_sha256_arquivo,
    registrar_arquivo_enviado,
    verificar_arquivo_enviado,
)
from services.gestores.notificador_local import notificar_mutacao_api_local

logger = logging.getLogger("cadastrar_matricula_ia")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def limpar_numero_matricula(num: Any) -> str:
    """Padroniza o número da matrícula preservando o formato oficial legível."""
    if not num:
        return ""
    s = str(num).strip()
    return s


def _parse_float_br(valor: Any) -> Optional[float]:
    """Converte número ou texto numérico BR/EN ('1.234,5678' ou '1234.5678') em float."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    txt = str(valor).strip().replace(" ", "")
    if not txt:
        return None
    if "," in txt:
        txt = txt.replace(".", "").replace(",", ".")
    return float(txt)


def _fator_alqueire(tipo_alqueire: Any = None, uf: str = "PR") -> float:
    """Retorna o fator de conversão de alqueires para hectares considerando tipo explícito ou UF."""
    tipo_alq = str(tipo_alqueire or "").lower().strip()
    if "mineir" in tipo_alq or "goian" in tipo_alq or "norte" in tipo_alq:
        return 4.84
    if "baian" in tipo_alq:
        return 9.68
    if "paulist" in tipo_alq or "sul" in tipo_alq:
        return 2.42

    uf_upper = str(uf or "PR").strip().upper()
    if uf_upper == "BA":
        return 9.68
    if uf_upper in {"MG", "GO", "TO", "DF", "PA", "MT", "RO", "MA", "PI", "CE", "RN", "PB", "PE", "AL", "SE"}:
        return 4.84
    return 2.42


def converter_area_para_hectares(dados: Dict[str, Any], uf: str = "PR") -> Optional[float]:
    """
    Calcula e normaliza a área em hectares a partir de diferentes unidades:
    - Se informado em hectares (ha), usa diretamente.
    - Se informado em metros quadrados (m²), converte dividindo por 10.000.
    - Se informado em alqueires, aplica o multiplicador regional (explícito ou inferido pela UF):
      * Paulista (PR, SP, MS, Sul): 1 alqueire = 2,42 ha = 24.200 m²
      * Mineiro / Goiano / Norte (MG, GO, TO, MT, PA, etc.): 1 alqueire = 4,84 ha = 48.400 m²
      * Baiano (BA): 1 alqueire = 9,68 ha
    """
    area_ha_num = _parse_float_br(dados.get("area_ha"))
    if area_ha_num is not None and area_ha_num > 0:
        return round(area_ha_num, 4)

    area_m2_num = _parse_float_br(dados.get("area_m2"))
    if area_m2_num is not None and area_m2_num > 0:
        return round(area_m2_num / 10000.0, 4)

    area_alq = _parse_float_br(dados.get("area_alqueires"))
    if area_alq is not None and area_alq > 0:
        fator = _fator_alqueire(dados.get("tipo_alqueire"), uf=uf)
        return round(area_alq * fator, 4)

    return None


def verificar_divergencia_area(dados: Dict[str, Any], uf: str = "PR") -> Optional[str]:
    """Detecta divergência superior a 1% entre área em ha/m² e área em alqueires informadas."""
    area_ha_num = _parse_float_br(dados.get("area_ha"))
    area_m2_num = _parse_float_br(dados.get("area_m2"))
    area_alq = _parse_float_br(dados.get("area_alqueires"))

    ref_ha = area_ha_num if (area_ha_num and area_ha_num > 0) else (
        round(area_m2_num / 10000.0, 4) if (area_m2_num and area_m2_num > 0) else None
    )
    if ref_ha and area_alq and area_alq > 0:
        fator = _fator_alqueire(dados.get("tipo_alqueire"), uf=uf)
        alq_em_ha = round(area_alq * fator, 4)
        diff = abs(ref_ha - alq_em_ha)
        if diff > max(0.05, ref_ha * 0.01):
            return (
                f"Divergência de área detectada: {ref_ha:.4f} ha informados vs. "
                f"{alq_em_ha:.4f} ha calculados ({area_alq} alqueires × {fator}). "
                "Verifique se há desmembramentos/averbações de área remanescente."
            )
    return None


def _resolver_nomes_versionados(
    dest_dir: str,
    prefixo: str,
    sufixo_orig: str,
    ext: str,
    sha256_novo: str,
    sufixo_limpo: Optional[str] = None,
) -> tuple[str, Optional[str]]:
    """
    Evita sobrescrever PDF/SIGEF anterior quando o novo arquivo tem conteúdo (SHA-256) diferente.
    Mantém o nome canônico quando o arquivo ainda não existe ou possui exatamente o mesmo hash.
    """
    caminho_padrao = os.path.join(dest_dir, f"{prefixo}_{sufixo_orig}{ext}")
    limpo_padrao = os.path.join(dest_dir, f"{prefixo}_{sufixo_limpo}.pdf") if sufixo_limpo else None
    if os.path.exists(caminho_padrao):
        sha_existente = calcular_sha256_arquivo(caminho_padrao)
        if sha_existente and sha_existente != sha256_novo:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            caminho_padrao = os.path.join(dest_dir, f"{prefixo}_{sufixo_orig}_{ts}{ext}")
            if sufixo_limpo:
                limpo_padrao = os.path.join(dest_dir, f"{prefixo}_{sufixo_limpo}_{ts}.pdf")
    return caminho_padrao, limpo_padrao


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
        caminho_original, destino_limpo = _resolver_nomes_versionados(
            dest_dir,
            f"Matricula_{num_limpo}",
            "Original",
            ext,
            sha256_orig or "",
            sufixo_limpo="Sem_Marca",
        )

        shutil.copy2(caminho_pdf, caminho_original)

        caminho_sem_marca: Optional[str] = None
        res_limpeza: Optional[Dict[str, Any]] = None
        with open(caminho_original, "rb") as f_chk:
            cabecalho = f_chk.read(8)
        if (ext == ".pdf" or cabecalho.lstrip().startswith(b"%PDF")) and destino_limpo:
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
        caminho_dest, _ = _resolver_nomes_versionados(
            dest_dir,
            f"Matricula_{num_limpo}",
            cfg["sufixo"],
            ext,
            sha256_orig or "",
        )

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


def _normalizar_comparacao(valor: Optional[str]) -> str:
    """Normaliza texto para comparação insensível a maiúsculas e acentos."""
    if not valor:
        return ""
    s = unicodedata.normalize("NFKD", str(valor).strip().lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def _buscar_propriedade_por_matricula(
    num_busca: str,
    comarca_ref: Optional[str] = None,
    municipio_ref: Optional[str] = None,
) -> Optional[int]:
    """
    Localiza uma propriedade que já possua a matrícula informada, exigindo compatibilidade
    de comarca/município quando disponíveis para evitar colisão entre comarcas distintas.
    """
    if not num_busca:
        return None
    candidatos = execute_query(
        """
        SELECT p.id AS propriedade_id, p.municipio, m.cri_comarca
        FROM propriedades p
        JOIN matriculas m ON m.propriedade_id = p.id
        WHERE REPLACE(REPLACE(m.numero_matricula, '.', ''), '-', '') = ?
        ORDER BY m.id ASC
        """,
        params=(num_busca,),
        fetch_all=True,
    ) or []
    if not candidatos:
        return None

    refs = {
        _normalizar_comparacao(v)
        for v in (comarca_ref, municipio_ref)
        if v and _normalizar_comparacao(v) not in ("", "nao informado")
    }
    if not refs:
        return candidatos[0]["propriedade_id"] if len(candidatos) == 1 else None

    sem_local = []
    for row in candidatos:
        locais_row = {
            _normalizar_comparacao(v)
            for v in (row["cri_comarca"], row["municipio"])
            if v and _normalizar_comparacao(v) not in ("", "nao informado")
        }
        if locais_row & refs:
            return row["propriedade_id"]
        if not locais_row:
            sem_local.append(row["propriedade_id"])

    return sem_local[0] if len(sem_local) == 1 and len(candidatos) == 1 else None


def _valor_matricula_vazio(campo: str, valor: Any, num_matricula: str) -> bool:
    if valor is None:
        return True
    if campo in ("area_ha", "area_sigef_ha", "reserva_legal_ha"):
        try:
            return float(valor) <= 0
        except (TypeError, ValueError):
            return True
    txt = str(valor).strip()
    if not txt:
        return True
    if campo == "denominacao" and txt == f"Matrícula {num_matricula}":
        return True
    return False


def _valores_equivalentes_matricula(campo: str, val_atual: Any, val_novo: Any) -> bool:
    if campo in ("area_ha", "area_sigef_ha", "reserva_legal_ha"):
        try:
            return round(float(val_atual), 4) == round(float(val_novo), 4)
        except (TypeError, ValueError):
            return False
    return str(val_atual or "").strip() == str(val_novo or "").strip()


def _filtrar_enriquecimento_matricula(
    atual: Dict[str, Any],
    candidatos: Dict[str, Any],
    num_matricula: str,
    sobrescrever: bool,
) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """
    Preserva dados já preenchidos na matrícula quando `sobrescrever=False` e
    lista campos divergentes ignorados para reporte transparente ao usuário.
    """
    mapa_coluna_db = {
        "codigo_ccir": "ccir",
        "codigo_itr": "itr",
    }
    if sobrescrever:
        return dict(candidatos), []

    update_filtrado: Dict[str, Any] = {}
    conflitos: List[Dict[str, Any]] = []
    for chave, valor_novo in candidatos.items():
        if valor_novo is None or (isinstance(valor_novo, str) and not valor_novo.strip()):
            continue
        col_db = mapa_coluna_db.get(chave, chave)
        valor_atual = atual.get(col_db)
        if _valor_matricula_vazio(col_db, valor_atual, num_matricula):
            update_filtrado[chave] = valor_novo
        elif not _valores_equivalentes_matricula(col_db, valor_atual, valor_novo):
            conflitos.append({
                "campo": col_db,
                "valor_atual": valor_atual,
                "valor_documento": valor_novo,
            })

    return update_filtrado, conflitos


def _carregar_metadados_triagem_arquivo(*caminhos: Optional[str]) -> Dict[str, Any]:
    """Lê tipo_vinculo, tipo_documento e observacao da fila de triagem para o primeiro arquivo correspondente."""
    try:
        from services.gestores.triagem_matriculas_service import ler_metadata_triagem
        inbox_abs = os.path.abspath(MATRICULAS_INBOX_FOLDER)
        for cam in caminhos:
            if not cam:
                continue
            cam_abs = os.path.abspath(cam)
            try:
                if os.path.commonpath([inbox_abs, cam_abs]) == inbox_abs:
                    meta = ler_metadata_triagem(inbox_abs)
                    info = meta.get(os.path.basename(cam_abs))
                    if isinstance(info, dict):
                        return info
            except ValueError:
                continue
    except Exception:
        pass
    return {}


def _anexar_car_ou_ccir_propriedade(
    propriedade_id: int,
    nome_propriedade: str,
    caminho_arquivo: str,
    tipo_doc: str,
) -> Optional[Dict[str, Any]]:
    """Arquiva PDF/imagem de CAR ou CCIR na pasta oficial da propriedade e registra no histórico."""
    if not caminho_arquivo or not os.path.exists(caminho_arquivo):
        return None
    tipo_norm = "CAR" if "car" in tipo_doc.lower() else "CCIR"
    coluna = "caminho_arquivo_car" if tipo_norm == "CAR" else "caminho_arquivo_ccir"
    try:
        dest_dir = os.path.join(EXPORT_BASE_FOLDER, "Propriedades", f"Prop_{propriedade_id}")
        os.makedirs(dest_dir, exist_ok=True)
        sha256_orig = calcular_sha256_arquivo(caminho_arquivo) or ""
        tam_orig = os.path.getsize(caminho_arquivo)
        verificacao = verificar_arquivo_enviado(
            caminho=caminho_arquivo,
            sha256=sha256_orig,
            nome_arquivo=os.path.basename(caminho_arquivo),
            tamanho_bytes=tam_orig,
        )
        ext = os.path.splitext(caminho_arquivo)[1].lower() or ".pdf"
        caminho_dest, _ = _resolver_nomes_versionados(
            dest_dir,
            f"{tipo_norm}_Prop_{propriedade_id}",
            "Documento",
            ext,
            sha256_orig,
        )
        shutil.copy2(caminho_arquivo, caminho_dest)
        execute_query(
            f"UPDATE propriedades SET {coluna} = ? WHERE id = ?",
            params=(caminho_dest, propriedade_id),
            commit=True,
        )
        reg = registrar_arquivo_enviado(
            nome_arquivo=os.path.basename(caminho_arquivo),
            sha256=sha256_orig,
            tamanho_bytes=tam_orig,
            categoria="PROPRIEDADE",
            tipo_documento=tipo_norm,
            entidade_tipo="propriedade",
            entidade_id=propriedade_id,
            entidade_nome=nome_propriedade or f"Propriedade #{propriedade_id}",
            origem_envio="IA_CHAT",
            caminho_origem=caminho_arquivo,
            caminho_arquivado=caminho_dest,
            resumo_extracao=f"{tipo_norm} importado via IA",
        )
        return {
            "tipo": tipo_norm,
            "caminho_salvo": caminho_dest,
            "ja_enviado_anteriormente": bool(verificacao.get("ja_enviado")),
            "correspondencias_anteriores": verificacao.get("correspondencias_hash") or [],
            "historico_id": reg.get("id"),
        }
    except Exception as e:
        logger.error(f"Erro ao anexar {tipo_norm} da propriedade {propriedade_id}: {e}")
        return None


def _vincular_confrontante_levantamento(
    levantamento_id: int,
    num_matricula: Optional[str],
    nome_propriedade: str,
    codigo_ccir: Optional[str],
    cns_ri: Optional[str],
    caminho_pdf: Optional[str],
    proprietarios: List[Dict[str, Any]],
    observacao: Optional[str] = None,
) -> Dict[str, Any]:
    """Cria ou enriquece o registro de confrontante no levantamento informado."""
    row_lev = execute_query(
        "SELECT id, status FROM levantamentos WHERE id = ?",
        params=(int(levantamento_id),),
        fetch_one=True,
    )
    if not row_lev:
        return {"sucesso": False, "erro": f"Levantamento ID {levantamento_id} não encontrado."}
    if row_lev["status"] == "ARQUIVADO":
        return {"sucesso": False, "erro": f"Levantamento ID {levantamento_id} está ARQUIVADO (Tranca Read-Only)."}

    titular = proprietarios[0] if proprietarios else {}
    nome_conf = (titular.get("nome") or titular.get("nome_completo") or "").strip()
    if not nome_conf:
        nome_conf = f"Confrontante da Matrícula {num_matricula}" if num_matricula else nome_propriedade
    cpf_conf = limpar_documento(titular.get("cpf") or titular.get("cpf_cnpj")) or None
    num_mat_limpo = re.sub(r"\D", "", str(num_matricula or ""))

    with DatabaseManager() as conn:
        cursor = conn.cursor()
        pessoa_id = None
        if cpf_conf:
            cursor.execute(
                "SELECT id FROM pessoas WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ?",
                (cpf_conf,),
            )
            rp = cursor.fetchone()
            if rp:
                pessoa_id = rp[0]

        if not pessoa_id:
            from services.gestores.confrontante_manager import criar_pessoa_basica
            pessoa_id = criar_pessoa_basica(cursor, nome_conf)
            if cpf_conf:
                cursor.execute("UPDATE pessoas SET cpf_cnpj = ? WHERE id = ?", (cpf_conf, pessoa_id))

        conf_existente = None
        if num_mat_limpo:
            cursor.execute(
                """
                SELECT id FROM confrontantes
                WHERE levantamento_id = ? AND REPLACE(REPLACE(COALESCE(matricula_imovel, ''), '.', ''), '-', '') = ?
                LIMIT 1
                """,
                (int(levantamento_id), num_mat_limpo),
            )
            conf_existente = cursor.fetchone()
        if not conf_existente and cpf_conf:
            cursor.execute(
                """
                SELECT id FROM confrontantes
                WHERE levantamento_id = ? AND REPLACE(REPLACE(REPLACE(COALESCE(cpf_cnpj, ''), '.', ''), '-', ''), '/', '') = ?
                LIMIT 1
                """,
                (int(levantamento_id), cpf_conf),
            )
            conf_existente = cursor.fetchone()

        if conf_existente:
            conf_id = conf_existente[0]
            cursor.execute(
                """
                UPDATE confrontantes
                SET nome = COALESCE(NULLIF(TRIM(nome), ''), ?),
                    cpf_cnpj = COALESCE(NULLIF(TRIM(cpf_cnpj), ''), ?),
                    matricula_imovel = COALESCE(NULLIF(TRIM(matricula_imovel), ''), ?),
                    cns_confrontante = COALESCE(NULLIF(TRIM(cns_confrontante), ''), ?),
                    nome_propriedade = COALESCE(NULLIF(TRIM(nome_propriedade), ''), ?),
                    codigo_incra_imovel = COALESCE(NULLIF(TRIM(codigo_incra_imovel), ''), ?),
                    caminho_matricula_pdf = COALESCE(NULLIF(TRIM(caminho_matricula_pdf), ''), ?),
                    tipo_relacao = COALESCE(NULLIF(TRIM(tipo_relacao), ''), ?)
                WHERE id = ?
                """,
                (
                    nome_conf,
                    cpf_conf,
                    num_matricula,
                    cns_ri,
                    nome_propriedade,
                    codigo_ccir,
                    caminho_pdf,
                    observacao or "CONFRONTANTE",
                    conf_id,
                ),
            )
            acao_conf = "ATUALIZADO"
        else:
            cursor.execute(
                """
                INSERT INTO confrontantes (
                    pessoa_id, levantamento_id, nome, cpf_cnpj, tipo_relacao,
                    matricula_imovel, cns_confrontante, caminho_matricula_pdf,
                    nome_propriedade, codigo_incra_imovel, origem
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual')
                """,
                (
                    pessoa_id,
                    int(levantamento_id),
                    nome_conf,
                    cpf_conf,
                    observacao or "CONFRONTANTE",
                    num_matricula,
                    cns_ri,
                    caminho_pdf,
                    nome_propriedade,
                    codigo_ccir,
                ),
            )
            conf_id = cursor.lastrowid
            acao_conf = "CRIADO"
        conn.commit()

    return {
        "sucesso": True,
        "confrontante_id": conf_id,
        "levantamento_id": int(levantamento_id),
        "acao": acao_conf,
        "nome": nome_conf,
    }


def _vincular_proprietarios_propriedade(propriedade_id: int, dados: Dict[str, Any]) -> List[Dict[str, Any]]:
    proprietarios_input = list(dados.get("proprietarios") or [])
    if not proprietarios_input and (dados.get("proprietario_nome") or dados.get("proprietario_cpf")):
        proprietarios_input.append({
            "nome": dados.get("proprietario_nome"),
            "cpf": dados.get("proprietario_cpf"),
            "percentual": dados.get("proprietario_percentual", 100.0),
        })

    proprietarios_vinculados: List[Dict[str, Any]] = []
    for prop in proprietarios_input:
        nome_prop = prop.get("nome") or prop.get("nome_completo")
        cpf_prop = limpar_documento(prop.get("cpf") or prop.get("cpf_cnpj"))
        part_prop = float(prop.get("percentual") or 0.0)
        tipo_direito = str(prop.get("tipo_direito") or "PROPRIETARIO").strip().upper()

        if tipo_direito == "USUFRUTUARIO":
            proprietarios_vinculados.append({
                "cliente_id": None,
                "nome": nome_prop,
                "cpf": cpf_prop,
                "percentual": part_prop,
                "tipo_direito": tipo_direito,
                "status": "USUFRUTUARIO_IDENTIFICADO",
            })
            continue

        cliente_id = None
        if cpf_prop:
            row_c = execute_query(
                "SELECT c.id FROM clientes c JOIN pessoas p ON c.pessoa_id = p.id WHERE REPLACE(REPLACE(REPLACE(p.cpf_cnpj, '.', ''), '-', ''), '/', '') = ?",
                params=(cpf_prop,),
                fetch_one=True,
            )
            if row_c:
                cliente_id = row_c["id"]

        if not cliente_id and nome_prop:
            row_cn = execute_query(
                "SELECT c.id FROM clientes c JOIN pessoas p ON c.pessoa_id = p.id WHERE LOWER(p.nome) = LOWER(?)",
                params=(nome_prop.strip(),),
                fetch_one=True,
            )
            if row_cn:
                cliente_id = row_cn["id"]

        if cliente_id:
            vincular_cliente_propriedade(propriedade_id, cliente_id, part_prop)
            proprietarios_vinculados.append({
                "cliente_id": cliente_id,
                "nome": nome_prop,
                "cpf": cpf_prop,
                "percentual": part_prop,
                "tipo_direito": tipo_direito,
                "status": "VINCULADO",
            })
        else:
            proprietarios_vinculados.append({
                "cliente_id": None,
                "nome": nome_prop,
                "cpf": cpf_prop,
                "percentual": part_prop,
                "tipo_direito": tipo_direito,
                "status": "CLIENTE_NAO_ENCONTRADO_SUGERIR_CADASTRO",
            })
    return proprietarios_vinculados


def processar_matricula_ia(
    dados_brutos: Dict[str, Any],
    caminho_pdf: Optional[str] = None,
    remover_origem: bool = False,
    caminho_memorial_sigef: Optional[str] = None,
    caminho_mapa_sigef: Optional[str] = None,
    sobrescrever: bool = False,
    tipo_vinculo: Optional[str] = None,
    observacao: Optional[str] = None,
    levantamento_id: Optional[int] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """
    Processa dados extraídos de certidão de matrícula, documentos oficiais do SIGEF
    (Memorial Descritivo e Mapa/Planta) ou documentos CAR/CCIR via IA, localizando ou criando
    a propriedade e a matrícula correspondentes, arquivando os documentos e associando vínculos.
    """
    dados = dict(dados_brutos)
    sobrescrever = bool(sobrescrever or dados.get("sobrescrever"))
    dry_run = bool(dry_run or dados.get("dry_run"))

    meta_triagem = _carregar_metadados_triagem_arquivo(caminho_pdf, caminho_memorial_sigef, caminho_mapa_sigef)
    tipo_vinculo_efetivo = (
        tipo_vinculo or dados.get("tipo_vinculo") or meta_triagem.get("tipo_vinculo") or "apenas_cadastrar"
    ).strip().lower()
    observacao_efetiva = (
        observacao if observacao is not None else (dados.get("observacao") or meta_triagem.get("observacao") or "")
    ).strip() or None
    tipo_doc_efetivo = (
        dados.get("tipo_documento") or meta_triagem.get("tipo_documento") or "auto"
    ).strip().lower()
    levantamento_id_efetivo = levantamento_id or dados.get("levantamento_id")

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

    municipio_informado = (dados.get("municipio") or dados.get("municipio_localizacao") or dados.get("municipio_imovel") or "").strip()
    comarca_informada = (dados.get("cri_comarca") or dados.get("comarca") or "").strip()
    municipio = (municipio_informado or comarca_informada or "Não Informado").strip()
    uf = (dados.get("uf") or "PR").strip().upper()[:2]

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

    eh_fluxo_car_ccir = (
        not num_matricula
        and (tipo_doc_efetivo in ("car_ccir", "car", "ccir") or bool(codigo_car or codigo_ccir))
    )
    if not num_matricula and not eh_fluxo_car_ccir:
        return {"sucesso": False, "erro": "Número da matrícula não identificado."}

    # Denominação do imóvel (só usa fallback genérico em criação)
    denominacao_informada = _normalizar_texto_ou_json(
        dados.get("denominacao") or dados.get("nome_imovel") or dados.get("denominacao_gleba")
    )
    denominacao = denominacao_informada or (
        f"Matrícula {num_matricula}" if num_matricula else f"Imóvel {codigo_ccir or codigo_car or 'CAR/CCIR'}"
    )
    nome_propriedade = _normalizar_texto_ou_json(dados.get("nome_propriedade")) or denominacao

    # Cálculo da Área em Hectares e checagem de divergência
    area_ha = converter_area_para_hectares(dados, uf)
    aviso_area = verificar_divergencia_area(dados, uf)

    # 1. Localização ou Criação da Propriedade
    propriedade_id = dados.get("propriedade_id")
    acao_propriedade = "EXISTENTE"
    num_busca = re.sub(r'\D', '', num_matricula) if num_matricula else ""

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

        # Busca por CAR se presente
        if not propriedade_id and codigo_car:
            row_car = execute_query(
                "SELECT id FROM propriedades WHERE LOWER(TRIM(codigo_car)) = LOWER(TRIM(?))",
                params=(codigo_car,),
                fetch_one=True,
            )
            if row_car:
                propriedade_id = row_car["id"]

        # Busca por matrícula já existente com o mesmo número e comarca/município compatível
        if not propriedade_id and num_busca:
            propriedade_id = _buscar_propriedade_por_matricula(
                num_busca,
                comarca_ref=comarca_informada,
                municipio_ref=municipio_informado,
            )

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
                if dry_run:
                    acao_propriedade = "CRIADA"
                else:
                    with DatabaseManager() as conn:
                        cursor = conn.cursor()
                        cursor.execute("""
                            INSERT INTO propriedades (nome_propriedade, codigo_car, codigo_ccir, municipio, uf)
                            VALUES (?, ?, ?, ?, ?)
                        """, (nome_propriedade, codigo_car, codigo_ccir, municipio, uf))
                        propriedade_id = cursor.lastrowid
                        conn.commit()
                    acao_propriedade = "CRIADA"

    # Bloqueia alterações caso exista levantamento arquivado na propriedade (Tranca Read-Only)
    if acao_propriedade != "CRIADA" and propriedade_id and _tem_levantamento_arquivado(int(propriedade_id)):
        return {
            "sucesso": False,
            "erro": "Operação Bloqueada: Existe um levantamento ARQUIVADO vinculado a esta propriedade.",
            "status_code": 403,
        }

    # Enriquece campos vazios da propriedade (ou sobrescreve se solicitado)
    cns_ri = _normalizar_texto_ou_json(dados.get("cns_ri"))
    oficio_ri = _normalizar_texto_ou_json(dados.get("oficio_ri"))
    if propriedade_id and acao_propriedade != "CRIADA" and not dry_run:
        campos_up_p = []
        vals_up_p = []
        pares_prop = (
            ("codigo_ccir", codigo_ccir),
            ("codigo_car", codigo_car),
            ("cns_ri", cns_ri),
            ("oficio_ri", oficio_ri),
        )
        for col_p, val_p in pares_prop:
            if val_p:
                if sobrescrever:
                    campos_up_p.append(f"{col_p} = ?")
                else:
                    campos_up_p.append(f"{col_p} = COALESCE(NULLIF({col_p}, ''), ?)")
                vals_up_p.append(val_p)
        if campos_up_p:
            vals_up_p.append(propriedade_id)
            execute_query(f"UPDATE propriedades SET {', '.join(campos_up_p)} WHERE id = ?", params=tuple(vals_up_p), commit=True)
            acao_propriedade = "ATUALIZADA"

    if dry_run:
        row_mat_sim = None
        if propriedade_id and num_busca:
            row_mat_sim = execute_query(
                "SELECT * FROM matriculas WHERE propriedade_id = ? AND REPLACE(REPLACE(numero_matricula, '.', ''), '-', '') = ?",
                params=(propriedade_id, num_busca),
                fetch_one=True,
            )
        acao_sim = "NAO_APLICAVEL_CAR_CCIR" if eh_fluxo_car_ccir else ("ATUALIZADA" if row_mat_sim else "CRIADA")
        return {
            "sucesso": True,
            "dry_run": True,
            "propriedade_id": propriedade_id,
            "matricula_id": row_mat_sim["id"] if row_mat_sim else None,
            "numero_matricula": num_matricula,
            "nome_propriedade": nome_propriedade,
            "comarca": comarca_informada or municipio,
            "uf": uf,
            "area_registrada_ha": area_ha,
            "aviso_area": aviso_area,
            "acao_propriedade": acao_propriedade,
            "acao_matricula": acao_sim,
            "mensagem": f"[DRY-RUN] Simulação concluída para '{nome_propriedade}' (Matrícula: {num_matricula or 'CAR/CCIR'}).",
        }

    # Fluxo dedicado CAR / CCIR (sem número de matrícula)
    if eh_fluxo_car_ccir:
        caminho_doc = caminho_pdf or dados.get("caminho_arquivo_pdf") or dados.get("arquivo_pdf")
        car_info = None
        ccir_info = None
        arquivo_origem_removido = False

        caminho_car_doc = dados.get("caminho_arquivo_car") or (
            caminho_doc if (tipo_doc_efetivo == "car" or (codigo_car and not codigo_ccir)) else None
        )
        caminho_ccir_doc = dados.get("caminho_arquivo_ccir") or (
            caminho_doc if not caminho_car_doc else None
        )
        if caminho_car_doc:
            car_info = _anexar_car_ou_ccir_propriedade(int(propriedade_id), nome_propriedade, caminho_car_doc, "CAR")
            if car_info and remover_origem:
                arquivo_origem_removido = _remover_arquivo_entrada_se_aplicavel(caminho_car_doc, car_info.get("caminho_salvo"))
        if caminho_ccir_doc:
            ccir_info = _anexar_car_ou_ccir_propriedade(int(propriedade_id), nome_propriedade, caminho_ccir_doc, "CCIR")
            if ccir_info and remover_origem:
                arquivo_origem_removido = _remover_arquivo_entrada_se_aplicavel(caminho_ccir_doc, ccir_info.get("caminho_salvo"))

        proprietarios_vinculados = _vincular_proprietarios_propriedade(int(propriedade_id), dados)
        notificar_mutacao_api_local("propriedades", acao=acao_propriedade, entidade_id=int(propriedade_id))

        doc_info_ref = car_info or ccir_info
        return {
            "sucesso": True,
            "propriedade_id": propriedade_id,
            "matricula_id": None,
            "desenho_id": None,
            "numero_matricula": None,
            "nome_propriedade": nome_propriedade,
            "comarca": comarca_informada or municipio,
            "uf": uf,
            "area_registrada_ha": area_ha,
            "area_sigef_ha": None,
            "codigo_car": codigo_car,
            "codigo_ccir": codigo_ccir,
            "codigo_itr": codigo_itr,
            "acao_propriedade": acao_propriedade,
            "acao_matricula": "NAO_APLICAVEL_CAR_CCIR",
            "tipo_vinculo": tipo_vinculo_efetivo,
            "observacao": observacao_efetiva,
            "proprietarios": proprietarios_vinculados,
            "arquivo_car_salvo": car_info.get("caminho_salvo") if car_info else None,
            "arquivo_ccir_salvo": ccir_info.get("caminho_salvo") if ccir_info else None,
            "arquivo_origem_removido": arquivo_origem_removido,
            "arquivo_ja_enviado": bool(doc_info_ref.get("ja_enviado_anteriormente")) if doc_info_ref else False,
            "correspondencias_anteriores": doc_info_ref.get("correspondencias_anteriores", []) if doc_info_ref else [],
            "historico_arquivo_id": doc_info_ref.get("historico_id") if doc_info_ref else None,
            "mensagem": f"Documento CAR/CCIR processado com sucesso na Propriedade ID {propriedade_id} ({acao_propriedade}).",
        }

    # 2. Localização ou Criação da Matrícula (delegando ao matricula_manager)
    matricula_id = None
    acao_matricula = "CRIADA"
    desenho_id = None
    campos_salvos: List[str] = []
    campos_ignorados_por_conflito: List[Dict[str, Any]] = []

    row_mat = execute_query(
        "SELECT * FROM matriculas WHERE propriedade_id = ? AND REPLACE(REPLACE(numero_matricula, '.', ''), '-', '') = ?",
        params=(propriedade_id, num_busca),
        fetch_one=True
    )

    cri_comarca_in = _normalizar_texto_ou_json(dados.get("cri_comarca") or dados.get("comarca"))
    cri_circ_in = _normalizar_texto_ou_json(dados.get("cri_circunscricao") or dados.get("cartorio"))
    livro_in = _normalizar_texto_ou_json(dados.get("livro_registro") or dados.get("livro"))
    folha_in = _normalizar_texto_ou_json(dados.get("folha_registro") or dados.get("folha") or dados.get("ficha"))
    memorial_georref = _normalizar_texto_ou_json(
        dados.get("georreferenciamento")
        or dados.get("codigo_sigef")
        or dados.get("parcela_sigef")
        or dados.get("uuid_sigef")
        or dados.get("memorial_descritivo")
        or dados.get("divisas_confrontacoes")
    )
    area_sigef_raw = (
        dados.get("area_sigef_ha")
        if dados.get("area_sigef_ha") not in (None, "")
        else (dados.get("area_certificada_ha") if dados.get("area_certificada_ha") not in (None, "") else dados.get("area_sigef"))
    )
    area_sigef_num = _parse_float_br(area_sigef_raw)
    area_sigef_ha = round(area_sigef_num, 4) if area_sigef_num is not None and area_sigef_num > 0 else None
    cnm = _normalizar_texto_ou_json(dados.get("cnm"))
    municipio_loc = _normalizar_texto_ou_json(dados.get("municipio_localizacao") or dados.get("municipio_imovel") or municipio_informado)
    uf_loc_in = _normalizar_texto_ou_json(dados.get("uf_localizacao") or dados.get("uf_imovel") or dados.get("uf"))
    uf_loc = uf_loc_in.upper()[:2] if uf_loc_in else None
    data_abertura = _normalizar_texto_ou_json(dados.get("data_abertura") or dados.get("data_registro"))
    data_emissao_certidao = _normalizar_texto_ou_json(dados.get("data_emissao_certidao") or dados.get("data_certidao"))
    tipo_certidao = _normalizar_texto_ou_json(dados.get("tipo_certidao"))
    onus_ativos = _normalizar_texto_ou_json(dados.get("onus_ativos") or dados.get("onus"))
    reserva_legal_raw = dados.get("reserva_legal_ha")
    reserva_legal_ha = float(reserva_legal_raw) if reserva_legal_raw not in (None, "") else None
    confrontantes_estruturados = _normalizar_texto_ou_json(dados.get("confrontantes_estruturados"))

    if row_mat:
        atual_mat = dict(row_mat)
        matricula_id = atual_mat["id"]
        acao_matricula = "ATUALIZADA"

        candidatos_update: Dict[str, Any] = {}
        pares_update = (
            ("cri_comarca", cri_comarca_in),
            ("cri_circunscricao", cri_circ_in),
            ("livro_registro", livro_in),
            ("folha_registro", folha_in),
            ("codigo_ccir", codigo_ccir),
            ("codigo_itr", codigo_itr),
            ("denominacao", denominacao_informada),
            ("georreferenciamento", memorial_georref),
            ("area_ha", area_ha),
            ("area_sigef_ha", area_sigef_ha),
            ("cnm", cnm),
            ("municipio_localizacao", municipio_loc),
            ("uf_localizacao", uf_loc),
            ("data_abertura", data_abertura),
            ("data_emissao_certidao", data_emissao_certidao),
            ("tipo_certidao", tipo_certidao),
            ("onus_ativos", onus_ativos),
            ("reserva_legal_ha", reserva_legal_ha),
            ("confrontantes_estruturados", confrontantes_estruturados),
        )
        for chave_u, val_u in pares_update:
            if val_u is not None:
                candidatos_update[chave_u] = val_u

        dados_update, campos_ignorados_por_conflito = _filtrar_enriquecimento_matricula(
            atual_mat,
            candidatos_update,
            num_matricula=num_matricula,
            sobrescrever=sobrescrever,
        )
        campos_salvos = list(dados_update.keys())
        if dados_update:
            try:
                atualizar_matricula(matricula_id, dados_update)
            except MatriculaErro as e_mat:
                return {"sucesso": False, "erro": e_mat.mensagem, "status_code": e_mat.status}

        row_pos = execute_query(
            "SELECT desenho_id, cri_comarca, area_ha, area_sigef_ha, ccir, itr FROM matriculas WHERE id = ?",
            params=(matricula_id,),
            fetch_one=True,
        )
        if row_pos:
            desenho_id = row_pos["desenho_id"]
            cri_comarca_saida = row_pos["cri_comarca"] or cri_comarca_in or municipio
            area_ha = row_pos["area_ha"]
            area_sigef_ha = row_pos["area_sigef_ha"]
            codigo_ccir = codigo_ccir or row_pos["ccir"]
            codigo_itr = codigo_itr or row_pos["itr"]
        else:
            cri_comarca_saida = cri_comarca_in or municipio
    else:
        cri_comarca_create = cri_comarca_in or (municipio if municipio != "Não Informado" else None)
        cri_circ_create = cri_circ_in or (
            f"Registro de Imóveis de {cri_comarca_create} - {uf}" if cri_comarca_create else None
        )
        livro_create = livro_in or "2"
        dados_create: Dict[str, Any] = {
            "numero_matricula": num_matricula,
            "denominacao": denominacao,
            "cri_comarca": cri_comarca_create,
            "cri_circunscricao": cri_circ_create,
            "livro_registro": livro_create,
            "folha_registro": folha_in,
            "codigo_ccir": codigo_ccir,
            "codigo_itr": codigo_itr,
            "georreferenciamento": memorial_georref,
            "area_ha": area_ha,
            "area_sigef_ha": area_sigef_ha,
            "cnm": cnm,
            "municipio_localizacao": municipio_loc or (municipio if municipio != "Não Informado" else None),
            "uf_localizacao": uf_loc or uf,
            "data_abertura": data_abertura,
            "data_emissao_certidao": data_emissao_certidao,
            "tipo_certidao": tipo_certidao,
            "onus_ativos": onus_ativos,
            "reserva_legal_ha": reserva_legal_ha,
            "confrontantes_estruturados": confrontantes_estruturados,
        }
        dados_create = {k: v for k, v in dados_create.items() if v is not None}
        campos_salvos = [k for k in dados_create.keys() if k != "numero_matricula"]
        try:
            matricula_id = criar_matricula_propriedade(int(propriedade_id), dados_create)
        except MatriculaErro as e_mat:
            return {"sucesso": False, "erro": e_mat.mensagem, "status_code": e_mat.status}

        row_pos = execute_query("SELECT desenho_id FROM matriculas WHERE id = ?", params=(matricula_id,), fetch_one=True)
        desenho_id = row_pos["desenho_id"] if row_pos else None
        cri_comarca_saida = cri_comarca_create or municipio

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

    # 4. Vínculo Inteligente com Proprietários (Clientes) e Confrontante (quando triagem indicar)
    proprietarios_vinculados = _vincular_proprietarios_propriedade(int(propriedade_id), dados)

    confrontante_vinculado = None
    aviso_vinculo = None
    if tipo_vinculo_efetivo == "confrontante":
        if levantamento_id_efetivo:
            proprietarios_para_conf = list(dados.get("proprietarios") or [])
            if not proprietarios_para_conf and (dados.get("proprietario_nome") or dados.get("proprietario_cpf")):
                proprietarios_para_conf.append({
                    "nome": dados.get("proprietario_nome"),
                    "cpf": dados.get("proprietario_cpf"),
                })
            confrontante_vinculado = _vincular_confrontante_levantamento(
                levantamento_id=int(levantamento_id_efetivo),
                num_matricula=num_matricula,
                nome_propriedade=nome_propriedade,
                codigo_ccir=codigo_ccir,
                cns_ri=cns_ri,
                caminho_pdf=pdf_salvo,
                proprietarios=proprietarios_para_conf,
                observacao=observacao_efetiva,
            )
        else:
            aviso_vinculo = (
                "Arquivo marcado como 'confrontante' na triagem, mas nenhum levantamento_id foi informado "
                "para vincular o confrontante automaticamente."
            )

    notificar_mutacao_api_local("matriculas", acao=acao_matricula, entidade_id=int(matricula_id))

    return {
        "sucesso": True,
        "propriedade_id": propriedade_id,
        "matricula_id": matricula_id,
        "desenho_id": desenho_id,
        "numero_matricula": num_matricula,
        "nome_propriedade": nome_propriedade,
        "comarca": cri_comarca_saida,
        "uf": uf,
        "area_registrada_ha": area_ha,
        "area_sigef_ha": area_sigef_ha,
        "codigo_car": codigo_car,
        "codigo_ccir": codigo_ccir,
        "codigo_itr": codigo_itr,
        "acao_propriedade": acao_propriedade,
        "acao_matricula": acao_matricula,
        "tipo_vinculo": tipo_vinculo_efetivo,
        "observacao": observacao_efetiva,
        "confrontante_vinculado": confrontante_vinculado,
        "aviso_vinculo": aviso_vinculo,
        "campos_salvos": campos_salvos,
        "campos_ignorados_por_conflito": campos_ignorados_por_conflito,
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
        "aviso_area": aviso_area,
        "memorial_descritivo_extraido": bool(memorial_georref),
        "mensagem": f"Matrícula nº {num_matricula} ({acao_matricula}) processada com sucesso na Propriedade ID {propriedade_id} ({acao_propriedade})."
    }


def main():
    parser = argparse.ArgumentParser(description="Lançamento e Extração de Matrículas e Propriedades via IA - GerenciGeo")
    parser.add_argument("--json", type=str, help="Payload JSON com dados da matrícula.")
    parser.add_argument("--file", type=str, help="Arquivo .json com os dados.")
    parser.add_argument("--pdf", type=str, help="Caminho do arquivo PDF da certidão de matrícula (ou CAR/CCIR).")
    parser.add_argument("--memorial-sigef", type=str, help="Caminho do PDF do Memorial Descritivo Oficial (SIGEF).")
    parser.add_argument("--mapa-sigef", type=str, help="Caminho do PDF do Mapa/Planta Oficial (SIGEF).")
    parser.add_argument("--tipo-vinculo", type=str, default=None, help="Vínculo da triagem: apenas_cadastrar, proprietario ou confrontante.")
    parser.add_argument("--observacao", type=str, default=None, help="Observação da triagem sobre o arquivo.")
    parser.add_argument("--levantamento-id", type=int, default=None, help="ID do levantamento para vincular confrontante automaticamente.")
    parser.add_argument("--remover-origem", action="store_true", help="Remove o arquivo de origem (ex.: da pasta Documentos_Entrada_IA) após arquivá-lo com sucesso.")
    parser.add_argument("--sobrescrever", action="store_true", help="Permite sobrescrever campos já preenchidos em matrículas existentes.")
    parser.add_argument("--dry-run", action="store_true", help="Simula o processamento e exibe o resultado sem gravar no banco.")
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
        sobrescrever=args.sobrescrever,
        tipo_vinculo=args.tipo_vinculo,
        observacao=args.observacao,
        levantamento_id=args.levantamento_id,
        dry_run=args.dry_run,
    )
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
