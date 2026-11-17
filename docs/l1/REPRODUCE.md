# L1 重現與檔案導覽

本輪限定合成實驗，對應 Wen-Chieh Lo 的低光分支。未使用真實照片或
SmartDoc-QA，尚未整合 Bako 與 deblur。研究設計見 [PROTOCOL.md](PROTOCOL.md)。

## 安裝與完整重跑

```bash
conda env create -f environment.yml
conda activate ece253-ocr
python -m unittest discover -s tests -v
bash scripts/run_l1.sh data/synthetic/l1_repro results/L1_repro
```

所有實驗與簡報共用此環境；已有 `ece253-ocr` 時，改用
`conda env update -f environment.yml` 更新套件。

兩個輸出目錄請選**尚不存在或空白**的路徑。完整腳本會依序生成資料、
校準正常亮度、開發集網格、凍結、開發／留出最終實驗、原生 Sauvola、
三次計時、統計與圖表、PDF／PPTX。所有路徑請在倉庫根目錄執行。
字型預設為 Linux 的 DejaVu Serif／Sans；其他 OS 可先用
`python -m ocr253.lowlight_synth --help` 查看字型參數，並手動執行各階段。
字型、PNG、transcript 的 SHA256 都會記錄；不同字型是另一個實驗版本。
`conda-linux-64-explicit.txt` 保留這次 Linux 環境的完整套件 URL。

不要直接把資料重新生成到非空的 `l1_v1`：clone 包含 manifest 與文字，
PNG 因體積而不追蹤。請生成到新的 `l1_repro`，並沿用新的 manifest。
`--verify` 只適用於已生成完整 PNG 的目錄，用於核對所有資料雜湊。

## 只跑已凍結的設定

以下沿用本次參數，不再選參；會在新目錄生成診斷資料。字型／軟體版本
應與紀錄一致，才能比較像素與 OCR。不要覆寫留存結果。

```bash
python -m ocr253.lowlight_synth --out data/synthetic/l1_repro
python -m ocr253.run --manifest data/synthetic/l1_repro/holdout.csv \
  --methods-config configs/l1_frozen.json --out results/L1_manual_holdout
```

## 本次實際執行

輸出：`results/L1_synthetic_2026-11-16/`。

```bash
python -m ocr253.lowlight_synth --out data/synthetic/l1_v1
python -m ocr253.lowlight_experiment prepare --data data/synthetic/l1_v1 --out configs
python -u -m ocr253.run --manifest data/synthetic/l1_v1/dev.csv \
  --methods-config configs/l1_dev_grid.json \
  --out results/L1_synthetic_2026-11-16/dev_grid --no-save-images
python -m ocr253.lowlight_experiment freeze \
  --results results/L1_synthetic_2026-11-16/dev_grid/results.csv \
  --out configs/l1_frozen.json
```

凍結後的 dev_final、holdout、native_dev、native_holdout、timing、analysis
與 presentation 命令，與 `scripts/run_l1.sh` 後半一致。將 DATA 設為
`data/synthetic/l1_v1`、ROOT 設為本次輸出路徑、CONFIG_DIR 設為 `configs`。

## 如何使用結果

- `dev_grid/`：所有參數候選、原始 OCR、環境與輸入 hashes。
- `configs/l1_frozen.audit.json`：只讀開發集的選型、候選表、凍結時間與 hashes。
- `holdout/`：最終留出結果與實際送入 OCR 的影像（prepared 不追蹤）。
- `native_*`：相同灰度輸入 + Tesseract 原生 Sauvola 控制。
- `analysis/metrics.csv`：按 split／條件分層，含 CER、WER、按頁平均與變差數。
- `analysis/paired_bootstrap.csv`：按原始頁配對，不把同頁六張當成獨立樣本。
- `timing/`：預熱＋三次重複的原始 CPU／wall、像素 hash 與彙整。
- `presentation/`：英文 PowerPoint、PDF、逐頁 PNG、中文講稿。

原生 Sauvola 在共用 runner 的 method 為 untreated，所以該 run 的原始
`delta_*` 是自身對照。跨方法差異應讀 `analysis/metrics.csv`，它以主實驗
的 Untreated 配對比較。

所有 normal、single-artifact 和 mixed 結果都應呈現。留出頁分析後已不再
適合用來調參；若修改方法，請建立新的獨立評估頁與實驗版本。
