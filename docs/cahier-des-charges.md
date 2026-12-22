CAHIER DES CHARGES

Projet : SmartStock – Système intelligent de gestion et d’optimisation des stocks

1. Présentation générale du projet

SmartStock est une application web intelligente destinée à la gestion, à l’analyse et à l’optimisation des stocks des entreprises, commerces et petites organisations.

Le système permet de gérer les produits, les catégories, les fournisseurs ainsi que les mouvements d’entrée et de sortie des marchandises.

Au-delà de la gestion classique, SmartStock intègre des fonctionnalités avancées basées sur l’analyse des données et le Machine Learning. Ces fonctionnalités permettent de prévoir la demande future, d’optimiser les décisions de réapprovisionnement, de détecter les anomalies et de classer les produits selon leur importance.

L’objectif est de transformer les données de stock en informations utiles pour faciliter la prise de décision et améliorer la gestion des ressources.

2. Problématique

La gestion traditionnelle des stocks présente plusieurs difficultés :

* Difficulté à suivre précisément les quantités disponibles.
* Risque d’erreurs lors de l’enregistrement des entrées et sorties.
* Ruptures de stock et accumulation excessive de marchandises.
* Absence de prévision fiable des besoins futurs.
* Difficulté à déterminer le moment optimal de réapprovisionnement.
* Incapacité à détecter rapidement les mouvements inhabituels.
* Manque d’outils d’analyse pour identifier les produits les plus importants.
* Difficulté à prendre des décisions basées sur les données historiques.

SmartStock propose une solution intelligente permettant de répondre à ces problèmes grâce à l’automatisation, à l’analyse prédictive et aux techniques de détection des anomalies.

3. Objectifs du projet

Les principaux objectifs sont :

* Automatiser la gestion des produits et des stocks.
* Assurer la traçabilité des mouvements de stock.
* Réduire les erreurs de gestion.
* Détecter automatiquement les situations de stock faible ou de rupture.
* Analyser les données historiques des ventes et des mouvements.
* Prévoir la demande future des produits.
* Optimiser les quantités et les périodes de réapprovisionnement.
* Détecter les mouvements de stock inhabituels.
* Classer les produits selon leur valeur et leur comportement de consommation.
* Fournir des recommandations intelligentes pour améliorer les décisions de gestion.

4. Acteurs du système

Administrateur :

* Gérer les comptes utilisateurs.
* Ajouter, modifier et supprimer des produits.
* Gérer les catégories et les fournisseurs.
* Consulter l’ensemble des mouvements de stock.
* Consulter les statistiques et les rapports.
* Accéder aux prévisions et aux recommandations.
* Consulter les anomalies détectées.
* Gérer les paramètres du système.

Gestionnaire de stock :

* Consulter la liste des produits.
* Enregistrer les entrées et sorties de marchandises.
* Consulter les quantités disponibles.
* Recevoir les alertes de stock faible.
* Consulter les prévisions de demande.
* Consulter les recommandations de réapprovisionnement.
* Vérifier les mouvements inhabituels.
* Consulter les analyses des produits.

5. Besoins fonctionnels

5.1. Authentification et gestion des utilisateurs

* Connexion sécurisée.
* Déconnexion.
* Gestion des rôles et des autorisations.
* Modification des informations du compte.
* Protection de l’accès aux fonctionnalités selon le rôle de l’utilisateur.

5.2. Gestion des produits

* Ajouter un nouveau produit.
* Modifier les informations d’un produit.
* Supprimer un produit.
* Consulter la liste des produits.
* Rechercher un produit par son nom ou sa référence.
* Classer les produits par catégorie.
* Consulter les informations détaillées de chaque produit.

Chaque produit possède les informations suivantes :

* Identifiant.
* Nom du produit.
* Référence.
* Description.
* Catégorie.
* Prix unitaire.
* Quantité disponible.
* Seuil minimal de stock.
* Fournisseur associé.

5.3. Gestion des catégories

* Ajouter une catégorie.
* Modifier une catégorie.
* Supprimer une catégorie.
* Consulter les produits appartenant à une catégorie.

5.4. Gestion des fournisseurs

* Ajouter un fournisseur.
* Modifier les informations d’un fournisseur.
* Supprimer un fournisseur.
* Consulter la liste des fournisseurs.
* Associer les produits à leurs fournisseurs.
* Consulter l’historique des approvisionnements par fournisseur.

5.5. Gestion des mouvements de stock

Entrées de stock :

* Enregistrer les nouvelles quantités reçues.
* Enregistrer la date de réception.
* Associer l’entrée à un fournisseur.
* Mettre à jour automatiquement la quantité disponible.

Sorties de stock :

* Enregistrer les quantités retirées.
* Vérifier la disponibilité avant toute sortie.
* Mettre à jour automatiquement le stock.
* Enregistrer la date et le responsable de l’opération.
* Conserver l’historique des opérations.

5.6. Alertes automatiques de stock

* Détecter automatiquement les produits dont la quantité est inférieure ou égale au seuil minimal.
* Signaler les produits en rupture de stock.
* Identifier les produits nécessitant un réapprovisionnement.
* Afficher les alertes dans le tableau de bord.
* Permettre au gestionnaire de consulter l’historique des alertes.

5.7. Tableau de bord et statistiques

Le tableau de bord doit afficher :

* Nombre total de produits.
* Nombre de catégories.
* Nombre de fournisseurs.
* Valeur totale du stock.
* Nombre de produits en rupture.
* Nombre de produits en stock faible.
* Historique des dernières opérations.
* Graphiques représentant les mouvements de stock.
* Produits les plus demandés.
* Produits les moins demandés.
* Résumé des prévisions et des alertes intelligentes.

5.8. Gestion des rapports

* Consulter l’historique des entrées et sorties.
* Filtrer les mouvements par période.
* Générer des rapports sur l’état du stock.
* Analyser les performances des produits.
* Exporter les rapports au format PDF ou Excel.

6. Fonctionnalités intelligentes

6.1. AI Demand Forecasting – Prédiction de la demande

Cette fonctionnalité permettra d’analyser les données historiques afin de prévoir la demande future de chaque produit.

Fonctionnalités :

* Analyser l’historique des sorties et des ventes.
* Identifier les tendances de consommation.
* Étudier l’évolution de la demande selon les périodes.
* Prévoir les quantités susceptibles d’être demandées dans les prochains jours ou semaines.
* Présenter les prévisions sous forme de graphiques.
* Comparer les prévisions avec les données réelles lorsque celles-ci deviennent disponibles.

Résultat attendu :

Le système fournit une estimation de la demande future afin d’aider le gestionnaire à anticiper les besoins et à réduire les risques de rupture de stock.

6.2. Intelligent Replenishment Optimization – Optimisation du réapprovisionnement

Cette fonctionnalité exploitera les données historiques et les prévisions pour proposer des décisions de réapprovisionnement.

Fonctionnalités :

* Calculer le seuil de réapprovisionnement en tenant compte de la consommation et du délai de livraison.
* Estimer la quantité optimale à commander.
* Prendre en compte le stock disponible et les commandes en attente.
* Identifier les produits devant être réapprovisionnés en priorité.
* Proposer une date indicative de réapprovisionnement.
* Afficher des recommandations dans le tableau de bord.

Résultat attendu :

Le système recommande quand commander et quelle quantité acheter afin de réduire les ruptures de stock et le surstockage.

6.3. Advanced Anomaly Detection – Détection avancée des anomalies

Cette fonctionnalité analysera les mouvements de stock afin d’identifier les opérations inhabituelles ou suspectes.

Fonctionnalités :

* Détecter les sorties de quantités anormalement élevées.
* Identifier les mouvements répétitifs inhabituels.
* Détecter les variations importantes et inattendues du stock.
* Identifier les incohérences entre les quantités enregistrées et les quantités disponibles.
* Attribuer un niveau de risque aux anomalies détectées.
* Générer des alertes et conserver leur historique.
* Présenter les détails des opérations concernées pour vérification.

La détection pourra utiliser des méthodes statistiques et des algorithmes de Machine Learning adaptés aux données disponibles.

Résultat attendu :

Le système permet d’identifier rapidement les comportements inhabituels et d’aider le gestionnaire à vérifier les opérations concernées.

6.4. ABC/XYZ Inventory Analysis – Classification intelligente des produits

Cette fonctionnalité permettra de classer les produits selon leur importance économique et la régularité de leur demande.

Analyse ABC :

* Classe A : produits représentant une part importante de la valeur totale du stock ou de la consommation.
* Classe B : produits ayant une importance intermédiaire.
* Classe C : produits représentant une part relativement faible de la valeur totale.

Analyse XYZ :

* Classe X : produits dont la demande est relativement stable et prévisible.
* Classe Y : produits dont la demande présente des variations modérées.
* Classe Z : produits dont la demande est irrégulière et difficile à prévoir.

Fonctionnalités :

* Calculer la valeur de consommation des produits.
* Analyser la variabilité de la demande.
* Classer automatiquement les produits selon les catégories ABC et XYZ.
* Afficher les résultats dans un tableau ou une matrice.
* Identifier les produits nécessitant une surveillance particulière.
* Adapter les recommandations de gestion selon la classification obtenue.

Résultat attendu :

Le gestionnaire peut identifier les produits les plus importants et adapter sa stratégie de gestion et de réapprovisionnement à chaque catégorie.

7. Besoins non fonctionnels

* Sécurité : protection des comptes et des données des utilisateurs.
* Performance : affichage rapide des informations et des résultats d’analyse.
* Fiabilité : garantir la cohérence des quantités après chaque opération.
* Ergonomie : interface simple, claire et facile à utiliser.
* Maintenabilité : code organisé et facile à modifier.
* Compatibilité : application accessible depuis les navigateurs web modernes.
* Précision : les prévisions doivent être évaluées à partir des données disponibles.
* Traçabilité : conserver l’historique des opérations et des décisions importantes.

8. Technologies envisagées

Composant	Technologie
Langage de programmation	Python
Framework Backend	Django
Frontend	HTML, CSS, JavaScript
Base de données	SQLite
Interface utilisateur	Bootstrap
Analyse des données	Pandas, NumPy
Machine Learning	Scikit-learn
Prévision de la demande	Scikit-learn / méthodes statistiques
Détection des anomalies	Scikit-learn
Visualisation	Chart.js, Matplotlib
Gestion de versions	Git / GitHub

9. Modélisation des données

Les principales entités de la base de données sont :

* Utilisateur : informations du compte et rôle.
* Produit : informations détaillées sur les produits.
* Catégorie : classification des produits.
* Fournisseur : informations sur les fournisseurs.
* Mouvement de stock : enregistrement des entrées et sorties.
* Alerte : informations relatives aux alertes de stock.
* Anomalie : enregistrement des opérations inhabituelles détectées.
* Prévision : résultats des analyses et estimations de la demande future.
* Recommandation : propositions de réapprovisionnement.
* Classification produit : résultats des analyses ABC/XYZ.

Les relations entre ces entités seront définies lors de la conception de la base de données.

10. Contraintes du projet

* Le développement doit être réalisé principalement avec Python.
* L’application doit fonctionner dans un environnement web.
* Les opérations de stock doivent être enregistrées et vérifiables.
* Les utilisateurs doivent accéder uniquement aux fonctionnalités autorisées selon leur rôle.
* Les fonctionnalités intelligentes doivent utiliser les données historiques disponibles.
* Les prévisions doivent être présentées comme des estimations et non comme des valeurs garanties.
* Les performances des modèles doivent être évaluées avec des mesures adaptées.
* Les données utilisées pour les analyses doivent être suffisamment cohérentes et pertinentes.
* Le projet doit respecter les délais fixés dans le cadre du cours.

11. Livrables attendus

1. Cahier des charges.
2. Diagrammes UML (cas d’utilisation, classes et séquences).
3. Modèle de base de données.
4. Code source complet de l’application.
5. Interface web fonctionnelle.
6. Module de prédiction de la demande.
7. Module d’optimisation du réapprovisionnement.
8. Module de détection des anomalies.
9. Module de classification ABC/XYZ.
10. Tableau de bord statistique et intelligent.
11. Rapport de tests et d’évaluation des fonctionnalités intelligentes.
12. Documentation technique et guide utilisateur.
13. Présentation et démonstration du projet.

12. Planning prévisionnel

Phase	Activités
Phase 1	Analyse des besoins et rédaction du cahier des charges
Phase 2	Conception UML et modélisation de la base de données
Phase 3	Développement Backend avec Python et Django
Phase 4	Développement de l’interface utilisateur
Phase 5	Intégration de la gestion des produits, fournisseurs et mouvements
Phase 6	Développement du tableau de bord et des statistiques
Phase 7	Développement des modules intelligents : prédiction, optimisation, détection et classification
Phase 8	Tests, évaluation, correction des erreurs et validation
Phase 9	Documentation et présentation finale

13. Résultat attendu

Le résultat final sera une application web intelligente nommée SmartStock, destinée à la gestion et à l’optimisation des stocks.

Elle permettra de gérer les produits, les catégories, les fournisseurs et les mouvements de marchandises, tout en offrant des outils avancés d’analyse et d’aide à la décision.

Grâce à ses fonctionnalités de prédiction de la demande, d’optimisation du réapprovisionnement, de détection des anomalies et de classification ABC/XYZ, SmartStock aidera les gestionnaires à anticiper les besoins, à réduire les risques de rupture et à améliorer l’efficacité de la gestion des stocks.
