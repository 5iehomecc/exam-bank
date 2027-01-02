# 试卷解析 · 题库应用与试卷解析工具链

> 本仓库包含两大部分，本文件是唯一总入口：
> 1. **题库检索网页应用**（`serve.ps1` / `启动题库.bat` / `index.html` / `questions.json`）：本地只读检索已拆试题，见下方**第一部分**。
> 2. **试卷解析流水线与工具链**（`试题题库/解析规则/`）：OCR 底稿 → 格式化定稿 → 拆题解析 → 七闸门 → 归档索引，见**第二部分**。
>
> 规则细节以《【Rules-数理化试卷】》为准，本 README 只做导航与操作摘要；专题手册（如 pdf2md 拆卷）放在对应工具目录。

## 文档目录

**第一部分 · 题库检索网页应用（v2.14.1）**：界面预览、启动与常用参数、换题库 / 分享、文件说明、界面功能、数据更新、已知情况、技术备注、版本号怎么改。

**第二部分 · 试卷解析工作流与工具链（`试题题库/解析规则/`）**

- 2.1 目录总览与文件清单（规则 / 知识点体系 / 技能 / 提取技能 / tools）
- 2.2 标准工作流（A 格式化定稿 → B 拆题解析；收藏汇总类）
- 2.3 命名规则（题目 ID / 图片配图 / tags）
- 2.4 几何配图工作流要点（geo-figure）
- 2.5 硬性红线
- 2.6 运行环境与云盘副本
- 2.7 工具集总览（`tools/` 22 个根脚本、校验链、备份、缓存、版本回滚）
- 2.8 OCR 云 API 详细说明（`tools/ocr/`：快速开始、参数、模型选型、配额、clean_ocr、人机分工、二期）
- 2.9 PDF 直读拆卷与 `tools/pdf2md/`（8 个脚本＋示例 JSON、六阶段流程、操作手册）
- 2.10 规则 / 技能 / 知识点索引
- 2.11 工具变更记录

---

> 以下为**第一部分：题库检索网页应用**（原 README，版本随 `VERSION` 同步为 v2.14.1；索引规模以最新 `questions.json` 为准）。

## 一、题库检索网页应用（serve.ps1 / 启动题库.bat，v2.14.1）

本地只读的习题试卷库，覆盖小学、中学（初中 / 高中）等学段。数据来自本应用目录下
`试题题库\` 中已拆分的独立试题 md，**不改动、不移动任何源文件**。

整个应用跑在 **Windows 自带的 PowerShell 5.1** 上，**不需要安装 Python，也不需要任何第三方依赖**：
索引构建和本地服务都是 PowerShell 脚本。

### 界面预览

> 本地运行 `serve.ps1` 后在浏览器打开（默认 `http://127.0.0.1:8787`，端口被占用时自动顺延）。以下为实际界面截图（界面自 v2.10.x 起未变）。

**主界面**：学科 / 年级 / 题型 / 知识点树多维筛选，题目卡片带原题与答案 PDF 入口。

![主界面](docs/screenshots/01-main.png)

**历年作文库**：真题 / 练习一键切换，学科、年级、年份联动筛选；左侧作文清单，右侧题干与范文解析，可导出当前筛选为 Markdown。

![历年作文库](docs/screenshots/02-essay-library.png)

**作文筛选联动**：选定学科后，年份只保留该学科下确实有结果的选项，零计数的来源自动置灰，避免“chip 有数字、列表却为空”。

![作文筛选联动](docs/screenshots/03-essay-filters.png)

**全部 PDF 库**：203 个 PDF 按学科 / 类型（原题 / 含答案 / 答案）筛选，支持内嵌预览与新窗口打开。

![全部 PDF 库](docs/screenshots/04-pdf-library.png)

**题目详情**：题干、配图、答案与解析 callout，以及原题 / 答案 PDF 内嵌面板。

![题目详情](docs/screenshots/05-question-detail.png)

### 怎么用

1. **双击 `启动题库.bat`**（只有这一个 bat，启动和停止都在里面）。
   - 第一次打开：弹框让你选「装试题的那一层」文件夹（名字随意），选完自动记住并直接打开网页；
   - 以后打开：先问一句 `上次的题库：D:\…\12-试卷解析　[回车/Y 打开 · N 换一个]`，
     **5 秒不操作就自动用上次的**，等于还是一键；
   - 上次的路径找不到题了（库被挪走/改名）：不静默打开，直接转成弹框重新选；
   - 选到的文件夹里没有拆好的试题（`*-Q*.md`）：**不会自动继续**，只接受按 `R` 重新选或按 `Q` 退出，
     不合格的路径不会写进 config；
   - 换过题库后会自动重建索引（比对索引里记录的来源路径），不会出现「路径是新的、题目是旧的」。
2. 打开后会自动建索引、起服务、开浏览器；页面头部有一枚 `题库路径 <绝对路径>`，点一下可复制。
3. 浏览器地址：`http://127.0.0.1:8787`（8787 被占用时自动顺延到 8788、8789…，
   顺延时以命令行窗口里打印的地址为准）。
4. **关掉浏览器里的题库页面，服务会在 8 秒后自动退出**，命令行窗口也会自己消失。
   只有一套脚本，不需要再单独点停止。
   （兜底：300 秒无心跳自动退出；按 Ctrl+C 也能立即结束。）

命令行等价写法（PowerShell 里执行）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\serve.ps1
```

常用参数（**命令行优先于 config.json**）：

| 参数 | 作用 |
|---|---|
| `-Port 8790` | 指定起始端口 |
| `-NoOpen` | 不自动打开浏览器 |
| `-Rebuild` | 强制重建索引 |
| `-IdleExit 0` | 关闭「无心跳自动退出」兜底 |
| `-NoPrompt` | 跳过「用上次的题库吗」这一问，直接用 config |
| `-NoPick` | 禁止弹选择框（脚本/自动化场合），路径不可用时直接退出 |
| `-Version` | 只打印版本号 |
| `-Vault` / `-Sub` | 临时指定题库根与试卷解析子目录（给了就不交互、也不写 config） |

### 换题库 / 分享给别人

**文件夹名字可以随便起**，不需要叫「试卷解析」。程序判断标准是「这一层里有没有拆好的 `*-Q*.md`」，
所以 `12-试卷解析`、`我的数学题库`、`题库` 都能用。换题库的办法：

| 方式 | 怎么做 | 适合谁 |
|---|---|---|
| 启动时换（最简单） | 双击 `启动题库.bat`，在提示处按 **N**，就会弹框重新选 | 换库、库搬了位置 |
| 手填配置 | 改 `config.json`：`vault` 填库根目录（可相对本程序目录），`sub` 填那个文件夹名（原名） | 想批量搭多份环境 |
| 自动探测 | 没有 config 时：读 `%APPDATA%\obsidian\obsidian.json` 里登记的库，<br>先找名字带「试卷解析」的子目录，找不到再找「里面有 `*-Q*.md`」的子目录，<br>找到就问一句「用它吗」 | 分享给别人的第一落点 |

说明几点：

- 选中文件夹后程序会自动拆成 `vault`（父目录）+ `sub`（文件夹原名）写进 config，
  页面头部会显示本次实际读取的路径，点一下可复制，方便确认到底读的是哪个库。
- `vault` 支持手填**相对路径**（相对本程序目录）：程序在库根下一层时写 `"vault": ".."`，
  下两层写 `"vault": "..\.."`；这样整个库搬到哪里都不用改，也不会把本机盘符 / 用户目录带进仓库。
- 选了取消：已有可用配置就沿用上次的（只提示一句，不再追问）；第一次用且没配置则提示无法启动并退出。
- `port` / `idleExit`：起始端口、无心跳多少秒后自动退出，可省略（默认 8787 / 300）。
- 手改 config 写错（指向没有 `*-Q*.md` 的文件夹）时，启动会直接拒绝并让你重新选，不会带着空库跑。
- 给别人用：整个文件夹发过去或推到 GitHub，对方解压后双击 `启动题库.bat`，第一次会自己弹框让选题库层并自动生成本机 `config.json`；
  `config.json` 是本机配置（含相对路径、端口、空闲退出等），已加入 `.gitignore`、**不随仓库入库**，仓库另附 `config.example.json` 模板供参考。

### 文件说明

| 文件 | 作用 |
|---|---|
| `VERSION` | 版本号唯一来源，页面徽标、索引 meta、启动横幅都读它 |
| `CHANGELOG.md` | 版本变更记录 |
| `LICENSE` | MIT 许可 |
| `.gitattributes` | 换行约定：`.bat` 强制 CRLF（保证 clone 下来能直接双击）、前端与 JSON 用 LF |
| `config.json` | **本机题库路径配置**（vault / sub / port / idleExit）；vault 用相对程序目录的路径，不含本机绝对路径；已被 `.gitignore` 忽略、不入库，首次启动自动生成 |
| `config.example.json` | 配置模板（随仓库入库），新克隆可复制为 `config.json` 后按本机路径修改 |
| `.gitignore` | 忽略本机 `config.json`、`__pycache__/`、`*.pyc` 与本地 `*.bak-*` 备份；`questions.json` 是可再生的索引产物（当前随版本提交，克隆后可直接运行） |
| `启动题库.bat` | 唯一的入口 bat：启动服务；首次/换库时在里面选题库文件夹，关页面自动停 |
| `serve.ps1` | 本地只读服务：启动引导（选择题库文件夹、确认上次路径）、页面、`/api/questions`、`/api/meta`（版本/库名/路径）、`/api/ping`（心跳）、`/vault/`（只开放题库那一层）、`/assets/` |
| `lib.ps1` | 索引核心逻辑 + 配置读写 + 文件夹选择框：扫描试题 md 的 frontmatter，推导年级/学科/题型，解析知识点体系文件，生成 `questions.json`；并从语文/英语整卷 MD 派生作文索引 `essays`（不拆题、不改源文件） |
| `build-index.ps1` | 只建索引的命令行入口（同样读 `config.json`） |
| `index.html` | 单页前端（三栏 + 全部 PDF 库 / 历年作文库弹窗） |
| `questions.json` | 索引产物，可随时重建，不需要手工编辑 |
| `assets/` | `marked.min.js` + `tex-svg.js`，公式与 Markdown 本地离线渲染 |
| `旧版-python（已停用）/` | 早先的 `index.py` / `serve.py`，仅留档，脚本不再调用 |

### 界面能做什么

- **左栏**：学科、年级、上/下册、题型、试卷来源、知识点树。
  知识点树按「学科 → 教材册次 → 章 → 知识点」四级展开，后面数字是题量；
  知识点体系文件里没有的条目会落在「未归入知识点体系 / 待归类」，不会丢。
- **左栏收起**：头部左上角的 ◧ 按钮（或 `Ctrl+B`）可收起筛选栏。收起后中栏让位给右栏，
  题目预览与配图明显变宽（1680 窗口实测 710px → 957px，1920 窗口约 826px → 1100px），
  状态会记住，适合专注看一道题。再点一次（或再按 `Ctrl+B`）恢复。
- **中栏**：题目卡片。搜索命中的关键词会高亮，卡片左侧 ★ 可收藏到选题夹。
- **右栏**：完整题干、配图、解析。解析默认折叠，点一下展开，也可一键全展开。
- **配图悬浮窗**：单击右栏配图弹出独立悬浮窗，可拖动标题栏移动、拖右下角改尺寸、以图片中心为锚滚轮缩放（25%–600%），多图并存并自动错开；主页面的题干与解答始终保持可见，双击复位、✕ 或 Esc 关闭。
- **原题 / 答案 PDF**：题详情头部按「同卷目录」精准挂「原题 PDF / 原题+答案 PDF / 答案 PDF」按钮（学科根目录散题不跨目录误挂），点击在题目上方内嵌展开（iframe），多份 PDF 可标签切换，也可「新窗口打开」兜底；左栏「仅看有 PDF」按题目是否有真实关联 PDF 过滤。
- **全部 PDF 库**：左栏「📚 全部 PDF 库」列出题库层全部 PDF（含答案版与独立答案册，共 203 个），支持学科/类型筛选、文件名搜索、iframe 预览与新窗口打开，方便浏览未拆题整卷（语文/英语等）与答案版。
- **历年作文库**：左栏「✍️ 历年作文库」把语文/英语整卷里的作文、书面表达汇总成清单（不拆原卷、不改源文件）。共 54 篇（真题 40：语文 13、英语 27；练习复习 14：英语），可按学科、年级、年份、来源（真题 / 全部 / 练习复习）筛选并搜索题目、考点与卷名；右侧看题干、考点与范文解析，可在 Obsidian 打开源 MD、复制源路径，或把当前筛选结果导出为 Markdown 清单。
- **选题夹**：「只看收藏」筛出收藏题，「导出 MD」把这批题连同解析导出成一份 Markdown。
- **色彩方案**：头部右侧的配色按钮，可在「青瓷 / 纸墨 / 纯白」之间切换（默认青瓷），选择会记在本机浏览器里；
  想直接指定可用 `?theme=celadon|paper|white`。
- **题库路径**：头部徽标旁边常驻一枚 `题库路径 D:\…\12-试卷解析`，显示本次实际读取的绝对路径（收起左栏也在），
  点一下可复制，方便确认「我到底打开的是哪个库」。

### 数据更新

新增/修改试题 md 后，重新双击 `启动题库.bat` 即可——`serve.ps1` 发现 `questions.json`
比最新的 md 旧会自动重建（3807 题规模全量约 20 秒；题量较小时更快）。也可单独执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build-index.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\build-index.ps1 -Version
```

当前索引规模（meta v2.14.1）：3807 题 / 149 套试卷 / 202 个知识点，跳过 0；另有 54 篇语英作文 / 书面表达（真题 40：语文 13、英语 27；练习 14：英语）；`questions.json` 约 10.11 MB（含 203 个 PDF 的全量索引）。

### 已知情况

- 8 个知识点用的是旧版章节号（如 `15-1 平方差公式`），在 2024 版知识点体系文件里对不上，
  目前统一挂在「待归类」（按章节号排序）。修知识点体系或统一章节号后会自动归位。

### 技术备注

- 服务用 `System.Net.Sockets.TcpListener` 手写 HTTP/1.1（短连接，`Connection: close`），
  避开 `HttpListener` 需要 URLACL 授权的问题；只监听 `127.0.0.1`。
- 端口顺延用「直接 `Start()` 试绑」：绑不上就换下一个，绑上就是你的。
  不用「先探测再绑定」（Windows 上两者之间仍可能被别的进程抢走）。
- **`/vault/` 只开放题库那一层**（`config.json` 里的 `sub` 目录），且只放行
  `.md` 与图片 / `.pdf`；其它路径 403，其它类型 403。页面只会读这一层里的试题与配图，
  库里的私人笔记、`.obsidian/` 配置不会因为这个服务被读到。
- 题型判定只看「第一个 `> [!question]` 之前的题干」，不看解析里有没有 `A.`，也不截断题干
  （长题干里的填空下划线必须算进去）。
- `lib.ps1` / `build-index.ps1` / `serve.ps1` 都以 **UTF-8 带 BOM** 保存——Windows PowerShell 5.1
  读无 BOM 的 `.ps1` 会把中文当 ANSI 解码。`questions.json` 必须无 BOM，否则前端 `JSON.parse` 会崩。

### 版本号怎么改

只改 `VERSION` 文件一行，然后在 `CHANGELOG.md` 记一条。`/api/meta`、启动横幅、`serve.ps1 -Version`、
`build-index.ps1 -Version` 在重启/重跑后读取新版本；页面徽标读的是 `questions.json` 的 `meta.version`，
改完 `VERSION` 需再跑一次 `build-index.ps1` 重建索引（或重启服务让其在索引过期时自动重建）才会刷新。

---

## 二、试卷解析工作流与工具链（`试题题库/解析规则/`）

> 本目录是 Obsidian 知识库 `12-试卷解析` 的**规则与工具区**：存放格式化 / 解析规则、知识点标准库、技能摘要、提取技能与工具脚本，**不放试卷源文件**。待处理试卷先暂放 `试题题库/【待处理】/` 根目录（gitignore 不入库）；**收到明确指令后开工**，在 `【待处理】/<卷名>/` 建 2 层试卷文件夹放定稿产物，纯过程件归 `【临时工作区】/<卷名>/`；用户确认后按学科归档到 `试题题库/初中数学/初中物理/初中化学/初中小四门/初中英语/初中语文/`（数理化拆题建卷夹，语英不拆题、MD/PDF 平铺在对应学科目录根）。

### 2.1 目录总览与文件清单

```
12-试卷解析\                        ← git 仓库根 / 本地题库检索网页应用（PowerShell，见第一部分）
├── index.html / serve.ps1 / lib.ps1 / build-index.ps1 / questions.json …
└── 试题题库\
    ├── 【待处理】\                   ← 临时区（gitignore 不入库）
    │   ├── <卷名>\                  ← 试卷文件夹（定稿产物位，2 层：源 PDF/Word/MD + Q MD + 题干图 + FIG）
    │   └── 【临时工作区】\<卷名>\    ← 纯过程件（底稿/候选中间预览图/一次性脚本/卷内备份/交付包 zip；同步后送回收站）
    ├── 初中数学\  初中物理\  初中化学\  初中小四门\  初中英语\  初中语文\
    │                                 ← 已归档：数理化卷夹（Q 文件+配图+源 PDF）；语英整卷 MD/PDF 平铺在学科根
    └── 解析规则\                     ← 本目录：规则 + 知识点库 + 提取技能 + tools（不含试卷）
        ├── 【Rules-数理化试卷】.md   ← 数理化唯一依据（含 4.8.3 全卷解析 SOP v1.0）
        ├── 【Rules-语英试卷】.md     ← 语文 / 英语
        ├── 【Rules-微信收藏笔记】.md ← 收藏汇总类文章
        ├── 【初中*知识点体系-*.md】  ← 5 个学科考点锚点库（不可改写）
        ├── 【Skill-试卷格式化解析】.md ← 格式化+解析合并技能摘要（C 盘生效指针指向本正本）
        ├── 菁优网/组卷网/出卷网试卷提取格式化\  ← 三站提取技能副本（SKILL.md + references + scripts）
        └── tools\
            ├── check_callout.py / verify_imgs.py / check_label_clearance.py …（22 个根脚本，见 2.7）
            ├── ocr\                 ← PaddleOCR 云 API 流水线（见 2.8）
            └── pdf2md\               ← 扫描卷 PDF 直读拆卷脚本 +《PDF直读拆卷-操作手册》（见 2.9）
```

#### 2.1.1 规则文件（格式化 / 解析的唯一依据，改动需谨慎）

| 文件 | 适用学科 | 内容 |
|---|---|---|
| `【Rules-数理化试卷】.md` | 数学、物理、化学 | 公式 / 圈数 / 空格等排版规范；格式化规则；解析 callout 结构；拆题流程；ID 与图片命名；几何配图工作流与验证清单；**4.8.3 全卷解析标准作业流程 v1.0** |
| `【Rules-语英试卷】.md` | 语文、英语 | 填空线、选项分行、对话格式、圈数；解析与拆题规则；学科专属要求（作文每题完整范文） |
| `【Rules-微信收藏笔记】.md` | 全学科 | 微信收藏·知识点汇总文章整理：抓取解析、图片分类、长页裁剪匹配题干、体系锚点挂接、单篇 MD + 同目录配图与终检清单（不拆题、不进题库索引） |

#### 2.1.2 知识点标准库（考点锚点来源，不可改写）

`【初中数学知识点体系-人教版】.md`、`【初中物理知识点体系-北师大版】.md`、`【初中化学知识点体系-人教版】.md`、`【初中英语知识点体系-人教版】.md`、`【初中语文知识点体系-人教版】.md`。Q 文件 `knowledge` 字段与【考点】双链的锚点必须与其 `#### ` 标题**逐字一致**。

#### 2.1.3 技能摘要与提取技能

| 文件 / 文件夹 | 说明 |
|---|---|
| `【Skill-试卷格式化解析】.md` | 数理化「格式化 + 解析拆题」合并技能摘要：阶段 A 六项格式化（题号、公式、圈号、选项分行、填空线、独立数字/字母，含物理 / 化学符号分支）；阶段 B 四段 callout 与拆题流程。C 盘 `.agents\skills\试卷格式化解析\SKILL.md` 为会话加载指针，正本在本仓库，两处保持同步 |
| `菁优网试卷提取格式化/` | 菁优网分享卷提取技能副本：`SKILL.md`、`references/dom-and-gating.md`、`references/output-format.md`、`scripts/jyeoo_html_to_md.js` |
| `组卷网试卷提取格式化/` | 组卷网（zujuan.xkw.com）提取技能副本：`SKILL.md`、`references/dom-and-gating.md`、`references/output-format.md`、`scripts/zujuan_html_to_md.js` |
| `出卷网试卷提取格式化/` | 出卷网（chujuan.cn，21cnjy 后端）提取技能副本：`SKILL.md`、`references/dom-and-gating.md`、`references/output-format.md`、`scripts/chujuan_html_to_md.js` |
| `tools/` | 校验 / 批修 / 几何 / OCR / PDF 直读脚本，详见 2.7–2.9 |

### 2.2 标准工作流

> 两个阶段必须分开：**先格式化 → 用户审核通过 → 再拆题解析**。解析阶段不得回头修改源试卷 MD。完整 SOP 以《【Rules-数理化试卷】》**4.8.3 全卷解析标准作业流程 v1.0** 为准（A 阶段 8 步、B 阶段交付前检查清单、C 效率计时、D 暂缓项）。

#### 阶段 A：识别提取 → 格式化（产出源试卷 MD）

1. **获取题干**
   - 菁优网 / 组卷网 / 出卷网分享链接：走对应 `*试卷提取格式化` 技能——浏览器打开页面 → 判定答案 / 解析门禁 → DOM 结构化提取 → 转换器生成中间稿 → 人工按规则复核。
   - PDF / 图片：扫描件走 `tools/ocr/` 云 OCR 出底稿（见 2.8）；**纯扫描 PDF 也可走 `tools/pdf2md/` 直读拆卷**（不经整卷 OCR，见 2.9）；有文本层 PDF 直接取文本层并跑 `fidelity_text.py`。
2. **落盘**：阶段 A 源 MD 放 `试题题库/【待处理】/`（临时投放区，gitignore 不入库），文件名 `{年级}-{学科}-{试卷名}-{YYYYMMDD}.md`；frontmatter 含创建时间、来源、类型、`tags: [年级+学科]`。
3. **六项格式化**（Rules 第二章 / 技能摘要阶段 A）：题号 `数字、`→`数字. `；公式 `$...$`（内侧无空格、外侧留空格，连续表达式整体包裹）；圈数 ①②③ 逐个 `$①$` 包裹；选择题选项每项独占一行、空行隔开；填空线 `___` 两侧各一空格（后接标点留一空格，如 `___ ．`）；独立数字前后空格、独立字母 / 变量 `$` 包裹（理工类带符号单位整体包入 `$40m$`，中文量词数字单独包并留空格 `$40$ 个`）。
4. **机械校验**：题数=配图数、0 HTML 残留、0 裸圈数、0 非法填空线、无 callout、无本地图引用；忠实度 `fidelity_check.py`（扫描件 `cov_md≥0.95`）/ `fidelity_text.py`（文本层 `--th 0.98`）。
5. **交用户审核**，通过后才进入阶段 B。

#### 阶段 B：拆题解析（审核通过后执行）

1. **建试卷文件夹、移源文件**：开工先在 `试题题库/【待处理】/<卷名>/` 建 2 层试卷文件夹（数理化），把源 PDF/Word/MD 从 `【待处理】/` 根**一并移入**；定稿在该文件夹内完成并跑闸门，**用户确认后**才整体归档到 `试题题库/<学科>/`。语文 / 英语不建文件夹，源 MD/PDF 待确认后平铺到 `试题题库/<学科>/` 根。源 MD 全程不得修改。
2. **逐题拆成独立 Q 文件**：文件名 `{ID}.md`；frontmatter 含 `id`（与文件名一致）、`source`（双链指向源卷对应题号锚点）、`knowledge`（纯文本知识点数组，锚点与体系文件逐字一致）、`tags`（年级+学科）。正文原题干原样保留；解析写在 `> [!question]-` callout 内，四段：**【答案】【考点】【解析】【易错点】**。
3. **图片本地化**：题干网络图片下载到试卷文件夹（与 Q 文件同目录，**禁止子文件夹**），命名 `{题目ID}-P{序号}.扩展名`，每题从 P01 重新编号；Q 文件内引用换本地路径；源 MD 图片保持网络链接不动。
4. **几何配图**（涉及辅助线的几何题走 geo-figure 流程，见 2.4）：`{题目ID}-FIG01.svg` 同目录，callout 内【解析】末尾、【易错点】前引用 `![解题配图|600]({题目ID}-FIG01.svg)`。
5. **终检七闸门**：`check_callout.py`（callout 结构）→ `verify_imgs.py`（图片对账）→ `check_label_clearance.py`（SVG 标签避让）→ `check_geo_fig.py`（几何 FIG 角弧/直角/归属）→ `pdf2md/pdf2md_verify.py`（`$`/填空线/圈号/`$$`）→ `check_answers.py`（答案字段空值/选择项/占位体检）→ `check_frontmatter.py`（元数据 id/知识点/标签体检）；忠实度用 `fidelity_*`；最后 `python tools\verify_imgs.py --vol <试卷文件夹>`，`待修` 必须为 0。索引与磁盘一致性另跑 `check_index.py` 对账。
6. **索引重建**：确认整卷已在 `试题题库/<学科>/`（数理化卷夹 / 语英学科根），重建 `questions.json` 索引（`build-index.ps1`）；`【待处理】/` 为 gitignore 临时区，不进索引。

> **题干图清晰度闸门**：题干配图清晰的扫描卷，直接裁剪原图（四边留白、去水印）保留 JPG/PNG；**模糊失真卷由 AI 判断并给出 SVG 重绘建议，经用户确认后才重绘**，重绘 SVG 须几何同构并交人工目检。

#### 收藏汇总类（微信公众号 / 收藏链接）

链接是知识点汇总、模型讲解、公式汇编等单篇文章时，不走拆题流程，按 `【Rules-微信收藏笔记】.md` 执行：抓取 HTML 与全量图清单 → 图片分类目检 → 长页按题干-题图-解答裁剪 → 单篇 MD（frontmatter 挂体系锚点、公式 LaTeX 化、图本地相对路径）→ 终检后归档到上级对应学科文件夹。不拆 Q 文件、不生成 FIG 配图、不进题库检索索引。

### 2.3 命名规则

#### 2.3.1 题目 ID

```
{科目}-{年级}-{日期}-{当日序号}-Q{题号}
例：MAT-7-2-20260730-001-Q01
```

| 字段 | 说明 |
|---|---|
| 科目 | MAT 数学 / CHI 语文 / ENG 英语 / PHY 物理 / CHE 化学；单独几何专题用 `GEO` 前缀 |
| 年级 | 7-1 七上 / 7-2 七下 / 8-1 八上 / 8-2 八下 / 9-1 九上 / 9-Q 九全 |
| 日期 | `YYYYMMDD`；文件名仅有年月时补 `01` |
| 当日序号 | 当天该科目第几份，3 位 |
| 题号 | Q01 起 2 位连续编号，与源卷 `1. 2. 3.` 一一对应 |

#### 2.3.2 图片与配图

- 原图：`{题目ID}-P01.png/jpg/svg`（每题 P 序号独立从 01 开始）
- 解题配图：`{题目ID}-FIG01.svg`（FIG 序号与 P 序号相互独立）
- 均与 Q 文件同目录，无子文件夹；PNG 预览只留临时目录，不进知识库。

#### 2.3.3 tags 格式

统一 `年级+学科`：`七上数学`、`八上物理`、`九全物理` 等。

### 2.4 几何配图工作流要点（geo-figure）

1. **先写文字解析**，明确辅助线作法与辅助点字母；
2. **临时目录解坐标**：numpy 求精确坐标，不估点；先读原卷 P 图确定方位，构图不得翻转 / 旋转（保持手性）；
3. **画图**：主图黑色实线 `#000` 线宽 1.8（线条可略粗、标签字号略大，按用户反馈微调）；辅助线 / 辅助圆紫色虚线 `#9b59b6`；区域填充浅蓝 `#d7e6f8`；关键结论线段加粗着色；直角标记、角弧克制使用；
4. **数值自校验（强制）**：Report 逐条打印等长 / 垂直 / 共线 / 角度关系，全部 PASS 才导图；
5. **导出 SVG** 到试卷文件夹，Q 文件内带宽度引用；
6. **瑕疵自检（强制，数值校验查不出，必须对照 PNG 目检）**：
   - 每个直角标记 / 角弧的两条边都落在已画线段上，无悬空边；
   - 垂足 / 交点在主线延长线上时，主线延长段必须补画；
   - 原卷已有线段被标记引用时按原样式补全；
   - 方位与原卷一致：各点上下左右、关键线水平 / 竖直姿态、钝锐角开口朝向；
   - 标签贴近端点（偏移 0.08~0.12）、不压线段、不互相遮挡；**端点字母用粗体、字号偏大并尽量避开线段贯穿**；角度数值用常规字重；**角数字（∠1/∠2 等）置于角弧外侧空白处，不得与角弧线叠加或被弧包围**。
7. **几何同构与初始态（硬性）**：重绘须对照原图复核点位、线段、方位，几何同构；初始态不预画待补辅助线；原卷有图注的重绘图必须带图注（图注随图）；`set_aspect("equal")` 必写、图幅比例正常不压扁。

### 2.5 硬性红线（历次返工沉淀）

- **源试卷 MD 不得修改**：无 callout、图片不换本地路径；所有解析只写在独立 Q 文件。
- **无子文件夹**：图片、SVG 与 Q 文件同目录。
- **无 HTML 残留**：`<div>/<img>/<table>/<center>/<sub>/<sup>/<br>` 全部转为 Markdown。
- **门禁不编造**：答案 / 解析 / 考点在公开预览不可见时如实标注，不推测、不编造。
- **逐字忠于原卷题干**：禁止概括改写；疑似原卷笔误只列【待确认】，不得自行更正。
- **配图必须对照原图复核**：交付前逐张对照 P01 清单——各点在边上的位置与分段比例、所有连线（含内部三角形边、高、中线、辅助线）是否齐全、方位 / 手性不得翻转旋转；不能只靠数值自校验通过就出图。
- **解析中出现的每个垂足 / 辅助点**（"过 X 作 XY⊥…于 Z"）必须在图上有：Z 点、辅助虚线、直角标记三件套。
- **知识点锚点**：`knowledge` 为纯文本，无 `[[...]]`、无加粗；与体系文件 `#### ` 标题逐字一致。
- **题干图清晰度闸门**：清晰卷裁剪原图；模糊卷由 AI 建议、用户确认后才 SVG 重绘并人工审核，不擅自把题干截图替换成重绘图。
- **未获"同步"不提交**：所有改动先在本地验证，用户明确说"同步"后才按 conventional commits 分组 `git add` 提交（禁 `git add -A`、不 amend、不 force push main）。

### 2.6 运行环境与云盘副本

| 项 | 说明 |
|---|---|
| Python（科学计算栈） | 带 numpy 2.5.5 / Pillow 13.0.0 / matplotlib 3.11.2 / PyMuPDF 2.2 / cv2 的是**专用 runtime**；命令行默认 `python` 可能落到干净环境（无上述包，import 报 `ModuleNotFoundError`）。专用解释器当前路径：`C:\Users\LSSTUDIO\AppData\Local\Doubao\User Data\sandbox_runtime\bases\ca52cca8393ceb2a8741a52854fa7fa0\python\python.exe`；base 哈希随运行时版本可能变化，探测法见下「Python runtime 选择」。纯标准库闸门（答案 / 前置 / 索引等）干净环境也能跑；缺栈兜底：`uv run --python 3.12 --with numpy --with matplotlib python <脚本>.py`（出 SVG 只需 numpy，PNG 预览才需 matplotlib） |
| 工具目录 | `tools\`（22 个根脚本，见 2.7）、`tools\ocr\`（云 OCR，见 2.8）、`tools\pdf2md\`（PDF 直读，见 2.9）；几何库 `tools\geo.py` 为留档副本，运行时实际调用 geo-figure skill 副本 `C:\Users\LSSTUDIO\.claude\skills\geo-figure\scripts\geo.py`，更新需两处同步 |
| Node | v22，运行 `scripts/jyeoo_html_to_md.js` / `zujuan_*` / `chujuan_*` 做 HTML→MD 转换 |
| 题库网页应用 | 仓库根（相对本目录 `..\..\`）：`serve.ps1` 检索已拆分试题；`启动题库.bat` 单脚本启动，config 记录题库路径，关页即停；详见第一部分 |
| 云盘副本 | 本目录的规则文件、知识点体系、技能摘要、`tools/geo.py` 与提取技能已同步一份到豆包云盘，便于在线查阅；`tools/geo.py`、转换器脚本需在本机 Python / Node 环境运行，在线副本仅作规则与格式参考 |

**Python runtime 选择**：Doubao 沙箱可能挂多个 base 运行时，默认 `python` 不一定带科学计算栈。跑图片 / 绘图 / PDF 脚本前先确认依赖：`python -c "import numpy, PIL"`；报 `ModuleNotFoundError` 时，在 `C:\Users\LSSTUDIO\AppData\Local\Doubao\User Data\sandbox_runtime\bases\*\python\python.exe` 中逐个探测，能成功 `import numpy, PIL` 者即专用 runtime，用其全路径调用。各 base 的 `description.md` 不区分栈是否齐全，以 site-packages 实测为准；base 目录哈希随版本可能变，不要只记哈希。

### 2.7 工具集总览（`试题题库/解析规则/tools/`）

> 脚本目前**均未内置 `__version__`**，版本 / 状态以文件修改日期与 git 提交为准；最新提交用 `git log --oneline -1` 查看。下表“类型 / 归属”列标注闸门与用途，历史卷体检记录见 2.11 变更记录。

#### 2.7.1 流水线总览

```
扫描件/图片页 ──► ocr/ocr_paddle.py（云 API，主）或 ocr_win.ps1（Windows 离线备选）
                 │  产出 pNN.txt/json/md
                 ▼
              ocr/clean_ocr.py（机械清洗，输出独立 clean/，幂等可追溯）
                 │
                 ▼
        豆包对照原图 + 答案定稿源卷 MD（公式 $、圈号、着重号、填空线、选项前缀、配图）
                 │
                 ├─ 有文本层 PDF：fidelity_text.py（--th 0.98）
                 └─ 扫描件 OCR 底稿：fidelity_check.py（--th 0.95）
                 ▼
        拆题 Q MD（frontmatter + 逐字题干 + 题干图 + 四段 callout）
                 │
                 ├─ check_callout.py        （callout 结构）
                 ├─ verify_imgs.py          （图片引用/孤儿对账）
                 ├─ check_label_clearance.py（SVG 标签避让）
                 ├─ check_geo_fig.py        （几何 FIG 角弧/直角/标签归属）
                 ├─ pdf2md/pdf2md_verify.py（$ 配对/填空线/圈号/$$/行尾空白）
                 └─ geo.py + geo-figure skill（几何彩色 SVG 解析配图，数值自证）
                 ▼
        归位卷夹（Q MD + 题干图 SVG/JPG + 解析 SVG + 源 PDF）→ 打包交付 → 等"同步"再 commit/push
```

- 设计原则：**OCR 只出底稿、不直接定稿**；题干逐字忠于原卷，疑似笔误只列【待确认】，不自行更正。
- 校验链顺序建议：`check_callout.py` → `verify_imgs.py` → `check_label_clearance.py` → `check_geo_fig.py` → `pdf2md/pdf2md_verify.py` → `check_answers.py` → `check_frontmatter.py`；索引对账另跑 `check_index.py`；忠实度用 `fidelity_*`。
- 命令执行目录：统一默认在**仓库根** `D:\【Knowledge Notes】\12-试卷解析` 下执行，脚本路径写作 `试题题库\解析规则\tools\...`；在 `试题题库\解析规则\` 目录下则写作 `tools\...`（2.9 的 PDF 手册命令按此目录）。

#### 2.7.2 tools 根目录脚本（22 个：21 `.py` + 1 `.ps1`）

| 文件 | 用途 | 类型 / 归属 | 常用命令 |
|---|---|---|---|
| `check_callout.py` | 校验每个 Q 文件的 `> [!question]-` 四段 callout（答案/考点/解析/易错点）结构与折叠行 | 七闸①·只读 | `python 试题题库\解析规则\tools\check_callout.py --dir "<试卷文件夹>"` |
| `verify_imgs.py` | 试卷文件夹图片引用对账：缺失引用、孤儿图、题数/原卷图/本地图统计；支持题干 SVG（`-P*.svg`）；递归扫描自动跳过 `tools/`、`backup*/`、`cache/` 等非卷目录 | 七闸②·只读 | `python ...\verify_imgs.py --vol "<试卷文件夹>"`（`--root <目录>` 扫学科、`--csv out.csv` 落明细） |
| `check_label_clearance.py` | 题干/解析 SVG 标签避让：文本与主线段像素最小距离（阈值 `factor×font-size`），告警压线段/被贯穿；`--all` 连解析 FIG 一起扫 | 七闸③·只读 | `python ...\check_label_clearance.py --vol "<试卷文件夹>" [--factor 0.8] [--all]` |
| `check_geo_fig.py` | **几何 FIG 角弧/直角/标签归属只读自检**：① 角号/角度数值落到两边夹成的小角楔形外（叉积同侧判内外）；② 弧 stroke 与标签 fill 颜色配反（同色优先配对）；③ 同顶点相邻角未分色（同色成对=等分允许，>2 告警）；④ 直角两边方向悬空未对齐主线段。判定依赖 geo.py 导出弧/直角写入的 `data-kind/data-vertex/data-v1/data-v2`，老 SVG 无元数据自动跳过不误报；归属按同色优先+最近顶点，阈值 6×font-size；直角落线独立遍历 | 七闸④·只读 | `python ...\check_geo_fig.py --vol "<试卷文件夹>"` |
| `check_bare_quantifiers.py` | **只读体检**解析 Q MD 公式外“裸数字+中文量词”（Rules 1.7，如 `40 个` 应作 `$40$ 个`）；仅扫 `>` 解析行，剔除公式/选项/序数/章节号/学科词/表格，只报告不写盘 | 只读体检（可选） | `python ...\check_bare_quantifiers.py --dir "<试卷文件夹>" [--all-md]`（有疑似退出码 1，无参 2） |
| `fidelity_text.py` | **有文本层 PDF** 题干忠实度：按题取前 8 汉字锚点定位，difflib 算 `cov_md`（只比汉字） | 忠实度闸门（文本层） | `python ...\fidelity_text.py --md 卷.md --pdf 卷.pdf [--th 0.98]` |
| `fidelity_check.py` | **扫描件**源卷 MD vs OCR 底稿逐题忠实度，`cov_md<--th` 点名复核；`cov_ocr` 仅参考；纯几何多图卷锚点有局限，可加 `--pages/--independent-anchor/--ocr clean` | 忠实度闸门（扫描件） | `python ...\fidelity_check.py --md 卷.md --ocr <ocr目录> [--th 0.95] [--json out.json]` |
| `fix_spacing_units.py` | 公式 `$` 边界空格、独立数字、符号单位包裹的**批修**；**必须显式 `--dir` 指定卷**（无参打印用法并退出码 2，不再内置旧卷），路径相对脚本定位；默认 dry-run，`--apply` 写回并首次备份到 `backup_spacing/<卷名>/` | 批修 dry-run（备份 `backup_spacing/`） | `python ...\fix_spacing_units.py --dir <试卷文件夹> [--apply]`；apply 后重跑 dry-run 确认 `changed_files=0` |
| `wrap_bare_letters.py` | 公式外裸拉丁字母（点名/线名/变量）包裹 `$...$`，相邻公式 `$$` 自动补 `$ $`；**必须显式 `--dir`**（无参退出码 2），路径相对脚本定位；默认 dry-run，`--apply` 备份到 `backup_wrap/<卷名>/` | 批修 dry-run（备份 `backup_wrap/`） | `python ...\wrap_bare_letters.py --dir <试卷文件夹> [--apply]`；先 wrap 再 fix，最后各 dry-run 收敛 |
| `geo.py` | 几何图渲染小库：numpy 算坐标＋SVG/PNG 渲染＋`Report` 数值自证；提供 `Fig/Report/P/arc/right_angle/highlight/label/circle` | 几何工具库（留档副本；运行时以 geo-figure skill 副本为准，两处同步） | 绘图脚本 `sys.path.insert(0, r'…\解析规则\tools')` 后 `import geo` |
| `ocr_win.ps1` | Windows 内置 OCR（WinRT `OcrEngine`，zh-Hans-CN）离线备选；零依赖、仅吃 `*.png` | OCR 离线备选 | `powershell -File ...\ocr_win.ps1 -InDir <页图目录> -OutDir <输出目录>` |
| `check_ledger.py` | **只读**台账↔归档双向比对：台账有归档缺失、整卷未登记、单题散题（正常不进卷台账）、同区重复登记、疑似需人工辨认；兼容 7/5/3 列台账行，读 Q 文件 `source` 字段反查单题散题；规范化保留章节号/Unit 号/卷别/中间年份，避免不同卷归一撞车 | 只读对账（台账↔归档） | `python ...\check_ledger.py [--root <题库根>] [--json out.json]` |
| `format_stage_a.py` | **阶段 A 机械改写**（Rules 第二章四项尚未脚本化的部分）：题号归一（`1、`→`1. `）、圈号包裹（`①②`→`$①②$`，公式内 / cases `\text{①}` 豁免）、选项前缀归一（`(A)/[A]/（A）`→`A. `，同行多选项拆行留空行）、填空线归一（多下划线→`___`，左右补空格、后接标点前留空格）；只动格式标记与空格，不增删题干文字；保护 frontmatter / 图片行 / 双链行 / callout 标记行 / H1 / 已有 `$...$`；跳过 `-Qnn.md` | 阶段 A 批修 dry-run（备份 `backup_format/`） | `python ...\format_stage_a.py --dir <试卷文件夹> [--dir ...] [--apply]` |
| `fix_callout_format.py` | **callout/排版机械修复（幂等）**：四段标签去加粗（`**【答案】**`→`【答案】`）、行尾空白 rstrip、残留块公式 `$$...$$`→单 `$...$`（整行匹配）、填空线两侧补空格；跳过 frontmatter / 图片行 / 双链行；只改格式标记与空格，不增删题干文字 | 批修 dry-run（备份 `backup_callout/`） | `python ...\fix_callout_format.py --dir <试卷文件夹> [--apply]` |
| `stage_a_pipeline.py` | **阶段 A 一键流水线**：按固定顺序串联 `format_stage_a.py` → `wrap_bare_letters.py` → `fix_spacing_units.py` → `pdf2md_verify.py` 只读自检（`$` 配对 / 填空线 / 圈号 / 残留 `$$` / 行尾空白）；只做阶段 A 机械改写，不写解析、不拆 Q 文件、不改题干。`--apply` 放开 format/fix 写回；wrap 整卷 apply 有历史误伤，需先看 dry-run 清单并用 `--apply-wrap` 显式放开；`--skip-wrap` 跳过 wrap | 阶段 A 流水线 | `python ...\stage_a_pipeline.py --dir <试卷文件夹> [--dir ...] [--apply] [--apply-wrap] [--skip-wrap]` |
| `release_check.py` | **阶段 B 交付前一键自检**：按固定顺序串联七道机械闸门（`check_callout` → `verify_imgs` → `check_label_clearance --all` → `check_geo_fig` → `pdf2md_verify` → `check_answers` → `check_frontmatter`），汇总各步退出码与结论行，任一 FAIL 总退出码 1；`--skip <闸门名>` 跳过单项，`--json` 落盘汇总。**只读**，不写回 MD、不打包、不重建索引、不 git 提交 | 阶段 B 自检流水线（七闸串联） | `python ...\release_check.py --dir <试卷文件夹> [--skip callout,verify_imgs] [--json out.json]` |
| `release_package.py` | **阶段 B 交付打包＋清理**：打包试卷文件夹全部文件（平铺约定，排除 `__pycache__/`/`cache/`/`backup_*/`/`*.pyc`/`*.bak*`/`*_imgcheck.json`），zip 名=文件夹名，默认落本卷临时工作区「交付包/」；`--clean` 列清单（dry-run）；`--apply-clean` 把卷夹内＋tools 下备份/缓存送 Windows 回收站（可恢复，**不含** `tools/ocr/cache/`；tools 下仅清 `.pyc`/备份目录，保留 `*.bak` 回滚副本）；不重建索引、不提交 | 打包 / 清理 | `python ...\release_package.py --dir <试卷文件夹> [--out <交付目录>] [--clean] [--apply-clean] [--json out.json]` |
| `image_quality_check.py` | **题干位图离线体检（只读筛查）**：扫卷夹/学科目录位图（jpg/jpeg/png，SVG 不检，排除 backup/cache/【待处理】），报尺寸 / Laplacian 模糊度 / 灰度 std / 四边贴边率 / 压缩比；标签 `blank`/`tiny`/`blurry`（仅大图）/`edge-touch`/`low-contrast`；FAIL＝近空白或总像素<5000，其余候选为 WARN，`tiny` 默认仅作信息列（`--warn-tiny` 纳入 WARN）；阈值均可调。**只筛候选、不判废不改图**，贴边/模糊须人工对照原卷确认 | 只读体检（位图） | `python ...\image_quality_check.py --dir <试卷文件夹> [--root <学科目录>] [--csv r.csv] [--json r.json] [--warn-tiny]` |
| `autocrop_images.py` | **题干位图自动去白边**：灰度二值化求墨迹包围盒，四周外扩 `--margin`（短边 6%）后裁剪，保留原色；跳过整页大图 / 近空白 / bbox 占比 ≥ `--min-fill`（旋转斜置图形四角白三角属构图，不当白边）；默认 dry-run 只报前后尺寸，`--apply` 写回前备份到 `backup_autocrop/<卷名>/`，`--review` 出前后对比拼图。**不识别文字残迹**，相邻题干/公式残迹仍须人工目检 | 批修 dry-run（备份 `backup_autocrop/`） | `python ...\autocrop_images.py --dir <试卷文件夹> [--root <目录>] [--review p.png] [--apply] [--margin 0.06]` |
| `check_answers.py` | **答案字段只读体检**：取每题【答案】正文（同行空时回溯后续连续引用行到下一段标签，兼容答案换行卷）；标签 `empty`（FAIL，答案为空/读错段）、`bad-choice`（选择题答案剥离括号/`$` 后非单字母 A–D）、`too-long`（超长，豁免多问标记 `(1)/①/;` 与证明/多解/开放列举）、`placeholder`（仅 `略/待确认/待补/?/TODO` 等真空占位；"见解析/详见解析"属正常说理答案，不拦）；FAIL 存在退出码 1，仅 WARN 退出 0；`--json` 落明细。**只做结构/格式体检，不判数学对错**，对错验算留模型层 | 七闸⑥·只读 | `python ...\check_answers.py --dir <试卷文件夹> [--root <学科目录>] [--json out.json]` |
| `check_frontmatter.py` | **frontmatter 元数据只读体检**：剥 BOM、兼容 CRLF 与单行/多行 YAML 列表，校验 `id/source/knowledge/tags`。FAIL：`no-frontmatter`/`no-id`/`id-mismatch`（id 与文件名不一致）；WARN：`dup-id`（跨卷撞号）、`dangling-knowledge`（知识点未在对应学科体系标题收录）、`no-tags`/`no-source`/`source-not-link`/`bom`；历史遗留 WARN 不阻断、不回改。`--json` 落明细 | 七闸⑦·只读 | `python ...\check_frontmatter.py --dir <试卷文件夹> [--root <目录>] [--json out.json]` |
| `check_index.py` | **索引 ↔ 磁盘只读对账**：对照仓库根 `questions.json` 与磁盘 `试题题库/` Q 文件。FAIL：`orphan-item`（索引指向文件已删/移动）、`missing-index`（磁盘题未入索引）、`id-mismatch`；WARN：`dup-id`（索引内 id 重复，跨卷撞号历史遗留）、`meta-count`；不重建索引、不写盘。同步 / 打包前跑一次确认索引与磁盘一致 | 只读对账（索引↔磁盘） | `python ...\check_index.py [--index questions.json] [--repo <仓库根>] [--json out.json]` |

> `check_callout.py`、`verify_imgs.py`、`check_label_clearance.py`、`check_geo_fig.py`、`pdf2md/pdf2md_verify.py`、`check_answers.py`、`check_frontmatter.py` 是拆题交付前的**七道机械闸门**；`fidelity_*` 是 OCR / 转写阶段的忠实度闸门；**任一闸门发现待修/需复核项时进程退出码为 1**（`verify_imgs.py` 仅 error 阻断、warn 不阻断），可用 `&&` 串联进校验链；`fix_spacing_units.py`、`wrap_bare_letters.py` 是批量格式化工具（默认 dry-run，写回前自动备份）。

#### 2.7.3 子目录

- **`ocr/`**：PaddleOCR 云 API 流水线（`ocr_paddle.py`、`clean_ocr.py`、`ocr_paddle.ps1`、`config.ocr.example.json`、`config.ocr.json`、空 `cache/`），详细说明见 **2.8**。
- **`pdf2md/`**：扫描卷 PDF 直读拆卷 8 个脚本＋示例 JSON＋《【PDF直读拆卷-操作手册】.md》，详细说明见 **2.9**。

#### 2.7.4 备份目录（批修回滚点，脚本按需重建）

`backup_spacing/`、`backup_wrap/` 是 `fix_spacing_units.py`、`wrap_bare_letters.py` 在 `--apply` 写回前**自动创建**的改前快照（按卷名子目录存放）；`tools/pdf2md/backup_deblock/`、`tools/pdf2md/backup_dered/` 分别是 `pdf2md_deblock.py`、`pdf2md_dered.py` 写回前的备份（dered 默认 dry-run，须 `--apply` 才写）；默认 dry-run 不产生备份。

- 新卷 `--apply` 时脚本重新生成 `backup_<脚本>/<试卷文件夹>/`；回滚方式是把对应子目录内文件拷回试卷文件夹覆盖。
- 备份目录不入 git；批修幂等收敛（重跑 dry-run `changed_files=0`），提交后可随时清理存量备份。

#### 2.7.5 缓存目录（`ocr/cache/`，gitignored）

`cache/` 不入库（`.gitignore` 忽略，删除后无法用 git 恢复），可由“源 PDF ＋ 云 API”重跑重建；`paper_*/` 重跑需重新调用云 API（消耗每日额度与时间）。当前为空目录，OCR 重跑、PDF 渲染与绘图脚本运行时自动重建。正式产物（源卷 MD、Q MD、SVG、题干图、`questions.json`）不在 cache，不受影响。

#### 2.7.6 版本管理与回滚规范

**当前基线**：目录归属与提交状态以 `git log --oneline -1`、`git status` 实时为准；历史目录改名与临时投放区设立见 2.11 变更记录。分层口径：定稿产物先落 `试题题库/【待处理】/<卷名>/`，用户确认后归档到 `试题题库/<学科>/`（数理化卷夹、语英平铺根目录）；`解析规则/` 仅保留规则 / 知识点 / 技能 / 工具；`tools/ocr/` 的 `cache/` 与 `config.ocr.json` 被忽略。

**更新脚本标准流程**：

1. 改前确认 `git status`；重要脚本先在 `backup_*` 或复制副本留底。
2. 修改后先跑对应 **dry-run / `--check`**，再跑校验链（`check_callout` → `verify_imgs` → `check_label_clearance` → `check_geo_fig` → `pdf2md_verify` → `check_answers` → `check_frontmatter`）。
3. 在 2.11 变更记录追加一行：日期、文件、改动、原因、验证结果。
4. 等用户明确"同步"后，按 conventional commits **分组显式 `git add <路径>`**（禁止 `git add -A`），中文提交信息，不 amend、不 force push main、不改 config、不 `--no-verify`。
5. 提交后建议打标签作为回滚基线，例如 `git tag tools-baseline-20261213`，并 `git push origin <tag>`（如需要）。

**回滚层级（从快到慢）**：

1. **已跟踪文件误改**：`git checkout -- <文件路径>` 回到当前 HEAD（会丢弃未提交修改，先确认）；需回到指定历史提交时用 `git checkout <commit> -- <文件路径>`。
2. **批修误改 Q MD**：若 `backup_spacing/<卷名>/` 或 `backup_wrap/<卷名>/` 存在，从其中拷回；存量已清理，未 commit 前若无备份只能依据卷夹现状或重跑脚本处理。
3. **OCR 凭证丢失**：`config.ocr.json` 不入库，到 AI Studio 重新生成 Token 并复制 `config.ocr.example.json` 重建。
4. **cache 误删**：git 无法恢复，需用源 PDF 经 `ocr_paddle.py` 重跑（耗 API 额度）；正式产物不在 cache。
5. **整卷回滚**：首次同步并打 tag 后，可用 `git checkout <tag> -- <卷夹>` 恢复到该基线。

### 2.8 OCR 云 API 批量识别（`tools/ocr/`，PaddleOCR AI Studio 免费通道）

把 PaddleOCR 官方云 API 接入试卷解析流水线，作为 `tools/ocr_win.ps1`（Windows 内置 OCR）的**更强引擎替代 / 补充**。脚本只负责产出**字符级底稿**，输出的 `pNN.txt` 可直接被 `tools/fidelity_check.py` 读取，下游校验链无需改动。

> **现状**：`ocr_paddle.py` 已按 `config.provider` 分流两种后端——**同步 REST**（POST `/ocr` 直接返回）与**异步 jobs**（multipart 提交 → 轮询 `jobId` → 下载 `resultUrl.jsonUrl`）；异步后端需在 `config.model` 填模型名（PP-OCRv5 / PP-OCRv6）。`clean_ocr.py` 已固化页脚 / 中文页脚 / 平行符号（保护 `m/min`）/ 填空线 / 水印候选等规则。流程已固化为《【Rules-数理化试卷】》4.8.3 v1.0 SOP（4.8.2 为 OCR 细则）。

> 定位：OCR 只出底稿，**不直接定稿**。题干仍须按《【Rules-数理化试卷】》4.8 逐字校对，并通过 `fidelity_check.py`（扫描件 `cov_md ≥ 0.95`）；PDF 有文本层时按 4.8.1 走 `fidelity_text.py`，不要走 OCR。

#### 2.8.1 它在流水线里的位置

```
扫描件/图片页 ──► ocr_paddle.py（本工具，云 API）──► p01.txt / p02.txt ...（每行一条文本）
                                                        │
                          人工/AI 按 Rules 4.8 只改格式  ▼
                                          源卷 MD（公式 $、圈号 $①$、着重号、填空线、选项前缀）
                                                        │
              fidelity_check.py（扫描件 ≥0.95）→ verify_imgs.py → check_callout.py → pdf2md_verify.py → check_answers.py → check_frontmatter.py
```

- 与 `ocr_win.ps1` 输出格式一致（`pNN.txt`），可随时在两套引擎间切换对比。
- 云 API 不跑本地推理、不加载本地模型；本机只需 Python 标准库（`urllib`），**无需安装 paddleocr/paddlepaddle**。
- 仅 `--pdf` 渲染需要 `pymupdf`（本仓库 tools 环境已装）。

#### 2.8.2 快速开始（三步）

**第 1 步：获取 Token 与 API_URL**

1. **Access Token**：打开 <https://aistudio.baidu.com/account/accessToken> ，登录 AI Studio（星河社区）后复制访问令牌。
2. **API_URL**：打开 <https://aistudio.baidu.com/paddleocr/task> ，选择模型（PP-OCRv6 / PP-StructureV3 / PaddleOCR-VL），在「API 调用示例」里复制该模型的调用地址 `API_URL`。
   - **API_URL 与 Token 必须匹配**（同一账号、同一模型服务），否则返回 `403 Token 错误`。
   - 不同模型的 `API_URL` 不同；切换模型时替换 `api_url` 即可。

**第 2 步：填写本机配置（不入库）**

```powershell
Copy-Item "试题题库\解析规则\tools\ocr\config.ocr.example.json" "试题题库\解析规则\tools\ocr\config.ocr.json"
```

用记事本 / VS Code 打开 `config.ocr.json`，填入：

```json
"provider": "aistudio-async-jobs",
"token": "你的 Access Token",
"api_url": "控制台复制的 API_URL",
"model": "PP-OCRv6"
```

> 同步 REST 后端用 `"provider": "aistudio-rest"`，`model` 忽略；异步 jobs 后端用 `"provider": "aistudio-async-jobs"` 并必须填 `model`。

> `config.ocr.json` 已加入 `.gitignore`，不会提交到仓库。也可用环境变量覆盖（优先级更高）：`PADDLEOCR_ACCESS_TOKEN`、`PADDLEOCR_API_URL`。

**第 3 步：体检 + 真实连通测试**（在仓库根目录 `D:\【Knowledge Notes】\12-试卷解析` 下执行）

```powershell
# 只检查配置/依赖，不发网络请求
python "试题题库\解析规则\tools\ocr\ocr_paddle.py" --check

# 发一次最小真实请求，验证 token/api_url/配额（消耗极少量额度）
python "试题题库\解析规则\tools\ocr\ocr_paddle.py" --check-live
```

`--check-live` 成功会打印 `[OK] 云端连通，errorCode=0` 与识别行数；若失败按 2.8.6 排查。

#### 2.8.3 批量识别命令

**3.1 页图目录（推荐，绕开云端 PDF 前 10 页限制）**。页图命名建议 `p01.png、p02.png …`（与 `ocr_win.ps1` 一致）：

```powershell
python "试题题库\解析规则\tools\ocr\ocr_paddle.py" `
  -InDir "试题题库\【待处理】\某卷\pages" `
  -OutDir "试题题库\【待处理】\某卷\ocr"
```

或用 PowerShell 包装（参数风格对齐 `ocr_win.ps1`）：

```powershell
powershell -File "试题题库\解析规则\tools\ocr\ocr_paddle.ps1" `
  -InDir "试题题库\【待处理】\某卷\pages" `
  -OutDir "试题题库\【待处理】\某卷\ocr"
```

**3.2 直接传 PDF（本地渲染成页图后逐张提交）**

```powershell
python "试题题库\解析规则\tools\ocr\ocr_paddle.py" `
  --pdf "试题题库\【待处理】\某卷\某卷.pdf" `
  -OutDir "试题题库\【待处理】\某卷\ocr" --dpi 220
```

PDF 会先用 PyMuPDF 按 `--dpi`（默认 220）渲染成 PNG 并缓存到 `tools/ocr/cache/render/`，再逐页提交；这样不受云端「PDF 默认仅前 10 页」限制。

**3.3 常用参数**

| 参数 | 作用 |
|---|---|
| `-InDir` | 页图目录（png/jpg/jpeg/webp/bmp） |
| `-OutDir` | 输出目录（`pNN.txt/json/md`） |
| `--pdf` | 直接输入 PDF（与 `-InDir` 二选一） |
| `--dpi` | PDF 渲染分辨率，默认读 config `render_dpi=220` |
| `--concurrency N` | 并发请求数，默认 2（免费额度 QPS 未知，保守取值） |
| `--no-cache` | 跳过本地缓存读写，强制重新识别 |
| `--check` / `--check-live` | 本地体检 / 真实连通测试 |
| `--config <路径>` | 指定其它配置文件 |

#### 2.8.4 输出文件与 fidelity 衔接

`-OutDir` 下每页产出：

| 文件 | 内容 | 用途 |
|---|---|---|
| `pNN.txt` | 每行一条识别文本（UTF-8） | **`fidelity_check.py` 直接读取**，与 `ocr_win.ps1` 产物同构 |
| `pNN.json` | 行文本 + Markdown + 云端原始 `result` | 校准字段、排查误识、留档 |
| `pNN.md` | 仅当云端返回 Markdown（Structure/VL）时生成 | 版面 / 公式初稿参考 |

识别完成后跑忠实度体检：

```powershell
python "试题题库\解析规则\tools\fidelity_check.py" `
  --md "试题题库\【待处理】\某卷\某卷.md" `
  --ocr "试题题库\【待处理】\某卷\ocr" `
  --th 0.95 --json "试题题库\【待处理】\某卷\fidelity.json"
```

`cov_md < 0.95` 的题逐句回原图复核；`fidelity_check` 只比汉字序列，字母/数字/符号误识需人工对照（OCR 常把 `0/O`、`1/l` 混淆）。

**4.1 底稿机械清洗：clean_ocr.py**。云 OCR / Windows OCR 产出的原始 `pNN.txt` 先过 `clean_ocr.py`（零依赖、只读原始底稿、结果写独立 `clean/`、报告可追溯、幂等）：

```powershell
python "试题题库\解析规则\tools\ocr\clean_ocr.py" `
  --input "试题题库\【待处理】\某卷\ocr" --pattern "PP-OCRv6_p*.txt" --total-pages 32
```

- **自动处理（逐条进 `clean_report.md`，可回滚）**：页脚 `n/N`（`--total-pages` 精确，或分母 ≥20 保守判定，保护 `1/2`、`54/11`）、中文页脚 `第 n 页[/共 m 页]`、手机号 / 8–12 位长编号 / URL、平行符号受控映射（强变体 `//`、`II`、`ll`、`||`、`‖`、`|/`、`1/` 可在任意字母两侧；单斜杠仅左侧大写 `A/B`、右侧可大写点名或小写直线名，**保护 `m/min` 单位斜杠**；迭代处理链式 `a//b//c`）、填空线统一 `___` 且填空后标点补空格、空白与中文间空格。
- **只报告不自动改**：图内标签碎行、疑似上标 / 下标、拆散分数、字符误识（`15f`、`P00`）、低置信水印乱码、机构水印候选短行（`北京优学/网校/学堂/培优` 等，限 ≤10 字，只进候选不硬删）。脚本**不重建公式语义、不补漏字、不删低置信内容**。
- 单文件输入默认输出到 `<文件目录>\clean\<stem>.clean.txt`；目录输入默认 `<目录>\clean\`，自动排除 `*.clean.txt` 与 `doubao_*` 对照稿。

**4.2 人机分工（流程已固化进 4.8.3）**

| 环节 | 线上 OCR + clean_ocr | 豆包（对照原图 + 答案） |
|---|---|---|
| 普通汉字 / 数字正文 | v6/v5 快速逐行底稿 | 校对、去重、按卷整理 |
| 数学符号 / 公式 / 填空 / 上下标 | Structure/VL 可先出 LaTeX 参考；v6 弱项 | 重建 `∥`、`\frac{}{}`、`^{}`、`_{}`、`___`、`$①$`、着重号 |
| 格式 / 拆题 / 命名 | 不负责 | Rules 格式化、callout、填空空格、选项前缀、单位空格、HTML 链接、数理化拆题 |
| 水印 / 页码 | 高置信页码 / 手机号 / URL / 关键词自动清 | 对照原图删斜体乱码，保留正常虚线 / 图形 |
| 图形图像 | Structure/VL 切图块、给位置 | 裁图去留白 / 居中 / 补全 / 合并；几何题 geo-figure 同构重绘 |
| 校验提交 | — | fidelity + 目检；未获用户「同步」不 commit/push |

**4.3 全卷定稿（A 步骤）经验：$ 包裹、配图提取、漏识别与跨页**

全卷定稿（A 步骤）经验：

1. **数字 `$` 包裹（理工类通用，2026-12-12 拍板，覆盖旧"单位外移"口径，详见 Rules 1.7）**：符号单位整体包入 `$1650m$`、`$30^\circ$`、`$18\%$`、`$9:00$`；中文量词数字单独包并留空格 `$40$ 分钟`、`$30$ 元`、`$2$ 倍`；忠于原卷用字（拉丁符号与中文单位不互改）。
2. **配图提取（电子版 PDF）**：带同尺寸 SMask 蒙版的图直接 `extract_image` 会得到纯黑块，改用 `page.get_pixmap(clip=page.get_image_rects(xref)[0], dpi=...)` 按放置框渲染（pymupdf 正确合成蒙版）；按 rect 裁剪可避开图外相切的表格线；重叠的浅蓝/浅黄机构水印用"有色偏(max-min>5)且高亮(mean>195)"像素置白，中性灰线条/填充保留；统一加 24px 白边。模糊图重绘并送人工审核，不为截图而截图。
3. **漏识别无痕迹，必须对照原图**：clean 候选报不出整段缺失（整段公式丢失、选项漏字、小问乱码、循环点丢失均可能出现）；跨页题按题号拼接；表格与多选项分式重组为 MD 表格/公式选项；图片选项保留 `A.`/`B.`/`C.`/`D.` 前缀。
4. **A 步骤边界**：只定稿试题题干＋配图，不写解答/答案、不拆 Q 文件；答案页仅用于核对。几何图正式拆题阶段按 geo-figure 重绘（端点粗体、几何同构、不预画辅助线）。

#### 2.8.5 模型怎么选

**5.1 小样本实测（少量页面、单次端到端含上传+轮询+下载，未平均）**

| 模型 | p1 / p2 / p18 耗时（秒） | 均值 | 质量观察 |
|---|---|---:|---|
| **PP-OCRv6** | 10.5 / 19.4 / 9.0 | ≈13.0 | 快稳，逐行转录；填空线 / `∥` / 分数 / 水印 / 图标签仍需人工 |
| **PP-OCRv5** | 10.3 / 13.9 / 18.1 | ≈14.1 | 与 v6 接近，可作备选 / 对照 |
| **PP-StructureV3** | 50.8 / 38.1 / 56.6 | ≈48.5 | 公式 / 版面 / 配图结构强，输出 Markdown+图片块；碎片与 MD 双份冗余需去重 |
| **PaddleOCR-VL-1.8** | 223.0 / 10.2 / 112.4 | ≈115.2 | 最接近干净 MD（填空 / `\frac` / 上下标 / 自动去水印较好），但慢且波动大；生成式有丢字错字（`15t°→15°`、`N₁→W₁`、`Q→ϱ`），**不能当 fidelity 真值** |

> 样本量小、单次计时，仅作选型方向；重复提交约 40–55% 命中云端缓存秒回且字符一致，生产每页一次冷请求即可。整卷 v6 已跑通；有正式源卷 MD 后再做 cov_md≥0.95 回归。

**5.2 选型建议（组合使用，非单选）**

- **PP-OCRv6 作批量字符底稿**：判别式逐行转录、无改写，适合 fidelity 机械比对；`PP-OCRv5` 作备选。
- **PP-StructureV3 作难页结构参考**：公式 / 表格 / 配图块，辅助豆包重建 LaTeX 与裁图。
- **PaddleOCR-VL-1.8 作难页 / 抽查增强**：仅参考，不直接当题干真值（生成式风险）。
- 组合流水线：**v6 批量底稿 → clean_ocr 清洗 → Structure/VL 难页参考 → 豆包对照原图按 Rules 定稿**。

**5.3 接入方式（同步 REST vs 异步 jobs）**

- **同步 REST**（`aistudio-rest`，已实现）：`POST` 模型对应的 `/ocr` 地址，认证头 `token <TOKEN>`，结果取 `result.ocrResults[].prunedResult.rec_texts`。
- **异步 jobs**（`aistudio-async-jobs`，已实现）：`POST https://paddleocr.aistudio-app.com/api/v2/ocr/jobs`（multipart：`model`+`optionalPayload`+`file`，或 JSON `fileUrl`）→ 取 `data.jobId` → `GET /api/v2/ocr/jobs/{jobId}` 轮询 `state=pending/running/done/failed` → 下载 `data.resultUrl.jsonUrl` 解析 JSONL；认证头 `Authorization: Bearer <TOKEN>`。PP-OCR 系列取 `result.ocrResults[].prunedResult.rec_texts`，VL/Structure 取 `result.layoutParsingResults[].markdown.text`。异步文档模型枚举滞后（未列 PP-OCRv6），但实测 v6 可用；错误码 10007 = 模型名错误。
- 控制台 `aistudio.baidu.com/paddleocr/task` 复制各模型 `API_URL` 填入 `config.ocr.json`；`api_url` 与 token 必须匹配。

#### 2.8.6 配额、限制与故障排查

**配额与限制（2026-09 官方文档）**

- **每用户、每个模型每日 20000 页**，超额返回 `429`；可在官方问卷免费申请提额。
- 单文件建议 **不超过 1000 页**，超出仅解析前 1000 页。
- 云端直接收 PDF 时**默认只处理前 10 页**；因此本工具默认把 PDF 渲染成页图逐张提交。
- `413 请求体过大`：降低图片分辨率 / 体积，或改用页图逐张提交。

**错误码对照**

| 错误码 | 含义 | 处理 |
|---|---|---|
| `403` | Token 错误，或 API_URL 与 Token 不匹配 | 重新复制该模型的 API_URL 与 Token，确认同一账号 |
| `413` | 请求体过大 | 减小图片 / 改用页图、降低 dpi |
| `422` | 参数无效 | 按 `errorMsg` 核对字段（fileType 等） |
| `429` | 超出当日该模型 20000 页 / 触发限流 | 换模型、次日再试，或申请提额；降低并发 |
| `500` | 云端内部错误 | 稍后重试，持续出现联系官方 |
| `503` | 请求过多 | 脚本已自动重试；仍失败则降低 `concurrency` |
| `504` | 网关超时 | 脚本已自动重试；降低单图分辨率或改用页图 |

**其它常见问题**

- **`python` 不是内部命令**：当前会话使用 Doubao 沙箱内置 Python 3.13；若在自己的终端长期使用，建议独立安装 Python 3.11/3.12（PaddleOCR 生态最稳），或直接用云 API（本脚本仅需标准库，不装 paddleocr 也能跑）。
- **`--pdf` 报缺 pymupdf**：`python -m pip install pymupdf`（页图目录输入不需要）。
- **识别结果为空**：先用 `--check-live` 确认连通；查看 `pNN.json` 的 `raw` 字段；确认图片清晰、方向正确（可在 config 开启 `use_doc_orientation_classify`）。
- **缓存**：按「文件哈希 + api_url + 模型/参数」缓存到 `tools/ocr/cache/`，重跑不重复调用、不重复耗额度；`--no-cache` 强制刷新。`cache/` 已被 `.gitignore` 忽略。
- **安全**：`config.ocr.json` 含 Token，已忽略入库；请勿把 Token 贴进对话、截图或提交到 Git。

#### 2.8.7 与 Rules 4.8 / 4.8.1 / 4.8.2 的关系（重要）

1. **OCR 只出底稿，不改文字**：题干每个字、标点仍以原卷为准；OCR 误识（尤其数字、字母、公式、圈号、着重号）必须回原图人工定夺，**不猜**。
2. **只做格式层转换**：公式转 `$...$`、圈号加 `$①$`、着重号 `$\underset{\cdot}{字}$`、填空线 `___` 后留空格、选项图保留 `A./B./C./D.` 前缀——这些在人工 / AI 编辑阶段完成，OCR 不替代。
3. **有文本层就别用 OCR**：Word/LaTeX 导出的 PDF 正文直接取文本层，跑 `fidelity_text.py --th 0.98`；OCR 仅用于扫描件 / 图片页。
4. **公式必看原图**：即使 PP-StructureV3/VL 输出 LaTeX，也可能丢上下标 / 符号，须逐题对照原卷；VL 生成式结果不得当 fidelity 真值。
5. **疑似笔误不自行更正**：原样保留并在交付报告单列【待确认】，由用户裁决。
6. **clean_ocr.py 只做高置信机械清洗**：页脚 / 中文页脚 / 水印候选 / 平行符号（保护 `m/min`）/ 填空线 / 空白可自动处理并留报告；公式语义、漏字、低置信乱码、图标签归并仍由豆包对照原图完成（见 2.8.4 与 Rules 4.8.2）。

#### 2.8.8 二期：接入题库 Web 程序（可选，暂未实现）

当前题库 Web（`serve.ps1` + `index.html`）是**本地只读**服务，没有上传 / 写接口。若以后要在网页里「上传试卷 → OCR → 预览 → 写入【待处理】」，建议：

1. 新增独立 Python FastAPI 微服务 `ocr_server.py`（仅监听 `127.0.0.1:8080`），复用本目录的 `ocr_paddle.py` 客户端；
2. `serve.ps1` 只加 `/api/ocr` **反向代理**转发（不在 PowerShell 里解析 multipart）；
3. `index.html` 增加上传入口，写入仅限 `试题题库/【待处理】/`（临时区，gitignore），做类型 / 大小白名单，密钥不落前端。

一期命令行流水线已可独立满足试卷解析入库，无需改动只读 Web 程序。

#### 2.8.9 OCR 目录文件清单与参考

| 文件 | 作用 |
|---|---|
| `ocr_paddle.py` | 主程序（同步 REST + 异步 jobs 双后端，按 `config.provider` 分流）：云 API 调用、并发、缓存、PDF 渲染、`pNN.txt/json/md` 输出、`--check/--check-live`；异步后端 multipart 提交→轮询→下载 |
| `clean_ocr.py` | OCR 底稿机械清洗：页脚 / 水印 / 平行符号 / 填空线 / 空白 + 候选报告，输出独立 `clean/`，幂等可追溯 |
| `ocr_paddle.ps1` | PowerShell 包装，参数对齐 `ocr_win.ps1` |
| `config.ocr.example.json` | 配置模板（入库）；复制为 `config.ocr.json` 后填 Token |
| `config.ocr.json` | 本机凭证（**不入库**，已 gitignore） |
| `cache/` | gitignored 过程缓存，当前为空目录；OCR 重跑、PDF 渲染与绘图脚本运行时自动重建 |

参考：[PaddleOCR 官方 Python SDK 文档](https://www.paddleocr.ai/latest/version3.x/inference_deployment/serving/paddleocr_official_api/python.html) · [API 配额与错误码](https://ai.baidu.com/ai-doc/AISTUDIO/Xmjclapam) · [PP-OCRv5 API](https://ai.baidu.com/ai-doc/AISTUDIO/Kmfl2ycs0)

### 2.9 PDF 直读拆卷与 `tools/pdf2md/`（扫描卷不经整卷 OCR）

把扫描 PDF 直接交给多模态读页面，跳过「整卷 OCR 成 MD」这一层，直接产出符合《Rules-数理化试卷》的 Q 文件；配图一律从 PDF 裁原图，只有解析需要辅助线时才画新图。**完整实战手册（六阶段、三步定位、八条边界、机械检测、红笔处理、重绘判据、新卷清单）见同目录 [`tools/pdf2md/【PDF直读拆卷-操作手册】.md`](试题题库/解析规则/tools/pdf2md/【PDF直读拆卷-操作手册】.md)，脚本与手册同目录。**

#### 2.9.1 脚本清单（8 个 .py ＋ 示例 JSON，纯标准库 + pymupdf + numpy + PIL）

> 下文命令均在 `试题题库\解析规则\` 目录下执行（即 `python tools\pdf2md\...`）；在仓库根执行时路径前缀改为 `试题题库\解析规则\tools\pdf2md\...`。

| 脚本 | 作用 | 一句话用法 |
|---|---|---|
| `pdf2md_page.py` | 整页 / 区域渲染为图片（PyMuPDF，按 dpi） | `--pdf 卷.pdf --page 2 --out p2.png --dpi 140` |
| `pdf2md_band.py` | 纵向墨迹投影分段定 y（窄横带内合并连续有墨行） | `--pdf 卷.pdf --page 2 --x 0.20,0.78 --y 0.10,0.36` |
| `pdf2md_xprobe.py` | 一页并排多图时横向扫描切列定 x | `--pdf 卷.pdf --page 7 --y 0.30,0.51`（`--gap` 默认 0.010） |
| `pdf2md_crop.py` | 按坐标 JSON 批量裁图并自动拼 `review.png` | `--pdf 卷.pdf --out <试卷文件夹> --prefix MAT-... --spec crops.json` |
| `pdf2md_deblock.py` | 把 `$$` 块公式统一改为单 `$`（先预览，`--apply` 写回并首次备份到 `backup_deblock/<卷名>/`） | `--dir <试卷文件夹> [--apply]` |
| `pdf2md_verify.py` | Q MD 机械规范校验：`$` 配对、填空线空格、圈号包裹、残留 `$$`、行尾空白 | `--dir <试卷文件夹> --glob "MAT-****-Q*.md"` |
| `pdf2md_edge.py` | 配图边界墨迹检测（四边切到内容 / 底 12 行左 60 列缺图注或端点字母） | `--dir <试卷文件夹> --prefix MAT-...` |
| `pdf2md_dered.py` | 擦除边缘被切断的红笔残迹（颜色分离只删红像素，黑字不动）；**默认 dry-run 只统计不写，加 `--apply` 才写回**并首次备份到 `backup_dered/<父目录名>/` | `--file x.png --region 0,0,60,-1 [--purge 205] [--apply]` |
| `example_crops.json` | 裁剪坐标配置示例 | 复制后按卷修改 |

#### 2.9.2 六阶段流程

1. **摸底**：页数、页尺寸、文本层、答案区起止页 → 题号 ↔ 页码映射表（`pdf2md_page.py` 140dpi 整页出图）。
2. **拆题**：逐页读图，只记每题题干起止与图在第几页，不在此步抄全文。
3. **定位**：配图坐标（`band` 定 y、`xprobe` 定 x）→ `crops.json`。
4. **裁图**：`crop.py` 批量裁（300dpi）＋拼 `review.png` 目检。
5. **成文**：每题一个 `Qnn.md`，解析四段（答案 / 考点 / 解析 / 易错）。
6. **校验**：`pdf2md_verify.py` ＋ `edge.py` 机械检测 ＋ 逐图元点数 ＋ 目检 ＋ 双链。

#### 2.9.3 关键口径（详见手册）

- **能力边界**：专用 runtime 可用 pymupdf/numpy/PIL/matplotlib/cv2（工具链脚本不依赖 cv2，量墨迹仍走 numpy），不可用 paddleocr/scipy/torch/easyocr；**不要指望自动版面分析**，脚本只负责渲染、量墨迹，判断交给人。判定文本层：`pymupdf.open(pdf)` 看 `[(len(p.get_text()), len(p.get_images())) ...]`，纯图卷 `per=0`。
- **三步定位法**：`band` 纵向切段（图注 / 图例 / 标号属图形本体须收入，题干文字行须排除，图例常是独立下一段要跨过空白取到末尾）；`xprobe` 横向切列（并排子图分别裁、上下叠放整块裁）；**目检不可省**，`review.png` 整张看完再交付。
- **坐标 JSON 与卷归档**：`{"q":"Q03","idx":1,"page":1,"x0":...,"y0":...,"x1":...,"y1":...}`；文件名固定 `<前缀>-<题号>-P<两位图序>.png`，**改坐标只重跑 crop、不用动 MD**。
- **机械验收**：`edge.py` 四边最外 1px 无墨迹、底 12 行 / 左 60 列无墨迹才算过；再逐图元点数（数轴解集横线 / 坐标系轴箭头刻度原点 / 统计图轴标题单位柱与扇形百分比 / 几何端点字母直角平行等长标记内部对角线 / 表格式选项同尺度）；红笔残迹被框边切断时 `dered.py` 区域擦除后重查 `edge.py`。
- **重绘四判据**：① 几何同构（端点次序、连线、比例照原卷）；② 初始态不预画待补辅助线；③ 图注随图；④ 图幅比例正常（`set_aspect("equal")` 必写，不压扁）。数值自证全对也不能替代对照原图目检。
- **公式与排版**：全卷单 `$` 不用 `$$`；圈数不进公式（`$2a+4c=3b$．$①$`）；填空线后标点空一格（`___ ．`）；中文标点全角、公式内英文标点保留；配图引用 `> ![解题配图|600](前缀-Qnn-P0m.png)`；题干括号留空、答案不入题干。
- **几何辅助线补图**：反解坐标 → 数值自证 → 画 → 对照原图复核；端点字母加粗（`weight="bold"`），线段名用 `seg_label`；几何库用上级 `tools/geo.py`（运行时以 geo-figure skill 副本为准）。

### 2.10 规则 / 技能 / 知识点索引

| 类别 | 位置 | 用途 |
|---|---|---|
| 数理化规则 | `试题题库/解析规则/【Rules-数理化试卷】.md` | 排版规范、格式化六项、callout、拆题流程、ID/命名、几何配图、**4.8.3 全卷解析 SOP v1.0**、4.7 验证清单 |
| 语英规则 | `试题题库/解析规则/【Rules-语英试卷】.md` | 语文 / 英语整卷解析（作文每题完整范文）、填空线、选项、对话格式 |
| 收藏笔记规则 | `试题题库/解析规则/【Rules-微信收藏笔记】.md` | 微信收藏汇总文章整理（不拆题、不进索引） |
| 合并技能（仓库正本） | `试题题库/解析规则/【Skill-试卷格式化解析】.md` | 阶段 A 格式化＋阶段 B 解析拆题可执行摘要，规则唯一正本 |
| 合并技能（生效指针） | `C:\Users\LSSTUDIO\.agents\skills\试卷格式化解析\SKILL.md` | 会话加载入口指针，只定位正本；正本更新后需同步指针口径 |
| 几何技能 | `C:\Users\LSSTUDIO\.claude\skills\geo-figure\SKILL.md`（脚本 `scripts\geo.py`） | 几何 SVG 配图算坐标 → 画图 → Report 自证 → 目检 |
| 知识点体系 | `试题题库/解析规则/【初中数学/物理/化学/英语/语文知识点体系-*.md】` | Q 文件 `knowledge` 与【考点】锚点逐字一致的来源，不可改写 |
| 提取技能 | `试题题库/解析规则/菁优网试卷提取格式化/`、`组卷网试卷提取格式化/`、`出卷网试卷提取格式化/` | 三站分享卷 HTML→MD 提取（SKILL.md + references + scripts） |
| 题库网页应用 | 仓库根 `serve.ps1` / `启动题库.bat` / `index.html` / `lib.ps1` | 已拆试题本地检索，详见第一部分 |
| OCR 工具 | `试题题库/解析规则/tools/ocr/` | 见 2.8 |
| PDF 直读工具 | `试题题库/解析规则/tools/pdf2md/` | 见 2.9 |

### 2.11 工具变更记录

> 后续每次更新工具，请在本表追加一行；若脚本引入 `__version__`，同步把 2.7.2 表“类型 / 归属”列补注具体版本号。

| 日期 | 文件 / 目录 | 改动 | 原因 | 验证 |
|---|---|---|---|---|
| 2026-12-12 | `tools/README.md`（已并入本文件） | 新建总览文档，覆盖根脚本、pdf2md、ocr 索引、backup、cache 清理、版本/回滚规范 | 便于后续更新与回滚 | 盘点时脚本均无内置版本号，以 mtime＋HEAD 为基线 |
| 2026-12-12 | `tools/ocr/*` | 云 OCR 流水线、clean_ocr、两卷试跑与扩样报告、定稿全卷 | 线上 OCR 融入试卷解析流水线 | 清华 32/32、通州 13/13 整卷 v6；通州 26 题拆题三校验 0 问题 |
| 2026-12-12 | `tools/ocr/cache/_fix_tz_stem_imgs.py` 等 | 通州卷题干图去重、几何 FIG 绘制/返工脚本（gitignored） | 题干只保留图形、几何 SVG 彩色重绘 | 脚本自证 PASS、卷夹校验 0 问题 |
| 2026-12-13 | `tools/ocr/cache/` | 清理验证过程产物（bench/预览/探针/旧截图备份/q27 临时图），44.04MB→0.27MB；保留 paper_* 底稿与 `_*.py` | 用户验收后授权清理 | 清理后三校验 0、卷夹 47 文件不变 |
| 2026-12-13 | `questions.json`（索引） | 重建索引：3442→3468 题、135→136 卷，通州 26 题全关联卷内 PDF | 通州卷入库 | skipped=0、26 题 stem/answer 完整 |
| 2026-12-13 | `tools/ocr/验证记录-通州卷-fidelity与索引-20261213.md`（后已删） | 新增通州卷 fidelity / 索引 / 清理 / 异步现状验证记录 | 闭环未确认步骤 | 文本层 fidelity 25×1.000、Q22 锚点局限已查明；OCR 版短板已归因 |
| 2026-12-13 | `check_label_clearance.py`（新增）、`verify_imgs.py`（SVG 支持）、清华附中七下卷夹 | 新增 SVG 标签净距闸门；verify_imgs 支持 `-P*.svg`；清华卷 15 题 Q MD＋47 张题干 SVG 全卷拆题，裸圈号包裹与相邻 `$$` 归一化机械修复，四闸门 0 问题，索引重建 3497 题/139 卷，打包 zip | 清华卷纯几何扫描卷全流程验证（题干图弃用模糊 JPG、全部 SVG 矢量重绘） | check_callout / verify_imgs / check_label_clearance / pdf2md_verify 均 0；索引 skipped=0；解析彩色 FIG 为下一阶段 |
| 2026-12-13 | 清华卷 50 张解析 FIG、`questions.json` 重建 | Q01–Q15 共 50 张彩色解析 FIG 全部回填（47 题干＋50 FIG＝97 SVG），四闸门 0、索引 3497 题/139 卷/181 知识点，全卷 zip 16.08MB 交付 | 解析彩色配图收尾 | check_callout/verify_imgs/check_label_clearance（97 SVG）/pdf2md_verify 均 0；FIG 引用 50 处一一对应 |
| 2026-12-13 | `tools/ocr/cache/`（二次清理）、`questions.json.bak` | 清华卷完成后清理 qhfz_work 预览/裁剪/备份/pages、win_ocr_compare、32 个顶层实验脚本，64.4MB→0.3MB；删旧索引备份 questions.json.bak；保留 paper_* 底稿与 qhfz_work 49 个可复跑 `.py` | 用户授权清理过程缓存/临时/实验样品 | 清华卷夹 113 文件完好，check_callout/verify_imgs 0；questions.json 9.16MB 正常 |
| 2026-12-13 | `tools/backup_spacing/`、`tools/backup_wrap/`、`tools/ocr/定稿小样-通州初二上-20261212/` | 清理 20260504 三卷批修前备份存量（各 49 文件）与通州 6 题试点小样（5 文件）；保留两份定稿全卷、3 份试跑/扩样报告、通州验证记录、pdf2md_xprobe.py | 用户选方案 A 授权清理；正式卷夹与脚本可复跑，backup 由脚本 `--apply` 按需重建 | tools 顶层 9 脚本、ocr 正式文件齐全；README 同步去除断链 |
| 2026-12-13 | 《【Rules-数理化试卷】》4.8.2/4.8.3/4.7、`tools/README.md`、`tools/ocr/README.md` | 两卷验证后固化全卷解析 SOP v1.0（A 阶段 8 步、B 检查清单、C 计时基线、D 暂缓项；模糊题干图用户确认闸门）；随后按用户指令清空 `cache/`、删两份 A 步骤定稿全卷、试跑/扩样报告与验证记录 | 用户确认固化并授权清理；正式产物以卷夹 Q MD/SVG/源 PDF 与 questions.json 为准 | 清华 15 题 50 FIG、通州 26 题均已交付验收；四闸门此前全 0；git 仍待「同步」 |
| 2026-12-13 | 仓库根 `README.md`、`tools/pdf2md/【PDF直读拆卷-操作手册】.md`、`【Skill-试卷格式化解析】.md`、C 盘 `试卷格式化解析` skill | **文档与技能整合**：原 `解析规则/README.md`、`tools/README.md`、`tools/ocr/README.md` 合并进仓库根 README 第二部分并删除子 README；《PDF直读拆卷-操作手册》移入 `tools/pdf2md/`；`试卷格式化`＋`试卷解析` 两 Skill 合并为 `试卷格式化解析`（C 盘旧两目录移至 skills 外备份，仓库两个 Skill MD 合并为一个） | 用户确认三项推荐方案，消除文档分散、统一入口 | 根 README 章节齐全；PDF 手册与脚本同目录；skill 新目录与旧备份完整；git 仍待「同步」 |
| 2026-12-13 | 仓库根 `README.md` 第一部分 | 按 `questions.json` meta v2.13.2 刷新索引规模（2601/107/133/42/156/6.62MB → 3497/139/181/50/186/9.16MB）、作文真题学科拆分（语文 11／英语 25，共 36）、全量重建耗时（约 24 秒）；第一部分标题版本 v2.13.1→v2.13.2；修正 2.9 目录与 2.7 中 pdf2md 脚本计数（9 → 8 个 .py＋示例 JSON） | 文档与最新索引、VERSION 对齐，消除自相矛盾的旧数字 | 数字均取自 questions.json 的 meta、essays 与 pdfIndex 实测；git 仍待「同步」 |
| 2026-12-13 | tools 根脚本与 pdf2md/ocr 脚本（A 批健壮性） | 四闸门退出码统一（check_label/fidelity_check/fidelity_text 有阻断项 return 1）；verify_imgs 递归跳过 tools/backup*/cache 等目录；fix/wrap 路径相对化、清空内置三卷默认值（无 --dir 退出码 2）；pdf2md_verify frontmatter 只认文件头；deblock 写前备份、dered 默认 dry-run＋--apply 备份；题号正则统一放宽至 1–3 位；多处 open 改 with、clean_ocr 兼容 BOM | 全仓程序文件只读审查后执行低风险 A 批，不改正常处理结果 | 清华 15 题、通州 26 题四闸门复跑均 0；fix/wrap 无参 EXIT=2、dered dry-run hash 不变、check_label 告警 EXIT=1；git 仍待「同步」 |
| 2026-12-13 | `fix_spacing_units.py`、`wrap_bare_letters.py`、`check_bare_quantifiers.py`（新增） | B 批按 Rules 1.7 改单位口径：fix 公式内 text{单位} 去包裹、数值与单位间去空格并整体保留 `$...$`（不再外移）；wrap 新增“数字+空白+单位”合并包裹（`3000 m`→`$3000m$`，代数式 `2m-1` 保护）并补 FIG/SVG/OCR、SAS/ASA/AAS/SSS/HL、callout 选项标签、“干扰项 B”保护；新增只读 `check_bare_quantifiers.py` 体检中文量词前裸数字（只报告不写盘） | 统一符号单位整体包裹与中文量词 `$40$ 个` 口径；B2 选方案甲只读检测，避免自动改写误伤题干/序数/表格 | fix/wrap 清华 15、通州 26 dry-run 均 changed=0（`--apply` 未授权）；check_bare 两卷 0 命中、TEMP 正反样本 9 检出/其余排除、无参 EXIT=2；git 仍待「同步」 |
| 2026-12-30 | `tools/check_ledger.py`（新增，只读） | 台账↔归档双向比对：台账有归档缺失 / 整卷未登记 / 单题散题（正常）/ 同区重复 / 疑似辨认；兼容 7/5/3 列台账行，读 Q 文件 `source` 反查单题散题；规范化保留章节号/Unit 号/卷别/中间年份，避免不同卷归一撞车 | 开工前自动提示已处理/重复/遗漏，替代人工翻台账 | 251 条台账对 228 归档条目：0 缺失、0 同区重复、0 疑似；1 份物理整卷散题 MD 待补台账；7 份单题散题属正常不进卷台账；git 仍待「同步」 |
| 2026-12-30 | `tools/format_stage_a.py`、`tools/stage_a_pipeline.py`（新增） | 阶段 A 机械改写脚本＋一键流水线：format_stage_a 覆盖题号/圈号/选项前缀·分行/填空线四项机械归一（保护 frontmatter/图片/双链/callout/H1/已有公式，跳过 Q 文件）；stage_a_pipeline 按固定顺序串联 format→wrap→fix→pdf2md_verify 只读自检，只做阶段 A、不写解析不拆题；wrap 整卷 apply 留历史误伤，需 dry-run 清单过审后 `--apply-wrap` 显式放开 | 把 Rules 第二章尚未脚本化的机械改写固化成可复跑工具，降低单卷手工改写占比；规则/接口稳定前先单线脚本化，不上多 Agent 并行 | 当前卷与历史卷 dry-run：选项前缀归一、前缀后空格压缩、同行选项拆分、圈号包裹均正常；前三步退出 0；verify 报出的 `$$` 块公式/行尾空白属已解析卷阶段 B 既有产物，不在本流水线回改范围；脚本 `--apply` 前首次备份 `backup_format/<卷名>/`；git 仍待「同步」 |
| 2026-12-30 | `tools/release_check.py`（新增） | 阶段 B 交付前一键自检：按固定顺序串联 `check_callout`→`verify_imgs`→`check_label_clearance --all`→`pdf2md_verify`，汇总各步退出码与结论行，任一 FAIL 总退出码 1；`--skip` 跳过单项、`--json` 落盘汇总；只读，不写回、不打包、不重建索引、不 git 提交 | 把四道机械闸门的交付顺序与退出码判定固化成一个入口，避免漏跑或顺序不一致；git 提交仍等用户「同步」授权 | 已归档卷夹只读验证：callout/verify_imgs/md_verify 0 问题，label_clearance 如实报 7 处既有 FIG 标签避让告警（历史卷既有返修项，不擅自回改）；脚本只串联不改图；git 仍待「同步」 |
| 2026-12-30 | `tools/release_package.py`（新增）、`.gitignore` 增 `dist/` | 阶段 B 交付打包＋安全清理：打包卷夹全部文件（平铺约定，排除 `__pycache__/`/`cache/`/`backup_*/`/`*.pyc`/`*.bak*`/`*_imgcheck.json`），zip 名=卷夹目录名；`--clean` dry-run 列清单、`--apply-clean` 才真删卷夹内＋tools 下备份/缓存；不动 `ocr/cache/`；不重建索引、不提交 | 把交付收尾的打包与备份/缓存清理固化成可复跑入口，`dist/` 交付 zip 不入库；git 提交仍等「同步」 | 已归档卷夹打包 31 文件（21 md/4 svg/5 jpg/1 pdf）与历史交付包构成一致；clean dry-run 正确列出 pdf2md 两个 backup 目录、未删除；回滚点未授权不清理；git 仍待「同步」 |
| 2026-12-30 | `tools/image_quality_check.py`（新增） | 题干位图离线体检（只读筛查）：报尺寸/模糊度/灰度 std/贴边率/压缩比，标签 blank/tiny/blurry(仅大图)/edge-touch/low-contrast；FAIL＝近空白或像素<5000，其余候选 WARN，tiny 默认仅信息列；阈值可调；不判废不改图 | 复查历史卷时离线挑出低清/偏糊/贴边/低对比候选，替代人工逐张翻图；模糊度客观阈值待样本积累后再校准 | 全库 2151 张：FAIL 9（极小碎片/图标）、WARN 182（贴边 135/大图偏糊 41/低对比 21，重叠）、OK 1960；blurry 对线条稀疏几何图可能误报，需目检复核；git 仍待「同步」 |
| 2026-12-30 | `tools/autocrop_images.py`（新增）、`.gitignore` 备份目录改通配 `backup_*/` | 题干位图自动去白边：墨迹包围盒裁剪＋四周 6% 留白，跳过整页大图/近空白/构图性白角；dry-run 优先、`--apply` 前备份 `backup_autocrop/`、`--review` 前后对比拼图；不识别文字残迹 | 新卷上线标准化收紧白边，减少人工逐张裁图；历史已同步卷不回改 | 全库 dry-run 仅 12 张真·白边过多候选（占比<0.5）；对比拼图确认数轴/三角网格/场景图图形与箭头完整；git 仍待「同步」 |
| 2026-12-30 | `tools/check_answers.py`（新增）、`release_check.py` 纳入第五闸门 | 答案字段只读体检：空答案/选择项非单字母/占位/超长候选；回溯兼容答案换行卷；豁免多问标记、证明/多解/开放列举、"见解析"；只做结构格式体检，不判数学对错；纳入 `release_check` 链路 | 补上前四闸门未覆盖的答案字段空值/占位体检，避免漏答/错位流入交付；对错验算留模型层 | 全库 3143 个 Q 文件：FAIL 0 / WARN 0 / OK 3143（放宽括号选项/见解析/多问长答案后误报清零）；归档卷五闸门全绿；git 仍待「同步」 |
| 2026-12-30 | `tools/check_frontmatter.py`（新增）、`release_check.py` 纳入第六闸门 | frontmatter 元数据只读体检：剥 BOM、兼容 CRLF 与单行/多行 YAML 列表；FAIL 缺 frontmatter/缺 id/id 与文件名不一致；WARN 跨卷撞号/悬空知识点/缺标签/非双链来源/BOM；历史遗留 WARN 不阻断不回改 | 补上五闸门未覆盖的元数据盲区：id 命名、知识点锚点、tags/source 完整性，避免悬空双链与错位 id 流入交付 | 全库 3755 个 Q 文件：FAIL 0 / WARN 245（撞号 75 组 150、悬空标签 26、BOM 36、非双链来源 41）；归档卷六闸门全绿；git 仍待「同步」 |
| 2026-12-30 | `tools/check_index.py`（新增） | 索引 ↔ 磁盘只读对账：孤儿条目/漏索引/id 不一致判 FAIL，索引内 id 重复、meta 计数不符判 WARN；不重建索引、不写盘；同步/打包前跑一次确认一致 | 补单向 build-index 之外的反向对账，检出索引过期、文件被删/移动后残留的孤儿条目与漏索引题 | 全库索引 3755 / 磁盘 3755：FAIL 0 / WARN 150（均为历史撞号 dup-id），无孤儿条目、无漏索引、无 id 不一致；git 仍待「同步」 |
| 2026-12-30 | `tools/check_geo_fig.py`（新增）、`tools/geo.py` 导出元数据、`release_check.py` 纳入第四闸门 | 几何 FIG 角弧/直角/标签归属只读自检：标签出角楔形外、弧标颜色配反、同顶点相邻角未分色、直角边悬空四类告警；依赖 geo.py 写入的 `data-kind/data-vertex/data-v1/data-v2`，老 SVG 无元数据自动跳过不误报；直角落线独立遍历 | 把本轮反复返工的角标签错位/邻补配反/直角悬空从人工目检前置到机器闸门，减少人工审核漏网；点位/角度/板型/比例仍须人工对照原图 | 七下七章综合练习卷 14 张 FIG、40 处角弧/直角、103 标签 0 告警；出角外/颜色配反/直角悬空反例均可检出，真落线不误报；归档卷七闸全绿；git 仍待「同步」 |
| 2027-01-02 | 仓库根 README、`【Skill-试卷格式化解析】.md`、`release_package.py`、`tools/` 清单 | 规则/工具结构与措辞梳理：版本号与索引规模对齐 v2.14.1 实测；工具表补 `fix_callout_format.py`，状态列历史卷基线改为“类型/归属”；阶段 B 口径对齐两层定稿位＋临时区交付包＋回收站；精简 2.7/2.8/2.9 历史试跑数字与日期绑定；命令占位统一 `<试卷文件夹>`；`release_package.py` help 残留 dist/ 文案更正 | 为多 AI 协作提供稳定、自包含的导航与清单；历史卷体检记录留痕于 2.11 旧行 | 22 个根脚本与 tools 目录实测一致；三站提取技能目录齐全；生效技能路径核实存在；未获「同步」不 commit/push |
| 2027-01-02 | `tools/release_package.py`、README 2.7.2 表 | `--apply-clean` 由彻底删除改为送 Windows 回收站（PowerShell VB `FileSystem.DeleteFile/DeleteDirectory` + `SendToRecycleBin`，零第三方 Python 依赖，`-EncodedCommand` 传中文路径）；顺带修正清理范围：范围 A 卷内含 `.bak`/`_imgcheck.json`，范围 B tools 下仅清 `.pyc`/备份目录、保留 `*.bak` 回滚副本、不进 `ocr/cache` | 对齐“过程件送回收站（可恢复，不彻底抹除）”口径；消除 tools `.bak` 回滚副本被误清的既有缺陷 | 隔离测试卷 dry-run 清单正确；`--apply-clean` 退出码 0，正式产物与 tools `.bak` 保留、匹配项进回收站；`py_compile` 通过；未获「同步」不 commit/push |
| 2027-01-02 | `tools/autocrop_images.py`、`tools/check_ledger.py`、README 2.6 / 2.9.3、`【Rules-数理化试卷】.md` | 修复 `autocrop_images.py` 残留重复 `collect` 旧定义覆盖新版、导致 `skipped(p)` 漏参 `root` 的 TypeError；删除 `check_ledger.py` 被覆盖不执行的旧版 `fuzzy_hit` 死代码（新版三元组与两处调用点一致）；补双 runtime 说明（专用栈全路径 + `bases\*\python\python.exe` 探测法），能力边界 cv2 口径更正为“可用、脚本不依赖” | 收口 `--root` 跳过逻辑时漏改一处调用；为多 AI 协作明确哪个 Python 带科学计算栈，避免默认干净环境误判缺依赖 | 专用 runtime 实跑 `image_quality_check` 2769 张：FAIL 9 / WARN 327 / OK 2433；`autocrop` dry-run 计划裁剪 19、跳过/失败 0、无错误、未写回；`check_ledger` 复跑正常；四个收口脚本跳过调用逐一核对；全 tools 无重复顶层定义；`py_compile` 通过；未获「同步」不 commit/push |
| 2027-01-02 | `tools/ocr/ocr_paddle.py`、`tools/ocr/config.ocr.example.json`、README 2.8、`【Rules-语英试卷】.md` 4.6.1 | `ocr_paddle.py` 补异步 jobs 后端：按 `config.provider` 双后端分流——`aistudio-rest` 同步 JSON base64 直返，`aistudio-async-jobs` multipart（`model`+`optionalPayload`+`file`）提交→取 `jobId`→轮询 `GET /jobs/{jobId}` 至 done→下载 `resultUrl.jsonUrl`；缓存键纳入 provider/model；配置模板补 `model`/`poll_timeout`/`poll_interval`；语英规则补图片无云端链接时裁图 base64 data URI 离线兜底口径 | 原 config 指向 jobs 端点却走同步 JSON，服务端解析不了即回 500（曾误判为云端宕机）；打通云 OCR 判别式底稿链路，为多 AI 协作留可复用后端 | `--check-live` 真实页图返回 74 行；批量 8 页 0 失败、并发 2；`--check` 体检通过；`py_compile` 通过；异步下载结构与同步一致（`result.ocrResults[].prunedResult.rec_texts`）；未获「同步」不 commit/push |
| 2027-01-02 | `【Rules-语英试卷】.md` 1.10 / 4.1 / 4.6.1 / 快捷指令 | 语英口径固化：新增 1.10 表格格式（匹配表等统一转 GFM 竖线 MD 表，不用 HTML `<table>`，单元格内换行沿用 `<br>`）；图片默认不处理（保留网络链接或页码占位，不裁图/不内嵌/不本地化，base64 仅离线兜底且须明确要求）；4.1 与快捷指令表述同步 | 部分预览器不渲染内嵌 HTML 表格会整段显标签源码；扫描卷小图 base64 内嵌曾致超长行列表乱码 | 两份八上英语期末卷匹配表已转 GFM 竖线表（各 1 表 4 行、竖线对齐）；填空线残留 0、base64 0、`$` 成对；台账已补登；未获「同步」不 commit/push |

> **文档维护原则**：仓库根 `README.md` 是题库应用与试卷解析工具链的唯一总入口；`tools/` 各子目录不再放独立 README，专题操作手册（如 pdf2md 手册）放在对应工具目录并在本文件 2.9 索引；规则细节以《【Rules-数理化试卷】》为准，本 README 只做导航与操作摘要，二者冲突时以 Rules 为准。
