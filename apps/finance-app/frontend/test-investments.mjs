// Run with node test-investments.mjs from the frontend after npm install.
import { build } from "esbuild";
import { createRequire } from "node:module";
import assert from "node:assert/strict";

const bundle = await build({
  stdin: {
    contents: `
      import { renderToStaticMarkup } from "react-dom/server";
      import { Investments } from "./src/pages/Investments";
      export function render(query) {
        globalThis.fixtureQuery = query;
        return renderToStaticMarkup(<Investments />);
      }
    `,
    resolveDir: process.cwd(), loader: "tsx",
  },
  plugins: [{
    name: "fixture",
    setup(ctx) {
      ctx.onResolve({filter: /^@\/(lib\/queries|components\/PlaidConnect)$/},
        args => ({path: args.path, namespace: "mock"}));
      ctx.onLoad({filter: /.*/, namespace: "mock"}, () => ({
        contents: "export const useInvestments = () => globalThis.fixtureQuery; export const ConnectBankButton = () => null;",
      }));
    },
  }],
  bundle: true, platform: "node", packages: "external", alias: {"@": "./src"},
  write: false, format: "cjs", jsx: "automatic",
});
const mod = {};
new Function("module", "require", bundle.outputFiles[0].text)(mod, createRequire(import.meta.url));
const { render } = mod.exports;
assert.match(render({isLoading: true}), /Loading/);
assert.match(render({isError: true}), /Try again/);
assert.match(render({data: {accounts: [], holdings: []}}), /Track your investments/);
assert.match(render({data: {holdings: [{name: "Fixture fund", quantity: null, value: 10}]}}), /Fixture fund/);
console.log("Investments render checks passed");
