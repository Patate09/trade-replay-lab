# À qui servent les ateliers ?

Les exercices s’adressent à toute personne qui veut distinguer le mouvement d’un cours, la variation d’un compte et le résultat après frais. On entre par une question et on peut ensuite contrôler le détail dans le skill. La langue, l’âge et l’intermédiaire ne déterminent jamais la fiscalité d’une personne.

| Situation | Premier exercice fictif | Preuve de compréhension recherchée |
|---|---|---|
| Retour à l’équilibre | [Deux actions ou dix](https://patate09.github.io/trade-replay-lab/lab.html#rebound) | Pourquoi une baisse de 20 % suivie d’une hausse de 25 % laisserait-elle des frais dans les deux cas ? Expliquer l’effet du minimum sans déduire une quantité à choisir. |
| Première opération | [Achat et revente au même prix](https://patate09.github.io/trade-replay-lab/) | Distinguer les 500 € d’actions, les 502 € débités et les 498 € récupérés. |
| Versements sur un portefeuille | [Dépôt ou résultat ?](https://patate09.github.io/trade-replay-lab/lab.html#flows) | Retrouver la perte de 70 € et expliquer pourquoi l’indice et le compte peuvent évoluer différemment. |
| Achats réguliers | [Facturer chaque mois ou grouper](https://patate09.github.io/trade-replay-lab/lab.html#cadence) | Refaire le calcul du courtage et identifier les mois sans exposition. |
| Analyse du risque | [Stop, gap et fiscalité](https://patate09.github.io/trade-replay-lab/lab.html#trade) | Séparer le déclenchement du stop du prix exécuté et vérifier le besoin de trésorerie. |
| Portefeuille déjà constitué | [Choc sur plusieurs lignes](https://patate09.github.io/trade-replay-lab/lab.html#shock) | Distinguer une perte depuis le net actuel d’une baisse depuis le solde avant frais et contrôler les débits de revente. |
| Évaluation d’une méthode | [Clôtures et série de pertes](https://patate09.github.io/trade-replay-lab/lab.html#audit) | Expliquer la différence entre une fréquence brute, un résultat net et un test choisi après coup. |
| Enseignement et développement | [Fiche d’une page](https://patate09.github.io/trade-replay-lab/lab.html#worksheet), [corrigé](classroom.md) et [réutilisation du calcul](reuse.md) | Reproduire un résultat avec les hypothèses, sa source et une limite, sans données personnelles. |

Le [parcours en anglais](https://patate09.github.io/trade-replay-lab/lab-en.html#flows) utilise les mêmes exercices. Le nombre de devises disponibles ne mesure pas la couverture fiscale. Le calcul du portefeuille accepte 17 devises une à la fois. Les coûts déclarés d’une série en acceptent cinq. Le catalogue du vérificateur de courtage reste limité à 49 barèmes EUR datés, dont quatre à Bruxelles pour l’exercice de TOB. Les autres pays n’ont pas de profil fiscal automatique.

## Ce que les sources permettent de dire

Sources publiques lues le 22 décembre 2026. Les observations portent sur des populations différentes.

| Observation | Conséquence pour le parcours |
|---|---|
| En 2025, la [FSMA, communiqué du 10 septembre 2026](https://www.fsma.be/fr/news/legere-baisse-de-lactivite-des-investisseurs-au-cours-du-deuxieme-trimestre-2026) recense 83 000 particuliers belges ayant négocié des actions pour la première fois dans son périmètre. Leur âge médian est de 45 ans. [Le rapport, p. 6](https://www.fsma.be/sites/default/files/media/files/2026-09/2026_s1_retail_investor_dashboard.pdf#page=6) signale un élargissement de la collecte. | S’adresser aux adultes débutants de tous âges. Ces chiffres ne mesurent ni le nombre de francophones concernés ni la demande pour cet outil. |
| Au troisième trimestre 2024, la valeur médiane d’une transaction sur actions dans [l’étude de la FSMA, p. 4, publiée le 23 janvier 2025](https://www.fsma.be/sites/default/files/media/files/2025-01/2024_q3_retail_investor_dashboard.pdf#page=4) est de 1 527 €. | Les 500 € de l’exemple illustrent le poids d’un minimum sur un petit montant. Ce choix pédagogique ne fixe aucun budget conseillé. |
| [Wikifin, 24 avril 2026](https://www.wikifin.be/fr/epargner-et-investir/produits-dinvestissement/action/quels-sont-les-frais-lors-dinvestissements-en) distingue les commissions à l’achat et à la vente, les taxes et les autres frais. [Saxo Belgique, 10 juin 2026](https://www.help.saxo/hc/fr-be/articles/24133119654557-Commencez-vous-%C3%A0-investir-sans-pi%C3%A8ges) illustre le poids d’un minimum de courtage. | Afficher séparément le montant investi, le débit à l’achat et le résultat après les deux commissions. Écrire « courtage seul » près du seuil. |
| [Saxo Belgique, 20 juillet 2026](https://www.help.saxo/hc/fr-be/articles/33487567063325-O%C3%B9-puis-je-trouver-les-co%C3%BBts-estim%C3%A9s-et-les-imp%C3%B4ts-d-un-ordre) explique déjà comment son aperçu estime notamment commission, taxe boursière et écart entre les cours acheteur et vendeur. | Vérifier si on peut nommer le premier prix qui couvre le courtage, sans compte ni opération réelle. Le chiffrage complet du prestataire reste nécessaire. |

L’[alerte pédagogique de la SEC révisée le 18 août 2026](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-15) explique pourquoi le seuil de déclenchement peut différer du prix exécuté. Le [manuel de calcul du CFA Institute](https://www.gipsstandards.org/standards/gips-standards-for-asset-owners/gips-standards-handbook-for-asset-owners/) décrit le chaînage des sous-périodes. Ces sources justifient deux choix de calcul. Elles ne démontrent ni la demande pour le produit ni une conformité professionnelle.

## L’exemple à tester

« Si les 10 actions achetées 50 € chacune valent toujours 50 €, combien me reste-t-il après la revente ? »

Sur papier, pour le [barème Bruxelles Bronze de Saxo Belgique](../.agents/skills/trade-replay/references/FEES.md) daté du 1er octobre 2025 (prise d’effet), la consultation consignée dans le catalogue remonte au 21 décembre 2026. La date de fin est inconnue. Vérifier les conditions et le tarif actuel. L’article d’aide du 10 juin confirme le minimum et le taux à Bruxelles sans établir l’éligibilité de chaque compte.

Compte et cours en euros, sans change. Courtage par opération = `max(2 €, montant × 0,08 %)`. À l’achat, `10 × 50 € + 2 € = 502 €` sont nécessaires. Au même cours, `10 × 50 € − 2 € = 498 €` reviennent après la vente. La perte est donc de **4 €**.

| Quantité fictive, même prix unitaire | Montant hors frais | Premier prix par action couvrant le courtage au centime | Hausse totale | Hausse en % du montant hors frais |
|---|---:|---:|---:|---:|
| 10 | 500 € | 50,40 € | 4 € | 4 ÷ 500 = 0,80 % |
| 2 | 100 € | 52,00 € | 4 € | 4 ÷ 100 = 4,00 % |

Au seuil de chaque ligne, le minimum de 2 € s’applique aussi à la vente. Un centime de moins par action laisse respectivement une perte de 0,10 € et de 0,02 €. La comparaison change seulement la quantité pour expliquer le pourcentage. Une plus grande quantité expose davantage de capital à une baisse.

Le seuil couvre les seules commissions modélisées. Taxes, fiscalité personnelle, écart de prix, glissement et autres frais sont exclus. Les 4 € décrivent un prix inchangé. Si les dix actions perdent toute leur valeur sans récupération, le débit initial de 502 € est perdu dans ce scénario. Aucun de ces calculs ne prédit une évolution du cours.

## Vérifier la compréhension sans guider la réponse

**Hypothèse à éprouver.** Une personne débutante peut expliquer l’exemple en une minute, sans terminal et sans tutoriel. Présenter uniquement la démo des dix actions. Garder les réponses ci-dessous hors de sa vue.

1. « À 50 € à l’achat et à la revente, qu’est-ce qui sort de mon compte, qu’est-ce qui revient ? » 502 € sortent et 498 € reviennent, soit 4 € de perte.
2. « À quel prix est-ce que je couvre les commissions ? Pour toute la quantité, ça fait combien ? » Le seuil est de 50,40 € par action, soit 0,40 € de plus par action ou 4 € au total, donc 0,80 % de 500 €.
3. « À ce prix, tous les frais sont-ils couverts ? Est-ce que je risque seulement 4 € ? » Les taxes et autres frais peuvent encore peser. Une baisse peut coûter davantage.

Pour un premier essai avec cinq adultes volontaires, viser au moins quatre réponses individuelles entièrement correctes aux trois questions, en une minute par personne, sans aide. Toute confusion entre seuil et gain garanti, ou entre perte à cours inchangé et perte maximale, impose de revoir le texte. Ce petit essai ne permettrait pas d’estimer une part de marché.

Aucun test humain ni usage externe n’est revendiqué ici. Avant tout contact, demander l’accord de l’auteur. Avec l’accord des volontaires, ne compter que les réponses correctes par question. Ne demander ni nom, ni montant réel, ni fichier. [Règles de contribution](../CONTRIBUTING.md).
