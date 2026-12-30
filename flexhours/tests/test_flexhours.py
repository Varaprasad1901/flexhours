import io
import itertools
import json
import sqlite3
import sys
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from collect import store
from compare import compare, products, read_prices, verdict
from optimiser import cheapest_starts, prepare, slot


def job(name="A", machine="M", kw=4, hours=1, usual="10:00", first="00:00", last="24:00"):
    return dict(name=name, machine=machine, kw=kw, hours=hours, usual_start=usual, earliest_start=first, latest_finish=last)


def cost(price, jobs, starts):
    return sum(j["kw"] * price[s:s + j["length"]].sum() / 4 for j, s in zip(jobs, starts))


def test_moves_to_the_cheap_hour():
    price = np.full(96, 0.30)
    price[slot("03:00"):slot("04:00")] = 0.10
    assert cheapest_starts(price, prepare([job()])) == [slot("03:00")]


def test_same_price_all_day_means_nothing_moves():
    assert cheapest_starts(np.full(96, 0.2), prepare([job()])) == [slot("10:00")]


def test_optimiser_matches_trying_every_combination():
    random = np.random.default_rng(1)
    for _ in range(15):
        price = random.uniform(0.1, 0.4, 96)
        jobs = prepare([job("A", hours=1, usual="08:00", first="06:00", last="11:00"),
                        job("B", kw=9, hours=1.5, usual="09:00", first="06:00", last="11:00"),
                        job("C", machine="N", kw=2, hours=0.5, usual="07:00", first="06:00", last="08:00")])
        options = [range(j["first"], j["last"] - j["length"] + 1) for j in jobs]
        allowed = [s for s in itertools.product(*options)
                   if s[0] + jobs[0]["length"] <= s[1] or s[1] + jobs[1]["length"] <= s[0]]
        best = min(cost(price, jobs, s) for s in allowed)
        assert cost(price, jobs, cheapest_starts(price, jobs)) == pytest.approx(best, abs=1e-4)


@pytest.mark.parametrize("bad", [
    [job(usual="10:10")], [job(hours=0.4)], [job(kw=-1)], [job(usual="05:00", first="06:00")],
    [job("A"), job("B", usual="10:30")]])
def test_impossible_jobs_are_refused(bad):
    with pytest.raises(ValueError):
        prepare(bad)


def test_cost_by_hand():
    price = np.full(96, 0.20)
    business = dict(always_on_kw=1, open_days=[0], jobs=[job(kw=4, hours=2)])
    table = compare(business, {date(2026, 11, 9): (price, 0.25), date(2026, 11, 10): (price, 0.25)})
    assert table["kwh"].tolist() == [32, 24]  # Monday 24 + 8, Tuesday closed
    assert table["stay"].tolist() == pytest.approx([8, 6])
    assert table["switch"].tolist() == pytest.approx([6.4, 4.8])
    assert verdict(table) == "Switch"


def archive(year, grid_ids):
    """A tiny copy of the archive, in the layout it uses for one price per area."""
    def day(kind, value):
        return {"prices": [{"start_timestamp": f"{year}-01-04T{h:02d}:{m:02d}:00+01:00",
                            kind: [{"unit": "CHF_m", "value": 3}, {"unit": "CHF_kWh", "value": value}]}
                           for h in range(24) for m in (0, 15, 30, 45)]}
    fixed = lambda i, p: {"id": i, "tariffName": i, "prices": {"energy": [{"months": [], "price": p}]}}
    document = {"tariffs": [fixed("e", 0.13), fixed("g", 0.10)],
                "products": [{"id": "standard", "electricity": "e", "grid": "g"}]
                + [{"id": f"dynamisch-{g}", "electricity": "ed", "grid": g} for g in grid_ids]}
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as z:
        base = f"ekz-main/data/tariffs/{year}"
        z.writestr(f"{base}.json", json.dumps(document))
        z.writestr(f"{base}/ed/{year}-01-04.json", json.dumps(day("electricity", 0.12)))
        for n, g in enumerate(grid_ids):
            z.writestr(f"{base}/{g}/{year}-01-04.json", json.dumps(day("grid", 0.05 + n / 100)))
    return zipfile.ZipFile(memory)


def test_2027_prices_by_area(tmp_path):
    path = tmp_path / "test.db"
    db = sqlite3.connect(path)
    store(archive(2027, ["c1", "c2"]), db)
    store(archive(2027, ["c1", "c2"]), db)  # collecting twice must not duplicate anything
    db.close()
    assert products(path) == ["dynamisch-c1", "dynamisch-c2"]
    price, fixed = read_prices("dynamisch-c2", path)[date(2027, 1, 4)]
    assert len(price) == 96 and price[0] == pytest.approx(0.18) and fixed == pytest.approx(0.23)


def test_examples_are_valid():
    for business in json.loads((ROOT / "businesses.json").read_text()).values():
        prepare(business["jobs"])
