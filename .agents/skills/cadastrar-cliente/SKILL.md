---
name: cadastrar-cliente
description: "Extrai automaticamente todos os dados cadastrais (PF/PJ) a partir de imagens, prints, PDFs ou textos de documentos (RG novo/CIN, RG verde clássico, CNH física ou digital, Certidão de Casamento/Nascimento, Cartão CNPJ/Contrato Social, Comprovante de Residência e prints de contato) e cadastra ou atualiza o cliente diretamente no GerenciGeo via scripts/cadastrar_cliente_ia.py."
---

# Skill: `cadastrar-cliente` — Extração de Documentos & Lançamento Automático

Esta skill orienta o agente a inspecionar visualmente imagens, prints, PDFs ou informações enviadas pelo usuário, realizar a extração estruturada de todos os dados cadastrais (OCR multimodal) e gravá-los diretamente no banco de dados do **GerenciGeo**.

---

## 🎯 Quando Ativar Esta Skill
- Quando o usuário enviar uma print, foto, PDF ou anexo de documento (RG, CIN, CNH, Certidão de Casamento/Nascimento, Cartão CNPJ, Contrato Social, Comprovante de Endereço, print de WhatsApp/ficha cadastral) e pedir para cadastrar, lançar ou atualizar dados do cliente.
- Quando o usuário disser *"cadastre esse cliente"*, *"lance os dados desse documento"*, *"atualize o cadastro com esse comprovante"*, *"pegue os dados da print e lance no programa"* ou variações.

---

## 📋 Protocolo de Execução Passo a Passo

### 0. Conferir se o(s) Arquivo(s) Já Foram Enviados (Anti-Repetição) e Extrair Texto de PDF
Sempre que receber arquivos do usuário no chat (imagens, prints ou PDFs), verifique primeiro se algum deles já foi processado antes:
```powershell
python scripts/verificar_arquivo_ia.py --arquivo "<caminho1>" --arquivo "<caminho2>"
```
Se `ja_enviado: true`, avise o usuário logo no início da resposta informando a data do envio anterior e a qual cliente o arquivo já foi vinculado (evitando trabalho repetido). Só reenvie/sobrescreva se ele confirmar.

Para **PDFs digitais** (comprovantes, contratos sociais, certidões digitais, CAF/DAP), extraia o texto nativo antes da conferência visual para evitar erros em números longos (CPF, CNPJ, matrícula de 32 dígitos, CEP):
```powershell
python scripts/verificar_arquivo_ia.py --extrair-texto "<caminho_do_pdf>"
```
Se `tem_texto_nativo: true`, use o texto extraído como base principal e a visão multimodal para conferência de layout/assinaturas; se `false`, faça leitura visual direta.

### 1. Inspecionar e Reconhecer o(s) Documento(s)
Identifique visualmente o(s) modelo(s) enviado(s). Se houver múltiplos arquivos do mesmo cliente (ex.: frente e verso do RG, ou RG + Comprovante + Certidão de Casamento), **consolide todos os campos em um único payload JSON** e anexe todas as imagens juntas.

1. **RG Tradicional (Verde) ou Nova CIN (Carteira de Identidade Nacional / QR Code)**:
   - `tipo_documento`: `"RG"` (ou `"CIN"` se for a nova identidade nacional).
   - `nome_completo`: Nome completo sem abreviações.
   - `cpf_cnpj`: 11 dígitos do CPF (na CIN, o número principal da carteira já é o CPF).
   - `rg_ie`: Número do Registro Geral (se RG tradicional) ou CPF (na CIN, apenas se não houver RG estadual distinto).
   - `rg_orgao`: Órgão expedidor (ex: `SSP`, `SESP`, `PC`, `IIEP`, `DETRAN`).
   - `rg_uf`: Sigla do estado emissor (ex: `PR`, `MS`, `SP`, `SC`).
   - `data_nascimento_fundacao`: Data de nascimento no formato `AAAA-MM-DD`.
   - `naturalidade`: Cidade e UF de nascimento (ex: `Campo Mourão - PR`).
   - `nacionalidade`: Ex: `Brasileira`.
   - `sexo`: `"M"` ou `"F"` (extraia apenas se estiver explícito ou inequivocamente identificável).
   - `filiacao_mae` e `filiacao_pai`: Nomes dos genitores.

2. **CNH (Carteira Nacional de Habilitação — Física ou Digital / e-CNH)**:
   - `tipo_documento`: `"CNH"`.
   - `nome_completo` e `cpf_cnpj`.
   - `cnh_numero`: Número de registro da CNH (11 dígitos).
   - `cnh_categoria`: Ex: `B`, `AB`, `C`, `AD`, `AE`.
   - `cnh_validade`: Data de validade (`AAAA-MM-DD`).
   - `cnh_orgao_uf`: Órgão e UF (ex: `DETRAN/PR`).
   - `rg_ie`, `rg_orgao`, `rg_uf` (quando constarem no campo Doc. Identidade).
   - `data_nascimento_fundacao`, `filiacao_mae`, `filiacao_pai`.

3. **Certidão de Casamento / Nascimento / União Estável**:
   - `tipo_documento`: `"CERTIDAO_CASAMENTO"`.
   - **Titular principal**: `nome_completo`, `cpf_cnpj`, `rg_ie`, `rg_orgao`, `rg_uf`, `sexo`, `nacionalidade`, `profissao`, `naturalidade`, `data_nascimento_fundacao`.
   - **Qualificação do casamento**:
     - `estado_civil`: `"Casado(a)"` ou `"União Estável"`.
     - `regime_bens`: `"Comunhão Parcial de Bens"`, `"Comunhão Universal de Bens"`, `"Separação Total de Bens"`, etc.
     - `data_casamento`: `AAAA-MM-DD`.
     - `certidao_casamento_matricula`: Matrícula com 32 dígitos (se presente).
     - `cartorio_casamento`, `livro_casamento`, `folha_casamento`, `termo_casamento`.
   - **Dados completos do cônjuge**:
     - `nome_conjuge`, `cpf_conjuge`, `rg_conjuge`, `rg_orgao_conjuge`, `rg_uf_conjuge`.
     - `genero_conjuge` (`"M"` ou `"F"`), `nacionalidade_conjuge`, `profissao_conjuge`.
   - **Regra para Casal (`--cadastrar-conjuge`)**: Se o documento contiver os dados de ambos os cônjuges (incluindo ambos os CPFs) e o usuário pedir para cadastrar o casal ou ambos forem proprietários de matrícula, passe `--cadastrar-conjuge` na chamada do script (ou `"cadastrar_conjuge": true` no JSON) para cadastrar/enriquecer automaticamente o cônjuge espelhando os dados civis e de endereço.

4. **Pessoa Jurídica (Cartão CNPJ / Contrato Social / Ficha QSA)**:
   - `tipo_pessoa`: `"PJ"`.
   - `tipo_documento`: `"CARTAO_CNPJ"`.
   - `cpf_cnpj`: 14 dígitos do CNPJ.
   - `razao_social` e `nome_completo` (usar a Razão Social como `nome_completo`).
   - `nome_fantasia`.
   - `inscricao_estadual`, `inscricao_municipal`.
   - `data_nascimento_fundacao`: Data de abertura da empresa (`AAAA-MM-DD`).
   - `representante_legal_cpf`: CPF do sócio-administrador principal (vincula `representante_legal_id` automaticamente caso já esteja cadastrado).
   - `representantes_legais`: Lista de objetos `[{"nome": "...", "cpf": "...", "cargo": "Sócio-Administrador"}]` quando houver múltiplos representantes no Contrato Social/QSA (arquivada em metadados da PJ; cadastre também os sócios que precisarem assinar anuências/documentos).
   - `endereco_completo`, `numero_endereco`, `bairro`, `cidade`, `estado`, `cep`.
   - `email`, `telefone`.

5. **Comprovante de Residência**:
   - `tipo_documento`: `"COMPROVANTE_RESIDENCIA"`.
   - `nome_completo` e `cpf_cnpj` (se constarem no comprovante; se não houver CPF, o script tenta localizar o cliente pelo nome exato).
   - `endereco_completo`: Logradouro, Avenida, Linha Rural ou Fazenda.
   - `numero_endereco`: Número (ou `endereco_sem_numero: true` se `S/N` ou rural sem número).
   - `bairro`: Bairro, Distrito ou Localidade Rural.
   - `cidade`: Município.
   - `estado`: UF (ex: `PR`).
   - `cep`: 8 dígitos.

6. **Print de Contato / WhatsApp / Ficha Cadastral / CAF / DAP**:
   - `telefone`, `email`, `profissao`, `estado_civil`, `endereco_completo` e quaisquer outros dados informados na conversa ou no CAF/DAP (como produtor rural).

7. **Procuração / Certidão de Óbito / Inventário**:
   - **Procuração**: Cadastre/enriqueça o **Outorgante** (titular) e, se solicitado ou necessário para assinatura, o **Procurador** como cliente separado, informando no resumo os poderes/validade.
   - **Óbito / Formal de Partilha**: Destaque no resumo que o titular é falecido (**Espólio**) e extraia os dados do **Inventariante** para cadastro/contato.

---

### 2. Regras de Qualidade na Montagem do Payload JSON
- **Omita campos não encontrados**: Não envie chaves com `null` ou `""` no JSON — envie **apenas** os campos efetivamente lidos no documento.
- **Nunca invente ou deduza dados ilegíveis**: Se um número, CPF ou letra estiver borrado/cortado, omita o campo e avise o usuário no resumo final.
- **Padronize datas**: Use `AAAA-MM-DD` (o script também converte `DD/MM/AAAA` e datas por extenso como `"15 de março de 1985"`).

Exemplo de payload limpo (somente campos extraídos):
```json
{
  "tipo_documento": "RG",
  "nome_completo": "Nome Completo Extraído",
  "cpf_cnpj": "12345678900",
  "rg_ie": "12.345.678-9",
  "rg_orgao": "SSP",
  "rg_uf": "PR",
  "data_nascimento_fundacao": "1985-12-25",
  "naturalidade": "Maringá - PR",
  "sexo": "M",
  "filiacao_mae": "Nome da Mãe",
  "filiacao_pai": "Nome do Pai"
}
```

---

### 3. Gravação Automática no GerenciGeo
Execute o utilitário oficial de persistência (prefira `--file` apontando para arquivo temporário fora do repositório — ex.: em `%TEMP%` ou `scratch/` da conversa — ou envio via `stdin`, removendo o temporário após o uso; evite `--json '...'` no PowerShell quando houver apóstrofos ou textos extensos):
```powershell
python scripts/cadastrar_cliente_ia.py --file '<CAMINHO_JSON_TEMP>'
```

**Anexo de arquivos (imagens ou PDFs)**:
- Passe `--image "<caminho>"` para que o GerenciGeo arquive a cópia em `uploads/documentos_clientes/{id}/` e registre em `cliente_documentos`.
- Para **múltiplos arquivos** (ex.: frente e verso do documento, ou vários documentos do mesmo cliente), repita `--image`. Quando o lote misturar tipos diferentes de documento (ex.: RG + Comprovante de Residência), informe o tipo via prefixo `TIPO:<caminho>`:
  ```powershell
  python scripts/cadastrar_cliente_ia.py --file '<CAMINHO_JSON_TEMP>' --image "RG:frente.jpg" --image "COMPROVANTE_RESIDENCIA:luz.pdf"
  ```

**Regras de Enriquecimento, Simulação e Sobrescrita**:
- **Cliente Novo**: Cadastra atomicamente a pessoa e o registro de cliente (textos 100% em CAIXA ALTA vindos de OCR são convertidos automaticamente para *Title Case* preservando preposições e siglas como `LTDA`/`PR`).
- **Cliente Existente (Padrão — Enriquecimento Seguro)**: Localiza por CPF/CNPJ (ou por nome exato único quando o documento não tiver CPF). Preenche **apenas os campos que estavam vazios/nulos** e faz merge de metadados, **sem sobrescrever** dados pré-existentes válidos.
- **Prevenção de Duplicidade & Histórico Anti-Repetição**: Anexos idênticos (mesmo conteúdo/SHA-256) não são duplicados na pasta do cliente e ficam automaticamente registrados na tabela `arquivos_enviados_ia` (acessível também pelo botão **Arquivos enviados** na tela de Clientes e Propriedades).
- **Correção/Substituição Explícita (`--sobrescrever`)**: Use `--sobrescrever` **somente** quando o usuário pedir explicitamente para atualizar/substituir um dado já cadastrado (ex.: *"atualize o endereço dele para esse novo"*). Se o retorno trouxer `campos_ignorados_por_conflito` não vazio, **liste os conflitos** ao usuário e pergunte objetivamente se deseja sobrescrever com `--sobrescrever`.
- **Pré-visualização (`--dry-run`)**: Use `--dry-run` quando o documento estiver duvidoso/borrado e você quiser conferir o payload normalizado antes de gravar no banco.
- **Orquestração de Lotes Mistos (Cliente + Matrícula)**: Quando o usuário enviar documentos pessoais junto com matrícula/SIGEF no mesmo lote, processe **primeiro** `cadastrar_cliente_ia.py` (para que os CPFs já estejam no banco) e **depois** `cadastrar_matricula_ia.py` (skill `cadastrar-matricula`), vinculando os proprietários automaticamente.

---

### 4. Apresentação do Resumo ao Usuário
Apresente uma resposta objetiva em Português do Brasil contendo:
1. Status da operação (`✅ Cliente Cadastrado com Sucesso` ou `🔄 Cadastro Atualizado/Enriquecido`).
2. Tabela com os dados extraídos e gravados no banco (e indicação clara dos itens em `campos_ignorados_por_conflito`, caso o documento traga valores divergentes dos já preservados no cadastro).
3. Confirmação do(s) documento(s) anexado(s), tipo detectado e ID do cliente no sistema.
4. Avisos/Pendências técnicas (ex.: falta de dados do cônjuge para INCRA/SIGEF ou algum campo ilegível no documento que precise de confirmação manual).
