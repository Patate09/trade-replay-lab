"""Fictional, locally reproducible company records. No prices or actual issuers."""

CUT = "2025-03-03T15:15Z"


def example():
    sources, cards = {}, []

    def reference(key, day):
        sources[key] = dict(timezone="UTC", url="SYNTHETIC", published_at=day+"T08:00Z",
                            collected_at=day+"T09:00Z")
        return key

    def filing(letter, year, current):
        return dict(source=reference(f"{letter}-{year}", f"{year+1}-02-14"), frequency="annual",
                    start=f"{year}-01-01", end=f"{year}-12-31", currency="EUR",
                    scale=1000 if current else 1000000, revenue=12000 if current else 10,
                    operating_profit=1800 if current else 1)

    for letter in "ABCDEFGHIJ":
        identity = reference("ID-"+letter, "2024-01-03")
        series = dict(source=reference("PRICE-"+letter, "2025-02-28"), through="2025-02-27",
                      observations=240, currency="EUR", adjustment="split_adjusted")
        issuer = dict(id="PAPER-"+letter, name="Société fictive "+letter, source=identity)
        listing = dict(security_id="UNIT-"+letter, symbol="LAB"+letter, venue="XTST", currency="EUR",
                       source=identity, series=series)
        year = 2022 if letter == "I" else 2024
        current, prior = filing(letter, year, True), filing(letter, year-1, False)
        listings = [listing]
        if letter == "B":
            listings.append(dict(listing, venue="XTWO", symbol="LABB2", currency="USD", series=None))
        elif letter == "C":
            listings.append(dict(listing))
        elif letter == "D":
            listing.update(currency=None, series=None)
        elif letter == "E":
            current.update(start="2024-10-01", frequency="quarter")
        elif letter == "F":
            current.update(operating_profit=None)
        elif letter == "G":
            prior.update(currency="USD")
        elif letter == "H":
            current = None
        elif letter == "J":
            prior.update(revenue=0)
            listings.append(dict(listing, security_id="UNIT-J2", symbol="LABJ2", series=None))
        cards.append(dict(issuer=issuer, listings=listings, current=current, prior=prior))

    return dict(schema="trade-companies/1", synthetic=True, use="local_paper", sources=sources, cards=cards)
