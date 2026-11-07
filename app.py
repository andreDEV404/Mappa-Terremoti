# https://textual.textualize.io/tutorial/
from textual.containers import Vertical, Horizontal
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, Static #, RichLog

from readings import Events
from generate_map import ItalyMap

class MappaTerremoti(App):
    CSS = """
    #map {
        width: 60%;
        height: 100%;
        border: $primary tall;
    }    
    #right_col {
        width: 40%;
    }
    Events {
        height: 65%;
    }
    #detail {
        height: 35%;
        min-height: 7;
        padding: 0 1;
        color: $foreground;
        border: $primary tall;
    }
    """

    BINDINGS = [("d", "toggle_dark", "Toggle dark mode")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Footer()
        # yield RichLog()
        with Horizontal():
            yield ItalyMap(id="map")
            with Vertical(id="right_col"):
                yield Events()
                yield Static(id="detail")

    def action_toggle_dark(self) -> None:
        self.theme = (
            "textual-dark" if self.theme == "textual-light" else "textual-light"
        )


if __name__ == "__main__":
    MappaTerremoti().run()