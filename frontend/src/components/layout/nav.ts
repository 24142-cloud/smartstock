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
  /**
   * The page exists. Pages of later phases stay in the plan (so the order is fixed once)
   * but are not shown anywhere until they are built: no dead link.
   */
  built?: boolean;
};

export type NavGroup = { title: string; items: NavItem[]; adminOnly?: boolean };

/** Sidebar navigation (frontend/CLAUDE.md « App shell »). */
export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Pilotage",
    items: [
      {
        title: "Tableau de bord",
        href: "/tableau-de-bord",
        icon: LayoutDashboard,
        built: true,
      },
      { title: "Rapports", href: "/rapports", icon: FileText, built: true },
    ],
  },
  {
    title: "Stock",
    items: [
      { title: "Produits", href: "/produits", icon: Package, built: true },
      { title: "Catégories", href: "/categories", icon: Tags, built: true },
      { title: "Mouvements", href: "/mouvements", icon: ArrowLeftRight, built: true },
      {
        title: "Alertes",
        href: "/alertes",
        icon: BellRing,
        showAlertCount: true,
        built: true,
      },
    ],
  },
  {
    title: "Achats",
    items: [
      { title: "Fournisseurs", href: "/fournisseurs", icon: Truck, built: true },
      { title: "Commandes", href: "/commandes", icon: ClipboardList, built: true },
      {
        title: "Réapprovisionnement",
        href: "/reapprovisionnement",
        icon: PackagePlus,
        built: true,
      },
    ],
  },
  {
    title: "Intelligence",
    items: [
      { title: "Prévisions", href: "/previsions", icon: TrendingUp, built: true },
      { title: "Anomalies", href: "/anomalies", icon: ShieldAlert, built: true },
      { title: "Classification ABC/XYZ", href: "/classification", icon: Grid3x3, built: true },
      { title: "Analyses", href: "/analyses", icon: Activity, built: true },
    ],
  },
  {
    title: "Administration",
    adminOnly: true,
    items: [
      { title: "Utilisateurs", href: "/utilisateurs", icon: Users, built: true },
      { title: "Paramètres", href: "/parametres", icon: Settings, built: true },
      { title: "Journal", href: "/journal", icon: ScrollText, built: true },
    ],
  },
];

/** The account page: every role, reached from the user menu and ⌘K (not the sidebar). */
export const ACCOUNT_PATH = "/compte";

type NavOptions = {
  /** Also list the pages of later phases (only for the development-only /design preview). */
  includeUnbuilt?: boolean;
};

/**
 * The single source of the sidebar and ⌘K pages: the groups the role may see (the API
 * enforces the same rule), with only the pages that exist.
 */
export function navGroupsFor(role: Role, { includeUnbuilt = false }: NavOptions = {}): NavGroup[] {
  return NAV_GROUPS.filter((group) => !group.adminOnly || role === "ADMIN")
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => includeUnbuilt || item.built),
    }))
    .filter((group) => group.items.length > 0);
}

/** Where a user lands after signing in: their first page in the navigation, else Mon compte. */
export function landingPath(role: Role): string {
  return navGroupsFor(role)[0]?.items[0]?.href ?? ACCOUNT_PATH;
}

const ADMIN_ONLY_HREFS = NAV_GROUPS.filter((group) => group.adminOnly).flatMap((group) =>
  group.items.map((item) => item.href),
);

/** Create and edit pages of pages every role reads (`/produits/nouveau`, `/produits/12/modifier`). */
const ADMIN_ONLY_PAGES = /^\/(produits|fournisseurs)\/(nouveau|\d+\/modifier)\/?$/;

/** Pages reserved to administrators (`proxy.ts` sends a gestionnaire elsewhere). */
export function isAdminOnly(pathname: string): boolean {
  return (
    ADMIN_ONLY_HREFS.some((href) => isActive(href, pathname)) || ADMIN_ONLY_PAGES.test(pathname)
  );
}

/** True when `pathname` is the item's page or one of its sub-pages. */
export function isActive(href: string, pathname: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
