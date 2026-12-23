"use client";

import { ArrowUpFromLine, Inbox, Info, Loader2, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SmartStockMark, SmartStockWordmark } from "@/components/brand/logo";
import { ForecastChart } from "@/components/charts/forecast-chart";
import { MovementsChart } from "@/components/charts/movements-chart";
import { ParetoChart } from "@/components/charts/pareto-chart";
import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { KpiTile } from "@/components/kpi-tile";
import { PageHeader } from "@/components/page-header";
import { SegmentedControl } from "@/components/segmented-control";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import {
  ClassBadge,
  ORDER_STATUS,
  OrderStatusBadge,
  PRIORITY,
  PriorityBadge,
  RISK_LEVEL,
  RiskBadge,
  STOCK_STATUS,
  StockStatusBadge,
  type OrderStatus,
  type Priority,
  type RiskLevel,
  type StockStatus,
  ValuePill,
} from "@/components/status-badge";
import { Term } from "@/components/term";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  formatCompactCurrency,
  formatCurrency,
  formatNumber,
  formatPercent,
  formatWholeCurrency,
  formatQuantity,
  NBSP,
} from "@/lib/format";

import { FORECAST, MOVEMENTS, PARETO, PRODUCTS, SUPPLIERS } from "../_data/sample";
import { useDesign } from "./design-shell";
import { ProductsTable } from "./products-table";
import { SupplierFormDemo } from "./supplier-form";

const SECTIONS = [
  { id: "couleurs", title: "Couleurs" },
  { id: "typographie", title: "Typographie" },
  { id: "boutons", title: "Boutons" },
  { id: "formulaires", title: "Formulaires" },
  { id: "listes", title: "Listes groupées" },
  { id: "badges", title: "Badges" },
  { id: "tableau", title: "Tableau" },
  { id: "etats", title: "États" },
  { id: "dialogues", title: "Dialogues et toasts" },
  { id: "graphiques", title: "Graphiques" },
  { id: "exemple", title: "Exemple de page" },
] as const;

const COLORS = [
  { name: "Fond de l'application", token: "--background", light: "#c9c8f0", dark: "#14111c" },
  { name: "Surface", token: "--card", light: "#ffffff", dark: "#1f1a2b" },
  { name: "Puce, segment inactif", token: "--muted", light: "#e6e5fa", dark: "#2f2940" },
  { name: "Séparateurs", token: "--border", light: "prune 8 %", dark: "blanc 8 %" },
  { name: "Texte", token: "--foreground", light: "#241d35", dark: "#f3f1fa" },
  { name: "Texte secondaire", token: "--muted-foreground", light: "#4b4462", dark: "#ada6c2" },
  { name: "Principale (prune)", token: "--primary", light: "#2b2140", dark: "#b4b1f4" },
  { name: "Lavande", token: "--lavender", light: "#8f8dd6", dark: "#a9a7f0" },
  { name: "Citron vert", token: "--lime", light: "#d7f36b", dark: "#d7f36b" },
  { name: "Carte mise en avant", token: "--featured", light: "#2b2140", dark: "#3a2d5c" },
  { name: "En stock", token: "--system-green", light: "#1f9d6a", dark: "#2bb57d" },
  { name: "Stock faible", token: "--system-orange", light: "#e8930c", dark: "#f0a030" },
  { name: "Rupture", token: "--system-red", light: "#e5534b", dark: "#f0645c" },
  { name: "Neutre", token: "--system-gray", light: "#8a8499", dark: "#8a8499" },
];

function Section({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-20 space-y-4">
      <div className="space-y-1">
        <h2 id={`${id}-title`} className="text-headline font-bold">
          {title}
        </h2>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      {children}
    </section>
  );
}

function Spec({ children }: { children: React.ReactNode }) {
  return <p className="font-mono text-xs text-muted-foreground">{children}</p>;
}

const stockValue = PRODUCTS.reduce((sum, product) => sum + product.quantity * product.unitPrice, 0);
const outCount = PRODUCTS.filter((product) => product.status === "out").length;
const lowCount = PRODUCTS.filter((product) => product.status === "low").length;

export function DesignShowcase() {
  const { openMovement } = useDesign();
  const [tableState, setTableState] = useState<"data" | "loading" | "empty" | "error">("data");
  const [pending, setPending] = useState(false);
  const [lowStockAlerts, setLowStockAlerts] = useState(true);
  const [nightly, setNightly] = useState(true);

  return (
    <div className="flex flex-col gap-12">
      <PageHeader
        breadcrumbs={[{ label: "Développement" }, { label: "Système de design" }]}
        title="Système de design"
        description="Couleurs, typographie et composants de SmartStock, en thème clair et sombre. Page réservée au développement."
        actions={
          <Button onClick={() => openMovement("OUT")}>
            <ArrowUpFromLine strokeWidth={1.5} aria-hidden />
            Enregistrer une sortie
          </Button>
        }
      />

      <nav
        aria-label="Sections"
        className="-mt-6 flex flex-wrap gap-x-4 gap-y-2 border-b border-border pb-4 text-sm"
      >
        {SECTIONS.map((section) => (
          <a
            key={section.id}
            href={`#${section.id}`}
            className="rounded-sm text-muted-foreground transition-colors duration-200 outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          >
            {section.title}
          </a>
        ))}
      </nav>

      <Section
        id="couleurs"
        title="Couleurs"
        description="Un fond lavande où ressortent les cartes blanches, une couleur principale prune et un accent citron vert. Les états ont leurs propres couleurs : le citron vert n'est jamais un état."
      >
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
          {COLORS.map((color) => (
            <li key={color.token} className="overflow-hidden rounded-xl bg-card shadow-card">
              <div
                className="h-14 border-b border-border"
                style={{ background: `var(${color.token})` }}
              />
              <div className="space-y-0.5 p-3">
                <p className="text-sm font-medium">{color.name}</p>
                <p className="font-mono text-xs text-muted-foreground">{color.token}</p>
                <p className="font-mono text-xs text-muted-foreground">
                  {color.light} / {color.dark}
                </p>
              </div>
            </li>
          ))}
        </ul>
        <Card>
          <CardContent className="flex flex-wrap items-center gap-8">
            <SmartStockWordmark />
            <SmartStockMark className="size-10" title="Marque SmartStock" />
            <p className="max-w-md text-sm text-muted-foreground">
              La marque : trois barres arrondies empilées, la plus large en bas, comme un stock
              rangé sur une étagère. Elle sert aussi d&apos;icône d&apos;onglet.
            </p>
          </CardContent>
        </Card>
      </Section>

      <Section
        id="typographie"
        title="Typographie"
        description="Plus Jakarta Sans pour tout le texte, titres en gras ; Geist Mono pour les codes et références. Chiffres tabulaires partout."
      >
        <Card>
          <CardContent className="divide-y divide-border">
            {[
              {
                spec: "Titre de page · 32 px · gras",
                node: <p className="text-title font-bold">Réapprovisionnement</p>,
              },
              {
                spec: "Titre de section · 18 px · gras",
                node: <p className="text-headline font-bold">Commandes à passer</p>,
              },
              {
                spec: "Texte · 14 px",
                node: (
                  <p className="text-sm">
                    Commander 120 unités avant le 12/03 : le stock projeté passera sous le point de
                    commande dans 9 jours.
                  </p>
                ),
              },
              {
                spec: "Cellule de tableau · 13 px",
                node: <p className="text-table">Huile de tournesol 5 L · 96 unités · 465,00 MRU</p>,
              },
              {
                spec: "Libellé et badge · 12 px",
                node: <p className="text-xs text-muted-foreground">Valeur du stock</p>,
              },
              {
                spec: "Valeur d'indicateur · 32 px · gras",
                node: (
                  <p data-numeric className="text-kpi font-bold">
                    {formatCurrency(stockValue)}
                  </p>
                ),
              },
              {
                spec: "Référence · Geist Mono",
                node: <p className="font-mono text-sm">PRD-00123 · CMD-2026-0042</p>,
              },
            ].map((row) => (
              <div
                key={row.spec}
                className="grid gap-1 py-3 first:pt-0 last:pb-0 md:grid-cols-[16rem_1fr] md:items-baseline md:gap-6"
              >
                <Spec>{row.spec}</Spec>
                {row.node}
              </div>
            ))}
          </CardContent>
        </Card>
      </Section>

      <Section
        id="boutons"
        title="Boutons"
        description="Pilules de 36 px de haut, boutons icône ronds. Un seul bouton principal (prune) par vue ; le citron vert met en avant une action à part ; les libellés sont des verbes."
      >
        <Card>
          <CardContent className="space-y-5">
            <div className="flex flex-wrap items-center gap-3">
              <Button>
                <Plus strokeWidth={1.5} aria-hidden />
                Créer la commande
              </Button>
              <Button variant="outline">
                <Pencil strokeWidth={1.5} aria-hidden />
                Modifier
              </Button>
              <Button variant="lime">Lancer l&apos;analyse</Button>
              <Button variant="secondary">Exporter</Button>
              <Button variant="ghost">Annuler</Button>
              <Button variant="destructive">
                <Trash2 strokeWidth={1.5} aria-hidden />
                Archiver
              </Button>
              <Button variant="link">Voir l&apos;historique</Button>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="outline" size="sm">
                Petit
              </Button>
              <Button variant="outline">Normal</Button>
              <Button variant="outline" size="lg">
                Grand
              </Button>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="outline" size="icon" aria-label="Informations">
                    <Info strokeWidth={1.5} />
                  </Button>
                </TooltipTrigger>
                <TooltipContent>
                  Bouton icône : toujours un libellé pour les lecteurs d&apos;écran
                </TooltipContent>
              </Tooltip>
              <Button disabled>Désactivé</Button>
              <Button
                variant="outline"
                disabled={pending}
                onClick={() => {
                  setPending(true);
                  setTimeout(() => setPending(false), 1500);
                }}
              >
                {pending ? <Loader2 className="animate-spin" aria-hidden /> : null}
                {pending ? "Enregistrement…" : "Enregistrer"}
              </Button>
            </div>
          </CardContent>
        </Card>
      </Section>

      <Section
        id="formulaires"
        title="Formulaires"
        description="Libellés au-dessus des champs, aide sous les champs non évidents, erreurs en français sur le bon champ. Validez le formulaire vide pour voir les erreurs."
      >
        <Card>
          <CardHeader>
            <CardTitle>Nouveau fournisseur</CardTitle>
            <CardDescription>Tous les contrôles de saisie, validés avec Zod.</CardDescription>
          </CardHeader>
          <CardContent>
            <SupplierFormDemo />
          </CardContent>
        </Card>
        <div className="flex flex-wrap items-center gap-3 rounded-xl bg-card p-5 shadow-card">
          <div className="mr-auto space-y-0.5">
            <p className="text-sm font-medium">Mouvement de stock</p>
            <p className="text-sm text-muted-foreground">
              Panneau latéral avec contrôle segmenté, sélecteur de produit et stock disponible en
              direct. Accessible aussi par ⌘K.
            </p>
          </div>
          <Button variant="outline" onClick={() => openMovement("IN")}>
            Enregistrer une entrée
          </Button>
          <Button variant="outline" onClick={() => openMovement("ADJUSTMENT")}>
            Enregistrer un ajustement
          </Button>
        </div>
      </Section>

      <Section
        id="listes"
        title="Listes groupées"
        description="Pour les paramètres, le compte et les informations d'un produit : libellé à gauche, valeur ou contrôle à droite."
      >
        <div className="grid gap-6 lg:grid-cols-2">
          <GroupedList
            title="Alertes et analyses"
            footer="L'analyse nocturne recalcule les prévisions, les recommandations et les anomalies."
          >
            <GroupedListItem
              label="Alertes de stock faible"
              description="Une alerte s'ouvre sous le seuil minimal."
              controlId="settings-low-stock"
            >
              <Switch
                id="settings-low-stock"
                checked={lowStockAlerts}
                onCheckedChange={setLowStockAlerts}
              />
            </GroupedListItem>
            <GroupedListItem label="Analyse nocturne à 02:00" controlId="settings-nightly">
              <Switch id="settings-nightly" checked={nightly} onCheckedChange={setNightly} />
            </GroupedListItem>
            <GroupedListItem label="Devise">MRU</GroupedListItem>
            <GroupedListItem label="Fuseau horaire">Africa/Nouakchott</GroupedListItem>
            <GroupedListItem label="Jours ouvrés">Lundi – vendredi, 08:00 – 18:00</GroupedListItem>
          </GroupedList>
          <GroupedList title="Farine de blé T55 50 kg">
            <GroupedListItem label="Référence">
              <span className="font-mono text-xs">PRD-00122</span>
            </GroupedListItem>
            <GroupedListItem label="Catégorie">Alimentation</GroupedListItem>
            <GroupedListItem label="Fournisseur">Nouadhibou Import</GroupedListItem>
            <GroupedListItem label="État du stock">
              <StockStatusBadge status="low" />
            </GroupedListItem>
            <GroupedListItem label="Délai mesuré">
              <ValuePill>
                {formatNumber(9.4)}
                {NBSP}jours
              </ValuePill>
            </GroupedListItem>
            <GroupedListItem label="Classe ABC/XYZ">
              <ClassBadge value="AX" />
            </GroupedListItem>
          </GroupedList>
        </div>
      </Section>

      <Section
        id="badges"
        title="Badges"
        description="Une seule correspondance couleur / statut dans toute l'application."
      >
        <Card>
          <CardContent className="grid gap-5 md:grid-cols-2">
            {[
              {
                label: "Stock",
                node: (Object.keys(STOCK_STATUS) as StockStatus[]).map((key) => (
                  <StockStatusBadge key={key} status={key} />
                )),
              },
              {
                label: "Risque",
                node: (Object.keys(RISK_LEVEL) as RiskLevel[]).map((key) => (
                  <RiskBadge key={key} level={key} />
                )),
              },
              {
                label: "Priorité",
                node: (Object.keys(PRIORITY) as Priority[]).map((key) => (
                  <PriorityBadge key={key} priority={key} />
                )),
              },
              {
                label: "Commande",
                node: (Object.keys(ORDER_STATUS) as OrderStatus[]).map((key) => (
                  <OrderStatusBadge key={key} status={key} />
                )),
              },
              {
                label: "Classe ABC/XYZ",
                node: ["AX", "AY", "AZ", "BX", "BY", "BZ", "CX", "CY", "CZ"].map((value) => (
                  <ClassBadge key={value} value={value} />
                )),
              },
            ].map((group) => (
              <div key={group.label} className="space-y-2">
                <p className="text-xs text-muted-foreground">{group.label}</p>
                <div className="flex flex-wrap gap-1.5">{group.node}</div>
              </div>
            ))}
          </CardContent>
        </Card>
      </Section>

      <Section
        id="tableau"
        title="Tableau"
        description="Tri, pagination, nombre de lignes, colonnes affichées, recherche et filtres. Chaque état a le même encombrement."
      >
        <SegmentedControl
          label="État du tableau"
          options={[
            { value: "data", label: "Données" },
            { value: "loading", label: "Chargement" },
            { value: "empty", label: "Vide" },
            { value: "error", label: "Erreur" },
          ]}
          value={tableState}
          onValueChange={setTableState}
        />
        <ProductsTable state={tableState} withHeader={false} initialPageSize={10} />
      </Section>

      <Section
        id="etats"
        title="États"
        description="Indicateurs, chargement, vide et erreur, progression, info-bulles sur les termes techniques."
      >
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-3">
          <KpiTile
            label="Produits actifs"
            value={formatQuantity(PRODUCTS.length)}
            hint="+3 ce mois"
          />
          <KpiTile label="Catégories" value="8" hint="6 avec une alerte" />
          <KpiTile
            label="Fournisseurs"
            value={formatQuantity(SUPPLIERS.length)}
            hint="délai moyen 9 jours"
          />
          <KpiTile
            label="Valeur du stock"
            value={formatCompactCurrency(stockValue)}
            hint={formatCurrency(stockValue)}
          />
          <KpiTile
            label="En rupture"
            value={formatQuantity(outCount)}
            hint={`sur ${PRODUCTS.length} produits`}
            tone={outCount > 0 ? "danger" : "default"}
            href="#tableau"
          />
          <KpiTile
            label="Stock faible"
            value={formatQuantity(lowCount)}
            hint={`sur ${PRODUCTS.length} produits`}
            tone={lowCount > 0 ? "warning" : "default"}
            href="#tableau"
          />
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-6">
          <KpiTile label="Chargement" value="" loading />
          <div className="rounded-xl bg-card p-5 shadow-card sm:col-span-1 xl:col-span-2">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-xs">
              <span className="text-muted-foreground">Budget d&apos;achat utilisé</span>
              <span data-numeric className="font-medium">
                {formatWholeCurrency(340_000)} sur {formatWholeCurrency(500_000)}
              </span>
            </div>
            <Progress value={68} className="mt-3 h-1.5" aria-label="Budget utilisé" />
            <p className="mt-2 text-xs text-muted-foreground">
              {formatPercent(0.68)} du budget du mois
            </p>
          </div>
          <div className="flex flex-col justify-center gap-3 rounded-xl bg-card p-5 shadow-card xl:col-span-3">
            <div className="flex items-center gap-3">
              <Avatar>
                <AvatarFallback>MS</AvatarFallback>
              </Avatar>
              <div className="min-w-0 text-sm">
                <p className="font-medium">Mariem Sidi</p>
                <p className="text-xs text-muted-foreground">Administrateur</p>
              </div>
            </div>
            <p className="text-sm text-muted-foreground">
              Termes expliqués au survol :{" "}
              <Term explanation="Niveau de stock qui déclenche une commande : demande pendant le délai de livraison + stock de sécurité.">
                Point de commande
              </Term>
              ,{" "}
              <Term explanation="Stock gardé en plus pour absorber les variations de la demande et des délais.">
                Stock de sécurité
              </Term>
              ,{" "}
              <Term explanation="Erreur moyenne de la prévision en pourcentage des ventes réelles. Plus elle est basse, meilleure est la prévision.">
                WAPE
              </Term>
              .
            </p>
          </div>
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Card size="sm" className="py-0">
            <EmptyState
              icon={Inbox}
              title="Aucun mouvement pour cette période"
              description="Choisissez une autre période ou enregistrez un mouvement."
              action={
                <Button variant="outline" onClick={() => openMovement("IN")}>
                  Enregistrer un mouvement
                </Button>
              }
            />
          </Card>
          <Card size="sm" className="py-0">
            <ErrorState onRetry={() => toast.info("Exemple : relance la requête.")} />
          </Card>
          <Card size="sm">
            <CardContent className="space-y-3" aria-hidden>
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="h-8 w-1/2" />
              <Skeleton className="h-3 w-2/3" />
              <Skeleton className="h-24 w-full" />
            </CardContent>
          </Card>
        </div>
      </Section>

      <Section
        id="dialogues"
        title="Dialogues et toasts"
        description="Confirmation pour toute action destructive ou irréversible ; un toast après chaque enregistrement."
      >
        <Card>
          <CardContent className="flex flex-wrap items-center gap-3">
            <Dialog>
              <DialogTrigger asChild>
                <Button variant="outline">Modifier le seuil</Button>
              </DialogTrigger>
              <DialogContent className="sm:max-w-md">
                <DialogHeader>
                  <DialogTitle>Modifier le seuil minimal</DialogTitle>
                  <DialogDescription>
                    Huile de tournesol 5 L — une alerte s&apos;ouvre quand le stock passe sous ce
                    seuil.
                  </DialogDescription>
                </DialogHeader>
                <div className="space-y-2">
                  <Label htmlFor="threshold">Seuil minimal</Label>
                  <Input id="threshold" type="number" defaultValue={40} className="tabular-nums" />
                </div>
                <DialogFooter>
                  <DialogClose asChild>
                    <Button variant="outline">Annuler</Button>
                  </DialogClose>
                  <DialogClose asChild>
                    <Button
                      onClick={() =>
                        toast.success("Seuil enregistré", {
                          description: "Huile de tournesol 5 L : 40 unités",
                        })
                      }
                    >
                      Enregistrer
                    </Button>
                  </DialogClose>
                </DialogFooter>
              </DialogContent>
            </Dialog>
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button variant="outline">Annuler une commande</Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>Annuler la commande CMD-2026-0412 ?</AlertDialogTitle>
                  <AlertDialogDescription>
                    Les quantités restantes ne seront plus attendues. Le stock déjà reçu reste en
                    stock.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Garder la commande</AlertDialogCancel>
                  <AlertDialogAction
                    variant="destructive"
                    onClick={() => toast.success("Commande CMD-2026-0412 annulée")}
                  >
                    Annuler la commande
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
            <Button variant="outline" onClick={() => openMovement("OUT")}>
              Panneau latéral
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline">Menu</Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent className="w-48">
                <DropdownMenuItem>Modifier</DropdownMenuItem>
                <DropdownMenuItem>Dupliquer</DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive">Archiver</DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <Popover>
              <PopoverTrigger asChild>
                <Button variant="outline">Fenêtre contextuelle</Button>
              </PopoverTrigger>
              <PopoverContent className="w-72 text-sm">
                <p className="font-medium">Délai mesuré</p>
                <p className="text-muted-foreground">
                  9,4 jours en moyenne sur les 12 dernières commandes reçues (écart type 2,1 jours).
                </p>
              </PopoverContent>
            </Popover>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() =>
                  toast.success("Commande CMD-2026-0413 créée", {
                    description: "Sahel Distribution · 3 lignes",
                  })
                }
              >
                Toast de succès
              </Button>
              <Button
                variant="outline"
                onClick={() => toast.error("Stock insuffisant : 42 unités disponibles.")}
              >
                Toast d&apos;erreur
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  toast.info("Analyse lancée. Les résultats arriveront dans quelques minutes.")
                }
              >
                Toast d&apos;information
              </Button>
            </div>
          </CardContent>
        </Card>
        <Tabs defaultValue="overview">
          <TabsList>
            <TabsTrigger value="overview">Vue d&apos;ensemble</TabsTrigger>
            <TabsTrigger value="movements">Mouvements</TabsTrigger>
            <TabsTrigger value="forecasts">Prévisions</TabsTrigger>
          </TabsList>
          <TabsContent value="overview" className="pt-2 text-sm text-muted-foreground">
            Les onglets organisent la fiche produit : une seule vue visible à la fois.
          </TabsContent>
          <TabsContent value="movements" className="pt-2 text-sm text-muted-foreground">
            Historique des entrées, sorties et ajustements du produit.
          </TabsContent>
          <TabsContent value="forecasts" className="pt-2 text-sm text-muted-foreground">
            Demande prévue sur les 4 prochaines semaines, avec son intervalle.
          </TabsContent>
        </Tabs>
      </Section>

      <Section
        id="graphiques"
        title="Graphiques"
        description="Un thème Chart.js commun : courbes lissées lavande et citron vert, barres fines et arrondies, point survolé mis en valeur avec une info-bulle en pilule et un halo vertical, textes en français. La carte mise en avant (prune) sert au graphique principal, une seule par page."
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Card variant="featured">
            <CardHeader>
              <CardTitle>Prévision de la demande</CardTitle>
              <CardDescription>Riz parfumé 25 kg, unités par semaine</CardDescription>
            </CardHeader>
            <CardContent>
              <ForecastChart
                surface="featured"
                points={FORECAST}
                summary="Demande hebdomadaire du riz parfumé 25 kg : 12 semaines d'historique entre 198 et 270 unités, prévision de 266 à 284 unités pour les 4 prochaines semaines avec un intervalle à 80 %."
              />
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="grid-cols-[1fr_auto]">
              <div className="space-y-1">
                <CardTitle>Mouvements de stock</CardTitle>
                <CardDescription>Unités entrées et sorties</CardDescription>
              </div>
            </CardHeader>
            <CardContent>
              <MovementsChart
                labels={MOVEMENTS.labels}
                entries={MOVEMENTS.entries}
                exits={MOVEMENTS.exits}
                height={280}
                summary="Entrées et sorties hebdomadaires sur 12 semaines : entre 860 et 1 730 unités entrées, entre 1 060 et 1 420 sorties."
              />
            </CardContent>
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Analyse de Pareto</CardTitle>
              <CardDescription>
                Valeur consommée sur 12 mois par produit et part cumulée — classes A jusqu&apos;à 80
                %, B jusqu&apos;à 95 %
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ParetoChart
                items={PARETO}
                summary="Analyse de Pareto des 60 produits : une douzaine de produits représentent 80 % de la valeur consommée."
              />
            </CardContent>
          </Card>
        </div>
      </Section>

      <Section
        id="exemple"
        title="Exemple de page"
        description="La liste des produits telle qu'elle apparaîtra dans l'application. Version dans le cadre réel de l'application : /design/exemple."
      >
        <ProductsTable />
      </Section>
    </div>
  );
}
