"""Compare three choices for one business:
stay on the fixed price, switch and change nothing, or switch and move jobs."""
import sqlite3
from datetime import date

import pandas as pd

from collect import DB
from optimiser import SLOTS, cheapest_starts, load, prepare

MATTERS = 0.02  # a difference under 2% is treated as no real difference


def read_prices(product, path=DB):
    """{date: (96 changing prices, fixed price)} in CHF per kWh, before VAT."""
    db = sqlite3.connect(path)
    try:
        rows = pd.read_sql("SELECT start, energy + grid AS price FROM changing_price WHERE product = ? ORDER BY start",
                           db, params=(product,))
        fixed = {(y, m): e + g for y, m, e, g in db.execute("SELECT * FROM fixed_price")}
    finally:
        db.close()
    days = {}
    for day, group in rows.groupby(rows["start"].str[:10]):
        day = date.fromisoformat(day)
        if len(group) == SLOTS:  # skips incomplete days and the two clock-change days
            days[day] = (group["price"].to_numpy(), fixed[day.year, day.month])
    return days


def products(path=DB):
    db = sqlite3.connect(path)
    try:
        return [p for p, in db.execute("SELECT DISTINCT product FROM changing_price ORDER BY product")]
    finally:
        db.close()


def compare(business, days):
    """One row per day with the kWh used, the three costs in CHF and the chosen start times."""
    all_jobs = prepare(business["jobs"])
    rows = []
    for day, (price, fixed) in days.items():
        jobs = all_jobs if day.weekday() in business["open_days"] else []
        usual = [j["usual"] for j in jobs]
        best = cheapest_starts(price, jobs)
        before, after = load(jobs, usual, business["always_on_kw"]), load(jobs, best, business["always_on_kw"])
        rows.append(dict(day=day, open=bool(jobs), kwh=before.sum() / 4, stay=before.sum() / 4 * fixed,
                         switch=(before * price).sum() / 4, shift=(after * price).sum() / 4, starts=best))
    return pd.DataFrame(rows).set_index("day")


def verdict(table):
    stay, switch, shift = table["stay"].sum(), table["switch"].sum(), table["shift"].sum()
    if switch < stay * (1 - MATTERS):
        return "Switch"
    if shift < stay * (1 - MATTERS):
        return "Switch only if you move jobs"
    if shift > stay * (1 + MATTERS):
        return "Stay on the fixed price"
    return "No real difference"
