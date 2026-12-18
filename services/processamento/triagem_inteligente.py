import os
import shutil
import time
import math
from datetime import datetime
import logging

import logging

from services.geodesia.constantes import FUSO_UTM_PADRAO
from services.geodesia.projecoes import ecef_to_geodesic

logger = logging.getLogger(__name__)

def xyz_to_llh(x, y, z):
    """Converte coordenadas XYZ (ECEF) para Latitude e Longitude (GRS80/SIRGAS 2000)"""
    if abs(x) < 1 or abs(y) < 1:
        return 0, 0
    lat, lon, _ = ecef_to_geodesic(x, y, z)
    return lat, lon

def ler_metadados_rinex(caminho_arquivo):
    metadados = {
        'arquivo': caminho_arquivo, 
        'marcador': 'DESCONHECIDO', 
        'inicio': None, 
        'fim': None,
        'lat': 0.0,
        'lon': 0.0
    }
    
    # 0. Barreira de Segurança: Impede a leitura de arquivos binários
    if caminho_arquivo.upper().endswith(".GNS") or caminho_arquivo.upper().endswith(".ZHD"):
        return metadados

    try:
        # 1. Leitura do cabeçalho baseada nas colunas oficiais do formato RINEX
        with open(caminho_arquivo, 'r', encoding='utf-8', errors='ignore') as f:
            for linha in f:
                # Linhas válidas de cabeçalho RINEX devem ter no mínimo 60 caracteres
                if len(linha) < 60:
                    continue
                    
                conteudo = linha[:60].strip()
                rotulo = linha[60:].strip()
                
                if "END OF HEADER" in rotulo:
                    break
                    
                if "MARKER NAME" in rotulo and conteudo:
                    metadados['marcador'] = conteudo
                    
                elif "APPROX POSITION XYZ" in rotulo:
                    try:
                        partes = conteudo.split()
                        x, y, z = float(partes[0]), float(partes[1]), float(partes[2])
                        metadados['lat'], metadados['lon'] = xyz_to_llh(x, y, z)
                    except Exception as e:
                        logger.debug(f"Erro ao ler APPROX POSITION XYZ: {e}")
                        
                elif "TIME OF FIRST OBS" in rotulo:
                    try:
                        partes = conteudo.split()
                        metadados['inicio'] = datetime(int(partes[0]), int(partes[1]), int(partes[2]), int(partes[3]), int(partes[4]), int(float(partes[5])))
                    except Exception as e:
                        logger.debug(f"Erro ao ler TIME OF FIRST OBS: {e}")
                        
                elif "TIME OF LAST OBS" in rotulo:
                    try:
                        partes = conteudo.split()
                        metadados['fim'] = datetime(int(partes[0]), int(partes[1]), int(partes[2]), int(partes[3]), int(partes[4]), int(float(partes[5])))
                    except Exception as e:
                        logger.debug(f"Erro ao ler TIME OF LAST OBS: {e}")

        # 2. Fallback rigoroso para buscar o FIM do rastreio
        if not metadados['fim'] and metadados['inicio']:
            try:
                # Evita crash de IO limitando a leitura ao tamanho real do arquivo
                tamanho_arq = os.path.getsize(caminho_arquivo)
                offset = min(8000, tamanho_arq) 
                
                with open(caminho_arquivo, 'rb') as f:
                    f.seek(-offset, 2)
                    linhas_finais = f.read().decode('utf-8', errors='ignore').splitlines()
                    
                    for linha in reversed(linhas_finais):
                        # Padrão RINEX 3
                        if linha.startswith("> "):
                            p = linha[2:].split()
                            if len(p) >= 6:
                                try:
                                    metadados['fim'] = datetime(int(p[0]), int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(float(p[5])))
                                    break
                                except Exception as e:
                                    logger.debug(f"Erro ao converter data fim fallback RINEX 3: {e}")
                        # Padrão RINEX 2: Busca garantida usando fatiamento da string
                        elif len(linha) >= 26:
                            ano_str = linha[0:3].strip()
                            mes_str = linha[3:6].strip()
                            dia_str = linha[6:9].strip()
                            hr_str  = linha[9:12].strip()
                            min_str = linha[12:15].strip()
                            seg_str = linha[15:26].strip()
                            
                            if ano_str.isdigit() and mes_str.isdigit() and dia_str.isdigit():
                                try:
                                    ano = int(ano_str)
                                    ano = ano + 2000 if ano < 80 else (ano + 1900 if ano < 100 else ano)
                                    # Validação temporal lógica
                                    mes, dia = int(mes_str), int(dia_str)
                                    if 1 <= mes <= 12 and 1 <= dia <= 31:
                                        metadados['fim'] = datetime(ano, mes, dia, int(hr_str), int(min_str), int(float(seg_str)))
                                        break
                                except Exception as e:
                                    logger.debug(f"Erro ao converter data fim fallback RINEX 2: {e}")
            except Exception as e:
                print(f"[TRIAGEM] Erro no Fallback: {e}")
                
            # Fallback do fallback
            if not metadados['fim']:
                metadados['fim'] = datetime.fromtimestamp(os.path.getmtime(caminho_arquivo))
                
        return metadados
    except Exception as e:
        print(f"[TRIAGEM] Erro de leitura em {caminho_arquivo}: {e}")
        return None

def copiar_original_gns(caminho_rinex, pasta_destino):
    """Tenta localizar o arquivo .GNS original na pasta pai e copia para o destino"""
    try:
        # A pasta_origem do rinex é 'Rinex_Temporario', a pasta raiz é o nível acima
        pasta_temp = os.path.dirname(caminho_rinex)
        pasta_raiz = os.path.dirname(pasta_temp)
        nome_base = os.path.splitext(os.path.basename(caminho_rinex))[0]
        
        # Remove sufixos comuns de rinex (ex: '24o' -> o '24' some)
        # Se o nome for 'PONTO1_24o', o nome base é 'PONTO1_24'
        # Vamos tentar um match aproximado
        for f in os.listdir(pasta_raiz):
            if f.lower().startswith(nome_base[:8].lower()) and f.lower().endswith(".gns"):
                origem_gns = os.path.join(pasta_raiz, f)
                shutil.copy2(origem_gns, pasta_destino)
                return True
    except Exception as e:
        logger.debug(f"Erro ao copiar arquivo GNS original: {e}")
    return False

def organizar_rastreios(pasta_origem, pasta_destino_hgo, msg_queue=None):
    time.sleep(2) 
    
    arquivos_obs = [a for a in os.listdir(pasta_origem) if a.lower().endswith("o") or a.lower().endswith(".obs")]
    
    if msg_queue:
        msg_queue.put({"tipo": "log", "mensagem": f"[TRIAGEM] Encontrados {len(arquivos_obs)} arquivos RINEX para análise."})

    rastreios = []
    
    for arquivo in arquivos_obs:
        caminho_completo = os.path.join(pasta_origem, arquivo)
        dados = ler_metadados_rinex(caminho_completo)
        
        if dados and dados['inicio'] and dados['fim']:
            dados['duracao'] = (dados['fim'] - dados['inicio']).total_seconds()
            dados['rovers'] = []
            rastreios.append(dados)
            
    if not rastreios:
        if msg_queue: msg_queue.put({"tipo": "log", "mensagem": "[TRIAGEM] AVISO: Nenhum metadado temporal válido encontrado."})
        return []

    rastreios.sort(key=lambda x: x['duracao'], reverse=True)
    
    bases = []
    rovers_orfaos = []
    
    for r in rastreios:
        foi_agrupado = False
        for b in bases:
            if b['inicio'] <= r['inicio'] and b['fim'] >= r['fim']:
                b['rovers'].append(r)
                foi_agrupado = True
                break
        
        if not foi_agrupado:
            # Eleição inteligente de base (Item 7)
            marcador_upper = str(r.get('marcador', '')).upper()
            contem_termo_base = "BASE" in marcador_upper or "PPP" in marcador_upper or marcador_upper.startswith("M-") or marcador_upper.startswith("M_") or marcador_upper == 'DESCONHECIDO'
            
            if len(bases) == 0:
                bases.append(r)
            elif r['duracao'] >= 7200 or (r['duracao'] >= 3600 and contem_termo_base):
                bases.append(r)
            else:
                rovers_orfaos.append(r)
            
    for base in bases:
        nome_pasta = f"Pronto_HGO_Base_{base['marcador']}_{base['inicio'].strftime('%Y%m%d')}"
        caminho_pasta_hgo = os.path.join(pasta_destino_hgo, nome_pasta)
        os.makedirs(caminho_pasta_hgo, exist_ok=True)
        
        try:
            shutil.copy2(base['arquivo'], caminho_pasta_hgo)
            copiar_original_gns(base['arquivo'], caminho_pasta_hgo)
        except shutil.SameFileError:
            pass
        except Exception as e:
            logger.error(f"Erro ao copiar arquivos base para HGO: {e}")
            
        for rover in base['rovers']:
            try:
                shutil.copy2(rover['arquivo'], caminho_pasta_hgo)
                copiar_original_gns(rover['arquivo'], caminho_pasta_hgo)
            except shutil.SameFileError:
                pass
            except Exception as e:
                logger.error(f"Erro ao copiar arquivos rover para HGO: {e}")
                
    if msg_queue:
        msg_queue.put({"tipo": "log", "mensagem": f"[TRIAGEM] Identificada(s) {len(bases)} Base(s) e alocados os Rovers."})
