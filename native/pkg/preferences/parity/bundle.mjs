import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
await build({
  stdin: {
    contents: `export { Preferences } from ${JSON.stringify(here("../../../../desktop/src/components/Preferences.tsx"))};
      export { act, createElement } from "react";
      export { createRoot } from "react-dom/client";`,
    resolveDir: here("."),
  },
  bundle: true,
  format: "esm",
  jsx: "automatic",
  nodePaths: [here("node_modules")],
  define: { "process.env.NODE_ENV": '"development"' },
  outfile: here(".build/original.mjs"),
  logLevel: "error",
});
