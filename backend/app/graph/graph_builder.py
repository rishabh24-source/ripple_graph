
import ast
from pathlib import PurePosixPath

import networkx as nx

from app.engine.graph import CONFIDENCE_DEFAULTS, graph_summary

# ---------------------------------------------------------
# Module and import helpers
# ---------------------------------------------------------

def get_module_name(file_path: str) -> str:
    path = PurePosixPath(file_path)
    parts = list(path.with_suffix("").parts)

    if parts and parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts) or "__root__"


def resolve_relative_import(
    current_module: str,
    file_path: str,
    imported_module: str | None,
    level: int,
) -> str:
    """
    Resolve Python relative imports.

    from .utils import helper
    from ..services import helper
    from . import utils

    Handles __init__.py package semantics.
    """
    if level == 0:
        return imported_module or ""

    if PurePosixPath(file_path).name == "__init__.py":
        package_parts = current_module.split(".")
    else:
        package_parts = current_module.split(".")[:-1]

    remove_count = level - 1

    if remove_count:
        package_parts = package_parts[:-remove_count]

    if imported_module:
        package_parts.extend(imported_module.split("."))

    return ".".join(package_parts)


def get_attribute_chain(node):
    """
    Convert an AST expression into a dotted name.

    payments.process_payment -> ["payments", "process_payment"]

    Returns None for complex/dynamic expressions.
    """
    if isinstance(node, ast.Name):
        return [node.id]

    if isinstance(node, ast.Attribute):
        parent = get_attribute_chain(node.value)

        if parent is not None:
            return parent + [node.attr]

    return None


def get_call_chain(expression: str):
    try:
        node = ast.parse(expression, mode="eval").body
        return get_attribute_chain(node)
    except (SyntaxError, ValueError):
        return None


# ---------------------------------------------------------
# Main graph builder
# ---------------------------------------------------------

def build_dependency_graph(index_data: dict) -> nx.DiGraph:

    graph = nx.DiGraph()

    files = index_data.get("files", [])
    symbols = index_data.get("symbols", [])
    imports = index_data.get("imports", [])
    calls = index_data.get("calls", [])

    module_to_file = {}
    file_to_module = {}

    symbol_by_id = {}
    symbols_by_qualified_name = {}
    symbols_by_file = {}

    # Each file gets its own import namespace.
    import_bindings = {}

    # -----------------------------------------------------
    # 1. Create file and module nodes
    # -----------------------------------------------------

    for file_info in files:

        file_path = file_info.get("path")

        if not file_path:
            continue

        module_name = (
            file_info.get("module")
            or get_module_name(file_path)
        )

        file_node = f"file:{file_path}"
        module_node = f"module:{module_name}"

        module_to_file[module_name] = file_path
        file_to_module[file_path] = module_name

        graph.add_node(
            file_node,
            node_type="file",
            label=PurePosixPath(file_path).name,
            file=file_path,
            module=module_name,
        )

        graph.add_node(
            module_node,
            node_type="module",
            label=module_name,
            module=module_name,
        )

        graph.add_edge(
            module_node,
            file_node,
            relation="CONTAINS_FILE",
        )

    def resolve_indexed_module(module_name: str) -> str:
        """
        Match an import name to an indexed repository module.

        Exact matches take priority. A suffix match is accepted only
        when exactly one indexed module matches.
        """
        if not module_name:
            return module_name

        if module_name in module_to_file:
            return module_name

        candidates = [
            indexed_module
            for indexed_module in module_to_file
            if indexed_module.endswith("." + module_name)
        ]

        if len(candidates) == 1:
            return candidates[0]

        return module_name

    # -----------------------------------------------------
    # 2. Create symbol nodes and lookup tables
    # -----------------------------------------------------

    for symbol in symbols:

        symbol_id = symbol.get("symbol_id")
        file_path = symbol.get("file")

        if not symbol_id or not file_path:
            continue

        module_name = file_to_module.get(
            file_path,
            get_module_name(file_path),
        )

        qualified_name = symbol.get("qualified_name")

        symbol_node = f"symbol:{symbol_id}"
        file_node = f"file:{file_path}"

        graph.add_node(
            symbol_node,
            node_type="symbol",
            label=symbol.get("name", "unknown"),
            symbol_id=symbol_id,
            name=symbol.get("name"),
            qualified_name=qualified_name,
            symbol_type=symbol.get("type"),
            file=file_path,
            module=module_name,
            line_start=symbol.get("start_line"),
            line_end=symbol.get("end_line"),
            parameters=symbol.get("parameters"),
            return_annotation=symbol.get("return_annotation"),
            decorators=symbol.get("decorators", []),
            bases=symbol.get("bases", []),
            docstring=symbol.get("docstring"),
        )

        if file_node in graph:
            graph.add_edge(
                file_node,
                symbol_node,
                relation="CONTAINS_SYMBOL",
            )

        symbol_by_id[symbol_id] = symbol

        if qualified_name:
            symbols_by_qualified_name.setdefault(
                qualified_name, []
            ).append(symbol)

        symbols_by_file.setdefault(
            file_path, []
        ).append(symbol)

    # -----------------------------------------------------
    # 3. Build import bindings and IMPORTS edges
    # -----------------------------------------------------

    for import_info in imports:

        source_file = import_info.get("file")

        if not source_file:
            continue

        source_module = file_to_module.get(
            source_file,
            get_module_name(source_file),
        )

        source_node = f"module:{source_module}"

        bindings = import_bindings.setdefault(
            source_file, {}
        )

        import_type = import_info.get("type")
        imported_module = import_info.get("module")
        level = import_info.get("level", 0)

        base_module = resolve_relative_import(
            source_module,
            source_file,
            imported_module,
            level,
        )
        base_module = resolve_indexed_module(base_module)

        # Handle: import package.module [as alias]
        if import_type == "import":

            full_module = imported_module or ""

            if not full_module:
                continue

            local_name = (
                import_info.get("imported_name")
                or full_module.split(".")[0]
            )

            # Without an alias, Python binds the top-level
            # package name, not the entire dotted module.
            target_module = (
                full_module
                if import_info.get("imported_name")
                else full_module.split(".")[0]
            )
            target_module = resolve_indexed_module(target_module)

            bindings.setdefault(local_name, []).append({
                "kind": "module",
                "target": target_module,
            })

            if target_module in module_to_file:
                graph.add_edge(
                    source_node,
                    f"module:{target_module}",
                    relation="IMPORTS",
                    line=import_info.get("line"),
                    imported_name=full_module,
                    alias=import_info.get("imported_name"),
                    resolved=True,
                )

        # Handle: from package import function [as alias]
        elif import_type == "from_import":

            names = import_info.get("names", [])

            for imported_item in names:

                name = imported_item.get("name")

                if not name or name == "*":
                    continue

                local_name = (
                    imported_item.get("alias") or name
                )

                target_qualified_name = (
                    f"{base_module}.{name}"
                    if base_module
                    else name
                )

                symbol_targets = (
                    symbols_by_qualified_name.get(
                        target_qualified_name, []
                    )
                )

                submodule_exists = (
                    target_qualified_name in module_to_file
                )

                # Keep all possible targets. If Python's
                # import semantics cannot be determined
                # statically, the resolver will not guess.
                if symbol_targets:
                    for target in symbol_targets:
                        bindings.setdefault(
                            local_name, []
                        ).append({
                            "kind": "symbol",
                            "target": target["symbol_id"],
                        })

                elif not submodule_exists:
                    # This name may be re-exported by the imported module.
                    # Resolve it after all import bindings have been built.
                    bindings.setdefault(
                        local_name, []
                    ).append({
                        "kind": "reexport",
                        "module": base_module,
                        "name": name,
                    })

                if submodule_exists:
                    bindings.setdefault(
                        local_name, []
                    ).append({
                        "kind": "module",
                        "target": target_qualified_name,
                    })

            if base_module in module_to_file:
                graph.add_edge(
                    source_node,
                    f"module:{base_module}",
                    relation="IMPORTS",
                    line=import_info.get("line"),
                    imported_names=names,
                    resolved=True,
                )

    # -----------------------------------------------------
    # 4. Build call-resolution lookup helpers
    # -----------------------------------------------------

    def get_symbol_node(symbol):
        return f"symbol:{symbol['symbol_id']}"

    def unique_symbol(candidates):
        """
        Return a symbol only when exactly one candidate
        exists. Never guess between duplicate definitions.
        """
        unique = {
            candidate["symbol_id"]: candidate
            for candidate in candidates
        }

        if len(unique) == 1:
            return next(iter(unique.values()))

        return None

    def resolve_qualified_name(qualified_name):
        return unique_symbol(
            symbols_by_qualified_name.get(
                qualified_name, []
            )
        )

    def resolve_reexported_symbol(
        module_name: str,
        imported_name: str,
        visited=None,
    ):
        """
        Follow imported names through re-exporting modules.

        Return a symbol only when exactly one target can be established.
        A visited set prevents infinite recursion through circular imports.
        """
        if visited is None:
            visited = set()

        key = (module_name, imported_name)

        if key in visited:
            return None

        visited.add(key)

        # Prefer a definition physically declared in this module.
        direct_target = resolve_qualified_name(
            f"{module_name}.{imported_name}"
        )
        if direct_target:
            return direct_target

        module_file = module_to_file.get(module_name)
        if not module_file:
            return None

        bindings = import_bindings.get(module_file, {}).get(
            imported_name, []
        )
        possible_targets = []

        for binding in bindings:
            if binding["kind"] == "symbol":
                target = symbol_by_id.get(binding["target"])
                if target:
                    possible_targets.append(target)

            elif binding["kind"] == "reexport":
                target = resolve_reexported_symbol(
                    binding["module"],
                    binding["name"],
                    visited,
                )
                if target:
                    possible_targets.append(target)

        return unique_symbol(possible_targets)

    def resolve_call_target(
        chain,
        caller,
        file_path,
        module_name,
    ):
        if not chain:
            return None

        bindings = import_bindings.get(file_path, {})

        first_name = chain[0]
        remaining = chain[1:]

        # A. Resolve imported names and aliases.
        if first_name in bindings:

            possible_targets = []

            for binding in bindings[first_name]:

                if binding["kind"] == "symbol":

                    target = symbol_by_id.get(
                        binding["target"]
                    )

                    if not target:
                        continue

                    if remaining:
                        target_name = (
                            target["qualified_name"]
                            + "."
                            + ".".join(remaining)
                        )

                        resolved = resolve_qualified_name(
                            target_name
                        )

                        if resolved:
                            possible_targets.append(resolved)
                    else:
                        possible_targets.append(target)

                elif binding["kind"] == "module":

                    target_name = binding["target"]

                    if remaining:
                        target_name += "." + ".".join(
                            remaining
                        )

                        resolved = resolve_qualified_name(
                            target_name
                        )

                        if resolved:
                            possible_targets.append(resolved)

                elif binding["kind"] == "reexport":
                    target = resolve_reexported_symbol(
                        binding["module"],
                        binding["name"],
                    )

                    if target and not remaining:
                        possible_targets.append(target)

                    elif target and remaining:
                        target_name = (
                            target["qualified_name"]
                            + "."
                            + ".".join(remaining)
                        )
                        resolved = resolve_qualified_name(target_name)

                        if resolved:
                            possible_targets.append(resolved)

            return unique_symbol(possible_targets)

        # B. Resolve self.method() and cls.method().
        if first_name in ("self", "cls") and caller:

            caller_name = caller.get("qualified_name", "")

            parts = caller_name.split(".")

            if len(parts) >= 3:
                class_name = ".".join(parts[:-1])

                target_name = (
                    class_name
                    + "."
                    + ".".join(remaining)
                )

                return resolve_qualified_name(target_name)

        # C. Resolve direct calls in the current module.
        target_name = (
            module_name + "." + ".".join(chain)
        )

        target = resolve_qualified_name(target_name)

        if target:
            return target

        # D. Resolve an already-qualified project name.
        return resolve_qualified_name(".".join(chain))

    # -----------------------------------------------------
    # 5. Resolve function calls
    # -----------------------------------------------------

    resolved_calls = 0
    unresolved_calls = 0
    unresolved_reasons = {}

    for call in calls:

        caller_id = call.get("caller")
        callee_expression = call.get("callee")
        file_path = call.get("file")
        line = call.get("line")

        if not file_path or not callee_expression:
            unresolved_calls += 1
            continue

        module_name = file_to_module.get(
            file_path,
            get_module_name(file_path),
        )

        chain = get_call_chain(callee_expression)

        if not chain:
            unresolved_calls += 1
            unresolved_reasons["dynamic_expression"] = (
                unresolved_reasons.get(
                    "dynamic_expression", 0
                ) + 1
            )
            continue

        caller = symbol_by_id.get(caller_id)

        if caller:
            caller_node = get_symbol_node(caller)
        else:
            caller_node = f"module:{module_name}"

        if caller_node not in graph:
            unresolved_calls += 1
            continue

        target = resolve_call_target(
            chain,
            caller,
            file_path,
            module_name,
        )

        if not target:
            unresolved_calls += 1
            continue

        target_node = get_symbol_node(target)

        # Preserve every call location instead of
        # overwriting repeated calls between two symbols.
        if graph.has_edge(caller_node, target_node):
            edge = graph[caller_node][target_node]

            if edge.get("relation") == "CALLS":
                edge.setdefault("call_sites", []).append({
                    "line": line,
                    "expression": callee_expression,
                    "file": file_path,
                })
                edge["call_count"] = len(
                    edge["call_sites"]
                )
            else:
                graph.add_edge(
                    caller_node,
                    target_node,
                    relation="CALLS",
                    call_sites=[{
                        "line": line,
                        "expression": callee_expression,
                        "file": file_path,
                    }],
                    call_count=1,
                )
        else:
            graph.add_edge(
                caller_node,
                target_node,
                relation="CALLS",
                call_sites=[{
                    "line": line,
                    "expression": callee_expression,
                    "file": file_path,
                }],
                call_count=1,
            )

        resolved_calls += 1

    # Inheritance edges are explicit so reverse traversal can be configured independently.
    # Bases are linked only when their static qualified name resolves uniquely; this is the
    # conservative first step of Python's C3 lookup rather than an unsound name guess.
    for symbol in symbols:
        if symbol.get("type") != "class":
            continue
        child = get_symbol_node(symbol)
        for base_name in symbol.get("bases", []):
            candidates = symbols_by_qualified_name.get(base_name, [])
            if not candidates and "." not in base_name:
                candidates = symbols_by_qualified_name.get(
                    f"{get_module_name(symbol['file'])}.{base_name}", []
                )
            base = unique_symbol(candidates)
            if base:
                graph.add_edge(
                    child,
                    get_symbol_node(base),
                    relation="INHERITS",
                    resolution="inheritance",
                    confidence=0.8,
                    evidence=[{"file": symbol["file"], "expression": base_name}],
                )

    dynamic_names = {"getattr", "eval", "exec", "partial", "mock.patch", "import_module"}
    unresolved_sites = [
        {"file": call.get("file"), "line": call.get("line"), "expression": call.get("callee"), "reason": "dynamic_call"}
        for call in calls
        if call.get("callee") in dynamic_names or str(call.get("callee", "")).endswith(".import_module")
    ]

    # -----------------------------------------------------
    # 6. Graph statistics
    # -----------------------------------------------------

    node_counts = {}
    edge_counts = {}

    for _, attributes in graph.nodes(data=True):
        node_type = attributes.get(
            "node_type", "unknown"
        )
        node_counts[node_type] = (
            node_counts.get(node_type, 0) + 1
        )

    for _, _, attributes in graph.edges(data=True):
        relation = attributes.get(
            "relation", "unknown"
        )
        edge_counts[relation] = (
            edge_counts.get(relation, 0) + 1
        )

    # Normalize legacy edges into the graph-v2 contract at one boundary.  Existing clients
    # retain call_sites while new consumers receive confidence/resolution/evidence everywhere.
    for _source, _target, attributes in graph.edges(data=True):
        relation = attributes.get("relation", "unknown")
        resolution = "import" if relation == "IMPORTS" else "exact"
        attributes.setdefault("resolution", resolution)
        attributes.setdefault("confidence", CONFIDENCE_DEFAULTS[resolution])
        attributes.setdefault("evidence", attributes.get("call_sites", []))
    graph.graph["version"] = 2
    graph.graph["unresolved_sites"] = sorted(unresolved_sites, key=lambda item: (item["file"] or "", item["line"] or 0))
    graph.graph["graph_v2_summary"] = graph_summary(graph)
    graph.graph["statistics"] = {
        "indexed_files": len(files),
        "indexed_symbols": len(symbols),
        "indexed_imports": len(imports),
        "indexed_calls": len(calls),
        "resolved_calls": resolved_calls,
        "unresolved_calls": unresolved_calls,
        "node_counts": node_counts,
        "edge_counts": edge_counts,
    }

    return graph
