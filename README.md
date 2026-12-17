# gilva

gilva 是一个用 AI 把英文书和长文译成中文的 skill，流程包括试译、翻译、审校、冷读和统稿。

直接让 AI 翻译一整章，可能出现两类问题。一类是漏掉 may、most 这样的限定语，或者同一个术语前后译法不同，不对照原文很难发现。另一类是句子意思没错，中文读起来却别扭。

gilva 分两步检查。先由没有参与翻译的 AI 对照原文审校，它看不到译者的理由，以免受其影响。再由没有见过原文的 AI 只读中文，标出不通顺、不清楚的地方，这一步叫“冷读”。

## 适合做什么

- 翻译整本书、其中几章，或者一篇要正式发表的长文
- 接着译一本译到一半的书
- 检查已有的中文译稿
- 处理编辑的修改意见和排版后的校样

如果只需要了解大意，或者翻译几句话、一封邮件，直接使用 AI 即可。gilva 步骤多、用量大，不适合这类任务。

## 开始之前

skill 是给 AI 用的一套工作说明，要装进 AI 编程工具里才能用。目前只在 [Claude Code](https://claude.com/claude-code) 里试过，请先装好并登录。

还需要 Python 3.8 或更新的版本。gilva 用它记录进度、检查漏译和核对成品，不需要另外安装 Python 的扩展包。在终端里运行下面的命令，确认显示的版本号不低于 3.8：

```bash
python3 --version
```

如果提示找不到命令，或者版本太旧，可以从 [Python 官网](https://www.python.org/downloads/)下载安装，也可以在 Claude Code 里输入“帮我安装 Python 3”，按提示操作。装好后重新打开终端，再运行一次上面的命令。

gilva 目前只在 macOS 上试用过，下面的命令也按 macOS 编写。

gilva 的用量较大。一篇 431 个英文词的短文用了约 47 万 tokens（AI 处理文字的计量单位，会计入你的额度或费用）；一节约 1,900 词的教材走完整流程，用了约 120 万。篇幅越长，用量越大，整本书的用量还没有实测过。建议先用一篇短文试用。

## 安装

1. 下载 gilva，两种方法选一种。

   **下载 ZIP**：在 [GitHub 页面](https://github.com/355ml/gilva)点 Code → Download ZIP，解压后得到 `gilva-main` 文件夹。把它移到用户目录，改名为 `gilva`，再进入这个文件夹：

   ```bash
   mv ~/Downloads/gilva-main ~/gilva && cd ~/gilva
   ```

   **使用 Git**（已经安装 Git 的话）：

   ```bash
   git clone https://github.com/355ml/gilva.git ~/gilva && cd ~/gilva
   ```

2. 把 skill 链接到 Claude Code 的 skill 目录：

   ```bash
   mkdir -p ~/.claude/skills && ln -s "$(pwd)/skills/gilva" ~/.claude/skills/gilva
   ```

3. 重新打开 Claude Code，输入 `/gilva`。列表里出现 gilva，说明安装成功。

第 2 步建立的是指向下载文件夹的链接，安装后请不要移动或删除该文件夹。

- **更新**：用 ZIP 安装的，先删除旧的 `~/gilva` 文件夹，再重做第 1 步；用 Git 安装的，在 `~/gilva` 里运行 `git pull`。
- **卸载**：运行 `rm ~/.claude/skills/gilva`，然后可以删除 `~/gilva` 文件夹。

## 译第一篇

1. 为要译的书或文章新建一个文件夹，放在 gilva 文件夹之外：

   ```bash
   mkdir -p ~/译稿/第一篇
   ```

2. 把原文文件放进这个文件夹。目前只试过 Markdown 格式（`.md`），EPUB、Word、PDF 等格式还没有试过。

3. 在这个文件夹里打开 Claude Code：

   ```bash
   cd ~/译稿/第一篇 && claude
   ```

4. 输入任务说明，写清原文文件、译文用途和授权情况。例如：

   > /gilva 把 essay.md 译成中文，准备发表在博客上，已取得作者授权。

整本书的流程如下，橙色的两步需要你确认：

```mermaid
%%{init: {"flowchart": {"rankSpacing": 28}}}%%
flowchart TD
    accTitle: gilva 的翻译流程
    accDescr: 先确认立项清单，再试译两章；确认试译稿后，翻译其余各章，经审校、冷读和修改，最后统稿并交付。

    brief([你确认立项清单]) --> trial[试译两章]
    trial --> sample([你确认试译稿])
    sample --> translate[翻译其余各章]
    translate --> review[对照原文审校、修改]
    review --> coldread[冷读中文稿、修改]
    coldread --> unify[全书统稿]
    unify --> deliver[交付译稿和交付说明]

    classDef step fill:#ffffff,stroke:#687376,color:#2d3436
    classDef confirm fill:#fbe9e4,stroke:#e17055,stroke-width:2px,color:#2d3436
    class trial,translate,review,coldread,unify,deliver step
    class brief,sample confirm
```

两次确认的内容如下：

1. **确认立项清单。** 清单列出目标读者、核心术语的译法、标点和数字的写法、交付格式（Word 稿或电子书）等事项，每项都附有建议。全部同意，回复“按建议来”；有不同意见，逐项说明即可。同时需要确认是否已取得翻译授权。
2. **确认试译稿。** 整本书先试译两章，后面的章节以此为准，所以文风和译名的意见请在这一步提出。全文只有一两章的，试译稿就是全文初稿。

确认之后，gilva 会依次翻译、审校和修改，遇到书名等需要你决定的事项时再询问。完成后交付成品和一份交付说明，说明中列出省略的环节和尚未确定的事项。

约 5,500 个英文词以内的短文，立项清单会建议采用精简流程，省去部分审校环节，用量也较小。

## 继续未完成的项目

进度保存在书的文件夹里，关闭 Claude Code 不会丢失。下次在同一个文件夹里打开 Claude Code，输入：

> /gilva 查看进度，继续翻译。

也可以只做其中一步：

> /gilva 只审校第三章，不要修改译文。

> /gilva 冷读这份中文稿，标出不通顺的地方。

## 翻译授权

翻译授权需要自行取得，gilva 只作提醒。

## Codex（尚未测试）

gilva 目前按 Claude Code 编写和试用。Codex 也能安装 skill，但 gilva 能否在 Codex 里完成翻译，还没有测试过，暂不建议用于正式翻译。

如果想自行尝试，把安装的第 2 步换成下面的命令，再在任务说明里写上 `$gilva`：

```bash
mkdir -p ~/.agents/skills && ln -s "$(pwd)/skills/gilva" ~/.agents/skills/gilva
```

## 参与开发

入口文件是 [SKILL.md](skills/gilva/SKILL.md)；各阶段的详细规则在 [references](skills/gilva/references/)，脚本在 [scripts](skills/gilva/scripts/)。修改脚本后，运行 `python3 evals/test_scripts.py` 做回归测试。其他测试和已有结果见 [evals/README.md](evals/README.md)，历次改动见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

gilva 采用 [MIT 许可证](LICENSE)。许可证只适用于 gilva 本身，译文能否发布取决于原作的授权。
