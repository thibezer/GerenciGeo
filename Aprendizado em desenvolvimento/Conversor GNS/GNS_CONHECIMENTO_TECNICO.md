# GNS / Hi-Target & Dados de Campo — Base de Conhecimento Técnico (GerenciGeo)

> **Propósito:** Documento vivo (machine-first) com especificações binárias, heurísticas de triagem, mapeamento de datasets pareados (`GNS` ↔ `RINEX`) e roadmap para substituir o pipeline legado `gnss_worker.py` + `converterrinex.py` + `HGO 32-bit GUI` por um conversor nativo `.GNS -> RINEX` no GerenciGeo.
> **Última atualização:** 2026-12-15

---

## 1. Contexto no GerenciGeo (Estado Atual vs. Alvo)

- **Pipeline legado atual:**
  - `services/processamento/gnss_worker.py` chama `rodar_conversao_hgo_subprocess()` → `converterrinex.py` via `PYTHON_32BIT_PATH`, automatizando a GUI do `Hi-Target Geomatics Office (HGO)` (`C:\Program Files (x86)\Hi-Target Geomatics Office...`).
  - Pós-processamento/RTKLIB disponível no workspace: `demo5_b34k/`.
  - Triagem existente: `services/processamento/triagem_inteligente.py` (`ler_metadados_rinex`), `services/parsers/txt_parser.py`.
- **Alvo futuro:**
  1. **Fase imediata (sem HGO):** Parser Python puro de cabeçalho (672 B) + NMEA embutido (`$GNGGA`, `$GNZDA`) para triagem rápida, validação de integridade, detecção de arquivos vazios (`672 B`), cálculo de sobreposição temporal Base×Rover e distância geodésica/UTM.
  2. **Fase definitiva:** Decodificador binário dos blocos de observação GNSS (pseudodistância, fase portadora, Doppler/SNR, flags de perda de ciclo) e efemérides → emissor nativo **RINEX 2.11 / 3.04** (`.YYo`, `.YYn`, `.YYg`, `.YYp`), eliminando `HGO` e `venv32`.

---

## 2. Especificação Binária: Formato `.GNS` (Hi-Target `ZHD COLLECTED DATA FILE2`)

### 2.1 Visão Geral
- Formato binário proprietário da **Hi-Target** (equivalente/irmão do `.ZHD`), observado em arquivos do receptor **Hi-Target V60** (`HITV60`, `HITARGET`).
- **RTKLIB padrão (`convbin`) não lê `.GNS` nativamente.**
- **Estrutura de alto nível:**
  ```text
  [0x0000 .. 0x029F]  Header fixo (672 bytes)
  [0x02A0 .. EOF]     Corpo misto: pacotes binários proprietários (obs + eph) intercalados com sentenças NMEA ASCII
  ```
- **Arquivos de exatamente `672` bytes:** Contêm **apenas o cabeçalho** (coleta iniciada/abortada sem gravar épocas). Devem ser classificados como `VAZIO (APENAS HEADER)` e descartados do processamento GNSS.

### 2.2 Mapa do Header (`672` bytes = `0x02A0`)
Todos os inteiros e pontos flutuantes observados no header são **little-endian (`<`)**.

| Offset Hex | Offset Dec | Tam (B) | Tipo / Encoding | Valor Observado / Semântica |
|---|---|---:|---|---|
| `0x0000..0x0018` | `0..24` | 25 | `char[]` null-term | Assinatura: `ZHD COLLECTED DATA FILE2\x00` |
| `0x0019..0x002F` | `25..47` | 23 | `char[]` CRLF/null | Versão: `ver 90.0\r\n` (padding `\x00`) |
| `0x0031..0x004F` | `49..79` | 31 | `char[]` null-term | Data local/UTC no header: `Date:YYYY/M/D` (ex: `Date:2026/4/10`) |
| `0x005A..0x0061` | `90..97` | 8 | `float64` (`<d`) | **Latitude inicial aproximada em radianos** (`math.degrees(val)`) |
| `0x0062..0x0069` | `98..105` | 8 | `float64` (`<d`) | **Longitude inicial aproximada em radianos** (`math.degrees(val)`) |
| `0x006A..0x006D` | `106..109` | 4 | `float32` (`<f`) | **Altitude aproximada em metros** (ex: `395.016`) |
| `0x006E..0x006F` | `110..111` | 2 | `uint16` (`<H`) | **Intervalo de gravação nominal em ms** (`5000` = `5s`, `1000` = `1s`) |
| `0x0082..0x0083` | `130..131` | 2 | `uint16` (`<H`) | **Altura inclinada da antena em mm** (`107` = rover `0 m` haste → `0.0996 m` centro fase L1; `1898..2108` = base tripé). Fórmula V60: `sqrt((h_mm/1000)^2 - 0.0919^2) + 0.044853` (precisão `< 0.06 mm` vs HGO). |
| `0x008C..0x009F` | `140..159` | 20 | `char[]` null-term | Modelo curto: `HITV60` |
| `0x00A0..0x00AF` | `160..175` | 16 | `char[]` (`0xFF` pad) | Tag modelo: `[V60]` |
| `0x00B3..0x00DB` | `179..219` | 41 | `char[]` (`0xFF` pad) | Serial + timestamp: `ID:<serial>- <M>-<D>,<HH>:<MM>\r\n` (ex: `ID:1102125326- 4-10,19:55`) |
| `0x00E0..0x00E7` | `224..231` | 8 | `char[]` (`0xFF` pad) | Submodelo: `V60` |
| `0x00E8..0x00FB` | `232..251` | 20 | `char[]` (`0xFF` pad) | Fabricante: `HITARGET` |
| `0x00FC..0x029F` | `252..671` | 420 | `bytes` | Preenchimento `0xFF` observado (reservas/extensões de antena/ponto a verificar em outros modelos) |

**Edge cases observados no header (validação obrigatória):**
- `_3422470.GNS` (Rover) apresentou `lat_deg = -229.1831`, `lon_deg = 0.0` (lixo ou header não inicializado). Sempre validar `math.isfinite(lat_d) and -90 <= lat_d <= 90 and -180 <= lon_d <= 180` e `alt` razoável (`-1000 < alt < 20000`).
- Arquivos curtos de Base (`anibcat.GNS`, `B030710.GNS`) registraram `interval_ms = 1000` (`1s`) no header, mas tiveram apenas 3–4 sentenças `$GNZDA` espaçadas de `5s`.

### 2.3 Corpo Binário (`>= 0x02A0`) — Observações Preliminares
Analisado em `1234569.GNS` (`1.667.254` bytes, corpo = `1.666.582` bytes):
- **Delimitadores / marcadores de pacotes de época/observação:**
  - Sequência `42 00 00 00` ocorre `22.789` vezes; sequência `40 00 00 00` também aparece em registros curtos antes de blocos grandes.
  - Offsets relativos ao início do corpo (`0x02A0`): `42, 86, 130, 204, 288, 332, 406, 480, 564, 638, 712, 796, 870, 2594...`
  - Deltas típicos entre `42 00 00 00`: `44, 74, 84, 54, 29` bytes (variando conforme número de canais/observações no registro).
  - Estrutura visual recorrente antes de `42 00 00 00` / `40 00 00 00`:
    - Bytes terminais como `... 23 0C <b1> <b2> <sv_id?> <const?> <b5> <b6> 42 00 00 00` onde `<sv_id?>` incrementa sequencialmente (`22 04`, `23 04`, `24 04`, `25 04`, `26 04`, `27 04` e `28 01`, `2A 01`) `[A DECODIFICAR]`.
    - Logo após `42 00 00 00` aparece `<hdr2> 11 00 ...` (ex.: `17 11 00 00 01`, `5B 11 00 00 01`, `00 11 00 17 01` com sub-blocos `0F 01`, `0F 02`, `0F 03`, `0F 04`).
- **Blocos maiores (provável Efemérides / Navegação) `[A DECODIFICAR]`:**
  - Exemplo em `1234569.GNS`: gap de `1.724` bytes entre `rel=870` e `rel=2594`.
  - Contém cabeçalho iniciando em `64 03 02 20 55 ...` e campos IEEE 754 `float64` **big-endian** (ex: `3F 76 78 85 80 00 00 00`, `40 73 1F 00 00 00 00 00`, `3F D3 F9 BD A3 00 00 00`) além de assinatura `42 44` (`"BD"`).
- **Relação com arquivos internos de projeto HGO (`.zsd` / `.eph`):**
  - Em `5. Projetos_HGO/Tol kotaka/`, HGO armazena `ObsBinData/*.zsd` (observações descompactadas/convertidas, ~3–5x maiores que o `.GNS` ou maiores que o binário bruto) e `EphBinData/*.eph` (`TotalEph.eph`, `Sp3Eph.eph`, `<nome>.eph`). Comparar `.GNS` ↔ `.zsd`/`.eph` ↔ `.26o`/`.26n`/`.26g` acelera a engenharia reversa.
- **Convenções Binárias RT17 Confirmadas (`0x57/0x06` e `0x55`):**
  - **Doppler (`D1`/`D2`):** O inteiro `int24` (`1/256 Hz`) tem sinal invertido em relação à derivada da fase `dL/dt`, exigindo negação (`-_int24_be(...) / 256.0`) igual à fase `L1/L2` (`-_int48_be(...) / 32768.0`).
  - **GLONASS L2 C/A vs P2:** Quando `(banda=1, codigo=1)` (`P2`) não está presente mas `(banda=1, codigo=0)` (`C2C`) está, o HGO exporta `L2`, `S2` e `D2` deixando `P2` em branco; quando ambos existem, `P2` (`codigo=1`) tem prioridade.
  - **Galileo (`0x55/0x0B`) e BeiDou (`0x55/0x15`):** `0x0B` traz `sisa = pl[135]` e `sv_health = uint16(>H)@136`. `0x15` armazena `week/toe/toc/tow_tx` em **GPS Time**, devendo subtrair **`14 s`** e **`1356` semanas** para **BDT** ao exportar RINEX 3.04 (`.YYp`).
  - **Posição aproximada (`APPROX POSITION XYZ`):** `$GNGGA` fornece altitude ortométrica (`MSL`) e separação geoidal (`campo 11`); a altitude elipsoidal exige `alt_msl + geoid_sep`.

### 2.4 Sentenças NMEA Embutidas (ASCII)
- Regex robusta usada e validada em 540+ Bases e 887+ Rovers:
  ```python
  NMEA_PATTERN = re.compile(rb"\$(?:GN|GP|GL|GA|GB|BD)[A-Z]{3}[^\r\n\*]{0,120}\*[0-9A-Fa-f]{2}")
  ```
- Tipos observados nos `.GNS` do V60:
  - `$GNGGA` (posição autônoma `Q=1`, `num_sats`, `hdop`, `alt_msl`, `geoid_sep`). Em `1234569.GNS`: `901` sentenças, `25–27` sats, `HDOP 0.5–0.6`.
  - `$GNZDA` (timestamp UTC exato `hhmmss.ss,dd,mm,yyyy,00,00`). Em `1234569.GNS`: `901` sentenças, intervalo exato `5s` (`19:55:22` a `21:10:22`).
- **Atenção:**
  - `07042026.GNS` (`78.390 B`) possui payload binário após os 672 B, porém **`0` sentenças `$GNGGA`** (sem fix NMEA ou gravação abortada antes do NMEA). Logo, `tamanho > 672` não garante presença de NMEA; `nmea_gga_count == 0` não implica arquivo vazio (pode ter observações brutas).
  - As posições em `$GNGGA` são **autônomas (`Q=1`)**, precisão métrica — servem para **triagem espacial, pareamento e KML prévio**, **nunca** para substituir o pós-processamento estático/PPK.

---

## 3. Outros Formatos de Campo Observados

### 3.1 Arquivos RTK `.txt` (Coletor Hi-Target / iHand30)
- **Formato padrão predominante (`>98%` dos arquivos em `3. RTK`):** CSV sem cabeçalho, delimitado por `,`:
  ```text
  NomePonto,Norte_m,Este_m,Cota_m,Descricao,SigmaN,SigmaE,SigmaZ
  B120508,7366521.7754,257044.7834,349.7170,set_base,0.0000,0.0000,0.0000
  pt0,7366381.3872,257505.3820,348.2174,,0.0060,0.0060,0.0150
  ```
  - Coluna `Descricao` frequentemente traz `set_base` (ponto da base) ou coordenada geodésica em texto DMS (ex: `-24:09:49.97213`).
  - Múltiplas ocupações da base podem aparecer como `B021807`, `B021807_1` .. `B021807_7`.
- **Variantes encontradas (tratar no parser):**
  - `attachment.txt`: delimitado por `;` com ordem **invertida (`id;Este;Norte;Cota;Desc`)**: `1;626446.5359;7737795.2897;1111.8487;P` (linhas em branco intercaladas).
  - `COORDENADAS SUMP-PDER.txt` e `PT-ATERRO TCLD.txt`: delimitado por `,` sem sigmas (`id,Norte,Este,Cota,Desc`), com linhas em branco intercaladas.
  - Arquivos vazios de coleta (`Control.txt` = `0 B`) ou mini-arquivos de `73 B` (apenas 1 linha).
- **Regra de sanidade UTM 22S (região PR):** `6_000_000 < N < 9_000_000` e `100_000 < E < 900_000`. Se `E` e `N` estiverem invertidos (como em `attachment.txt`), `parts[1] < 1_000_000` e `parts[2] > 5_000_000` denuncia a inversão automaticamente.

### 3.2 Projetos HGO Completos
- Pasta com `<Nome>.HGO` + subpastas `Adjust/` (`Adjust.bin`), `BaseLine/`, `Copy/`, `EphBinData/` (`*.eph`), `ObsBinData/` (`*.zsd`), `Report/`, `Rinex/`.
- **Regra operacional:** Tratar o diretório do projeto HGO como unidade atômica — nunca mover arquivos internos avulsos ou deduplicar `ObsBinData`/`EphBinData` para fora.

---

## 4. Algoritmo de Triagem, Pareamento e Qualidade (Validado em Campo)

### 4.1 Conversão Lat/Lon (Header `.GNS`) ↔ UTM 22S (SIRGAS 2000 / WGS84)
Parâmetros validados contra a configuração oficial `SIRGAS_UTM22S` do projeto no HGO:
- Origem: `WGS 1984` (`a = 6378137.0`, `1/f = 298.2572236`) → Alvo: `GRS 1980` (`a = 6378137.0`, `1/f = 298.2572221`, fórmula `e^2 = 1 - (1 - 1/f)^2`).
- Projeção `Transversa Mercator` (Zona 22S): `lon0 = -51°`, `lat0 = 0°`, `k0 = 0.9996`, `FE = 500000.0`, `FN = 10000000.0`, `Zona+ = False`, `Helmert = simplificado`, `grelha plana = spline dual`.
- Validado contra pares reais: `anibal.GNS` (`-24.1639176°, -53.8133672°`) → `E=214136.11, N=7324750.81`, coincidindo com `B021807` do arquivo RTK (`E=214136.46, N=7324751.15`, diferença `< 0.5 m` entre posição autônoma da Base e RTK).

### 4.2 Critérios de Avaliação de Qualidade de Base & Cobertura Base×Rover
Para selecionar automaticamente a melhor Base no GerenciGeo:
1. **Filtro prévio:** descartar `size == 672` e headers com lat/lon inválidos.
2. **Janela temporal UTC (`$GNZDA`):**
   - Agrupar Rovers e Bases por data UTC (`YYYY-MM-DD`).
   - Condição de cobertura total de um Rover: `base.t0 <= rover.t0 and base.t1 >= rover.t1`.
   - Caso real (Anibal):
     - `2026-03-07`: `0703.GNS` (`13:51:17–17:45:12`, `233.92 min`, `2808` ep, `0 gaps`, `24.9` sats avg, `HDOP 0.54`) cobriu **15/15 Rovers** (`14:12:42–17:38:42`). Enquanto `anicatar.GNS` (`12:05:17–13:46:42`, `101.42 min`), `B030710.GNS` (`0.17 min`, 3 ep) e `anibcat.GNS` (`0.25 min`, 4 ep) cobriram **0/15 Rovers**.
     - `2026-02-18`: `anibal.GNS` (`10:41:32–14:17:57`, `216.42 min`, `2598` ep, `0 gaps`, `22.4` sats avg, `HDOP 0.60`) cobriu **18/19 Rovers**, deixando apenas `m8552gxh.GNS` (`14:19:52–14:25:12`) descoberto por **1m55s** após desligamento da Base.
3. **Detecção de gaps:**
   - Calcular `dt = (times[i] - times[i-1]).total_seconds()`; gap se `dt > nominal_s + 1.5` ou `dt < 0`.
   - Bases contínuas saudáveis têm `0` gaps com `nominal_s = 5.0`.
4. **Score sugerido para ranking automático de Base no GerenciGeo:**
   - Prioridade 1: `% de Rovers do dia cobertos 100%` (eliminatório se `0%`, salvo combinação estática no mesmo ponto).
   - Prioridade 2: `gaps == 0` e `duracao_min >= 120` (requisito prático de PPP-IBGE de alta qualidade).
   - Prioridade 3: `sat_avg` (ideal `>= 20`), `hdop_avg` (ideal `<= 0.8`), menor distância média até o centróide dos Rovers.

---

## 5. Acervo Organizado & Datasets Ground-Truth para Engenharia Reversa

### 5.1 Organização do Backup de Campo
Local: `G:\.shortcut-targets-by-id\12gyUSmCZB9ndFe3-BOib0TWAYaaMTxaF\TRANSITO\1. Georrefenciamento\03. Pasta Backup`
- `1. Base/` (`458` arquivos, `719.45 MB`) — `.GNS` válidos de Base, deduplicados por SHA-256.
- `2. Rover/` (`888` arquivos, `120.88 MB`) — `.GNS` válidos de Rover.
- `3. RTK/` (`205` arquivos, `0.32 MB`) — `.txt` de levantamento RTK.
- `4. RINEX/` (`259` arquivos, `100.31 MB`) — arquivos `.26o`, `.26n`, `.26g`, `.26p` convertidos pelo HGO.
- `5. Projetos_HGO/` (`57` arquivos, `122.52 MB`) — projeto completo `Tol kotaka`.
- `6. Documentos_e_Midias/` (`37` arquivos, `16.24 MB`).
- `7. Arquivos_Vazios_672B/` (`176` arquivos: `86` Base + `90` Rover).

*(Na triagem de `Veio 16-06` + `03. Pasta Backup`: backups vindos de coletores Android contêm muito lixo duplicado — `Android/data`, `.chck`, `.tmp`, `.crypt14`, `bluetooth/` espelhando `RTK/`, e ~20% de `.GNS` vazios de `672 B`. Deduplicação deve sempre usar **tamanho + SHA-256**, nunca apenas nome de arquivo — ex.: `B123121.GNS` existia com `535.217 B` no Rover e `669.758 B` em Bases arquivadas).*

### 5.2 Pares Ground-Truth Disponíveis (`GNS` ↔ `RINEX`)
Para decodificar 100% os blocos binários de observação e efemérides do `.GNS`, usar os pares já existentes entre `1. Base/` (ou `2. Rover/`) e `4. RINEX/`:
- Exemplos confirmados em `03. Pasta Backup`:
  - `14042026.GNS` ↔ `14042026.26o` (`3,667,452 B`), `.26n` (`14,748 B`), `.26g` (`14,990 B`)
  - `180420.GNS` ↔ `180420.26o`, `.26n`, `.26g`
  - `04142026.GNS`, `06042026.GNS`, `09042620.GNS`, `20260415.GNS` ↔ seus respectivos `.26o`/`.26n`/`.26g`/`.26p` em `4. RINEX/`
  - Além de `Tol kotaka/ObsBinData/*.zsd` + `EphBinData/*.eph`.

### 5.3 Scripts Auxiliares Já Criados (Prototipação)
Local: `C:\Users\Thiago\.gemini\antigravity\scratch\gns-analyzer\`
- `analisar_gns.py` — leitura rápida de header 672 B + estatísticas NMEA + export CSV.
- `avaliar_bases_anibal.py` — auditoria de qualidade Base (gaps, sats, HDOP) e matriz de cobertura temporal Base × Rover.
- `organizar_backup.py` / `organizar_veio_16_06.py` — deduplicação por SHA-256 e classificação de acervos.

---

## 6. Estado Atual e Roadmap de Integração no GerenciGeo

1. **Passo 1 — Leitura rápida (`gns_header.py` + `gns_nmea.py`) [CONCLUÍDO]:**
   - Parse do header (`672 B`), extração automática de altura inclinada `V60` (`campo_0x82`), varredura NMEA (`$GNZDA`, `$GNGGA` com `geoid_sep` → altitude elipsoidal) e pareamento Base×Rover com suporte a virada de meia-noite UTC.
2. **Passo 2 — Engenharia reversa RT17 (`gns_obs.py` + `gns_nav.py`) [CONCLUÍDO]:**
   - Decodificação binária completa em passe único de `0x57/0x06` (pseudodistância, fase, SNR, Doppler com sinal corrigido, GLONASS `P2` + `L2 C/A`, GPS/GLONASS/Galileo/BeiDou) e `0x55` (`0x01`, `0x03`, `0x09`, `0x0B`, `0x15` com ajuste `-14 s / -1356 sem` BDT).
3. **Passo 3 — Emissor RINEX 2.11 e 3.04 nativo (`conversor_gns.py`) [CONCLUÍDO E VALIDADO]:**
   - Validado contra 38 conjuntos locais + 72 pares do Drive (`C1/P1/P2/L1/L2/S1/S2/D1/D2` dentro de `0.001`) + `04142026.26p` (140/140 efemérides G/R/E/C).
   - Validado no `demo5_b34k\rnx2rtkp.exe`: diferença de **0,000 mm** nas soluções fixas `Q=1` em RINEX 2.11 com altura automática de antena (`27/27` testes unitários passando).
4. **Passo 4 — Integração em Produção (`services/processamento/gnss_worker.py`) [PRÓXIMO PASSO]:**
   - Conectar `converter_gns_para_rinex()` em `gnss_worker.py` e ajustar o filtro `< 50 KB` para rejeitar por `vazio_apenas_header` (`672 B`) / `epocas == 0` (permitindo ocupações curtas válidas como `B030710.GNS` de ~24 KB), mantendo `HGO` apenas como fallback para receptores desconhecidos além do `HITV60`.
