# Pós-Diligência G02 — Francisco Antônio Cripa

> **Arquivo de transição entre chats** | CRI de Iporã/PR | Gleba **G02 - Fazenda Sul** (`propriedade_id = 5`, `levantamento_id = 5`)
> **Matrículas:** `6.713` (`id=8`), `6.714` (`id=9`), `6.715` (`id=10`), `11.748` (`id=11`)
> **Pasta de origem:** `G:\.shortcut-targets-by-id\12gyUSmCZB9ndFe3-BOib0TWAYaaMTxaF\TRANSITO\1. Georrefenciamento\Francisco Antônio Cripa\Pós Diligencia`

---

## ⚠️ Prazos das Prenotações

| Matrícula | `matricula_id` | `desenho_id` | Diligência | Prenotação | Vencimento | Situação |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **6.713** | `8` | `2` | 4368/2026 (12/11/2026) | 146138 | **03/12/2026** | **URGENTE — vence hoje / prorrogar** |
| **6.714** | `9` | `3` | 4371/2026 (12/11/2026) | 146139 | **03/12/2026** | **URGENTE — vence hoje / prorrogar** |
| **6.715** | `10` | `4` | 4372/2026 (12/11/2026) | 146140 | **03/12/2026** | **URGENTE — vence hoje / prorrogar** |
| **11.748** | `11` | `5` | 4326/2026 (10/11/2026) | 146010 | 23/11/2026 | Vencida (reprotocolar) |

---

## 1. O que AINDA PRECISA DE CORREÇÃO no Código/Templates do GerenciGeo

### 1.1 Laudo Técnico (`templates/laudo_tecnico.html` + `gerar_laudo_tecnico_html`) — ✅ CONCLUÍDO
- **Arquivos:**
  - `templates/laudo_tecnico.html`
  - `services/documentacao/cartorio/laudos_imovel.py` (`gerar_laudo_tecnico_html`)
- **O que foi ajustado (exigido pelo item 4 das 4 diligências e item 9 da `11.748`):**
  - [x] Declarar explicitamente que o responsável técnico **realizou pessoalmente a medição** do imóvel.
  - [x] Inserir declaração de ciência expressa dos termos do **art. 213, § 14, da Lei nº 6.015/1973**.
  - [x] Estruturar de forma clara e objetiva **os motivos que ocasionaram a retificação/georreferenciamento** (seção `1. Motivos da Retificação e do Georreferenciamento`).

### 1.2 Declaração de Responsabilidade (`templates/declaracao_responsabilidade.html` + `gerar_declaracao_responsabilidade_html`) — ✅ CONCLUÍDO
- **Arquivos:**
  - `templates/declaracao_responsabilidade.html`
  - `services/documentacao/cartorio/laudos_imovel.py` (`gerar_declaracao_responsabilidade_html`)
- **O que foi ajustado (exigido pelo item 11 de `6.715` e item 10 de `11.748`):**
  - [x] Incluir a cônjuge **Zilda Aparecida Cripa** na qualificação (`qualificar_pessoa`) e no bloco de assinaturas (`Cônjuge Declarante`), ajustando o texto para o plural quando houver cônjuge/coproprietários.
  - [x] Substituir a menção antiga *"em duas vias de igual teor"* por redação adequada à assinatura digital **ICP-Brasil** (ou assinatura física com firma reconhecida).

### 1.3 Resolução de Município (`_municipio(dados)` em `laudos_imovel.py`) — ✅ CONCLUÍDO
- **Arquivo:** `services/documentacao/cartorio/laudos_imovel.py`
- **Correção:**
  - [x] Priorizar `matriculas.municipio_localizacao` quando preenchido, fazendo fallback para `propriedades.municipio`.

---

## 2. O que AINDA PRECISA DE CORREÇÃO no Banco de Dados (`gerencigeo.db` — G02)

### 2.1 Vértices compartilhados ausentes na tabela `pontos` (`levantamento_id = 5`)
- **Status por matrícula:**
  - [x] **Mat. `11.748` (`desenho_id = 5`):** 7 vértices (`XRXR-M-0003`..`XRXR-V-0009`) restaurados, segmento órfão `420` removido, segmentos `24598..24604` fechados e vinculados aos confrontantes (`50, 51, 47, 49`). Todos os 7 documentos da `11.748` validados sem erro.
  - [x] **Mats. `6.713`, `6.714`, `6.715` (`desenhos 2, 3, 4`):** Vértices compartilhados ausentes restaurados (`3553` `XRXR-V-0006`, `3554` `XRXR-V-0010` no desenho `2`; `3501` `XRXR-V-0011`, `3502` `XRXR-V-0007` no desenho `4`) e `origem_homologada = 1` aplicado nos desenhos `2, 3, 4`. Todos os segmentos (`10/10`, `12/12`, `25/25`, `7/7`) íntegros.

### 2.2 Áreas invertidas (`area_ha` vs `area_sigef_ha`) — ✅ CONCLUÍDO
- **Ação executada:** `area_ha` ajustada para a área de registro da matrícula e `area_sigef_ha` para a área medida no SIGEF nas 4 matrículas:
  - [x] **Mat. `6.713` (`id=8`):** `area_ha = 36.3000` | `area_sigef_ha = 36.9863`
  - [x] **Mat. `6.714` (`id=9`):** `area_ha = 24.2000` | `area_sigef_ha = 26.7489`
  - [x] **Mat. `6.715` (`id=10`):** `area_ha = 18.1500` | `area_sigef_ha = 18.1626`
  - [x] **Mat. `11.748` (`id=11`):** `area_ha = 7.2600` | `area_sigef_ha = 6.5099`

### 2.3 Dados cadastrais da propriedade, matrículas, TRT e proprietário — ✅ CONCLUÍDO
- [x] **`propriedades` (`id=5`):** `municipio` atualizado para **`Francisco Alves`**.
- [x] **`matriculas` (`8, 9, 10, 11`):** `cri_comarca = 'Iporã'` e `municipio_localizacao = 'Francisco Alves'` preenchidos.
- [x] **`levantamentos` (`id=5`):** `data_trt` atualizado para **`2026-11-18`** (TRT substitutiva **`BR20261107791`**).
- [x] **`pessoas` (`id=3` — Francisco Antonio Cripa):** endereço completo preenchido (**`Rua Governador Ney Braga, nº 5153, Bairro Zona I, Umuarama/PR, CEP 87501-330`**).

### 2.4 Confrontantes com pendências no banco (`confrontantes` `43..54`)
- [ ] **Elaine Bauermann Lazzari (`CID 44, 45, 48` — Mats. `8.279` e `8.228`):** Coproprietário **Adauri Batista de Marco** (75%) e cônjuge **Adriana Lazzari de Marco** já cadastrados em `confrontante_coproprietarios` (confirmado em `8279.pdf` e `Matricula 8228.pdf`). Falta apenas obter o **CPF correto da Elaine** (as certidões `8279.pdf` e `Matricula 8228.pdf` não informam o CPF dela, e `785.285.699-34` foi rejeitado pelo cartório).
- [x] **`CID 46` (Mat. `23.132`):** Preenchido com os dados de `Matricula23132.pdf` (**Milton Bauermann** e **Geralda Tereza de Oliveira Bauermann**, Assis Chateaubriand/PR).
- [x] **`CID 50` (Mat. `12.600`):** **Palmira Adelaide Fregadolli Marin** sem CPF/RG (decidido manter sem — diligência não exigiu CPF dela).
- [x] **Trecho `V-0007 -> V-0011` na Mat. `6.714` (`segmentos.id = 442`):** Corrigido no banco de `CID 54` (`Mat. 6.714`) para `CID 436` (**`Mat. 6.715` / `Lote de terras nº 224`**).
- [ ] **Confrontações ao longo do Córrego dos Patos (`6.713` item 5b; `6.714` item 6.1):** Após conferir/retificar no SIGEF, dividir os segmentos do Córrego dos Patos entre os confrontantes (`CAR PR-4108320-B4130DD5E5C94E22B8FC25B1470AC7FC` e `CAR PR-4108320-84EBCD0DE4D94AD3A8805221A89AFF9B`) com os respectivos proprietários.

---

## 3. O que JÁ ESTÁ CORRIGIDO no Sistema (só gerar de novo após os ajustes acima)

- [x] **Requerimentos individualizados por matrícula:** Cada matrícula da G02 já possui seu próprio `desenho_id` (`2, 3, 4, 5`), gerando requerimento separado com qualificação completa de **Francisco Antonio Cripa** e **Zilda Aparecida Cripa** e assinatura de ambos.
- [x] **Dispensa de anuência de via pública (`dispensa_via.py` + `templates/declaracao_dispensa_anuencia_via.html`):** Já cita expressamente o **art. 440-AX, § 3º, II, "b"** do Provimento CNJ 195/2025, aborda faixa de domínio / área *non aedificandi* e traz assinaturas digitais do RT e de ambos os proprietários *(dependendo apenas da restauração dos 6 vértices ausentes no banco para rodar nas 4 matrículas)*.
- [x] **Tabelas de divisas / DRLs (`data_fetcher.py` + `utils.py`):** Comparação direta com `Memorial - 6715.pdf` confirmou 100% de aderência ao Memorial SIGEF (azimute geodésico `GG°MM'`, distância SGL com altitude e Lat/Lon em GMS).

---

## 4. O que NÃO É FEITO pelo Sistema (Ações Externas / Cartório / SIGEF / Receita)

### 4.1 Itens comuns às 4 matrículas
- [ ] **SIGEF / INCRA:** Retificar memoriais e plantas conforme apontamentos (corrigir confrontantes/Córrego dos Patos/V-0007->V-0011) e **atualizar o número da TRT** nos memoriais/plantas de `BR20260603346` para **`BR20261107791`** (`18/11/2026`).
- [ ] **ITR 2026 (CIB `0.426.604-8`):** Retificar área declarada de `85,8 ha` para **`85,91 ha`** (soma das matrículas registradas).
- [ ] **CAR:** Retificar município no CAR de `Porecatu/PR` para **`Francisco Alves/PR`**.
- [ ] **Assinaturas, reconhecimentos e protocolo:** Colher assinaturas (ICP-Brasil ou reconhecimento de firma conforme via adotada) de proprietários, RT e confrontantes nas DRLs/Anuências e pagar emolumentos / solicitar prorrogação das prenotações `146138`, `146139`, `146140`.

### 4.2 Pendências externas específicas por matrícula
- **Matrícula `6.713`:**
  - [ ] Cópia autenticada do RG/CNH da cônjuge **Zilda Aparecida Cripa**.
  - [ ] Conferência/retificação dos confrontantes no SIGEF (item 5b — Córrego dos Patos / `CAR PR-4108320-B4130DD5E5C94E22B8FC25B1470AC7FC`).
- **Matrícula `6.714`:**
  - [ ] Cópia autenticada do RG/CNH da cônjuge **Zilda Aparecida Cripa**.
  - [ ] Conferência/retificação dos confrontantes no SIGEF (itens 6.1/6.2 — Córrego dos Patos / `CAR PR-4108320-84EBCD0DE4D94AD3A8805221A89AFF9B` e trecho `V-0007 -> V-0011` para `Mat. 6.715`).
- **Matrícula `6.715`:**
  - [ ] **Anuência do credor fiduciário (Sicredi)** — item 1 da diligência.
  - [ ] Resolver divergência de CPF/titularidade dos confrontantes das matrículas `8.279` / `8.228` (Elaine Bauermann Lazzari / Adauri Batista de Marco).
- **Matrícula `11.748`:**
  - [x] **SIGEF:** Alteração protocolada (itens 6a `Lote de terras nº 220-B`, 6b `Lotes de terras nº 187-Parte e 186-D`, 6c `Lotes de terras nº 222 e 222-A`, `Estrada do Bagre`).
  - [x] **Verificação "Neusa Ferreira Pereira":** Conferida a certidão da Mat. `11.748` (`Matricula_11_Certidao.pdf`, folha única) — não existe nenhuma Neusa; R.01 registra apenas **Francisco Antônio Cripa** e **Zilda Aparecida Cripa** (equívoco de digitação do cartório no item 2).
  - [ ] Cópia autenticada do RG/CNH de **Francisco Antônio Cripa** e **Zilda Aparecida Cripa** (+ nota esclarecendo o equívoco quanto ao nome "Neusa Ferreira Pereira").
  - [ ] Reprotocolar (prenotação `146010` vencida em `23/11/2026`).

---

## 5. 📦 Checklist de Entrega no Cartório (CRI de Iporã/PR) — Matrícula `11.748`

### Gerados pelo GerenciGeo (gerar novos agora e colher assinaturas)
- [ ] **1. Requerimento de Georreferenciamento individualizado da Mat. `11.748`** — assinado por **Francisco Antônio Cripa** e **Zilda Aparecida Cripa**, com **firma reconhecida** (item 1).
- [ ] **2. Declaração de Dispensa de Anuência de Via Pública (`Estrada do Bagre`)** — citando art. 440-AX, § 3º, II, "b" do Prov. CNJ 195/2025, com **assinatura digital (ICP-Brasil)** do RT e dos proprietários (item 4).
- [ ] **3. Laudo Técnico e Memorial Justificativo** — já com medição pessoal, ciência do art. 213, § 14 da LRP e motivos da retificação, com **assinatura digital ICP-Brasil** (ou firma reconhecida) do RT (item 9).
- [ ] **4. Declaração de Responsabilidade dos Proprietários** — já com **Francisco** e **Zilda** qualificados e assinando via **ICP-Brasil** (item 10).
- [ ] **5. DRL — Matrícula `12.600` (Osvaldo Marin / Palmira)** — gerar nova com quadro corrigido (`XRXR-M-0003` -> `XRXR-P-0011` -> `XRXR-V-0004`), colher assinaturas de **todos os envolvidos** com **firma reconhecida** (item 3).
- [ ] **6. DRLs — Matrícula `6.020` e Matrícula `6.713`** *(se já não tiverem sido apresentadas/aceitas ou caso precisem acompanhar o novo memorial SIGEF)*.

### Documentos Externos / Anexos
- [ ] **7. Cópia autenticada do RG ou CNH** de **Francisco Antônio Cripa** e de **Zilda Aparecida Cripa** + esclarecimento de que **Neusa Ferreira Pereira** não consta na Mat. `11.748` (item 2).
- [ ] **8. TRT substitutiva nº `BR20261107791`** (`18/11/2026`, área `88,4077 ha` / `884.077,00 m²`) + comprovante de quitação (item 5).
- [ ] **9. Memorial Descritivo e Planta SIGEF retificados** (assim que a retificação protocolada no SIGEF for homologada, conferindo a TRT `BR20261107791` e confrontações 6a/6b/6c) (itens 5 e 6).
- [ ] **10. ITR 2026 retificado + CND do ITR** (`CIB 0.426.604-8`, área corrigida para **`85,91 ha`**) (item 7).
- [ ] **11. CAR retificado** com município corrigido de `Porecatu/PR` para **`Francisco Alves/PR`** (item 8).
- [ ] **12. Reprotocolo + Emolumentos** no CRI de Iporã/PR (item 11).
