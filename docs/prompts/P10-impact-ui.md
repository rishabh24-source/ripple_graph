# P10 - Impact UI

**Depends on:** P09, P04. **Goal:** reviewers reach a confident Go/No-Go decision from the UI alone.

## Requirements
1. "Analyze changes" button (no pasted diff) -> `POST /analyze` job -> progress -> result page.
   Keep the old diff page reachable but labelled deprecated.
2. Decision banner (GO / REVIEW / NO_GO) with reasons and caveats (unresolved ratio, dynamic
   sites, parse errors). Never present the gate as a guarantee.
3. Panels: changed symbols (type chips: added/deleted/body/signature/renamed/cosmetic);
   layered impact tree reusing the existing Dagre/React Flow layout, coloured by severity
   (BREAKS red, NEEDS_REVIEW amber, SAFE green), tests drawn with dashed borders, edge style by
   resolution kind/confidence (tooltip), collapse beyond depth 2, expand on click, minimap, search;
   ranked table (score, severity, hop, confidence, test coverage, evidence count) with sorting,
   filtering, virtualisation (>= 5,000 rows smooth); affected tests list with reason + copyable
   `pytest` command; per-item detail drawer with the score breakdown and affecting changes.
4. Click anything -> open the file at that line in Monaco with the line highlighted (and gutter
   marker for BREAKS call sites). Deep-linkable (`?file=&line=`).
5. Export as Markdown (server `report.md`) and JSON download.
6. Split the giant `DependencyGraph.tsx` into focused components/hooks while preserving behaviour;
   cover with component tests so the refactor is safe. Colour is never the only signal (icons +
   labels), contrast meets WCAG AA.
7. Performance: graph with 5,000 nodes interactive; measure and record.

## Tests
Vitest: severity mapping, table sorting/filtering, tree layering; Playwright: edit a signature ->
Analyze -> NO_GO -> click a BREAKS row -> editor opens correct file/line highlighted -> export
Markdown matches server report; axe has no serious violations.

## Acceptance
Lint, build, unit and e2e pass; performance numbers recorded in `docs/PERF.md`.
