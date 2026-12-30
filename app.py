"""FlexHours web app. Run it with:  streamlit run app.py"""
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from collect import update
from compare import compare, products, read_prices, verdict
from optimiser import clock, load, prepare

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e7e7e7"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
EXPLAIN = {
    "Switch": "It already uses enough of its power at cheap times, so it saves without changing anything.",
    "Switch only if you move jobs": "Changing prices pay off only if the movable jobs run at cheaper times.",
    "Stay on the fixed price": "It uses too much power at expensive times, even after moving what can be moved.",
    "No real difference": "The two prices cost about the same for this business.",
}

st.set_page_config(page_title="FlexHours", page_icon="⚡", layout="wide")


@st.cache_data(ttl="12h", show_spinner="Checking for new prices…")
def refresh():
    """Collect new prices twice a day. If that fails, the stored prices still work."""
    try:
        update()
        return True
    except Exception:
        return False


def style(chart, height):
    return (chart.properties(height=height).configure_view(stroke=None)
            .configure_axis(labelColor=MUTED, titleColor=MUTED, gridColor=GRID, domainColor="#c2c2c2",
                            labelFontSize=12, titleFontSize=12, titleFontWeight="normal")
            .configure_legend(labelColor=INK, labelFontSize=13, title=None, orient="top"))


def two_lines(times, first, second, names, axis_title, fmt):
    """Two step lines over one day, with a shared tooltip."""
    wide = pd.DataFrame({"time": times, names[0]: first, names[1]: second})
    long = wide.melt("time", var_name="series", value_name="value")
    x = alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M", tickCount=8, grid=False))
    lines = alt.Chart(long).mark_line(interpolate="step-after", strokeWidth=2).encode(
        x=x, y=alt.Y("value:Q", title=axis_title, scale=alt.Scale(zero=True)),
        color=alt.Color("series:N", scale=alt.Scale(domain=names, range=[ORANGE, BLUE]), sort=names))
    near = alt.selection_point(nearest=True, on="pointerover", fields=["time"], empty=False)
    hover = alt.Chart(wide).mark_rule(color=MUTED).encode(
        x=x, opacity=alt.condition(near, alt.value(0.5), alt.value(0)),
        tooltip=[alt.Tooltip("time:T", format="%H:%M", title="Time")]
        + [alt.Tooltip(f"{n}:Q", format=fmt) for n in names]).add_params(near)
    return style(lines + hover, 230)


online = refresh()
examples = json.loads(Path(__file__).with_name("businesses.json").read_text())

st.title("FlexHours")
st.write("Should a small business switch to electricity prices that change every 15 minutes?")

with st.sidebar:
    name = st.selectbox("Business", list(examples))
    available = products()
    product = available[0]
    if len(available) > 1:
        product = st.selectbox("Price area", available,
                               format_func=lambda p: p.replace("dynamisch-400d-cluster-", "2027, area ").replace("dynamisch-400d", "2026"),
                               help="From 2027 EKZ uses four price areas. It shows each customer's area in myEKZ.")
    business = examples[name]
    open_days = st.pills("Open days", range(7), selection_mode="multi", default=business["open_days"],
                         format_func=WEEKDAYS.__getitem__, key=f"days-{name}")
    always_on = st.number_input("Always on, such as fridges (kW)", 0.0, 50.0, business["always_on_kw"], 0.1, key=f"base-{name}")
    if not online:
        st.info("Couldn't check for new prices, so this uses the stored ones.")

days = read_prices(product)
if not days:
    st.warning("There are no complete days of prices for this area yet.")
    st.stop()

result = st.container()
st.subheader("Jobs and machines")
st.caption(business["note"] + " Edit any cell to use real figures. Jobs on the same machine can't overlap.")
jobs = st.data_editor(
    pd.DataFrame(business["jobs"]), num_rows="dynamic", hide_index=True, width="stretch", key=f"jobs-{name}",
    column_config={"name": "Job", "machine": "Machine", "kw": st.column_config.NumberColumn("Power (kW)", min_value=0.0),
                   "hours": st.column_config.NumberColumn("Hours", min_value=0.25, step=0.25),
                   "usual_start": "Usual start", "earliest_start": "Earliest start", "latest_finish": "Latest finish"})

with result:
    if jobs.isna().any(axis=None):
        st.info("Fill in every cell of the new job to see the result.")
        st.stop()
    business = dict(always_on_kw=always_on, open_days=open_days, jobs=jobs.to_dict("records"))
    try:
        prepared = prepare(business["jobs"])
        table = compare(business, days)
    except (ValueError, RuntimeError) as problem:
        st.error(f"Please check the jobs table. {problem}.")
        st.stop()
    total = table[["kwh", "stay", "switch", "shift"]].sum()
    if total["kwh"] == 0:
        st.info("Add at least one job or some always-on power to see a result.")
        st.stop()

    answer = verdict(table)
    st.header(answer)
    st.write(EXPLAIN[answer])
    against = lambda value: f"{(value / total['stay'] - 1) * 100:+.1f}% vs. staying"
    row = st.container(horizontal=True, gap="large")  # wraps onto a new line on small screens
    row.metric("Stay on the fixed price", f"CHF {total['stay']:,.0f}", width="content")
    row.metric("Switch, change nothing", f"CHF {total['switch']:,.0f}", against(total["switch"]), delta_color="inverse", width="content")
    row.metric("Switch and move jobs", f"CHF {total['shift']:,.0f}", against(total["shift"]), delta_color="inverse", width="content")
    first, last = min(days), max(days)
    st.caption(f"Total for {len(days)} days, {first.day} {first:%B %Y} to {last.day} {last:%B %Y}, before VAT. "
               "Fees that are the same either way are left out. This is not a yearly forecast.")

    st.subheader("One day in detail")
    open_dates = [d for d in table.index if table.at[d, "open"]] or list(table.index)
    day = st.selectbox("Day", open_dates[::-1], format_func=lambda d: f"{d:%A} {d.day} {d:%B %Y}")
    price, fixed = days[day]
    times = pd.date_range("2026-01-01", periods=97, freq="15min")
    close = lambda values: [*values, values[-1]]  # draws the last quarter-hour up to midnight
    starts = table.at[day, "starts"]
    active = prepared if starts else []
    before, after = load(active, [j["usual"] for j in active], always_on), load(active, starts, always_on)
    left, right = st.columns(2)
    with left:
        st.markdown("**Price** (Rp. per kWh)")
        st.altair_chart(two_lines(times, close(price * 100), [fixed * 100] * 97, ["Changing", "Fixed"], None, ".1f"), theme=None)
    with right:
        st.markdown("**Power used** (kW)")
        st.altair_chart(two_lines(times, close(before), close(after), ["Usual times", "Cheapest times"], None, ".1f"), theme=None)
    moved = [f"**{j['name']}** from {clock(j['usual'])} to {clock(s)}" for j, s in zip(active, starts) if s != j["usual"]]
    st.write("Move " + ", ".join(moved) + "." if moved else "No job needs to move on this day.")

    st.subheader("Is it better every day?")
    st.markdown("**CHF saved per day by switching and moving jobs**")
    daily = table.reset_index().assign(saving=lambda t: t["stay"] - t["shift"])
    daily["Result"] = daily["saving"].map(lambda v: "Switching is cheaper" if v >= 0 else "Fixed price is cheaper")
    bars = alt.Chart(daily).mark_bar(size=9, cornerRadiusEnd=3).encode(
        x=alt.X("day:T", title=None, axis=alt.Axis(format="%-d %b", grid=False)),
        y=alt.Y("saving:Q", title=None),
        color=alt.Color("Result:N", scale=alt.Scale(domain=["Switching is cheaper", "Fixed price is cheaper"], range=[BLUE, ORANGE])),
        tooltip=[alt.Tooltip("day:T", format="%a %-d %b %Y", title="Day"), alt.Tooltip("saving:Q", format="+.2f", title="CHF saved"),
                 alt.Tooltip("stay:Q", format=".2f", title="Fixed (CHF)"), alt.Tooltip("shift:Q", format=".2f", title="Switched (CHF)")])
    st.altair_chart(style(bars, 240), theme=None)
    with st.expander("See the numbers for every day"):
        st.dataframe(table[["kwh", "stay", "switch", "shift"]].round(2).rename(columns={
            "kwh": "kWh", "stay": "Stay (CHF)", "switch": "Switch (CHF)", "shift": "Switch and move (CHF)"}))

st.caption("Prices: EKZ, collected by [Strompreise Schweiz](https://github.com/Strompreise-Schweiz/ekz) (CC BY 4.0). "
           "For customers using up to 100,000 kWh a year. A student project, not advice from EKZ.")
