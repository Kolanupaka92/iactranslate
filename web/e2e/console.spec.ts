import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page) {
  const email = `smoke-${randomUUID()}@example.com`;
  const password = randomUUID();
  const enterCredentials = async () => {
    await page.locator('input[type="email"]').fill(email);
    await page.locator('input[type="password"]').fill(password);
  };

  await page.getByRole("button", { name: /Need an account/ }).click();
  await enterCredentials();
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await enterCredentials();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out", exact: true })).toBeVisible();
}

const journeys = [
  { name: "desktop RVTools sample", viewport: { width: 1440, height: 900 }, source: "vmware" },
  { name: "mobile Kubernetes upload", viewport: { width: 390, height: 844 }, source: "kubernetes" },
] as const;

for (const { name, viewport, source } of journeys) {
  test(`${name} produces a Terraform download from the landing page`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.goto("/");
    await page.getByRole("link", { name: "Open the console", exact: true }).first().click();
    await expect(page).toHaveURL(/\/console$/);
    await signIn(page);
    await page.getByPlaceholder(/Project name/).fill("browser-smoke");
    await page.getByLabel("Discovery source").selectOption(source);
    await page.getByRole("button", { name: "Create project", exact: true }).click();

    if (source === "vmware") {
      await page.getByRole("button", { name: /Try the sample inventory/ }).click();
    } else {
      const upload = page.locator('input[type="file"]');
      await expect(upload).toBeEnabled();
      await upload.setInputFiles(path.resolve("../tests/fixtures/k8s_sample.json"));
    }

    await page.getByRole("button", { name: "Generate Terraform project", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Your Terraform project is ready" })).toBeVisible();
    await expect(page.getByText("Workloads in plan", { exact: true })).toBeVisible();
    await expect(page.getByText("Review and test the generated infrastructure before cutover.")).toBeVisible();

    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("link", { name: "Download ZIP" }).click();
    const archive = await (await downloadPromise).path();
    execFileSync("unzip", ["-tq", archive]);
    const files = execFileSync("unzip", ["-Z1", archive], { encoding: "utf8" }).split("\n");
    expect(files).toEqual(expect.arrayContaining(["main.tf", "waves.json"]));
  });
}
