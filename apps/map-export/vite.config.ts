import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  build: { license: { fileName: "assets/licenses.txt" } },
});
