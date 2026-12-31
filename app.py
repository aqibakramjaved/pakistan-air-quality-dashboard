"""Main dashboard. Start it with:  streamlit run app.py"""

from __future__ import annotations

import base64
import math
from html import escape

import pandas as pd
import streamlit as st

import charts
import filters

AIR_COLORS = dict(zip(filters.AIR_CLASSES, [
    "#3a9d5d", "#e8b90c", "#f08a24", "#d8403a", "#8d4aa8", "#6b1f33"]))
AIR_ADVICE = dict(zip(filters.AIR_CLASSES, [
    ("0-50", "Enjoy the outdoors"),
    ("51-100", "Fine for most people"),
    ("101-150", "Children, elderly and asthma patients: take care"),
    ("151-200", "Everyone: cut time outside"),
    ("201-300", "Wear a mask, avoid going out"),
    ("301-500", "Stay indoors"),
]))

# Settings for the Pakistan air quality file. Any other CSV works without editing
# this: its columns are then detected automatically.
AIR = {
    "title": "How clean is the air in Pakistan?",
    "description": ("Daily air quality in 10 cities, {start} to {end}. "
                    "Pick a city or a season below and the whole page changes with it."),
    "noun": "days",
    "labels": {
        "date": "Date", "city": "City", "province": "Province", "season": "Season",
        "month": "Month", "weekday": "Weekday", "year": "Year",
        "aqi": "AQI", "air_quality": "Air quality", "health": "Health",
        "pm2_5_ugm3": "PM2.5 (µg/m³)", "pm2_5_max_ugm3": "Highest PM2.5 of the day (µg/m³)",
        "pm10_ugm3": "PM10 (µg/m³)", "no2_ugm3": "NO2 (µg/m³)", "o3_ugm3": "Ozone (µg/m³)",
        "so2_ugm3": "SO2 (µg/m³)", "co_ugm3": "Carbon monoxide (µg/m³)",
        "dust_ugm3": "Dust (µg/m³)", "aod_550nm": "Haze seen from space",
        "temp_max_c": "Highest temperature (°C)", "temp_min_c": "Lowest temperature (°C)",
        "precip_mm": "Rain (mm)", "wind_speed_max_kmh": "Wind speed (km/h)",
        "rel_humidity_mean_pct": "Humidity (%)",
        "boundary_layer_height_mean_m": "Mixing height (m)",
        "wind_direction_dominant_deg": "Wind direction (degrees)",
        "latitude_deg": "Latitude (°N)", "longitude_deg": "Longitude (°E)",
    },
    "columns": {
        "measure": "aqi", "group": "city", "class": "air_quality", "period": "season",
        "count": "month", "split": "health", "x": "wind_speed_max_kmh", "y": "aqi",
        "map_x": "longitude_deg", "map_y": "latitude_deg",
    },
    "limits": {"aqi": (150, "Unhealthy above this line (150)")},
    "steps": {"aqi": [0, 51, 101, 151, 201, 301]},
    "heat": ["aqi", "pm10_ugm3", "no2_ugm3", "so2_ugm3", "o3_ugm3", "dust_ugm3",
             "rel_humidity_mean_pct", "temp_max_c", "precip_mm", "wind_speed_max_kmh",
             "boundary_layer_height_mean_m"],
    "pair": ["aqi", "wind_speed_max_kmh", "temp_max_c", "rel_humidity_mean_pct"],
    "search": "e.g. November 2024",
}

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1400px;}
header[data-testid="stHeader"] {height: 0; min-height: 0;}
.head h1 {font-size: clamp(1.8rem, 3.6vw, 2.8rem); padding: 0; margin: 0; color: #191919;}
.head p {font-size: 1.1rem; color: #5c5c5c; margin: .35rem 0 0;}
/* Colour key */
.key, .answer {margin-bottom: 1rem;}
.head {margin-bottom: .9rem;}
.key, .answer {margin-bottom: 1rem;}
.head {margin-bottom: .9rem;}
.key, .answer {margin-bottom: 1rem;}
.head {margin-bottom: .9rem;}
.key {display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: .5rem;}
.key div {background: #fff; border-top: 7px solid var(--c); border-radius: 6px;
          padding: .5rem .7rem; font-size: .88rem; color: #5c5c5c; line-height: 1.35;}
.key b {display: block; color: #191919; font-size: .95rem;}
/* Filter bar: stays in view while the page scrolls */
.st-key-filters {background: #fff; border: 1px solid #dfe4ea; border-radius: 12px;
                 padding: .8rem 1rem 1rem; box-shadow: 0 4px 14px rgba(20, 40, 70, .08);}
@media (min-width: 1051px) and (min-height: 600px) {
  .stMain [data-testid="stLayoutWrapper"]:has(> .st-key-filters)
    {position: sticky; top: .4rem; z-index: 90;}
}
/* The answer in one sentence */
.answer {background: #fff; border-left: 8px solid var(--c); border-radius: 8px;
         padding: .9rem 1.2rem; font-size: 1.22rem; line-height: 1.55; color: #191919;}
.kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: .8rem;}
.kpi {background: #fff; border: 1px solid #e2e6ec; border-radius: 10px; padding: .8rem 1rem;}
.kpi .name {font-size: .95rem; color: #5c5c5c;}
.kpi .value {font-size: 1.8rem; font-weight: 700; color: #191919; line-height: 1.3;}
.kpi .detail {font-size: .9rem; color: #5c5c5c;}
[class*="st-key-chart_"] {background: #fff;}
.chart img {width: 100%; display: block;}
/* Tablets: one chart per row. Phones: charts keep a readable size and scroll sideways. */
@media (max-width: 1050px) {
  .stMain [data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
  .stMain [data-testid="stColumn"] {min-width: 100%;}
  .st-key-filters [data-testid="stColumn"] {min-width: calc(50% - 1rem);}
}
@media (max-width: 640px) {
  .chart {overflow-x: auto; max-width: 100%;}
  [class*="st-key-chart_"] img {min-width: 480px; max-width: none !important;}
  [class*="st-key-chart_wide"] img {min-width: 1000px;}
}
</style>
"""


@st.cache_data(show_spinner="Loading...")
def get_dataset(paths: list[str], modified: list[float]) -> filters.Dataset:
    """Cached by file name and save time, so an edited file is read again."""
    return filters.load_dataset(paths)


def pick(options: list[str], *wanted: str | None) -> str | None:
    """First wanted column that exists, otherwise the first available one."""
    return next((w for w in wanted if w in options), options[0] if options else None)


# --------------------------------------------------------------------------
# Filter bar
# --------------------------------------------------------------------------
def reset_filters() -> None:
    """A new number gives every control a new key, which puts it back to default."""
    st.session_state["version"] = st.session_state.get("version", 0) + 1


def range_slider(df: pd.DataFrame, col: str, label: str, key: str):
    """Returns None while the slider covers everything, so rows with a missing
    value are dropped only once the slider is really used."""
    low, high = float(df[col].min()), float(df[col].max())
    step = 0.1 if high - low <= 20 else 1.0
    low = round(math.floor(low / step) * step, 1)
    high = round(math.ceil(high / step) * step, 1)
    chosen = st.slider(label, low, high, (low, high), step,
                       format="%.1f" if step < 1 else "%.0f", key=key)
    return None if chosen == (low, high) else chosen


def filter_bar(df, style, date, use, search_hint) -> filters.FilterChoices:
    """One row of plain controls, in the order people ask: where, when, how bad."""
    version = st.session_state.get("version", 0)
    choices = filters.FilterChoices(date_col=date)
    groups = list(dict.fromkeys(c for c in (use["group"], use["period"]) if c))
    widths = ([1.5] * len(groups) + ([1.05, 1.05] if date else [])
              + ([1.6] if use["measure"] else []) + [1.5, 0.95])
    with st.container(key="filters"):
        cells = iter(st.columns(widths, vertical_alignment="bottom"))
        for col in groups:
            choices.categories[col] = next(cells).multiselect(
                style.label(col), filters.category_values(df, col),
                placeholder="All", key=f"{col}_{version}")
        if date:
            first, last = df[date].min().date(), df[date].max().date()
            start = next(cells).date_input("From", first, first, last, format="DD/MM/YYYY",
                                           key=f"from_{version}")
            end = next(cells).date_input("To", last, first, last, format="DD/MM/YYYY",
                                         key=f"to_{version}")
            start, end = min(start, end), max(start, end)
            if (start, end) != (first, last):
                choices.date_from, choices.date_to = start, end
        if use["measure"]:
            with next(cells):
                chosen = range_slider(df, use["measure"], f"{style.short(use['measure'])} range",
                                      f"range_{version}")
            if chosen:
                choices.ranges[use["measure"]] = chosen
        choices.search = next(cells).text_input("Search", placeholder=search_hint,
                                                key=f"search_{version}")
        next(cells).button("Show all", on_click=reset_filters, type="primary", width="stretch",
                           help="Clears every filter")
    return choices


# --------------------------------------------------------------------------
# Page parts
# --------------------------------------------------------------------------
def join_words(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def colour_key() -> str:
    boxes = "".join(f'<div style="--c:{AIR_COLORS[name]}"><b>{level} {name}</b>{advice}</div>'
                    for name, (level, advice) in AIR_ADVICE.items())
    return f'<div class="key">{boxes}</div>'


def answer_sentence(df: pd.DataFrame) -> str:
    """The whole selection in two sentences that anybody can follow."""
    names = sorted(df["city"].unique())
    place = "all 10 cities" if len(names) == 10 else join_words(names)
    average = round(df["aqi"].mean())
    bad = (df["aqi"] > 150).mean()
    air = next(name for name, _, _, _, top in filters.AQI_SCALE if average <= top)
    if bad == 0:
        share = "No day was unhealthy for everyone"
    elif bad >= 0.995:
        share = "Every day was unhealthy for everyone" if bad == 1 else \
            "Almost every day was unhealthy for everyone"
    else:
        share = f"About {max(1, round(bad * 100))} out of every 100 days were unhealthy for everyone"
    return (f'<div class="answer" style="--c:{AIR_COLORS[air]}">In <b>{escape(place)}</b>, '
            f"{df['date'].min():%d %b %Y} to {df['date'].max():%d %b %Y}, the average AQI was "
            f"<b>{average} ({air})</b>. {share}.</div>")


def cards_html(cards: list[tuple[str, str, str]]) -> str:
    html = "".join(f'<div class="kpi"><div class="name">{escape(n)}</div>'
                   f'<div class="value">{escape(v)}</div>'
                   f'<div class="detail">{escape(d)}</div></div>' for n, v, d in cards)
    return f'<div class="kpis">{html}</div>'


def air_cards(df: pd.DataFrame) -> str:
    """Total records, averages, and the best and worst place or month."""
    # With one city chosen, comparing cities says nothing, so compare months instead.
    group = "city" if df["city"].nunique() > 1 else "month"
    means = df.groupby(group, observed=True)["aqi"].mean()
    worst, best = df.loc[df["aqi"].idxmax()], df.loc[df["aqi"].idxmin()]
    return cards_html([
        ("Total records", f"{len(df):,}", "1 record = 1 city on 1 day"),
        ("Average AQI", f"{df['aqi'].mean():.0f}", f"PM2.5: {df['pm2_5_ugm3'].mean():.0f} µg/m³"),
        (f"Most polluted {group}", str(means.idxmax()), f"Average AQI {means.max():.0f}"),
        (f"Cleanest {group}", str(means.idxmin()), f"Average AQI {means.min():.0f}"),
        ("Worst day", f"AQI {worst['aqi']}", f"{worst['city']}, {worst['date']:%d %b %Y}"),
        ("Best day", f"AQI {best['aqi']}", f"{best['city']}, {best['date']:%d %b %Y}"),
    ])


def general_cards(df: pd.DataFrame, style, measure: str | None) -> str:
    """The same idea for any other dataset."""
    cards = [("Total records", f"{len(df):,}", "")]
    if measure and df[measure].notna().any():
        name, values = style.label(measure), df[measure]
        cards += [(f"Average {name}", f"{values.mean():,.1f}", f"Median {values.median():,.1f}"),
                  (f"Highest {name}", f"{values.max():,.1f}", ""),
                  (f"Lowest {name}", f"{values.min():,.1f}", "")]
    return cards_html(cards)


@st.cache_data(show_spinner="Updating all charts...", max_entries=30)
def draw_all(df: pd.DataFrame, _style: charts.ChartStyle, dataset: str, use: dict,
             date: str | None, heat: list[str], pair: list[str]) -> dict:
    """Draw every chart from the same filtered table before showing any of them,
    so the whole dashboard always changes together."""
    s, plan = _style, {}
    value, group = use["measure"], use["group"]
    if group:
        plan["pie"] = lambda: charts.pie_chart(df, s, use["class"])
        plan["count"] = lambda: charts.count_plot(df, s, use["count"], use["split"])
        if date:
            plan["area"] = lambda: charts.area_chart(df, s, date, use["class"])
    if value:
        plan["histogram"] = lambda: charts.histogram(df, s, value, use["class"]
                                                     if use["split"] else None)
        plan["funnel"] = lambda: charts.funnel_chart(df, s, value)
        plan["scatter"] = lambda: charts.scatter_plot(df, s, use["x"], use["y"])
        plan["heatmap"] = lambda: charts.heatmap(df, s, heat)
        if date:
            plan["line"] = lambda: charts.line_chart(df, s, date, value)
    if group and value:
        plan["bar"] = lambda: charts.bar_chart(df, s, group, value)
        plan["box"] = lambda: charts.box_plot(df, s, group, value)
        plan["violin"] = lambda: charts.violin_plot(df, s, use["period"], value)
        plan["bubble"] = lambda: charts.bubble_chart(df, s, use["map_x"], use["map_y"],
                                                     value, group)
        plan["pair"] = lambda: charts.pair_plot(df, s, pair, use["split"] or group)
    result = {}
    for name, draw in plan.items():
        fig, note = draw()
        result[name] = (charts.to_png(fig), note)
    return result


def show(images: dict, *names: str) -> None:
    """Place the named charts side by side. They stack on small screens."""
    names = [n for n in names if n in images]
    if not names:
        return
    for column, name in zip(st.columns(len(names)), names):
        png, note = images[name]
        size = "wide" if len(names) == 1 else "half"
        with column.container(border=True, key=f"chart_{size}_{name}"):
            # The picture travels inside the page, so it also loads when the online
            # version runs on more than one server.
            data = base64.b64encode(png).decode()
            st.markdown(f'<div class="chart"><img alt="{escape(note)}" '
                        f'src="data:image/png;base64,{data}"></div>', unsafe_allow_html=True)
            if note:
                st.markdown(note)


def main() -> None:
    st.set_page_config(page_title="Pakistan air quality", page_icon="🌫️", layout="wide",
                       initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)

    files = filters.list_datasets()
    if not files:
        st.error("No CSV file found. Put one in the data folder and reload the page.")
        st.stop()
    paths = files[0] if len(files) == 1 else st.selectbox(
        "Dataset", files, format_func=lambda group: group[0].name)
    data = get_dataset([str(p) for p in paths], [p.stat().st_mtime for p in paths])
    df, is_air = data.df, data.is_air

    # Which columns does this file have, and what should each chart show?
    profile = AIR if is_air else {}
    wanted = profile.get("columns", {})
    number, category = filters.numeric_columns(df), filters.category_columns(df)
    date = pick(filters.date_columns(df), "date")
    second_number = number[1] if len(number) > 1 else None
    second_category = category[1] if len(category) > 1 else None
    use = {
        "measure": pick(number, wanted.get("measure")),
        "group": pick(category, wanted.get("group")),
        "class": pick(category, wanted.get("class")),
        "period": pick(category, wanted.get("period"), second_category),
        "count": pick(category, wanted.get("count"), second_category),
        "split": wanted.get("split"),
        "x": pick(number, wanted.get("x"), second_number),
        "y": pick(number, wanted.get("y")),
        "map_x": pick(number, wanted.get("map_x")),
        "map_y": pick(number, wanted.get("map_y"), second_number),
    }
    colors = charts.build_colors(df, category)
    if is_air:
        colors["air_quality"] = AIR_COLORS
        colors["health"] = dict(zip(filters.HEALTH, [charts.SOFT, "#d8403a"]))
    style = charts.ChartStyle(profile.get("noun", "records"), profile.get("labels", {}), colors,
                              profile.get("limits", {}), profile.get("steps", {}))

    # Title and colour key
    title = profile.get("title", data.name)
    text = profile.get("description", "Use the filters below. The whole page changes with them.")
    if date:
        text = text.format(start=f"{df[date].min():%B %Y}", end=f"{df[date].max():%d %B %Y}")
    st.markdown(f'<div class="head"><h1>{escape(title)}</h1><p>{escape(text)}</p></div>',
                unsafe_allow_html=True)
    if is_air:
        st.markdown(colour_key(), unsafe_allow_html=True)

    # Filters
    choices = filter_bar(df, style, date, use, profile.get("search", "Type a word"))
    view = filters.apply_filters(df, choices)
    if view.empty:
        st.warning("Nothing matches. Press 'Show all' to start again.")
        st.stop()

    # The answer first, then the numbers, then the charts
    if is_air:
        st.markdown(answer_sentence(view), unsafe_allow_html=True)
        st.markdown(air_cards(view), unsafe_allow_html=True)
    else:
        st.markdown(general_cards(view, style, use["measure"]), unsafe_allow_html=True)
    images = draw_all(view, style, data.name, use, date, profile.get("heat", number),
                      profile.get("pair", number[:4]))

    st.header("How bad is the air?" if is_air else "Overview")
    show(images, "pie", "histogram")
    show(images, "area", "funnel")
    st.header("When is it worst?" if is_air else "Over time")
    show(images, "line")
    show(images, "count", "violin")
    st.header("Which city is worst?" if is_air else "Groups")
    show(images, "bar")
    show(images, "bubble")
    show(images, "box")
    if is_air:
        st.caption("Islamabad and Rawalpindi always show the same pollution, because the "
                   "source covers both with one reading.")
    st.header("What makes it better or worse?" if is_air else "What is related to what?")
    show(images, "scatter")
    show(images, "heatmap")
    show(images, "pair")

    st.header("About the data")
    if is_air:
        st.markdown(
            "These numbers are **estimates from a satellite-based weather model** (Copernicus "
            "CAMS), not readings from street sensors. They show patterns well, but real smog "
            "peaks are often higher. AQI is calculated from PM2.5, the fine dust and smoke that "
            "harms the lungs most. Mixing height is how far up pollution can spread: when it is "
            "low, smog stays trapped near the ground. Many days sit just above 150 because the "
            "official AQI scale packs a wide range of PM2.5 into 151-200.")
    with st.expander("See the rows behind the charts"):
        st.dataframe(view, width="stretch", hide_index=True,
                     column_config={c: style.label(c) for c in view.columns})
        st.download_button("Download these rows", view.to_csv(index=False),
                           "filtered_data.csv", "text/csv")
    with st.expander("See how the data was cleaned"):
        st.markdown(f"Raw file: {data.raw.shape[0]:,} rows and {data.raw.shape[1]} columns. "
                    f"After cleaning: {df.shape[0]:,} rows and {df.shape[1]} columns.")
        st.table(pd.DataFrame(data.log).set_index("Step"))
    if is_air:
        st.caption("Source: Pakistan Air Quality and Smog (PM2.5) by Junaid Aslam on Kaggle, "
                   "CC BY 4.0 (to December 2025), and Open-Meteo.com for 2026. Contains modified "
                   "Copernicus Atmosphere Monitoring Service information 2022-2026.")


if __name__ == "__main__":
    main()
