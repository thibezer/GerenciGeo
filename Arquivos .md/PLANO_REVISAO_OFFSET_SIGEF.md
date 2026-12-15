# Plano — Correções do offset (revisão adversária × Manual SIGEF)

Base normativa: Manual Técnico para o Georreferenciamento de Imóveis Rurais, 2ª ed. (`Manuais Sigef/manual_geo_imoveis.pdf`) e Manual do SIGEF (`Manuais Sigef/SIGEF - Sistema de Gestão Fundiária.pdf`).

## Referências do manual usadas
| Item | Regra |
|---|---|
| 2.4.2.3 / Tab. 2 | Vértice posicionado de forma indireta é tipo `V`. |
| 3.3 | Geometria analítica: todo vértice deve ter altitude; sem ela, usar a média dos vértices de referência. |
| 3.3.1 / Tab. 7 | `PA1` = Paralela (tipo V); `PA2` = Interseção de Retas (tipo V). Um código por vértice. |
| 3.8.1 b | SGL na geometria analítica: origem = média das coordenadas geocêntricas dos **vértices de referência**. |
| SIGEF (UTM) | Entrada UTM respeita o fuso da parcela, com meridiano central e hemisfério; área que extrapola o fuso exige coordenadas geodésicas. |

## Correções (ordem de execução)
| # | Problema | Correção | Onde |
|---|---|---|---|
| 1 | Cantos do offset gravados como `PA1+PA2` (código inexistente; `utils/validadores.py` só aceita códigos oficiais) | Offset grava `PA1` em todos os vértices; combo e PA2 puro gravam `PA2`; default do payload vira `PA2`; inserção normaliza `PA1+PA2` legado | `vertices_virtuais.py`, `pontos.py`, `vertices_virtuais_manager.py`, `types/verticesVirtuais.ts` |
| 2 | Fuso: saída convertida com fuso do 1º ponto; front regrava com outro fuso | Motor devolve `lat`/`lon` por vértice; endpoint devolve `fuso_utm` único; front reenvia lat/lon e o fuso devolvido | motor, `pontos.py`, `offset_kit.ts` |
| 3 | Altitude 0 no ramo livre do mapa e prévia do kit com altitude 0 | Front define `canvas.altitudeOffset` = altitude média dos pontos de referência (API do kit já existe); ramo livre grava essa altitude; servidor usa média dos vértices de referência quando o ponto não tem altitude | `offset_kit.ts`, motor |
| 4 | `a or b` trata 0 como vazio ao escolher coordenada/altitude | Helper que escolhe o primeiro valor não nulo | `vertices_virtuais_manager.py` |
| 5 | Testes fracos (`places=2`, sem altitude, sem borda de fuso) | Testes novos: altitude 600 m confere distância SGL com pyproj, `PA1` nos cantos, lat/lon devolvidos, fuso na borda, tolerância de 1 mm | `tests/` |
| 6 | Documentação | Seção de offset em `gerencigeo_georreferenciamento.md` com regras do manual e pendências | `Arquivos .md/` |

## Revisão do plano (feita antes de implementar)
- Testes existentes que afirmam `PA1+PA2` (`test_vertices_virtuais.py` linhas 96 e 147; `test_vertices_virtuais_api.py` linhas 116 e 133) serão atualizados junto com o código.
- Altitude: `or` descartava 0; o helper do item 4 resolve e a média de referência só entra quando o ponto realmente não tem altitude.
- Sem o modo SGL (ponto sem lat/lon), `lat`/`lon` ficam nulos e o gestor deriva de E/N como hoje; nada quebra.
- Verificação: `unittest` dos dois arquivos de vértices virtuais + `tsc` do frontend. Commit cirúrgico e push em `main` (regra do usuário) só se tudo passar.

## Fora do escopo (registrado como pendência)
- **Kit:** nenhuma mudança necessária (`altitudeOffset` já existe na 2.66.0). Sem publicação nem commit no kit.
- **Perímetro fechado:** offset continua como cadeia aberta; limitação documentada.
- **Altitude por vértice na prévia:** kit usa uma altitude média por feição; servidor usa a de cada ponto (diferença de milímetros).
- **Dados legados** gravados como `PA1+PA2`: listar e corrigir em separado.
- **Ramo livre (sem pontos de apoio):** σ padrão mantido, com aviso ao operador.
- Pasta `Manuais Sigef/` e `PROTOCOLO_KIT_APP_PONTOS.md` não entram no commit.

## Segunda rodada (decisões do operador, 15/12/2026)
- Vértices já gravados com `PA1+PA2`: mantidos, sem migração.
- Altitude por vértice na prévia: implementada no kit (`referenciasAltitude` / `referenciasAltitudeOffset`), sem commit nem publicação.
- Ramo livre do mapa: recusado, por falta de vértices de apoio (Manual 3.3).
