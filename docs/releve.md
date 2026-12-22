# Relire un achat dans un CSV local

[Retour au guide](../README.fr.md) · [English instructions](#english) · [Confidentialité](../SECURITY.md)

**Aucun fichier à envoyer.** Le site fonctionne avec un exemple et des champs numériques. Il ne contient pas d’import. Le lecteur de CSV fonctionne uniquement dans le terminal, sur l’ordinateur qui détient le fichier. N’ouvre pas un relevé bancaire brut avec cet outil. Ne transmets rien à un assistant, à un ticket, à un site ni à un autre service.

## Premier essai sans fichier

Lance `python -B replay.py frais --demo-releve --details` depuis le laboratoire. Le programme utilise le texte fictif ci-dessous.

```csv
date;sens;quantite;prix_unitaire;devise;courtage;taxes;autres_frais;tarif
2026-12-21;ACHAT;10;50,00;EUR;2,00;0,00;1,00;SAXO-BE-BRU-BRONZE
```

Dix actions fictives à 50 €, compte et cotation EUR, aucun change. La taxe de 0 € est une valeur fictive explicite, sans présomption de régime fiscal. Le coût supplémentaire de 1 € illustre une charge inscrite une fois. Le [barème Saxo Belgique Bronze de Bruxelles](../.agents/skills/trade-replay/references/FEES.md) pour la revente en ligne porte la date d’effet du 1er octobre 2025, consultation du catalogue au 21 décembre 2026. Vérifier sa validité. Pour chaque valeur de revente, le courtage est le plus élevé de 2 € et de 0,08 % du montant brut. Le pas de 0,01 € par action est une hypothèse.

| Revente fictive | Brut | Coûts retenus | Net |
|---|---:|---:|---:|
| Même cours, 50,00 € | 0,00 € | 3 € à l’entrée + 2 € à la sortie | −5,00 € |
| Un centime sous le seuil, 50,49 € | 4,90 € | 5,00 € | −0,10 € |
| Premier prix sans perte, 50,50 € | 5,00 € | 5,00 € | 0,00 € |

Le débit de 503 € égale `10 × 50 + 2 + 0 + 1`. À cours inchangé, la revente rapporte `10 × 50 − 2 = 498 €`. Le point mort demande ici `5 ÷ 500 × 100 = 1 %` de hausse brute. Si la valeur tombe à zéro sans revente ni récupération, la perte serait de 503 €. La fiscalité personnelle et les charges de sortie autres que le courtage ne sont pas modélisées. Le résultat ne prédit rien.

## Lire seulement une copie anonyme et conforme

1. Pour tester, copie **les deux lignes fictives** ci-dessus dans un fichier texte UTF-8 nommé `essai.csv` dans un dossier privé non synchronisé, hors du dépôt. Remplace le chemin ci-dessous par celui de ce fichier et conserve les guillemets. N’utilise ni nom, ni numéro de compte, ni identifiant de transaction, ni symbole ou commentaire.
2. Exécute `python -B replay.py frais --releve "chemin/essai.csv" --ligne 2 --details`. Dans le skill seul, remplace `replay.py` par `scripts/run.py`.
3. L’en-tête occupe la ligne 1. Pour plusieurs achats, indique une seule ligne avec `--ligne`. Le programme ne rapproche pas les reventes, ne reconstitue pas le portefeuille et ne déduit pas le nombre de titres encore détenus. Un fichier contenant une vente est refusé.

| Champ | Valeur attendue |
|---|---|
| `date` | Date de l’achat, AAAA-MM-JJ, non future. |
| `sens` | ACHAT ou BUY. Une seule opération au comptant par ligne. |
| `quantite` et `prix_unitaire` | Nombre entier d’actions positif et cours positif en euros, au centime au plus. |
| `devise` | EUR pour le compte et le cours. |
| `courtage`, `taxes`, `autres_frais` | Montants totaux en euros de l’achat, positifs ou nuls, deux décimales au plus. Chaque montant apparaît une seule fois. Un blanc ou un taux ne vaut pas zéro. Un coût inconnu impose d’arrêter le calcul. |
| `tarif` | Code de la grille de revente en ligne dans le [catalogue](../.agents/skills/trade-replay/assets/fee-book.json). Vérifier que la formule, la place et la devise sont les bonnes. La commande `python -B replay.py fees --asset equity --quote EUR` montre aussi des grilles insuffisamment datées qui seront refusées. |

Le fichier peut comporter un indicateur UTF-8 BOM. Séparateur point-virgule ou virgule, décimales avec point ou virgule. Utilise des guillemets autour des décimales avec virgule si le séparateur est aussi une virgule. Garde l’ordre et les neuf colonnes, sans lignes vides, formules, séparateur de milliers, signe ou colonne libre. Maximum 200 achats et 128 Kio.

**Dates distinctes.** Le fichier est la source des frais déjà payés à la date de l’achat. Le barème ne les remplace jamais. Par défaut, la date de référence de la revente fictive est la plus récente entre la date de consultation consignée et celle de l’achat. Une date explicite avec `--date AAAA-MM-JJ` ne peut précéder aucune des deux. Un tarif à réviser est signalé, sans vérification en temps réel. Un tarif expiré ou non daté est refusé.

**Si la lecture est refusée**, vérifie le modèle sur un extrait fictif dans un dossier local autorisé ou utilise `--demo-releve` sans fichier. Ne désactive pas les protections. Les chemins réseau explicites, liens, dossiers synchronisés reconnus et fichiers non ordinaires sont exclus. Les montages réseau et outils de synchronisation inconnus ne sont pas tous détectables. La commande ne crée ni journal ni copie. Le chemin saisi peut rester dans l’historique du terminal. Utilise un nom et un chemin anonymes.

## English

Use `python -B replay.py fee-check --statement-demo --details` for the built-in synthetic CSV. Use `python -B replay.py fee-check --statement "path/sample.csv" --row 2 --details` for a local anonymous extract only. Do not send the file to the website, assistant or issue tracker. Keep it outside shared or synced locations. The English header below is also accepted.

```csv
date,side,quantity,unit_price,currency,commission,taxes,other_fees,tariff
2026-12-21,BUY,10,50.00,EUR,2.00,0.00,1.00,SAXO-BE-BRU-BRONZE
```

UTF-8, no extra columns, one independent cash purchase per row, positive whole shares, same EUR account and quote. Enter amounts in euros to two decimal places. Do not enter a percentage, leave a charge blank or substitute zero for an unknown. The first purchase is row 2. Choose one row explicitly if several are present. Maximum 200 rows of purchases and 128 KiB. No PDF, network share, linked file, sale, account identity or portfolio reconstruction.

The CSV supplies all entry costs. Only the hypothetical resale commission comes from dated terms. The default resale date is the later of the consultation and recorded purchase dates. No personal tax rate is inferred. Exit taxes, execution differences and other costs remain outside the estimate. The €1 extra expense is fictional. Paths may remain in shell history. Use non-identifying locations.
