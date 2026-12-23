import type { ColumnDef } from "@tanstack/react-table";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { DataTableColumnHeader } from "./column-header";
import { DataTable } from "./data-table";
import { rangeLabel } from "./pagination";
import { DataTableRowActions } from "./row-actions";
import { DataTableToolbar } from "./toolbar";
import { isColumnShown, LOW_PRIORITY_CLASS } from "./types";

type Item = { id: string; name: string; stock: number };

const items: Item[] = Array.from({ length: 60 }, (_, index) => ({
  id: String(index + 1),
  name: `Produit ${String(index + 1).padStart(2, "0")}`,
  stock: (index * 37) % 101,
}));

const columns: ColumnDef<Item>[] = [
  {
    accessorKey: "name",
    header: ({ column }) => <DataTableColumnHeader column={column} title="Produit" />,
    meta: { label: "Produit" },
    enableHiding: false,
  },
  {
    accessorKey: "stock",
    header: ({ column }) => <DataTableColumnHeader column={column} title="Stock" />,
    meta: { label: "Stock", align: "right" },
  },
  {
    id: "actions",
    enableHiding: false,
    enableSorting: false,
    cell: ({ row }) => (
      <DataTableRowActions
        label={row.original.name}
        actions={[
          { label: "Archiver", onSelect: () => onArchive(row.original.id), destructive: true },
        ]}
      />
    ),
  },
];
const onArchive = vi.fn();

function renderTable(props: Partial<Parameters<typeof DataTable<Item>>[0]> = {}) {
  return render(
    <DataTable
      label="Produits"
      columns={columns}
      data={items}
      emptyState={<p>Aucun produit ne correspond à ces filtres.</p>}
      toolbar={(table) => (
        <DataTableToolbar table={table} search="" onSearchChange={() => undefined} />
      )}
      {...props}
    />,
  );
}

const bodyRows = () => within(screen.getAllByRole("rowgroup")[1]!).getAllByRole("row");

describe("rangeLabel", () => {
  it.each([
    [0, 25, 60, "1–25 sur 60"],
    [2, 25, 60, "51–60 sur 60"],
    [0, 10, 3, "1–3 sur 3"],
    [0, 25, 1234, "1–25 sur 1\u00a0234"],
    [0, 25, 0, "0 résultat"],
  ])("page %i of %i rows, total %i → %s", (page, size, total, expected) => {
    expect(rangeLabel(page, size, total)).toBe(expected);
  });
});

describe("DataTable", () => {
  it("shows 25 rows per page with « 1–25 sur 60 » and moves between pages", async () => {
    const user = userEvent.setup();
    renderTable();

    expect(bodyRows()).toHaveLength(25);
    expect(screen.getByText("1–25 sur 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Page précédente" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(screen.getByText("26–50 sur 60")).toBeInTheDocument();
    expect(bodyRows()[0]).toHaveTextContent("Produit 26");

    await user.click(screen.getByRole("button", { name: "Page suivante" }));
    expect(screen.getByText("51–60 sur 60")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Page suivante" })).toBeDisabled();
  });

  it("changes the page size", async () => {
    const user = userEvent.setup();
    renderTable();

    await user.click(screen.getByRole("combobox", { name: "Lignes par page" }));
    await user.click(await screen.findByRole("option", { name: "50" }));

    expect(bodyRows()).toHaveLength(50);
    expect(screen.getByText("1–50 sur 60")).toBeInTheDocument();
  });

  it("sorts by a column, ascending then descending, and exposes aria-sort", async () => {
    const user = userEvent.setup();
    renderTable();
    const stockHeader = screen.getByRole("columnheader", { name: /Stock/ });

    await user.click(within(stockHeader).getByRole("button"));
    expect(stockHeader).toHaveAttribute("aria-sort", "ascending");
    const ascending = bodyRows().map((row) =>
      Number(within(row).getAllByRole("cell")[1]!.textContent),
    );
    expect(ascending).toEqual([...ascending].sort((a, b) => a - b));

    await user.click(within(stockHeader).getByRole("button"));
    expect(stockHeader).toHaveAttribute("aria-sort", "descending");
    expect(within(bodyRows()[0]!).getAllByRole("cell")[1]).toHaveTextContent("100");
  });

  it("right-aligns number columns", () => {
    renderTable();

    expect(screen.getByRole("columnheader", { name: /Stock/ })).toHaveClass("text-right");
    expect(within(bodyRows()[0]!).getAllByRole("cell")[1]).toHaveClass("text-right");
    // Every number in the table lines up.
    expect(screen.getByRole("table")).toHaveClass("tabular-nums");
  });

  it("hides and shows columns from the « Colonnes » menu", async () => {
    const user = userEvent.setup();
    renderTable();

    await user.click(screen.getByRole("button", { name: "Colonnes" }));
    await user.click(await screen.findByRole("menuitemcheckbox", { name: "Stock" }));

    expect(screen.queryByRole("columnheader", { name: /Stock/ })).not.toBeInTheDocument();
    expect(screen.getByRole("menuitemcheckbox", { name: "Stock" })).not.toBeChecked();
  });

  it("shows one skeleton row per expected row while loading", () => {
    renderTable({ isLoading: true });

    expect(screen.getAllByTestId("skeleton-row")).toHaveLength(25);
    expect(screen.queryByText("Produit 01")).not.toBeInTheDocument();
    expect(screen.getByRole("table")).toHaveAttribute("aria-busy", "true");
  });

  it("shows the empty state when there is no row", () => {
    renderTable({ data: [] });

    expect(screen.getByText("Aucun produit ne correspond à ces filtres.")).toBeInTheDocument();
    expect(screen.getByText("0 résultat")).toBeInTheDocument();
  });

  it("shows the error state with « Réessayer »", async () => {
    const user = userEvent.setup();
    const onRetry = vi.fn();
    renderTable({ isError: true, onRetry });

    expect(screen.getByRole("alert")).toHaveTextContent("Impossible de charger les données");
    await user.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("uses the server total and page when rowCount is given", () => {
    renderTable({
      data: items.slice(25, 50),
      rowCount: 60,
      pagination: { pageIndex: 1, pageSize: 25 },
      onPaginationChange: () => undefined,
    });

    expect(bodyRows()).toHaveLength(25);
    expect(bodyRows()[0]).toHaveTextContent("Produit 26");
    expect(screen.getByText("26–50 sur 60")).toBeInTheDocument();
  });

  it("runs a row action from the « ⋯ » menu", async () => {
    const user = userEvent.setup();
    renderTable();

    await user.click(screen.getByRole("button", { name: "Actions pour Produit 03" }));
    await user.click(await screen.findByRole("menuitem", { name: "Archiver" }));

    expect(onArchive).toHaveBeenCalledWith("3");
  });
});

describe("DataTableToolbar", () => {
  it("reports search input and removes filter chips", async () => {
    const user = userEvent.setup();
    const onSearchChange = vi.fn();
    const onRemove = vi.fn();
    const onReset = vi.fn();
    render(
      <DataTable
        label="Produits"
        columns={columns}
        data={items}
        emptyState={null}
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            search=""
            onSearchChange={onSearchChange}
            searchPlaceholder="Rechercher un produit…"
            chips={[{ id: "status", label: "Stock faible", onRemove }]}
            onReset={onReset}
          />
        )}
      />,
    );

    await user.type(screen.getByRole("searchbox", { name: "Rechercher un produit" }), "r");
    expect(onSearchChange).toHaveBeenCalledWith("r");

    await user.click(screen.getByRole("button", { name: "Retirer le filtre Stock faible" }));
    expect(onRemove).toHaveBeenCalledOnce();

    await user.click(screen.getByRole("button", { name: "Réinitialiser" }));
    expect(onReset).toHaveBeenCalledOnce();
  });
});

describe("isColumnShown", () => {
  const low = { id: "value", columnDef: { meta: { priority: "low" as const } } };
  const normal = { id: "stock", columnDef: {} };

  it("hides low-priority columns on narrow screens only", () => {
    expect(isColumnShown(low, {}, false)).toBe(false);
    expect(isColumnShown(low, {}, true)).toBe(true);
    expect(isColumnShown(normal, {}, false)).toBe(true);
  });

  it("follows the user's choice whatever the width", () => {
    expect(isColumnShown(low, { value: true }, false)).toBe(true);
    expect(isColumnShown(normal, { stock: false }, true)).toBe(false);
  });
});

describe("DataTable responsive columns", () => {
  const withLowPriority: ColumnDef<Item>[] = [
    columns[0]!,
    {
      accessorKey: "stock",
      header: "Stock",
      meta: { label: "Stock", align: "right", priority: "low" },
    },
    { ...columns[2]!, meta: { pin: "right" } },
  ];

  it("hides a low-priority column in CSS and lets « Colonnes » show it", async () => {
    // The test window is narrow (matchMedia matches nothing).
    const user = userEvent.setup();
    renderTable({ columns: withLowPriority });

    expect(screen.getByRole("columnheader", { name: "Stock" })).toHaveClass(LOW_PRIORITY_CLASS);

    await user.click(screen.getByRole("button", { name: "Colonnes" }));
    const item = screen.getByRole("menuitemcheckbox", { name: "Stock" });
    expect(item).toHaveAttribute("aria-checked", "false");
    await user.click(item);
    expect(item).toHaveAttribute("aria-checked", "true");

    await user.keyboard("{Escape}");
    expect(screen.getByRole("columnheader", { name: "Stock" })).not.toHaveClass(LOW_PRIORITY_CLASS);
  });

  it("pins the actions column to the right edge", () => {
    renderTable({ columns: withLowPriority });
    const cells = within(bodyRows()[0]!).getAllByRole("cell");
    expect(cells.at(-1)).toHaveClass("sticky", "right-0");
  });
});

describe("DataTableToolbar filters", () => {
  it("offers the filters in a « Filtres » popover with the active count", async () => {
    const user = userEvent.setup();
    render(
      <DataTable
        label="Produits"
        columns={columns}
        data={items}
        emptyState={null}
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            search=""
            onSearchChange={() => undefined}
            filters={<button type="button">Catégorie</button>}
            chips={[{ id: "a", label: "Boissons", onRemove: () => undefined }]}
          />
        )}
      />,
    );

    const trigger = screen.getByRole("button", { name: /^Filtres/ });
    expect(trigger).toHaveTextContent("1 actifs");
    await user.click(trigger);
    expect(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Catégorie" }),
    ).toBeVisible();
  });
});
