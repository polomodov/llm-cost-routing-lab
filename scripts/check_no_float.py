#!/usr/bin/env python3
"""Fail if a money-handling module can touch a float.

Grep is not good enough for this. It finds ``0.0`` inside a comment and misses
``float(x)``, and it has no idea that ``a / b`` produces a float from two ints.
So this walks the AST of the guarded modules and rejects three things:

* float literals
* calls to ``float()``
* true division (``/``), whose result is a float even for integer operands

Integer division (``//``) and :func:`divmod` are allowed and are what the money
arithmetic is written with.

Run via ``make lint``. Add a module to GUARDED as soon as it starts carrying
amounts -- the ledger and the pricing loader are the next two.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

GUARDED = [
    "src/gateway/money.py",
]


def violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            found.append(f"{path}:{node.lineno}: float literal {node.value!r}")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "float"
        ):
            found.append(f"{path}:{node.lineno}: call to float()")
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            found.append(
                f"{path}:{node.lineno}: true division '/' yields a float; use '//' or divmod"
            )
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Div):
            found.append(f"{path}:{node.lineno}: augmented '/=' yields a float; use '//='")

    return found


def main() -> int:
    problems: list[str] = []
    for relative in GUARDED:
        path = REPO_ROOT / relative
        if not path.exists():
            problems.append(f"{relative}: guarded module is missing")
            continue
        problems.extend(violations(path))

    if problems:
        print("no-float check failed:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1

    print(f"no-float check passed ({len(GUARDED)} guarded module(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
