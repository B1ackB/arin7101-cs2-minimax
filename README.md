# ARIN7101 Final Project：职业 CS2 防守方是否在“最优随机化”？

**Do Professional CS2 Defenders Play Minimax? Testing Equal Payoffs, Serial Independence and Exploitability of CT Setups**

更新日期：2026-11-30。
状态：分析计划已于 2026-11-29 冻结；全部实验、报告、网页与 22 页英文主汇报幻灯片（外加 3 页 Q&A 备份页，含 ~17.3 分钟讲稿备注与 4 人分工）已完成。2026-11-30 按 GitHub issue #1–#4 完成：战队实体归一化（72 → 69 队）、5 图跨地图复现、贝叶斯与无监督补充分析、2×2/Bellman MDP 补充、校准与管线对齐、跨平台修复，图表统一为英文 16:9。待办：补充 Group ID（如有）、完成站位标签人工核验并录制视频。

**一句话结论：**在 763 张 S 级 Dust2 地图（14,851 个回合）上，职业 CT 的站位选择与 minimax 预测一致：
- 两种站位的胜率差为 +0.12 个百分点，在 ±5pp 内可以判定为等价；
- 控制经济后，站位前后基本独立；
- 近期历史不提供可被利用的额外预测。

跨地图补充（冻结后、探索性）：在 5 张主流水平图（Dust2 / Mirage / Inferno / Ancient / Anubis，合计 **71,169** 回合、3,615 张地图）上等收益全部成立；Inferno、Ancient、Anubis 存在轻度序列/历史惯性，但 RQ3b 显示“出乎意料”的站位均不带来胜率（0 胜率可利用性），见 `results/multimap/notes.md`。

## 核心交付

| 交付物 | 位置 | 用途 |
|---|---|---|
| 项目报告 | [项目报告/项目报告.docx](项目报告/项目报告.docx)、[项目报告.pdf](项目报告/项目报告.pdf) | 23 页完整报告（含冻结后补充分析 8.1 节）；附录 C 是幻灯片与视频的逐页素材对照 |
| 英文幻灯片 | [汇报幻灯片/CS2_Minimax_Slides.pptx](汇报幻灯片/CS2_Minimax_Slides.pptx)、[.pdf](汇报幻灯片/CS2_Minimax_Slides.pdf) | 22 页主汇报 + 3 页 Q&A 备份（16:9），含 4 人分工讲稿备注（MA Hengchao S01–05 / RUI Haojun S06–09 / HUANG Junzhe S10–16 / WU Zhentao S17–22，约 2,247 词 / 17.3 分钟；S23–25 为 Q&A 备份页）；队伍名录读自 `汇报幻灯片/team.json`，数字自动读取结果文件，`node analysis/build_slides.js` 重新生成 |
| 交互网页 | `web/index.html` | 回合战术板、结论、数据、方法、校准、各研究问题结果；可用于录屏 |
| 实验过程与结果 | [项目文档/07_实验过程与结果.md](项目文档/07_实验过程与结果.md) | 实验流程和结果的文字总入口 |
| 结果文件 | `results/` | 所有结果表、原始图（英文 16:9）、各部分 notes.md、偏离记录 |
| 冻结后补充分析 | [results/supplementary/notes.md](results/supplementary/notes.md)、[results/multimap/notes.md](results/multimap/notes.md) | issue #1–#4：无监督站位、贝叶斯、2×2 收益矩阵、跨地图复现 |

---

## 一、本地环境搭建

以下步骤在 macOS 和 Linux 上验证过；Windows 见下方说明。

### 1. 准备 Python（≥ 3.10）

```bash
python3 --version          # 应显示 3.10 或更高
```

没有的话，到 python.org 下载安装，或者用 Homebrew：`brew install python`。

**Windows：**下文的 `python3` 一律换成 `python`（或 `py -3`）；`source .venv/bin/activate` 换成 `.venv\Scripts\activate`。所有脚本都按 UTF-8 读写文件，`run_all.py` 会给子进程设置 `PYTHONUTF8=1`，中文 Windows（GBK）下也能运行；单独运行某个脚本出现编码错误时，先执行 `set PYTHONUTF8=1`。

### 2. 创建虚拟环境并安装依赖

在项目根目录（`Final Project/`）执行：

```bash
cd ~/Documents/ChatGPT/HKU-course/7101/"Final Project"   # 换成你的实际路径
python3 -m venv .venv
source .venv/bin/activate          # Windows：.venv\Scripts\activate
pip install -r requirements.txt
```

以后每次打开新终端，都要先 `source .venv/bin/activate`。

### 3. 准备数据

数据放在 `data/cs2-s-tier-demos/clean-v1/`。如果文件夹已经存在，说明数据已经下载好，可以跳过这一步。

组员第一次获取数据，或者数据丢失时，运行：

```bash
python3 analysis/download_data.py          # 主分析所需，约 270 MB
python3 analysis/download_data.py --all    # 另外下载 1.4 GB 的球员轨迹 tracks.npy（可选）
```

- 脚本只用 Python 标准库，会逐个文件校验 SHA-256。
- 已下载且校验通过的文件会自动跳过，中断后可以直接重跑。
- 对照数据（TAGNet 的 697 回合）放在 `tmp/source-audit-20261129/`，**不入库**（`tmp/` 已加入 .gitignore）。只有冻结前的核验脚本 `00_feasibility_check.py`、`01_new_data_verification.py` 需要它；需要时从 TAGNet 论文仓库检出 commit `e3a651324a4015183a302706d1288341cb25aa27` 放到该目录。主分析和 `run_all.py` 不依赖它。

### 4. 复现全部结果

```bash
python3 analysis/run_all.py --check
```

- 大约需要 1 分钟。
- 会依次运行：数据模块、标签有效性、RQ1、RQ2、RQ2b、RQ3、汇总图，最后生成网页。
- 加 `--check` 时，跑完会和 `results/summary/key_numbers_reference.json` 比对，正常输出“复现检查：全部一致”。
- 加 `--full` 时，还会重跑检验校准的模拟（多进程并行，4 核约 20–30 分钟；`--jobs N` 指定进程数），一般不需要。
- 加 `--supp` 时，还会运行冻结后补充分析（无监督站位、2×2 收益矩阵、跨地图、贝叶斯），约 3–5 分钟。贝叶斯部分需要先 `pip install -r requirements-supp.txt`。
- 若有意更新关键数值基准，可运行 `python3 analysis/run_all.py --update-ref` 将 `results/summary/key_numbers.json` 同步到 `results/summary/key_numbers_reference.json`。

### 5.（可选）重新生成 Word 报告

报告由 Node.js 脚本生成。只有修改了结果或报告内容时才需要重新生成：

```bash
brew install node                          # 需要 Node.js 18+
cd analysis && npm install                 # 只需安装一次：按 analysis/package.json 装 docx
cd .. && node analysis/build_report.js     # 输出到 项目报告/项目报告.docx
```

`run_all.py` 检测到 node 时会自动执行这一步；没装 `docx` 包时会跳过，不影响其他结果。

---

## 二、打开网页

任选一种方式：

1. **双击启动：**macOS 双击 `web/启动网页.command`；Windows 双击 `web/启动网页.bat`。
   macOS：在 Finder 里双击 `web/启动网页.command`，浏览器会自动打开 http://localhost:8765 。
   - 第一次运行如果提示“无法验证开发者”，右键点击该文件，选“打开”。
   - 端口被占用时，脚本会自动换成 8766、8767……
2. **终端启动：**
   ```bash
   cd web
   python3 -m http.server 8765
   ```
   然后在浏览器打开 http://localhost:8765 。按 `Ctrl+C` 停止。
3. **直接打开：**双击 `web/index.html` 也能看。数据都已内嵌，不需要联网。

网页内容：
- 回合战术板：可以按队伍翻看 809 个真实回合在 10 秒时的 CT 站位（右上角支持一键 `EN / 中文` 切换，默认英文）。
- “三个答案”结论带。
- 数据、测量、方法、校准、各研究问题的结果与稳健性检查。
- 更多发现、5 张主流地图跨拓扑复现、Stat-ML 三角验证（贝叶斯 NUTS/Laplace/ADVI、空间 2D GMM + 4 时点 HMM、全回合 15s T 意向 2×2 博弈 + MR12 Bellman MDP）、局限和偏离记录。

鼠标悬停在图上可以看具体数值；点击队伍风格图中的队伍名，会跳到它的回合。

**录屏建议：**浏览器宽度 ≥ 1280 像素效果最好；窄于 980 像素时会切换为手机版单栏布局。

---

## 三、注意事项

### 研究规范

- **分析计划已冻结。**`项目文档/01_分析计划_预注册.md` 的 SHA-256 记录在 `01a_冻结记录.md` 中，**不要再修改 01**。之后对分析的任何改动，都写进 `results/deviations.md`，并在汇报中披露。
- **否定结果同样要报告。**三个主假设都没有被拒绝，这本身就是结论，不要为了“有发现”去换方法或换样本。
- **主数据不要用 `rounds.bomb_site`。**这个字段在两份数据里都几乎全部记为 B 点，是解析错误。需要 T 方进攻点时，用 `round_bomb.parquet` 的 `site`。
- **新的分析请通过 `analysis/data.py` 的 `load_main()` 取数据**，保证样本和站位定义与主分析一致。

### 数据与使用条款

- cs2-s-tier-demos 仅限**非商业研究和教学**使用（见 `data/cs2-s-tier-demos/TERMS.md`）。汇报中只展示队伍名，不展示选手的 steamid 等个人标识。
- 引用要求：
  - zhangx1ang 的 Kaggle 数据集 “CS2 S-Tier Demos (Parquet)”（GitHub 镜像 weyoung-open-lab/cs2-s-tier-demos）；
  - TAGNet 论文（DOI 10.1109/TG.2026.3745970）及其仓库。报告的参考文献中已列出。
- `data/` 约 1.6 GB，**不要提交到 git 或上传到共享盘**。组员各自用 `download_data.py` 获取（`.gitignore` 已排除）。

### 运行环境

- 脚本中的路径都是相对项目根目录推算的，项目文件夹可以整体移动；但请保持内部结构不变。
- `run_all.py` 会把各子脚本的工作目录设为 `系统临时目录（tempfile.gettempdir()）`，这是为了避免和数据文件夹里的同名文件冲突，属于正常现象。
- 图中的中文字体会依次尝试 PingFang SC、Noto Sans CJK SC 等。如果中文显示为方框，安装任意一种中文字体后重跑即可。
- 置换检验和 bootstrap 都固定了随机种子 7101。不同机器上的数字应完全一致；如果最后几位小数不同，多半是依赖版本不同，请对照 `requirements.txt`。

### 待办

1. **人工核验：**两名组员在看不到标签的情况下，分别打开 `results/e1/review_images/` 中的 60 张图（V01–V60），独立填写 `results/e1/rating_sheet.csv`（A 侧重 / B 侧重 / 无法判断）。完成后运行 `python3 analysis/e1_human_kappa.py` 计算 κ（标准 ≥ 0.7，同时报告剔除 U 与 U 计为不一致两种口径）。答案在 `results/e1_answer_key_DO_NOT_OPEN/answer_key.csv`（不入库，评审在自己的克隆里看不到；2026-11-30 已用新种子 20261130 重新抽样，脚本自动排除 `results/e1/excluded_v1_rounds.csv` 中记录的已作废第一批 R01–R60 所在回合，与本批零重叠）。重跑 `run_all.py` 不会覆盖已有的 `V01..V60.png` 或 `rating_sheet.csv`。
2. **幻灯片与视频：**22 页英文主汇报幻灯片（外加 3 页 Q&A 备份页，`汇报幻灯片/CS2_Minimax_Slides.pptx` / `.pdf`）与 4 人讲稿备注已生成，4 位组员姓名已写入 `汇报幻灯片/team.json`；如分配到 Group ID，将其填入 `team.json` 的 `group_id` 并重跑 `node analysis/build_slides.js` 即可自动更新首页，随后按每人约 4.2–4.5 分钟分段出镜录屏（总计约 17.3 分钟）。
3. **提交前：**已完成人类 κ 后重跑 `node analysis/build_slides.js` 与 PDF 导出以同步第 7/21 页核验状态；确认 `汇报幻灯片/team.json` 中的 Group ID。

---

## 四、文档导航

| 文档 | 内容 |
|---|---|
| [00 项目总览](项目文档/00_项目总览.md) | 题目、研究问题、贡献、设计原则 |
| [01 分析计划（预注册，已冻结）](项目文档/01_分析计划_预注册.md) | 变量、样本、检验、结果解读规则 |
| [01a 冻结记录](项目文档/01a_冻结记录.md) | 冻结日期与哈希 |
| [02 评估框架](项目文档/02_评估框架.md) | 六层评估与“合格”检查清单 |
| [03 数据审计与处理规则](项目文档/03_数据审计与处理规则.md) | 数据核验、bomb_site 异常、跨管线一致性 |
| [04 执行计划](项目文档/04_执行计划_两周.md) | 工作包与日程 |
| [05 汇报结构与评分对照](项目文档/05_汇报结构与评分对照.md) | 幻灯片大纲、评分自查 |
| [06 相关工作与原创性边界](项目文档/06_相关工作与原创性边界.md) | 文献、与 TAGNet 的区别、可以声称的内容 |
| [07 实验过程与结果](项目文档/07_实验过程与结果.md) | 实验流程、校准、主结果、稳健性 |
| [补充分析说明](results/supplementary/notes.md) | 冻结后追加的 S_km、贝叶斯、2×2 收益矩阵（GitHub issue #1–#3） |

## 五、代码说明

| 文件 | 作用 |
|---|---|
| `analysis/data.py` | 共享数据模块：样本规则、站位标签、序列、协变量 |
| `analysis/rq1_equal_payoff.py` | RQ0 队伍风格、RQ1 等收益及稳健性 |
| `analysis/rq2_serial.py`、`rq2b_permutation.py` | RQ2 序列独立、输后换站位（置换版）、复核 TAGNet |
| `analysis/rq3_predict.py` | RQ3 可预测性、RQ4 T 方是否利用 |
| `analysis/sim_harness.py` | 检验校准模拟（第一类错误、功效、覆盖率） |
| `analysis/e1_label_validity.py` | 标签有效性、人工核验材料 |
| `analysis/make_summary.py` | 汇总关键数字（含 Holm 校正）、补充图、网页数据 |
| `analysis/build_web.py` | 生成 `web/index.html` |
| `analysis/sup_skm.py` | 冻结后补充：k-means / GMM 无监督站位表征（issue #3） |
| `analysis/sup_bayes.py` | 冻结后补充：贝叶斯 RQ1 / RQ2 Markov / RQ2b，NUTS–Laplace–VI 对比与 ROPE 仿真（issue #2，需要 jax + numpyro） |
| `analysis/sup_payoff2x2.py` | 冻结后补充：CT 站位 × T 下包点的 2×2 收益矩阵（issue #1 剩余部分） |
| `analysis/sup_multimap.py` | 冻结后补充：Mirage / Inferno / Ancient / Anubis（含 Dust2 共 5 张图） 跨地图复现（issue #1） |
| `analysis/plotstyle.py` | 全部图表的统一样式（英文、16:9、配色） |
| `analysis/e1_human_kappa.py` | 人工核验评分完成后计算 κ |
| `analysis/build_report.js` | 生成 `项目报告/项目报告.docx` |
| `analysis/run_all.py` | 一键复现入口 |
| `analysis/download_data.py` | 下载并校验主数据 |
| `analysis/00_feasibility_check.py`、`01_new_data_verification.py` | 冻结前的可行性检查与数据核验（只用模拟胜负） |

## 六、目录结构

```text
Final Project/
├── README.md               ← 本文件
├── requirements.txt        ← Python 依赖
├── 项目报告/               ← 项目报告.docx / .pdf
├── web/                    ← index.html、启动网页.command、README.txt
├── 项目文档/               ← 研究设计文档 00–07、冻结记录
├── analysis/               ← 全部代码
├── assets/radar/           ← Dust2 官方小地图（Awpy 1.2.3 / Valve，仅作教学展示，见 README.txt）
├── results/                ← 结果表、图、notes.md、deviations.md
│   ├── rq1/ rq2/ rq3/      ← 各研究问题
│   ├── calibration/ e1/    ← 检验校准、标签有效性（含人工核验材料）
│   └── summary/            ← 关键数字、补充图、网页数据
├── data/                   ← 主数据（约 1.6 GB，不入库）
├── tmp/                    ← 本地临时文件（TAGNet 对照数据等，不入库）
├── 参考资料/  课程要求/     ← 作者邮件/ 只在本地（含个人邮箱，已加入 .gitignore）
```

## 七、原始材料

- [TAGNet 论文（作者托管版，13 页）](<参考资料/TAGNet-CS2/TAGNet_ToG_final定稿.pdf>)
- [原作者邮件回复摘要](参考资料/作者邮件摘要.md)（原邮件含个人邮箱，只保存在本地，不入库）
- [课程项目要求](<课程要求/ARIN_7101_Final_Project_Guidance.pdf>)
