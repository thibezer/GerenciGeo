import logging
import shapefile
from pathlib import Path
from pyproj import Geod
from utils.transformer_cache import get_transformer
from database.connection import execute_query
from config import EXPORT_BASE_FOLDER

from services.documentacao.erros import ErroDocumento, NaoEncontrado
from services.documentacao.fronteira_arquivos import extrair_zip_seguro
from services.documentacao.cartorio.utils import (  # noqa: F401  (formatar_cpf/formatar_rg reexportados)
    Html,
    carregar_template,
    esc,
    estado_com_artigo,
    formatar_area_ha,
    formatar_cpf,
    formatar_data_br,
    formatar_numero_br,
    formatar_rg,
    nome_estado,
    obter_data_extenso,
    renderizar_template,
    uf_exibicao,
    valor_preenchido,
)
from services.documentacao.cartorio.data_fetcher import SQL_PROPRIETARIOS
from services.documentacao.cartorio.qualificacao import (
    grade_assinaturas,
    domicilio_do_proprietario,
    flex,
    genero_plural,
    qualificar_pessoa,
)

logger = logging.getLogger(__name__)

# Coordenada fixada da Fronteira Internacional Brasil-Paraguai estabelecida constitucionalmente
BORDER_LAT = -24.0671222
BORDER_LON = -54.2868778

# Cache da leitura de shapefiles: (caminho, mtime, tamanho) -> (dist_km, lat, lon). O modal de fronteira pede a
# distância de TODAS as matrículas; sem cache cada uma relia o mesmo arquivo do disco.
_CACHE_SHAPEFILE: dict = {}
_CACHE_SHAPEFILE_MAX = 64


def _transformador_para_sirgas(shp_path: Path):
    """Transformador das coordenadas do shapefile para SIRGAS 2000 (EPSG:4674).
    Usa o .prj do próprio arquivo quando existir (zonas UTM 21S/22S/23S etc.); sem .prj assume UTM 22S (EPSG:31982)."""
    prj = Path(shp_path).with_suffix(".prj")
    if prj.is_file():
        try:
            from pyproj import CRS
            crs = CRS.from_wkt(prj.read_text(encoding="utf-8", errors="ignore"))
            if crs.is_projected:
                return get_transformer(crs.to_wkt(), "epsg:4674", always_xy=True)
        except Exception as e:
            logger.warning(f"[FRONTEIRA] .prj de {Path(shp_path).name} ilegível ({e}); assumindo UTM 22S.")
    else:
        logger.warning(f"[FRONTEIRA] {Path(shp_path).name} sem .prj: assumindo UTM 22S (EPSG:31982) para coordenadas projetadas.")
    return get_transformer("epsg:31982", "epsg:4674", always_xy=True)


def medir_shapefile(shp_path: Path) -> tuple[float, float, float] | None:
    """Menor distância (km) do shapefile à fronteira e o ponto mais próximo. None se não houver pontos.
    Levanta exceção se o arquivo não puder ser lido (quem chama decide: validar upload x cair para o banco)."""
    shp_path = Path(shp_path)
    st = shp_path.stat()
    prj = shp_path.with_suffix(".prj")
    prj_mtime = prj.stat().st_mtime_ns if prj.is_file() else 0
    chave = (str(shp_path), st.st_mtime_ns, st.st_size, prj_mtime)
    if chave in _CACHE_SHAPEFILE:
        return _CACHE_SHAPEFILE[chave]

    with shapefile.Reader(str(shp_path)) as sf:
        menor_dist = float('inf')
        ponto_mais_proximo = (0.0, 0.0)

        transformer = _transformador_para_sirgas(shp_path)
        geod = Geod(ellps="GRS80")
        pontos_lidos = 0

        for shape in sf.shapes():
            for pt in shape.points:
                x, y = pt[0], pt[1]
                # Eliminação de qualquer aproximação plana euclidiana (forçando elipsóide GRS80)
                if abs(x) > 180 or abs(y) > 90:
                    lon, lat = transformer.transform(x, y)
                else:
                    lon, lat = x, y

                _, _, dist_m = geod.inv(lon, lat, BORDER_LON, BORDER_LAT)
                dist_k = dist_m / 1000.0
                pontos_lidos += 1

                if dist_k < menor_dist:
                    menor_dist = dist_k
                    ponto_mais_proximo = (lat, lon)

    resultado = (menor_dist, ponto_mais_proximo[0], ponto_mais_proximo[1]) if pontos_lidos > 0 else None
    if len(_CACHE_SHAPEFILE) >= _CACHE_SHAPEFILE_MAX:
        _CACHE_SHAPEFILE.clear()
    _CACHE_SHAPEFILE[chave] = resultado
    return resultado


def _pasta_shapefile(propriedade_id: int, matricula_id: int = None) -> Path:
    base = Path(EXPORT_BASE_FOLDER) / "Propriedades" / f"Prop_{propriedade_id}" / "Shapefile_Fronteira"
    if matricula_id:
        pasta_mat = base / f"Matricula_{matricula_id}"
        if pasta_mat.is_dir() and (any(pasta_mat.glob("*.zip")) or any(pasta_mat.glob("*.shp"))):
            return pasta_mat
    return base


def _medir_pasta_shapefile(folder_shp: Path) -> tuple[float, float, float] | None:
    """Menor distância entre TODOS os .shp da pasta (extrai .zip ainda não extraídos). None se não houver pontos."""
    if not folder_shp.is_dir():
        return None
    for z in folder_shp.glob("*.zip"):
        # Só extrai se o zip trouxer .shp que ainda não está na pasta (evita reextrair a cada consulta).
        try:
            import zipfile
            with zipfile.ZipFile(z) as zf:
                nomes = {Path(n.replace("\\", "/")).name.lower() for n in zf.namelist() if n.lower().endswith(".shp")}
            existentes = {p.name.lower() for p in folder_shp.glob("*.shp")}
            if nomes - existentes:
                extrair_zip_seguro(z, folder_shp)
                logger.info(f"[FRONTEIRA] Shapefile zip {z.name} extraído com sucesso na pasta.")
        except Exception as ze:
            logger.error(f"[FRONTEIRA] Erro ao extrair zip {z.name}: {ze}")

    melhor = None
    for shp_path in sorted(folder_shp.glob("*.shp")):
        try:
            r = medir_shapefile(shp_path)
        except Exception as se:
            logger.error(f"[FRONTEIRA] Erro ao processar Shapefile {shp_path.name}: {se}")
            continue
        if r is not None and (melhor is None or r[0] < melhor[0]):
            melhor = r
    return melhor


def calcular_menor_distancia_fronteira(propriedade_id: int, matricula_id: int = None) -> tuple[float, float, float]:
    """
    Retorna (distancia_km, lat_ponto, lon_ponto) representando o ponto do imóvel mais próximo da fronteira.

    1. Procura na pasta física de Shapefile da propriedade (específica da matrícula ou geral); mede todos os .shp
       (extração segura de .zip) e usa o ponto mais próximo da fronteira. Coordenadas UTM são convertidas para
       SIRGAS 2000 (EPSG:4674) usando o .prj (ou UTM 22S na ausência dele).
    2. Se não houver Shapefile utilizável, usa os pontos do banco da propriedade, de QUALQUER tipo
       (coordenada corrigida quando existir), escolhendo o mais próximo da fronteira.
    3. Se não houver nada, levanta ErroDocumento (422).
    Cálculo sempre via pyproj.Geod(ellps="GRS80") (regra 8 do gemini.md).
    """
    resultado = _medir_pasta_shapefile(_pasta_shapefile(propriedade_id, matricula_id))
    if resultado is not None:
        logger.info(f"[FRONTEIRA] Menor distância a partir do Shapefile: {resultado[0]:.3f} km")
        return resultado

    rows = execute_query(
        """
        SELECT p.lat, p.lon, p.lat_corrigido, p.lon_corrigido, p.nome_vertice
        FROM pontos p
        JOIN levantamentos l ON p.levantamento_id = l.id
        WHERE l.propriedade_id = ?
          AND ((p.lat IS NOT NULL AND p.lon IS NOT NULL AND p.lat != 0.0 AND p.lon != 0.0)
               OR (p.lat_corrigido IS NOT NULL AND p.lon_corrigido IS NOT NULL
                   AND p.lat_corrigido != 0.0 AND p.lon_corrigido != 0.0))
        """,
        params=(propriedade_id,),
        fetch_all=True,
    )

    geod = Geod(ellps="GRS80")
    menor_dist = float('inf')
    coord_referencia = (0.0, 0.0)
    for row in rows or []:
        pt = dict(row)
        lat = pt["lat_corrigido"] if pt["lat_corrigido"] else pt["lat"]
        lon = pt["lon_corrigido"] if pt["lon_corrigido"] else pt["lon"]
        if not lat or not lon:
            continue
        try:
            _, _, dist_m = geod.inv(float(lon), float(lat), BORDER_LON, BORDER_LAT)
        except Exception as e_geod:
            logger.warning(f"[FRONTEIRA] Erro ao calcular distância geodésica para ponto '{pt.get('nome_vertice')}': {e_geod}")
            continue
        dist_k = dist_m / 1000.0
        if dist_k < menor_dist:
            menor_dist = dist_k
            coord_referencia = (float(lat), float(lon))

    if menor_dist != float('inf'):
        logger.info(f"[FRONTEIRA] Menor distância a partir dos pontos do Banco: {menor_dist:.3f} km")
        return menor_dist, coord_referencia[0], coord_referencia[1]

    raise ErroDocumento(
        "A propriedade selecionada não possui arquivos Shapefile enviados nem pontos geodésicos "
        "no banco de dados. Por favor, envie o Shapefile da área ou cadastre pontos para calcular a distância."
    )


# ── Peças da faixa de fronteira ──────────────────────────────────────────────────────

def _aviso_modelo_uf(uf) -> Html:
    """O modelo de laudo/requerimento de ratificação cita o Código de Normas do TJ-PR e a Justiça Federal da 4ª Região.
    Fora do Paraná, a fundamentação precisa de revisão: aviso visível só na tela."""
    uf_txt = valor_preenchido(uf).upper()
    if uf_txt == "PR":
        return Html("")
    return Html(
        '<div class="no-print print:hidden w-full max-w-[21cm] mb-4 p-3 rounded-lg border-2 border-red-400 bg-red-50 text-red-800 text-xs font-bold" role="alert">'
        f'Atenção: este modelo cita o Código de Normas da Corregedoria-Geral da Justiça do Estado do Paraná (arts. 656-BU/656-BV) e a Justiça Federal da 4ª Região. '
        f'O imóvel está em {esc(uf_txt or "UF não informada")}: revise a fundamentação normativa e as certidões antes de protocolar.</div>'
    )


def _alerta_tela(texto: str) -> str:
    """Alerta visível só na tela (não imprime) para o profissional revisar antes de emitir."""
    return (
        '<div class="no-print print:hidden w-full max-w-[21cm] mb-4 p-3 rounded-lg border-2 border-red-400 bg-red-50 '
        f'text-red-800 text-xs font-bold" role="alert">{esc(texto)}</div>'
    )


def _carregar_contexto_fronteira(lev_id: int, matricula_id: int, campos_prof: str) -> tuple[dict, dict, dict]:
    row_lev = execute_query(
        f"""
        SELECT l.propriedade_id, l.profissional_id, {campos_prof}
        FROM levantamentos l
        JOIN profissionais p ON l.profissional_id = p.id
        WHERE l.id = ?
        """,
        params=(lev_id,), fetch_one=True
    )
    if not row_lev:
        raise NaoEncontrado(f"Levantamento ID {lev_id} não encontrado.")
    lev_data = dict(row_lev)
    propriedade_id = lev_data["propriedade_id"]

    row_prop = execute_query(
        "SELECT id, nome_propriedade, municipio, uf, codigo_car, codigo_ccir FROM propriedades WHERE id = ?",
        params=(propriedade_id,), fetch_one=True
    )
    if not row_prop:
        raise NaoEncontrado(f"Propriedade com ID {propriedade_id} não encontrada.")
    prop_data = dict(row_prop)

    row_mat = execute_query(
        """
        SELECT m.id, m.desenho_id, m.matricula_origem_desenho_id, m.numero_matricula, pr.codigo_ccir as ccir, m.itr, m.area_ha, m.cri_comarca, m.cri_circunscricao, m.livro_registro, m.folha_registro,
               m.valor_itr, m.denominacao, m.georreferenciamento
        FROM matriculas m
        JOIN propriedades pr ON m.propriedade_id = pr.id
        WHERE m.id = ? AND m.propriedade_id = ?
        """,
        params=(matricula_id, propriedade_id), fetch_one=True
    )
    if not row_mat:
        raise NaoEncontrado(f"Matrícula com ID {matricula_id} não encontrada para a propriedade correspondente.")
    mat_data = dict(row_mat)

    desenho_id = mat_data.get("desenho_id")
    if desenho_id is not None:
        rows_grupo = execute_query(
            """
            SELECT m.id, m.desenho_id, m.numero_matricula, m.area_ha, m.denominacao, m.georreferenciamento,
                   m.cri_comarca, m.itr, m.valor_itr
            FROM matriculas m
            WHERE m.propriedade_id = ? AND m.desenho_id = ?
            ORDER BY m.id ASC
            """,
            params=(propriedade_id, desenho_id),
            fetch_all=True,
        )
    else:
        mat_desenho_id = mat_data.get("matricula_origem_desenho_id") or matricula_id
        rows_grupo = execute_query(
            """
            SELECT m.id, m.desenho_id, m.numero_matricula, m.area_ha, m.denominacao, m.georreferenciamento,
                   m.cri_comarca, m.itr, m.valor_itr
            FROM matriculas m
            WHERE m.propriedade_id = ? AND (m.id = ? OR m.matricula_origem_desenho_id = ?)
            ORDER BY m.id ASC
            """,
            params=(propriedade_id, mat_desenho_id, mat_desenho_id),
            fetch_all=True,
        )
    grupo = [dict(r) for r in rows_grupo] if rows_grupo else [mat_data]
    if not any(m["id"] == mat_data["id"] for m in grupo):
        grupo.insert(0, mat_data)
    mat_data["_grupo_matriculas"] = grupo
    return lev_data, prop_data, mat_data


def _formatar_lista_matriculas(grupo: list[dict]) -> str:
    nums = [(valor_preenchido(m.get("numero_matricula")) or "_____") for m in grupo]
    if len(nums) <= 1:
        return nums[0] if nums else "_____"
    if len(nums) == 2:
        return f"{nums[0]} e {nums[1]}"
    return ", ".join(nums[:-1]) + f" e {nums[-1]}"


def _area_total_grupo(grupo: list[dict], mat_fallback: dict) -> float:
    areas = [float(m["area_ha"]) for m in grupo if m.get("area_ha") is not None]
    if areas:
        return sum(areas)
    return float(mat_fallback.get("area_ha") or 0.0)


def _proprietarios_da_propriedade(propriedade_id: int) -> list[dict]:
    rows = execute_query(SQL_PROPRIETARIOS, params=(propriedade_id,), fetch_all=True)
    return [dict(r) for r in rows]


def _owner_texto(owner: dict) -> dict:
    return {**owner, "endereco_completo": domicilio_do_proprietario(owner)}


def _percentual_str(percentual, total_owners: int) -> str:
    """'50%', '33,33%'; sem percentual cadastrado só se presume 100% quando há um único proprietário."""
    if percentual is None:
        return "100%" if total_owners == 1 else "____%"
    try:
        valor = float(percentual)
    except (TypeError, ValueError):
        return "____%"
    return f"{int(valor)}%" if valor % 1 == 0 else f"{formatar_numero_br(valor, 2)}%"


class BorderAreaReportGenerator:
    @staticmethod
    def gerar_laudo_fronteira_html(lev_id: int, matricula_id: int, numero_trt: str, data_trt: str) -> str:
        """Gera a string HTML correspondente ao Laudo Técnico de Faixa de Fronteira.
        Número da TRT é obrigatório (422 se vazio); a data é opcional (lacuna) mas, se informada, deve ser válida."""
        numero = valor_preenchido(numero_trt)
        if not numero:
            raise ErroDocumento("Informe o número da TRT para gerar o laudo de faixa de fronteira.")
        data_trt_formatada = formatar_data_br(data_trt, "Data de quitação da TRT")

        lev_data, prop_data, mat_data = _carregar_contexto_fronteira(
            lev_id, matricula_id,
            """p.nome as nome_profissional, p.registro as registro_profissional,
               p.codigo_credenciado, p.formacao as formacao_profissional, p.conselho as conselho_profissional,
               p.nacionalidade as nacionalidade_profissional, p.cpf as cpf_profissional, p.rg as rg_profissional,
               p.endereco_residencial as endereco_residencial_profissional, p.endereco as endereco_profissional"""
        )
        propriedade_id = lev_data["propriedade_id"]

        owners = _proprietarios_da_propriedade(propriedade_id)
        if not owners:
            raise ErroDocumento("Não há proprietários vinculados a esta propriedade. Cadastre o proprietário primeiro.")

        # Cálculo Elipsoidal Determinístico da Distância
        dist_km, _, _ = calcular_menor_distancia_fronteira(propriedade_id, matricula_id)

        lacuna = "_" * 20
        nome_prof = valor_preenchido(lev_data.get("nome_profissional")) or "_____"
        nac_prof = valor_preenchido(lev_data.get("nacionalidade_profissional")) or "brasileiro(a)"
        formacao_prof = valor_preenchido(lev_data.get("formacao_profissional")) or "Responsável Técnico"
        cpf_prof = formatar_cpf(lev_data.get("cpf_profissional")) or lacuna
        rg_prof_raw = valor_preenchido(lev_data.get("rg_profissional"))
        if rg_prof_raw:
            rg_prof = formatar_rg(rg_prof_raw)
            trecho_rg_prof = Html(f', portador da Carteira de Identidade RG nº <strong class="text-slate-900">{esc(rg_prof)}</strong>')
        else:
            rg_prof = ""
            trecho_rg_prof = Html("")
        conselho_prof = valor_preenchido(lev_data.get("conselho_profissional"))
        registro_prof = valor_preenchido(lev_data.get("registro_profissional"))

        if conselho_prof:
            if conselho_prof.lower() in registro_prof.lower():
                conselho_exibicao = registro_prof
            else:
                conselho_exibicao = f"{conselho_prof} {registro_prof}".strip()
        else:
            conselho_exibicao = registro_prof or lacuna

        end_residencial_prof = valor_preenchido(lev_data.get("endereco_residencial_profissional")) or lacuna
        end_comercial_prof = valor_preenchido(lev_data.get("endereco_profissional")) or lacuna
        municipio_cartorio = valor_preenchido(mat_data.get('cri_comarca')) or prop_data['municipio']
        uf = uf_exibicao(prop_data.get("uf"))

        # Seção 2: todos os proprietários, com qualificação por gênero real e o percentual de cada um
        partes = []
        for owner in owners:
            qualif, info = qualificar_pessoa(_owner_texto(owner), rotulo_erro="O proprietário")
            g = info["genero"]
            este = flex(g, "este detentor", "esta detentora", "este(a) detentor(a)") if not info["pj"] else "esta detentora"
            partes.append(
                f'{qualif}, {este} de <strong class="text-slate-900">{esc(_percentual_str(owner.get("percentual_participacao"), len(owners)))}</strong> da propriedade'
            )
        texto_secao2 = Html(";<br>".join(partes) + ":")

        grupo = mat_data.get("_grupo_matriculas") or [mat_data]
        is_unificada = len(grupo) > 1
        if is_unificada:
            nome_lote = valor_preenchido(prop_data.get("nome_propriedade")) or valor_preenchido(mat_data.get("denominacao")) or "_____"
            lista_mats = _formatar_lista_matriculas(grupo)
            area_total = _area_total_grupo(grupo, mat_data)
            texto_secao3 = (
                f"gleba contínua denominada <strong class=\"text-slate-900\">{esc(nome_lote)}</strong>, formada pelas "
                f"<strong class=\"text-slate-900\">Matrículas nºs {esc(lista_mats)}</strong> do Serviço de Registro de Imóveis da "
                f"Comarca de <strong class=\"text-slate-900\">{esc(municipio_cartorio)}</strong>, localizada no município de "
                f"<strong class=\"text-slate-900\">{esc(prop_data['municipio'])}/{esc(uf)}</strong>, "
                f"com área registrada total de <strong class=\"text-slate-900\">{esc(formatar_area_ha(area_total))} hectares</strong>."
            )
        else:
            nome_lote = mat_data.get("denominacao") or prop_data['nome_propriedade']
            texto_secao3 = (
                f"imóvel rural denominado <strong class=\"text-slate-900\">{esc(nome_lote)}</strong>, matrícula nº "
                f"<strong class=\"text-slate-900\">{esc(valor_preenchido(mat_data.get('numero_matricula')) or '_____')}</strong>, "
                f"localizado no município de <strong class=\"text-slate-900\">{esc(prop_data['municipio'])}/{esc(uf)}</strong>, "
                f"Comarca de <strong class=\"text-slate-900\">{esc(municipio_cartorio)}</strong>, "
                f"com área registrada de <strong class=\"text-slate-900\">{esc(formatar_area_ha(mat_data.get('area_ha')))} hectares</strong>."
            )

        template = carregar_template("laudo_fronteira.html")
        return renderizar_template(template, {
            "nome_lote": nome_lote,
            "aviso_modelo_html": Html(str(_aviso_modelo_uf(prop_data.get("uf"))) + (
                _alerta_tela(
                    f"Atenção: a distância calculada ({dist_km:.3f} km) é superior a 150 km, limite da faixa de fronteira (Lei 6.634/1979). "
                    "O texto do laudo atesta enquadramento INTEGRAL na faixa: revise antes de emitir."
                ) if dist_km > 150 else "")),
            "nome_prof": nome_prof,
            "nac_prof": nac_prof,
            "formacao_prof": formacao_prof,
            "cpf_prof": cpf_prof,
            "rg_prof": rg_prof,
            "trecho_rg_prof": trecho_rg_prof,
            "conselho_exibicao": conselho_exibicao,
            "end_residencial_prof": end_residencial_prof,
            "end_comercial_prof": end_comercial_prof,
            "texto_secao2": texto_secao2,
            "texto_secao3": Html(texto_secao3),
            "dist_km": f"{dist_km:.3f}",
            "numero_trt": numero,
            "data_trt_formatada": data_trt_formatada,
            "municipio_cartorio": municipio_cartorio,
            "municipio": prop_data["municipio"] or "_____",
            "uf": uf,
            "data_hoje_extenso": obter_data_extenso(),
        })

    @staticmethod
    def gerar_requerimento_ratificacao_html(lev_id: int, matricula_id: int) -> str:
        """Gera a string HTML correspondente ao Requerimento de Ratificação de Fronteira"""
        lev_data, prop_data, mat_data = _carregar_contexto_fronteira(
            lev_id, matricula_id, "p.nome as nome_profissional, p.registro as registro_profissional, p.codigo_credenciado"
        )
        propriedade_id = lev_data["propriedade_id"]

        owners = _proprietarios_da_propriedade(propriedade_id)
        if not owners:
            raise ErroDocumento("Não há proprietários vinculados a esta propriedade.")

        qualificacoes = []
        infos = []
        for owner in owners:
            qualif, info = qualificar_pessoa(_owner_texto(owner), rotulo_erro="O proprietário")
            qualificacoes.append(qualif)
            infos.append(info)

        grupo = mat_data.get("_grupo_matriculas") or [mat_data]
        is_unificada = len(grupo) > 1
        total_owners = len(owners)
        any_casado = any(i["casal"] for i in infos)
        uf = uf_exibicao(prop_data.get("uf"))
        municipio = prop_data.get("municipio") or "_____"
        comarca_exibicao = str(valor_preenchido(mat_data.get('cri_comarca')) or municipio).upper()
        ccir_exibicao = valor_preenchido(mat_data.get('ccir')) or valor_preenchido(prop_data.get('codigo_ccir')) or "_" * 20
        area_total_num = _area_total_grupo(grupo, mat_data) if is_unificada else float(mat_data.get("area_ha") or 0.0)
        area_str = formatar_area_ha(area_total_num if area_total_num > 0 else mat_data.get("area_ha"))
        if is_unificada:
            nome_lote = valor_preenchido(prop_data.get("nome_propriedade")) or valor_preenchido(mat_data.get("denominacao")) or "_____"
            num_mat = _formatar_lista_matriculas(grupo)
            trecho_imovel_rat = (
                f"a ratificação da gleba situada em faixa de fronteira, denominada <strong class=\"text-slate-900\">{esc(nome_lote)}</strong>, "
                f"com área registrada total de <strong class=\"text-slate-900\">{esc(area_str)} ha</strong>, localizada no município de {esc(municipio)}/{esc(uf)}, "
                f"objeto das <strong class=\"text-slate-900\">Matrículas nºs {esc(num_mat)}</strong> do Registro de Imóveis da Comarca de {esc(comarca_exibicao)}, "
                f"inscrita no CCIR/INCRA sob o nº <strong class=\"text-slate-900\">{esc(ccir_exibicao)}</strong>."
            )
            alvo_averbacao = "nas matrículas indicadas"
        else:
            nome_lote = mat_data.get("denominacao") or prop_data['nome_propriedade']
            num_mat = valor_preenchido(mat_data.get("numero_matricula")) or "_____"
            trecho_imovel_rat = (
                f"a ratificação do imóvel situado em faixa de fronteira, denominado <strong class=\"text-slate-900\">{esc(nome_lote)}</strong>, "
                f"com área registrada de <strong class=\"text-slate-900\">{esc(area_str)} ha</strong>, localizado no município de {esc(municipio)}/{esc(uf)}, "
                f"objeto da matrícula nº <strong class=\"text-slate-900\">{esc(num_mat)}</strong> do Registro de Imóveis da Comarca de {esc(comarca_exibicao)}, "
                f"inscrito no CCIR/INCRA sob o nº <strong class=\"text-slate-900\">{esc(ccir_exibicao)}</strong>."
            )
            alvo_averbacao = "na matrícula indicada"

        generos = []
        for i in infos:
            generos.append(i["genero"])
            if i["casal"]:
                generos.append(i["genero_conjuge"])

        if total_owners == 1 and not any_casado:
            g1 = infos[0]["genero"]
            pron_prop_final = flex(g1, "legítimo proprietário", "legítima proprietária", "legítimo(a) proprietário(a)")
            qualificacao_completa = qualificacoes[0]
            verbo = "vem"
        else:
            if total_owners == 1:
                qualificacao_completa = qualificacoes[0]
            else:
                primeiros = ";<br>".join(qualificacoes[:-1])
                qualificacao_completa = f"{primeiros};<br>e {qualificacoes[-1]}"
            pron_prop_final = flex(genero_plural(generos), "legítimos proprietários", "legítimas proprietárias", "legítimos(as) proprietários(as)")
            verbo = "vêm"

        texto_requerimento = (
            f"{qualificacao_completa}, na qualidade de {pron_prop_final}, {verbo} requerer e autorizar, nos termos da Lei nº 13.178/2015, "
            f"bem como nos arts. 656-BU e seguintes do Código de Normas da Corregedoria-Geral da Justiça do Estado do Paraná, "
            f"{trecho_imovel_rat}"
        )

        # Assinaturas no rodapé
        ass = dict(container="min-w-[240px] flex-1 max-w-[280px]", linha="mt-8 mb-2",
                   nome_cls="text-xs font-bold text-slate-900 text-center uppercase tracking-wide",
                   legenda_cls="text-[10px] text-slate-500 text-center font-medium mt-0.5")
        grupos_ass: list[list[dict]] = []
        for owner, info in zip(owners, infos):
            legenda = flex(info["genero"], "Requerente Proprietário", "Requerente Proprietária", "Requerente Proprietário(a)")
            grupo = [{"nome": owner.get("nome_completo"), "legenda": legenda}]
            if info["casal"]:
                grupo.append({"nome": info["nome_conjuge"], "legenda": "Requerente Cônjuge"})
            grupos_ass.append(grupo)
        bloco_assinaturas_html = grade_assinaturas(grupos_ass, margem_topo="mt-6 pt-2", **ass)

        # Valor venal / ITR
        valor_venal_itr = mat_data.get("valor_itr")
        if valor_venal_itr is not None:
            valor_venal_itr_str = formatar_numero_br(valor_venal_itr, 2, vazio=str(valor_venal_itr))
        else:
            valor_venal_itr_str = valor_preenchido(mat_data.get("itr")) or "_" * 20

        # Injeção condicional do item X (SIGEF/INCRA) baseado em limite de 200 hectares
        cods_sigef = list(dict.fromkeys(
            valor_preenchido(m.get("georreferenciamento"))
            for m in grupo if valor_preenchido(m.get("georreferenciamento"))
        ))
        codigo_sigef_exibicao = ", ".join(cods_sigef) or "_" * 20
        exibir_sigef = area_total_num >= 200.0
        bloco_sigef_html = ""
        if exibir_sigef:
            bloco_sigef_html = f"""
                    <div class="flex items-start gap-2">
                        <span class="font-bold text-slate-800 leading-none">X -</span>
                        <span>Certificação obtida junto ao SIGEF/INCRA {'códigos nºs' if len(cods_sigef) > 1 else 'código nº'} <strong class="text-slate-800 font-mono">{esc(codigo_sigef_exibicao)}</strong>.</span>
                    </div>
            """

        template = carregar_template("requerimento_ratificacao.html")
        return renderizar_template(template, {
            "nome_lote": nome_lote,
            "aviso_modelo_html": Html(str(_aviso_modelo_uf(prop_data.get("uf"))) + (
                _alerta_tela(
                    "Atenção: imóvel com área superior a 2.500 ha. Pela Lei 13.178/2015 (art. 2º) e art. 188, § 1º, da CF, "
                    "a ratificação depende de aprovação do Congresso Nacional: revise o requerimento antes de protocolar."
                ) if area_total_num > 2500.0 else "")),
            "comarca_exibicao": comarca_exibicao,
            "estado_nome": (nome_estado(prop_data.get("uf")) or "UF NÃO INFORMADA").upper(),
            "texto_requerimento": Html(texto_requerimento),
            "alvo_averbacao": alvo_averbacao,
            "valor_venal_itr_str": valor_venal_itr_str,
            "municipio": municipio,
            "uf": uf,
            "bloco_sigef_html": Html(bloco_sigef_html),
            "bloco_assinaturas_html": Html(bloco_assinaturas_html),
            "data_hoje_extenso": obter_data_extenso(),
        })
