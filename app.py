# https://textual.textualize.io/tutorial/
from textual.containers import Vertical, Horizontal
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, DataTable, Static #, RichLog

from DataTable import Events

class MappaTerremoti(App):
    CSS = """
    #map {
        width: 60%;
        /* border: */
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
        border: solid blue;
        padding: 0 1;
    }
    """

    BINDINGS = [("d", "toggle_dark", "Toggle dark mode")]

    def compose(self) -> ComposeResult:
        """Create child widgets for the app."""
        yield Header()
        yield Footer()
        # yield RichLog()
        with Horizontal():
            yield Static(id="map")
            with Vertical(id="right_col"):
                yield Events()
                yield Static(id="detail")

    def action_toggle_dark(self) -> None:
        """An action to toggle dark mode."""
        self.theme = (
            "textual-dark" if self.theme == "textual-light" else "textual-light"
        )


if __name__ == "__main__":
    MappaTerremoti().run()