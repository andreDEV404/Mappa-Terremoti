# https://textual.textualize.io/tutorial/
from textual.containers import Vertical, Horizontal
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Static
from textual.theme import Theme

from readings import Events
from generate_map import ItalyMap
from filters import FilterScreen

matrix_theme = Theme(
    name="matrix",
    primary="#00ff00",       # Bright terminal green
    secondary="#008f11",     # Darker digital green
    accent="#00ff66",        # Neon green accent
    foreground="#00ff41",    # Classic matrix green text
    background="#0d0d0d",    # Near-black terminal background
    success="#00ff00",
    warning="#ffff00",
    error="#ff0033",
    surface="#141414",       # Slightly lighter black for boxes/panels
    panel="#1a1a1a",
    dark=True,
)   

class MappaTerremoti(App):
    CSS = """
    #map {
        width: 60%;
        height: 100%;
        background: $surface;
        border: $primary tall;
    }    
    #right_col {
        width: 40%;
    }
    Events {
        height: 65%;
        border: $primary tall;
    }
    #detail_box {
        height: 35%;
        min-height: 7;
        background: $surface;
        border: $primary tall;
    }
    #detail {
        height: 100%;
        padding: 0 1;
        color: $foreground;
    }
    """

    BINDINGS = [
        ("r", "refresh_data", "Ricarica"),
        ("f", "filters", "Filtri"),
        ("plus,equal_sign", "zoom_in", "Zoom In"),
        ("minus", "zoom_out", "Zoom Out"),
        ("0", "reset_view", "Reset Zoom"),
    ]

    def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self.register_theme(matrix_theme)
    
    def action_zoom_in(self) -> None:
        self.query_one(ItalyMap).zoom_in()

    def action_zoom_out(self) -> None:
        self.query_one(ItalyMap).zoom_out()

    def action_reset_view(self) -> None:
        self.query_one(ItalyMap).reset_view()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Footer()
        with Horizontal():
            yield ItalyMap(id="map")
            with Vertical(id="right_col"):
                yield Events()
                with Vertical(id="detail_box"):
                    yield Static(id="detail")

    def action_refresh_data(self) -> None:
        self.query_one(Events).refresh_events()

    def action_filters(self) -> None:
        events = self.query_one(Events)
        self.push_screen(FilterScreen(events.filters), self.apply_filters)

    def apply_filters(self, result) -> None:
        if result is None:   # if you press 'Esc'
            return
        events = self.query_one(Events)
        events.filters = result
        events.refresh_events()


if __name__ == "__main__":
    MappaTerremoti().run()