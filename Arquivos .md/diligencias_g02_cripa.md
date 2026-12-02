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

### 1.2 Declaração de Responsabilidade (`templates/declaracao_responsabilidade.html` + `gerar_declaracao_responsabilidade_html`)
- **Arquivos:**
  - `templates/declaracao_responsabilidade.html` (linha 42)
  - `services/documentacao/cartorio/laudos_imovel.py` (`gerar_declaracao_responsabilidade_html`, linhas 566–663; especificamente linhas 570 e 645–648)
- **O que falta (exigido pelo item 11 de `6.715` e item 10 de `11.748`):**
  - [ ] Incluir a cônjuge **Zilda Aparecida Cripa** na qualificação (`qualificacao_resumida`) e no bloco de assinaturas (`grade_assinaturas`), ajustando o texto do singular (*"O abaixo assinado..."*) para o plural quando houver cônjuge/coproprietários.
  - [ ] Substituir a menção antiga *"em duas vias de igual teor"* por redação adequada à assinatura digital **ICP-Brasil** (quando aplicável ao protocolo eletrônico).

### 1.3 Resolução de Município (`_municipio(dados)` em `laudos_imovel.py`)
- **Arquivo:** `services/documentacao/cartorio/laudos_imovel.py` (linhas 54–55)
- **Problema:** `_municipio(dados)` lê apenas `propriedades.municipio` e ignora `matriculas.municipio_localizacao`.
- **Correção:**
  - [ ] Priorizar `matriculas.municipio_localizacao` quando preenchido, fazendo fallback para `propriedades.municipio`.

---

## 2. O que AINDA PRECISA DE CORREÇÃO no Banco de Dados (`gerencigeo.db` — G02)

### 2.1 Vértices compartilhados ausentes na tabela `pontos` (`levantamento_id = 5`)
- **Problema:** 6 vértices existem na tabela `banco_pontos`, mas estão **ausentes na tabela `pontos`**:
  - `XRXR-V-0005` (`3501`)
  - `XRXR-V-0006` (`3502`)
  - `XRXR-V-0007` (`3543`)
  - `XRXR-V-0009` (`3544`)
  - `XRXR-V-0010` (`3553`)
  - `XRXR-V-0011` (`3554`)
- **Impacto direto:** Quebra os segmentos `378, 379, 402, 419, 420, 421, 429, 430, 431`, fazendo `dispensa_via` falhar nas matrículas `6.713`, `6.715` e `11.748`, e omitindo trechos nas tabelas de divisas (DRL) de `6.715` (Mat. `8.279`) e `11.748` (Mat. `6.020`).
- **Ação:**
  - [ ] Restaurar/vincular os 6 pontos na tabela `pontos` para os respectivos `desenho_id` (`2, 3, 4, 5`) sem perder a ordem perimetral.

### 2.2 Áreas invertidas (`area_ha` vs `area_sigef_ha`)
- **Problema:** Hoje `area_ha` está com a área medida no SIGEF e `area_sigef_ha` está `NULL`.
- **Ação:** Preencher `area_ha` com a área de **registro da matrícula** e `area_sigef_ha` com a área **medida no SIGEF**:
  - [ ] **Mat. `6.713` (`id=8`):** `area_ha = 36.3000` | `area_sigef_ha = 36.9863`
  - [ ] **Mat. `6.714` (`id=9`):** `area_ha = 24.2000` | `area_sigef_ha = 26.7489`
  - [ ] **Mat. `6.715` (`id=10`):** `area_ha = 18.1500` | `area_sigef_ha = 18.1626`
  - [ ] **Mat. `11.748` (`id=11`):** `area_ha = 7.2600` | `area_sigef_ha = 6.5099`

### 2.3 Dados cadastrais da propriedade, matrículas, TRT e proprietário
- [ ] **`propriedades` (`id=5`):** Alterar `municipio` de `Iporã` para **`Francisco Alves`** (ou ajustar por matrícula em `municipio_localizacao`).
- [ ] **`matriculas` (`8, 9, 10, 11`):** Preencher `cri_comarca = 'Iporã'` (atualmente `NULL`).
- [ ] **`levantamentos` (`id=5`):** Atualizar `data_trt` de `2026-06-09` para **`2026-11-18`** (referente à TRT substitutiva **`BR20261107791`**, área `88,4077 ha` / `884.077,00 m²`, que substituiu a `BR20260603346`).
- [ ] **`pessoas` (`id=3` — Francisco Antonio Cripa):** Preencher endereço completo: **`Rua Governador Ney Braga, nº 5153, Bairro Zona I, Umuarama/PR, CEP 87501-330`**.

### 2.4 Confrontantes com pendências no banco (`confrontantes` `43..54`)
- [ ] **Elaine Bauermann Lazzari (`CID 44, 45, 48` — Mats. `8.279` e `8.228`):** O CPF cadastrado (`785.285.699-34`) foi rejeitado pelo cartório; obter CPF correto e verificar também a titularidade/cota de **Adauri Batista de Marco** (constava 75% nas certidões antigas).
- [ ] **`CID 46` (Mat. `23.132`):** Todos os campos pessoais estão `NULL` — preencher proprietário/qualificação completa.
- [ ] **`CID 50` (Mat. `12.600`):** **Palmira** está sem CPF e RG — completar cadastro.
- [ ] **Confrontações ao longo do Córrego dos Patos e divisa interna (`6.713` item 5b; `6.714` itens 6.1/6.2):** Após retificar no SIGEF, atualizar no banco os confrontantes do Córrego dos Patos (`CAR PR-4108320-B4130DD5E5C94E22B8FC25B1470AC7FC` e `CAR PR-4108320-84EBCD0DE4D94AD3A8805221A89AFF9B`) e corrigir o trecho `V-0007 -> V-0011` (de `Mat. 6.714` para `Mat. 6.715`).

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
  - [ ] Cópia autenticada do RG/CNH de **Francisco Antônio Cripa**.
  - [ ] Verificar/apresentar documentação referente a **"Neusa Ferreira Pereira"** apontada na diligência `4326/2026`.
  - [ ] Reprotocolar (prenotação `146010` vencida em `23/11/2026`).
