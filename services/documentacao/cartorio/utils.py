import html as _html
import json
import logging
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

from pyproj import Geod

from services.documentacao.erros import ErroDocumento

logger = logging.getLogger(__name__)

LACUNA_PADRAO = "_" * 20
LACUNA_TRT = "_" * 20
LACUNA_DATA = "____/____/________"


# ── Segurança de HTML ───────────────────────────────────────────────────────────

class Html(str):
    """Marca um texto como HTML já seguro (montado pelo gerador, com todos os valores escapados por `esc`)."""
    __slots__ = ()


def esc(valor) -> str:
    """Escapa qualquer valor de usuário/BD/query para interpolar em HTML. None vira vazio.
    Um `Html` já marcado não é escapado de novo."""
    if valor is None:
        return ""
    if isinstance(valor, Html):
        return str.__str__(valor)
    return _html.escape(str(valor), quote=True)


_RE_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")

# Os documentos dependem de CDN (Tailwind, Leaflet/unpkg, Google Fonts e tiles de satélite): sem internet o
# layout quebra ou o mapa sai em branco. Este aviso (só na tela, nunca impresso) deixa isso visível.
SCRIPT_AVISO_OFFLINE = """<script data-aviso-offline>
(function () {
  function aviso(msg) {
    var st = document.createElement('style');
    st.textContent = '@media print{[data-no-print-aviso]{display:none!important}}';
    document.head.appendChild(st);
    var d = document.createElement('div');
    d.setAttribute('data-no-print-aviso', '1');
    d.setAttribute('role', 'alert');
    d.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:99999;background:#fef2f2;color:#991b1b;border-bottom:2px solid #f87171;padding:8px 16px;font:bold 12px sans-serif;text-align:center';
    d.textContent = msg;
    document.body.appendChild(d);
  }
  window.addEventListener('load', function () {
    if (typeof tailwind === 'undefined') {
      aviso('Sem acesso aos estilos online (Tailwind CDN): conecte-se à internet e recarregue antes de imprimir; o documento pode sair sem formatação.');
    }
  });
})();
</script>
"""


def injetar_aviso_offline(html: str) -> str:
    if "data-aviso-offline" in html or "</body>" not in html:
        return html
    idx = html.rfind("</body>")
    return html[:idx] + SCRIPT_AVISO_OFFLINE + html[idx:]


def renderizar_template(template: str, valores: dict) -> str:
    """Substitui `{chave}` em UMA passada: um valor que contenha `{outra_chave}` não é re-substituído.
    Valores comuns são escapados; passe `Html(...)` para HTML já montado. Chaves ausentes em `valores`
    (CSS/JS do template, por exemplo) ficam intactas."""
    def _sub(m):
        chave = m.group(1)
        if chave in valores:
            return esc(valores[chave])
        return m.group(0)
    return injetar_aviso_offline(_RE_PLACEHOLDER.sub(_sub, template))


def json_para_script(obj) -> str:
    """JSON seguro para embutir dentro de <script>: neutraliza `</script>`, `<!--` e separadores de linha unicode."""
    texto = json.dumps(obj, ensure_ascii=False)
    return (
        texto.replace("</", "<\\/")
        .replace("<!--", "<\\!--")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def renderizar_tabela_documento(
    colunas: list[dict],
    dados: list[dict],
    rodape: list[dict] | None = None,
    *,
    sem_cabecalho: bool = False,
    densidade: str = "compacta",
    texto_vazio: str | None = None,
    classe_wrapper: str = "my-2 w-full",
) -> Html:
    """Renderiza uma `<ui-tabela modo="documento">` declarativa do `@thibezer/ui-components-kit`."""
    payload: dict = {"colunas": colunas, "dados": dados}
    if rodape:
        payload["rodape"] = rodape

    attrs = ['modo="documento"', f'densidade="{esc(densidade)}"']
    if sem_cabecalho:
        attrs.append("sem-cabecalho")
    if texto_vazio:
        attrs.append(f'texto-vazio="{esc(texto_vazio)}"')

    json_seguro = json_para_script(payload)
    html_str = (
        f'<div class="{esc(classe_wrapper)}">\n'
        f'    <ui-tabela {" ".join(attrs)}>\n'
        f'        <script type="application/json">{json_seguro}</script>\n'
        f'    </ui-tabela>\n'
        f'</div>'
    )
    return Html(html_str)


# ── Texto e lacunas ─────────────────────────────────────────────────────────────

_PLACEHOLDERS_VAZIOS = {"", "NÃO INFORMADO", "NAO INFORMADO", "NONE", "NULL", "N/A", "-"}


def norm_texto(valor) -> str:
    """minúsculas, sem acento, sem '_' (para comparar rótulos/códigos de cadastro)."""
    sem_acento = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", sem_acento.lower().replace("_", " ")).strip()


def valor_preenchido(valor) -> str:
    """Texto limpo do valor, ou '' se vazio/placeholder ('Não informado', 'None', ...)."""
    if valor is None:
        return ""
    texto = str(valor).strip()
    return "" if texto.upper() in _PLACEHOLDERS_VAZIOS else texto


def valor_ou_lacuna(valor, tamanho: int = 24) -> str:
    """Valor ESCAPADO ou uma linha de preenchimento ('____') quando faltar."""
    texto = valor_preenchido(valor)
    return esc(texto) if texto else "_" * tamanho


def lacuna(tamanho: int = 24) -> str:
    return "_" * tamanho


# ── Datas e números ─────────────────────────────────────────────────────────────

def interpretar_data(valor, campo: str = "data") -> date | None:
    """Aceita AAAA-MM-DD (com ou sem hora) e dd/mm/aaaa. Vazio -> None; inválido -> ErroDocumento (422)."""
    texto = valor_preenchido(valor)
    if not texto:
        return None
    candidato = texto[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", texto) else texto
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(candidato, fmt).date()
        except ValueError:
            continue
    raise ErroDocumento(f"{campo} inválida ('{texto[:30]}'): use AAAA-MM-DD ou dd/mm/aaaa.")


def formatar_data_br(valor, campo: str = "data", lacuna_se_vazio: str = LACUNA_DATA) -> str:
    dt = interpretar_data(valor, campo)
    return dt.strftime("%d/%m/%Y") if dt else lacuna_se_vazio


def formatar_numero_br(valor, casas: int = 2, vazio: str = "") -> str:
    """12345.678 -> '12.345,68'. None/inválido -> `vazio`."""
    if valor is None or valor == "":
        return vazio
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return vazio
    return f"{numero:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_area_ha(valor, casas: int = 4, vazio: str = "____________") -> str:
    return formatar_numero_br(valor, casas, vazio)


def resolver_trt(numero_trt, data_trt, lev_numero=None, lev_data=None, obrigatorio: bool = False) -> tuple[str, str]:
    """Resolve (numero, data_formatada) da TRT.
    - número: parâmetro > valor salvo no levantamento > lacuna (ou 422 quando `obrigatorio`);
    - data: parâmetro (inválido -> 422) > valor salvo (inválido é ignorado com aviso) > lacuna."""
    numero = valor_preenchido(numero_trt) or valor_preenchido(lev_numero)
    if not numero:
        if obrigatorio:
            raise ErroDocumento("Informe o número da TRT/ART para gerar este documento.")
        numero = LACUNA_TRT
    data_param = valor_preenchido(data_trt)
    if data_param:
        data_f = formatar_data_br(data_param, "Data da TRT")
    else:
        try:
            data_f = formatar_data_br(lev_data, "Data da TRT")
        except ErroDocumento:
            logger.warning("Data de TRT salva no levantamento está em formato inválido; usando lacuna.")
            data_f = LACUNA_DATA
    return numero, data_f


_MESES = {
    1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril", 5: "maio", 6: "junho",
    7: "julho", 8: "agosto", 9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
}


def obter_data_extenso(data: date | datetime | None = None) -> str:
    """Retorna a data (padrão: hoje) por extenso, por exemplo '4 de agosto de 2026'."""
    ref = data or datetime.now()
    return f"{ref.day} de {_MESES[ref.month]} de {ref.year}"


_EXTENSOS_PARCELAS = {
    2: "duas", 3: "três", 4: "quatro", 5: "cinco", 6: "seis", 7: "sete", 8: "oito", 9: "nove", 10: "dez",
    11: "onze", 12: "doze", 13: "treze", 14: "quatorze", 15: "quinze", 16: "dezesseis", 17: "dezessete",
    18: "dezoito", 19: "dezenove", 20: "vinte",
}
PARCELAS_MIN, PARCELAS_MAX = 2, 20


def extenso_parcelas(n) -> str:
    """'3' -> '3 (três)'. Aceita 2..20; fora disso ErroDocumento (não imprime '0 (0)')."""
    try:
        val = int(str(n).strip())
    except (TypeError, ValueError):
        raise ErroDocumento(f"Quantidade de parcelas inválida: '{n}'. Informe um número inteiro entre {PARCELAS_MIN} e {PARCELAS_MAX}.")
    if val not in _EXTENSOS_PARCELAS:
        raise ErroDocumento(f"Quantidade de parcelas fora do intervalo permitido ({PARCELAS_MIN} a {PARCELAS_MAX}): {val}.")
    return f"{val} ({_EXTENSOS_PARCELAS[val]})"


# ── Cadastro: CPF/CNPJ, RG, regime de bens ───────────────────────────────────────

def formatar_coord_gms(valor) -> str:
    """Formata coordenada geográfica (graus decimais) no padrão GMS do SIGEF (ex: -23°58'49,371")."""
    if valor is None:
        return "-"
    try:
        num = float(valor)
    except (TypeError, ValueError):
        return "-"

    sinal = "-" if num < 0 else ""
    abs_val = abs(num)
    graus = int(abs_val)
    min_dec = (abs_val - graus) * 60.0
    minutos = int(min_dec)
    segundos = (min_dec - minutos) * 60.0

    # Proteção contra arredondamento de segundos para 60,000"
    if round(segundos, 3) >= 60.0:
        segundos = 0.0
        minutos += 1
        if minutos >= 60:
            minutos = 0
            graus += 1

    seg_str = f"{segundos:06.3f}".replace(".", ",")
    return f"{sinal}{graus}°{minutos:02d}'{seg_str}\""


def calcular_distancia_sgl(ini_lat, ini_lon, fim_lat, fim_lon, ini_alt=None, fim_alt=None) -> float:
    """Calcula a distância horizontal no Sistema Geodésico Local (SGL) GRS80/SIRGAS 2000.

    Considera a altitude média dos vértices para reduzir/elevar a distância elipsoidal
    ao nível médio do terreno, em conformidade com o padrão do Memorial Descritivo do SIGEF.
    """
    import math

    geod = Geod(ellps="GRS80")
    _, _, dist_elip = geod.inv(ini_lon, ini_lat, fim_lon, fim_lat)

    alts = [float(a) for a in (ini_alt, fim_alt) if a is not None]
    if not alts:
        return dist_elip

    h_med = sum(alts) / len(alts)
    # Raio médio gaussiano do elipsoide GRS80 na latitude média do segmento
    a = 6378137.0
    e2 = 0.006694380022900787
    phi = math.radians((float(ini_lat) + float(fim_lat)) / 2.0)
    sin_phi2 = math.sin(phi) ** 2
    r_gauss = (a * math.sqrt(1.0 - e2)) / (1.0 - e2 * sin_phi2)
    return dist_elip * (1.0 + h_med / r_gauss)


def calcular_azimute_e_distancia(ini_lat, ini_lon, fim_lat, fim_lon, ini_alt=None, fim_alt=None) -> tuple[str, str]:
    """Calcula o azimute geodésico (GG°MM') e a distância SGL (em metros) no padrão SIGEF.

    Parameters
    ----------
    ini_lat, ini_lon: float
        Latitude e longitude do ponto inicial.
    fim_lat, fim_lon: float
        Latitude e longitude do ponto final.
    ini_alt, fim_alt: float, optional
        Altitude elipsoidal/ortométrica dos pontos inicial e final (em metros).
    Returns
    -------
    tuple[str, str]
        Azimute formatado no padrão SIGEF (GG°MM') e distância em metros (ex: 1893,79 m).
    """
    try:
        geod = Geod(ellps="GRS80")
        az_ida, _, _ = geod.inv(ini_lon, ini_lat, fim_lon, fim_lat)
        distancia = calcular_distancia_sgl(ini_lat, ini_lon, fim_lat, fim_lon, ini_alt, fim_alt)

        distancia_str = f"{distancia:.2f}".replace(".", ",") + " m"

        # Ajusta azimute para a faixa 0-360 e formata no padrão SIGEF (GG°MM', truncado em minutos)
        az_deg = az_ida % 360.0
        graus = int(az_deg)
        minutos = int((az_deg - graus) * 60.0)
        if minutos >= 60:
            minutos = 0
            graus = (graus + 1) % 360

        azimute_str = f"{graus}°{minutos:02d}'"

        return azimute_str, distancia_str
    except Exception as e:
        logger.warning(f"Erro ao calcular azimute/distância geodésica do segmento: {e}")
        return "-", "-"


_CACHE_TEMPLATES: dict = {}

_PASTA_TEMPLATES = Path(__file__).resolve().parents[3] / "templates"
# Moldura única dos documentos A4 (head, CSS de impressão, barra "Imprimir") e partes reutilizáveis.
_TEMPLATE_BASE_DOCUMENTO = "_base_documento.html"
_PARTES_DOCUMENTO = {"cabecalho_empresa": "_cabecalho_empresa.html"}
_SECOES_DOCUMENTO = ("titulo", "barra_titulo", "barra_subtitulo", "head", "corpo", "scripts")
_SECOES_OBRIGATORIAS = ("titulo", "barra_titulo", "corpo")
_RE_SECAO = re.compile(r"<!--\s*@(\w+)\s*-->(.*?)<!--\s*@/\1\s*-->", re.DOTALL)
_RE_INCLUIR = re.compile(r"<!--\s*incluir:(\w+)\s*-->")


def _ler_template_bruto(nome_arquivo: str) -> tuple[int, str]:
    """Lê `templates/<nome>` devolvendo (mtime_ns, conteúdo)."""
    caminho = _PASTA_TEMPLATES / nome_arquivo
    try:
        return caminho.stat().st_mtime_ns, caminho.read_text(encoding="utf-8")
    except FileNotFoundError:
        logger.error(f"Template not found: {caminho}")
        raise


def _compor_documento(nome_arquivo: str, conteudo: str) -> tuple[str, dict]:
    """Encaixa as seções de um template de documento na moldura `_base_documento.html`.
    Devolve (html_completo, {arquivo_dependência: mtime_ns}) para o cache saber quando recompor."""
    secoes = {m.group(1): m.group(2).strip() for m in _RE_SECAO.finditer(conteudo)}
    desconhecidas = set(secoes) - set(_SECOES_DOCUMENTO)
    faltando = [s for s in _SECOES_OBRIGATORIAS if not secoes.get(s)]
    if desconhecidas or faltando:
        raise ValueError(
            f"Template {nome_arquivo} inválido: seções desconhecidas={sorted(desconhecidas)} faltando={faltando}"
        )

    dependencias: dict = {}

    def _ler_dependencia(arquivo: str) -> str:
        dependencias[arquivo], texto = _ler_template_bruto(arquivo)
        return texto

    def _incluir(m: re.Match) -> str:
        nome_parte = m.group(1)
        if nome_parte not in _PARTES_DOCUMENTO:
            raise ValueError(f"Template {nome_arquivo}: parte desconhecida '{nome_parte}'")
        return _ler_dependencia(_PARTES_DOCUMENTO[nome_parte]).strip()

    html = _ler_dependencia(_TEMPLATE_BASE_DOCUMENTO)
    for nome_secao in _SECOES_DOCUMENTO:
        valor = _RE_INCLUIR.sub(_incluir, secoes.get(nome_secao, ""))
        html = html.replace(f"<!--slot:{nome_secao}-->", valor)
    return html, dependencias


def carregar_template(nome_arquivo: str) -> str:
    """Carrega um template HTML da pasta `templates/` (cache por data de modificação: o lote de anuências
    não relê o disco a cada confrontante, mas edições no arquivo valem na hora).
    Templates de documento (com a seção `@corpo`) são devolvidos já encaixados na moldura
    `_base_documento.html`, então os geradores continuam recebendo uma página completa."""
    caminho_template = _PASTA_TEMPLATES / nome_arquivo
    try:
        mtime = caminho_template.stat().st_mtime_ns
    except FileNotFoundError:
        logger.error(f"Template not found: {caminho_template}")
        raise
    em_cache = _CACHE_TEMPLATES.get(nome_arquivo)
    if em_cache and em_cache[0] == mtime and all(
        (_PASTA_TEMPLATES / dep).stat().st_mtime_ns == m for dep, m in em_cache[2].items()
    ):
        return em_cache[1]

    _, conteudo = _ler_template_bruto(nome_arquivo)
    dependencias: dict = {}
    if any(m.group(1) == "corpo" for m in _RE_SECAO.finditer(conteudo)):
        conteudo, dependencias = _compor_documento(nome_arquivo, conteudo)
    _CACHE_TEMPLATES[nome_arquivo] = (mtime, conteudo, dependencias)
    return conteudo


def apenas_digitos(valor) -> str:
    return "".join(ch for ch in str(valor or "") if ch.isdigit())


def eh_cnpj(valor) -> bool:
    return len(apenas_digitos(valor)) == 14


def formatar_cpf(valor) -> str:
    """Aplica a máscara ###.###.###-## em números puros de CPF (ou ##.###.###/####-## de CNPJ)."""
    if not valor:
        return ""
    nums = apenas_digitos(valor)
    if len(nums) == 11:
        return f"{nums[:3]}.{nums[3:6]}.{nums[6:9]}-{nums[9:]}"
    elif len(nums) == 14:
        return f"{nums[:2]}.{nums[2:5]}.{nums[5:8]}/{nums[8:12]}-{nums[12:]}"
    return str(valor)


def formatar_rg(valor) -> str:
    """Formata e limpa o campo de RG/Inscrição Estadual."""
    if not valor:
        return ""
    return str(valor).strip()


def formatar_cep(valor) -> str:
    """Aplica máscara #####-### quando o CEP tem 8 dígitos."""
    texto = valor_preenchido(valor)
    if not texto:
        return ""
    nums = apenas_digitos(texto)
    if len(nums) == 8:
        return f"{nums[:5]}-{nums[5:]}"
    return texto


def formatar_documento_identidade(rg, cpf=None, orgao=None, uf=None) -> tuple[str, bool]:
    """Formata RG tradicional ou CIN (Carteira de Identidade Nacional) com órgão/UF sem duplicar.

    Reconhece CIN quando o número de 11 dígitos coincide com o CPF ou quando há indicação explícita
    de 'CIN' no documento/órgão. Retorna (documento_formatado, eh_cin).
    """
    rg_txt = valor_preenchido(rg)
    if not rg_txt:
        return "", False

    rg_dig = apenas_digitos(rg_txt)
    cpf_dig = apenas_digitos(cpf)
    orgao_s = valor_preenchido(orgao).upper()
    uf_s = valor_preenchido(uf).upper()

    eh_cin = bool(
        re.search(r"\bCIN\b", rg_txt, re.IGNORECASE)
        or re.search(r"\bCIN\b", orgao_s, re.IGNORECASE)
        or (len(rg_dig) == 11 and len(cpf_dig) == 11 and rg_dig == cpf_dig)
    )

    if eh_cin and len(rg_dig) == 11 and not re.search(r"[A-Za-z]", rg_txt):
        rg_base = formatar_cpf(rg_dig)
    else:
        rg_base = formatar_rg(rg_txt)

    rg_upper = rg_base.upper()
    tem_orgao = bool(orgao_s) and bool(re.search(rf"(?<![A-Z0-9]){re.escape(orgao_s)}(?![A-Z0-9])", rg_upper))
    tem_uf = bool(uf_s) and bool(re.search(rf"(?:[-/\s]|^){re.escape(uf_s)}$", rg_upper) or re.search(rf"[-/]{re.escape(uf_s)}(?![A-Z0-9])", rg_upper))

    add_orgao = orgao_s if (orgao_s and not tem_orgao) else ""
    add_uf = uf_s if (uf_s and not tem_uf) else ""

    if add_orgao and add_uf:
        rg_fmt = f"{rg_base} - {add_orgao}/{add_uf}"
    elif add_orgao:
        rg_fmt = f"{rg_base} - {add_orgao}"
    elif add_uf:
        rg_fmt = f"{rg_base}/{add_uf}"
    else:
        rg_fmt = rg_base

    return rg_fmt, eh_cin


def formatar_regime_bens_extenso(regime) -> str:
    """Normaliza as variantes do cadastro (códigos 'comunhao_parcial', rótulos 'Comunhão Parcial de Bens',
    'separacao_total'...) para um único rótulo por extenso. Vazio fica vazio: nunca presume um regime."""
    r = norm_texto(valor_preenchido(regime))
    if not r:
        return ""
    if "universal" in r:
        return "Comunhão Universal de Bens"
    if "parcial" in r:
        return "Comunhão Parcial de Bens"
    if "obrigat" in r:
        return "Separação Obrigatória de Bens"
    if "separ" in r:
        return "Separação Total de Bens"
    if "aquest" in r or "participa" in r:
        return "Participação Final nos Aquestos"
    return str(regime).strip().replace("_", " ")


UF_NOMES = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}


_UF_COM_ARTIGO = {
    "AC": "DO ACRE", "AL": "DE ALAGOAS", "AP": "DO AMAPÁ", "AM": "DO AMAZONAS", "BA": "DA BAHIA", "CE": "DO CEARÁ",
    "DF": "DO DISTRITO FEDERAL", "ES": "DO ESPÍRITO SANTO", "GO": "DE GOIÁS", "MA": "DO MARANHÃO",
    "MT": "DE MATO GROSSO", "MS": "DE MATO GROSSO DO SUL", "MG": "DE MINAS GERAIS", "PA": "DO PARÁ",
    "PB": "DA PARAÍBA", "PR": "DO PARANÁ", "PE": "DE PERNAMBUCO", "PI": "DO PIAUÍ", "RJ": "DO RIO DE JANEIRO",
    "RN": "DO RIO GRANDE DO NORTE", "RS": "DO RIO GRANDE DO SUL", "RO": "DE RONDÔNIA", "RR": "DE RORAIMA",
    "SC": "DE SANTA CATARINA", "SP": "DE SÃO PAULO", "SE": "DE SERGIPE", "TO": "DO TOCANTINS",
}


def estado_com_artigo(uf) -> str:
    """'DO PARANÁ', 'DE SÃO PAULO'... (maiúsculas) a partir da UF real; sem UF, lacuna."""
    return _UF_COM_ARTIGO.get(valor_preenchido(uf).upper(), "DE " + "_" * 12)


def uf_exibicao(uf) -> str:
    """UF real da propriedade em maiúsculas; sem UF cadastrada, uma lacuna (nunca presume 'PR')."""
    texto = valor_preenchido(uf).upper()
    return texto if texto else "__"


def nome_estado(uf) -> str:
    return UF_NOMES.get(valor_preenchido(uf).upper(), "")
