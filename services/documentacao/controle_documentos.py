# -*- coding: utf-8 -*-
"""
Controle de versão, hash determinístico de conteúdo e registro de impressão de documentos.

Regras principais:
- Visualizar (preview) calcula o hash atual sem gravar registro no banco.
- Imprimir grava o evento em `documentos_emitidos` com código composto separado por traços,
  sem indicador `vXX` visível no papel:
    <MATRICULA>-<SIGLA>-<AAMMDD>-<HHMMSS>-<HASH6>
- O hash ignora barra de controle e a data por extenso do dia da emissão para não gerar
  falsos positivos na virada do dia.
"""

from __future__ import annotations

import hashlib
import html as _html
import logging
import re
from datetime import datetime
from typing import Any

from database.connection import execute_query
from services.documentacao.cartorio.utils import (
    esc,
    json_para_script,
    obter_data_extenso,
    renderizar_tabela_documento,
)

logger = logging.getLogger(__name__)


CATALOGO_PECAS: dict[str, dict[str, Any]] = {
    "req_cartorio": {
        "sigla": "REQ",
        "rotulo": "Requerimento de Retificação",
        "grupo": "cartorio",
        "botao_id": "btn-emitir-req-cartorio",
        "precisa_vertices": True,
        "opcional": False,
    },
    "laudo_tec": {
        "sigla": "LAU",
        "rotulo": "Laudo Técnico Descritivo",
        "grupo": "cartorio",
        "botao_id": "btn-emitir-laudo-tec",
        "precisa_vertices": True,
        "opcional": False,
    },
    "decl_resp": {
        "sigla": "DRL",
        "rotulo": "Declaração de Responsabilidade",
        "grupo": "cartorio",
        "botao_id": "btn-emitir-decl-resp",
        "precisa_vertices": False,
        "opcional": False,
    },
    "termo_sigef": {
        "sigla": "TSG",
        "rotulo": "Termo Resp. SIGEF",
        "grupo": "sigef",
        "botao_id": "btn-emitir-termo-sigef",
        "precisa_vertices": False,
        "opcional": False,
    },
    "manual_prop": {
        "sigla": "MAN",
        "rotulo": "Manual do Proprietário",
        "grupo": "sigef",
        "botao_id": "btn-emitir-manual-proprietario",
        "precisa_vertices": False,
        "opcional": False,
    },
    "anuencia_desmembramento": {
        "sigla": "DSM",
        "rotulo": "Anuência de Desmembramento",
        "grupo": "eventual",
        "botao_id": "btn-emitir-anuencia-desmembramento",
        "precisa_vertices": False,
        "opcional": True,
    },
    "averbacao_casamento": {
        "sigla": "AVE",
        "rotulo": "Averbação de Casamento",
        "grupo": "eventual",
        "botao_id": "btn-emitir-averbacao-casamento",
        "precisa_vertices": False,
        "opcional": True,
    },
    "dispensa_via": {
        "sigla": "VIA",
        "rotulo": "Dispensa de Anuência de Estrada",
        "grupo": "eventual",
        "botao_id": "btn-emitir-dispensa-via",
        "precisa_vertices": False,
        "opcional": True,
    },
    "anuencia_ind": {
        "sigla": "ANU",
        "rotulo": "Declaração de Anuência",
        "grupo": "confrontante",
        "botao_id": None,
        "precisa_vertices": True,
        "opcional": False,
    },
    "anuencia_usufruto": {
        "sigla": "USU",
        "rotulo": "Anuência de Usufruto",
        "grupo": "confrontante",
        "botao_id": None,
        "precisa_vertices": True,
        "opcional": True,
    },
    "anuencia_lote": {
        "sigla": "ANL",
        "rotulo": "Lote de Anuências",
        "grupo": "confrontante",
        "botao_id": "btn-anuencia-lote",
        "precisa_vertices": True,
        "opcional": False,
    },
    "laudo_fronteira": {
        "sigla": "FRT",
        "rotulo": "Laudo Técnico de Fronteira",
        "grupo": "fronteira",
        "botao_id": None,
        "precisa_vertices": False,
        "opcional": True,
    },
    "req_ratificacao": {
        "sigla": "RAT",
        "rotulo": "Requerimento de Ratificação",
        "grupo": "fronteira",
        "botao_id": None,
        "precisa_vertices": False,
        "opcional": True,
    },
    "dossie_lote": {
        "sigla": "DOS",
        "rotulo": "Dossiê de Georreferenciamento",
        "grupo": "dossie",
        "botao_id": "btn-imprimir-dossie",
        "precisa_vertices": False,
        "opcional": False,
    },
}

# Peças cujo conteúdo depende de dados digitados na hora de imprimir (TRT, CNS, parcelas, faixas...).
# O painel não os conhece: hash diferente aqui não prova que a peça mudou.
PECAS_COM_PARAMETROS = {
    "req_cartorio", "laudo_tec", "termo_sigef", "anuencia_desmembramento",
    "averbacao_casamento", "dispensa_via", "laudo_fronteira",
}

ORDEM_DOSSIE = [
    "req_cartorio",
    "laudo_tec",
    "decl_resp",
    "termo_sigef",
    "manual_prop",
    "averbacao_casamento",
    "anuencia_desmembramento",
    "dispensa_via",
    "laudo_fronteira",
    "req_ratificacao",
]

_RE_BLOCO_BARRA = re.compile(r"<!-- BARRA_ACOES_INICIO -->.*?<!-- BARRA_ACOES_FIM -->", re.DOTALL)
_RE_BLOCO_CONTROLE = re.compile(r"<!-- CONTROLE_CONTROLE_INICIO -->.*?<!-- CONTROLE_CONTROLE_FIM -->", re.DOTALL)
_RE_SCRIPT_AVISO = re.compile(r"<script data-aviso-offline>.*?</script>", re.DOTALL)
_RE_SCRIPT_CONTROLE = re.compile(r"<script data-controle-impressao>.*?</script>", re.DOTALL)
_RE_LOTE_CONF = re.compile(
    r"<!-- CONFRONTANTE_LOTE_INICIO:(\d+) -->(.*?)<!-- CONFRONTANTE_LOTE_FIM:\1 -->",
    re.DOTALL,
)


def _garantir_tabela_documentos_emitidos():
    """Garante existência da tabela caso uma conexão isolada de teste ou script rode antes de init_db."""
    execute_query(
        """
        CREATE TABLE IF NOT EXISTS documentos_emitidos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            levantamento_id INTEGER NOT NULL,
            matricula_id INTEGER NOT NULL,
            confrontante_id INTEGER,
            tipo_peca TEXT NOT NULL,
            sigla_peca TEXT NOT NULL,
            codigo_documento TEXT NOT NULL,
            hash_conteudo TEXT NOT NULL,
            lote_id TEXT,
            status TEXT NOT NULL DEFAULT 'IMPRESSO' CHECK(status IN ('IMPRESSO', 'CANCELADO')),
            emitido_por TEXT DEFAULT 'Operador',
            emitido_em DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (levantamento_id) REFERENCES levantamentos(id) ON DELETE CASCADE,
            FOREIGN KEY (matricula_id) REFERENCES matriculas(id) ON DELETE CASCADE
        )
        """,
        commit=True,
    )


def sigla_da_peca(tipo_peca: str, confrontante_id: int | None = None) -> str:
    info = CATALOGO_PECAS.get(tipo_peca) or {}
    base = str(info.get("sigla") or tipo_peca[:3]).upper()
    if confrontante_id is not None and int(confrontante_id) > 0:
        return f"{base}{int(confrontante_id):02d}"
    return base


def rotulo_da_peca(tipo_peca: str) -> str:
    info = CATALOGO_PECAS.get(tipo_peca) or {}
    return str(info.get("rotulo") or tipo_peca)


def _normalizar_prefixo_matricula(numero_matricula: str | None, matricula_id: int) -> str:
    bruto = str(numero_matricula or "").strip()
    digitos = re.sub(r"[^A-Za-z0-9]", "", bruto).upper()
    if not digitos:
        return f"M{matricula_id}"
    if len(digitos) > 12:
        return digitos[:12]
    return digitos


def calcular_hash_conteudo_html(html: str) -> str:
    """Hash SHA-256 determinístico do conteúdo imprimível, imune à data do dia e blocos de UI."""
    limpo = _RE_BLOCO_BARRA.sub("", html or "")
    limpo = _RE_BLOCO_CONTROLE.sub("", limpo)
    limpo = _RE_SCRIPT_AVISO.sub("", limpo)
    limpo = _RE_SCRIPT_CONTROLE.sub("", limpo)

    data_hoje_extenso = obter_data_extenso()
    if data_hoje_extenso:
        limpo = limpo.replace(data_hoje_extenso, "{DATA_EXTENSO_EMISSAO}")

    limpo = re.sub(r"\s+", " ", limpo).strip()
    return hashlib.sha256(limpo.encode("utf-8")).hexdigest().upper()


def montar_codigo_documento(
    numero_matricula: str | None,
    matricula_id: int,
    tipo_peca: str,
    hash_conteudo: str,
    confrontante_id: int | None = None,
    momento: datetime | None = None,
) -> str:
    dt = momento or datetime.now()
    prefixo = _normalizar_prefixo_matricula(numero_matricula, matricula_id)
    sigla = sigla_da_peca(tipo_peca, confrontante_id=confrontante_id)
    stamp = dt.strftime("%y%m%d-%H%M%S")
    hash6 = (hash_conteudo or "000000")[:6].upper()
    return f"{prefixo}-{sigla}-{stamp}-{hash6}"


def _obter_info_contexto(lev_id: int | None, matricula_id: int | None, confrontante_id: int | None = None) -> dict:
    numero_matricula = ""
    nome_imovel = ""
    nome_confrontante = ""

    if matricula_id:
        row_mat = execute_query(
            """
            SELECT m.numero_matricula, p.nome_propriedade
            FROM matriculas m
            LEFT JOIN propriedades p ON m.propriedade_id = p.id
            WHERE m.id = ?
            """,
            params=(matricula_id,),
            fetch_one=True,
        )
        if row_mat:
            numero_matricula = str(row_mat["numero_matricula"] or "").strip()
            nome_imovel = str(row_mat["nome_propriedade"] or "").strip()

    if not nome_imovel and lev_id:
        row_lev = execute_query(
            """
            SELECT p.nome_propriedade
            FROM levantamentos l
            LEFT JOIN propriedades p ON l.propriedade_id = p.id
            WHERE l.id = ?
            """,
            params=(lev_id,),
            fetch_one=True,
        )
        if row_lev:
            nome_imovel = str(row_lev["nome_propriedade"] or "").strip()

    if confrontante_id:
        row_conf = execute_query(
            """
            SELECT COALESCE(p.nome, c.nome) AS nome
            FROM confrontantes c
            LEFT JOIN pessoas p ON c.pessoa_id = p.id
            WHERE c.id = ?
            """,
            params=(confrontante_id,),
            fetch_one=True,
        )
        if row_conf:
            nome_confrontante = str(row_conf["nome"] or "").strip()

    return {
        "numero_matricula": numero_matricula,
        "nome_imovel": nome_imovel,
        "nome_confrontante": nome_confrontante,
    }


def buscar_ultima_impressao(
    lev_id: int,
    matricula_id: int,
    tipo_peca: str,
    confrontante_id: int | None = None,
) -> dict | None:
    _garantir_tabela_documentos_emitidos()
    if confrontante_id is None:
        row = execute_query(
            """
            SELECT id, levantamento_id, matricula_id, confrontante_id, tipo_peca, sigla_peca,
                   codigo_documento, hash_conteudo, lote_id, status, emitido_por, emitido_em
            FROM documentos_emitidos
            WHERE levantamento_id = ? AND matricula_id = ? AND tipo_peca = ?
              AND (confrontante_id IS NULL OR confrontante_id = 0)
              AND status = 'IMPRESSO'
            ORDER BY emitido_em DESC, id DESC
            LIMIT 1
            """,
            params=(lev_id, matricula_id, tipo_peca),
            fetch_one=True,
        )
    else:
        row = execute_query(
            """
            SELECT id, levantamento_id, matricula_id, confrontante_id, tipo_peca, sigla_peca,
                   codigo_documento, hash_conteudo, lote_id, status, emitido_por, emitido_em
            FROM documentos_emitidos
            WHERE levantamento_id = ? AND matricula_id = ? AND tipo_peca = ?
              AND confrontante_id = ?
              AND status = 'IMPRESSO'
            ORDER BY emitido_em DESC, id DESC
            LIMIT 1
            """,
            params=(lev_id, matricula_id, tipo_peca, confrontante_id),
            fetch_one=True,
        )
    return dict(row) if row else None


def registrar_impressao(
    lev_id: int,
    matricula_id: int,
    tipo_peca: str,
    hash_conteudo: str,
    confrontante_id: int | None = None,
    codigo_documento: str | None = None,
    lote_id: str | None = None,
    emitido_por: str = "Operador",
) -> dict:
    _garantir_tabela_documentos_emitidos()
    ctx = _obter_info_contexto(lev_id, matricula_id, confrontante_id)
    agora = datetime.now()
    sigla = sigla_da_peca(tipo_peca, confrontante_id=confrontante_id)
    hash_norm = (hash_conteudo or "").strip().upper()
    if len(hash_norm) < 6:
        raise ValueError("Hash de conteúdo inválido.")

    codigo_final = (codigo_documento or "").strip()
    if not codigo_final:
        codigo_final = montar_codigo_documento(
            ctx["numero_matricula"],
            matricula_id,
            tipo_peca,
            hash_norm,
            confrontante_id=confrontante_id,
            momento=agora,
        )

    emitido_em_str = agora.strftime("%Y-%m-%d %H:%M:%S")
    row_id = execute_query(
        """
        INSERT INTO documentos_emitidos (
            levantamento_id, matricula_id, confrontante_id, tipo_peca, sigla_peca,
            codigo_documento, hash_conteudo, lote_id, status, emitido_por, emitido_em
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'IMPRESSO', ?, ?)
        """,
        params=(
            lev_id,
            matricula_id,
            confrontante_id,
            tipo_peca,
            sigla,
            codigo_final,
            hash_norm,
            lote_id,
            emitido_por or "Operador",
            emitido_em_str,
        ),
        commit=True,
    )
    return {
        "id": row_id,
        "levantamento_id": lev_id,
        "matricula_id": matricula_id,
        "confrontante_id": confrontante_id,
        "tipo_peca": tipo_peca,
        "sigla_peca": sigla,
        "codigo_documento": codigo_final,
        "hash_conteudo": hash_norm,
        "hash_curto": hash_norm[:6],
        "lote_id": lote_id,
        "status": "IMPRESSO",
        "emitido_por": emitido_por or "Operador",
        "emitido_em": emitido_em_str,
    }


def registrar_impressao_ou_lote(
    lev_id: int,
    matricula_id: int,
    tipo_peca: str,
    hash_conteudo: str,
    confrontante_id: int | None = None,
    codigo_documento: str | None = None,
    lote_id: str | None = None,
    itens_lote: list[dict] | None = None,
    emitido_por: str = "Operador",
) -> dict:
    """Registra a impressão de uma peça única ou de um lote/dossiê (gravando também cada item filho)."""
    itens = itens_lote or []
    lote_efetivo = lote_id or (f"L{datetime.now().strftime('%y%m%d-%H%M%S')}" if itens else None)
    principal = registrar_impressao(
        lev_id=lev_id,
        matricula_id=matricula_id,
        tipo_peca=tipo_peca,
        hash_conteudo=hash_conteudo,
        confrontante_id=confrontante_id,
        codigo_documento=codigo_documento,
        lote_id=lote_efetivo,
        emitido_por=emitido_por,
    )
    registrados_filhos = []
    for item in itens:
        t_filho = item.get("tipo_peca")
        h_filho = item.get("hash_conteudo")
        if not t_filho or not h_filho:
            continue
        reg_f = registrar_impressao(
            lev_id=lev_id,
            matricula_id=matricula_id,
            tipo_peca=str(t_filho),
            hash_conteudo=str(h_filho),
            confrontante_id=item.get("confrontante_id"),
            codigo_documento=item.get("codigo_documento"),
            lote_id=item.get("lote_id") or lote_efetivo,
            emitido_por=emitido_por,
        )
        registrados_filhos.append(reg_f)
    return {**principal, "itens_registrados": registrados_filhos}


def cancelar_registro_impressao(registro_id: int) -> bool:
    _garantir_tabela_documentos_emitidos()
    row = execute_query(
        "SELECT id FROM documentos_emitidos WHERE id = ?",
        params=(registro_id,),
        fetch_one=True,
    )
    if not row:
        return False
    execute_query(
        "UPDATE documentos_emitidos SET status = 'CANCELADO' WHERE id = ?",
        params=(registro_id,),
        commit=True,
    )
    return True


def _formatar_data_hora_curta(emitido_em: str | None) -> str:
    if not emitido_em:
        return ""
    texto = str(emitido_em).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(texto[:19], fmt)
            return dt.strftime("%d/%m %H:%M")
        except ValueError:
            continue
    return texto


def _construir_rodape_controle_html(identificacao_esq: str, codigo_documento: str, eh_preview: bool = True) -> str:
    aviso_preview = "PRÉVIA" if eh_preview else ""
    return (
        '<!-- CONTROLE_CONTROLE_INICIO -->'
        '<div class="rodape-controle-doc" data-controle-rodape>'
        f'<span class="rodape-controle-esq">{esc(identificacao_esq)}</span>'
        '<span class="rodape-controle-dir">'
        f'<span data-controle-status-texto>{esc(aviso_preview)}</span>'
        f'<code data-controle-codigo>{esc(codigo_documento)}</code>'
        '</span>'
        '</div>'
        '<!-- CONTROLE_CONTROLE_FIM -->'
    )


def _construir_script_controle(
    lev_id: int,
    matricula_id: int,
    tipo_peca: str,
    hash_conteudo: str,
    codigo_preview: str,
    confrontante_id: int | None = None,
    itens_lote: list[dict] | None = None,
    ultima: dict | None = None,
) -> str:
    payload_meta = {
        "levId": lev_id,
        "matriculaId": matricula_id,
        "confrontanteId": confrontante_id,
        "tipoPeca": tipo_peca,
        "hashConteudo": hash_conteudo,
        "hashCurto": hash_conteudo[:6],
        "codigoPreview": codigo_preview,
        "itensLote": itens_lote or [],
        "ultimaImpressao": {
            "codigo": ultima["codigo_documento"],
            "emitidoEm": _formatar_data_hora_curta(ultima.get("emitido_em")),
            "igualAtual": (ultima.get("hash_conteudo") or "").upper() == hash_conteudo.upper(),
        } if ultima else None,
    }
    meta_json = json_para_script(payload_meta)

    return f"""<script data-controle-impressao>
(function () {{
  var META = {meta_json};
  window.__DOC_CONTROLE__ = META;
  var registradoNestaAba = false;
  var imprimindo = false;

  function formatarAgoraCodigo(codigoBase) {{
    var d = new Date();
    var p2 = function (n) {{ return String(n).padStart(2, '0'); }};
    var stamp = String(d.getFullYear()).slice(-2) + p2(d.getMonth() + 1) + p2(d.getDate()) + '-' + p2(d.getHours()) + p2(d.getMinutes()) + p2(d.getSeconds());
    var partes = String(codigoBase || '').split('-');
    if (partes.length >= 5) {{
      partes[partes.length - 3] = stamp.slice(0, 6);
      partes[partes.length - 2] = stamp.slice(7);
      return partes.join('-');
    }}
    return codigoBase;
  }}

  function atualizarRodapeDom(codigo, statusTexto) {{
    if (!META.itensLote || META.itensLote.length === 0) {{
      document.querySelectorAll('[data-controle-codigo]').forEach(function (el) {{
        if (codigo) el.textContent = codigo;
      }});
    }}
    document.querySelectorAll('[data-controle-status-texto]').forEach(function (el) {{
      el.textContent = statusTexto === 'Impresso agora' ? '' : (statusTexto || '');
    }});
    var pill = document.getElementById('pill-controle-versao');
    if (pill && codigo) {{
      pill.textContent = (statusTexto ? statusTexto + ' · ' : '') + codigo;
    }}
  }}

  function montarBadgeInicial() {{
    var bar = document.querySelector('.no-print');
    if (!bar || document.getElementById('pill-controle-versao')) return;
    var wrap = bar.querySelector('[data-barra-info]') || bar.querySelector('div > div:last-child') || bar.firstElementChild;
    if (!wrap) return;
    var pill = document.createElement('div');
    pill.id = 'pill-controle-versao';
    pill.style.cssText = 'display:inline-flex;align-items:center;gap:6px;margin-top:4px;padding:2px 8px;border-radius:6px;font-family:monospace;font-size:10px;border:1px solid rgba(255,255,255,0.14);background:rgba(255,255,255,0.06);color:#cbd5e1';
    if (META.ultimaImpressao) {{
      if (META.ultimaImpressao.igualAtual) {{
        pill.style.borderColor = 'rgba(16,185,129,0.4)';
        pill.style.background = 'rgba(16,185,129,0.12)';
        pill.style.color = '#6ee7b7';
        pill.textContent = 'Idêntico à impressão de ' + META.ultimaImpressao.emitidoEm + ' · ' + META.ultimaImpressao.codigo;
      }} else {{
        pill.style.borderColor = 'rgba(245,158,11,0.45)';
        pill.style.background = 'rgba(245,158,11,0.12)';
        pill.style.color = '#fcd34d';
        pill.textContent = 'Dados alterados desde ' + META.ultimaImpressao.emitidoEm + ' · Prévia #' + META.hashCurto;
      }}
    }} else {{
      pill.textContent = 'Pré-visualização (não impressa) · #' + META.hashCurto;
    }}
    wrap.appendChild(pill);
  }}

  function registrarSincronoBeacon() {{
    if (registradoNestaAba || !META.levId || !META.matriculaId) return;
    registradoNestaAba = true;
    var codigo = formatarAgoraCodigo(META.codigoPreview);
    atualizarRodapeDom(codigo, '');
    var url = '/levantamentos/' + META.levId + '/matriculas/' + META.matriculaId + '/documentos/registrar-impressao';
    var payload = JSON.stringify({{
      tipo_peca: META.tipoPeca,
      confrontante_id: META.confrontanteId,
      hash_conteudo: META.hashConteudo,
      codigo_documento: codigo,
      itens_lote: META.itensLote
    }});
    if (navigator.sendBeacon) {{
      navigator.sendBeacon(url, new Blob([payload], {{ type: 'application/json' }}));
    }} else {{
      fetch(url, {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: payload, keepalive: true }}).catch(function () {{}});
    }}
  }}

  async function registrarEmissao() {{
    try {{
      if (!registradoNestaAba && META.levId && META.matriculaId) {{
        var url = '/levantamentos/' + META.levId + '/matriculas/' + META.matriculaId + '/documentos/registrar-impressao';
        var res = await fetch(url, {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{
            tipo_peca: META.tipoPeca,
            confrontante_id: META.confrontanteId,
            hash_conteudo: META.hashConteudo,
            itens_lote: META.itensLote
          }})
        }});
        if (res.ok) {{
          var data = await res.json();
          registradoNestaAba = true;
          atualizarRodapeDom(data.codigo_documento || META.codigoPreview, 'Impresso agora');
          try {{
            if (window.opener && !window.opener.closed) {{
              window.opener.postMessage({{ tipo: 'gerencigeo:documento-impresso', levId: META.levId, matriculaId: META.matriculaId }}, '*');
            }}
          }} catch (e) {{}}
        }}
      }}
    }} catch (err) {{
      console.warn('Falha ao registrar impressão:', err);
    }}
  }}

  window.__gerencigeoImprimir = async function () {{
    if (imprimindo) return;
    imprimindo = true;
    try {{ await registrarEmissao(); }} finally {{
      imprimindo = false;
      window.print();
    }}
  }};

  window.__gerencigeoSalvarPdf = async function (btn) {{
    if (imprimindo) return;
    imprimindo = true;
    try {{
      await registrarEmissao();
      await window.__baixarPdfSimples(btn);
    }} finally {{
      imprimindo = false;
    }}
  }};

  window.addEventListener('beforeprint', function () {{
    if (!registradoNestaAba) registrarSincronoBeacon();
  }});

  document.addEventListener('DOMContentLoaded', function () {{
    montarBadgeInicial();
    document.querySelectorAll('button[onclick*="window.print"]:not([data-acao-salvar-pdf])').forEach(function (btn) {{
      btn.removeAttribute('onclick');
      btn.addEventListener('click', function (e) {{
        e.preventDefault();
        window.__gerencigeoImprimir();
      }});
    }});
  }});
  if (document.readyState !== 'loading') {{
    montarBadgeInicial();
    document.querySelectorAll('button[onclick*="window.print"]:not([data-acao-salvar-pdf])').forEach(function (btn) {{
      btn.removeAttribute('onclick');
      btn.addEventListener('click', function (e) {{
        e.preventDefault();
        window.__gerencigeoImprimir();
      }});
    }});
  }}
}})();
</script>"""


_CSS_RODAPE_CONTROLE = """<style data-controle-impressao-css>
.rodape-controle-doc {
    box-sizing: border-box;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    width: 100%;
    max-width: 21cm;
    margin: 6px auto 0 auto;
    padding: 2px 8px;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 7.5px;
    line-height: 1.2;
    color: #94a3b8;
}
.rodape-controle-esq {
    flex: 1 1 auto;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.rodape-controle-dir {
    flex: 0 0 auto;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
}
.rodape-controle-dir code {
    font-weight: 400;
    color: #94a3b8;
    letter-spacing: 0.01em;
}
@media print {
    .folha-print-controle {
        width: 100% !important;
        max-width: 100% !important;
        border-collapse: collapse !important;
    }
    .folha-print-controle > tbody > tr {
        break-inside: auto !important;
        page-break-inside: auto !important;
    }
    .folha-print-controle > tfoot > tr > td {
        padding: 3mm 0 0 0 !important;
        vertical-align: top !important;
    }
    .folha-print > tfoot > tr > td {
        padding: 2.5mm 1.6cm 0 1.6cm !important;
        vertical-align: top !important;
    }
    .dossie-secao > .folha-print-controle {
        height: 264mm !important;
    }
    .dossie-secao > .folha-print-controle > tbody {
        height: 100% !important;
    }
    .dossie-secao > .folha-print-controle > tfoot > tr > td {
        vertical-align: bottom !important;
        padding: 3mm 0 0 0 !important;
    }
    body[data-doc-unico="1"] .rodape-controle-doc {
        position: fixed !important;
        bottom: 0 !important;
        left: 0 !important;
        right: 0 !important;
        width: 100% !important;
        max-width: 100% !important;
        margin: 0 !important;
        padding: 2px 0 0 0 !important;
        background: #ffffff !important;
    }
    body[data-doc-unico="1"] .folha-print .rodape-controle-doc {
        padding: 2mm 1.6cm 5mm 1.6cm !important;
    }
    .rodape-controle-doc {
        max-width: 100% !important;
        margin: 0 !important;
        padding: 2px 0 0 0 !important;
        font-size: 7px !important;
        color: #94a3b8 !important;
    }
    .rodape-controle-dir code {
        color: #94a3b8 !important;
        font-weight: 400 !important;
    }
    .anuencia-lote-rodape {
        padding: 0 1.6cm !important;
    }
    [data-controle-status-texto] {
        display: none !important;
    }
}
</style>"""


def aplicar_controle_em_html(
    html: str,
    lev_id: int | None,
    matricula_id: int | None,
    tipo_peca: str,
    confrontante_id: int | None = None,
    itens_lote: list[dict] | None = None,
    injetar_ui: bool = True,
) -> tuple[str, str]:
    """
    Calcula o hash determinístico do HTML gerado e, se `injetar_ui=True`, adiciona:
    - CSS + rodapé repetível em todas as folhas impressas (`<tfoot>`)
    - Script de registro exclusivo na impressão (visualizar não gera registro)
    Retorna `(html_final, hash_conteudo)`.
    """
    hash_conteudo = calcular_hash_conteudo_html(html)
    if not injetar_ui or not lev_id or not matricula_id:
        return html, hash_conteudo

    ctx = _obter_info_contexto(lev_id, matricula_id, confrontante_id)
    agora = datetime.now()
    codigo_preview = montar_codigo_documento(
        ctx["numero_matricula"],
        matricula_id,
        tipo_peca,
        hash_conteudo,
        confrontante_id=confrontante_id,
        momento=agora,
    )
    ultima = buscar_ultima_impressao(lev_id, matricula_id, tipo_peca, confrontante_id=confrontante_id)

    # Se for lote de anuências com marcadores por confrontante, injeta rodapé próprio por confrontante e registra itens_lote
    itens_lote_efetivos = list(itens_lote or [])
    saida = html
    if tipo_peca == "anuencia_lote" and _RE_LOTE_CONF.search(saida):
        lote_id_prev = f"L{agora.strftime('%y%m%d-%H%M%S')}"

        def _substituir_conf_lote(match: re.Match) -> str:
            cid = int(match.group(1))
            corpo_c = match.group(2)
            info_c = _obter_info_contexto(lev_id, matricula_id, cid)
            hash_c = calcular_hash_conteudo_html(corpo_c)
            cod_c = montar_codigo_documento(
                ctx["numero_matricula"], matricula_id, "anuencia_ind", hash_c, confrontante_id=cid, momento=agora
            )
            itens_lote_efetivos.append({
                "tipo_peca": "anuencia_ind",
                "confrontante_id": cid,
                "hash_conteudo": hash_c,
                "codigo_documento": cod_c,
                "lote_id": lote_id_prev,
            })
            esq_c = " · ".join(filter(None, [
                ctx["nome_imovel"],
                f"Anuência ({info_c['nome_confrontante'] or f'#{cid}'})",
            ]))
            rodape_c = _construir_rodape_controle_html(esq_c, cod_c, eh_preview=True)
            return f"{corpo_c}\n<div class=\"anuencia-lote-rodape mb-4 print:mb-0\">{rodape_c}</div>"

        saida = _RE_LOTE_CONF.sub(_substituir_conf_lote, saida)

    partes_esq = []
    if ctx["nome_imovel"]:
        partes_esq.append(ctx["nome_imovel"])
    rotulo = "Anuência" if tipo_peca == "anuencia_ind" else rotulo_da_peca(tipo_peca)
    if ctx["nome_confrontante"]:
        rotulo = f"{rotulo} ({ctx['nome_confrontante']})"
    partes_esq.append(rotulo)
    identificacao_esq = " · ".join(partes_esq)

    rodape_html = _construir_rodape_controle_html(identificacao_esq, codigo_preview, eh_preview=True)
    script_html = _construir_script_controle(
        lev_id=lev_id,
        matricula_id=matricula_id,
        tipo_peca=tipo_peca,
        hash_conteudo=hash_conteudo,
        codigo_preview=codigo_preview,
        confrontante_id=confrontante_id,
        itens_lote=itens_lote_efetivos,
        ultima=ultima,
    )

    if "</head>" in saida and "data-controle-impressao-css" not in saida:
        saida = saida.replace("</head>", _CSS_RODAPE_CONTROLE + "\n</head>", 1)

    # Caso A: template já possui <table class="folha-print ..."> com <tfoot><tr><td ...></td></tr></tfoot>
    m_tfoot = re.search(r"(<table[^>]*class=\"[^\"]*folha-print[^\"]*\"[^>]*>.*?<tfoot><tr><td[^>]*>)(</td></tr></tfoot>)", saida, re.DOTALL)
    if m_tfoot:
        saida = saida[:m_tfoot.start(2)] + rodape_html + saida[m_tfoot.start(2):]
    else:
        # Caso B: envolve o conteúdo após a barra de ações até os scripts em uma tabela de impressão com tfoot repetível
        marcador_fim_barra = "<!-- BARRA_ACOES_FIM -->"
        if marcador_fim_barra in saida and "folha-print-controle" not in saida:
            idx_ini = saida.find(marcador_fim_barra) + len(marcador_fim_barra)
            # Encontra início de scripts finais ou </body>
            idx_fim = len(saida)
            for candidato in ("<script data-aviso-offline", "<!-- SCRIPT DE INICIALIZAÇÃO", "<script>", "</body>"):
                pos = saida.find(candidato, idx_ini)
                if pos != -1 and pos < idx_fim:
                    idx_fim = pos
            miolo = saida[idx_ini:idx_fim]
            tabela_envoltoria = (
                '\n<table class="folha-print-controle w-full max-w-[21cm] mx-auto print:max-w-none" style="border-collapse:collapse">'
                f'<tfoot><tr><td style="padding:0">{rodape_html}</td></tr></tfoot>'
                f'<tbody><tr><td style="padding:0;vertical-align:top">{miolo}</td></tr></tbody>'
                '</table>\n'
            )
            saida = saida[:idx_ini] + tabela_envoltoria + saida[idx_fim:]
        elif "</body>" in saida and "data-controle-rodape" not in saida:
            # Caso C: template standalone (ex.: manual_proprietario.html)
            saida = saida.replace("</body>", f'<div class="max-w-4xl mx-auto px-4 pb-4">{rodape_html}</div>\n</body>', 1)

    if "</body>" in saida:
        if tipo_peca not in ("dossie_lote", "anuencia_lote") and "<body" in saida:
            saida = saida.replace("<body", '<body data-doc-unico="1"', 1)
        saida = saida.replace("</body>", script_html + "\n</body>", 1)
    else:
        saida += script_html

    return saida, hash_conteudo


def _gerar_html_peca_por_tipo(lev_id: int, matricula_id: int, tipo_peca: str, params: dict | None = None) -> str:
    """Invoca o gerador oficial da peça para cálculo determinístico de hash ou montagem de dossiê."""
    from services.documentacao.cartorio_generator import CartorioReportGenerator
    from services.documentacao.report_generator import BorderAreaReportGenerator

    p = params or {}
    if tipo_peca == "req_cartorio":
        return CartorioReportGenerator.gerar_requerimento_cartorio_html(
            lev_id, matricula_id, numero_trt=p.get("numero_trt"), data_trt=p.get("data_trt", "")
        )
    if tipo_peca == "laudo_tec":
        return CartorioReportGenerator.gerar_laudo_tecnico_html(
            lev_id, matricula_id, numero_trt=p.get("numero_trt"), data_trt=p.get("data_trt", ""), equipamento=p.get("equipamento", "")
        )
    if tipo_peca == "decl_resp":
        return CartorioReportGenerator.gerar_declaracao_responsabilidade_html(lev_id, matricula_id)
    if tipo_peca == "termo_sigef":
        return CartorioReportGenerator.gerar_termo_responsabilidade_sigef_html(
            lev_id, matricula_id, numero_trt=p.get("numero_trt"), data_trt=p.get("data_trt", "")
        )
    if tipo_peca == "manual_prop":
        return CartorioReportGenerator.gerar_manual_proprietario_html(lev_id, matricula_id)
    if tipo_peca == "anuencia_desmembramento":
        return CartorioReportGenerator.gerar_declaracao_anuencia_desmembramento_html(
            lev_id, matricula_id, codigo_cns=p.get("codigo_cns"), qtd_parcelas=int(p.get("qtd_parcelas") or 3)
        )
    if tipo_peca == "averbacao_casamento":
        return CartorioReportGenerator.gerar_requerimento_averbacao_casamento_html(lev_id=lev_id, matricula_id=matricula_id)
    if tipo_peca == "dispensa_via":
        return CartorioReportGenerator.gerar_declaracao_dispensa_via_html(
            lev_id, matricula_id, numero_trt=p.get("numero_trt"), data_trt=p.get("data_trt", "")
        )
    if tipo_peca == "laudo_fronteira":
        return BorderAreaReportGenerator.gerar_laudo_fronteira_html(
            lev_id, matricula_id, numero_trt=p.get("numero_trt") or "", data_trt=p.get("data_trt", "")
        )
    if tipo_peca == "req_ratificacao":
        return BorderAreaReportGenerator.gerar_requerimento_ratificacao_html(lev_id, matricula_id)
    raise ValueError(f"Tipo de peça desconhecido: {tipo_peca}")


def obter_painel_controle_matricula(lev_id: int, matricula_id: int) -> dict:
    """
    Consolida o status de impressão e integridade (atualizado vs. desatualizado vs. nunca impresso)
    de todas as peças e anuências de uma matrícula.
    """
    _garantir_tabela_documentos_emitidos()

    # Busca último registro IMPRESSO por (tipo_peca, confrontante_id)
    rows = execute_query(
        """
        SELECT id, confrontante_id, tipo_peca, sigla_peca, codigo_documento, hash_conteudo, lote_id, emitido_por, emitido_em
        FROM documentos_emitidos
        WHERE levantamento_id = ? AND matricula_id = ? AND status = 'IMPRESSO'
        ORDER BY emitido_em DESC, id DESC
        """,
        params=(lev_id, matricula_id),
        fetch_all=True,
    )

    ultimos: dict[tuple[str, int], dict] = {}
    for r in rows or []:
        chave = (str(r["tipo_peca"]), int(r["confrontante_id"] or 0))
        if chave not in ultimos:
            ultimos[chave] = dict(r)

    pecas_resultado: dict[str, dict] = {}
    for tipo_peca, info in CATALOGO_PECAS.items():
        if info["grupo"] in ("confrontante", "dossie"):
            continue
        ultimo = ultimos.get((tipo_peca, 0))
        item = {
            "tipo_peca": tipo_peca,
            "sigla": info["sigla"],
            "rotulo": info["rotulo"],
            "botao_id": info["botao_id"],
            "opcional": info["opcional"],
            "estado": "nunca_impresso",
            "ultimo_registro": None,
            "hash_atual": None,
            "hash_curto_atual": None,
        }
        if ultimo:
            item["ultimo_registro"] = {
                "id": ultimo["id"],
                "codigo_documento": ultimo["codigo_documento"],
                "hash_curto": (ultimo["hash_conteudo"] or "")[:6],
                "lote_id": ultimo.get("lote_id"),
                "emitido_em": ultimo["emitido_em"],
                "emitido_em_curto": _formatar_data_hora_curta(ultimo["emitido_em"]),
            }
            # Só gera o HTML para comparar hash se a peça já tiver sido impressa ao menos uma vez
            try:
                html_atual = _gerar_html_peca_por_tipo(lev_id, matricula_id, tipo_peca)
                hash_atual = calcular_hash_conteudo_html(html_atual)
                item["hash_atual"] = hash_atual
                item["hash_curto_atual"] = hash_atual[:6]
                if hash_atual == (ultimo["hash_conteudo"] or "").upper():
                    item["estado"] = "atualizado"
                elif tipo_peca in PECAS_COM_PARAMETROS:
                    item["estado"] = "impresso_nao_verificado"
                else:
                    item["estado"] = "desatualizado"
            except Exception as exc:
                logger.debug(f"Não foi possível recalcular hash de {tipo_peca} (lev={lev_id}, mat={matricula_id}): {exc}")
                item["estado"] = "impresso_nao_verificado"
        pecas_resultado[tipo_peca] = item

    # Confrontantes (anuências individuais) já impressas
    confrontantes_resultado: dict[str, dict] = {}
    for (tipo_peca, conf_id), ultimo in ultimos.items():
        if tipo_peca not in ("anuencia_ind", "anuencia_usufruto") or conf_id <= 0:
            continue
        estado = "impresso_nao_verificado"
        hash_atual = None
        try:
            if tipo_peca == "anuencia_ind":
                from services.documentacao.cartorio.anuencias import gerar_declaracao_anuencia_html
                html_conf = gerar_declaracao_anuencia_html(lev_id, matricula_id, conf_id, validar_dispensa=False)
                corpo_conf = gerar_declaracao_anuencia_html(
                    lev_id, matricula_id, conf_id, apenas_corpo=True, validar_dispensa=False
                )
            else:
                from services.documentacao.cartorio.usufruto_anuencia import gerar_anexo_usufruto_drl_html
                html_conf = gerar_anexo_usufruto_drl_html(lev_id, matricula_id, conf_id)
                corpo_conf = gerar_anexo_usufruto_drl_html(lev_id, matricula_id, conf_id, apenas_corpo=True)
            hash_atual = calcular_hash_conteudo_html(html_conf)
            # Impressão individual grava o hash do documento completo; lote/dossiê gravam o do corpo.
            hashes_validos = {hash_atual, calcular_hash_conteudo_html(corpo_conf)}
            estado = "atualizado" if (ultimo["hash_conteudo"] or "").upper() in hashes_validos else "desatualizado"
        except Exception as exc:
            logger.debug(f"Não foi possível recalcular hash da anuência conf={conf_id}: {exc}")
        confrontantes_resultado[str(conf_id)] = {
            "confrontante_id": conf_id,
            "tipo_peca": tipo_peca,
            "estado": estado,
            "hash_atual": hash_atual,
            "hash_curto_atual": hash_atual[:6] if hash_atual else None,
            "ultimo_registro": {
                "id": ultimo["id"],
                "codigo_documento": ultimo["codigo_documento"],
                "hash_curto": (ultimo["hash_conteudo"] or "")[:6],
                "lote_id": ultimo.get("lote_id"),
                "emitido_em": ultimo["emitido_em"],
                "emitido_em_curto": _formatar_data_hora_curta(ultimo["emitido_em"]),
            },
        }

    # Histórico recente (últimas 12 impressões da matrícula)
    hist_rows = execute_query(
        """
        SELECT id, confrontante_id, tipo_peca, sigla_peca, codigo_documento, hash_conteudo, lote_id, status, emitido_em
        FROM documentos_emitidos
        WHERE levantamento_id = ? AND matricula_id = ? AND status = 'IMPRESSO'
        ORDER BY emitido_em DESC, id DESC
        LIMIT 12
        """,
        params=(lev_id, matricula_id),
        fetch_all=True,
    )
    historico = [
        {
            "id": r["id"],
            "tipo_peca": r["tipo_peca"],
            "rotulo": rotulo_da_peca(r["tipo_peca"]),
            "confrontante_id": r["confrontante_id"],
            "codigo_documento": r["codigo_documento"],
            "hash_curto": (r["hash_conteudo"] or "")[:6],
            "lote_id": r["lote_id"],
            "emitido_em": r["emitido_em"],
            "emitido_em_curto": _formatar_data_hora_curta(r["emitido_em"]),
        }
        for r in (hist_rows or [])
    ]

    return {
        "levantamento_id": lev_id,
        "matricula_id": matricula_id,
        "pecas": pecas_resultado,
        "confrontantes": confrontantes_resultado,
        "historico": historico,
    }


def _extrair_miolo_corpo(html: str) -> str:
    """Extrai o conteúdo interno imprimível (.page ...) de um documento gerado na moldura."""
    m_tbody = re.search(r"<tbody[^>]*>\s*<tr>\s*<td[^>]*>(.*?)</td>\s*</tr>\s*</tbody>", html, re.DOTALL)
    if m_tbody:
        return m_tbody.group(1).strip()
    m_main = re.search(r"<main[^>]*>(.*?)</main>", html, re.DOTALL)
    if m_main:
        return f'<div class="page folha-a4 folha-a4--fluxo">{m_main.group(1).strip()}</div>'
    m_barra = re.search(r"<!-- BARRA_ACOES_FIM -->(.*?)</body>", html, re.DOTALL)
    if m_barra:
        conteudo = _RE_SCRIPT_AVISO.sub("", m_barra.group(1))
        return conteudo.strip()
    return html


def _css_str(texto: str) -> str:
    return str(texto or "").replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


def _css_pagina_nomeada(classe_secao: str, nome_pagina: str, esq: str, dir_cod: str) -> str:
    return (
        f".{classe_secao} {{ page: {nome_pagina}; }}\n"
        f"@page {nome_pagina} {{\n"
        f"    size: A4;\n"
        f"    margin: 15mm 15mm 14mm 15mm;\n"
        f"    @bottom-left {{\n"
        f'        content: "{_css_str(esq)}";\n'
        f"        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;\n"
        f"        font-size: 7pt;\n"
        f"        color: #94a3b8;\n"
        f"        vertical-align: bottom;\n"
        f"        padding-bottom: 4mm;\n"
        f"    }}\n"
        f"    @bottom-right {{\n"
        f'        content: "{_css_str(dir_cod)}";\n'
        f"        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;\n"
        f"        font-size: 7pt;\n"
        f"        color: #94a3b8;\n"
        f"        vertical-align: bottom;\n"
        f"        padding-bottom: 4mm;\n"
        f"    }}\n"
        f"}}\n"
    )


def gerar_dossie_lote_html(
    lev_id: int,
    matricula_id: int,
    pecas_tipos: list[str] | None = None,
    incluir_anuencias: bool = True,
    numero_trt: str | None = None,
    data_trt: str = "",
    omitir_cpf_vazio: bool = False,
) -> str:
    """
    Gera um caderno único de impressão com:
    - Página 1: Folha de Rosto / Checklist de Conferência com o código e hash de cada peça
    - Páginas seguintes: cada peça solicitada com seu próprio rodapé de identificação e código
    """
    from services.documentacao.erros import ErroDocumento

    ctx = _obter_info_contexto(lev_id, matricula_id)
    agora = datetime.now()
    lote_id = f"L{agora.strftime('%y%m%d-%H%M%S')}"

    tipos_alvo = [t for t in (pecas_tipos or ["req_cartorio", "laudo_tec", "decl_resp", "termo_sigef"]) if t in CATALOGO_PECAS]
    if not tipos_alvo and not incluir_anuencias:
        raise ErroDocumento("Nenhuma peça selecionada para compor o dossiê.")

    params = {"numero_trt": numero_trt, "data_trt": data_trt}
    blocos_pecas: list[str] = []
    itens_resumo: list[dict] = []
    css_paginas_secoes: list[str] = []

    for tipo in tipos_alvo:
        if tipo == "manual_prop":
            # Manual do Proprietário usa layout dark standalone; gera melhor separado, mas permitimos se pedido explicitamente
            pass
        try:
            html_peca = _gerar_html_peca_por_tipo(lev_id, matricula_id, tipo, params=params)
        except Exception as exc:
            logger.warning(f"Peça {tipo} omitida do dossiê (lev={lev_id}, mat={matricula_id}): {exc}")
            itens_resumo.append({
                "tipo_peca": tipo,
                "confrontante_id": None,
                "rotulo": rotulo_da_peca(tipo),
                "codigo_documento": None,
                "hash_conteudo": None,
                "status": "omitida",
                "motivo": str(exc),
            })
            continue

        hash_peca = calcular_hash_conteudo_html(html_peca)
        codigo_peca = montar_codigo_documento(
            ctx["numero_matricula"], matricula_id, tipo, hash_peca, momento=agora
        )
        miolo = _extrair_miolo_corpo(html_peca)
        esq_sec = " · ".join(filter(None, [ctx["nome_imovel"], rotulo_da_peca(tipo)]))
        rodape = _construir_rodape_controle_html(
            esq_sec,
            codigo_peca,
            eh_preview=True,
        )
        idx_sec = len(blocos_pecas)
        cls_sec = f"dossie-secao-{idx_sec}"
        css_paginas_secoes.append(_css_pagina_nomeada(cls_sec, f"dossie_sec_{idx_sec}", esq_sec, codigo_peca))
        blocos_pecas.append(
            f'<div class="dossie-secao {cls_sec}" style="page-break-before: always; break-before: page;">'
            f'<table class="folha-print-controle w-full max-w-[21cm] mx-auto print:max-w-none" style="border-collapse:collapse">'
            f'<tfoot><tr><td style="padding:0">{rodape}</td></tr></tfoot>'
            f'<tbody><tr><td style="padding:0;vertical-align:top">{miolo}</td></tr></tbody>'
            f'</table>'
            f'</div>'
        )
        itens_resumo.append({
            "tipo_peca": tipo,
            "confrontante_id": None,
            "rotulo": rotulo_da_peca(tipo),
            "codigo_documento": codigo_peca,
            "hash_conteudo": hash_peca,
            "status": "incluida",
        })

    # Anuências individuais no dossiê (opcional)
    scripts_mapas = ""
    if incluir_anuencias:
        try:
            from services.documentacao.cartorio.anuencias import (
                _confrontantes_do_perimetro,
                _montar_contexto_mapa,
                _prefetch_confrontantes,
                gerar_declaracao_anuencia_html,
            )
            from services.documentacao.cartorio.data_fetcher import (
                obter_dados_comuns,
                resolver_desenho_da_matricula,
                resolver_matricula_desenho,
            )
            from services.documentacao.cartorio.laudos_imovel import gerar_js_inicializacao_mapas
            from services.gestores.anuencia_status import filtrar_exigem_anuencia
            from database.connection import DatabaseManager

            dados = obter_dados_comuns(lev_id, matricula_id)
            mat_des_id = dados.get("matricula_desenho_id") or matricula_id
            des_id = dados.get("desenho_id") or resolver_desenho_da_matricula(matricula_id)
            ids_perim = _confrontantes_do_perimetro(lev_id, mat_des_id, desenho_id=des_id)
            with DatabaseManager() as conn:
                ids_exigem = filtrar_exigem_anuencia(conn.cursor(), lev_id, ids_perim)

            if ids_exigem:
                ctx_mapa = _montar_contexto_mapa(lev_id, matricula_id, desenho_id=des_id)
                pre = _prefetch_confrontantes(lev_id, mat_des_id, ids_exigem, matricula_id=matricula_id, desenho_id=des_id)
                mapas_data = []
                for cid in ids_exigem:
                    try:
                        corpo_c, map_data = gerar_declaracao_anuencia_html(
                            lev_id, matricula_id, cid,
                            apenas_corpo=True, dados_comuns=dados, retornar_map_data=True,
                            precarregado=pre, contexto_mapa=ctx_mapa, validar_dispensa=False,
                            omitir_cpf_vazio=omitir_cpf_vazio,
                        )
                        if map_data:
                            mapas_data.append(map_data)
                        nome_c = ((pre.get(cid) or {}).get("conf") or {}).get("nome") or f"Confrontante #{cid}"
                        hash_c = calcular_hash_conteudo_html(corpo_c)
                        cod_c = montar_codigo_documento(
                            ctx["numero_matricula"], matricula_id, "anuencia_ind", hash_c, confrontante_id=cid, momento=agora
                        )
                        esq_c_sec = " · ".join(filter(None, [ctx["nome_imovel"], f"Anuência ({nome_c})"]))
                        rodape_c = _construir_rodape_controle_html(
                            esq_c_sec,
                            cod_c,
                            eh_preview=True,
                        )
                        idx_sec = len(blocos_pecas)
                        cls_sec = f"dossie-secao-{idx_sec}"
                        css_paginas_secoes.append(_css_pagina_nomeada(cls_sec, f"dossie_sec_{idx_sec}", esq_c_sec, cod_c))
                        blocos_pecas.append(
                            f'<div class="dossie-secao {cls_sec}" style="page-break-before: always; break-before: page;">'
                            f'<table class="folha-print-controle w-full max-w-[21cm] mx-auto print:max-w-none" style="border-collapse:collapse">'
                            f'<tfoot><tr><td style="padding:0">{rodape_c}</td></tr></tfoot>'
                            f'<tbody><tr><td style="padding:0;vertical-align:top">{corpo_c}</td></tr></tbody>'
                            f'</table>'
                            f'</div>'
                        )
                        itens_resumo.append({
                            "tipo_peca": "anuencia_ind",
                            "confrontante_id": cid,
                            "rotulo": f"Anuência — {nome_c}",
                            "codigo_documento": cod_c,
                            "hash_conteudo": hash_c,
                            "status": "incluida",
                        })
                    except Exception as exc_c:
                        logger.warning(f"Confrontante {cid} omitido do dossiê: {exc_c}")
                        nome_om = ((pre.get(cid) or {}).get("conf") or {}).get("nome") or f"Confrontante #{cid}"
                        itens_resumo.append({
                            "tipo_peca": "anuencia_ind",
                            "confrontante_id": cid,
                            "rotulo": f"Anuência — {nome_om}",
                            "codigo_documento": None,
                            "hash_conteudo": None,
                            "status": "omitida",
                            "motivo": str(exc_c),
                        })
                if mapas_data:
                    scripts_mapas = gerar_js_inicializacao_mapas(mapas_data)
        except Exception as exc_anu:
            logger.warning(f"Não foi possível anexar anuências ao dossiê: {exc_anu}")
            itens_resumo.append({
                "tipo_peca": "anuencia_ind",
                "confrontante_id": None,
                "rotulo": "Anuências dos confrontantes (todas)",
                "codigo_documento": None,
                "hash_conteudo": None,
                "status": "omitida",
                "motivo": str(exc_anu),
            })

    itens_incluidos = [i for i in itens_resumo if i["status"] == "incluida"]
    if not itens_incluidos:
        raise ErroDocumento("Nenhuma peça pôde ser gerada para o dossiê desta matrícula.")

    dados_capa = []
    for idx, item in enumerate(itens_resumo, 1):
        if item["status"] == "incluida":
            cod = item["codigo_documento"] or ""
            status_txt = "Incluída"
        else:
            cod = "—"
            status_txt = "Omitida"
        dados_capa.append({
            "ordem": f"{idx:02d}",
            "documento": item["rotulo"],
            "status": status_txt,
            "codigo": cod,
        })

    mat_exib = ctx["numero_matricula"] or str(matricula_id)
    imovel_exib = ctx["nome_imovel"] or "Imóvel Rural"
    hash_dossie = calcular_hash_conteudo_html("|".join(i["hash_conteudo"] or "" for i in itens_incluidos))
    codigo_dossie = montar_codigo_documento(ctx["numero_matricula"], matricula_id, "dossie_lote", hash_dossie, momento=agora)

    tabela_capa_html = renderizar_tabela_documento(
        [
            {"id": "ordem", "rotulo": "#", "largura": "40px", "quebrarLinha": False},
            {"id": "documento", "rotulo": "Documento"},
            {"id": "status", "rotulo": "Status", "largura": "96px", "quebrarLinha": False},
            {"id": "codigo", "rotulo": "Código de Controle", "alinhamento": "direita", "quebrarLinha": False},
        ],
        dados_capa,
        rodape=[{
            "ordem": "",
            "documento": "Total da Remessa",
            "status": f"{len(itens_incluidos)}/{len(dados_capa)} incl.",
            "codigo": codigo_dossie,
        }] if dados_capa else None,
        classe_wrapper="w-full",
    )

    omitidas = [i for i in itens_resumo if i["status"] != "incluida"]
    aviso_omitidas = ""
    if omitidas:
        lis = "".join(f"<li><strong>{esc(i['rotulo'])}</strong>: {esc(i.get('motivo') or '')}</li>" for i in omitidas)
        aviso_omitidas = (
            '<div class="no-print print:hidden w-full max-w-[21cm] mb-4 p-4 rounded-xl border-2 border-red-400 '
            'bg-red-50 text-red-800 text-xs" role="alert"><p class="font-bold uppercase mb-1">'
            f'Atenção: dossiê incompleto — {len(omitidas)} peça(s) NÃO incluída(s):</p>'
            f'<ul class="list-disc pl-5">{lis}</ul></div>'
        )

    capa_html = f"""
    <div class="page folha-a4 folha-a4--fluxo">
        <div>
            <div class="flex items-center justify-between border-b-2 border-slate-900 pb-3 mb-5">
                <div>
                    <div class="text-xs font-bold uppercase tracking-widest text-emerald-700">Folha de Conferência do Dossiê</div>
                    <h1 class="text-lg font-extrabold text-slate-900 mt-0.5">{esc(imovel_exib)}</h1>
                    <p class="text-xs text-slate-600">Matrícula nº <strong>{esc(mat_exib)}</strong> · Remessa <span class="font-mono">{esc(lote_id)}</span></p>
                </div>
                <div class="text-right">
                    <div class="text-[10px] uppercase tracking-wider text-slate-400">Código do Dossiê</div>
                    <div class="font-mono text-xs font-bold text-slate-800">{esc(codigo_dossie)}</div>
                    <div class="text-[10px] text-slate-500 mt-0.5">{len(itens_incluidos)} peça(s) incluída(s)</div>
                </div>
            </div>
            <p class="text-xs text-slate-600 mb-4">
                Esta folha serve apenas para conferência interna de montagem da pasta física e verificação dos códigos de controle impressos no rodapé de cada documento.
            </p>
            {tabela_capa_html}
        </div>
        <div class="mt-8 pt-3 border-t border-slate-200 text-[10px] text-slate-400 flex justify-between font-mono">
            <span>GerenciGeo · Conferência Interna</span>
            <span>{esc(codigo_dossie)}</span>
        </div>
    </div>
    """

    html_bruto = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <title>Dossiê de Georreferenciamento - Mat. {esc(mat_exib)}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script type="module">
        const _baseUiKit = (window.location.origin && window.location.origin !== 'null')
            ? window.location.origin
            : 'http://127.0.0.1:8000';
        import(`${{_baseUiKit}}/ui-kit/tabela.js`).catch(() =>
            import('https://cdn.jsdelivr.net/npm/@thibezer/ui-components-kit@2.28.0/dist/tabela.js')
        ).then(() => customElements.whenDefined('ui-tabela')).then(() => {{
            const cssPrint = `@media print{{
                .ui-tabela-container{{max-height:none!important;overflow:visible!important;border:none!important;border-radius:0!important;background:transparent!important}}
                .ui-tabela{{border-collapse:collapse!important;width:100%!important}}
                .ui-tabela thead{{display:table-header-group!important}}
                .ui-tabela tfoot{{display:table-row-group!important}}
                .ui-tabela tr{{break-inside:avoid!important;page-break-inside:avoid!important}}
                .ui-tabela th{{position:static!important;border-top:1px solid #cbd5e1!important;border-bottom:1.5px solid #94a3b8!important}}
                .ui-tabela th:first-child,.ui-tabela td:first-child{{border-left:1px solid #cbd5e1!important}}
                .ui-tabela th:last-child,.ui-tabela td:last-child{{border-right:1px solid #cbd5e1!important}}
                .ui-tabela td{{border-bottom:1px solid #cbd5e1!important}}
                .ui-tabela tfoot td{{border-top:1.5px solid #94a3b8!important;border-bottom:1px solid #cbd5e1!important}}
            }}`;
            const aplicarPrintTabelas = () => {{
                document.querySelectorAll('ui-tabela[modo="documento"]').forEach((el) => {{
                    const sr = el.shadowRoot;
                    if (!sr || sr.querySelector('style[data-doc-print]')) return;
                    const st = document.createElement('style');
                    st.setAttribute('data-doc-print', '1');
                    st.textContent = cssPrint;
                    sr.appendChild(st);
                }});
            }};
            aplicarPrintTabelas();
            window.addEventListener('beforeprint', aplicarPrintTabelas);
        }});
    </script>
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
    <style>
        body {{ font-family: 'Inter', 'Segoe UI', sans-serif; }}
        ui-tabela[modo="documento"] {{
            --ui-tabela-fonte-tamanho: 12px;
            --ui-tabela-th-fonte-tamanho: 11px;
            --ui-tabela-padding-compacta: 2px 6px;
        }}
        .folha-a4 {{
            background: #fff; color: #1e293b; width: 100%; max-width: 21cm; min-height: 29.7cm;
            padding: 3rem; box-sizing: border-box; border: 1px solid #e2e8f0; border-radius: 0.75rem;
            box-shadow: 0 25px 50px -12px rgba(0,0,0,0.25); display: flex; flex-direction: column; justify-content: space-between;
            margin: 0 auto 24px auto;
        }}
        .folha-a4--fluxo {{ justify-content: flex-start; }}
        .dossie-rodape-secao {{ max-width: 21cm; margin: -12px auto 24px auto; }}
        @media print {{
            @page {{ size: A4; margin: 15mm 15mm 14mm 15mm; }}
            .no-print {{ display: none !important; }}
            body {{ background: #fff !important; padding: 0 !important; }}
            .page {{ box-shadow: none !important; border: none !important; border-radius: 0 !important; margin: 0 !important; padding: 0 !important; max-width: 100% !important; min-height: 0 !important; display: block !important; }}
            .dossie-secao tfoot {{ display: none !important; }}
            .dossie-rodape-secao {{ max-width: 100% !important; margin: 6mm 0 0 0 !important; }}
            {"".join(css_paginas_secoes)}
        }}
    </style>
    {_CSS_RODAPE_CONTROLE}
</head>
<body class="bg-slate-100 text-slate-800 min-h-screen p-4 md:p-8 flex flex-col items-center">
    <!-- BARRA_ACOES_INICIO -->
    <div class="no-print print:hidden w-full max-w-[21cm] bg-[#0c1510] text-white py-4 px-6 mb-6 flex flex-col sm:flex-row justify-between items-center gap-4 rounded-xl border border-white/10 shadow-lg">
        <div data-barra-info>
            <h4 class="text-sm font-bold text-white uppercase tracking-wider">Dossiê Completo — Matrícula {esc(mat_exib)}</h4>
            <p class="text-[10px] text-white/50 mt-0.5">{len(itens_incluidos)} documento(s) em sequência · Remessa {esc(lote_id)}</p>
        </div>
        <button onclick="window.print()" class="no-print print:hidden px-5 py-2.5 bg-[#00f5a0] hover:bg-[#00d48a] text-[#0c1510] font-bold rounded-lg shadow-md text-xs uppercase tracking-wider cursor-pointer">
            Imprimir Dossiê ({len(itens_incluidos)} peças)
        </button>
    </div>
    <!-- BARRA_ACOES_FIM -->
    {aviso_omitidas}
    {capa_html}
    {"".join(blocos_pecas)}
    {scripts_mapas}
</body>
</html>"""

    itens_para_registro = [
        {
            "tipo_peca": i["tipo_peca"],
            "confrontante_id": i["confrontante_id"],
            "hash_conteudo": i["hash_conteudo"],
            "codigo_documento": i["codigo_documento"],
            "lote_id": lote_id,
        }
        for i in itens_incluidos
    ]

    script_ctrl = _construir_script_controle(
        lev_id=lev_id,
        matricula_id=matricula_id,
        tipo_peca="dossie_lote",
        hash_conteudo=hash_dossie,
        codigo_preview=codigo_dossie,
        itens_lote=itens_para_registro,
        ultima=buscar_ultima_impressao(lev_id, matricula_id, "dossie_lote"),
    )
    return html_bruto.replace("</body>", script_ctrl + "\n</body>", 1)
