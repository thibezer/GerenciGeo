"""Operações geométricas puras sobre polígonos perimetrais (Shoelace, extremo norte, ordenação horária)."""

from typing import Sequence

from services.geodesia.projecoes import calcular_zona_utm_segura, latlon_to_utm


def calcular_area_shoelace(
    pontos_en: Sequence[tuple[float, float]],
    sinalizada: bool = False,
) -> float:
    """
    Calcula a área plana de um polígono pela Fórmula de Gauss (Shoelace) em metros quadrados.
    Quando `sinalizada=True`, retorna positiva para sentido anti-horário e negativa para horário.
    """
    n = len(pontos_en)
    if n < 3:
        return 0.0

    soma = 0.0
    for i in range(n):
        e_curr, n_curr = pontos_en[i]
        e_next, n_next = pontos_en[(i + 1) % n]
        soma += (float(e_curr) * float(n_next)) - (float(e_next) * float(n_curr))

    area_sinalizada = soma / 2.0
    return area_sinalizada if sinalizada else abs(area_sinalizada)


def encontrar_indice_extremo_norte(pontos: Sequence[dict]) -> int:
    """
    Identifica o índice do ponto mais ao norte (maior latitude),
    com desempate pela maior longitude (mais a leste).
    """
    if not pontos:
        raise ValueError("Lista de pontos vazia para encontrar extremo norte.")

    ponto_norte_idx = 0
    max_lat = -999.0
    max_lon = -999.0

    for idx, pt in enumerate(pontos):
        lat = float(pt["lat"])
        lon = float(pt["lon"])
        if lat > max_lat:
            max_lat = lat
            max_lon = lon
            ponto_norte_idx = idx
        elif abs(lat - max_lat) < 1e-9:
            if lon > max_lon:
                max_lon = lon
                ponto_norte_idx = idx

    return ponto_norte_idx


def ordenar_perimetro_horario_extremo_norte(pontos: Sequence[dict]) -> dict:
    """
    Ordena uma sequência de pontos de polígono no sentido horário iniciando pelo vértice
    mais ao norte (Norma INCRA / SIGEF), sem efeitos colaterais em banco de dados.
    """
    pontos_validos = []
    for pt in (pontos or []):
        if pt.get("lat") is not None and pt.get("lon") is not None:
            try:
                float(pt["lat"])
                float(pt["lon"])
                pontos_validos.append(dict(pt))
            except (ValueError, TypeError):
                continue

    n = len(pontos_validos)
    if n < 3:
        return {
            "sucesso": False,
            "erro": "São necessários pelo menos 3 pontos com coordenadas para ordenar a poligonal.",
        }

    ponto_norte_idx = encontrar_indice_extremo_norte(pontos_validos)
    ponto_norte = pontos_validos[ponto_norte_idx]

    zona_utm = calcular_zona_utm_segura(pontos_validos[0]["lon"])
    pontos_en = [
        latlon_to_utm(float(pt["lat"]), float(pt["lon"]), zona_utm=zona_utm, hemisferio="S")[:2]
        for pt in pontos_validos
    ]

    area_sinalizada = calcular_area_shoelace(pontos_en, sinalizada=True)
    orientacao_original = "ANTI-HORÁRIO" if area_sinalizada > 0.0 else "HORÁRIO"

    if area_sinalizada > 0.0:
        pontos_validos.reverse()
        for idx, pt in enumerate(pontos_validos):
            if pt is ponto_norte:
                ponto_norte_idx = idx
                break

    pontos_ordenados = pontos_validos[ponto_norte_idx:] + pontos_validos[:ponto_norte_idx]

    return {
        "sucesso": True,
        "pontos_ordenados": pontos_ordenados,
        "total_vertices": n,
        "orientacao_original": orientacao_original,
        "ponto_inicial": ponto_norte.get("nome_vertice"),
        "area_sinalizada_m2": area_sinalizada,
        "zona_utm": zona_utm,
    }
