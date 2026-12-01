"""
routes/desenhos.py — Endpoints da entidade `desenhos` (geometrias compartilháveis entre matrículas).
"""

import os
from typing import List, Optional
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from config import EXPORT_BASE_FOLDER
from database.connection import execute_query
from routes.deps import verificar_propriedade_arquivada
from services.documentacao.exportacao_service import ExportacaoService
from services.gestores.desenho_manager import (
    DesenhoErro,
    atualizar_desenho,
    definir_documento_sigef_desenho,
    desvincular_matricula_do_desenho,
    listar_desenhos_da_propriedade,
    listar_desenhos_do_levantamento,
    obter_caminhos_sigef_desenho,
    vincular_matriculas_ao_desenho,
)
from services.gestores.historico_arquivos_service import calcular_sha256_bytes, registrar_arquivo_enviado
from services.gestores.matricula_manager import listar_levantamentos_ativos

router = APIRouter(tags=["Desenhos & Glebas"])


class PayloadVincularDesenho(BaseModel):
    matricula_ids: List[int]
    desenho_id: Optional[int] = None
    nome: Optional[str] = None
    acao_conflito: Optional[str] = None


class PayloadAtualizarDesenho(BaseModel):
    nome: Optional[str] = None
    codigo_sigef: Optional[str] = None
    area_sigef_ha: Optional[float] = None


class PayloadDesvincularMatricula(BaseModel):
    copiar_geometria: bool = False


def _regerar_documentos_ativos(propriedade_id: int) -> None:
    for lev_id in listar_levantamentos_ativos(propriedade_id):
        ExportacaoService.gerar_documento_cliente_workspace(lev_id)


def _erro_resposta(e: DesenhoErro):
    if e.detalhes:
        return JSONResponse(status_code=e.status, content={"detail": e.mensagem, **e.detalhes})
    raise HTTPException(status_code=e.status, detail=e.mensagem)


@router.get("/propriedades/{prop_id}/desenhos")
def get_desenhos_propriedade(prop_id: int):
    try:
        return listar_desenhos_da_propriedade(prop_id)
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/levantamentos/{lev_id}/desenhos")
def get_desenhos_levantamento(lev_id: int):
    try:
        return listar_desenhos_do_levantamento(lev_id)
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/desenhos/vincular")
def post_vincular_matriculas_desenho(payload: PayloadVincularDesenho):
    try:
        res = vincular_matriculas_ao_desenho(
            matricula_ids=payload.matricula_ids,
            desenho_id=payload.desenho_id,
            nome=payload.nome,
            acao_conflito=payload.acao_conflito,
        )
        _regerar_documentos_ativos(res["propriedade_id"])
        return res
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/desenhos/{desenho_id}")
def put_atualizar_desenho(desenho_id: int, payload: PayloadAtualizarDesenho):
    try:
        res = atualizar_desenho(desenho_id, payload.model_dump(exclude_unset=True))
        _regerar_documentos_ativos(res["propriedade_id"])
        return res
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


_SIGEF_DOC_DESENHO = {
    "memorial": ("Memorial_SIGEF", "Memorial Descritivo Oficial (SIGEF)", "MEMORIAL_SIGEF"),
    "mapa": ("Mapa_SIGEF", "Mapa / Planta Oficial (SIGEF)", "MAPA_SIGEF"),
}


def _validar_tipo_sigef_desenho(tipo: str) -> tuple[str, str, str, str]:
    chave = (tipo or "").strip().lower()
    if chave not in _SIGEF_DOC_DESENHO:
        raise HTTPException(status_code=400, detail="Tipo de documento SIGEF inválido. Use 'memorial' ou 'mapa'.")
    sufixo, titulo, tipo_hist = _SIGEF_DOC_DESENHO[chave]
    return chave, sufixo, titulo, tipo_hist


@router.post("/desenhos/{desenho_id}/sigef/{tipo}")
async def upload_desenho_doc_sigef(desenho_id: int, tipo: str, file: UploadFile = File(...)):
    """Anexa o Memorial Descritivo Oficial ou Mapa/Planta Oficial do SIGEF diretamente ao desenho/gleba."""
    try:
        chave, sufixo, titulo, tipo_hist = _validar_tipo_sigef_desenho(tipo)
        row = execute_query("SELECT id, propriedade_id, nome FROM desenhos WHERE id = ?", params=(desenho_id,), fetch_one=True)
        if not row:
            raise HTTPException(status_code=404, detail="Desenho não encontrado.")
        prop_id = int(row["propriedade_id"])
        verificar_propriedade_arquivada(prop_id)

        ext = os.path.splitext(file.filename or "")[1].lower() or ".pdf"
        if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
            raise HTTPException(status_code=400, detail="Formato inválido. Envie PDF ou imagem (PNG, JPG, WEBP, TIF).")

        prop_folder = os.path.join(EXPORT_BASE_FOLDER, "Propriedades", f"Prop_{prop_id}")
        os.makedirs(prop_folder, exist_ok=True)
        filepath_dest = os.path.join(prop_folder, f"Desenho_{desenho_id}_{sufixo}{ext}")

        content = await file.read()
        with open(filepath_dest, "wb") as buffer:
            buffer.write(content)

        definir_documento_sigef_desenho(desenho_id, chave, filepath_dest)
        try:
            prop_row = execute_query("SELECT nome_propriedade FROM propriedades WHERE id = ?", params=(prop_id,), fetch_one=True)
            nome_prop = prop_row["nome_propriedade"] if prop_row else f"Propriedade #{prop_id}"
            registrar_arquivo_enviado(
                nome_arquivo=file.filename or os.path.basename(filepath_dest),
                sha256=calcular_sha256_bytes(content),
                tamanho_bytes=len(content),
                categoria="MATRICULA",
                tipo_documento=tipo_hist,
                entidade_tipo="desenho",
                entidade_id=desenho_id,
                entidade_nome=f"{row['nome'] or f'Desenho #{desenho_id}'} — {nome_prop}",
                origem_envio="UI_UPLOAD",
                caminho_arquivado=filepath_dest,
                resumo_extracao=titulo,
            )
        except Exception:
            pass
        return {"sucesso": True, "tipo": chave, "message": f"{titulo} anexado ao desenho com sucesso!", "caminho": filepath_dest}
    except HTTPException:
        raise
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/desenhos/{desenho_id}/sigef/{tipo}")
def download_desenho_doc_sigef(desenho_id: int, tipo: str, download: bool = False):
    chave, _, titulo, _ = _validar_tipo_sigef_desenho(tipo)
    caminhos = obter_caminhos_sigef_desenho(desenho_id)
    path = caminhos.get(chave)
    if not path or not os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"{titulo} não encontrado para este desenho.")
    disposition = "attachment" if download else "inline"
    return FileResponse(path, filename=os.path.basename(path), content_disposition_type=disposition)


@router.delete("/desenhos/{desenho_id}/sigef/{tipo}")
def delete_desenho_doc_sigef(desenho_id: int, tipo: str):
    chave, _, titulo, _ = _validar_tipo_sigef_desenho(tipo)
    row = execute_query("SELECT propriedade_id FROM desenhos WHERE id = ?", params=(desenho_id,), fetch_one=True)
    if not row:
        raise HTTPException(status_code=404, detail="Desenho não encontrado.")
    verificar_propriedade_arquivada(int(row["propriedade_id"]))
    caminhos = obter_caminhos_sigef_desenho(desenho_id)
    path = caminhos.get(chave)
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
    definir_documento_sigef_desenho(desenho_id, chave, None)
    return {"sucesso": True, "message": f"{titulo} removido do desenho com sucesso."}


@router.post("/matriculas/{mid}/desvincular-desenho")
def post_desvincular_matricula(mid: int, payload: Optional[PayloadDesvincularMatricula] = None):
    try:
        copiar = bool(payload.copiar_geometria) if payload else False
        res = desvincular_matricula_do_desenho(mid, copiar_geometria=copiar)
        from database.connection import execute_query
        row = execute_query("SELECT propriedade_id FROM matriculas WHERE id = ?", params=(mid,), fetch_one=True)
        if row:
            _regerar_documentos_ativos(int(row["propriedade_id"]))
        return res
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
