"""Collect electricity prices and store them in a small SQLite database.

Source: the Strompreise Schweiz archive of EKZ tariffs (CC BY 4.0)
https://github.com/Strompreise-Schweiz/ekz

Run it with:  python collect.py
"""
import io
import json
import sqlite3
import urllib.request
import zipfile
from pathlib import Path

ARCHIVE = "https://codeload.github.com/Strompreise-Schweiz/ekz/zip/refs/heads/main"
DB = Path(__file__).with_name("prices.db")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS changing_price (
    product TEXT, start TEXT, energy REAL, grid REAL, PRIMARY KEY (product, start));
CREATE TABLE IF NOT EXISTS fixed_price (
    year INTEGER, month INTEGER, energy REAL, grid REAL, PRIMARY KEY (year, month));
"""


def day_prices(document, kind):
    """{start time: CHF per kWh} for one day file. Monthly fees are left out."""
    return {
        p["start_timestamp"]: sum(x["value"] for x in p[kind] if x["unit"] == "CHF_kWh")
        for p in document["prices"]
    }


def fixed_by_month(tariff):
    """{month number: CHF per kWh} for a tariff with one price per month."""
    prices = {}
    for entry in tariff["prices"]["energy"]:
        for name in entry["months"] or MONTHS:  # an empty list means the whole year
            month = MONTHS.index(name) + 1
            if month in prices:
                raise ValueError(f"{tariff['tariffName']} has several prices in {name}")
            prices[month] = entry["price"]
    return prices


def store(archive, db):
    """Read every year in the archive (an open ZipFile) into the database."""
    names = set(archive.namelist())
    root = next(n.split("data/tariffs/")[0] for n in names if "data/tariffs/" in n) + "data/tariffs/"
    read = lambda name: json.loads(archive.read(name))
    db.executescript(SCHEMA)

    years = [n for n in names if n.startswith(root) and n[len(root):-5].isdigit()]
    for year_file in sorted(years):
        year = int(year_file[len(root):-5])
        document = read(year_file)
        tariffs = {t["id"]: t for t in document["tariffs"]}
        for product in document["products"]:
            energy_id, grid_id = product["electricity"], product["grid"]
            if product["id"] == "standard":
                energy, grid = fixed_by_month(tariffs[energy_id]), fixed_by_month(tariffs[grid_id])
                db.executemany("INSERT OR REPLACE INTO fixed_price VALUES (?,?,?,?)",
                               [(year, m, energy[m], grid[m]) for m in range(1, 13)])
            elif product["id"].startswith("dynamisch"):
                folder = f"{root}{year}/{energy_id}/"
                for energy_file in sorted(n for n in names if n.startswith(folder) and n.endswith(".json")):
                    grid_file = f"{root}{year}/{grid_id}/{energy_file.rsplit('/', 1)[1]}"
                    if grid_file not in names:
                        continue  # the second half of the price is not published yet
                    energy = day_prices(read(energy_file), "electricity")
                    grid = day_prices(read(grid_file), "grid")
                    db.executemany("INSERT OR REPLACE INTO changing_price VALUES (?,?,?,?)",
                                   [(product["id"], t, energy[t], grid[t]) for t in energy if t in grid])
    db.commit()


def update(path=DB):
    with urllib.request.urlopen(ARCHIVE, timeout=60) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    db = sqlite3.connect(path)
    try:
        store(archive, db)
        return db.execute("SELECT COUNT(DISTINCT substr(start,1,10)), MIN(substr(start,1,10)), "
                          "MAX(substr(start,1,10)) FROM changing_price").fetchone()
    finally:
        db.close()


if __name__ == "__main__":
    print("Stored {} days of prices, from {} to {}.".format(*update()))
