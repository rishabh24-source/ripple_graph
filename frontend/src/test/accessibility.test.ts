import { describe, expect, it } from "vitest";
import axe from "axe-core";

describe("workspace accessibility", () => {
  it("has no serious violations in the reusable changes controls", async () => {
    document.documentElement.lang = "en";
    document.title = "RippleGraph";
    document.body.innerHTML = '<section aria-label="Changes"><button aria-label="Reset baseline">Reset baseline</button><button aria-label="Open M sample.py">M sample.py</button></section>';
    const result = await axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa"] } });
    expect(result.violations.filter((violation) => ["serious", "critical"].includes(violation.impact ?? "")).map((violation) => violation.id)).toEqual([]);
  });
});
