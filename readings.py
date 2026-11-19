import requests

from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

from textual import work
from textual.widgets import DataTable, Static

from generate_map import ItalyMap

URL = "https://webservices.ingv.it/fdsnws/event/1/query"
DEFAULT_FILTERS = {"days": 31, "min_magnitude": 2.0, "limit": 200, "orderby": "time", "ascending": False}
def to_rome_time(utc_string):
    dt = datetime.fromisoformat(utc_string).replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo("Europe/Rome"))


def get_events(days=31, min_magnitude=2.0, limit=200, orderby="time", ascending=False):
    start_time = datetime.now(timezone.utc) - timedelta(days=days)
    params = {
        "format": "geojson",
        "starttime": start_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "minmagnitude": min_magnitude,
        "minlatitude": 35.5,
        "maxlatitude": 47.1,
        "minlongitude": 6.6,
        "maxlongitude": 18.5,
        "limit": limit,
        "orderby": orderby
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
    if ascending:
        events.reverse()
    return events

class Events(DataTable):
    def on_mount(self) -> None:
        self.cursor_type = "row"
        self.add_columns("Data e Ora", "Mag.", "Zona")
        self.events = []
        self.filters = dict(DEFAULT_FILTERS)
        self.refresh_events()

    @work(thread=True, exclusive=True)
    def refresh_events(self) -> None:
        self.app.call_from_thread(self._set_loading, True)
        try:
            events = get_events(**self.filters)
        except Exception as error:
            response = getattr(error, "response", None)
            message = response.text[:300] if response is not None else str(error)[:300]
            self.app.call_from_thread(self._set_detail, f"Errore:\n{message}")
            return
        finally:
            self.app.call_from_thread(self._set_loading, False)
        self.app.call_from_thread(self._show_events, events)

    def _set_loading(self, loading: bool) -> None:
        self.app.query_one("#detail", Static).loading = loading

    def _set_detail(self, text: str) -> None:
        self.app.query_one("#detail", Static).update(text)

    def _show_events(self, events) -> None:
        self.events = events
        self.clear()  # clears the rows, keeps the colums
        for event in events:
            self.add_row(
                f"{event['time']:%d/%m %H:%M}",
                f"{event['magnitude']:.1f}",
                event["place"],
            )
        for quake_map in self.app.query(ItalyMap):
            quake_map.set_events(events)
            quake_map.select(0 if events else None)
        if not events:
            self.app.query_one("#detail", Static).update("Nessun evento trovato")
        self.app.notify("Dati aggiornati")

    def on_data_table_row_highlighted(self, message: DataTable.RowHighlighted) -> None:
        if message.cursor_row >= len(self.events):
            return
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