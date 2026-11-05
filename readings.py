import requests
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

URL = "https://webservices.ingv.it/fdsnws/event/1/query"


def to_rome_time(utc_string):
    dt = datetime.fromisoformat(utc_string).replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo("Europe/Rome"))


def get_events(days=31, min_magnitude=3.0, limit=50):
    start_time = datetime.now(timezone.utc) - timedelta(days=days)
    params = {
        "format": "geojson",
        "starttime": start_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "minmagnitude": min_magnitude,
        "minlatitude": 34.5,
        "maxlatitude": 48.0,
        "minlongitude": 5.0,
        "maxlongitude": 20.0,
        "limit": limit,
        "orderby": "time",
    }
    response = requests.get(URL, params=params, timeout=30)
    if response.status_code == 204:
        return []
    response.raise_for_status()

    lines = []
    for feature in response.json()["features"]:
        props = feature["properties"]
        lon, lat, depth = feature["geometry"]["coordinates"]
        lines.append(
            # f"{to_rome_time(props['time']):%d/%m/%Y %H:%M:%S}  "
      			f"{to_rome_time(props['time']):%d/%m %H:%M} "
      			f"M{props['mag']}  {props['place']} "
      			# ({lat:.1f}, {lon:.2f})  | tolte dalla funzione base, andranno richiamate per gli epicentri della mappa ASCII
        )
    return lines
