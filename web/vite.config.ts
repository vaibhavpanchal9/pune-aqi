import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// How the page is built (Vite) and how its tests run (Vitest).
//
//   npm run dev        the page on this computer, fed with saved answers
//   npm run dev:live   the same, but "/api/..." is passed on to the live service by Vite itself,
//                      so the service's own settings (CORS) are never touched
//   npm run build      the files that are deployed, in dist/
export default defineConfig(({ mode }) => ({
  // GitHub Pages serves the page from a folder (.../pune-aqi/), so every address in the build is relative.
  base: "./",
  plugins: [react()],
  build: {
    target: "es2022",
    // The built files are made small and are hard to read. The source maps go out with them,
    // so a browser's developer tools still show the readable sources.
    sourcemap: true,
  },
  server:
    mode === "live"
      ? {
          proxy: {
            "/api": {
              target: "https://pune-aqi-api.onrender.com",
              changeOrigin: true,
              rewrite: (path: string) => path.replace(/^\/api/, ""),
            },
          },
        }
      : {},
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    setupFiles: ["src/test-setup.ts"],
    restoreMocks: true,
    // Style files are read for real in the tests: two tests check the colours and the motion in them.
    css: true,
  },
}));
