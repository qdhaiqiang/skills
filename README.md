# Skills

Agent Skills 集合，适用于 pi、Claude Code、Codex 等 AI 编码助手。

## 安装

### npx 一键安装（推荐，所有 Agent 通用）

```bash
# 安装所有 skill
npx skills@latest add qdhaiqiang/skills

# 单独安装某个 skill
npx skills@latest add qdhaiqiang/skills --skill biaoshu-tender-analyzer
npx skills@latest add qdhaiqiang/skills --skill rejoin-weekly-report
npx skills@latest add qdhaiqiang/skills --skill screen-demo-video
npx skills@latest add qdhaiqiang/skills --skill writer-biaoshu-docx
```

这会将 skill 安装到 `~/.agents/skills/`，pi、Claude Code、Codex 启动时自动发现并加载。

### pi 用户

```bash
pi install git:github.com/qdhaiqiang/skills
```

## 可用 Skills

### biaoshu-tender-analyzer

按《招标项目适配性自动评估框架》对招标公告/招标文件做七步评估，输出项目适配度得分（0~100）、招标预估得分与 Go/No-Go 推荐结论，并给出带原文溯源的 Markdown 分析报告。

```bash
npx skills@latest add qdhaiqiang/skills --skill biaoshu-tender-analyzer
```

**使用方式**：

1. 粘贴招标公告或招标文件文本（PDF 转出的 Markdown/纯文本均可），对 Agent 说：**"分析一下这个项目能不能投"** 或 **"评估一下中标赢面"**
2. Agent 自动识别 FULL（全文精评）/ SCREENING（公告初筛）模式，按框架执行七步流水线并检查 V01~V07 硬性否决规则
3. 输出适配度得分、逐项估分明细、否决/风险清单与澄清建议；需要程序解析时可附加 JSON 结构化输出

**特性**：
- 红创评估可叠加私有企业档案，按平台核查 CA，按日期、角色、金额及签章核对同类合同，详见 [Skill 入口](biaoshu-tender-analyzer/SKILL.md)
- 三类条款后果严格区分：资格废标项 / 采购需求隐性门槛 / 评分加分项
- 每个扣分项/否决项必须附招标文件原文短句 + 章节定位，无依据不判定
- 时效判断以抓取时间为唯一基准，杜绝用旧日期误判

### rejoin-weekly-report

从本地 [rejoin](https://github.com/badlogic/rejoin) 工具扫描多个 Agent（pi、codex、claude）在多个项目上的开发会话日志，自动汇总生成个人周报（Markdown + HTML）。

```bash
npx skills@latest add qdhaiqiang/skills --skill rejoin-weekly-report
```

**使用方式**：

1. 确保 rejoin 已安装并在运行
2. 对 Agent 说：**"生成本周周报"** 或 **"帮我汇总这周的开发工作"**
3. Agent 自动调用本 skill，扫描 rejoin 数据库，生成周报

**特性**：
- 直读 rejoin SQLite 数据库，无需 HTTP API
- 支持通过 `--exclude` 排除指定项目
- 按项目归类汇总，生成 8 模块标准周报
- 输出 Markdown + 蓝白主题 HTML
- 会话摘要会自动去噪，避免直接截取 pi / codex prompt 开头造成生硬展示
- HTML 文件名、页面标题与周报标题保持一致
- 仅以本地 rejoin 会话为数据源，不读取 git commit / PR / 仓库变更历史

### screen-demo-video

把软件操作录屏（后台/IDE/PLC 工具演示）做成带中文旁白、逐句字幕、顶部章节进度条、行驻式运镜与控件标注的讲解视频。合成层用 HyperFrames，本 skill 负责业务流水线与交付前的七道验收。

```bash
npx skills@latest add qdhaiqiang/skills --skill screen-demo-video
```

**使用方式**：

1. 给出录屏文件，对 Agent 说：**"处理这段录屏，做成讲解视频"**（或"做成 PC 版 + 手机竖版"）
2. Agent 先确认两件事：**观看端**（PC 2560×1440 / 手机竖屏 9:16）与**声音来源**（保留原声 / 补录旁白 / 混合，补录默认微软中文男声 `zh-CN-YunxiNeural`）
3. 之后按流水线走：切 span → 音频对齐 → 词级转写 → `plan.mjs` 分镜 → 接触表逐框核对 → 分段渲染 → 七道验收 → 交付

**特性**：
- 顶部章节进度条：一段=一章、段内带章名与当前章高亮，进度按各章真实时长推进，分段渲染拼接后连续不跳
- 进度条不压画面：PC 版画顶留专用带、录屏等比缩到带子下方；配色由 `scripts/bar-theme.mjs` 抽帧量出来后按片子底色选深/浅（都不刺眼，对比度 ≥4.5:1）
- 真实录屏一律 1.0× 不倍速，要缩短只能按段落裁且切点落在停顿里
- 补录旁白默认微软中文男声（`zh-CN-YunxiNeural` 云希，备选云扬/云健）
- 每个放大框/点击框压在真实文字或按钮上，坐标按源帧实测，交付前逐个核对
- 竖屏版字幕放在录制卡片下方的独立字幕带，全片固定字号（文字长了只换行）
- 静默但有操作的段落不空转：关键词浮层随语音逐个弹入
- 交付前必须证明旁白真的混进成片（逐拍能量与纯铺底窗口对照）
- 自带 21 个量具脚本（转写、能量、运镜节奏、标注出画、空白取景、进度条配色、音质对照等）与横竖屏工程模板

### writer-biaoshu-docx

按招标文件格式模板编写、修改与验收中文投标书/响应文件 DOCX（商务标、技术标、资格证明、业绩、实施方案、系统截图与图注、目录页码）。

```bash
npx skills@latest add qdhaiqiang/skills --skill writer-biaoshu-docx
```

**使用方式**：

1. 提供招标文件（含“投标文件格式”模板）、“招标包”素材目录与输出目录，对 Agent 说：**“按招标模板编写投标书”** 或 **“在当前 V3 版本上继续修改标书”**
2. Agent 先在指定目录创建项目文件夹，按招标需求生成高保真 HTML 原型页面（功能项只多不少），再按模板样式编写商务与技术部分
3. 交付前自动做需求偏离核对、基线保护写回、PDF/PNG 空白页体检与目录页码同步

**特性**：
- 模板样式优先复用，封面、承诺书、表格不擅自改版；投标人、日期与报价规则统一
- 技术标覆盖背景需求、框架设计（imagegen 中文架构图）、C4 功能设计、实现页面、实施计划与售后保障
- 商务数据、合同与人员材料从“招标包”挖掘，业绩按业务相关性匹配，偏离表按实填写并反馈
- 自带基线保护写回（`baseline_guard.py`）、目录页码同步（`sync_toc_pages.py`）与渲染体检（`render_preview.py`）

## 目录结构

每个 skill 是一个独立目录，包含 `SKILL.md` 入口文件和配套脚本：

```
├── package.json              # pi 包清单
├── biaoshu-tender-analyzer/
│   ├── SKILL.md              # 评估入口：输入契约、模式识别、工作流程
│   └── references/           # 完整评估框架（基线、七步流水线、否决规则、评分、输出契约）
├── rejoin-weekly-report/
│   ├── SKILL.md              # skill 入口（名称、描述、使用说明）
│   ├── scripts/              # 辅助脚本
│   │   ├── scan_sessions.py
│   │   └── generate_report.py
│   └── references/           # 参考文档
│       └── template.md
├── screen-demo-video/
│   ├── SKILL.md              # 流水线与硬性口径
│   ├── references/           # targets / pipeline / verification / pitfalls
│   ├── scripts/              # 量具与转写脚本（含 tools/ 坐标量具）
│   └── assets/templates/     # 横屏(PC) 与竖屏(手机) 工程模板
├── writer-biaoshu-docx/
│   ├── SKILL.md              # 模板保真、内容编写与版式验收规范
│   ├── references/           # OOXML 实操配方
│   └── scripts/              # 基线保护、目录页码同步、渲染体检脚本
└── README.md
```

## 贡献

欢迎提交 PR 添加新的 skill。每个 skill 需遵循以下规范：

1. 目录名与 `SKILL.md` frontmatter 中的 `name` 字段一致（小写，连字符分隔）
2. `SKILL.md` 必须包含 `name` 和 `description` 字段
3. 脚本使用相对路径引用 skill 目录内的资源

## License

MIT
