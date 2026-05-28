#!/usr/bin/env python3
"""
make_pairs.py
2つのディレクトリのファイルをソート・前処理した上でペアリングし、
ペアのファイルが同じ名前になる2つの出力フォルダを作成するスクリプト。

作成される出力フォルダ:
  {output}_A/  ... dir1 の各ファイルをソート・前処理したもの（元のファイル名）
  {output}_B/  ... dir2 の各ファイルをソート・前処理したもの（ペア先のdir1ファイル名にリネーム）

Usage:
  python3 make_pairs.py <dir1> <dir2> [-o OUTPUT_PREFIX]
                        [--strip-attrs ATTRS] [--strip-tags TAGS]
                        [--min-similarity MIN]
"""

import argparse
import difflib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


# ===========================================================================
# 除去設定 — ここに追加するだけで反映されます
# ===========================================================================

# ソート・比較の前に全要素から取り除く属性名
DEFAULT_STRIP_ATTRS: set[str] = {
    "id",           # 要素の識別子
    # "status",     # 例: status属性も除去したい場合はコメントを外す
}

# ソート・比較の前に削除する子タグ名（そのタグ要素ごと削除）
DEFAULT_STRIP_TAGS: set[str] = {
    # "tags",       # 例: <tags> ブロックを除去したい場合はコメントを外す
    # "metadata",   # 例: <metadata> ブロックを除去したい場合はコメントを外す
}

# ===========================================================================


# ---------------------------------------------------------------------------
# ファイル読み込み
# ---------------------------------------------------------------------------

def read_file(filepath: Path) -> str:
    try:
        with open(filepath, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"Warning: {filepath} を読み込めません: {e}", file=sys.stderr)
        return ""


def get_files(directory: Path) -> list[Path]:
    return sorted(f for f in directory.iterdir() if f.is_file())


# ---------------------------------------------------------------------------
# XML 前処理 + ソート
# ---------------------------------------------------------------------------

def _strip_element(
    elem: ET.Element,
    strip_tags: set[str],
    strip_attrs: set[str],
) -> None:
    if strip_tags:
        for child in [c for c in elem if c.tag in strip_tags]:
            elem.remove(child)
    for attr in strip_attrs:
        elem.attrib.pop(attr, None)
    for child in elem:
        _strip_element(child, strip_tags, strip_attrs)


def _sort_key(elem: ET.Element) -> tuple:
    return (
        elem.tag,
        elem.get("type", ""),
        elem.get("id", ""),
        elem.get("name", ""),
        (elem.text or "").strip(),
    )


def _sort_element(elem: ET.Element) -> None:
    for child in elem:
        _sort_element(child)
    elem[:] = sorted(elem, key=_sort_key)


def process_xml(
    filepath: Path,
    strip_tags: set[str],
    strip_attrs: set[str],
) -> str:
    """XMLをパース → 前処理（除去） → ソート → 文字列化。
    パース失敗時は元テキストをそのまま返す。"""
    try:
        tree = ET.parse(filepath)
        root = tree.getroot()
        _strip_element(root, strip_tags, strip_attrs)
        _sort_element(root)
        ET.indent(root, space="  ")
        body = ET.tostring(root, encoding="unicode")
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"
    except ET.ParseError as e:
        print(
            f"Warning: {filepath.name} のXMLパースに失敗 ({e})。元テキストで比較します。",
            file=sys.stderr,
        )
        return read_file(filepath)


# ---------------------------------------------------------------------------
# 類似度計算 + ペアリング
# ---------------------------------------------------------------------------

def calc_similarity(text_a: str, text_b: str) -> float:
    return difflib.SequenceMatcher(None, text_a, text_b).ratio()


def find_best_pairs(
    files_a: list[Path],
    files_b: list[Path],
    contents_a: list[str],
    contents_b: list[str],
    min_similarity: float,
) -> list[dict]:
    """dir1 の各ファイルに対して dir2 の中で最も類似度が高いファイルを返す。
    min_similarity を下回るペアは 'below_threshold': True とマークされる。"""
    total = len(files_a) * len(files_b)
    done = 0
    matrix: list[list[float]] = []
    for ca in contents_a:
        row: list[float] = []
        for cb in contents_b:
            row.append(calc_similarity(ca, cb))
            done += 1
            print(f"\r  [{done}/{total}] 類似度計算中...", end="", flush=True)
        matrix.append(row)
    print()

    pairs = []
    for i, fa in enumerate(files_a):
        best_j = max(range(len(files_b)), key=lambda j: matrix[i][j])
        sim = matrix[i][best_j]
        pairs.append(
            {
                "file_a": fa,
                "file_b": files_b[best_j],
                "content_a": contents_a[i],
                "content_b": contents_b[best_j],
                "similarity": sim,
                "below_threshold": sim < min_similarity,
            }
        )
    return pairs


# ---------------------------------------------------------------------------
# 出力フォルダ作成
# ---------------------------------------------------------------------------

def write_paired_dirs(
    pairs: list[dict],
    out_a: Path,
    out_b: Path,
) -> None:
    """ペアリング結果を2フォルダに書き出す。
    out_a: dir1 側（元のファイル名を維持）
    out_b: dir2 側（dir1 側と同じファイル名にリネーム）"""
    out_a.mkdir(parents=True, exist_ok=True)
    out_b.mkdir(parents=True, exist_ok=True)

    for p in pairs:
        canonical_name = p["file_a"].name          # dir1 のファイル名を正規名とする
        (out_a / canonical_name).write_text(p["content_a"], encoding="utf-8")
        (out_b / canonical_name).write_text(p["content_b"], encoding="utf-8")


# ---------------------------------------------------------------------------
# メイン
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "2つのディレクトリの類似ファイルをペアリングし、"
            "ペアが同名になる2つの出力フォルダを作成します"
        )
    )
    parser.add_argument("dir1", help="比較元ディレクトリ")
    parser.add_argument("dir2", help="比較先ディレクトリ")
    parser.add_argument(
        "-o", "--output",
        default="paired",
        help="出力フォルダ名のサフィックス (デフォルト: paired → <dir1>_paired/ <dir2>_paired/)",
    )
    parser.add_argument(
        "--min-similarity",
        type=float,
        default=0.0,
        help="この類似度を下回るペアを警告表示する閾値 0.0〜1.0 (デフォルト: 0.0)",
    )
    parser.add_argument(
        "--strip-attrs",
        default=None,
        help=(
            "ソート前に除去する属性名（カンマ区切り）。"
            "省略時はスクリプト上部の DEFAULT_STRIP_ATTRS を使用。"
            "除去しない場合は空文字を指定"
        ),
    )
    parser.add_argument(
        "--strip-tags",
        default=None,
        help=(
            "ソート前に除去する子タグ名（カンマ区切り）。"
            "省略時はスクリプト上部の DEFAULT_STRIP_TAGS を使用"
        ),
    )
    args = parser.parse_args()

    strip_attrs: set[str] = (
        {a.strip() for a in args.strip_attrs.split(",") if a.strip()}
        if args.strip_attrs is not None
        else DEFAULT_STRIP_ATTRS
    )
    strip_tags: set[str] = (
        {t.strip() for t in args.strip_tags.split(",") if t.strip()}
        if args.strip_tags is not None
        else DEFAULT_STRIP_TAGS
    )

    dir_a = Path(args.dir1)
    dir_b = Path(args.dir2)

    for d in (dir_a, dir_b):
        if not d.is_dir():
            print(f"Error: '{d}' はディレクトリではありません", file=sys.stderr)
            sys.exit(1)

    files_a = get_files(dir_a)
    files_b = get_files(dir_b)

    for label, files, d in (("Dir1", files_a, dir_a), ("Dir2", files_b, dir_b)):
        if not files:
            print(f"Error: '{d}' にファイルがありません", file=sys.stderr)
            sys.exit(1)

    out_a = Path(f"{dir_a.name}_{args.output}")
    out_b = Path(f"{dir_b.name}_{args.output}")

    print(f"Dir1: {dir_a}  ({len(files_a)} ファイル)")
    print(f"Dir2: {dir_b}  ({len(files_b)} ファイル)")
    if strip_attrs or strip_tags:
        print(f"  除去属性: {sorted(strip_attrs) or 'なし'}  除去タグ: {sorted(strip_tags) or 'なし'}")

    # 前処理 + ソート
    print("\nXML前処理・ソート中...")
    contents_a = [process_xml(f, strip_tags, strip_attrs) for f in files_a]
    contents_b = [process_xml(f, strip_tags, strip_attrs) for f in files_b]

    # ペアリング
    pairs = find_best_pairs(files_a, files_b, contents_a, contents_b, args.min_similarity)

    # 出力
    write_paired_dirs(pairs, out_a, out_b)

    # サマリ表示
    w = 38
    print(f"\n--- ペアリング結果 ---")
    print(f"  {'Dir1 (正規名)':<{w}}  {'Dir2 (リネーム元)':<{w}}  {'類似度':>8}")
    print("  " + "-" * (w * 2 + 14))
    for p in sorted(pairs, key=lambda x: x["similarity"], reverse=True):
        warn = " ⚠ 閾値未満" if p["below_threshold"] else ""
        print(
            f"  {p['file_a'].name:<{w}}  {p['file_b'].name:<{w}}"
            f"  {p['similarity'] * 100:>7.1f}%{warn}"
        )

    print(f"\n出力フォルダ:")
    print(f"  {out_a.resolve()}  ({len(pairs)} ファイル)")
    print(f"  {out_b.resolve()}  ({len(pairs)} ファイル)")
    print(
        "\n※ 両フォルダはファイル名が揃っているため、diff ツールでフォルダ比較が可能です。"
    )


if __name__ == "__main__":
    main()
