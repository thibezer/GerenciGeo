import os
import io
import csv
import html
import json
import logging
import zipfile
import xml.etree.ElementTree as ET
from typing import Optional, List
from fastapi import APIRouter, HTTPException, UploadFile, File, Query
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from database.connection import DatabaseManager, execute_query
from routes.deps import verificar_levantamento_arquivado, exigir_vinculos_do_levantamento
from services.gestores.anuencia_status import (
    STATUS_DISPENSADO,
    definir_dispensa,
    ids_confrontantes_do_proprietario,
    mapa_status_registrado,
    sincronizar_assinatura,
    status_efetivo,
)
from services.documentacao.cartorio.qualificacao import normalizar_representantes
from services.geodesia.elipsoide import calcular_distancia_elipsoidal_m
from utils.geodesia_parser import (
    extract_codigo_parts,
    parse_num_robust,
    parse_wkt_point,
    parse_wkt_linestring,
    parse_wkt_geometry,
    resolver_coordenadas_robust,
    detect_csv_delimiter,
)

router = APIRouter(tags=["Confrontantes & Segmentos"])

# ── Modelos ────────────────────────────────────────────────────────────────────

class CoproprietarioCreate(BaseModel):
    id: Optional[int] = None
    nome: str
    cpf_cnpj: Optional[str] = None
    rg: Optional[str] = None
    genero: Optional[str] = 'M'
    nacionalidade: Optional[str] = 'brasileiro(a)'
    profissao: Optional[str] = None
    estado_civil: Optional[str] = None
    regime_bens: Optional[str] = None
    endereco_completo: Optional[str] = None
    nome_conjuge: Optional[str] = None
    cpf_conjuge: Optional[str] = None
    rg_conjuge: Optional[str] = None
    genero_conjuge: Optional[str] = 'F'
    nacionalidade_conjuge: Optional[str] = 'brasileiro(a)'
    profissao_conjuge: Optional[str] = None
    assina: Optional[bool] = True
    conjuge_assina: Optional[bool] = True


class EnvolvidoUsufrutoItem(BaseModel):
    papel: str = "DONATARIO"
    nome: str
    cpf_cnpj: Optional[str] = None
    rg: Optional[str] = None
    rg_orgao: Optional[str] = None
    rg_uf: Optional[str] = None
    genero: Optional[str] = "M"
    nacionalidade: Optional[str] = "brasileiro(a)"
    profissao: Optional[str] = None
    estado_civil: Optional[str] = None
    regime_bens: Optional[str] = None
    endereco_completo: Optional[str] = None
    nome_conjuge: Optional[str] = None
    cpf_conjuge: Optional[str] = None
    rg_conjuge: Optional[str] = None
    rg_orgao_conjuge: Optional[str] = None
    rg_uf_conjuge: Optional[str] = None
    genero_conjuge: Optional[str] = "F"
    nacionalidade_conjuge: Optional[str] = "brasileiro(a)"
    profissao_conjuge: Optional[str] = None
    assina: Optional[bool] = True
    conjuge_assina: Optional[bool] = True
    ordem: Optional[int] = None
    observacao: Optional[str] = None


class EnvolvidosUsufrutoPayload(BaseModel):
    envolvidos: List[EnvolvidoUsufrutoItem] = []

class ConfrontanteCreate(BaseModel):
    nome: str
    cpf_cnpj: Optional[str] = None
    tipo_relacao: Optional[str] = None
    rg: Optional[str] = None
    genero: Optional[str] = None
    nacionalidade: Optional[str] = None
    profissao: Optional[str] = None
    estado_civil: Optional[str] = None
    regime_bens: Optional[str] = None
    endereco_completo: Optional[str] = None
    nome_conjuge: Optional[str] = None
    cpf_conjuge: Optional[str] = None
    rg_conjuge: Optional[str] = None
    genero_conjuge: Optional[str] = None
    nacionalidade_conjuge: Optional[str] = None
    profissao_conjuge: Optional[str] = None
    matricula_imovel: Optional[str] = None
    cns_confrontante: Optional[str] = None # ADICIONADO PARA AMARRAÇÃO MANUAL
    nome_propriedade: Optional[str] = None
    codigo_incra_imovel: Optional[str] = None
    lote: Optional[str] = None
    coproprietarios: Optional[List[CoproprietarioCreate]] = []
    # Usufruto/doação da nua propriedade: None = não mexe; lista (mesmo vazia) substitui os envolvidos salvos.
    usufruto_envolvidos: Optional[List[EnvolvidoUsufrutoItem]] = None
    representante: Optional[dict] = None  # legado (um só); use `representantes`
    representantes: Optional[List[dict]] = None
    titular_assina: Optional[bool] = True
    conjuge_assina: Optional[bool] = True

def _representantes_json(c) -> Optional[str]:
    """Serializa os representantes legais (lista; aceita o campo legado `representante`) ou None se vazio."""
    reps = normalizar_representantes(c.representantes if c.representantes is not None else c.representante)
    return json.dumps(reps, ensure_ascii=False) if reps else None


def _salvar_usufruto_na_transacao(cursor, confrontante_id: int, c: "ConfrontanteCreate"):
    """Grava os envolvidos de usufruto na mesma transação do confrontante (papel inválido -> 422)."""
    if c.usufruto_envolvidos is None:
        return
    from services.documentacao.cartorio.usufruto_anuencia import salvar_envolvidos_usufruto_transacao
    from services.documentacao.erros import ErroDocumento
    dados = [i.model_dump() if hasattr(i, "model_dump") else i.dict() for i in c.usufruto_envolvidos]
    try:
        salvar_envolvidos_usufruto_transacao(cursor, confrontante_id, dados)
    except ErroDocumento as ed:
        raise HTTPException(status_code=422, detail=str(ed))


def salvar_coproprietarios_transacao(cursor, confrontante_id: int, coproprietarios: list):
    cursor.execute("DELETE FROM confrontante_coproprietarios WHERE confrontante_id = ?", (confrontante_id,))
    lista_json = []
    for cp in (coproprietarios or []):
        cp_dict = cp.model_dump() if hasattr(cp, 'model_dump') else (cp.dict() if hasattr(cp, 'dict') else dict(cp))
        nome_cp = (cp_dict.get("nome") or "").strip()
        if not nome_cp:
            continue
        
        cpf_cp_norm = cp_dict.get("cpf_cnpj") if (cp_dict.get("cpf_cnpj") and str(cp_dict.get("cpf_cnpj")).strip()) else None
        cpf_cp_limpo = "".join(char for char in cpf_cp_norm if char.isdigit()) if cpf_cp_norm else ""
        
        pessoa_cp_id = None
        if cpf_cp_limpo:
            cursor.execute("SELECT id FROM pessoas WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ?", (cpf_cp_limpo,))
            row_cp_p = cursor.fetchone()
            if row_cp_p:
                pessoa_cp_id = row_cp_p[0]
                cursor.execute("""
                    UPDATE pessoas
                    SET nome = ?, rg = ?, genero = ?, nacionalidade = ?, profissao = ?, estado_civil = ?,
                        regime_bens = ?, endereco_completo = ?, nome_conjuge = ?,
                        cpf_conjuge = ?, rg_conjuge = ?, genero_conjuge = ?,
                        nacionalidade_conjuge = ?, profissao_conjuge = ?
                    WHERE id = ?
                """, (nome_cp, cp_dict.get("rg"), cp_dict.get("genero") or 'M', cp_dict.get("nacionalidade") or 'brasileiro(a)',
                      cp_dict.get("profissao"), cp_dict.get("estado_civil"), cp_dict.get("regime_bens"),
                      cp_dict.get("endereco_completo"), cp_dict.get("nome_conjuge"), cp_dict.get("cpf_conjuge"),
                      cp_dict.get("rg_conjuge"), cp_dict.get("genero_conjuge") or 'F',
                      cp_dict.get("nacionalidade_conjuge") or 'brasileiro(a)', cp_dict.get("profissao_conjuge"), pessoa_cp_id))
            else:
                cursor.execute("""
                    INSERT INTO pessoas (
                        nome, cpf_cnpj, rg, genero, nacionalidade, profissao, estado_civil, regime_bens,
                        endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge, genero_conjuge,
                        nacionalidade_conjuge, profissao_conjuge
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (nome_cp, cpf_cp_norm, cp_dict.get("rg"), cp_dict.get("genero") or 'M',
                      cp_dict.get("nacionalidade") or 'brasileiro(a)', cp_dict.get("profissao"),
                      cp_dict.get("estado_civil"), cp_dict.get("regime_bens"), cp_dict.get("endereco_completo"),
                      cp_dict.get("nome_conjuge"), cp_dict.get("cpf_conjuge"), cp_dict.get("rg_conjuge"),
                      cp_dict.get("genero_conjuge") or 'F', cp_dict.get("nacionalidade_conjuge") or 'brasileiro(a)',
                      cp_dict.get("profissao_conjuge")))
                pessoa_cp_id = cursor.lastrowid
                
        cursor.execute("""
            INSERT INTO confrontante_coproprietarios (
                confrontante_id, pessoa_id, nome, cpf_cnpj, rg, genero, nacionalidade, profissao,
                estado_civil, regime_bens, endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge,
                genero_conjuge, nacionalidade_conjuge, profissao_conjuge, assina, conjuge_assina
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (confrontante_id, pessoa_cp_id, nome_cp, cpf_cp_norm, cp_dict.get("rg"),
              cp_dict.get("genero") or 'M', cp_dict.get("nacionalidade") or 'brasileiro(a)',
              cp_dict.get("profissao"), cp_dict.get("estado_civil"), cp_dict.get("regime_bens"),
              cp_dict.get("endereco_completo"), cp_dict.get("nome_conjuge"), cp_dict.get("cpf_conjuge"),
              cp_dict.get("rg_conjuge"), cp_dict.get("genero_conjuge") or 'F',
              cp_dict.get("nacionalidade_conjuge") or 'brasileiro(a)', cp_dict.get("profissao_conjuge"),
              0 if cp_dict.get("assina") is False else 1,
              0 if cp_dict.get("conjuge_assina") is False else 1))
              
        cp_dict["pessoa_id"] = pessoa_cp_id
        lista_json.append(cp_dict)
        
    cursor.execute("UPDATE confrontantes SET coproprietarios_json = ? WHERE id = ?", (json.dumps(lista_json, ensure_ascii=False), confrontante_id))

class SegmentoCreate(BaseModel):
    matricula_id: int
    ponto_inicio_id: int
    ponto_fim_id: int
    confrontante_id: Optional[int] = None
    tipo_limite_sigef: str
    metodo_posicionamento_sigef: str

class SegmentoUpdate(BaseModel):
    matricula_id: Optional[int] = None
    ponto_inicio_id: Optional[int] = None
    ponto_fim_id: Optional[int] = None
    confrontante_id: Optional[int] = None
    tipo_limite_sigef: Optional[str] = None
    tipo_limite: Optional[str] = None
    metodo_posicionamento_sigef: Optional[str] = None
    metodo_posicionamento: Optional[str] = None
    anuencia_assinada: Optional[int] = None

# ── Rotas de Confrontantes ─────────────────────────────────────────────────────

@router.get("/confrontantes/buscar-por-cpf")
def buscar_confrontante_por_cpf(cpf: str):
    if not cpf or not cpf.strip():
        raise HTTPException(status_code=400, detail="CPF/CNPJ não informado")
    
    cpf_limpo = "".join(char for char in cpf if char.isdigit())
    if not cpf_limpo:
        raise HTTPException(status_code=400, detail="CPF/CNPJ inválido")
        
    try:
        query = """
            SELECT c.id,
                   COALESCE(p.nome, c.nome) AS nome,
                   COALESCE(p.cpf_cnpj, c.cpf_cnpj) AS cpf_cnpj,
                   c.tipo_relacao,
                   COALESCE(p.rg, c.rg) AS rg,
                   COALESCE(p.genero, 'M') AS genero,
                   COALESCE(p.nacionalidade, c.nacionalidade, 'brasileiro(a)') AS nacionalidade,
                   COALESCE(p.profissao, c.profissao) AS profissao,
                   COALESCE(p.estado_civil, c.estado_civil) AS estado_civil,
                   COALESCE(p.regime_bens, c.regime_bens) AS regime_bens,
                   COALESCE(p.endereco_completo, c.endereco_completo) AS endereco_completo,
                   COALESCE(p.nome_conjuge, c.nome_conjuge) AS nome_conjuge,
                   COALESCE(p.cpf_conjuge, c.cpf_conjuge) AS cpf_conjuge,
                   COALESCE(p.rg_conjuge, c.rg_conjuge) AS rg_conjuge,
                   COALESCE(p.genero_conjuge, 'F') AS genero_conjuge,
                   COALESCE(p.nacionalidade_conjuge, 'brasileiro(a)') AS nacionalidade_conjuge,
                   p.profissao_conjuge AS profissao_conjuge,
                   c.matricula_imovel, c.cns_confrontante,
                   c.levantamento_id
            FROM confrontantes c
            LEFT JOIN pessoas p ON c.pessoa_id = p.id
            WHERE (
              REPLACE(REPLACE(REPLACE(p.cpf_cnpj, '.', ''), '-', ''), '/', '') = ?
              OR REPLACE(REPLACE(REPLACE(c.cpf_cnpj, '.', ''), '-', ''), '/', '') = ?
            )
            AND COALESCE(p.nome, c.nome) IS NOT NULL AND COALESCE(p.nome, c.nome) != ''
            ORDER BY c.id DESC LIMIT 1
        """
        row = execute_query(query, params=(cpf_limpo, cpf_limpo), fetch_one=True)
        if row:
            res = dict(row)
            rows_cp = execute_query(
                "SELECT * FROM confrontante_coproprietarios WHERE confrontante_id = ? ORDER BY id ASC",
                params=(res["id"],), fetch_all=True
            )
            res["coproprietarios"] = [dict(cp) for cp in rows_cp]
            return res
            
        # Se não achou na relação de confrontantes, busca apenas em pessoas para autopreencher
        query_pessoa = """
            SELECT id as pessoa_id, nome, cpf_cnpj, rg, genero, nacionalidade, profissao,
                   estado_civil, regime_bens, endereco_completo, nome_conjuge,
                   cpf_conjuge, rg_conjuge, genero_conjuge, nacionalidade_conjuge,
                   profissao_conjuge
            FROM pessoas
            WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ?
            LIMIT 1
        """
        row_p = execute_query(query_pessoa, params=(cpf_limpo,), fetch_one=True)
        if row_p:
            return dict(row_p)
            
        return {}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/levantamentos/{id}/confrontantes")
def get_confrontantes(id: int):
    try:
        query = """
            SELECT c.id, c.levantamento_id,
                   COALESCE(p.nome, c.nome) AS nome,
                   COALESCE(p.cpf_cnpj, c.cpf_cnpj) AS cpf_cnpj,
                   c.tipo_relacao,
                   COALESCE(p.rg, c.rg) AS rg,
                   COALESCE(p.genero, 'M') AS genero,
                   COALESCE(p.nacionalidade, c.nacionalidade, 'brasileiro(a)') AS nacionalidade,
                   COALESCE(p.profissao, c.profissao) AS profissao,
                   COALESCE(p.estado_civil, c.estado_civil) AS estado_civil,
                   COALESCE(p.regime_bens, c.regime_bens) AS regime_bens,
                   COALESCE(p.endereco_completo, c.endereco_completo) AS endereco_completo,
                   COALESCE(p.nome_conjuge, c.nome_conjuge) AS nome_conjuge,
                   COALESCE(p.cpf_conjuge, c.cpf_conjuge) AS cpf_conjuge,
                   COALESCE(p.rg_conjuge, c.rg_conjuge) AS rg_conjuge,
                   COALESCE(p.genero_conjuge, 'F') AS genero_conjuge,
                   COALESCE(p.nacionalidade_conjuge, 'brasileiro(a)') AS nacionalidade_conjuge,
                   p.profissao_conjuge AS profissao_conjuge,
                   c.matricula_imovel, c.lote, c.cns_confrontante, c.caminho_matricula_pdf,
                   c.nome_propriedade, c.codigo_incra_imovel, c.poligono_wkt,
                   c.confrontacoes_json, c.created_at,
                   c.representante_json, COALESCE(c.titular_assina, 1) AS titular_assina,
                   COALESCE(c.conjuge_assina, 1) AS conjuge_assina
            FROM confrontantes c
            LEFT JOIN pessoas p ON c.pessoa_id = p.id
            WHERE c.levantamento_id = ?
            ORDER BY c.id ASC
        """
        confrontantes = [dict(r) for r in execute_query(query, params=(id,), fetch_all=True)]
        for conf in confrontantes:
            cid = conf["id"]
            rows_cp = execute_query(
                "SELECT * FROM confrontante_coproprietarios WHERE confrontante_id = ? ORDER BY id ASC",
                params=(cid,), fetch_all=True
            )
            conf["coproprietarios"] = [dict(cp) for cp in rows_cp]
            reps = normalizar_representantes(conf.pop("representante_json", None))
            conf["representantes"] = reps
            conf["representante"] = reps[0] if reps else None
        return confrontantes
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/levantamentos/{id}/confrontantes")
def create_confrontante(id: int, c: ConfrontanteCreate):
    verificar_levantamento_arquivado(id)
    try:
        cpf_cnpj = c.cpf_cnpj if (c.cpf_cnpj and str(c.cpf_cnpj).strip()) else None
        cpf_limpo = "".join(char for char in cpf_cnpj if char.isdigit()) if cpf_cnpj else ""
        
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            
            # Verifica se a pessoa já existe
            pessoa_id = None
            if cpf_limpo:
                cursor.execute("""
                    SELECT id FROM pessoas 
                    WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ?
                """, (cpf_limpo,))
                row_p = cursor.fetchone()
                if row_p:
                    pessoa_id = row_p[0]
                    # Atualiza os dados civis da pessoa se houver novos dados informados
                    cursor.execute("""
                        UPDATE pessoas
                        SET nome = ?, rg = ?, genero = ?, nacionalidade = ?, profissao = ?, estado_civil = ?,
                            regime_bens = ?, endereco_completo = ?, nome_conjuge = ?,
                            cpf_conjuge = ?, rg_conjuge = ?, genero_conjuge = ?,
                            nacionalidade_conjuge = ?, profissao_conjuge = ?
                        WHERE id = ?
                    """, (c.nome, c.rg, c.genero or 'M', c.nacionalidade or 'brasileiro(a)', c.profissao, c.estado_civil,
                          c.regime_bens, c.endereco_completo, c.nome_conjuge, c.cpf_conjuge, c.rg_conjuge,
                          c.genero_conjuge or 'F', c.nacionalidade_conjuge or 'brasileiro(a)', c.profissao_conjuge, pessoa_id))
            
            if not pessoa_id:
                cursor.execute("""
                    INSERT INTO pessoas (
                        nome, cpf_cnpj, rg, genero, nacionalidade, profissao, estado_civil, regime_bens,
                        endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge, genero_conjuge,
                        nacionalidade_conjuge, profissao_conjuge
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (c.nome, cpf_cnpj, c.rg, c.genero or 'M', c.nacionalidade or 'brasileiro(a)', c.profissao,
                      c.estado_civil, c.regime_bens, c.endereco_completo, c.nome_conjuge, c.cpf_conjuge,
                      c.rg_conjuge, c.genero_conjuge or 'F', c.nacionalidade_conjuge or 'brasileiro(a)', c.profissao_conjuge))
                pessoa_id = cursor.lastrowid
                
            cursor.execute("""
                INSERT INTO confrontantes (
                    pessoa_id, levantamento_id, nome, cpf_cnpj, rg, nacionalidade, profissao,
                    estado_civil, regime_bens, endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge,
                    tipo_relacao, matricula_imovel, cns_confrontante, nome_propriedade, codigo_incra_imovel, lote
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (pessoa_id, id, c.nome, cpf_cnpj, c.rg, c.nacionalidade or 'brasileiro(a)',
                  c.profissao, c.estado_civil, c.regime_bens, c.endereco_completo, c.nome_conjuge,
                  c.cpf_conjuge, c.rg_conjuge, c.tipo_relacao, c.matricula_imovel, c.cns_confrontante,
                  c.nome_propriedade, c.codigo_incra_imovel, c.lote))
            confrontante_id = cursor.lastrowid
            cursor.execute(
                "UPDATE confrontantes SET representante_json = ?, titular_assina = ?, conjuge_assina = ? WHERE id = ?",
                (_representantes_json(c), 0 if c.titular_assina is False else 1, 0 if c.conjuge_assina is False else 1, confrontante_id)
            )
            
            if c.coproprietarios:
                salvar_coproprietarios_transacao(cursor, confrontante_id, c.coproprietarios)
            _salvar_usufruto_na_transacao(cursor, confrontante_id, c)

            conn.commit()
            
        return {
            "message": "Confrontante adicionado com sucesso",
            "id": confrontante_id,
            "confrontante_id": confrontante_id
        }
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

def _titular_diferente_de_pessoa_compartilhada(cursor, pessoa_id: int, cid: int, cpf_digitado: str) -> bool:
    """True quando a pessoa vinculada tem CPF próprio diferente do digitado E é usada por outros registros
    (outros confrontantes, clientes ou coproprietários). Pessoa sem CPF cadastrado não conta: digitar o CPF
    dela pela primeira vez é completar o cadastro, não trocar de pessoa."""
    cursor.execute("SELECT cpf_cnpj FROM pessoas WHERE id = ?", (pessoa_id,))
    row = cursor.fetchone()
    cpf_vinculada = "".join(ch for ch in str(row[0] or "") if ch.isdigit()) if row else ""
    if not cpf_vinculada or cpf_vinculada == cpf_digitado:
        return False
    cursor.execute(
        """
        SELECT (SELECT COUNT(*) FROM confrontantes WHERE pessoa_id = ? AND id != ?)
             + (SELECT COUNT(*) FROM clientes WHERE pessoa_id = ?)
             + (SELECT COUNT(*) FROM confrontante_coproprietarios WHERE pessoa_id = ?)
        """,
        (pessoa_id, cid, pessoa_id, pessoa_id)
    )
    return (cursor.fetchone()[0] or 0) > 0


@router.put("/confrontantes/{cid}")
def update_confrontante(cid: int, c: ConfrontanteCreate):
    try:
        row = execute_query("SELECT pessoa_id, levantamento_id FROM confrontantes WHERE id = ?", params=(cid,), fetch_one=True)
        if not row:
            raise HTTPException(status_code=404, detail="Confrontante não encontrado.")
            
        pessoa_id = row["pessoa_id"]
        verificar_levantamento_arquivado(row["levantamento_id"])
            
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            
            cpf_cnpj_norm = c.cpf_cnpj if (c.cpf_cnpj and str(c.cpf_cnpj).strip()) else None
            cpf_limpo = "".join(char for char in cpf_cnpj_norm if char.isdigit()) if cpf_cnpj_norm else ""

            # Verifica se já existe outra pessoa cadastrada com esse CPF
            existing_pessoa_id = None
            if cpf_limpo:
                cursor.execute("""
                    SELECT id FROM pessoas 
                    WHERE REPLACE(REPLACE(REPLACE(cpf_cnpj, '.', ''), '-', ''), '/', '') = ?
                """, (cpf_limpo,))
                row_found = cursor.fetchone()
                if row_found:
                    existing_pessoa_id = row_found[0]

            # Titular trocado (ex.: o lote passa a ser da esposa): se o CPF digitado é de OUTRA pessoa e a
            # pessoa vinculada é usada por outros registros, ela NÃO pode ser sobrescrita (mudaria todos os
            # lotes que a compartilham). Nesse caso cria-se/reaproveita-se a pessoa certa só para este lote.
            if not existing_pessoa_id and pessoa_id and cpf_limpo and _titular_diferente_de_pessoa_compartilhada(cursor, pessoa_id, cid, cpf_limpo):
                pessoa_id = None

            if existing_pessoa_id:
                # Usa a pessoa já cadastrada e atualiza seus dados
                pessoa_id = existing_pessoa_id
                cursor.execute("""
                    UPDATE pessoas
                    SET nome = ?, cpf_cnpj = ?, rg = ?, genero = ?, nacionalidade = ?, profissao = ?,
                        estado_civil = ?, regime_bens = ?, endereco_completo = ?,
                        nome_conjuge = ?, cpf_conjuge = ?, rg_conjuge = ?, genero_conjuge = ?,
                        nacionalidade_conjuge = ?, profissao_conjuge = ?
                    WHERE id = ?
                """, (c.nome, cpf_cnpj_norm, c.rg, c.genero or 'M', c.nacionalidade or 'brasileiro(a)', c.profissao,
                      c.estado_civil, c.regime_bens, c.endereco_completo, c.nome_conjuge, c.cpf_conjuge,
                      c.rg_conjuge, c.genero_conjuge or 'F', c.nacionalidade_conjuge or 'brasileiro(a)',
                      c.profissao_conjuge, pessoa_id))
            elif pessoa_id:
                # Atualiza a pessoa vinculada atualmente
                cursor.execute("""
                    UPDATE pessoas
                    SET nome = ?, cpf_cnpj = ?, rg = ?, genero = ?, nacionalidade = ?, profissao = ?,
                        estado_civil = ?, regime_bens = ?, endereco_completo = ?,
                        nome_conjuge = ?, cpf_conjuge = ?, rg_conjuge = ?, genero_conjuge = ?,
                        nacionalidade_conjuge = ?, profissao_conjuge = ?
                    WHERE id = ?
                """, (c.nome, cpf_cnpj_norm, c.rg, c.genero or 'M', c.nacionalidade or 'brasileiro(a)', c.profissao,
                      c.estado_civil, c.regime_bens, c.endereco_completo, c.nome_conjuge, c.cpf_conjuge,
                      c.rg_conjuge, c.genero_conjuge or 'F', c.nacionalidade_conjuge or 'brasileiro(a)',
                      c.profissao_conjuge, pessoa_id))
            else:
                # Se não havia pessoa_id vinculado, cria uma nova pessoa
                cursor.execute("""
                    INSERT INTO pessoas (
                        nome, cpf_cnpj, rg, genero, nacionalidade, profissao, estado_civil, regime_bens,
                        endereco_completo, nome_conjuge, cpf_conjuge, rg_conjuge, genero_conjuge,
                        nacionalidade_conjuge, profissao_conjuge
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (c.nome, cpf_cnpj_norm, c.rg, c.genero or 'M', c.nacionalidade or 'brasileiro(a)', c.profissao,
                      c.estado_civil, c.regime_bens, c.endereco_completo, c.nome_conjuge, c.cpf_conjuge,
                      c.rg_conjuge, c.genero_conjuge or 'F', c.nacionalidade_conjuge or 'brasileiro(a)',
                      c.profissao_conjuge))
                pessoa_id = cursor.lastrowid
            
            # Atualiza metadados completos na tabela confrontantes também.
            # tipo_relacao/cns/nome_propriedade/codigo_incra vêm de importação (SIGEF/CAD) e o formulário de
            # qualificação não os envia: None significa "não alterar" (COALESCE), nunca "apagar".
            cursor.execute("""
                UPDATE confrontantes
                SET pessoa_id = ?,
                    nome = ?,
                    cpf_cnpj = ?,
                    rg = ?,
                    nacionalidade = ?,
                    profissao = ?,
                    estado_civil = ?,
                    regime_bens = ?,
                    endereco_completo = ?,
                    nome_conjuge = ?,
                    cpf_conjuge = ?,
                    rg_conjuge = ?,
                    tipo_relacao = COALESCE(?, tipo_relacao),
                    matricula_imovel = ?,
                    cns_confrontante = COALESCE(?, cns_confrontante),
                    nome_propriedade = COALESCE(?, nome_propriedade),
                    codigo_incra_imovel = COALESCE(?, codigo_incra_imovel),
                    lote = ?,
                    representante_json = ?,
                    titular_assina = ?,
                    conjuge_assina = ?
                WHERE id = ?
            """, (pessoa_id, c.nome, cpf_cnpj_norm, c.rg, c.nacionalidade or 'brasileiro(a)',
                  c.profissao, c.estado_civil, c.regime_bens, c.endereco_completo, c.nome_conjuge,
                  c.cpf_conjuge, c.rg_conjuge, c.tipo_relacao, c.matricula_imovel, c.cns_confrontante,
                  c.nome_propriedade, c.codigo_incra_imovel, c.lote,
                  _representantes_json(c),
                  0 if c.titular_assina is False else 1,
                  0 if c.conjuge_assina is False else 1, cid))
            
            if c.coproprietarios is not None:
                salvar_coproprietarios_transacao(cursor, cid, c.coproprietarios)
            _salvar_usufruto_na_transacao(cursor, cid, c)

            conn.commit()

        return {
            "message": "Confrontante atualizado com sucesso",
            "id": cid,
            "pessoa_id": pessoa_id
        }
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/confrontantes/{cid}/usufruto-envolvidos")
def get_usufruto_envolvidos(cid: int):
    row = execute_query("SELECT id FROM confrontantes WHERE id = ?", params=(cid,), fetch_one=True)
    if not row:
        raise HTTPException(status_code=404, detail="Confrontante não encontrado.")
    from services.documentacao.cartorio.usufruto_anuencia import listar_envolvidos_usufruto
    return {"confrontante_id": cid, "envolvidos": listar_envolvidos_usufruto(cid)}


@router.put("/confrontantes/{cid}/usufruto-envolvidos")
def put_usufruto_envolvidos(cid: int, payload: EnvolvidosUsufrutoPayload):
    row = execute_query("SELECT id, levantamento_id FROM confrontantes WHERE id = ?", params=(cid,), fetch_one=True)
    if not row:
        raise HTTPException(status_code=404, detail="Confrontante não encontrado.")
    verificar_levantamento_arquivado(row["levantamento_id"])

    from services.documentacao.cartorio.usufruto_anuencia import salvar_envolvidos_usufruto
    from services.documentacao.erros import ErroDocumento, NaoEncontrado
    try:
        dados = [item.model_dump() if hasattr(item, "model_dump") else item.dict() for item in payload.envolvidos]
        salvos = salvar_envolvidos_usufruto(cid, dados)
        return {"confrontante_id": cid, "envolvidos": salvos, "total": len(salvos)}
    except NaoEncontrado as ne:
        raise HTTPException(status_code=404, detail=str(ne))
    except ErroDocumento as ed:
        raise HTTPException(status_code=422, detail=str(ed))


@router.delete("/confrontantes/{cid}")
def delete_confrontante(cid: int):
    try:
        row = execute_query("SELECT levantamento_id, pessoa_id FROM confrontantes WHERE id = ?", params=(cid,), fetch_one=True)
        if not row:
            raise HTTPException(status_code=404, detail="Confrontante não encontrado.")
            
        verificar_levantamento_arquivado(row["levantamento_id"])
        pessoa_id = row["pessoa_id"]
            
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM confrontantes WHERE id = ?", (cid,))
            
            # Remove a pessoa apenas se nenhuma outra tabela (clientes, confrontantes, coproprietários, usufruto, docs, representante) a referenciar
            from services.gestores.confrontante_manager import apagar_pessoa_se_orfa
            apagar_pessoa_se_orfa(cursor, pessoa_id)
            conn.commit()
        return {"message": "Confrontante removido com sucesso"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/confrontantes/{cid}/upload-matricula")
async def upload_confrontante_matricula(cid: int, file: UploadFile = File(...)):
    try:
        # 1. Validação de extensão
        ext = os.path.splitext(file.filename)[1].lower() if file.filename else ""
        if ext not in [".pdf", ".png", ".jpg", ".jpeg", ".gif"]:
            raise HTTPException(
                status_code=400, 
                detail="Formato de arquivo inválido. Permitido apenas PDF ou Imagens (.png, .jpg, .jpeg, .gif)."
            )
            
        # 2. Validação de tamanho máximo (15MB)
        limite_bytes = 15 * 1024 * 1024
        content = await file.read(limite_bytes + 1)
        if len(content) > limite_bytes:
            raise HTTPException(
                status_code=400, 
                detail="Tamanho de arquivo excede o limite máximo permitido de 15MB."
            )
            
        row = execute_query(
            """
            SELECT c.levantamento_id, l.propriedade_id 
            FROM confrontantes c
            JOIN levantamentos l ON c.levantamento_id = l.id
            WHERE c.id = ?
            """, 
            params=(cid,), 
            fetch_one=True
        )
        if not row:
            raise HTTPException(status_code=404, detail="Confrontante não encontrado")
            
        verificar_levantamento_arquivado(row["levantamento_id"])
        
        prop_id = row["propriedade_id"]
        from config import EXPORT_BASE_FOLDER
        conf_folder = os.path.join(EXPORT_BASE_FOLDER, "Propriedades", f"Prop_{prop_id}", "Confrontantes")
        os.makedirs(conf_folder, exist_ok=True)
        
        if not ext:
            ext = ".pdf"
            
        filename = f"Confrontante_{cid}_Matricula{ext}"
        filepath = os.path.join(conf_folder, filename)
        
        with open(filepath, "wb") as buffer:
            buffer.write(content)
            
        execute_query("UPDATE confrontantes SET caminho_matricula_pdf = ? WHERE id = ?", params=(filepath, cid), commit=True)
        return {"message": "Matrícula do confrontante anexada com sucesso", "caminho": filepath}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/confrontantes/{cid}/visualizar-matricula")
def visualizar_confrontante_matricula(cid: int, raw: bool = False):
    try:
        row = execute_query(
            """
            SELECT c.caminho_matricula_pdf, c.matricula_imovel, COALESCE(pe.nome, c.nome) AS nome
            FROM confrontantes c
            LEFT JOIN pessoas pe ON pe.id = c.pessoa_id
            WHERE c.id = ?
            """,
            params=(cid,),
            fetch_one=True,
        )
        if not row or not row["caminho_matricula_pdf"]:
            raise HTTPException(status_code=404, detail="Matrícula do confrontante não anexada")

        path = row["caminho_matricula_pdf"]
        if not os.path.exists(path):
            raise HTTPException(status_code=404, detail="Arquivo físico não encontrado no servidor")

        if raw:
            return FileResponse(path, filename=os.path.basename(path), content_disposition_type="inline")

        mat = (row["matricula_imovel"] or "").strip()
        nome = (row["nome"] or "").strip()
        titulo = f"Mat. {mat}" if mat else (f"Mat. {nome}" if nome else "Matrícula do Confrontante")
        titulo_esc = html.escape(titulo)
        raw_url = f"/confrontantes/{cid}/visualizar-matricula?raw=1"
        ext = os.path.splitext(path)[1].lower()

        if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            conteudo = f'<img src="{raw_url}" alt="{titulo_esc}" style="max-width:100%;max-height:100vh;object-fit:contain;display:block;margin:auto;">'
        else:
            conteudo = f'<iframe src="{raw_url}" title="{titulo_esc}" style="border:0;width:100%;height:100vh;display:block;"></iframe>'

        return HTMLResponse(
            f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>{titulo_esc}</title></head>'
            f'<body style="margin:0;background:#1a1a1a;display:flex;align-items:center;justify-content:center;min-height:100vh;">{conteudo}</body></html>'
        )
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/confrontantes/{cid}/matricula")
def deletar_confrontante_matricula(cid: int):
    try:
        row = execute_query("SELECT levantamento_id, caminho_matricula_pdf FROM confrontantes WHERE id = ?", params=(cid,), fetch_one=True)
        if not row:
            raise HTTPException(status_code=404, detail="Confrontante não encontrado")
            
        verificar_levantamento_arquivado(row["levantamento_id"])
        
        path = row["caminho_matricula_pdf"]
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception as e:
                logging.warning(f"Erro ao remover arquivo físico da matrícula do confrontante: {e}")
                
        execute_query("UPDATE confrontantes SET caminho_matricula_pdf = NULL WHERE id = ?", params=(cid,), commit=True)
        return {"message": "Matrícula do confrontante excluída com sucesso"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

# ── Rotas de Segmentos ─────────────────────────────────────────────────────────

@router.get("/levantamentos/{id}/segmentos")
def get_segmentos(id: int):
    try:
        query = """
            SELECT s.*, 
                   p_ini.nome_vertice as nome_ponto_inicio, 
                   p_fim.nome_vertice as nome_ponto_fim, 
                   p.nome as nome_confrontante,
                   m.numero_matricula
            FROM segmentos s
            JOIN pontos p_ini ON s.ponto_inicio_id = p_ini.id
            JOIN pontos p_fim ON s.ponto_fim_id = p_fim.id
            LEFT JOIN matriculas m ON s.matricula_id = m.id
            LEFT JOIN confrontantes c ON s.confrontante_id = c.id
            LEFT JOIN pessoas p ON c.pessoa_id = p.id
            WHERE s.levantamento_id = ?
        """
        return [dict(r) for r in execute_query(query, params=(id,), fetch_all=True)]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/levantamentos/{id}/segmentos")
def create_segmento(id: int, s: SegmentoCreate):
    verificar_levantamento_arquivado(id)
    with DatabaseManager() as conn:
        exigir_vinculos_do_levantamento(
            conn.cursor(), id,
            matricula_id=s.matricula_id,
            pontos=(s.ponto_inicio_id, s.ponto_fim_id),
            confrontante_id=s.confrontante_id,
        )
    try:
        from services.gestores.desenho_manager import garantir_desenho_da_matricula
        des_id = garantir_desenho_da_matricula(int(s.matricula_id)) if s.matricula_id else None
        query = """
            INSERT INTO segmentos (levantamento_id, matricula_id, desenho_id, ponto_inicio_id, ponto_fim_id, confrontante_id, tipo_limite_sigef, metodo_posicionamento_sigef)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        execute_query(query, params=(id, s.matricula_id, des_id, s.ponto_inicio_id, s.ponto_fim_id, s.confrontante_id, s.tipo_limite_sigef, s.metodo_posicionamento_sigef), commit=True)
        return {"message": "Segmento criado com sucesso"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/segmentos/{sid}")
@router.patch("/segmentos/{sid}")
def update_segmento(sid: int, s: SegmentoUpdate):
    try:
        row = execute_query("SELECT levantamento_id FROM segmentos WHERE id = ?", params=(sid,), fetch_one=True)
        if not row:
            raise HTTPException(status_code=404, detail="Segmento não encontrado")
            
        verificar_levantamento_arquivado(row["levantamento_id"])

        fields = s.model_dump(exclude_unset=True)
        if not fields:
            return {"message": "Nenhum campo informado para atualização"}

        # Tratar aliases para compatibilidade com payloads legados/alternativos
        if "tipo_limite" in fields and "tipo_limite_sigef" not in fields:
            fields["tipo_limite_sigef"] = fields.pop("tipo_limite")
        else:
            fields.pop("tipo_limite", None)

        if "metodo_posicionamento" in fields and "metodo_posicionamento_sigef" not in fields:
            fields["metodo_posicionamento_sigef"] = fields.pop("metodo_posicionamento")
        else:
            fields.pop("metodo_posicionamento", None)

        allowed_cols = {
            "matricula_id",
            "ponto_inicio_id",
            "ponto_fim_id",
            "confrontante_id",
            "tipo_limite_sigef",
            "metodo_posicionamento_sigef",
            "anuencia_assinada",
        }

        updates = []
        params = []
        for col, val in fields.items():
            if col in allowed_cols:
                updates.append(f"{col} = ?")
                params.append(val)

        if "matricula_id" in fields:
            from services.gestores.desenho_manager import garantir_desenho_da_matricula
            nova_mat = fields["matricula_id"]
            novo_des = garantir_desenho_da_matricula(int(nova_mat)) if nova_mat else None
            updates.append("desenho_id = ?")
            params.append(novo_des)

        if not updates:
            return {"message": "Nenhum campo válido para atualização"}

        with DatabaseManager() as conn:
            exigir_vinculos_do_levantamento(
                conn.cursor(), row["levantamento_id"],
                matricula_id=fields.get("matricula_id"),
                pontos=(fields.get("ponto_inicio_id"), fields.get("ponto_fim_id")),
                confrontante_id=fields.get("confrontante_id"),
            )

        params.append(sid)
        query = f"UPDATE segmentos SET {', '.join(updates)} WHERE id = ?"
        execute_query(query, params=tuple(params), commit=True)
        return {"message": "Segmento atualizado com sucesso"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/segmentos/{sid}")
def delete_segmento(sid: int):
    try:
        row = execute_query("SELECT levantamento_id FROM segmentos WHERE id = ?", params=(sid,), fetch_one=True)
        if row:
            verificar_levantamento_arquivado(row["levantamento_id"])
            
        execute_query("DELETE FROM segmentos WHERE id = ?", params=(sid,), commit=True)
        return {"message": "Segmento removido com sucesso"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))

class AnuenciaAssinadaPayload(BaseModel):
    assinada: bool

def execute_query_status_anuencias(levantamento_id: int) -> dict:
    with DatabaseManager() as conn:
        return mapa_status_registrado(conn.cursor(), levantamento_id)


def execute_query_confrontantes_do_proprietario(levantamento_id: int) -> set:
    with DatabaseManager() as conn:
        return ids_confrontantes_do_proprietario(conn.cursor(), levantamento_id)

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/resumo-confrontantes")
def get_resumo_confrontantes_matricula(id: int, matricula_id: int):
    """
    Visão por confrontante: divisas, metragem, trechos contínuos (vértice ➔ vértice) e status da anuência.
    Divisas sem confrontante vêm agrupadas em `sem_confrontante`.
    """
    try:
        from services.gestores.desenho_manager import obter_desenho_da_matricula
        des_id = obter_desenho_da_matricula(matricula_id)
        filtro_col = "s.desenho_id = ?" if des_id is not None else "s.matricula_id = ?"
        filtro_val = des_id if des_id is not None else matricula_id

        segs = execute_query(
            f"""
            SELECT s.id, s.confrontante_id, s.tipo_limite_sigef, s.anuencia_assinada,
                   pi.nome_vertice AS de, pf.nome_vertice AS para,
                   pi.lat AS lat1, pi.lon AS lon1, pf.lat AS lat2, pf.lon AS lon2,
                   COALESCE(c.nome, pe.nome, '') AS conf_nome, c.matricula_imovel, c.lote,
                   COALESCE(pe.cpf_cnpj, c.cpf_cnpj) AS cpf_cnpj, c.caminho_matricula_pdf
            FROM segmentos s
            JOIN pontos pi ON pi.id = s.ponto_inicio_id
            JOIN pontos pf ON pf.id = s.ponto_fim_id
            LEFT JOIN confrontantes c ON c.id = s.confrontante_id
            LEFT JOIN pessoas pe ON pe.id = c.pessoa_id
            WHERE s.levantamento_id = ? AND {filtro_col}
              -- Cartório usa só o arquivo homologado: o caminhamento de Campo nunca entra (senão cruza o polígono)
              AND (s.origem_homologada = 1 OR (pi.origem_homologada = 1 AND pf.origem_homologada = 1))
            ORDER BY CASE WHEN pi.ordem_caminhamento IS NULL OR pi.ordem_caminhamento = 0 THEN 999999 ELSE pi.ordem_caminhamento END, s.id
            """,
            params=(id, filtro_val), fetch_all=True
        )

        def comprimento(r):
            if None in (r["lat1"], r["lon1"], r["lat2"], r["lon2"]):
                return 0.0
            return calcular_distancia_elipsoidal_m(r["lat1"], r["lon1"], r["lat2"], r["lon2"])

        status_registrado = execute_query_status_anuencias(id)
        do_proprietario = execute_query_confrontantes_do_proprietario(id)

        grupos = {}      # confrontante_id -> resumo
        sem_conf = {"qtd_divisas": 0, "comprimento_m": 0.0, "trechos": []}
        ultimo_conf = object()
        trecho_atual = None
        sequencia = []   # trechos na ordem do perímetro (com coordenadas), para desenhar no mapa

        for r in segs:
            cid = r["confrontante_id"]
            d = comprimento(r)
            alvo = sem_conf if cid is None else grupos.setdefault(cid, {
                "id": cid, "nome": r["conf_nome"] or f"Confrontante {cid}", "matricula_imovel": r["matricula_imovel"],
                "lote": r["lote"] or "",
                "cpf_cnpj": r["cpf_cnpj"], "tem_matricula_pdf": bool(r["caminho_matricula_pdf"]),
                "qtd_divisas": 0, "comprimento_m": 0.0, "assinadas": 0, "trechos": []
            })
            alvo["qtd_divisas"] += 1
            alvo["comprimento_m"] += d
            if cid is not None and r["anuencia_assinada"]:
                alvo["assinadas"] += 1

            if cid != ultimo_conf:
                trecho_atual = {"confrontante_id": cid, "nome": alvo.get("nome"), "de": r["de"], "para": r["para"], "qtd_divisas": 0,
                                "comprimento_m": 0.0, "tipo_limite": r["tipo_limite_sigef"],
                                "coords": [] if r["lat1"] is None else [[r["lat1"], r["lon1"]]]}
                alvo["trechos"].append(trecho_atual)
                sequencia.append(trecho_atual)
                ultimo_conf = cid
            if r["lat2"] is not None:
                trecho_atual["coords"].append([r["lat2"], r["lon2"]])
            trecho_atual["para"] = r["para"]
            trecho_atual["qtd_divisas"] += 1
            trecho_atual["comprimento_m"] += d

        for g in grupos.values():
            g["mesmo_proprietario"] = g["id"] in do_proprietario
            g["status_anuencia"] = status_efetivo(
                status_registrado.get(g["id"]), g["nome"], g["qtd_divisas"], g["assinadas"], g["mesmo_proprietario"]
            )
            g["dispensada"] = g["status_anuencia"] == STATUS_DISPENSADO
            # dispensa sem registro explícito = inferida (via/curso d'água público pelo nome, ou o próprio proprietário)
            g["dispensa_inferida"] = g["dispensada"] and status_registrado.get(g["id"]) is None

        def arredonda(g):
            g["comprimento_m"] = round(g["comprimento_m"], 2)
            for t in g["trechos"]:
                t["comprimento_m"] = round(t["comprimento_m"], 2)
            return g

        confrontantes = sorted((arredonda(g) for g in grupos.values()), key=lambda g: g["nome"].lower())
        for t in sequencia:
            t["comprimento_m"] = round(t["comprimento_m"], 2)
        return {"confrontantes": confrontantes, "sem_confrontante": arredonda(sem_conf), "total_divisas": len(segs), "sequencia": sequencia}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/levantamentos/{id}/matriculas/{matricula_id}/confrontantes/{confrontante_id}/anuencia-assinada")
def marcar_anuencia_assinada_confrontante(id: int, matricula_id: int, confrontante_id: int, payload: AnuenciaAssinadaPayload):
    """Marca/desmarca a anuência assinada em todas as divisas do confrontante nesta matrícula."""
    verificar_levantamento_arquivado(id)
    try:
        from services.gestores.desenho_manager import obter_desenho_da_matricula
        des_id = obter_desenho_da_matricula(matricula_id)
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            if des_id is not None:
                cursor.execute(
                    "UPDATE segmentos SET anuencia_assinada = ? WHERE levantamento_id = ? AND desenho_id = ? AND confrontante_id = ?",
                    (1 if payload.assinada else 0, id, des_id, confrontante_id)
                )
            else:
                cursor.execute(
                    "UPDATE segmentos SET anuencia_assinada = ? WHERE levantamento_id = ? AND matricula_id = ? AND confrontante_id = ?",
                    (1 if payload.assinada else 0, id, matricula_id, confrontante_id)
                )
            status = sincronizar_assinatura(cursor, id, confrontante_id)
            conn.commit()
        return {"sucesso": True, "status_anuencia": status}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class DispensaAnuenciaPayload(BaseModel):
    dispensada: bool

@router.post("/levantamentos/{id}/confrontantes/{confrontante_id}/dispensa-anuencia")
def definir_dispensa_anuencia(id: int, confrontante_id: int, payload: DispensaAnuenciaPayload):
    """Dispensa a anuência de um ente público (estrada, rio...) ou volta a exigi-la."""
    verificar_levantamento_arquivado(id)
    try:
        with DatabaseManager() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM confrontantes WHERE id = ? AND levantamento_id = ?", (confrontante_id, id))
            if not cursor.fetchone():
                raise HTTPException(status_code=404, detail="Confrontante não encontrado neste levantamento.")
            status = definir_dispensa(cursor, id, confrontante_id, payload.dispensada)
            conn.commit()
        return {"sucesso": True, "status_anuencia": status}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/levantamentos/{id}/matriculas/{matricula_id}/confrontantes-ativos")
def get_confrontantes_ativos_matricula(id: int, matricula_id: int):
    try:
        from services.gestores.desenho_manager import obter_desenho_da_matricula
        des_id = obter_desenho_da_matricula(matricula_id)
        filtro_col = "s.desenho_id = ?" if des_id is not None else "s.matricula_id = ?"
        filtro_val = des_id if des_id is not None else matricula_id

        rows = execute_query(
            f"""
            SELECT c.id, p.nome, p.cpf_cnpj, c.matricula_imovel, c.lote, c.caminho_matricula_pdf
            FROM segmentos s
            JOIN confrontantes c ON s.confrontante_id = c.id
            JOIN pessoas p ON c.pessoa_id = p.id
            WHERE s.levantamento_id = ? AND {filtro_col}
            GROUP BY c.id
            ORDER BY p.nome ASC
            """,
            params=(id, filtro_val),
            fetch_all=True
        )
        return [dict(r) for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/levantamentos/{id}/importar-vizinho-csv")
async def importar_vizinho_csv(
    id: int,
    file: UploadFile = File(...),
    fuso_utm: int = Query(22, description="Fuso UTM padrão do levantamento")
):
    verificar_levantamento_arquivado(id)
    content_bytes = await file.read()
    filename = file.filename or "vizinho.csv"
    is_ods = filename.lower().endswith(".ods") or content_bytes.startswith(b"PK\x03\x04")

    pontos_detetados = []
    qrcode_imovel = None
    nome_propriedade = None
    is_poligono_only = False
    is_limites_segmentos = False
    segmentos_confrontacao = []

    if is_ods:
        try:
            with zipfile.ZipFile(io.BytesIO(content_bytes)) as zip_ref:
                if 'content.xml' in zip_ref.namelist():
                    xml_data = zip_ref.read('content.xml')
                    ns = {
                        'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0',
                        'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
                        'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0'
                    }
                    root = ET.fromstring(xml_data)
                    ods_rows = []
                    for table in root.findall('.//table:table', ns):
                        for row in table.findall('.//table:table-row', ns):
                            cells = row.findall('.//table:table-cell', ns)
                            cell_texts = []
                            for cell in cells:
                                repeated = cell.get('{urn:oasis:names:tc:opendocument:xmlns:table:1.0}number-columns-repeated')
                                p_elements = cell.findall('.//text:p', ns)
                                cell_text = "".join([p.text for p in p_elements if p.text])
                                if not cell_text:
                                    cell_text = cell.get('{urn:oasis:names:tc:opendocument:xmlns:office:1.0}value') or ""
                                count = int(repeated) if repeated else 1
                                if count > 30: count = 1
                                cell_texts.extend([cell_text] * count)

                            if any(str(c).strip() for c in cell_texts):
                                ods_rows.append(cell_texts)

                    if ods_rows:
                        headers_ods = [str(c).strip().upper() for c in ods_rows[0]]
                        def get_col_ods(names):
                            for n in names:
                                if n in headers_ods:
                                    return headers_ods.index(n)
                            return -1

                        idx_cod_ods = get_col_ods(['CODIGO', 'VERTICE', 'DO_VERTICE', 'NOME', 'MARCO', 'PONTO', 'ID'])
                        idx_x_ods = get_col_ods(['X', 'LONGITUDE', 'ESTE', 'EASTING', 'COORD_X', 'LONG', 'E'])
                        idx_y_ods = get_col_ods(['Y', 'LATITUDE', 'NORTE', 'NORTHING', 'COORD_Y', 'LAT', 'N'])

                        has_header_ods = idx_cod_ods >= 0 and (idx_x_ods >= 0 or idx_y_ods >= 0)
                        data_rows_ods = ods_rows[1:] if has_header_ods else ods_rows

                        for row_cells in data_rows_ods:
                            if len(row_cells) < 2:
                                continue
                            if has_header_ods:
                                c_code = row_cells[idx_cod_ods] if 0 <= idx_cod_ods < len(row_cells) else ""
                                c_x = row_cells[idx_x_ods] if 0 <= idx_x_ods < len(row_cells) else ""
                                c_y = row_cells[idx_y_ods] if 0 <= idx_y_ods < len(row_cells) else ""
                            else:
                                c_code = row_cells[0]
                                c_x = row_cells[1] if len(row_cells) > 1 else ""
                                c_y = row_cells[3] if len(row_cells) > 3 else (row_cells[2] if len(row_cells) > 2 else "")

                            tipo, num, vertice = extract_codigo_parts(c_code)
                            if vertice:
                                lat, lon, este, norte = resolver_coordenadas_robust(c_x, c_y, fuso_utm)
                                if lat is not None and lon is not None:
                                    pontos_detetados.append({
                                        "tipo_ponto": tipo,
                                        "numero": num,
                                        "codigo_completo": vertice,
                                        "norte": norte,
                                        "este": este,
                                        "altitude": parse_num_robust(row_cells[5]) if len(row_cells) > 5 else 0.0,
                                        "lat": lat,
                                        "lon": lon,
                                        "sigma_n": parse_num_robust(row_cells[4]) if len(row_cells) > 4 else 0.0,
                                        "sigma_e": parse_num_robust(row_cells[2]) if len(row_cells) > 2 else 0.0,
                                        "sigma_z": parse_num_robust(row_cells[6]) if len(row_cells) > 6 else 0.0,
                                        "metodo_posicionamento": str(row_cells[7]).strip() if len(row_cells) > 7 else "PG1"
                                    })
        except Exception as e_ods:
            logging.getLogger(__name__).error(f"Erro ao processar ODS do vizinho: {e_ods}")
            raise HTTPException(status_code=400, detail=f"Erro ao processar planilha ODS do vizinho: {str(e_ods)}")
    else:
        try:
            content_text = content_bytes.decode('utf-8')
        except UnicodeDecodeError:
            content_text = content_bytes.decode('latin-1')

        content_text = content_text.replace('\ufeff', '')
        lines = [line.strip() for line in content_text.splitlines() if line.strip()]

        if not lines:
            raise HTTPException(status_code=400, detail="O arquivo CSV enviado está vazio.")

        delimiter = detect_csv_delimiter(lines[0])
        reader = csv.reader(lines, delimiter=delimiter)
        rows = list(reader)

        if not rows:
            raise HTTPException(status_code=400, detail="Nenhum dado legível no CSV.")

        headers = [str(h).strip().upper() for h in rows[0]]

        # Caso A: Polígono
        if 'QRCODE' in headers and 'NOME' in headers and 'GEOMETRIA_WKT' in headers and 'CODIGO' not in headers:
            is_poligono_only = True
            idx_qrcode = headers.index('QRCODE')
            idx_nome = headers.index('NOME')
            idx_wkt = headers.index('GEOMETRIA_WKT')

            if len(rows) < 2 or len(rows[1]) <= max(idx_qrcode, idx_nome):
                raise HTTPException(status_code=400, detail="Linha de dados do polígono truncada ou inválida.")

            qrcode_imovel = str(rows[1][idx_qrcode]).strip()
            nome_propriedade = str(rows[1][idx_nome]).strip()
            if not qrcode_imovel or not nome_propriedade:
                raise HTTPException(status_code=400, detail="Dados de QRCODE ou NOME ausentes no CSV do polígono.")

            for r_idx, row in enumerate(rows[1:]):
                if len(row) > idx_wkt:
                    val_wkt = str(row[idx_wkt]).strip()
                    coords = parse_wkt_geometry(val_wkt)
                    for pt_idx, (cx, cy) in enumerate(coords):
                        lat, lon, este, norte = resolver_coordenadas_robust(cx, cy, fuso_utm)
                        if lat is not None and lon is not None:
                            pontos_detetados.append({
                                "tipo_ponto": "V",
                                "numero": pt_idx + 1,
                                "codigo_completo": f"V-{pt_idx+1:04d}",
                                "norte": norte,
                                "este": este,
                                "altitude": 0.0,
                                "lat": lat,
                                "lon": lon,
                                "sigma_n": 0.0,
                                "sigma_e": 0.0,
                                "sigma_z": 0.0,
                                "metodo_posicionamento": "PG1"
                            })

        # Caso C: Limites / Segmentos de Confrontação (arquivo "limites" do SIGEF)
        # Identificado por DO_VERTICE + AO_VERTICE, SEM coluna CODIGO. Esse arquivo descreve
        # os trechos (segmentos) entre vértices já existentes no arquivo de vértices — a
        # GEOMETRIA_WKT aqui é um LINESTRING (segmento), não um POINT (vértice isolado).
        # NÃO deve ser tratado como ingestão de pontos: os vértices reais vêm do outro arquivo.
        elif 'DO_VERTICE' in headers and 'AO_VERTICE' in headers and 'CODIGO' not in headers:
            is_limites_segmentos = True

            def get_col_idx_limites(col_names):
                for name in col_names:
                    if name in headers:
                        return headers.index(name)
                return -1

            idx_qrcode_lim = get_col_idx_limites(['QRCODE'])
            idx_do_vertice = get_col_idx_limites(['DO_VERTICE'])
            idx_ao_vertice = get_col_idx_limites(['AO_VERTICE'])
            idx_confrontante_desc = get_col_idx_limites(['CONFRONTANTE_DESC'])
            idx_azimute = get_col_idx_limites(['AZIMUTE'])
            idx_comprimento = get_col_idx_limites(['COMPRIMENTO'])
            idx_wkt_lim = get_col_idx_limites(['GEOMETRIA_WKT', 'WKT'])

            def get_row_val_limites(row, idx):
                return str(row[idx]).strip() if 0 <= idx < len(row) else ""

            for row in rows[1:]:
                if not row:
                    continue

                if idx_qrcode_lim >= 0 and not qrcode_imovel:
                    q_val = get_row_val_limites(row, idx_qrcode_lim)
                    if q_val:
                        qrcode_imovel = q_val

                do_vertice = get_row_val_limites(row, idx_do_vertice)
                ao_vertice = get_row_val_limites(row, idx_ao_vertice)
                if not do_vertice or not ao_vertice:
                    continue

                vertices_linestring = parse_wkt_linestring(get_row_val_limites(row, idx_wkt_lim))

                segmentos_confrontacao.append({
                    "do_vertice": do_vertice.upper(),
                    "ao_vertice": ao_vertice.upper(),
                    "confrontante_desc": get_row_val_limites(row, idx_confrontante_desc) or None,
                    "azimute": parse_num_robust(get_row_val_limites(row, idx_azimute)),
                    "comprimento": parse_num_robust(get_row_val_limites(row, idx_comprimento)),
                    "vertices": vertices_linestring,
                })

            if not qrcode_imovel:
                qrcode_imovel = f"CSV_{os.path.splitext(filename)[0]}"

            if not segmentos_confrontacao:
                raise HTTPException(status_code=400, detail="Nenhum segmento de confrontação (DO_VERTICE/AO_VERTICE) foi localizado no arquivo de limites.")

        # Caso B: Vértices (ou fallback)
        else:
            def get_col_idx(col_names):
                for name in col_names:
                    if name in headers:
                        return headers.index(name)
                return -1

            idx_qrcode = get_col_idx(['QRCODE'])
            idx_codigo = get_col_idx(['CODIGO', 'VERTICE', 'DO_VERTICE', 'NOME', 'MARCO', 'PONTO', 'CODIGO_VERTICE', 'NOME_VERTICE', 'DENOMINACAO', 'ID', 'NUMERO'])
            idx_tipo = get_col_idx(['TIPO_VERTICE', 'TIPO', 'TIPO_MARCO'])
            idx_x = get_col_idx(['X', 'LONGITUDE', 'ESTE', 'EASTING', 'COORD_X', 'LONG', 'E', 'LONGITUDE_DECIMAL', 'X_UTM'])
            idx_y = get_col_idx(['Y', 'LATITUDE', 'NORTE', 'NORTHING', 'COORD_Y', 'LAT', 'N', 'LATITUDE_DECIMAL', 'Y_UTM'])
            idx_z = get_col_idx(['Z', 'ALTITUDE', 'ALT', 'ELEVATION', 'HEIGHT', 'H'])
            idx_wkt = get_col_idx(['GEOMETRIA_WKT', 'WKT'])
            idx_metodo = get_col_idx(['METODO_POSICIONAMENTO', 'METODO'])
            idx_sigma_x = get_col_idx(['SIGMA_X', 'SIGMA_E'])
            idx_sigma_y = get_col_idx(['SIGMA_Y', 'SIGMA_N'])
            idx_sigma_z = get_col_idx(['SIGMA_Z', 'SIGMA_ALT'])

            for row in rows[1:]:
                if not row:
                    continue

                def get_row_val(idx):
                    return str(row[idx]).strip() if 0 <= idx < len(row) else ""

                if idx_qrcode >= 0 and not qrcode_imovel:
                    q_val = get_row_val(idx_qrcode)
                    if q_val:
                        qrcode_imovel = q_val

                raw_vertice = get_row_val(idx_codigo)
                tipo, num, vertice = extract_codigo_parts(raw_vertice)
                if not vertice:
                    continue

                val_x = get_row_val(idx_x)
                val_y = get_row_val(idx_y)
                val_wkt = get_row_val(idx_wkt)

                wkt_lon, wkt_lat = parse_wkt_point(val_wkt)
                lat, lon, este, norte = None, None, None, None

                if val_x or val_y:
                    lat, lon, este, norte = resolver_coordenadas_robust(val_x, val_y, fuso_utm)

                if (lat is None or lon is None) and wkt_lat is not None and wkt_lon is not None:
                    lat, lon = wkt_lat, wkt_lon
                    if este is None or norte is None:
                        _, _, este, norte = resolver_coordenadas_robust(lon, lat, fuso_utm)

                pontos_detetados.append({
                    "tipo_ponto": tipo or "V",
                    "numero": num or 0,
                    "codigo_completo": vertice,
                    "norte": norte,
                    "este": este,
                    "altitude": parse_num_robust(get_row_val(idx_z)) or 0.0,
                    "lat": lat,
                    "lon": lon,
                    "sigma_n": parse_num_robust(get_row_val(idx_sigma_y)) or 0.0,
                    "sigma_e": parse_num_robust(get_row_val(idx_sigma_x)) or 0.0,
                    "sigma_z": parse_num_robust(get_row_val(idx_sigma_z)) or 0.0,
                    "metodo_posicionamento": get_row_val(idx_metodo) or "PG1"
                })

    # Tratamento caso arquivo de limites / segmentos de confrontação (Caso C)
    # IMPORTANTE: este arquivo NUNCA deve inserir, apagar ou alterar registros da tabela
    # `pontos` — os vértices já vêm do arquivo de vértices. Aqui só guardamos a poligonal
    # do perímetro (para desenho no mapa) e a descrição de confrontação de cada segmento.
    if is_limites_segmentos:
        try:
            anel = []
            for seg in segmentos_confrontacao:
                pts = seg.get("vertices") or []
                if not pts:
                    continue
                if not anel:
                    anel.extend(pts)
                else:
                    inicio = 1 if pts[0] == anel[-1] else 0
                    anel.extend(pts[inicio:])

            if anel and anel[0] != anel[-1]:
                anel.append(anel[0])

            poligono_wkt = None
            if len(anel) >= 4:
                coords_str = ", ".join(f"{lon} {lat}" for lon, lat in anel)
                poligono_wkt = f"POLYGON(({coords_str}))"

            confrontacoes_json = json.dumps(segmentos_confrontacao, ensure_ascii=False)

            with DatabaseManager() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT c.id, p.nome, c.pessoa_id, c.nome_propriedade FROM confrontantes c
                    JOIN pessoas p ON c.pessoa_id = p.id
                    WHERE c.levantamento_id = ? AND c.codigo_incra_imovel = ?
                """, (id, qrcode_imovel))
                row_conf = cursor.fetchone()

                if row_conf:
                    confrontante_id = row_conf["id"]
                    nome_propriedade_final = row_conf["nome_propriedade"] or "Propriedade Vizinha"
                else:
                    nome_detentor = f"Vizinho SIGEF - {qrcode_imovel[:8]}"
                    nome_propriedade_final = "Propriedade Vizinha"
                    cursor.execute("INSERT INTO pessoas (nome) VALUES (?)", (nome_detentor,))
                    pessoa_id = cursor.lastrowid
                    cursor.execute(
                        "INSERT INTO confrontantes (pessoa_id, levantamento_id, nome_propriedade, codigo_incra_imovel) VALUES (?, ?, ?, ?)",
                        (pessoa_id, id, nome_propriedade_final, qrcode_imovel)
                    )
                    confrontante_id = cursor.lastrowid

                cursor.execute(
                    "UPDATE confrontantes SET poligono_wkt = ?, confrontacoes_json = ? WHERE id = ?",
                    (poligono_wkt, confrontacoes_json, confrontante_id)
                )
                conn.commit()

            return {
                "success": True,
                "confrontante": {"id": confrontante_id, "nome_propriedade": nome_propriedade_final},
                "segmentos_importados": len(segmentos_confrontacao),
                "mensagem": f"Limites do vizinho importados: {len(segmentos_confrontacao)} segmento(s) de confrontação processados."
            }
        except Exception as e_db:
            logging.getLogger(__name__).error(f"Erro ao salvar limites/segmentos do vizinho no banco: {e_db}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Erro ao persistir limites do vizinho: {str(e_db)}")

    # Ingestão de Vértices e Polígonos
    if not qrcode_imovel:
        qrcode_imovel = f"CSV_{os.path.splitext(filename)[0]}"

    if not pontos_detetados:
        raise HTTPException(status_code=400, detail="Nenhum ponto ou geometria válida no formato de vértice ou WKT foi localizado no arquivo.")

    try:
        with DatabaseManager() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT c.id, p.nome, c.nome_propriedade FROM confrontantes c
                JOIN pessoas p ON c.pessoa_id = p.id
                WHERE c.levantamento_id = ? AND c.codigo_incra_imovel = ?
            """, (id, qrcode_imovel))
            row_conf = cursor.fetchone()

            if row_conf:
                confrontante_id = row_conf["id"]
                if nome_propriedade and nome_propriedade != row_conf["nome_propriedade"]:
                    cursor.execute("UPDATE confrontantes SET nome_propriedade = ? WHERE id = ?", (nome_propriedade, confrontante_id))
                else:
                    nome_propriedade = row_conf["nome_propriedade"]
                nome_detentor = row_conf["nome"]
            else:
                nome_detentor = f"Vizinho SIGEF - {qrcode_imovel[:8]}" if not is_poligono_only else f"Proprietário de {nome_propriedade}"
                if not nome_propriedade:
                    nome_propriedade = "Propriedade Vizinha"

                cursor.execute("INSERT INTO pessoas (nome) VALUES (?)", (nome_detentor,))
                pessoa_id = cursor.lastrowid

                cursor.execute(
                    "INSERT INTO confrontantes (pessoa_id, levantamento_id, nome_propriedade, codigo_incra_imovel) VALUES (?, ?, ?, ?)",
                    (pessoa_id, id, nome_propriedade, qrcode_imovel)
                )
                confrontante_id = cursor.lastrowid

            cursor.execute(
                "DELETE FROM pontos WHERE levantamento_id = ? AND confrontante_id = ? AND ponto_vizinho = 1",
                (id, confrontante_id)
            )

            dados_json = json.dumps({"tipo_limite": "Limite de Propriedade", "origem": "SIGEF / INCRA"})
            pontos_to_insert = [
                (
                    id, None, pt["codigo_completo"], pt["tipo_ponto"], pt["lat"], pt["lon"], pt["altitude"],
                    pt["norte"], pt["este"], pt["altitude"], pt["sigma_n"], pt["sigma_e"], pt["sigma_z"],
                    "CORRIGIDO", pt["metodo_posicionamento"],
                    filename, 0, confrontante_id, 1, dados_json
                )
                for pt in pontos_detetados
            ]

            cursor.executemany(
                """
                INSERT INTO pontos (
                    levantamento_id, matricula_id, nome_vertice, tipo_ponto, lat, lon, alt,
                    n_original, e_original, alt_original, sigma_n, sigma_e, sigma_z,
                    status_ponto, metodo_posicionamento,
                    arquivo_origem, origem_homologada, confrontante_id, ponto_vizinho, dados_vizinho_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                pontos_to_insert
            )

            # Cruzamento com os pontos do levantamento atual para vincular confrontante aos segmentos
            cursor.execute(
                "SELECT id, nome_vertice, lat, lon FROM pontos WHERE levantamento_id = ? AND (ponto_vizinho IS NULL OR ponto_vizinho = 0)",
                (id,)
            )
            nossos_pontos = cursor.fetchall()

            pontos_vizinho_coincidentes = []
            for n_pt in nossos_pontos:
                pt_viz_match = next((v for v in pontos_detetados if v["codigo_completo"].upper() == n_pt["nome_vertice"].upper()), None)
                if pt_viz_match:
                    pontos_vizinho_coincidentes.append(n_pt["id"])
                    continue

                for v in pontos_detetados:
                    if v["lat"] is not None and v["lon"] is not None and n_pt["lat"] is not None and n_pt["lon"] is not None:
                        d_lat = abs(v["lat"] - n_pt["lat"])
                        d_lon = abs(v["lon"] - n_pt["lon"])
                        if d_lat < 0.0000005 and d_lon < 0.0000005:
                            pontos_vizinho_coincidentes.append(n_pt["id"])
                            break

            if pontos_vizinho_coincidentes:
                valores_in = ",".join(str(pid) for pid in pontos_vizinho_coincidentes)
                query_update_seg = f"""
                    UPDATE segmentos
                    SET confrontante_id = ?
                    WHERE levantamento_id = ? 
                      AND (ponto_inicio_id IN ({valores_in}) OR ponto_fim_id IN ({valores_in}))
                """
                cursor.execute(query_update_seg, (confrontante_id, id))

            conn.commit()

        prop_exibida = f"{nome_propriedade} ({nome_detentor})" if nome_propriedade else nome_detentor
        return {
            "success": True,
            "confrontante": {
                "id": confrontante_id,
                "nome": nome_detentor,
                "propriedade": nome_propriedade
            },
            "pontos_importados": len(pontos_detetados),
            "pontos": pontos_detetados,
            "mensagem": f"Importação concluída: {len(pontos_detetados)} pontos do vizinho '{prop_exibida}' importados."
        }
    except Exception as e_db:
        logging.getLogger(__name__).error(f"Erro ao salvar pontos do vizinho no banco: {e_db}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Erro ao persistir informações no banco: {str(e_db)}")

@router.get("/levantamentos/{id}/pontos-vizinhos")
def get_pontos_vizinhos(id: int):
    try:
        query = """
            SELECT p.id, p.levantamento_id, p.nome_vertice, p.tipo_ponto, p.lat, p.lon, p.alt,
                   p.sigma_n, p.sigma_e, p.sigma_z, p.confrontante_id, p.dados_vizinho_json,
                   COALESCE(pe.nome, 'Vizinho Desconhecido') as nome_confrontante,
                   COALESCE(c.nome_propriedade, 'Propriedade Vizinha') as nome_propriedade
            FROM pontos p
            LEFT JOIN confrontantes c ON p.confrontante_id = c.id
            LEFT JOIN pessoas pe ON c.pessoa_id = pe.id
            WHERE p.levantamento_id = ? AND p.ponto_vizinho = 1 AND (p.ignorar_poligono IS NULL OR p.ignorar_poligono = 0)
            ORDER BY p.id ASC
        """
        rows = [dict(r) for r in execute_query(query, params=(id,), fetch_all=True)]
        return rows
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/levantamentos/{id}/pontos-vizinhos")
def limpar_pontos_vizinhos(id: int):
    verificar_levantamento_arquivado(id)
    try:
        execute_query("DELETE FROM pontos WHERE levantamento_id = ? AND ponto_vizinho = 1", params=(id,), commit=True)
        execute_query(
            """
            DELETE FROM confrontantes 
            WHERE levantamento_id = ? 
              AND codigo_incra_imovel IS NOT NULL 
              AND id NOT IN (SELECT DISTINCT confrontante_id FROM segmentos WHERE levantamento_id = ? AND confrontante_id IS NOT NULL)
            """,
            params=(id, id),
            commit=True
        )
        return {"success": True, "message": "Todos os pontos de vizinhos foram removidos com sucesso."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/pontos/{pid}/toggle-ignorar-vizinho")
def toggle_ignorar_vizinho(pid: int):
    try:
        row = execute_query("SELECT levantamento_id, ignorar_poligono FROM pontos WHERE id = ?", params=(pid,), fetch_one=True)
        if not row:
            raise HTTPException(status_code=404, detail="Ponto não encontrado.")
            
        verificar_levantamento_arquivado(row["levantamento_id"])
        
        novo_status = 1 if not row["ignorar_poligono"] else 0
        execute_query("UPDATE pontos SET ignorar_poligono = ? WHERE id = ?", params=(novo_status, pid), commit=True)
        return {"success": True, "ignorar_poligono": novo_status}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        raise HTTPException(status_code=500, detail=str(e))