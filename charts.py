"""Chart functions.

Every function takes the filtered table and returns ``(figure, note)``. The note
is a plain sentence worked out from the same rows, so text and chart always agree.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import matplotlib
matplotlib.use("Agg")
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

# One colour system for the whole dashboard.
MAIN = "#257de0"
ACCENT = "#f47230"
SOFT = "#9dc8f7"
CATEGORY_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600",
                   "#ee7fac", "#008a17", "#6a4ce2"]
OTHER = "#b4b4b4"
INK, MUTED, GRID = "#191919", "#5c5c5c", "#e7e7e7"
DIVERGING = LinearSegmentedColormap.from_list("blue_red", ["#257de0", "#efefef", "#dc3c3d"])
SEQUENTIAL = LinearSegmentedColormap.from_list("blues", ["#84b9f3", "#257de0", "#0e3d7e"])

sns.set_theme(style="white", rc={
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "Open Sans", "Arial", "DejaVu Sans"],
    "font.size": 12, "axes.titlesize": 15, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.titlepad": 14, "axes.labelsize": 12,
    "xtick.labelsize": 11, "ytick.labelsize": 11, "legend.fontsize": 11,
    "legend.title_fontsize": 11, "legend.frameon": False,
    "text.color": INK, "axes.titlecolor": INK, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": "#c2c2c2",
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
})


@dataclass
class ChartStyle:
    """Names, colours and limits shared by all charts, fixed before any filtering."""

    noun: str = "records"
    labels: dict[str, str] = field(default_factory=dict)
    colors: dict[str, dict[str, str]] = field(default_factory=dict)
    limits: dict[str, tuple[float, str]] = field(default_factory=dict)  # danger line
    steps: dict[str, list[float]] = field(default_factory=dict)         # funnel levels

    def label(self, col: str) -> str:
        return self.labels.get(col, col.replace("_", " ").capitalize())

    def short(self, col: str) -> str:
        """Label without its unit."""
        return self.label(col).split(" (")[0]

    def name(self, col: str) -> str:
        """Short label for the middle of a sentence. Keeps AQI, PM2.5 and the like."""
        return " ".join(w if any(ch.isupper() for ch in w[1:]) else w.lower()
                        for w in self.short(col).split())

    def color(self, col: str, value: str) -> str:
        return self.colors.get(col, {}).get(value, OTHER)


def build_colors(df: pd.DataFrame, columns: list[str]) -> dict[str, dict[str, str]]:
    """Give each category value a colour from the FULL table, so that filtering
    can never change the colour of a value."""
    colors = {}
    for col in columns:
        dtype = df[col].dtype
        if isinstance(dtype, pd.CategoricalDtype) and dtype.ordered:
            values = list(dtype.categories)
            ramp = [matplotlib.colors.to_hex(SEQUENTIAL(x))
                    for x in np.linspace(0, 1, len(values))]
        else:
            values, ramp = df[col].value_counts().index.tolist(), CATEGORY_COLORS
        colors[col] = dict(zip(values, ramp))
    return colors


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def _figure(width: float = 7.6, height: float = 4.8):
    fig = Figure(figsize=(width, height), layout="constrained")
    return fig, fig.add_subplot()


def _finish(ax, grid: str | None = "y") -> None:
    ax.spines[["top", "right"]].set_visible(False)
    if grid:
        ax.grid(True, axis=grid)


def _thousands(axis) -> None:
    axis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))


def _empty(title: str, reason: str):
    fig, ax = _figure()
    ax.set_title(title)
    ax.text(0.5, 0.5, reason, ha="center", va="center", color=MUTED, transform=ax.transAxes)
    ax.set_axis_off()
    return fig, ""


def _is_ordered(series: pd.Series) -> bool:
    return isinstance(series.dtype, pd.CategoricalDtype)


def _top_groups(df: pd.DataFrame, group: str, values: str | None = None,
                limit: int = 6, minimum: int = 1) -> tuple[pd.DataFrame, list[str]]:
    """Rows of the most common groups, plus the order in which to draw them."""
    data = df.dropna(subset=[group] + ([values] if values else []))
    counts = data[group].value_counts()
    top = counts[counts >= minimum].head(limit).index.tolist()
    if _is_ordered(df[group]):
        top = [c for c in df[group].cat.categories if c in top]
    data = data[data[group].isin(top)].copy()
    data[group] = pd.Categorical(data[group].astype(str), [str(t) for t in top])
    return data, [str(t) for t in top]


def _group_ticks(ax, order: list[str]) -> None:
    names = [n.replace(" (", "\n(") for n in order]
    ax.set_xticks(range(len(order)), names)


def _limit_line(ax, style: ChartStyle, value: str, axis: str = "y") -> None:
    """Mark the level where a measurement becomes harmful, if one is known."""
    if value in style.limits:
        level, text = style.limits[value]
        draw = ax.axhline if axis == "y" else ax.axvline
        draw(level, color="#d8403a", linewidth=1.6, label=text)


def _label_points(ax, points: pd.DataFrame, x: str, y: str, size: str) -> None:
    """Write each name beside its bubble, on the first side that is still free."""
    x_low, x_high = ax.get_xlim()
    y_low, y_high = ax.get_ylim()
    height = (y_high - y_low) * 0.04
    taken: list[tuple[float, float, float]] = []
    for name, row in points.iterrows():
        text = f"{name} {row[size]:,.0f}"
        width = (x_high - x_low) * 0.0068 * len(text)
        side, up = width / 2 + (x_high - x_low) * 0.018, (y_high - y_low) * 0.06
        others = points.drop(index=name)
        spots = [(side, 0), (-side, 0), (0, up), (0, -up), (side, up), (-side, up),
                 (side, -up), (-side, -up)]
        for dx, dy in spots:
            cx, cy = row[x] + dx, row[y] + dy
            free = all(abs(cx - tx) > (width + tw) / 2 or abs(cy - ty) > height
                       for tx, ty, tw in taken)
            # Never sit on another bubble, or the name would point at the wrong place.
            free &= not ((others[x] - cx).abs().lt(width / 2 + side / 6)
                         & (others[y] - cy).abs().lt(height)).any()
            if free and x_low < cx - width / 2 and cx + width / 2 < x_high:
                break
        taken.append((cx, cy, width))
        ax.annotate(text, (row[x], row[y]), xytext=(cx, cy), textcoords="data",
                    ha="center", va="center", fontsize=12, fontweight="bold")


def _time_step(dates: pd.Series) -> tuple[str, str]:
    """Time step that suits the length of the selected period."""
    days = (dates.max() - dates.min()).days
    if days > 730:
        return "MS", "month"
    return ("W-MON", "week") if days > 120 else ("D", "day")


def to_png(fig: Figure) -> bytes:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=130, facecolor="white")
    return buffer.getvalue()


# --------------------------------------------------------------------------
# The ten required charts
# --------------------------------------------------------------------------
def pie_chart(df, style, group):
    title = f"Share of {style.noun} by {style.name(group)}"
    counts = df[group].value_counts()
    counts = counts[counts > 0]
    if counts.empty:
        return _empty(title, "No values in this selection")
    if _is_ordered(df[group]) and len(counts) <= 7:
        # A fixed scale, such as Good to Hazardous: show every step in its own order.
        shown, other = counts.reindex([c for c in df[group].cat.categories if c in counts]), 0
    else:
        # Anything small, or without its own colour, is folded into "Other".
        own_color = np.array([v in style.colors.get(group, {}) for v in counts.index])
        keep = (counts / counts.sum() >= 0.03).to_numpy(dtype=bool) & own_color
        keep &= keep.cumsum() <= 5
        if not keep.any():
            keep[0] = True
        shown, other = counts[keep], counts[~keep].sum()
    names = [str(v) for v in shown.index]
    colors = [style.color(group, v) for v in shown.index]
    sizes = shown.tolist()
    if other:
        names, colors, sizes = names + ["Other"], colors + [OTHER], sizes + [other]
    total = sum(sizes)
    fig, ax = _figure()
    wedges, _ = ax.pie(sizes, colors=colors, startangle=90, counterclock=False,
                       wedgeprops={"edgecolor": "white", "linewidth": 2})
    ax.legend(wedges, [f"{n}: {s / total:.1%}" for n, s in zip(names, sizes)],
              title=style.label(group), loc="upper center", bbox_to_anchor=(0.5, 0.02),
              ncols=2)
    ax.set_title(title)
    return fig, (f"Most common: {counts.index[0]}, on {counts.iloc[0]:,} of "
                 f"{total:,} {style.noun} ({counts.iloc[0] / total:.0%}).")


def histogram(df, style, value, group=None):
    title = f"How often each {style.name(value)} level occurs"
    data = df.dropna(subset=[value])
    if data.empty:
        return _empty(title, "No values in this selection")
    fig, ax = _figure()
    low, high = data[value].min(), data[value].max()
    if group and _is_ordered(df[group]):
        # Bars of 10 starting at 0.5 line up with the limits 50, 100, 150 and so on.
        edges = np.arange(0.5, high + 10.5, 10)
        order = [c for c in df[group].cat.categories if (data[group] == c).any()]
        sns.histplot(data=data, x=value, hue=group, hue_order=order, multiple="stack",
                     palette=[style.color(group, c) for c in order], bins=edges,
                     edgecolor="white", linewidth=0.8, alpha=1, ax=ax)
        ax.get_legend().set_title(None)
    else:
        sns.histplot(x=data[value], bins=min(40, max(5, data[value].nunique())), color=MAIN,
                     edgecolor="white", linewidth=1, alpha=1, ax=ax)
    ax.set(title=title, xlabel=style.label(value), ylabel=f"Number of {style.noun}")
    _thousands(ax.yaxis)
    _finish(ax)
    quarter, median, three = data[value].quantile([0.25, 0.5, 0.75])
    return fig, (f"The middle value is {median:,.0f}. Half of all {style.noun} are between "
                 f"{quarter:,.0f} and {three:,.0f}. The highest is {high:,.0f}.")


def line_chart(df, style, date, value):
    title = f"Average {style.name(value)} over time"
    data = df.dropna(subset=[date, value])
    if data[date].nunique() < 2:
        return _empty(title, "Needs at least two dates")
    step, unit = _time_step(data[date])
    average = data.set_index(date)[value].resample(step).mean()
    fig, ax = _figure(15.6, 4.8)
    ax.plot(average.index, average, color=MAIN, linewidth=2.2, marker="o",
            markersize=5 if len(average) < 60 else 3, label=f"Average of each {unit}")
    if unit == "month" and len(average) >= 24:
        smooth = average.rolling(12).mean()
        ax.plot(smooth.index, smooth, color=ACCENT, linewidth=2.2, label="12-month average")
    _limit_line(ax, style, value)
    peak, low = average.idxmax(), average.idxmin()
    text = "%b %Y" if unit == "month" else "%d %b %Y"
    ax.annotate(f"{peak.strftime(text)}: {average.max():,.0f}", (peak, average.max()),
                xytext=(0, 9), textcoords="offset points", ha="center", fontsize=11)
    ax.set(title=title, xlabel="Date", ylabel=style.label(value))
    ax.margins(y=0.16)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=3)
    _finish(ax)
    return fig, (f"Highest {unit}: {peak.strftime(text)} ({average.max():,.0f}). "
                 f"Lowest {unit}: {low.strftime(text)} ({average.min():,.0f}).")


def bar_chart(df, style, group, value):
    title = f"Average {style.name(value)} by {style.name(group)}"
    data, order = _top_groups(df, group, value, limit=12)
    if not order:
        return _empty(title, "No values in this selection")
    means = data.groupby(group, observed=True)[value].mean().sort_values(ascending=False)
    fig, ax = _figure(15.6, 5.4)
    sns.barplot(x=means.values, y=means.index.astype(str), order=list(means.index),
                color=MAIN, saturation=1, width=0.65, ax=ax)
    ax.bar_label(ax.containers[0], fmt="{:,.0f}", padding=5, color=INK, fontsize=11,
                 bbox={"facecolor": "white", "edgecolor": "none", "pad": 1}, zorder=5)
    ax.margins(x=0.1)
    if value in style.limits and means.max() > 0.7 * style.limits[value][0]:
        _limit_line(ax, style, value, "x")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14))
    ax.set(title=title, xlabel=f"Average {style.label(value)}", ylabel=style.label(group))
    _finish(ax, "x")
    if len(means) == 1:
        return fig, f"{means.index[0]} has an average of {means.iloc[0]:,.0f}."
    return fig, (f"Highest: {means.index[0]} ({means.iloc[0]:,.0f}). "
                 f"Lowest: {means.index[-1]} ({means.iloc[-1]:,.0f}).")


def scatter_plot(df, style, x, y):
    title = f"{style.short(x)} against {style.name(y)}"
    if x == y:
        return _empty(title, "Needs two different columns")
    data = df[[x, y]].dropna()
    if len(data) < 3:
        return _empty(title, "Needs at least 3 rows with both values")
    fig, ax = _figure(15.6, 5.6)
    sns.scatterplot(data=data, x=x, y=y, color=SOFT, alpha=0.45, s=22, edgecolor="none",
                    label="One dot = one record", ax=ax)
    middle = None
    if data[x].nunique() > 5 and len(data) >= 50:
        bins = pd.cut(data[x], 12)
        groups = data.groupby(bins, observed=True)
        middle = groups.agg({x: "mean", y: "mean"})[groups.size() >= 5]
        ax.plot(middle[x], middle[y], color=ACCENT, linewidth=2.8, marker="o",
                markersize=7, label="Average")
    ax.legend(loc="upper right")
    ax.set(title=title, xlabel=style.label(x), ylabel=style.label(y))
    _finish(ax, "both")
    if data[x].nunique() < 2 or data[y].nunique() < 2:
        return fig, f"Based on {len(data):,} {style.noun}."
    r = data[x].corr(data[y])
    strength = "strong" if abs(r) >= 0.6 else "clear" if abs(r) >= 0.3 else "weak"
    direction = "goes up" if r > 0 else "goes down"
    if abs(r) < 0.1:
        return fig, f"No real link between the two here (correlation {r:.2f})."
    return fig, (f"When {style.name(x)} goes up, {style.name(y)} usually {direction}. "
                 f"The link is {strength} (correlation {r:.2f}, where 0 is none and 1 or -1 "
                 "is perfect).")


def box_plot(df, style, group, value):
    title = f"Range of {style.name(value)} in each {style.name(group)}"
    data, order = _top_groups(df, group, value, limit=12, minimum=5)
    if not order:
        return _empty(title, "Needs a group with at least 5 rows")
    fig, ax = _figure(15.6, 5.6)
    sns.boxplot(data=data, x=group, y=value, order=order, color=SOFT, saturation=1, width=0.5,
                linecolor=MAIN, medianprops={"color": ACCENT, "linewidth": 3},
                flierprops={"marker": "o", "markersize": 4, "alpha": 0.4,
                            "markerfacecolor": MAIN, "markeredgecolor": "none"}, ax=ax)
    _group_ticks(ax, order)
    _limit_line(ax, style, value)
    if value in style.limits:
        ax.legend(loc="upper right")
    ax.set(title=title, xlabel=style.label(group), ylabel=style.label(value))
    _finish(ax)
    top = data.loc[data[value].idxmax()]
    return fig, ("Orange line: a typical day. Box: the middle half. Dots: unusual days. "
                 f"The highest is {top[value]:,.0f}, in {top[group]}.")


def heatmap(df, style, columns):
    title = "What rises and falls together"
    usable = [c for c in columns if df[c].nunique() > 1 and df[c].notna().sum() >= 10][:11]
    if len(usable) < 2:
        return _empty(title, "Needs at least 2 numeric columns with 10 rows")
    corr = df[usable].corr(min_periods=10)
    corr.index = corr.columns = [style.short(c) for c in usable]
    shown = corr.iloc[1:, :-1]
    hide = np.triu(np.ones(shown.shape, dtype=bool), 1)
    fig, ax = _figure(15.6, 7.6)
    sns.heatmap(shown, mask=hide, cmap=DIVERGING, vmin=-1, vmax=1, annot=True, fmt=".2f",
                annot_kws={"size": 12}, linewidths=2, linecolor="white",
                cbar_kws={"label": "Correlation (-1 to +1)", "shrink": 0.8}, ax=ax)
    ax.set(title=title, xlabel="Measurement", ylabel="Measurement")
    ax.set_xticks(ax.get_xticks(), ax.get_xticklabels(), rotation=30, ha="right")
    first = usable[0]
    links = corr[style.short(first)].drop(style.short(first)).dropna()
    if links.empty:
        return fig, ""
    note = "Red: both rise together. Blue: one rises while the other falls. "
    if links.min() < -0.1:
        note += f"{style.short(first)} tends to be low when {links.idxmin().lower()} is high."
    return fig, note


def area_chart(df, style, date, group):
    title = f"Running total of {style.noun} by {style.name(group)}"
    data, order = _top_groups(df.dropna(subset=[date]), group, limit=6)
    if data[date].nunique() < 2:
        return _empty(title, "Needs at least two dates")
    step, _ = _time_step(data[date])
    table = (data.groupby([pd.Grouper(key=date, freq=step), group], observed=False).size()
             .unstack(fill_value=0).reindex(columns=order, fill_value=0))
    table = table.asfreq(step, fill_value=0).cumsum()
    fig, ax = _figure()
    ax.stackplot(table.index, table.T.values, labels=order,
                 colors=[style.color(group, c) for c in order], edgecolor="white", linewidth=0.6)
    handles, names = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], names[::-1], loc="upper left")
    ax.set(title=title, xlabel="Date", ylabel=f"Total {style.noun} so far")
    ax.margins(x=0)
    ax.xaxis.set_major_locator(matplotlib.dates.AutoDateLocator(maxticks=6))
    ax.xaxis.set_major_formatter(matplotlib.dates.ConciseDateFormatter(
        ax.xaxis.get_major_locator()))
    _thousands(ax.yaxis)
    _finish(ax)
    last = table.iloc[-1]
    return fig, (f"The total grows to {last.sum():,} {style.noun}. "
                 f"The thickest band is {last.idxmax()} ({last.max():,}).")


def count_plot(df, style, group, split=None):
    title = f"Number of {style.noun} by {style.name(group)}"
    if split:
        title += f" and {style.name(split)}"
    data, order = _top_groups(df, group, limit=12)
    if not order:
        return _empty(title, "No values in this selection")
    fig, ax = _figure()
    if split:
        parts = [c for c in df[split].cat.categories]
        sns.countplot(data=data, x=group, order=order, hue=split, hue_order=parts,
                      palette=[style.color(split, p) for p in parts], saturation=1,
                      width=0.8, ax=ax)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14))
    else:
        sns.countplot(data=data, x=group, order=order, color=MAIN, saturation=1, width=0.7, ax=ax)
        ax.bar_label(ax.containers[0], fmt="{:,.0f}", padding=3, color=INK, fontsize=10)
        if max(map(len, order)) > 6 and len(order) > 4:
            ax.set_xticks(range(len(order)), order, rotation=30, ha="right")
    ax.set(title=title, xlabel=style.label(group), ylabel=f"Number of {style.noun}")
    ax.margins(y=0.1)
    _thousands(ax.yaxis)
    _finish(ax)
    if split:
        share = (data[split] == parts[-1]).groupby(data[group], observed=True).mean()
        name = parts[-1].split(" (")[0].lower()
        if share.max() == 0:
            return fig, f"No {style.noun} here were {name}."
        return fig, (f"Worst: {share.idxmax()}, when {share.max():.0%} of {style.noun} were "
                     f"{name}. Best: {share.idxmin()} ({share.min():.0%}).")
    counts = data[group].value_counts()
    return fig, (f"Most common: {counts.index[0]} ({counts.iloc[0]:,}). "
                 f"Least common shown: {counts.index[-1]} ({counts.iloc[-1]:,}).")


def violin_plot(df, style, group, value):
    title = f"Shape of {style.name(value)} in each {style.name(group)}"
    data, order = _top_groups(df, group, value, minimum=10, limit=4)
    # A density curve needs some variety in the values.
    order = [g for g in order if data.loc[data[group] == g, value].nunique() > 2]
    if not order:
        return _empty(title, "Needs a group with at least 10 rows")
    data = data[data[group].isin(order)]
    fig, ax = _figure()
    sns.violinplot(data=data, x=group, y=value, order=order, color=SOFT, saturation=1,
                   cut=0, inner="quart", density_norm="width", linecolor=MAIN,
                   linewidth=1.2, ax=ax)
    _group_ticks(ax, order)
    _limit_line(ax, style, value)
    if value in style.limits:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2))
    ax.set(title=title, xlabel=style.label(group), ylabel=style.label(value))
    _finish(ax)
    typical = data.groupby(group, observed=True)[value].median()
    note = f"Wide part: where most {style.noun} fall. "
    if len(typical) > 1:
        note += (f"Typical level is highest in {typical.idxmax().split(' (')[0]} "
                 f"({typical.max():,.0f}) and lowest in {typical.idxmin().split(' (')[0]} "
                 f"({typical.min():,.0f}).")
    return fig, note


# --------------------------------------------------------------------------
# Bonus charts
# --------------------------------------------------------------------------
def bubble_chart(df, style, x, y, size, group):
    """One bubble per group, placed and sized by its averages."""
    is_map = "Longitude" in style.label(x) and "Latitude" in style.label(y)
    title = (f"Map: average {style.name(size)} of each {style.name(group)}" if is_map else
             f"Average {style.name(size)} of each {style.name(group)}")
    points = df.groupby(group, observed=True)[list(dict.fromkeys([x, y, size]))].mean().dropna()
    if points.empty:
        return _empty(title, "No values in this selection")
    points = points.sort_values(size, ascending=False).head(15)
    fig, ax = _figure(15.6, 8)
    # Area follows the value, measured from zero, so bubbles compare fairly.
    scale = 650 / max(points[size].abs().max(), 1e-9)
    danger, text = style.limits.get(size, (None, ""))
    colors = [MAIN if danger is None or v <= danger else "#d8403a" for v in points[size]]
    ax.scatter(points[x], points[y], s=points[size].abs() * scale, c=colors, alpha=0.55,
               edgecolors="white", linewidths=1.5)
    ax.margins(0.2)
    _label_points(ax, points, x, y, size)
    if danger is not None:
        ax.legend(handles=[Line2D([], [], marker="o", linestyle="", markersize=10, alpha=0.6,
                                  color=c, label=t) for c, t in
                           [(MAIN, f"Average up to {danger:,.0f}"),
                            ("#d8403a", f"Average above {danger:,.0f}")]],
                  loc="upper left")
    ax.set(title=title, xlabel=style.label(x), ylabel=style.label(y))
    _finish(ax, "both")
    return fig, f"A bigger bubble means a higher average {style.name(size)}."


def funnel_chart(df, style, value):
    title = f"How many {style.noun} reach each {style.name(value)} level"
    data = df[value].dropna()
    if data.empty:
        return _empty(title, "No values in this selection")
    steps = style.steps.get(value) or np.unique(
        np.linspace(data.min(), data.max(), 7)[:-1]).tolist()
    pairs = [(s, int((data >= s).sum())) for s in steps]
    pairs = [(s, c) for s, c in pairs if c > 0]
    if not pairs:
        return _empty(title, "No values in this selection")
    fig, ax = _figure()
    widths = [c for _, c in pairs]
    ax.barh(range(len(pairs)), widths, left=[-w / 2 for w in widths], height=0.78, color=MAIN)
    for row, (_, count) in enumerate(pairs):
        inside = count > 0.3 * widths[0]
        ax.text(0 if inside else count / 2 + widths[0] * 0.02, row,
                f"{count:,} ({count / len(data):.1%})", va="center",
                ha="center" if inside else "left", color="white" if inside else INK, fontsize=11)
    ax.set_yticks(range(len(pairs)), [f"{s:,.0f} or more" for s, _ in pairs])
    ax.invert_yaxis()
    ax.set_xticks([])
    ax.set(title=title, ylabel=style.label(value), xlabel=f"Number of {style.noun}")
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    last_step, last_count = pairs[-1]
    return fig, (f"{last_count:,} of {len(data):,} {style.noun} reach {last_step:,.0f} or more.")


def pair_plot(df, style, columns, group):
    title = "Every pair of key measurements"
    columns = columns[:4]
    data = df[columns + [group]].dropna()
    if len(columns) < 2 or len(data) < 10:
        return _empty(title, "Needs at least 10 complete rows")
    total = len(data)
    if total > 700:  # a sample keeps the small panels readable
        data = data.sample(700, random_state=1)
    size = len(columns)
    fig = Figure(figsize=(15.6, 10), layout="constrained")
    axes = fig.subplots(size, size, sharex="col")
    colors = [style.color(group, g) for g in data[group]]
    for i, row in enumerate(columns):
        for j, col in enumerate(columns):
            ax = axes[i, j]
            if i == j:
                sns.histplot(x=data[col], bins=18, color=MAIN, edgecolor="white", alpha=1, ax=ax)
                ax.set_ylabel("Count")
            else:
                ax.scatter(data[col], data[row], c=colors, s=12, alpha=0.6, linewidths=0)
                ax.set_ylabel(style.short(row) if j == 0 else "")
            ax.set_xlabel(style.label(col) if i == size - 1 else "")
            _finish(ax, None)
    names = [g for g in style.colors.get(group, {}) if g in set(data[group])]
    fig.legend(handles=[Line2D([], [], marker="o", linestyle="", markersize=9,
                               color=style.color(group, g), label=str(g)) for g in names],
               loc="outside upper right", ncols=max(1, len(names)))
    fig.suptitle(title, x=0.01, ha="left", fontsize=17, fontweight="bold")
    return fig, (f"Each small chart compares two measurements, using {len(data):,} of "
                 f"{total:,} {style.noun}.")
