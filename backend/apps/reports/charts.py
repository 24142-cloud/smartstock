"""Matplotlib charts of the PDF reports, in the SmartStock palette (frontend tokens).

Only the object-oriented API (``Figure``) is used: no pyplot global state, so charts
can be drawn safely by several request threads.
"""

from __future__ import annotations

import io
from pathlib import Path

import matplotlib
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from apps.core import formatting as fr
from apps.reports.data import Chart

matplotlib.use("Agg")

PLUM = "#2b2140"
LAVENDER = "#8f8dd6"
LIME = "#d7f36b"
DEEP_LIME = "#6f9e0a"
PALE = "#e6e5fa"
MUTED = "#4b4462"

#: Fill and outline of each series, in order (lime bars keep a deep-lime outline on white).
SERIES_STYLE = [(LAVENDER, LAVENDER), (LIME, DEEP_LIME)]

FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
FONT = font_manager.FontProperties(fname=FONT_DIR / "DejaVuSans.ttf")


def _thousands(value: float, _position: object = None) -> str:
    return fr.number(value)


def _shorten(label: str, size: int = 34) -> str:
    return label if len(label) <= size else f"{label[: size - 1]}…"


def _style(axes: Axes) -> None:
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(PALE)
    axes.tick_params(colors=MUTED, labelsize=8, length=0)
    axes.set_axisbelow(True)


def png(chart: Chart, width: float, height: float) -> bytes:
    """The chart as a PNG of ``width`` × ``height`` inches at 200 dpi."""
    figure = Figure(figsize=(width, height), dpi=200, facecolor="white")
    axes = figure.add_subplot()
    _style(axes)

    if chart.kind == "hbars":
        series = chart.series[0]
        labels = [_shorten(label) for label in chart.labels][::-1]
        values = series.values[::-1]
        bars = axes.barh(range(len(values)), values, height=0.5, color=LAVENDER)
        axes.set_yticks(range(len(values)), labels)
        axes.grid(axis="x", color=PALE, linewidth=0.8)
        axes.xaxis.set_major_formatter(FuncFormatter(_thousands))
        axes.xaxis.set_major_locator(MaxNLocator(4))
        top = max(values, default=0) or 1
        axes.set_xlim(0, top * 1.18)
        for bar, value in zip(bars, values, strict=True):
            axes.text(
                bar.get_width() + top * 0.01,
                bar.get_y() + bar.get_height() / 2,
                fr.number(value),
                va="center",
                fontsize=7,
                color=PLUM,
            )
    else:
        count = len(chart.labels)
        group = 0.7
        width_each = group / max(len(chart.series), 1)
        for index, series in enumerate(chart.series):
            fill, edge = SERIES_STYLE[index % len(SERIES_STYLE)]
            offsets = [i - group / 2 + width_each * (index + 0.5) for i in range(count)]
            axes.bar(
                offsets,
                series.values,
                width=width_each * 0.85,
                color=fill,
                edgecolor=edge,
                linewidth=0.6,
                label=series.label,
            )
        step = max(1, count // 14)
        axes.set_xticks(range(0, count, step), chart.labels[::step])
        axes.grid(axis="y", color=PALE, linewidth=0.8)
        axes.yaxis.set_major_formatter(FuncFormatter(_thousands))
        axes.yaxis.set_major_locator(MaxNLocator(5, integer=True))
        if len(chart.series) > 1:
            axes.legend(loc="upper left", frameon=False, fontsize=8, labelcolor=MUTED, ncols=2)

    for text in [*axes.get_xticklabels(), *axes.get_yticklabels()]:
        text.set_fontproperties(FONT)
        text.set_fontsize(7.5)
    figure.tight_layout(pad=0.4)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", facecolor="white")
    return buffer.getvalue()
