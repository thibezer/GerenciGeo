---
name: cadastrar-matricula
description: "Extrai automaticamente todos os dados de matrículas imobiliárias rurais (cartório de registro de imóveis, livro, folha, área em alqueires/hectares, CCIR/INCRA, ITR/NIRF, proprietários vigentes, confrontantes e memorial descritivo) e documentos oficiais do SIGEF (Memorial Descritivo e Mapa/Planta SIGEF), cadastrando ou atualizando a matrícula e arquivando os PDFs no GerenciGeo via scripts/cadastrar_matricula_ia.py."
---

# Skill: `cadastrar-matricula` — Extração de Certidões de Registro & Lançamento de Propriedades

Esta skill orienta o agente a realizar a leitura visual minuciosa (OCR Multimodal) de certidões de matrícula de imóveis rurais (PDFs ou imagens escaneadas), extrair os dados registrais, titularidade vigente, áreas, confrontações e lançar/atualizar a propriedade e matrícula no **GerenciGeo**.

---

## 🎯 Quando Ativar Esta Skill
- Quando o usuário enviar uma certidão de matrícula (PDF, imagem ou print de livro de registro) e pedir para extrair os dados, cadastrar a matrícula ou lançar a propriedade.
- Quando o usuário disser *"lance essa matrícula"*, *"cadastre essa propriedade da certidão"*, *"extraia os dados desse registro de imóveis"* ou variações.

---

## 📋 Protocolo de Execução Passo a Passo

### 0. Pasta de Entrada (`Documentos_Entrada_IA`) & Conferência Anti-Repetição
Quando o usuário pedir para **"analisar as matrículas da pasta"**, **"analisar os arquivos da pasta"**, **"processar a pasta de entrada"** ou similar, liste primeiro os arquivos pendentes na pasta configurada em `MATRICULAS_INBOX_FOLDER` (`config.py`, padrão `Documentos_Entrada_IA`):
```powershell
python scripts/cadastrar_matricula_ia.py --listar-entrada
```
Esse comando também retorna `tipo_vinculo` (`apenas_cadastrar`, `proprietario`, `confrontante`), `tipo_documento` (`auto`, `matricula`, `memorial_sigef`, `mapa_sigef`, `car_ccir`) e `observacao` preenchidos pelo usuário na fila de triagem.
Sempre que receber um arquivo PDF de matrícula (da pasta de entrada ou enviado no chat), verifique também se ele já consta no histórico:
```powershell
python scripts/verificar_arquivo_ia.py --arquivo "<CAMINHO_DO_PDF>"
```
Se `ja_enviado: true`, avise imediatamente o usuário informando a data do envio anterior e a matrícula vinculada.

> 💡 **Dica de leitura (PDF digital vs. PDF com marca d'água)**:
> - Para PDFs com camada de texto (Memorial SIGEF, Mapa SIGEF, CAR, CCIR ou certidões eletrônicas), extraia primeiro o texto nativo para evitar erros em UUIDs, CNMs, CARs e coordenadas:
>   `python scripts/verificar_arquivo_ia.py --extrair-texto "<CAMINHO_DO_PDF>"`
> - Se a marca d'água do cartório dificultar a leitura visual das folhas escaneadas, gere uma versão limpa temporária antes da leitura:
>   `python scripts/verificar_arquivo_ia.py --limpar-pdf "<CAMINHO_DO_PDF>"`
>   (Ao rodar `cadastrar_matricula_ia.py --pdf ...` no passo 3, o sistema já guarda automaticamente **tanto o original quanto a versão sem marca d'água**.)

### 1. Leitura Completa de Todas as Folhas e Fichas
Inspecione visualmente o cabeçalho do imóvel e **toda a cadeia de atos registrais** (Registros `R.` e Averbações `Av.`):

1. **Dados Cartorários do Cabeçalho**:
   - `numero_matricula`: Número de registro da matrícula (ex.: `10.189`).
   - `cnm`: Código Nacional de Matrícula (ex.: `079947.2.0019940-98`).
   - `cri_comarca`: Comarca do Registro de Imóveis (ex.: `Umuarama`).
   - `cri_circunscricao`: Nome da serventia / cartório (ex.: `1º Ofício de Registro de Imóveis de Umuarama - PR`).
   - `cns_ri` e `oficio_ri`: CNS do cartório (6 primeiros dígitos do CNM, ex.: `079947`) e ofício (`1º Ofício`).
   - `livro_registro`: Livro de registro (geralmente `2` - Registro Geral).
   - `folha_registro`: Ficha e folha (ex.: `01 a 07`).
   - `data_abertura`: Data de abertura/registro primitivo da matrícula.
   - `data_emissao_certidao` e `tipo_certidao`: Data de emissão da certidão e tipo (`INTEIRO_TEOR`, `SIMPLES_CONSULTA`, `ONUS_REAIS`).

2. **Identificação e Dimensões do Imóvel**:
   - `denominacao`: **Apenas a identificação curta e direta do(s) lote(s) ou imóvel** (ex.: `Lotes nºs 8, 9 e 10`, `Lote nº 8-A`, `Lote nº 5/B-Remanescente`, `Lotes nºs 6 e 6-D`), **sem** incluir o texto explicativo de subdivisões anteriores, gleba, núcleo ou observações entre parênteses. Esse histórico detalhado deve permanecer apenas no memorial/descrição completa, não na `denominacao`.
   - `municipio_localizacao` e `uf_localizacao` (além de `municipio` / `uf`): Município e UF onde o imóvel está localizado (pode diferir da comarca do cartório).
   - `area_alqueires` e `tipo_alqueire`: Quantidade de alqueires e padrão (ex.: `40,00 alqueires paulistas`). O script também infere o fator pela UF quando `tipo_alqueire` não for informado (`PR/SP/MS/Sul = 2,42 ha`, `MG/GO/TO/MT/PA = 4,84 ha`, `BA = 9,68 ha`) e emite `aviso_area` se houver divergência superior a 1% com `area_ha`/`area_m2`.
   - `area_m2`: Metros quadrados descritos (ex.: `968.000,00 m²`).
   - `area_ha`: **Área vigente atual** em hectares. ⚠️ Se houver averbações (`Av.`) de **desmembramento, venda parcial ou retificação de área**, calcule e informe a **área remanescente vigente** no final da cadeia registral — não use cegamente a área original do cabeçalho!
   - `codigo_ccir`: Código INCRA / CCIR registrado no cabeçalho ou nas averbações (ex.: `718.092.046.140/12`).
   - `codigo_itr` / `nirf`: Código da Receita Federal (ITR / NIRF, ex.: `0.981.437-0` ou `6.035.093`).
   - `codigo_car`: Código do CAR (se constar averbado).
   - `reserva_legal_ha`: Área de Reserva Legal averbada na matrícula (em hectares), se houver.

3. **Memorial Descritivo e Confrontações Perimetrais**:
   - Transcreva fielmente a amarração perimetral descrita no imóvel no campo `georreferenciamento`.
   - Sempre que possível, extraia também `confrontantes_estruturados` (lista/JSON com lado/direção, confrontante, rumo e extensão em metros) para cruzamento de "colcha de retalhos" entre matrículas da mesma propriedade.

4. **Rastreamento da Cadeia Dominial (Proprietários Vigentes, Usufruto e Espólio)**:
   - ⚠️ **ATENÇÃO CRÍTICA**: Nunca utilize apenas os proprietários do cabeçalho da matrícula se houver vendas posteriores (`R.`) ou averbações de partilha!
   - Percorra todos os registros de compra e venda (`R.`) até o último ato para determinar quem são os **atuais titulares**:
     - Identifique nome, CPF, RG, estado civil e regime de bens dos adquirentes finais.
     - Verifique averbações de qualificação subjetiva (ex.: inclusão de RG/CPF do cônjuge).
     - Defina a proporção de participação (ex.: 50% para cada cônjuge ou 100% condomínio).
     - **Usufruto / Nua-propriedade / Espólio**: Se houver reserva de usufruto não cancelada ou inventário, informe `"tipo_direito": "USUFRUTUARIO"` (ou `"NU_PROPRIETARIO"` / `"INVENTARIANTE"`) no item de `proprietarios` para não distorcer a soma de 100% da propriedade.
     - **Proprietário não cadastrado**: Se a matrícula trouxer a qualificação civil completa (CPF, RG, estado civil, cônjuge) e o cliente ainda não existir no sistema, destaque no resumo ou pré-cadastre antes via `cadastrar_cliente_ia.py` quando autorizado no fluxo.

5. **Ônus e Gravames Ativos**:
   - Liste hipotecas, penhoras, cédulas rurais e verifique se há cancelamentos averbados (`Av. de Cancelamento`).
   - Grave os gravames não cancelados em `onus_ativos`.

---

### 2. Montagem do Payload Estruturado
Monte o JSON com os dados consolidados:
```json
{
  "numero_matricula": "10.189",
  "nome_propriedade": "Lotes nºs 161-A a 164-A - Gleba Atlântida",
  "denominacao": "Lotes nºs 161-A a 164-A",
  "municipio": "Iporã",
  "uf": "PR",
  "cri_comarca": "Iporã",
  "cri_circunscricao": "Serviço de Registro de Imóveis de Iporã - PR",
  "livro_registro": "2",
  "folha_registro": "1.1",
  "area_alqueires": 40.0,
  "tipo_alqueire": "paulista",
  "area_m2": 968000.0,
  "area_ha": 96.8,
  "codigo_ccir": "718.092.046.140-2",
  "codigo_itr": "0.981.437-0",
  "georreferenciamento": "Partindo do marco nº 01... até marco 02...",
  "proprietarios": [
    {
      "nome": "Francisco Antonio Cripa",
      "cpf": "18886442904",
      "percentual": 50.0
    },
    {
      "nome": "Zilda Aparecida Cripa",
      "cpf": "00914999923",
      "percentual": 50.0
    }
  ]
}
```

---

### 3. Execução da Automação no GerenciGeo
Execute o utilitário oficial passando o JSON (gravado temporariamente fora do repositório, ex.: `%TEMP%` ou `scratch/` da conversa, e removido após o uso) e os caminhos dos documentos (adicione `--remover-origem` quando o arquivo vier da pasta `Documentos_Entrada_IA`, para apagá-lo da pasta de entrada automaticamente após o arquivamento seguro; use `--dry-run` para simular matrículas complexas antes de gravar; use `--sobrescrever` somente quando o usuário pedir para substituir dados já cadastrados na matrícula):
```powershell
python scripts/cadastrar_matricula_ia.py --file '<CAMINHO_JSON_TEMP>' --pdf '<CAMINHO_DO_PDF>' --memorial-sigef '<CAMINHO_MEMORIAL_SIGEF>' --mapa-sigef '<CAMINHO_MAPA_SIGEF>' --remover-origem
```
> - Também é possível enviar apenas `--memorial-sigef` e/ou `--mapa-sigef` (sem `--pdf`) para anexar os documentos oficiais do SIGEF a uma matrícula já cadastrada (localizada por `numero_matricula`, `matricula_id` ou `georreferenciamento` / UUID da parcela SIGEF) e gravar `area_sigef_ha` e `georreferenciamento`.
> - Para documentos marcados como **`car_ccir`** (sem número de matrícula), informe `tipo_documento: "car_ccir"` e `codigo_car`/`codigo_ccir` — o script cria/atualiza a propriedade e arquiva o documento em `caminho_arquivo_car`/`caminho_arquivo_ccir`.
> - Quando o item da triagem tiver `tipo_vinculo: "confrontante"`, passe `--tipo-vinculo confrontante --levantamento-id <ID>` (ou deixe o script ler da fila de triagem) para vincular automaticamente o imóvel e proprietário como confrontante no levantamento.

O script executa de forma atômica:
1. Encontra ou cadastra a `propriedade`.
2. Cria ou atualiza a `matricula` com o memorial descritivo, `area_sigef_ha`, `georreferenciamento` (UUID SIGEF) e dados cartorários.
3. Associa automaticamente os proprietários já cadastrados no banco via tabela `propriedade_clientes`.
4. Copia e arquiva o PDF **original** da certidão na pasta oficial (`uploads/documentos_matriculas/{id}/`), gera automaticamente a versão **sem marca d'água** (`_Sem_Marca.pdf`), arquiva também o **Memorial SIGEF** (`_Memorial_SIGEF.pdf`) e o **Mapa SIGEF** (`_Mapa_SIGEF.pdf`) e registra todos em `arquivos_enviados_ia` para evitar envios repetidos.

### 3.1. Leitura de Memorial Descritivo Oficial (SIGEF) e Mapa/Planta Oficial (SIGEF)
Quando o usuário enviar um **Memorial Descritivo Oficial do SIGEF** ou um **Mapa / Planta Oficial do SIGEF**:
1. Extraia obrigatoriamente:
   - `georreferenciamento` (Código/UUID da Parcela SIGEF, ex.: `a5b4c3d2-...`)
   - `area_sigef_ha` (Área certificada no SIGEF com 4 casas decimais, em hectares)
   - `numero_matricula`, `cns_ri` / `cri_comarca`, `codigo_ccir`, `municipio`, `uf`, `denominacao`
   - `confrontantes_estruturados` (vértices `De -> Até`, azimute, distância e confrontante/CNS) quando for o Memorial SIGEF.
2. Envie o arquivo com `--memorial-sigef` e/ou `--mapa-sigef` para que fique armazenado e visível na aba **Matrículas** da propriedade.

---

### 4. Apresentação do Resumo ao Usuário
Retorne uma apresentação clara contendo:
- Tabela com os dados cartorários, área oficial e códigos INCRA/ITR (incluindo alertas de `aviso_area` ou itens em `campos_ignorados_por_conflito` preservados no banco).
- Rastreamento dos proprietários atuais vinculados à matrícula (destacando com destaque qualquer proprietário com status `CLIENTE_NAO_ENCONTRADO_SUGERIR_CADASTRO`).
- Memorial perimetral e confrontações identificadas no registro.
- Identificação dos IDs cadastrados no sistema (`propriedade_id`, `matricula_id`, `desenho_id`) e confirmação do PDF arquivado.
