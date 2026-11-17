# L1 低光合成實驗 — Wen-Chieh Lo

日期：2026-11-16（Pacific）。分支：`feature/low-light`。依據 Revised Project Proposal §4–6。

本輪完成低光分支的合成實驗與 progress update 素材。真實手機拍攝、SmartDoc-QA、全組 Bako／deblur／L1 組合仍未完成。

## 可追溯的實驗設計

- 10 個自行撰寫的英文文字頁、兩種字型、24–32 px；4 頁開發／6 頁留出。
- 每頁正常、低光、極低光、低光高噪聲、極低光高噪聲、低光加陰影，共 60 張。
- gain + Poisson 光子噪聲 + Gaussian 讀出噪聲；平整紙張，無手機 ISP／JPEG。
- Gamma 五個固定值、CLAHE 三個 clip limit、兩種自適應、同算子的 Fixed／Gated／Adaptive。
- 只在開發集挑參，以按頁平均 CER 最低及正常圖增幅 ≤0.5 pp 為準；凍結後才開始留出 OCR。
- 主實驗使用共用 Tesseract 5.5.4／OEM1／PSM6／DPI300／Otsu。另跑相同灰度的原生 Sauvola。
- 共 996 次記錄的 OCR（包含基線、網格、最終重跑及診斷控制，不代表 996 張獨立影像）。
- 英語模型 SHA256：`7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2`。
- 凍結 UTC 時間：`2026-11-16T18:11:41.671793+00:00`。
- 選定參數：`{"gamma": "gamma_0.25", "clahe": "clahe_1", "adaptive_gamma": "gamma_adaptive", "adaptive_clahe": "clahe_auto_c2_k12", "matched_fixed": "gamma_0.25"}`。

完整事前規則見 [PROTOCOL](../../docs/l1/PROTOCOL.md)；重現見 [REPRODUCE](../../docs/l1/REPRODUCE.md)。

## 主結果

| 方法 | Dev CER % | Holdout CER % | Holdout WER % | 按頁 CER % | 變差／36 | 前處理 CPU ms |
|---|---:|---:|---:|---:|---:|---:|
| untreated | 31.3564 | 25.1348 | 46.7939 | 25.1701 | 0 | 2.1 |
| Gamma_fixed | 9.1516 | 8.4109 | 10.5193 | 8.4528 | 0 | 9.0 |
| CLAHE_fixed | 25.2422 | 25.4208 | 47.8802 | 25.4592 | 14 | 5.4 |
| Gamma_adaptive | 9.1516 | 8.4109 | 10.5193 | 8.4528 | 0 | 36.4 |
| CLAHE_noise_adaptive | 22.3357 | 24.1381 | 49.6555 | 24.3227 | 20 | 99.1 |
| L1_Fixed | 9.1516 | 8.4109 | 10.5193 | 8.4528 | 0 | 36.4 |
| L1_Gated | 9.1516 | 8.4109 | 10.5193 | 8.4528 | 0 | 37.7 |
| L1_Adaptive | 9.1516 | 8.4109 | 10.5193 | 8.4528 | 0 | 59.0 |
| Native_Sauvola | 2.4221 | 2.3489 | 7.0747 | 2.3844 | 0 | —（在 OCR 內） |

CPU 包含背景統計與 gating，排除讀圖、PNG、OCR；每圖預熱一次＋三次取最小，再跨圖取中位數。相同環境內探索比較，主機電源狀態未獨立確認。

## 分條件結果

| 條件 | 原圖 CER % | 固定 Gamma | 固定 CLAHE | 自適應 Gamma | 噪聲感知 CLAHE | Matched Adaptive |
|---|---:|---:|---:|---:|---:|---:|
| normal | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| dim | 0.000 | 0.000 | 0.000 | 0.000 | 2.059 | 0.000 |
| very_dim | 3.554 | 0.000 | 25.833 | 0.000 | 19.412 | 0.000 |
| dim_high_noise | 0.098 | 0.000 | 18.039 | 0.000 | 10.025 | 0.000 |
| very_dim_high_noise | 98.995 | 13.480 | 86.961 | 13.480 | 88.480 | 13.480 |
| dim_shadow | 48.162 | 36.985 | 21.691 | 36.985 | 24.853 | 36.985 |

## 固定與自適應的公平對照

| 左方法 − 右方法 | ΔCER pp | 頁級 bootstrap 95% CI pp |
|---|---:|---:|
| L1_Adaptive − L1_Fixed | +0.0000 | [+0.0000, +0.0000] |
| L1_Gated − L1_Fixed | +0.0000 | [+0.0000, +0.0000] |
| L1_Adaptive − L1_Gated | +0.0000 | [+0.0000, +0.0000] |
| L1_Adaptive − untreated | -16.7239 | [-21.2103, -11.9424] |
| Gamma_adaptive − Gamma_fixed | +0.0000 | [+0.0000, +0.0000] |
| CLAHE_noise_adaptive − CLAHE_fixed | -1.2827 | [-4.8601, +4.6948] |

每次重抽整個原始頁，六種條件一起抽；10,000 次，seed 2531606。僅六個獨立合成留出頁，CI 只供探索。

## 決策、正常圖及失敗案例

| 方法 | 執行／36 | fallback | Gamma 下限命中 | Gamma 上限命中 | 正常圖 pooled CER Δ pp |
|---|---:|---:|---:|---:|---:|
| Gamma_adaptive | 36 | 0 | 30 | 5 | +0.0000 |
| CLAHE_noise_adaptive | 36 | 0 | 0 | 0 | +0.0000 |
| L1_Fixed | 36 | 0 | 0 | 0 | +0.0000 |
| L1_Gated | 30 | 0 | 0 | 0 | +0.0000 |
| L1_Adaptive | 30 | 0 | 30 | 0 | +0.0000 |

- 實測結論：自適應與調好的 Fixed 相同，未見額外精度收益。Matched ΔCER=+0.0000 pp。
- 固定 CLAHE 相對原圖差值最大的圖：`l1_p10_very_dim`，字符錯誤 11 → 315，ΔCER +42.877 pp。差值非正時不稱為退步。
- Matched Adaptive 相對 Fixed 差值最大的圖：`l1_p05_normal`，字符錯誤 0 → 0。相同即平手。
- Gamma 公式若低於 0.25，就失去進一步調強度的空間；這是本次 bound-hit 的直接觀測。
- CLAHE 增強可能改變噪聲、二值化和文字切分。CER 與圖片支持變差現象，尚未證明唯一因果機制。
- 本輪沒有依留出結果改方法、門檻或參數；下一版需新的獨立評估頁。

## 驗證

- 獨立重算 540 份最終原始 OCR 的字符／詞編輯數，與結果表一致。
- 全部開發候選及最終方法 status=ok；輸入 hashes、版本和模型保存在各 run_info.json。
- 完整測試見 tests.log；資料檔案雜湊通過 --verify；計時三次準備後像素雜湊相同。
- 原有 smoke test 改成私有暫存合成 fixture，以便 clone 缺 PNG 時仍可跑，不改其他組員的 pilot 資料。

## Progress update 使用方式

直接開 [PowerPoint](presentation/L1_progress_update.pptx) 或 [PDF](presentation/L1_progress_update.pdf)。
中文講稿在 [SPEAKER_NOTES_zh-TW.md](presentation/SPEAKER_NOTES_zh-TW.md)，也已放入 PowerPoint notes。
投影片標示合成限制；實驗原始表與 SVG／PNG 在 analysis/。

下一步：真實低光照片與 transcript、獨立頁級拆分、重新校準目標及噪聲映射，再接全組管線與外部資料。
