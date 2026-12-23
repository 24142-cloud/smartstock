import { describe, expect, it, vi } from "vitest";

import { ApiError, fieldError, toBffUrl, unwrap } from "./client";
import { applyApiErrors } from "./form-errors";

describe("toBffUrl", () => {
  it("sends Django paths to the BFF proxy, without the trailing slash", () => {
    expect(toBffUrl("http://localhost:3000/api/v1/users/4/set-password/?x=1")).toBe(
      "http://localhost:3000/api/backend/users/4/set-password?x=1",
    );
  });
});

describe("unwrap", () => {
  it("returns the data of a 2xx answer", () => {
    expect(unwrap({ data: { ok: 1 }, response: new Response(null, { status: 200 }) })).toEqual({
      ok: 1,
    });
  });

  it("throws the API's message and field errors", () => {
    const failure = () =>
      unwrap({
        error: { type: "conflict", detail: "Dernier administrateur actif.", errors: {} },
        response: new Response(null, { status: 409 }),
      });
    expect(failure).toThrow(ApiError);
    expect(failure).toThrow("Dernier administrateur actif.");
  });
});

describe("applyApiErrors", () => {
  it("puts field messages on the form and returns nothing for the banner", () => {
    const setError = vi.fn();
    const error = new ApiError(400, {
      type: "validation_error",
      detail: "Certaines données sont invalides.",
      errors: { email: ["Un compte utilise déjà cette adresse email."] },
    });

    expect(applyApiErrors(error, setError, { email: "email" })).toBeNull();
    expect(setError).toHaveBeenCalledWith(
      "email",
      { type: "server", message: "Un compte utilise déjà cette adresse email." },
      { shouldFocus: true },
    );
  });

  it("returns the message of a business conflict for the banner", () => {
    const error = new ApiError(409, {
      type: "conflict",
      detail: "Vous ne pouvez pas…",
      errors: {},
    });

    expect(applyApiErrors(error, vi.fn(), { role: "role" })).toBe("Vous ne pouvez pas…");
    expect(fieldError({ role: ["x"] }, "role")).toBe("x");
  });
});

describe("query parameters", () => {
  it("joins the values of a filter with commas, as django-filter expects", async () => {
    let url = "";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      url = String(input);
      return Response.json({ count: 0, next: null, previous: null, results: [] });
    });
    const { api } = await import("./client");

    await api.GET("/api/v1/products/", { params: { query: { category: [1, 4], page: 2 } } });

    expect(decodeURIComponent(url)).toContain("/api/backend/products?category=1,4&page=2");
    fetchSpy.mockRestore();
  });
});
