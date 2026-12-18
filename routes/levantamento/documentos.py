"""
routes/levantamento/documentos.py — Laudos, Requerimentos, Termos de Anuência e Exportações (Shapefile)
"""
import re
import logging
import datetime
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Query, Response
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel

from database.connection import DatabaseManager, execute_query
from services.gestores.workspace_manager import WorkspaceManager
from services.documentacao.exportacao_service import ExportacaoService
from services.gestores.anuencia_status import (
    STATUS_ASSINADO,
    STATUS_DISPENSADO,
    ids_confrontantes_do_proprietario,
    mapa_status_registrado,
    registrar_termo_assinado,
    status_efetivo,
)
from routes.deps import verificar_levantamento_arquivado, verificar_propriedade_arquivada
from config import EXPORT_BASE_FOLDER

router = APIRouter(tags=["Documentos, Laudos e Exportações"])

# ── Modelos ────────────────────────────────────────────────────────────────────

class MatriculaFronteiraUpdate(BaseModel):
    id: int
    numero_matricula: str
    ccir: Optional[str] = ""
    itr: Optional[str] = ""
    area_ha: float = 0.0
    cri_comarca: Optional[str] = ""
    cri_circunscricao: Optional[str] = ""
    livro_registro: Optional[str] = ""
    folha_registro: Optional[str] = ""

class ProprietarioFronteiraUpdate(BaseModel):
    id: int
    nome_completo: str
    cpf_cnpj: str
    rg_ie: Optional[str] = ""
    estado_civil: Optional[str] = ""
    regime_bens: Optional[str] = ""
    nome_conjuge: Optional[str] = ""
    cpf_conjuge: Optional[str] = ""
    rg_conjuge: Optional[str] = ""

class PropriedadeFronteiraUpdate(BaseModel):
    id: int
    nome_propriedade: str
    municipio: str
    uf: str
    codigo_car: Optional[str] = ""
    codigo_ccir: Optional[str] = ""

class PayloadAtualizarDadosFronteira(BaseModel):
    propriedade: PropriedadeFronteiraUpdate
    proprietario: Optional[ProprietarioFronteiraUpdate] = None
    matriculas: List[MatriculaFronteiraUpdate]
    profissional_id: Optional[int] = None

# ── Rotas de Faixa de Fronteira ───────────────────────────────────────────────

@router.post("/propriedades/{prop_id}/upload-shapefile-fronteira")
async def upload_shapefile_fronteira(prop_id: int, matricula_id: Optional[int] = Query(None), file: UploadFile = File(...)):
    import shutil
    import tempfile
    from services.documentacao.erros import ErroDocumento
    from services.documentacao.fronteira_arquivos import (
        MAX_UPLOAD_BYTES, extrair_zip_seguro, nome_arquivo_seguro,
        trocar_arquivos_atomicamente, validar_extensao_upload,
    )
    from services.documentacao.report_generator import calcular_menor_distancia_fronteira, medir_shapefile

    verificar_propriedade_arquivada(prop_id)
    log = logging.getLogger(__name__)
    base = Path(EXPORT_BASE_FOLDER) / "Propriedades" / f"Prop_{prop_id}" / "Shapefile_Fronteira"
    dest_dir = base / f"Matricula_{matricula_id}" if matricula_id else base
    base.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=".tmp_upload_", dir=str(base)))
    try:
        # 1) Valida nome/extensão e grava o upload em pasta temporária respeitando o limite de tamanho.
        nome = nome_arquivo_seguro(file.filename)
        ext = validar_extensao_upload(nome)
        tmp_arquivo = tmp_dir / nome
        total = 0
        with open(tmp_arquivo, "wb") as buffer:
            while True:
                bloco = await file.read(1024 * 1024)
                if not bloco:
                    break
                total += len(bloco)
                if total > MAX_UPLOAD_BYTES:
                    raise ErroDocumento("Arquivo grande demais (limite de 100 MB).")
                buffer.write(bloco)

        # 2) Extrai (zip) e valida que o shapefile é legível e tem pontos, ANTES de tocar nos arquivos atuais.
        if ext == ".zip":
            extrair_zip_seguro(tmp_arquivo, tmp_dir)
            tmp_arquivo.unlink()
        shps = sorted(tmp_dir.glob("*.shp"))
        if not shps:
            raise ErroDocumento("O arquivo enviado não contém nenhum .shp (shapefile).")
        for shp in shps:
            try:
                medido = medir_shapefile(shp)
            except Exception as e:
                raise ErroDocumento(f"Shapefile '{shp.name}' inválido ou corrompido: {e}")
            if medido is None:
                raise ErroDocumento(f"Shapefile '{shp.name}' não contém pontos/vértices.")

        # 3) Só agora substitui os arquivos antigos (troca atômica com rollback).
        trocar_arquivos_atomicamente(dest_dir, tmp_dir)

        dist_km, lat, lon = calcular_menor_distancia_fronteira(prop_id, matricula_id)
        return {
            "sucesso": True,
            "distancia_fronteira_km": round(dist_km, 3),
            "lat": lat,
            "lon": lon,
            "mensagem": f"Shapefile processado com sucesso! Distância de isolamento: {dist_km:.3f} km."
        }
    except ErroDocumento as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        log.error(f"Erro ao processar shapefile de fronteira: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao processar o shapefile de fronteira.")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/laudo-fronteira-html", response_class=HTMLResponse)
def get_laudo_fronteira_html(id: int, matricula_id: int, numero_trt: str, data_trt: Optional[str] = ""):
    """Gera o laudo de fronteira em HTML estruturado de forma independente"""
    try:
        from services.documentacao.report_generator import BorderAreaReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = BorderAreaReportGenerator.gerar_laudo_fronteira_html(
            lev_id=id,
            matricula_id=matricula_id,
            numero_trt=numero_trt,
            data_trt=data_trt
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "laudo_fronteira")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/requerimento-ratificacao-html", response_class=HTMLResponse)
def get_requerimento_ratificacao_html(id: int, matricula_id: int):
    """Gera o requerimento de ratificação de fronteira em HTML estruturado de forma independente"""
    try:
        from services.documentacao.report_generator import BorderAreaReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = BorderAreaReportGenerator.gerar_requerimento_ratificacao_html(
            lev_id=id,
            matricula_id=matricula_id
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "req_ratificacao")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/propriedades/{prop_id}/dados-fronteira")
def get_dados_fronteira(prop_id: int):
    """Consolida os dados da propriedade, de suas matrículas e do proprietário principal para o modal de fronteira"""
    try:
        prop = execute_query("SELECT id, nome_propriedade, municipio, uf, codigo_car, codigo_ccir FROM propriedades WHERE id = ?", params=(prop_id,), fetch_one=True)
        if not prop:
            raise HTTPException(status_code=404, detail="Propriedade não encontrada")
        
        owner = execute_query("""
            SELECT c.id, p.nome as nome_completo, p.cpf_cnpj, p.rg as rg_ie, p.estado_civil, p.regime_bens, 
                   p.nome_conjuge, p.cpf_conjuge, p.rg_conjuge
            FROM propriedade_clientes pc
            JOIN clientes c ON pc.cliente_id = c.id
            JOIN pessoas p ON c.pessoa_id = p.id
            WHERE pc.propriedade_id = ?
            ORDER BY pc.percentual_participacao DESC, c.id ASC
            LIMIT 1
        """, params=(prop_id,), fetch_one=True)
        
        matriculas = execute_query("""
            SELECT m.id, m.numero_matricula, pr.codigo_ccir as ccir, m.itr, m.area_ha, m.cri_comarca, m.cri_circunscricao, m.livro_registro, m.folha_registro
            FROM matriculas m
            JOIN propriedades pr ON m.propriedade_id = pr.id
            WHERE m.propriedade_id = ?
        """, params=(prop_id,), fetch_all=True)
        
        matriculas_list = []
        for m in matriculas:
            m_dict = dict(m)
            from services.documentacao.report_generator import _pasta_shapefile
            folder_shp = _pasta_shapefile(prop_id, m_dict['id'])
            has_shp = folder_shp.exists() and (list(folder_shp.glob("*.shp")) or list(folder_shp.glob("*.zip")))
            m_dict["has_shapefile"] = bool(has_shp)
            
            try:
                from services.documentacao.report_generator import calcular_menor_distancia_fronteira
                dist_km, _, _ = calcular_menor_distancia_fronteira(prop_id, m_dict['id'])
                m_dict["distancia_fronteira_km"] = round(dist_km, 3)
            except Exception:
                m_dict["distancia_fronteira_km"] = None
                
            matriculas_list.append(m_dict)
            
        return {
            "propriedade": dict(prop),
            "proprietario": dict(owner) if owner else None,
            "matriculas": matriculas_list
        }
    except HTTPException:
        raise
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao obter dados de fronteira: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/propriedades/{prop_id}/atualizar-dados-fronteira")
def post_atualizar_dados_fronteira(prop_id: int, payload: PayloadAtualizarDadosFronteira):
    """Atualiza dados de propriedade, do proprietário principal e das matrículas em lote"""
    verificar_propriedade_arquivada(prop_id)
    try:
        row_lev = execute_query(
            "SELECT id FROM levantamentos WHERE propriedade_id = ? ORDER BY status = 'EM_ANDAMENTO' DESC, id DESC LIMIT 1",
            params=(prop_id,),
            fetch_one=True
        )
        lev_id = row_lev["id"] if row_lev else None
        
        if not lev_id and payload.profissional_id:
            from datetime import date
            data_atual = date.today().strftime("%Y-%m-%d")
            
            with DatabaseManager() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO levantamentos (propriedade_id, profissional_id, data_inicio) VALUES (?, ?, ?)",
                    (prop_id, payload.profissional_id, data_atual)
                )
                lev_id = cursor.lastrowid
                conn.commit()
                
            wm = WorkspaceManager()
            pasta = wm.create_workspace(lev_id)
            execute_query("UPDATE levantamentos SET pasta_projeto = ? WHERE id = ?", params=(pasta, lev_id), commit=True)
            ExportacaoService.gerar_documento_cliente_workspace(lev_id)
            logging.getLogger(__name__).info(f"[FRONTEIRA] Criado levantamento automático ID {lev_id} para a propriedade ID {prop_id}.")

        p = payload.propriedade
        execute_query("""
            UPDATE propriedades 
            SET nome_propriedade = ?, municipio = ?, uf = ?, codigo_car = ?, codigo_ccir = ?
            WHERE id = ?
        """, params=(p.nome_propriedade, p.municipio, p.uf, p.codigo_car, p.codigo_ccir, prop_id), commit=True)
        
        if payload.proprietario:
            o = payload.proprietario
            row_cli = execute_query("SELECT pessoa_id FROM clientes WHERE id = ?", params=(o.id,), fetch_one=True)
            if row_cli:
                pessoa_id = row_cli["pessoa_id"]
                execute_query("""
                    UPDATE pessoas
                    SET nome = ?, cpf_cnpj = ?, rg = ?, estado_civil = ?, regime_bens = ?,
                        nome_conjuge = ?, cpf_conjuge = ?, rg_conjuge = ?
                    WHERE id = ?
                """, params=(o.nome_completo, o.cpf_cnpj if (o.cpf_cnpj and str(o.cpf_cnpj).strip()) else None, o.rg_ie, o.estado_civil, o.regime_bens,
                             o.nome_conjuge, o.cpf_conjuge, o.rg_conjuge, pessoa_id), commit=True)
            
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                UPDATE matriculas 
                SET numero_matricula = ?, itr = ?, area_ha = ?, cri_comarca = ?, 
                    cri_circunscricao = ?, livro_registro = ?, folha_registro = ?
                WHERE id = ? AND propriedade_id = ?
            """, [(m.numero_matricula, m.itr, m.area_ha, m.cri_comarca, m.cri_circunscricao, m.livro_registro, m.folha_registro, m.id, prop_id) for m in payload.matriculas])
            conn.commit()
            
        query_ativos = "SELECT id FROM levantamentos WHERE propriedade_id = ? AND status = 'EM_ANDAMENTO'"
        ativos = execute_query(query_ativos, params=(prop_id,), fetch_all=True)
        wm = WorkspaceManager()
        for at in ativos:
            ExportacaoService.gerar_documento_cliente_workspace(at['id'])
            
        return {
            "sucesso": True, 
            "mensagem": "Dados de fronteira atualizados e sincronizados com sucesso!",
            "levantamento_id": lev_id
        }
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao atualizar dados de fronteira em lote: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

# ── Relatórios de Cartório e Anuências ─────────────────────────────────────────

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/requerimento-cartorio-html", response_class=HTMLResponse)
def get_requerimento_cartorio_html(id: int, matricula_id: int, numero_trt: Optional[str] = None, data_trt: Optional[str] = ""):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_requerimento_cartorio_html(
            lev_id=id,
            matricula_id=matricula_id,
            numero_trt=numero_trt,
            data_trt=data_trt
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "req_cartorio")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/declaracao-responsabilidade-html", response_class=HTMLResponse)
def get_declaracao_responsabilidade_html(id: int, matricula_id: int):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_declaracao_responsabilidade_html(
            lev_id=id,
            matricula_id=matricula_id
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "decl_resp")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/laudo-tecnico-html", response_class=HTMLResponse)
def get_laudo_tecnico_html(id: int, matricula_id: int, numero_trt: Optional[str] = None, data_trt: Optional[str] = "", equipamento: Optional[str] = ""):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_laudo_tecnico_html(
            lev_id=id,
            matricula_id=matricula_id,
            numero_trt=numero_trt,
            data_trt=data_trt,
            equipamento=equipamento
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "laudo_tec")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/termo-responsabilidade-sigef-html", response_class=HTMLResponse)
def get_termo_responsabilidade_sigef_html(id: int, matricula_id: int, numero_trt: Optional[str] = None, data_trt: Optional[str] = ""):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_termo_responsabilidade_sigef_html(
            lev_id=id,
            matricula_id=matricula_id,
            numero_trt=numero_trt,
            data_trt=data_trt
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "termo_sigef")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/manual-proprietario-html", response_class=HTMLResponse)
def get_manual_proprietario_html(id: int, matricula_id: int):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_manual_proprietario_html(
            lev_id=id,
            matricula_id=matricula_id
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "manual_prop")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/declaracao-dispensa-via-html", response_class=HTMLResponse)
def get_declaracao_dispensa_via_html(id: int, matricula_id: int, numero_trt: Optional[str] = None, data_trt: Optional[str] = "", confrontante_id: Optional[int] = None, faixa_dominio_m: Optional[str] = "", faixa_nao_edificante_m: Optional[str] = ""):
    """Declaração/laudo de dispensa de anuência de estrada(s) confrontante(s), para assinatura digital."""
    from services.documentacao.cartorio_generator import CartorioReportGenerator
    from services.documentacao.controle_documentos import aplicar_controle_em_html
    from services.documentacao.erros import ErroDocumento, NaoEncontrado
    try:
        html = CartorioReportGenerator.gerar_declaracao_dispensa_via_html(
            lev_id=id, matricula_id=matricula_id, numero_trt=numero_trt, data_trt=data_trt, confrontante_id=confrontante_id,
            faixa_dominio_m=faixa_dominio_m, faixa_nao_edificante_m=faixa_nao_edificante_m,
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "dispensa_via")
        return HTMLResponse(content=html_ctrl)
    except NaoEncontrado as ne:
        raise HTTPException(status_code=404, detail=str(ne))
    except ErroDocumento as ed:
        raise HTTPException(status_code=422, detail=str(ed))
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao gerar declaração de dispensa de via: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao gerar a declaração de dispensa de anuência.")


@router.get("/levantamentos/{id}/matriculas/{matricula_id}/declaracao-anuencia-desmembramento-html", response_class=HTMLResponse)
def get_declaracao_anuencia_desmembramento_html(id: int, matricula_id: int, codigo_cns: Optional[str] = Query(None), qtd_parcelas: int = Query(3)):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_declaracao_anuencia_desmembramento_html(
            lev_id=id,
            matricula_id=matricula_id,
            codigo_cns=codigo_cns,
            qtd_parcelas=qtd_parcelas
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "anuencia_desmembramento")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/requerimento-averbacao-casamento-html", response_class=HTMLResponse)
def get_requerimento_averbacao_casamento_html(
    id: int, 
    matricula_id: int,
    cliente_id: Optional[int] = Query(None),
    data_celebracao: Optional[str] = Query(None),
    regime_bens: Optional[str] = Query(None),
    cartorio_civil: Optional[str] = Query(None),
    livro: Optional[str] = Query(None),
    folha: Optional[str] = Query(None),
    termo: Optional[str] = Query(None),
    matricula_certidao: Optional[str] = Query(None),
    pacto_antenupcial: Optional[str] = Query(None),
    alteracao_nome: Optional[str] = Query(None),
    numero_oficio: Optional[str] = Query(None),
    nome_conjuge: Optional[str] = Query(None),
    cpf_conjuge: Optional[str] = Query(None),
    rg_conjuge: Optional[str] = Query(None),
    nacionalidade_conjuge: Optional[str] = Query(None),
    profissao_conjuge: Optional[str] = Query(None),
    orgao_rg_requerente: Optional[str] = Query(None),
    orgao_rg_conjuge: Optional[str] = Query(None),
    endereco_conjuge: Optional[str] = Query(None)
):
    """Gera o Requerimento de Averbação de Casamento perante o Registro de Imóveis (LRP 6.015/73)"""
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        params_dict = {
            "data_celebracao": data_celebracao,
            "regime_bens": regime_bens,
            "cartorio_civil": cartorio_civil,
            "livro": livro,
            "folha": folha,
            "termo": termo,
            "matricula_certidao": matricula_certidao,
            "pacto_antenupcial": pacto_antenupcial,
            "alteracao_nome": alteracao_nome,
            "numero_oficio": numero_oficio,
            "nome_conjuge": nome_conjuge,
            "cpf_conjuge": cpf_conjuge,
            "rg_conjuge": rg_conjuge,
            "nacionalidade_conjuge": nacionalidade_conjuge,
            "profissao_conjuge": profissao_conjuge,
            "orgao_rg_requerente": orgao_rg_requerente,
            "orgao_rg_conjuge": orgao_rg_conjuge,
            "endereco_conjuge": endereco_conjuge
        }
        # Filtrar chaves com valor None para não sobrescrever fallbacks
        params_dict = {k: v for k, v in params_dict.items() if v is not None and str(v).strip() != ""}
        
        html = CartorioReportGenerator.gerar_requerimento_averbacao_casamento_html(
            lev_id=id,
            matricula_id=matricula_id,
            cliente_id=cliente_id,
            params=params_dict
        )
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "averbacao_casamento")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/matriculas/{matricula_id}/requerimento-averbacao-casamento-html", response_class=HTMLResponse)
def get_requerimento_averbacao_casamento_matricula_direta_html(
    matricula_id: int,
    cliente_id: Optional[int] = Query(None),
    data_celebracao: Optional[str] = Query(None),
    regime_bens: Optional[str] = Query(None),
    cartorio_civil: Optional[str] = Query(None),
    livro: Optional[str] = Query(None),
    folha: Optional[str] = Query(None),
    termo: Optional[str] = Query(None),
    matricula_certidao: Optional[str] = Query(None),
    pacto_antenupcial: Optional[str] = Query(None),
    alteracao_nome: Optional[str] = Query(None),
    numero_oficio: Optional[str] = Query(None),
    nome_conjuge: Optional[str] = Query(None),
    cpf_conjuge: Optional[str] = Query(None),
    rg_conjuge: Optional[str] = Query(None),
    nacionalidade_conjuge: Optional[str] = Query(None),
    profissao_conjuge: Optional[str] = Query(None),
    orgao_rg_requerente: Optional[str] = Query(None),
    orgao_rg_conjuge: Optional[str] = Query(None),
    endereco_conjuge: Optional[str] = Query(None)
):
    """Gera o Requerimento de Averbação de Casamento diretamente da matrícula, sem necessidade de levantamento técnico ativo."""
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        params_dict = {
            "data_celebracao": data_celebracao,
            "regime_bens": regime_bens,
            "cartorio_civil": cartorio_civil,
            "livro": livro,
            "folha": folha,
            "termo": termo,
            "matricula_certidao": matricula_certidao,
            "pacto_antenupcial": pacto_antenupcial,
            "alteracao_nome": alteracao_nome,
            "numero_oficio": numero_oficio,
            "nome_conjuge": nome_conjuge,
            "cpf_conjuge": cpf_conjuge,
            "rg_conjuge": rg_conjuge,
            "nacionalidade_conjuge": nacionalidade_conjuge,
            "profissao_conjuge": profissao_conjuge,
            "orgao_rg_requerente": orgao_rg_requerente,
            "orgao_rg_conjuge": orgao_rg_conjuge,
            "endereco_conjuge": endereco_conjuge
        }
        params_dict = {k: v for k, v in params_dict.items() if v is not None and str(v).strip() != ""}
        
        html = CartorioReportGenerator.gerar_requerimento_averbacao_casamento_html(
            lev_id=None,
            matricula_id=matricula_id,
            cliente_id=cliente_id,
            params=params_dict
        )
        return HTMLResponse(content=html)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))




@router.get("/levantamentos/{id}/matriculas/{matricula_id}/anuencia-verificar-cpf")
def get_verificar_cpf_anuencia(
    id: int,
    matricula_id: int,
    confrontante_id: Optional[int] = Query(None),
    confrontantes_ids: Optional[str] = Query(None),
):
    try:
        from services.documentacao.cartorio.anuencias import listar_confrontantes_sem_cpf
        pessoas = listar_confrontantes_sem_cpf(
            lev_id=id,
            matricula_id=matricula_id,
            confrontante_id=confrontante_id,
            confrontantes_ids=confrontantes_ids,
        )
        return {"tem_sem_cpf": len(pessoas) > 0, "pessoas_sem_cpf": pessoas}
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/levantamentos/{id}/matriculas/{matricula_id}/confrontantes/{confrontante_id}/anuencia-html", response_class=HTMLResponse)
def get_declaracao_anuencia_html(id: int, matricula_id: int, confrontante_id: int, omitir_cpf_vazio: bool = Query(False)):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_declaracao_anuencia_html(
            lev_id=id,
            matricula_id=matricula_id,
            confrontante_id=confrontante_id,
            omitir_cpf_vazio=omitir_cpf_vazio,
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "anuencia_ind", confrontante_id=confrontante_id)
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/levantamentos/{id}/matriculas/{matricula_id}/confrontantes/{confrontante_id}/anuencia-usufruto-html", response_class=HTMLResponse)
def get_declaracao_anuencia_usufruto_html(id: int, matricula_id: int, confrontante_id: int, omitir_cpf_vazio: bool = Query(False)):
    from services.documentacao.cartorio.usufruto_anuencia import gerar_anexo_usufruto_drl_html
    from services.documentacao.controle_documentos import aplicar_controle_em_html
    from services.documentacao.erros import ErroDocumento, NaoEncontrado
    try:
        html = gerar_anexo_usufruto_drl_html(
            lev_id=id,
            matricula_id=matricula_id,
            confrontante_id=confrontante_id,
            omitir_cpf_vazio=omitir_cpf_vazio,
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "anuencia_usufruto", confrontante_id=confrontante_id)
        return HTMLResponse(content=html_ctrl)
    except NaoEncontrado as ne:
        raise HTTPException(status_code=404, detail=str(ne))
    except ErroDocumento as ed:
        raise HTTPException(status_code=422, detail=str(ed))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/confrontantes/{confrontante_id}/preview-divisa")
def get_preview_divisa_confrontante(id: int, matricula_id: int, confrontante_id: int):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        return CartorioReportGenerator.obter_preview_divisa_confrontante(
            lev_id=id,
            matricula_id=matricula_id,
            confrontante_id=confrontante_id
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/anuencia-lote-html", response_class=HTMLResponse)
def get_declaracao_anuencia_lote_html(id: int, matricula_id: int, confrontantes_ids: Optional[str] = Query(None), omitir_cpf_vazio: bool = Query(False)):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_declaracao_anuencia_lote_html(
            lev_id=id,
            matricula_id=matricula_id,
            confrontantes_ids=confrontantes_ids,
            omitir_cpf_vazio=omitir_cpf_vazio,
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "anuencia_lote")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/documentos/gerar-requerimento", response_class=HTMLResponse)
def gerar_requerimento(id: int, matricula_id: int):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        html = CartorioReportGenerator.gerar_requerimento_cartorio_html(id, matricula_id)
        html_ctrl, _ = aplicar_controle_em_html(html, id, matricula_id, "req_cartorio")
        return HTMLResponse(content=html_ctrl)
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/levantamentos/{id}/documentos/anuencias/{confrontante_id}/pdf", response_class=HTMLResponse)
def gerar_termo_anuencia_na_matricula(id: int, confrontante_id: int, omitir_cpf_vazio: bool = Query(False)):
    try:
        from services.documentacao.cartorio_generator import CartorioReportGenerator
        from services.documentacao.controle_documentos import aplicar_controle_em_html
        row_mat = execute_query(
            "SELECT matricula_id FROM segmentos WHERE levantamento_id = ? AND confrontante_id = ? LIMIT 1",
            params=(id, confrontante_id),
            fetch_one=True
        )
        if not row_mat or not row_mat["matricula_id"]:
            raise HTTPException(status_code=404, detail="Nenhum segmento vinculado a este confrontante para gerar a anuência.")
        html = CartorioReportGenerator.gerar_declaracao_anuencia_html(
            id, row_mat["matricula_id"], confrontante_id, omitir_cpf_vazio=omitir_cpf_vazio
        )
        html_ctrl, _ = aplicar_controle_em_html(html, id, row_mat["matricula_id"], "anuencia_ind", confrontante_id=confrontante_id)
        return HTMLResponse(content=html_ctrl)
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

EXTENSOES_ANUENCIA_ASSINADA = {".pdf", ".jpg", ".jpeg", ".png"}

@router.post("/levantamentos/{id}/documentos/anuencias/{confrontante_id}/upload")
async def upload_anuencia_assinada(id: int, confrontante_id: int, file: UploadFile = File(...)):
    """Recebe o termo assinado digitalizado, registra a anuência como ASSINADA e marca as divisas do confrontante."""
    verificar_levantamento_arquivado(id)
    try:
        extensao = Path(file.filename).suffix.lower() if file.filename else ".pdf"
        if extensao not in EXTENSOES_ANUENCIA_ASSINADA:
            raise HTTPException(status_code=400, detail="Formato não aceito. Envie o termo assinado em PDF, JPG ou PNG.")

        pertence = execute_query(
            "SELECT 1 FROM confrontantes WHERE id = ? AND levantamento_id = ?",
            params=(confrontante_id, id), fetch_one=True
        )
        if not pertence:
            raise HTTPException(status_code=404, detail="Confrontante não encontrado neste levantamento.")

        wm = WorkspaceManager()
        folder = wm.get_levantamento_folder(id)
        pasta_anuencias = folder / "Documentos" / "Anuancias"
        pasta_anuencias.mkdir(parents=True, exist_ok=True)

        row_mat = execute_query(
            """
            SELECT m.numero_matricula
            FROM segmentos s
            JOIN matriculas m ON s.matricula_id = m.id
            WHERE s.confrontante_id = ? AND s.levantamento_id = ?
            LIMIT 1
            """,
            params=(confrontante_id, id),
            fetch_one=True
        )
        matricula_num = row_mat["numero_matricula"] if (row_mat and row_mat["numero_matricula"]) else "SEM_MATRICULA"
        matricula_num = re.sub(r"[^\w.-]", "_", str(matricula_num))

        caminho_salvo = pasta_anuencias / f"anuencia_matricula_{matricula_num}_{confrontante_id}_assinado{extensao}"
        with open(caminho_salvo, "wb") as buffer:
            buffer.write(await file.read())

        with DatabaseManager() as conn:
            registrar_termo_assinado(conn.cursor(), id, confrontante_id, str(caminho_salvo))
            conn.commit()

        return {"message": "Anuência assinada arquivada e registrada com sucesso.", "caminho_fisico": str(caminho_salvo)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/levantamentos/{id}/documentos/anuencias/{confrontante_id}/download")
def download_anuencia_assinada(id: int, confrontante_id: int):
    """Permite baixar ou visualizar o termo assinado digitalizado com resolução portátil de caminhos."""
    row = execute_query(
        "SELECT caminho_documento_assinado FROM anuencias_confrontantes WHERE levantamento_id = ? AND confrontante_id = ?",
        params=(id, confrontante_id), fetch_one=True
    )
    if not row or not row["caminho_documento_assinado"]:
        raise HTTPException(status_code=404, detail="Nenhum termo assinado arquivado para este confrontante.")
    file_path = Path(row["caminho_documento_assinado"])
    if not file_path.exists():
        wm = WorkspaceManager()
        folder = wm.get_levantamento_folder(id)
        fallback = folder / "Documentos" / "Anuancias" / file_path.name
        if fallback.exists():
            file_path = fallback
        else:
            raise HTTPException(status_code=404, detail="Arquivo físico do termo assinado não localizado no disco.")
    disposition = "inline" if file_path.suffix.lower() == ".pdf" else "attachment"
    return FileResponse(str(file_path), filename=file_path.name, content_disposition_type=disposition)

@router.get("/levantamentos/{id}/documentos/status-cartorio")
def status_cartorio(id: int):
    """Consolida um relatório completo de pendências civis, de CRI e de confrontantes para dar entrada no cartório"""
    try:
        lev_row = execute_query(
            "SELECT l.*, p.nome_propriedade FROM levantamentos l JOIN propriedades p ON l.propriedade_id = p.id WHERE l.id = ?",
            params=(id,), fetch_one=True
        )
        if not lev_row: 
            raise HTTPException(status_code=404, detail="Levantamento não localizado.")
        lev = dict(lev_row)
        prop_id = lev["propriedade_id"]
        
        clientes_prop = execute_query(
            """
            SELECT p.nome, p.cpf_cnpj, p.rg, p.endereco_completo
            FROM propriedade_clientes pc
            JOIN clientes c ON pc.cliente_id = c.id
            JOIN pessoas p ON c.pessoa_id = p.id
            WHERE pc.propriedade_id = ?
            """,
            params=(prop_id,), fetch_all=True
        )
        clientes_qualificados = True
        proprietarios_pendencias = []
        for c in clientes_prop:
            civil = dict(c)
            if not civil.get("cpf_cnpj") or not civil.get("endereco_completo") or not civil.get("rg"):
                clientes_qualificados = False
                proprietarios_pendencias.append(f"Proprietário {civil.get('nome')} com qualificação civil incompleta.")

        matriculas_prop = execute_query("SELECT * FROM matriculas WHERE propriedade_id = ?", params=(prop_id,), fetch_all=True)
        matriculas_qualificadas = True
        matriculas_pendencias = []
        for m in matriculas_prop:
            mat = dict(m)
            if not mat.get("cri_comarca") or not mat.get("cri_circunscricao") or not mat.get("livro_registro") or not mat.get("folha_registro"):
                matriculas_qualificadas = False
                matriculas_pendencias.append(f"Matrícula {mat.get('numero_matricula')} sem metadados do CRI definidos.")
                
        # Só entram os confrontantes que de fato têm divisa no levantamento (os demais são cadastros soltos).
        confrontantes = execute_query(
            """
            SELECT c.id,
                   COALESCE(NULLIF(TRIM(c.nome), ''), p.nome, 'Confrontante ' || c.id) AS nome,
                   COUNT(s.id) AS qtd_divisas,
                   COALESCE(SUM(CASE WHEN s.anuencia_assinada = 1 THEN 1 ELSE 0 END), 0) AS assinadas
            FROM confrontantes c
            LEFT JOIN pessoas p ON c.pessoa_id = p.id
            JOIN segmentos s ON s.confrontante_id = c.id AND s.levantamento_id = c.levantamento_id
            JOIN pontos pi ON pi.id = s.ponto_inicio_id
            JOIN pontos pf ON pf.id = s.ponto_fim_id
            WHERE c.levantamento_id = ?
              AND (s.origem_homologada = 1 OR (pi.origem_homologada = 1 AND pf.origem_homologada = 1))
            GROUP BY c.id
            """,
            params=(id,), fetch_all=True
        )
        with DatabaseManager() as conn:
            registrados = mapa_status_registrado(conn.cursor(), id)
            do_proprietario = ids_confrontantes_do_proprietario(conn.cursor(), id)

        conf_total = 0
        conf_assinados = 0
        conf_dispensados = 0
        conf_pendentes_nomes = []

        for c in confrontantes:
            status_anu = status_efetivo(registrados.get(c["id"]), c["nome"], c["qtd_divisas"], c["assinadas"], c["id"] in do_proprietario)
            if status_anu == STATUS_DISPENSADO:
                conf_dispensados += 1
                continue
            conf_total += 1
            if status_anu == STATUS_ASSINADO:
                conf_assinados += 1
            else:
                conf_pendentes_nomes.append(c["nome"])

        sem_confrontante = execute_query(
            """SELECT COUNT(*) AS n FROM segmentos s
               JOIN pontos pi ON pi.id = s.ponto_inicio_id
               JOIN pontos pf ON pf.id = s.ponto_fim_id
               WHERE s.levantamento_id = ? AND s.confrontante_id IS NULL
               AND (s.origem_homologada = 1 OR (pi.origem_homologada = 1 AND pf.origem_homologada = 1))""",
            params=(id,), fetch_one=True
        )["n"]

        pronto = (
            clientes_qualificados and matriculas_qualificadas
            and conf_total > 0 and conf_assinados == conf_total and sem_confrontante == 0
        )

        pendencias = proprietarios_pendencias + matriculas_pendencias
        for nome in conf_pendentes_nomes:
            pendencias.append(f"Falta assinatura do Termo de Anuência de {nome}.")
        if sem_confrontante:
            pendencias.append(f"{sem_confrontante} divisa(s) sem confrontante definido.")
        if conf_total == 0 and sem_confrontante == 0:
            pendencias.append("Nenhum confrontante vinculado às divisas do levantamento.")
            
        return {
            "levantamento_id": id,
            "propriedade": lev["nome_propriedade"],
            "proprietarios_qualificados": clientes_qualificados,
            "matriculas_qualificadas": matriculas_qualificadas,
            "confrontantes_totais": conf_total,
            "confrontantes_assinados": conf_assinados,
            "confrontantes_dispensados": conf_dispensados,
            "confrontantes_pendentes": conf_pendentes_nomes,
            "pronto_para_registro": pronto,
            "pendencias_cartorio": pendencias
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ── Arquivos e Consolidações da Propriedade ────────────────────────────────────

@router.get("/propriedades/{prop_id}/arquivos")
def get_arquivos_propriedade(prop_id: int):
    try:
        docs_dir = Path(EXPORT_BASE_FOLDER) / "Propriedades" / f"Prop_{prop_id}" / "Documentos"
        if not docs_dir.exists():
            return {"Documentos": []}
            
        arquivos = []
        for f in docs_dir.glob("*.docx"):
            if f.is_file():
                stat_info = f.stat()
                modificado = datetime.datetime.fromtimestamp(stat_info.st_mtime).strftime("%d/%m/%Y %H:%M")
                tamanho_kb = max(1, round(stat_info.st_size / 1024))
                arquivos.append({
                    "nome": f.name,
                    "tamanho": f"{tamanho_kb} KB",
                    "modificado": modificado
                })
        return {"Documentos": arquivos}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/propriedades/{prop_id}/arquivos/download")
def download_arquivo_propriedade(prop_id: int, nome: str):
    try:
        safe_name = re.sub(r'[\\/*?:"<>|]', "", nome)
        file_path = Path(EXPORT_BASE_FOLDER) / "Propriedades" / f"Prop_{prop_id}" / "Documentos" / safe_name
        
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="Arquivo não localizado no workspace da propriedade.")
            
        return FileResponse(
            path=str(file_path),
            filename=safe_name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/levantamentos/{id}/consolidar-pontos")
def endpoint_consolidar_pontos(id: int):
    verificar_levantamento_arquivado(id)
    try:
        wm = WorkspaceManager()
        caminho_arquivo = ExportacaoService.consolidar_pontos_levantamento(id)
        return {
            "success": True,
            "message": "Pontos consolidados com coordenadas UTM corrigidas e confrontantes mapeados com sucesso!",
            "arquivo": "PONTOS_CONSOLIDADOS_UTM.csv",
            "caminho_completo": caminho_arquivo
        }
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/levantamentos/{id}/exportar-planilha-sigef")
def endpoint_exportar_planilha_sigef(id: int):
    verificar_levantamento_arquivado(id)
    try:
        caminho, avisos = ExportacaoService.gerar_planilha_sigef(id)
        return {
            "success": True,
            "message": "Planilha SIGEF (.ods) gerada com sucesso!",
            "arquivo": "PLANILHA_SIGEF.ods",
            "caminho_completo": caminho,
            "avisos": avisos,
        }
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=400, detail=str(e))

# ── Exportação de Shapefile (.ZIP) ─────────────────────────────────────────────

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/exportar-shapefile")
def exportar_shapefile_endpoint(id: int, matricula_id: int):
    try:
        from services.documentacao.shape_exporter import ShapefileExporter
        zip_bytes = ShapefileExporter.exportar_matricula_zip(id, matricula_id)
        
        headers = {
            "Content-Disposition": f'attachment; filename="matricula_{matricula_id}_shapefile.zip"'
        }
        return Response(content=zip_bytes, media_type="application/zip", headers=headers)
    except ValueError as val_err:
        raise HTTPException(status_code=400, detail=str(val_err))
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao exportar Shapefile: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Erro interno ao gerar o Shapefile: {str(e)}")


# ── Controle de Versão, Hash e Dossiê em Lote ──────────────────────────────────

class PayloadRegistrarImpressao(BaseModel):
    tipo_peca: str
    hash_conteudo: str
    confrontante_id: Optional[int] = None
    codigo_documento: Optional[str] = None
    lote_id: Optional[str] = None
    itens_lote: Optional[List[dict]] = None
    emitido_por: Optional[str] = "Operador"


class PayloadGerarPdf(BaseModel):
    html: str
    nome: Optional[str] = "documento"


@router.post("/documentos/gerar-pdf")
def post_gerar_pdf(payload: PayloadGerarPdf):
    """Converte o HTML do documento aberto em PDF (Edge/Chrome headless) e devolve o arquivo."""
    try:
        from services.documentacao.pdf_service import html_para_pdf
        pdf = html_para_pdf(payload.html)
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao gerar PDF: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Não foi possível gerar o PDF: {e}")
    nome = re.sub(r"[^\w.\- ]+", "_", payload.nome or "documento").strip() or "documento"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nome}.pdf"'})


@router.get("/levantamentos/{id}/matriculas/{matricula_id}/documentos/status-controle")
def get_status_controle_documentos(id: int, matricula_id: int):
    """Retorna o status de impressão e integridade (atualizado vs. desatualizado vs. nunca impresso) por matrícula."""
    try:
        from services.documentacao.controle_documentos import obter_painel_controle_matricula
        return obter_painel_controle_matricula(id, matricula_id)
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao obter controle de documentos: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao consultar o controle de versão dos documentos.")


@router.post("/levantamentos/{id}/matriculas/{matricula_id}/documentos/registrar-impressao")
def post_registrar_impressao(id: int, matricula_id: int, payload: PayloadRegistrarImpressao):
    """Registra a impressão efetiva de uma peça (ou lote/dossiê). Visualizar em preview não chama esta rota."""
    try:
        from services.documentacao.controle_documentos import registrar_impressao_ou_lote
        return registrar_impressao_ou_lote(
            lev_id=id,
            matricula_id=matricula_id,
            tipo_peca=payload.tipo_peca,
            hash_conteudo=payload.hash_conteudo,
            confrontante_id=payload.confrontante_id,
            codigo_documento=payload.codigo_documento,
            lote_id=payload.lote_id,
            itens_lote=payload.itens_lote,
            emitido_por=payload.emitido_por or "Operador",
        )
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao registrar impressão: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao registrar impressão do documento.")


@router.delete("/levantamentos/{id}/matriculas/{matricula_id}/documentos/registros/{registro_id}")
def delete_cancelar_registro_impressao(id: int, matricula_id: int, registro_id: int):
    """Desfaz/cancela um registro de impressão caso o usuário tenha cancelado no diálogo do navegador."""
    try:
        from services.documentacao.controle_documentos import cancelar_registro_impressao
        ok = cancelar_registro_impressao(registro_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Registro de impressão não encontrado.")
        return {"success": True, "id": registro_id, "status": "CANCELADO"}
    except HTTPException:
        raise
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao cancelar registro de impressão: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao cancelar registro de impressão.")


@router.get("/levantamentos/{id}/matriculas/{matricula_id}/dossie-lote-html", response_class=HTMLResponse)
def get_dossie_lote_html(
    id: int,
    matricula_id: int,
    pecas: Optional[str] = Query(None, description="Lista separada por vírgula de tipos de peças"),
    incluir_anuencias: bool = Query(True),
    numero_trt: Optional[str] = Query(None),
    data_trt: Optional[str] = Query(""),
    omitir_cpf_vazio: bool = Query(False),
):
    """Gera o Dossiê Completo / Seletivo (Folha de Conferência + peças em sequência) pronto para impressão."""
    from services.documentacao.erros import ErroDocumento, NaoEncontrado
    from services.documentacao.controle_documentos import gerar_dossie_lote_html
    try:
        pecas_list = [p.strip() for p in pecas.split(",") if p.strip()] if pecas else None
        html = gerar_dossie_lote_html(
            lev_id=id,
            matricula_id=matricula_id,
            pecas_tipos=pecas_list,
            incluir_anuencias=incluir_anuencias,
            numero_trt=numero_trt,
            data_trt=data_trt or "",
            omitir_cpf_vazio=omitir_cpf_vazio,
        )
        return HTMLResponse(content=html)
    except NaoEncontrado as ne:
        raise HTTPException(status_code=404, detail=str(ne))
    except ErroDocumento as ed:
        raise HTTPException(status_code=422, detail=str(ed))
    except Exception as e:
        logging.getLogger(__name__).error(f"Erro ao gerar dossiê em lote: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Erro interno ao montar o dossiê de impressão.")
