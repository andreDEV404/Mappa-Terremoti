"""Braille map of Italy (provinces) as a Textual widget.

Usage:
    map_widget = ItalyMap(id="map")
    map_widget.set_events(events)   # list of dicts with "lat", "lon", "magnitude"
    map_widget.select(index)        # highlight one event (or None)

Colors come from CSS component classes, so they follow the Textual theme.
Override them in your own CSS, for example:
    ItalyMap > .italymap--land { color: cyan; }
"""
import json
import math
from pathlib import Path

from rich.style import Style
from rich.text import Text
from textual.widget import Widget

# Put your file next to this script (or pass another path to ItalyMap).
GEOJSON = Path(__file__).with_name("map_with_regions.geojson")

# Area shown on the map (covers Sardinia, Sicily, Lampedusa, the Alps).
LON_MIN, LON_MAX = 6.6, 18.5
LAT_MIN, LAT_MAX = 35.5, 47.1

# Color keys; the real colors come from the CSS component classes below.
LAND, QUAKE, SELECTED = "land", "quake", "selected"

# Bit of each dot inside a Braille cell, indexed [row][col].
DOT_BITS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


def mercator_y(lat_deg):
    return math.log(math.tan(math.pi / 4 + math.radians(lat_deg) / 2))


def extract_lines(node, out):
    """Collect every line / polygon ring of a GeoJSON tree into `out`."""
    if not node:
        return
    kind = node.get("type")
    if kind == "FeatureCollection":
        for feature in node["features"]:
            extract_lines(feature, out)
    elif kind == "Feature":
        extract_lines(node.get("geometry"), out)
    elif kind == "GeometryCollection":
        for geom in node["geometries"]:
            extract_lines(geom, out)
    elif kind == "LineString":
        out.append(node["coordinates"])
    elif kind in ("MultiLineString", "Polygon"):
        out.extend(node["coordinates"])
    elif kind == "MultiPolygon":
        for polygon in node["coordinates"]:
            out.extend(polygon)


class Projection:
    """Web Mercator, fitted and centered inside a pixel canvas."""

    def __init__(self, px_w, px_h):
        self.x0 = math.radians(LON_MIN)
        self.y1 = mercator_y(LAT_MAX)
        span_x = math.radians(LON_MAX) - self.x0
        span_y = self.y1 - mercator_y(LAT_MIN)
        self.scale = min((px_w - 1) / span_x, (px_h - 1) / span_y)
        self.off_x = (px_w - span_x * self.scale) / 2
        self.off_y = (px_h - span_y * self.scale) / 2

    def __call__(self, lon, lat):
        x = (math.radians(lon) - self.x0) * self.scale + self.off_x
        y = (self.y1 - mercator_y(lat)) * self.scale + self.off_y
        return round(x), round(y)


class BrailleCanvas:
    """Grid of Braille cells: 2x4 pixels per cell, one color per cell."""

    def __init__(self, cols, rows):
        self.cols, self.rows = cols, rows
        self.bits = [[0] * cols for _ in range(rows)]
        self.colors = [[None] * cols for _ in range(rows)]
        self.marks = {}  # (cell_x, cell_y) -> (character, color key)

    def copy(self):
        other = BrailleCanvas(self.cols, self.rows)
        other.bits = [row[:] for row in self.bits]
        other.colors = [row[:] for row in self.colors]
        other.marks = dict(self.marks)
        return other

    def set(self, x, y, color):
        if 0 <= x < self.cols * 2 and 0 <= y < self.rows * 4:
            cx, dx = divmod(x, 2)
            cy, dy = divmod(y, 4)
            self.bits[cy][cx] |= DOT_BITS[dy][dx]
            self.colors[cy][cx] = color

    def line(self, x0, y0, x1, y1, color):
        """Bresenham line."""
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.set(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def mark(self, x, y, char, color):
        """Put a whole character on the cell containing pixel (x, y)."""
        cx, cy = x // 2, y // 4
        if 0 <= cx < self.cols and 0 <= cy < self.rows:
            self.marks[(cx, cy)] = (char, color)

    def to_text(self, styles):
        text = Text(no_wrap=True, overflow="crop")
        for y in range(self.rows):
            for x in range(self.cols):
                bits = self.bits[y][x]
                if (x, y) in self.marks:
                    char, color = self.marks[(x, y)]
                    text.append(char, style=styles.get(color))
                elif bits:
                    text.append(chr(0x2800 + bits), style=styles.get(self.colors[y][x]))
                else:
                    text.append(" ")
            if y < self.rows - 1:
                text.append("\n")
        return text


QUAKE_GLYPHS = "·•●◉"          # smallest to largest
MAG_MIN, MAG_MAX = 2.0, 6.0    # magnitude range mapped onto the glyphs

def quake_char(magnitude):
    percent = (magnitude - MAG_MIN) / (MAG_MAX - MAG_MIN)
    percent = max(0.0, min(1.0, percent))
    return QUAKE_GLYPHS[round(percent * (len(QUAKE_GLYPHS) - 1))]


class ItalyMap(Widget):
    COMPONENT_CLASSES = {"italymap--land", "italymap--quake", "italymap--selected"}

    DEFAULT_CSS = """
    ItalyMap {
        width: 100%;
        height: 100%;
    }
    ItalyMap > .italymap--land {
        color: $foreground;
    }
    ItalyMap > .italymap--quake {
        color: $error;
    }
    ItalyMap > .italymap--selected {
        color: $warning;
    }
    """

    def __init__(self, geojson=GEOJSON, **kwargs):
        super().__init__(**kwargs)
        self._lines = []
        self._events = []
        self._selected = None
        self._base = None
        self._base_size = None
        self._projection = None
        self._error = None
        try:
            with open(geojson, encoding="utf-8") as f:
                extract_lines(json.load(f), self._lines)
        except FileNotFoundError:
            self._error = f"File not found: {geojson}"
        except (ValueError, KeyError, TypeError):
            self._error = f"Invalid GeoJSON: {geojson}"
        if not self._error and not self._lines:
            self._error = "No lines found in the file (is it TopoJSON?)"
        if not self._error and not self._is_lon_lat():
            self._error = "province.geojson is not in lon/lat (WGS84) coordinates"
            self._lines = []

    def _is_lon_lat(self):
        for ring in self._lines:
            for point in ring:
                if abs(point[0]) > 180 or abs(point[1]) > 90:
                    return False
        return True

    def set_events(self, events):
        self._events = events
        self.refresh()

    def select(self, index):
        self._selected = index
        self.refresh()

    def _style(self, component, bold=False):
        color = self.get_component_rich_style(component, partial=True).color
        return Style(color=color, bold=bold)

    def _rebuild(self, cols, rows):
        width, height = cols * 2, rows * 4
        self._projection = Projection(width, height)
        canvas = BrailleCanvas(cols, rows)
        for ring in self._lines:
            points = [self._projection(p[0], p[1]) for p in ring]
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                # skip segments entirely outside the canvas
                if (x0 < 0 and x1 < 0) or (x0 >= width and x1 >= width):
                    continue
                if (y0 < 0 and y1 < 0) or (y0 >= height and y1 >= height):
                    continue
                canvas.line(x0, y0, x1, y1, LAND)
        self._base = canvas
        self._base_size = (cols, rows)

    def render(self):
        if self._error:
            return Text(self._error)
        cols, rows = self.size
        if cols < 2 or rows < 2:
            return Text("")
        if self._base is None or self._base_size != (cols, rows):
            self._rebuild(cols, rows)

        canvas = self._base.copy()
        # weakest first, so the strongest quake wins when several share a cell
        order = sorted(range(len(self._events)), key=lambda i: self._events[i]["magnitude"])
        for i in order:
            if i == self._selected:
                continue
            event = self._events[i]
            x, y = self._projection(event["lon"], event["lat"])
            canvas.mark(x, y, quake_char(event["magnitude"]), QUAKE)
        if self._selected is not None and self._selected < len(self._events):
            event = self._events[self._selected]
            x, y = self._projection(event["lon"], event["lat"])
            canvas.mark(x, y, "◉", SELECTED)

        styles = {
            LAND: self._style("italymap--land"),
            QUAKE: self._style("italymap--quake"),
            SELECTED: self._style("italymap--selected", bold=True),
        }
        return canvas.to_text(styles)