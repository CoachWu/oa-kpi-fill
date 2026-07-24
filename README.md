# oa-kpi-fill

> 芒果 TV OA 季度绩效自动填写 Skill — AI 是"脑"(理解+决策),脚本是"手"(浏览器操作)。

一个配合 AI Agent 使用的 Skill,自动填写 OA (`oa.imgo.tv`) 季度绩效。包含两个独立流程:

- **填绩效目标**:从 Confluence wiki 抓取目标表,按登录人筛选,填入 OA 表单并保存
- **填个人自评**:从主 wiki 得分列 + 个人 wiki 提取分数,填入自评表单并保存(不提交)

## 特性

- 🧠 **AI 主导**:理解 wiki 内容、筛选责任人、匹配分数、生成描述文本、核验正确性
- 🤖 **脚本辅助**:`fill_kpi.py` 只做浏览器操作(打开/导航/dump/填入/保存)
- 🔐 **登录态持久化**:复用本机 Chrome,登录一次后自动记住(profile 存在 `~/.oa-kpi-fill/chrome-profile`)
- 🗂 **新标签页操作**:填写时新开标签页,不覆盖当前列表页
- 🧩 **Agent 无关**:不绑定特定 Agent,可用于 Claude / TRAE 等任意支持 Skill 的 Agent

## 前置条件

- Python 3.8+
- 本机已安装 Chrome
- Python 依赖:`playwright`、`beautifulsoup4`

```bash
pip install playwright beautifulsoup4
```

> 脚本使用本机 Chrome,无需 `playwright install` 下载浏览器。若 `uv` 可用,脚本会自动用 `uv run python3` 重跑自身。

## 安装

将 `oa-kpi-fill/` 目录拷贝到你的 Agent 的 skills 目录下:

```
.claude/skills/oa-kpi-fill/        # Claude
.coding/skills/oa-kpi-fill/        # TRAE / 其他 Agent
```

目录结构:

```
oa-kpi-fill/
├── SKILL.md          # Skill 定义(Agent 读取)
└── fill_kpi.py       # 浏览器操作脚本
```

## 使用

通过 AI Agent 触发(示例触发语):

- **填绩效目标**:"填绩效目标 / 填目标 / 填OA绩效" + 绩效目标 wiki URL + 个人 wiki URL + 季度
- **填个人自评**:"填自评 / 填个人自评" + 绩效目标 wiki URL + 个人 wiki URL + 季度

首次运行需在弹出的 Chrome 中手动登录 OA 和 wiki,之后自动复用登录态。

详细流程见 [`oa-kpi-fill/SKILL.md`](oa-kpi-fill/SKILL.md)。

## 工作原理

```
Agent 读取 SKILL.md
  → 收集 wiki URL + 个人 wiki URL + 季度
  → 脚本 dump wiki 页面文本 (.txt)
  → Agent 理解内容:目标表 / 分数 / 责任人
  → Agent 生成指令 JSON (goals_instr.json / selfassess_instr.json)
  → Agent 核验(条数 / 权重 / 分数来源)
  → 脚本按指令填写 OA 表单并保存
```

## 配置

Chrome profile 位置定义在 `fill_kpi.py` 的 `PROFILE_DIR` 常量:

```python
PROFILE_DIR = str(pathlib.Path.home() / ".oa-kpi-fill" / "chrome-profile")
```

登录态存在用户主目录下,不随 skill 安装位置变化,避免沙箱 / 临时目录运行时会话丢失。

## 排错

| 现象 | 解决 |
|------|------|
| wiki dump 失败 | 检查 wiki 登录(大芒果仓库 SSO,首次需手动登录) |
| 自评按钮未出现 | 目标可能未保存/提交,或状态未到「待自评」 |
| 填了界面没显示 | layui 控件变化,需调整脚本选择器 |
| 换季度 | 从 wiki URL 自动解析(如 OTT2026Q2),或 `--period` 传入 |

## License

[MIT](LICENSE)
