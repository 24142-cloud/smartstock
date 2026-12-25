import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api/client";

export type AuditEntry = Schemas["AuditLog"];
export type AuditEntryDetail = Schemas["AuditLogDetail"];
export type AuditAction = Schemas["ActionEnum"];

/** The actions of the journal, in French (the API's `action_display`). */
export const AUDIT_ACTIONS: Record<AuditAction, string> = {
  CREATE: "Création",
  UPDATE: "Modification",
  ARCHIVE: "Archivage",
  DELETE: "Suppression",
  LOGIN: "Connexion",
  LOGIN_FAILED: "Échec de connexion",
  LOGOUT: "Déconnexion",
  PASSWORD_CHANGE: "Changement de mot de passe",
  STOCK_MOVEMENT: "Mouvement de stock",
  PO_RECEIVE: "Réception de commande",
  PO_CANCEL: "Annulation de commande",
  RECOMMENDATION_ORDER: "Commande depuis une recommandation",
  RECOMMENDATION_DISMISS: "Recommandation ignorée",
  ANOMALY_REVIEW: "Vérification d'anomalie",
  ALERT_RESOLVE: "Clôture d'alerte",
  ANALYTICS_RUN: "Analyse lancée",
  SETTINGS_CHANGE: "Changement de paramètres",
};

/** Kinds of objects that appear in the journal (`target_type`), in French. */
export const AUDIT_TARGETS: Record<string, string> = {
  "catalog.product": "Produit",
  "catalog.category": "Catégorie",
  "catalog.supplier": "Fournisseur",
  "inventory.stockmovement": "Mouvement de stock",
  "inventory.purchaseorder": "Commande fournisseur",
  "inventory.alert": "Alerte",
  "accounts.user": "Utilisateur",
  "core.systemsettings": "Paramètres du système",
  "analytics.analyticsrun": "Analyse",
};

export type AuditFilters = {
  search?: string;
  actor?: number[];
  action?: string[];
  target_type?: string[];
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page: number;
  page_size: number;
};

export const auditKeys = {
  all: ["audit"] as const,
  list: (filters: AuditFilters) => [...auditKeys.all, "list", filters] as const,
  detail: (id: number) => [...auditKeys.all, "detail", id] as const,
};

export function useAuditLog(filters: AuditFilters) {
  return useQuery({
    queryKey: auditKeys.list(filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/audit-logs/", {
          params: { query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

export function useAuditEntry(id: number | null) {
  return useQuery({
    queryKey: auditKeys.detail(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/audit-logs/{id}/", { params: { path: { id: id ?? 0 } }, signal }),
      ),
    enabled: id !== null,
    staleTime: 5 * 60_000,
  });
}
