"""Download recent days that the Kaggle file does not have.

The Kaggle file ends on 31 December 2025. This script asks its original source,
Open-Meteo, for the days after that, and builds the same columns in the same way:
hourly values become daily averages, and a day needs at least 20 of its 24 hours.

Run it with:  python update_data.py
It writes data/pak_air_quality_2026.csv. The dashboard joins both files by itself.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
ORIGINAL = DATA_DIR / "pak_air_quality.csv"
OUTPUT = DATA_DIR / "pak_air_quality_2026.csv"

AIR_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"

# Name at the source -> name in the dataset
AIR = {
    "pm2_5": "pm2_5_ugm3", "pm10": "pm10_ugm3", "nitrogen_dioxide": "no2_ugm3",
    "ozone": "o3_ugm3", "sulphur_dioxide": "so2_ugm3", "carbon_monoxide": "co_ugm3",
    "dust": "dust_ugm3", "aerosol_optical_depth": "aod_550nm",
}
WEATHER = {
    "temperature_2m_max": "temp_max_c", "temperature_2m_min": "temp_min_c",
    "precipitation_sum": "precip_mm", "wind_speed_10m_max": "wind_speed_max_kmh",
    "relative_humidity_2m_mean": "rel_humidity_mean_pct",
    "wind_direction_10m_dominant": "wind_direction_dominant_deg",
}
HEIGHT = "boundary_layer_height_mean_m"


def fetch(url: str, **parameters) -> dict:
    """One request, repeated a few times if the connection fails."""
    query = urllib.parse.urlencode({**parameters, "timezone": "Asia/Karachi"}, safe=",/")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(f"{url}?{query}", timeout=60) as reply:
                return json.load(reply)
        except OSError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def daily(hourly: pd.DataFrame, how: str = "mean") -> pd.DataFrame:
    """Hourly to daily. Days with fewer than 20 hours stay empty."""
    days = hourly.groupby(hourly.index.normalize())
    return getattr(days, how)().where(days.count() >= 20)


def download_city(place: pd.Series, start: str, end: str) -> pd.DataFrame:
    where = {"latitude": place["latitude_deg"], "longitude": place["longitude_deg"],
             "start_date": start, "end_date": end}
    air = pd.DataFrame(fetch(AIR_URL, **where, hourly=",".join(AIR),
                             domains="cams_global")["hourly"])
    air = air.set_index(pd.to_datetime(air.pop("time"))).astype(float).rename(columns=AIR)
    reply = fetch(WEATHER_URL, **where, daily=",".join(WEATHER), hourly="boundary_layer_height")
    weather = pd.DataFrame(reply["daily"])
    weather = weather.set_index(pd.to_datetime(weather.pop("time"))).rename(columns=WEATHER)
    height = pd.DataFrame(reply["hourly"])
    height = height.set_index(pd.to_datetime(height.pop("time"))).astype(float)

    table = daily(air).round(2)
    table["aod_550nm"] = daily(air)["aod_550nm"].round(4)
    table["pm2_5_max_ugm3"] = daily(air, "max")["pm2_5_ugm3"].round(2)
    table = table.join(weather)
    table[HEIGHT] = daily(height)["boundary_layer_height"].round(2)
    for column in ("city", "province", "latitude_deg", "longitude_deg"):
        table[column] = place[column]
    table["year"], table["month"] = table.index.year, table.index.month
    table["day_of_year"], table["day_of_week"] = table.index.day_of_year, table.index.day_of_week
    table.insert(0, "date", table.index.strftime("%Y-%m-%d"))
    return table


def download(start: str, end: str) -> pd.DataFrame:
    """All cities of the original file, in the original column order."""
    original = pd.read_csv(ORIGINAL)
    cities = original.drop_duplicates("city")
    parts = [download_city(place, start, end) for _, place in cities.iterrows()]
    return pd.concat(parts, ignore_index=True)[list(original.columns)]


def main() -> None:
    first = pd.read_csv(ORIGINAL, usecols=["date"])["date"].max()
    start = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
    end = (date.today() - timedelta(days=1)).isoformat()  # today is not over yet
    table = download(start, end)
    # The newest days can arrive late at the source, so incomplete ones are left out.
    needed = ["pm2_5_ugm3", "temp_max_c", "rel_humidity_mean_pct"]
    complete = table.dropna(subset=needed).groupby("date").size()
    last = complete[complete == table["city"].nunique()].index.max()
    table = table[table["date"] <= last]
    table.to_csv(OUTPUT, index=False)
    print(f"Saved {len(table):,} rows, {table['date'].min()} to {table['date'].max()}")


if __name__ == "__main__":
    sys.exit(main())
