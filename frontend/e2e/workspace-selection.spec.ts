import { expect, test } from "@playwright/test";

test("account login selects, switches and creates isolated business workspaces", async ({ page, context }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Sign in to your workspace" })).toBeVisible();
  await page.getByLabel("Email address").fill("e2e.owner@example.test");
  await page.getByLabel("Password").fill("E2E-only-password-123");
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect.poll(async () =>
    (await context.cookies()).some((cookie) => cookie.name === "smeops_account_session"),
  ).toBe(true);
  await expect(page.getByRole("heading", { name: "Choose a business" })).toBeVisible();
  await expect(page.getByRole("button").filter({ hasText: "SME-0000000001" })).toBeVisible();
  await expect(page.getByRole("button").filter({ hasText: "SME-0000000002" })).toBeVisible();

  await page.getByRole("button").filter({ hasText: "SME-0000000001" }).click();
  await expect(page.getByRole("heading", { name: "Good day" })).toBeVisible();
  await expect(page.getByText("E2E Studio Alpha · SME-0000000001")).toBeVisible();

  let cookies = await context.cookies();
  const accountCookie = cookies.find((cookie) => cookie.name === "smeops_account_session");
  const firstWorkspaceCookie = cookies.find((cookie) => cookie.name === "smeops_session");
  expect(accountCookie?.httpOnly).toBe(true);
  expect(firstWorkspaceCookie?.httpOnly).toBe(true);
  expect(firstWorkspaceCookie?.value).toContain("tenant-a");
  expect(await page.evaluate(() => document.cookie)).not.toContain("smeops_account_session");
  expect(await page.evaluate(() => document.cookie)).not.toContain("smeops_session");

  await page.getByRole("button", { name: "Switch workspace" }).click();
  await expect(page.getByRole("heading", { name: "Choose a business" })).toBeVisible();
  await page.getByRole("button").filter({ hasText: "SME-0000000002" }).click();
  await expect(page.getByRole("heading", { name: "Good day" })).toBeVisible();
  await expect(page.getByText("E2E Studio Beta · SME-0000000002")).toBeVisible();

  cookies = await context.cookies();
  expect(cookies.find((cookie) => cookie.name === "smeops_account_session")?.value).toBe(accountCookie?.value);
  expect(cookies.find((cookie) => cookie.name === "smeops_session")?.value).toContain("tenant-b");

  await page.getByRole("button", { name: "Switch workspace" }).click();
  await page.getByLabel("Create another business workspace").fill("E2E Studio Gamma");
  await page.getByRole("button", { name: "Create business" }).click();
  await expect(page.getByRole("button").filter({ hasText: "SME-0000000003" })).toBeVisible();

  await page.getByRole("button").filter({ hasText: "SME-0000000003" }).click();
  await expect(page.getByRole("heading", { name: "Good day" })).toBeVisible();
  await expect(page.getByText("E2E Studio Gamma · SME-0000000003")).toBeVisible();

  await page.getByRole("button", { name: "Switch workspace" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in to your workspace" })).toBeVisible();
  cookies = await context.cookies();
  expect(cookies.find((cookie) => cookie.name === "smeops_account_session")).toBeUndefined();
  expect(cookies.find((cookie) => cookie.name === "smeops_session")).toBeUndefined();
});
