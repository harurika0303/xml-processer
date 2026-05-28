#!/usr/bin/env python3
"""
diff_report.py  —  同名ファイルを2フォルダ間で比較し、差分をMarkdownレポートに出力

Usage:
    python3 diff_report.py <dir1> <dir2> [-o output.md] [--ext xml json] [--pattern "*.xml"]
"""

import argparse
import difflib
from datetime import date
from pathlib import Path

# =======================================================================
# ★ 設定ブロック — ここを編集して動作をカスタマイズできます
# =======================================================================

# 比較対象の拡張子リスト（空リストにすると全ファイルが対象）
# 例: DEFAULT_EXTENSIONS = ["xml", "json", "txt"]
DEFAULT_EXTENSIONS: list[str] = ["xml"]

# globパターンで直接指定したい場合はここに書く（DEFAULT_EXTENSIONSより優先されない）
# 通常は空文字列のままでよい
# 例: DEFAULT_PATTERN = "config_*.xml"
DEFAULT_PATTERN: str = ""

# =======================================================================


# -----------------------------------------------------------------------
# Diff utilities
# -----------------------------------------------------------------------

def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)


def _count_changed_lines(diff: list[str]) -> int:
    """unified diff の追加/削除行数を返す（ヘッダ行を除く）"""
    return sum(
        1 for line in diff
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    )


def diff_files(path_a: Path, path_b: Path) -> list[str]:
    """unified diff を返す（差分なしなら空リスト）"""
    lines_a = _read_lines(path_a)
    lines_b = _read_lines(path_b)
    return list(difflib.unified_diff(
        lines_a, lines_b,
        fromfile=f"Dir1: {path_a.name}",
        tofile=f"  Dir2: {path_b.name}",
        lineterm="",
    ))


# -----------------------------------------------------------------------
# Report generation
# -----------------------------------------------------------------------

def _collect_files(directory: Path, patterns: list[str]) -> dict[str, Path]:
    """パターンリストにマッチするファイル（ディレクトリを除く）を収集する"""
    result: dict[str, Path] = {}
    for pat in patterns:
        for f in sorted(directory.glob(pat)):
            if f.is_file():
                result[f.name] = f
    return result


def generate_report(dir_a: Path, dir_b: Path, patterns: list[str]) -> str:
    files_a = _collect_files(dir_a, patterns)
    files_b = _collect_files(dir_b, patterns)

    common  = sorted(set(files_a) & set(files_b))
    only_a  = sorted(set(files_a) - set(files_b))
    only_b  = sorted(set(files_b) - set(files_a))

    # ---- 差分を事前計算 ----
    diffs: dict[str, list[str]] = {}
    for name in common:
        diffs[name] = diff_files(files_a[name], files_b[name])

    # ---- ヘッダ ----
    out: list[str] = []
    out.append(f"# Diff Report: `{dir_a.name}` vs `{dir_b.name}`\n")
    out.append(f"生成日: {date.today()}\n")
    out.append(f"| | パス |")
    out.append(f"|---|---|")
    out.append(f"| Dir1 | `{dir_a.resolve()}` |")
    out.append(f"| Dir2 | `{dir_b.resolve()}` |\n")

    # ---- サマリ表 ----
    out.append("## サマリ\n")
    out.append("| # | ファイル名 | 差分行数 | 状態 |")
    out.append("|---|---|---|---|")

    idx = 0
    summary_rows: list[tuple[int, str, str, str]] = []  # (idx, name, diff_lines_str, status)

    for name in common:
        idx += 1
        changed = _count_changed_lines(diffs[name])
        if changed == 0:
            summary_rows.append((idx, name, "0", "✅ 差分なし"))
        else:
            summary_rows.append((idx, name, str(changed), f"⚠️ {changed} 行"))

    for name in only_a:
        idx += 1
        summary_rows.append((idx, name, "-", "📁 Dir1 のみ"))
    for name in only_b:
        idx += 1
        summary_rows.append((idx, name, "-", "📁 Dir2 のみ"))

    for row_idx, name, diff_str, status in summary_rows:
        out.append(f"| {row_idx} | `{name}` | {diff_str} | {status} |")

    out.append("")

    # ---- 各ファイルの詳細差分 ----
    out.append("---\n")
    out.append("## 差分詳細\n")

    row_num = 0
    for name in common:
        row_num += 1
        diff = diffs[name]
        changed = _count_changed_lines(diff)

        out.append(f"### {row_num}. `{name}`\n")
        out.append(f"- **Dir1:** `{files_a[name].resolve()}`")
        out.append(f"- **Dir2:** `{files_b[name].resolve()}`\n")

        if not diff:
            out.append("*差分なし*\n")
        else:
            out.append(f"差分行数: **{changed} 行**\n")
            out.append("```diff")
            out.extend(line for line in diff)
            out.append("```\n")

    if only_a:
        row_num += 1
        out.append(f"### {row_num}. Dir1 のみに存在するファイル\n")
        for name in only_a:
            out.append(f"- `{dir_a.resolve() / name}`")
        out.append("")

    if only_b:
        row_num += 1
        out.append(f"### {row_num}. Dir2 のみに存在するファイル\n")
        for name in only_b:
            out.append(f"- `{dir_b.resolve() / name}`")
        out.append("")

    return "\n".join(out) + "\n"


# -----------------------------------------------------------------------
# CLI
# -----------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="同名ファイルを2フォルダ間で比較し、差分をMarkdownレポートに出力"
    )
    parser.add_argument("dir1", help="比較元ディレクトリ")
    parser.add_argument("dir2", help="比較先ディレクトリ")
    parser.add_argument("-o", "--output", help="出力ファイル名（省略時は dir1_vs_dir2_diff.md）")
    parser.add_argument(
        "--ext", nargs="+", metavar="EXT",
        help=f"比較対象の拡張子（複数指定可）例: --ext xml json txt  [デフォルト設定: {DEFAULT_EXTENSIONS or '全ファイル'}]",
    )
    parser.add_argument(
        "--pattern", default="*",
        help="globパターンで直接指定 例: --pattern 'config_*.xml'",
    )
    args = parser.parse_args()

    dir_a = Path(args.dir1)
    dir_b = Path(args.dir2)

    for d in (dir_a, dir_b):
        if not d.is_dir():
            print(f"エラー: {d} はディレクトリではありません")
            raise SystemExit(1)

    out_path = (
        Path(args.output) if args.output
        else Path(f"{dir_a.name}_vs_{dir_b.name}_diff.md")
    )

    # --ext と --pattern を統合してパターンリストを構築（CLIが優先、未指定時はファイル内設定を使用）
    patterns: list[str] = []
    ext_list = args.ext if args.ext else DEFAULT_EXTENSIONS
    if ext_list:
        patterns.extend(f"*.{e.lstrip('.')}" for e in ext_list)
    extra_pattern = args.pattern if args.pattern != "*" else DEFAULT_PATTERN
    if extra_pattern:
        patterns.append(extra_pattern)
    if not patterns:
        patterns.append("*")  # どちらも未設定なら全ファイル

    print(f"比較中: {dir_a}  vs  {dir_b}  (パターン: {', '.join(patterns)})")
    report = generate_report(dir_a, dir_b, patterns)
    out_path.write_text(report, encoding="utf-8")
    print(f"レポートを出力しました: {out_path.resolve()}")


if __name__ == "__main__":
    main()
