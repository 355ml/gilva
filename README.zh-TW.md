# gilva

[简体中文](README.md) · **繁體中文（臺灣）**

gilva 可以將英文書籍和長文譯成臺灣繁體中文或大陸簡體中文。翻譯與審校由不同的 AI 負責，既要準確傳達原意，也要讓中文讀起來自然。

[安裝](#安裝) · [快速開始](#快速開始) · [譯文範例](evals/regression/pairs/three-authors.md) · [使用指南](docs/usage.zh-TW.md)

你可以把 gilva 安裝在 [Claude Code](https://claude.com/claude-code) 或 [Codex](https://openai.com/codex/) 裡。它是一套寫給 AI 的工作說明，稱為 skill，告訴 AI 如何翻譯、審校和交付譯稿。

我們翻譯前兩本英文書時，逐漸摸索出這套方法。後來又翻譯、審校了三本書，根據過程中發現的問題，陸續調整翻譯流程和檢查規則。

翻譯完成後，由未參與翻譯的 AI 分別做兩項檢查。

- **審校**時，AI 會對照原文檢查數字、單位、限定語、術語和句型。為了避免影響判斷，負責審校的 AI 看不到譯者選用某種譯法的理由。
- **冷讀**時，AI 只讀中文，不看原文。負責冷讀的 AI 會標出不通順、意思不清楚，或需要專業背景才看得懂的地方。

## 整本書的翻譯流程

你需要先確認專案清單，再確認試譯稿。圖中用橘色標出這兩個步驟。

<p align="center">
  <img src="docs/translation-workflow.zh-TW.svg" alt="整本書的翻譯流程。先選擇臺灣繁體或大陸簡體，讀原文、確定領域並查證術語。確認專案清單和試譯稿後，gilva 逐章翻譯、查證譯名、審校、核對審校意見、修改、抽查、冷讀並再次修改，最後統稿、檢查成品並交付。">
</p>

- **譯名定稿**　送審前，gilva 會核對人名、地名和術語的譯法及出處。同一個英文詞用在不同學科時，要分別查證。遇到有爭議的核心術語，gilva 會列出不同譯法和依據，請你決定。
- **核對審校意見**　由另一個 AI 對照原文，判斷審校意見是否成立。
- **抽查**　譯文修改後，再抽查部分段落，確認修改時有沒有引入新的錯誤。
- **統稿**　統一全書的譯名和寫法，依約定在譯名第一次出現時附上外文原名，補上譯者註，再通讀全書，檢查各章的語氣是否一致、上下文是否連貫。

**譯文範例**　[對照閱讀法拉第、密爾和傑羅姆的英文原文與簡體中文譯稿](evals/regression/pairs/three-authors.md)。

## 使用前須知

gilva 適合翻譯整本書、其中幾個章節或準備發表的長文，也可以續譯、審校現有譯稿，或處理編輯意見和校樣。如果只想了解大意或翻譯幾句話，直接請 AI 翻譯就好。

| 項目 | 需求或測試情況 |
|---|---|
| 測試 | Claude Code 已測試完整流程。Codex 已用精簡流程譯完短文，尚未測試完整流程或整本書翻譯 |
| 環境 | 安裝並登入 Claude Code 或 Codex，允許分派子代理、讀寫檔案、執行 Python 指令碼及上網查證譯名 |
| Python | 3.8 或更新版本 |
| 系統 | 僅在 macOS 測試，以下指令以 macOS 為準 |
| 格式 | 已測試 EPUB 和 Markdown（`.md`）原文，尚未測試 Word、PDF |
| 用量 | 實測 431 個英文單字的短文（精簡流程）約用 47 萬 tokens，約 1,900 個英文單字的教材（完整流程）約用 120 萬 tokens |
| 授權 | 請自行取得翻譯授權，gilva 只會提醒你 |

實際用量取決於查證譯名、修改和複查的工作量，建議先試譯一篇短文。正式出版前，請專業譯者或編輯對照原文修訂。

## 安裝

以下指令都在 macOS 內建的「終端機」中執行。

<details>
<summary>第一次使用終端機？</summary>

按 Command + 空白鍵，輸入「終端機」，按 Return 鍵。一次複製一行指令，貼到終端機後按 Return 鍵。

</details>

### 1. 檢查 Python

```bash
python3 --version
```

如果找不到指令或版本低於 3.8，請先[安裝 Python](https://www.python.org/downloads/)，重新開啟終端機，再檢查一次。

### 2. 下載 gilva

以下兩種方法擇一即可。

**下載 ZIP 檔。** 在 [GitHub](https://github.com/355ml/gilva) 上點選 Code → Download ZIP。在「下載項目」資料夾中解壓縮，取得 `gilva-main` 後執行下列指令。

```bash
mv ~/Downloads/gilva-main ~/gilva
```

**使用 Git。**

```bash
git clone https://github.com/355ml/gilva.git ~/gilva
```

### 3. 安裝到 Claude Code 或 Codex

請依使用的工具選擇指令。安裝後請保留 `~/gilva` 資料夾，不要移動或刪除。

**Claude Code**

```bash
mkdir -p ~/.claude/skills && ln -sfn ~/gilva/skills/gilva ~/.claude/skills/gilva
```

**Codex**

```bash
mkdir -p ~/.agents/skills && ln -sfn ~/gilva/skills/gilva ~/.agents/skills/gilva
```

重新開啟 Claude Code，輸入 `/gilva`，確認清單中出現 gilva。使用 Codex 時，請在任務說明中寫上 `$gilva`。

## 快速開始

**只說「譯成中文」，gilva 預設會譯成大陸簡體中文。** 要用臺灣繁體，請指明「譯成繁體中文」。

**試譯短文。** 在 `~/gilva` 以外建立專案資料夾，把[範例短文](evals/files/short-essay.md)（`~/gilva/evals/files/short-essay.md`）複製進去。在這個資料夾中開啟 Claude Code 或 Codex。

**Claude Code**

```text
/gilva 請把 short-essay.md 譯成繁體中文，僅供個人試用。
```

**Codex**

```text
$gilva 請把 short-essay.md 譯成繁體中文，僅供個人試用。
```

**翻譯整本書。** 另建一個專案資料夾，放入原書。請依實際情況寫明檔名、譯文用途和授權情況。以下是 Claude Code 的範例。

```text
/gilva 請把 book.epub 譯成繁體中文，供出版社審稿，已取得翻譯授權。
```

gilva 通常會先挑兩章試譯。確認試譯稿前，請提出你對文風和譯名的意見。

[使用指南](docs/usage.zh-TW.md) · [續譯與單獨審校](docs/usage.zh-TW.md#其他用法) · [交付格式](docs/usage.zh-TW.md#可以交付哪些檔案) · [更新與移除](docs/usage.zh-TW.md#更新與移除)

## 參與改進

即使不會寫程式，只要懂翻譯，也可以幫忙指出譯文的錯誤。如何回報問題、修改和測試，請參閱[參與指南](CONTRIBUTING.md)。歷次變更請見 [CHANGELOG.md](CHANGELOG.md)。

## 授權條款

gilva 採用 [MIT 授權條款](LICENSE)。授權範圍僅限 gilva 本身，不包含原作或譯文的授權。
