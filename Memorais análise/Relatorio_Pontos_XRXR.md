# Relatório de Análise dos Pontos `XRXR`

- **Pasta analisada:** `D:\Programação\GerenciGeo\Memorais análise`
- **Arquivos analisados:** 17 memoriais descritivos em PDF (SIGEF/INCRA)
- **Credenciado:** `XRXR` (Dimas de Assis Ribeiro)
- **Total de vértices distintos encontrados:** **334** (`4` do tipo `M`, `167` do tipo `P`, `163` do tipo `V`)

---

## 1. Resumo dos Pontos Pulados / Faltantes

### Tipo `M` (Marcos) — `XRXR-M-0001` a `XRXR-M-0004`
- **Usados:** 4 (`0001` a `0004`)
- **Pulados/Faltantes:** **Nenhum** (sequência 100% contínua).

---

### Tipo `P` (Pontos) — `XRXR-P-0001` a `XRXR-P-0190`
- **Usados (nos 17 PDFs originais):** 167 | **Faltantes originais:** 23
- **Após conclusão da 2ª etapa no SIGEF e sincronização no sistema (`29/11/2026`) nas Mat. `679 / 682` (`P-0049..0070` em ordem horária):** a sequência inicial ficou **100% contínua de `XRXR-P-0001` a `XRXR-P-0070`**! A lacuna antes da Mat. `8535` passou a ser **`XRXR-P-0071` até `XRXR-P-0090`** (20 pontos).

| Faixa / Ponto Faltante | Qtd | Onde ocorre o salto |
| :--- | :---: | :--- |
| **`XRXR-P-0071` até `XRXR-P-0090`** | 20 | Entre a **Mat. 679 / 682 — Faz. Santa Ana** (agora fechada em `P-0049` a `P-0070` no SIGEF e no sistema) e a **Mat. 8535 Parte 1** (que começa em `P-0091`). |
| **`XRXR-P-0174`, `XRXR-P-0175`, `XRXR-P-0176`** | 3 | **Dentro da própria Mat. 3580** (10/11/26 — Faz. Nossa Sra. Aparecida, `download (10).pdf`), que pula direto de `P-0173` para `P-0177`. |

**Lista individual dos `P` faltantes (23):**
- `XRXR-P-0071`, `XRXR-P-0072`, `XRXR-P-0073`, `XRXR-P-0074`, `XRXR-P-0075`, `XRXR-P-0076`, `XRXR-P-0077`, `XRXR-P-0078`, `XRXR-P-0079`, `XRXR-P-0080`, `XRXR-P-0081`, `XRXR-P-0082`, `XRXR-P-0083`, `XRXR-P-0084`, `XRXR-P-0085`, `XRXR-P-0086`, `XRXR-P-0087`, `XRXR-P-0088`, `XRXR-P-0089`, `XRXR-P-0090`
- `XRXR-P-0174`, `XRXR-P-0175`, `XRXR-P-0176`

---

### Tipo `V` (Vértices Virtuais) — `XRXR-V-0001` a `XRXR-V-0186`
- **Usados (nos 17 PDFs originais):** 163 | **Faltantes originais:** 23
- **Após ajustes no sistema (`gerencigeo.db`) na Mat. `42859` (`V-0012..0016`) e nas Mat. `679 / 682` (`V-0017..0020`):** a sequência inicial ficou contínua de **`XRXR-V-0001` a `XRXR-V-0020`**, e a lacuna antes da Mat. `8535` passou a ser **`XRXR-V-0021` até `XRXR-V-0035`**.

| Faixa / Ponto Faltante | Qtd | Onde ocorre o salto |
| :--- | :---: | :--- |
| **`XRXR-V-0021` até `XRXR-V-0035`** *(antes dos ajustes era `V-0012..0026`)* | 15 | Entre a **Mat. 679 / 682 — Faz. Santa Ana** (que agora vai de `V-0017` a `V-0020` no sistema) e a **Mat. 8535 Parte 1** (que começa em `V-0036`). |
| **`XRXR-V-0108`** | 1 | **Dentro da própria Mat. 8535 Parte 2** (09/10/26 — `download (15).pdf`), que pula direto de `V-0107` para `V-0109`. |
| **`XRXR-V-0176` até `XRXR-V-0182`** | 7 | **Dentro do bloco Sítio Bela Vista** (25/11/26 — RT `BR20261109814-PR`): o Lote 116/A (`download (3).pdf`) vai até `V-0175` e as divisas internas dos 3 lotes usam `V-0183` a `V-0186`, pulando `V-0176` a `V-0182`. |

**Lista individual dos `V` faltantes após os ajustes nas Mat. `42859` e `679 / 682` (23):**
- `XRXR-V-0021`, `XRXR-V-0022`, `XRXR-V-0023`, `XRXR-V-0024`, `XRXR-V-0025`, `XRXR-V-0026`, `XRXR-V-0027`, `XRXR-V-0028`, `XRXR-V-0029`, `XRXR-V-0030`, `XRXR-V-0031`, `XRXR-V-0032`, `XRXR-V-0033`, `XRXR-V-0034`, `XRXR-V-0035`
- `XRXR-V-0108`
- `XRXR-V-0176`, `XRXR-V-0177`, `XRXR-V-0178`, `XRXR-V-0179`, `XRXR-V-0180`, `XRXR-V-0181`, `XRXR-V-0182`

---

## 2. Ajuste Realizado no Sistema — Matrícula `42859` (`download (11).pdf`)

Em **27/11/2026**, foi aplicado o seguinte ajuste no banco de dados `gerencigeo.db` (Levantamento `16` — `42859.ods - perimetro_1`):
- **Vínculo de matrícula:** os **66 pontos** da planilha `42859.ods - perimetro_1` (que estavam com `matricula_id = NULL`) foram vinculados à Matrícula **`42859`** (`matricula_id = 13`).
- **Renomeação dos vértices `V`** (preservando `nome_original` para rastreabilidade):
  - `XRXR-V-0027` → **`XRXR-V-0012`** (`id = 12136`)
  - `XRXR-V-0028` → **`XRXR-V-0013`** (`id = 12137`)
  - `XRXR-V-0029` → **`XRXR-V-0014`** (`id = 12138`)
  - `XRXR-V-0030` → **`XRXR-V-0015`** (`id = 12139`)
  - `XRXR-V-0031` → **`XRXR-V-0016`** (`id = 12199`)
- **Pontos `M` e `P` da Mat. `42859`:** mantidos sem alteração (`XRXR-M-0004` e `XRXR-P-0048`), pois já estavam na sequência exata após `M-0003` e `P-0047`.
- **Atualização SIGEF (`29/11/2026`):** concluída conforme requerimento `85748630-9650-4b63-b6e0-6b32f33e55db`; memorial do SIGEF 100% alinhado com o sistema (`XRXR-M-0004`, `XRXR-V-0012..0016`, `XRXR-P-0048`).
- **Backup de segurança:** criado em `backups/gerencigeo_pre_ajuste_42859_20261127_093810.db`.

---

## 2.1. Ajuste Realizado no Sistema — Matrículas `679` e `682` (`download (9).pdf`)

- **27/11/2026:** ajuste inicial em `gerencigeo.db` (`backups/gerencigeo_pre_ajuste_679_682_20261127_094442.db`).
- **29/11/2026 (1ª etapa aprovada no SIGEF — req. `3df48982-3f39-482c-b191-2846632d037a`):** `pontos` e `banco_pontos` sincronizados em ordem horária (`P-0049..0067` + provisórios `P-0500..0502`, `backups/gerencigeo_pre_sync_memorial_2911_20261129_175329.db`).
- **29/11/2026 (2ª etapa concluída no SIGEF — req. `80e29b3e-4cf3-4202-bcc5-30647877f626`):** `XRXR-P-0500..0502` atualizados definitivamente para **`XRXR-P-0068..0070`** em `pontos` (`ids = 15141..15143`) e `banco_pontos` (`ids = 5404..5406`):
  - **4 vértices `V`:** `XRXR-V-0017` a `XRXR-V-0020` (**100% alinhados entre sistema e SIGEF**).
  - **22 vértices `P` (ordem horária):** `XRXR-P-0049` a `XRXR-P-0070` (**100% alinhados entre sistema e SIGEF**).
  - **Backup de segurança:** criado antes da etapa final.

---

## 2.2. Ajuste em Andamento — Matrícula `8535` (Parte 1 e Parte 2 / Lev `17`)

- **29/11/2026 (Etapa 1 — Provisória para evitar colisão no SIGEF):**
  - **Backup de segurança:** `backups/gerencigeo_pre_ajuste_8535_etapa1_20261129_182335.db`.
  - **Parte 1 (`6 ALQ.ODS - perimetro_1`, 17 vértices, sem colisão no SIGEF):** atualizada definitivamente em ordem horária em `pontos`, `banco_pontos` e nas planilhas SIGEF:
    - `XRXR-V-0036..0048` → **`XRXR-V-0021` a `XRXR-V-0033`** (13 vértices `V`).
    - `XRXR-P-0091` → **`XRXR-P-0071`** (1 vértice `P`).
    - Mantidos: `SDER-V-1372`, `SDER-M-1448`, `SDER-M-1447`.
  - **Parte 2 (`6 ALQ.ODS - perimetro_2`, 145 vértices, colisão consigo mesma no SIGEF):** atualizada em `pontos` (inseridos os 2 vértices faltantes `XRXR-V-0109` e `XRXR-V-0110` originais) e `banco_pontos` para os códigos provisórios livres em ordem horária:
    - `62` vértices `XRXR-V` → **`XRXR-V-0500` a `XRXR-V-0561`**.
    - `79` vértices `XRXR-P` → **`XRXR-P-0500` a `XRXR-P-0578`**.
    - Mantidos: `SDEX-P-5675`, `SDEX-V-0104`, `SDEX-M-0818`, `SDEX-M-0817`.
  - **Planilhas geradas em `D:\Programação\Geo\Projetos\Fazenda Douradina\Lev_17_2026\Exportacoes\`:**
    - `PLANILHA_SIGEF_Mat8535_ETAPA1_PROVISORIA.ods` (enviar primeiro no SIGEF).
    - `PLANILHA_SIGEF_Mat8535_ETAPA2_DEFINITIVA.ods` (enviar no SIGEF após aprovação da Etapa 1: `XRXR-V-0034..0095` e `XRXR-P-0072..0150` em ordem horária).

---

## 3. Lista dos Pontos `XRXR` por Imóvel (Ordem da Numeração)

### Bloco 1 — Francisco Antonio Cripa

1. **`download (8).pdf`** | Mat. `10189` | *Lotes nº 161-A, 162, 163, 163-P, 164 e 164-A* | Cert.: `23/05/26 13:40` | RT: `BR20261105702 - PR`
   - **M (2):** `XRXR-M-0001`, `XRXR-M-0002`
   - **P (10):** `XRXR-P-0001` a `XRXR-P-0010`
   - **V (3):** `XRXR-V-0001` a `XRXR-V-0003`

2. **`download (4).pdf`** | Mat. `11748` | *Lotes nº 221-B* | Cert.: `09/06/26 23:37` | RT: `BR20260603346 - PR`
   - **M (1):** `XRXR-M-0003`
   - **P (3):** `XRXR-P-0011`, `XRXR-P-0012`, `XRXR-P-0013`
   - **V (3):** `XRXR-V-0004`, `XRXR-V-0005`, `XRXR-V-0009`

3. **`download (5).pdf`** | Mat. `6713` | *Lotes nº 222 e 222-A* | Cert.: `09/06/26 23:34` | RT: `BR20260603346 - PR`
   - **P (6):** `XRXR-P-0014` a `XRXR-P-0019`
   - **V (4):** `XRXR-V-0005`, `XRXR-V-0006`, `XRXR-V-0009`, `XRXR-V-0010` *(divisas compartilhadas)*

4. **`download (6).pdf`** | Mat. `6714` | *Lote nº 223* | Cert.: `09/06/26 23:41` | RT: `BR20260603346 - PR`
   - **P (8):** `XRXR-P-0020` a `XRXR-P-0027`
   - **V (4):** `XRXR-V-0006`, `XRXR-V-0007`, `XRXR-V-0010`, `XRXR-V-0011` *(divisas compartilhadas)*

5. **`download (7).pdf`** | Mat. `6715` | *Lote nº 224* | Cert.: `09/06/26 23:46` | RT: `BR20260603346 - PR`
   - **P (20):** `XRXR-P-0028` a `XRXR-P-0047`
   - **V (3):** `XRXR-V-0007`, `XRXR-V-0008`, `XRXR-V-0011`

> **Sequência `V` contínua até `V-0016` após ajuste no sistema.**

---

### Bloco 2 — João Carlos Pozzobon / Ana Paula Barreiros Pozzobom (RT `BR20260705349 - PR`)

6. **`download (11).pdf`** | Mat. `42859` | *Parcela 1* | Cert.: `21/07/26 17:55` (Atualizada SIGEF `29/11/26`)
   - **M (1):** `XRXR-M-0004`
   - **P (1):** `XRXR-P-0048`
   - **V (5):** **`XRXR-V-0012` a `XRXR-V-0016`** *(100% alinhado entre sistema e SIGEF — req. `85748630-9650-4b63-b6e0-6b32f33e55db`)*

> **Sequência `P` contínua até `P-0070` e `V` contínua até `V-0020`.**

7. **`download (9).pdf`** | Mat. `679 / 682` | *FAZENDA SANTA ANA* | Cert.: `18/08/26 11:55` (Atualizada SIGEF `29/11/26`)
   - **P (22):** **`XRXR-P-0049` a `XRXR-P-0070`** *(100% alinhado em ordem horária entre sistema e SIGEF — req. `80e29b3e-4cf3-4202-bcc5-30647877f626`)*
   - **V (4):** **`XRXR-V-0017` a `XRXR-V-0020`** *(100% alinhado entre sistema e SIGEF)*

> **Após Etapa 1 (Parte 1 definitiva) e após conclusão da Etapa 2 no SIGEF:** a sequência contínua chegará a `P-0150` e `V-0095` (eliminando também o salto interno `V-0108`).

8. **`download (13).pdf`** | Mat. `8535 (1 de 2)` | *LOTE 6-A-2... - Parte 1* | Cert.: `09/10/26 23:59` *(Etapa 1 pronta p/ SIGEF)*
   - **P (1):** **`XRXR-P-0071`** *(antes `P-0091`)*
   - **V (13):** **`XRXR-V-0021` a `XRXR-V-0033`** *(antes `V-0036` a `V-0048`)*

9. **`download (15).pdf`** | Mat. `8535 (2 de 2)` | *LOTE 6-A-2... - Parte 2* | Cert.: `09/10/26 23:59` *(Etapa 1 provisória no sistema; Etapa 2 definitiva pronta p/ SIGEF)*
   - **P (79):** provisório `XRXR-P-0500..0578` → definitivo **`XRXR-P-0072` a `XRXR-P-0150`** *(antes `P-0092` a `P-0170`)*
   - **V (62):** provisório `XRXR-V-0500..0561` → definitivo **`XRXR-V-0034` a `XRXR-V-0095`** *(em ordem horária, eliminando a lacuna `V-0108`)*

---

### Bloco 3 — Maria Dolores Fachini (RT `BR20260805144 - PR`)

10. **`download (12).pdf`** | Mat. `64630 (1 de 3)` | *Parcela 1 - Parte 1* | Cert.: `26/08/26 18:03`
    - **V (2):** `XRXR-V-0112`, `XRXR-V-0115`
11. **`download (14).pdf`** | Mat. `64630 (2 de 3)` | *Parcela 1 - Parte 2* | Cert.: `26/08/26 18:03`
    - **V (4):** `XRXR-V-0112`, `XRXR-V-0113`, `XRXR-V-0114`, `XRXR-V-0115`
12. **`download (16).pdf`** | Mat. `64630 (3 de 3)` | *Parcela 1 - Parte 3* | Cert.: `26/08/26 18:03`
    - **V (2):** `XRXR-V-0113`, `XRXR-V-0114`

---

### Bloco 4 — Sidney Moreno Vedovoto

13. **`download.pdf`** | Mat. `3096` | *Sítio Santa Terezinha* | Cert.: `20/10/26 10:09` | RT: `BR20261008506 - PR`
    - **P (2):** `XRXR-P-0171`, `XRXR-P-0172`
    - **V (12):** `XRXR-V-0116` a `XRXR-V-0127`

14. **`download (10).pdf`** | Mat. `3580` | *Fazenda Nossa Senhora Aparecida* | Cert.: `10/11/26 12:05` | RT: `BR20261103751 - PR`
    - **P (11):** `XRXR-P-0173`, **`[FALTAM XRXR-P-0174, P-0175, P-0176]`**, `XRXR-P-0177` a `XRXR-P-0186`
    - **V (23):** `XRXR-V-0128` a `XRXR-V-0150`

15. **`download (1).pdf`** | Mat. `65412 (1 de 3)` | *Sítio Bela Vista - Lote nº 113* | Cert.: `25/11/26 19:50` | RT: `BR20261109814 - PR`
    - **P (2):** `XRXR-P-0187`, `XRXR-P-0188`
    - **V (7):** `XRXR-V-0151` a `XRXR-V-0155`, `XRXR-V-0183`, `XRXR-V-0184`

16. **`download (2).pdf`** | Mat. `65411 (2 de 3)` | *Sítio Bela Vista - Lote nº 114, 115 e 116* | Cert.: `25/11/26 19:50` | RT: `BR20261109814 - PR`
    - **V (14):** `XRXR-V-0156` a `XRXR-V-0165`, `XRXR-V-0183` a `XRXR-V-0186`

17. **`download (3).pdf`** | Mat. `4859 (3 de 3)` | *Sítio Bela Vista - Lote nº 116/A* | Cert.: `25/11/26 19:50` | RT: `BR20261109814 - PR`
    - **P (2):** `XRXR-P-0189`, `XRXR-P-0190`
    - **V (12):** `XRXR-V-0166` a `XRXR-V-0175`, **`[FALTAM XRXR-V-0176 a V-0182]`**, `XRXR-V-0185`, `XRXR-V-0186`
