# Manifesto de Georreferenciamento Avançado — Motor de Vértices Virtuais (PA1 + PA2)

Este documento estabelece a fundamentação matemática analítica, propagação estocástica de incertezas e a arquitetura técnica do **Motor de Vértices Virtuais (Tipo 'V')** do ecossistema GerenciGeo, em conformidade estrita com a Norma Técnica para Georreferenciamento de Imóveis Rurais do INCRA/SIGEF (3ª Edição).

---

## 1. Fundamentação e Métodos de Posicionamento

Na rotina cadastral rural do SIGEF, vértices do tipo **V** (Vértices Virtuais) são definidos de forma analítica e indireta a partir de apoios físicos ocupados (Marcos 'M' ou Pontos 'P'). O motor do GerenciGeo implementa o cálculo conjugado:

- **PA1 (Paralela / Faixa de Domínio)**: Translação vetorial normalizada (offset ortogonal) do eixo de rodovias, ferrovias ou servidões administrativas.
- **PA2 (Interseção de Alinhamentos)**: Resolução determinística da interseção de retas bidimensionais, fixando o vértice $V$ no cruzamento da paralela da faixa de domínio com a divisa confrontante materializada ou no cruzamento de dois alinhamentos arbitrários.

---

## 2. Formulação Analítica

### 2.1 PA1: Offset Vetorial do Eixo
Dado o vetor de avanço do eixo $E_1(E_{E1}, N_{E1}) \to E_2(E_{E2}, N_{E2})$ com comprimento $L = \sqrt{\Delta E^2 + \Delta N^2}$:
- Normal unitária à direita ($s = +1$): $\hat{n} = \begin{bmatrix} \frac{\Delta N}{L} \\ -\frac{\Delta E}{L} \end{bmatrix}$
- Normal unitária à esquerda ($s = -1$): $\hat{n} = \begin{bmatrix} -\frac{\Delta N}{L} \\ \frac{\Delta E}{L} \end{bmatrix}$
- Pontos deslocados: $E'_i = E_i + s \cdot d \cdot \hat{n}$

### 2.2 PA2: Interseção Determinística de Retas 2D
Dadas as retas $(P_1 \to P_2)$ e $(P_3 \to P_4)$:
$$D = (x_1 - x_2)(y_3 - y_4) - (y_1 - y_2)(x_3 - x_4)$$
$$K_1 = x_1 y_2 - y_1 x_2, \quad K_2 = x_3 y_4 - y_3 x_4$$
$$E_V = \frac{K_1(x_3 - x_4) - (x_1 - x_2)K_2}{D}, \quad N_V = \frac{K_1(y_3 - y_4) - (y_1 - y_2)K_2}{D}$$

**Salvaguardas Numéricas**:
1. Rejeição de retas paralelas ou coincidentes se $|D| < 10^{-7}$.
2. Rejeição de ângulos muito oblíquos $\theta = \arcsin\left(\frac{|D|}{L_1 L_2}\right) < 1^\circ$ para evitar singularidades estocásticas.

### 2.3 Interpolação Altimétrica Topográfica
A altitude elipsoidal $h_V$ é interpolada parametrizada ao longo do vetor da divisa materializada ($D_1 \to D_2$):
$$t = \frac{(E_V - E_{D1})\Delta E_D + (N_V - N_{D1})\Delta N_D}{\Delta E_D^2 + \Delta N_D^2}$$
$$h_V = h_{D1} + t \cdot (h_{D2} - h_{D1})$$

---

## 3. Lei de Propagação de Variâncias (LPV)

O preenchimento dos desvios-padrão $\sigma_E, \sigma_N, \sigma_h$ exigidos pelo SIGEF decorre da matriz de covariâncias de entrada $\Sigma_X$ ($8 \times 8$) dos 4 vértices de apoio:
$$\Sigma_X = \operatorname{diag}\left(\sigma_{E_{E1}}^2, \sigma_{N_{E1}}^2, \sigma_{E_{E2}}^2, \sigma_{N_{E2}}^2, \sigma_{E_{D1}}^2, \sigma_{N_{D1}}^2, \sigma_{E_{D2}}^2, \sigma_{N_{D2}}^2\right)$$

A matriz Jacobiana $J$ ($2 \times 8$) é calculada numericamente por diferenças centrais ($h = 10^{-5}$):
$$J_{j, i} = \frac{f_j(X_0 + h \cdot e_i) - f_j(X_0 - h \cdot e_i)}{2h}$$

Propagação de covariâncias no plano:
$$\Sigma_Y = J \cdot \Sigma_X \cdot J^T = \begin{bmatrix} \sigma_{E_V}^2 & \sigma_{E_V N_V} \\ \sigma_{N_V E_V} & \sigma_{N_V}^2 \end{bmatrix}$$
$$\sigma_P = \sqrt{\sigma_{E_V}^2 + \sigma_{N_V}^2} \le 0,50\,\text{m (Tolerância Limite Artificial INCRA)}$$

---

## 4. Endpoints da API FastAPI

### 4.1 Cálculo do Combo PA1+PA2
- **Rota**: `POST /levantamentos/{id}/matriculas/{matricula_id}/vertices-virtuais/calcular-combo-pa1-pa2`
- **Payload**:
```json
{
  "eixo_inicio_id": 101,
  "eixo_fim_id": 102,
  "divisa_inicio_id": 201,
  "divisa_fim_id": 202,
  "largura_faixa": 20.0,
  "lado": "DIREITA",
  "nome_vertice": "V01"
}
```

### 4.2 Cálculo PA2 Puro
- **Rota**: `POST /levantamentos/{id}/matriculas/{matricula_id}/vertices-virtuais/calcular-pa2-puro`
- **Payload**:
```json
{
  "alinhamento1_inicio_id": 101,
  "alinhamento1_fim_id": 102,
  "alinhamento2_inicio_id": 201,
  "alinhamento2_fim_id": 202,
  "nome_vertice": "V01"
}
```

### 4.3 Deslocamento Paralelo em Cadeia (Offset Multi-Vértice / AutoCAD)
- **Rota de Cálculo**: `POST /levantamentos/{id}/matriculas/{matricula_id}/vertices-virtuais/calcular-offset-lote`
- **Payload**:
```json
{
  "ponto_ids": [101, 102, 103],
  "distancia": 15.0,
  "lado": "DIREITA",
  "prefixo_nome": "V",
  "indice_inicial": 1
}
```
> [!NOTE]
> O endpoint consulta os vértices existentes da matrícula (`SELECT nome_vertice FROM pontos WHERE levantamento_id = ? AND matricula_id = ?`) e calcula dinamicamente o próximo índice numérico livre para o prefixo (ex: se já existem `V-01` a `V-04`, os novos vértices calculados iniciam a partir de `V-05`).
- **Resposta**: além de `este`/`norte`, devolve `lat`/`lon` (SIRGAS 2000) de cada vértice e `fuso_utm` único dos pontos de apoio. O front reenvia lat/lon e esse fuso ao confirmar, sem reprojetar com outro fuso.
- **Rota de Confirmação em Lote**: `POST /levantamentos/{id}/matriculas/{matricula_id}/vertices-virtuais/confirmar-lote`
- Insere atomicamente a cadeia de vértices virtuais com `tipo_ponto = 'V'`, `status_ponto = 'CORRIGIDO'`, `camada_ciclo_vida = 'PERIMETRO'`, conversão automática para SIRGAS 2000 Geográficas (EPSG:4674), sequência em `ordem_caminhamento` e histórico de campo.
- Possui salvaguarda atômica com desambiguação automática via `MotorVerticesVirtuais.gerar_nomes_unicos` para impedir qualquer violação da restrição de integridade `UNIQUE(levantamento_id, matricula_id, nome_vertice, tipo_ponto)`.

### 4.4 Confirmação e Inserção Atômica Individual
- **Rota**: `POST /levantamentos/{id}/matriculas/{matricula_id}/vertices-virtuais/confirmar`
- Insere atômico em `pontos` com `tipo_ponto = 'V'`, `status_ponto = 'CORRIGIDO'`, `camada_ciclo_vida = 'PERIMETRO'`, conversão automática para SIRGAS 2000 Geográficas (EPSG:4674) e registro no histórico físico de campo.

### 4.4 Regras do Manual SIGEF aplicadas ao offset (revisão de 15/12/2026)
Base: Manual Técnico para o Georreferenciamento de Imóveis Rurais, 2ª ed. (pasta `Manuais Sigef/`). Plano e raciocínio completos em `PLANO_REVISAO_OFFSET_SIGEF.md`.

| Item do manual | Regra | Como o sistema cumpre |
|---|---|---|
| 2.4.2.3 / Tab. 2 | Vértice posicionado de forma indireta é tipo `V` | `tipo_ponto = 'V'` |
| 3.3.1 / Tab. 7 | `PA1` = Paralela, `PA2` = Interseção de Retas; um código por vértice | Offset grava `PA1` em todos os vértices (inclusive cantos); combo faixa+divisa e PA2 puro gravam `PA2`. O composto `PA1+PA2` não existe no SIGEF e é convertido para `PA2` na inserção |
| 3.3 | Todo vértice por geometria analítica tem altitude; sem ela, média dos vértices de referência | Offset herda a altitude do ponto de apoio; ponto sem altitude recebe a média dos apoios (0 só se nenhum tiver). Prévia do kit usa a altitude de cada vértice |
| 3.8.1 b | SGL com origem na média geocêntrica dos vértices de referência | `_preparar_sgl` (servidor) e `criarPlanoSgl` (kit), com `canvas.altitudeOffset` = altitude média dos apoios |
| SIGEF (entrada UTM) | Fuso único da parcela; fora dele, coordenadas geodésicas | `validar_escopo_pontos_apoio` rejeita fusos mistos; grava-se lat/lon e o fuso devolvido pelo servidor |

**Decisões e pendências**
- **Altitude por vértice no kit:** o canvas ganhou `referenciasAltitudeOffset` (`[lat, lon, altitude]` por vértice de referência). O SGL da prévia usa a altitude de cada vértice, como o servidor. Em kit anterior a essa alteração a propriedade é ignorada e vale só a altitude média (`altitudeOffset`). **Alteração no kit ainda sem commit/publicação; o app precisa atualizar a versão do kit depois.**
- **Sem pontos de apoio:** o offset a partir de uma feição qualquer do mapa é recusado (a feição criada é removida). O Manual SIGEF 3.3 exige que o vértice por geometria analítica parta de vértices posicionados diretamente; sem eles não há incerteza nem altitude confiáveis.
- **Vértices antigos:** os já gravados com `PA1+PA2` foram mantidos como estão (decisão do operador, a coordenada não muda). Só os novos saem com `PA1`/`PA2`. Antes de exportar para o SIGEF, conferir se há vértices com `PA1+PA2`: o código não existe na Tabela 7 do manual.
- **Perímetro fechado:** quando não há seleção, o offset usa todos os vértices da matrícula como uma linha aberta; o canto onde o último vértice volta ao primeiro não é calculado.

---

## 5. Interface com Usuário na Mesa de Trabalho (Dupla Abordagem)

O operador conta com duas modalidades complementares para gerar vértices virtuais:

1. **Forma 1: Assistente / Modal Guiado (`modal_vertice_virtual.ts`)**:
   - Acionado pelo botão **"Vértice Virtual"** no Ribbon (grupos *Edição* e *Topografia*), botão **"Virtual"** na floating toolbar do mapa ou na barra de ações em lote (`btn-batch-offset-v`).
   - Fornece abas para *Deslocamento em Cadeia (Offset)* e *Faixa Conjugada (PA1 + PA2)* com presets rápidos de distância (5m a 30m), alternância de lado (Direita/Esquerda), customização de prefixo e tabela completa de auditoria das incertezas antes da gravação.
   - Projeta live preview no mapa Leaflet.

2. **Forma 2: Ferramenta Interativa Direta no Mapa (`geodesica/offset_kit.ts` + `<ui-canvas-cad>`)**:
   - Acionada pelo botão **"Offset CAD"** na Ribbon, botão **"Offset"** na floating toolbar do mapa ou pelo atalho de teclado `O` (estilo AutoCAD), utilizando a ferramenta nativa do `@thibezer/ui-components-kit` no modo **Elipsoide (SGL GRS80 oficial INCRA/SIGEF)**.
   - Suporta seleção prévia de vértices ou escolha direta no mapa, modos *Distância* e *Através*, prévia em tempo real e gravação atômica dos vértices virtuais no servidor com propagação de incerteza LPV no mesmo padrão SGL SIGEF.

---

## 6. Integração com AutoCAD / TopoCAD2000 (AutoLISP)

Macro disponível para o Clipboard Estruturado:
```lisp
(defun c:INSVERTICEV ( / pE pN pZ pt nome)
  (setq nome "%NOME_VERTICE%")
  (setq pE %ESTE%)
  (setq pN %NORTE%)
  (setq pZ %ALTITUDE%)
  (setq pt (list pE pN pZ))
  (if (not (tblsearch "LAYER" "GEO_VERTICE_VIRTUAL"))
    (command "-LAYER" "M" "GEO_VERTICE_VIRTUAL" "C" "1" "" "")
  )
  (setvar "CLAYER" "GEO_VERTICE_VIRTUAL")
  (command "POINT" pt)
  (command "-TEXT" "J" "BL" (list (+ pE 0.5) (+ pN 0.5) pZ) 1.5 0.0 (strcat nome " (V)"))
  (princ)
)
```


---

## 7. Divisão e Desmembramento de Lotes por Offset Paralelo à Reta de Referência

Módulo analítico de alta precisão para partição e desmembramento automático de matrículas baseado em metas de área (Áreas Iguais 50/50 ou Área Alvo em hectares/m²), mantendo a divisa projetada estritamente paralela à divisa de referência escolhida pelo operador.

### 7.1 Rotas de API
- **Simulação / Preview**: POST /levantamentos/{id}/matriculas/{matricula_id}/divisao-offset/simular
  - Calcula a distância ótima, os vértices de corte e os polígonos dos dois lotes sem alterar o banco.
- **Efetivação (transação única, tudo ou nada)**: POST /levantamentos/{id}/matriculas/{matricula_id}/divisao-offset/executar
- Modos: `AREAS_IGUAIS`, `AREA_DEFINIDA` e `SEPARAR_MATRICULAS` (campo opcional `matricula_base_id`).

**Cenário 1 – uma matrícula vira duas (AREAS_IGUAIS / AREA_DEFINIDA):**
1. A matrícula de origem fica com o lote da base (Gleba A); o número oficial é preservado (só muda se `nome_gleba_a` for informado) e a área é atualizada.
2. Cria a Gleba B com desenho PRÓPRIO (`desenho_id` exclusivo na tabela `desenhos`, `matricula_origem_desenho_id` = NULL) e copia CCIR, ITR, comarca, circunscrição, livro, folha e georreferenciamento.
3. Insere os vértices de corte (Tipo V). Se o corte cai a menos de 2 cm de um vértice existente, ele é reutilizado (clonado na outra gleba) em vez de criar V duplicado.
4. Refaz os segmentos de ambas as glebas herdando confrontante, tipo de limite, método e anuência das divisas antigas. A nova divisa de corte nasce sem confrontante (preencher manualmente).

**Cenário 2 – perímetro unificado com 2 matrículas (SEPARAR_MATRICULAS):**
- Aplica-se quando duas matrículas compartilham o mesmo desenho (`desenhos` / `desenho_id` em comum, com retrocompatibilidade legada para `matricula_origem_desenho_id`). O corte usa a **área registrada** (`area_ha`) da matrícula escolhida como base; a outra recebe o restante.
- Cada matrícula passa a ter seu próprio registro em `desenhos` (perímetro próprio), o vínculo compartilhado é separado e número e área registrada permanecem intactos. Divergência > 1% entre a soma das áreas registradas e a área do polígono gera aviso.
- Perímetros unificados com 3+ matrículas não são suportados (mensagem de erro). Em modo simples, uma matrícula unificada é rejeitada.

---

## 8. Entidade `desenhos` e Vinculação Simétrica de Matrículas (Alternativa B)

A geometria perimetral (`pontos`, `segmentos` e `banco_pontos`) é associada à entidade de primeira classe `desenhos`, e todas as matrículas vinculadas a um mesmo perímetro apontam simetricamente para o mesmo `desenho_id` (sem hierarquia assimétrica de "matrícula mãe/filha"):
- **Tabelas e Colunas**: `desenhos (id, propriedade_id, nome, updated_at)` e coluna `desenho_id` em `matriculas`, `pontos`, `segmentos` e `banco_pontos` (mantendo `matricula_origem_desenho_id` apenas em estado legado/nulo para retrocompatibilidade).
- **Migração & Triggers**: `migrar_entidade_desenhos(conn)` agrupa automaticamente vínculos anteriores e cria `desenhos` individuais para matrículas avulsas; triggers SQL (`trg_*_auto_desenho`) preenchem `desenho_id` automaticamente em inserções legadas.
- **Endpoints REST (`/desenhos/*` e `/matriculas/*`)**:
  - `GET /propriedades/{id}/desenhos` e `GET /levantamentos/{id}/desenhos`: lista desenhos com contagem de pontos, segmentos, banco de pontos e matrículas vinculadas.
  - `POST /desenhos/vincular`: vincula N matrículas da mesma propriedade a um desenho comum (`desenho_id` ou nome customizado), protegendo geometria existente independentemente da ordem dos IDs e retornando `409 Conflict` (`conflito_desenhos`) quando 2+ desenhos possuem dados para escolha explícita (`acao_conflito`).
  - `PUT /desenhos/{id}`: renomeia um desenho.
  - `POST /matriculas/{id}/desvincular-desenho`: move a matrícula para um desenho próprio (opcionalmente clonando vértices e segmentos com `copiar_geometria=true`).
  - `DELETE /matriculas/{id}`: transfere referências legadas de `matricula_id` antes da remoção quando há outras matrículas no mesmo `desenho_id`, preservando intacta a geometria compartilhada.

**Desfazer:** cada divisão grava, na mesma transação, um retrato do estado anterior (tabela `divisao_lotes_snapshots`).
- `GET /levantamentos/{id}/divisao-offset/ultima` informa a última divisão não desfeita e se ainda pode ser revertida.
- `POST /levantamentos/{id}/divisao-offset/{snapshot_id}/desfazer` restaura matrículas, ordem dos vértices e segmentos (com os mesmos ids) e remove a matrícula e os vértices criados.
- Só é permitido enquanto nada mudou nas matrículas envolvidas (verificação por hash) e na ordem inversa (da mais recente para a mais antiga). Na Mesa: botão "Desfazer" no painel ou Ctrl+Z com a ferramenta aberta.

### 7.2 Motor Matemático
- Implementado em services/processamento/divisao_lotes.py utilizando **Shapely 2.x** com busca binária de convergência de área (tolerância $< 0.0001\text{ m}^2$).
- Validação automática de concavidade (rejeição de cortes múltiplos descontínuos) e tolerância de snap (\text{ cm}$) para prevenir micro-arestas coincidentes.
