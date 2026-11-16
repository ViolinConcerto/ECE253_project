# ECE 253 团队进度与 AI 交接

**项目** · Adaptive Document Image Preprocessing for Robust OCR under Low Light, Local Shadows, and Blur  
**成员** · Wen-Chieh Lo · Jing-Hua Chang · Chaojie Ren  
**基准文档** · Fall 2026 Revised Project Proposal，§4–6  
**最近更新** · 2026-11-15（Pacific Time）  
**当前阶段** · Pilot 与数据准备。E1 共用评测入口已在合成页上跑通 OCR，B1 固定基线已有第一轮合成 CER/WER。真实试拍待采集。其余成员的进度待首次登记。  
**团队共享位置** · 待填团队可共同编辑的位置。若使用 Git，建议将本文件放在仓库根目录，作为三人共用的交接入口。

## 1. 今天从哪里开始

1. **共同**选 1–2 个候选开发页做 pilot。同一页先拍清晰参考，再试低光、阴影和模糊。统一 `page_id`、条件标签、裁剪方式和 transcript 格式后，再扩拍到全部条件。
2. **评测负责人（建议 Chaojie）**在 pilot 上跑通一条 `原图 → 统一裁剪/灰度 → Tesseract → CER/WER`，留下运行命令和一份结果。三条方法分支都接这套评测。
3. **三位方法负责人**并行启动各自的两个固定基线。Jing-Hua 在 pilot 阶段优先确认 Bako 能否运行。Chaojie 可先做 unsharp 和已知 PSF 的 Wiener 对照，再接边缘估计。Wen-Chieh 可先跑固定 gamma 和 CLAHE 网格。
4. **每人**完成第一轮工作后，在「任务板」更新状态，并在「交接日志」留一条可复跑的记录。首次会议确认共用任务负责人、数据位置和采集分配。

## 2. 分工与交付

| 成员 | Proposal 确定的主线 | 应交付的结果 |
| --- | --- | --- |
| Wen-Chieh Lo | 低光增强。Gamma correction、CLAHE | 两个固定基线，亮度自适应 gamma、噪声感知 CLAHE，对应的 OCR 对照和失败样例 |
| Jing-Hua Chang | 局部阴影。Bako correction、Sauvola binarization | 两个固定基线，Bako 参考实现与校准版本对照，Sauvola 窗口适配，OCR 对照和失败样例 |
| Chaojie Ren | 模糊。Unsharp masking、Wiener deconvolution | 两个固定基线，边缘估计 PSF 与噪声调节实验，已知 PSF 的合成校验，OCR 对照和失败样例 |
| 全组 | 采集、核对 transcript、集成、报告与展示 | 数据清单和核对记录，冻结配置，最终结果表和图，报告中的实际贡献比例 |

| 共用工作 | 建议牵头，待全组确认 | 交接物 |
| --- | --- | --- |
| 拍摄规范、页级拆分与 manifest | Wen-Chieh Lo | Pilot 样例、统一 ID、开发/留出清单，三人共同采集和核对 |
| SmartDoc-QA 获取与子集清单 | Jing-Hua Chang | 文档 ID、失真分层、裁剪、transcript 来源 |
| Tesseract、CER/WER 与统一运行入口 | Chaojie Ren | 环境、配置、运行命令和每图结果格式 |
| 组合管线、冻结与最终汇总 | 三人共同确认 | 算子与顺序、参数与阈值、冻结版本和最终评测结果 |

## 3. 实验约定

**目标** · 改善手机拍摄的英文印刷文档 OCR。重点是低光、局部阴影和失焦/手抖模糊。使用固定的预训练 OCR 引擎。项目范围为印刷英文文本，手写、透视校正和复杂版式不在本次实验范围内。

### 数据与采集

- **自采目标**为至少两个印刷来源的 24 个不同页面，每页取一个 100–200 词区域。每页拍 10 种条件，共 240 张。
- **十种条件**为正常清晰、弱光、极弱光、轻阴影、重阴影、失焦、手持运动、弱光＋运动、阴影＋失焦、弱光＋阴影。
- **拆分**在调参前按原始页分成 8 个开发页和 16 个留出页。同页的所有照片、裁剪和合成版本沿用同一 split。开发页用于挑选参数、阈值与管线配置。
- **采集记录**至少包含 `page_id`、`capture_id`、来源、条件、split、图像与 transcript 相对路径、设备、灯光、曝光、ISO、焦点与裁剪坐标。建议增加 transcript 核对人。统一裁剪/缩放，用最高质量 JPEG 或 RAW，设备支持时关闭 HDR、夜景和自动降噪。逐页人工核对 transcript。
- **合成数据**从正常参考图生成，记录 seed，分别模拟低光加噪、平滑阴影、圆盘或线性运动 PSF。用已知 PSF 验证模糊估计，单独报告合成结果。
- **SmartDoc-QA**计划最多 90 张，三类各最多 30 张。先按元数据预定义文档 ID 和失真分层，选正面或近正面的文字页，裁去画面背景，用同一 OCR 重新评测。外部数据独立于开发集。

### 三条分支的实现口径

| 主线 | 固定基线与自适应要点 |
| --- | --- |
| 低光 | 固定 gamma 网格为 0.25、0.4、0.55、0.7、0.85。CLAHE 在固定 tile grid 上比较 clip limit 1、2、4。自适应 gamma 从去除文字后的背景亮度估计强度，以正常开发图的目标亮度为参照，gamma 限于 0.25–1。记录触及上下界的频率。CLAHE 随噪声增加降低 clip limit。 |
| 阴影 | Bako 保留 RGB，固定聚类 seed，对照原始设置和按采集分辨率校准的 block scale。Sauvola 比较 k = 0.2、0.34，窗口与连通域文字高度关联。进入组合管线时 Sauvola 放在末端。若 pilot 确认 Bako 参考 C++ 或移植不可用，在开发选型前记录并采用 proposal 的形态学背景归一化备选。 |
| 模糊 | 固定基线扫描 unsharp 的高斯尺度和强度、Wiener 的正则强度与候选 PSF。自适应用四个方向分桶的文字边缘 10–90% 上升距离区分各向同性失焦和方向性运动。用开发页上已知的圆盘/线性运动 PSF 建查找表。根据噪声调节 Wiener 正则和 unsharp 强度。 |

### 集成、冻结与评分

- **共同输入与 OCR** · 各分支用同一 RGB 裁剪和分辨率。Bako 用 RGB，后续统一亮度转换。固定 Tesseract 5.x 的具体版本、英语模型、PSM 与文本归一化。主对照使用 Otsu（`thresholding_method=0`），外部二值输入为白底黑字。另跑一条仅用共用灰度输入的原生 Sauvola 对照（`thresholding_method=2`，默认 k = 0.34）。Unicode 和空白处理一致，保留大小写与标点。Pilot 建议值与运行入口见决定记录 2026-11-13 和 README §4。
- **组合初始顺序** · Bako → 灰度 → deblur → 低光增强 → 可选末端 Sauvola → OCR。在前序阶段处理后的图上重新计算需要的统计量。背景统计先用粗略文字 mask 排除笔画及其边缘，再从至少 25% 像素未被遮盖的 tile 取背景中位亮度。阴影依据 tile 亮度的 Q90–Q10 相对差，模糊依据文字边缘宽度，低光依据背景亮度和文字/背景亮度差。有效背景 tile 少于 4 或处理失败时，组合系统退回 Untreated，单独记录回退原因与次数。
- **开发选型** · 先跑六种独立方法，再在开发集选出共用算子、顺序与 Bako 配置。目标为开发集按页平均 CER 最低，同时正常清晰图 CER 相对 Untreated 的增幅最多 0.5 个百分点。若无配置满足约束，保留 identity 方案。
- **最终评测** · 冻结后再跑留出和外部评测。主指标为 pooled CER，即总字符编辑数 ÷ 总参考字符数，WER 为次指标。另报按页平均、相对 Untreated 和 Fixed 的配对 CER 差、变差样本比例及包含 gating 的 CPU 时间。配对 bootstrap 按原始页或文档分组。自采、合成、外部分表，区分清晰、单一失真和混合失真。记录负结果和失败样例。
- **结论条件** · Adaptive 的留出误差低于调优后的 Fixed 才支持自适应改进，同时披露清晰图回退与运行时间。消融包括 Bako 参考与校准、固定与估计 PSF、逐次移除一个阶段。留出与外部结果用于评估，调参依据为开发集。

| 系统 | 对照口径 |
| --- | --- |
| Untreated | 共用准备后直接 OCR |
| Fixed | 选定阶段全部执行，使用固定强度 |
| Gated | 按图像决定跳过哪些阶段，强度继承 Fixed |
| Adaptive | 使用与 Gated 相同的规则及阈值，按图像调节强度和 PSF |

## 4. 里程碑与任务板

| 日期（Pacific Time） | Proposal 计划 | 阶段交付 |
| --- | --- | --- |
| 11/09–11/15 | 采集、核对、外部数据访问、实现检查 | 数据清单、transcript、pilot 运行记录 |
| 11/17 | 六方法开发集对照 | 每类两个固定基线的开发集结果与初步适配对照 |
| 11/18–11/20 | 进度更新与冻结 | 公共 OCR 配置、组合管线与阈值、冻结版本 |
| 11/21–12/04 | 留出、外部、消融 | 配对结果、CPU runtime、失败样例 |
| 12/05–12/07 | 展示 | 幻灯片与分讲安排 |
| 12/11 | 最终报告 | 报告、代码/配置、分组 manifest、OCR 与运行时间表、失败分析、实际贡献比例 |

可用状态为 **待回填、待开始、进行中、阻塞、已验证**。开始与否不清楚时用「待回填」。复跑或检查通过后再填「已验证」并附证据。下表的共享任务人选为建议。

| ID | 任务 | 负责人 | 状态 | 下一步或证据 |
| --- | --- | --- | --- | --- |
| D1 | Pilot、采集规范、页级拆分与核对 | 全组，建议 Wen-Chieh 汇总 | 待回填 | 选 pilot 页，做首张图与 transcript 的配对 |
| D2 | SmartDoc-QA 访问与预定义子集 | 建议 Jing-Hua | 待回填 | 检查下载、元数据、图像和 transcript 对应 |
| E1 | 共用 OCR 与 CER/WER | 建议 Chaojie | 进行中 | 入口可用（README §2）。conda 环境 `ece253-ocr`（Tesseract 5.5.4）中 17 项测试全部通过。合成清晰页 Untreated 的 CER 0.0011、WER 0.0072，见 `results/E1_smoke_synth_2026-11-14/`。待真实清晰试拍回填后再标「已验证」。见 2026-11-14 日志 |
| L1 | Gamma、CLAHE 固定与自适应实验 | Wen-Chieh | 待回填 | 实现固定网格，接共用 OCR |
| S1 | Bako、Sauvola 固定与自适应实验 | Jing-Hua | 进行中 | 已完成 Bako 發布原碼 Python/OpenCV 移植、固定／自適應 Sauvola、v_B 與共用門檻 gate；44 項測試通過。3 dev／5 holdout 合成頁、32 張、572 次 OCR。留出 pooled CER：Untreated 26.9973%、fixed Bako／Sauvola／resolution Bako 0%、adaptive Sauvola 0.0083%、S5/S6 14.4807%。τ=.8 漏判 6/10 重陰影或混合圖；未依留出重調。詳見 results/S1_synthetic_2026-11-15/NOTES.md、docs/s1/REPRODUCE.md。待真實圖與原 C++ parity |
| B1 | Unsharp、Wiener、PSF 实验 | Chaojie | 进行中 | 第一轮合成 CER/WER 见 `results/B1_fixed_synth_2026-11-14/`。两种固定基线都能修好失焦，但都让运动模糊变差；固定 Wiener 让清晰页 CER 增加 0.68 个百分点，超过 0.5 的约束；已知 PSF 的 Wiener 几乎全部恢复。每张图耗时（3 次取最小，M1，接电源，低电量模式关）：unsharp 0.14 s、Wiener 0.23 s、OCR 约 0.42–0.46 s。边缘估计 PSF（`wiener_edge`）已实现：6 张试点图 CER 与已知 PSF 相同（pooled 0.0011，清晰页不变）；58 例偏离网格的校验中，σ=2 时有 5/29 例比 Untreated 差，长运动模糊的长度估计会饱和。见 `results/B1_edge_psf_synth_2026-11-14/`。按噪声调节 K 已实现（共用模块 `ocr253/noise.py`）：在 15 张高噪声图上，对失焦和 45° 运动有帮助，对水平运动有害，整体好坏参半；门控 unsharp（`unsharp_edge`）优于固定 unsharp。见 `results/B1_noise_adaptive_synth_2026-11-14/`。11-15：按模糊类型分别校准 K（v2）。在新评估页 syn_p002 上，用真实 PSF 时 v2 最好（CER 0.0046，v1 是 0.0126）；用估计 PSF 时 v2 不如 v1（0.094 对 0.070），原因是 PSF 估计误差。见 `results/B1_noise_k_v2_synth_2026-11-15/`。下一步：把 PSF 估计放进 K 的校准流程、解决水平运动长度饱和、用真实开发页重新校准 |
| P1 | 组合管线与冻结 | 全组 | 待回填 | 等 D1、E1 和各方法的开发对照 |
| P2 | 最终评测、报告和展示 | 全组 | 待回填 | 用冻结版本跑留出、外部和消融 |

## 5. 共享入口与待定事项

| 需要团队填入的信息 | 当前值 |
| --- | --- |
| 共享 Markdown、代码仓库、默认分支、数据目录 | GitHub 私有仓库 https://github.com/ViolinConcerto/ECE253_project ，默认分支 `main`，本文件在仓库根目录。合成 PNG 和 `results/*/prepared/` 不入库（可用 `python -m ocr253.synth --set <set>` 逐位重新生成）；真实试拍存放位置待 D1 确定 |
| 采集分配、命名和 manifest 位置 | 采集分配和命名待填（D1）。manifest 列定义见 README §2，示例 `data/synthetic/pilot_v1/manifest.csv` |
| 环境安装、OCR 运行命令与准确版本、模型、PSM | 安装与命令见 README §1–2。Pilot 建议：conda-forge `ece253-ocr` 环境（`environment.yml`）、`eng`、OEM 1、PSM 6、`--dpi 300`、`thresholding_method=0`，环境变量 `OMP_THREAD_LIMIT=1 KMP_WARNINGS=0`。2026-11-14 在 Chaojie 机器（M1）实测：Tesseract 5.5.4、Leptonica 1.87.0，`eng.traineddata` 4,113,088 字节，sha256 `7d4322bd2a77…70b2`（全文见 `run_info.json`），Python 3.11.18、numpy 2.4.6、Pillow 13.0.0 |
| 结果表、样例图、报告和幻灯片位置 | 每次运行输出到 `results/<run名>/`（`results.csv`、`summary.csv`、`run_info.json`、`compare_*.png`）。报告和幻灯片位置待填 |
| 冻结记录对应的 commit、配置、数据清单版本 | 待填，11/18–11/20 记录 |

## 6. 如何同步进度和决定

每次完成代码改动、跑出结果、发现失败或改变实验口径后，先读这份文件的共享最新版，更新「任务板」对应行和最近更新日期，再在「交接日志」顶部补一条。共享约定变更时，同时修改正文和「决定记录」。这样新接手的人能直接看到当前约定，也能追到改动原因。使用 Git 时，可将日志和对应代码/配置放在同一 PR。对结果有分歧时保留两次运行的配置和证据，复核后记录采用哪一项。

### 决定记录

| 日期 | 状态 | 决定与原因 | 影响范围／证据 |
| --- | --- | --- | --- |
| 2026-11-10 | Proposal 基准 | 三人分别负责低光、阴影、模糊。按原始页拆分并在留出评测前冻结配置。 | Revised Project Proposal §4–6 |
| 2026-11-10 | 建议，待确认 | 共用任务按第 2 节建议分配，先用小批 pilot 验证采集与评测接口。 | 确认后记录实际负责人和共享路径 |
| 2026-11-13 | 建议，待确认 | Pilot OCR 口径：Tesseract 5.x、`eng`、OEM 1（LSTM）、PSM 6（仅适用于单文本块的 pilot 设置）、`--dpi 300`（不让 Tesseract 按图估计分辨率）、`thresholding_method=0`、`OMP_THREAD_LIMIT=1`。共用灰度为 BT.601 亮度。文本先做 NFKC，再把空白合并为一个空格；保留大小写和标点，不折叠引号。CER/WER 为编辑距离 ÷ 参考长度，词间空格计入字符。冻结前需全组确认 PSM、DPI 和引号处理。 | `configs/ocr_pilot.json`、`ocr253/metrics.py`、README §4 |
| 2026-11-13 | 建议，待确认 | 三人统一用 conda-forge `tesseract=5.5.4`（`environment.yml`）。原因：brew 是 5.5.3，Ubuntu 24.04 apt 是 5.3.4，不同版本或模型可能给出不同的 OCR 结果。每次运行在 `run_info.json` 记录版本和 `eng.traineddata` 的 sha256，合并结果前先核对。 | `environment.yml`、README §1 |
| 2026-11-14 | 建议，待确认 | 可比性与计时：(1) 共用灰度改为整数精确计算，Untreated 输入在不同 numpy 版本下逐位一致。(2) 合并结果前核对 Tesseract 版本、模型 sha256 和输入 sha256；在难图上，输入只差 ±1 灰度级也可能使单张 CER 变化约 0.5 个百分点，这种差异不能当作方法差异。(3) 报告运行时间时接电源、关低电量模式、不合盖、用 `caffeinate -is`；先空跑一次预热，再重复 3 次，每行取最小值、各方法取中位数（`ocr253.timing`），不引用单次计时。 | `ocr253/prep.py`、`ocr253/timing.py`、README §3、`results/B1_fixed_synth_2026-11-14/NOTES.md` |
| 2026-11-14 | 建议，待确认 | 自适应参数（K、强度、阈值、clip limit 等）应**直接用 OCR CER 校准**，并且只在校准页或开发页上进行，不用 MAE、PSNR、二值化错误率等图像指标代替。B1 实测：这些代理指标选出的参数与按 CER 选的相差一个数量级以上，二值化错误率选的参数甚至让 CER 高达 80%。某张评估页一旦影响过设计判断，之后的评估要换新页面或新种子。 | `ocr253/noise.py`、`results/B1_noise_adaptive_synth_2026-11-14/NOTES.md` |

### 交接日志（最新在上）

#### 2026-11-15 · Jing-Hua Chang · S1（陰影移除與不均勻照明）

- **狀態與變更** · S1 改為進行中；合成 pilot 已驗證，尚非真實相機驗證。新增 `ocr253/shadow.py`（Bako 發布原碼的 Python/OpenCV 移植、固定／自適應 Sauvola、背景 v_B、解析度與共用 gate）、`shadow_synth.py`、`shadow_experiment.py`、`shadow_analysis.py`、`tests/test_shadow.py`；`methods.py` 只加 S1 註冊，未改 L1/B1 或共用評分／OCR 行為。固定方法先通過測試並跑 dev，之後才加 adaptive。
- **檔案／分支／commit 或 PR** · `feature/shadow-removal`；未提交。新增 `configs/s1_*`、`requirements-s1*.txt`、`docs/s1/`（繁體教學、重現、檢查與來源）、`third_party/bako/`（原碼／授權／hash）。結果 `results/S1_synthetic_2026-11-15/`，資料 `data/synthetic/s1_v1/`。原有 pilot_v1 未提交變更與 S1_wsl_smoke 原樣保留。
- **實驗與復跑** · Python 3.10.12、numpy 2.2.6、Pillow 12.1.1、OpenCV 4.12.0；Tesseract 5.5.4／eng sha256 `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`；沿用 OEM1/PSM6/DPI300/method=0。另有灰階輸入的原生 Sauvola method=2 控制。資料：s1_p01–03 dev、p04–08 holdout，每頁正常／輕陰影／重陰影／陰影＋失焦；DejaVuSerif 26–42px。生成 seed=12530，頁幾何 +100×index，條件捕捉再 +condition_index+1；GMM seed=253；bootstrap=25306。命令先 `export PATH=/home/josephood/miniforge3/envs/ece253-ocr/bin:$PATH`，再 `.venv/bin/python -m ocr253.shadow_synth --out data/synthetic/s1_v1 --seed 12530`；`.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/holdout.csv --methods-config configs/s1_frozen.json --out results/S1_synthetic_2026-11-15/holdout`；`.venv/bin/python -m unittest discover -s tests -v`。所有開發網格、凍結、原生控制、計時與作圖的精確命令見 `docs/s1/REPRODUCE.md`；已有結果拒絕覆蓋，復跑換輸出目錄。
- **結果與證據** · 572 次 OCR 全部 status=ok；既有 29 項、新增 15 項，共 44 項測試全過。dev Untreated pooled CER/WER=37.7946%/37.9661%（精確計數見 CSV）；多個固定候選與選定 adaptive 均為零。holdout 20 張／5頁：Untreated CER/WER=26.9973%/28.7474%；Bako reference-settings port、fixed b41、resolution base41、fixed Sauvola w51/k.2 全為 0/0；adaptive window factor3/k.2=0.0083%/0.0513%；S5/S6=14.4807%/15.6057%；原生 Sauvola=0.1997%/1.1294%。正常 dev／holdout CER 回退 0 pp。S6−Fixed pooled ΔCER=+14.4807 pp，頁群 bootstrap 95% CI [+6.7357,+21.7181]，僅供五頁合成探索。逐圖、page mean、參數／gate、圖表與 OCR 對照見結果 `analysis/`。
- **CPU 計時** · WSL2／i7-10750H，20張逐圖預熱1次＋重複3次，全部輸出像素 hash 一致。前處理 CPU（三次最小值的跨圖中位數，包含 gate，不含 OCR）：Untreated 6.8ms、reference-settings Bako port 2042.8ms、fixed Bako 855.2ms、fixed Sauvola 33.0ms、resolution Bako 744.2ms、adaptive Sauvola 72.3ms、S5 59.3ms、S6 56.8ms。首次整批計時 exit143，未引用；已用逐圖 checkpoint 分四批重跑完成。Windows 主機電源／省電狀態未獨立確認，作為本機參考。
- **發現與失敗** · τ_B=.8 完全由 dev 選定並於 holdout 前凍結；3個 dev頁可零錯誤，但 holdout 漏判 6/10 重陰影／混合圖。S5/S6 逐圖 OCR 相同，未支持 adaptive 優勢。S4 在 p04 強陰影將 codes→cedes（1/12016總字符）。保留 k=.34 的開發退步；未事後調參。多個固定方法全零是資料天花板，不能宣稱普遍等效。發布原碼 Windows/OpenCV3 不直接可用，移植保留 GMM／RGB／參考場邏輯與授權；RNG、版本和數值保護不同，未做原 executable parity，不冒充其二進位結果。沒有真實／外部圖與核對 transcript，不作真實驗證結論。
- **下一步或阻塞** · Jing-Hua 取得真實 dev 圖、核對 transcript，擴充陰影覆蓋比例與字型；用新獨立頁評估下一版門控（本批 holdout 已用過）。再做 C++ parity、SmartDoc-QA 預定子集與真實拍攝驗證。完整教學與簡報建議見 `docs/s1/TUTORIAL_zh-TW.md`。


#### 2026-11-15 · Chaojie Ren · B1（K 校准 v2：按模糊类型）

- **状态与变更** · 扩展了 K 的校准，并在全新评估页上做了验证，B1 仍为进行中。`noise.py` 新增 `calibrate-k` 命令（两张校准页，17 种模糊，含 4 个运动方向和 3 种长度）和 `psf_family` 函数（失焦、水平、垂直、斜向四类）；`k_for_sigma` 可以按模糊类型取规则，支持 table 形式，v1 映射照常可用。`methods.py` 把 PSF 传给 K 的选择，并在 `method_info` 记录 `K_family`。`synth.py` 新增第二张校准页 `PASSAGE_CALIB2`、全新评估页 `PASSAGE_EVAL2`（syn_p002）和 `--set eval2_v1`；旧数据集重新生成后逐位不变。新增 `configs/noise_map_synth_v2.json`、`configs/b1_noise_k_v2.json`，测试新增 1 项。
- **文件／分支／commit 或 PR** · 尚非 Git 仓库。结果在 `results/B1_noise_k_v2_synth_2026-11-15/`（`NOTES.md`、`eval2_set/`），数据在 `data/synthetic/eval2_v1/`（21 张，79 MB）。
- **实验与复跑** · 校准共 1870 次 OCR（532 s），用真实 PSF，在平均 CER 不超过最低值 0.1 个百分点的前提下取最温和的 K。曲线有平的也有不单调的，所以用 table 形式（按校准的噪声级别插值）；套公式会给失焦算出约 1.5 这样离谱的 K。评测用从未参与设计的新页 syn_p002：21 张（4 个运动方向 + 失焦 + 清晰，RGB σ=6/10/14，seed 553+）。命令见该目录 `NOTES.md`。
- **结果与证据** · 校准结果：水平运动的最佳 K 是 0.003–0.01（K=0.03 时 CER 6.5–13%）；垂直运动是 0.01；斜向运动从 0.01 升到 0.018；失焦在 0.003–0.1 范围内 CER 都约为 0。新页 pooled CER：不处理 0.208；估计 PSF 时 K=0.01 为 0.128，v1 为 **0.070**，v2 为 0.094；真实 PSF 时 K=0.01 为 0.048，v1 为 0.013，v2 为 **0.0046**。
- **发现与失败** · (1) 校准数据证实，水平运动用大 K 有害，上一轮的怀疑成立。(2) PSF 正确时，按类型分别设 K 最好；PSF 估计有误差时，较大的 K 更宽容，所以 v1 反而更好。PSF 估计的误差有两类：水平运动的长度每次都估成 19（实际 15）；90°、σ=14 那张被估成 75°、长度 13。(3) 目前最大的误差来源是水平运动的长度饱和：这个子集用估计 PSF 时 CER 0.31–0.43，用真实 PSF 时只有 0.01。(4) 这次没有选定方法；syn_p002 已用过一次，之后的设计判断要用新的页面或真实开发数据。
- **下一步或阻塞** · Chaojie：(a) 把 PSF 估计放进校准流程，按实际部署的方式选 K，使 K 能吸收典型的估计误差；(b) 为长的水平运动加入不饱和的长度线索；(c) 有真实开发页后重新校准。依赖 D1 的真实试拍。

#### 2026-11-14 · Chaojie Ren · B1（按噪声自适应）

- **状态与变更** · B1 自适应第 2 步已实现并在合成数据上评测，B1 仍为进行中。新增共用模块 `ocr253/noise.py`：只在背景上估计噪声（粗略文字 mask，背景占比 ≥25% 的 64×64 tile，有效 tile 少于 4 块时返回 None 并由调用方退回 Untreated），另含校准和校验命令。L1 的噪声感知 CLAHE 可以直接调用 `estimate_noise`。`methods.py`：`unsharp`、`wiener`、`wiener_edge` 的 K 或强度可写成 `"auto"`；新增门控方法 `unsharp_edge`（只在估计为失焦时锐化）；不用 `"auto"` 时计算与原来逐位相同。`psf.py` 把 Wiener 拆成 prepare/apply 两步，输出逐位不变。`synth.py` 新增 `--set noise_v1`，生成高噪声测试集，pilot_v1 不变。`edgepsf validate` 新增 `--noise-map`。新增 `configs/noise_map_synth_v1.json`、`configs/b1_noise_adaptive.json`、`tests/test_noise.py`，测试共 28 项，全部通过。
- **文件／分支／commit 或 PR** · 尚非 Git 仓库。结果在 `results/B1_noise_adaptive_synth_2026-11-14/`（`NOTES.md`、`validation/`、`noise_set/`、`pilot_set/`、`noise_examples/`），数据在 `data/synthetic/noise_v1/`（15 张，61 MB）。
- **实验与复跑** · 映射只在**校准文本**上建立：6 个噪声级别 × 10 种已知模糊，用真实 PSF，共 960 次 OCR，**直接按 CER 选参数**，在平均 CER 不超过最低值 0.1 个百分点的前提下取最温和的设置。评测：噪声估计 30 例；高噪声 OCR 集 15 张（评估页，RGB σ=6/10/14，seed 353+）；6 张试点图，按计时协议跑 3 次。命令见该目录 `NOTES.md` 末尾和 README §6。
- **结果与证据** · 噪声估计相对误差中位数 0.9%、最大 4.4%，每张约 0.25 s。K 规则为 K = 0.01·max(1,(σ̂/4.365)²)，RGB σ 约 6.5 以下就等于固定的 0.01。高噪声集 pooled CER：untreated 0.208、unsharp 0.223、**unsharp_edge 0.180**、wiener_fixed 0.401、wiener_edge 0.063、**wiener_edge_auto 0.068**（变差的图 0 张，WER 0.126→0.102）；已知 PSF：K=0.01 时 0.027，auto 时 0.015。试点集与之前完全一致，没有退步。估计噪声每张多花约 0.15–0.2 s。
- **发现与失败** · (1) MAE 和 Otsu 二值化错误率都是很差的 OCR 代理指标：选出的 K 与按 CER 选的相差一个数量级以上，二值化错误率选的小 K 会让 CER 高达 80%。因此改为直接用 OCR 校准，见决定记录 2026-11-14 第二条。(2) 更正上一条日志：σ=6 时 K=0.01「比 Untreated 差」是按 MAE 得出的，按 OCR 不成立。(3) **自适应 K 的效果取决于模糊类型**：失焦和 45° 运动变好（45° 在 σ=14 时 26%→3.1%），水平运动变差（即使用真实 PSF，也从 1.8% 升到 4.9%）。可能的原因是水平残余模糊会挤压字母间距，这只是假设，尚未验证。校准集只有 1 种水平运动（L=9），没能发现这个问题；**没有据此修改规则**，以免在评估页上调参。(4) unsharp 强度与噪声的关系在校准页上不可靠：r≤5 时强度多少都几乎是 CER 0，只有 r=6 敏感且结果起伏很乱，因此不采用，只保留门控版 unsharp。(5) σ≥10 时水平运动的长度会被估成 19（实际 15），这是已知的饱和问题。
- **下一步或阻塞** · Chaojie：(a) 把校准扩展到各个运动方向和多种长度，按 PSF 类型或方向分别拟合 K，再用**新的种子或新页面**做评估，因为这张评估页已经影响过设计判断；(b) 为长运动加入不饱和的长度线索；(c) 用真实开发页重建查找表和噪声映射；真实噪声与亮度相关，还会经过手机降噪和 JPEG 压缩，需要重新校准。Wen-Chieh 可以评估 `estimate_noise` 能否用于 CLAHE。依赖 D1 的真实试拍。

#### 2026-11-14 · Chaojie Ren · B1（边缘估计 PSF）

- **状态与变更** · B1 自适应第 1 步已实现并完成合成校验，B1 仍为进行中。新增 `ocr253/edgepsf.py`：边缘宽度测量、查找表构建、PSF 估计、校验命令。新增方法 `wiener_edge`：估计为 `none` 时原图直接通过。`run.py` 新增 `method_info` 列，自适应方法可以记录自己的决定，组员的自适应 gamma、CLAHE 等也能用。`synth.py` 抽出 `render_page`、`capture_rgb`，并新增校准文本 `PASSAGE_CALIB`；重新生成后，试点图像素逐位不变。新增 `configs/b1_edge_psf.json`、`configs/psf_lut_synth_v1.json`（角度每 45°，仅作记录）、`configs/psf_lut_synth_v2.json`（角度每 15°，正式使用）、`tests/test_edgepsf.py`。测试共 22 项，全部通过。
- **文件／分支／commit 或 PR** · 尚非 Git 仓库。结果在 `results/B1_edge_psf_synth_2026-11-14/`（`NOTES.md`、`results.csv`、`timing_summary.csv`、`validation/`、`compare_*.png`）。
- **实验与复跑** · 查找表在**独立的校准文本**上建立（字体和字号与评估页相同，σ=2，seed 1000+），不在评估页上拟合。校验集：评估页 58 个已知 PSF 例子，包括偏离网格的 r=4.5 和 10°/70°/160°，σ=2 和 6，seed 5000+。OCR 用 6 张试点图，方法为 untreated、unsharp、wiener_fixed、wiener_edge、wiener_known_psf；计时按协议进行（接电源、低电量模式关、预热 1 次 + 3 次）。命令见该目录 `NOTES.md` 末尾和 README §6。
- **结果与证据** · 6 张试点图的 PSF 全部估计正确。wiener_edge 的 CER 与已知 PSF 相同：清晰 0.0011（输出与 Untreated 逐字节相同），失焦全部为 0，运动 0° 0.0056，运动 45° 0；pooled 0.0011，Untreated 是 0.1661。耗时 0.54 s/张（估计约 0.31 s + Wiener 0.23 s）。注意试点 PSF 恰好都在网格上，这是最好情况。58 例校验（v2）：类型全对；运动角度误差中位数 0°、最大 10°；长度误差中位数 0、最大 8 px；σ=2 时 5/29 例 MAE 比 Untreated 差（真实 PSF 时是 1/29）。
- **发现与失败** · (1) v1 只有 4 个角度时，30° 运动被归到 45° 且长度偏短，Wiener 反而更差（σ=2 下 12/29 例变差）；改为每 15° 一个角度后降到 5/29。(2) 10–90% 上升距离在笔画宽度（约 5 px）附近**饱和**：运动长于笔画后，只表现为对比度下降，边缘不再变宽，所以长运动的长度会估错，0°/90° 长运动在对应方向甚至检测不到边缘。(3) σ=6 时，即使用真实 PSF，K=0.01 也会让小模糊变差（10/29），需要随噪声调节的 K。(4) 校准页与评估页的字体和字号一致，比例完全匹配，对真实照片偏乐观。
- **下一步或阻塞** · Chaojie：(a) 用背景块估计噪声，让 Wiener 的 K 和 unsharp 强度随噪声调节；(b) 为长运动加入不饱和的长度线索（如频谱零点间距或边缘对比度下降），并改进 0°/180° 附近的角度；(c) 有真实开发页后，用其清晰图的合成模糊重建查找表，并在真实失焦和手抖试拍上验证。依赖 D1 的真实试拍。

#### 2026-11-14 · Chaojie Ren · E1、B1

- **状态与变更** · E1 从阻塞改为**进行中**：OCR 已在合成页上跑通，待真实清晰试拍回填。B1 仍为**进行中**，已有第一轮合成 CER/WER。环境用的是 Miniforge 下的 conda 环境 `ece253-ocr`（`environment.yml`），与 `/usr/local` 的 Intel brew 无关。代码改动：`ocr253/prep.py` 的共用灰度由 float32 矩阵乘改为整数精确计算（原写法在 numpy 2.0.2 和 2.4.6 之间会让少数像素差 ±1）；`configs/ocr_pilot.json` 增加 `KMP_WARNINGS=0`，只屏蔽 conda 版 Tesseract 每次都打印的 OpenMP 线程提示，OCR 文本不变；README §3 补充计时和可比性说明。
- **文件／分支／commit 或 PR** · 尚非 Git 仓库。新结果：`results/E1_smoke_synth_2026-11-14/`、`results/B1_fixed_synth_2026-11-14/`（各有 `NOTES.md`）。11-13 的 `*_noocr` 目录保留作记录。
- **实验与复跑** · 环境：Tesseract 5.5.4、Leptonica 1.87.0，`eng.traineddata` 4,113,088 字节，sha256 `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`；Python 3.11.18、numpy 2.4.6、Pillow 13.0.0；macOS 26.3、M1。OCR 参数为 `--oem 1 --psm 6 --dpi 300 -c thresholding_method=0`，环境变量 `OMP_THREAD_LIMIT=1 KMP_WARNINGS=0`。数据仍为 `data/synthetic/pilot_v1`（seed 253–258）。命令（先 `conda activate ece253-ocr`）：
  - `python -m unittest discover -s tests -v`：17 项全部通过，包括 OCR smoke test。
  - E1：`python -m ocr253.run --image data/synthetic/pilot_v1/syn_p001_clear.png --ref data/synthetic/pilot_v1/syn_p001.txt --image-id syn_p001_clear --page-id syn_p001 --source synthetic --condition clear --split pilot --out results/E1_smoke_synth_2026-11-14`
  - B1：`caffeinate -i python -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv --methods-config configs/b1_fixed_baselines.json --out results/B1_fixed_synth_2026-11-14`，然后运行 `ocr253.compare`（完整参数见该目录 `NOTES.md`）。
- **结果与证据** · E1 合成清晰页 Untreated：CER 0.0011（1/885），WER 0.0072（1/139），唯一错误是 `is` → `1s`。B1 的 CER（untreated / unsharp / wiener_fixed / wiener_known_psf）：clear 0.0011 / 0.0011 / **0.0079** / –；失焦 r=3 全部为 0；失焦 r=5（σ=2 和 σ=6 相同）0.1130 / 0.0000 / 0.0011 / 0.0000；运动 0° 0.532 / 0.584 / 0.940 / 0.006；运动 45° 0.237 / 0.302 / 0.805 / 0.000。按子集 pooled CER：失焦 0.075 / 0.000 / 0.001 / 0.000；运动 0.385 / 0.443 / 0.872 / 0.003。全部 6 张混在一起的 pooled 值被运动图主导，请按子集看。同代码同环境重跑，23 份 OCR 文本和全部 CER/WER 完全一致。
- **发现与失败** · (1) 固定 Wiener 在清晰页上的 CER 增加 0.68 个百分点，超过 0.5 的约束。原因是振铃让 c 读成 e（because→beeause、scored→seored 等），另有 E→B、a→@。unsharp 不影响清晰页。(2) 失焦 r=5 时，Untreated 的 11.3% CER 全部来自**整行丢失**（第 6 行，100 字符），属于 PSM 6 下的行切分失败，不是字符识别错误。(3) 两种固定基线都让运动模糊变差，固定圆盘 Wiener 更是灾难性的；已知 PSF 时几乎全部恢复，说明关键在 PSF 的方向和长度，支持下一步用文字边缘估计 PSF。(4) 输入只差 ±1 灰度级（每张 10–40 个像素）就改变了 4/23 份 OCR 文本、2 行 CER（最多约 0.5 个百分点，都在运动图上），见决定记录 2026-11-14。(5) 本机用电池、开低电量模式、系统 1 分钟睡眠，运行只能在短暂唤醒时推进，`caffeinate -i` 也没能阻止（可能合盖）。所以本次结果里的**计时不具代表性**，只有快慢顺序可靠：Untreated ≪ unsharp < Wiener < OCR。参考值：唤醒状态下，每张 2140×890 图 unsharp 约 0.26 s、Wiener 约 0.47 s、Tesseract 约 0.85 s。
- **补充（11:40，计时重跑）** · 已接电源、不合盖，但 AC 配置下低电量模式仍开着，需要在系统设置里改。第一次重跑时其他程序占用很高（Podcasts 85% CPU，load average 31），单次计时波动最大达 2.6 倍。因此新增 `ocr253/timing.py`，采用「预热 1 次 + 重复 3 次，每行取最小、各方法取中位数」。结果（`results/B1_fixed_synth_2026-11-14/timing_summary.csv`，每张 2140×890 图）：untreated 18 ms、unsharp 204 ms、wiener_fixed 347 ms、wiener_known_psf 351 ms；Tesseract 约 660–710 ms。方法的墙钟时间等于 CPU 时间（单线程）。三次的 CER/WER 完全一致。`results.csv` 中的单次计时不要引用。
- **补充（12:35，低电量模式关闭后的正式计时）** · AC 配置下已关闭低电量模式，按同一方法（预热 1 次 + 重复 3 次）重跑，load average 2–3，无睡眠事件。结果（`results/B1_fixed_synth_2026-11-14/timing_summary.csv`，每张 2140×890 图）：untreated 13 ms、unsharp 144 ms、wiener_fixed 231 ms、wiener_known_psf 231 ms；Tesseract 415–461 ms。低电量模式开时方法慢 1.4–1.5 倍、OCR 慢约 1.55 倍，旧数据另存为 `timing_*_lowpower_on.csv`。即使条件良好，单次计时与三次最小值相比仍可差到 2.15 倍。CER/WER 与之前各次运行完全一致。B1 合成计时到此完成。
- **下一步或阻塞** · Chaojie：(a) 低电量模式关闭时的计时已完成（见上一条）；(b) 实现基于文字边缘 10–90% 上升距离的 PSF 估计，先在本合成集上对照已知 PSF；(c) 拿到真实试拍后跑 E1 和 B1。全组：确认决定记录 2026-11-13、2026-11-14 的 OCR 口径和可比性约定；D1 提供同一页的清晰、失焦、手持运动试拍，附 transcript 和裁剪坐标。还需要真实试拍验证的项目与 11-13 记录相同。另外，真实页面上是否也会出现整行丢失，值得关注，它可能影响 PSM 的选择。

#### 2026-11-13 · Chaojie Ren · E1、B1

- **状态与变更** · E1 为**阻塞**：评测入口、指标和共用准备都已完成并通过测试，但本机没有 Tesseract，OCR 还没有实际运行过。B1 为**进行中**：固定 unsharp、固定 PSF 的 Wiener 和已知 PSF 校验都已实现，在合成模糊图上做完了图像域对照，CER/WER 还没有。仓库原本只有本文件，本次全部新建。没有找到组内试拍样本，所以 E1 和 B1 都只用合成页（`source=synthetic`、`split=pilot`），本轮记作 smoke test。
- **文件／分支／commit 或 PR** · 尚非 Git 仓库。新增文件：`ocr253/`，包括 `prep.py`（共用裁剪和灰度）、`metrics.py`（归一化和 CER/WER）、`ocr.py`（Tesseract CLI 封装）、`methods.py`（方法注册：untreated、unsharp、wiener）、`psf.py`（PSF、FFT 卷积、Wiener）、`synth.py`（合成页）、`run.py`（统一入口）、`compare.py`（对照拼图和伪影指标）；`configs/ocr_pilot.json`、`configs/e1_untreated.json`、`configs/b1_fixed_baselines.json`；`tests/`（17 项，其中 1 项需要 Tesseract）；`README.md`、`environment.yml`、`requirements.txt`、`.gitignore`；`data/synthetic/pilot_v1/`；`results/E1_smoke_synth_2026-11-13_noocr/`、`results/B1_fixed_synth_2026-11-13_noocr/`。
- **实验与复跑** · 环境为 macOS 26.3 arm64、Python 3.9.6、numpy 2.0.2、Pillow 11.3.0，Tesseract 缺失。数据由 `python3 -m ocr253.synth --out data/synthetic/pilot_v1 --seed 253` 生成。共 1 页、139 词、Times New Roman 48 px（x-height 约 20 px），尺寸 2140×890，存为无损 PNG。6 种条件：clear；disk r=3；disk r=5；motion 15 px 0°；motion 15 px 45°；disk r=5 加噪声 σ=6。其余条件噪声 σ=2，seed 253–258。PSF、seed、字体 sha256 在 `manifest.csv` 和 `generation.json`。本次实际运行的命令：
  - `python3 -m unittest discover -s tests -v`：16 项通过，OCR smoke test 因没有 Tesseract 而跳过。
  - `python3 -m ocr253.metrics --ref tests/fixtures/hand_ref.txt --hyp tests/fixtures/hand_hyp.txt`
  - `python3 -m ocr253.run --image data/synthetic/pilot_v1/syn_p001_clear.png --ref data/synthetic/pilot_v1/syn_p001.txt --image-id syn_p001_clear --page-id syn_p001 --source synthetic --condition clear --split pilot --out results/E1_smoke_synth_2026-11-13_noocr --no-ocr`
  - `python3 -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv --methods-config configs/b1_fixed_baselines.json --out results/B1_fixed_synth_2026-11-13_noocr --no-ocr`
  - `python3 -m ocr253.compare ...`（完整参数见 `results/B1_fixed_synth_2026-11-13_noocr/NOTES.md`）
- **结果与证据** · 手算例子：`The cat sat.` 对 `The  bat\nsat`，字符编辑 2 / 12 = CER 0.1667，词编辑 2 / 3 = WER 0.6667。CLI 输出与单元测试一致。E1 入口在没有 Tesseract 时以 exit 2 退出，报错为 `[Errno 2] No such file or directory: 'tesseract'`，并附安装提示。B1 的图像域结果在 `image_quality.csv` 和 `compare_*.png`；**这些不是 OCR 指标**。相对无噪清晰图的 MAE（untreated / unsharp / wiener_fixed / wiener_known_psf）：clear 1.1 / 7.4 / 26.4 / –；disk r=5 15.9 / 16.1 / 18.8 / 12.1；motion 45° 17.4 / 18.5 / 23.1 / 13.8。逐图耗时：unsharp 约 0.17–0.43 s，Wiener 约 0.27–0.66 s（2140×890，单张）。
- **发现与失败** · (1) 本机 `brew` 是 `/usr/local` 下的 Intel/Rosetta 版，M1 上没有预编译包。`brew install tesseract` 开始从源码编译 62 个依赖，已中止。已装上的 m4、autoconf、automake、libtool、pkgconf 仍留在 `/usr/local`，可用 `brew uninstall m4 autoconf automake libtool pkgconf` 移除。改用项目内 micromamba/conda-forge 的尝试未获本次会话权限。(2) Wiener 最初只做对称 padding，在已知 PSF、小 K 时误差反而比模糊图更大：FFT 环绕处的边界失配被放大成全图振铃。加了 edge taper 后，已知 PSF 校验（含 45° 运动 PSF）通过。(3) 固定 PSF Wiener 在清晰图上产生强烈多重振铃，是清晰图回退的主要风险；unsharp 在字边产生亮色光晕。(4) PSF 不匹配时（r=5 或运动模糊用 r=3 圆盘），固定 Wiener 的 MAE 比 Untreated 高，还附带波纹。(5) 已知 PSF Wiener 在 45° 运动图上留有沿运动方向的淡重影。(6) 三种去模糊方法都会放大背景噪声：unsharp 约 ×1.9，固定 Wiener 约 ×3.1。以上伪影是否抬高 CER **尚未验证**。已知 PSF 校验与生成用的是同一卷积模型，结果偏乐观。
- **下一步或阻塞** · Chaojie：(a) 用 `environment.yml`（或原生 arm64 Homebrew）装好 Tesseract，跑 `python3 -m unittest discover -s tests -v`，确认 OCR smoke test 通过；(b) 去掉 `--no-ocr`，把 E1 和 B1 重跑到新目录，回填版本、模型 sha256 和 CER/WER；(c) 再做边缘估计 PSF。全组：确认决定记录 2026-11-13 中的 OCR 口径。**以下验证需要真实试拍（D1）**：同一页的正常清晰图，以及失焦和手持运动版本，都要有核对过的 transcript 和裁剪坐标。届时验证 PSM 6 在真实裁剪上的表现、transcript 中引号和连字符的录法、EXIF 方向与 JPEG 输入；检查固定 r=3 PSF 与真实 x-height 的比例是否合适；在真实失焦和手抖（空间变化、手机自带锐化和降噪、JPEG 压缩）下比较三种方法；检查清晰图 CER 增幅是否在 0.5 个百分点以内。

#### 2026-11-10 · 项目启动

- **当前证据** · 已根据 revised proposal 建立本文。代码、数据和实验结果待各负责人登记。
- **下一步** · 全组确认共享位置和共用负责人。Pilot 先打通采集、transcript 与 Untreated OCR，三条方法分支并行启动。

复制以下模板记录每次有效更新，未跑的项目填写「未运行」，并留下具体下一步。

```markdown
#### YYYY-MM-DD · 姓名 · 任务 ID

- 状态与变更：
- 文件／分支／commit 或 PR：
- 实验与复跑：命令、配置、数据版本/split、样本范围、seed、环境
- 结果与证据：对照方法、指标及口径、结果文件或日志
- 发现与失败：已验证的现象、试过的方法、仍待验证的原因
- 下一步或阻塞：谁接、先做什么、依赖什么
```

## 7. 给组员 AI 的接手提示词

```text
请先读共享最新版 ECE253_Team_Worklog.md。我是[姓名]，本次负责[任务 ID／目标]。
先对照任务板和最近相关的交接记录，查看其中链接的代码、配置或结果，
确认当前版本、已有证据和本次要做的下一步。然后在我的任务范围内继续实现或验证。
使用文档约定的 split、OCR 口径和冻结配置。遇到不同版本的记录，先核对实际代码、
配置和运行证据。把实测结果、推测和未验证事项写清楚。
结束前重读共享最新版，合并自己的更新。更新任务状态和最近更新日期，追加交接日志，
写清改了什么、怎么复跑、有哪些失败、
下一位从哪里开始。如果当前会话只能读文件，请给我可直接粘贴回共享文件的变更。
```

**实验依据** · *Adaptive Document Image Preprocessing for Robust OCR under Low Light, Local Shadows, and Blur*, ECE 253 Revised Project Proposal，§4 Artifacts and Data Collection、§5 Proposed Approach、§6 Discussion and Work Plan。
