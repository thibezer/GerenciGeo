import os
import re
import math
import sqlite3
import logging
import csv
import pandas as pd
from utils.transformer_cache import get_transformer
from database.connection import execute_query, DatabaseManager

logger = logging.getLogger(__name__)

class TxtGeodesicParser:
    def __init__(self, levantamento_id: int, matricula_id: int = None, base_escolhida_id: int = None, inverter_ne: bool = False, fuso_utm: int = None):
        self.levantamento_id = levantamento_id
        self.matricula_id = matricula_id
        self.base_escolhida_id = base_escolhida_id
        self.inverter_ne = inverter_ne
        # Fuso UTM em que as coordenadas do arquivo estão; quando informado tem prioridade sobre a inferência
        self.fuso_utm = fuso_utm
        # Layout ('rtk' ou 'topcon') do último arquivo lido por processar_arquivo
        self.layout_detectado = None

    def identificar_layout(self, linhas: list) -> str:
        """
        Analisa as primeiras linhas válidas para determinar se o layout é RTK ou Topcon (Estático).
        Topcon: Sempre possui 7 colunas (Nome, N, E, H, SigN, SigE, SigZ) e todas de 2 a 7 são numéricas.
        RTK: Possui 8 colunas, onde a 5ª coluna é uma descrição textual (ex: 'set_base' ou 'rover').
        """
        for linha in linhas:
            linha_limpa = linha.strip()
            if not linha_limpa or linha_limpa.startswith("#"):
                continue
            
            partes = [p.strip() for p in linha_limpa.split(",")]
            if len(partes) == 7:
                # Topcon clássico tem 7 colunas
                return "topcon"
            elif len(partes) >= 8:
                quinta_coluna = partes[4]
                if quinta_coluna.lower() in ["set_base", "rover", "base_rtk", "rtk_base", "base", "set-base"]:
                    return "rtk"
                try:
                    float(quinta_coluna)
                    return "topcon"
                except ValueError:
                    return "rtk"
        
        # Fallback seguro
        return "topcon"

    def obter_base_ppp(self, base_id: int = None) -> dict:
        """
        Varre o levantamento no banco para encontrar a coordenada corrigida da base.
        Se base_id for fornecido, busca especificamente aquela base por ID.
        Se base_id for None, não tentará adivinhar (retorna None).
        """
        if not base_id:
            return None
            
        query = """
            SELECT id, nome_vertice, lat, lon, alt, sigma_lat, sigma_lon, sigma_alt
            FROM pontos 
            WHERE id = ? AND lat IS NOT NULL AND lat != 0.0
        """
        params = (base_id,)
            
        try:
            row = execute_query(query, params=params, fetch_one=True)
            if row:
                return dict(row)
        except Exception as e:
            logger.error(f"[PARSER] Erro ao buscar base no banco (base_id={base_id}): {e}")
        return None

    def _normalizar_linhas_texto(self, linhas_brutas: list) -> list:
        linhas_normalizadas = []
        linhas_validas = []
        
        for l in linhas_brutas:
            l_clean = l.strip()
            if not l_clean or l_clean.startswith("#"):
                continue
            linhas_validas.append(l_clean)
            
        if not linhas_validas:
            return linhas_brutas

        sample = "\n".join(linhas_validas[:10])
        delimitador = ","
        
        try:
            sniffer = csv.Sniffer()
            dialect = sniffer.sniff(sample, delimiters=[',', ';', '\t', ' '])
            delimitador = dialect.delimiter
        except Exception:
            # Fallback robusto por contagem simples
            delimitadores_possiveis = [',', ';', '\t', ' ']
            contagens = {d: 0 for d in delimitadores_possiveis}
            for l in linhas_validas[:10]:
                for d in delimitadores_possiveis:
                    contagens[d] += l.count(d)
            
            max_cont = 0
            for d in delimitadores_possiveis:
                if contagens[d] > max_cont:
                    max_cont = contagens[d]
                    delimitador = d

        logger.info(f"[PARSER] Delimitador autodetectado: '{delimitador}'")

        for l in linhas_brutas:
            l_clean = l.strip()
            if not l_clean:
                linhas_normalizadas.append("")
                continue
            if l_clean.startswith("#"):
                linhas_normalizadas.append(l_clean)
                continue
                
            if delimitador == ' ':
                partes = l_clean.split()
            else:
                partes = [p.strip() for p in l_clean.split(delimitador)]
                
            nova_linha = ",".join(partes)
            linhas_normalizadas.append(nova_linha)
            
        return linhas_normalizadas

    def _converter_planilha_para_linhas_csv(self, caminho_arquivo: str, ext: str) -> list:
        logger.info(f"[PARSER] Lendo planilha {ext} via Pandas...")
        if ext == '.ods':
            df = pd.read_excel(caminho_arquivo, engine='odf')
        else:
            df = pd.read_excel(caminho_arquivo)
            
        linhas_csv = []
        for _, row in df.iterrows():
            valores = []
            for val in row.values:
                if pd.isna(val):
                    valores.append("")
                else:
                    if isinstance(val, (int, float)):
                        if isinstance(val, float) and val.is_integer():
                            valores.append(str(int(val)))
                        else:
                            valores.append(str(val))
                    else:
                        valores.append(str(val).strip())
            linhas_csv.append(",".join(valores))
            
        return linhas_csv

    @staticmethod
    def _eh_dms(valor: str) -> bool:
        """Verifica se o texto representa uma coordenada em Graus:Minutos:Segundos (ex: -24:09:49.78113)."""
        return bool(re.match(r"^[+-]?\d{1,3}:\d{1,2}:\d{1,2}(?:\.\d+)?$", valor.strip()))

    @staticmethod
    def _eh_float(valor: str) -> bool:
        v = valor.strip()
        if not v:
            return False
        try:
            float(v)
            return True
        except ValueError:
            return False

    @staticmethod
    def _safe_float(valor: str, default: float = 0.0) -> float:
        v = valor.strip()
        if not v:
            return default
        try:
            return float(v)
        except ValueError:
            return default

    def _extrair_atributos_linha(self, partes: list, layout: str) -> tuple:
        """
        Extrai (descricao, sig_n, sig_e, sig_z) de forma adaptativa para os layouts reais de campo:
        - 4 cols: Nome, N, E, Alt
        - 5-6 cols: Nome, N, E, Alt, Desc
        - 7 cols: Topcon (Nome, N, E, Alt, SigN, SigE, SigZ) ou com DMS
        - 8 cols RTK padrão: Nome, N, E, Alt, Desc, SigN, SigE, SigZ
        - 8 cols RTK com Lat/Lon GMS: Nome, N, E, Alt, Lat_DMS, Lon_DMS, Alt2, Desc
        - 9+ cols RTK com FixCode: Nome, N, E, Alt, Desc, FixCode, SigN, SigE, SigZ
        """
        n_cols = len(partes)
        if n_cols == 4:
            return "", 0.0, 0.0, 0.0

        if n_cols in (5, 6):
            desc = "" if self._eh_float(partes[4]) else partes[4].strip().lower()
            return desc, 0.0, 0.0, 0.0

        if n_cols == 7:
            if self._eh_dms(partes[4]) and self._eh_dms(partes[5]):
                return "", 0.0, 0.0, 0.0
            if self._eh_float(partes[4]) and self._eh_float(partes[5]) and self._eh_float(partes[6]):
                return "", self._safe_float(partes[4]), self._safe_float(partes[5]), self._safe_float(partes[6])
            desc = "" if self._eh_float(partes[4]) else partes[4].strip().lower()
            return desc, 0.0, 0.0, 0.0

        # 8 ou mais colunas
        if self._eh_dms(partes[4]) and self._eh_dms(partes[5]):
            # Formato RTK com Lat/Lon em GMS nas colunas 4 e 5, altitude repetida na 6 e descrição na 7
            desc = partes[7].strip().lower() if n_cols >= 8 else ""
            return desc, 0.0, 0.0, 0.0

        if n_cols >= 9 and partes[5].strip().isdigit() and self._eh_float(partes[6]) and self._eh_float(partes[7]):
            # Formato RTK com código de solução (ex: 1=Single, 4=Fixed) na coluna 5
            desc = "" if self._eh_float(partes[4]) else partes[4].strip().lower()
            return desc, self._safe_float(partes[6]), self._safe_float(partes[7]), self._safe_float(partes[8])

        if self._eh_float(partes[4]) and self._eh_float(partes[5]) and self._eh_float(partes[6]) and not self._eh_float(partes[7]):
            # Formato com sigmas nas colunas 4..6 e descrição na coluna 7
            return partes[7].strip().lower(), self._safe_float(partes[4]), self._safe_float(partes[5]), self._safe_float(partes[6])

        if layout == "rtk" or partes[4].strip() == "" or not self._eh_float(partes[4]):
            desc = partes[4].strip().lower()
            return desc, self._safe_float(partes[5]), self._safe_float(partes[6]), self._safe_float(partes[7])

        return "", self._safe_float(partes[4]), self._safe_float(partes[5]), self._safe_float(partes[6])

    def ler_arquivo(self, caminho_arquivo: str) -> tuple:
        """
        Lê o arquivo de texto ou planilha, normaliza o delimitador, detecta o layout e extrai os
        pontos brutos (UTM, já com a inversão N/E aplicada). Não acessa o banco de dados, por isso
        também é usado pela pré-visualização da Área de Triagem.
        Retorna (layout, pontos_brutos).
        """
        if not os.path.exists(caminho_arquivo):
            raise FileNotFoundError(f"Arquivo não localizado: {caminho_arquivo}")

        nome_arquivo = os.path.basename(caminho_arquivo)
        ext = os.path.splitext(caminho_arquivo)[1].lower()

        linhas = []
        if ext in ['.txt', '.csv']:
            with open(caminho_arquivo, "r", encoding="utf-8", errors="ignore") as f:
                linhas_brutas = f.readlines()
            linhas = self._normalizar_linhas_texto(linhas_brutas)
        elif ext in ['.xls', '.xlsx', '.ods']:
            linhas = self._converter_planilha_para_linhas_csv(caminho_arquivo, ext)
        else:
            # Fallback seguro para ler como texto
            with open(caminho_arquivo, "r", encoding="utf-8", errors="ignore") as f:
                linhas_brutas = f.readlines()
            linhas = self._normalizar_linhas_texto(linhas_brutas)

        layout = self.identificar_layout(linhas)
        logger.info(f"[PARSER] Layout identificado para {nome_arquivo}: {layout.upper()}")

        pontos_brutos = []

        # 1. Parsing Inicial e Identificação da Base Bruta (se RTK)
        for linha in linhas:
            linha_limpa = linha.strip()
            if not linha_limpa or linha_limpa.startswith("#"):
                continue

            partes = [p.strip() for p in linha_limpa.split(",")]
            if len(partes) < 4:
                continue

            try:
                nome = partes[0]
                n1 = float(partes[1])
                e1 = float(partes[2])
                alt = float(partes[3])
                
                inverter = self.inverter_ne
                if not inverter:
                    # Autodetecção determinística baseada na invariante UTM no Brasil
                    # E (Este) fica sempre entre 100.000m e 900.000m.
                    # N (Norte) no Hemisfério Sul fica sempre entre 5.000.000m e 10.000.000m.
                    # Se n1 (lido como N) for < 1.000.000m e e1 (lido como E) for > 1.000.000m,
                    # as coordenadas estão logicamente invertidas.
                    if n1 < 1000000.0 and e1 > 1000000.0:
                        inverter = True
                        logger.info(f"[PARSER] Autodetectada inversão N/E no ponto '{nome}': n_bruto={n1}, e_bruto={e1}. Corrigindo automaticamente.")

                if inverter:
                    norte = e1
                    este = n1
                else:
                    norte = n1
                    este = e1
                
                desc, sig_n, sig_e, sig_z = self._extrair_atributos_linha(partes, layout)

                ponto_dict = {
                    "nome": nome,
                    "n_original": norte,
                    "e_original": este,
                    "alt_original": alt,
                    "descricao": desc,
                    "sigma_n": sig_n,
                    "sigma_e": sig_e,
                    "sigma_z": sig_z
                }
                pontos_brutos.append(ponto_dict)

            except Exception as e:
                logger.warning(f"[PARSER] Linha descartada por inconsistência numérica: {linha_limpa}. Erro: {e}")
                continue

        return layout, pontos_brutos

    def processar_arquivo(self, caminho_arquivo: str) -> list:
        """
        Lê o arquivo de texto ou planilha, detecta o layout e, no layout RTK com base PPP escolhida,
        aplica a translação plana UTM de corpo rígido (vetor base PPP - base bruta) sobre todos os
        pontos, convertendo-os para lat/lon SIRGAS 2000 Geodésico.
        """
        nome_arquivo = os.path.basename(caminho_arquivo)
        layout, pontos_brutos = self.ler_arquivo(caminho_arquivo)
        self.layout_detectado = layout

        # 2. Resolução da Zona UTM e Instanciação Dinâmica dos Transformers
        # Prioridade: fuso informado na importação > longitude da base PPP > ponto já existente > fuso 22
        base_ppp = self.obter_base_ppp(self.base_escolhida_id)
        zona_utm = None
        if self.fuso_utm:
            zona_utm = int(self.fuso_utm)
            logger.info(f"[PARSER] Fuso UTM informado na importação: Zona {zona_utm}S")
        elif base_ppp:
            longitude_base = base_ppp["lon"]
            zona_utm = int((longitude_base + 180) / 6) + 1
            logger.info(f"[PARSER] Fuso UTM calculado dinamicamente: Zona {zona_utm}S com base na longitude {longitude_base:.6f}")
        else:
            try:
                query_any_pt = "SELECT lon FROM pontos WHERE levantamento_id = ? AND lon IS NOT NULL AND lon != 0.0 LIMIT 1"
                row_any_pt = execute_query(query_any_pt, params=(self.levantamento_id,), fetch_one=True)
                if row_any_pt:
                    longitude_pt = row_any_pt["lon"]
                    zona_utm = int((longitude_pt + 180) / 6) + 1
                    logger.info(f"[PARSER] Fuso UTM inferido a partir de ponto existente no banco: Zona {zona_utm}S com longitude {longitude_pt:.6f}")
            except Exception as e_fuso:
                logger.warning(f"[PARSER] Falha ao tentar inferir fuso a partir de pontos do levantamento: {e_fuso}")

            if zona_utm is None:
                zona_utm = 22
                logger.warning("[PARSER] Usando Fuso de Fallback: Zona 22S")

        epsg_dinamico = f"319{60 + zona_utm}"
        crs_geodesica = "epsg:4674"
        crs_plana = f"epsg:{epsg_dinamico}"

        transformer_to_utm = get_transformer(crs_geodesica, crs_plana, always_xy=True)
        transformer_to_latlon = get_transformer(crs_plana, crs_geodesica, always_xy=True)

        # 3. Algoritmo de Translação Computacional Rigorosa Plana UTM (Exclusivo RTK)
        aplicar_translace_plana = False
        delta_e = 0.0
        delta_n = 0.0
        delta_h = 0.0

        if layout == "rtk":
            base_bruta = None
            if base_ppp:
                # Tenta achar no arquivo um ponto com descrição "set_base"
                base_bruta = next((p for p in pontos_brutos if p["descricao"] == "set_base"), None)
                # Se não achar por descrição, tenta coincidir pelo nome exato do vértice geodésico
                if not base_bruta:
                    nome_base_db = base_ppp.get("nome_vertice", "").upper()
                    base_bruta = next((p for p in pontos_brutos if p["nome"].upper() == nome_base_db), None)
            
            if base_bruta:
                logger.info(f"[PARSER] Base bruta identificada no arquivo para amarração: {base_bruta['nome']}")
                
                if base_ppp:
                    # Converte a base PPP geodésica para UTM
                    e_base_corr, n_base_corr = transformer_to_utm.transform(base_ppp["lon"], base_ppp["lat"])
                    alt_base_corr = base_ppp["alt"]
                    
                    # Coordenadas UTM brutas da base do arquivo
                    e_base_bruta = base_bruta["e_original"]
                    n_base_bruta = base_bruta["n_original"]
                    alt_base_bruta = base_bruta["alt_original"]
                    
                    # Cálculo do Vetor de Translação Plana constante
                    delta_e = e_base_corr - e_base_bruta
                    delta_n = n_base_corr - n_base_bruta
                    delta_h = alt_base_corr - alt_base_bruta
                    
                    aplicar_translace_plana = True
                    logger.info(f"[PARSER] Vetor de Translação Plana UTM Calculado: dE={delta_e:.4f}m, dN={delta_n:.4f}m, dH={delta_h:.4f}m")
                else:
                    logger.warning("[PARSER] AVISO: Ponto de Base Bruta encontrado, mas nenhuma Base PPP processada existe no banco de dados para este levantamento.")
            else:
                if base_ppp:
                    raise ValueError(
                        f"Não foi possível localizar o ponto de amarração correspondente à base '{base_ppp['nome_vertice']}' "
                        f"dentro do arquivo RTK. Verifique se o nome do ponto no arquivo .txt coincide com o nome da base "
                        f"ou se o ponto está rotulado com 'set_base'."
                    )
                else:
                    logger.warning("[PARSER] AVISO: Arquivo no layout RTK mas sem ponto de amarração correspondente à base escolhida. A translação não será aplicada.")

        # 3.2. Validação Cruzada Topcon Tools x PPP (Item 11)
        if layout == "topcon" and base_ppp:
            nome_base_db = base_ppp.get("nome_vertice", "").upper()
            base_no_arquivo = next((p for p in pontos_brutos if p["nome"].upper() == nome_base_db), None)
            if base_no_arquivo:
                # Converte base PPP oficial para UTM
                e_base_corr, n_base_corr = transformer_to_utm.transform(base_ppp["lon"], base_ppp["lat"])
                alt_base_corr = base_ppp["alt"]
                
                # Compara com as coordenadas da base exportadas pelo Topcon Tools
                e_base_topcon = base_no_arquivo["e_original"]
                n_base_topcon = base_no_arquivo["n_original"]
                alt_base_topcon = base_no_arquivo["alt_original"]
                
                dist_3d = math.sqrt(
                    (e_base_corr - e_base_topcon)**2 + 
                    (n_base_corr - n_base_topcon)**2 + 
                    (alt_base_corr - alt_base_topcon)**2
                )
                
                logger.info(f"[VALIDACAO_CRUZADA] Comparando Base '{nome_base_db}' (Topcon vs PPP): Delta 3D = {dist_3d:.4f}m")
                if dist_3d > 0.05:
                    logger.warning(
                        f"[VALIDACAO_CRUZADA] ALERTA CRÍTICO: Divergência detectada entre o processamento do Topcon Tools "
                        f"e a base PPP oficial corrigida do IBGE. Delta 3D = {dist_3d:.4f}m (limite tolerável: 0.05m / 5cm). "
                        f"Verifique se processou a baseline no Topcon com a coordenada correta da base."
                    )

        # 4. Translação e Conversão Reversa em Lote
        # Determina a ordem inicial dinâmica incremental (evitando duplicidades de ordem perimetral)
        ordem_inicial = 1
        if self.matricula_id:
            query_max = "SELECT MAX(ordem_caminhamento) as max_ord FROM pontos WHERE levantamento_id = ? AND matricula_id = ?"
            params_max = (self.levantamento_id, self.matricula_id)
        else:
            query_max = "SELECT MAX(ordem_caminhamento) as max_ord FROM pontos WHERE levantamento_id = ?"
            params_max = (self.levantamento_id,)
            
        try:
            row_max = execute_query(query_max, params=params_max, fetch_one=True)
            if row_max and row_max["max_ord"] is not None:
                ordem_inicial = row_max["max_ord"] + 1
        except Exception as e_max:
            logger.warning(f"[PARSER] Erro ao buscar ordem máxima no banco: {e_max}")
            
        ordem = ordem_inicial
        pontos_processados = []
        nomes_vistos = set()

        for idx, p in enumerate(pontos_brutos):
            if aplicar_translace_plana:
                # Aplica translação rigorosa plana UTM de corpo rígido
                e_corrigido = p["e_original"] + delta_e
                n_corrigido = p["n_original"] + delta_n
                alt_corrigido = p["alt_original"] + delta_h
                
                # Retroprojeta UTM plana de volta para Geodésica elipsoidal no SIRGAS 2000
                lon_corrigido, lat_corrigido = transformer_to_latlon.transform(e_corrigido, n_corrigido)
            else:
                # Caso não translade, apenas converte de UTM para lat/lon
                lon_corrigido, lat_corrigido = transformer_to_latlon.transform(p["e_original"], p["n_original"])
                alt_corrigido = p["alt_original"]

            # Para layout RTK, controlamos a correção com base no sucesso da translação da base PPP.
            # Para layouts não-RTK (como Topcon estático processado fora), os rovers já estão corrigidos ("antes e depois").
            if layout == "rtk":
                status_ponto_final = "CORRIGIDO" if aplicar_translace_plana else "BRUTO"
                lat_corr_val = lat_corrigido if aplicar_translace_plana else None
                lon_corr_val = lon_corrigido if aplicar_translace_plana else None
                alt_corr_val = alt_corrigido if aplicar_translace_plana else None
                
                sigma_lat_prop = p["sigma_n"]
                sigma_lon_prop = p["sigma_e"]
                sigma_alt_prop = p["sigma_z"]
            else:
                status_ponto_final = "CORRIGIDO"
                lat_corr_val = lat_corrigido
                lon_corr_val = lon_corrigido
                alt_corr_val = alt_corrigido
                
                # Para rovers externos corrigidos, mantemos as incertezas originais do arquivo
                sigma_lat_prop = p["sigma_n"]
                sigma_lon_prop = p["sigma_e"]
                sigma_alt_prop = p["sigma_z"]

            nome_original = p["nome"].strip()
            nome_upper = nome_original.upper()
            match_completo = re.search(r"\b([A-Z]{3,4})-(M|P|V)-(\d+)\b", nome_upper)
            match_simples = re.search(r"\b(M|P|V)-(\d+)\b", nome_upper)
            
            if match_completo:
                tipo = match_completo.group(2)
            elif match_simples:
                tipo = match_simples.group(1)
            elif p.get("descricao") == "set_base" or "BASE" in nome_upper or re.match(r"^B\d{6}(_\d+)?$", nome_upper):
                # Ocupação de base no arquivo (set_base, "BASE" ou sessão do receptor como B040109):
                # é 'B' (fora do perímetro), nunca 'M' (marco de divisa)
                tipo = "B"
            elif nome_upper.startswith("M"):
                tipo = "M"
            elif nome_upper.startswith("V"):
                tipo = "V"
            else:
                tipo = "P"

            # Pontos de vizinhos (tipo V) já vêm finalizados/corrigidos por outros profissionais
            if tipo == "V":
                status_ponto_final = "CORRIGIDO"
                lat_corr_val = lat_corrigido
                lon_corr_val = lon_corrigido
                alt_corr_val = alt_corrigido

            # 1. Detecção de fechamento de polígono perimetral:
            # Se for o último ponto do arquivo e coincidir em nome e posição (< 0.20m) com o primeiro ponto,
            # trata-se de fechamento explícito do arquivo de campo (o GerenciGeo já fecha a topologia nativamente).
            if idx == len(pontos_brutos) - 1 and len(pontos_processados) >= 2:
                primeiro_pt = pontos_processados[0]
                dist_ao_primeiro = math.hypot(p["n_original"] - primeiro_pt["n_original"], p["e_original"] - primeiro_pt["e_original"])
                if nome_upper == primeiro_pt["nome_original"].upper() and dist_ao_primeiro < 0.20:
                    logger.info(f"[PARSER] Vértice final '{nome_original}' coincide com o ponto inicial ({dist_ao_primeiro:.3f}m). Ignorando duplicação de fechamento.")
                    continue

            # 2. Resolução inteligente de vértices com mesmo nome:
            # Caso o nome do vértice já exista neste arquivo, desambigua com sufixo _1, _2, etc.,
            # preservando o nome original na coluna nome_original e garantindo unicidade no banco.
            nome_final = nome_original
            if nome_final.upper() in nomes_vistos:
                sufixo = 1
                while f"{nome_original}_{sufixo}".upper() in nomes_vistos:
                    sufixo += 1
                nome_final = f"{nome_original}_{sufixo}"
                logger.info(f"[PARSER] Vértice com mesmo nome detectado: '{nome_original}' diferenciado para '{nome_final}'.")
            nomes_vistos.add(nome_final.upper())

            ponto_final = {
                "levantamento_id": self.levantamento_id,
                "matricula_id": self.matricula_id,
                "nome_vertice": nome_final,
                "nome_original": nome_original,
                "tipo_ponto": tipo,
                "lat": lat_corrigido,
                "lon": lon_corrigido,
                "alt": alt_corrigido,
                "sigma_lat": sigma_lat_prop,
                "sigma_lon": sigma_lon_prop,
                "sigma_alt": sigma_alt_prop,
                "ordem_caminhamento": None if tipo == "B" else ordem,
                "ignorar_poligono": 1 if tipo == "B" else 0,
                "n_original": p["n_original"],
                "e_original": p["e_original"],
                "alt_original": p["alt_original"],
                "lat_corrigido": lat_corr_val,
                "lon_corrigido": lon_corr_val,
                "alt_corrigido": alt_corr_val,
                "sigma_n": p["sigma_n"],
                "sigma_e": p["sigma_e"],
                "sigma_z": p["sigma_z"],
                "status_ponto": status_ponto_final,
                "ponto_base_id": self.base_escolhida_id,
                "arquivo_origem": nome_arquivo,
                "status_correcao": status_ponto_final,
                "fuso_utm": zona_utm
            }
            pontos_processados.append(ponto_final)
            if tipo != "B":
                ordem += 1

        return pontos_processados

    def persistir_no_banco(self, pontos: list) -> list:
        """
        Salva os pontos processados na tabela 'pontos' do SQLite de forma transacional e
        retorna uma lista com os IDs inseridos correspondentes.
        """
        try:
            with DatabaseManager() as conn:
                ids_inseridos = self._inserir_pontos(conn.cursor(), pontos)
                conn.commit()
            logger.info(f"[PARSER] {len(pontos)} pontos geodésicos persistidos com sucesso.")
            return ids_inseridos
        except Exception as e:
            logger.error(f"[PARSER] Erro crítico ao persistir pontos no banco: {e}")
            raise e

    def persistir_com_topologia(self, pontos: list) -> tuple:
        """
        Grava pontos e topologia perimetral numa ÚNICA transação: se qualquer etapa falhar,
        nada fica gravado. Usado na importação de um ou vários arquivos de uma vez.
        Retorna (ids_inseridos, total_segmentos).
        """
        try:
            with DatabaseManager() as conn:
                cursor = conn.cursor()
                ids_inseridos = self._inserir_pontos(cursor, pontos)
                total_segmentos = self._inserir_topologia(cursor, ids_inseridos, pontos)
                conn.commit()
            logger.info(f"[PARSER] {len(ids_inseridos)} pontos e {total_segmentos} segmentos persistidos na mesma transação.")
            return ids_inseridos, total_segmentos
        except Exception as e:
            logger.error(f"[PARSER] Erro crítico ao persistir importação (nada foi gravado): {e}")
            raise e

    @staticmethod
    def unir_lotes(lotes: list) -> list:
        """
        Junta os pontos processados de vários arquivos num único caminhamento: renumera a ordem de
        forma contínua a partir da ordem inicial do primeiro arquivo e desambigua vértices com mesmo nome.
        """
        pontos = [p for lote in lotes for p in lote]
        if not pontos:
            return pontos

        nomes_vistos = set()
        for p in pontos:
            nome_original = p.get("nome_original") or p["nome_vertice"]
            nome_atual = p["nome_vertice"]
            if nome_atual.upper() in nomes_vistos:
                sufixo = 1
                while f"{nome_original}_{sufixo}".upper() in nomes_vistos:
                    sufixo += 1
                nome_atual = f"{nome_original}_{sufixo}"
                logger.info(f"[PARSER] Vértice com mesmo nome entre arquivos: '{p['nome_vertice']}' ajustado para '{nome_atual}'.")
                p["nome_vertice"] = nome_atual
            nomes_vistos.add(nome_atual.upper())

        # Encontra a ordem inicial do primeiro vértice que não seja base
        ordem = 1
        for p in pontos:
            if p.get("tipo_ponto") != "B" and p.get("ordem_caminhamento") is not None:
                ordem = p["ordem_caminhamento"]
                break

        for p in pontos:
            if p.get("tipo_ponto") == "B":
                p["ordem_caminhamento"] = None
                p["ignorar_poligono"] = 1
            else:
                p["ordem_caminhamento"] = ordem
                p["ignorar_poligono"] = p.get("ignorar_poligono", 0)
                ordem += 1
        return pontos

    def _inserir_pontos(self, cursor, pontos: list) -> list:
        ids_inseridos = []
        query = """
            INSERT INTO pontos (
                levantamento_id, matricula_id, nome_vertice, nome_original, tipo_ponto, lat, lon, alt, 
                sigma_lat, sigma_lon, sigma_alt, ordem_caminhamento,
                n_original, e_original, alt_original, lat_corrigido, lon_corrigido, alt_corrigido,
                sigma_n, sigma_e, sigma_z, status_ponto, ponto_base_id,
                arquivo_origem, status_correcao, fuso_utm, ignorar_poligono
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        for p in pontos:
            nome_base = p.get("nome_original") or p["nome_vertice"]
            nome_final = p["nome_vertice"]
            tipo = p["tipo_ponto"]
            mat_id = p["matricula_id"]
            lev_id = p["levantamento_id"]

            # Garante que o nome_vertice não colida com nenhum vértice pré-existente no banco
            sufixo = 1
            while True:
                if mat_id is None:
                    cursor.execute(
                        "SELECT 1 FROM pontos WHERE levantamento_id = ? AND matricula_id IS NULL AND UPPER(nome_vertice) = UPPER(?)",
                        (lev_id, nome_final)
                    )
                else:
                    cursor.execute(
                        "SELECT 1 FROM pontos WHERE levantamento_id = ? AND matricula_id = ? AND UPPER(nome_vertice) = UPPER(?)",
                        (lev_id, mat_id, nome_final)
                    )
                if not cursor.fetchone():
                    break
                nome_final = f"{nome_base}_{sufixo}"
                logger.info(f"[PARSER] Vértice '{p['nome_vertice']}' já existe no banco. Ajustando para '{nome_final}'.")
                sufixo += 1

            p["nome_vertice"] = nome_final

            # Inserção com salvaguarda atômica contra qualquer concorrência ou restrição UNIQUE
            inserido = False
            while not inserido:
                try:
                    ignorar_pol = 1 if p["tipo_ponto"] == "B" else p.get("ignorar_poligono", 0)
                    cursor.execute(query, (
                        p["levantamento_id"], p["matricula_id"], p["nome_vertice"], p.get("nome_original", p["nome_vertice"]), p["tipo_ponto"],
                        p["lat"], p["lon"], p["alt"], p["sigma_lat"], p["sigma_lon"], p["sigma_alt"],
                        p["ordem_caminhamento"], p["n_original"], p["e_original"], p["alt_original"],
                        p["lat_corrigido"], p["lon_corrigido"], p["alt_corrigido"],
                        p["sigma_n"], p["sigma_e"], p["sigma_z"], p["status_ponto"], p["ponto_base_id"],
                        p["arquivo_origem"], p["status_correcao"], p.get("fuso_utm", 22),
                        ignorar_pol
                    ))
                    ids_inseridos.append(cursor.lastrowid)
                    inserido = True
                except sqlite3.IntegrityError as e_integ:
                    if "UNIQUE constraint failed" in str(e_integ):
                        nome_final = f"{nome_base}_{sufixo}"
                        p["nome_vertice"] = nome_final
                        sufixo += 1
                        logger.warning(f"[PARSER] Conflito UNIQUE detectado durante inserção. Tentando nome alternativo '{nome_final}'.")
                    else:
                        raise e_integ

        # Se a base de apoio estiver contida no próprio arquivo importado e nenhuma base prévia foi informada:
        # vincula automaticamente todos os rovers deste arquivo à base inserida.
        if not self.base_escolhida_id and ids_inseridos:
            base_ids = [
                id_pt for id_pt, p in zip(ids_inseridos, pontos)
                if p.get("tipo_ponto") == "B"
            ]
            if base_ids:
                id_base_arquivo = base_ids[0]
                placeholders = ','.join(['?'] * len(ids_inseridos))
                cursor.execute(
                    f"UPDATE pontos SET ponto_base_id = ? WHERE id IN ({placeholders}) AND tipo_ponto != 'B' AND ponto_base_id IS NULL",
                    (id_base_arquivo, *ids_inseridos)
                )
                logger.info(f"[PARSER] {len(ids_inseridos) - len(base_ids)} rovers do arquivo vinculados automaticamente à Base interna ID {id_base_arquivo}.")
                for p in pontos:
                    if p.get("tipo_ponto") != "B" and not p.get("ponto_base_id"):
                        p["ponto_base_id"] = id_base_arquivo

        return ids_inseridos

    def _inserir_topologia(self, cursor, ids_pontos: list, pontos_processados: list) -> int:
        if not self.matricula_id:
            logger.info("[PARSER] Matrícula não fornecida. Pontos salvos de forma geral sem gerar topologia perimetral.")
            return 0

        # Filtra apenas pontos que participam do perímetro da matrícula (exclui base 'B' e pontos marcados para ignorar)
        pontos_perimetro = [
            (id_pt, p) for id_pt, p in zip(ids_pontos, pontos_processados)
            if p.get("tipo_ponto") != "B" and p.get("ignorar_poligono", 0) != 1
        ]

        if len(pontos_perimetro) < 2:
            logger.info("[PARSER] Menos de 2 pontos de perímetro. Topologia perimetral não gerada.")
            return 0

        ids_perimetro = [item[0] for item in pontos_perimetro]
        pts_perimetro = [item[1] for item in pontos_perimetro]

        # Seleciona método padrão baseado no desvio do primeiro ponto perimetral
        primeiro_pt = pts_perimetro[0]
        metodo_padrao = "PG1" if primeiro_pt.get("sigma_lat", 0.0) > 0.0 else "MC1"
        
        query_seg = """
            INSERT INTO segmentos (
                levantamento_id, matricula_id, ponto_inicio_id, ponto_fim_id, 
                confrontante_id, tipo_limite_sigef, metodo_posicionamento_sigef
            ) VALUES (?, ?, ?, ?, NULL, 'LN1', ?)
        """
        # Divisas intermediárias (Ponto A -> Ponto B)
        for i in range(len(ids_perimetro) - 1):
            cursor.execute(query_seg, (
                self.levantamento_id, self.matricula_id, 
                ids_perimetro[i], ids_perimetro[i+1], metodo_padrao
            ))
            
        # REGRA ESTRITA: Segmento final de fechamento de polígono (Último -> Primeiro)
        cursor.execute(query_seg, (
            self.levantamento_id, self.matricula_id, 
            ids_perimetro[-1], ids_perimetro[0], metodo_padrao
        ))
        logger.info(f"[PARSER] Topologia perimetral criada com sucesso: {len(ids_perimetro)} segmentos gerados (excluindo bases).")
        return len(ids_perimetro)
