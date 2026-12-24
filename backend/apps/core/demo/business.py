"""The demo company: a general-goods wholesaler in Nouakchott.

Everything here is invented but plausible: suppliers, contacts, +222 numbers, product
names, references and MRU prices. Each product carries how its demand behaves, so the
analytics modules meet every demand profile on real-looking data.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from apps.accounts.management.commands.create_demo_accounts import DemoAccount
from apps.accounts.models import Role

COMPANY_NAME = "Comptoir Ennour"


class Profile(StrEnum):
    """How a product's daily demand behaves."""

    SMOOTH = "smooth"  # every day, little spread
    TRENDING = "trending"  # every day, rising or falling over the period
    ERRATIC = "erratic"  # every day, large spread
    INTERMITTENT = "intermittent"  # some days only, regular size
    LUMPY = "lumpy"  # some days only, very variable size
    DEAD = "dead"  # sold at the start, then nothing for months


class Season(StrEnum):
    """Which part of the year lifts a product's demand (see ``calendar``)."""

    RAMADAN = "ramadan"  # stocking up before and during Ramadan
    TABASKI = "tabaski"  # the weeks before Tabaski (Eid al-Adha)
    RAMADAN_TABASKI = "ramadan_tabaski"
    DATES = "dates"  # dates: strong Ramadan peak, low the rest of the year
    SUMMER = "summer"  # hot season, June to September
    SUMMER_STRONG = "summer_strong"  # fans: almost nothing in winter
    SUMMER_RAMADAN = "summer_ramadan"
    BACK_TO_SCHOOL = "back_to_school"  # school year starts in October
    EID = "eid"  # henna and incense before both Eids


class Loss(StrEnum):
    """Ordinary losses of a product (breakage or expiry), not anomalies."""

    BREAKAGE = "breakage"
    EXPIRY = "expiry"


@dataclass(frozen=True)
class CategoryData:
    key: str
    name: str
    description: str


@dataclass(frozen=True)
class SupplierData:
    key: str
    name: str
    contact_person: str
    phone: str
    email: str
    address: str
    lead_time_days: int  # declared on the supplier record
    reliability: float  # share of deliveries on or before the promised day
    lead_std: float  # spread of the delay, in days, when a delivery is late


@dataclass(frozen=True)
class ProductData:
    reference: str
    name: str
    category: str
    supplier: str
    price: Decimal
    profile: Profile
    base: float  # mean units sold per working day, before season and trend
    ticket: float = 2.0  # mean units per sale (one customer order)
    pack: int = 10  # orders are placed in multiples of this quantity
    season: Season | None = None
    trend: float = 1.0  # demand multiplier at the end of the period (1.0 at the start)
    loss: Loss | None = None
    internal: bool = False  # also used by the warehouse itself (INTERNAL_USE)
    description: str = ""


CATEGORIES = (
    CategoryData("ALI", "Alimentation", "Denrées de base, thé et café vendus en gros."),
    CategoryData("BOI", "Boissons", "Eaux minérales, jus et boissons gazeuses."),
    CategoryData("HYG", "Hygiène", "Savons, soins dentaires, couches et papier."),
    CategoryData("ENT", "Entretien", "Produits ménagers et d'entretien des locaux."),
    CategoryData("BUR", "Fournitures de bureau", "Papeterie et petit matériel de bureau."),
    CategoryData("ELE", "Électronique", "Piles, éclairage, chargeurs et petit électroménager."),
    CategoryData("QUI", "Quincaillerie", "Outillage, emballage et petite quincaillerie."),
    CategoryData("COS", "Cosmétiques", "Soins du corps, henné et encens."),
)

SUPPLIERS = (
    SupplierData(
        "SAHEL",
        "Sahel Distribution SARL",
        "Mohamed Lemine Ould Ahmed",
        "+22245251812",
        "commandes@saheldistribution.mr",
        "Zone industrielle, Ksar, Nouakchott",
        5,
        0.88,
        1.5,
    ),
    SupplierData(
        "ATLANTIQUE",
        "Comptoir Atlantique Import-Export",
        "Sidi Mohamed Ould Cheikh",
        "+22245297340",
        "achats@comptoir-atlantique.mr",
        "Port autonome de Nouakchott, zone franche",
        14,
        0.68,
        4.0,
    ),
    SupplierData(
        "OASIS",
        "Oasis Dattes de l'Adrar",
        "El Hacen Ould Mohamed Salem",
        "+22246650213",
        "contact@oasis-adrar.mr",
        "Route de l'Adrar, Atar",
        6,
        0.82,
        2.0,
    ),
    SupplierData(
        "CHINGUETTI",
        "Maison du Thé de Chinguetti",
        "Brahim Ould Sidi",
        "+22236218845",
        "ventes@maisonduthe.mr",
        "Marché Capitale, Tevragh Zeina, Nouakchott",
        10,
        0.78,
        3.0,
    ),
    SupplierData(
        "TRARZA",
        "Eaux et Boissons du Trarza",
        "Aminetou Mint Ahmedou",
        "+22222417760",
        "service.client@eaux-trarza.mr",
        "Route de Rosso, km 12, Nouakchott",
        3,
        0.93,
        0.8,
    ),
    SupplierData(
        "HYGIENE",
        "Hygiène Plus Mauritanie",
        "Khadijetou Mint Mohamed",
        "+22244381902",
        "commandes@hygieneplus.mr",
        "Avenue Gamal Abdel Nasser, Nouakchott",
        7,
        0.82,
        2.5,
    ),
    SupplierData(
        "NETTOYAGE",
        "Nettoyage Pro Nouadhibou",
        "Yahya Ould Bah",
        "+22246773015",
        "contact@nettoyagepro.mr",
        "Zone industrielle, Nouadhibou",
        8,
        0.74,
        2.5,
    ),
    SupplierData(
        "PAPETERIE",
        "Papeterie Moderne de Nouakchott",
        "Moussa Diallo",
        "+22236512477",
        "contact@papeterie-moderne.mr",
        "Avenue Kennedy, Nouakchott",
        4,
        0.9,
        1.0,
    ),
    SupplierData(
        "TECHNO",
        "TechnoSahel Électronique",
        "Ahmed Salem Ould Bouh",
        "+22248907722",
        "import@technosahel.mr",
        "Marché Cinquième, Nouakchott",
        21,
        0.62,
        7.0,
    ),
    SupplierData(
        "ELMINA",
        "Quincaillerie El Mina",
        "Abdallahi Ould Ely",
        "+22222653348",
        "contact@quincaillerie-elmina.mr",
        "Carrefour Madrid, El Mina, Nouakchott",
        7,
        0.84,
        2.0,
    ),
)

P = Profile
S = Season
D = Decimal

PRODUCTS = (
    # Alimentation
    ProductData(
        "ALI-001",
        "Sucre en poudre, sac de 50 kg",
        "ALI",
        "SAHEL",
        D("1950"),
        P.SMOOTH,
        10,
        3,
        20,
        S.RAMADAN_TABASKI,
        description="Sucre blanc cristallisé.",
    ),
    ProductData(
        "ALI-002", "Riz brisé parfumé, sac de 25 kg", "ALI", "SAHEL", D("875"), P.SMOOTH, 14, 3, 20
    ),
    ProductData(
        "ALI-003",
        "Farine de blé, sac de 50 kg",
        "ALI",
        "SAHEL",
        D("1450"),
        P.SMOOTH,
        6,
        2,
        10,
        S.RAMADAN,
    ),
    ProductData(
        "ALI-004",
        "Pâtes spaghetti, carton de 20 × 500 g",
        "ALI",
        "SAHEL",
        D("520"),
        P.TRENDING,
        5,
        2,
        10,
        trend=1.5,
    ),
    ProductData(
        "ALI-005",
        "Semoule de couscous, sac de 25 kg",
        "ALI",
        "SAHEL",
        D("980"),
        P.SMOOTH,
        3,
        1.5,
        10,
        S.TABASKI,
    ),
    ProductData(
        "ALI-006",
        "Lentilles corail, sac de 25 kg",
        "ALI",
        "SAHEL",
        D("1150"),
        P.INTERMITTENT,
        1.2,
        4,
        5,
    ),
    ProductData(
        "ALI-007",
        "Huile végétale, bidon de 20 L",
        "ALI",
        "ATLANTIQUE",
        D("1380"),
        P.SMOOTH,
        8,
        2,
        20,
        S.RAMADAN_TABASKI,
    ),
    ProductData(
        "ALI-008",
        "Huile d'arachide, bouteille de 5 L",
        "ALI",
        "ATLANTIQUE",
        D("410"),
        P.ERRATIC,
        6,
        3,
        12,
        loss=Loss.BREAKAGE,
    ),
    ProductData(
        "ALI-009",
        "Lait en poudre, sac de 25 kg",
        "ALI",
        "ATLANTIQUE",
        D("4200"),
        P.TRENDING,
        1.8,
        1,
        5,
        trend=1.3,
    ),
    ProductData(
        "ALI-010",
        "Lait concentré sucré, carton de 48 × 397 g",
        "ALI",
        "ATLANTIQUE",
        D("1650"),
        P.SMOOTH,
        3,
        1.5,
        10,
        S.RAMADAN,
        loss=Loss.EXPIRY,
    ),
    ProductData(
        "ALI-011",
        "Concentré de tomate, carton de 48 × 70 g",
        "ALI",
        "ATLANTIQUE",
        D("690"),
        P.SMOOTH,
        4,
        2,
        10,
    ),
    ProductData(
        "ALI-012",
        "Dattes Deglet Nour, carton de 5 kg",
        "ALI",
        "OASIS",
        D("650"),
        P.SMOOTH,
        3,
        2,
        10,
        S.DATES,
        loss=Loss.EXPIRY,
    ),
    ProductData(
        "ALI-013",
        "Dattes Medjool, boîte de 1 kg",
        "ALI",
        "OASIS",
        D("380"),
        P.LUMPY,
        1.5,
        6,
        12,
        S.DATES,
        loss=Loss.EXPIRY,
    ),
    ProductData(
        "ALI-014",
        "Sardines à l'huile, carton de 50 boîtes",
        "ALI",
        "ATLANTIQUE",
        D("1250"),
        P.ERRATIC,
        2.5,
        1.5,
        10,
    ),
    ProductData(
        "ALI-015",
        "Thé vert de Chine 4011, carton de 20 × 500 g",
        "ALI",
        "CHINGUETTI",
        D("3250"),
        P.SMOOTH,
        4,
        1.5,
        10,
        description="Thé gunpowder, qualité supérieure.",
    ),
    ProductData(
        "ALI-016",
        "Thé vert 9375, paquet de 1 kg",
        "ALI",
        "CHINGUETTI",
        D("360"),
        P.ERRATIC,
        5,
        3,
        20,
    ),
    ProductData(
        "ALI-017",
        "Café moulu, carton de 24 × 250 g",
        "ALI",
        "CHINGUETTI",
        D("2100"),
        P.INTERMITTENT,
        0.8,
        3,
        5,
    ),
    ProductData(
        "ALI-018",
        "Biscuits secs, carton de 48 paquets",
        "ALI",
        "SAHEL",
        D("720"),
        P.SMOOTH,
        4,
        2,
        10,
    ),
    # Boissons
    ProductData(
        "BOI-001",
        "Eau minérale 1,5 L, pack de 6",
        "BOI",
        "TRARZA",
        D("120"),
        P.SMOOTH,
        30,
        6,
        50,
        S.SUMMER,
        loss=Loss.BREAKAGE,
    ),
    ProductData(
        "BOI-002",
        "Eau minérale 0,5 L, pack de 12",
        "BOI",
        "TRARZA",
        D("145"),
        P.SMOOTH,
        18,
        5,
        50,
        S.SUMMER,
    ),
    ProductData(
        "BOI-003",
        "Jus d'orange 1 L, carton de 12",
        "BOI",
        "TRARZA",
        D("540"),
        P.SMOOTH,
        5,
        2,
        20,
        S.SUMMER_RAMADAN,
        loss=Loss.EXPIRY,
    ),
    ProductData(
        "BOI-004",
        "Boisson gazeuse cola 33 cl, pack de 24",
        "BOI",
        "TRARZA",
        D("430"),
        P.SMOOTH,
        8,
        3,
        30,
        S.SUMMER,
    ),
    ProductData(
        "BOI-005",
        "Jus de mangue 1 L, carton de 12",
        "BOI",
        "TRARZA",
        D("560"),
        P.TRENDING,
        3,
        2,
        20,
        trend=2.2,
    ),
    ProductData(
        "BOI-006",
        "Boisson énergisante 25 cl, pack de 24",
        "BOI",
        "TRARZA",
        D("890"),
        P.LUMPY,
        1.2,
        5,
        10,
    ),
    ProductData(
        "BOI-007",
        "Sirop de bissap 75 cl, carton de 12",
        "BOI",
        "TRARZA",
        D("620"),
        P.SMOOTH,
        2,
        1,
        10,
        S.RAMADAN,
    ),
    # Hygiène
    ProductData(
        "HYG-001",
        "Savon de Marseille 300 g, carton de 48",
        "HYG",
        "HYGIENE",
        D("1150"),
        P.SMOOTH,
        4,
        1.5,
        10,
    ),
    ProductData(
        "HYG-002",
        "Savon de toilette 125 g, carton de 72",
        "HYG",
        "HYGIENE",
        D("1900"),
        P.SMOOTH,
        3,
        1,
        10,
    ),
    ProductData(
        "HYG-003",
        "Dentifrice 75 ml, carton de 48",
        "HYG",
        "HYGIENE",
        D("1450"),
        P.SMOOTH,
        2.5,
        1,
        10,
    ),
    ProductData(
        "HYG-004",
        "Couches bébé taille 4, paquet de 52",
        "HYG",
        "HYGIENE",
        D("620"),
        P.TRENDING,
        6,
        3,
        24,
        trend=1.6,
    ),
    ProductData(
        "HYG-005",
        "Papier toilette, colis de 48 rouleaux",
        "HYG",
        "HYGIENE",
        D("890"),
        P.SMOOTH,
        3.5,
        1.5,
        10,
    ),
    ProductData(
        "HYG-006",
        "Serviettes hygiéniques, carton de 24 paquets",
        "HYG",
        "HYGIENE",
        D("1080"),
        P.ERRATIC,
        2,
        1,
        10,
    ),
    ProductData(
        "HYG-007",
        "Shampoing 400 ml, carton de 12",
        "HYG",
        "HYGIENE",
        D("940"),
        P.INTERMITTENT,
        1,
        3,
        6,
    ),
    # Entretien
    ProductData(
        "ENT-001",
        "Eau de javel 1 L, carton de 12",
        "ENT",
        "NETTOYAGE",
        D("360"),
        P.SMOOTH,
        5,
        2,
        20,
        loss=Loss.BREAKAGE,
        internal=True,
    ),
    ProductData(
        "ENT-002",
        "Lessive en poudre 1 kg, carton de 10",
        "ENT",
        "NETTOYAGE",
        D("780"),
        P.TRENDING,
        4,
        2,
        20,
        trend=1.25,
    ),
    ProductData(
        "ENT-003",
        "Liquide vaisselle 750 ml, carton de 12",
        "ENT",
        "NETTOYAGE",
        D("600"),
        P.ERRATIC,
        3,
        1.5,
        10,
        internal=True,
    ),
    ProductData(
        "ENT-004",
        "Désinfectant multi-surfaces 1 L, carton de 12",
        "ENT",
        "NETTOYAGE",
        D("720"),
        P.INTERMITTENT,
        1,
        3,
        6,
        internal=True,
    ),
    ProductData(
        "ENT-005",
        "Sacs poubelle 100 L, rouleau de 20",
        "ENT",
        "NETTOYAGE",
        D("95"),
        P.SMOOTH,
        8,
        4,
        50,
        internal=True,
    ),
    ProductData(
        "ENT-006",
        "Insecticide aérosol 400 ml, carton de 24",
        "ENT",
        "NETTOYAGE",
        D("1680"),
        P.SMOOTH,
        2,
        1,
        10,
        S.SUMMER,
        description="Saison des pluies : moustiques de juillet à octobre.",
    ),
    ProductData(
        "ENT-007",
        "Balai à franges avec manche",
        "ENT",
        "NETTOYAGE",
        D("180"),
        P.LUMPY,
        0.8,
        4,
        10,
        internal=True,
    ),
    # Fournitures de bureau
    ProductData(
        "BUR-001",
        "Ramette papier A4 80 g, carton de 5",
        "BUR",
        "PAPETERIE",
        D("1250"),
        P.SMOOTH,
        3,
        1.5,
        10,
        S.BACK_TO_SCHOOL,
        internal=True,
    ),
    ProductData(
        "BUR-002",
        "Stylos à bille bleus, boîte de 50",
        "BUR",
        "PAPETERIE",
        D("225"),
        P.SMOOTH,
        3,
        2,
        20,
        internal=True,
    ),
    ProductData(
        "BUR-003",
        "Cahiers 96 pages, paquet de 10",
        "BUR",
        "PAPETERIE",
        D("260"),
        P.SMOOTH,
        4,
        3,
        20,
        S.BACK_TO_SCHOOL,
    ),
    ProductData(
        "BUR-004",
        "Classeurs à levier, carton de 10",
        "BUR",
        "PAPETERIE",
        D("540"),
        P.INTERMITTENT,
        0.7,
        2,
        5,
    ),
    ProductData(
        "BUR-005",
        "Cartouche d'encre noire HP 305",
        "BUR",
        "PAPETERIE",
        D("690"),
        P.LUMPY,
        0.6,
        3,
        5,
    ),
    ProductData(
        "BUR-006",
        "Calculatrice de bureau 12 chiffres",
        "BUR",
        "PAPETERIE",
        D("350"),
        P.DEAD,
        0.5,
        1,
        10,
    ),
    # Électronique
    ProductData(
        "ELE-001",
        "Piles alcalines AA, boîte de 24",
        "ELE",
        "TECHNO",
        D("360"),
        P.SMOOTH,
        3,
        1.5,
        10,
    ),
    ProductData(
        "ELE-002",
        "Ampoules LED 9 W E27, carton de 10",
        "ELE",
        "TECHNO",
        D("450"),
        P.SMOOTH,
        3,
        1.5,
        10,
        loss=Loss.BREAKAGE,
    ),
    ProductData("ELE-003", "Chargeur USB-C 20 W", "ELE", "TECHNO", D("290"), P.ERRATIC, 2, 1.5, 10),
    ProductData(
        "ELE-004",
        "Multiprise 4 prises avec rallonge 3 m",
        "ELE",
        "TECHNO",
        D("340"),
        P.INTERMITTENT,
        0.8,
        3,
        10,
    ),
    ProductData(
        "ELE-005",
        "Ventilateur sur pied 16 pouces",
        "ELE",
        "TECHNO",
        D("1450"),
        P.SMOOTH,
        1.5,
        1,
        10,
        S.SUMMER_STRONG,
    ),
    ProductData(
        "ELE-006",
        "Batterie externe 10 000 mAh",
        "ELE",
        "TECHNO",
        D("590"),
        P.TRENDING,
        1.5,
        1,
        10,
        trend=2.4,
    ),
    ProductData(
        "ELE-007",
        "Lampe rechargeable LED",
        "ELE",
        "TECHNO",
        D("520"),
        P.LUMPY,
        0.8,
        4,
        10,
        description="Très demandée lors des coupures d'électricité.",
    ),
    ProductData("ELE-008", "Radio portable FM", "ELE", "TECHNO", D("690"), P.DEAD, 0.4, 1, 10),
    # Quincaillerie
    ProductData(
        "QUI-001",
        "Ruban adhésif d'emballage, carton de 36",
        "QUI",
        "ELMINA",
        D("1080"),
        P.SMOOTH,
        1.5,
        1,
        5,
        internal=True,
    ),
    ProductData(
        "QUI-002", "Cadenas laiton 50 mm", "QUI", "ELMINA", D("160"), P.INTERMITTENT, 0.8, 4, 12
    ),
    ProductData(
        "QUI-003",
        "Vis à bois assorties, boîte de 500",
        "QUI",
        "ELMINA",
        D("240"),
        P.INTERMITTENT,
        0.6,
        3,
        10,
    ),
    ProductData(
        "QUI-004",
        "Gants de travail, paquet de 12 paires",
        "QUI",
        "ELMINA",
        D("420"),
        P.ERRATIC,
        1.5,
        1,
        10,
    ),
    ProductData(
        "QUI-005",
        "Peinture acrylique blanche, seau de 20 L",
        "QUI",
        "ELMINA",
        D("2900"),
        P.LUMPY,
        0.5,
        3,
        4,
    ),
    # Cosmétiques
    ProductData(
        "COS-001",
        "Crème hydratante au karité 250 ml",
        "COS",
        "HYGIENE",
        D("210"),
        P.SMOOTH,
        2,
        1,
        12,
    ),
    ProductData(
        "COS-002",
        "Henné naturel, boîte de 10 sachets",
        "COS",
        "HYGIENE",
        D("300"),
        P.SMOOTH,
        1.5,
        1,
        12,
        S.EID,
    ),
    ProductData(
        "COS-003",
        "Encens bkhour, boîte de 100 g",
        "COS",
        "HYGIENE",
        D("450"),
        P.INTERMITTENT,
        1,
        2,
        12,
        S.EID,
    ),
    ProductData(
        "COS-004",
        "Lait corporel 400 ml",
        "COS",
        "HYGIENE",
        D("260"),
        P.TRENDING,
        1.5,
        1,
        12,
        trend=1.4,
    ),
    ProductData(
        "COS-005",
        "Vernis à ongles, présentoir de 24",
        "COS",
        "HYGIENE",
        D("90"),
        P.DEAD,
        0.6,
        1,
        12,
    ),
)

#: The stock team, in addition to the two demo accounts. Same password.
TEAM_ACCOUNTS = (
    DemoAccount("fatimetou@smartstock.mr", "Fatimetou", "Mint Ely", "+22246112233", Role.MANAGER),
    DemoAccount("cheikh@smartstock.mr", "Cheikh", "Ould Brahim", "+22222334455", Role.MANAGER),
    DemoAccount("aichetou@smartstock.mr", "Aïchetou", "Mint Salem", "+22238445566", Role.MANAGER),
)

#: Share of the day-to-day sales recorded by each account (admin, gestionnaire, team…).
SALES_SHARE = {
    "admin@smartstock.mr": 0.05,
    "gestionnaire@smartstock.mr": 0.34,
    "fatimetou@smartstock.mr": 0.30,
    "cheikh@smartstock.mr": 0.22,
    "aichetou@smartstock.mr": 0.09,
}

ORDER_NOTES = (
    "",
    "",
    "",
    "Livraison au dépôt de Tevragh Zeina, avant 12:00.",
    "Paiement à 30 jours fin de mois.",
    "Confirmer la date de livraison par téléphone.",
    "Livraison en une seule fois si possible.",
)

CANCEL_REASONS = (
    "Commande passée en double.",
    "Prix révisé à la hausse par le fournisseur.",
    "Le fournisseur ne peut pas livrer avant plusieurs semaines.",
)

PARTIAL_CANCEL_REASON = "Reliquat annulé : produit en rupture chez le fournisseur."


def select_products(count: int | None) -> tuple[ProductData, ...]:
    """The first ``count`` products taken across categories (all of them by default), so a
    small seed still has several categories, suppliers and demand profiles."""
    if count is None or count >= len(PRODUCTS):
        return PRODUCTS
    by_category = [[p for p in PRODUCTS if p.category == c.key] for c in CATEGORIES]
    chosen: list[ProductData] = []
    while len(chosen) < count:
        for products in by_category:
            if products and len(chosen) < count:
                chosen.append(products.pop(0))
    return tuple(chosen)
