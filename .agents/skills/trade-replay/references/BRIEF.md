# Paper brief · bilan de scénarios

Use when the question goes beyond the flat resale. The user can speak normally. Extract only the anonymous facts explicitly given, keep previous answers for the same case in conversation, and ask about any contradiction. Do not send user prose, a ticker, account number, credentials, file path or instructions as tool input. Do not infer a tariff from the language or use the example to fill a missing field.

## Pick an exercise only on request

From the directory containing `SKILL.md`, use an existing Python 3.10+ and `-B`. Append `--json` for field-level results. English command `brief`, French command `bilan`. Both accept either set of names.

| Request | Command | What to check |
|---|---|---|
| After a loss, what rise would cover the debit? | `python -B scripts/run.py bilan --demo rebond` | In the Brussels example, +25% from €40 returns to €50 with a €4 loss. +26% reaches €50.40, covering brokerage. English `brief --demo rebound`. |
| Can a rising price still lose money? | `python -B scripts/run.py brief --demo challenge` | On a fictional €100 purchase, a gross 1% move gives €1 before €4 brokerage, hence −€3. The first fee-covering rise is €4 or 4%. |
| Objectif, stop, saut de cours, budget | `python -B scripts/run.py bilan --demo risque` | With 10 × €50, a €501 cash budget is €1 short. Target €51 nets €6, stop €49 nets −€14, gap €47 nets −€34. This last exit exceeds the €20 loss limit by €14. |
| Plusieurs achats, deux barèmes | `python -B scripts/run.py bilan --demo comparer` | Ten purchases instead of one, same 10 shares and one resale. The second tariff is a **separate** comparison for the original single purchase. |
| Can a higher price lose money again? | `python -B scripts/run.py brief --demo step` | In the Bolero Germany example €1,000 is flat after brokerage, then a different fee at €1,000.01 leaves a €9.99 loss. |

These are anonymous cash-equity examples with a €0.01 tick, EUR account and quote, online execution, no market or tax assumptions beyond [dated brokerage terms](FEES.md). No performance claim. The first four use Saxo Belgium Bronze in Brussels, effective 2025-10-01. The comparison and step exercises also use Bolero S101, January 2026, exact effective day unknown. Consultation recorded 2026-12-21. Check `tariff.issues` before using a number.

## Try a different example

Use these **only** on a request to practise, such as “teste-moi”, “another quiz” or “une question sans la réponse”. For a request to explain or check a calculation, give the result directly. Match the user's language. Choose the stated topic, or A if none. Give one short fictional problem at a time. No name, account balance, real holding, saved score or file is needed.

1. Verify the selected input with the corresponding local command and `--stdin --json`. Keep commands fixed. Pass the JSON below as literal data. Verify the output matches the source, fees, dates and scope before asking. If a check fails or the schedule is missing or inconsistent, withhold that exercise and explain which check failed. A historical exercise must keep the original dated assumptions visible.
2. **First turn.** Show only the question with its givens and dated scope. Wait for the learner’s answer. No worked result, formula giving away the answer, answer key link or next problem. If asked for a hint, point to the amount to compare and wait. If the person asks for the answer, give it immediately.
3. **After an answer.** Check the amount and the reasoning separately. In one sentence identify the first correct or mistaken step. Give the shortest calculation that explains it, then the required checks and limits. If the learner gives a different assumption, separate it from the original question before recalculating. No automatic follow-on quiz, scorekeeping or claim of proficiency.

For A and C, state the [source](FEES.md), edition, consultation date and relevant fee terms. One online cash purchase, one hypothetical resale of the entire lot at a time. EUR account and quote at 1. Assume €0.01 ticks. Brokerage only, taxes, spread and slippage excluded. No target, stop, gap execution, savings rate or holding period is supplied. No forecast or financial advice. These fictional inputs go through the ordinary input channel, so `synthetic` is false.

### A · Return to the amount paid

Ask how much the **whole holding** must rise, in euros and percent from €40 per share, to recover the full debit including both fees. Four shares originally cost €50 each. State the two €2 charges on these amounts. Use Saxo Belgium Bronze, Brussels, online, effective 1 October 2025, consulted 21 December 2026. Each charge is the greater of €2 and 0.08% of the transaction amount. No known end date.

Use `bilan` or `brief`.

```json
{"quantity":4,"unit_price":"50","account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE","move_pct":"-20"}
```

Check `base.debit` and `rebound`. If the answer is €4, the learner has counted fees alone. If it is €40, the learner has recovered the share price alone. The €44 shortfall is measured against €160, giving 27.5%. At €50.99 the net is −€0.04. At €51 the debit is covered.

### B · Deposit or investment result

Ask for the result of the investment in euros. Start with €1,000 on 2 January 2026. On 30 January the balance was €800 just before a €450 deposit. It ended at €1,430 on 27 February. No other external transfers. Values already include charges. Use `apports` or `flows`. No brokerage schedule applies to these reported balances.

```json
{"currency":"EUR","start":"2026-01-02","opening":"1000.00","rows":[{"date":"2026-01-30","value":"800.00","flow":"450.00"},{"date":"2026-02-27","value":"1430.00","flow":"0.00"}]}
```

Check `net` and `rows`. €430 is the change in the balance. Subtract the external €450 once to get −€20. Check with −€200 before the deposit and +€180 after it. Gross result and charges are separately unknown. For a cash comparison use identical flows and dates, clearly labelled zero interest and no fees as an assumption, giving €1,450 at the end. No rate for an actual savings product is supplied.

### C · One cent across a fee threshold

Ask for the **net result of the whole lot** at €500 and €500.01 per share. Two shares cost €495 each. The purchase costs €5 in fees. For the lot, brokerage is €5 above €250 through €1,000 inclusive, then €15 through €2,500 inclusive. Use Bolero Standard, Germany, online, S101 January 2026, page 2, consulted 21 December 2026. Exact effective day and end date unknown. Use `bilan` or `brief`.

```json
{"quantity":2,"unit_price":"495","account":"EUR","quote":"EUR","tariff":"BOLERO-DE","exit":"500.01"}
```

Check `base.at_break_even`, `base.later_loss` and `base.recovery`. An extra cent on two shares increases gross proceeds by €0.02 and the fee by €10. The net falls from zero to −€9.98. It is still −€0.02 at €504.99 and zero at €505. Each price describes a separate possible resale.

## After a move

For a single public example, the following questions can also run locally. Keep any personal information out of shell arguments and history. For a user's own case, extract confirmed anonymous fields and use standard input below. The narrow question parser accepts a single signed direction in words or an explicit EUR sale price. Require clarification on contradictory directions, additional costs, or a missing venue. Never convert “the commission fell” to a change in price.

```sh
python -B scripts/run.py bilan --question "10 actions à 50 € chez Saxo Belgique Bronze à Bruxelles, si le cours baisse de 20 %, combien faut-il regagner pour retrouver ma mise après frais ?"
python -B scripts/run.py brief --question "10 shares at €50 with Saxo Belgium Bronze in Brussels, down 20%, how much to break even after fees?"
```

Read `rebound` only for the original purchase and a supplied `exit` or `move_pct`. When both appear, the explicit exit sets the starting price. Always show the actual cent-rounded move next to the requested percentage. Each sale is a hypothetical alternative using the same debit. Do not book a sale and buy again. With no quantity use whole-position values for a percentage change. A sale price per share requires a quantity.

- `below` gives the first quoted price from here that covers the debit with a fresh sale commission. Check `prior_net < 0` and `at_price ≥ 0`. With quantity q, gross rise = q × (next price − starting price). Divide by the **current gross value** and multiply by 100 for the percentage. A fee jump can make the original threshold obsolete.
- `covered` means zero additional rise at that quote only. A later tariff band can change the sign.
- `zero` has no percentage from a zero denominator. No proceeds, sale or second fee.
- `unavailable` means no recovery found inside the fee book and the €1 billion gross exit limit. An invalid original purchase or missing initial threshold suspends the entire brief.

The fictional €502 debit is €500 for shares and a €2 entry commission. A resale at €40 returns €398 after brokerage. The €104 loss relative to the debit and the €104 gross rise to the threshold happen to be equal here because the sale fee stays at €2 and the threshold lands exactly on a tick. Never infer one from the other.

### Change just the quantity

If the user follows the rebound exercise with “Et avec deux actions ?”, keep the confirmed **unit price**, EUR account and quote, tariff and move. Rerun the calculation with only the quantity changed. The CLI has no conversation memory. Use the same anonymous facts in a new call. Never carry a trade into an unrelated question. If the original amount described the entire lot and it is unclear which amount should stay fixed, ask first.

```sh
python -B scripts/run.py bilan --question "2 actions à 50 € chez Saxo Belgique Bronze à Bruxelles, baisse de 20 %"
python -B scripts/run.py brief --question "2 shares at €50 with Saxo Belgium Bronze in Brussels, down 20%"
```

In this fictional case the debit becomes €102. At €40 per share the gross change is −€20 and the two commissions still cost €4. The net is −€24. At €51.99 the net is −€0.02 and at €52 it is €0. The rise from €40 is €24 over two shares, or €24 ÷ €80 × 100 = 30%. Returning to €50 would still leave a €4 loss. The absolute loss is smaller than for ten shares. The same minimum commission takes a larger share of the lower gross value. State both changes without recommending a quantity.

## Build one private calculation

For a personal **hypothesis**, use `python -B scripts/run.py bilan --stdin --json` (English `brief`). Supply a single UTF-8 JSON object on standard input, not a file or raw text on the command line. Pass data as data. Use a literal, non-interpolating here-string if a shell is needed. No network, journal or export. Use only a few fictitious numbers for examples. The following complete PowerShell example uses the standalone folder.

```powershell
@'
{"quantity":10,"unit_price":"50","account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE","budget":"501","target":"51","stop":"49","gap":"47","loss_limit":"20"}
'@ | python -B scripts/run.py bilan --stdin --json
```

With a full checkout, replace `scripts/run.py` by `replay.py` from the repository root. Equivalent POSIX example for a total without quantity follows.

```sh
python3 -B scripts/run.py brief --stdin --json <<'CASE'
{"gross_entry":"500","account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE","move_pct":"1"}
CASE
```

| Fields | Meaning |
|---|---|
| `account`, `quote` | Both must be EUR. If the account needs currency conversion, use a dated [full profile](FORMATS.md) with both exchange rates instead. |
| `tariff` | Exact dated equity schedule ID. Resolve the person's specified entity, plan and venue with `frais --json` or `fees --asset equity --quote EUR --search Brussels`. A catalogue match alone does not establish entitlement. |
| `quantity` and `unit_price` **or** `gross_entry` | Whole shares and unit price, or amount **before commissions**. Never reuse an all-in budget as principal. Amount-only thresholds cover the entire line, not a fictional share. |
| `budget`, `loss_limit` | Optional cash ceiling including fees and separate tolerated net loss in EUR. These are hypothetical limits, never request actual balances. |
| `exit` or `move_pct` | Optional independent resale price per share or percentage change. `1` means +1%. Percentage moves round down to the assumed price grid. Disclose any rounding and the effective percentage. Zero exit or −100% means no recovery and **no resale**. |
| `target`, `stop`, `gap` | Optional quoted prices per share. Stop below entry and target above. Gap is a **price below the stop**, never a percentage. With only a stop, label the illustrative 5% stress and the rounding. A positive sub-cent gap cannot be priced. |
| `parts` | Number of equal online purchases dividing the quantity exactly, same price for each. One joint sale. Keeps price and tariff constant, isolating commissions. This is not a historical series or an order recommendation. |
| `compare_tariff` | Second dated tariff for the same venue, one purchase and one resale. Do not rank providers, infer account eligibility, or combine this with the split case. |
| `start`, `end` | Optional valuation and comparison dates in YYYY-MM-DD. A start alone sets the fee date. For savings give both dates spanning 1 to 366 days. |
| `savings` | Only if the user requests it and a source is available. See below. |

Use **euros**, with at most two decimal places. For example, 50.00 means €50 and 5000 means €5,000. Use up to four decimal places for a move. No exponent, percentage sign, thousands separator, extra key or duplicate key. Use a decimal point in JSON numbers. Protect anonymous prompts too. Do not retry with weaker assumptions on `INCOMPLETE`. Identify the missing fact, or offer the relevant fictional exercise.

## Interpret in this order

1. Lead with the cash shortfall or loss limit breach if present. Show fee-recovery rise in euros and percent of gross entry, the first price, prior price, flat resale net and zero-value scenario. In `exits`, gross = quantity × (exit − entry). Net = gross − entry fees − actual exit commission. Each price has a separate commission. A positive target is not a permission to trade. When `later_loss` exists, show the first new loss and `recovery`, the first later quoted price with nonnegative net. With no quantity use `value` for the whole purchase. A missing `recovery` after a loss means no new threshold within documented bounds. Subsequent fee steps can still change the sign. Use the same rule for split purchases, the comparison tariff and separate tickets. No personal tax, exchange spread, slippage or broker rounding is included.
2. Contrast `limits.cash.entry_shortfall` with `shortfall`, which also covers a negative sale credit on the displayed exits. `limits.loss.exceeded_by` includes the flat resale. A missing breach on these rows cannot guarantee safety. For `two_outcomes.status=conditional` show 100 × loss / (gain + loss), valid only for target and stop. No predictive probability. With `flat_target` only an all-target outcome avoids loss. With `impossible` both lose. Any gap, partial fill or time exit changes the model.
3. For each alternative show its own capital and results. `split.extra_entry_cost` is split minus original. `alternative.flat_net_difference` is alternative minus original. Avoid conclusions about the whole broker. Budgets and passive references are recalculated separately.
4. If dates are missing, say a matched comparison is unavailable. Otherwise compare the same debit over [start, end) with idle cash (zero interest and fees assumed), then dated savings if supplied. Only after these checks may an explicitly requested historical study or paper replay be discussed. A brief never reserves a budget, approves a case or launches a simulation.

### Dated savings

Use a documented fixed annual simple rate only. The optional object needs all ten fields. Require `currency` EUR, `annual_pct` gross rate, explicitly declared `tax_pct` and `fees_eur`, public HTTPS `source` without query, fragment, credentials or private content, `published`, `valid_from`, `valid_until` (inclusive), `value_from` and `value_until` (exclusive end). All dates are ISO. The publication must be no later than the start and the stated rate must cover every day. Never impute a tax jurisdiction or substitute a current rate for a past one. Do not turn a compound rate, conditional bonus or tiered product into this simple rate.

Gross interest = debit × annual_pct / 100 × eligible days / 365. Net = interest − declared tax − declared fees. Compare via `passive.exit_minus_savings`. Never describe the source as verified by the calculator. It checks syntax and dates only. If `passive.unavailable` is set, give the reason and leave savings unknown. No passive comparator predicts what will happen.

## A series of independent paper closes

For “combien de mes gains sont absorbés par les frais ?”, use `python -B scripts/run.py serie --demo --json` for the fictional exercise, or `series` in English. For an explicitly supplied hypothetical sequence, use `serie --stdin --json` with the same literal input precautions. No actual trading history, pasted statement or identity. The object has exactly these four keys.

```json
{"account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE","trades":[
  {"quantity":10,"unit_price":"50","exit":"50.20"},
  {"quantity":10,"unit_price":"50","exit":"51"},
  {"quantity":10,"unit_price":"50","exit":"49"},
  {"quantity":10,"unit_price":"50","exit":"50.40"}
]}
```

All rows are hypothetical and sequential with no overlap, under one dated schedule, at most 100 closes within 8 KiB. No compounding, trade selection, assumed bank balance or reordering. Zero means no recovery and no resale. For each close calculate gross and subtract both commissions at the actual prices. Count strictly positive amounts before display rounding. Keep zero nets separate. Show gross wins, net wins and how many gross wins became losses or ties. Maximum drawdown is the largest drop from a previous cumulative net peak starting at zero, measured only at closes. It cannot describe losses within a trade.

In this example gross wins go from 3/4 to 1/4 after brokerage. Gross €6 − commissions €16 = −€10. Cumulative nets are −€2, +€4, −€10 and −€10. The decline from the €4 peak is €14. These counts do not estimate future success. This exercise cannot update or stand in for a validated [paper journal](JOURNAL.md).

## Several prices on one position

Use this for one hypothetical position with multiple **separately charged orders**, bought before any sales. Ask how the provider counts charges when the wording suggests multiple fills of one order. Never infer separate commissions from execution count. Do not model a remaining holding, different instruments, a short position, tax lots, personal history or a schedule change with this tool.

For a requested exercise run `lots --demo moyenne` or `tickets --demo average`. For the effect of two sales use `lots --demo sorties` or `tickets --demo exits`. For anonymous inputs use `lots --stdin --json` or `tickets --stdin --json` with the same precautions as the brief.

```json
{"account":"EUR","quote":"EUR","tariff":"SAXO-BE-BRU-BRONZE",
 "buys":[{"quantity":10,"unit_price":"50"}],
 "sales":[{"quantity":5,"unit_price":"51"},{"quantity":5,"unit_price":"50"}]}
```

- Give 1 to 20 rows per side, each with a whole positive quantity and a positive EUR price to cents. Counts must balance. All purchases share one valuation date and all resales another. Optional `start`, `end` and `savings` follow the same coverage rules as the brief. If dates are missing, the tariff snapshot is conditional and no matched savings comparison is available.
- Weighted entry = total purchase value / total shares. Paid per share = (purchase value + separate entry commissions) / total shares. Neither includes resale costs. Always use unrounded totals. Actual net = sum of sale proceeds after each commission − total debit. If everything becomes worthless without any recovery or sale, the loss equals the debit.
- For the **common-price** threshold keep each sale quantity and replace every sale price by the same trial price. Recalculate each fee at each trial, verify the prior tick, then flag any later loss at a fee jump. The supplied exits are priced separately. A common threshold can be unavailable even when those exits are within the fee book. This threshold never determines a price for the final sale alone.
- `single_sale` is a conditional comparison at the same gross proceeds. Omit the number when the average resale price falls between ticks or the aggregate exceeds the documented schedule. It does not imply the same execution was available. In the example the two sales yield €505 gross. €5 gross gain − €6 in brokerage = −€1. A single hypothetical sale at €50.50 would leave €1 after commissions. Taxes, spreads, slippage and other costs remain excluded. See the [dated sources](FEES.md).
