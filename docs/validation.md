# Reproducing the checks

This page records one run on 21 December 2026. Re-run the commands in a fresh output directory from the repository root. Figures refer to the specific inputs below.

## Correctness

```sh
python -B -m unittest discover -s tests -q
node --test tests/portable.test.mjs
```

Python 3.10+ and a recent Node.js with the built-in test runner suffice. Set `PYTHON` to the executable if Node cannot find `python3` or `python`. No live market connection or broker credentials are used by these tests. The browser calculation tests invoke the real Python entry point and compare counts, cash flows, bands and every price schedule. A cross-engine match cannot prove that a preset applies to a particular customer.

## One reproducible price history

Use these commands only where you have permission to fetch the [reference fixture](../.agents/skills/trade-replay/references/ORIGIN.md).

```sh
python replay.py reference --download --out comparison
python tools/evaluate.py --reference comparison/TSLA-60d5m.json.gz --out validation
```

The fixture hash and the 2,938 / 2,548 / 4,514 original outcome counts are checked by the reference command. The new blocked simulation uses a different horizon and assumptions as explained in [the reconciliation](../.agents/skills/trade-replay/references/ORIGIN.md). Through 15:55 it found 2,717 target touches, 2,391 stops and 4,892 time exits. Under the one-share illustration the target itself loses €0.4846.

The next-open historical rule at the same gross reward multiple found 33 trades over 59 earlier sessions. One was profitable net. Mean result per hypothetical trade was −€5.60. The diagnostic can score only **19** of those after its training requirement, from 25 August through 15 October. One of the 19 was positive.

| Model or baseline | Brier score, lower is better | Block model minus comparator, paired 95% resampling range |
|---|---:|---:|
| Same-clock blocks | 0.036355 | — |
| Smoothed past frequency | 0.052609 | −0.038989 to +0.000794 |
| Simple cost rule | 0.036550 | −0.017112 to +0.016526 |
| Entire historical tails | 0.035838 | −0.000716 to +0.002266 |

**There is no clear advantage here.** Intact tails did slightly better on this sample. Every paired range includes zero. A short, selected history with a rare event cannot validate profitability. 1,000 draws per forecast, 5,000 circular five-date resamples, fixed illustrative FX and fees, no portfolio compounding. The resampling range describes variability within this sample and cannot measure unseen market regimes. See [method](../.agents/skills/trade-replay/references/METHOD.md).

To examine other histories, pass `--cases path/to/cases.json` instead of `--reference`. Supply a JSON array with `symbol`, `chart` relative to the cases file, anchor `date` and the complete inner `profile` object per symbol. The first closed regular bar must exist on the anchor date. Only earlier dates are scored. Review `walk.json` for data failures, and `walk.csv` for out-of-sample observations.

## Two different coverage checks

| Test | Result | Interpretation |
|---|---|---|
| Four company reference tables observed on 21 December 2026 | 11,101 symbol keys, 80 reported countries, 11,082 usable snapshots | 15 unusable prices and four unusable capitalizations. Instrument types remain unverified. No intraday histories in this count. |
| Synthetic batch, 11,000 distinct symbols | 110,000,000 path outcomes, 11,000 results, zero skipped | 24 generated sessions and nine current bars per instrument. All scenarios were BLOCK on these artificial data. |

```sh
python replay.py universe --download --out directory
python tools/load_test.py load --instruments 11000 --days 24 --workers 4
```

The online directory changes. No third-party data files are included. The second command creates roughly 1.4 GB of test CSV. Use `--instruments 25` for a small check. On a Linux runner with four workers and Python 3.12.14 the measured batch took **168.9 seconds** excluding input generation. Time varies by hardware and load. Revisions should preserve the outcome count, not the elapsed time. Per-symbol seeding removes ordering and worker-count dependence.

These are coverage, arithmetic and throughput checks. A positive real-world return requires separate prospective evidence with executable prices, data licenses, realistic gaps and actual account costs.
