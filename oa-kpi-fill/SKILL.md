---
name: oa-kpi-fill
description: 填写芒果 OA (oa.imgo.tv) 季度绩效。两个独立流程:① 填绩效目标(从 wiki 抓目标表填入 OA 表单);② 填个人自评(从 wiki+个人wiki 提取分数填入自评表单)。AI 负责理解 wiki 内容和匹配分数,脚本只做浏览器操作。用户说"填绩效/填目标/填自评/填OA绩效"时调用。
---

# OA 季度绩效填写(AI 主导 + 脚本辅助)

**核心理念:AI 是"脑"(理解+决策),脚本是"手"(浏览器操作)。**
脚本(`fill_kpi.py`)只做:打开浏览器、导航、dump 页面文本、按 AI 生成的指令填入文本、点保存。
所有"理解 wiki 内容 / 筛选责任人 / 匹配分数 / 生成描述文本 / 核验正确性"由 AI(AI 会话)完成。

## 两个独立流程

### 流程 A:填绩效目标
用户说"填绩效目标/填目标/填OA绩效"时触发。从 wiki 抓目标表,按登录人筛选,填入 OA 表单并保存。

### 流程 B:填个人自评
用户说"填自评/填个人自评"时触发。从主wiki得分列+个人wiki提取分数,填入自评表单(my_mark_desc)并保存(不提交)。

## 通用步骤(两个流程都要)

### 1. 收集输入
向用户要:
- **绩效目标wiki URL**(如 https://wiki.imgo.tv/display/ATAP/OTT2026Q1)
- **个人wiki 链接**(个人工作量评估wiki,如 https://wiki.imgo.tv/pages/viewpage.action?pageId=XXX)

用户给出后再下一步。

### 2. 确保环境
脚本自举依赖:若 playwright/bs4 不可导入,且 `uv` 可用,会自动用 `uv run python3` 重跑。否则需手动:
  pip install playwright beautifulsoup4
(脚本使用本机 Chrome,无需 playwright install 下载浏览器。OA 和 wiki 的登录态保存在用户主目录下的固定 profile 目录(路径见 `fill_kpi.py` 中 `PROFILE_DIR` 常量),首次需手动登录,之后自动复用,不随 skill 安装位置变化。)

### 3. 用脚本 dump wiki 内容(AI 读取后分析)
  cd <skill 目录,即 fill_kpi.py 所在位置>
  python3 fill_kpi.py dump --url "<wikiURL>" --out wiki_main
  python3 fill_kpi.py dump --url "<个人wikiURL>" --out wiki_personal
脚本会打开浏览器、登录(首次需手动,之后 profile 记住)、dump 页面文本到 `wiki_main.txt` / `wiki_personal.txt`。
**AI 读取这些 .txt 文件**,理解内容(目标表/分数/责任人)。

## 流程 A:填绩效目标

### A1. AI 分析主 wiki 文本
读取 `wiki_main.txt`,理解:
- 表格结构(表头:主要业务职责|目标达成评分标准|业务目标完成情况|权重|得分|责任人)
- 每行目标的:职责文本、评分标准(5段,对应9.5/8.5/7.5/6.5/<6.5五档)、权重、得分、责任人
- 按登录人筛选(责任人列含登录人姓名的行)
- goal2 备注「个人工作量评估wiki链接」替换为用户提供的个人wiki链接

### A2. AI 生成指令文件
生成 JSON 文件 `goals_instr.json`:
```json
[
  {"zhize": "职责全文(含个人wiki链接替换)", "biaozhun": ["档1","档2","档3","档4","档5"], "weight": "10"},
  ...
]
```
- zhize: 用 wiki 页面的渲染文本(inner_text 等价),保留换行格式
- biaozhun: 5 段评分标准,按 wiki <p>/换行切分;不足 5 段补齐
- weight: 纯数字(如 "10",不含%)

### A3. AI 核验
**填之前先核验**(AI 自己检查):
- 目标条数是否正确(对比 wiki 表中该责任人的行数)
- 权重合计是否 100%
- goal2 的个人wiki链接是否已替换
- 评分标准是否每条都有 5 段

### A4. 脚本填写
  python3 fill_kpi.py fill --instructions goals_instr.json --mode goals --period <季度,如2026Q1>
脚本:打开 OA -> 新增或编辑当季表单 -> 按指令逐条填入 -> 校验权重 -> 保存。

### A5. 监控
- `[fill] 第 N/M 条 OK` 逐条填入
- `[check] 行数=N 权重=[...] 合计=100` 校验
- `[save] 已保存` 完成

## 流程 B:填个人自评

### B1. AI 分析两个 wiki 文本
读取 `wiki_main.txt` 和 `wiki_personal.txt`,理解:
- 主 wiki:哪些目标有得分(量化目标,如报错率->得分X分)
- 个人 wiki:哪些目标有分数(定性目标,如重点项目->8.5、能力成长->7、专利->5、质量->10)
- **AI 智能匹配**:将个人wiki的分数对应到主wiki的目标(基于内容理解,非硬编码)

### B2. AI 生成 my_mark_desc 文本
参考 2025Q4 已完成绩效的样式(可让脚本 dump 一份查看):
- 量化目标(主wiki有报错率+得分): `报错率：X%\n\n得分：Y分`
- 有分支的目标(完成度/完成量/最终得分): `完成度得分：X分\n\n完成量加分：Y分\n\n最终得分：Z分`
- 重点项目等有详细描述的目标: 按 wiki 原样写实际内容(去掉"XX考核项："前缀),如 `OTT首页竖屏改版-大屏产品技术部重点项目，核心参与+1.0分，该项得分：8.5分`
- 单一分数目标: `得分：X分` 或 wiki 原样(去掉"XX考核项："前缀)
- **每条目标都必须有分数**(从主wiki或个人wiki找)
- **去掉前缀**:个人wiki里"重点项目完成情况考核：""能力成长考核项：""专利考核项：""质量问题考核项："这类前缀不要写进 my_mark_desc,只写实际内容

### B3. AI 核验
**填之前先核验**:
- 每条目标的分数是否都找到了来源
- 分数和目标的对应关系是否正确(AI 理解内容,不是机械匹配)
- my_mark_desc 文本格式是否符合 2025Q4 样式
- 重点项目等有详细描述的目标是否按 wiki 原样写(不含"考核项"前缀)

### B4. 脚本填写
生成 JSON 文件 `selfassess_instr.json`:
```json
[
  {"index": 0, "text": "完成度得分：7.5分\n\n完成量加分：0.6分\n\n最终得分：8.1分"},
  {"index": 1, "text": "OTT首页竖屏改版-大屏产品技术部重点项目，核心参与+1.0分，该项得分：8.5分"},
  ...
]
```
  python3 fill_kpi.py fill --instructions selfassess_instr.json --mode selfassess --period <季度>
脚本:打开 OA -> 用 JS 拦截 window.open 提取 editKpi URL -> 新开标签页打开编辑页(不覆盖列表页) -> 按指令逐条填入 my_mark_desc -> 保存(不提交,浏览器保持打开供核对)。

### B5. 监控
- `[self] 第 N/M 条已填: ...` 逐条填入
- `[self] 已保存自评` 完成(用户自行点「提交自评」)

## 排错
- wiki dump 失败:检查 wiki 登录(大芒果仓库 SSO,首次需手动登录,之后持久化记住)。
- 自评按钮未出现:目标可能未成功保存/提交,或状态未到「待自评」。
- 填了界面没显示:layui 控件变化,需调整脚本选择器。
- 换季度:从 wiki URL 自动解析(如 OTT2026Q2),或通过 `--period` 传入。

## OA 表单结构(排错参考)
- 目标表单:每 goal=表格5行(职责 textarea.kpi_item_textarea.work rowspan5 + 5个评分标准 textarea.kpi_target_textarea + 权重 input.weight + 「+」按钮 add_kpi_item_row)。
- 自评表单:每 goal 一行,my_mark_desc = textarea.my_mark_desc(第5列),leader_mark_score = input(第7列)。
- 编辑入口:找该季行的 a[lay-event='edit'] 按钮;自评入口:a[text='自评']。
- 保存:button:has-text('保存')。保存后编辑表单弹窗会自动关闭(window.close),脚本已禁用。
