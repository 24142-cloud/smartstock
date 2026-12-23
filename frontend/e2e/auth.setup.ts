import { expect, test as setup } from "@playwright/test";

import { ACCOUNTS, signIn, STORAGE } from "./fixtures";

setup.use({ extraHTTPHeaders: { "X-Forwarded-For": "10.250.0.1" } });

for (const role of ["admin", "manager"] as const) {
  setup(`session ${role}`, async ({ page }) => {
    await signIn(page, ACCOUNTS[role].email);
    await expect(page).toHaveURL(role === "admin" ? /\/utilisateurs$/ : /\/compte$/);
    await page.context().storageState({ path: STORAGE[role] });
  });
}
