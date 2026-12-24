# Diagrammes de cas d'utilisation — SmartStock

> Livrable n° 2 du cahier des charges (§11) — diagrammes UML de cas d'utilisation.
> Chaque cas porte un identifiant `UC-xx` repris dans `docs/requirements-traceability.md`.
> Les endpoints cités sont ceux de `docs/api/endpoints.md` (base `/api/v1/`), les pages
> celles de `frontend/CLAUDE.md`.

| Vue | Contenu | Rendu |
|---|---|---|
| 1 | Gestionnaire de stock | [`img/uc-manager.svg`](img/uc-manager.svg) |
| 2 | Administrateur | [`img/uc-admin.svg`](img/uc-admin.svg) |
| 3 | Système (traitements automatiques) | [`img/uc-system.svg`](img/uc-system.svg) |

Acteurs (cahier §4) :

- **Gestionnaire de stock** (`role = MANAGER`) : opérations quotidiennes de stock, achats et vérification des analyses.
- **Administrateur** (`role = ADMIN`) : **spécialise** le Gestionnaire (généralisation UML) — il peut faire tout ce que fait le Gestionnaire, plus la gestion du référentiel, des comptes, des paramètres, du journal et le lancement des analyses.
- **Planificateur** (Celery beat) et **Système** : acteurs secondaires non humains pour les traitements automatiques (alertes, analyses nocturnes, mise à jour des valeurs réelles).

Notation : acteur = rectangle grisé ; cas d'utilisation = ovale ; `«include»` = étape toujours exécutée ; `«extend»` = étape optionnelle ou conditionnelle ; flèche pleine à tête creuse = généralisation.

---

## 1. Gestionnaire de stock

<!-- diagram: uc-manager -->
```mermaid
flowchart LR
    classDef actor fill:#e4e4e7,stroke:#3f3f46,stroke-width:1px,color:#18181b,font-weight:bold
    classDef uc fill:#ffffff,stroke:#0f766e,stroke-width:1px,color:#18181b
    classDef inc fill:#f0fdfa,stroke:#0f766e,stroke-dasharray:4 3,color:#18181b

    G["Gestionnaire de stock"]:::actor

    subgraph S1["Compte — §5.1"]
        UC01(["UC-01 Se connecter"]):::uc
        UC02(["UC-02 Se déconnecter"]):::uc
        UC03(["UC-03 Modifier son compte"]):::uc
        UC04(["UC-04 Changer son mot de passe"]):::uc
    end

    subgraph S2["Catalogue — §5.2 à §5.4 (lecture)"]
        UC07(["UC-07 Rechercher et filtrer les produits"]):::uc
        UC08(["UC-08 Consulter la fiche produit et les quantités disponibles"]):::uc
        UC10(["UC-10 Consulter les produits d'une catégorie"]):::uc
        UC12(["UC-12 Consulter les fournisseurs et l'historique d'approvisionnement"]):::uc
    end

    subgraph S3["Stock et achats — §5.5, §6.2"]
        UC13(["UC-13 Enregistrer une entrée"]):::uc
        UC14(["UC-14 Enregistrer une sortie"]):::uc
        UC15(["UC-15 Enregistrer un ajustement"]):::uc
        UC16(["UC-16 Consulter l'historique des mouvements"]):::uc
        UC17(["UC-17 Créer, modifier ou annuler une commande fournisseur (plusieurs lignes)"]):::uc
        UC18(["UC-18 Réceptionner une commande, quantité par ligne"]):::uc
        INC1(["Vérifier la disponibilité"]):::inc
        INC2(["Mettre à jour le stock et les alertes"]):::inc
        EXT1(["Réception partielle"]):::inc
    end

    subgraph S4["Suivi — §5.6 à §5.8"]
        UC19(["UC-19 Consulter les alertes et leur historique"]):::uc
        UC20(["UC-20 Clôturer une alerte de changement de classe"]):::uc
        UC21(["UC-21 Consulter le tableau de bord"]):::uc
        UC22(["UC-22 Générer et exporter un rapport"]):::uc
        UC34(["UC-34 Consulter les notifications"]):::uc
        EXT2(["Exporter en PDF ou Excel"]):::inc
    end

    subgraph S5["Analyses intelligentes — §6"]
        UC23(["UC-23 Consulter les prévisions de demande"]):::uc
        UC24(["UC-24 Consulter les recommandations"]):::uc
        UC25(["UC-25 Créer les commandes depuis des recommandations"]):::uc
        UC26(["UC-26 Ignorer une recommandation"]):::uc
        UC27(["UC-27 Consulter les anomalies"]):::uc
        UC28(["UC-28 Vérifier une anomalie"]):::uc
        UC29(["UC-29 Consulter la classification ABC/XYZ"]):::uc
        UC30(["UC-30 Consulter l'historique des analyses"]):::uc
    end

    G --- UC01 & UC02 & UC03 & UC04
    G --- UC07 & UC08 & UC10 & UC12
    G --- UC13 & UC14 & UC15 & UC16 & UC17 & UC18
    G --- UC19 & UC20 & UC21 & UC22 & UC34
    G --- UC23 & UC24 & UC25 & UC26 & UC27 & UC28 & UC29 & UC30

    UC14 -.->|«include»| INC1
    UC15 -.->|«include»| INC1
    UC13 -.->|«include»| INC2
    UC14 -.->|«include»| INC2
    UC15 -.->|«include»| INC2
    UC18 -.->|«include»| UC13
    EXT1 -.->|«extend»| UC18
    EXT2 -.->|«extend»| UC22
    UC25 -.->|«include»| UC17
    UC28 -.->|«include»| UC27
```

---

## 2. Administrateur

L'Administrateur hérite de tous les cas du Gestionnaire (vue 1) ; la vue ne montre que les
cas qui lui sont **réservés**. Les besoins du cahier §4 « Consulter l'ensemble des
mouvements », « Consulter les statistiques et les rapports », « Accéder aux prévisions et
aux recommandations » et « Consulter les anomalies détectées » sont couverts par l'héritage
(UC-16, UC-21, UC-22, UC-23, UC-24, UC-27).

<!-- diagram: uc-admin -->
```mermaid
flowchart LR
    classDef actor fill:#e4e4e7,stroke:#3f3f46,stroke-width:1px,color:#18181b,font-weight:bold
    classDef uc fill:#ffffff,stroke:#0f766e,stroke-width:1px,color:#18181b
    classDef inc fill:#f0fdfa,stroke:#0f766e,stroke-dasharray:4 3,color:#18181b

    A["Administrateur"]:::actor
    G["Gestionnaire de stock"]:::actor
    A ==>|généralisation| G

    subgraph S1["Comptes — §4, §5.1"]
        UC05(["UC-05 Gérer les comptes utilisateurs"]):::uc
        UC05a(["Créer un compte et attribuer un rôle"]):::inc
        UC05b(["Désactiver un compte"]):::inc
        UC05c(["Réinitialiser un mot de passe"]):::inc
    end

    subgraph S2["Référentiel — §5.2 à §5.4"]
        UC06(["UC-06 Ajouter, modifier, supprimer un produit"]):::uc
        UC09(["UC-09 Ajouter, modifier, supprimer une catégorie"]):::uc
        UC11(["UC-11 Ajouter, modifier, supprimer un fournisseur"]):::uc
        INC3(["Archiver si un historique existe"]):::inc
        INC4(["Associer le produit à son fournisseur et à sa catégorie"]):::inc
        EXT3(["Saisir un stock initial"]):::inc
    end

    subgraph S3["Système — §4, §6, §7"]
        UC31(["UC-31 Lancer une analyse"]):::uc
        UC32(["UC-32 Gérer les paramètres du système"]):::uc
        UC33(["UC-33 Consulter le journal d'audit"]):::uc
    end

    A --- UC05 & UC06 & UC09 & UC11 & UC31 & UC32 & UC33

    UC05a -.->|«extend»| UC05
    UC05b -.->|«extend»| UC05
    UC05c -.->|«extend»| UC05
    UC06 -.->|«include»| INC4
    UC06 -.->|«include»| INC3
    UC09 -.->|«include»| INC3
    UC11 -.->|«include»| INC3
    EXT3 -.->|«extend»| UC06
```

---

## 3. Système (traitements automatiques)

<!-- diagram: uc-system -->
```mermaid
flowchart LR
    classDef actor fill:#e4e4e7,stroke:#3f3f46,stroke-width:1px,color:#18181b,font-weight:bold
    classDef uc fill:#ffffff,stroke:#0f766e,stroke-width:1px,color:#18181b

    P["Planificateur (Celery beat)"]:::actor
    SYS["Système (services métier)"]:::actor
    A["Administrateur"]:::actor

    UC35(["UC-35 Ouvrir et résoudre les alertes de stock faible / rupture"]):::uc
    UC36(["UC-36 Exécuter toutes les analyses chaque nuit à 02:00"]):::uc
    UC37(["UC-37 Renseigner la demande réelle des semaines écoulées"]):::uc
    UC38(["UC-38 Signaler le changement de classe d'un produit A"]):::uc
    UC39(["UC-39 Journaliser chaque opération et décision"]):::uc
    UC31(["UC-31 Lancer une analyse"]):::uc

    SYS --- UC35 & UC38 & UC39
    P --- UC36 & UC37
    A --- UC31
    UC36 -.->|«include»| UC38
    UC31 -.->|«include»| UC38
```

---

## 4. Description des cas d'utilisation

Acteurs : **G** = Gestionnaire (et donc aussi Administrateur), **A** = Administrateur seul, **S** = Système / Planificateur.

| ID | Cas d'utilisation | Acteur | Cahier | Endpoint(s) | Page |
|---|---|:-:|---|---|---|
| UC-01 | Se connecter (email + mot de passe, limitation des tentatives) | G | §5.1 | `POST auth/login/` (via BFF `/api/auth/login`) | `/connexion` |
| UC-02 | Se déconnecter (révocation du jeton de rafraîchissement) | G | §5.1 | `POST auth/logout/` (via BFF `/api/auth/logout`) | menu utilisateur |
| UC-03 | Modifier son compte (prénom, nom, téléphone) | G | §5.1 | `GET/PATCH auth/me/` | `/compte` |
| UC-04 | Changer son mot de passe | G | §5.1, §7 | `POST auth/change-password/` | `/compte` |
| UC-05 | Gérer les comptes utilisateurs : créer, modifier le rôle, désactiver, réinitialiser le mot de passe | A | §4, §5.1 | `users/`, `users/{id}/`, `users/{id}/set-password/` | `/utilisateurs` |
| UC-06 | Ajouter, modifier, supprimer (archiver) un produit | A | §5.2, §5.4 | `POST/PATCH/DELETE products/…` | `/produits/nouveau`, `/produits/[id]/modifier` |
| UC-07 | Consulter, rechercher (nom, référence) et filtrer (catégorie, fournisseur, état du stock, classe) les produits | G | §5.2 | `GET products/` | `/produits` |
| UC-08 | Consulter la fiche produit : informations, quantité disponible, statut, analyses | G | §4, §5.2 | `GET products/{id}/`, `products/{id}/insights/`, `products/{id}/stock-history/` | `/produits/[id]` |
| UC-09 | Ajouter, modifier, supprimer (archiver) une catégorie | A | §5.3 | `POST/PATCH/DELETE categories/…` | `/categories` |
| UC-10 | Consulter les produits d'une catégorie | G | §5.3 | `GET categories/{id}/products/` | `/categories` |
| UC-11 | Ajouter, modifier, supprimer (archiver) un fournisseur | A | §5.4 | `POST/PATCH/DELETE suppliers/…` | `/fournisseurs` |
| UC-12 | Consulter les fournisseurs, leurs produits, l'historique d'approvisionnement et le délai mesuré | G | §5.4 | `GET suppliers/`, `suppliers/{id}/supply-history/`, `suppliers/{id}/lead-time-stats/` | `/fournisseurs`, `/fournisseurs/[id]` |
| UC-13 | Enregistrer une entrée (quantité, date de réception, fournisseur) | G | §5.5 | `POST movements/` (`IN`) | panneau « Enregistrer un mouvement » (en-tête, fiche produit, ⌘K) |
| UC-14 | Enregistrer une sortie (quantité, motif, date, responsable) après vérification de la disponibilité | G | §5.5 | `POST movements/` (`OUT`) | panneau « Enregistrer un mouvement » (en-tête, fiche produit, ⌘K) |
| UC-15 | Enregistrer un ajustement commenté (correction d'erreur) | G | §5.5, §7 | `POST movements/` (`ADJUSTMENT`) | panneau « Enregistrer un mouvement » |
| UC-16 | Consulter l'historique des mouvements, filtrer par période, type, motif, produit, utilisateur | G | §4, §5.5, §5.8 | `GET movements/` | `/mouvements` |
| UC-17 | Créer, modifier, annuler une commande fournisseur à plusieurs lignes (produits du même fournisseur) | G | §6.2 | `purchase-orders/`, `purchase-orders/{id}/`, `purchase-orders/{id}/cancel/` | `/commandes`, `/commandes/[id]` |
| UC-18 | Réceptionner une commande : une quantité par ligne, totalement ou partiellement | G | §5.5, §6.2 | `POST purchase-orders/{id}/receive/` | `/commandes/[id]` |
| UC-19 | Consulter les alertes ouvertes et leur historique | G | §4, §5.6 | `GET alerts/` | `/alertes` |
| UC-20 | Clôturer une alerte de changement de classe | G | §5.6, §6.4 | `POST alerts/{id}/resolve/` | `/alertes` |
| UC-21 | Consulter le tableau de bord (KPI, graphiques, dernières opérations, plus / moins demandés, résumé intelligent) | G | §4, §5.7, §6.2 | `dashboard/summary/`, `dashboard/movements-chart/`, `dashboard/top-products/` | `/tableau-de-bord` |
| UC-22 | Générer un rapport (état du stock, performance, mouvements) et l'exporter en PDF ou Excel | G | §4, §5.8 | `reports/*?format=json\|pdf\|xlsx` | `/rapports` |
| UC-23 | Consulter les prévisions de demande (graphique, intervalle, prévision vs réel, modèle, tendance) | G | §4, §6.1 | `analytics/forecasts/`, `…/overview/`, `…/by-product/{id}/` | `/previsions`, `/previsions/[productId]` |
| UC-24 | Consulter les recommandations de réapprovisionnement (priorité, quantité, date, coût, simulation) | G | §4, §6.2 | `analytics/recommendations/`, `…/summary/`, `…/{id}/` | `/reapprovisionnement` |
| UC-25 | Créer les commandes depuis une sélection de recommandations (une commande par fournisseur, une ligne par recommandation) | G | §6.2 | `POST analytics/recommendations/create-orders/` | `/reapprovisionnement` (sélection), `/produits/[id]` et `/alertes` (une seule) |
| UC-26 | Ignorer une recommandation (avec motif) | G | §6.2, §7 | `POST analytics/recommendations/{id}/dismiss/` | `/reapprovisionnement` |
| UC-27 | Consulter les anomalies (par risque, statut, type) et leur détail | G | §4, §6.3 | `GET analytics/anomalies/`, `…/{id}/` | `/anomalies`, `/anomalies/[id]` |
| UC-28 | Vérifier une anomalie : confirmée, justifiée, fausse alerte, avec commentaire | G | §4, §6.3 | `POST analytics/anomalies/{id}/review/` | `/anomalies/[id]` |
| UC-29 | Consulter la classification ABC/XYZ (matrice, Pareto, tableau, conseils, changements) | G | §4, §6.4 | `analytics/classifications/`, `…/matrix/`, `…/pareto/` | `/classification` |
| UC-30 | Consulter l'historique et l'état des analyses | G | §7 | `GET analytics/runs/`, `…/{id}/` | `/analyses` |
| UC-31 | Lancer une analyse (un module ou toutes) | A | §6, §7 | `POST analytics/runs/` | `/analyses` |
| UC-32 | Gérer les paramètres du système (seuils ABC/XYZ, taux de service, coûts, budget, horizon, seuils d'anomalies, analyse nocturne) | A | §4 | `GET/PATCH settings/` | `/parametres` |
| UC-33 | Consulter le journal d'audit | A | §7 | `GET audit-logs/` | `/journal` |
| UC-34 | Consulter les notifications (alertes ouvertes, anomalies à risque élevé) | G | §4, §5.6, §6.3 | `GET notifications/summary/` | cloche de l'en-tête |
| UC-35 | Ouvrir / résoudre automatiquement les alertes `LOW_STOCK` et `OUT_OF_STOCK` | S | §5.6 | effet de `POST movements/` et `…/receive/` | — |
| UC-36 | Exécuter la chaîne `ALL` chaque nuit si `nightly_analytics_enabled` | S | §6, §7 | tâche Celery `nightly_analytics` | — |
| UC-37 | Renseigner `actual_qty` des prévisions dont la semaine est écoulée | S | §6.1 | tâche Celery `backfill_forecast_actuals` | — |
| UC-38 | Ouvrir une alerte `CLASS_CHANGE` quand un produit A change de classe | S | §6.4 | effet de l'étape `ABC_XYZ` | — |
| UC-39 | Écrire une entrée `AuditLog` dans la transaction de chaque écriture | S | §7, §10 | toutes les écritures | — |

## 5. Scénarios détaillés des cas principaux

**UC-14 Enregistrer une sortie** (séquence détaillée : `sequences.md` § 2)
- Préconditions : utilisateur connecté, produit actif.
- Scénario nominal : le gestionnaire ouvre le panneau « Sortie », choisit le produit (stock affiché), saisit la quantité (« Disponible : 42 », « Stock après opération : 34 »), le motif et la date ; l'API verrouille la ligne produit, vérifie la disponibilité, crée le mouvement, met à jour la quantité, réévalue les alertes et journalise ; un toast confirme.
- Alternative : quantité > disponible → 409 « Stock insuffisant : 42 unités disponibles, 50 demandées. », rien n'est enregistré.
- Postconditions : `Product.quantity` = somme des mouvements ; alerte ouverte si `quantity <= min_threshold`.

**UC-18 Réceptionner une commande** (`sequences.md` § 3)
- Préconditions : commande `PENDING` ou `PARTIALLY_RECEIVED`.
- Nominal : pour chaque ligne, saisie de la quantité reçue (préremplie avec le reste) et de la date ; un mouvement `IN` par ligne reçue, `quantity_received` incrémentée ; statut recalculé à partir des lignes : `PARTIALLY_RECEIVED`, ou `RECEIVED` avec `received_at` quand toutes les lignes sont complètes.
- Alternative : quantité > reste d'une ligne → 400 ; commande déjà reçue ou annulée → 409.

**UC-25 Créer les commandes depuis des recommandations** (`sequences.md` § 6)
- Préconditions : recommandations `OPEN` de la dernière exécution réussie.
- Nominal : l'utilisateur coche des recommandations et clique « Créer les commandes » ; un récapitulatif groupé par fournisseur permet d'ajuster quantités et coûts ; une commande `PENDING` est créée par fournisseur, avec une ligne par recommandation, et les recommandations passent à `ORDERED`, le tout dans une transaction.
- Alternative : une recommandation déjà traitée ou périmée → 409, aucune commande créée.

**UC-28 Vérifier une anomalie** (`sequences.md` § 5)
- Nominal : lecture de l'explication, des facteurs et du mouvement ; choix du statut et commentaire (obligatoire pour « Justifiée » et « Fausse alerte ») ; journalisation ; ces mouvements sont exclus de l'entraînement suivant.

**UC-31 Lancer une analyse** (`sequences.md` § 4)
- Nominal : l'administrateur choisit le module ; l'API répond 202 avec l'identifiant de l'exécution ; la page interroge le statut toutes les 2 s jusqu'à `SUCCESS` ou `FAILED`.
- Alternative : exécution du même module déjà active → 409 ; un Gestionnaire reçoit 403.
