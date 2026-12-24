import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { API } from "@/features/catalog/test-data";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ReceiveSheet } from "./receive-sheet";
import { ORDER } from "./test-data";

beforeEach(() => {
  // Only the clock: user-event keeps its real timers.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-24T10:00:00Z"));
});
afterEach(() => vi.useRealTimers());

const RICE = ORDER.lines[0]!.product.name;
const OIL = ORDER.lines[1]!.product.name;

describe("ReceiveSheet", () => {
  it("prefills what remains and sends one quantity per line", async () => {
    let sent: unknown;
    server.use(
      http.post(`${API}/purchase-orders/311/receive`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...ORDER, status: "RECEIVED", status_display: "Reçue" });
      }),
    );
    const onOpenChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<ReceiveSheet order={ORDER} open onOpenChange={onOpenChange} />);

    expect(screen.getByLabelText(`Quantité reçue, ${RICE}`)).toHaveValue("80");
    expect(screen.getByLabelText(`Quantité reçue, ${OIL}`)).toHaveValue("60");
    expect(screen.getByLabelText("Heure")).toHaveValue("10:00");
    await user.clear(screen.getByLabelText(`Quantité reçue, ${OIL}`));
    await user.type(screen.getByLabelText(`Quantité reçue, ${OIL}`), "25");
    expect(screen.getByText(/105 unités/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Enregistrer la réception" }));
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    // Date and time left at « now »: the API dates the reception itself.
    expect(sent).toEqual({
      comment: "",
      lines: [
        { line: 901, quantity: 80 },
        { line: 902, quantity: 25 },
      ],
    });
  });

  it("refuses more than remains, and an empty reception", async () => {
    const posted = vi.fn();
    server.use(
      http.post(`${API}/purchase-orders/311/receive`, () => {
        posted();
        return HttpResponse.json(ORDER);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<ReceiveSheet order={ORDER} open onOpenChange={vi.fn()} />);

    const rice = screen.getByLabelText(`Quantité reçue, ${RICE}`);
    await user.clear(rice);
    await user.type(rice, "81");
    await user.click(screen.getByRole("button", { name: "Enregistrer la réception" }));
    expect(await screen.findByText("Reste à recevoir : 80 unités.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Vider" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer la réception" }));
    expect(
      await screen.findByText("Saisissez au moins une quantité à recevoir."),
    ).toBeInTheDocument();
    expect(posted).not.toHaveBeenCalled();
  });
});
