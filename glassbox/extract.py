"""
extract.py — walk an agent's AST and extract the I/O surface.

Rules:
  - Only calls into glassbox_sdk are permitted for I/O.
  - Any import of a forbidden module raises NotInVerifiableSubset.
  - Any glassbox_sdk call whose argument is a string literal → Concrete(value).
  - Any glassbox_sdk call whose argument is not a literal → rejected (Symbolic
    args are deferred to v1; v0 rejects them at extract time).
"""
from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path

# ---------------------------------------------------------------------------
# Forbidden I/O modules / names
# ---------------------------------------------------------------------------

FORBIDDEN_MODULES: frozenset[str] = frozenset(
    [
        "open",
        "io",
        "os",
        "subprocess",
        "socket",
        "requests",
        "urllib",
        "httpx",
        "aiohttp",
        "asyncio",
        "mcp",
        "builtins",
        "importlib",
        "ctypes",
        "cffi",
    ]
)

# Top-level builtins that perform I/O
FORBIDDEN_BUILTINS: frozenset[str] = frozenset(["open", "__import__", "exec", "eval"])

# glassbox_sdk ops we recognise
SDK_OPS: frozenset[str] = frozenset(["read", "write", "fetch", "call_tool"])

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Op:
    kind: str          # "read" | "write" | "fetch" | "call"
    target: str        # the concrete string argument
    line: int


@dataclass(frozen=True)
class NotInVerifiableSubset(Exception):
    line: int
    call: str
    reason: str

    def __str__(self) -> str:
        return f"line {self.line}: {self.reason} ({self.call!r})"


@dataclass(frozen=True)
class SymbolicArgument(Exception):
    line: int
    call: str

    def __str__(self) -> str:
        return (
            f"line {self.line}: symbolic argument in {self.call!r} — "
            "v0 only supports literal string arguments"
        )


# ---------------------------------------------------------------------------
# AST helpers
# ---------------------------------------------------------------------------


def _literal_str(node: ast.expr) -> str | None:
    """Return the string value if node is a string constant, else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    # Handle e.g.  Resource("./foo")  — we look one level deeper
    if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords:
        return _literal_str(node.args[0])
    return None


def _module_root(node: ast.expr) -> str:
    """Return the root name of an attribute chain: a.b.c → 'a'."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return _module_root(node.value)
    return ""


# ---------------------------------------------------------------------------
# Visitor
# ---------------------------------------------------------------------------


class _Visitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.ops: list[Op] = []
        self._sdk_names: set[str] = set()   # local names bound to sdk functions
        self._sdk_aliases: set[str] = set() # module aliases for glassbox_sdk

    # ------------------------------------------------------------------
    # Track imports
    # ------------------------------------------------------------------

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            root = alias.name.split(".")[0]
            if root in FORBIDDEN_MODULES:
                raise NotInVerifiableSubset(
                    line=node.lineno,
                    call=alias.name,
                    reason=f"import of forbidden module '{alias.name}'",
                )
            if alias.name == "glassbox_sdk":
                local = alias.asname or "glassbox_sdk"
                self._sdk_aliases.add(local)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        root = module.split(".")[0]
        if root in FORBIDDEN_MODULES:
            raise NotInVerifiableSubset(
                line=node.lineno,
                call=module,
                reason=f"import from forbidden module '{module}'",
            )
        if module == "glassbox_sdk":
            for alias in node.names:
                local = alias.asname or alias.name
                if alias.name in SDK_OPS:
                    self._sdk_names.add(local)
                # also track type names so we don't reject them

    # ------------------------------------------------------------------
    # Track calls
    # ------------------------------------------------------------------

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func

        # Direct call:  read(Resource(...))  /  fetch(Url(...))
        if isinstance(func, ast.Name):
            name = func.id
            # Forbidden builtins
            if name in FORBIDDEN_BUILTINS:
                raise NotInVerifiableSubset(
                    line=node.lineno,
                    call=name,
                    reason=f"use of forbidden builtin '{name}'",
                )
            if name in self._sdk_names:
                self._record_sdk_call(name, node)

        # Attribute call:  glassbox_sdk.read(...)  /  sdk.fetch(...)
        elif isinstance(func, ast.Attribute):
            root = _module_root(func.value)
            if root in self._sdk_aliases and func.attr in SDK_OPS:
                self._record_sdk_call(func.attr, node)
            # Check for forbidden module attribute access used as a call
            elif root in FORBIDDEN_MODULES:
                raise NotInVerifiableSubset(
                    line=node.lineno,
                    call=f"{root}.{func.attr}",
                    reason=f"call into forbidden module '{root}'",
                )

        self.generic_visit(node)

    def _record_sdk_call(self, op_name: str, node: ast.Call) -> None:
        kind_map = {"read": "read", "write": "write", "fetch": "fetch", "call_tool": "call"}
        kind = kind_map[op_name]

        # For write/call_tool the first arg is the resource/tool; second is data/args
        arg_node = node.args[0] if node.args else None
        if arg_node is None:
            raise NotInVerifiableSubset(
                line=node.lineno,
                call=op_name,
                reason=f"{op_name}() called with no arguments",
            )

        target = _literal_str(arg_node)
        if target is None:
            raise SymbolicArgument(line=node.lineno, call=op_name)

        self.ops.append(Op(kind=kind, target=target, line=node.lineno))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def extract_ops(source: str) -> list[Op]:
    """
    Parse `source` (Python source text) and return the list of SDK ops.

    Raises:
      NotInVerifiableSubset  — agent uses forbidden I/O
      SymbolicArgument       — agent passes non-literal argument to SDK call
      SyntaxError            — source is not valid Python
    """
    tree = ast.parse(source)
    visitor = _Visitor()
    visitor.visit(tree)
    return visitor.ops


def extract_file(path: Path) -> tuple[list[Op], str]:
    """Convenience: read file, extract ops, return (ops, sha256_of_source)."""
    source = path.read_text()
    ops = extract_ops(source)
    digest = hashlib.sha256(source.encode()).hexdigest()
    return ops, digest
