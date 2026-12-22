# Robustesse d’une série fictive · Paper robustness

**Une seule clôture suffit-elle à effacer le gain net ? Le recul augmente-t-il sur la période de contrôle ?** Pour une illustration demandée, utiliser `python -B scripts/run.py robustesse --demo` depuis le dossier du skill. Pour des hypothèses anonymes, utiliser `robustesse --stdin --json`. Garder l’ordre fourni. Ne jamais demander un historique réel, un relevé ou un identifiant. Aucune prévision.

**Does the surplus survive removing one best close? Does drawdown worsen in the control segment?** English commands are `python -B scripts/run.py robustness --demo` and `python -B scripts/run.py robustness --stdin --json`. From the repository root replace `scripts/run.py` with `replay.py`. Omit `--json` for a short explanation. Only use the exercise on request.

## Deux entrées au choix · Choose one input

Send one anonymous UTF-8 JSON object on standard input, at most 8 KiB. Use 1–100 hypothetical cash closes in chronological order with no overlap or compounding. No files, raw prose, tickers, private data, duplicate or extra keys. No network, journal or export. On `INCOMPLETE` clarify the missing input or offer the fictional exercise.

**Barème EUR · EUR schedule.** Reuse the [series object](BRIEF.md#a-series-of-independent-paper-closes) unchanged. It takes `account` and `quote` both EUR, one dated `tariff` and `trades` with whole shares and prices in euros to cents. The example below adds a split fixed after two closes.

```json
{"account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE","split_after":2,"trades":[
  {"quantity":10,"unit_price":"50","exit":"50.20"},
  {"quantity":10,"unit_price":"50","exit":"51"},
  {"quantity":10,"unit_price":"50","exit":"49"},
  {"quantity":10,"unit_price":"50","exit":"50.40"}
]}
```

Gross = quantity × (exit − entry). Each row subtracts the online commission at each actual price, including fee steps. Zero exit means no recovery and no resale. [Saxo Belgium Bronze, Brussels](FEES.md) uses the greater of €2 and 8 bp per side, effective 2025-10-01, consultation recorded 2026-12-21. Eligibility and current terms remain unverified. Read `tariff.issues`. Taxes, spread, slippage, rounding and other charges are excluded.

Sur ces quatre clôtures, 6 € bruts − 16 € de courtage = −10 € nets. Les gains passent de 3 sur 4 à 1 sur 4. Retirer le meilleur net de 6 € laisse −16 €. Le recul maximal passe de 2 € à 14 € entre les deux segments.

**Coûts déclarés · Declared amounts.** Choose one `currency` for account and quote from EUR, USD, GBP, CHF or CAD. No FX, rate 1. Each `gross` is a signed amount before costs. Declare either the full round-trip `costs` or both `entry_costs` and `exit_costs`, including explicit zeros where applicable. These are hypothetical charges without a tariff. Include taxes and execution costs only once if known. Missing costs must be clarified, never assumed zero.

```json
{"currency":"USD","split_after":1,"extra_cost_per_close":"2.50","closes":[
  {"gross":12,"costs":2},
  {"gross":-3,"entry_costs":1,"exit_costs":1}
]}
```

These separate fictional USD inputs give 9 gross − 4 costs = 5 net. Removing the best close leaves −5. The specified extra cost of 2.50 on each of two closes brings the net to zero. Declared amounts and extra costs use currency units, up to six decimal places with a point, no exponent, maximum absolute value 1 billion. Only `gross` may be negative.

## Lecture · How to read the result

| Question | Calculation and limits |
|---|---|
| Le résultat dépend-il d’une opération ? | `net_without_best` subtracts **one** maximum net, even if `best_count` exceeds one. `depends_on_best` is true when a positive total becomes zero or negative. It is null without a surplus. |
| Le recul s’aggrave-t-il ? | Optional `split_after` is an integer from 1 to n−1, chosen **before** analysis. Each segment starts at zero. `drawdown_change` is control maximum drawdown minus initial maximum drawdown. No split means no comparison. The tool cannot verify chronology or prior choice. Unequal lengths and position sizes affect the comparison. |
| Quel surcoût annulerait le gain ? | For a positive total, `extra_cost_to_erase_per_close` = total net / n. Otherwise null. Optional `extra_cost_per_close` ≥ 0 adds that amount once per close. `stress` recomputes all measures and the same split, leaving base rows unchanged. Omission gives null. |
| How are losses counted? | Count strictly positive gross and net results before rounding. Zero net breaks a losing streak. `longest_loss_streak` counts consecutive losses. `largest_streak_loss` is the largest loss amount over a run, potentially a different run. Drawdown measures the largest drop from a previous cumulative net peak, including the initial zero, only at closes. Intratrade losses are unknown. |
| What does dispersion mean? | `mean_net` averages all n nets. `net_stddev` is the square root of the mean squared deviation from that mean, divisor n. `profit_factor` divides summed positive nets by the absolute sum of negative nets. No losses gives null. Use `exact_amounts` when a JSON number loses monetary precision. |

`small_sample` flags fewer than 30 closes per series or segment as a display reminder. No sample size confirms reliability. These totals give no forecast, signal, stop or gap loss, two-outcome success threshold or personal tax assessment. A matched passive comparison needs capital, horizon and dated terms. Use the [paper brief](BRIEF.md) for a separate, fully specified scenario.
