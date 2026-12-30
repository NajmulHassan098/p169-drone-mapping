import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  webServer: [
    {
      command: 'python -c "from app.db.session import Base, engine; from app.db import models; Base.metadata.create_all(engine); import uvicorn; uvicorn.run(\'app.main:app\', host=\'127.0.0.1\', port=8000)"',
      cwd: "../backend",
      env: {
        DATABASE_URL: "sqlite:///../data/e2e.db",
        JOB_RUNNER_MODE: "local_thread",
        STORAGE_ROOT: "../data/e2e_projects",
        NODEODM_HOST: "127.0.0.1",
        NODEODM_PORT: "3000",
      },
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://localhost:5173",
    headless: true,
    screenshot: "only-on-failure",
  },
});
