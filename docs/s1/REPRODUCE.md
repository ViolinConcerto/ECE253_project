# S1 重現指南

這是純合成的 S1 pilot，非真實手機驗證。原有 L1/B1 與 `ocr253.run` 評分口徑未改。

## 目前這台 WSL：第一次手動重跑

環境與 32 張合成圖已存在，不必重新安裝或重新生成。先在 WSL 終端機執行：

```bash
cd /home/josephood/projects/ECE253_project
export PATH=/home/josephood/miniforge3/envs/ece253-ocr/bin:$PATH
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m ocr253.run \
  --manifest data/synthetic/s1_v1/holdout.csv \
  --methods-config configs/s1_frozen.json \
  --out results/S1_manual/holdout
```

這會使用已凍結參數，重跑 20 張留出圖、9 種配置（其中 severity 是未處理影像的統計診斷），共 180 次 OCR。終端機會列出每張 CER/WER 與最後總表。結果在 `results/S1_manual/holdout/`，包含逐圖 `results.csv`、總表 `summary.csv`、`prepared/` 與 `ocr/`。同一資料與環境的預期 pooled CER：Untreated 26.9973%、固定 Bako／固定 Sauvola 0%、S5/S6 14.4807%。

輸出目錄已有結果時，請改成新的名稱，例如 `results/S1_manual_02/holdout`。這個簡短流程只重跑凍結留出評測；要重現全部候選、原生控制、正式計時與圖表，使用下方完整流程。

## 環境

本次使用 Linux x86_64、Python 3.10、numpy 2.2.6、Pillow 12.1.1、OpenCV 4.12.0、matplotlib 3.10.8。OCR 用既有 conda 環境的 Tesseract 5.5.4；版本、模型 SHA256 與輸入 hash 見每次 `run_info.json`。不要只憑版本相同就合併別台機器結果，字型與圖像 hash 也要一致。

本次安裝與檢查命令：

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install opencv-python-headless==4.12.0.88
export PATH=/home/josephood/miniforge3/envs/ece253-ocr/bin:$PATH
.venv/bin/python -m unittest discover -s tests -v
```

其餘 numpy/Pillow/matplotlib 已存在系統 site-packages。從空白 Python 環境重建，可安裝 `requirements-s1-lock.txt`；Tesseract 與字型須另外具備。將 PATH 改成你自己已安裝 Tesseract 5.5.4 的位置。本次字型實際路徑與 SHA256 在 `data/synthetic/s1_v1/generation.json`，字型不同必須另標結果。

## 只重跑凍結評測

若資料 PNG 不在 clone 中，先在空的輸出目錄生成資料。生成器會拒絕覆蓋非空目錄；保留舊檔時請改用新的 --out 並相應調整 manifest 路徑。

```bash
.venv/bin/python -m ocr253.shadow_synth --out data/synthetic/s1_v1 --seed 12530
```

使用已凍結的 `configs/s1_frozen.json`，不再選參數。下列輸出目錄中的結果檔須不存在：

```bash
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/dev.csv --methods-config configs/s1_frozen.json --out results/S1_repro/dev_final
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/holdout.csv --methods-config configs/s1_frozen.json --out results/S1_repro/holdout
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/dev.csv --methods-config configs/s1_native_control.json --ocr-config configs/s1_native_sauvola_ocr.json --out results/S1_repro/native_dev
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/holdout.csv --methods-config configs/s1_native_control.json --ocr-config configs/s1_native_sauvola_ocr.json --out results/S1_repro/native_holdout
.venv/bin/python -m ocr253.shadow_analysis timing --manifest data/synthetic/s1_v1/holdout.csv --config configs/s1_frozen.json --out results/S1_repro/timing
```

圖表程式同時讀取固定與自適應開發網格。沿用已完成的開發結果，可先複製兩個目錄；這不會重新調參：

```bash
cp -a results/S1_synthetic_2026-11-15/dev_fixed results/S1_repro/dev_fixed
cp -a results/S1_synthetic_2026-11-15/dev_adaptive results/S1_repro/dev_adaptive
```

也可在新的輸出目錄重跑下一節的兩個開發網格。所有必要結果與計時都備齊後，執行：

```bash
.venv/bin/python -m ocr253.shadow_analysis analyze --root results/S1_repro --config configs/s1_frozen.json
```

## 本次實際開發與凍結命令

依序跑固定基線、確認結果，再跑自適應網格。`ocr253.run` 會拒絕覆蓋已有結果。完整 stdout/stderr 保存在結果根目錄 `*.log`。

```bash
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/dev.csv --methods-config configs/s1_fixed_grid.json --out results/S1_synthetic_2026-11-15/dev_fixed
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/dev.csv --methods-config configs/s1_adaptive_grid.json --out results/S1_synthetic_2026-11-15/dev_adaptive
.venv/bin/python -m ocr253.shadow_experiment --dev-fixed results/S1_synthetic_2026-11-15/dev_fixed/results.csv --dev-adaptive results/S1_synthetic_2026-11-15/dev_adaptive/results.csv --out configs/s1_frozen.json
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/holdout.csv --methods-config configs/s1_frozen.json --out results/S1_synthetic_2026-11-15/holdout
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/dev.csv --methods-config configs/s1_frozen.json --out results/S1_synthetic_2026-11-15/dev_final
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/dev.csv --methods-config configs/s1_native_control.json --ocr-config configs/s1_native_sauvola_ocr.json --out results/S1_synthetic_2026-11-15/native_dev
.venv/bin/python -m ocr253.run --manifest data/synthetic/s1_v1/holdout.csv --methods-config configs/s1_native_control.json --ocr-config configs/s1_native_sauvola_ocr.json --out results/S1_synthetic_2026-11-15/native_holdout
.venv/bin/python -m ocr253.shadow_analysis timing --manifest data/synthetic/s1_v1/holdout.csv --config configs/s1_frozen.json --out results/S1_synthetic_2026-11-15/timing
.venv/bin/python -m ocr253.shadow_analysis analyze --root results/S1_synthetic_2026-11-15 --config configs/s1_frozen.json
.venv/bin/python -m unittest discover -s tests -v
```

凍結檔已存在時 selector 會拒絕改寫。重現開發選型請將 --out 改成 `configs/s1_repro_frozen.json`，比較 methods 內容；audit 的時間戳自然不同。

開發固定網格：Bako blocks 21/41/61（stride=block−1），Sauvola windows 31/51/91 × k=.2/.34。自適應網格：resolution base blocks 21/41/61；窗口因子 2/3/4 × k=.2/.34。門檻候選 .05/.1/.2/.35/.5/.8/1.2。目標按頁平均 CER，正常圖增幅 ≤.005；平手按 selector 內明確順序。門檻以 Fixed/Adaptive 兩者的平均開發 CER 決定；平手取較少處理，再較高門檻。所有候選結果保留於 `s1_frozen.audit.json`。τ 不是由留出結果選的。

實際曾在生成器尚未完成時啟動一次 dev run，因 manifest 尚不存在而停止，未產生評分；錯誤保存在 `initial_manifest_not_ready.log`。等待生成完成後正常重跑；不把該失敗算成 OCR 實驗。

## 計時與統計

- OCR 主實驗共用 `thresholding_method=0`，包含外部二值影像。原生 Sauvola 控制組是共用灰階直接進 Tesseract、method=2、kfactor=.34；不是外部 Sauvola。
- 每次 `results.csv` 保留逐圖 CER/WER、編輯數、params、method_info、單次 CPU/wall 與 OCR wall。
- 正式前處理 CPU 基準在 OCR 實驗結束後單獨跑：每張每方法預熱一次，重複三次，取最小，再對影像取中位數。包含門控／統計，排除讀圖、PNG 儲存與 OCR；不稱作端到端 CPU 時間。
- 每次重複核對準備後像素 SHA256；不同即停止。
- 配對 bootstrap 以原始 page_id 為單位抽樣 10,000 次，seed=25306；同頁四種條件一起抽，避免把 20 張當成 20 個獨立頁。僅五個留出頁，區間只供探索。
- 圖表 PNG 與 SVG 在 `analysis/`；逐圖表、條件分層表、配對區間、門控與 severity 表也在該目錄。定性例子固定選第一個留出頁各條件與 S6 差值的兩端，最大差值若為 0 就是平手，不稱作退步。
- 原生控制組沒有單獨前處理演算法，其前處理就是 Untreated；其 OCR wall 存在控制組結果中。計時圖只比較外部方法。

## 本機計時分批續跑

首次整批計時曾以 exit 143 提前終止；未引用那次尚未寫出的數字。正式重跑時，以下相同命令連續執行四次，每次只增加 5 張圖：

```bash
.venv/bin/python -m ocr253.shadow_analysis timing --manifest data/synthetic/s1_v1/holdout.csv --config configs/s1_frozen.json --out results/S1_synthetic_2026-11-15/timing --max-images 5
```

每次會跳過 checkpoint 中已完成的 image_id，核對 config/manifest hash；每張仍各自預熱一次、重複三次。20 張全完成後才寫出 timing_per_image.csv 與 timing_summary.csv。四次 stdout 分別保存於 timing_batch1.log 至 timing_batch4.log。若沒有 --max-images，仍會每張保存進度，意外中止後可重複相同命令續跑。
