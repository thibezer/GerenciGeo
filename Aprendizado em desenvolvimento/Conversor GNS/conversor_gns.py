"""Interface unificada do Conversor Nativo .GNS -> RINEX 2.11 / 3.04 (GerenciGeo).

Combina em passe único de leitura:
- `gns_header`: leitura do cabeçalho de 672 bytes, altura de antena V60 e rejeição de vazios;
- `gns_nmea`: extração rápida de horários UTC, qualidade, gaps, geoid_sep e posição UTM;
- `gns_obs`: decodificação binária de observações GNSS e emissão RINEX 2.11 / 3.04;
- `gns_nav`: decodificação binária de efemérides G/R/E/C e emissão `.YYn`/`.YYg` / `.YYp`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

try:
    from .gns_header import GnsHeader, parse_header_gns
    from .gns_nav import (
        decodificar_navegacao_gns,
        exportar_rinex_nav_211,
        exportar_rinex_nav_304,
    )
    from .gns_nmea import GnsTriagem, analisar_arquivo_gns, analisar_nmea_gns, cruzar_bases_e_rovers
    from .gns_obs import (
        decodificar_observacoes_gns,
        exportar_rinex_211,
        exportar_rinex_304,
    )
except ImportError:
    from gns_header import GnsHeader, parse_header_gns
    from gns_nav import (
        decodificar_navegacao_gns,
        exportar_rinex_nav_211,
        exportar_rinex_nav_304,
    )
    from gns_nmea import GnsTriagem, analisar_arquivo_gns, analisar_nmea_gns, cruzar_bases_e_rovers
    from gns_obs import (
        decodificar_observacoes_gns,
        exportar_rinex_211,
        exportar_rinex_304,
    )


@dataclass(frozen=True)
class ResultadoConversaoGns:
    """Resultado completo da conversão nativa de um arquivo .GNS para RINEX."""

    sucesso: bool
    status: str
    arquivo_gns: str
    rinex_obs: Optional[str]
    rinex_nav_gps: Optional[str]
    rinex_nav_glo: Optional[str]
    total_epocas: int
    constelacoes: tuple[str, ...]
    ano_2dig: Optional[int]
    header: GnsHeader
    rinex_nav_mixed: Optional[str] = None
    versao_rinex: str = "2.11"
    altura_antena_m: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sucesso": self.sucesso,
            "status": self.status,
            "arquivo_gns": self.arquivo_gns,
            "versao_rinex": self.versao_rinex,
            "altura_antena_m": self.altura_antena_m,
            "rinex_obs": self.rinex_obs,
            "rinex_nav_gps": self.rinex_nav_gps,
            "rinex_nav_glo": self.rinex_nav_glo,
            "rinex_nav_mixed": self.rinex_nav_mixed,
            "total_epocas": self.total_epocas,
            "constelacoes": list(self.constelacoes),
            "ano_2dig": self.ano_2dig,
            "header": self.header.to_dict(),
        }


def converter_gns_para_rinex(
    caminho_gns: Union[str, Path],
    pasta_saida: Optional[Union[str, Path]] = None,
    *,
    altura_antena_m: Optional[float] = None,
    intervalo_s: Optional[float] = None,
    gerar_navegacao: bool = True,
    versao_rinex: str = "2.11",
) -> ResultadoConversaoGns:
    """Converte um arquivo .GNS nativamente para RINEX 2.11 (`.YYo/.YYn/.YYg`) ou 3.04 (`.YYo/.YYp`)."""
    if versao_rinex not in ("2.11", "3.04"):
        raise ValueError(f"versao_rinex inválida: {versao_rinex!r}. Use '2.11' ou '3.04'.")

    src = Path(caminho_gns)
    raw = src.read_bytes()
    header = parse_header_gns(raw, tamanho_arquivo=len(raw))
    if header.vazio_apenas_header:
        return ResultadoConversaoGns(
            sucesso=False,
            status="VAZIO_APENAS_HEADER",
            arquivo_gns=str(src),
            rinex_obs=None,
            rinex_nav_gps=None,
            rinex_nav_glo=None,
            total_epocas=0,
            constelacoes=(),
            ano_2dig=None,
            header=header,
            versao_rinex=versao_rinex,
        )

    obs = decodificar_observacoes_gns(raw)
    if not obs.epocas:
        return ResultadoConversaoGns(
            sucesso=False,
            status="SEM_OBSERVACOES",
            arquivo_gns=str(src),
            rinex_obs=None,
            rinex_nav_gps=None,
            rinex_nav_glo=None,
            total_epocas=0,
            constelacoes=(),
            ano_2dig=None,
            header=header,
            versao_rinex=versao_rinex,
        )

    nominal = header.intervalo_s if header.intervalo_s > 0 else 5.0
    nmea_resumo = analisar_nmea_gns(raw, nominal_s=nominal)
    ant_h = (
        float(altura_antena_m)
        if altura_antena_m is not None
        else (
            header.altura_antena_estimada_m
            if header.altura_antena_estimada_m is not None
            else 0.0
        )
    )

    out_dir = Path(pasta_saida) if pasta_saida else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    ano_2 = obs.epocas[0].timestamp_gps.year % 100
    stem = src.stem
    obs_path = out_dir / f"{stem}.{ano_2:02d}o"

    nav_gps_path: Optional[Path] = None
    nav_glo_path: Optional[Path] = None
    nav_mixed_path: Optional[Path] = None

    if versao_rinex == "3.04":
        exportar_rinex_304(
            src,
            obs_path,
            altura_antena_m=ant_h,
            intervalo_s=intervalo_s,
            dados=obs,
            nmea_resumo=nmea_resumo,
        )
        if gerar_navegacao:
            nav_info = decodificar_navegacao_gns(raw)
            nav_mixed_path = exportar_rinex_nav_304(
                src,
                out_dir / f"{stem}.{ano_2:02d}p",
                nav=nav_info,
            )
    else:
        exportar_rinex_211(
            src,
            obs_path,
            altura_antena_m=ant_h,
            intervalo_s=intervalo_s,
            dados=obs,
            nmea_resumo=nmea_resumo,
        )
        if gerar_navegacao:
            nav_info = decodificar_navegacao_gns(raw)
            nav_res = exportar_rinex_nav_211(
                src,
                destino_nav_gps=out_dir / f"{stem}.{ano_2:02d}n",
                destino_nav_glo=out_dir / f"{stem}.{ano_2:02d}g",
                nav=nav_info,
            )
            nav_gps_path = nav_res["gps_nav"]
            nav_glo_path = nav_res["glonass_nav"]

    return ResultadoConversaoGns(
        sucesso=True,
        status="OK",
        arquivo_gns=str(src),
        rinex_obs=str(obs_path),
        rinex_nav_gps=str(nav_gps_path) if nav_gps_path else None,
        rinex_nav_glo=str(nav_glo_path) if nav_glo_path else None,
        total_epocas=len(obs.epocas),
        constelacoes=obs.constelacoes_presentes,
        ano_2dig=ano_2,
        header=header,
        rinex_nav_mixed=str(nav_mixed_path) if nav_mixed_path else None,
        versao_rinex=versao_rinex,
        altura_antena_m=ant_h,
    )


__all__ = [
    "GnsTriagem",
    "ResultadoConversaoGns",
    "analisar_arquivo_gns",
    "converter_gns_para_rinex",
    "cruzar_bases_e_rovers",
]

if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("Uso: python conversor_gns.py <arquivo.GNS> [pasta_saida] [2.11|3.04]")
        sys.exit(1)

    versao = sys.argv[3] if len(sys.argv) >= 4 else "2.11"
    res = converter_gns_para_rinex(
        sys.argv[1],
        sys.argv[2] if len(sys.argv) >= 3 else None,
        versao_rinex=versao,
    )
    print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
