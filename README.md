# xml-processer

XMLファイルの類似度比較・差分検出ツールチェーンです。  
2つのフォルダに存在する XML ファイルを前処理（ソート・属性除去）したうえで比較し、ペアリングや差分レポートを出力します。

---

## スクリプト一覧

| スクリプト | 役割 |
|---|---|
| [`similarity_report.py`](#similarity_reportpy) | 2フォルダ間で最も類似するファイルのペアを検出し、類似度レポートを出力 |
| [`make_pairs.py`](#make_pairspy) | 類似ペアを同名ファイルで2つの出力フォルダに整理（diff ツール向け） |
| [`diff_report.py`](#diff_reportpy) | 同名ファイル同士を比較し、行レベルの差分レポートを出力 |
| [`xml_utils.py`](#xml_utilspy) | `similarity_report.py` と `make_pairs.py` が共有するXML処理ユーティリティ（直接実行しない） |

---

## 必要環境

- Python 3.9 以上（`xml.etree.ElementTree.indent()` を使用）
- 標準ライブラリのみ使用（追加インストール不要）

---

## 典型的なワークフロー

```
file1/          file2/
  A.xml           B.xml   ← ファイル名が違っても類似度で対応付け
  ...             ...
    │
    ▼  python3 similarity_report.py file1 file2
    │
    ├── file1_sorted/  file2_sorted/   ← ソート済み中間ファイル
    └── file1_vs_file2.md              ← 類似度レポート
    │
    ▼  python3 make_pairs.py file1 file2
    │
    ├── file1_paired/  01.xml 02.xml ...   ← 同名・類似度降順
    └── file2_paired/  01.xml 02.xml ...
    │
    ▼  python3 diff_report.py file1_paired file2_paired
    │
    └── file1_paired_vs_file2_paired_diff.md   ← 行差分レポート
```

---

## similarity_report.py

2つのディレクトリのXMLファイルを前処理・ソートしたうえで全ペアの類似度を計算し、最高類似度ペアの表を Markdown で出力します。

### 基本使用例

```bash
python3 similarity_report.py file1 file2
python3 similarity_report.py file1 file2 -o report.md
```

### CLIオプション

| オプション | デフォルト | 説明 |
|---|---|---|
| `dir1` `dir2` | （必須） | 比較する2つのディレクトリ |
| `-o`, `--output` | `dir1_vs_dir2.md` | 出力ファイル名 |
| `--sorted-suffix` | `_sorted` | ソート済みフォルダのサフィックス |
| `--strip-attrs` | 設定ブロック参照 | 除去する属性名（カンマ区切り） |
| `--strip-tags` | 設定ブロック参照 | 除去するタグ名（カンマ区切り） |

### 設定ブロック（ファイル内カスタマイズ）

```python
# 比較対象の拡張子リスト（空リストにすると全ファイルが対象）
DEFAULT_EXTENSIONS: list[str] = ["xml"]

# ソート・比較の前に全要素から取り除く属性名
DEFAULT_STRIP_ATTRS: set[str] = {
    "id",
    # "status",
}

# ソート・比較の前に削除する子タグ名
DEFAULT_STRIP_TAGS: set[str] = {
    # "metadata",
}
```

### 出力ファイル

| ファイル | 内容 |
|---|---|
| `dir1_sorted/` | Dir1 のソート済み XML |
| `dir2_sorted/` | Dir2 のソート済み XML |
| `dir1_vs_dir2.md` | 最高類似度ペア表（ソート前後の類似度・差分を掲載） |

> 詳細は [docs/similarity_report.md](docs/similarity_report.md) を参照

---

## make_pairs.py

類似度でペアリングしたファイルを、同名（`01.xml`, `02.xml` ...）で2つの出力フォルダに書き出します。類似度降順で番号を付与するため、`similarity_report.py` のレポート表の番号と対応します。

### 基本使用例

```bash
python3 make_pairs.py file1 file2
python3 make_pairs.py file1 file2 -o result --min-similarity 0.5
```

### CLIオプション

| オプション | デフォルト | 説明 |
|---|---|---|
| `dir1` `dir2` | （必須） | 比較する2つのディレクトリ |
| `-o`, `--output` | `paired` | 出力フォルダ名のサフィックス |
| `--min-similarity` | `0.0` | 警告表示する類似度の閾値（0.0〜1.0） |
| `--strip-attrs` | 設定ブロック参照 | 除去する属性名（カンマ区切り） |
| `--strip-tags` | 設定ブロック参照 | 除去するタグ名（カンマ区切り） |

### 設定ブロック（ファイル内カスタマイズ）

```python
# 比較対象の拡張子リスト
DEFAULT_EXTENSIONS: list[str] = ["xml"]

DEFAULT_STRIP_ATTRS: set[str] = {"id"}
DEFAULT_STRIP_TAGS: set[str] = {}
```

### 出力ファイル

| ファイル | 内容 |
|---|---|
| `dir1_paired/` | Dir1 の対応ファイルを `01.xml`, `02.xml`... に番号リネーム |
| `dir2_paired/` | Dir2 の対応ファイルを同じ番号でリネーム |

対応なしファイルは出力されません。

> 詳細は [docs/make_pairs.md](docs/make_pairs.md) を参照

---

## diff_report.py

同名ファイルを2フォルダ間で比較し、各ファイルの何行目にどんな差があるかを Markdown で出力します。`make_pairs.py` の出力フォルダと組み合わせて使うのに適しています。

### 基本使用例

```bash
python3 diff_report.py file1_paired file2_paired
python3 diff_report.py file1_paired file2_paired --ext xml
python3 diff_report.py dir1 dir2 --ext xml json txt
```

### CLIオプション

| オプション | デフォルト | 説明 |
|---|---|---|
| `dir1` `dir2` | （必須） | 比較する2つのディレクトリ |
| `-o`, `--output` | `dir1_vs_dir2_diff.md` | 出力ファイル名 |
| `--ext` | 設定ブロック参照 | 拡張子フィルタ（複数指定可） |
| `--pattern` | `*` | glob パターンで直接指定 |

### 設定ブロック（ファイル内カスタマイズ）

```python
# 比較対象の拡張子リスト（空リストにすると全ファイルが対象）
DEFAULT_EXTENSIONS: list[str] = ["xml"]

# glob パターンで直接指定したい場合（通常は空文字列のままでよい）
DEFAULT_PATTERN: str = ""
```

### 出力ファイル

| ファイル | 内容 |
|---|---|
| `dir1_vs_dir2_diff.md` | サマリ表（差分行数・状態）＋各ファイルの unified diff |

差分は ` ```diff ` ブロックで表示され、`@@ -行番号 +行番号 @@` 形式で変更箇所の行番号を確認できます。

> 詳細は [docs/diff_report.md](docs/diff_report.md) を参照

---

## xml_utils.py

`similarity_report.py` と `make_pairs.py` が共有する XML 処理ロジックを集約したユーティリティモジュールです。**直接実行するものではありません。**

| 提供する機能 | 説明 |
|---|---|
| `read_file()` | UTF-8 テキスト読み込み |
| `get_files()` | 拡張子フィルタ付きファイル列挙 |
| `strip_element()` | 属性・タグの再帰的除去 |
| `sort_element()` | ソートキーに基づく再帰的要素ソート |
| `discover_key_map()` | 安定ソートキーの自動検出 |
| `process_xml()` | パース→strip→sort→文字列化パイプライン |
| `calc_similarity()` | difflib による文字レベル類似度計算 |

> 詳細は [docs/xml_utils.md](docs/xml_utils.md) を参照

---

## 設定優先順位（全スクリプト共通）

```
CLIオプション  >  ファイル内設定ブロック（DEFAULT_*）
```

CLIオプションを指定しない場合はファイル内の `DEFAULT_*` 変数が使われます。
