import { expect, test } from "@playwright/test";

const businessId = process.env.E2E_TEST_BUSINESS_ID;
const email = process.env.E2E_TEST_EMAIL;
const password = process.env.E2E_TEST_PASSWORD;
const customerPhone = process.env.E2E_CUSTOMER_PHONE;
const expectedServiceName = process.env.E2E_EXPECTED_SERVICE_NAME;
const verifyCustomerBooking = process.env.E2E_VERIFY_CUSTOMER_BOOKING === "true";

test("owner signs in, selects a workspace and uses the dashboard without exposing session tokens", async ({
  page,
  context,
}) => {
  test.skip(
    !businessId || !email || !password,
    "E2E_TEST_BUSINESS_ID, E2E_TEST_EMAIL and E2E_TEST_PASSWORD are required",
  );

  await page.goto("/");
  await page.getByLabel("Email address").fill(email!);
  await page.getByLabel("Password").fill(password!);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("heading", { name: "Choose a business" })).toBeVisible();
  await page.getByRole("button").filter({ hasText: businessId! }).click();

  await expect(page.getByRole("heading", { name: "Good day" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Appointments" })).toBeVisible();
  await expect(page.getByRole("button", { name: "WhatsApp inbox" })).toBeVisible();

  const cookies = await context.cookies();
  const accountCookie = cookies.find((cookie) => cookie.name === "smeops_account_session");
  const workspaceCookie = cookies.find((cookie) => cookie.name === "smeops_session");
  expect(accountCookie).toBeDefined();
  expect(workspaceCookie).toBeDefined();
  expect(accountCookie?.httpOnly).toBe(true);
  expect(workspaceCookie?.httpOnly).toBe(true);
  expect(workspaceCookie?.secure).toBe(true);

  const localStorageKeys = await page.evaluate(() => Object.keys(window.localStorage));
  expect(localStorageKeys).not.toContain("access_token");
  expect(localStorageKeys).not.toContain("smeops_session");
  expect(localStorageKeys).not.toContain("smeops_account_session");

  await page.getByRole("button", { name: "Appointments" }).click();
  await expect(page.getByRole("heading", { name: "Appointments" })).toBeVisible();

  if (verifyCustomerBooking && customerPhone && expectedServiceName) {
    const phoneSuffix = customerPhone.replace(/\D/g, "").slice(-10);
    const bookingRow = page.getByRole("row").filter({ hasText: phoneSuffix });
    await expect(bookingRow).toContainText(expectedServiceName);
    await expect(bookingRow).toContainText("confirmed");
  }

  await page.getByRole("button", { name: "WhatsApp inbox" }).click();
  await expect(page.getByRole("heading", { name: "WhatsApp inbox" })).toBeVisible();

  if (verifyCustomerBooking && customerPhone && expectedServiceName) {
    const phoneSuffix = customerPhone.replace(/\D/g, "").slice(-10);
    const customerThread = page.getByRole("button").filter({ hasText: phoneSuffix });
    await expect(customerThread).toHaveCount(1);
    await customerThread.click();
    await expect(page.getByText(/appointment is confirmed/i)).toBeVisible();
  }

  await page.getByRole("button", { name: "Services" }).click();
  await expect(page.getByRole("heading", { name: "Services" })).toBeVisible();
});
