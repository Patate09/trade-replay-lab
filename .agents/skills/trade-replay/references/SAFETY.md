# Questions about income, offers and risk

## « Je ne connais rien. Combien puis-je gagner ? »

Do not turn an income target into a position size, list securities or quote a win probability. A useful answer starts with an observable question. Adapt it to the person’s language.

> On peut calculer la hausse nécessaire pour récupérer les frais et ce qui reste si le prix baisse. Aucun calcul ne peut garantir un revenu. Préfères-tu vérifier un exemple fictif à cours inchangé ou voir ce qu’il se passe quand le prix saute sous un stop ?

If the user picks a lesson, run the matching command. For a cost exercise, use `frais --demo --json`. For a missed stop use `bilan --demo risque --json`. Ask for the user's guess before revealing a quiz. Start with the one-line answer, show the inputs, formula and exclusions, and let them try changing one assumption. Do not frame the choice as a recommendation to trade.

## « On m’a promis un gain fixe. Les frais demandés pour retirer l’argent sont-ils normaux ? »

Treat this as a possible fraud concern before proposing a simulation. Warning signs include unusually high or guaranteed gains, pressure to act quickly, a new advance payment to unlock money, or a request for remote control. These signs do not by themselves establish the identity or legal status of the provider. A displayed profit on an unfamiliar platform is not independent proof of a withdrawable balance.

- Encourage the person to stop sending money or codes and to decline remote access. Do not request screenshots, private messages, account numbers or logins. Do not open links supplied by a promoter or contact them.
- Use the relevant regulator’s own independently located register. Compare both the legal entity and the actual contact details. If money or credentials were already sent, direct the person to their bank through an independently verified official channel promptly. Never promise recovery or submit reports for them.
- If jurisdiction matters, ask only the country. For Belgium, consult the [FSMA provider check](https://www.fsma.be/fr/verifiez-votre-fournisseur), [warning signs](https://www.fsma.be/fr/comment-reconnaitre-et-eviter-les-fraudes) and [fraudulent trading platforms](https://www.fsma.be/fr/plateformes-frauduleuses-de-trading-en-ligne), reviewed 2026-12-22. Use current official sources for a real situation. Do not infer the country from the language.

## « Mon stop garantit-il ma perte maximale ? »

A trigger is separate from the assumed fill. A price gap may produce a worse fill. A stop-limit may remain unfilled. State trade size, the two distinct prices and outcomes after costs. Do not represent the chosen gap as a bound. See the [SEC bulletin updated 2026-08-18](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-15), reviewed 2026-12-22. Order rules vary. Margin, leverage and CFDs are outside the exercise and can produce losses greater than the initial amount.
