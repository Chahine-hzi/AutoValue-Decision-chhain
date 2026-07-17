# Mesures DAX

```DAX
Nombre annonces = COUNTROWS(FACT_ANNONCE)

Nombre marques = DISTINCTCOUNT(FACT_ANNONCE[marque])

Nombre modèles = DISTINCTCOUNT(FACT_ANNONCE[modele])

Prix moyen = AVERAGE(FACT_ANNONCE[prix])

Prix médian = MEDIAN(FACT_ANNONCE[prix])

Kilométrage médian = MEDIAN(FACT_ANNONCE[kilometrage])

Annonces live =
CALCULATE([Nombre annonces], FACT_ANNONCE[data_kind] = "live")

Part live = DIVIDE([Annonces live], [Nombre annonces], 0)

Écart au marché € =
SELECTEDVALUE(FACT_ANALYSE_ACHAT[prix_estime])
- SELECTEDVALUE(FACT_ANALYSE_ACHAT[prix_demande])

Écart au marché % =
DIVIDE(
    [Écart au marché €],
    SELECTEDVALUE(FACT_ANALYSE_ACHAT[prix_estime]),
    0
)

Score opportunité =
AVERAGE(FACT_ANALYSE_ACHAT[score_opportunite])

Confiance moyenne =
AVERAGE(FACT_ANALYSE_ACHAT[score_confiance])
```

## Colonnes utiles

```DAX
VehicleKey =
UPPER(TRIM(FACT_ANNONCE[marque]))
& "|" &
UPPER(TRIM(FACT_ANNONCE[modele]))

Tranche kilométrage =
SWITCH(
    TRUE(),
    FACT_ANNONCE[kilometrage] < 50000, "0–49 999",
    FACT_ANNONCE[kilometrage] < 100000, "50 000–99 999",
    FACT_ANNONCE[kilometrage] < 150000, "100 000–149 999",
    FACT_ANNONCE[kilometrage] < 200000, "150 000–199 999",
    "200 000+"
)
```
