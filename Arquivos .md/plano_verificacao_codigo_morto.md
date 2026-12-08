# Plano de verificação de código morto — GerenciGeo

Escopo: backend Python (`api.py`, `main.py`, `routes/`, `services/`, `utils/`, `database/`, `ui/`) e frontend TS (`frontend/src`). Princípio: **só reportar e remover com evidência dupla** (ferramenta + busca textual/runtime). Nada é apagado na fase de análise.

## Fase 0 — Preparação (sem alterar código)
1. Garantir árvore limpa nos escopos analisados (há `qualificacao.py` modificado e HTMLs de teste não rastreados: não tocar).
2. Instalar ferramentas **fora do repo** (venv próprio / `pipx`), sem alterar `requirements.txt`:
   - Python: `vulture`, `ruff` (regras F401, F841, F811, ARG), `coverage`.
   - Frontend: `knip` (exports/arquivos/dependências não usados) via `npx`, e `tsc --noUnusedLocals --noUnusedParameters` (sem emitir).
3. Definir **lista de exclusão** (não é código morto do app): `venv32/`, `node_modules/`, `dist/`, `demo5_b34k/`, `recursos/`, `backups/`, `uploads/`, `logs*/`, `__pycache__/`.
4. Definir **entry points** (raízes de alcance): `main.py`, `api.py`, `atualizar.py`, `buscador_rinex.py`, `converterrinex.py`, `iniciar.bat`/`atualizar.bat`, `frontend/index.html`, `principal.html`, `config_mapa.html`, `frontend/src/main.ts`, `vite.config.ts`, `frontend/scripts/*`, `tests/` e `frontend/tests/`.

## Fase 1 — Triagem por categoria (rápida, baixo risco)
| Categoria | Como detectar | Risco |
|---|---|---|
| Imports/variáveis não usados | `ruff --select F401,F841,F811` ; `tsc --noUnusedLocals` | Baixo |
| Arquivos órfãos Python | grafo de imports a partir dos entry points (script simples com `ast`) | Médio |
| Arquivos órfãos TS | `knip` (arquivos não alcançados de `main.ts`) | Médio |
| Funções/classes/métodos sem referência | `vulture --min-confidence 60` ; `knip` exports | Alto (falso positivo) |
| Rotas FastAPI/endpoints sem consumidor | listar `@router.*`/`@app.*` e cruzar com `fetch`/`api(` no frontend e em `tests/` | Alto |
| Dependências sem uso | `knip` (deps) ; cruzar `requirements.txt` com imports reais | Médio |
| Pastas soltas versionadas | `scratch/` (≈ scripts de debug/inspeção), `scripts/`, `Arquivos de teste/` | Baixo, mas decisão do usuário |
| CSS/classes não usadas | busca de seletores em `*.css` vs `*.ts`/`*.html` | Médio |
| Código comentado / `TODO` / flags desativadas | `grep` de blocos comentados, `if False`, `DEPRECATED` | Baixo |

## Fase 2 — Reduzir falsos positivos (obrigatório antes de qualquer remoção)
Candidatos do vulture/knip **não são mortos** se houver:
- Uso dinâmico: `getattr`, `importlib`, registro por string, `globals()`, decoradores (FastAPI, `@property`, handlers), `__all__`.
- Referência em HTML/templates/`.bat`/`.json`/`.md` (inclui `templates/`, `ui/`, `frontend/*.html`, `gemini.md`).
- Nome usado como atributo/handler de DOM, evento customizado, `data-*`, `customElements.define`.
- Consumo pelo kit `@thibezer/ui-components-kit` (callbacks passados ao componente por nome).
- Uso apenas em testes (marcar como "só testado": decidir se o teste também sai).
- Campo/coluna de banco lido só por SQL cru ou migração.
Verificação cruzada para cada candidato: `git grep -n "<nome>"` no repo inteiro (todas extensões) + `git log -S"<nome>" --oneline` (histórico de uso recente).

## Fase 3 — Confirmação dinâmica (para os candidatos de risco alto)
1. Rodar a suíte (`pytest` em `tests/` e `npm test` em `frontend`) com `coverage` ativo e subir o app (`iniciar.bat`) exercitando os fluxos principais (cartório, SIGEF, levantamento, mapa, importação ODS/CCIR).
2. Cruzar: não coberto **e** sem referência estática ⇒ "provável morto".
3. Opcional: instrumentar temporariamente log de chamada nas rotas candidatas e observar por alguns dias de uso real; sem acesso ⇒ rota segura para remover.

## Fase 4 — Classificação e relatório
Gerar `Arquivos .md/relatorio_codigo_morto.md` com tabela: `item | tipo | arquivo:linha | evidências | confiança (alta/média/baixa) | ação sugerida`.
- **Alta** (ferramenta + grep + sem cobertura): remover.
- **Média**: remover só após conferir com o usuário.
- **Baixa** (dinâmico/ambíguo): manter e anotar.
- Itens genéricos/reutilizáveis que estejam no app e duplicam o kit: sinalizar como "migrar/consumir do kit" (princípio do kit), não como "apagar".

## Fase 5 — Remoção segura (só após aprovação do relatório)
- Remoção em lotes pequenos e temáticos (um commit por lote: imports → helpers → arquivos → rotas → deps), na `main`, com `git add` dos arquivos específicos.
- Antes de cada commit: `tsc && vite build` + `pytest` + subir o app; só dar push se tudo passar.
- Respeitar o paralelismo: não tocar em arquivos alterados por outra tarefa (ex.: `qualificacao.py` hoje).

## Entregáveis
1. Relatório de candidatos classificados (Fase 4).
2. Lote 1 de remoções de alta confiança (imports, variáveis, arquivos órfãos).
3. Script/comando reproduzível (`scripts/` ou doc) para repetir a análise periodicamente.

## Decisões pendentes (do usuário)
- `scratch/` e `Arquivos de teste/`: apagar, mover para fora do repo ou ignorar via `.gitignore`?
- Aceita instalar `vulture`/`ruff`/`knip` como ferramentas de desenvolvimento (fora do `requirements.txt`)? **Recomendado**: sim, via `pipx`/`npx`, sem tocar no projeto.
- Remover código "só testado" junto com seus testes?
