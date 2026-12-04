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

test("a usage history sizes the plan and survives the upload", async ({ page }, testInfo) => {
  const dir = testInfo.outputPath();
  const fs = await import("node:fs");
  fs.mkdirSync(dir, { recursive: true });
  const inventory = path.join(dir, "vmInfo.csv");
  fs.writeFileSync(
    inventory,
    "MachineId,MachineName,TotalDiskAllocatedGiB,AllocatedProcessorCoreCount,MemoryGiB,OsName\n" +
      "vm-101,web-1,100,8,32,Ubuntu 22.04\nvm-102,web-2,100,8,32,Ubuntu 22.04\n",
  );
  const rows = Array.from({ length: 60 }, (_, i) => {
    const h = i * 12;
    const day = String(1 + Math.floor(h / 24)).padStart(2, "0");
    const hour = String(h % 24).padStart(2, "0");
    return `vm-101,2026-10-${day} ${hour}:00:00+00:00,5,10,`;
  });
  const history = path.join(dir, "perfInfo.csv");
  fs.writeFileSync(
    history,
    "MachineId,TimeStamp,CpuUtilizationPercentage,MemoryUtilizationPercentage(optional),AvailableMemoryBytes\n" +
      rows.join("\n") +
      "\n",
  );

  await page.goto("/console");
  await signIn(page);
  await page.getByPlaceholder(/Project name/).fill("usage-history");
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  const upload = page.locator('input[type="file"]').first();
  await expect(upload).toBeEnabled();
  await upload.setInputFiles(inventory);
  await expect(page.getByText("Uploaded: vmInfo.csv")).toBeVisible();

  await page.getByLabel("Usage history file").setInputFiles(history);
  await expect(page.getByText(/Sizing from perfInfo\.csv \(1 machine\) at the 95th percentile over 30 days/)).toBeVisible();

  await page.getByRole("button", { name: "Generate Terraform project", exact: true }).click();
  await expect(page.getByText(/1 of 2 workloads sized from the uploaded usage history/)).toBeVisible();
});
