import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";

import { Providers } from "@/app/providers";

/** Renders a component inside the same providers as the app (TanStack Query, theme). */
export function renderWithProviders(ui: ReactElement): RenderResult {
  return render(<Providers>{ui}</Providers>);
}
