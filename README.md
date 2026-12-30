# FlexHours

**Should a small Swiss business switch to electricity prices that change every 15 minutes?**

**[Try the app in your browser](https://flexhours.streamlit.app)**

FlexHours compares a fixed price with changing prices for a bakery, a restaurant and a launderette. It uses real prices from EKZ (Canton of Zurich) and finds the cheapest time to run each job.

## First result

8 November to 30 December 2026 (53 days), before VAT:

| Example business | Stay on fixed price | Switch, change nothing | Switch and move jobs | Answer |
|---|---|---|---|---|
| Bakery | CHF 1,369 | CHF 1,298 (-5.2%) | CHF 1,269 (-7.3%) | Switch |
| Restaurant | CHF 1,414 | CHF 1,518 (+7.3%) | CHF 1,484 (+5.0%) | Stay |
| Launderette | CHF 1,096 | CHF 1,224 (+11.7%) | CHF 1,168 (+6.6%) | Stay |

The bakery gains because it bakes at night. The other two use a lot of power in the evening, when prices are highest.

## Run it

You need Python 3.10 or newer. In a terminal, inside this folder:

```
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On a Mac, type `python3` instead of `python`. The app opens in your browser. To run the tests: `python -m pytest`.

## How it works

| File | Job |
|---|---|
| `collect.py` | Downloads the prices and stores them in a SQLite database |
| `optimiser.py` | Finds the cheapest start times with mixed-integer linear programming |
| `compare.py` | Calculates the cost of the three choices and gives the answer |
| `app.py` | The web app |
| `businesses.json` | The example businesses |
| `tests/` | Automatic checks, including one that compares the optimiser with trying every combination |

## Limits

- **The businesses are assumed examples.** Their yearly use fits published ranges for bakeries and restaurants ([Verivox](https://www.verivox.de/strom/gewerbestrom/), Germany). Machine sizes and times are estimates. The launderette has no published reference.
- **Only 53 winter days.** The fixed price is lower from April to September, so this says nothing about a full year.
- **Only EKZ, 2026 prices.** From 2027 EKZ uses four price areas. The app is ready to read them once they are in the archive.
- Public holidays are treated as normal days.
- Moving a job may cost staff time. That is not included yet.

## Sources

- Prices: EKZ, collected by [Strompreise Schweiz](https://github.com/Strompreise-Schweiz/ekz), CC BY 4.0
- The code and the first example businesses were made with the help of an AI assistant (Claude).
