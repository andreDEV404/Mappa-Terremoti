import requests

from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

from textual.widgets import DataTable, Static

from generate_map import ItalyMap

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

    events = []
    for feature in response.json()["features"]:
        props = feature["properties"]
        lon, lat, depth = feature["geometry"]["coordinates"]
        events.append({
            "time": to_rome_time(props["time"]),
            "magnitude": props["mag"],
            "place": props["place"],
            "lat": lat,
            "lon": lon,
            "depth": depth,
        })
    return events

class Events(DataTable):
    def on_mount(self) -> None:
        self.cursor_type = "row"
        self.add_columns("Data e Ora", "Mag.", "Zona")
        self.events = get_events()
        for event in get_events():
            self.add_row(
                f"{event['time']:%d/%m %H:%M}",
                f"{event['magnitude']:.1f}",
                event["place"],
            )
        self.call_after_refresh(self._send_to_map)

    def _send_to_map(self) -> None:
        for quake_map in self.app.query(ItalyMap):
            quake_map.set_events(self.events)
            quake_map.select(self.cursor_row)

    def on_data_table_row_highlighted(self, message: DataTable.RowHighlighted) -> None:
        event = self.events[message.cursor_row]
        text = (
            f"Data e Ora:  {event['time']:%d/%m/%Y %H:%M:%S}\n"
            f"Magnitudo:   {event['magnitude']}\n"
            f"Zona:        {event['place']}\n"
            f"Lat/Lon:     {event['lat']:.2f}, {event['lon']:.2f}\n"
            f"Profondita': {event['depth']} km"
        )
        self.app.query_one("#detail", Static).update(text)
        for quake_map in self.app.query(ItalyMap):
            quake_map.select(message.cursor_row)