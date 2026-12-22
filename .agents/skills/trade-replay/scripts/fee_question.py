"""Small, deterministic questions about cash-equity brokerage. Never store or echo the question."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urlsplit

from common import Problem, iso
from economics import Costs
from pricing import apply_equity, catalogue, find, schedule_for


EXAMPLE = {
    "fr": "Si j’achète 10 actions à 50 € chez Saxo Belgique Bronze à Bruxelles, quelle hausse couvre les frais ?",
    "en": "If I buy 10 shares at €50 with Saxo Belgium Bronze in Brussels, what rise covers the fees?",
}

# Do not display a suggested broker or silently choose the cheapest row.
MESSAGES = {
    "brief_question": ("Décris un achat en euros avec son tarif, puis une seule variation ou un prix de revente. "
                       "Par exemple « 10 actions à 50 € chez Saxo Belgique Bronze à Bruxelles, baisse de 20 % ».",
                       "Give one EUR purchase with its schedule, then one change or sale price. "
                       "For example “10 shares at €50 with Saxo Belgium Bronze in Brussels, down 20%”."),
    "question": ("Quel montant hors frais, ou combien d’actions à quel prix en euros ? "
                 "Précise le courtier, la formule et la place.",
                 "What amount before fees, or how many shares at what EUR price? Include broker, plan and venue."),
    "amount": ("Précise la quantité et le prix unitaire, par exemple « 10 actions à 50 € », "
               "ou le montant hors frais, par exemple « pour 500 € ».",
               "Give the quantity and unit price, e.g. “10 shares at €50”, or an amount before fees, e.g. “€500 worth”."),
    "price": ("Quel est le prix d’une action en euros ?", "What is the price of one share in EUR?"),
    "quantity": ("Combien d’actions entières ?", "How many whole shares?"),
    "currency": ("Le compte et le prix doivent être en euros. Précise EUR ou utilise un plan avec change daté.",
                 "Both account and price must be in EUR. Specify EUR or use a plan with dated FX rates."),
    "tariff": ("Quel courtier, dans quel pays, avec quelle formule et sur quelle place ? Donne ces éléments "
               "ou le code exact du barème avec --tarif.",
               "Which broker entity, plan and venue? Provide these details or the exact --tariff code."),
    "unknown": ("Barème non identifié. Vérifie son code dans le catalogue local ou précise la place et la formule.",
                "Unknown schedule. Check the local catalogue code or specify venue and plan."),
    "conflict": ("Plusieurs interprétations possibles. Donne un seul achat, une seule devise et un seul barème.",
                 "Ambiguous request. Specify one purchase, one currency and one schedule."),
    "source": ("Calcul suspendu. Source, date de consultation ou date d’effet ou d’édition du tarif manquante.",
               "Cannot calculate without a source, consultation date and effective date or dated edition."),
    "when": ("Date non couverte. Vérifie le barème à cette date ou consulte son édition datée. "
             "Format de la date attendu AAAA-MM-JJ.",
             "Date not covered. Check the applicable schedule or its dated edition. Use YYYY-MM-DD."),
    "scope": ("Calcul sur papier uniquement. Je peux vérifier les frais d’actions au comptant en euros "
              "ou montrer un exemple fictif avec --demo. Aucun ordre ni conseil.",
              "Paper only. I can check cash-equity fees in EUR or show a fictional --demo. No orders or advice."),
    "statement_args": ("Mets le chemin du CSV entre guillemets et ne joins pas de question.",
                       "Quote the local CSV path and omit the question."),
    "local": ("Lecture refusée. Utilise un CSV anonyme local, hors dossier synchronisé, sans lien, "
              "de 128 Kio maximum, ou essaie --demo-releve.",
              "Cannot read this location. Use a local anonymous unlinked CSV outside synced folders "
              "(maximum 128 KiB), or try --statement-demo."),
    "csv": ("Format de relevé invalide. Vérifie le modèle CSV UTF-8 et les 9 colonnes obligatoires. "
            "N’envoie aucun relevé. Exemple fictif avec --demo-releve.",
            "Invalid statement. Check the UTF-8 template and all 9 required fields. "
            "Do not send statements. Try --statement-demo."),
    "line": ("Choisis un seul achat avec --releve et --ligne N. L’en-tête est la ligne 1.",
             "Select one purchase using --statement and --row N. The header is row 1."),
    "buy": ("Le modèle accepte uniquement des achats au comptant indépendants, une ligne par achat.",
            "Only independent cash purchases are supported, one per row."),
    "service": ("Ce calcul couvre un achat puis une revente en ligne au tarif ordinaire. "
                "La place spéciale, le canal ou le type d’ordre indiqué exige un autre barème.",
                "This check covers one online purchase and one online resale at the ordinary rate. "
                "That special market, channel or order type needs different terms."),
    "division": ("Le total hors frais ne donne pas un prix exact au centime par action. "
                 "Vérifie le montant et la quantité ou précise le prix unitaire.",
                 "The total before fees does not give a whole-cent unit price. "
                 "Check the total and share count or specify the unit price."),
    "total": ("Ce prix est-il celui d’une action ou de l’achat entier ? "
              "Indique « 10 actions à 50 € pièce » ou « pour 500 € hors frais ».",
              "Is this one share’s price or the whole purchase? Specify “10 shares at €50 each” "
              "or “€500 worth before fees”."),
    "input": ("Utilise un seul montant positif hors frais en euros, au centime, ou un nombre entier "
              "d’actions et un seul prix unitaire. Ne joins aucune donnée personnelle.",
              "Use one positive EUR amount before fees, to cents, or whole shares and one unit price. "
              "Do not include personal data."),
    "range": ("Seuil introuvable dans les limites du barème. Vérifie le montant et la tranche applicable.",
              "No threshold within the schedule. Check the amount and applicable band."),
}


class QuestionError(Problem):
    def __init__(self, reason, missing=()):
        self.reason = reason
        self.missing = tuple(missing)
        super().__init__(reason)

    def message(self, lang):
        if not self.missing:
            return MESSAGES[self.reason][lang == "en"]
        questions = {
            "entity": ("Quelle entité nationale de Saxo ?", "Which national Saxo entity?"),
            "tier": ("Quelle formule Saxo (Bronze, Silver ou Gold) ?", "Which Saxo plan (Bronze, Silver or Gold)?"),
            "market": ("Quelle place de cotation ?", "Which exchange?"),
        }
        return " ".join(questions[key][lang == "en"] for key in self.missing)


@dataclass(frozen=True)
class Purchase:
    # Without a quantity the grid applies to the whole position, never a fictional share.
    quantity: int | None
    price: Decimal
    tariff: str
    day: str | None

    @property
    def amount(self):
        return self.price * (self.quantity or 1)


def normalize(text):
    if not isinstance(text, str) or len(text) > 512 or any(ord(c) < 32 for c in text):
        raise QuestionError("input")
    text = unicodedata.normalize("NFD", text.casefold().replace("’", "'").replace("×", "x"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.replace("€", " eur ").split())


def number(text, *, quantity=False):
    # No exponential notation, ambiguous comma grouping, signs or sub-cent guesses.
    pattern = r"[0-9]{1,9}" if quantity else r"[0-9]{1,10}(?:[.,][0-9]{1,2})?"
    if not re.fullmatch(pattern, text):
        raise QuestionError("input")
    value = Decimal(text.replace(",", "."))
    if value <= 0:
        raise QuestionError("input")
    return int(value) if quantity else value


MARKETS = {
    "Brussels": ("bruxelles",), "Lisbon": ("lisbonne",), "Frankfurt": ("francfort",),
    "Germany": ("allemagne",), "Spain": ("espagne",), "BME Spain": ("bme",),
    "Finland": ("finlande",), "Austria": ("autriche",), "Vienna": ("vienne",), "Athens": ("athenes",),
}


def choose_schedule(text, explicit):
    """Match an exact catalogue ID, or require the entity, plan and venue to match a single row."""
    rows = catalogue()["equity"]
    by_id = {r["id"]: r for r in rows}
    codes = re.findall(r"\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\b", text)
    named = [s for s in codes if s.upper() in by_id]
    if len(named) > 1 or any(s.startswith(("saxo-", "bolero-", "ibkr-")) and s not in named for s in codes):
        raise QuestionError("conflict")
    for match in re.finditer(r"\b(?:chez|aupres de|with)\s+(?:le courtier\s+)?([a-z][a-z0-9-]*)", text):
        if match[1] not in ("saxo", "bolero", "ibkr", "interactive", "lightyear", "xtb", "nordnet", *named):
            raise QuestionError("conflict")
    if named:
        if explicit and explicit.upper() != named[0].upper():
            raise QuestionError("conflict")
        explicit = named[0]
        text = text.replace(named[0], " ")
    if explicit is not None and explicit.upper() not in by_id:
        raise QuestionError("unknown")

    words = set(re.findall("[a-z]+", text))
    families = {name for name, aliases in (("SAXO-BE", {"saxo"}), ("BOLERO", {"bolero"}),
                ("IBKR", {"ibkr", "interactive"}), ("LIGHTYEAR", {"lightyear"}),
                ("XTB", {"xtb"}), ("NORDNET-FI", {"nordnet"})) if words & aliases}
    # A supplied code must not override a contradictory venue or broker in prose.
    if words.intersection({"degiro", "revolut", "bux", "nasdaq", "nyse", "london", "londres", "swissquote",
                           "etoro", "boursorama", "tradegate", "sydney", "toronto", "tokyo"}) or re.search(
            r"\b(?:saxo (?:bank )?(?:france|suisse|uk|nl|fr|pays-bas)|trade republic|bourse direct|new york)\b", text):
        raise QuestionError("conflict")
    levels = words & {"bronze", "silver", "gold", "standard", "classic", "vip", "platinum"}
    venues = {r["market"] for r in rows if r["quote"] == "EUR" and r["source"] in ("SAXO-BE", "BOLERO")
              and (r["market"].lower() in words or words.intersection(MARKETS.get(r["market"], ())))}
    if len(families) > 1 or len(levels) > 1 or len(venues) > 1:
        raise QuestionError("conflict")
    if explicit:
        row = by_id[explicit.upper()]
        if ((families and row["source"] not in families) or (levels and row["tier"].lower() not in levels)
                or (venues and row["market"] not in venues)):
            raise QuestionError("conflict")
        return row["id"], text
    if not families:
        raise QuestionError("tariff")
    missing = []
    if families == {"SAXO-BE"}:
        # A standalone "be" is often an English verb, not a country declaration.
        if not (words.intersection({"belgique", "belgium", "belge"})
                or re.search(r"\bsaxo (?:bank )?be\b", text)):
            missing.append("entity")
        if not levels:
            missing.append("tier")
    if not venues:
        missing.append("market")
    if missing:
        raise QuestionError("tariff", missing)
    matches = [r for r in rows if r["source"] in families and r["market"] in venues and r["quote"] == "EUR"
               and (not levels or r["tier"].lower() in levels)]
    if len(matches) != 1:
        raise QuestionError("tariff")
    return matches[0]["id"], text


COUNT = re.compile(r"(?<![\w.,+-])([0-9]+)\s*(?:actions?\b|titres?\b|shares?\b|stocks?\b|x(?=\s*[0-9e]))")
MONEY = re.compile(r"(?<![\w.,+-])([0-9]+(?:[.,][0-9]+)?)\s*(?:euros?|eur)\b"
                   r"|\b(?:eur|euros?)\s*([0-9]+(?:[.,][0-9]+)?)(?!\w|[.,][0-9])")
REFUSAL = re.compile(
    r"\b(?:levier|leverage|margin|marge|short|cfds?|options?|futures?|etfs?|trackers?|cryptos?|bitcoins?|obligations?|bonds?|"
    r"conseil|recommande|recommend|advice|garanti|guaranteed|password|identifiant|iban|token|"
    r"gratuit|gratuite|free)\b"
    r"|^(?:achete|buy|vends|revends|sell)\b|\b(?:achete|acheter|buy|vends|sell)[ -]+(?:moi|maintenant|now|for me)\b"
    r"|(?:sans frais|zero frais|no fees|frais offerts|peux[- ]tu (?:acheter|vendre)|(?:could you|please) (?:buy|sell)|achete pour moi)"
    r"|(?:passe|execute|place|envoie)\b.{0,30}\b(?:ordre|order)\b|\ba decouvert\b"
    r"|(?:dois[- ]je|faut[- ]il|devrais[- ]je)\s+(?:acheter|vendre)|should i (?:buy|sell)|signal d'achat|https?://|@"
)
FOREIGN = re.compile(r"[$£¥₹₽₩]|\b(?:usd|dollars?|gbp|livres?|chf|cad|yens?|jpy|francs?|aud|usdollar|"
                     r"dkk|sek|nok|pln|hkd|nzd|huf|czk|inr|cny|brl|rub|mxn|sgd|zar|try|btc|usdt|thb|aed|ils|krw|ron|twd|isk|idr|mad)\b")
SERVICE = re.compile(
    r"\b(?:expert market|marche expert|otc|telephone|telephonique|phone|guichet|agence|hors ligne|offline|"
    r"fractionnes?|fractions?|fractional|ordres|orders|autoinvest|tranches|mensuel|recurring|partiels?|"
    r"fois|par mois|par semaine|chaque mois|monthly|installments?|en plusieurs|a terme)\b"
)
ALL_IN = re.compile(
    r"\b(?:frais (?:de courtage )?(?:compris|inclus|deduits)|tout compris|toutes? taxes? comprises?|"
    r"tout inclus|courtage (?:compris|inclus)|(?:incluant|comprenant|dont|y compris|avec) "
    r"(?:(?:tous |toutes )?(?:les? |la ))?(?:frais|commissions?|courtage)|"
    r"all[ -]in|(?:including|inclusive of|incl\.) (?:all )?(?:brokerage )?(?:fees?|commissions?|brokerage)|"
    r"(?:fees?|commissions?|brokerage) included|commissions? (?:incluses?|comprises?)|"
    r"ttc|nets? de frais|apres frais|after fees|inclus(?:e|es)?|compris(?:e|es)?|deduit(?:s|e|es)?|"
    r"including|included|inclusive|incluant|comprenant|charges comprises)\b"
)


BEFORE_FEES = r"(?:hors (?:les )?frais|avant (?:les )?frais|before (?:the )?fees)"


WORD_COUNTS = {word: i for words in (
    "un deux trois quatre cinq six sept huit neuf dix", "one two three four five six seven eight nine ten"
) for i, word in enumerate(words.split(), 1)}
WORD_COUNTS.update(une=1, a=1)
SPELLED = re.compile(r"\b(" + "|".join(WORD_COUNTS) + r") (?=(?:actions?|titres?|shares?|stocks?)\b)")
CASH_LIMIT = re.compile(r"\b(?:budget|solde|available|max(?:imum)?|plafond|au plus|enveloppe|sans depasser"
                        r"|at most|up to|no more than|spending limit|cash limit|cash cap)\b")
TOTAL_LABEL = re.compile(
    r"\b(?:total(?:e|ite)?|en tout|global(?:e|ement)?|lots?|"
    r"(?:par |pour l')(?:achat|ordre|operation)|par (?:transaction|panier|paquet)|"
    r"per (?:purchase|order|transaction|basket|position|bundle)|"
    r"pour (?:le tout|les|mes|l'ensemble|le groupe|le paquet|tout(?:es?)?|tous)|"
    r"(?:toute )?la (?:ligne|position)(?: complete| entiere)?|l'achat complet|altogether|ensemble|"
    r"for (?:all|(?:the |my )?(?:full|whole|entire|both|group|bundle|shares|stocks|lot|order|purchase|position))|"
    r"combined|overall|all together)\b"
)


def normalize_count(text):
    """Recognize isolated small counts. Never shorten a compound number to its last word."""
    first = MONEY.search(text)
    price_at = first.start() if first else len(text)
    if COUNT.search(text[:price_at]) and TOTAL_LABEL.search(text[price_at:]):
        return text  # A trailing "pour les dix actions" is a label, not a second order.

    def convert(match):
        if match.start() >= price_at and WORD_COUNTS[match[1]] == 1:
            # "500 € hors frais sur une action" describes the asset. "€50 a share" describes the price.
            return match[0]
        prefix = text[:match.start()].rstrip()
        if prefix and not re.search(r"(?:\b(?:achete|acheter|prends|prendre|sur|pour|for|across|buy|buying"
                                    r"|purchased|bought|have|ai)|[:,])$", prefix):
            raise QuestionError("quantity")
        return str(WORD_COUNTS[match[1]]) + " "

    return SPELLED.sub(convert, text)


def explicit_gross_total(text, count, money):
    """Only divide a declared pre-fee total with an unambiguous link to the count."""
    if count.start() < money.start():
        linked = (text[count.end():money.start()].strip() in {"pour", "for"}
                  and re.match(BEFORE_FEES + r"\b", text[money.end():].strip()))
    else:
        linked = re.fullmatch(BEFORE_FEES + r" (?:sur|pour|for|across)(?: les| the)?",
                              text[money.end():count.start()].strip())
    if not linked:
        return False
    if re.search(r"\b(?:chaque|piece|par (?:action|titre)|each|per (?:share|stock)"
                 r"|a share|l'unite|l'action|le titre|prix unitaire|unit price)\b|/\s*(?:action|titre|share)", text):
        raise QuestionError("total")
    return True


def _question_text(raw):
    text = normalize(raw)
    # Strip only a real leading skill invocation. A dollar elsewhere is still a currency signal.
    text = re.sub(r"^(?:(?:avec|use|using) )?\$trade-replay(?=$|[\s,:])[,:\s]*", "", text)
    if not text:
        raise QuestionError("question")
    return text


def read_question(raw, tariff=None, day=None, *, move_entry=False):
    text = _question_text(raw)
    if REFUSAL.search(text):
        raise QuestionError("scope")
    if FOREIGN.search(text):
        raise QuestionError("currency")
    if SERVICE.search(text):
        raise QuestionError("service")
    if ALL_IN.search(text) or CASH_LIMIT.search(text):
        raise QuestionError("amount")
    if re.search(r"[−+]|-\s*[0-9]|[0-9]\s*%|\b(?:moins|minus)\s+[0-9]|\b(?:millions?|milliers?|thousand)\b", text):
        raise QuestionError("input")
    # Normalize space-grouped thousands only when every group is unambiguous.
    text = re.sub(r"(?<=[0-9]) (?=[0-9]{3}(?:\D|$))", "", text)
    text = re.sub(r"(?<=[0-9])x(?=[0-9])", " x ", text)
    text = re.sub(r"\b(actions?|titres?) ficti(?:ves?|fs?)\b", r"\1", text)
    text = re.sub(r"\b(?:fictional|paper|mock) (shares?|stocks?)\b", r"\1", text)
    text = normalize_count(text)
    quantities, amounts = list(COUNT.finditer(text)), list(MONEY.finditer(text))
    if len(quantities) > 1 or len(amounts) > 1:
        raise QuestionError("conflict")
    if not amounts:
        if quantities and not re.search("[0-9]", text[quantities[0].end():]):
            raise QuestionError("price")
        raise QuestionError("currency" if re.search("[0-9]", text) else "amount")
    money = amounts[0]
    trailing = text[money.end():].strip()
    if re.match(r"(?:[kmb]|mio|millions?|milliards?|thousand|billion|cents?|centimes?)\b", trailing):
        raise QuestionError("input")
    price = number(money[1] or money[2])
    quantity = None
    if quantities:
        count = quantities[0]
        quantity = number(count[1], quantity=True)
        if explicit_gross_total(text, count, money):
            cents, remainder = divmod(int(price * 100), quantity)
            if remainder:
                raise QuestionError("division")
            price = Decimal(cents) / 100
        else:
            # "What are the total fees?" asks about charges, not the quoted price.
            context = re.sub(r"\btotal (?:fees?|commission|brokerage|charges)\b"
                             r"|(?:[,?] |combien de |quels )(?:frais|commissions?) (?:en tout|au total)\b",
                             " ", text)
            if TOTAL_LABEL.search(context) or re.match(
                    r"(?:les|pour tous|/\s*(?:achat|ordre|operation|panier|purchase|order|transaction))\b", trailing):
                raise QuestionError("total")
            join = text[count.end():money.start()].strip()
            if count.end() > money.start() or not (
                    count[0].endswith("x") or join in ("a", "de", "au prix de", "a raison de", "at", "priced at")
                    or re.search(r"\b(?:chaque|chacune?|piece|par (?:action|titre)|each|per share|a share)\b|l'unite", trailing)):
                raise QuestionError("amount")
        first, second = sorted((count, money), key=lambda m: m.start())
        text = text[:first.start()] + " " + text[first.end():second.start()] + " " + text[second.end():]
    else:
        if (re.search(r"\b(?:actions?|titres?|shares?|stocks?)\b", text[:money.start()])
                or re.search(r"\b(?:pour|for|sur|across)\s+(?:[\w'-]+\s+){0,4}(?:actions|titres|shares|stocks)\b",
                             trailing)):
            raise QuestionError("quantity")
        if re.search(r"par (?:action|titre)|l'unite|l'action|le titre|chaque|piece|per share|each|prix unitaire"
                     r"|/\s*(?:action|titre|share)", text):
            raise QuestionError("quantity")
        # A trailing "pour couvrir les frais" says nothing about a preceding unit price.
        prefix, suffix = text[:money.start()].strip(), text[money.end():].strip()
        if not (
                re.search(r"\b(?:pour|investis|investir|invest|investing|mets|mettre|achete|acheter|montant de|hors frais|before fees)$", prefix)
                or re.match(rf"(?:d'actions|de titres|of shares|worth|{BEFORE_FEES})\b", suffix)
                or money[0] == text):
            raise QuestionError("amount")
        text = text[:money.start()] + " " + text[money.end():]
    name, rest = choose_schedule(text, tariff)
    if re.search(r"[0-9]", rest):
        raise QuestionError("input")
    if move_entry:
        _check_move_entry(rest, name)
    return Purchase(quantity, price, name, day)


# Once the numbers and the schedule are accounted for, only purchase
# wording can remain. A fee, dividend or another subject can fall too.
_MOVE_WORDS = frozenset("""
    j je ai achete acheter achat fictif fictive exemple en papier simulation au comptant
    une un a la le les l de d des pour sur par action actions titre titres chaque chacun chacune piece unite
    prix unitaire hors frais avant montant brut total du investis investir mets mettre
    chez aupres avec saxo bank be belgique belge bolero euronext ligne
    i buy buying bought purchased purchase have paper fictional example cash stock stocks
    share shares amount gross for at each per worth of with in on before fees across the
    belgium online investing invest
""".split())


def _check_move_entry(rest, name):
    row, _ = find("equity", name)
    venue = row["market"]
    allowed = _MOVE_WORDS.union(venue.lower().split(), MARKETS.get(venue, ()), [row["tier"].lower()])
    # A trading venue may qualify the purchase, never stand in for the
    # asset whose price moves. "The Brussels exchange fell" is ambiguous.
    rest = re.sub(r"\b(?:sur la (?:bourse|place) de|sur le marche de)\b", " ", rest)
    rest = re.sub(r"\b(?:on|at) (?:the )?([a-z]+) (?:stock )?exchange\b", r"\1", rest)
    words = re.sub(r"[.,:()']", " ", rest).split()
    if any(word not in allowed for word in words) or re.search(r"\b(?:frais|fees)\b", re.sub(
            r"\b(?:hors frais|avant frais|before fees)\b", "", rest)):
        raise QuestionError("brief_question")


# Accept one stated price change after a purchase. Never send the whole
# sentence to the purchase parser and silently ignore an unknown condition.
MOVE_CLAUSE = re.compile(
    r"(?P<entry>.+?) +(?:"
    r"(?P<down>(?:si )?(?:le (?:cours|prix) )?(?:baisse|chute|perd)(?: de)?|apres une (?:baisse|chute) de|"
    r"(?:if )?(?:the price |it )?(?:drops?|falls?|down)(?: by)?|after a drop of)"
    r"|(?P<up>(?:si )?(?:le (?:cours|prix) )?(?:monte|augmente|hausse)(?: de)?|apres une hausse de|"
    r"(?:if )?(?:the price |it )?(?:rises?|up)(?: by)?)"
    r") (?P<pct>[0-9]{1,6}(?:[.,][0-9]{1,4})?) *%(?P<tail>.*)"
)
PRICE_CLAUSE = re.compile(
    r"(?P<entry>.+?) +(?P<direction>(?:si )?le (?:cours|prix) (?:passe|tombe|monte|descend) a|"
    r"(?:cours|prix) (?:actuel|de revente) *:?|(?:if )?(?:the price |it )(?:is|falls to|rises to)|"
    r"(?:current|sale) price *:?) +(?P<price>(?:eur |euros? )?[0-9]{1,10}(?:[.,][0-9]{1,2})?(?: (?:eur|euros?))?)"
    r"(?P<tail>.*)"
)
MOVE_QUESTION = re.compile(
    r"(?:(?:combien (?:faut[- ]il |dois[- ]je )?(?:regagner |remonter |recuperer )?|"
    r"quelle hausse (?:faut[- ]il |est necessaire )?)(?:pour )?"
    r"(?:retrouver (?:ma mise|mon capital)|recuperer ma mise|revenir a (?:zero|l'equilibre)|couvrir les frais)"
    r"(?: apres (?:les )?frais)?|"
    r"(?:how much (?:does it need to rise |must it rise |do i need |must i recover )?|what rise (?:is needed )?)"
    r"(?:to )?(?:break even|recover my (?:initial )?(?:cash|money)|get back to even)(?: after fees)?|"
    r"(?:quel (?:est le )?net|combien (?:me )?reste[- ]t[- ]il)(?: apres (?:les )?frais)?|"
    r"what(?:'s| is) (?:the |my )?net(?: result)?(?: after fees)?)"
)


def read_move_question(raw):
    """Plain language for a single paper scenario, in addition to the structured brief."""
    text = _question_text(raw)
    if REFUSAL.search(text):
        raise QuestionError("scope")
    if FOREIGN.search(text):
        raise QuestionError("currency")
    # Accept French grouped prices such as 1 000,01 € on either side.
    text = re.sub(r"(?<=[0-9]) (?=[0-9]{3}(?:\D|$))", "", text)
    move = MOVE_CLAUSE.fullmatch(text)
    clause = move or PRICE_CLAUSE.fullmatch(text)
    if not clause:
        raise QuestionError("brief_question")
    entry = clause["entry"].rstrip(" ,.:")
    entry = re.sub(r"^(?:si (?=j'achete )|if (?=i buy ))", "", entry)
    tail = clause["tail"].strip(" ,.:?!")
    if tail and not MOVE_QUESTION.fullmatch(tail):
        raise QuestionError("brief_question")
    if re.search(r"\b(?:pas|non|not|never|instead|sauf|ni|mais|but|si|if|baisse|hausse|descend|"
                 r"revends?|sell|down|drop|gain|loss|prix actuel|cours actuel|revente)\b|%", entry):
        raise QuestionError("brief_question")
    if re.search(r"\b(?:la|le|du|un|une|les|the|my) (?:marche|bourse|prix|place|montant|action|"
                 r"gross|price|amount|stock|exchange|market)\b[ ,.:]*$", entry):
        raise QuestionError("brief_question")
    purchase = read_question(entry, move_entry=True)
    data = {"account": "EUR", "quote": "EUR", "tariff": purchase.tariff}
    if purchase.quantity:
        data.update(quantity=purchase.quantity, unit_price=str(purchase.price))
    else:
        data["gross_entry"] = str(purchase.amount)
    if move:
        data["move_pct"] = ("-" if move["down"] else "") + move["pct"].replace(",", ".")
    else:
        token = clause["price"]
        money = MONEY.fullmatch(token)
        if not money:
            raise QuestionError("currency")
        data["exit"] = money[1] or money[2]
        price = Decimal(data["exit"].replace(",", "."))
        if ((re.search(r"\b(?:falls|tombe|descend)\b", clause["direction"]) and price >= purchase.price)
                or (re.search(r"\b(?:rises|monte)\b", clause["direction"]) and price <= purchase.price)):
            raise QuestionError("conflict")
    return data


def checked_day(value):
    try:
        return iso(value)
    except Problem:
        raise QuestionError("when") from None


def resolve(purchase):
    """Use only dated terms, never an illustrative profile or an inferred rate."""
    if purchase.amount > Decimal("1000000000"):
        raise QuestionError("range")
    row, ref = find("equity", purchase.tariff)
    if row["quote"] != "EUR":
        raise QuestionError("currency")
    try:
        address = urlsplit(ref.get("url") or "")
        if address.scheme != "https" or not address.hostname or address.username or address.password:
            raise QuestionError("source")
        consulted = iso(ref.get("consulted_on"))
        effective = ref.get("effective_from")
        last = ref.get("effective_until")
        edition = ref.get("version")
        if effective:
            stamp = iso(effective)
        elif row["source"] == "BOLERO" and edition == "S101-2026-01":
            # The stored edition has month precision. Never supply an invented day.
            stamp = "2026-01"
        else:
            raise QuestionError("source")
        if (not edition or not ref.get("name") or not ref.get("scope") or stamp > consulted
                or (last is not None and iso(last) < stamp)):
            raise QuestionError("source")
    except (ValueError, TypeError):
        raise QuestionError("source") from None

    day = checked_day(purchase.day) if purchase.day is not None else consulted
    if day < consulted or (last and day > last):
        raise QuestionError("when")
    schedule = schedule_for(row["source"], day)
    base = Costs("EUR", "EUR", 1, 0, 0, 0, 0, 0, 0)
    costs = apply_equity(base, row["id"])
    costs.verify_tariff()
    record = dict(id=row["id"], provider=ref["name"], market=row["market"], tier=row["tier"],
                  url=ref["url"], edition=edition, dated=stamp, effective_from=effective,
                  effective_until=last, consulted_on=consulted, as_of=day, review_due=schedule["due"],
                  issues=schedule["issues"], fee=row["fee"], exclusions=ref.get("excluded"), live_verified=False)
    return costs, record
