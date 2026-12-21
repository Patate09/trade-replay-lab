# Contributing

Useful first contributions are a reproducible broker ticket with fictional prices, a new market calendar fixture, a disagreement between the browser and Python engines, or a method that fails under an actual historical comparison. English and French are both welcome.

1. Check for an existing issue before opening a new one. Use the fee template for pricing corrections. Include the legal entity, product, public URL, effective date, currency, route and exact boundary case. Document add-ons separately.
2. For a schedule, edit `.agents/skills/trade-replay/assets/fee-book.json`. Use an immutable, readable ID. Model percentage, per-share, fixed and cap fields as documented in [the fee guide](.agents/skills/trade-replay/references/FEES.md). Add a new code for a distinct tier. Preserve informative coverage notes.
3. Test an order below and above each new boundary. Compare a hand calculation with the result. Add a failing case before correcting behavior. Keep examples synthetic and free of private data.
4. Run both [test suites](docs/validation.md) from a clean checkout. Pull requests should explain what changed, data rights, what was tested and remaining limitations.

Avoid confidential data, API keys, logos, screenshots of accounts, vendor histories and generated market exports. Link to primary records instead of copying them. Do not make network requests in unit tests. Do not submit unsolicited trading, credential, custody or background monitoring features.

Code is shared under the repository MIT license. Keep copyright and attribution notices. A security or privacy problem should follow [SECURITY.md](SECURITY.md).
