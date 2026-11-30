# Guia Operacional para o Antigravity em Outro Computador (Setup & Atualização Contínua)

Este documento é a diretriz oficial para o agente **Antigravity (ou qualquer IA assistente)** configurar, instalar, sincronizar e atualizar o **GerenciGeo** em um segundo (ou novos) computador(es) da equipe.

---

## 1. Visão Geral da Arquitetura Distribuída

O GerenciGeo opera em arquitetura **Edge-First**:
- **Ambiente Local**: FastAPI + SQLite (`gerencigeo.db`) + PyWebView + Windows executando com alta performance gráfica e cálculos geodésicos offline.
- **Hub Nuvem (Hostinger)**: API centralizada com MySQL (`u941736878_gerencigeo`) protegida por autenticação (Bearer Token / BCrypt) que centraliza os dados e sincroniza alterações entre todas as máquinas autorizadas da equipe.

---

## 2. Instruções de Setup Inicial (Instalação em um Novo PC)

Quando o usuário solicitar: *"instale o sistema neste computador"* ou *"configure o GerenciGeo aqui"*:

### Passo 2.1: Obter o Código Fonte
```bash
git clone https://github.com/thibezer/GerenciGeo.git
cd GerenciGeo
```

### Passo 2.2: Instalar Dependências do Backend (Python)
Certifique-se de utilizar Python 3.12+ 64-bit no Windows:
```bash
pip install -r requirements.txt
```

### Passo 2.3: Compilar o Frontend
```bash
cd frontend
npm install
npm run build
cd ..
```

### Passo 2.4: Copiar Chave de Criptografia Compartilhada (app_secrets.shared)
Para que este novo computador consiga ler as senhas GOV.br dos clientes salvas em outros PCs:
1. Copie o arquivo `app_secrets.shared` do computador principal para a raiz do repositório neste computador (ou defina a variável de ambiente `GERENCIGEO_SECRET_KEY`).
2. *Nota:* Este arquivo é ignorado pelo Git por segurança (LGPD), logo deve ser transferido diretamente pelo usuário.

### Passo 2.5: Pasta Base de Projetos (Opcional se não usar D:\)
Por padrão o sistema utiliza `D:\Programação\Geo` (ou `D:\Desenvolvimento\Geo`). Se este computador possuir outra unidade (ex: apenas `C:\`), defina a variável de ambiente:
```bash
setx GERENCIGEO_EXPORT_FOLDER "C:\Geo"
```

### Passo 2.6: Primeira Carga de Dados da Nuvem
Como o arquivo `gerencigeo.db` é protegido pelo `.gitignore`, o banco local iniciará vazio com as tabelas criadas automaticamente. Para carregar todos os dados da empresa:

1. Inicie o sistema:
   ```bash
   python main.py
   ```
2. Na barra superior/Ribbon da Mesa de Trabalho, clique no botão **Nuvem** (ou acesse via API `POST /nuvem/login`).
3. Informe as credenciais da empresa:
   - **E-mail**: `admin@gerencigeo.com.br` (ou o e-mail cadastrado pelo Thiago)
   - **Senha**: `admin123` (ou a senha corporativa definida)
4. Clique em **"Sincronizar Tudo"** (ou **"Baixar da Nuvem"**):
   O motor [`services/gestores/nuvem_sync.py`](file:///d:/Programação/GerenciGeo/services/gestores/nuvem_sync.py) baixará todos os clientes, documentos, propriedades, matrículas, levantamentos, pontos, divisas, confrontantes e coproprietários para o `gerencigeo.db` local do novo computador!

---

## 3. Fluxo de Atualização Solicitado pelo Usuário

Sempre que o usuário solicitar no outro computador comandos como:
- *"Atualize o sistema"*
- *"Baixe as atualizações"*
- *"Baixe o sistema"*
- *"Sincronize os dados"*
- Ou executar `/atualizar-sistema`

Seguindo a **Regra Zero** do [`GEMINI.md`](file:///d:/Programação/GerenciGeo/GEMINI.md), o Antigravity deve executar **imediatamente e apenas** (sem investigar código nem rodar a suíte completa de testes):

```powershell
python atualizar.py
```

O script `atualizar.py` executa automaticamente:
1. `git pull origin main` (atualização do código-fonte)
2. Recompilação condicional do frontend (`npm run build`) + limpeza do cache do WebView2
3. Sincronização bidirecional (`sincronizar_tudo()`) do SQLite local com o Hub na Nuvem Hostinger

> **Manutenção manual / diagnóstico avançado (somente se `atualizar.py` falhar ou for solicitado explicitamente)**:
> - Forçar rebuild do frontend: `python atualizar.py --build`
> - Sincronizar via API com app aberto: `POST http://127.0.0.1:8000/nuvem/sincronizar`
> - Validar suíte isolada de testes: `python -m unittest discover -s tests -p "test_*.py"`

---

## 4. Endpoints e Credenciais da Nuvem Hostinger

- **Hub URL**: `https://darkgray-duck-674813.hostingersite.com/api.php`
- **Status da Conexão**: `GET /nuvem/status`
- **Login**: `POST /nuvem/login` com payload `{"email": "...", "password": "..."}`
- **Sincronizar Tudo**: `POST /nuvem/sincronizar`
- **Baixar Dados (Pull)**: `POST /nuvem/pull`
- **Enviar Dados (Push)**: `POST /nuvem/push`

---

## 5. Regras de Ouro de Segurança para o Antigravity
1. **Proteção do SQLite**: Nunca execute comandos destrutivos sem cláusula `WHERE` ou que apaguem `gerencigeo.db`.
2. **Tokens Seguros**: O arquivo de sessão local `nuvem_session.json` armazena o token do usuário logado e nunca deve ser commitado no repositório.
3. **Respostas em Português do Brasil**: Sempre se comunique com o usuário em PT-BR.
