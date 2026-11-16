# S1 實作前檢查（2026-11-15 Pacific）

使用者提到的 prompt.txt 不存在；讀取最初 `configs/prompt_0.txt`，使用者移動後再讀取根目錄 `prompt_0.txt`，內容相同。工作分支 `feature/shadow-removal`。完整閱讀 `ECE253_Team_Worklog.md`、README 與現有方法／評分／OCR／資料生成／測試；未發現 revised proposal 獨立檔案，依工作日誌所摘錄的提案要求。

既存未提交：`data/synthetic/pilot_v1/generation.json`、`syn_p001.txt`，未追蹤 prompt 與 `results/S1_wsl_smoke/`。原樣保留；不以本次修改覆蓋它們。

架構：

- prep.load_rgb：EXIF → 共用 crop → uint8 RGB；to_gray 用整數分子 BT.601，避免平台灰階差異。
- methods.METHODS：函式接 RGB，可回傳 gray 或 (gray, info)。S1 RGB 校正放在灰階之前。
- run：manifest 相對路徑、每圖每方法迴圈、統一量化 PNG、OCR、score、輸入雜湊、method_info、結果 CSV。
- ocr：Tesseract CLI、版本與英語模型 hash；現有設定 OEM1 / PSM6 / DPI300 / thresholding_method=0 / OMP_THREAD_LIMIT=1。
- metrics：NFKC、合併空白、保留大小寫標點；編輯距離；pooled 與 image mean 已有，page mean／條件分層／配對統計要另外分析。
- noise：可重用 `_dilate` 與背景 tile/遮罩概念；有效比例 >=25%，少於 4 tiles 回 Untreated。保留其 B1 實作。
- synth：重用 render_page 與紙墨 RGB；S1 新建獨立生成器，不修改 B1 的資料集、PSF 或噪聲校準。
- timing：既有多次預熱／重複取最小的彙整可重用。

實作前 S1 缺項：Bako、Sauvola、陰影 v_B、文字尺寸、門檻校準與凍結、S1 manifests、圖表／教學與交接。僅新增 S1 模組；methods.py 只新增註冊。run/prep/ocr/metrics/noise/synth/psf 均保持原行為。

測試：系統 python PATH 初次 29 項：28 通過、1 OCR skip。發現 conda 的 Tesseract 5.5.4，加入 PATH 後再跑 **29/29 全通過**。既有 test_edgepsf 有未關閉 CSV 的 ResourceWarning，不影響結果；不順便改 B1。合成清晰 smoke CER=0（本機 Linux／DejaVu Serif 字型，不能和同學 macOS／Times New Roman 的 0.0011 直接比較）。
