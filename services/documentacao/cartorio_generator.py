import logging

logger = logging.getLogger(__name__)

class CartorioReportGenerator:
    @staticmethod
    def gerar_requerimento_cartorio_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "") -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_requerimento_cartorio_html
        return gerar_requerimento_cartorio_html(lev_id, matricula_id, numero_trt, data_trt)

    @staticmethod
    def gerar_declaracao_responsabilidade_html(lev_id: int, matricula_id: int) -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_declaracao_responsabilidade_html
        return gerar_declaracao_responsabilidade_html(lev_id, matricula_id)

    @staticmethod
    def gerar_laudo_tecnico_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "", equipamento: str = "") -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_laudo_tecnico_html
        return gerar_laudo_tecnico_html(lev_id, matricula_id, numero_trt, data_trt, equipamento)

    @staticmethod
    def gerar_anexo_grafico_html(lev_id: int, matricula_id: int, confrontante_id: int, c_nome: str, c_matricula: str) -> tuple[str, dict]:
        from services.documentacao.cartorio.anuencias import gerar_anexo_grafico_html
        return gerar_anexo_grafico_html(lev_id, matricula_id, confrontante_id, c_nome, c_matricula)

    @staticmethod
    def gerar_js_inicializacao_mapas(lista_mapas_data: list[dict]) -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_js_inicializacao_mapas
        return gerar_js_inicializacao_mapas(lista_mapas_data)

    @staticmethod
    def gerar_declaracao_anuencia_html(
        lev_id: int, 
        matricula_id: int, 
        confrontante_id: int, 
        apenas_corpo: bool = False, 
        dados_comuns: dict = None, 
        retornar_map_data: bool = False,
        omitir_cpf_vazio: bool = False,
    ) -> str | tuple[str, dict]:
        from services.documentacao.cartorio.anuencias import gerar_declaracao_anuencia_html
        return gerar_declaracao_anuencia_html(
            lev_id, matricula_id, confrontante_id, apenas_corpo, dados_comuns, retornar_map_data,
            omitir_cpf_vazio=omitir_cpf_vazio,
        )


    @staticmethod
    def gerar_declaracao_anuencia_lote_html(lev_id: int, matricula_id: int, confrontantes_ids: str = None, omitir_cpf_vazio: bool = False) -> str:
        from services.documentacao.cartorio.anuencias import gerar_declaracao_anuencia_lote_html
        return gerar_declaracao_anuencia_lote_html(lev_id, matricula_id, confrontantes_ids, omitir_cpf_vazio=omitir_cpf_vazio)

    @staticmethod
    def gerar_termo_responsabilidade_sigef_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "") -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_termo_responsabilidade_sigef_html
        return gerar_termo_responsabilidade_sigef_html(lev_id, matricula_id, numero_trt, data_trt)

    @staticmethod
    def gerar_manual_proprietario_html(lev_id: int, matricula_id: int) -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_manual_proprietario_html
        return gerar_manual_proprietario_html(lev_id, matricula_id)

    @staticmethod
    def gerar_declaracao_anuencia_desmembramento_html(lev_id: int, matricula_id: int, codigo_cns: str = None, qtd_parcelas: int = 3) -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_declaracao_anuencia_desmembramento_html
        return gerar_declaracao_anuencia_desmembramento_html(lev_id, matricula_id, codigo_cns, qtd_parcelas)

    @staticmethod
    def gerar_requerimento_averbacao_casamento_html(lev_id: int = None, matricula_id: int = None, cliente_id: int = None, params: dict = None) -> str:
        from services.documentacao.cartorio.laudos_imovel import gerar_requerimento_averbacao_casamento_html
        return gerar_requerimento_averbacao_casamento_html(lev_id, matricula_id, cliente_id, params)

    @staticmethod
    def gerar_declaracao_dispensa_via_html(lev_id: int, matricula_id: int, numero_trt: str = None, data_trt: str = "", confrontante_id: int = None, faixa_dominio_m: str = "", faixa_nao_edificante_m: str = "") -> str:
        from services.documentacao.cartorio.dispensa_via import gerar_declaracao_dispensa_via_html
        return gerar_declaracao_dispensa_via_html(lev_id, matricula_id, numero_trt, data_trt, confrontante_id, faixa_dominio_m, faixa_nao_edificante_m)

    @staticmethod
    def obter_preview_divisa_confrontante(lev_id: int, matricula_id: int, confrontante_id: int) -> dict:
        from services.documentacao.cartorio.anuencias import obter_preview_divisa_confrontante
        return obter_preview_divisa_confrontante(lev_id, matricula_id, confrontante_id)



