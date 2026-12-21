# ⛽ GasFinder – Cheapest Gas Station Finder

Find the cheapest gas station in any Korean district using the Korea National Oil Corporation's **Opinet** open API.

## Features
- Gets gas station data from the public Opinet API
- Lists gas stations for a province / district, with a neighborhood (dong) filter
- Shows details for each station: address, phone, facilities and prices for every fuel type
- Sorts by price, name or brand
- Saves data in a local **SQLite** database, so it is still there after a refresh or restart
- Shows every station on an interactive map
- Analysis: cheapest, average, most expensive, brand comparison and savings on a 50L fill-up
- Modern GUI built with CustomTkinter, with dark and light modes

## Project structure
| File | Role |
|------|------|
| `config.py` | API key, file paths, codes (fuel, brand, province) and GUI settings |
| `collector.py` | Collects data from the Opinet API (areas, cheapest stations, search, details, averages) |
| `processor.py` | Converts KATEC coordinates to GPS, saves to SQLite, and handles sorting, filtering and analysis |
| `app.py` | GUI (CustomTkinter + TkinterMapView) and the main execution flow |

## Run from source
```bash
pip install -r requirements.txt
python app.py
```

## Build the .exe (Windows)
Double-click `build.bat`. The file is created at `dist\GasFinder.exe`.

GitHub Actions also builds the exe automatically when you push a tag such as `v1.0.0`, and attaches it to a GitHub Release.

## Data location
The database is saved at `%APPDATA%\GasFinder\gas_stations.db`.

## Notes
- The Opinet API does not provide operating hours, so the app tells the user to call the station.
- Data source: Opinet, Korea National Oil Corporation (KNOC).
