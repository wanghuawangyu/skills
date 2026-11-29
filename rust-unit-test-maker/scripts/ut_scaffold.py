#!/usr/bin/env python3
"""rust-unit-test-maker scaffold helper.

Computes the mirrored `src/tests/` layout for every Rust source file in a crate,
creates empty test/dock skeletons, injects the `#[cfg(test)] #[path = ...] mod tests;`
anchor, and verifies completeness.

The script only does path arithmetic, skeleton creation and anchor injection.
Test bodies and document contents are written by the agent.

Usage:
    python -I scripts/ut_scaffold.py --crate <crate-dir>             # print plan only
    python -I scripts/ut_scaffold.py --crate <crate-dir> --apply     # create + inject
    python -I scripts/ut_scaffold.py --crate <crate-dir> --check     # verify only
    python -I scripts/ut_scaffold.py --crate <crate-dir> --json      # machine readable
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

ANCHOR_RE = re.compile(r'#\[path\s*=\s*"[^"]*"\]\s*(?:\r?\n\s*)?mod\s+tests\s*;')
INLINE_MOD_RE = re.compile(r'mod\s+tests\s*\{')
# 用例 ID 就是测试函数名：文档 ### 标题 vs 代码 fn 名。
DOC_HEADING_RE = re.compile(r"^###[ \t]+`?([A-Za-z_][A-Za-z0-9_]*)`?[ \t]*$", re.MULTILINE)
TEST_FN_RE = re.compile(r"^\s*fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", re.MULTILINE)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
FENCE_RE = re.compile(r"^```.*?^```", re.DOTALL | re.MULTILINE)


def doc_case_names(doc_text: str) -> set[str]:
    """Case IDs are the test function names used as ### headings.

    Comments and fenced code are stripped so examples inside them are not
    mistaken for real cases.
    """
    text = HTML_COMMENT_RE.sub("", doc_text)
    text = FENCE_RE.sub("", text)
    return set(DOC_HEADING_RE.findall(text))


@dataclass
class Entry:
    source: str
    test: str
    doc: str
    anchor_path: str
    anchor_present: bool = False
    test_exists: bool = False
    doc_exists: bool = False
    inline_tests: bool = False
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return (
            self.anchor_present
            and self.test_exists
            and self.doc_exists
            and not self.inline_tests
            and not self.problems
        )


def find_crate_root(start: Path) -> Path:
    p = start.resolve()
    for cand in [p, *p.parents]:
        if (cand / "Cargo.toml").is_file():
            return cand
    raise SystemExit(f"error: no Cargo.toml found at or above {start}")


def to_posix(p: str) -> str:
    return p.replace(os.sep, "/")


def rel_anchor(test_file: Path, source_file: Path) -> str:
    """`#[path]` is resolved relative to the directory of the declaring file."""
    rel = os.path.relpath(test_file, source_file.parent)
    return to_posix(rel)


def doc_name(stem: str) -> str:
    return f"UT-{stem}.md"


def discover(crate: Path) -> list[Entry]:
    src = crate / "src"
    if not src.is_dir():
        raise SystemExit(f"error: {src} does not exist")
    tests_root = (src / "tests").resolve()

    entries: list[Entry] = []
    for path in sorted(src.rglob("*.rs")):
        rp = path.resolve()
        if rp == tests_root or tests_root in rp.parents:
            continue

        rel = rp.relative_to(src.resolve())
        test_file = tests_root / rel
        doc_file = test_file.parent / doc_name(rel.stem)

        text = path.read_text(encoding="utf-8", errors="replace")
        entries.append(
            Entry(
                source=to_posix(str(rp)),
                test=to_posix(str(test_file)),
                doc=to_posix(str(doc_file)),
                anchor_path=rel_anchor(test_file, rp),
                anchor_present=bool(ANCHOR_RE.search(text)),
                test_exists=test_file.is_file(),
                doc_exists=doc_file.is_file(),
                inline_tests=bool(INLINE_MOD_RE.search(text)),
            )
        )
    return entries


def inspect(entries: list[Entry], crate: Path) -> None:
    src_tests = crate / "src" / "tests"
    if (src_tests / "mod.rs").is_file():
        print("note: src/tests/mod.rs exists. Anchors always carry an explicit #[path], "
              "so it is not compiled unless referenced; keep it only if it is a real module.",
              file=sys.stderr)

    for e in entries:
        if e.inline_tests:
            e.problems.append("has inline `mod tests {` block; migrate and delete it")
        if e.anchor_present and not e.test_exists:
            e.problems.append("anchor points at a missing test file")

    known_tests = {Path(e.test).resolve() for e in entries}
    if src_tests.is_dir():
        for p in src_tests.rglob("*.rs"):
            if p.resolve() not in known_tests:
                print(f"warning: orphan test file with no source counterpart: {to_posix(str(p))}",
                      file=sys.stderr)


def module_info(source: Path, src_root: Path) -> tuple[str, str, str]:
    """Return (module path, cargo target flag, test name filter)."""
    rel = source.relative_to(src_root)
    parts = list(rel.with_suffix("").parts)
    name = parts[-1]

    if name in ("lib", "main"):
        parts = []
    elif name == "mod":
        parts = parts[:-1]
    elif parts[:1] == ["bin"] and len(parts) == 2:
        # src/bin/<name>.rs is its own binary crate, so tests live at its root
        return "crate", f"--bin {parts[1]}", "tests"
    module = "::".join(parts)

    if module:
        return "crate::" + module, "--lib", f"{module}::tests"
    return "crate", "--lib", "tests"


TEST_HEADER = """//! {source_rel} 的单元测试。文档：{doc_rel}

// TODO: 写用例时先加 `use super::*;`，再按 `ut_001_<行为>` 命名补充 #[test] 函数；
// 文档 §5 的每个 ### 标题就用同一个函数名。
"""

DOC_TEMPLATE = """# UT-{stem}：{stem} 模块单元测试

## 1. 基本信息

| 项 | 值 |
|---|---|
| 源文件 | `{source_rel}` |
| 模块路径 | `{module_path}` |
| 测试文件 | `{test_rel}` |
| 锚点 | `#[cfg(test)] #[path = "{anchor}"] mod tests;` |
| 用例数 | 0 |
| 覆盖公开项 | TODO |
| 未覆盖项 | TODO |

## 2. 被测范围

TODO

## 3. 依赖与环境

- 测试依赖：`std`
- 外部资源：无
- 前置条件：无

## 4. 接口清单

| 编号 | 被测项 | 签名 | 可见性 | 对应用例 |
|---|---|---|---|---|
| I-1 | TODO | TODO | TODO | TODO |

## 5. 用例明细

<!-- 章节标题 = 测试函数名，例如：
### ut_001_xxx

- 测试目标：验证什么 + 类别（正常路径/边界/异常/状态不变量）
- 前置：无
- 步骤：
    1. 动作（含具体输入）
        - 期望：具体值或错误变体
--> 

## 6. 覆盖矩阵

| 被测项 | 关注点 | 用例 | 状态 |
|---|---|---|---|
| TODO | TODO | TODO | TODO |

## 7. 未覆盖项与风险

TODO

## 8. 运行方式

```bash
cargo test {cargo_target} {test_filter}
```
"""

ANCHOR_TEMPLATE = """
#[cfg(test)]
#[path = "{anchor}"]
mod tests;
"""


def apply(entries: list[Entry], crate: Path) -> None:
    src_root = crate / "src"
    for e in entries:
        source = Path(e.source)
        test_file = Path(e.test)
        doc_file = Path(e.doc)

        if not test_file.exists():
            test_file.parent.mkdir(parents=True, exist_ok=True)
            test_file.write_text(
                TEST_HEADER.format(
                    source_rel=to_posix(str(source.relative_to(crate))),
                    doc_rel=to_posix(str(doc_file.relative_to(crate))),
                    stem=source.stem,
                ),
                encoding="utf-8",
            )
            print(f"created  {to_posix(str(test_file.relative_to(crate)))}")

        if not doc_file.exists():
            doc_file.parent.mkdir(parents=True, exist_ok=True)
            module, target, filt = module_info(source, src_root)
            doc_file.write_text(
                DOC_TEMPLATE.format(
                    stem=source.stem,
                    source_rel=to_posix(str(source.relative_to(crate))),
                    test_rel=to_posix(str(test_file.relative_to(crate))),
                    anchor=e.anchor_path,
                    module_path=module,
                    cargo_target=target,
                    test_filter=filt,
                ),
                encoding="utf-8",
            )
            print(f"created  {to_posix(str(doc_file.relative_to(crate)))}")

        if not e.anchor_present:
            if e.inline_tests:
                print(f"skipped  anchor for {to_posix(str(source.relative_to(crate)))}: "
                      f"inline `mod tests` block present, merge manually")
                continue
            if e.problems:
                print(f"skipped  anchor for {to_posix(str(source.relative_to(crate)))}: "
                      f"{'; '.join(e.problems)}")
                continue
            text = source.read_text(encoding="utf-8")
            if not text.endswith("\n"):
                text += "\n"
            text += ANCHOR_TEMPLATE.format(anchor=e.anchor_path)
            source.write_text(text, encoding="utf-8")
            print(f"anchored {to_posix(str(source.relative_to(crate)))} -> {e.anchor_path}")


def check(entries: list[Entry]) -> int:
    bad = 0
    for e in entries:
        missing = []
        if not e.test_exists:
            missing.append("test file")
        if not e.doc_exists:
            missing.append("doc")
        if not e.anchor_present:
            missing.append("anchor")
        if missing:
            bad += 1
            print(f"MISSING  {e.source}: {', '.join(missing)}")
        if e.doc_exists and e.test_exists:
            doc_fns = doc_case_names(Path(e.doc).read_text(encoding="utf-8"))
            test_fns = {n for n in TEST_FN_RE.findall(Path(e.test).read_text(encoding="utf-8"))
                        if n.startswith("ut_")}
            only_doc = sorted(doc_fns - test_fns)
            only_test = sorted(test_fns - doc_fns)
            if only_doc:
                bad += 1
                print(f"DRIFT    {e.doc}: 文档有而代码无 {only_doc}")
            if only_test:
                bad += 1
                print(f"DRIFT    {e.test}: 代码有而文档无 {only_test}")
        for p in e.problems:
            print(f"PROBLEM  {e.source}: {p}")
    total = len(entries)
    print(f"\n{total - bad}/{total} source files fully wired")
    return 0 if bad == 0 else 1


def print_plan(entries: list[Entry], crate: Path) -> None:
    w = max((len(to_posix(str(Path(e.source).relative_to(crate)))) for e in entries), default=10)
    print(f"{'source'.ljust(w)}  {'anchor'.ljust(34)}  test  doc  anchor?")
    for e in entries:
        rel_src = to_posix(str(Path(e.source).relative_to(crate)))
        flags = "".join([
            "T" if e.test_exists else "-",
            "D" if e.doc_exists else "-",
            "A" if e.anchor_present else "-",
        ])
        print(f"{rel_src.ljust(w)}  {e.anchor_path.ljust(34)}  {flags}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--crate", required=True, help="crate directory containing Cargo.toml")
    ap.add_argument("--apply", action="store_true", help="create skeletons and inject anchors")
    ap.add_argument("--check", action="store_true", help="verify wiring and doc/code id drift")
    ap.add_argument("--json", action="store_true", help="print machine readable plan")
    args = ap.parse_args(argv)

    crate = find_crate_root(Path(args.crate))
    entries = discover(crate)
    inspect(entries, crate)

    if args.json:
        print(json.dumps([asdict(e) for e in entries], ensure_ascii=False, indent=2))
    else:
        print_plan(entries, crate)

    if args.apply:
        print()
        apply(entries, crate)
        entries = discover(crate)
        inspect(entries, crate)
        print()
        print_plan(entries, crate)

    if args.check:
        print()
        return check(entries)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))