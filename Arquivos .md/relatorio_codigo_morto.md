# Relatório de código morto — GerenciGeo (Fase 1, somente análise)

Gerado em 2026-11-27 com `ruff` (F401/F841/F811), `vulture` (60/80%), `knip`, `tsc --noUnusedLocals --noUnusedParameters` e cruzamento próprio (`git grep` em todo o repo). **Nada foi removido.**
Confiança: **Alta** = ferramenta + zero referência no repo; **Média** = precisa de checagem manual/runtime; **Baixa** = provável falso positivo, manter.

## 1. Alta confiança (candidatos ao Lote 1 de remoção)

### 1.1 Frontend: arquivos órfãos (nenhum importador, nem dinâmico)
| Arquivo | Evidência |
|---|---|
| `frontend/src/ui/fluent_ribbon_manager.ts` | knip + `git grep` sem nenhuma referência |
| `frontend/src/views/mesa_trabalho/preview_divisa.ts` | knip; só é citado pelo par abaixo |
| `frontend/src/views/mesa_trabalho/preview_divisa_mapa.ts` | só importado por `preview_divisa.ts` (cluster morto inteiro) |

Obs.: a rota backend `get_preview_divisa_confrontante` (documentos.py:574) deve ser conferida junto, pois o consumidor desse preview pode ser este cluster.

### 1.2 Backend: módulos sem nenhum importador
| Arquivo | Evidência |
|---|---|
| `services/gestores/pessoa_confrontante.py` | zero referências no repo (nem `import`, nem docs); última alteração 17/10/2026 |
| `services/parsers/vizinho_parser.py` | zero referências no repo |
| `services/parsers/mem_editor.py` (`MemEditorEngine`) | classe sem nenhum uso |
| `services/parsers/result_parser.py` (`ResultParser`) | classe sem nenhum uso |
| `services/processamento/ppp_processor.py` (`LotePPPManager`) | classe sem nenhum uso |
| `database/repository.py` (`ProfissionalRepo`, `MunicipioRepo` e métodos) | nenhuma referência fora do arquivo |

### 1.3 Backend: lixo local detectado pelo vulture a 80–100%
- `routes/levantamento/pontos.py:43` imports `definir_caminho_pdf`, `obter_caminho_pdf` não usados
- `routes/nuvem.py:7` import `EmailStr`; `services/processamento/divisao_lotes.py:16` import `MultiPolygon`
- `services/documentacao/cartorio/anuencias.py:759` variável `total_pedido` não usada
- `services/processamento/triagem_inteligente.py:126` **código inalcançável após `return`**
- `ruff`: **87 achados** (71 imports, 15 variáveis, 1 redefinição); 62 corrigíveis automaticamente. Concentrados em `services/documentacao/cartorio/__init__.py` (13), `levantamento_manager.py` (10), `routes/processamento.py` (9), `geoprocessamento.py` (6).
  - Cuidado: em `__init__.py` imports "não usados" costumam ser **reexportações** (usar `__all__`/manter). Em `services/documentacao/cartorio/qualificacao.py` há alteração local de outra tarefa: não mexer agora.

### 1.4 Frontend: tsc
`tsc --noUnusedLocals/--noUnusedParameters`: **0 achados** (já ativado no `tsconfig.json`). Nada a fazer.

## 2. Média confiança (decidir caso a caso)

### 2.1 Rotas FastAPI sem consumidor aparente (nem frontend, nem testes, nem `api.php`)
| Rota | Arquivo |
|---|---|
| `POST /levantamentos/{id}/pontos/associar-base` | routes/levantamento/pontos.py:487 |
| `POST /levantamentos/{id}/pontos/corrigir-manual` | routes/levantamento/pontos.py:498 |
| `GET /nuvem/realtime/events` | routes/nuvem.py:43 |
| `GET /history`, `DELETE /history/{item_id}` | routes/dashboard.py:28, 51 (`history` aparece em outros contextos; conferir se o dashboard usa) |
| `DELETE /levantamentos/{id}/arquivos/deletar` | documentos.py:897 (só usada por `Arquivos de teste/run_tests_manual.py`) |
| `DELETE /propriedades/{prop_id}/proprietarios/{cliente_id}` | routes/propriedades.py:642 (aparece em `frontend/public/api.php`: verificar) |

Antes de remover: logar chamadas por alguns dias em produção (Hostinger) — um app externo/PHP pode consumi-las.

### 2.2 Funções sem nenhuma referência (fora decoradores de rota)
`confrontante_manager.py`: `vincular_confrontantes_pontos`, `get_or_create_confrontante`, `limpar_confrontantes_sigef` · `vinculos.py`: `segmento_pertence`, `caminho_dentro_de` · `workspace_manager.move_file_to_workspace` · `realtime_sync.set_interval` · `txt_parser.gerar_topologia_perimetral` · `geoprocessamento.py`: `exportar_txt_utm`, `gerar_kml_e_abrir` · `sigef_validator.calcular_sigma_p_95` · `ui/app.py: open_map_settings` · `utils/logger.trace_code_execution` · `utils/transformer_cache.transform_coords` · `utils/validadores.py`: `normalizar_tipo_limite`, `normalizar_metodo_posicionamento`, `normalizar_genero` · `anuencias._nome_para_assinatura`.
`ui/app.py` e `utils/logger.py` podem ser acionados por menus/handlers: checar antes.

### 2.3 Frontend: 45 exports e 22 tipos não usados (knip)
Grande parte são helpers **usados apenas por `frontend/tests/*.test.ts`** (ver 4). Os que não têm nem teste (candidatos reais): `utils.ts` (`formatDelta`, `deltaClass`, `registerTimeout`, `showPromptDialog`), `dialogos_base.ts` (`avisarDialogo`, constantes CLS), `exportacao_cad.ts` (vários), `mesa_trabalho_historico.ts` (`GerenciadorHistoricoMesa`), `ordenador_ui.ts` (3 funções), `emissao_pecas.ts`, `sincronizacao_cad_modal.ts`. Há também **duplicatas** entre `caneta/index.ts` × `ferramenta_caneta.ts` e `sobrepostos/*` × `unificador_sobrepostos.ts` (mesmo conjunto de exports): sugerem módulo antigo e novo coexistindo — um deles tende a ser morto.

## 3. Baixa confiança / falsos positivos (manter)
- knip "arquivos não usados" em `frontend/tests/*.test.ts` (16): são executados por `scripts/rodar-testes.mjs`, não importados.
- Rotas já cruzadas com consumidor: `/pontos/{pid}/transacional`, `calcular-pa2-puro` (têm uso no frontend/testes).
- `scripts/*.py` (deploy_hostinger, gerar_anuencia_douradina, gerar_confrontantes_douradina, migrar_caminhos_db): scripts de operação rodados manualmente; manter.
- Imports em `__init__.py` (reexportações) até conferir `__all__`.

## 4. "Só testado" (decisão sua)
Funções/helpers usados somente por testes (muitos em `frontend/tests`: `calcularSigma*`, `cpfValido`/`cnpjValido`, `formatarCpfCnpjDinamico`, helpers de clientes/levantamentos/pendências etc.). Pelo princípio do kit, vários são candidatos a **migrar para o kit** em vez de apagar. Sugestão: manter até decidir caso a caso.

## 5. Próximos passos propostos
1. **Lote 1 (seguro):** imports/variáveis do ruff fora de `__init__.py` e de `qualificacao.py`, código inalcançável, e os 3 arquivos órfãos do frontend. Validar com `tsc && vite build`, `pytest`, subir o app.
2. **Lote 2:** módulos backend da seção 1.2, um por commit, rodando `pytest`.
3. **Lote 3:** funções da 2.2 após `git log -S` e confirmação.
4. **Rotas (2.1):** instrumentar com log temporário antes de decidir.
5. Duplicatas de caneta/sobrepostos: investigar qual versão o `mesa_trabalho.ts` realmente importa.
