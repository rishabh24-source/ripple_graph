"""AST indexing over supplied sources, never executing repository code."""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Mapping
from pathlib import PurePosixPath

from .models import FileRecord, Parameter, RevisionIndex, Symbol


def _text(node: ast.AST | None) -> str | None:
    return ast.unparse(node) if node is not None else None


def _digest(value: object) -> str:
    return hashlib.sha256(repr(value).encode()).hexdigest()


def _normal(node: ast.AST, *, docstrings: bool) -> object:
    """Return position-free AST data; optional docstrings make semantic hashing explicit."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and not docstrings:
        return ("docstring",)
    fields = []
    for name, value in ast.iter_fields(node):
        if isinstance(value, list):
            fields.append((name, tuple(_normal(item, docstrings=docstrings) if isinstance(item, ast.AST) else item for item in value)))
        elif isinstance(value, ast.AST):
            fields.append((name, _normal(value, docstrings=docstrings)))
        else:
            fields.append((name, value))
    return (type(node).__name__, tuple(fields))


def _parameters(args: ast.arguments) -> list[Parameter]:
    positional = [*args.posonlyargs, *args.args]
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    result = [Parameter(name=item.arg, kind="positional_only" if i < len(args.posonlyargs) else "positional_or_keyword", annotation=_text(item.annotation), default=_text(default)) for i, (item, default) in enumerate(zip(positional, defaults, strict=True))]
    if args.vararg:
        result.append(Parameter(name=args.vararg.arg, kind="var_positional", annotation=_text(args.vararg.annotation)))
    for item, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        result.append(Parameter(name=item.arg, kind="keyword_only", annotation=_text(item.annotation), default=_text(default)))
    if args.kwarg:
        result.append(Parameter(name=args.kwarg.arg, kind="var_keyword", annotation=_text(args.kwarg.annotation)))
    return result


def _module(path: str) -> str:
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[-1:] == ["__init__"]:
        parts.pop()
    return ".".join(parts) or "__root__"


class _Visitor(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path, self.scope, self.symbols = path, [], []
        self.module = _module(path)

    def _symbol(self, node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef, kind: str) -> None:
        qualified = ".".join([self.module, *self.scope, node.name])
        body = list(node.body)
        docstring = ast.get_docstring(node)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            body = body[1:]
        self.symbols.append(Symbol(id=f"{qualified}@{node.lineno}:{node.col_offset}", name=node.name, qualified_name=qualified, kind=kind, file=self.path, start_line=min([node.lineno, *(item.lineno for item in node.decorator_list)]), end_line=node.end_lineno or node.lineno, parameters=_parameters(node.args) if hasattr(node, "args") else [], return_annotation=_text(node.returns) if hasattr(node, "returns") else None, decorators=[ast.unparse(x) for x in node.decorator_list], bases=[ast.unparse(x) for x in node.bases] if isinstance(node, ast.ClassDef) else [], class_statements=[ast.unparse(x) for x in node.body if isinstance(node, (ast.Assign, ast.AnnAssign))] if isinstance(node, ast.ClassDef) else [], docstring=docstring, body_hash=_digest(tuple(_normal(x, docstrings=False) for x in body)), full_hash=_digest(_normal(node, docstrings=True))))
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None: self._symbol(node, "class")
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None: self._symbol(node, "function")
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None: self._symbol(node, "async_function")


def index_sources(sources: Mapping[str, str], previous: RevisionIndex | None = None) -> RevisionIndex:
    """Index UTF-8 source strings; unchanged records are reused by content hash."""
    old = {record.path: record for record in previous.files} if previous else {}
    records = []
    for path, source in sorted(sources.items()):
        content_hash = hashlib.sha256(source.encode()).hexdigest()
        if path in old and old[path].content_hash == content_hash:
            records.append(old[path])
            continue
        try:
            visitor = _Visitor(path)
            visitor.visit(ast.parse(source, filename=path))
            records.append(FileRecord(path=path, content_hash=content_hash, symbols=visitor.symbols))
        except SyntaxError as error:
            records.append(FileRecord(path=path, content_hash=content_hash, parse_error=f"{error.msg}:{error.lineno}:{error.offset}"))
    return RevisionIndex(files=records)
