# Run order

| Prompt | Title | Depends on |
|---|---|---|
| P00 | Tooling, CI, lint, coverage floor | - |
| P01 | Database migrations, settings, storage layout | P00 |
| P02 | Background jobs and worker | P01 |
| P03 | Editing and changes API | P01 |
| P04 | Frontend foundation and editing UI | P02, P03 |
| P05 | Engine core: revisions, baseline index, atomic changes | P03 |
| P06 | Graph v2: inheritance, confidence, type hints, AnalysisConfig | P05 |
| P07 | Test discovery | P06 |
| P08 | Breakage detector | P06 |
| P09 | Risk score, decision gate, analysis pipeline | P07, P08, P02 |
| P10 | Impact UI | P09, P04 |
| P11 | Evaluation harness, part 1 (test selection) | P09 |
| P12 | Retrieval | P05 |
| P13 | LLM layer | P12 |
| P14 | Suggestions API and apply/verify UI | P13, P10 |
| P15 | Test runner (local sandbox) | P09 |
| P16 | AI test generation | P15, P13 |
| P17 | Evaluation part 2, calibration, model bake-off | P11, P14, P16 |
| P18 | CLI | P09 |
| P19 | GitHub Action and fix-PR automation | P18, P14 |
| P20 | Notifications | P09, P02 |
| P21 | Auth, isolation, limits, retention | P02 |
| P22 | App completion (UX, settings, onboarding, a11y) | P10, P14, P20, P21 |
| P23 | Telemetry in code | P09, P13 |
| P24 | Docker and Compose | P22, P23 |
| P25 | Kubernetes, sandbox Job, NetworkPolicy, autoscaling | P24, P15 |
| P26 | Observability stack on Kubernetes | P23, P25 |
| P27 | CI/CD, images, kind end-to-end, backups | P25, P26 |
| P28 | Load, autoscaling proof, resilience, security review | P27 |
| P29 | Documentation, demo, report, final acceptance | all |

P11-P17 can run in parallel with P18-P21 on different branches once P09 is merged.
