/**
 * Sample data for the development-only /design page — the ONLY place in the app where
 * data does not come from the API. Realistic on purpose: French product names, MRU prices,
 * PRD- references, suppliers with +222 numbers.
 */

import type { ForecastPoint } from "@/components/charts/forecast-chart";
import type { ParetoItem } from "@/components/charts/pareto-chart";
import { stockStatusOf, type StockStatus } from "@/components/status-badge";

export type SampleProduct = {
  id: string;
  reference: string;
  name: string;
  category: string;
  supplier: string;
  quantity: number;
  minThreshold: number;
  unitPrice: number;
  abcXyz: string;
  /** Days of cover (null = no demand). */
  coverDays: number | null;
  status: StockStatus;
};

export const SUPPLIERS = [
  { name: "Sahel Distribution", phone: "+222 45 25 18 40" },
  { name: "Comptoir Atlantique", phone: "+222 45 29 63 07" },
  { name: "Nouadhibou Import", phone: "+222 45 74 12 55" },
  { name: "Ets Ould Bah & Fils", phone: "+222 46 41 90 22" },
  { name: "Maghreb Hygiène", phone: "+222 45 24 77 31" },
  { name: "Bureau Plus Mauritanie", phone: "+222 45 25 40 16" },
  { name: "Électro Sahara", phone: "+222 47 30 58 84" },
  { name: "Quincaillerie du Ksar", phone: "+222 46 52 11 09" },
] as const;

export const CATEGORIES = [
  "Alimentation",
  "Boissons",
  "Hygiène",
  "Entretien",
  "Fournitures de bureau",
  "Électronique",
  "Quincaillerie",
  "Cosmétiques",
] as const;

// name, category index, supplier index, unit price (MRU), quantity, threshold, class, cover
const ROWS: ReadonlyArray<[string, number, number, number, number, number, string, number | null]> =
  [
    ["Riz parfumé 25 kg", 0, 0, 1150, 184, 60, "AX", 41],
    ["Huile de tournesol 5 L", 0, 0, 465, 96, 40, "AX", 22],
    ["Sucre en morceaux 1 kg", 0, 1, 62, 410, 120, "AY", 35],
    ["Farine de blé T55 50 kg", 0, 2, 1480, 22, 25, "AX", 6],
    ["Lait en poudre 2,5 kg", 0, 1, 890, 58, 30, "AY", 18],
    ["Pâtes spaghetti 500 g", 0, 0, 38, 640, 200, "BX", 47],
    ["Concentré de tomate 400 g", 0, 2, 45, 0, 80, "BY", 0],
    ["Thé vert de Chine 500 g", 0, 3, 310, 132, 50, "AX", 29],
    ["Dattes Deglet Nour 1 kg", 0, 3, 240, 74, 30, "BZ", 33],
    ["Semoule fine 5 kg", 0, 0, 215, 88, 40, "BY", 25],
    ["Eau minérale 1,5 L (pack de 6)", 1, 1, 135, 520, 150, "AX", 19],
    ["Jus d'orange 1 L", 1, 1, 95, 36, 48, "BY", 8],
    ["Boisson gazeuse 33 cl (pack de 24)", 1, 2, 420, 64, 30, "AY", 24],
    ["Café moulu 250 g", 1, 3, 185, 112, 40, "BX", 38],
    ["Lait UHT demi-écrémé 1 L", 1, 1, 58, 290, 120, "AX", 16],
    ["Sirop de menthe 75 cl", 1, 3, 120, 18, 20, "CZ", 21],
    ["Savon de Marseille 300 g", 2, 4, 48, 260, 80, "BX", 52],
    ["Dentifrice fluoré 75 ml", 2, 4, 72, 145, 60, "BY", 31],
    ["Shampooing 400 ml", 2, 4, 145, 9, 30, "BY", 3],
    ["Papier toilette (12 rouleaux)", 2, 4, 210, 176, 50, "AX", 27],
    ["Couches bébé taille 4 (x44)", 2, 4, 640, 41, 25, "AY", 15],
    ["Gel hydroalcoolique 500 ml", 2, 4, 160, 63, 20, "CZ", 74],
    ["Eau de Javel 2 L", 3, 4, 85, 198, 60, "BX", 36],
    ["Liquide vaisselle 1 L", 3, 4, 95, 27, 40, "BY", 7],
    ["Lessive en poudre 5 kg", 3, 4, 520, 54, 25, "AY", 20],
    ["Sacs poubelle 100 L (x20)", 3, 7, 110, 230, 60, "CX", 58],
    ["Serpillière microfibre", 3, 7, 65, 0, 15, "CZ", 0],
    ["Désodorisant 300 ml", 3, 4, 90, 47, 20, "CY", 44],
    ["Ramette papier A4 80 g", 4, 5, 260, 310, 100, "AX", 34],
    ["Stylos bille bleus (boîte de 50)", 4, 5, 230, 38, 15, "BY", 45],
    ["Classeurs à levier A4", 4, 5, 75, 96, 30, "CX", 61],
    ["Cartouche d'encre noire HP 305", 4, 6, 690, 6, 10, "BZ", 9],
    ["Agrafeuse de bureau", 4, 5, 180, 23, 8, "CZ", 88],
    ["Enveloppes kraft C4 (x250)", 4, 5, 540, 14, 10, "CY", 40],
    ["Cahiers 96 pages (lot de 10)", 4, 5, 190, 125, 40, "BY", 26],
    ["Ampoule LED E27 9 W", 5, 6, 85, 210, 60, "BX", 39],
    ["Rallonge multiprise 5 prises", 5, 6, 390, 31, 15, "BY", 28],
    ["Piles alcalines AA (x4)", 5, 6, 120, 0, 40, "AY", 0],
    ["Câble USB-C 1 m", 5, 6, 150, 72, 25, "CY", 56],
    ["Chargeur secteur 20 W", 5, 6, 420, 19, 12, "CZ", 32],
    ["Ventilateur sur pied 45 cm", 5, 6, 2350, 12, 6, "BZ", 14],
    ["Lampe torche rechargeable", 5, 6, 480, 27, 10, "CY", 49],
    ["Clous acier 50 mm (1 kg)", 6, 7, 95, 84, 30, "CX", 70],
    ["Vis à bois 4x40 (boîte de 200)", 6, 7, 140, 66, 25, "CY", 63],
    ["Ruban adhésif d'emballage", 6, 7, 55, 148, 50, "BX", 42],
    ["Cadenas laiton 40 mm", 6, 7, 210, 11, 12, "CZ", 23],
    ["Gants de travail (paire)", 6, 7, 75, 95, 30, "CX", 67],
    ["Peinture acrylique blanche 10 L", 6, 7, 1850, 8, 5, "BZ", 19],
    ["Ciment gris 50 kg", 6, 2, 410, 140, 60, "AY", 21],
    ["Tuyau d'arrosage 25 m", 6, 7, 650, 0, 5, "CZ", 0],
    ["Crème hydratante karité 250 ml", 7, 4, 280, 44, 20, "BY", 37],
    ["Huile d'argan 100 ml", 7, 3, 520, 17, 10, "CZ", 46],
    ["Henné naturel 100 g", 7, 3, 90, 132, 40, "BX", 30],
    ["Déodorant spray 150 ml", 7, 4, 135, 12, 25, "BY", 4],
    ["Parfum musc blanc 50 ml", 7, 3, 760, 22, 10, "CZ", 58],
    ["Lait corporel 400 ml", 7, 4, 210, 51, 20, "CY", 43],
    ["Encens bakhour (boîte)", 7, 3, 350, 68, 20, "BZ", 52],
    ["Bouteille de gaz butane 12 kg", 3, 2, 1250, 34, 20, "AX", 11],
    ["Charbon de bois 10 kg", 3, 3, 380, 120, 40, "BY", 27],
    ["Bougies blanches (paquet de 10)", 3, 3, 70, 205, 60, "CX", 81],
  ];

export const PRODUCTS: SampleProduct[] = ROWS.map(
  ([name, category, supplier, unitPrice, quantity, minThreshold, abcXyz, coverDays], index) => ({
    id: String(index + 1),
    reference: `PRD-${String(101 + index * 7).padStart(5, "0")}`,
    name,
    category: CATEGORIES[category] ?? "",
    supplier: SUPPLIERS[supplier]?.name ?? "",
    quantity,
    minThreshold,
    unitPrice,
    abcXyz,
    coverDays,
    status: stockStatusOf(quantity, minThreshold),
  }),
);

/** 12 weeks of history + 4 forecast weeks (the first two already observed). */
export const FORECAST: ForecastPoint[] = (() => {
  const history = [212, 198, 226, 241, 219, 205, 248, 262, 239, 251, 270, 258];
  const forecast = [
    { predicted: 266, lower: 238, upper: 294, actual: 271, compare: true },
    { predicted: 272, lower: 241, upper: 303, actual: 259, compare: true },
    { predicted: 279, lower: 244, upper: 314, actual: null },
    { predicted: 284, lower: 246, upper: 322, actual: null },
  ];
  const start = Date.UTC(2026, 8, 28); // Monday 28/09/2026
  const label = (week: number) => {
    const date = new Date(start + week * 7 * 86_400_000);
    return `${String(date.getUTCDate()).padStart(2, "0")}/${String(date.getUTCMonth() + 1).padStart(2, "0")}`;
  };
  return [
    ...history.map((actual, week) => ({
      label: label(week),
      actual,
      predicted: week === history.length - 1 ? actual : null,
      lower: week === history.length - 1 ? actual : null,
      upper: week === history.length - 1 ? actual : null,
    })),
    ...forecast.map((point, index) => ({ label: label(history.length + index), ...point })),
  ];
})();

/** Units in / out per week over the last 12 weeks. */
export const MOVEMENTS = {
  labels: ["S39", "S40", "S41", "S42", "S43", "S44", "S45", "S46", "S47", "S48", "S49", "S50"],
  entries: [1240, 860, 1510, 920, 1380, 1050, 1620, 880, 1410, 1190, 1730, 1260],
  exits: [1080, 1120, 1190, 1060, 1240, 1170, 1310, 1220, 1280, 1350, 1420, 1390],
};

/** Consumption value over 12 months per product (MRU), for the Pareto chart. */
export const PARETO: ParetoItem[] = PRODUCTS.map((product, index) => ({
  label: product.name,
  value: Math.round(
    product.unitPrice * (2400 / (index + 3)) * (product.abcXyz.startsWith("A") ? 3 : 1),
  ),
}));

export const NOTIFICATIONS = [
  {
    id: "1",
    title: "Rupture : Concentré de tomate 400 g",
    description: "Stock à 0, seuil 80. Commande en attente : CMD-2026-0412.",
    occurredAt: "2026-12-22T13:42:00Z",
    href: "/alertes",
    tone: "danger" as const,
  },
  {
    id: "2",
    title: "Anomalie à risque élevé",
    description: "Sortie de 120 × Shampooing 400 ml, 9 fois la médiane du produit.",
    occurredAt: "2026-12-22T11:05:00Z",
    href: "/anomalies",
    tone: "danger" as const,
  },
  {
    id: "3",
    title: "Stock faible : Farine de blé T55 50 kg",
    description: "22 unités pour un seuil de 25, couverture estimée 6 jours.",
    occurredAt: "2026-12-22T08:30:00Z",
    href: "/alertes",
    tone: "warning" as const,
  },
];

export const DEMO_USER = {
  fullName: "Mariem Sidi",
  email: "mariem.sidi@smartstock.mr",
  role: "ADMIN" as const,
};
