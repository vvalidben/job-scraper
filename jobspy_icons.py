"""Offline Feather SVG icons drawn on native Tk canvases, without an SVG dependency.

The curated upstream assets and their MIT license live in assets/icons.
This small renderer supports the SVG shape/path commands used by that set.
"""
from functools import lru_cache
import math
from pathlib import Path
import re
import tkinter as tk
from xml.etree import ElementTree as ET

from jobspy_paths import RESOURCE_DIR


ICON_NAMES = frozenset((
    'search', 'grid', 'bookmark', 'briefcase', 'bar-chart-2', 'user', 'settings',
    'plus', 'chevron-left', 'chevron-right', 'arrow-up-right', 'upload', 'download',
    'more-horizontal', 'clock', 'map-pin', 'x', 'compass', 'sliders', 'calendar',
    'check', 'chevron-down', 'external-link', 'heart', 'file-text', 'bell',
    'archive', 'refresh-cw', 'filter', 'folder', 'arrow-right', 'check-circle',
))
_TOKENS = re.compile(r'[AaCcHhLlMmQqSsTtVvZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?')
_ARITY = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7}


def _arc(start, values):
    """Sample SVG endpoint arcs, including relative endpoint conversion by caller."""
    x1, y1 = start
    rx, ry, rotation, large, sweep, x2, y2 = values
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry or (x1, y1) == (x2, y2):
        return [(x2, y2)]
    phi = math.radians(rotation % 360)
    co, si = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = co * dx + si * dy, -si * dx + co * dy
    ratio = xp * xp / (rx * rx) + yp * yp / (ry * ry)
    if ratio > 1:
        rx, ry = rx * math.sqrt(ratio), ry * math.sqrt(ratio)
    denominator = rx * rx * yp * yp + ry * ry * xp * xp
    factor = math.sqrt(max(0, (rx * rx * ry * ry - denominator) / denominator)) if denominator else 0
    if bool(large) == bool(sweep):
        factor = -factor
    cxp, cyp = factor * rx * yp / ry, -factor * ry * xp / rx
    cx, cy = co * cxp - si * cyp + (x1 + x2) / 2, si * cxp + co * cyp + (y1 + y2) / 2
    u = ((xp - cxp) / rx, (yp - cyp) / ry)
    v = ((-xp - cxp) / rx, (-yp - cyp) / ry)
    theta = math.atan2(u[1], u[0])
    delta = math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    steps = min(96, max(8, math.ceil(abs(delta) * max(rx, ry) / 2)))
    result = []
    for step in range(1, steps + 1):
        angle = theta + delta * step / steps
        result.append((cx + co * rx * math.cos(angle) - si * ry * math.sin(angle),
                       cy + si * rx * math.cos(angle) + co * ry * math.sin(angle)))
    result[-1] = (x2, y2)
    return result


def _path(data):
    tokens = _TOKENS.findall(data)
    paths, points = [], []
    current = origin = (0.0, 0.0)
    control, previous, command, index = None, '', None, 0
    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
            if command.upper() == 'Z':
                if points:
                    points.append(origin)
                    paths.append(points)
                    points = []
                current, control, previous, command = origin, None, 'Z', None
                continue
        if command is None or command.upper() not in _ARITY:
            raise ValueError('Unsupported SVG path command.')
        code, relative = command.upper(), command.islower()
        count = _ARITY[code]
        values = list(map(float, tokens[index:index + count]))
        if len(values) != count:
            raise ValueError('Incomplete SVG path.')
        index += count
        x, y = current
        def point(a, b):
            return (a + x, b + y) if relative else (a, b)
        next_control = None
        if code in ('M', 'L', 'T'):
            end = point(*values)
            if code == 'M':
                if points:
                    paths.append(points)
                origin, points = end, [end]
                command = 'l' if relative else 'L'
            elif code == 'L':
                points.append(end)
            else:
                c = (2 * x - control[0], 2 * y - control[1]) if previous in ('Q', 'T') and control else current
                for step in range(1, 17):
                    t, u = step / 16, 1 - step / 16
                    points.append((u * u * x + 2 * u * t * c[0] + t * t * end[0],
                                   u * u * y + 2 * u * t * c[1] + t * t * end[1]))
                next_control = c
        elif code in ('H', 'V'):
            end = ((values[0] + x if relative else values[0]), y) if code == 'H' else (x, (values[0] + y if relative else values[0]))
            points.append(end)
        elif code in ('C', 'S'):
            if code == 'C':
                c1, c2, end = point(*values[:2]), point(*values[2:4]), point(*values[4:])
            else:
                c1 = (2 * x - control[0], 2 * y - control[1]) if previous in ('C', 'S') and control else current
                c2, end = point(*values[:2]), point(*values[2:])
            for step in range(1, 21):
                t, u = step / 20, 1 - step / 20
                points.append((u ** 3 * x + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * end[0],
                               u ** 3 * y + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * end[1]))
            next_control = c2
        elif code == 'Q':
            c, end = point(*values[:2]), point(*values[2:])
            for step in range(1, 17):
                t, u = step / 16, 1 - step / 16
                points.append((u * u * x + 2 * u * t * c[0] + t * t * end[0],
                               u * u * y + 2 * u * t * c[1] + t * t * end[1]))
            next_control = c
        else:
            end = point(*values[-2:])
            points.extend(_arc(current, [*values[:5], *end]))
        current, control, previous = end, next_control, code
    if points:
        paths.append(points)
    return paths


@lru_cache(maxsize=len(ICON_NAMES))
def _shapes(name):
    if name not in ICON_NAMES:
        raise ValueError(f'Unknown icon: {name}')
    root = ET.parse(Path(RESOURCE_DIR) / 'assets' / 'icons' / f'{name}.svg').getroot()
    shapes = []
    for node in root:
        kind = node.tag.rsplit('}', 1)[-1]
        a = node.attrib
        if kind == 'path':
            shapes.extend(('line', points) for points in _path(a['d']))
        elif kind in ('polyline', 'polygon'):
            values = list(map(float, re.findall(r'[-+]?(?:\d*\.\d+|\d+)', a['points'])))
            points = list(zip(values[::2], values[1::2]))
            if kind == 'polygon':
                points.append(points[0])
            shapes.append(('line', points))
        elif kind == 'line':
            shapes.append(('line', [(float(a['x1']), float(a['y1'])), (float(a['x2']), float(a['y2']))]))
        elif kind in ('circle', 'ellipse'):
            cx, cy = float(a['cx']), float(a['cy'])
            rx, ry = (float(a['r']), float(a['r'])) if kind == 'circle' else (float(a['rx']), float(a['ry']))
            shapes.append(('oval', [(cx - rx, cy - ry), (cx + rx, cy + ry)]))
        elif kind == 'rect':
            x, y, w, h = (float(a.get(key, 0)) for key in ('x', 'y', 'width', 'height'))
            rx, ry = min(float(a.get('rx', 0)), w / 2), min(float(a.get('ry', a.get('rx', 0))), h / 2)
            if rx and ry:
                points = []
                for cx, cy, start in ((x + w - rx, y + ry, -90), (x + w - rx, y + h - ry, 0),
                                      (x + rx, y + h - ry, 90), (x + rx, y + ry, 180)):
                    for step in range(7):
                        angle = math.radians(start + 90 * step / 6)
                        points.append((cx + rx * math.cos(angle), cy + ry * math.sin(angle)))
                points.append(points[0])
            else:
                points = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
            shapes.append(('line', points))
        else:
            raise ValueError(f'Unsupported SVG shape: {kind}')
    return tuple(shapes)


def draw_icon(canvas, name, x, y, size=20, color='#172D25', width=None, tags=()):
    """Draw an icon into an existing canvas; x/y mark the top-left of its square."""
    scale = size / 24
    stroke = width if width is not None else max(1.2, 2 * scale)
    items = []
    for kind, points in _shapes(name):
        coordinates = [value for px, py in points for value in (x + px * scale, y + py * scale)]
        if kind == 'oval':
            items.append(canvas.create_oval(*coordinates, outline=color, width=stroke, tags=tags))
        elif len(points) >= 2:
            items.append(canvas.create_line(*coordinates, fill=color, width=stroke,
                                            capstyle='round', joinstyle='round', tags=tags))
    return tuple(items)


class Icon(tk.Canvas):
    """A small decorative icon canvas; parents supply accessible text labels."""
    def __init__(self, parent, name, size=20, color='#172D25', bg=None, **kwargs):
        self.icon_name, self.icon_size, self.icon_color = name, size, color
        super().__init__(parent, width=size, height=size, bg=bg or parent.cget('bg'),
                         bd=0, highlightthickness=0, takefocus=0, **kwargs)
        self.draw()

    def draw(self):
        self.delete('all')
        return draw_icon(self, self.icon_name, 0, 0, self.icon_size, self.icon_color)

    def configure(self, cnf=None, **kwargs):
        if not kwargs and (cnf is None or isinstance(cnf, str)):
            return super().configure(cnf)
        if cnf:
            kwargs.update(cnf)
        resize = 'size' in kwargs
        for option, field in (('name', 'icon_name'), ('size', 'icon_size'), ('color', 'icon_color')):
            if option in kwargs:
                setattr(self, field, kwargs.pop(option))
        if resize:
            kwargs.setdefault('width', self.icon_size)
            kwargs.setdefault('height', self.icon_size)
        super().configure(**kwargs)
        self.draw()

    config = configure
