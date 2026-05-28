# 仕様書: make_pairs.py

## 概要

2つのディレクトリのXMLファイルを類似度でペアリングし、ペアが同名になる2つの出力フォルダを作成するスクリプト。`similarity_report.py` と同じ前処理・ソート・自動キー検出アルゴリズムを使用し、出力ファイルは類似度降順で `01.xml`, `02.xml` ... と番号付けされます。

`similarity_report.py` のレポート表の番号（`#1`, `#2` ...）と出力ファイル番号（`01.xml`, `02.xml` ...）は対応しています。

---

## 動作環境

- Python 3.9 以上
- 標準ライブラリのみ（`difflib`, `xml.etree.ElementTree`, `argparse`, `pathlib`）

---

## 依存関係

```
make_pairs.py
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
| `dir1_paired/` | Dir1 の対応ファイルを `01.xml`, `02.xml`... にリネームして格納 |
| `dir2_paired/` | Dir2 の対応ファイルを同番号でリネームして格納 |

- 対応なしファイルは出力されません
- 出力フォルダ名のサフィックスは `-o` オプションで変更できます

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
python3 make_pairs.py <dir1> <dir2> [オプション]
```

| オプション | 型 | デフォルト | 説明 |
|---|---|---|---|
| `dir1` | positional | 必須 | 比較元ディレクトリのパス |
| `dir2` | positional | 必須 | 比較先ディレクトリのパス |
| `-o`, `--output` | str | `paired` | 出力フォルダ名のサフィックス（`dir1_<suffix>/`, `dir2_<suffix>/`） |
| `--min-similarity` | float | `0.0` | 警告を出す類似度の閾値（0.0〜1.0） |
| `--strip-attrs` | str | `DEFAULT_STRIP_ATTRS` | 除去する属性名（カンマ区切り）。空文字 `""` で除去なし |
| `--strip-tags` | str | `DEFAULT_STRIP_TAGS` | 除去するタグ名（カンマ区切り） |

CLIオプションはファイル内設定より優先されます。

---

## 処理アルゴリズム

```
1. get_files()
   └─ DEFAULT_EXTENSIONS に基づき両ディレクトリのファイルを列挙

2. process_xml()
   └─ XMLパース
   └─ strip_element()  … 属性・タグを除去
   └─ discover_key_map() … 安定ソートキーを自動検出（similarity_report.py と同一）
   └─ sort_element()   … 再帰的にソート
   └─ ET.tostring()    … 文字列にシリアライズ

3. find_best_pairs()  ← 双方向ベストマッチ
   └─ 全ペアの類似度行列を計算（difflib.SequenceMatcher）
   └─ A→B の最高ペアを求める
   └─ B→A の最高ペアを求める
   └─ 両方向で一致するペアのみ確定（閾値 0.3 以上）
   └─ 一致しないファイルは unmatched_a / unmatched_b に分類

4. write_paired_dirs()
   └─ 類似度降順にソート
   └─ 01.xml, 02.xml ... の連番ファイル名で出力フォルダに書き出し
```

### 双方向ベストマッチについて

単方向のベストマッチでは、対応なしファイルが低類似度で誤ってペアリングされる問題があります。本スクリプトでは「A→B でも最高、B→A でも最高」の両条件を満たすペアのみを有効なペアとして扱います。

---

## ターミナル出力の見方

```
--- ペアリング結果 ---
  #    Dir1                       Dir2                       類似度
  01   library_catalog_A.xml      library_catalog_B.xml      99.9%
  02   inventory_list_A.xml       inventory_list_B.xml       99.9%
  ...
  --   server_inventory_A.xml     (対応なし — 除外)
  --   (対応なし — 除外)          customer_master_B.xml

出力フォルダ:
  /path/to/dir1_paired  (7 ファイル)
  /path/to/dir2_paired  (7 ファイル)
```

- `#01`〜`#NN`：確定ペア（類似度降順）
- `--`：対応なし（出力フォルダには書き出されない）

---

## 使用例

```bash
# 基本
python3 make_pairs.py file1 file2

# 出力フォルダ名を変更（result_A/, result_B/ ではなく dir1_result/, dir2_result/）
python3 make_pairs.py file1 file2 -o result

# 類似度 50% 未満のペアを警告表示
python3 make_pairs.py file1 file2 --min-similarity 0.5

# id に加えて status 属性も除去してペアリング
python3 make_pairs.py file1 file2 --strip-attrs "id,status"
```
