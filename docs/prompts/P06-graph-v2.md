# P06 - Graph v2: inheritance, confidence, type hints

**Depends on:** P05. **Goal:** a materially better static call/dependency graph for Python, with
honest confidence and soundness reporting.

## Context
`engine`/`graph_builder.py` resolves imports, re-exports, `self.m()`, same-module calls; unresolved
calls are counted by reason. No INHERITS edges (bases are stored but unused); IMPORTS ignored by
BFS; `impact_analyzer` skips already-visited nodes, so evidence from other paths is lost.

## Requirements
1. Edge model: every edge has `relation`, `confidence` in (0,1], `resolution` kind
   (`exact_import`, `same_module`, `self_method`, `mro`, `typed_receiver`, `local_inferred`,
   `unique_name_cha`, `cha_fanout`, `decorator`, `dynamic_unresolved`), and evidence list
   (file, line, expression). Defaults live in one table in code, documented in `docs/RISK.md`.
2. INHERITS edges from `bases` (resolve through imports/same module; record unresolved bases).
   Build MRO (C3) for classes in the repo; resolve `self.m()`, `cls.m()`, `super().m()`,
   and attribute calls through the MRO. Overrides: a call dispatched on a base type gains a
   low-confidence edge to each overriding subclass method (class hierarchy analysis).
3. Calls to a class name are calls to `__init__` (and `__new__`/`__post_init__` for dataclasses).
4. Receiver typing: intraprocedural inference for `x = Foo(...)`, `x: Foo`, parameter
   annotations, `self.attr` assigned in `__init__` from annotated params; then `x.m()` resolves
   with `typed_receiver` confidence. Fallback: unique method name across repo (`unique_name_cha`),
   else fan-out to all same-named methods with confidence 1/|targets| capped.
5. Dynamic features: `getattr`, `importlib.import_module`, `eval/exec`, `__import__`,
   decorators that wrap functions, `functools.partial`, string-based `mock.patch("a.b.c")`
   targets (create edges of kind `string_ref`). Record each as a dynamic site with reason; export
   `unresolved_ratio` overall and per reason.
6. Conditional/`try` imports, `__all__`, `from x import *`, `TYPE_CHECKING` imports (typing-only
   edges flagged `type_only`).
7. `impact_analyzer` rewrite in `engine/impact.py`: reverse traversal over CALLS, IMPORTS,
   INHERITS per `AnalysisConfig`; BFS that records ALL shortest-path predecessors (a DAG of
   evidence), tracks the best-confidence path (max product) AND shortest hop distance separately,
   respects `max_depth`, handles cycles, is iterative (no recursion limits), deterministic.
8. Performance: indexed lookups only; build graph for a synthetic 100k-LOC repo in a measured
   time (record in report, set a regression test budget with generous headroom).
9. Persist graph with schema version; GraphStore (P02) loads lazily.

## Tests
Per resolution kind a minimal fixture; inheritance (override vs inherit), `super()`, multiple
inheritance diamond, dataclass init, typed receiver, CHA fan-out confidence, dynamic sites counted
by reason, cycles, evidence from two paths preserved, switch semantics (each AnalysisConfig flag),
equivalence test: with only CALLS enabled and no new resolution kinds, results on existing
fixtures equal the old analyzer's, perf budget test.

## Acceptance
Full suites green; graph summary endpoint reports edge counts by relation/resolution and the
unresolved ratio by reason.
