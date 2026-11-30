import { describe, expect, it } from "vitest";

import { render } from "./generate-openapi-types.mjs";

describe("render", () => {
  it("renders FastAPI component schemas deterministically", () => {
    const schema = {
      components: {
        schemas: {
          Result: {
            type: "object",
            required: ["items"],
            properties: {
              items: { type: "array", items: { $ref: "#/components/schemas/Item" } },
              next: { anyOf: [{ type: "string" }, { type: "null" }] },
            },
          },
          Item: { type: "object", required: ["id"], properties: { id: { type: "integer" } } },
        },
      },
    };

    expect(render(schema)).toBe(
      [
        "/** Generated from FastAPI's OpenAPI schema; do not edit manually. */",
        "export type Item = { \"id\": number };",
        "export type Result = { \"items\": Array<Item>; \"next\"?: string | null };",
        "",
      ].join("\n"),
    );
  });
});
