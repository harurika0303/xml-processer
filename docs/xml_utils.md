# 仕様書: xml_utils.py

## 概要

`similarity_report.py` と `make_pairs.py` の両スクリプトから共有される XML 前処理・ソート・類似度計算ロジックを集約したユーティリティモジュール。

このファイルは直接実行するものではありません。

---

## 動作環境

- Python 3.9 以上
- 標準ライブラリのみ（`difflib`, `xml.etree.ElementTree`, `collections`, `pathlib`）

---

## 公開 API 一覧

| 関数 | 戻り値 | 説明 |
|---|---|---|
| `read_file(filepath)` | `str` | テキストファイルを UTF-8 で読み込む |
| `get_files(directory, extensions)` | `list[Path]` | 拡張子フィルタ付きファイル列挙 |
| `strip_element(elem, strip_tags, strip_attrs)` | `None` | 属性・タグを再帰的に除去 |
| `sort_element(elem, key_map)` | `None` | key_map に基づき子要素を再帰ソート |
| `discover_key_map(roots_a, roots_b)` | `dict` | 安定ソートキーを自動検出 |
| `process_xml(filepath, strip_tags, strip_attrs, key_map)` | `str` | XMLをパース→strip→sort→文字列化 |
| `calc_similarity(text_a, text_b)` | `float` | 文字レベル類似度 (0.0〜1.0) |

---

## 関数詳細

### `read_file(filepath: Path) -> str`

UTF-8 でテキストファイルを読み込む。読み込み失敗時は警告を出力して空文字列を返す。

```python
content = read_file(Path("file.xml"))
```

---

### `get_files(directory: Path, extensions: list[str]) -> list[Path]`

ディレクトリ内のファイルを拡張子フィルタでリストアップする。

| 引数 | 説明 |
|---|---|
| `directory` | 検索するディレクトリ |
| `extensions` | 対象拡張子のリスト（例: `["xml", "json"]`）。**空リストを渡すと全ファイルが対象** |

```python
files = get_files(Path("dir1"), ["xml"])        # .xml のみ
files = get_files(Path("dir1"), [])             # 全ファイル
files = get_files(Path("dir1"), DEFAULT_EXTENSIONS)  # 呼び出し元の設定を渡す
```

---

### `strip_element(elem, strip_tags, strip_attrs) -> None`

XML 要素ツリーを再帰的に走査し、前処理を行う。

| 引数 | 型 | 説明 |
|---|---|---|
| `elem` | `ET.Element` | 処理対象のルート要素 |
| `strip_tags` | `set[str]` | 削除するタグ名の集合（要素ごと削除） |
| `strip_attrs` | `set[str]` | 除去する属性名の集合 |

破壊的操作（in-place）。`ET.parse(filepath).getroot()` で取得した要素に直接適用する。

```python
root = ET.parse(filepath).getroot()
strip_element(root, strip_tags={"metadata"}, strip_attrs={"id"})
```

---

### `sort_element(elem, key_map) -> None`

子要素を `key_map` で定義されたフィールドでソートし、再帰的に全子孫に適用する。

| 引数 | 型 | 説明 |
|---|---|---|
| `elem` | `ET.Element` | 処理対象のルート要素 |
| `key_map` | `dict` | `{タグ名: [フィールド名, ...]}` 形式のソートキー定義 |

破壊的操作（in-place）。`key_map` に該当タグがない場合はタグ名・`type` 属性・テキストでフォールバックソートする。

```python
sort_element(root, key_map={"book": ["isbn", "title"]})
sort_element(root, key_map={})   # フォールバックのみ
```

---

### `discover_key_map(roots_a, roots_b) -> dict`

両ファイル群の XML ルート要素リストを走査し、安定ソートキーとなるフィールドを自動検出する。

#### 検出条件

| 条件 | 内容 |
|---|---|
| 条件1 | 同一タグの兄弟グループ内でユニークかつ非空のフィールド |
| 条件2 | 両ファイル間で値のマルチセットが一致するフィールド（変動値を除外） |

条件2により `price`・`salary` のような変動するフィールドはキーから除外される。

#### 戻り値の形式

```python
{
    "book": ["isbn", "title"],
    "employee": ["email", "name"],
    "device": ["hostname"],
    ...
}
```

フィールド名が `@` で始まる場合は属性（例: `"@type"` は `type` 属性）。

```python
roots_a = [ET.parse(f).getroot() for f in files_a]
strip_element(root, ...)  # 先に strip してから渡す
key_map = discover_key_map(roots_a, roots_b)
```

---

### `process_xml(filepath, strip_tags, strip_attrs, key_map=None) -> str`

XML ファイルに対して前処理パイプラインを実行し、ソート済みの XML 文字列を返す。

```
parse → strip_element → sort_element → ET.indent → ET.tostring
```

| 引数 | 型 | 説明 |
|---|---|---|
| `filepath` | `Path` | 処理対象の XML ファイル |
| `strip_tags` | `set[str]` | 除去するタグ名 |
| `strip_attrs` | `set[str]` | 除去する属性名 |
| `key_map` | `dict \| None` | ソートキー（`None` の場合はフォールバックのみ） |

XML のパースに失敗した場合は `read_file()` で元テキストをそのまま返す。

```python
content = process_xml(Path("file.xml"), strip_tags=set(), strip_attrs={"id"}, key_map=key_map)
```

---

### `calc_similarity(text_a, text_b) -> float`

`difflib.SequenceMatcher` による文字レベルの類似度を計算する。

- 戻り値: `0.0`（完全に異なる）〜 `1.0`（完全一致）
- アルゴリズム: 最長共通部分列（LCS）ベース

```python
sim = calc_similarity("hello world", "hello word")   # → 0.952...
```

---

## 非公開関数

| 関数 | 説明 |
|---|---|
| `_sort_key(elem, key_map)` | `sort_element` 内部で使用するソートキー生成。直接呼び出し不要 |

---

## 依存関係

```
similarity_report.py  ──┐
                        ├──► xml_utils.py
make_pairs.py         ──┘

diff_report.py  （xml_utils.py に依存しない。汎用テキスト diff ツール）
```

---

## 使用例（呼び出し側スクリプトのパターン）

```python
from xml_utils import (
    calc_similarity,
    discover_key_map,
    get_files,
    process_xml,
    read_file,
    sort_element,
    strip_element,
)

# ファイル列挙
files_a = get_files(Path("dir1"), ["xml"])

# ソートキー自動検出
roots_a = []
for f in files_a:
    try:
        root = ET.parse(f).getroot()
        strip_element(root, strip_tags, strip_attrs)
        roots_a.append(root)
    except ET.ParseError:
        pass
key_map = discover_key_map(roots_a, roots_b)

# 前処理 + ソート + 文字列化
content = process_xml(f, strip_tags, strip_attrs, key_map)

# 類似度計算
sim = calc_similarity(content_a, content_b)
```
