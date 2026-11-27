"""Small modal dialog to change the parameters of get_events()."""
from typing import Optional

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Input, Label, Switch


class InputWithLabel(Widget):
    """An input with a label on its left."""

    DEFAULT_CSS = """
    InputWithLabel {
        layout: horizontal;
        height: auto;
    }
    InputWithLabel Label {
        padding: 1;
        width: 18;
        text-align: right;
    }
    InputWithLabel Input {
        width: 1fr;
    }
    """

    def __init__(self, label: str, value: str = "", input_type: str = "text", **kwargs) -> None:
        super().__init__(**kwargs)
        self.label = label
        self.initial_value = value
        self.input_type = input_type

    def compose(self) -> ComposeResult:
        yield Label(self.label)
        yield Input(value=self.initial_value, type=self.input_type)

    @property
    def value(self) -> str:
        return self.query_one(Input).value


class SwitchWithLabel(Widget):
    """A switch with a label on its left."""

    DEFAULT_CSS = """
    SwitchWithLabel {
        layout: horizontal;
        height: auto;
    }
    SwitchWithLabel Label {
        padding: 1;
        width: 18;
        text-align: right;
    }
    """

    def __init__(self, label: str, value: bool = False, **kwargs) -> None:
        super().__init__(**kwargs)
        self.label = label
        self.initial_value = value

    def compose(self) -> ComposeResult:
        yield Label(self.label)
        yield Switch(value=self.initial_value)

    @property
    def value(self) -> bool:
        return self.query_one(Switch).value


class FilterScreen(ModalScreen[Optional[dict]]):
    """Asks for days, minimum magnitude, limit and sort order.

    Closes with a dict {"days", "min_magnitude", "limit", "orderby"},
    or None if cancelled.
    """

    BINDINGS = [("escape", "cancel", "Annulla")]

    DEFAULT_CSS = """
    FilterScreen {
        align: center middle;
    }
    FilterScreen #dialog {
        width: 50;
        height: auto;
        padding: 0 1;
        border: thick $primary;
        background: $surface;
    }
    FilterScreen #title {
        width: 100%;
        text-align: center;
        text-style: bold;
    }
    FilterScreen .hint {
        width: 100%;
        text-align: center;
        color: $foreground 70%;
    }

    FilterScreen #switches {
        height: auto;
    }
    FilterScreen #by_magnitude {
        width: 28;
    }
    FilterScreen #ascending {
        width: 1fr;
    }
    FilterScreen #ascending Label {
        width: 6;
    }
    """

    def __init__(self, current: dict) -> None:
        super().__init__()
        self.current = current
        self._dismissed = False

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Filtri", id="title")
            yield InputWithLabel("Giorni", str(self.current["days"]), "integer", id="days")
            yield InputWithLabel("Magnitudo minima", str(self.current["min_magnitude"]), id="magnitude")
            yield InputWithLabel("Max eventi", str(self.current["limit"]), "integer", id="limit")
            with Horizontal(id="switches"):
                yield SwitchWithLabel(
                    "ordina per: tempo/mag.",
                    self.current["orderby"].startswith("magnitude"),
                    id="by_magnitude",
                )
                yield SwitchWithLabel(
                    "↑/↓",
                    self.current["ascending"],
                    id="ascending",
                )
            yield Label("Invio: applica\tEsc: annulla", classes="hint")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop() # avoids conflicts for the 'Enter'
        self.action_apply()

    def action_cancel(self) -> None:
        if self._dismissed:
            return
        self._dismissed = True
        self.dismiss(None)

    def action_apply(self) -> None:
        if self._dismissed:
            return
        try:
            days = int(self.query_one("#days", InputWithLabel).value)
            magnitude = float(self.query_one("#magnitude", InputWithLabel).value.replace(",", "."))
            limit = int(self.query_one("#limit", InputWithLabel).value)
        except ValueError:
            self.app.notify("Valori non validi", severity="error")
            return
        if not (1 <= days <= 183 and 2 <= magnitude <= 10 and 1 <= limit <= 1200):
            self.app.notify(
                "Giorni 1-183, magnitudo 2-10, eventi 1-1200", severity="warning"
            )
            return
        by_magnitude = self.query_one("#by_magnitude", SwitchWithLabel).value
        ascending = self.query_one("#ascending", SwitchWithLabel).value
        self._dismissed = True
        self.dismiss({
            "days": days,
            "min_magnitude": magnitude,
            "limit": limit,
            "orderby": "magnitude" if by_magnitude else "time",
            "ascending": ascending,
        })