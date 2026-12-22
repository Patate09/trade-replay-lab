# Contributing

## Try a small offline exercise

No setup needed for the [English](https://patate09.github.io/trade-replay-lab/lab-en.html#flows) or [French](https://patate09.github.io/trade-replay-lab/lab.html#flows) workshop. Try the [printable question](docs/classroom.md) first, then compare the explanation. If a number seems wrong, identify the tab, fictional input, expected result and the assumption that changed it. Keep real amounts, account names, holdings and records private.

For a code exercise, choose **one** of the [three exercises](docs/reuse.md) in English or French. Reproduce FICT, reuse its two vetoes in a worksheet or verify a fee boundary with fictional amounts. Each can be done without filing an issue. A technical reply, when explicitly authorized, needs only the tested version, exercise and result, and any technical difference. Keep personal information, files and logs out of the reply. A public issue shows its author. Never open one on someone else’s behalf without approval.

For maintainers, check the exact public artifact, date, version, behavior and any correction. Obtain separate consent before recording or citing a link. Count each independent team once per UTC calendar month across all activities. Keep reproduction, integration, technical feedback and distinct dated repeat use separate. Do not add these overlapping counts. Exclude internal runs, unverified claims, mirrors and metrics such as stars or downloads. Keep any working record outside the project and sync folders. Keep a public permalink, date, method and correction only with permission. Withdraw unverifiable or revoked references from the count. No automated outreach or incentives.

## Propose a change

Useful first contributions are a reproducible broker ticket with fictional prices, a new market calendar fixture, a disagreement between the browser and Python engines, or a method that fails under an actual historical comparison. English and French are both welcome.

1. Check for an existing issue before opening a new one. Use the fee template for pricing corrections. Include the legal entity, product, public URL, effective date, currency, route and exact boundary case. Document add-ons separately.
2. For a schedule, edit `.agents/skills/trade-replay/assets/fee-book.json`. Use an immutable, readable ID. Model percentage, per-share, fixed and cap fields as documented in [the fee guide](.agents/skills/trade-replay/references/FEES.md). Add a new code for a distinct tier. Preserve informative coverage notes.
3. Test an order below and above each new boundary. Compare a hand calculation with the result. Add a failing case before correcting behavior. Keep examples synthetic and free of private data.
4. Run the [offline verification](docs/verification.md) from a clean checkout with `python3 -B tools/verify.py --revision HEAD`. When adding a file, review which of the three explicit lists in `tools/package.py` should contain it. Pull requests should identify the base, changes, data rights, assisted work, tested commit, remaining limitations and rollback procedure. Keep local evidence separate from links to completed hosted checks.

Avoid confidential data, API keys, logos, screenshots of accounts, vendor histories and generated market exports. Link to primary records instead of copying them. Do not make network requests in unit tests. Do not submit unsolicited trading, credential, custody or background monitoring features.

Code is shared under the repository MIT license. Keep copyright and attribution notices. A security or privacy problem should follow [SECURITY.md](SECURITY.md).
