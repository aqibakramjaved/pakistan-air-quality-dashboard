# How clean is the air in Pakistan? Data Visualization Dashboard

An interactive dashboard about daily air quality and smog in 10 Pakistani cities, from August 2022 to 29 December 2026.

Student: Muhammad Aqib Javed

Course: Exploratory Data Analysis. Instructor: Ali Hassan Sherazi.

## How to install

You need Python 3.12 or newer (tested on 3.15). Open a terminal in this folder.

Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

macOS or Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## How to run

Windows:

```powershell
.venv\Scripts\python -m streamlit run app.py
```

macOS or Linux:

```bash
.venv/bin/python -m streamlit run app.py
```

The dashboard opens in your browser at http://localhost:8501. Press Ctrl+C in the terminal to stop it.

## Dataset

| | |
|---|---|
| Name | Pakistan Air Quality and Smog (PM2.5), by Junaid Aslam |
| Link | https://www.kaggle.com/datasets/junaidaslam00/pakistan-air-quality-pm25 |
| License | Creative Commons Attribution 4.0 (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/ |
| Downloaded | 30 December 2026 |
| File | `data/pak_air_quality.csv` (original name). 12,450 rows, 25 columns, ends on 31 December 2025 |
| 2026 update | `data/pak_air_quality_2026.csv`. 3,630 rows, same 25 columns, 1 January to 29 December 2026 |
| Total | 16,080 rows. One row is one city on one day |
| Cities | Faisalabad, Gujranwala, Hyderabad, Islamabad, Karachi, Lahore, Multan, Peshawar, Quetta, Rawalpindi |

**How 2026 was added.** The Kaggle file takes its numbers from [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). `update_data.py` asks the same source for the days after the file ends and builds the same columns in the same way. As a check, the method was also run on 15 November to 31 December 2025, which the Kaggle file covers: the pollution values of all 470 records matched. Temperature differed by at most 0.4 °C and humidity by at most 1 point.

**These are model estimates, not sensor readings.** The pollution values come from the Copernicus CAMS model, which uses satellite data. They show patterns well, but real smog peaks are often higher.

Credits: contains modified Copernicus Atmosphere Monitoring Service information 2022-2026 and Copernicus Climate Change Service (ERA5) information. Data obtained through [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0). City coordinates from GeoNames (CC BY 4.0). Neither the European Commission nor ECMWF is responsible for any use of this data. Changes made here are listed below.

## Data cleaning

| Problem in the raw file | What was done |
|---|---|
| Data in two files | Joined into one table |
| Dates stored as text | Converted to real dates |
| 40 rows with no pollution values (all cities, 13 to 16 December 2022, source was down) | Removed |
| 1,830 missing values of mixing height (January to 1 July 2024) | Left empty, because guessing six months would invent a pattern |
| Islamabad and Rawalpindi have identical pollution values | Kept both, since their weather differs, and noted on the dashboard |
| Carbon monoxide seems to change source on 26 October 2024 | Kept in the table, left out of the charts |
| Month and weekday stored as numbers | Changed to names, and season added |
| No AQI column | Calculated from PM2.5 with the US EPA scale of May 2024 |
| Duplicates and impossible values | Checked, none found |

After cleaning: 16,040 rows. The dashboard shows this log under "See how the data was cleaned".

## Main insights

1. **Clean days are rare.** Only about 1% of days are rated Good. About 25% are unhealthy for everyone (AQI above 150).
2. **Smog is a winter problem.** In January 57% of days are unhealthy, in April only 2%. In Lahore, 95% to 98% of days from November to January are unhealthy.
3. **Faisalabad is worse than Lahore.** Their average AQI is 159 and 152, and Faisalabad has 42 of the 65 hazardous days. Quetta is the cleanest city, with an average of 70.
4. **Calm air is dirty air.** The average AQI is 156 on calm days (wind up to 8 km/h) and 91 on windy days (above 20 km/h). This is a link, not proof of a cause.
5. **It is getting worse.** The share of unhealthy days rose every year: 21% in 2023, 22% in 2024, 25% in 2025 and 29% in 2026 (1 January to 29 December of each year). Weather or changes in the model may explain part of this.

## What is on the dashboard

- **Controls:** one bar with city, season, dates, AQI range, search, and a "Show all" button that clears everything. The bar stays in view while scrolling. Every control updates every chart.
- **Answer:** one sentence that sums up the current selection in plain words, then six KPI cards.
- **Charts:** pie, histogram, line, bar, scatter, box, heatmap, area, count and violin, plus a bubble map, funnel and pair plot. Each has a short explanation under it.

## Getting newer days

Run `update_data.py` with the same Python as above, for example `.venv\Scripts\python update_data.py`, then reload the page. It needs internet and fetches everything up to yesterday.

## Using another dataset

Replace the CSV files in `data/` and reload the page. Files with the same columns are joined. Files with different columns appear in a dataset menu. Dates, numbers and categories are detected automatically.

## Project structure

```
dashboard_project/
|-- data/pak_air_quality.csv        original dataset
|-- data/pak_air_quality_2026.csv   days of 2026 from the same source
|-- notebooks/analysis.ipynb   exploratory data analysis
|-- .streamlit/config.toml     colour theme
|-- app.py                     main dashboard
|-- charts.py                  chart functions
|-- filters.py                 cleaning and filter functions
|-- update_data.py             downloads newer days
|-- Dockerfile, vercel.json    settings for the online version
|-- requirements.txt           Python packages
|-- README.md                  this file
```
