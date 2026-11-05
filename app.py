# https://textual.textualize.io/tutorial/
from textual.app import App, ComposeResult
from textual.widgets import Footer, Header, RichLog

from readings import get_events

class MappaTerremoti(App):
    BINDINGS = [("d", "toggle_dark", "Toggle dark mode")]

    def compose(self) -> ComposeResult:
        """Create child widgets for the app."""
        yield Header()
        yield Footer()
        yield RichLog()

    def action_toggle_dark(self) -> None:
        """An action to toggle dark mode."""
        self.theme = (
            "textual-dark" if self.theme == "textual-light" else "textual-light"
        )

    def on_mount(self) -> None:
            log = self.query_one(RichLog)
            for line in get_events():
                log.write(line)

if __name__ == "__main__":
    app = MappaTerremoti()
    app.run()