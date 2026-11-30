# P21 — Documentation, reproducible demo and final acceptance
**Source:** original P29. **Depends on:** all previous phases.

## Requirements
- Rewrite README for purpose/users/features, architecture diagram, Compose quick start, local dev, kind deployment, full environment-variable reference, privacy/security, limitations and roadmap.
- Complete ARCHITECTURE, OPERATIONS, API, USER_GUIDE, ETHICS and LIMITATIONS docs. Explain dynamic dispatch/static-analysis limits, LLM uncertainty, advisory-only gate and data sent to providers.
- Add realistic seeded `demo/shop/` repository and scripted demo: upload → edit signature → analyze NO_GO → view suggestions → accept fix → re-analyze GO → run affected tests → show notification. Support Compose and kind; CI checks expected outputs.
- Generate every paper table/figure from committed experiment results with `make report-tables`; every number traces to raw data. Add threats-to-validity and reproducibility sections; compile paper in CI.
- Create acceptance matrix mapping every major capability (engine, graph, test selection, breakage, gate, RAG/LLM, CLI/CI, notifications, security, telemetry, Kubernetes/autoscaling) to exact proof command/test, status and date.
- Prepare changelog and 1.0.0 tag/release instructions. Mark STATUS complete only for verified work.

## Acceptance
A new teammate can follow README to start Compose, run demo, deploy kind, open Grafana and trigger a notification. No unexplained FAILs. Any unrun check is explicitly marked NOT RUN with exact command and reason. Full final verification report must match actual test/CI evidence.
