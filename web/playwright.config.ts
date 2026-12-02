import { defineConfig } from "@playwright/test";

const api = "http://127.0.0.1:18701";
const web = "http://127.0.0.1:18702";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  use: { baseURL: web, trace: "retain-on-failure" },
  webServer: [
    {
      command: "python -m uvicorn iactranslate.api.main:app --host 127.0.0.1 --port 18701",
      url: `${api}/health`,
      env: {
        IACTRANSLATE_AUTH: "session",
        IACTRANSLATE_COOKIE_SECURE: "0",
        IACTRANSLATE_STORE: "memory",
        IACTRANSLATE_DB_PATH: ":memory:",
      },
    },
    {
      command: "npm run build && npm run start -- --hostname 127.0.0.1 --port 18702",
      url: web,
      env: { NEXT_PUBLIC_API_URL: api, NEXT_TELEMETRY_DISABLED: "1" },
      timeout: 180_000,
    },
  ],
});
