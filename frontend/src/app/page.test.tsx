import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import HomePage from "./page";

describe("HomePage", () => {
  it("presents SmartStock in French", () => {
    render(<HomePage />);

    expect(screen.getByRole("heading", { level: 1, name: "SmartStock" })).toBeInTheDocument();
    expect(screen.getByText(/Gestion de stock intelligente/)).toBeInTheDocument();
  });
});
