"""Interface unificada do Conversor Nativo .GNS -> RINEX (GerenciGeo).

Combina:
- `gns_header`: leitura do cabeçalho de 672 bytes e rejeição de arquivos vazios;
- `gns_nmea`: extração rápida de horários UTC, qualidade, gaps e posição UTM;
- `gns_obs`: decodificação binária de observações GNSS e emissão RINEX `.YYo`;
- `gns_nav`: decodificação binária de efemérides GPS/GLONASS e emissão `.YYn`/`.YYg`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional, Union

from gns_header import GnsHeader, ler_header_gns
from gns_nav import exportar_rinex_nav_211
from gns_nmea import GnsTriagem, analisar_arquivo_gns, cruzar_bases_e_rovers
from gns_obs import decodificar_observacoes_gns, exportar_rinex_211


@dataclass(frozen=True)
class ResultadoConversaoGns:
    """Resultado completo da conversão nativa de um arquivo .GNS para RINEX 2.11."""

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

    def to_dict(self) -> dict[str, Any]:
        return {
            "sucesso": self.sucesso,
            "status": self.status,
            "arquivo_gns": self.arquivo_gns,
            "rinex_obs": self.rinex_obs,
            "rinex_nav_gps": self.rinex_nav_gps,
            "rinex_nav_glo": self.rinex_nav_glo,
            "total_epocas": self.total_epocas,
            "constelacoes": list(self.constelacoes),
            "ano_2dig": self.ano_2dig,
            "header": self.header.to_dict(),
        }


def converter_gns_para_rinex(
    caminho_gns: Union[str, Path],
    pasta_saida: Optional[Union[str, Path]] = None,
    *,
    altura_antena_m: float = 0.0,
    intervalo_s: Optional[float] = None,
    gerar_navegacao: bool = True,
) -> ResultadoConversaoGns:
    """Converte um arquivo .GNS nativamente para RINEX 2.11 (`.YYo`, `.YYn`, `.YYg`)."""
    src = Path(caminho_gns)
    header = ler_header_gns(src)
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
        )

    obs = decodificar_observacoes_gns(src)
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
        )

    out_dir = Path(pasta_saida) if pasta_saida else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    ano_2 = obs.epocas[0].timestamp_gps.year % 100
    stem = src.stem

    obs_path = out_dir / f"{stem}.{ano_2:02d}o"
    exportar_rinex_211(
        src,
        obs_path,
        altura_antena_m=altura_antena_m,
        intervalo_s=intervalo_s,
    )

    nav_gps_path: Optional[Path] = None
    nav_glo_path: Optional[Path] = None
    if gerar_navegacao:
        nav_res = exportar_rinex_nav_211(
            src,
            destino_nav_gps=out_dir / f"{stem}.{ano_2:02d}n",
            destino_nav_glo=out_dir / f"{stem}.{ano_2:02d}g",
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
        print("Uso: python conversor_gns.py <arquivo.GNS> [pasta_saida]")
        sys.exit(1)

    res = converter_gns_para_rinex(sys.argv[1], sys.argv[2] if len(sys.argv) >= 3 else None)
    print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
