# ECE 253 共用 OCR 评测（E1）与去模糊基线（B1）

进度、决定和交接记录在 [ECE253_Team_Worklog.md](ECE253_Team_Worklog.md)。本文只说明怎么安装、怎么跑、输出在哪里。

## 1. 安装

| 依赖 | 安装 | 检查 |
| --- | --- | --- |
| Python ≥ 3.9，numpy，Pillow | `pip3 install -r requirements.txt` | `python3 -m unittest discover -s tests -v` |
| Tesseract 5.x + `eng` | **推荐**（三人同版本）：`conda env create -f environment.yml && conda activate ece253-ocr`，conda-forge tesseract 5.5.4，同时装好 Python 依赖<br>macOS 原生 Homebrew（`/opt/homebrew`）：`brew install tesseract`<br>Ubuntu：`sudo apt install tesseract-ocr tesseract-ocr-eng`（24.04 为 5.3.4）<br>Windows：UB-Mannheim 安装包，加入 PATH | `tesseract --version`<br>`tesseract --list-langs`（需含 `eng`） |

Apple Silicon 上若 `brew` 在 `/usr/local`（Intel/Rosetta 版），会从源码编译约 60 个依赖，请改用 conda 环境。每次运行会把实际 Tesseract 版本和 `eng.traineddata` 的 sha256 写进 `run_info.json`，组员结果合并前先核对这两项。

装好 Tesseract 后，`tests/test_run_pipeline.py` 里的 OCR smoke test 会自动启用（合成清晰页 CER 须 < 2%）。

## 2. E1：一张图 → Untreated → Tesseract → CER/WER

```bash
python3 -m ocr253.run --image <图像路径> --ref <参考文本.txt> --out results/<run名> \
    [--crop x0,y0,x1,y1] [--image-id ID] [--page-id P] [--source real|synthetic] [--condition 条件] [--split dev|holdout|pilot]
```

例（仓库内合成清晰页）：

```bash
python3 -m ocr253.run --image data/synthetic/pilot_v1/syn_p001_clear.png \
    --ref data/synthetic/pilot_v1/syn_p001.txt --image-id syn_p001_clear --page-id syn_p001 \
    --source synthetic --condition clear --split pilot --out results/E1_smoke_synth_<日期>
```

- **图像**：JPEG 或 PNG（iPhone HEIC 先导出 JPEG）。先按 EXIF 方向转正，再按 `--crop` 裁剪；坐标是转正后的像素，x1、y1 不含。不传 `--crop` 则用整张图。
- **参考文本**：UTF-8 纯文本，按印刷内容逐字录入，保留大小写和标点。换行、多个空格不影响评分。行末连字符照印刷录入（例如 `docu-` 换行 `ment`）。
- **批量**：`--manifest <manifest.csv>`。必需列 `image_id,image_path,transcript_path`（路径相对 manifest 所在目录），可选列 `page_id,source,condition,split,crop,psf`。示例见 [data/synthetic/pilot_v1/manifest.csv](data/synthetic/pilot_v1/manifest.csv)。
- **多方法**：`--methods-config configs/<配置>.json`，默认 [configs/e1_untreated.json](configs/e1_untreated.json)。
- **暂时没有 Tesseract**：加 `--no-ocr`，只跑准备和方法，保存送入 OCR 的图和运行时间。去掉该参数重跑即可得到 CER/WER。
- 输出目录已有 `results.csv` 时会拒绝覆盖。请换一个 `--out`，或显式加 `--overwrite`。

只给两个文本文件算分：`python3 -m ocr253.metrics --ref ref.txt --hyp ocr.txt`

## 3. 输出

| 文件 | 内容 |
| --- | --- |
| `results.csv` | 每个（图像, 方法）一行：`image_id, page_id, source, condition, split, method, method_label, params, status, cer, wer, char_edits, ref_chars, hyp_chars, word_edits, ref_words, hyp_words, delta_cer_vs_untreated, delta_wer_vs_untreated, method_wall_ms, method_cpu_ms, ocr_wall_ms, prepared_image, ocr_text` |
| `summary.csv` | 每个（source, 方法）：pooled CER/WER（总编辑数 ÷ 总参考长度）、平均 CER/WER、比 Untreated 变差/变好的图数、平均耗时 |
| `run_info.json` | 命令、时间、Python/numpy/Pillow、Tesseract 版本与模型 sha256、OCR 和方法配置、每张输入图与参考文本的 sha256 |
| `ocr/<image_id>__<方法>.txt` | Tesseract 原始输出，未经任何修改 |
| `prepared/<image_id>__<方法>.png` | 实际送进 Tesseract 的 8-bit 灰度图 |

- **计时**：`*_wall_ms` 是单次运行的墙钟时间，受其他程序、低电量模式和睡眠影响很大（实测同一张图两次运行可差 2.6 倍）。要报告运行时间，请接电源、关低电量模式、不合盖，先空跑一次预热，再用 `caffeinate -is` 把同一命令重复跑 3 次（后两次可加 `--no-save-images`），最后运行 `python -m ocr253.timing --runs <run1> <run2> <run3> --out <run1>`。该命令会核对三次的 CER/WER 是否一致，并输出每行最小值和各方法的中位数（`timing_summary.csv`）。
- **可比性**：同一环境下重跑结果完全一致。但在难图上，输入只差 ±1 灰度级也可能改变 OCR 文本（实测单张最多约 0.5 个百分点）。合并三人的结果前，先核对 `run_info.json` 里的 Tesseract 版本、模型 sha256 和输入 sha256。

## 4. 共用口径（pilot，冻结前需全组确认）

- **共用准备**：EXIF 转正 → 共用裁剪 → RGB → BT.601 亮度（0.299R + 0.587G + 0.114B，与 Pillow `L` 一致）→ float。方法输出四舍五入并裁到 uint8，存成 PNG 后送 OCR。Untreated 只做到这一步。
- **OCR**：`tesseract <img> stdout -l eng --oem 1 --psm 6 --dpi 300 -c thresholding_method=0`，环境变量 `OMP_THREAD_LIMIT=1`。配置在 [configs/ocr_pilot.json](configs/ocr_pilot.json)。PSM 6 假设单一文本块，只作为 pilot 设置。固定 DPI 是为了避免 Tesseract 按图估计分辨率，否则不同方法的估计值可能不同。
- **归一化**：Unicode NFKC；所有空白（含换行）合并为一个空格并去掉首尾；大小写和标点保留；不折叠引号样式。
- **CER** = 字符 Levenshtein 距离 ÷ 参考字符数，词间空格计入字符数。**WER** = 词 Levenshtein 距离 ÷ 参考词数，词按空格切分，标点留在词上。插入多时两者都可能 > 1。手算核对见 [tests/test_metrics.py](tests/test_metrics.py)：`The cat sat.` 对 `The bat sat`，CER = 2/12，WER = 2/3。

## 5. 接入自己的方法

在 [ocr253/methods.py](ocr253/methods.py) 写一个 `fn(rgb_uint8, **params) -> 灰度 float [0,255]` 并注册到 `METHODS`。需要灰度时调用 `prep.to_gray`，以保证亮度转换一致；Bako 等方法可以先用 RGB。然后在 `configs/` 新建方法配置，例如：

```json
{"methods": [
  {"label": "untreated", "method": "untreated", "params": {}},
  {"label": "gamma_0.55", "method": "gamma", "params": {"gamma": 0.55}}
]}
```

请保留 `untreated` 一行，`delta_*_vs_untreated` 列以它为基准。

自适应方法可以返回 `(灰度图, info字典)`，`ocr253.run` 会把 info 以 JSON 写入 `results.csv` 的 `method_info` 列，例如估计出的 PSF 或选定的 gamma。示例见 `methods.wiener_edge`。

## 6. B1：固定去模糊基线（Chaojie）

```bash
python3 -m ocr253.synth --out data/synthetic/pilot_v1 --seed 253          # 已生成，仅需复现时运行
python3 -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv \
    --methods-config configs/b1_fixed_baselines.json --out results/B1_fixed_synth_<日期>
python3 -m ocr253.compare --run results/B1_fixed_synth_<日期> \
    --groundtruth data/synthetic/pilot_v1/syn_p001_groundtruth.png --bg-box 20,10,2120,90 \
    --methods untreated,unsharp,wiener_fixed,wiener_known_psf \
    --example syn_p001_defocus_r5 --example-box 100,90,1100,330
```

方法与参数见 [configs/b1_fixed_baselines.json](configs/b1_fixed_baselines.json)：unsharp σ=2 px、amount=1；Wiener 固定圆盘 PSF r=3 px、K=0.01；`wiener_known_psf` 用 manifest 中的真实 PSF，只用于合成数据的实现校验，不算基线。`compare` 输出 `image_quality.csv`（背景噪声 std、超出墨/纸亮度范围的像素比例、相对无噪清晰图的 MAE/PSNR）和对照拼图 `compare_<image_id>.png`。

**自适应第 1 步：从文字边缘估计 PSF**（`ocr253/edgepsf.py`，方法 `wiener_edge`，配置 [configs/b1_edge_psf.json](configs/b1_edge_psf.json)）。按四个方向测量文字边缘的 10–90% 上升距离，在查找表 [configs/psf_lut_synth_v2.json](configs/psf_lut_synth_v2.json) 中找最近的 PSF 后做 Wiener；估计为 `none` 时原图直接通过。查找表只在独立的校准文本上建立。

```bash
python -m ocr253.edgepsf build-lut --angle-step 15 --out configs/psf_lut_synth_v2.json
python -m ocr253.edgepsf validate --lut configs/psf_lut_synth_v2.json --out results/<run名>/validation
python -m ocr253.run --manifest data/synthetic/pilot_v1/manifest.csv --methods-config configs/b1_edge_psf.json --out results/<run名>
```

结果与局限见 [results/B1_edge_psf_synth_2026-11-14/NOTES.md](results/B1_edge_psf_synth_2026-11-14/NOTES.md)。

**自适应第 2 步：按背景噪声调节**（配置 [configs/b1_noise_adaptive.json](configs/b1_noise_adaptive.json)）。共用模块 [ocr253/noise.py](ocr253/noise.py) 只在背景上估计噪声 `estimate_noise(gray)`：先用粗略的文字 mask 排除文字，只用背景占比 ≥25% 的 tile；有效 tile 少于 4 块时返回 None，调用方退回 Untreated。低光分支的噪声感知 CLAHE 也可以直接用这个函数。Wiener 的 K 写成 `"auto"` 时，按 [configs/noise_map_synth_v1.json](configs/noise_map_synth_v1.json) 取值：K = 0.01·max(1,(σ̂/4.37)²)。这个映射只在校准文本上、直接用 OCR CER 选出，没有用 MAE 等图像指标。`unsharp_edge` 只在估计为失焦时才锐化。

```bash
python -m ocr253.synth --set noise_v1                      # 高噪声测试集 data/synthetic/noise_v1
python -m ocr253.noise calibrate --out configs/noise_map_synth_v1.json
python -m ocr253.run --manifest data/synthetic/noise_v1/manifest.csv --methods-config configs/b1_noise_adaptive.json --out results/<run名> --no-save-images
```

结果与局限见 [results/B1_noise_adaptive_synth_2026-11-14/NOTES.md](results/B1_noise_adaptive_synth_2026-11-14/NOTES.md)。

**K 校准 v2：按模糊类型分别设 K**（失焦、水平、垂直、斜向运动，用 `noise.psf_family` 判断）。命令是 `python -m ocr253.noise calibrate-k --k-form table`，在两张校准页上运行，生成 [configs/noise_map_synth_v2.json](configs/noise_map_synth_v2.json)。新评估页的数据集是 `python -m ocr253.synth --set eval2_v1`（syn_p002），对照配置是 [configs/b1_noise_k_v2.json](configs/b1_noise_k_v2.json)。结果见 [results/B1_noise_k_v2_synth_2026-11-15/NOTES.md](results/B1_noise_k_v2_synth_2026-11-15/NOTES.md)。

## 7. L1：低光 Gamma／CLAHE（Wen-Chieh）

所有實驗統一使用 `environment.yml` 建立 `ece253-ocr` 環境，包含 OCR、
OpenCV、圖表、簡報及 PDF 驗證依賴。若已有此環境，可執行
`conda env update -f environment.yml` 更新套件。

本輪為 10 頁／60 張的**合成診斷實驗**，按原始頁固定拆成 4 頁開發、
6 頁留出；尚未驗證真實手機照片及 SmartDoc-QA。

- 設計與參數：[docs/l1/PROTOCOL.md](docs/l1/PROTOCOL.md)
- 實驗結果：[results/L1_synthetic_2026-11-16/NOTES.md](results/L1_synthetic_2026-11-16/NOTES.md)
- 重現與安裝：[docs/l1/REPRODUCE.md](docs/l1/REPRODUCE.md)
- 方法說明：[docs/l1/TUTORIAL_zh-TW.md](docs/l1/TUTORIAL_zh-TW.md)
- Progress update：[PowerPoint](results/L1_synthetic_2026-11-16/presentation/L1_progress_update.pptx)、[PDF](results/L1_synthetic_2026-11-16/presentation/L1_progress_update.pdf)、[中文講稿](results/L1_synthetic_2026-11-16/presentation/SPEAKER_NOTES_zh-TW.md)

完整重跑請選新的空白資料／結果目錄，避免改寫既有圖像或凍結紀錄：

```bash
conda activate ece253-ocr
bash scripts/run_l1.sh data/synthetic/l1_repro results/L1_repro
```

共同 runner 的方法名：`gamma`、`clahe`、`adaptive_gamma`、
`adaptive_clahe`、`l1_system`。配置在 `configs/l1_*.json`。
CLI 及輸出格式與 E1 相同；自適應參數、門控與 fallback 在 `method_info`。
