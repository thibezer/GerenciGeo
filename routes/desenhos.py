"""
routes/desenhos.py — Endpoints da entidade `desenhos` (geometrias compartilháveis entre matrículas).
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from services.documentacao.exportacao_service import ExportacaoService
from services.gestores.desenho_manager import (
    DesenhoErro,
    desvincular_matricula_do_desenho,
    listar_desenhos_da_propriedade,
    listar_desenhos_do_levantamento,
    renomear_desenho,
    vincular_matriculas_ao_desenho,
)
from services.gestores.matricula_manager import listar_levantamentos_ativos

router = APIRouter(tags=["Desenhos & Glebas"])


class PayloadVincularDesenho(BaseModel):
    matricula_ids: List[int]
    desenho_id: Optional[int] = None
    nome: Optional[str] = None
    acao_conflito: Optional[str] = None


class PayloadRenomearDesenho(BaseModel):
    nome: Optional[str] = None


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
def put_renomear_desenho(desenho_id: int, payload: PayloadRenomearDesenho):
    try:
        res = renomear_desenho(desenho_id, payload.nome)
        _regerar_documentos_ativos(res["propriedade_id"])
        return res
    except DesenhoErro as e:
        return _erro_resposta(e)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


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
