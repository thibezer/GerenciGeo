"""
services/processamento/vertices_virtuais.py
Módulo de cálculo analítico e propagação rigorosa de incertezas para vértices virtuais (PA1/PA2).
Padrão INCRA/SIGEF (3ª Edição) - SIRGAS 2000.
"""

from dataclasses import dataclass
from enum import Enum
import math
import re
from typing import Tuple, Optional, List, Set
import numpy as np


class LadoOffset(str, Enum):
    DIREITA = "DIREITA"
    ESQUERDA = "ESQUERDA"


@dataclass(frozen=True)
class PontoApoio:
    nome: str
    este: float
    norte: float
    altitude: float
    sigma_este: float
    sigma_norte: float
    sigma_altitude: float
    lat: Optional[float] = None
    lon: Optional[float] = None
    fuso_utm: int = 22


@dataclass(frozen=True)
class ResultadoVerticeVirtual:
    nome: str
    este: float
    norte: float
    altitude: float
    sigma_este: float
    sigma_norte: float
    sigma_altitude: float
    sigma_planimetrico: float
    tipo_ponto: str = "V"
    # Códigos SIGEF (Manual 2ª ed., Tab. 7): PA1 = Paralela, PA2 = Interseção de Retas
    metodo: str = "PA2"
    conforme_norma_incra: bool = True
    alerta: str = ""
    angulo_intersecao_graus: float = 0.0
    # Geodésicas SIRGAS 2000 do vértice (disponíveis quando o cálculo é feito no SGL)
    lat: Optional[float] = None
    lon: Optional[float] = None


class MotorVerticesVirtuais:
    """
    Motor matemático para determinação analítica de vértices virtuais (Tipo 'V')
    pelos métodos PA1 (Paralela/Faixa de Domínio) e PA2 (Interseção de Alinhamentos),
    com propagação estocástica rigorosa de incertezas (LPV) por matriz Jacobiana numérica.
    """
    TOLERANCIA_ARTIFICIAL = 0.50  # Limite Artificial (LA) = 0.50 m (Norma Técnica INCRA)
    EPSILON_SINGULARIDADE = 1e-7
    ANGULO_MINIMO_GRAUS = 1.0     # Rejeição de interseções extremamente oblíquas/instáveis

    @staticmethod
    def _preparar_sgl(pontos: List[PontoApoio]):
        """
        Quando todos os pontos possuem (lat, lon), converte para o Sistema Geodésico Local (SGL)
        centrado na média das coordenadas geocêntricas ECEF (Manual INCRA 2ª Ed., item 3.8.1.b).
        Retorna `(pontos_sgl, converter_para_utm)` ou `None` quando em modo cartesiano puro.
        """
        if not pontos or any(p.lat is None or p.lon is None for p in pontos):
            return None

        from services.geodesia.projecoes import geodesic_to_ecef, ecef_to_geodesic, latlon_to_utm

        xyz = np.array(
            [geodesic_to_ecef(float(p.lat), float(p.lon), float(p.altitude)) for p in pontos],
            dtype=float,
        )
        xyz0 = np.mean(xyz, axis=0)
        lat0, lon0, _ = ecef_to_geodesic(float(xyz0[0]), float(xyz0[1]), float(xyz0[2]))

        phi0 = math.radians(lat0)
        lam0 = math.radians(lon0)
        sp, cp = math.sin(phi0), math.cos(phi0)
        sl, cl = math.sin(lam0), math.cos(lam0)
        rot = np.array([
            [-sl, cl, 0.0],
            [-sp * cl, -sp * sl, cp],
            [cp * cl, cp * sl, sp],
        ], dtype=float)

        enu = (xyz - xyz0) @ rot.T
        fuso = int(pontos[0].fuso_utm or 22)

        pontos_sgl = [
            PontoApoio(
                nome=p.nome,
                este=float(enu[i, 0]),
                norte=float(enu[i, 1]),
                altitude=p.altitude,
                sigma_este=p.sigma_este,
                sigma_norte=p.sigma_norte,
                sigma_altitude=p.sigma_altitude,
                lat=p.lat,
                lon=p.lon,
                fuso_utm=fuso,
            )
            for i, p in enumerate(pontos)
        ]

        def sgl_para_utm(e_sgl: float, n_sgl: float) -> Tuple[float, float, Optional[float], Optional[float]]:
            xyz_pt = xyz0 + rot.T @ np.array([float(e_sgl), float(n_sgl), 0.0], dtype=float)
            lat_v, lon_v, _ = ecef_to_geodesic(float(xyz_pt[0]), float(xyz_pt[1]), float(xyz_pt[2]))
            e_utm, n_utm, _ = latlon_to_utm(lat_v, lon_v, zona_utm=fuso)
            return float(e_utm), float(n_utm), float(lat_v), float(lon_v)

        return pontos_sgl, sgl_para_utm

    @staticmethod
    def _alerta_extrapolacao(rotulo: str, t: float) -> str:
        """Avisa quando o vértice cai fora do segmento medido (altitude e posição extrapoladas)."""
        if -0.001 <= t <= 1.001:
            return ""
        return f"Vértice fora do segmento {rotulo} (t={t:.2f}): posição e altitude extrapoladas."

    @staticmethod
    def _calcular_offset_pa1(
        p1: np.ndarray, p2: np.ndarray, distancia: float, lado: LadoOffset
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Calcula os dois pontos da diretriz paralela a partir do alinhamento do eixo.
        Sentido de avanço de p1 para p2:
        - DIREITA: [dN/L, -dE/L]
        - ESQUERDA: [-dN/L, dE/L]
        """
        delta = p2 - p1
        comprimento = float(np.linalg.norm(delta))
        if comprimento < 1e-5:
            raise ValueError("Os vértices do eixo são coincidentes ou a distância é inferior a 0.01 mm.")

        sinal = 1.0 if lado == LadoOffset.DIREITA else -1.0
        # Vetor normal unitário [dE, dN] -> [dN/L, -dE/L] para a direita
        normal_unitaria = np.array([delta[1] / comprimento, -delta[0] / comprimento])
        vetor_deslocamento = sinal * distancia * normal_unitaria

        return p1 + vetor_deslocamento, p2 + vetor_deslocamento

    @classmethod
    def _intersecao_retas_2d(
        cls, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray, p4: np.ndarray
    ) -> Tuple[np.ndarray, float, float]:
        """
        Calcula o ponto de interseção bidimensional entre a reta (p1->p2) e (p3->p4).
        Retorna:
            (ponto_intersecao [E, N], denominador D, angulo_intersecao_graus)
        """
        x1, y1 = float(p1[0]), float(p1[1])
        x2, y2 = float(p2[0]), float(p2[1])
        x3, y3 = float(p3[0]), float(p3[1])
        x4, y4 = float(p4[0]), float(p4[1])

        l1 = math.hypot(x2 - x1, y2 - y1)
        l2 = math.hypot(x4 - x3, y4 - y3)
        if l1 < 1e-5 or l2 < 1e-5:
            raise ValueError("Um ou ambos os alinhamentos possuem comprimento nulo.")

        denominador = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(denominador) < cls.EPSILON_SINGULARIDADE:
            raise ValueError("Alinhamentos paralelos ou coincidentes. Interseção indeterminada.")

        # Ângulo de interseção theta = arcsin(|D| / (L1 * L2))
        sin_theta = min(1.0, max(0.0, abs(denominador) / (l1 * l2)))
        theta_rad = math.asin(sin_theta)
        theta_graus = math.degrees(theta_rad)

        if theta_graus < cls.ANGULO_MINIMO_GRAUS:
            raise ValueError(
                f"Ângulo de interseção muito agudo ({theta_graus:.2f}° < {cls.ANGULO_MINIMO_GRAUS}°). "
                "Condicionamento numérico instável para determinação de vértice seguro."
            )

        k1 = x1 * y2 - y1 * x2
        k2 = x3 * y4 - y3 * x4

        px = (k1 * (x3 - x4) - (x1 - x2) * k2) / denominador
        py = (k1 * (y3 - y4) - (y1 - y2) * k2) / denominador

        return np.array([px, py]), denominador, theta_graus

    @classmethod
    def calcular_combo_pa1_pa2(
        cls,
        eixo_1: PontoApoio,
        eixo_2: PontoApoio,
        divisa_1: PontoApoio,
        divisa_2: PontoApoio,
        largura_faixa: float,
        lado: LadoOffset,
        nome_vertice: str = "V01",
    ) -> ResultadoVerticeVirtual:
        """
        Executa o cálculo conjugado PA1 + PA2:
        1. Desloca o eixo (eixo_1 -> eixo_2) pela largura de faixa na lateralidade informada (PA1).
        2. Intercepta a diretriz paralela resultante com a divisa confrontante (divisa_1 -> divisa_2) (PA2).
        3. Realiza a Lei de Propagação de Variâncias (LPV) via diferenciação numérica central (Jacobiana 2x8).
        4. Interpola a altitude elipsoidal h_V e propaga a incerteza vertical.
        5. Audita conformidade com a tolerância de Limite Artificial do INCRA (<= 0.50 m).
        """
        if largura_faixa < 0:
            raise ValueError("A largura da faixa de domínio não pode ser negativa.")

        sgl_ctx = cls._preparar_sgl([eixo_1, eixo_2, divisa_1, divisa_2])
        if sgl_ctx is not None:
            pts_sgl, sgl_para_utm = sgl_ctx
            eixo_1, eixo_2, divisa_1, divisa_2 = pts_sgl
        else:
            sgl_para_utm = None

        p_e1 = np.array([eixo_1.este, eixo_1.norte], dtype=float)
        p_e2 = np.array([eixo_2.este, eixo_2.norte], dtype=float)
        p_d1 = np.array([divisa_1.este, divisa_1.norte], dtype=float)
        p_d2 = np.array([divisa_2.este, divisa_2.norte], dtype=float)

        # 1. Função vetorial pura para a propagação da incerteza: Y = f(X)
        def resolver_plano(X: np.ndarray) -> np.ndarray:
            pe1 = X[0:2]
            pe2 = X[2:4]
            pd1 = X[4:6]
            pd2 = X[6:8]
            off_1, off_2 = cls._calcular_offset_pa1(pe1, pe2, largura_faixa, lado)
            coords, _, _ = cls._intersecao_retas_2d(off_1, off_2, pd1, pd2)
            return coords

        # Vetor de parâmetros observados X0 (8x1)
        X0 = np.concatenate([p_e1, p_e2, p_d1, p_d2])
        coords_v, _, angulo_intersecao = cls._intersecao_retas_2d(
            *cls._calcular_offset_pa1(p_e1, p_e2, largura_faixa, lado),
            p_d1,
            p_d2,
        )

        # 2. Matriz de Variâncias-Covariâncias de Entrada (Σ_X 8x8)
        sigmas_x = np.array([
            eixo_1.sigma_este, eixo_1.sigma_norte,
            eixo_2.sigma_este, eixo_2.sigma_norte,
            divisa_1.sigma_este, divisa_1.sigma_norte,
            divisa_2.sigma_este, divisa_2.sigma_norte,
        ], dtype=float)
        Sigma_X = np.diag(sigmas_x**2)

        # 3. Cálculo da Matriz Jacobiana (J 2x8) via Diferenças Centrais
        h = 1e-5
        J = np.zeros((2, 8), dtype=float)
        for i in range(8):
            X_forward = X0.copy()
            X_backward = X0.copy()
            X_forward[i] += h
            X_backward[i] -= h
            J[:, i] = (resolver_plano(X_forward) - resolver_plano(X_backward)) / (2.0 * h)

        # 4. Propagação de Covariâncias: Σ_Y = J * Σ_X * J^T (2x2)
        Sigma_Y = J @ Sigma_X @ J.T

        sigma_este = float(np.sqrt(max(0.0, Sigma_Y[0, 0])))
        sigma_norte = float(np.sqrt(max(0.0, Sigma_Y[1, 1])))
        sigma_p = float(math.hypot(sigma_este, sigma_norte))

        # 5. Interpolação Altimétrica ao longo do vetor da divisa confrontante materializada (D1 -> D2)
        delta_divisa = p_d2 - p_d1
        norma2_divisa = float(np.dot(delta_divisa, delta_divisa))
        if norma2_divisa < 1e-6:
            t = 0.0
        else:
            t = float(np.dot(coords_v - p_d1, delta_divisa) / norma2_divisa)

        alt_v = float(divisa_1.altitude + t * (divisa_2.altitude - divisa_1.altitude))
        sigma_alt = float(math.sqrt((1.0 - t)**2 * (divisa_1.sigma_altitude**2) + (t**2) * (divisa_2.sigma_altitude**2)))

        conforme = sigma_p <= cls.TOLERANCIA_ARTIFICIAL
        avisos = []
        if not conforme:
            avisos.append(
                f"Precisão planimétrica de {sigma_p:.3f} m excede o limite regulamentar do INCRA ({cls.TOLERANCIA_ARTIFICIAL:.2f} m)."
            )
        aviso_t = cls._alerta_extrapolacao("da divisa", t)
        if aviso_t:
            avisos.append(aviso_t)
        alerta = " ".join(avisos)

        e_out, n_out, lat_out, lon_out = (
            sgl_para_utm(float(coords_v[0]), float(coords_v[1]))
            if sgl_para_utm is not None
            else (float(coords_v[0]), float(coords_v[1]), None, None)
        )

        return ResultadoVerticeVirtual(
            nome=nome_vertice,
            este=round(e_out, 3),
            lat=lat_out,
            lon=lon_out,
            norte=round(n_out, 3),
            altitude=round(alt_v, 3),
            sigma_este=round(sigma_este, 4),
            sigma_norte=round(sigma_norte, 4),
            sigma_altitude=round(sigma_alt, 4),
            sigma_planimetrico=round(sigma_p, 4),
            tipo_ponto="V",
            metodo="PA2",
            conforme_norma_incra=conforme,
            alerta=alerta,
            angulo_intersecao_graus=round(angulo_intersecao, 2),
        )

    @classmethod
    def calcular_pa2_puro(
        cls,
        alinhamento1_p1: PontoApoio,
        alinhamento1_p2: PontoApoio,
        alinhamento2_p1: PontoApoio,
        alinhamento2_p2: PontoApoio,
        nome_vertice: str = "V01",
    ) -> ResultadoVerticeVirtual:
        """
        Executa o cálculo PA2 Puro (interseção analítica de 2 alinhamentos sem offset).
        Propagação estocástica por LPV Jacobiana (2x8).
        """
        sgl_ctx = cls._preparar_sgl([alinhamento1_p1, alinhamento1_p2, alinhamento2_p1, alinhamento2_p2])
        if sgl_ctx is not None:
            pts_sgl, sgl_para_utm = sgl_ctx
            alinhamento1_p1, alinhamento1_p2, alinhamento2_p1, alinhamento2_p2 = pts_sgl
        else:
            sgl_para_utm = None

        p1 = np.array([alinhamento1_p1.este, alinhamento1_p1.norte], dtype=float)
        p2 = np.array([alinhamento1_p2.este, alinhamento1_p2.norte], dtype=float)
        p3 = np.array([alinhamento2_p1.este, alinhamento2_p1.norte], dtype=float)
        p4 = np.array([alinhamento2_p2.este, alinhamento2_p2.norte], dtype=float)

        def resolver_plano(X: np.ndarray) -> np.ndarray:
            pt1 = X[0:2]
            pt2 = X[2:4]
            pt3 = X[4:6]
            pt4 = X[6:8]
            coords, _, _ = cls._intersecao_retas_2d(pt1, pt2, pt3, pt4)
            return coords

        X0 = np.concatenate([p1, p2, p3, p4])
        coords_v, _, angulo_intersecao = cls._intersecao_retas_2d(p1, p2, p3, p4)

        sigmas_x = np.array([
            alinhamento1_p1.sigma_este, alinhamento1_p1.sigma_norte,
            alinhamento1_p2.sigma_este, alinhamento1_p2.sigma_norte,
            alinhamento2_p1.sigma_este, alinhamento2_p1.sigma_norte,
            alinhamento2_p2.sigma_este, alinhamento2_p2.sigma_norte,
        ], dtype=float)
        Sigma_X = np.diag(sigmas_x**2)

        h = 1e-5
        J = np.zeros((2, 8), dtype=float)
        for i in range(8):
            X_forward = X0.copy()
            X_backward = X0.copy()
            X_forward[i] += h
            X_backward[i] -= h
            J[:, i] = (resolver_plano(X_forward) - resolver_plano(X_backward)) / (2.0 * h)

        Sigma_Y = J @ Sigma_X @ J.T

        sigma_este = float(np.sqrt(max(0.0, Sigma_Y[0, 0])))
        sigma_norte = float(np.sqrt(max(0.0, Sigma_Y[1, 1])))
        sigma_p = float(math.hypot(sigma_este, sigma_norte))

        # Interpolação altimétrica média entre os dois alinhamentos
        delta1 = p2 - p1
        norma2_1 = float(np.dot(delta1, delta1))
        t1 = float(np.dot(coords_v - p1, delta1) / norma2_1) if norma2_1 > 1e-6 else 0.0
        alt_1 = float(alinhamento1_p1.altitude + t1 * (alinhamento1_p2.altitude - alinhamento1_p1.altitude))

        delta2 = p4 - p3
        norma2_2 = float(np.dot(delta2, delta2))
        t2 = float(np.dot(coords_v - p3, delta2) / norma2_2) if norma2_2 > 1e-6 else 0.0
        alt_2 = float(alinhamento2_p1.altitude + t2 * (alinhamento2_p2.altitude - alinhamento2_p1.altitude))

        alt_v = (alt_1 + alt_2) / 2.0
        sigma_alt1 = math.sqrt((1.0 - t1)**2 * (alinhamento1_p1.sigma_altitude**2) + (t1**2) * (alinhamento1_p2.sigma_altitude**2))
        sigma_alt2 = math.sqrt((1.0 - t2)**2 * (alinhamento2_p1.sigma_altitude**2) + (t2**2) * (alinhamento2_p2.sigma_altitude**2))
        sigma_alt = math.sqrt(sigma_alt1**2 + sigma_alt2**2) / 2.0

        conforme = sigma_p <= cls.TOLERANCIA_ARTIFICIAL
        avisos = []
        if not conforme:
            avisos.append(
                f"Precisão planimétrica de {sigma_p:.3f} m excede o limite regulamentar do INCRA ({cls.TOLERANCIA_ARTIFICIAL:.2f} m)."
            )
        for rotulo, t_seg in (("da Linha 1", t1), ("da Linha 2", t2)):
            aviso_t = cls._alerta_extrapolacao(rotulo, t_seg)
            if aviso_t:
                avisos.append(aviso_t)
        alerta = " ".join(avisos)

        e_out, n_out, lat_out, lon_out = (
            sgl_para_utm(float(coords_v[0]), float(coords_v[1]))
            if sgl_para_utm is not None
            else (float(coords_v[0]), float(coords_v[1]), None, None)
        )

        return ResultadoVerticeVirtual(
            nome=nome_vertice,
            este=round(e_out, 3),
            lat=lat_out,
            lon=lon_out,
            norte=round(n_out, 3),
            altitude=round(alt_v, 3),
            sigma_este=round(sigma_este, 4),
            sigma_norte=round(sigma_norte, 4),
            sigma_altitude=round(sigma_alt, 4),
            sigma_planimetrico=round(sigma_p, 4),
            tipo_ponto="V",
            metodo="PA2",
            conforme_norma_incra=conforme,
            alerta=alerta,
            angulo_intersecao_graus=round(angulo_intersecao, 2),
        )

    @classmethod
    def gerar_nomes_unicos(
        cls,
        prefixo: str,
        quantidade: int,
        nomes_existentes: Optional[Set[str]] = None,
        indice_inicial: int = 1,
    ) -> List[str]:
        """
        Gera uma sequência de identificadores únicos para vértices virtuais
        evitando rigorosamente colisões com nomes já persistidos no banco.
        Exemplo: prefixo 'V' -> ['V-01', 'V-02'], ou se já existirem até 04 -> ['V-05', 'V-06'].
        """
        raw_prefix = (prefixo or "V").strip().upper()
        match_full = re.match(r"^([A-Z_]+)[-_]?(\d+)$", raw_prefix)
        if match_full:
            base_prefix = match_full.group(1)
            num_sugerido = int(match_full.group(2))
            if indice_inicial == 1:
                indice_inicial = num_sugerido
        else:
            base_prefix = raw_prefix.rstrip("-_ ")
            if not base_prefix:
                base_prefix = "V"

        sep = "" if (raw_prefix.endswith("-") or raw_prefix.endswith("_")) else "-"
        ocupados = {str(n).strip().upper() for n in (nomes_existentes or set()) if n}

        max_num = 0
        padrao = re.compile(rf"^{re.escape(base_prefix)}[-_]?(\d+)$", re.IGNORECASE)
        for n in ocupados:
            m = padrao.match(n)
            if m:
                try:
                    num = int(m.group(1))
                    if num > max_num:
                        max_num = num
                except ValueError:
                    pass

        if max_num > 0:
            proximo = max(indice_inicial, max_num + 1)
        else:
            proximo = max(1, indice_inicial)

        nomes_gerados = []
        for _ in range(quantidade):
            while True:
                candidato = f"{base_prefix}{sep}{proximo:02d}"
                if candidato.upper() not in ocupados:
                    nomes_gerados.append(candidato)
                    ocupados.add(candidato.upper())
                    proximo += 1
                    break
                proximo += 1
        return nomes_gerados

    @classmethod
    def _sigma_canto_offset(cls, tres: List[PontoApoio], distancia: float, lado: LadoOffset) -> Tuple[float, float]:
        """σE/σN do canto deslocado entre dois segmentos consecutivos (3 pontos de apoio), por diferenças centrais."""

        def canto(X: np.ndarray) -> np.ndarray:
            a, b, c = X[0:2], X[2:4], X[4:6]
            s1 = cls._calcular_offset_pa1(a, b, distancia, lado)
            s2 = cls._calcular_offset_pa1(b, c, distancia, lado)
            coords, _, _ = cls._intersecao_retas_2d(s1[0], s1[1], s2[0], s2[1])
            return coords

        X0 = np.array([v for p in tres for v in (p.este, p.norte)], dtype=float)
        sigmas = np.array([v for p in tres for v in (p.sigma_este, p.sigma_norte)], dtype=float)
        h = 1e-5
        J = np.zeros((2, 6), dtype=float)
        for k in range(6):
            fw, bw = X0.copy(), X0.copy()
            fw[k] += h
            bw[k] -= h
            J[:, k] = (canto(fw) - canto(bw)) / (2.0 * h)
        sigma_y = J @ np.diag(sigmas ** 2) @ J.T
        return float(np.sqrt(max(0.0, sigma_y[0, 0]))), float(np.sqrt(max(0.0, sigma_y[1, 1])))

    @classmethod
    def calcular_offset_polilinha(
        cls,
        pontos: List[PontoApoio],
        distancia: float,
        lado: LadoOffset,
        prefixo_nome: str = "V",
        indice_inicial: int = 1,
        nomes_existentes: Optional[Set[str]] = None,
    ) -> List[ResultadoVerticeVirtual]:
        """
        Calcula o deslocamento paralelo (estilo OFFSET do AutoCAD) para uma cadeia/sequência
        de vértices de apoio, gerando os vértices virtuais correspondentes com interseção
        analítica nos cantos intermediários e propagação estocástica INCRA/SIGEF.
        """
        if distancia < 0:
            raise ValueError("A distância de offset não pode ser negativa.")
        if len(pontos) < 2:
            raise ValueError("São necessários pelo menos 2 pontos para calcular o deslocamento paralelo.")

        sgl_ctx = cls._preparar_sgl(pontos)
        if sgl_ctx is not None:
            pontos, sgl_para_utm = sgl_ctx
        else:
            sgl_para_utm = None

        num_pts = len(pontos)
        # 1. Calcula os segmentos deslocados para cada trecho consecutivo
        segmentos_offset = []
        for i in range(num_pts - 1):
            p1 = np.array([pontos[i].este, pontos[i].norte], dtype=float)
            p2 = np.array([pontos[i + 1].este, pontos[i + 1].norte], dtype=float)
            off_p1, off_p2 = cls._calcular_offset_pa1(p1, p2, distancia, lado)
            segmentos_offset.append((off_p1, off_p2))

        resultados: List[ResultadoVerticeVirtual] = []

        nomes_v = cls.gerar_nomes_unicos(
            prefixo=prefixo_nome,
            quantidade=num_pts,
            nomes_existentes=nomes_existentes,
            indice_inicial=indice_inicial,
        )

        for i in range(num_pts):
            pt_origem = pontos[i]
            nome_v = nomes_v[i]

            if i == 0:
                # Primeiro vértice: extremidade inicial do primeiro segmento deslocado
                coord = segmentos_offset[0][0]
                metodo = "PA1"
                angulo = 90.0
            elif i == num_pts - 1:
                # Último vértice: extremidade final do último segmento deslocado
                coord = segmentos_offset[-1][1]
                metodo = "PA1"
                angulo = 90.0
            else:
                # Vértice intermediário: interseção analítica dos dois segmentos adjacentes
                seg_ant = segmentos_offset[i - 1]
                seg_post = segmentos_offset[i]
                metodo = "PA1"
                usar_media = False
                try:
                    coord, _, angulo = cls._intersecao_retas_2d(
                        seg_ant[0], seg_ant[1],
                        seg_post[0], seg_post[1]
                    )
                    # Miter limit (CAD): se o canto for excessivamente agudo e a projeção
                    # exceder 2.5x a distância de offset, corta o pico para evitar invasão de divisa
                    orig_pt = np.array([pt_origem.este, pt_origem.norte], dtype=float)
                    dist_canto = float(np.linalg.norm(coord - orig_pt))
                    if dist_canto > max(2.5 * distancia, 1.0):
                        usar_media = True
                except ValueError:
                    usar_media = True

                if usar_media:
                    # Se forem colineares, muito agudos ou excederem o miter limit, usa a média vetorial dos cantos
                    coord = (seg_ant[1] + seg_post[0]) / 2.0
                    angulo = 180.0
                    metodo = "PA1"

            # Incertezas propagadas a partir do ponto de apoio original com ruído analítico de offset (2 cm)
            sigma_e = float(math.hypot(pt_origem.sigma_este, 0.02))
            sigma_n = float(math.hypot(pt_origem.sigma_norte, 0.02))
            if 0 < i < num_pts - 1 and not usar_media:
                # Canto: a posição depende dos 3 pontos de apoio (i-1, i, i+1); propaga por LPV (Jacobiana 2x6)
                sig_e_c, sig_n_c = cls._sigma_canto_offset(pontos[i - 1:i + 2], distancia, lado)
                sigma_e = float(math.hypot(sig_e_c, 0.02))
                sigma_n = float(math.hypot(sig_n_c, 0.02))
            sigma_alt = float(pt_origem.sigma_altitude)
            sigma_p = float(math.hypot(sigma_e, sigma_n))

            conforme = sigma_p <= cls.TOLERANCIA_ARTIFICIAL
            alerta = "" if conforme else (
                f"Precisão de {sigma_p:.3f} m excede o limite regulamentar do INCRA ({cls.TOLERANCIA_ARTIFICIAL:.2f} m)."
            )

            e_out, n_out, lat_out, lon_out = (
                sgl_para_utm(float(coord[0]), float(coord[1]))
                if sgl_para_utm is not None
                else (float(coord[0]), float(coord[1]), None, None)
            )

            resultados.append(
                ResultadoVerticeVirtual(
                    nome=nome_v,
                    este=round(e_out, 3),
            lat=lat_out,
            lon=lon_out,
                    norte=round(n_out, 3),
                    altitude=round(float(pt_origem.altitude), 3),
                    sigma_este=round(sigma_e, 4),
                    sigma_norte=round(sigma_n, 4),
                    sigma_altitude=round(sigma_alt, 4),
                    sigma_planimetrico=round(sigma_p, 4),
                    tipo_ponto="V",
                    metodo=metodo,
                    conforme_norma_incra=conforme,
                    alerta=alerta,
                    angulo_intersecao_graus=round(float(angulo), 2),
                )
            )

        return resultados
