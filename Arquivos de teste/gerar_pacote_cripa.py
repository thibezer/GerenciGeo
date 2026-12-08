# -*- coding: utf-8 -*-
import shutil
import subprocess
import tempfile
from pathlib import Path

import fitz

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PASTA_POS_DILIGENCIA = Path(
    r"G:\.shortcut-targets-by-id\12gyUSmCZB9ndFe3-BOib0TWAYaaMTxaF\TRANSITO\1. Georrefenciamento\Francisco Antônio Cripa\Pós Diligencia"
)
PASTA_PROJETO_DOCS = Path(
    r"D:\Programação\Geo\Projetos\G02 - Fazenda Sul\Lev_5_2026\Documentos"
)
NOME_SAIDA = "Checklist_Entrega_Cartorio_G02_Francisco_Cripa.pdf"


HTML_CHECKLIST = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<script src="https://cdn.tailwindcss.com"></script>
<style>
  @page { size: A4; margin: 11mm 12mm; }
  body { font-family: 'Segoe UI', Arial, sans-serif; color: #0f172a; font-size: 11px; line-height: 1.38; }
  .cb {
    display: inline-block; width: 11px; height: 11px;
    border: 1.4px solid #334155; border-radius: 2px;
    margin-right: 6px; vertical-align: -1.5px; flex-shrink: 0;
  }
  .item { display: flex; align-items: flex-start; margin-bottom: 4px; }
  .badge {
    display: inline-block; font-size: 9px; font-weight: 700;
    padding: 1px 5px; border-radius: 3px; text-transform: uppercase;
    letter-spacing: 0.03em; margin-left: 4px; vertical-align: 0.5px;
  }
  .b-sys { background: #e0f2fe; color: #0369a1; border: 1px solid #bae6fd; }
  .b-ext { background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; }
  .b-pend { background: #fef3c7; color: #92400e; border: 1px solid #fde68a; }
  .b-icp { background: #dcfce7; color: #166534; border: 1px solid #bbf7d0; }
  .b-firma { background: #ede9fe; color: #5b21b6; border: 1px solid #ddd6fe; }
  .card { border: 1px solid #cbd5e1; border-radius: 6px; padding: 9px 11px; margin-bottom: 10px; break-inside: avoid; }
  .card-hdr {
    display: flex; justify-content: space-between; align-items: center;
    border-bottom: 1px solid #e2e8f0; padding-bottom: 5px; margin-bottom: 7px;
  }
</style>
</head>
<body class="bg-white">

  <!-- CABEÇALHO -->
  <div class="border-b-2 border-slate-900 pb-2.5 mb-3.5 flex justify-between items-end">
    <div>
      <div class="text-xl font-extrabold tracking-wider text-slate-900 leading-none">COMPLETA</div>
      <div class="text-[9px] font-semibold text-slate-500 uppercase tracking-widest mt-0.5">Agrimensura e Projetos Agropecuários LTDA</div>
    </div>
    <div class="text-right text-[10px] text-slate-600">
      <div class="font-bold text-slate-900 uppercase">Lista de Entrega no Cartório (Pós-Diligência)</div>
      <div>CRI de Iporã/PR &nbsp;|&nbsp; Emitido em 04/12/2026</div>
    </div>
  </div>

  <!-- IDENTIFICAÇÃO -->
  <div class="bg-slate-50 border border-slate-200 rounded-md px-3 py-2 mb-3 text-[10.5px]">
    <div><strong>Cliente / Proprietários:</strong> Francisco Antônio Cripa e Zilda Aparecida Cripa</div>
    <div><strong>Imóvel:</strong> Gleba G02 — Fazenda Sul &nbsp;|&nbsp; <strong>Município:</strong> Francisco Alves/PR &nbsp;|&nbsp; <strong>TRT Substitutiva:</strong> <code>BR20261107791</code> (18/11/2026)</div>
  </div>

  <!-- QUADRO RESUMO -->
  <table class="w-full text-[10px] border-collapse mb-3.5">
    <thead>
      <tr class="bg-slate-800 text-white">
        <th class="py-1.5 px-2.5 text-left border border-slate-700">Matrícula</th>
        <th class="py-1.5 px-2.5 text-right border border-slate-700">Área Reg.</th>
        <th class="py-1.5 px-2.5 text-right border border-slate-700">Área SIGEF</th>
        <th class="py-1.5 px-2.5 text-left border border-slate-700">Diligência</th>
        <th class="py-1.5 px-2.5 text-left border border-slate-700">Prenotação / Prazo</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="py-1 px-2.5 border border-slate-300 font-bold">Mat. 6.713</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">36,3000 ha</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">36,9863 ha</td>
        <td class="py-1 px-2.5 border border-slate-300">4368/2026 (12/11/2026)</td>
        <td class="py-1 px-2.5 border border-slate-300">146138 — venc. 03/12/2026 (prorrogar/reprotocolar)</td>
      </tr>
      <tr class="bg-slate-50">
        <td class="py-1 px-2.5 border border-slate-300 font-bold">Mat. 6.714</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">24,2000 ha</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">26,7489 ha</td>
        <td class="py-1 px-2.5 border border-slate-300">4371/2026 (12/11/2026)</td>
        <td class="py-1 px-2.5 border border-slate-300">146139 — venc. 03/12/2026 (prorrogar/reprotocolar)</td>
      </tr>
      <tr>
        <td class="py-1 px-2.5 border border-slate-300 font-bold">Mat. 6.715</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">18,1500 ha</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">18,1626 ha</td>
        <td class="py-1 px-2.5 border border-slate-300">4372/2026 (12/11/2026)</td>
        <td class="py-1 px-2.5 border border-slate-300">146140 — venc. 03/12/2026 (prorrogar/reprotocolar)</td>
      </tr>
      <tr class="bg-slate-50">
        <td class="py-1 px-2.5 border border-slate-300 font-bold">Mat. 11.748</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">7,2600 ha</td>
        <td class="py-1 px-2.5 border border-slate-300 text-right">6,5099 ha</td>
        <td class="py-1 px-2.5 border border-slate-300">4326/2026 (10/11/2026)</td>
        <td class="py-1 px-2.5 border border-slate-300">146010 — vencida em 23/11/2026 (reprotocolar)</td>
      </tr>
    </tbody>
  </table>

  <!-- LEGENDA -->
  <div class="flex flex-wrap gap-2 items-center text-[9.5px] text-slate-600 mb-3">
    <span class="font-bold uppercase">Legenda:</span>
    <span><span class="badge b-sys">GerenciGeo</span> Gerar no sistema</span>
    <span><span class="badge b-ext">Externo</span> Órgão / Cliente / Cartório</span>
    <span><span class="badge b-icp">ICP-Brasil</span> Assinatura digital</span>
    <span><span class="badge b-firma">Firma Rec.</span> Firma reconhecida</span>
    <span><span class="badge b-pend">Pendência</span> Ação prévia necessária</span>
  </div>

  <!-- BLOCO COMUM -->
  <div class="card">
    <div class="card-hdr">
      <div class="font-bold text-xs uppercase text-slate-900">Documentos Comuns às 4 Matrículas (6.713, 6.714, 6.715 e 11.748)</div>
      <div class="text-[9.5px] text-slate-500">1 via por matrícula ou conjunto conforme protocolo</div>
    </div>
    <div class="item"><span class="cb"></span><div><strong>TRT Substitutiva nº BR20261107791</strong> (18/11/2026, área 88,4077 ha — substitui BR20260603346) + <strong>Comprovante de Quitação</strong> <span class="badge b-ext">Externo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>ITR 2026 Retificado + CND do ITR</strong> (CIB 0.426.604-8 — corrigir área declarada de 85,8 ha para <strong>85,91 ha</strong>) <span class="badge b-ext">Externo</span> <span class="badge b-pend">Retificar antes</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>CAR Retificado</strong> (corrigir município de Porecatu/PR para <strong>Francisco Alves/PR</strong>) <span class="badge b-ext">Externo</span> <span class="badge b-pend">Retificar antes</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Cópia autenticada do RG ou CNH de Zilda Aparecida Cripa</strong> (exigida nas 4 matrículas; para a 11.748 também a de Francisco Antônio Cripa) <span class="badge b-ext">Externo</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Pedidos de Prorrogação de Prazo / Reprotocolo + Guias de Emolumentos</strong> (146138, 146139, 146140 e reprotocolo da 146010) <span class="badge b-ext">Externo</span></div></div>
  </div>

  <!-- MATRÍCULA 6.713 -->
  <div class="card">
    <div class="card-hdr">
      <div class="font-bold text-xs uppercase text-slate-900">Matrícula 6.713 — Diligência 4368/2026 (Prenotação 146138)</div>
      <div class="text-[9.5px] text-slate-500">36,3000 ha reg. | 36,9863 ha SIGEF</div>
    </div>
    <div class="item"><span class="cb"></span><div><strong>Requerimento de Georreferenciamento (Mat. 6.713)</strong> — Francisco e Zilda qualificados <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Responsabilidade dos Proprietários</strong> — Francisco e Zilda <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Laudo Técnico e Memorial Justificativo</strong> — medição pessoal + art. 213 § 14 LRP + motivos <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Dispensa de Anuência de Via Pública</strong> — Estrada do Bagre (art. 440-AX § 3º II "b") <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>DRLs / Anuências dos Confrontantes:</strong> (1) Lotes 187-Parte e 186-D (Mat. 6.020); (2) Nelson dos Santos (Mat. 8.445); (3) Confrontantes internos Mat. 11.748 e Mat. 6.714 (se exigido no protocolo); e <strong>confrontantes do Córrego dos Patos</strong> (CAR PR-4108320-B4130DD5E5C94E22B8FC25B1470AC7FC) após divisão no SIGEF <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span> <span class="badge b-pend">Item 5b SIGEF</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Memorial Descritivo e Planta SIGEF Retificados</strong> (com TRT BR20261107791 e Córrego dos Patos corrigido) <span class="badge b-ext">Externo</span> <span class="badge b-pend">Retificar SIGEF</span></div></div>
  </div>

  <!-- MATRÍCULA 6.714 -->
  <div class="card">
    <div class="card-hdr">
      <div class="font-bold text-xs uppercase text-slate-900">Matrícula 6.714 — Diligência 4371/2026 (Prenotação 146139)</div>
      <div class="text-[9.5px] text-slate-500">24,2000 ha reg. | 26,7489 ha SIGEF</div>
    </div>
    <div class="item"><span class="cb"></span><div><strong>Requerimento de Georreferenciamento (Mat. 6.714)</strong> — Francisco e Zilda qualificados <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Responsabilidade dos Proprietários</strong> — Francisco e Zilda <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Laudo Técnico e Memorial Justificativo</strong> — medição pessoal + art. 213 § 14 LRP + motivos <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Dispensa de Anuência de Via Pública</strong> — Estrada do Bagre (art. 440-AX § 3º II "b") <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>DRLs / Anuências dos Confrontantes:</strong> (1) André Luiz Lazzari / Elaine Bauermann Lazzari / Adauri Batista de Marco (Mat. 8.279); (2) Confrontantes internos Mat. 6.713 e Mat. 6.715 (trecho V-0007 → V-0011 corrigido); e <strong>confrontantes do Córrego dos Patos</strong> (CAR PR-4108320-84EBCD0DE4D94AD3A8805221A89AFF9B) após divisão no SIGEF <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span> <span class="badge b-pend">Item 6.1 SIGEF + CPF Elaine</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Memorial Descritivo e Planta SIGEF Retificados</strong> (com TRT BR20261107791, trecho V-0007→V-0011 para Mat. 6.715 e Córrego dos Patos) <span class="badge b-ext">Externo</span> <span class="badge b-pend">Retificar SIGEF</span></div></div>
  </div>

  <!-- MATRÍCULA 6.715 -->
  <div class="card">
    <div class="card-hdr">
      <div class="font-bold text-xs uppercase text-slate-900">Matrícula 6.715 — Diligência 4372/2026 (Prenotação 146140)</div>
      <div class="text-[9.5px] text-slate-500">18,1500 ha reg. | 18,1626 ha SIGEF</div>
    </div>
    <div class="item"><span class="cb"></span><div><strong>Anuência do Credor Fiduciário (Sicredi)</strong> — exigida no item 1 da diligência <span class="badge b-ext">Externo</span> <span class="badge b-pend">Providenciar</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Requerimento de Georreferenciamento (Mat. 6.715)</strong> — Francisco e Zilda qualificados <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Responsabilidade dos Proprietários</strong> — Francisco e Zilda <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Laudo Técnico e Memorial Justificativo</strong> — medição pessoal + art. 213 § 14 LRP + motivos <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Dispensa de Anuência de Via Pública</strong> — Estrada do Bagre (art. 440-AX § 3º II "b") <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>DRLs / Anuências dos Confrontantes:</strong> (1) Mat. 8.279 (André Luiz Lazzari / Elaine / Adauri); (2) Mat. 8.228 (André Luiz Lazzari / Elaine / Adauri); (3) Mat. 23.132 (Milton Bauermann e Geralda Tereza de Oliveira Bauermann); (4) Lote 223 / Mat. 6.714 (se exigido) <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span> <span class="badge b-pend">Confirmar CPF Elaine</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Memorial Descritivo e Planta SIGEF Retificados</strong> (atualizar TRT de BR20260603346 para BR20261107791) <span class="badge b-ext">Externo</span> <span class="badge b-pend">Retificar SIGEF</span></div></div>
  </div>

  <!-- MATRÍCULA 11.748 -->
  <div class="card">
    <div class="card-hdr">
      <div class="font-bold text-xs uppercase text-slate-900">Matrícula 11.748 — Diligência 4326/2026 (Prenotação 146010 — Reprotocolar)</div>
      <div class="text-[9.5px] text-slate-500">7,2600 ha reg. | 6,5099 ha SIGEF</div>
    </div>
    <div class="item"><span class="cb"></span><div><strong>Requerimento de Georreferenciamento individualizado (Mat. 11.748)</strong> — Francisco e Zilda <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Responsabilidade dos Proprietários</strong> — Francisco e Zilda <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Laudo Técnico e Memorial Justificativo</strong> — medição pessoal + art. 213 § 14 LRP + motivos <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Declaração de Dispensa de Anuência de Via Pública</strong> — Estrada do Bagre (art. 440-AX § 3º II "b") <span class="badge b-sys">GerenciGeo</span> <span class="badge b-icp">ICP-Brasil</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>DRLs / Anuências dos Confrontantes:</strong> (1) Mat. 12.600 — Osvaldo Marin / Palmira (quadro corrigido XRXR-M-0003 → P-0011 → V-0004); (2) Mat. 6.020 — Lotes 187-Parte e 186-D; (3) Mat. 6.713 (se exigido acompanhar novo memorial) <span class="badge b-sys">GerenciGeo</span> <span class="badge b-firma">Firma Rec.</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Cópia autenticada RG/CNH de Francisco e Zilda + Nota de Esclarecimento</strong> informando que "Neusa Ferreira Pereira" não consta na Mat. 11.748 (equívoco do item 2 da diligência) <span class="badge b-ext">Externo</span></div></div>
    <div class="item"><span class="cb"></span><div><strong>Memorial Descritivo e Planta SIGEF Retificados</strong> (Memorial 11748.pdf já com TRT BR20261107791 + Planta SIGEF após homologação) <span class="badge b-ext">Externo</span></div></div>
  </div>

</body>
</html>
"""


def main():
    PASTA_PROJETO_DOCS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        hp = tmp / "checklist.html"
        pp = tmp / "checklist.pdf"
        hp.write_text(HTML_CHECKLIST, encoding="utf-8")

        cmd = [
            CHROME_PATH,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--virtual-time-budget=5000",
            f"--print-to-pdf={pp}",
            "--no-pdf-header-footer",
            hp.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not pp.exists():
            raise RuntimeError(f"Erro Chrome: {res.stderr}")

        with fitz.open(pp) as d:
            pags = len(d)

        destino_drive = PASTA_POS_DILIGENCIA / NOME_SAIDA
        destino_proj = PASTA_PROJETO_DOCS / NOME_SAIDA
        shutil.copy2(pp, destino_drive)
        shutil.copy2(pp, destino_proj)

        print(f"SUCESSO! {pags} página(s) gerada(s):")
        print(f"  1) {destino_drive} ({destino_drive.stat().st_size:,} bytes)")
        print(f"  2) {destino_proj} ({destino_proj.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
