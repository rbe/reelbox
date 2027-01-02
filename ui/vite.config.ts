import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The UI package has no page of its own: OrgMe builds it in
// (docs/adr/ADR-2026-12-14-vyu.md). Vite runs only the tests.
export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
    coverage: {
      provider: "v8",
      reporter: ["lcov", "text-summary"],
      reportsDirectory: "../build/coverage/ui",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.{ts,tsx}", "src/test-setup.ts"],
    },
  },
});
