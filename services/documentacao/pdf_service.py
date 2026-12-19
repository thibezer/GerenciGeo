"""
pdf_service.py — Converte o HTML de um documento em PDF usando o Edge/Chrome já instalado (modo headless).
Sem dependência nova: o navegador aplica o mesmo @media print/@page da impressão normal.
"""
import base64
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

_CAMINHOS_NAVEGADOR = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def localizar_navegador() -> Optional[str]:
    for nome in ("msedge", "chrome", "google-chrome", "chromium"):
        achado = shutil.which(nome)
        if achado:
            return achado
    for caminho in _CAMINHOS_NAVEGADOR:
        if os.path.isfile(caminho):
            return caminho
    return None


_RE_IMPORT_FONTE = re.compile(r"@import\s+url\(['\"]?(https://fonts\.googleapis\.com/[^'\")]+)['\"]?\)\s*;?")
_UA_MODERNO = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
_PASTA_CACHE = Path(tempfile.gettempdir()) / "gerencigeo_fontes_pdf"


def _css_fonte_embutida(url: str) -> str:
    """Baixa o CSS da fonte do Google uma única vez e devolve com os arquivos embutidos (base64), cacheado em disco.
    Sem isso, cada PDF esperava a rede do Google (~8 s). Se falhar, devolve '' e o PDF usa a fonte reserva."""
    import hashlib
    import httpx

    _PASTA_CACHE.mkdir(exist_ok=True)
    arq = _PASTA_CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".css")
    if arq.exists():
        return arq.read_text(encoding="utf-8")
    try:
        with httpx.Client(timeout=15, headers={"User-Agent": _UA_MODERNO}) as cli:
            css = cli.get(url).raise_for_status().text

            def _embutir(m):
                dados = cli.get(m.group(1)).raise_for_status().content
                return "url(data:font/woff2;base64," + base64.b64encode(dados).decode() + ")"

            css = re.sub(r"url\((https://[^)]+)\)", _embutir, css)
        arq.write_text(css, encoding="utf-8")
        return css
    except Exception:
        return ""


def _sem_rede_de_fontes(html: str) -> str:
    return _RE_IMPORT_FONTE.sub(lambda m: _css_fonte_embutida(m.group(1)), html)


def html_para_pdf(html: str, timeout: int = 90) -> bytes:
    """Renderiza `html` (página completa e autossuficiente) e devolve os bytes do PDF."""
    navegador = localizar_navegador()
    if not navegador:
        raise RuntimeError("Nenhum navegador (Edge/Chrome) encontrado para gerar o PDF.")

    with tempfile.TemporaryDirectory(prefix="gerencigeo_pdf_") as tmp:
        tmp_dir = Path(tmp)
        origem = tmp_dir / "documento.html"
        destino = tmp_dir / "documento.pdf"
        origem.write_text(_sem_rede_de_fontes(html), encoding="utf-8")

        cmd = [
            navegador,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-pdf-header-footer",
            f"--user-data-dir={tmp_dir / 'perfil'}",
            f"--print-to-pdf={destino}",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--no-default-browser-check",
            "--virtual-time-budget=2000",
            origem.as_uri(),
        ]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        # Sem pipes: o Edge deixa processos filhos vivos e prenderia a leitura. Espera o arquivo aparecer e encerra a árvore.
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        try:
            limite = time.time() + timeout
            ultimo_tam = -1
            while time.time() < limite:
                if destino.exists():
                    tam = destino.stat().st_size
                    if tam > 0 and tam == ultimo_tam:
                        break  # tamanho estável: escrita concluída
                    ultimo_tam = tam
                elif proc.poll() is not None and time.time() > limite - timeout + 15:
                    break  # navegador saiu e nada apareceu
                time.sleep(0.3)
        finally:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=flags)
        if not destino.exists() or destino.stat().st_size == 0:
            raise RuntimeError("O navegador não gerou o PDF (Edge/Chrome não respondeu).")
        return destino.read_bytes()
