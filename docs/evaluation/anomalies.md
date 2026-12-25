# Évaluation de la détection d'anomalies

Données : `seed_demo_data --months 18 --seed 42 --end-date 2026-12-24` ; 46 455 mouvements évalués, dont 670 mouvements d'anomalies injectées (vérité terrain `injected_anomalies.csv`, lue uniquement par `evaluate_models`).

Méthode : l'historique est noté comme le fait une première exécution — mois par mois, chaque mois avec des détecteurs ajustés sur les 12 mois saisis avant lui (aucun détecteur ne voit les mouvements qu'il juge). Les 30 premiers jours servent d'historique et ne sont pas notés. Un mouvement est compté détecté quand son score atteint le seuil.

## Résultats au seuil de l'application

| Méthode | Seuil | Signalés | Précision | Rappel | F1 | PR moyenne |
|---|---|--:|--:|--:|--:|--:|
| Règles seules | une règle se déclenche | 1169 | 56,4 % | 98,4 % | 0,717 | 0,566 |
| ML seul | score ≥ 0,50 | 341 | 29,9 % | 15,2 % | 0,202 | 0,164 |
| Ensemble | score ≥ seuil moyen | 1129 | 58,4 % | 98,4 % | 0,733 | 0,705 |

## Meilleur seuil (F1 maximal sur la courbe précision-rappel)

| Méthode | Seuil | Précision | Rappel | F1 |
|---|--:|--:|--:|--:|
| Règles seules | 0,680 | 60,1 % | 97,0 % | 0,742 |
| ML seul | 0,404 | 21,7 % | 26,9 % | 0,240 |
| Ensemble | 0,533 | 61,9 % | 93,3 % | 0,744 |

Le meilleur seuil est calculé avec la vérité terrain : c'est une borne de ce que la méthode peut atteindre, pas un réglage appliqué automatiquement. Les seuils de l'application restent ceux des paramètres du système.

![Courbes précision-rappel](img/anomalies_pr_curve.png)

## Rappel par type d'anomalie injectée (seuil de l'application)

| Type | Règles | ML | Ensemble |
|---|--:|--:|--:|
| Sortie anormalement élevée | 100,0 % | 12,0 % | 100,0 % |
| Rafale de mouvements | 100,0 % | 1,0 % | 100,0 % |
| Variation soudaine | 92,7 % | 18,2 % | 92,7 % |
| Ajustement important | 97,8 % | 67,4 % | 97,8 % |
| Ajustements répétés | 100,0 % | 15,7 % | 100,0 % |
| Pic de pertes | 93,6 % | 83,9 % | 93,6 % |
| Hors jours ou heures ouvrés | 97,5 % | 6,8 % | 97,5 % |

## Lecture des résultats

- Les règles trouvent presque toutes les anomalies injectées : chacune décrit un comportement précis (rafale, heure, ajustement, quantité) et l'explique en une phrase.
- Le ML seul est faible : ses variables décrivent un mouvement isolé, alors que la plupart des anomalies injectées (rafales, journées chargées, saisies de nuit) ne se voient qu'en contexte ou ressemblent, une à une, à des mouvements normaux. Il repère surtout les pertes et les ajustements inhabituels.
- L'ensemble garde le rappel des règles et classe mieux les signalements : à rappel égal, ses scores mettent les vraies anomalies devant (PR moyenne plus élevée), ce qui rend le niveau de risque utile pour trier les vérifications.
- Les faux positifs restants viennent surtout des journées de forte demande de produits à demande irrégulière et de grosses sorties réelles : ce sont les cas que la vérification (« Justifiée », « Fausse alerte ») sert à écarter, et qui sortent ensuite de l'entraînement.
- Les conditions « au moins 3 fois la sortie habituelle » (sortie élevée) et « au-dessus du jour le plus chargé des 12 mois précédents » (variation soudaine) ont été ajoutées après une première évaluation (précision des règles 22 %) : elles sont explicables pour l'utilisateur, mais ont été choisies en regardant ces données ; les chiffres ci-dessus sont donc optimistes pour une autre entreprise.
