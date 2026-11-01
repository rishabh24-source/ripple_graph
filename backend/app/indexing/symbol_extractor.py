
import ast
from pathlib import Path


def get_expression(node):
    """Convert an AST expression into readable Python code."""
    try:
        return ast.unparse(node)
    except Exception:
        return "<unresolved>"


class SymbolExtractor(ast.NodeVisitor):

    def __init__(self, module_name, file_path, source):
        self.module_name = module_name
        self.file_path = file_path
        self.source = source

        self.symbols = []
        self.imports = []
        self.calls = []

        # Human-readable scope names.
        self.scope = []

        # Scope types: class or function.
        self.scope_kinds = []

        # Unique IDs for the current enclosing definitions.
        self.scope_symbol_ids = []

    def current_symbol(self):
        """
        Return the unique ID of the enclosing function/method.

        Calls outside any definition belong to the module.
        """
        if self.scope_symbol_ids:
            return self.scope_symbol_ids[-1]

        return f"module:{self.module_name}"

    def current_qualified_name(self):
        if self.scope:
            return ".".join([self.module_name] + self.scope)

        return f"module:{self.module_name}"

    def make_symbol_id(self, qualified_name, node):
        """
        Generate a unique symbol ID.

        Line and column distinguish multiple definitions
        with the same qualified name.
        """
        return (
            f"{qualified_name}"
            f"@{node.lineno}:{node.col_offset}"
        )

    def visit_ClassDef(self, node):
        parent_scope = self.scope.copy()

        qualified_name = ".".join(
            [self.module_name] + parent_scope + [node.name]
        )

        symbol_id = self.make_symbol_id(
            qualified_name,
            node,
        )

        self.symbols.append({
            "symbol_id": symbol_id,
            "name": node.name,
            "qualified_name": qualified_name,
            "type": "class",
            "file": self.file_path,
            "start_line": node.lineno,
            "end_line": node.end_lineno,
            "decorators": [
                get_expression(item)
                for item in node.decorator_list
            ],
            "bases": [
                get_expression(base)
                for base in node.bases
            ],
            "docstring": ast.get_docstring(node),
        })

        self.scope.append(node.name)
        self.scope_kinds.append("class")
        self.scope_symbol_ids.append(symbol_id)

        for statement in node.body:
            self.visit(statement)

        self.scope.pop()
        self.scope_kinds.pop()
        self.scope_symbol_ids.pop()

    def visit_FunctionDef(self, node):
        self._visit_function(node, False)

    def visit_AsyncFunctionDef(self, node):
        self._visit_function(node, True)

    def _visit_function(self, node, is_async):

        if self.scope_kinds and self.scope_kinds[-1] == "class":
            symbol_type = (
                "async_method" if is_async else "method"
            )

        elif "function" in self.scope_kinds:
            symbol_type = "nested_function"

        else:
            symbol_type = (
                "async_function" if is_async else "function"
            )

        qualified_name = ".".join(
            [self.module_name] + self.scope + [node.name]
        )

        symbol_id = self.make_symbol_id(
            qualified_name,
            node,
        )

        start_line = min(
            [node.lineno] +
            [item.lineno for item in node.decorator_list]
        )

        self.symbols.append({
            "symbol_id": symbol_id,
            "name": node.name,
            "qualified_name": qualified_name,
            "type": symbol_type,
            "file": self.file_path,
            "start_line": start_line,
            "end_line": node.end_lineno,
            "parameters": get_expression(node.args),
            "return_annotation": (
                get_expression(node.returns)
                if node.returns else None
            ),
            "decorators": [
                get_expression(item)
                for item in node.decorator_list
            ],
            "docstring": ast.get_docstring(node),
        })

        self.scope.append(node.name)
        self.scope_kinds.append("function")
        self.scope_symbol_ids.append(symbol_id)

        for statement in node.body:
            self.visit(statement)

        self.scope.pop()
        self.scope_kinds.pop()
        self.scope_symbol_ids.pop()

    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append({
                "file": self.file_path,
                "module": alias.name,
                "imported_name": alias.asname,
                "line": node.lineno,
                "type": "import",
            })

    def visit_ImportFrom(self, node):
        self.imports.append({
            "file": self.file_path,
            "module": node.module,
            "level": node.level,
            "names": [
                {
                    "name": alias.name,
                    "alias": alias.asname,
                }
                for alias in node.names
            ],
            "line": node.lineno,
            "type": "from_import",
        })

    def visit_Call(self, node):
        self.calls.append({
            "caller": self.current_symbol(),
            "caller_qualified_name": (
                self.current_qualified_name()
            ),
            "callee": get_expression(node.func),
            "file": self.file_path,
            "line": node.lineno,
        })

        self.generic_visit(node)


def extract_symbols(
    tree: ast.AST,
    file_path: str,
    source: str,
) -> dict:

    relative = Path(file_path)

    module_parts = list(
        relative.with_suffix("").parts
    )

    if module_parts and module_parts[-1] == "__init__":
        module_parts.pop()

    module_name = ".".join(module_parts) or "__root__"

    extractor = SymbolExtractor(
        module_name,
        file_path,
        source,
    )

    extractor.visit(tree)

    return {
        "module": module_name,
        "file": file_path,
        "symbols": extractor.symbols,
        "imports": extractor.imports,
        "calls": extractor.calls,
    }
