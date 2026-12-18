"""
pdf_service.py — Converte o HTML de um documento em PDF usando o Edge/Chrome já instalado (modo headless).
Sem dependência nova: o navegador aplica o mesmo @media print/@page da impressão normal.
"""
import os
import shutil
import subprocess
import tempfile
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


def html_para_pdf(html: str, timeout: int = 90) -> bytes:
    """Renderiza `html` (página completa e autossuficiente) e devolve os bytes do PDF."""
    navegador = localizar_navegador()
    if not navegador:
        raise RuntimeError("Nenhum navegador (Edge/Chrome) encontrado para gerar o PDF.")

    with tempfile.TemporaryDirectory(prefix="gerencigeo_pdf_") as tmp:
        tmp_dir = Path(tmp)
        origem = tmp_dir / "documento.html"
        destino = tmp_dir / "documento.pdf"
        origem.write_text(html, encoding="utf-8")

        cmd = [
            navegador,
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-pdf-header-footer",
            f"--user-data-dir={tmp_dir / 'perfil'}",
            f"--print-to-pdf={destino}",
            "--virtual-time-budget=5000",
            origem.as_uri(),
        ]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=flags)
        if not destino.exists() or destino.stat().st_size == 0:
            erro = (proc.stderr or b"").decode("utf-8", "ignore")[-300:]
            raise RuntimeError(f"O navegador não gerou o PDF. {erro}".strip())
        return destino.read_bytes()
