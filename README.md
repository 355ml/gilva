# gilva

**简体中文** · [繁體中文（臺灣）](README.zh-TW.md)

gilva 可以把英文书和长文译成大陆简体中文或台湾繁体中文。翻译与审校相互独立，兼顾原文的准确传达和中文的自然表达。

[安装](#安装) · [快速开始](#快速开始) · [译文示例](evals/regression/pairs/three-authors.md) · [使用指南](docs/usage.md)

gilva 以 skill 的形式安装在 [Claude Code](https://claude.com/claude-code) 或 [Codex](https://openai.com/codex/) 中。skill 是一套写给 AI 的工作说明，告诉它如何翻译、审校和交付译稿。

gilva 的翻译方法最初来自两本英文书的翻译实践。此后，我们又根据翻译和审校另外三本书时发现的问题，修订了翻译流程和检查规则。

翻译完成后，由没有参与翻译的 AI 分别做两项检查。

- **审校**：对照原文检查译文，包括数字、单位、限定语、术语和句式。审校的 AI 看不到译者的理由，以免影响判断。
- **冷读**：只读中文，不看原文。冷读的 AI 标出不通顺、不清楚的地方，也标出缺少专业背景就难以理解的地方。

## 整书翻译流程

你需要先确认立项清单，再确认试译稿。图中用橙色标出了这两步。

<p align="center">
  <img src="docs/translation-workflow.svg" alt="整书翻译流程。先选大陆简体或台湾繁体，读原文、确定领域并查证术语。你确认立项清单和试译稿后，gilva 逐章翻译、查证并确定译名、审校、核验、修改、抽查、冷读并再次修改，最后统稿并交付。">
</p>

- **译名定稿**：送审前，gilva 会核对人名、地名和术语的译法及出处。同一个英文词用在不同学科里，要分别查证。遇到有争议的核心术语，gilva 会列出不同译法和依据，请你决定。
- **核验**：由另一个 AI 对照原文，判断审校意见是否成立。
- **抽查**：译文修改后，再抽取一部分检查，确认没有改出新的错误。
- **统稿**：统一全书的译名和写法，按约定为首次出现的译名附上外文原名，补上译者注，再通读全书，检查各章的语气是否一致、上下文是否衔接。

**译文示例**　[对照阅读法拉第、密尔和杰罗姆的英文原文与中文译稿](evals/regression/pairs/three-authors.md)。

## 使用前须知

gilva 适合翻译整本书、部分章节和准备发表的长文，也可以续译、审校已有译稿或处理编辑意见和校样。只想了解大意或翻译几句话，直接请 AI 翻译就好。

| 项目 | 要求或现状 |
|---|---|
| 测试 | Claude Code 已测试完整流程。Codex 已跑通短文精简流程，尚未测试完整流程或整书翻译 |
| 环境 | 安装并登录 Claude Code 或 Codex，允许调用子代理、读写文件、运行 Python 脚本和联网查证译名 |
| Python | 3.8 或更高版本 |
| 系统 | 仅在 macOS 上测试过，以下命令以 macOS 为准 |
| 格式 | 已测试 EPUB 和 Markdown（`.md`）原文，尚未测试 Word、PDF |
| 用量 | 实测 431 个英文词的短文（精简流程）约用 47 万 tokens，约 1,900 个英文词的教材（完整流程）约用 120 万 tokens |
| 授权 | 请自行取得翻译授权，gilva 只作提醒 |

实际用量取决于术语查证和修改、复查的工作量，建议先试译一篇短文。正式出版前，请专业译者或编辑对照原文修订。

## 安装

以下命令在 macOS 的“终端”中运行。

<details>
<summary>第一次使用终端？</summary>

按 Command + 空格，输入“终端”，按回车键。每次复制一行命令，粘贴到终端后按回车键。

</details>

### 1. 检查 Python

```bash
python3 --version
```

如果找不到命令或版本低于 3.8，请先[安装 Python](https://www.python.org/downloads/)，重新打开终端，再检查一次。

### 2. 下载 gilva

以下两种方法任选一种。

**下载 ZIP 文件。** 在 [GitHub](https://github.com/355ml/gilva) 上选择 Code → Download ZIP。在“下载”文件夹中解压，得到 `gilva-main` 后运行下面的命令。

```bash
mv ~/Downloads/gilva-main ~/gilva
```

**使用 Git。**

```bash
git clone https://github.com/355ml/gilva.git ~/gilva
```

### 3. 安装到 Claude Code 或 Codex

按你使用的工具选择命令。安装后请保留 `~/gilva` 文件夹，不要移动或删除。

**Claude Code**

```bash
mkdir -p ~/.claude/skills && ln -sfn ~/gilva/skills/gilva ~/.claude/skills/gilva
```

**Codex**

```bash
mkdir -p ~/.agents/skills && ln -sfn ~/gilva/skills/gilva ~/.agents/skills/gilva
```

重新打开 Claude Code，输入 `/gilva` 确认列表中出现 gilva。使用 Codex 时，在任务说明中写上 `$gilva`。

## 快速开始

只说“译成中文”时，gilva 默认译成大陆简体。要用台湾繁体，请写明“译成繁体中文”。

**试译短文。** 在 `~/gilva` 以外新建一个项目文件夹，把[示例短文](evals/files/short-essay.md)（`~/gilva/evals/files/short-essay.md`）复制进去。在这个文件夹中打开 Claude Code 或 Codex。

**Claude Code**

```text
/gilva 把 short-essay.md 译成中文，仅供个人试用。
```

**Codex**

```text
$gilva 把 short-essay.md 译成中文，仅供个人试用。
```

**翻译整本书。** 另建一个项目文件夹，放入原书。请按实际情况说明文件名、译文用途和授权情况。以下是 Claude Code 的示例。

```text
/gilva 把 book.epub 译成中文，供出版社审稿，已取得翻译授权。
```

gilva 通常会先选两章试译。确认试译稿前，请提出你对文风和译名的意见。

[使用指南](docs/usage.md) · [续译和单独审校](docs/usage.md#其他用法) · [交付格式](docs/usage.md#可以交付哪些文件) · [更新与卸载](docs/usage.md#更新与卸载)

## 参与改进

懂翻译、不会编程，也可以帮忙改进 gilva，例如报告译错的地方。怎么报告、怎么修改、怎么测试，见[参与指南](CONTRIBUTING.md)。历次改动见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

gilva 采用 [MIT 许可证](LICENSE)。许可证只适用于 gilva 本身，不包括原作或译文的授权。
