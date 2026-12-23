import {
  Activity,
  ArrowLeftRight,
  BellRing,
  ClipboardList,
  FileText,
  Grid3x3,
  LayoutDashboard,
  Package,
  PackagePlus,
  ScrollText,
  Settings,
  ShieldAlert,
  Tags,
  TrendingUp,
  Truck,
  Users,
  type LucideIcon,
} from "lucide-react";

export type Role = "ADMIN" | "MANAGER";

export const ROLE_LABELS: Record<Role, string> = {
  ADMIN: "Administrateur",
  MANAGER: "Gestionnaire de stock",
};

export type NavItem = {
  title: string;
  href: string;
  icon: LucideIcon;
  /** Shows the open-alert count next to the item. */
  showAlertCount?: boolean;
};

export type NavGroup = { title: string; items: NavItem[]; adminOnly?: boolean };

/** Sidebar navigation (frontend/CLAUDE.md « App shell »). */
export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Pilotage",
    items: [
      { title: "Tableau de bord", href: "/tableau-de-bord", icon: LayoutDashboard },
      { title: "Rapports", href: "/rapports", icon: FileText },
    ],
  },
  {
    title: "Stock",
    items: [
      { title: "Produits", href: "/produits", icon: Package },
      { title: "Catégories", href: "/categories", icon: Tags },
      { title: "Mouvements", href: "/mouvements", icon: ArrowLeftRight },
      { title: "Alertes", href: "/alertes", icon: BellRing, showAlertCount: true },
    ],
  },
  {
    title: "Achats",
    items: [
      { title: "Fournisseurs", href: "/fournisseurs", icon: Truck },
      { title: "Commandes", href: "/commandes", icon: ClipboardList },
      { title: "Réapprovisionnement", href: "/reapprovisionnement", icon: PackagePlus },
    ],
  },
  {
    title: "Intelligence",
    items: [
      { title: "Prévisions", href: "/previsions", icon: TrendingUp },
      { title: "Anomalies", href: "/anomalies", icon: ShieldAlert },
      { title: "Classification ABC/XYZ", href: "/classification", icon: Grid3x3 },
      { title: "Analyses", href: "/analyses", icon: Activity },
    ],
  },
  {
    title: "Administration",
    adminOnly: true,
    items: [
      { title: "Utilisateurs", href: "/utilisateurs", icon: Users },
      { title: "Paramètres", href: "/parametres", icon: Settings },
      { title: "Journal", href: "/journal", icon: ScrollText },
    ],
  },
];

/** Groups the role may see (the API enforces the same rule). */
export function navGroupsFor(role: Role): NavGroup[] {
  return NAV_GROUPS.filter((group) => !group.adminOnly || role === "ADMIN");
}

/** True when `pathname` is the item's page or one of its sub-pages. */
export function isActive(href: string, pathname: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
