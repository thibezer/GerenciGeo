"""
Módulo de Geometria e Topologia Cadastral (GerenciGeo)
Validação de simplicidade poligonal (OGC / SIGEF / INCRA),
detecção determinística de autointerseções e desentrelaçamento 2-Opt geométrico e métrico.
"""
import math
from typing import List, Dict, Any, Tuple


def _ponto_no_segmento(a: Tuple[float, float], b: Tuple[float, float],
                       c: Tuple[float, float], eps: float = 1e-9) -> bool:
    """Verifica se o ponto colinear b está contido no retângulo delimitador de [a, c]."""
    return (
        min(a[0], c[0]) - eps <= b[0] <= max(a[0], c[0]) + eps
        and min(a[1], c[1]) - eps <= b[1] <= max(a[1], c[1]) + eps
    )


def _sobreposicao_colinear_1d(a: Tuple[float, float], b: Tuple[float, float],
                              c: Tuple[float, float], d: Tuple[float, float],
                              eps: float = 1e-9) -> bool:
    """Verifica se dois segmentos colineares têm sobreposição de comprimento maior que eps."""
    eixo = 0 if abs(b[0] - a[0]) >= abs(b[1] - a[1]) else 1
    ab_min, ab_max = sorted((a[eixo], b[eixo]))
    cd_min, cd_max = sorted((c[eixo], d[eixo]))
    return min(ab_max, cd_max) - max(ab_min, cd_min) > eps


def segmentos_se_cruzam(p1: Tuple[float, float], p2: Tuple[float, float],
                        p3: Tuple[float, float], p4: Tuple[float, float],
                        eps: float = 1e-12, eps_bbox: float = 1e-9) -> bool:
    """
    Determina se o segmento (p1, p2) intercepta ou se sobrepõe ao segmento (p3, p4),
    incluindo cruzamentos em X, sobreposição colinear e toque de vértice no interior de outro segmento.
    Segmentos que apenas compartilham uma extremidade (adjacentes) sem sobreposição retornam False.
    """
    def orientacao(a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> int:
        val = (b[1] - a[1]) * (c[0] - b[0]) - (b[0] - a[0]) * (c[1] - b[1])
        if abs(val) <= eps:
            return 0  # Colinear
        return 1 if val > 0 else 2  # 1: Horário, 2: Anti-horário

    o1 = orientacao(p1, p2, p3)
    o2 = orientacao(p1, p2, p4)
    o3 = orientacao(p3, p4, p1)
    o4 = orientacao(p3, p4, p2)

    compartilha_vertice = (p1 == p3 or p1 == p4 or p2 == p3 or p2 == p4)
    if compartilha_vertice:
        # Só há conflito entre segmentos com vértice comum se forem colineares e se sobrepuserem
        if o1 == 0 and o2 == 0 and o3 == 0 and o4 == 0:
            return _sobreposicao_colinear_1d(p1, p2, p3, p4, eps_bbox)
        return False

    # Interseção estrita quando os pontos estão em lados opostos
    if o1 != 0 and o2 != 0 and o3 != 0 and o4 != 0:
        return (o1 != o2) and (o3 != o4)

    # Casos colineares sem extremidade comum: sobreposição de trechos ou vértice encostando em outro segmento
    if o1 == 0 and _ponto_no_segmento(p1, p3, p2, eps_bbox):
        return True
    if o2 == 0 and _ponto_no_segmento(p1, p4, p2, eps_bbox):
        return True
    if o3 == 0 and _ponto_no_segmento(p3, p1, p4, eps_bbox):
        return True
    if o4 == 0 and _ponto_no_segmento(p3, p2, p4, eps_bbox):
        return True

    return False


def _obter_coordenadas_ponto(p: Dict[str, Any]) -> Tuple[float, float]:
    """Retorna a melhor coordenada (lat, lon) disponível para o ponto."""
    lat = p.get("lat_corrigido") if p.get("lat_corrigido") is not None else p.get("lat")
    lon = p.get("lon_corrigido") if p.get("lon_corrigido") is not None else p.get("lon")
    return float(lat or 0.0), float(lon or 0.0)


def _distancia_metrica_2d(p1: Dict[str, Any], p2: Dict[str, Any]) -> float:
    """Calcula a distância métrica euclidiana aproximada entre dois pontos em metros, priorizando coordenadas corrigidas."""
    e1 = p1.get("e_corrigido") if p1.get("e_corrigido") is not None else p1.get("e_original")
    n1 = p1.get("n_corrigido") if p1.get("n_corrigido") is not None else p1.get("n_original")
    e2 = p2.get("e_corrigido") if p2.get("e_corrigido") is not None else p2.get("e_original")
    n2 = p2.get("n_corrigido") if p2.get("n_corrigido") is not None else p2.get("n_original")
    if e1 is not None and n1 is not None and e2 is not None and n2 is not None:
        try:
            dx = float(e1) - float(e2)
            dy = float(n1) - float(n2)
            return math.hypot(dx, dy)
        except (ValueError, TypeError):
            pass

    lat1, lon1 = _obter_coordenadas_ponto(p1)
    lat2, lon2 = _obter_coordenadas_ponto(p2)
    lat_med = math.radians((lat1 + lat2) / 2.0)
    dx = (lon1 - lon2) * math.cos(lat_med) * 111319.5
    dy = (lat1 - lat2) * 111139.0
    return math.hypot(dx, dy)


def detectar_autointersecoes_poligono(pontos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Identifica todos os pares de segmentos não adjacentes que se cruzam no perímetro fechado.
    Retorna uma lista descritiva dos conflitos topológicos encontrados.
    """
    n = len(pontos)
    if n < 4:
        return []

    coords = [_obter_coordenadas_ponto(p) for p in pontos]
    cruzamentos = []

    for i in range(n):
        p1, p2 = coords[i], coords[(i + 1) % n]
        # Compara com segmentos não adjacentes (evita i, i-1 e i+1)
        limite_fim = n if i > 0 else n - 1
        for j in range(i + 2, limite_fim):
            p3, p4 = coords[j], coords[(j + 1) % n]
            if segmentos_se_cruzam(p1, p2, p3, p4):
                nome1 = pontos[i].get("nome_vertice") or f"P{i+1}"
                nome2 = pontos[(i + 1) % n].get("nome_vertice") or f"P{((i + 1) % n) + 1}"
                nome3 = pontos[j].get("nome_vertice") or f"P{j+1}"
                nome4 = pontos[(j + 1) % n].get("nome_vertice") or f"P{((j + 1) % n) + 1}"

                cruzamentos.append({
                    "segmento_1": f"{nome1} -> {nome2}",
                    "segmento_2": f"{nome3} -> {nome4}",
                    "indices": (i, (i + 1) % n, j, (j + 1) % n),
                    "descricao": f"Segmento ({nome1} → {nome2}) cruza com ({nome3} → {nome4})"
                })

    return cruzamentos


def _pode_inverter_subrota_com_travamentos(pontos: List[Dict[str, Any]], inicio: int, fim: int) -> bool:
    """
    Verifica se a inversão do intervalo [inicio : fim] não divide ao meio nenhum bloco travado.
    Um bloco travado só pode ser invertido se estiver 100% contido dentro de [inicio : fim]
    ou 100% fora de [inicio : fim].
    """
    seqs_no_intervalo = set()
    for idx in range(inicio, fim + 1):
        seq = pontos[idx].get("sequencia_travada_id")
        if seq:
            seqs_no_intervalo.add(str(seq))

    if not seqs_no_intervalo:
        return True

    # Verifica se algum ponto dessa mesma sequência está fora do intervalo
    for idx, p in enumerate(pontos):
        if idx < inicio or idx > fim:
            seq = p.get("sequencia_travada_id")
            if seq and str(seq) in seqs_no_intervalo:
                return False  # O bloco seria cortado ao meio!

    return True


def desembaracar_poligono_2opt(pontos_ordenados: List[Dict[str, Any]], max_iter: int = 300) -> List[Dict[str, Any]]:
    """
    Aplica o algoritmo 2-Opt geométrico e métrico:
    1. Elimina autointerseções e cruzamentos em X do polígono fechado.
    2. Otimiza o comprimento perimetral, eliminando dobras internas, linhas duplas e zig-zags.
    Preserva 100% a integridade de blocos com sequencia_travada_id.
    """
    n = len(pontos_ordenados)
    if n < 4:
        return pontos_ordenados

    lista = list(pontos_ordenados)

    # ── Fase 1: Desentrelaçamento de Autointerseções Estritas ──────────────
    melhorou = True
    iter_count = 0
    while melhorou and iter_count < max_iter:
        melhorou = False
        iter_count += 1
        coords = [_obter_coordenadas_ponto(p) for p in lista]

        for i in range(n):
            p1, p2 = coords[i], coords[(i + 1) % n]
            limite_fim = n if i > 0 else n - 1

            for j in range(i + 2, limite_fim):
                p3, p4 = coords[j], coords[(j + 1) % n]

                if segmentos_se_cruzam(p1, p2, p3, p4):
                    sub_ini = i + 1
                    sub_fim = j

                    if _pode_inverter_subrota_com_travamentos(lista, sub_ini, sub_fim):
                        lista[sub_ini:sub_fim + 1] = list(reversed(lista[sub_ini:sub_fim + 1]))
                        melhorou = True
                        break

            if melhorou:
                break

    # ── Fase 2: Otimização Métrica de Comprimento Euclidiano (2-Opt TSP) ───
    # Elimina dobras paralelas, ziguezagues e rotas de ida-e-volta internas
    melhorou = True
    iter_count = 0
    while melhorou and iter_count < max_iter:
        melhorou = False
        iter_count += 1

        for i in range(n):
            limite_fim = n if i > 0 else n - 1
            for j in range(i + 2, limite_fim):
                p1, p2 = lista[i], lista[(i + 1) % n]
                p3, p4 = lista[j], lista[(j + 1) % n]

                d_atual = _distancia_metrica_2d(p1, p2) + _distancia_metrica_2d(p3, p4)
                d_nova = _distancia_metrica_2d(p1, p3) + _distancia_metrica_2d(p2, p4)

                if d_nova < d_atual - 1e-4:
                    sub_ini = i + 1
                    sub_fim = j

                    if _pode_inverter_subrota_com_travamentos(lista, sub_ini, sub_fim):
                        lista[sub_ini:sub_fim + 1] = list(reversed(lista[sub_ini:sub_fim + 1]))
                        melhorou = True
                        break

            if melhorou:
                break

    return lista
