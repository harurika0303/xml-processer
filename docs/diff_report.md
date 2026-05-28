# 仕様書: diff_report.py

## 概要

2つのフォルダに存在する**同名ファイル**を比較し、各ファイルの何行目にどのような差分があるかを Markdown レポートとして出力するスクリプト。XMLに限らず任意のテキストファイルに対応しています。

`make_pairs.py` の出力フォルダ（`dir1_paired/`, `dir2_paired/`）と組み合わせて使用するのに適しています。

---

## 動作環境

- Python 3.9 以上
- 標準ライブラリのみ（`difflib`, `argparse`, `pathlib`）

---

## 入出力

### 入力

| 対象 | 説明 |
|---|---|
| `dir1/` | 比較元ディレクトリ |
| `dir2/` | 比較先ディレクトリ |

**同名ファイルのみ**を比較します。どちらか一方にしかないファイルは「Dir1 のみ」「Dir2 のみ」として記録されます。

### 出力

| ファイル | 説明 |
|---|---|
| `dir1_vs_dir2_diff.md` | サマリ表 ＋ 各ファイルの行レベル差分レポート |

---

## 設定ブロック

スクリプト上部の設定ブロックを編集することで、CLIオプションなしに動作をカスタマイズできます。

```python
# =======================================================================
# ★ 設定ブロック — ここを編集して動作をカスタマイズできます
# =======================================================================

# 比較対象の拡張子リスト（空リストにすると全ファイルが対象）
# 例: DEFAULT_EXTENSIONS = ["xml", "json", "txt"]
DEFAULT_EXTENSIONS: list[str] = ["xml"]

# globパターンで直接指定したい場合はここに書く（通常は空文字列のままでよい）
# 例: DEFAULT_PATTERN = "config_*.xml"
DEFAULT_PATTERN: str = ""
```

| 変数 | 型 | 説明 |
|---|---|---|
| `DEFAULT_EXTENSIONS` | `list[str]` | 対象拡張子。`[]` にすると全ファイルを処理 |
| `DEFAULT_PATTERN` | `str` | glob パターンで直接指定。`DEFAULT_EXTENSIONS` と併用可能 |

---

## CLIオプション

```
python3 diff_report.py <dir1> <dir2> [オプション]
```

| オプション | 型 | デフォルト | 説明 |
|---|---|---|---|
| `dir1` | positional | 必須 | 比較元ディレクトリのパス |
| `dir2` | positional | 必須 | 比較先ディレクトリのパス |
| `-o`, `--output` | str | `dir1_vs_dir2_diff.md` | 出力ファイルのパス |
| `--ext` | str（複数可） | `DEFAULT_EXTENSIONS` | 拡張子フィルタ（例: `--ext xml json`） |
| `--pattern` | str | `*` | glob パターンで直接指定（例: `--pattern 'config_*.xml'`） |

### 優先順位

```
--ext / --pattern（CLI）  >  DEFAULT_EXTENSIONS / DEFAULT_PATTERN（設定ブロック）
```

`--ext` と `--pattern` の両方を指定した場合は、両方のパターンに該当するファイルが対象になります。

---

## 処理アルゴリズム

```
1. _collect_files()
   └─ patterns（拡張子 or glob）に基づき両ディレクトリのファイルを収集
   └─ ディレクトリは自動的に除外

2. ファイル名で集合演算
   └─ common  = dir1 ∩ dir2  → 両方に存在するファイル（比較対象）
   └─ only_a  = dir1 − dir2  → Dir1 のみのファイル
   └─ only_b  = dir2 − dir1  → Dir2 のみのファイル

3. diff_files()
   └─ 各 common ファイルについて difflib.unified_diff を実行
   └─ 差分なしなら空リストを返す

4. generate_report()
   └─ ヘッダ（生成日・パス情報）
   └─ サマリ表（ファイル名・差分行数・状態）
   └─ 差分詳細（```diff ブロックで各ファイルの unified diff を掲載）
```

---

## 出力レポートの形式

```markdown
# Diff Report: `dir1` vs `dir2`

生成日: YYYY-MM-DD

| | パス |
|---|---|
| Dir1 | `/path/to/dir1` |
| Dir2 | `/path/to/dir2` |

## サマリ

| # | ファイル名 | 差分行数 | 状態 |
|---|---|---|---|
| 1 | `01.xml` | 10 | ⚠️ 10 行 |
| 2 | `02.xml` | 0  | ✅ 差分なし |
| 3 | `only_a.xml` | - | 📁 Dir1 のみ |

---

## 差分詳細

### 1. `01.xml`

- **Dir1:** `/path/to/dir1/01.xml`
- **Dir2:** `/path/to/dir2/01.xml`

差分行数: **10 行**

\`\`\`diff
--- Dir1: 01.xml
+++   Dir2: 01.xml
@@ -1,5 +1,5 @@
 <?xml version="1.0" encoding="UTF-8"?>
-<library updated="2026-01-15">
+<library updated="2026-01-20">
\`\`\`
```

### サマリの状態アイコン

| アイコン | 意味 |
|---|---|
| ✅ 差分なし | 両ファイルの内容が完全一致 |
| ⚠️ N 行 | N 行の追加・削除が検出された |
| 📁 Dir1 のみ | Dir2 に同名ファイルが存在しない |
| 📁 Dir2 のみ | Dir1 に同名ファイルが存在しない |

### diff ブロックの読み方

```
@@ -3,5 +3,5 @@     ← Dir1 の3行目から、Dir2 の3行目から変更あり
 <unchanged line>   ← 変更なし（スペース始まり）
-<removed line>     ← Dir1 にあって Dir2 にない行
+<added line>       ← Dir2 にあって Dir1 にない行
```

---

## 使用例

```bash
# make_pairs の出力フォルダを比較（最も典型的な使い方）
python3 diff_report.py file1_paired file2_paired

# XML のみに絞る
python3 diff_report.py file1_paired file2_paired --ext xml

# 複数の拡張子を指定
python3 diff_report.py dir1 dir2 --ext xml json txt

# 特定パターンのファイルのみ
python3 diff_report.py dir1 dir2 --pattern "config_*.xml"

# 出力ファイル名を指定
python3 diff_report.py dir1 dir2 -o result.md

# 全ファイルを対象（設定ブロックの DEFAULT_EXTENSIONS を [] にするか --ext を省略）
python3 diff_report.py dir1 dir2 --pattern "*"
```
