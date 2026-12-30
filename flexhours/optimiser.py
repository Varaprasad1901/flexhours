"""Find the cheapest start time for each job in one day.

A day has 96 quarter-hours, because prices change every 15 minutes.
Each job may start only inside its allowed window, and two jobs that need the
same machine may not overlap. This is a mixed-integer linear program (MILP):
one yes/no variable for every possible start time of every job.
"""
import numpy as np
from scipy.optimize import LinearConstraint, milp
from scipy.sparse import csr_array

SLOTS = 96
STAY_PUT = 1e-6  # tiny cost per quarter-hour moved, so equal prices never cause a move


def slot(clock):
    """'06:30' -> 26"""
    hours, minutes = (int(x) for x in str(clock).split(":")[:2])
    if minutes % 15 or not 0 <= hours * 60 + minutes <= 1440:
        raise ValueError(f"{clock} is not a quarter-hour between 00:00 and 24:00")
    return hours * 4 + minutes // 15


def clock(s):
    return f"{s // 4:02d}:{s % 4 * 15:02d}"


def prepare(jobs):
    """Check the jobs and turn clock times into slot numbers."""
    ready = []
    for job in jobs:
        length = round(job["hours"] * 4)
        usual, first, last = slot(job["usual_start"]), slot(job["earliest_start"]), slot(job["latest_finish"])
        if length < 1 or abs(length - job["hours"] * 4) > 1e-9:
            raise ValueError(f"{job['name']}: hours must be a multiple of 0.25")
        if job["kw"] < 0:
            raise ValueError(f"{job['name']}: kW cannot be negative")
        if not first <= usual <= last - length:
            raise ValueError(f"{job['name']}: the usual time does not fit between its earliest start and latest finish")
        ready.append(dict(name=job["name"], machine=job["machine"] or job["name"], kw=job["kw"],
                          length=length, usual=usual, first=first, last=last))
    for i, a in enumerate(ready):
        for b in ready[i + 1:]:
            if a["machine"] == b["machine"] and a["usual"] < b["usual"] + b["length"] and b["usual"] < a["usual"] + a["length"]:
                raise ValueError(f"{a['name']} and {b['name']} use the same machine at the same time")
    return ready


def load(jobs, starts, always_on_kw):
    """Power use in kW for each quarter-hour."""
    power = np.full(SLOTS, float(always_on_kw))
    for job, s in zip(jobs, starts):
        power[s:s + job["length"]] += job["kw"]
    return power


def cheapest_starts(price, jobs):
    if not jobs:
        return []
    choices = [(j, s) for j, job in enumerate(jobs) for s in range(job["first"], job["last"] - job["length"] + 1)]
    cost = [jobs[j]["kw"] * 0.25 * price[s:s + jobs[j]["length"]].sum() + STAY_PUT * abs(s - jobs[j]["usual"])
            for j, s in choices]

    rows, columns = [], []
    for column, (j, _) in enumerate(choices):  # rule 1: every job runs exactly once
        rows.append(j)
        columns.append(column)
    n_jobs, row = len(jobs), len(jobs)
    machines = [job["machine"] for job in jobs]
    for machine in {m for m in machines if machines.count(m) > 1}:  # rule 2: one job per machine at a time
        for t in range(SLOTS):
            for column, (j, s) in enumerate(choices):
                if machines[j] == machine and s <= t < s + jobs[j]["length"]:
                    rows.append(row)
                    columns.append(column)
            row += 1
    matrix = csr_array((np.ones(len(rows)), (rows, columns)), shape=(row, len(choices)))
    lower = np.r_[np.ones(n_jobs), np.zeros(row - n_jobs)]

    result = milp(cost, constraints=LinearConstraint(matrix, lower, np.ones(row)),
                  integrality=np.ones(len(choices)), bounds=(0, 1), options={"mip_rel_gap": 0})
    if not result.success:
        raise RuntimeError(result.message)
    starts = [0] * n_jobs
    for (j, s), chosen in zip(choices, result.x):
        if chosen > 0.5:
            starts[j] = s
    return starts
