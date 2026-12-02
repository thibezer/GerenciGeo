import logging
import re

from services.documentacao.erros import ErroDocumento
from services.documentacao.cartorio.utils import (
    Html,
    LACUNA_DATA,
    LACUNA_TRT,
    carregar_template,
    esc,
    estado_com_artigo,
    extenso_parcelas,  # noqa: F401  (reexportado: usado por testes e rotas)
    formatar_area_ha,
    formatar_coord_gms,
    formatar_cpf,
    formatar_data_br,
    formatar_documento_identidade,
    formatar_numero_br,
    formatar_regime_bens_extenso,  # noqa: F401  (reexportado: único formatador de regime de bens)
    formatar_rg,
    json_para_script,
    obter_data_extenso,
    renderizar_tabela_documento,
    renderizar_template,
    resolver_trt,
    uf_exibicao,
    valor_preenchido,
)
from services.documentacao.cartorio.data_fetcher import (
    obter_dados_comuns,
    obter_dados_matricula_sem_levantamento,
)
from services.documentacao.cartorio.qualificacao import (
    _rotulo_identidade,
    grade_assinaturas,
    domicilio_do_proprietario,
    flex,
    flexionar_nacionalidade,
    genero_conjuge_efetivo,
    genero_normalizado,
    genero_plural,
    legenda_requerente,
    qualificacao_resumida,
    qualificar_pessoa,
    tem_conjuge,
)
from database.connection import execute_query

logger = logging.getLogger(__name__)


# ── Helpers comuns ────────────────────────────────────────────────────────────────────

def _municipio(dados: dict) -> str:
    return (
        valor_preenchido((dados.get("mat") or {}).get("municipio_localizacao"))
        or valor_preenchido(dados["prop"].get("municipio"))
        or "_____"
    )


def _uf(dados: dict) -> str:
    return uf_exibicao(dados["prop"].get("uf"))


def _comarca(dados: dict) -> str:
    return str(valor_preenchido(dados["mat"].get("cri_comarca")) or valor_preenchido(dados["prop"].get("municipio")) or "_____").upper()


def _mats(dados: dict) -> list:
    """Matrículas do documento: o grupo unificado, ou a matrícula individual."""
    return dados["grupo_matriculas"] if dados.get("is_unificada") else [dados["mat"]]


def _num_mat(m: dict) -> str:
    return valor_preenchido(m.get("numero_matricula")) or "_____"


def _lista_mats_str(dados: dict, mats: list) -> str:
    nums = [_num_mat(m) for m in mats]
    return dados.get("numeros_matricula_str") or (" e ".join(nums) if len(nums) == 2 else ", ".join(nums))


def _nome_lote_unificado(dados: dict, lista_mats_str: str) -> str:
    rotulo_mat = dados.get("rotulo_matricula") or "Matrículas nºs"
    return f"{dados['prop'].get('nome_propriedade') or '_____'} ({dados.get('denominacoes_str') or 'Glebas Unificadas'} - {rotulo_mat} {lista_mats_str})"


def _area_total(mats: list) -> float | None:
    areas = [float(m["area_ha"]) for m in mats if m.get("area_ha") is not None]
    return sum(areas) if areas else None


def _valor_sigef_positivo(mat: dict) -> float | None:
    """Converte `area_sigef_ha` em float positivo ou devolve None."""
    val_sigef = mat.get("area_sigef_ha")
    if val_sigef is None:
        return None
    try:
        num = float(val_sigef)
        return num if num > 0 else None
    except (TypeError, ValueError):
        return None


def _area_sigef_ou_matricula(mat: dict):
    """Retorna a área medida/certificada no SIGEF (area_sigef_ha) quando preenchida (> 0), com fallback para area_ha."""
    val_sigef = _valor_sigef_positivo(mat)
    if val_sigef is not None:
        return val_sigef
    return mat.get("area_ha")


def _analisar_area_sigef(mats: list, mat_principal: dict | None = None, desenho: dict | None = None) -> dict:
    """
    Consolida a área SIGEF de uma matrícula ou grupo de matrículas sem somar valores repetidos
    em glebas unificadas nem descartar áreas registradas quando parte das parcelas não tem SIGEF.
    Quando `desenho` possui `area_sigef_ha > 0` e não há múltiplos códigos SIGEF distintos nas matrículas,
    o valor do desenho atua como fonte única da verdade.
    """
    codigos = _codigos_sigef(mats, desenho=desenho)
    eh_unificada = len(mats) > 1 and len(codigos) <= 1

    valores_sigef: list[tuple[dict, float]] = []
    for m in mats:
        v = _valor_sigef_positivo(m)
        if v is not None:
            valores_sigef.append((m, v))

    v_desenho = None
    if desenho and desenho.get("area_sigef_ha") is not None:
        try:
            num_d = float(desenho["area_sigef_ha"])
            if num_d > 0:
                v_desenho = num_d
        except (TypeError, ValueError):
            pass

    if len(mats) <= 1:
        v_unico = v_desenho if v_desenho is not None else (valores_sigef[0][1] if valores_sigef else None)
        area_reg = _area_total(mats)
        return {
            "eh_unificada": False,
            "area_sigef": v_unico,
            "area_efetiva": v_unico if v_unico is not None else area_reg,
            "usou_fallback_registrada": v_unico is None,
            "matriculas_sem_sigef": [_num_mat(mats[0])] if (mats and v_unico is None) else [],
            "divergencia_unificada": [],
        }

    if eh_unificada:
        if v_desenho is not None:
            return {
                "eh_unificada": True,
                "area_sigef": v_desenho,
                "area_efetiva": v_desenho,
                "usou_fallback_registrada": False,
                "matriculas_sem_sigef": [],
                "divergencia_unificada": [],
            }
        valores_distintos: list[float] = []
        v_principal = _valor_sigef_positivo(mat_principal) if mat_principal else None
        if v_principal is not None:
            valores_distintos.append(v_principal)
        for _, v in valores_sigef:
            if not any(abs(v - x) < 1e-4 for x in valores_distintos):
                valores_distintos.append(v)

        if valores_distintos:
            divergencia = valores_distintos if len(valores_distintos) > 1 else []
            area_escolhida = valores_distintos[0]
            return {
                "eh_unificada": True,
                "area_sigef": area_escolhida,
                "area_efetiva": area_escolhida,
                "usou_fallback_registrada": False,
                "matriculas_sem_sigef": [],
                "divergencia_unificada": divergencia,
            }

        return {
            "eh_unificada": True,
            "area_sigef": None,
            "area_efetiva": _area_total(mats),
            "usou_fallback_registrada": True,
            "matriculas_sem_sigef": [_num_mat(m) for m in mats],
            "divergencia_unificada": [],
        }

    # Múltiplas certificações SIGEF distintas no mesmo grupo: soma por matrícula (com fallback individual se faltar alguma)
    sem_sigef: list[str] = []
    total = 0.0
    tem_alguma_area = False
    for m in mats:
        v_sigef = _valor_sigef_positivo(m)
        if v_sigef is not None:
            total += v_sigef
            tem_alguma_area = True
        else:
            sem_sigef.append(_num_mat(m))
            v_reg = m.get("area_ha")
            if v_reg is not None:
                try:
                    total += float(v_reg)
                    tem_alguma_area = True
                except (TypeError, ValueError):
                    pass

    return {
        "eh_unificada": False,
        "area_sigef": total if (valores_sigef and not sem_sigef) else (sum(v for _, v in valores_sigef) if valores_sigef else None),
        "area_efetiva": total if tem_alguma_area else None,
        "usou_fallback_registrada": bool(sem_sigef),
        "matriculas_sem_sigef": sem_sigef,
        "divergencia_unificada": [],
    }


def _area_sigef_eh_unificada(mats: list) -> bool:
    """True quando múltiplas matrículas compartilham uma única certificação/área SIGEF unificada."""
    analise = _analisar_area_sigef(mats)
    return analise["eh_unificada"] and analise["area_sigef"] is not None and not analise["divergencia_unificada"]


def _area_total_sigef(mats: list) -> float | None:
    """Área medida/certificada da gleba: evita duplicar ou somar área registrada com área SIGEF em glebas unificadas."""
    return _analisar_area_sigef(mats)["area_efetiva"]


def _area_sigef_preenchida(mats: list) -> float | None:
    """Retorna a área SIGEF apenas quando efetivamente preenchida (> 0), sem fallback para area_ha."""
    analise = _analisar_area_sigef(mats)
    return analise["area_sigef"] if any(_valor_sigef_positivo(m) is not None for m in mats) else None


def _avisos_area_sigef(analise: dict) -> list[str]:
    """Gera alertas de tela (.no-print) quando o documento usa área registrada por falta de Área SIGEF ou há divergência."""
    avisos: list[str] = []
    if analise["divergencia_unificada"]:
        lista_vals = ", ".join(f"{formatar_area_ha(v)} ha" for v in analise["divergencia_unificada"])
        avisos.append(
            f"As matrículas desta gleba unificada possuem valores divergentes de <strong>Área SIGEF</strong> ({esc(lista_vals)}). "
            f"O documento utilizou <strong>{esc(formatar_area_ha(analise['area_efetiva']))} ha</strong> — padronize as matrículas antes de imprimir."
        )
    if analise["usou_fallback_registrada"]:
        if analise["area_sigef"] is None:
            area_sub = formatar_area_ha(analise["area_efetiva"])
            avisos.append(
                "<strong>Área SIGEF não informada:</strong> o campo <em>Área SIGEF (Ha)</em> está vazio na(s) matrícula(s). "
                f"O documento está exibindo a <strong>área registrada ({esc(area_sub)} ha)</strong> como substituta — preencha a Área SIGEF antes de emitir a versão definitiva."
            )
        else:
            mats_str = ", ".join(analise["matriculas_sem_sigef"])
            avisos.append(
                f"<strong>Área SIGEF ausente em parte das matrículas:</strong> falta preencher <em>Área SIGEF (Ha)</em> na(s) matrícula(s) "
                f"<strong>{esc(mats_str)}</strong>; o documento utilizou a área registrada como substituta nessas parcelas."
            )
    return avisos


def _renderizar_banner_avisos(avisos: list[str], titulo: str) -> str:
    """Renderiza faixa de alerta visível apenas em tela (.no-print)."""
    if not avisos:
        return ""
    itens_aviso = "".join(f"<li>{a}</li>" for a in avisos)
    return (
        '<div class="no-print print:hidden mb-4 p-3 rounded-lg border border-amber-300 bg-amber-50 text-amber-900 text-[11px] leading-snug">'
        f'<strong>{esc(titulo)}</strong>'
        f'<ul class="list-disc pl-5 mt-1 space-y-0.5">{itens_aviso}</ul>'
        '</div>'
    )


def _owner_texto(owner: dict) -> dict:
    return {**owner, "endereco_completo": domicilio_do_proprietario(owner)}


def _nome_prof(dados: dict) -> str:
    return valor_preenchido(dados["lev"].get("nome_profissional")) or "_____"


def _conselho_exibicao(dados: dict) -> str:
    conselho = valor_preenchido(dados["lev"].get("conselho_profissional")) or "CFTA"
    registro = valor_preenchido(dados["lev"].get("registro_profissional")) or "_____"
    return f"{conselho} nº {registro}"


def _trt_do_levantamento(dados: dict, numero_trt, data_trt) -> tuple[str, str]:
    return resolver_trt(numero_trt, data_trt, dados["lev"].get("lev_numero_trt"), dados["lev"].get("lev_data_trt"))


# ── Requerimento ao Registro de Imóveis ──────────────────────────────────────────────

def _termos_requerentes(owners: list) -> dict:
    """Concordância (número e gênero) das palavras que designam os requerentes: proprietários + cônjuges.
    Um único requerente vai ao singular ('vem', 'REQUER'); vários, ao plural; gênero neutro se desconhecido."""
    generos = []
    for o in owners:
        g = genero_normalizado(o.get("genero"))
        generos.append(g)
        if tem_conjuge(o):
            generos.append(genero_conjuge_efetivo(o.get("genero_conjuge"), g))
    g = genero_plural(generos) if generos else None
    if len(generos) == 1:
        return {
            "req_cap": flex(g, "O requerente", "A requerente", "O(A) requerente"),
            "req_min": flex(g, "o requerente", "a requerente", "o(a) requerente"),
            "req_legitimos": flex(g, "o legítimo proprietário e possuidor", "a legítima proprietária e possuidora",
                                  "o(a) legítimo(a) proprietário(a) e possuidor(a)"),
            "sao": "é", "vem": "vem", "requerem": "REQUER", "pedem": "pede e espera",
            "declaram": "declara", "declaram_cap": "Declara", "terem": "ter",
        }
    return {
        "req_cap": flex(g, "Os requerentes", "As requerentes", "Os requerentes"),
        "req_min": flex(g, "os requerentes", "as requerentes", "os requerentes"),
        "req_legitimos": flex(g, "os legítimos proprietários e possuidores", "as legítimas proprietárias e possuidoras",
                              "os legítimos proprietários e possuidores"),
        "sao": "são", "vem": "vêm", "requerem": "REQUEREM", "pedem": "pedem e esperam",
        "declaram": "declaram", "declaram_cap": "Declaram", "terem": "terem",
    }


def _juntar_qualificacoes(qualificacoes: list[str]) -> str:
    """Qualificações separadas por ';' e o 'e' antes da última, como em peça forense."""
    if not qualificacoes:
        return "_" * 40
    if len(qualificacoes) == 1:
        return qualificacoes[0]
    return ";<br>".join(qualificacoes[:-1]) + ";<br>e " + qualificacoes[-1]


def _codigos_sigef(mats: list, desenho: dict | None = None) -> list[str]:
    """Códigos de certificação SIGEF distintos (prioriza o código do desenho quando único/unificado)."""
    vistos: list[str] = []
    for m in mats:
        c = valor_preenchido(m.get("georreferenciamento"))
        if c and c not in vistos:
            vistos.append(c)
    if len(vistos) <= 1 and desenho:
        c_des = valor_preenchido(desenho.get("codigo_sigef"))
        if c_des and c_des not in vistos:
            vistos.insert(0, c_des)
    return vistos


def _avisos_requerimento(dados: dict, mats: list, owners_sem_endereco: list, final_trt: str, data_trt_f: str) -> list[str]:
    """Pendências que deixam lacunas ou inconsistências na peça (exibidas só na tela, nunca impressas)."""
    avisos = []
    if not dados["owners"]:
        avisos.append("Nenhum proprietário vinculado à propriedade: a qualificação dos requerentes ficou em branco.")
    if owners_sem_endereco:
        avisos.append(
            f"O endereço completo (logradouro/número/bairro) de <strong>{esc(', '.join(owners_sem_endereco))}</strong> "
            "não está preenchido no cadastro — consta apenas município/UF. Atualize o cadastro do cliente antes de protocolar."
        )
    if final_trt == LACUNA_TRT or data_trt_f == LACUNA_DATA:
        avisos.append("Número ou data da TRT/ART não informados: o item 8 ficou com lacuna.")
    if not valor_preenchido(dados["lev"].get("nome_profissional")) or not valor_preenchido(dados["lev"].get("registro_profissional")):
        avisos.append("Nome ou registro do responsável técnico não informados: o item 8 ficou com lacuna.")
    if len(mats) > 1:
        avisos.append(
            "Fusão de matrículas (art. 234 da Lei 6.015/1973): confirme que os imóveis são contíguos e pertencem ao "
            "mesmo proprietário em todas as matrículas — o sistema não verifica isso por matrícula."
        )
        if not _codigos_sigef(mats):
            avisos.append(
                "Nenhuma das matrículas tem o código de certificação SIGEF cadastrado: o item 4 e a tabela ficaram com lacuna."
            )
        comarcas = {valor_preenchido(m.get("cri_comarca")).upper() for m in mats if valor_preenchido(m.get("cri_comarca"))}
        if len(comarcas) > 1:
            avisos.append(
                f"As matrículas pertencem a comarcas/ofícios diferentes ({esc(', '.join(sorted(comarcas)))}): "
                "a unificação exige o mesmo Registro de Imóveis. O cabeçalho usa apenas a comarca da matrícula principal."
            )
        analise_sigef = _analisar_area_sigef(mats, dados.get("mat"))
        if analise_sigef["divergencia_unificada"]:
            lista_vals = ", ".join(f"{formatar_area_ha(v)} ha" for v in analise_sigef["divergencia_unificada"])
            avisos.append(
                f"As matrículas desta gleba unificada possuem valores divergentes de área medida/certificada ({esc(lista_vals)}); "
                f"o item 2 utilizou {esc(formatar_area_ha(analise_sigef['area_efetiva']))} ha."
            )
    return avisos


def gerar_requerimento_cartorio_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "") -> str:
    dados = obter_dados_comuns(lev_id, matricula_id)

    # Fallback para os dados persistidos no levantamento; data informada em formato inválido -> 422
    final_trt, data_trt_f = _trt_do_levantamento(dados, numero_trt, data_trt)

    qualificacoes = []
    for owner in dados["owners"]:
        qualif, _info = qualificar_pessoa(_owner_texto(owner), rotulo_erro="O proprietário")
        qualificacoes.append(qualif)
    qualificacao_completa = Html(_juntar_qualificacoes(qualificacoes))
    termos = _termos_requerentes(dados["owners"])

    mats = _mats(dados)
    comarca = _comarca(dados)
    municipio_uf = f"{esc(_municipio(dados))}/{esc(_uf(dados))}"

    # Se houver múltiplas matrículas, consolidamos os dados em uma tabela
    if len(mats) > 1:
        codigos_sigef = _codigos_sigef(mats)
        prop_nome = valor_preenchido(dados["prop"].get("nome_propriedade")) or "_____"
        dados_glebas = []
        for m in mats:
            if len(codigos_sigef) == 1 and not valor_preenchido(m.get("georreferenciamento")):
                sigef_m = "Unificada (vide item 4)"
            else:
                sigef_m = valor_preenchido(m.get("georreferenciamento")) or "_" * 20
            denominacao_m = m.get("denominacao") or prop_nome
            dados_glebas.append({
                "denominacao": denominacao_m,
                "matricula": _num_mat(m),
                "area": f"{formatar_area_ha(m.get('area_ha'))} ha",
                "sigef": sigef_m,
            })

        area_total_str = formatar_area_ha(_area_total(mats))
        sigef_rodape = (
            codigos_sigef[0] if len(codigos_sigef) == 1
            else (f"{len(codigos_sigef)} certificações" if len(codigos_sigef) > 1 else "—")
        )
        tabela_glebas_html = renderizar_tabela_documento(
            [
                {"id": "denominacao", "rotulo": "Denominação (Gleba)"},
                {"id": "matricula", "rotulo": "Matrícula Originária", "alinhamento": "centro", "quebrarLinha": False},
                {"id": "area", "rotulo": "Área Registrada", "alinhamento": "direita", "quebrarLinha": False},
                {"id": "sigef", "rotulo": "Certificação SIGEF (Código)", "alinhamento": "centro"},
            ],
            dados_glebas,
            rodape=[{
                "denominacao": "Total",
                "matricula": f"{len(mats)} matrículas",
                "area": f"{area_total_str} ha",
                "sigef": sigef_rodape,
            }],
            classe_wrapper="mt-3 w-full break-inside-avoid",
        )

        area_medida_sigef = _area_sigef_preenchida(mats)
        trecho_area_medida = (
            f", e área total georreferenciada/medida de <strong>{esc(formatar_area_ha(area_medida_sigef))} ha</strong>"
            if area_medida_sigef is not None
            else ""
        )
        lista_mats_str = _lista_mats_str(dados, mats)
        nome_lote = _nome_lote_unificado(dados, lista_mats_str)
        plural_sigef = len(codigos_sigef) > 1
        codigos_sigef_str = ", ".join(codigos_sigef) or "_" * 20

        itens_iniciais_requerimento_html = f"""
            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">1.</span>
                <div class="w-full">{termos["req_cap"]} {termos["sao"]} {termos["req_legitimos"]} dos imóveis rurais contíguos situados no município de <strong class="text-slate-900">{municipio_uf}</strong>, que formam a <strong>gleba territorial contínua e unificada</strong> denominada <strong class="text-slate-900">{esc(prop_nome)}</strong>, constituída pelas matrículas descritas na tabela abaixo:

                    {tabela_glebas_html}
                </div>
            </li>

            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">2.</span>
                <span>As referidas áreas contíguas, somadas, perfazem uma extensão territorial total de <strong>{esc(area_total_str)} ha</strong> de direito{trecho_area_medida}, registradas conforme as antigas descrições precárias de limites nos assentos imobiliários originários descritos.</span>
            </li>

            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">3.</span>
                <span>Ocorre que, realizando-se o levantamento topográfico georreferenciado e de alta precisão do perímetro unificado das glebas para fins de obtenção da certificação técnica junto ao INCRA, constatou-se que os dados descritivos e as áreas históricas contidos nas matrículas descritas não correspondem integralmente à realidade atual do imóvel unificado verificada em campo.</span>
            </li>

            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">4.</span>
                <span>Em cumprimento às normas vigentes, o <strong>INCRA certificou</strong> a poligonal da gleba contínua no SIGEF, sob {'os códigos' if plural_sigef else 'o código'} <strong class="font-mono text-slate-900 font-bold">{esc(codigos_sigef_str)}</strong>, atestando que não há sobreposição com nenhuma outra parcela constante de seu cadastro georreferenciado e que o memorial descritivo atende às exigências técnicas (art. 176, § 5º, da Lei nº 6.015/1973).</span>
            </li>
        """
        texto_retificacao_alvo = "retificação e unificação dos registros, com a averbação da certificação da gleba unificada"
        texto_encerramento_html = (
            f"ao <strong>ENCERRAMENTO DAS MATRÍCULAS ORIGINÁRIAS DE NÚMEROS {esc(lista_mats_str.upper())}</strong> "
            "(fusão, nos termos do art. 234 da Lei nº 6.015/1973 e do § 6º do art. 440-AX do CNN/CN/CNJ-Extra) e à subsequente "
            f"<strong>ABERTURA DE NOVA MATRÍCULA GEORREFERENCIADA E UNIFICADA</strong> (denominada <strong>{esc(prop_nome)}</strong>)"
        )

    else:
        # Caso de matrícula única (preserva comportamento original de forma isolada)
        nome_lote = dados["mat"].get("denominacao") or dados["prop"].get("nome_propriedade") or "_____"
        area_m_str = formatar_area_ha(dados["mat"].get("area_ha"))
        georref_sigef = valor_preenchido(dados["mat"].get("georreferenciamento")) or "_" * 20
        num_mat = _num_mat(dados["mat"])

        itens_iniciais_requerimento_html = f"""
            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">1.</span>
                <span>{termos["req_cap"]} {termos["sao"]} {termos["req_legitimos"]} do imóvel rural denominado <strong
                        class="text-slate-900">{esc(nome_lote)}</strong>, situado no município de {municipio_uf},
                    objeto da <strong>Matrícula nº {esc(num_mat)}</strong> deste Ofício de Registro de
                    Imóveis.</span>
            </li>

            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">2.</span>
                <span>O referido imóvel rural perfaz originalmente uma área total descrita de <strong>{esc(area_m_str)}
                        ha</strong>, registrada conforme as antigas descrições precárias de divisas constantes no
                    assento imobiliário original.</span>
            </li>

            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">3.</span>
                <span>Ocorre que, realizando-se o levantamento topográfico georreferenciado e de alta precisão do
                    imóvel para fins de obtenção da certificação técnica junto ao INCRA, constatou-se formalmente
                    que os dados descritivos e a área histórica contidos na matrícula descrita não correspondem
                    integralmente à realidade atual do imóvel verificada em campo.</span>
            </li>

            <li class="flex items-start gap-2">
                <span class="font-bold text-slate-900">4.</span>
                <span>Em cumprimento às normas vigentes, o <strong>INCRA certificou</strong> a poligonal do referido
                    imóvel no SIGEF, sob o código <strong
                        class="font-mono text-slate-900 font-bold">{esc(georref_sigef)}</strong>, atestando que ela não se
                    sobrepõe a nenhuma outra constante de seu cadastro georreferenciado e que o memorial descritivo
                    atende às exigências técnicas (art. 176, § 5º, da Lei nº 6.015/1973).</span>
            </li>
        """
        texto_retificacao_alvo = "retificação de área do registro, com a averbação da certificação do imóvel"
        texto_encerramento_html = f"ao <strong>ENCERRAMENTO DA MATRÍCULA Nº {esc(num_mat)}</strong> e à subsequente <strong>ABERTURA DE NOVA MATRÍCULA GEORREFERENCIADA</strong>"

    grupos_ass: list[list[dict]] = []
    owners_sem_endereco = []
    for owner in dados["owners"]:
        if not valor_preenchido(owner.get("endereco_completo")):
            owners_sem_endereco.append(valor_preenchido(owner.get("nome_completo")) or "Proprietário(a)")
        g = genero_normalizado(owner.get("genero"))
        grupo = [{"nome": owner.get("nome_completo"), "legenda": legenda_requerente(g)}]
        if tem_conjuge(owner):
            grupo.append({"nome": owner.get("nome_conjuge"), "legenda": "Cônjuge Requerente"})
        grupos_ass.append(grupo)
    bloco_assinaturas = grade_assinaturas(grupos_ass, margem_topo="mt-3")

    avisos = _avisos_requerimento(dados, mats, owners_sem_endereco, final_trt, data_trt_f)
    aviso_pendencias_html = _renderizar_banner_avisos(
        avisos,
        "Atenção (não impresso) — revise antes de protocolar no Registro de Imóveis:",
    )

    template = carregar_template("requerimento_cartorio.html")
    return renderizar_template(template, {
        **termos,
        "aviso_pendencias_html": Html(aviso_pendencias_html),
        "nome_lote": nome_lote,
        "comarca": comarca,
        "estado_com_artigo": estado_com_artigo(dados["prop"].get("uf")),
        "qualificacao_completa": qualificacao_completa,
        "itens_iniciais_requerimento_html": Html(itens_iniciais_requerimento_html),
        "texto_retificacao_alvo": texto_retificacao_alvo,
        "texto_encerramento_html": Html(texto_encerramento_html),
        "nome_profissional": _nome_prof(dados),
        "conselho_profissional": valor_preenchido(dados["lev"].get("conselho_profissional")) or "_____",
        "registro_profissional": valor_preenchido(dados["lev"].get("registro_profissional")) or "_____",
        "final_trt": final_trt,
        "data_trt_f": data_trt_f,
        "municipio": _municipio(dados),
        "uf": _uf(dados),
        "data_extenso": obter_data_extenso(),
        "bloco_assinaturas": Html(bloco_assinaturas),
    })


# ── Declaração de responsabilidade de limites ───────────────────────────────────────

def gerar_declaracao_responsabilidade_html(lev_id: int, matricula_id: int) -> str:
    dados = obter_dados_comuns(lev_id, matricula_id)
    comarca = _comarca(dados)

    owners = dados["owners"]
    qualificacoes = [qualificar_pessoa(_owner_texto(o), rotulo_erro="O proprietário")[0] for o in owners]
    qualificacao_completa = Html(_juntar_qualificacoes(qualificacoes) if qualificacoes else "_" * 40)
    municipio_uf = f"{esc(_municipio(dados))}/{esc(_uf(dados))}"

    generos_owners = []
    for o in owners:
        g = genero_normalizado(o.get("genero"))
        generos_owners.append(g)
        if tem_conjuge(o):
            generos_owners.append(genero_conjuge_efetivo(o.get("genero_conjuge"), g))
    g_grupo = genero_plural(generos_owners) if generos_owners else None
    plural_owners = len(generos_owners) > 1
    if plural_owners:
        abaixo_assinado = flex(g_grupo, "Os abaixo assinados", "As abaixo assinadas", "Os(As) abaixo assinados(as)")
        legitimo_prop = flex(g_grupo, "legítimos proprietários", "legítimas proprietárias", "legítimos(as) proprietários(as)")
        declara_v = "declaram"
        assumem_resp = "Assumem"
        cientes_resp = "cientes"
        firmam_resp = "firmam"
    else:
        abaixo_assinado = flex(g_grupo, "O abaixo assinado", "A abaixo assinada", "O(A) abaixo assinado(a)")
        legitimo_prop = flex(g_grupo, "legítimo proprietário", "legítima proprietária", "legítimo(a) proprietário(a)")
        declara_v = "declara"
        assumem_resp = "Assume"
        cientes_resp = "ciente"
        firmam_resp = "firma"

    mats = _mats(dados)
    prop_nome = valor_preenchido(dados["prop"].get("nome_propriedade")) or "_____"

    if len(mats) > 1:
        dados_glebas = [
            {
                "denominacao": m.get("denominacao") or prop_nome,
                "matricula": _num_mat(m),
                "area": f"{formatar_area_ha(m.get('area_ha'))} ha",
                "comarca": m.get("cri_comarca") or dados["prop"]["municipio"],
            }
            for m in mats
        ]
        tabela_glebas_html = renderizar_tabela_documento(
            [
                {"id": "denominacao", "rotulo": "Denominação (Gleba)"},
                {"id": "matricula", "rotulo": "Matrícula", "alinhamento": "centro", "quebrarLinha": False},
                {"id": "area", "rotulo": "Área Registrada", "alinhamento": "direita", "quebrarLinha": False},
                {"id": "comarca", "rotulo": "Comarca / CRI"},
            ],
            dados_glebas,
            rodape=[{
                "denominacao": "Total",
                "matricula": f"{len(mats)} matrículas",
                "area": f"{formatar_area_ha(_area_total(mats))} ha",
                "comarca": "",
            }],
            classe_wrapper="mt-3 w-full break-inside-avoid",
        )

        lista_mats_str = _lista_mats_str(dados, mats)
        nome_lote = _nome_lote_unificado(dados, lista_mats_str)

        texto_inicial_declaracao_html = f"""
            <p>{abaixo_assinado}, {qualificacao_completa}, na qualidade de {legitimo_prop} dos imóveis rurais contíguos situados no município de <strong class="text-slate-900">{municipio_uf}</strong>, que formam a gleba contínua e unificada denominada <strong class="text-slate-900">{esc(prop_nome)}</strong>, constituída pelas matrículas abaixo descritas, {declara_v} sob as penas da lei, em especial as sanções previstas no art. 299 do Código Penal Brasileiro, que:</p>

            {tabela_glebas_html}
        """

    else:
        nome_lote = dados["mat"].get("denominacao") or prop_nome
        area_m_str = formatar_area_ha(dados["mat"].get("area_ha"))
        num_mat = _num_mat(dados["mat"])

        texto_inicial_declaracao_html = f"""
            <p>{abaixo_assinado}, {qualificacao_completa}, na qualidade de {legitimo_prop} do imóvel rural
                denominado <strong>{esc(nome_lote)}</strong>, com área registrada de <strong>{esc(area_m_str)} ha</strong>, localizado no
                município de {municipio_uf}, objeto da Matrícula nº <strong>{esc(num_mat)}</strong> do
                Registro de Imóveis da Comarca de {esc(comarca)}, {declara_v} sob as penas da lei, em especial as sanções
                previstas no art. 299 do Código Penal Brasileiro, que:</p>
        """

    grupos_ass: list[list[dict]] = []
    for o in owners:
        grupo = [{"nome": o.get("nome_completo"), "legenda": "Declarante Proprietário"}]
        if tem_conjuge(o):
            grupo.append({"nome": o.get("nome_conjuge"), "legenda": "Cônjuge Declarante"})
        grupos_ass.append(grupo)
    bloco_assinaturas = grade_assinaturas(
        grupos_ass,
        legenda_cls="text-[9.5px] text-slate-500 text-center font-medium mt-0.5",
    )

    template = carregar_template("declaracao_responsabilidade.html")
    return renderizar_template(template, {
        "nome_lote": nome_lote,
        "comarca": comarca,
        "qualificacao_completa": qualificacao_completa,
        "texto_inicial_declaracao_html": Html(texto_inicial_declaracao_html),
        "assumem_resp": assumem_resp,
        "cientes_resp": cientes_resp,
        "firmam_resp": firmam_resp,
        "municipio": _municipio(dados),
        "uf": _uf(dados),
        "data_extenso": obter_data_extenso(),
        "bloco_assinaturas": Html(bloco_assinaturas),
    })


# ── Laudo técnico ────────────────────────────────────────────────────────────────────────

def _fmt2(valor) -> str:
    return formatar_numero_br(valor, 2, vazio="-") if valor is not None else "-"


def gerar_laudo_tecnico_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "", equipamento: str = "") -> str:
    dados = obter_dados_comuns(lev_id, matricula_id)

    final_trt, data_trt_f = _trt_do_levantamento(dados, numero_trt, data_trt)

    proprietarios_str = " e ".join(o["nome_completo"] for o in dados["owners"]) or "_" * 30
    credencial_incra = valor_preenchido(dados["lev"].get("codigo_credenciado")) or "_" * 15
    endereco_prof = valor_preenchido(dados["lev"].get("endereco_profissional")) or "_" * 30
    equipamento_f = valor_preenchido(equipamento) or "Receptor GNSS Hi-Target V60 / RTK de Dupla Frequência (L1/L2)"
    municipio_uf = f"{esc(_municipio(dados))}/{esc(_uf(dados))}"

    mats = _mats(dados)
    desenho = dados.get("desenho")
    mat_desenho_id = dados.get("matricula_desenho_id") or matricula_id
    analise_sigef = _analisar_area_sigef(mats, dados.get("mat"), desenho=desenho)
    aviso_pendencias_html = _renderizar_banner_avisos(
        _avisos_area_sigef(analise_sigef),
        "Atenção (não impresso) — Área SIGEF pendente ou divergente:",
    )

    if len(mats) > 1:
        prop_nome = valor_preenchido(dados["prop"].get("nome_propriedade")) or "_____"
        area_total_medida_str = formatar_area_ha(analise_sigef["area_efetiva"])
        area_total_reg_str = formatar_area_ha(_area_total(mats))
        dados_resumo = []
        mats_ids = []
        for m in mats:
            mats_ids.append(m["id"])
            if analise_sigef["eh_unificada"]:
                celula_sigef = "Unificada"
            else:
                v_sigef_m = _valor_sigef_positivo(m)
                celula_sigef = (
                    f"{formatar_area_ha(v_sigef_m)} ha"
                    if v_sigef_m is not None
                    else f"{formatar_area_ha(m.get('area_ha'))} ha (reg.)"
                )
            dados_resumo.append({
                "denominacao": m.get("denominacao") or prop_nome,
                "matricula": _num_mat(m),
                "area_reg": f"{formatar_area_ha(m.get('area_ha'))} ha",
                "area_sigef": celula_sigef,
                "comarca": m.get("cri_comarca") or dados["prop"]["municipio"],
            })

        if analise_sigef["area_sigef"] is None:
            rotulo_col_sigef = "Área Total (Sem SIGEF — Reg.)"
            trecho_area_laudo = (
                f"perfazendo a área total registrada de <strong>{esc(area_total_medida_str)} ha</strong> "
                "(Área SIGEF não informada)"
            )
        elif analise_sigef["usou_fallback_registrada"]:
            rotulo_col_sigef = "Área Medida (SIGEF / Reg.)"
            trecho_area_laudo = (
                f"perfazendo a área total estimada de <strong>{esc(area_total_medida_str)} ha</strong> "
                "(com área registrada substituta onde a Área SIGEF não foi informada)"
            )
        else:
            rotulo_col_sigef = "Área Medida (SIGEF)"
            trecho_area_laudo = f"perfazendo a área total medida (SIGEF) de <strong>{esc(area_total_medida_str)} ha</strong>"

        tabela_resumo_html = renderizar_tabela_documento(
            [
                {"id": "denominacao", "rotulo": "Denominação (Gleba)"},
                {"id": "matricula", "rotulo": "Matrícula", "alinhamento": "centro", "quebrarLinha": False},
                {"id": "area_reg", "rotulo": "Área Registrada", "alinhamento": "direita", "quebrarLinha": False},
                {"id": "area_sigef", "rotulo": rotulo_col_sigef, "alinhamento": "direita", "quebrarLinha": False},
                {"id": "comarca", "rotulo": "Comarca / CRI"},
            ],
            dados_resumo,
            rodape=[{
                "denominacao": "Total",
                "matricula": f"{len(mats)} matrículas",
                "area_reg": f"{area_total_reg_str} ha",
                "area_sigef": f"{area_total_medida_str} ha",
                "comarca": "",
            }],
            classe_wrapper="mt-3 w-full break-inside-avoid",
        )

        lista_mats_str = _lista_mats_str(dados, mats)
        nome_lote = _nome_lote_unificado(dados, lista_mats_str)

        texto_inicial_laudo_html = f"""
            <p>O presente Laudo Técnico tem por objetivo descrever e justificar as operações de campo e escritório
                realizadas para o Georreferenciamento e Retificação Territorial do perímetro unificado da propriedade denominada
                <strong>{esc(prop_nome)}</strong>, formada pelos imóveis rurais pertencentes a
                <strong>{esc(proprietarios_str)}</strong>, localizados no município de {municipio_uf}, {trecho_area_laudo}, conforme detalhado a seguir:</p>

            {tabela_resumo_html}
        """

        cabecalho_tabela_html = ""

        des_id = dados.get("desenho_id")
        if des_id is not None:
            rows_pontos = execute_query(
                """
                SELECT codigo_completo, norte, este, altitude, lat, lon, tipo_ponto, numero
                FROM banco_pontos
                WHERE levantamento_id = ? AND desenho_id = ?
                ORDER BY tipo_ponto, numero
                """,
                params=(lev_id, des_id),
                fetch_all=True
            )
        else:
            placeholders = ",".join(["?"] * len(mats_ids))
            rows_pontos = execute_query(
                f"""
                SELECT codigo_completo, norte, este, altitude, lat, lon, tipo_ponto, numero
                FROM banco_pontos
                WHERE levantamento_id = ? AND matricula_id IN ({placeholders})
                ORDER BY tipo_ponto, numero
                """,
                params=[lev_id] + mats_ids,
                fetch_all=True
            )

    else:
        nome_lote = dados["mat"].get("denominacao") or dados["prop"]["nome_propriedade"]
        area_m_str = formatar_area_ha(analise_sigef["area_efetiva"])
        num_mat = _num_mat(dados["mat"])
        trecho_area_ind = (
            f"com área registrada de <strong>{esc(area_m_str)} ha</strong> (Área SIGEF não informada)"
            if analise_sigef["usou_fallback_registrada"]
            else f"com área total medida (SIGEF) de <strong>{esc(area_m_str)} ha</strong>"
        )

        texto_inicial_laudo_html = f"""
            <p>O presente Laudo Técnico tem por objetivo descrever e justificar as operações de campo e escritório
                realizadas para o Georreferenciamento e Retificação Territorial do imóvel rural
                <strong>{esc(nome_lote)}</strong>, {trecho_area_ind}, pertencente a
                <strong>{esc(proprietarios_str)}</strong>, localizado no município de {municipio_uf}, sob a Matrícula nº
                <strong>{esc(num_mat)}</strong>.
            </p>
        """

        cabecalho_tabela_html = ""

        des_id = dados.get("desenho_id")
        if des_id is not None:
            rows_pontos = execute_query(
                "SELECT codigo_completo, norte, este, altitude, lat, lon, tipo_ponto, numero FROM banco_pontos WHERE levantamento_id = ? AND desenho_id = ? ORDER BY tipo_ponto, numero",
                params=(lev_id, des_id),
                fetch_all=True
            )
        else:
            rows_pontos = execute_query(
                "SELECT codigo_completo, norte, este, altitude, lat, lon, tipo_ponto, numero FROM banco_pontos WHERE levantamento_id = ? AND matricula_id = ? ORDER BY tipo_ponto, numero",
                params=(lev_id, mat_desenho_id),
                fetch_all=True
            )

    from services.processamento.geoprocessamento import calcular_zona_utm_segura
    from utils.transformer_cache import get_transformer

    zona_utm = 22
    row_lon = execute_query(
        """
        SELECT AVG(COALESCE(lon_corrigido, lon)) as avg_lon 
        FROM pontos 
        WHERE levantamento_id = ? AND origem_homologada = 1
          AND (lon IS NOT NULL OR lon_corrigido IS NOT NULL) 
          AND (lon != 0.0 OR lon_corrigido != 0.0)
        """,
        params=(lev_id,),
        fetch_one=True
    )
    if row_lon and row_lon["avg_lon"] is not None:
        try:
            zona_utm = calcular_zona_utm_segura(float(row_lon["avg_lon"]))
        except Exception:
            zona_utm = 22

    meridiano_central = abs(6 * zona_utm - 183)
    epsg_utm = 31960 + zona_utm
    transformer_utm_sirgas = None

    pontos_list = [dict(p) for p in rows_pontos]
    total_pontos = len(pontos_list)
    dados_pontos = []
    for p in pontos_list:
        lat_val, lon_val = p.get("lat"), p.get("lon")
        if (lat_val is None or lon_val is None) and p.get("este") is not None and p.get("norte") is not None:
            try:
                if transformer_utm_sirgas is None:
                    transformer_utm_sirgas = get_transformer(f"epsg:{epsg_utm}", "epsg:4674", always_xy=True)
                lon_val, lat_val = transformer_utm_sirgas.transform(float(p["este"]), float(p["norte"]))
            except Exception:
                lat_val, lon_val = None, None
        dados_pontos.append({
            "vertice": p["codigo_completo"],
            "tipo": p["tipo_ponto"],
            "este": _fmt2(p["este"]),
            "norte": _fmt2(p["norte"]),
            "altitude": _fmt2(p["altitude"]),
            "latitude": formatar_coord_gms(lat_val),
            "longitude": formatar_coord_gms(lon_val),
        })

    tabela_pontos_html = renderizar_tabela_documento(
        [
            {"id": "vertice", "rotulo": "Vértice", "quebrarLinha": False},
            {"id": "tipo", "rotulo": "Tipo", "alinhamento": "centro", "quebrarLinha": False},
            {"id": "este", "rotulo": "Este (X)", "alinhamento": "direita", "tipo": "numero", "quebrarLinha": False},
            {"id": "norte", "rotulo": "Norte (Y)", "alinhamento": "direita", "tipo": "numero", "quebrarLinha": False},
            {"id": "altitude", "rotulo": "Altitude (Z)", "alinhamento": "direita", "tipo": "numero", "quebrarLinha": False},
            {"id": "latitude", "rotulo": "Latitude", "alinhamento": "direita", "quebrarLinha": False},
            {"id": "longitude", "rotulo": "Longitude", "alinhamento": "direita", "quebrarLinha": False},
        ],
        dados_pontos,
        rodape=[{
            "vertice": "Total",
            "tipo": f"{total_pontos} vértice(s)",
            "este": "",
            "norte": "",
            "altitude": "",
            "latitude": "",
            "longitude": "",
        }] if dados_pontos else None,
        texto_vazio="Nenhum ponto homologado registrado no banco deste levantamento.",
    )
    formacao_prof = valor_preenchido(dados["lev"].get("formacao_profissional")) or "Responsável Técnico"

    rotulo_pontos = "ponto" if total_pontos == 1 else "pontos"

    motivo_retificacao_html = (
        "<p>O presente procedimento de retificação de registro imobiliário e georreferenciamento decorre da "
        "necessidade de atendimento à obrigatoriedade legal instituída pela <strong>Lei nº 10.267/2001</strong> e "
        "pelo <strong>Decreto nº 4.449/2002</strong>, bem como pela <strong>Lei nº 6.015/1973 (art. 213)</strong>, "
        "visando à certificação do perímetro junto ao INCRA/SIGEF e à atualização técnica da descrição tabular do imóvel. "
        "A matrícula originária apresentava descrição perimetral sem amarração geodésica oficial ao Sistema Geodésico "
        "Brasileiro (SIRGAS 2000), tornando necessária a definição precisa dos vértices, coordenadas, azimutes, "
        "distâncias e confrontações atuais. Eventuais diferenças apuradas entre as dimensões históricas constantes no "
        "registro e o levantamento georreferenciado decorrem exclusivamente do maior rigor técnico e precisão dos "
        "equipamentos GNSS contemporâneos em substituição aos métodos topográficos antigos, permanecendo integralmente "
        "preservadas as divisas físicas consolidadas.</p>"
    )

    template = carregar_template("laudo_tecnico.html")
    return renderizar_template(template, {
        "aviso_pendencias_html": Html(aviso_pendencias_html),
        "nome_lote": nome_lote,
        "texto_inicial_laudo_html": Html(texto_inicial_laudo_html),
        "motivo_retificacao_html": Html(motivo_retificacao_html),
        "cabecalho_tabela_html": Html(cabecalho_tabela_html),
        "proprietarios_str": proprietarios_str,
        "municipio": _municipio(dados),
        "uf": _uf(dados),
        "equipamento_f": equipamento_f,
        "total_pontos": total_pontos,
        "rotulo_pontos": rotulo_pontos,
        "tabela_pontos_html": Html(tabela_pontos_html),
        "credencial_incra": credencial_incra,
        "final_trt": final_trt,
        "data_trt_f": data_trt_f,
        "data_extenso": obter_data_extenso(),
        "nome_prof": _nome_prof(dados),
        "conselho_exibicao": _conselho_exibicao(dados),
        "endereco_prof": endereco_prof,
        "formacao_prof": formacao_prof,
        "zona_utm": str(zona_utm),
        "meridiano_central": str(meridiano_central),
        "epsg_utm": str(epsg_utm),
    })


# ── Termo de responsabilidade técnica SIGEF ──────────────────────────────────────────

def gerar_termo_responsabilidade_sigef_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "") -> str:
    """Gera o HTML correspondente ao Termo de Responsabilidade Técnica SIGEF"""
    dados = obter_dados_comuns(lev_id, matricula_id)

    final_trt, _data_trt_f = _trt_do_levantamento(dados, numero_trt, data_trt)  # valida a data informada (422)

    lacuna_prof = "_" * 20
    formacao_prof = valor_preenchido(dados["lev"].get("formacao_profissional")) or "Responsável Técnico"
    rg_prof_raw = valor_preenchido(dados["lev"].get("rg_profissional"))
    if rg_prof_raw:
        rg_prof = formatar_rg(rg_prof_raw)
        clausula_docs_prof = Html(f'portador da Cédula de Identidade RG nº <strong class="text-slate-900">{esc(rg_prof)}</strong> e CPF nº <strong class="text-slate-900">{esc(formatar_cpf(dados["lev"].get("cpf_profissional")) or lacuna_prof)}</strong>')
    else:
        rg_prof = ""
        clausula_docs_prof = Html(f'inscrito no CPF sob o nº <strong class="text-slate-900">{esc(formatar_cpf(dados["lev"].get("cpf_profissional")) or lacuna_prof)}</strong>')
    cpf_prof = formatar_cpf(dados["lev"].get("cpf_profissional")) or lacuna_prof
    end_residencial_prof = valor_preenchido(dados["lev"].get("endereco_residencial_profissional")) or lacuna_prof
    end_comercial_prof = valor_preenchido(dados["lev"].get("endereco_profissional")) or lacuna_prof
    credencial_incra = valor_preenchido(dados["lev"].get("codigo_credenciado")) or lacuna_prof

    municipio_cartorio = valor_preenchido(dados["mat"].get("cri_comarca")) or _municipio(dados)

    mats = _mats(dados)
    desenho = dados.get("desenho")
    analise_sigef = _analisar_area_sigef(mats, dados.get("mat"), desenho=desenho)
    aviso_pendencias_html = _renderizar_banner_avisos(
        _avisos_area_sigef(analise_sigef),
        "Atenção (não impresso) — Área SIGEF pendente ou divergente:",
    )

    if len(mats) > 1:
        prop_nome = valor_preenchido(dados["prop"].get("nome_propriedade")) or "_____"
        codigos_sigef = _codigos_sigef(mats, desenho=desenho)
        area_total_str = formatar_area_ha(analise_sigef["area_efetiva"], 2)
        nome_lote = _nome_lote_unificado(dados, _lista_mats_str(dados, mats))

        if len(codigos_sigef) <= 1:
            codigo_unico = codigos_sigef[0] if codigos_sigef else "_" * 20
            dados_glebas = [
                {
                    "denominacao": m.get("denominacao") or prop_nome,
                    "matricula": _num_mat(m),
                    "area": f"{formatar_area_ha(m.get('area_ha'), 2)} ha",
                }
                for m in mats
            ]
            tabela_glebas_html = renderizar_tabela_documento(
                [
                    {"id": "denominacao", "rotulo": "Denominação (Gleba)"},
                    {"id": "matricula", "rotulo": "Matrícula Originária", "alinhamento": "centro", "quebrarLinha": False},
                    {"id": "area", "rotulo": "Área Registrada", "alinhamento": "direita", "quebrarLinha": False},
                ],
                dados_glebas,
                rodape=[{
                    "denominacao": "Total",
                    "matricula": f"{len(mats)} matrículas",
                    "area": f"{formatar_area_ha(_area_total(mats), 2)} ha",
                }],
                classe_wrapper="mt-3 w-full break-inside-avoid",
            )
            trecho_area_unif = (
                f"A área total registrada da gleba unificada (Área SIGEF não informada) sob responsabilidade técnica deste levantamento perfaz <strong class=\"text-slate-900\">{esc(area_total_str)} ha</strong>."
                if analise_sigef["usou_fallback_registrada"]
                else f"A área total certificada da gleba unificada sob responsabilidade técnica deste levantamento perfaz <strong class=\"text-slate-900\">{esc(area_total_str)} ha</strong>."
            )
            texto_declaracao_imoveis_html = f"""
                <p>
                    <strong>DECLARO</strong> que sou responsável técnico pelo Levantamento Geodésico executado
                    com fulcro no § 5º do art. 176 da Lei 6015/73 e Lei 10.267/01, Decretos 4.449/02 e
                    5.570/05, referente à gleba contínua e unificada denominada <strong class="text-slate-900">{esc(prop_nome)}</strong>,
                    localizada no município e comarca de <strong class="text-slate-900">{esc(municipio_cartorio)}</strong>,
                    através da emissão da Anotação de Responsabilidade Técnica – ART/TRT nº <strong class="text-slate-900">{esc(final_trt)}</strong>,
                    certificada no SIGEF sob o código <strong class="text-slate-900 font-mono">{esc(codigo_unico)}</strong>,
                    composta pelas matrículas originárias abaixo descritas:
                </p>

                {tabela_glebas_html}

                <p class="mt-4">
                    {trecho_area_unif}
                </p>
            """
            rotulo_alvo_termo = "da gleba"
            rotulo_alvo_retificando = "da gleba ora retificanda"
            rotulo_o_imovel_retificando = "a gleba retificanda"
        else:
            dados_glebas = []
            for m in mats:
                v_sigef_m = _valor_sigef_positivo(m)
                celula_area = (
                    f"{formatar_area_ha(v_sigef_m, 2)} ha"
                    if v_sigef_m is not None
                    else f"{formatar_area_ha(m.get('area_ha'), 2)} ha (reg.)"
                )
                dados_glebas.append({
                    "denominacao": m.get("denominacao") or prop_nome,
                    "matricula": _num_mat(m),
                    "area": celula_area,
                    "sigef": valor_preenchido(m.get("georreferenciamento")) or "Não Certificado",
                })
            rotulo_col_area = (
                "Área (Sem SIGEF — Reg.)"
                if analise_sigef["area_sigef"] is None
                else ("Área (SIGEF / Reg.)" if analise_sigef["usou_fallback_registrada"] else "Área Certificada")
            )
            tabela_glebas_html = renderizar_tabela_documento(
                [
                    {"id": "denominacao", "rotulo": "Denominação (Gleba)"},
                    {"id": "matricula", "rotulo": "Matrícula Originária", "alinhamento": "centro", "quebrarLinha": False},
                    {"id": "area", "rotulo": rotulo_col_area, "alinhamento": "direita", "quebrarLinha": False},
                    {"id": "sigef", "rotulo": "Certificação SIGEF (Código)", "alinhamento": "centro"},
                ],
                dados_glebas,
                rodape=[{
                    "denominacao": "Total",
                    "matricula": f"{len(mats)} matrículas",
                    "area": f"{area_total_str} ha",
                    "sigef": f"{len(codigos_sigef)} certificações",
                }],
                classe_wrapper="mt-3 w-full break-inside-avoid",
            )
            if analise_sigef["area_sigef"] is None:
                trecho_area_mult = (
                    f"A área total registrada (Área SIGEF não informada) sob responsabilidade técnica deste levantamento perfaz "
                    f"<strong class=\"text-slate-900\">{esc(area_total_str)} ha</strong>."
                )
            elif analise_sigef["usou_fallback_registrada"]:
                trecho_area_mult = (
                    f"A área total apurada (com uso parcial de área registrada onde a Área SIGEF não foi informada) sob responsabilidade técnica deste levantamento perfaz "
                    f"<strong class=\"text-slate-900\">{esc(area_total_str)} ha</strong>."
                )
            else:
                trecho_area_mult = (
                    f"A área total certificada sob responsabilidade técnica deste levantamento perfaz "
                    f"<strong class=\"text-slate-900\">{esc(area_total_str)} ha</strong>."
                )
            texto_declaracao_imoveis_html = f"""
                <p>
                    <strong>DECLARO</strong> que sou responsável técnico pelo Levantamento Geodésico executado
                    com fulcro no § 5º do art. 176 da Lei 6015/73 e Lei 10.267/01, Decretos 4.449/02 e
                    5.570/05, dos imóveis rurais localizados no município e comarca de
                    <strong class="text-slate-900">{esc(municipio_cartorio)}</strong>, através da emissão da Anotação de Responsabilidade Técnica – ART/TRT nº
                    <strong class="text-slate-900">{esc(final_trt)}</strong>, caracterizados conforme detalhado a seguir:
                </p>

                {tabela_glebas_html}

                <p class="mt-4">
                    {trecho_area_mult}
                </p>
            """
            rotulo_alvo_termo = "dos imóveis"
            rotulo_alvo_retificando = "dos imóveis ora retificandos"
            rotulo_o_imovel_retificando = "os imóveis retificandos"
    else:
        nome_lote = dados["mat"].get("denominacao") or dados["prop"]["nome_propriedade"]
        num_mat = _num_mat(dados["mat"])
        georreferenciamento = valor_preenchido(dados["mat"].get("georreferenciamento")) or "_" * 20
        area_ha_str = formatar_area_ha(analise_sigef["area_efetiva"], 2)
        trecho_area_ind_termo = (
            f'e área registrada em <strong class="text-slate-900">{esc(area_ha_str)} ha</strong> (Área SIGEF não informada)'
            if analise_sigef["usou_fallback_registrada"]
            else f'e área certificada em <strong class="text-slate-900">{esc(area_ha_str)} ha</strong>'
        )

        texto_declaracao_imoveis_html = f"""
            <p>
                <strong>DECLARO</strong> que sou responsável técnico pelo Levantamento Geodésico executado
                com fulcro no § 5º do art. 176 da Lei 6015/73 e Lei 10.267/01, Decretos 4.449/02 e
                5.570/05, do imóvel rural <strong class="text-slate-900">{esc(nome_lote)}</strong>,
                matrícula nº <strong class="text-slate-900">{esc(num_mat)}</strong>, localizado no município e comarca de
                <strong class="text-slate-900">{esc(municipio_cartorio)}</strong>, através da emissão da Anotação de Responsabilidade Técnica – ART/TRT nº
                <strong class="text-slate-900">{esc(final_trt)}</strong>, certificação da parcela nº
                <strong class="text-slate-900 font-mono">{esc(georreferenciamento)}</strong> {trecho_area_ind_termo}.
            </p>
        """
        rotulo_alvo_termo = "do imóvel"
        rotulo_alvo_retificando = "do imóvel ora retificando"
        rotulo_o_imovel_retificando = "o imóvel retificando"

    template = carregar_template("termo_responsabilidade_sigef.html")
    return renderizar_template(template, {
        "aviso_pendencias_html": Html(aviso_pendencias_html),
        "nome_lote": nome_lote,
        "nome_prof": _nome_prof(dados),
        "formacao_prof": formacao_prof,
        "conselho_exibicao": _conselho_exibicao(dados),
        "clausula_docs_prof": clausula_docs_prof,
        "rg_prof": rg_prof,
        "cpf_prof": cpf_prof,
        "end_residencial_prof": end_residencial_prof,
        "end_comercial_prof": end_comercial_prof,
        "credencial_incra": credencial_incra,
        "texto_declaracao_imoveis_html": Html(texto_declaracao_imoveis_html),
        "rotulo_alvo_termo": rotulo_alvo_termo,
        "rotulo_alvo_retificando": rotulo_alvo_retificando,
        "rotulo_o_imovel_retificando": rotulo_o_imovel_retificando,
        "municipio": _municipio(dados),
        "uf": _uf(dados),
        "data_hoje_extenso": obter_data_extenso(),
    })


def gerar_manual_proprietario_html(lev_id: int, matricula_id: int) -> str:
    """Gera o HTML correspondente ao Manual do Proprietário Pós-Georreferenciamento"""
    dados = obter_dados_comuns(lev_id, matricula_id)

    formacao_prof = valor_preenchido(dados["lev"].get("formacao_profissional")) or "Responsável Técnico"
    municipio_cartorio = valor_preenchido(dados["mat"].get("cri_comarca")) or _municipio(dados)

    mats = _mats(dados)
    if len(mats) > 1:
        lista_mats_str = _lista_mats_str(dados, mats)
        rotulo_mat = dados.get("rotulo_matricula") or "Matrículas"
        nome_lote = f"{dados['prop']['nome_propriedade']} ({rotulo_mat}: {lista_mats_str})"
    else:
        nome_lote = dados["mat"].get("denominacao") or dados["prop"]["nome_propriedade"]

    rows_mats_prop = execute_query(
        "SELECT id, desenho_id FROM matriculas WHERE propriedade_id = ?",
        params=(dados["prop"]["id"],),
        fetch_all=True,
    )
    poligonos_distintos = {
        r["desenho_id"] if r["desenho_id"] is not None else f"mat_{r['id']}"
        for r in (rows_mats_prop or [])
    }
    if len(poligonos_distintos) > 1:
        intro_estrutura_html = (
            "Como a sua propriedade é composta por mais de um polígono (áreas/glebas separadas), a sua documentação foi organizada em "
            "<strong>duas levas estratégicas</strong> para facilitar a apresentação no Cartório de Registro de Imóveis (CRI) de "
            f"<strong class=\"text-white\">{esc(municipio_cartorio)}</strong>. Este manual vai ajudar você a entender cada papel e o passo a passo para o registro."
        )
    elif len(mats) > 1:
        intro_estrutura_html = (
            "Como as matrículas da sua propriedade formam uma <strong>gleba contínua e unificada em um único polígono</strong>, a sua documentação foi organizada em "
            "<strong>duas levas</strong> (documentos gerais do processo e documentos técnicos do perímetro unificado) para facilitar a apresentação no Cartório de Registro de Imóveis (CRI) de "
            f"<strong class=\"text-white\">{esc(municipio_cartorio)}</strong>. Este manual vai ajudar você a entender cada papel e o passo a passo para o registro."
        )
    else:
        intro_estrutura_html = (
            "A documentação do seu imóvel foi organizada em <strong>duas levas</strong> (documentos gerais do processo e documentos técnicos da área medida) "
            "para facilitar a apresentação no Cartório de Registro de Imóveis (CRI) de "
            f"<strong class=\"text-white\">{esc(municipio_cartorio)}</strong>. Este manual vai ajudar você a entender cada papel e o passo a passo para o registro."
        )

    template = carregar_template("manual_proprietario.html")
    return renderizar_template(template, {
        "nome_lote": nome_lote,
        "intro_estrutura_html": Html(intro_estrutura_html),
        "nome_prof": _nome_prof(dados),
        "formacao_prof": formacao_prof,
        "conselho_exibicao": _conselho_exibicao(dados),
        "municipio_cartorio": municipio_cartorio,
        "municipio": _municipio(dados),
        "uf": _uf(dados),
    })


# ── Mapas (Leaflet) ──────────────────────────────────────────────────────────────────────

# Segundos até avisar que os tiles de satélite não carregaram (o loader não some mais "no chute" após 1,5 s).
TIMEOUT_TILES_MS = 8000


def gerar_js_inicializacao_mapas(lista_mapas_data: list[dict]) -> str:
    """Gera a tag <script> que inicializa os mapas Leaflet com imagens de satélite do Google.
    O indicador de carregamento só some quando os tiles carregam (evento `load` da camada); se não vierem em
    ~8 s (sem internet/bloqueio), um aviso visível só na tela alerta para NÃO imprimir o mapa em branco."""
    mapas_json = json_para_script(lista_mapas_data)

    js_code = f"""
<script>
    document.addEventListener("DOMContentLoaded", function() {{
        const mapasData = {mapas_json};
        const TIMEOUT_TILES_MS = {TIMEOUT_TILES_MS};

        function avisoMapa(m, texto) {{
            const loader = document.getElementById("loader_" + m.id);
            if (loader) loader.style.display = "none";
            const box = document.getElementById(m.id);
            if (!box || box.querySelector("[data-aviso-mapa]")) return;
            const aviso = document.createElement("div");
            aviso.setAttribute("data-aviso-mapa", "1");
            aviso.className = "no-print";
            aviso.style.cssText = "position:absolute;top:0;left:0;right:0;z-index:1001;background:#fef2f2;color:#991b1b;border-bottom:2px solid #f87171;padding:8px 12px;font:bold 12px sans-serif;text-align:center";
            aviso.textContent = texto;
            box.appendChild(aviso);
        }}

        function pontoDentroRect(p, r) {{
            return p.x >= r.x1 && p.x <= r.x2 && p.y >= r.y1 && p.y <= r.y2;
        }}

        function segsIntersect(a, b, c, d) {{
            function ccw(p1, p2, p3) {{
                return (p3.y - p1.y) * (p2.x - p1.x) > (p2.y - p1.y) * (p3.x - p1.x);
            }}
            return (ccw(a, c, d) !== ccw(b, c, d)) && (ccw(a, b, c) !== ccw(a, b, d));
        }}

        function segIntersectaRect(p1, p2, r) {{
            if (Math.max(p1.x, p2.x) < r.x1 || Math.min(p1.x, p2.x) > r.x2 ||
                Math.max(p1.y, p2.y) < r.y1 || Math.min(p1.y, p2.y) > r.y2) {{
                return false;
            }}
            if (pontoDentroRect(p1, r) || pontoDentroRect(p2, r)) {{
                return true;
            }}
            const tl = {{ x: r.x1, y: r.y1 }};
            const tr = {{ x: r.x2, y: r.y1 }};
            const br = {{ x: r.x2, y: r.y2 }};
            const bl = {{ x: r.x1, y: r.y2 }};
            return segsIntersect(p1, p2, tl, tr) ||
                   segsIntersect(p1, p2, tr, br) ||
                   segsIntersect(p1, p2, br, bl) ||
                   segsIntersect(p1, p2, bl, tl);
        }}

        function expandirRect(r, pad) {{
            return {{ x1: r.x1 - pad, y1: r.y1 - pad, x2: r.x2 + pad, y2: r.y2 + pad }};
        }}

        function areaSobreposicao(r1, r2) {{
            const ox = Math.max(0, Math.min(r1.x2, r2.x2) - Math.max(r1.x1, r2.x1));
            const oy = Math.max(0, Math.min(r1.y2, r2.y2) - Math.max(r1.y1, r2.y1));
            return ox * oy;
        }}

        function medirCaixaTooltip(container, texto) {{
            const probe = document.createElement("div");
            probe.className = "leaflet-tooltip custom-tooltip";
            probe.style.cssText = "position:absolute;visibility:hidden;pointer-events:none;top:-9999px;left:-9999px;";
            probe.textContent = texto;
            container.appendChild(probe);
            const w = probe.offsetWidth || (texto.length * 5.5 + 14);
            const h = probe.offsetHeight || 18;
            container.removeChild(probe);
            return {{ w: w, h: h }};
        }}

        mapasData.forEach(function(m) {{
            try {{
                if (typeof L === "undefined") {{
                    avisoMapa(m, "O mapa não carregou (biblioteca Leaflet indisponível: sem acesso à internet?). Não imprima esta página sem o mapa.");
                    return;
                }}

                const map = L.map(m.id, {{
                    zoomControl: false,
                    attributionControl: false,
                    fadeAnimation: false,
                    zoomAnimation: false
                }});

                const googleSat = L.tileLayer('https://mt1.google.com/vt/lyrs=s&x={{x}}&y={{y}}&z={{z}}', {{
                    maxZoom: 20,
                    crossOrigin: true
                }});

                googleSat.addTo(map);

                if (m.poligono && m.poligono.length > 0) {{
                    L.polygon(m.poligono, {{
                        color: '#94a3b8',
                        fill: false,
                        weight: 1.5,
                        dashArray: '4, 4'
                    }}).addTo(map);
                }}

                const bounds = L.latLngBounds();
                if (m.lindeira && m.lindeira.length > 0) {{
                    m.lindeira.forEach(function(seg) {{
                        L.polyline(seg, {{
                            color: '#0284c7',
                            weight: 4.5,
                            lineCap: 'round',
                            lineJoin: 'round'
                        }}).addTo(map);
                        bounds.extend(seg[0]);
                        bounds.extend(seg[1]);
                    }});
                }}

                const pontosComRotulo = [];
                if (m.lindeira_pontos && m.lindeira_pontos.length > 0) {{
                    m.lindeira_pontos.forEach(function(pt) {{
                        const marker = L.circleMarker(pt.coords, {{
                            radius: 2.0,
                            color: '#0284c7',
                            fillColor: '#ffffff',
                            fillOpacity: 1.0,
                            weight: 1.5
                        }}).addTo(map);

                        if (pt.exibir_nome) {{
                            pontosComRotulo.push({{ pt: pt, marker: marker }});
                        }}
                    }});
                }}

                if (bounds.isValid()) {{
                    map.fitBounds(bounds, {{
                        padding: [40, 40],
                        maxZoom: 18
                    }});
                }} else if (m.poligono && m.poligono.length > 0) {{
                    map.fitBounds(m.poligono, {{
                        padding: [20, 20]
                    }});
                }}

                let labelLayers = [];
                function posicionarRotulosSemColisao() {{
                    labelLayers.forEach(function(layer) {{
                        if (map.hasLayer(layer)) map.removeLayer(layer);
                    }});
                    labelLayers = [];
                    pontosComRotulo.forEach(function(item) {{
                        if (item.marker.getTooltip()) item.marker.unbindTooltip();
                    }});

                    if (pontosComRotulo.length === 0) return;

                    const mapSize = map.getSize();
                    const container = map.getContainer();

                    const lindeiraSegsPx = (m.lindeira || []).map(function(seg) {{
                        return [map.latLngToContainerPoint(seg[0]), map.latLngToContainerPoint(seg[1])];
                    }});

                    const poligonoSegsPx = [];
                    if (m.poligono && m.poligono.length > 1) {{
                        const polyPts = m.poligono.map(function(c) {{ return map.latLngToContainerPoint(c); }});
                        for (let i = 0; i < polyPts.length; i++) {{
                            poligonoSegsPx.push([polyPts[i], polyPts[(i + 1) % polyPts.length]]);
                        }}
                    }}

                    const todosVerticesPx = (m.lindeira_pontos || []).map(function(p) {{
                        return map.latLngToContainerPoint(p.coords);
                    }});

                    const caixasFixadas = [];
                    const leaderLinesPx = [];

                    pontosComRotulo.forEach(function(item) {{
                        const p = map.latLngToContainerPoint(item.pt.coords);
                        const dim = medirCaixaTooltip(container, item.pt.nome);
                        const w = dim.w;
                        const h = dim.h;
                        const arrowH = 6;
                        const gapCardinal = 5;

                        const candidatos = [
                            {{
                                direction: 'top',
                                offset: [0, -gapCardinal],
                                leader: false,
                                distPenalty: 0,
                                cx: p.x,
                                cy: p.y - gapCardinal - arrowH - h / 2,
                                rect: {{ x1: p.x - w / 2, y1: p.y - gapCardinal - arrowH - h, x2: p.x + w / 2, y2: p.y - gapCardinal - arrowH }}
                            }},
                            {{
                                direction: 'bottom',
                                offset: [0, gapCardinal],
                                leader: false,
                                distPenalty: 1,
                                cx: p.x,
                                cy: p.y + gapCardinal + arrowH + h / 2,
                                rect: {{ x1: p.x - w / 2, y1: p.y + gapCardinal + arrowH, x2: p.x + w / 2, y2: p.y + gapCardinal + arrowH + h }}
                            }},
                            {{
                                direction: 'right',
                                offset: [gapCardinal, 0],
                                leader: false,
                                distPenalty: 1,
                                cx: p.x + gapCardinal + arrowH + w / 2,
                                cy: p.y,
                                rect: {{ x1: p.x + gapCardinal + arrowH, y1: p.y - h / 2, x2: p.x + gapCardinal + arrowH + w, y2: p.y + h / 2 }}
                            }},
                            {{
                                direction: 'left',
                                offset: [-gapCardinal, 0],
                                leader: false,
                                distPenalty: 1,
                                cx: p.x - gapCardinal - arrowH - w / 2,
                                cy: p.y,
                                rect: {{ x1: p.x - gapCardinal - arrowH - w, y1: p.y - h / 2, x2: p.x - gapCardinal - arrowH, y2: p.y + h / 2 }}
                            }}
                        ];

                        const gaps = [10, 20, 32, 46, 62];
                        const numAngulos = 16;
                        gaps.forEach(function(gap) {{
                            for (let k = 0; k < numAngulos; k++) {{
                                const ang = (k * 2 * Math.PI) / numAngulos;
                                const ux = Math.cos(ang);
                                const uy = Math.sin(ang);
                                const spanX = Math.abs(ux) > 1e-4 ? (w / 2) / Math.abs(ux) : 1e9;
                                const spanY = Math.abs(uy) > 1e-4 ? (h / 2) / Math.abs(uy) : 1e9;
                                const halfSpan = Math.min(spanX, spanY);
                                const cx = p.x + ux * (halfSpan + gap);
                                const cy = p.y + uy * (halfSpan + gap);
                                candidatos.push({{
                                    direction: 'center',
                                    offset: [Math.round(cx - p.x), Math.round(cy - p.y)],
                                    leader: true,
                                    distPenalty: 15 + gap * 1.5,
                                    cx: cx,
                                    cy: cy,
                                    rect: {{ x1: cx - w / 2, y1: cy - h / 2, x2: cx + w / 2, y2: cy + h / 2 }}
                                }});
                            }}
                        }});

                        let melhor = candidatos[0];
                        let menorCusto = Infinity;

                        candidatos.forEach(function(cand) {{
                            let custo = cand.distPenalty;
                            const r = cand.rect;

                            if (r.x1 < 6 || r.y1 < 6 || r.x2 > mapSize.x - 6 || r.y2 > mapSize.y - 6) {{
                                custo += 100000;
                            }}

                            const rCaixaPad = expandirRect(r, 4);
                            caixasFixadas.forEach(function(outra) {{
                                const area = areaSobreposicao(rCaixaPad, expandirRect(outra, 4));
                                if (area > 0) {{
                                    custo += 50000 + area * 100;
                                }}
                                if (cand.leader && segIntersectaRect(p, {{ x: cand.cx, y: cand.cy }}, expandirRect(outra, 2))) {{
                                    custo += 10000;
                                }}
                            }});

                            const rLindPad = expandirRect(r, 4);
                            lindeiraSegsPx.forEach(function(seg) {{
                                if (segIntersectaRect(seg[0], seg[1], rLindPad)) {{
                                    custo += 6000;
                                }}
                            }});

                            const rPolyPad = expandirRect(r, 3);
                            poligonoSegsPx.forEach(function(seg) {{
                                if (segIntersectaRect(seg[0], seg[1], rPolyPad)) {{
                                    custo += 1800;
                                }}
                            }});

                            const rVertPad = expandirRect(r, 5);
                            todosVerticesPx.forEach(function(vp) {{
                                const ehProprio = Math.abs(vp.x - p.x) < 1 && Math.abs(vp.y - p.y) < 1;
                                if (ehProprio && !cand.leader) return;
                                if (pontoDentroRect(vp, rVertPad)) {{
                                    custo += 4000;
                                }}
                            }});

                            leaderLinesPx.forEach(function(ll) {{
                                if (segIntersectaRect(ll[0], ll[1], rCaixaPad)) {{
                                    custo += 1200;
                                }}
                            }});

                            if (custo < menorCusto) {{
                                menorCusto = custo;
                                melhor = cand;
                            }}
                        }});

                        caixasFixadas.push(melhor.rect);

                        if (melhor.leader) {{
                            const destLatLng = map.containerPointToLatLng([melhor.cx, melhor.cy]);
                            const leaderLine = L.polyline([item.pt.coords, destLatLng], {{
                                color: '#0284c7',
                                weight: 1.2,
                                opacity: 0.85,
                                dashArray: '2, 2',
                                interactive: false
                            }}).addTo(map);
                            labelLayers.push(leaderLine);
                            leaderLinesPx.push([p, {{ x: melhor.cx, y: melhor.cy }}]);
                        }}

                        item.marker.bindTooltip(item.pt.nome, {{
                            permanent: true,
                            direction: melhor.direction,
                            className: melhor.leader ? 'custom-tooltip custom-tooltip-no-arrow' : 'custom-tooltip',
                            offset: melhor.offset
                        }});
                    }});
                }}

                posicionarRotulosSemColisao();
                map.on('zoomend', posicionarRotulosSemColisao);

                let tilesOk = 0;
                let tilesErro = 0;
                let concluido = false;
                googleSat.on('tileload', function() {{ tilesOk++; }});
                googleSat.on('tileerror', function() {{ tilesErro++; }});
                googleSat.on('load', function() {{
                    // 'load' dispara quando todos os tiles visíveis terminaram (com sucesso ou erro).
                    if (tilesOk === 0) {{
                        avisoMapa(m, "As imagens de satélite não carregaram (sem acesso à internet?). Não imprima o mapa em branco; recarregue a página.");
                        concluido = true;
                        return;
                    }}
                    concluido = true;
                    const loader = document.getElementById("loader_" + m.id);
                    if (loader) loader.style.display = "none";
                    if (tilesErro > 0) {{
                        avisoMapa(m, "Parte das imagens de satélite não carregou; confira o mapa antes de imprimir.");
                    }}
                }});

                setTimeout(function() {{
                    if (!concluido) {{
                        avisoMapa(m, "As imagens de satélite demoraram demais para carregar (sem acesso à internet?). Aguarde, recarregue a página e confira o mapa antes de imprimir.");
                    }}
                }}, TIMEOUT_TILES_MS);

            }} catch (e) {{
                console.error("Erro ao inicializar mapa " + m.id + ": ", e);
                avisoMapa(m, "Falha ao carregar o mapa. Não imprima esta página sem o croqui.");
            }}
        }});
    }});
</script>
    """
    return Html(js_code)


# ── Declaração de anuência para desmembramento ──────────────────────────────────────────

_RE_CNS = re.compile(r"^[0-9][0-9.\-\s]{0,19}$")


def _validar_cns(codigo_cns) -> str:
    """CNS é opcional; se informado, só dígitos (separadores '.', '-' e espaço são tolerados na digitação)."""
    texto = valor_preenchido(codigo_cns)
    if not texto:
        return ""
    if not _RE_CNS.match(texto):
        raise ErroDocumento("Código CNS inválido: informe apenas dígitos (ex.: 12345 ou 12.345-6).")
    return texto


def gerar_declaracao_anuencia_desmembramento_html(lev_id: int, matricula_id: int, codigo_cns: str = None, qtd_parcelas: int = 3) -> str:
    cns = _validar_cns(codigo_cns)
    qtd_parcelas_extenso = extenso_parcelas(qtd_parcelas)  # 2..20, senão ErroDocumento (422)

    dados = obter_dados_comuns(lev_id, matricula_id)

    qualificacoes = []
    generos = []
    for owner in dados["owners"]:
        qualif, info = qualificar_pessoa(_owner_texto(owner), rotulo_erro="O proprietário", destaque_docs=True)
        qualificacoes.append(qualif)
        generos.append(info["genero"])
        if info["casal"]:
            generos.append(info["genero_conjuge"])

    houve_casal = any(tem_conjuge(o) for o in dados["owners"])
    plural = len(qualificacoes) > 1 or houve_casal
    if qualificacoes:
        qualificacao_completa = Html("; e<br>".join(qualificacoes))
    else:
        qualificacao_completa = Html("_" * 50)
    gp = genero_plural(generos) if (plural and generos) else (generos[0] if generos else None)
    detentor = flex(gp, "detentores", "detentoras", "detentores(as)") if plural else flex(gp, "detentor", "detentora", "detentor(a)")
    pronome_inicial = "Nós" if plural else "Eu"

    mats = _mats(dados)
    codigo_incra = valor_preenchido(dados["prop"].get("codigo_ccir")) or valor_preenchido(dados["mat"].get("ccir")) or "_" * 20
    municipio_cartorio = _comarca(dados)
    uf_cartorio = _uf(dados)
    cns_str = f" (CNS: {esc(cns)})" if cns else ""

    if len(mats) > 1:
        nome_area = dados["prop"]["nome_propriedade"] or dados["mat"].get("denominacao") or "_____"
        lista_mats_str = _lista_mats_str(dados, mats)
        rotulo_mat = dados.get("rotulo_matricula") or "Matrículas nºs"
        trecho_mat = f'registrado sob as <strong class="text-slate-900">{esc(rotulo_mat)} {esc(lista_mats_str)}</strong>'
        cods_sigef = _codigos_sigef(mats)
        codigo_sigef_original = ", ".join(cods_sigef) or "_" * 36
    else:
        nome_area = dados["mat"].get("denominacao") or dados["prop"]["nome_propriedade"]
        num_mat = _num_mat(dados["mat"])
        trecho_mat = f'registrado sob a Matrícula nº <strong class="text-slate-900">{esc(num_mat)}</strong>'
        codigo_sigef_original = valor_preenchido(dados["mat"].get("georreferenciamento")) or "_" * 36

    texto_qualificacao_html = (
        f'{pronome_inicial}, {qualificacao_completa}, {detentor} do imóvel rural denominado <strong class="text-slate-900">{esc(nome_area)}</strong>, '
        f'Código SNCR/INCRA nº <strong class="text-slate-900">{esc(codigo_incra)}</strong>, {trecho_mat} no Cartório de Registro de Imóveis de '
        f'<strong class="text-slate-900">{esc(municipio_cartorio)}/{esc(uf_cartorio)}</strong>{cns_str},'
    )

    registro_prof = valor_preenchido(dados["lev"].get("registro_profissional")) or "_____"
    conselho_prof = valor_preenchido(dados["lev"].get("conselho_profissional")) or "CREA/CFTA"
    conselho_exibicao = f"{conselho_prof} sob o nº {registro_prof}"
    codigo_credenciado = valor_preenchido(dados["lev"].get("codigo_credenciado")) or "_____"

    mono = "text-[9.5px] text-slate-600 text-center font-medium mt-0.5 font-mono"
    grupos_ass: list[list[dict]] = []
    for owner in dados["owners"]:
        cpf_f = valor_preenchido(formatar_cpf(owner.get("cpf_cnpj"))) or "_" * 14
        grupo = [{"nome": owner.get("nome_completo"), "legenda": f"CPF: {cpf_f}"}]
        if tem_conjuge(owner):
            conj_cpf_f = valor_preenchido(formatar_cpf(owner.get("cpf_conjuge"))) or "_" * 14
            grupo.append({"nome": owner.get("nome_conjuge"), "legenda": f"CPF: {conj_cpf_f}"})
        grupos_ass.append(grupo)
    bloco_assinaturas = grade_assinaturas(grupos_ass, legenda_cls=mono)

    template = carregar_template("declaracao_anuencia_desmembramento.html")
    return renderizar_template(template, {
        "nome_lote": nome_area,
        "texto_qualificacao_html": Html(texto_qualificacao_html),
        "nome_profissional": _nome_prof(dados),
        "codigo_credenciado": codigo_credenciado,
        "conselho_exibicao": conselho_exibicao,
        "codigo_sigef_original": codigo_sigef_original,
        "qtd_parcelas_extenso": qtd_parcelas_extenso,
        "v_declaro_caps": "DECLARAMOS" if plural else "DECLARO",
        "v_estou_caps": "ESTAMOS DE ACORDO e AUTORIZAMOS EXPRESSAMENTE" if plural else "ESTOU DE ACORDO e AUTORIZO EXPRESSAMENTE",
        "v_declaro": "Declaramos" if plural else "Declaro",
        "v_assumo": "Assumimos" if plural else "Assumo",
        "municipio": _municipio(dados),
        "uf": _uf(dados),
        "data_extenso": obter_data_extenso(),
        "bloco_assinaturas": Html(bloco_assinaturas),
    })


# ── Requerimento de averbação de casamento ──────────────────────────────────────────────

def gerar_requerimento_averbacao_casamento_html(
    lev_id: int = None,
    matricula_id: int = None,
    cliente_id: int = None,
    params: dict = None
) -> str:
    """Gera o Requerimento de Averbação de Casamento perante o Cartório de Registro de Imóveis.
    Pode ser gerado com um levantamento ativo ou diretamente a partir de uma matrícula/propriedade cadastrada.

    Todo parâmetro de `params` alimenta o texto (data_celebracao, regime_bens, cartorio_civil, livro/folha/termo,
    matricula_certidao, pacto_antenupcial, alteracao_nome, numero_oficio, dados e documentos do cônjuge...).
    O que não for informado nem constar no cadastro vira linha de preenchimento: nunca é presumido.
    """
    if not matricula_id:
        raise ErroDocumento("O ID da matrícula é obrigatório para gerar o Requerimento de Averbação de Casamento.")

    params = params or {}
    dados = obter_dados_comuns(lev_id, matricula_id) if lev_id else obter_dados_matricula_sem_levantamento(matricula_id)
    owners = dados["owners"]
    if not owners:
        raise ErroDocumento("Nenhum proprietário/cliente encontrado para o imóvel.")

    # 1. Requerente: o cliente informado (deve pertencer ao imóvel) ou o único possível; ambíguo -> 422
    if cliente_id is not None:
        target_owner = next((o for o in owners if o.get("cliente_id") == cliente_id), None)
        if target_owner is None:
            raise ErroDocumento(f"O cliente {cliente_id} não é proprietário deste imóvel; escolha o requerente entre os proprietários.")
    elif len(owners) == 1:
        target_owner = owners[0]
    else:
        casados = [o for o in owners if tem_conjuge(o)]
        if len(casados) == 1:
            target_owner = casados[0]
        else:
            nomes = "; ".join(f"{o.get('nome_completo')} (cliente_id {o.get('cliente_id')})" for o in owners)
            raise ErroDocumento(
                "Há mais de um proprietário possível para o requerimento de averbação; informe cliente_id do requerente. "
                f"Proprietários: {nomes}."
            )

    # 2. Documentos adicionais / metadados do cliente e pessoa
    pessoa_id = target_owner.get("pessoa_id")
    cli_id = target_owner.get("cliente_id")

    orgao_rg_requerente = valor_preenchido(params.get("orgao_rg_requerente"))
    orgao_rg_conjuge = valor_preenchido(params.get("orgao_rg_conjuge"))
    certidao_matricula_db = None

    if pessoa_id:
        doc_rows = execute_query(
            "SELECT tipo_documento, numero, orgao_emissor, uf_emissor FROM cliente_documentos WHERE pessoa_id = ?",
            params=(pessoa_id,),
            fetch_all=True
        )
        for d in doc_rows:
            d_dict = dict(d)
            if d_dict.get("tipo_documento") in ("RG", "CIN") and not orgao_rg_requerente:
                oe = valor_preenchido(d_dict.get("orgao_emissor"))
                uf_e = valor_preenchido(d_dict.get("uf_emissor"))
                if oe or uf_e:
                    orgao_rg_requerente = f"{oe or '_____'}/{uf_e or '__'}"
            elif "CASAMENTO" in str(d_dict.get("tipo_documento", "")).upper():
                certidao_matricula_db = d_dict.get("numero")

    if cli_id and not certidao_matricula_db:
        meta_rows = execute_query(
            "SELECT chave, valor FROM cliente_metadados WHERE id_cliente = ?",
            params=(cli_id,),
            fetch_all=True
        )
        for m in meta_rows:
            m_dict = dict(m)
            if "casamento" in str(m_dict.get("chave", "")).lower():
                certidao_matricula_db = m_dict.get("valor")

    uf_txt = uf_exibicao(dados["prop"].get("uf"))
    municipio = _municipio(dados)
    orgao_rg_requerente = orgao_rg_requerente or "_____/__"
    orgao_rg_conjuge = orgao_rg_conjuge or "_____/__"

    # 3. Cabeçalho / Ofício do Cartório de Registro de Imóveis
    comarca_cri = _comarca(dados)
    circunscricao_cri = valor_preenchido(dados["mat"].get("cri_circunscricao"))
    numero_oficio = valor_preenchido(params.get("numero_oficio"))

    if not numero_oficio and circunscricao_cri:
        nums = re.findall(r'\d+', circunscricao_cri)
        if nums:
            numero_oficio = nums[0]

    if numero_oficio:
        cabecalho_oficial_cartorio = f"ILMO. SR. OFICIAL DO {numero_oficio}º OFICIAL DE REGISTRO DE IMÓVEIS DA COMARCA DE {comarca_cri}/{uf_txt}"
    else:
        cabecalho_oficial_cartorio = f"ILMO. SR. OFICIAL DO REGISTRO DE IMÓVEIS DA COMARCA DE {comarca_cri}/{uf_txt}"

    # 4. Dados do Requerente
    g_req = genero_normalizado(target_owner.get("genero"))
    nome_requerente = valor_preenchido(target_owner.get("nome_completo")) or "_" * 30
    nacionalidade_requerente = flexionar_nacionalidade(target_owner.get("nacionalidade"), g_req)
    profissao_requerente = valor_preenchido(target_owner.get("profissao")) or "_" * 20
    rg_req_raw = valor_preenchido(target_owner.get("rg_ie"))
    orgao_req_eff = orgao_rg_requerente if orgao_rg_requerente and orgao_rg_requerente != "_____/__" else ""
    if not orgao_req_eff:
        oe_t, uf_t = valor_preenchido(target_owner.get("rg_orgao")), valor_preenchido(target_owner.get("rg_uf"))
        if oe_t and uf_t:
            orgao_req_eff = f"{oe_t}/{uf_t}"
        elif oe_t or uf_t:
            orgao_req_eff = oe_t or uf_t
    rg_requerente, req_eh_cin = formatar_documento_identidade(rg_req_raw, target_owner.get("cpf_cnpj"))
    cpf_requerente = formatar_cpf(target_owner.get("cpf_cnpj")) or "_" * 14
    inscrito_req = flex(g_req, "inscrito", "inscrita", "inscrito(a)")
    portador_req = flex(g_req, "portador", "portadora", "portador(a)")
    if rg_requerente:
        orgao_uf_txt = f", órgão expedidor {esc(orgao_req_eff)}" if orgao_req_eff else ""
        documentos_requerente = Html(f"{portador_req} da {_rotulo_identidade(req_eh_cin)} nº <strong>{esc(rg_requerente)}</strong>{orgao_uf_txt}, {inscrito_req} no CPF/MF sob o nº <strong>{esc(cpf_requerente)}</strong>")
    else:
        documentos_requerente = Html(f"{inscrito_req} no CPF/MF sob o nº <strong>{esc(cpf_requerente)}</strong>")

    endereco_completo_requerente = domicilio_do_proprietario(target_owner) or "_" * 40
    telefone_requerente = valor_preenchido(target_owner.get("telefone")) or "(não informado)"
    email_requerente = valor_preenchido(target_owner.get("email")) or "(não informado)"

    # 5. Dados do Cônjuge (parâmetro > cadastro > lacuna)
    gc = genero_conjuge_efetivo(target_owner.get("genero_conjuge"), g_req)
    nome_conjuge = valor_preenchido(params.get("nome_conjuge")) or valor_preenchido(target_owner.get("nome_conjuge")) or "_" * 30
    nacionalidade_conjuge = flexionar_nacionalidade(
        valor_preenchido(params.get("nacionalidade_conjuge")) or target_owner.get("nacionalidade_conjuge"), gc
    )
    profissao_conjuge = valor_preenchido(params.get("profissao_conjuge")) or valor_preenchido(target_owner.get("profissao_conjuge")) or "_" * 20
    rg_conj_raw = valor_preenchido(params.get("rg_conjuge")) or valor_preenchido(target_owner.get("rg_conjuge"))
    cpf_conj_raw = valor_preenchido(params.get("cpf_conjuge")) or target_owner.get("cpf_conjuge")
    orgao_conj_eff = orgao_rg_conjuge if orgao_rg_conjuge and orgao_rg_conjuge != "_____/__" else ""
    if not orgao_conj_eff:
        oe_c, uf_c = valor_preenchido(target_owner.get("rg_orgao_conjuge")), valor_preenchido(target_owner.get("rg_uf_conjuge"))
        if oe_c and uf_c:
            orgao_conj_eff = f"{oe_c}/{uf_c}"
        elif oe_c or uf_c:
            orgao_conj_eff = oe_c or uf_c
    rg_conjuge, conj_eh_cin = formatar_documento_identidade(rg_conj_raw, cpf_conj_raw)
    cpf_conjuge = formatar_cpf(cpf_conj_raw) or "_" * 14
    inscrito_conj = flex(gc, "inscrito", "inscrita", "inscrito(a)")
    portador_conj = flex(gc, "portador", "portadora", "portador(a)")
    if rg_conjuge:
        orgao_uf_c_txt = f", órgão expedidor {esc(orgao_conj_eff)}" if orgao_conj_eff else ""
        documentos_conjuge = Html(f"{portador_conj} da {_rotulo_identidade(conj_eh_cin)} nº <strong>{esc(rg_conjuge)}</strong>{orgao_uf_c_txt}, {inscrito_conj} no CPF/MF sob o nº <strong>{esc(cpf_conjuge)}</strong>")
    else:
        documentos_conjuge = Html(f"{inscrito_conj} no CPF/MF sob o nº <strong>{esc(cpf_conjuge)}</strong>")
    endereco_conjuge = valor_preenchido(params.get("endereco_conjuge")) or "no mesmo endereço acima indicado"

    # 6. Qualidade do Proprietário e Matrícula
    qualidade_proprietario = "coproprietário(a)" if len(owners) > 1 else "proprietário(a)"
    numero_matricula = _num_mat(dados["mat"])

    # 7. Dados do Casamento
    data_celebracao = formatar_data_br(params.get("data_celebracao"), "Data de celebração do casamento")

    regime_informado = formatar_regime_bens_extenso(params.get("regime_bens")) or formatar_regime_bens_extenso(target_owner.get("regime_bens"))
    regime_bens = regime_informado or "_" * 22

    cartorio_registro_civil = valor_preenchido(params.get("cartorio_civil")) or "Oficial de Registro Civil das Pessoas Naturais de " + "_" * 25

    # Assento de casamento
    livro = valor_preenchido(params.get("livro"))
    folha = valor_preenchido(params.get("folha"))
    termo = valor_preenchido(params.get("termo"))
    mat_certidao = valor_preenchido(params.get("matricula_certidao")) or valor_preenchido(certidao_matricula_db)

    if mat_certidao:
        dados_assento_casamento = f"Matrícula nº {mat_certidao}"
    elif livro or folha or termo:
        dados_assento_casamento = f"Livro nº {livro or '___'}, Folha nº {folha or '___'}, Termo nº {termo or '___'}"
    else:
        dados_assento_casamento = "Livro nº ____, Folha nº ____, Termo nº ____ (ou Matrícula nº ________________________________)"

    # Pacto antenupcial: só se afirma "não houve" para o regime legal INFORMADO; sem regime, lacuna
    pacto_param = valor_preenchido(params.get("pacto_antenupcial"))
    if pacto_param:
        pacto_antenupcial = pacto_param
    elif regime_informado and "parcial" in regime_informado.lower():
        pacto_antenupcial = "Não houve, adotado regime legal (Comunhão Parcial de Bens)"
    elif regime_informado:
        pacto_antenupcial = (
            "Lavrado pelo Tabelionato de Notas de " + "_" * 20 + ", Livro ____, Folha ____, registrado no Registro de Imóveis sob nº ______"
        )
    else:
        pacto_antenupcial = "_" * 30 + " (informar, se houver pacto antenupcial)"

    alteracao_nome = valor_preenchido(params.get("alteracao_nome")) or "_" * 30 + " (informar se houve alteração de nome por ocasião do casamento)"

    # 8. Local, Data e Assinaturas
    cidade_uf_emissao = f"{municipio}/{uf_txt}"

    ass = dict(container="min-w-[260px] flex-1 max-w-[320px]", linha="mt-6 mb-2",
               nome_cls="text-xs font-bold text-slate-900 text-center uppercase tracking-wide",
               legenda_cls="text-[9px] text-slate-400 text-center uppercase tracking-wider font-semibold")
    bloco_assinaturas = grade_assinaturas([[
        {"nome": nome_requerente, "legenda": "Requerente", "linha_extra": f"CPF: {esc(cpf_requerente)}"},
        {"nome": nome_conjuge, "legenda": "Cônjuge", "linha_extra": f"CPF: {esc(cpf_conjuge)}"},
    ]], margem_topo="mt-8", **ass)

    tabela_casamento_html = renderizar_tabela_documento(
        [
            {"id": "campo", "rotulo": "Campo", "largura": "34%"},
            {"id": "valor", "rotulo": "Informação"},
        ],
        [
            {"campo": "Data da Celebração:", "valor": data_celebracao},
            {"campo": "Regime de Bens Adotado:", "valor": regime_bens},
            {"campo": "Cartório de Registro Civil:", "valor": cartorio_registro_civil},
            {"campo": "Dados do Assento de Casamento:", "valor": dados_assento_casamento},
            {"campo": "Pacto Antenupcial:", "valor": pacto_antenupcial},
            {"campo": "Alteração de Nome:", "valor": alteracao_nome},
        ],
        sem_cabecalho=True,
        classe_wrapper="mt-4 w-full break-inside-avoid",
    )

    template = carregar_template("requerimento_averbacao_casamento.html")
    return renderizar_template(template, {
        "cabecalho_oficial_cartorio": cabecalho_oficial_cartorio,
        "nome_requerente": nome_requerente,
        "nacionalidade_requerente": nacionalidade_requerente,
        "profissao_requerente": profissao_requerente,
        "documentos_requerente": documentos_requerente,
        "rg_requerente": rg_requerente,
        "orgao_uf_rg_requerente": orgao_rg_requerente,
        "cpf_requerente": cpf_requerente,
        "endereco_completo_requerente": endereco_completo_requerente,
        "telefone_requerente": telefone_requerente,
        "email_requerente": email_requerente,
        "nome_conjuge": nome_conjuge,
        "nacionalidade_conjuge": nacionalidade_conjuge,
        "profissao_conjuge": profissao_conjuge,
        "documentos_conjuge": documentos_conjuge,
        "rg_conjuge": rg_conjuge,
        "orgao_uf_rg_conjuge": orgao_rg_conjuge,
        "cpf_conjuge": cpf_conjuge,
        "endereco_conjuge": endereco_conjuge,
        "qualidade_proprietario": qualidade_proprietario,
        "numero_matricula": numero_matricula,
        "data_celebracao": data_celebracao,
        "regime_bens": regime_bens,
        "cartorio_registro_civil": cartorio_registro_civil,
        "dados_assento_casamento": dados_assento_casamento,
        "pacto_antenupcial": pacto_antenupcial,
        "alteracao_nome": alteracao_nome,
        "tabela_casamento_html": tabela_casamento_html,
        "cidade_uf_emissao": cidade_uf_emissao,
        "data_extenso": obter_data_extenso(),
        "bloco_assinaturas": Html(bloco_assinaturas),
    })
