"""Data loading, cleaning and filtering.

The work happens in three steps:

1. ``clean_generic``     - rules that make sense for any CSV file.
2. ``clean_air_quality`` - extra rules used only for the Pakistan air quality file.
3. ``apply_filters``     - turns the viewer's choices into one filtered table,
                           which every chart then shares.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

DATA_DIR = Path(__file__).parent / "data"

# Columns that identify the file as the Pakistan air quality dataset.
AIR_COLUMNS = {"date", "city", "province", "pm2_5_ugm3", "pm10_ugm3", "wind_speed_max_kmh"}
POLLUTANTS = ["pm2_5_ugm3", "pm2_5_max_ugm3", "pm10_ugm3", "no2_ugm3", "o3_ugm3",
              "so2_ugm3", "co_ugm3", "dust_ugm3", "aod_550nm"]

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
SEASONS = ["Winter (Dec-Feb)", "Spring (Mar-May)", "Summer (Jun-Aug)", "Autumn (Sep-Nov)"]

# US EPA scale of May 2024 for a 24-hour PM2.5 average:
# (name, lowest PM2.5, highest PM2.5, lowest AQI, highest AQI)
AQI_SCALE = [
    ("Good", 0.0, 9.0, 0, 50),
    ("Moderate", 9.1, 35.4, 51, 100),
    ("Unhealthy for sensitive people", 35.5, 55.4, 101, 150),
    ("Unhealthy", 55.5, 125.4, 151, 200),
    ("Very unhealthy", 125.5, 225.4, 201, 300),
    ("Hazardous", 225.5, 325.4, 301, 500),
]
AIR_CLASSES = [row[0] for row in AQI_SCALE]
HEALTH = ["OK for most people (AQI 0-150)", "Unhealthy for everyone (AQI 151+)"]


@dataclass
class Dataset:
    """A cleaned table plus a record of what was done to it."""

    name: str
    raw: pd.DataFrame
    df: pd.DataFrame
    log: list[dict] = field(default_factory=list)
    is_air: bool = False


# --------------------------------------------------------------------------
# Loading and cleaning
# --------------------------------------------------------------------------
def list_datasets() -> list[list[Path]]:
    """The CSV files in the data folder. Files with the same columns belong together,
    for example an original file and a later update."""
    groups: dict[tuple, list[Path]] = {}
    for path in sorted(DATA_DIR.glob("*.csv")):
        header = tuple(pd.read_csv(path, nrows=0).columns)
        groups.setdefault(header, []).append(path)
    return list(groups.values())


def load_dataset(paths: list[str | Path]) -> Dataset:
    """Read the files of one dataset, clean them and keep a log of every step."""
    parts = [pd.read_csv(path) for path in paths]
    raw = pd.concat(parts, ignore_index=True)
    log: list[dict] = []
    if len(parts) > 1:
        sizes = " + ".join(f"{Path(p).name} ({len(part):,} rows)" for p, part in zip(paths, parts))
        _record(log, "Data in several files", sizes, "Joined into one table", len(raw))
    df = clean_generic(raw, log)
    is_air = AIR_COLUMNS.issubset(raw.columns)
    if is_air:
        df = clean_air_quality(df, log)
    return Dataset(Path(paths[0]).name, raw, df, log, is_air)


def _record(log: list[dict], step: str, found: str, action: str, affected: int) -> None:
    log.append({"Step": step, "What was found": found,
                "What was done": action, "Affected": int(affected)})


def _text_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns
            if not is_numeric_dtype(df[c]) and not is_datetime64_any_dtype(df[c])
            and not isinstance(df[c].dtype, pd.CategoricalDtype)]


def clean_generic(raw: pd.DataFrame, log: list[dict]) -> pd.DataFrame:
    """Cleaning that applies to any dataset."""
    df = raw.copy()
    df.columns = [str(c).strip() for c in df.columns]

    # Text: trim spaces and treat blanks as missing.
    changed = 0
    for col in _text_columns(df):
        tidy = df[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
        tidy = tidy.replace("", pd.NA)
        changed += int((tidy.fillna("") != df[col].astype("string").fillna("")).sum())
        df[col] = tidy
    _record(log, "Extra spaces", f"{changed:,} text cells with stray spaces",
            "Trimmed the text" if changed else "Checked, nothing to fix", changed)

    # Types: numbers or dates that were stored as text.
    dates, numbers = [], []
    for col in _text_columns(df):
        values = df[col].dropna()
        if values.empty:
            continue
        as_number = pd.to_numeric(values.str.replace(",", "", regex=False), errors="coerce")
        if as_number.notna().mean() >= 0.95:
            df[col] = pd.to_numeric(df[col].str.replace(",", "", regex=False), errors="coerce")
            numbers.append(col)
        elif values.head(500).str.contains(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}").mean() >= 0.8:
            parsed = pd.to_datetime(df[col], errors="coerce", utc=True, format="mixed")
            if parsed.notna().sum() >= 0.8 * len(values):
                df[col] = parsed.dt.tz_localize(None)
                dates.append(col)
    _record(log, "Wrong data types",
            f"Stored as text: {', '.join(dates + numbers) or 'none'}",
            "Converted to real dates and numbers", len(dates + numbers))

    # Duplicates: identical rows, then repeated ids.
    before = len(df)
    df = df.drop_duplicates()
    if {"city", "date"}.issubset(df.columns):  # one city has one record per day
        df = df.drop_duplicates(["city", "date"])
    if "id" in df.columns:
        df = df.drop_duplicates("id")
    removed = before - len(df)
    _record(log, "Duplicates", f"{removed:,} repeated rows",
            "Removed repeats" if removed else "Checked, nothing to remove", removed)

    # Columns that never change cannot be filtered or plotted.
    constant = [c for c in df.columns if df[c].nunique(dropna=True) <= 1]
    if constant:
        df = df.drop(columns=constant)
        _record(log, "Constant columns", f"Only one value in: {', '.join(constant)}",
                "Dropped these columns", len(constant))
    return df.reset_index(drop=True)


def pm25_to_aqi(pm25: pd.Series) -> tuple[np.ndarray, pd.Categorical]:
    """Daily AQI and its class from the daily average PM2.5 (US EPA formula)."""
    value = np.floor(pm25.to_numpy(dtype=float) * 10 + 1e-6) / 10  # EPA drops extra digits
    names, low, high, aqi_low, aqi_high = (np.array(x) for x in zip(*AQI_SCALE))
    row = np.minimum(np.searchsorted(high, value), len(high) - 1)
    aqi = ((aqi_high[row] - aqi_low[row]) / (high[row] - low[row])
           * (value - low[row]) + aqi_low[row])
    aqi = np.minimum(np.round(aqi), 500).astype(int)
    return aqi, pd.Categorical(names[row], AIR_CLASSES, ordered=True)


def _impossible(df: pd.DataFrame) -> pd.Series:
    """Rows that break basic logic."""
    return ((df[POLLUTANTS] < 0).any(axis=1) | (df["pm2_5_ugm3"] > df["pm10_ugm3"])
            | (df["pm2_5_ugm3"] > df["pm2_5_max_ugm3"]) | (df["temp_min_c"] > df["temp_max_c"])
            | ~df["rel_humidity_mean_pct"].between(0, 100))


def clean_air_quality(df: pd.DataFrame, log: list[dict]) -> pd.DataFrame:
    """Cleaning and new columns specific to the Pakistan air quality file."""
    # Days when the source was down: weather is present but all pollution is missing.
    empty = df[POLLUTANTS].isna().all(axis=1)
    days = df.loc[empty, "date"]
    period = f" ({days.min():%d %b %Y} to {days.max():%d %b %Y})" if len(days) else ""
    df = df[~empty].copy()
    _record(log, "Days without any pollution data",
            f"{int(empty.sum())} rows{period}: the source was down in every city",
            "Removed: without pollution values they say nothing about air quality", empty.sum())

    bad = _impossible(df)
    df = df[~bad].copy()
    _record(log, "Impossible values",
            f"{int(bad.sum())} rows, e.g. PM2.5 above PM10, or lowest above highest temperature",
            "Removed" if bad.any() else "Checked, nothing to remove", bad.sum())

    height = "boundary_layer_height_mean_m"
    gap = df[height].isna()
    _record(log, "Missing mixing height",
            f"{int(gap.sum()):,} empty cells, "
            f"{df.loc[gap, 'date'].min():%b %Y} to {df.loc[gap, 'date'].max():%b %Y}",
            "Left empty: guessing six months would invent a pattern. "
            "Only the charts using this column skip these rows", gap.sum())

    # Two cities that are really one reading.
    wide = df.pivot(index="date", columns="city", values="pm2_5_ugm3")
    same = int((wide["Islamabad"] == wide["Rawalpindi"]).sum())
    _record(log, "Hidden copy",
            f"Islamabad and Rawalpindi have the same PM2.5 on {same:,} of {len(wide):,} days, "
            "because both fall in one square of the source model",
            "Kept both, since their weather differs, and noted it on the dashboard", same)

    _record(log, "Source changed midway",
            "Islamabad and Rawalpindi carbon monoxide is equal until 25 Oct 2024, then differs",
            "Kept in the table but left out of the charts", df["co_ugm3"].notna().sum())

    # Codes to names, so that people can read and filter them.
    df["month"] = pd.Categorical([MONTHS[m - 1] for m in df["date"].dt.month],
                                 MONTHS, ordered=True)
    df["weekday"] = pd.Categorical([WEEKDAYS[d] for d in df["date"].dt.day_of_week],
                                   WEEKDAYS, ordered=True)
    season = (df["date"].dt.month % 12) // 3  # Dec, Jan, Feb -> 0 and so on
    df["season"] = pd.Categorical([SEASONS[s] for s in season], SEASONS, ordered=True)
    df = df.drop(columns=["day_of_week", "day_of_year"])
    _record(log, "Codes instead of names", "Month and weekday stored as numbers",
            "Changed to names and added the season", len(df))

    aqi, air = pm25_to_aqi(df["pm2_5_ugm3"])
    df.insert(3, "aqi", aqi)
    df.insert(4, "air_quality", air)
    df["health"] = pd.Categorical(np.where(aqi > 150, HEALTH[1], HEALTH[0]), HEALTH, ordered=True)
    _record(log, "No AQI in the file", "Only raw PM2.5, which most people cannot judge",
            "Calculated the daily AQI with the US EPA formula (May 2024)", len(df))
    return df.sort_values(["date", "city"]).reset_index(drop=True)


# --------------------------------------------------------------------------
# Finding out what kind of columns a table has
# --------------------------------------------------------------------------
def date_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if is_datetime64_any_dtype(df[c])]


def numeric_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if is_numeric_dtype(df[c]) and df[c].nunique() > 5
            and not re.fullmatch(r"(.*[_ ])?id|index", c, flags=re.I)]


def category_columns(df: pd.DataFrame) -> list[str]:
    """Text or category columns with few enough values to group by."""
    return [c for c in df.columns
            if not is_numeric_dtype(df[c]) and not is_datetime64_any_dtype(df[c])
            and 2 <= df[c].nunique() <= 40]


def category_values(df: pd.DataFrame, col: str) -> list[str]:
    """Values of a category: natural order if there is one, else alphabetical."""
    if isinstance(df[col].dtype, pd.CategoricalDtype):
        present = set(df[col].dropna())
        return [v for v in df[col].cat.categories if v in present]
    return sorted(df[col].dropna().unique())


# --------------------------------------------------------------------------
# Filtering
# --------------------------------------------------------------------------
@dataclass
class FilterChoices:
    """Everything the viewer has picked."""

    date_col: str | None = None
    date_from: object = None
    date_to: object = None
    categories: dict[str, list[str]] = field(default_factory=dict)
    ranges: dict[str, tuple[float, float]] = field(default_factory=dict)
    search: str = ""


def _search_text(df: pd.DataFrame) -> pd.Series:
    """All the words of each row, with dates written out, e.g. 'november 2024'."""
    text = pd.Series("", index=df.index)
    for col in df.columns:
        if is_datetime64_any_dtype(df[col]):
            text = text + " " + df[col].dt.strftime("%B %Y").fillna("")
        elif not is_numeric_dtype(df[col]):
            # Notes in brackets are left out: 'Autumn (Sep-Nov)' is not about November.
            words = df[col].astype("string").fillna("").str.replace(r"\(.*?\)", "", regex=True)
            text = text + " " + words
    return text.str.lower()


def apply_filters(df: pd.DataFrame, choices: FilterChoices) -> pd.DataFrame:
    """Return only the rows that pass every filter."""
    keep = pd.Series(True, index=df.index)
    if choices.date_col and choices.date_from is not None:
        start = pd.Timestamp(choices.date_from)
        end = pd.Timestamp(choices.date_to) + pd.Timedelta(days=1)  # include the last day
        keep &= (df[choices.date_col] >= start) & (df[choices.date_col] < end)
    for col, values in choices.categories.items():
        if values:
            keep &= df[col].isin(values)
    for col, (low, high) in choices.ranges.items():
        keep &= df[col].between(low, high)
    words = choices.search.lower().replace(",", " ").split()
    if words:
        text = _search_text(df)
        for word in words:  # every word must match the start of a word in the row
            keep &= text.str.contains(r"\b" + re.escape(word), regex=True)
    return df[keep.fillna(False).astype(bool)]
