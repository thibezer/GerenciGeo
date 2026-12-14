"""Constantes geodésicas e normativas oficiais (SIRGAS 2000 / GRS80 / INCRA SIGEF)."""

GRS80_A = 6378137.0
GRS80_F = 1 / 298.257222101
EPSG_SIRGAS2000_GEO = "epsg:4674"
FUSO_UTM_PADRAO = 22

# Coordenada fixada da Fronteira Internacional Brasil-Paraguai
BORDER_LAT = -24.0671222
BORDER_LON = -54.2868778

# Limites posicionais da 3ª Edição da Norma Técnica de Georreferenciamento (INCRA/SIGEF)
LIMITES_PLANIMETRICOS = {
    "artificial": 0.50,
    "natural": 3.00,
    "inacessivel": 7.50,
}

LIMITES_ALTIMETRICOS = {
    "artificial": 1.00,
    "natural": 6.00,
    "inacessivel": 15.00,
}
