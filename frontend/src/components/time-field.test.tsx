import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { completeTime, maskTime, TIME_PATTERN, TimeField } from "./time-field";

describe("time helpers", () => {
  it("masks typed digits as HH:MM", () => {
    expect(maskTime("1")).toBe("1");
    expect(maskTime("140")).toBe("14:0");
    expect(maskTime("14:05")).toBe("14:05");
    expect(maskTime("1a4b0c5d9")).toBe("14:05");
  });

  it("completes short entries", () => {
    expect(completeTime("9")).toBe("09:00");
    expect(completeTime("14")).toBe("14:00");
    expect(completeTime("93:0")).toBe("09:30");
    expect(completeTime("14:05")).toBe("14:05");
    expect(completeTime("25:00")).toBe("25:00");
    expect(completeTime("")).toBe("");
  });

  it("accepts 24-hour times only", () => {
    expect(TIME_PATTERN.test("00:00")).toBe(true);
    expect(TIME_PATTERN.test("23:59")).toBe(true);
    expect(TIME_PATTERN.test("24:00")).toBe(false);
    expect(TIME_PATTERN.test("12:60")).toBe(false);
    expect(TIME_PATTERN.test("2:05")).toBe(false);
  });
});

function Harness() {
  const [value, setValue] = useState("");
  return (
    <>
      <label htmlFor="time">Heure</label>
      <TimeField id="time" value={value} onValueChange={setValue} />
      <button type="button">Ailleurs</button>
    </>
  );
}

describe("TimeField", () => {
  it("reads 24-hour French time whatever the browser language", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const field = screen.getByLabelText("Heure");

    await user.type(field, "1745");
    expect(field).toHaveValue("17:45");
    expect(field).toHaveAttribute("type", "text");

    await user.clear(field);
    await user.type(field, "8");
    await user.click(screen.getByRole("button", { name: "Ailleurs" }));
    expect(field).toHaveValue("08:00");
  });
});
