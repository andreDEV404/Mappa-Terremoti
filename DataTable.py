from textual.app import App, ComposeResult
from textual.widgets import DataTable

from readings import get_events

class TableApp(App):
    # da capire le proporzioni!
    # e da fare il riquadro sotto anche
    CSS = """
    DataTable {
        dock: right;
        width: 50;      /* width in characters */
        height: 15;     /* height in rows */
    }
    """
    
    def compose(self) -> ComposeResult:
        yield DataTable()

    def on_mount(self) -> None:
        events = get_events()
        
        # ROWS has the same shape as in the docs: header first, then the data rows
        ROWS = [("Time", "Mag", "Place", "Lat", "Lon", "Depth (km)")]
        for event in events:
            ROWS.append((
                f"{event['time']:%d/%m %H:%M}",
                f"{event['magnitude']:.1f}",
                event["place"],
                f"{event['lat']:.2f}",
                f"{event['lon']:.2f}",
                f"{event['depth']:.1f}",
            ))

        table = self.query_one(DataTable)
        table.add_columns(*ROWS[0])
        table.add_rows(ROWS[1:])


app = TableApp()
if __name__ == "__main__":
    app.run()