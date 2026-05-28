#!/usr/bin/env python3
"""
xml_utils.py — XML前処理・ソート・類似度計算の共通ユーティリティ

similarity_report.py と make_pairs.py から共有されるロジックをここに集約しています。
このファイルは直接実行するものではありません。

公開API:
    read_file(filepath)
    get_files(directory, extensions)
    strip_element(elem, strip_tags, strip_attrs)
    sort_element(elem, key_map)
    discover_key_map(roots_a, roots_b)
    process_xml(filepath, strip_tags, strip_attrs, key_map=None)
    calc_similarity(text_a, text_b)
"""

import difflib
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path


# ---------------------------------------------------------------------------
# ファイル I/O
# ---------------------------------------------------------------------------

def read_file(filepath: Path) -> str:
    """テキストファイルを UTF-8 で読み込む。失敗時は空文字列を返す。"""
    try:
        with open(filepath, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"Warning: {filepath} を読み込めません: {e}", file=sys.stderr)
        return ""


def get_files(directory: Path, extensions: list[str]) -> list[Path]:
    """extensions に一致するファイルのリストをソートして返す。
    extensions が空リストの場合はすべてのファイルを返す。"""
    exts = {f".{e.lstrip('.')}" for e in extensions}
    if not exts:
        return sorted(f for f in directory.iterdir() if f.is_file())
    return sorted(f for f in directory.iterdir() if f.is_file() and f.suffix in exts)


# ---------------------------------------------------------------------------
# XML 前処理（属性・タグの除去）
# ---------------------------------------------------------------------------

def strip_element(
    elem: ET.Element,
    strip_tags: set[str],
    strip_attrs: set[str],
) -> None:
    """指定タグの子要素を削除し、指定属性を全要素から除去する（再帰的）。"""
    if strip_tags:
        for child in [c for c in elem if c.tag in strip_tags]:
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
    key_map にそのタグが無ければタグ名・type属性・テキストで代替する（フォールバック）。"""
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
    return (tag, elem.get("type", ""), (elem.text or "").strip())


def sort_element(elem: ET.Element, key_map: dict) -> None:
    """子要素を key_map で定義されたフィールドでソートし、再帰的に適用する。"""
    for child in elem:
        sort_element(child, key_map)
    elem[:] = sorted(elem, key=lambda e: _sort_key(e, key_map))


# ---------------------------------------------------------------------------
# ソートキーの自動検出
# ---------------------------------------------------------------------------

def discover_key_map(roots_a: list, roots_b: list) -> dict:
    """全ルート要素を走査し、安定したソートキーフィールドを自動検出する。

    検出条件:
        条件1: 同一タグの兄弟グループ内でユニークかつ非空のフィールド
        条件2: 両ファイル間で値のマルチセットが一致するフィールド（変動値を除外）

    戻り値:
        {tag: [field, ...]}  field は子タグ名 または "@属性名"
    """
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

    def field_values(groups: list, field: str) -> list:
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

    groups_a = get_groups(roots_a)
    groups_b = get_groups(roots_b)
    all_tags = set(groups_a) | set(groups_b)

    key_map: dict = {}
    for tag in all_tags:
        ga = groups_a.get(tag, [])
        gb = groups_b.get(tag, [])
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
            # 条件2: 両ファイル間で値のマルチセットが一致（変動するフィールドを除外）
            if ga and gb:
                flat_a = sorted(v for grp in va for v in grp)
                flat_b = sorted(v for grp in vb for v in grp)
                if flat_a != flat_b:
                    continue
            good_fields.append(field)

        if good_fields:
            key_map[tag] = good_fields
    return key_map


# ---------------------------------------------------------------------------
# XML 前処理パイプライン
# ---------------------------------------------------------------------------

def process_xml(
    filepath: Path,
    strip_tags: set[str],
    strip_attrs: set[str],
    key_map: dict | None = None,
) -> str:
    """XMLをパース → strip_element → sort_element → 文字列化。
    パース失敗時は元テキストをそのまま返す。"""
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


# ---------------------------------------------------------------------------
# 類似度計算
# ---------------------------------------------------------------------------

def calc_similarity(text_a: str, text_b: str) -> float:
    """difflib.SequenceMatcher による文字レベルの類似度 (0.0〜1.0)。"""
    return difflib.SequenceMatcher(None, text_a, text_b).ratio()
