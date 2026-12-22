# gilva

gilva 是一个 skill，用来把英文书和长文译成中文。skill 是写给 AI 的工作说明，安装在 AI 编程工具中。gilva 目前用于 [Claude Code](https://claude.com/claude-code)。

gilva 依据的翻译方法已用于翻译两本英文书。这套方法也根据译稿中发现的问题作了修订。

直接用 AI 翻译长篇内容，容易出现以下问题：

- **意思译错**：数字、单位、比例或指代对象有误。译文漏掉限定语，或加入原文没有的内容。不对照原文，很难发现这些错误。
- **术语和背景交代不清**：学科用语按日常字面义翻译。同一术语前后译法不一致。陌生的地名、族群名没有说明。读者需要另查资料才能看懂。
- **照搬英文句式**：定语过长，被动句过多，或沿用英文的分号。读者看不清前后的因果、转折关系。
- **用词抽象生硬**：原文写的是具体的动作和场景，译文却用抽象名词。原作的生动因此丢失。

针对这些问题，gilva 在翻译前判断原文所属的领域，并查找核心术语的规范译名。翻译后，gilva 安排两项检查。两项检查由没有参与翻译的 AI 分别完成：

- **审校**：对照原文检查译文，包括数字、单位、限定语、术语和句式。审校的 AI 看不到译者的理由，以免影响判断。
- **冷读**：只读中文，不看原文。冷读的 AI 标出不通顺、不清楚的地方，也标出缺少专业背景就难以理解的地方。

## 适用范围

gilva 适用于：

- 翻译整本书、书中的部分章节，或准备正式发表的长文
- 继续翻译尚未完成的书稿
- 检查已有的中文译稿
- 处理编辑的修改意见和排版后的校样

以下任务直接使用 AI 即可：

- 了解原文大意
- 翻译几句话或一封邮件

gilva 步骤较多，用量较高，不适合这类任务。

## 使用前须知

| 项目 | 要求或现状 |
|---|---|
| Claude Code | 需要安装并登录 |
| Python | 需要 3.8 或更高版本，用于记录进度、检查漏译和核对译稿 |
| 操作系统 | 仅在 macOS 上测试过。本文的命令也按 macOS 编写 |
| 原文格式 | 使用过 EPUB 和 Markdown（`.md`）。Word、PDF 等格式尚未测试 |
| 用量 | 篇幅越长，用量越高。431 个英文词的短文采用精简流程，约用 47 万 tokens。约 1,900 个英文词的教材采用完整流程，约用 120 万 tokens |
| 翻译授权 | 需要自行取得。gilva 只作提醒 |

token 是 AI 处理文字的计量单位。tokens 用量会计入 Claude 的使用额度或费用。建议先用一篇短文试用。

## 安装

以下命令都在“终端”中运行。终端是 macOS 自带的应用。

打开终端：

1. 按 Command + 空格。
2. 输入“终端”。
3. 按回车键。

运行命令：

1. 复制一条命令。
2. 把命令粘贴到终端。
3. 按回车键。

### 1. 检查 Python

```bash
python3 --version
```

如果版本号不低于 3.8，继续下一步。

如果终端提示找不到命令，或版本低于 3.8，先安装 Python：

1. 从 [Python 官网](https://www.python.org/downloads/)下载并安装 Python。
2. 重新打开终端。
3. 再次运行上面的命令。

### 2. 下载 gilva

以下两种方法任选一种。

**方法一：下载 ZIP 文件。**

1. 打开 [gilva 的 GitHub 页面](https://github.com/355ml/gilva)。
2. 依次点击 Code、Download ZIP。
3. 在“下载”文件夹中双击 ZIP 文件，得到 `gilva-main` 文件夹。如果浏览器已自动解压，跳过这一步。
4. 运行下面的命令。命令会把文件夹移到用户目录，并改名为 `gilva`：

   ```bash
   mv ~/Downloads/gilva-main ~/gilva
   ```

**方法二：使用 Git。** 如果已安装 Git，运行：

```bash
git clone https://github.com/355ml/gilva.git ~/gilva
```

### 3. 安装到 Claude Code

运行：

```bash
mkdir -p ~/.claude/skills && ln -sfn ~/gilva/skills/gilva ~/.claude/skills/gilva
```

安装后，不要移动或删除 `~/gilva` 文件夹。Claude Code 从这个文件夹读取 skill。

### 4. 确认安装成功

1. 如果安装前已经打开 Claude Code，先退出。
2. 在终端运行 `claude`，打开 Claude Code。
3. 输入 `/gilva`。

如果列表中出现 gilva，安装成功。

## 翻译第一篇短文

1. **新建项目文件夹。** 每本书或每篇文章使用一个单独的文件夹。不要把项目文件夹放在 `~/gilva` 中：

   ```bash
   mkdir -p ~/译稿/第一篇
   ```

2. **放入原文。** 运行下面的命令，在“访达”中打开项目文件夹。然后把原文文件放进去：

   ```bash
   open ~/译稿/第一篇
   ```

3. **在项目文件夹中打开 Claude Code：**

   ```bash
   cd ~/译稿/第一篇 && claude
   ```

4. **输入任务说明。** 写明原文的文件名、译文用途和授权情况。例如：

   > /gilva 把 essay.md 译成中文，准备发表在博客上，已取得作者授权。

5. **确认立项清单。** gilva 先阅读原文，判断所属领域，再上网查找术语的规范译名。然后，gilva 列出一份立项清单，并逐项给出建议。清单包括以下事项：

   - 目标读者
   - 核心术语的译法和出处
   - 标点和数字的写法
   - 交付格式等其他事项

   如果全部同意，回复“按建议来”。如果有不同意见，逐项说明。

   如果短文在约 5,500 个英文词以内，清单会建议采用精简流程。精简流程省去部分审校环节，用量较低。

6. **确认译稿。** gilva 完成翻译、审校和冷读后，会请你确认全文初稿。请在这一步提出对文风和译名的意见。

7. **查看结果。** 交付说明保存在项目文件夹中，文件名为 `交付说明.md`。交付说明列出省略的环节和尚未确定的事项。译稿没有固定的文件名。如果找不到译稿，在 Claude Code 中询问保存位置。

## 翻译整本书

准备工作与短文相同。不同的是，gilva 会先试译两章。你确认试译稿后，gilva 再翻译其余各章。图中橙色的两步需要你确认：

```mermaid
%%{init: {"flowchart": {"rankSpacing": 28}}}%%
flowchart TD
    accTitle: gilva 的翻译流程
    accDescr: 先读原文、定领域、查术语；确认立项清单后试译两章；确认试译稿后翻译其余各章，经审校、核验、修改、抽查和冷读，最后统稿并交付。

    domain[读原文、<br/>定领域、查术语] --> brief([你确认立项清单])
    brief --> trial[试译两章]
    trial --> sample([你确认试译稿])
    sample --> translate[翻译其余各章]
    translate --> review[审校、核验，<br/>修改后抽查]
    review --> coldread[冷读中文稿、<br/>修改]
    coldread --> unify[全书统稿]
    unify --> deliver[交付译稿<br/>和交付说明]

    classDef step fill:#ffffff,stroke:#687376,color:#2d3436
    classDef confirm fill:#fbe9e4,stroke:#e17055,stroke-width:2px,color:#2d3436
    class domain,trial,translate,review,coldread,unify,deliver step
    class brief,sample confirm
```

图中只列出主要步骤。gilva 逐章完成从审校到冷读的步骤。如果检查不通过，译文会退回修改。核验是指另一个 AI 对照原文，判断审校意见是否成立。

- **立项清单**：包括短文清单的全部内容，另外包括索引、图片、书名页和作者简介等事项的处理方式。
- **试译稿**：请在这一步提出对文风和译名的意见。其余各章的文风和译名以试译稿为准。

翻译过程中，有些事项需要你决定，例如书名。遇到这类事项时，gilva 会再次询问。

## 其他用法

**继续未完成的项目。** 进度保存在项目文件夹中，关闭 Claude Code 后不会丢失。在项目文件夹中重新打开 Claude Code，输入：

> /gilva 查看进度，继续翻译。

**只审校，不修改译文：**

> /gilva 只审校第三章，不要修改译文。

**只检查中文是否通顺：**

> /gilva 冷读这份中文稿，标出不通顺的地方。

## 更新与卸载

**更新。** 更新方法取决于你当初如何下载 gilva。

如果下载的是 ZIP 文件，先把旧的 `~/gilva` 文件夹移到废纸篓。然后重复安装的第 2 步。

如果使用 Git，运行：

```bash
git -C ~/gilva pull
```

**卸载。** 项目文件夹中的译稿不受影响。先运行下面的命令：

```bash
rm ~/.claude/skills/gilva
```

然后把 `~/gilva` 文件夹移到废纸篓。

## 其他信息

### 在 Codex 中使用

gilva 尚未在 Codex 中测试，建议先用一篇短文试用。前面提到的两本英文书是在 Codex 中翻译的，但当时翻译方法还没有整理成 skill。整理成 skill 之后，gilva 目前只在 Claude Code 中测试过。

安装时，把第 3 步的命令换成：

```bash
mkdir -p ~/.agents/skills && ln -sfn ~/gilva/skills/gilva ~/.agents/skills/gilva
```

使用时，在任务说明中写上 `$gilva`。

### 参与开发

- 入口文件：[SKILL.md](skills/gilva/SKILL.md)
- 各阶段的详细规则：[references](skills/gilva/references/)
- 脚本：[scripts](skills/gilva/scripts/)
- 其他测试和已有结果：[evals/README.md](evals/README.md)
- 历次改动：[CHANGELOG.md](CHANGELOG.md)

修改脚本后，运行回归测试：

```bash
python3 evals/test_scripts.py
```

### 许可证

gilva 采用 [MIT 许可证](LICENSE)。许可证只适用于 gilva 本身，不包括原作或译文的授权。
