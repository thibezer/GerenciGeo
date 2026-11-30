"""
services/gestores/notificador_local.py — Notifica o servidor FastAPI local (quando ativo)
após mutações executadas diretamente via scripts CLI da IA, disparando atualização em tempo real
na UI aberta (WebSocket) e agendando o push para a Nuvem.
"""

import json
import os
import urllib.request
from typing import Optional


def notificar_mutacao_api_local(
    tabela: str,
    acao: Optional[str] = None,
    entidade_id: Optional[int] = None,
    timeout: float = 1.0,
) -> bool:
    """
    Envia sinal leve para `POST /nuvem/notificar-mutacao` se o app local estiver em execução.
    Em ambiente de testes (`GERENCIGEO_TEST=1`) ou com servidor fechado, retorna False silenciosamente.
    """
    if os.environ.get("GERENCIGEO_TEST") in ("1", "true", "True"):
        return False

    base_url = os.environ.get("GERENCIGEO_API_URL", "http://127.0.0.1:8000").rstrip("/")
    url = f"{base_url}/nuvem/notificar-mutacao"
    payload = json.dumps(
        {
            "tabela": tabela,
            "acao": acao,
            "entidade_id": entidade_id,
        },
        ensure_ascii=False,
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False
