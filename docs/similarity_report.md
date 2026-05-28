# 仕様書: similarity_report.py

## 概要

2つのディレクトリに存在するXMLファイルを前処理・ソートしたうえで全ペアの類似度を計算し、最高類似度ペアの対応表を Markdown レポートとして出力するスクリプト。

---

## 動作環境

- Python 3.9 以上
- 標準ライブラリのみ（`difflib`, `xml.etree.ElementTree`, `argparse`, `pathlib`）

---

## 依存関係

```
similarity_report.py
  └──► xml_utils.py  （XML 前処理・ソート・類似度計算の共通モジュール）
```

`xml_utils.py` からインポートされる関数:

| 関数 | 役割 |
|---|---|
| `read_file()` | ファイル読み込み |
| `get_files()` | ファイル列挙 |
| `strip_element()` | 属性・タグかの除去 |
| `sort_element()` | 要素の再帰的ソート |
| `discover_key_map()` | ソートキー自動検出 |
| `process_xml()` | 前処理パイプライン |
| `calc_similarity()` | 類似度計算 |

詳細は [xml_utils.md](xml_utils.md) を参照してください。

---

## 入出力

### 入力

| 対象 | 説明 |
|---|---|
| `dir1/` | 比較元ディレクトリ（XMLファイルを含む） |
| `dir2/` | 比較先ディレクトリ（XMLファイルを含む） |

ファイル名が異なっていても類似度でペアを検出します。

### 出力

| ファイル | 説明 |
|---|---|
| `dir1_sorted/` | Dir1 の前処理・ソート済みXML |
| `dir2_sorted/` | Dir2 の前処理・ソート済みXML |
| `dir1_vs_dir2.md` | Markdown 類似度レポート |

---

## 設定ブロック

スクリプト上部の設定ブロックを編集することで、CLIオプションなしに動作をカスタマイズできます。

```python
# ===========================================================================
# 設定ブロック — ここを編集して動作をカスタマイズできます
# ===========================================================================

# 比較対象の拡張子リスト（空リストにすると全ファイルが対象）
DEFAULT_EXTENSIONS: list[str] = ["xml"]

# ソート・比較の前に全要素から取り除く属性名
DEFAULT_STRIP_ATTRS: set[str] = {
    "id",
    # "status",
}

# ソート・比較の前に削除する子タグ名（そのタグ要素ごと削除）
DEFAULT_STRIP_TAGS: set[str] = {
    # "metadata",
}
```

| 変数 | 型 | 説明 |
|---|---|---|
| `DEFAULT_EXTENSIONS` | `list[str]` | 対象拡張子。`[]` にすると全ファイルを処理 |
| `DEFAULT_STRIP_ATTRS` | `set[str]` | 比較前に除去するXML属性名 |
| `DEFAULT_STRIP_TAGS` | `set[str]` | 比較前に削除するXML子タグ名 |

---

## CLIオプション

```
python3 similarity_report.py <dir1> <dir2> [オプション]
```

| オプション | 型 | デフォルト | 説明 |
|---|---|---|---|
| `dir1` | positional | 必須 | 比較元ディレクトリのパス |
| `dir2` | positional | 必須 | 比較先ディレクトリのパス |
| `-o`, `--output` | str | `dir1_vs_dir2.md` | 出力Markdownファイルのパス |
| `--sorted-suffix` | str | `_sorted` | ソート済みフォルダ名のサフィックス |
| `--strip-attrs` | str | `DEFAULT_STRIP_ATTRS` | 除去する属性名（カンマ区切り）。空文字 `""` で除去なし |
| `--strip-tags` | str | `DEFAULT_STRIP_TAGS` | 除去するタグ名（カンマ区切り） |

CLIオプションはファイル内設定より優先されます。

---

## 処理アルゴリズム

```
1. get_files()
   └─ DEFAULT_EXTENSIONS に基づき両ディレクトリのファイルを列挙

2. strip_element()
   └─ DEFAULT_STRIP_ATTRS の属性を全要素から除去
   └─ DEFAULT_STRIP_TAGS のタグを子要素ごと削除

3. discover_key_map()
   └─ 兄弟要素グループを走査して安定したソートキーを自動検出
      条件1: グループ内でユニーク かつ 非空のフィールド
      条件2: 両ファイル間で値のマルチセットが一致するフィールド

4. sort_element()
   └─ key_map に基づき再帰的に子要素をソート

5. ソート済みファイルを dir1_sorted/ dir2_sorted/ に書き出し

6. calc_similarity()
   └─ difflib.SequenceMatcher で文字レベル類似度を計算（0.0〜1.0）
   └─ 全ファイルの組み合わせ（M×N）の類似度行列を生成

7. best_pairs_with_unmatched()
   └─ 双方向ベストマッチ（A→B の最高 かつ B→A の最高）でペア確定
   └─ 双方向で一致しないファイルは「対応なし」として分類

8. generate_markdown()
   └─ 最高類似度ペア表を Markdown に出力
```

---

## 出力レポートの形式

```markdown
# XML Similarity Report: `dir1` vs `dir2`

| | パス |
|---|---|
| Dir1 (元) | `/path/to/dir1` |
...

## 最高類似度ペア

| # | Dir1 ファイル | Dir2 ファイル（最高類似） | 類似度（ソート後） | 類似度（元） |
|---|---|---|---|---|
| 1 | `A.xml` | `B.xml` | 99.9% | 42.2% (+57.7%) |
...
| - | `only_in_dir1.xml` | *(対応なし)* | - | - |
```

- `類似度（ソート後）`：ソート・前処理後の類似度
- `類似度（元）`：元ファイルの類似度と、ソートによる改善幅（`+XX%`）
- 対応なしファイルは番号 `-` で表示

---

## 使用例

```bash
# 基本
python3 similarity_report.py file1 file2

# 出力ファイル名を指定
python3 similarity_report.py file1 file2 -o my_report.md

# id に加えて status 属性も除去
python3 similarity_report.py file1 file2 --strip-attrs "id,status"

# 属性除去なし
python3 similarity_report.py file1 file2 --strip-attrs ""

# ソート済みフォルダのサフィックスを変更
python3 similarity_report.py file1 file2 --sorted-suffix "_preprocessed"
```
