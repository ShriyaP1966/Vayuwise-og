// Front-end lint rules (run in CI): no console output, no implicit globals, modern syntax.
import js from "@eslint/js";
import globals from "globals";

export default [
  js.configs.recommended,
  {
    files: ["web/**/*.js"],
    languageOptions: { ecmaVersion: 2023, sourceType: "module", globals: { ...globals.browser } },
    rules: {
      "no-console": "error",
      "no-implicit-globals": "error",
      "no-var": "error",
      "prefer-const": "error",
      eqeqeq: ["error", "smart"],
    },
  },
  { files: ["web/sw.js"], languageOptions: { sourceType: "script", globals: { ...globals.serviceworker } } },
];
