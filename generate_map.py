"""Braille map of Italy (provinces) as a Textual widget, with zoom and drag.

Usage:
    map_widget = ItalyMap(id="map")
    map_widget.set_events(events)   # list of dicts with "lat", "lon", "magnitude"
    map_widget.select(index)        # highlight one event (or None)
    map_widget.zoom_in() / zoom_out() / reset_view()

Mouse: scroll wheel zooms around the pointer, left button drag moves the map.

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
from textual.message import Message

# Put your file next to this script (or pass another path to ItalyMap).
GEOJSON = Path(__file__).with_name("map_with_regions.geojson")

# Area shown at the default zoom (covers Sardinia, Sicily, the Alps).
LON_MIN, LON_MAX = 6.6, 18.5
LAT_MIN, LAT_MAX = 35.5, 47.1

MIN_ZOOM = 1.0   # 1.0 = default view: the whole map fits the box, no zooming out further
MAX_ZOOM = 30.0
ZOOM_STEP = 1.4

# Color keys; the real colors come from the CSS component classes below.
LAND, QUAKE, SELECTED = "land", "quake", "selected"

# Bit of each dot inside a Braille cell, indexed [row][col].
DOT_BITS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


def mercator_y(lat_deg):
    lat_deg = max(-85.0, min(85.0, lat_deg))
    return math.log(math.tan(math.pi / 4 + math.radians(lat_deg) / 2))


# The area of zoom 1, in Mercator coordinates (x = longitude in radians).
X0, X1 = math.radians(LON_MIN), math.radians(LON_MAX)
Y0, Y1 = mercator_y(LAT_MIN), mercator_y(LAT_MAX)
SPAN_X, SPAN_Y = X1 - X0, Y1 - Y0
CENTER_X, CENTER_Y = (X0 + X1) / 2, (Y0 + Y1) / 2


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


def clip_segment(x0, y0, x1, y1, w, h):
    """Clip a segment to the rectangle [0, w] x [0, h] (Liang-Barsky).

    Returns the clipped segment, or None if nothing of it is inside.
    """
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if p == 0:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                if t > t1:
                    return None
                t0 = max(t0, t)
            else:
                if t < t0:
                    return None
                t1 = min(t1, t)
    return x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy


class Projection:
    """Maps Mercator coordinates to canvas pixels for the current view."""

    def __init__(self, px_w, px_h, center_x, center_y, scale):
        self.w, self.h = px_w, px_h
        self.cx, self.cy = center_x, center_y
        self.scale = scale

    def pixel(self, mx, my):
        """Mercator -> pixel, as floats."""
        return (
            (mx - self.cx) * self.scale + self.w / 2,
            (self.cy - my) * self.scale + self.h / 2,
        )

    def __call__(self, lon, lat):
        """lon/lat -> pixel, rounded."""
        x, y = self.pixel(math.radians(lon), mercator_y(lat))
        return round(x), round(y)

    def to_map(self, px, py):
        """Pixel -> Mercator."""
        return (
            self.cx + (px - self.w / 2) / self.scale,
            self.cy - (py - self.h / 2) / self.scale,
        )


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

    def disk(self, x, y, diameter, color):
        """Filled circle of `diameter` pixels; replaces any marker in the cells it touches."""
        radius = diameter / 2
        reach = math.ceil(radius)
        for dy in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                if dx * dx + dy * dy <= radius * radius:
                    self.set(x + dx, y + dy, color)
                    self.marks.pop(((x + dx) // 2, (y + dy) // 4), None)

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

# Marker size, in Braille pixels (2 pixels = 1 cell wide, 4 pixels = 1 cell tall).
MARKER_PX = 2.5         # diameter of the strongest quake at zoom 1
MAX_MARKER_PX = 20      # biggest marker, however far you zoom in
GLYPH_LIMIT = 2.8       # below this size the marker is a single character
GLYPH_STEPS = (1.0, 1.6, 2.2)   # size limits between "·", "•", "●" and "◉"


def marker_size(magnitude, zoom):
    """Diameter in pixels: grows with the magnitude and with the zoom."""
    percent = (magnitude - MAG_MIN) / (MAG_MAX - MAG_MIN)
    percent = max(0.0, min(1.0, percent))
    return min(MARKER_PX * (0.25 + 0.75 * percent) * zoom, MAX_MARKER_PX)


def quake_glyph(size):
    for glyph, limit in zip(QUAKE_GLYPHS, GLYPH_STEPS):
        if size < limit:
            return glyph
    return QUAKE_GLYPHS[-1]


class ItalyMap(Widget):
    ALLOW_SELECT = False    # dragging moves the map, it must not select text

    COMPONENT_CLASSES = {"italymap--land", "italymap--quake", "italymap--selected"}

    class QuakeClicked(Message):
        """Posted when a quake is clicked on the map."""
        def __init__(self, index: int) -> None:
            super().__init__()
            self.index = index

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
        self._rings = []        # (min_x, min_y, max_x, max_y, [(x, y), ...]) in Mercator
        self._events = []
        self._selected = None
        self._base = None
        self._base_size = None
        self._projection = None
        self._error = None
        self._zoom = 1.0
        self._cx, self._cy = CENTER_X, CENTER_Y
        self._drag_last = None
        self._moved = False
        lines = []
        try:
            with open(geojson, encoding="utf-8") as f:
                extract_lines(json.load(f), lines)
        except FileNotFoundError:
            self._error = f"File not found: {geojson}"
        except (ValueError, KeyError, TypeError):
            self._error = f"Invalid GeoJSON: {geojson}"
        if not self._error and not lines:
            self._error = "No lines found in the file (is it TopoJSON?)"
        if not self._error and not self._is_lon_lat(lines):
            self._error = "province.geojson is not in lon/lat (WGS84) coordinates"
            lines = []
        # Project once: zooming and dragging then only multiply and add.
        for ring in lines:
            points = [(math.radians(p[0]), mercator_y(p[1])) for p in ring]
            if points:
                xs = [p[0] for p in points]
                ys = [p[1] for p in points]
                self._rings.append((min(xs), min(ys), max(xs), max(ys), points))

    @staticmethod
    def _is_lon_lat(lines):
        for ring in lines:
            for point in ring:
                if abs(point[0]) > 180 or abs(point[1]) > 90:
                    return False
        return True

    # ----- public API -----

    def set_events(self, events):
        self._events = events
        self.refresh()

    def select(self, index):
        self._selected = index
        self.refresh()

    def zoom_in(self):
        self._zoom_at_center(ZOOM_STEP)

    def zoom_out(self):
        self._zoom_at_center(1 / ZOOM_STEP)

    def reset_view(self):
        self._zoom = 1.0
        self._cx, self._cy = CENTER_X, CENTER_Y
        self._invalidate()

    # ----- view state -----

    def _invalidate(self):
        self._base = None
        self.refresh()

    def _scale(self, width, height):
        fit = min((width - 1) / SPAN_X, (height - 1) / SPAN_Y)
        return fit * self._zoom

    def _clamp(self):
        if self._zoom <= 1.0:
            self._cx, self._cy = CENTER_X, CENTER_Y
        else:
            self._cx = max(X0, min(X1, self._cx))
            self._cy = max(Y0, min(Y1, self._cy))

    def _zoom_at(self, px, py, factor):
        """Zoom keeping the map point under pixel (px, py) where it is."""
        cols, rows = self.size
        if cols < 2 or rows < 2:
            return
        width, height = cols * 2, rows * 4
        new_zoom = max(MIN_ZOOM, min(self._zoom * factor, MAX_ZOOM))
        if new_zoom == self._zoom:
            return
        old_scale = self._scale(width, height)
        mx = self._cx + (px - width / 2) / old_scale
        my = self._cy - (py - height / 2) / old_scale
        self._zoom = new_zoom
        new_scale = self._scale(width, height)
        self._cx = mx - (px - width / 2) / new_scale
        self._cy = my + (py - height / 2) / new_scale
        self._clamp()
        self._invalidate()

    def _zoom_at_center(self, factor):
        cols, rows = self.size
        self._zoom_at(cols, rows * 2, factor)   # middle of the canvas (cols*2/2, rows*4/2)

    def _pan(self, dx_cells, dy_cells):
        cols, rows = self.size
        if cols < 2 or rows < 2 or self._zoom <= 1.0:
            return
        scale = self._scale(cols * 2, rows * 4)
        # dragging right moves the map right, so the view center moves left
        self._cx -= dx_cells * 2 / scale
        self._cy += dy_cells * 4 / scale
        self._clamp()
        self._invalidate()

    # ----- mouse -----

    def _pointer_pixel(self, event):
        offset = event.get_content_offset(self)
        if offset is None:      # pointer over the border
            return None
        return offset.x * 2 + 1, offset.y * 4 + 2

    def on_mouse_scroll_up(self, event):
        pixel = self._pointer_pixel(event)
        if pixel is None:
            self.zoom_in()
        else:
            self._zoom_at(pixel[0], pixel[1], ZOOM_STEP)
        event.stop()

    def on_mouse_scroll_down(self, event):
        pixel = self._pointer_pixel(event)
        if pixel is None:
            self.zoom_out()
        else:
            self._zoom_at(pixel[0], pixel[1], 1 / ZOOM_STEP)
        event.stop()

    def on_mouse_down(self, event):
        if event.button == 1:
            self.capture_mouse()
            self._drag_last = (event.x, event.y)
            self._moved = False

    def on_mouse_move(self, event):
        if self._drag_last is None:
            return
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        if dx or dy:
            self._moved = True
            self._drag_last = (event.x, event.y)
            self._pan(dx, dy)

    def on_mouse_up(self, event):
        if self._drag_last is not None:
            self.release_mouse()
            self._drag_last = None
            if not self._moved:
                self._click(event)

    def _click(self, event):
        pixel = self._pointer_pixel(event)
        if pixel is None or self._projection is None:
            return
        best, best_dist = None, 6.0     # tolerance in Braille pixels
        for i, quake in enumerate(self._events):
            x, y = self._projection(quake["lon"], quake["lat"])
            dist = math.hypot(x - pixel[0], y - pixel[1])
            if dist < best_dist:
                best, best_dist = i, dist
        if best is not None:
            self.post_message(self.QuakeClicked(best))

    # ----- drawing -----

    def _style(self, component, bold=False):
        color = self.get_component_rich_style(component, partial=True).color
        return Style(color=color, bold=bold)

    def _rebuild(self, cols, rows):
        width, height = cols * 2, rows * 4
        proj = Projection(width, height, self._cx, self._cy, self._scale(width, height))
        self._projection = proj
        # visible area in Mercator coordinates, to skip rings that are off screen
        left, top = proj.to_map(0, 0)
        right, bottom = proj.to_map(width, height)
        canvas = BrailleCanvas(cols, rows)
        for min_x, min_y, max_x, max_y, points in self._rings:
            if max_x < left or min_x > right or max_y < bottom or min_y > top:
                continue
            prev = proj.pixel(*points[0])
            for point in points[1:]:
                cur = proj.pixel(*point)
                clipped = clip_segment(prev[0], prev[1], cur[0], cur[1], width - 1, height - 1)
                if clipped:
                    x0, y0, x1, y1 = clipped
                    canvas.line(round(x0), round(y0), round(x1), round(y1), LAND)
                prev = cur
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
        # weakest first, so the strongest quake is drawn on top
        order = sorted(range(len(self._events)), key=lambda i: self._events[i]["magnitude"])
        for i in order:
            if i == self._selected:
                continue
            event = self._events[i]
            x, y = self._projection(event["lon"], event["lat"])
            size = marker_size(event["magnitude"], self._zoom)
            if size < GLYPH_LIMIT:
                canvas.mark(x, y, quake_glyph(size), QUAKE)
            else:
                canvas.disk(x, y, size, QUAKE)
        if self._selected is not None and self._selected < len(self._events):
            event = self._events[self._selected]
            x, y = self._projection(event["lon"], event["lat"])
            size = min(marker_size(event["magnitude"], self._zoom) * 1.3 + 1, MAX_MARKER_PX + 2)
            if size < GLYPH_LIMIT:
                canvas.mark(x, y, "◉", SELECTED)
            else:
                canvas.disk(x, y, size, SELECTED)

        styles = {
            LAND: self._style("italymap--land"),
            QUAKE: self._style("italymap--quake"),
            SELECTED: self._style("italymap--selected", bold=True),
        }
        return canvas.to_text(styles)