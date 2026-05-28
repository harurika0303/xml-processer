#!/usr/bin/env python3
"""
similarity_report.py
2つのディレクトリを指定して、互いに最も類似度の高いファイルを発見し、
類似度をまとめたMarkdownファイルを出力するスクリプト。

XMLファイルは要素をタグ名・type/id属性でソートしたものを別フォルダに出力してから比較する。
元ファイルとソート済みファイルの両方の類似度をレポートに記載する。

Usage:
  python3 similarity_report.py <dir1> <dir2> [-o output.md] [--sorted-suffix SUFFIX]
"""

import argparse
import difflib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime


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


def read_file(filepath: Path) -> str:
    try:
        with open(filepath, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"Warning: {filepath} を読み込めません: {e}", file=sys.stderr)
        return ""


def calc_similarity(text_a: str, text_b: str) -> float:
    """difflib.SequenceMatcher による文字レベルの類似度 (0.0〜1.0)"""
    return difflib.SequenceMatcher(None, text_a, text_b).ratio()


def get_files(directory: Path) -> list[Path]:
    return sorted(f for f in directory.iterdir() if f.is_file())


# ---------------------------------------------------------------------------
# XML 前処理（タグ・属性の除去）
# ---------------------------------------------------------------------------

def strip_element(
    elem: ET.Element,
    strip_tags: set[str],
    strip_attrs: set[str],
) -> None:
    """指定タグの子要素を削除し、指定属性を全要素から除去する（再帰的）"""
    if strip_tags:
        to_remove = [c for c in elem if c.tag in strip_tags]
        for child in to_remove:
            elem.remove(child)
    for attr in strip_attrs:
        elem.attrib.pop(attr, None)
    for child in elem:
        strip_element(child, strip_tags, strip_attrs)


# ---------------------------------------------------------------------------
# XML ソート
# ---------------------------------------------------------------------------

def _sort_key(elem: ET.Element, key_map: dict) -> tuple:
    """key_map に基づいて要素のソートキーを返す。
    key_map にそのタグが無ければタグ名・type属性・テキストで代替する。"""
    tag = elem.tag
    if tag in key_map:
        parts: list[str] = []
        for field in key_map[tag]:
            if field.startswith("@"):
                parts.append(elem.get(field[1:], ""))
            else:
                child = elem.find(field)
                parts.append((child.text or "").strip() if child is not None else "")
        return (tag,) + tuple(parts)
    # フォールバック: タグ + type属性 + テキスト
    return (tag, elem.get("type", ""), (elem.text or "").strip())


def sort_element(elem: ET.Element, key_map: dict) -> None:
    """子要素を key_map で定義されたフィールドでソートし、再帰的に適用する"""
    for child in elem:
        sort_element(child, key_map)
    elem[:] = sorted(elem, key=lambda e: _sort_key(e, key_map))


def discover_key_map(roots_a: list, roots_b: list) -> dict:
    """全ルート要素を走査し、同一タグの兄弟グループの中で
    「各グループ内でユニークかつ非空」かつ「両ファイル間で値の多重集合が一致」する
    子要素名・属性名をソートキーとして自動検出する。
    戻り値: {tag: [field, ...]}  (子タグ名 or "@属性名")
    """
    from collections import defaultdict

    def get_groups(roots: list) -> dict:
        groups: dict = defaultdict(list)

        def collect(parent: ET.Element) -> None:
            child_by_tag: dict = defaultdict(list)
            for child in parent:
                child_by_tag[child.tag].append(child)
                collect(child)
            for tag, siblings in child_by_tag.items():
                if len(siblings) > 1:
                    groups[tag].append(siblings)

        for root in roots:
            collect(root)
        return groups

    groups_a = get_groups(roots_a)
    groups_b = get_groups(roots_b)
    all_tags = set(groups_a) | set(groups_b)

    def field_values(groups: list, field: str) -> list:
        """groups 内の全要素から field の値をグループ別に返す"""
        result = []
        for group in groups:
            vals = []
            for elem in group:
                if field.startswith("@"):
                    v = elem.get(field[1:], "")
                else:
                    c = elem.find(field)
                    v = (c.text or "").strip() if c is not None else ""
                vals.append(v)
            result.append(vals)
        return result

    key_map: dict = {}
    for tag in all_tags:
        ga = groups_a.get(tag, [])
        gb = groups_b.get(tag, [])
        # 候補フィールドを収集
        candidate_fields: set = set()
        for group in ga + gb:
            for elem in group:
                candidate_fields.update(f"@{a}" for a in elem.attrib)
                candidate_fields.update(c.tag for c in elem)

        good_fields: list = []
        for field in sorted(candidate_fields):
            va = field_values(ga, field)
            vb = field_values(gb, field)
            # 条件1: 全グループ内で非空かつユニーク
            ok = True
            for grp_vals in va + vb:
                if not all(grp_vals) or len(set(grp_vals)) < len(grp_vals):
                    ok = False
                    break
            if not ok:
                continue
            # 条件2: 両ファイルそれぞれの値の多重集合が一致（値がかざるフィールドを除外）
            if ga and gb:
                flat_a = sorted(v for grp in va for v in grp)
                flat_b = sorted(v for grp in vb for v in grp)
                if flat_a != flat_b:
                    continue
            good_fields.append(field)

        if good_fields:
            key_map[tag] = good_fields
    return key_map


def to_sorted_xml_string(
    filepath: Path,
    strip_tags: set[str],
    strip_attrs: set[str],
    key_map: dict | None = None,
) -> str:
    """XMLをパース → 前処理（タグ/属性除去）→ ソート → 文字列化。
    パース失敗時は元テキストをそのまま返す"""
    try:
        tree = ET.parse(filepath)
        root = tree.getroot()
        strip_element(root, strip_tags, strip_attrs)
        sort_element(root, key_map or {})
        ET.indent(root, space="  ")
        body = ET.tostring(root, encoding="unicode")
        return '<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n"
    except ET.ParseError as e:
        print(
            f"Warning: {filepath.name} のXMLパースに失敗 ({e})。元テキストで比較します。",
            file=sys.stderr,
        )
        return read_file(filepath)


def write_sorted_dir(
    files: list[Path],
    sorted_dir: Path,
    strip_tags: set[str],
    strip_attrs: set[str],
    key_map: dict | None = None,
) -> list[Path]:
    """前処理・ソート済みXMLを sorted_dir に書き出し、書き出したファイルのパスリストを返す"""
    sorted_dir.mkdir(parents=True, exist_ok=True)
    out_paths: list[Path] = []
    for f in files:
        content = to_sorted_xml_string(f, strip_tags, strip_attrs, key_map)
        out_path = sorted_dir / f.name
        out_path.write_text(content, encoding="utf-8")
        out_paths.append(out_path)
    return out_paths


# ---------------------------------------------------------------------------
# 類似度計算
# ---------------------------------------------------------------------------

def build_matrix(
    files_a: list[Path],
    files_b: list[Path],
    contents_a: list[str],
    contents_b: list[str],
    label: str = "",
) -> list[list[float]]:
    total = len(files_a) * len(files_b)
    done = 0
    matrix: list[list[float]] = []
    for ca in contents_a:
        row: list[float] = []
        for cb in contents_b:
            row.append(calc_similarity(ca, cb))
            done += 1
            print(f"\r  {label}[{done}/{total}] 計算中...", end="", flush=True)
        matrix.append(row)
    print()
    return matrix


def best_pairs(
    files_a: list[Path],
    files_b: list[Path],
    matrix: list[list[float]],
) -> list[dict]:
    results = []
    for i, fa in enumerate(files_a):
        best_j = max(range(len(files_b)), key=lambda j: matrix[i][j])
        results.append(
            {
                "file_a": fa.name,
                "file_b": files_b[best_j].name,
                "similarity": matrix[i][best_j],
            }
        )
    return results


def best_pairs_with_unmatched(
    files_a: list[Path],
    files_b: list[Path],
    matrix: list[list[float]],
    threshold: float = 0.3,
) -> tuple[list[dict], list[str], list[str]]:
    """双方向ベストマッチでペアを決定し、対応のないファイルを検出する。
    戻り値: (pairs, unmatched_a, unmatched_b)
      pairs        : [{file_a, file_b, similarity}]
      unmatched_a  : マッチしなかった dir1 のファイル名リスト
      unmatched_b  : マッチしなかった dir2 のファイル名リスト
    """
    if not files_a or not files_b:
        return [], [f.name for f in files_a], [f.name for f in files_b]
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
        # 双方向ベストマッチ かつ 閾値以上のみペアと見なす
        if best_a_for_b[j] == i and sim >= threshold:
            pairs.append({"file_a": files_a[i].name, "file_b": files_b[j].name, "similarity": sim})
            matched_a.add(i)
            matched_b.add(j)
    unmatched_a = [files_a[i].name for i in range(len(files_a)) if i not in matched_a]
    unmatched_b = [files_b[j].name for j in range(len(files_b)) if j not in matched_b]
    return pairs, unmatched_a, unmatched_b


def generate_markdown(
    dir_a: Path,
    dir_b: Path,
    sorted_dir_a: Path,
    sorted_dir_b: Path,
    files_a: list[Path],
    files_b: list[Path],
    orig_matrix: list[list[float]],
    sorted_matrix: list[list[float]],
    output_path: Path,
    strip_tags: set[str],
    strip_attrs: set[str],
) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sorted_pairs, unmatched_a, unmatched_b = best_pairs_with_unmatched(files_a, files_b, sorted_matrix)
    orig_pairs = best_pairs(files_a, files_b, orig_matrix)
    orig_lookup = {p["file_a"]: p["similarity"] for p in orig_pairs}

    lines: list[str] = []
    lines += [
        "# ファイル類似度レポート",
        "",
        f"生成日時: {now}",
        "",
        "## 対象ディレクトリ",
        "",
        "| 種別 | パス |",
        "|---|---|",
        f"| Dir1 (元) | `{dir_a.resolve()}` |",
        f"| Dir2 (元) | `{dir_b.resolve()}` |",
        f"| Dir1 (ソート済) | `{sorted_dir_a.resolve()}` |",
        f"| Dir2 (ソート済) | `{sorted_dir_b.resolve()}` |",
        "",
    ]

    # --- 最高類似度ペア（ソート済み） ---
    lines += [
        "## 最高類似度ペア（ソート済み）",
        "",
        "XML 要素をタグ名・type・id・name 属性でソートした後の類似度です。",
        "括弧内は元ファイルとの差分（ソート後 − 元）を示します。",
        "",
        "| # | Dir1 ファイル | Dir2 ファイル（最高類似） | 類似度（ソート後） | 類似度（元） |",
        "|---|---|---|---|---|",
    ]
    rank = 0
    for p in sorted(sorted_pairs, key=lambda x: x["similarity"], reverse=True):
        rank += 1
        sorted_pct = f"{p['similarity'] * 100:.1f}%"
        orig_sim = orig_lookup.get(p["file_a"], 0.0)
        orig_pct = f"{orig_sim * 100:.1f}%"
        diff = p["similarity"] - orig_sim
        sign = "+" if diff >= 0 else ""
        lines.append(
            f"| {rank} | `{p['file_a']}` | `{p['file_b']}` "
            f"| {sorted_pct} | {orig_pct} ({sign}{diff * 100:.1f}%) |"
        )
    for name in sorted(unmatched_a):
        rank += 1
        lines.append(f"| {rank} | `{name}` | *(対応なし)* | - | - |")
    for name in sorted(unmatched_b):
        rank += 1
        lines.append(f"| {rank} | *(対応なし)* | `{name}` | - | - |")
    lines.append("")

    # --- ソート済みマトリクス ---
    lines += [
        "## 類似度マトリクス（ソート済み）",
        "",
        "各セルは XML 要素ソート後の類似度です。**太字**は各行の最高値を示します。",
        "",
    ]
    lines += _matrix_rows(files_a, files_b, sorted_matrix)
    lines.append("")

    # --- 元のマトリクス ---
    lines += [
        "## 類似度マトリクス（元ファイル）",
        "",
        "ソート前の元ファイルによる類似度です。**太字**は各行の最高値を示します。",
        "",
    ]
    lines += _matrix_rows(files_a, files_b, orig_matrix)
    stripped_tags_str = ", ".join(f"`{t}`" for t in sorted(strip_tags)) if strip_tags else "なし"
    stripped_attrs_str = ", ".join(f"`{a}`" for a in sorted(strip_attrs)) if strip_attrs else "なし"
    lines += [
        "",
        "---",
        "",
        "> **前処理（ソート前に除去）**",
        f">   - 除去タグ: {stripped_tags_str}",
        f">   - 除去属性: {stripped_attrs_str}",
        ">",
        "> **ソートキー**: 各要素の直接の子ノードを `(タグ名, type属性, id属性, name属性, テキスト)` "
        "の優先順位でソート（再帰的に適用）",
        ">",
        "> **類似度計算**: Python 標準ライブラリ `difflib.SequenceMatcher`（文字レベルの最長共通部分列ベース）",
    ]

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nレポートを出力しました: {output_path.resolve()}")


def _matrix_rows(
    files_a: list[Path],
    files_b: list[Path],
    matrix: list[list[float]],
) -> list[str]:
    header = "| Dir1 \\ Dir2 |" + "".join(f" `{f.name}` |" for f in files_b)
    separator = "|---|" + "---|" * len(files_b)
    rows = [header, separator]
    for i, fa in enumerate(files_a):
        best_j = max(range(len(files_b)), key=lambda j: matrix[i][j])
        cells = []
        for j in range(len(files_b)):
            pct = f"{matrix[i][j] * 100:.1f}%"
            cells.append(f" **{pct}** |" if j == best_j else f" {pct} |")
        rows.append(f"| `{fa.name}` |" + "".join(cells))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(
        description="2つのディレクトリ間のXMLファイル類似度を計算してMarkdownレポートを生成します"
    )
    parser.add_argument("dir1", help="比較元ディレクトリ")
    parser.add_argument("dir2", help="比較先ディレクトリ")
    parser.add_argument(
        "-o",
        "--output",
        default="similarity_report.md",
        help="出力Markdownファイルパス (デフォルト: similarity_report.md)",
    )
    parser.add_argument(
        "--sorted-suffix",
        default="_sorted",
        help="ソート済みディレクトリ名のサフィックス (デフォルト: _sorted)",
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

    sorted_dir_a = dir_a.parent / (dir_a.name + args.sorted_suffix)
    sorted_dir_b = dir_b.parent / (dir_b.name + args.sorted_suffix)

    print(f"Dir1: {dir_a}  ({len(files_a)} ファイル)")
    print(f"Dir2: {dir_b}  ({len(files_b)} ファイル)")

    # --- XML 要素をソートして別フォルダに出力 ---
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

    print(f"\nXML要素をソート（前処理あり）して出力中...")
    sorted_files_a = write_sorted_dir(files_a, sorted_dir_a, strip_tags, strip_attrs, key_map)
    print(f"  -> {sorted_dir_a}  ({len(sorted_files_a)} ファイル)")
    sorted_files_b = write_sorted_dir(files_b, sorted_dir_b, strip_tags, strip_attrs, key_map)
    print(f"  -> {sorted_dir_b}  ({len(sorted_files_b)} ファイル)")

    # --- 元ファイルの類似度 ---
    print("\n元ファイルの類似度を計算中...")
    orig_contents_a = [read_file(f) for f in files_a]
    orig_contents_b = [read_file(f) for f in files_b]
    orig_matrix = build_matrix(files_a, files_b, orig_contents_a, orig_contents_b, label="元 ")

    # --- ソート済みファイルの類似度 ---
    print("ソート済みファイルの類似度を計算中...")
    sorted_contents_a = [read_file(f) for f in sorted_files_a]
    sorted_contents_b = [read_file(f) for f in sorted_files_b]
    sorted_matrix = build_matrix(files_a, files_b, sorted_contents_a, sorted_contents_b, label="ソート ")

    generate_markdown(
        dir_a, dir_b,
        sorted_dir_a, sorted_dir_b,
        files_a, files_b,
        orig_matrix, sorted_matrix,
        Path(args.output),
        strip_tags,
        strip_attrs,
    )

    # --- コンソールサマリ ---
    sorted_pairs, unmatched_a, unmatched_b = best_pairs_with_unmatched(files_a, files_b, sorted_matrix)
    orig_lookup = {p["file_a"]: p["similarity"] for p in best_pairs(files_a, files_b, orig_matrix)}
    w = 38
    print(f"\n--- 最高類似度ペア ---")
    print(f"  {'Dir1':<{w}}  {'Dir2':<{w}}  {'ソート後':>8}  {'元':>8}  {'差分':>8}")
    print("  " + "-" * (w * 2 + 34))
    for p in sorted(sorted_pairs, key=lambda x: x["similarity"], reverse=True):
        orig_sim = orig_lookup.get(p["file_a"], 0.0)
        diff = p["similarity"] - orig_sim
        sign = "+" if diff >= 0 else ""
        print(
            f"  {p['file_a']:<{w}}  {p['file_b']:<{w}}"
            f"  {p['similarity']*100:>7.1f}%  {orig_sim*100:>7.1f}%  {sign}{diff*100:>6.1f}%"
        )
    for name in sorted(unmatched_a):
        print(f"  {name:<{w}}  {'(対応なし)':<{w}}")
    for name in sorted(unmatched_b):
        print(f"  {'(対応なし)':<{w}}  {name:<{w}}")


if __name__ == "__main__":
    main()
