#!/usr/bin/env python3
"""
Sinh block hang so frontend tu app/frontend.py vao serve.py.

Day la script sinh ma nguon tu dong, chi dung thu vien chuan cua Python 3.

Workflow chuan:
1. Sua app/frontend.py truoc. Day la nguon su that duy nhat cho ba hang so
   INJECT, ROUTES va OLD_ROUTES. Khong sua tay cac hang so nay trong serve.py.
2. Chay script nay tu thu muc goc cua repo:
   python tools/gen-serve-constants.py
   Script se phan tich app/frontend.py bang ast, kiem tra kieu du lieu bang
   ast.literal_eval, trich doan van ban goc cua tung assignment de giu lai
   ca comment ben trong dict, roi thay block da danh dau trong serve.py.
3. Chay cac test so sanh (comparison tests) de xac nhan serve.py van khop
   voi app/frontend.py. Co the dung them che do kiem tra khong ghi file:
   python tools/gen-serve-constants.py --check

Neu --check phat hien block trong serve.py khac voi app/frontend.py thi
script se in ban tom tat khac biet (diff summary) va thoat voi ma 1,
nhung khong ghi de file dich.
"""

import argparse
import ast
import difflib
import sys
from pathlib import Path

BEGIN_MARKER = "# BEGIN GENERATED frontend constants - DO NOT EDIT"
END_MARKER = "# END GENERATED frontend constants"
REQUIRED_CONSTANTS = ("INJECT", "ROUTES", "OLD_ROUTES")


class GenError(Exception):
    """Loi ve du lieu dau vao hoac cau truc file dich."""


def validate_constant(name, value, source_path, lineno):
    where = f"{source_path}:{lineno}"
    if name == "INJECT":
        if not isinstance(value, bytes):
            raise GenError(
                f"{where}: INJECT must be bytes, got {type(value).__name__}"
            )
        if len(value) == 0:
            raise GenError(f"{where}: INJECT must be non-empty bytes")
    elif name in ("ROUTES", "OLD_ROUTES"):
        if not isinstance(value, dict):
            raise GenError(
                f"{where}: {name} must be dict, got {type(value).__name__}"
            )
        if len(value) == 0:
            raise GenError(f"{where}: {name} must be non-empty dict")
        for key, item in value.items():
            if not isinstance(key, str):
                raise GenError(
                    f"{where}: {name} keys must be str, "
                    f"got {type(key).__name__}: {key!r}"
                )
            if not isinstance(item, str):
                raise GenError(
                    f"{where}: {name}[{key!r}] must be str, "
                    f"got {type(item).__name__}: {item!r}"
                )
    else:
        raise GenError(f"{where}: unexpected constant {name!r}")


def extract_constants(source_text, source_path):
    source_lines = source_text.splitlines()
    try:
        tree = ast.parse(source_text, filename=str(source_path))
    except SyntaxError as exc:
        raise GenError(f"cannot parse {source_path}: {exc}") from exc

    found = {}
    for node in tree.body:
        target_names = []
        value_node = None
        if isinstance(node, ast.Assign):
            value_node = node.value
            for target in node.targets:
                if isinstance(target, ast.Name):
                    target_names.append(target.id)
        elif isinstance(node, ast.AnnAssign):
            if not isinstance(node.target, ast.Name):
                continue
            if node.value is None:
                continue
            target_names.append(node.target.id)
            value_node = node.value
        else:
            continue

        for name in target_names:
            if name not in REQUIRED_CONSTANTS:
                continue
            if name in found:
                raise GenError(
                    f"{source_path}:{node.lineno}: duplicate constant {name}"
                )
            if value_node is None or node.lineno is None or node.end_lineno is None:
                raise GenError(
                    f"{source_path}: cannot locate source lines for constant {name}"
                )
            # Extract the exact source text segment via lineno/end_lineno.
            # Slicing source lines (instead of rebuilding from AST) preserves
            # formatting and comments inside multi-line literals/dicts.
            segment_lines = source_lines[node.lineno - 1 : node.end_lineno]
            if not segment_lines:
                raise GenError(
                    f"{source_path}:{node.lineno}: "
                    f"empty source segment for constant {name}"
                )
            try:
                value = ast.literal_eval(value_node)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError) as exc:
                raise GenError(
                    f"{source_path}:{node.lineno}: constant {name} "
                    f"must be a literal value: {exc}"
                ) from exc
            validate_constant(name, value, source_path, node.lineno)
            found[name] = (segment_lines, value)

    missing = [name for name in REQUIRED_CONSTANTS if name not in found]
    if missing:
        raise GenError(
            f"{source_path}: missing required constant(s): {', '.join(missing)}"
        )
    return found


def build_block(found):
    block = [
        BEGIN_MARKER,
        "# Nguon su that duy nhat: app/frontend.py. Sua o do roi chay",
        "# `python tools/gen-serve-constants.py` de sinh lai block nay,",
        "# sau do chay 2 test doi chieu trong tests/test_static_frontend.py.",
    ]
    for index, name in enumerate(REQUIRED_CONSTANTS):
        if index:
            block.append("")
        block.extend(found[name][0])
    block.append(END_MARKER)
    return block


def find_markers(lines, target_path):
    begin_indices = [i for i, line in enumerate(lines) if line.strip() == BEGIN_MARKER]
    end_indices = [i for i, line in enumerate(lines) if line.strip() == END_MARKER]
    if not begin_indices:
        raise GenError(f"{target_path}: begin marker not found: {BEGIN_MARKER!r}")
    if not end_indices:
        raise GenError(f"{target_path}: end marker not found: {END_MARKER!r}")
    if len(begin_indices) > 1:
        raise GenError(f"{target_path}: duplicate begin marker: {BEGIN_MARKER!r}")
    if len(end_indices) > 1:
        raise GenError(f"{target_path}: duplicate end marker: {END_MARKER!r}")
    begin_index = begin_indices[0]
    end_index = end_indices[0]
    if end_index <= begin_index:
        raise GenError(f"{target_path}: end marker appears before begin marker")
    return begin_index, end_index


def print_summary(values):
    print(f"INJECT: {len(values['INJECT'])} bytes")
    print(f"ROUTES: {len(values['ROUTES'])} entries")
    print(f"OLD_ROUTES: {len(values['OLD_ROUTES'])} entries")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Generate frontend constants in serve.py from app/frontend.py"
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="source file (default: <root>/app/frontend.py)",
    )
    parser.add_argument(
        "--target",
        type=Path,
        default=None,
        help="target file (default: <root>/serve.py)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="check only, do not write; exit 1 and print diff summary if block differs",
    )
    args = parser.parse_args(argv)

    root = Path(__file__).resolve().parent.parent
    source = args.source if args.source is not None else root / "app" / "frontend.py"
    target = args.target if args.target is not None else root / "serve.py"

    try:
        if not source.is_file():
            raise GenError(f"source file not found: {source}")
        if not target.is_file():
            raise GenError(f"target file not found: {target}")
        source_text = source.read_text(encoding="utf-8")
        target_text = target.read_text(encoding="utf-8")

        found = extract_constants(source_text, source)
        values = {name: found[name][1] for name in REQUIRED_CONSTANTS}
        new_block = build_block(found)

        target_lines = target_text.splitlines()
        begin_index, end_index = find_markers(target_lines, target)
        current_block = target_lines[begin_index : end_index + 1]
    except GenError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except (OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.check:
        if current_block != new_block:
            diff_lines = list(
                difflib.unified_diff(
                    current_block,
                    new_block,
                    fromfile=f"{target} (current)",
                    tofile=f"{target} (generated from {source})",
                    lineterm="",
                )
            )
            print(f"CHECK FAILED: generated block in {target} differs from {source}")
            print(
                f"Diff summary: current block has {len(current_block)} line(s), "
                f"generated block has {len(new_block)} line(s), "
                f"diff has {len(diff_lines)} line(s)"
            )
            for diff_line in diff_lines:
                print(diff_line)
            print_summary(values)
            return 1
        print(f"OK: generated block in {target} matches {source}")
        print_summary(values)
        return 0

    if current_block == new_block:
        print(f"OK: {target} already up to date (source: {source})")
        print_summary(values)
        return 0

    new_lines = target_lines[:begin_index] + new_block + target_lines[end_index + 1 :]
    new_text = "\n".join(new_lines)
    if target_text.endswith("\n"):
        new_text += "\n"

    try:
        target.write_text(new_text, encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"error: cannot write {target}: {exc}", file=sys.stderr)
        return 2

    print(f"Updated {target} from {source}")
    print_summary(values)
    return 0


if __name__ == "__main__":
    sys.exit(main())
