import { readFileSync } from "node:fs";
import { render } from "./generate-openapi-types.mjs";

const [schemaPath] = process.argv.slice(2);
if (!schemaPath) throw new Error("Usage: check-openapi-types.mjs <backend-openapi.json>");
const generated = readFileSync(new URL("../src/services/openapi.ts", import.meta.url), "utf8");
const expected = render(JSON.parse(readFileSync(schemaPath, "utf8")));
if (generated !== expected) {
  throw new Error("OpenAPI types are stale: generate the backend schema, then run npm run types:generate.");
}
console.log("OpenAPI types match the backend-generated schema.");
