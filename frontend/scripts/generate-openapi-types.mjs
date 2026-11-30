import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

function typeFor(schema) {
  if (!schema || Object.keys(schema).length === 0) return "unknown";
  if (schema.$ref) return schema.$ref.split("/").at(-1);
  if (schema.enum) return schema.enum.map((value) => JSON.stringify(value)).join(" | ");
  if (schema.anyOf) return schema.anyOf.map(typeFor).join(" | ");
  if (schema.oneOf) return schema.oneOf.map(typeFor).join(" | ");
  if (schema.type === "array") return `Array<${typeFor(schema.items)}>`;
  if (schema.type === "object" || schema.properties) {
    const required = new Set(schema.required ?? []);
    return `{ ${Object.entries(schema.properties ?? {}).map(([name, value]) => `${JSON.stringify(name)}${required.has(name) ? "" : "?"}: ${typeFor(value)}`).join("; ")} }`;
  }
  return ({ string: "string", integer: "number", number: "number", boolean: "boolean", null: "null" })[schema.type] ?? "unknown";
}

export function render(schema) {
  const definitions = Object.entries(schema.components?.schemas ?? {})
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([name, value]) => `export type ${name} = ${typeFor(value)};`);
  return [
    "/** Generated from FastAPI's OpenAPI schema; do not edit manually. */",
    ...definitions,
    "",
  ].join("\n");
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const [schemaPath, outputPath] = process.argv.slice(2);
  if (!schemaPath || !outputPath) throw new Error("Usage: generate-openapi-types.mjs <schema> <output>");
  const result = render(JSON.parse(readFileSync(schemaPath, "utf8")));
  writeFileSync(outputPath, result, "utf8");
}
