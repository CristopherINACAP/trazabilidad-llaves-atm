import math

RADIO_TIERRA_METROS = 6_371_000


def distancia_metros(lat1, lon1, lat2, lon2):
    """Distancia Haversine entre dos coordenadas (grados decimales), en metros."""
    lat1, lon1, lat2, lon2 = map(math.radians, map(float, (lat1, lon1, lat2, lon2)))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * RADIO_TIERRA_METROS * math.asin(math.sqrt(a))
