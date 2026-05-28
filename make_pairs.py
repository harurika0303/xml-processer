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
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from xml_utils import (
    calc_similarity,
    discover_key_map,
    get_files,
    process_xml,
    read_file,
    sort_element,
    strip_element,
)


# ===========================================================================
# 設定ブロック — ここを編集して動作をカスタマイズできます
# ===========================================================================

# 比較対象の拡張子リスト（空リストにすると全ファイルが対象）
# 例: DEFAULT_EXTENSIONS = ["xml", "json"]
DEFAULT_EXTENSIONS: list[str] = ["xml"]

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
# make_pairs.py 固有の関数
# ---------------------------------------------------------------------------


def find_best_pairs(
    files_a: list[Path],
    files_b: list[Path],
    contents_a: list[str],
    contents_b: list[str],
    min_similarity: float,
) -> tuple[list[dict], list[Path], list[Path]]:
    """双方向ベストマッチでペアを決定する。
    両方向で互いに最高類似度を指し合い、かつ min_similarity 以上のものだけをペアとする。
    戻り値: (pairs, unmatched_a, unmatched_b)
    """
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

    best_b_for_a = [
        max(range(len(files_b)), key=lambda j: matrix[i][j])
        for i in range(len(files_a))
    ]
    best_a_for_b = [
        max(range(len(files_a)), key=lambda i: matrix[i][j])
        for j in range(len(files_b))
    ]

    matched_a: set[int] = set()
    matched_b: set[int] = set()
    pairs: list[dict] = []
    for i in range(len(files_a)):
        j = best_b_for_a[i]
        sim = matrix[i][j]
        if best_a_for_b[j] == i and sim >= min_similarity:
            pairs.append(
                {
                    "file_a": files_a[i],
                    "file_b": files_b[j],
                    "content_a": contents_a[i],
                    "content_b": contents_b[j],
                    "similarity": sim,
                }
            )
            matched_a.add(i)
            matched_b.add(j)

    unmatched_a = [files_a[i] for i in range(len(files_a)) if i not in matched_a]
    unmatched_b = [files_b[j] for j in range(len(files_b)) if j not in matched_b]
    return pairs, unmatched_a, unmatched_b


# ---------------------------------------------------------------------------
# 出力フォルダ作成
# ---------------------------------------------------------------------------

def write_paired_dirs(
    pairs: list[dict],
    out_a: Path,
    out_b: Path,
) -> None:
    """ペアリング結果を2フォルダに書き出す。
    ファイル名は類似度降順で 01.xml, 02.xml ... とリネームする。
    out_a: dir1 側、out_b: dir2 側（同じ番号ファイル名）"""
    out_a.mkdir(parents=True, exist_ok=True)
    out_b.mkdir(parents=True, exist_ok=True)

    sorted_pairs = sorted(pairs, key=lambda p: p["similarity"], reverse=True)
    ext = ".xml"
    for idx, p in enumerate(sorted_pairs, start=1):
        name = f"{idx:02d}{ext}"
        (out_a / name).write_text(p["content_a"], encoding="utf-8")
        (out_b / name).write_text(p["content_b"], encoding="utf-8")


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

    files_a = get_files(dir_a, DEFAULT_EXTENSIONS)
    files_b = get_files(dir_b, DEFAULT_EXTENSIONS)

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

    # 全ファイルをパース・除去してソートキーを自動検出
    print("\nXML構造を解析してソートキーを自動検出中...")
    roots_a: list = []
    for f in files_a:
        try:
            root = ET.parse(f).getroot()
            strip_element(root, strip_tags, strip_attrs)
            roots_a.append(root)
        except ET.ParseError:
            pass
    roots_b: list = []
    for f in files_b:
        try:
            root = ET.parse(f).getroot()
            strip_element(root, strip_tags, strip_attrs)
            roots_b.append(root)
        except ET.ParseError:
            pass
    key_map = discover_key_map(roots_a, roots_b)
    if key_map:
        for tag, fields in sorted(key_map.items()):
            print(f"  <{tag}>: {', '.join(fields)}")
    else:
        print("  (識別子フィールド未検出。タグ名・type属性でソートします)")

    # 前処理 + ソート
    print("\nXML前処理・ソート中...")
    contents_a = [process_xml(f, strip_tags, strip_attrs, key_map) for f in files_a]
    contents_b = [process_xml(f, strip_tags, strip_attrs, key_map) for f in files_b]

    # ペアリング
    pairs, unmatched_a, unmatched_b = find_best_pairs(
        files_a, files_b, contents_a, contents_b, args.min_similarity
    )

    # 出力
    write_paired_dirs(pairs, out_a, out_b)

    # サマリ表示
    sorted_pairs = sorted(pairs, key=lambda p: p["similarity"], reverse=True)
    w = 38
    print(f"\n--- ペアリング結果 ---")
    print(f"  {'#':<4} {'Dir1':<{w}}  {'Dir2':<{w}}  {'類似度':>8}")
    print("  " + "-" * (w * 2 + 18))
    for idx, p in enumerate(sorted_pairs, start=1):
        print(
            f"  {idx:02d}   {p['file_a'].name:<{w}}  {p['file_b'].name:<{w}}"
            f"  {p['similarity'] * 100:>7.1f}%"
        )
    for f in sorted(unmatched_a, key=lambda x: x.name):
        print(f"  {'--':<4} {f.name:<{w}}  {'(対応なし — 除外)':<{w}}")
    for f in sorted(unmatched_b, key=lambda x: x.name):
        print(f"  {'--':<4} {'(対応なし — 除外)':<{w}}  {f.name:<{w}}")

    print(f"\n出力フォルダ:")
    print(f"  {out_a.resolve()}  ({len(pairs)} ファイル)")
    print(f"  {out_b.resolve()}  ({len(pairs)} ファイル)")
    print(
        "\n※ 両フォルダはファイル名が揃っているため、diff ツールでフォルダ比較が可能です。"
    )


if __name__ == "__main__":
    main()
