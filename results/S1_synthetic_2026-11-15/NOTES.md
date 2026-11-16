# S1 合成陰影實驗紀錄（2026-11-15 Pacific）

**結論：固定方法在這批合成資料表現較好；未支持自適應優於調好的 Fixed。** 本次完成可重現實作、572 次實際 OCR、44 項測試與留出評估。這是 8 個自行撰寫並渲染的合成頁，沒有真實手機或外部資料驗證。

## 範圍與來源

只新增 S1。methods.py 只新增註冊；未改 run/prep/ocr/metrics/noise/synth/psf 的共享行為，未修改 L1/B1。保留開始前已存在的 pilot_v1 變更和 S1_wsl_smoke。
Bako 是有來源與授權的發布 C++ 程式 Python/OpenCV 移植，標籤明列 port；未驗證原 Windows binary parity。詳見 [參考來源](../../docs/s1/REFERENCE.md)、[完整教學](../../docs/s1/TUTORIAL_zh-TW.md)、[重現命令](../../docs/s1/REPRODUCE.md)。

## 資料與凍結

- page s1_p01–03 為 dev，s1_p04–08 為 holdout，同頁四個條件一起拆分。3 個開發頁、5 個留出頁；各 12／20 張，共 32 張。
- 正常、輕陰影、重陰影、陰影＋失焦；平滑 sigmoid 加橢圓遮罩，強度 0/.35/.78/.65；混合條件用共享 PSF 模擬失焦，沒有實作 B1 去模糊方法。
- 資料 seed base=12530，頁幾何 seed=12530+100×page_index；捕捉 seed 再加 condition_index+1；方法 seed=253；bootstrap seed=25306。
- 字型 DejaVuSerif，26–42 px，長邊 1224–1976 px，RGB 紙墨沿用 shared synth。詳見 generation.json 和 dev/holdout manifests。
- 固定網格 120 次、自適應網格 132 次、凍結 dev 108 次、holdout 180 次、原生控制 32 次，共 572 次，全部 status=ok。診斷 severity 會輸出未處理灰階，屬重複 OCR 控制，不另當作新方法。
- 所有候選只讀 dev；固定 Bako b41/s40、Sauvola w51/k.2、resolution base41/longside1600、adaptive window factor3/k.2、tau_B=.8。正常 dev CER 增幅均為 0，符合 ≤0.5 pp。
- Fixed 的正式比較基準是 tuned Bako b41。多個候選同為零，以程式中的固定順序解平手；不是宣稱它比同樣零錯誤、成本較低的 Sauvola 更好。
- S5/S6 共用 gate。門檻候選的 joint dev CER 除 1.2 外均為 0；平手優先較少處理、再較高 τ，因而選 .8。audit 包含候選表、開發頁 ID、code/data/results SHA256、凍結時間。
- 留出資料開始評估後沒有調整方法、門檻或窗口；後續只新增分析、測試與文件。

## 實際主結果

百分比表；page CER/WER 是先頁內、再跨頁平均。所有方法在正常 dev 與 holdout 的 CER 增幅為 0。

| split | 方法 | pooled CER % | pooled WER % | page CER % | page WER % | 字符編輯／參考字符 | 改善／變差影像比例 |
|---|---|---:|---:|---:|---:|---:|---:|
| dev | Fixed_Bako_tuned | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | S1_bako_reference_port | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | S2_sauvola_fixed | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | S3_bako_resolution | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | S4_sauvola_adaptive | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | S5_gated_fixed | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | S6_gated_adaptive | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/7128 | 50% / 0% |
| dev | Tesseract_native_Sauvola | 0.0842 | 0.5085 | 0.0836 | 0.5173 | 6/7128 | 50% / 0% |
| dev | untreated | 37.7946 | 37.9661 | 37.8193 | 37.9123 | 2694/7128 | 0% / 0% |
| holdout | Fixed_Bako_tuned | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/12016 | 50% / 0% |
| holdout | S1_bako_reference_port | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/12016 | 50% / 0% |
| holdout | S2_sauvola_fixed | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/12016 | 50% / 0% |
| holdout | S3_bako_resolution | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0/12016 | 50% / 0% |
| holdout | S4_sauvola_adaptive | 0.0083 | 0.0513 | 0.0085 | 0.0505 | 1/12016 | 50% / 0% |
| holdout | S5_gated_fixed | 14.4807 | 15.6057 | 14.5086 | 15.6068 | 1740/12016 | 20% / 0% |
| holdout | S6_gated_adaptive | 14.4807 | 15.6057 | 14.5086 | 15.6068 | 1740/12016 | 20% / 0% |
| holdout | Tesseract_native_Sauvola | 0.1997 | 1.1294 | 0.1975 | 1.1222 | 24/12016 | 50% / 0% |
| holdout | untreated | 26.9973 | 28.7474 | 27.0083 | 28.8012 | 3244/12016 | 0% / 0% |

## 條件分層與配對結果

| 留出條件 | Untreated CER % | S6 CER % | fixed Bako / fixed Sauvola CER % | S6 gate 開啟 |
|---|---:|---:|---:|---:|
| normal | 0.0000 | 0.0000 | 0 / 0 | 0/5 |
| mild_shadow | 0.0000 | 0.0000 | 0 / 0 | 0/5 |
| strong_shadow | 54.2943 | 18.3755 | 0 / 0 | 3/5 |
| shadow_defocus | 53.6951 | 39.5473 | 0 / 0 | 1/5 |

- tuned Fixed vs Untreated 的 pooled CER 改善 26.9973 pp（3244 次字符錯誤減為 0）。S6 改善 12.5166 pp，但比 tuned Fixed 差 14.4807 pp。
- 以頁為單位 bootstrap 10,000 次：S6−Fixed pooled ΔCER = +14.4807 pp，95% percentile CI [+6.7357,+21.7181]；S6−Untreated = −12.5166 pp，CI [−24.3298,−2.5713]。
- Page-mean 對應的 S6−Fixed = +14.5086 pp，CI [+6.7288,+21.7208]；S6−Untreated = −12.4997 pp，CI [−24.4481,−2.5678]。正差代表退步。
- S5 與 S6 在所有留出圖的 OCR 逐圖相同，差值與配對 CI 都是 0。解析度適配未顯示額外精度改善；固定、校準 Bako 都達到此資料的零錯誤天花板。
- 只有五個獨立合成留出頁，CI 僅供探索；這些區間不是對真實文件母體的可靠保證。

## 失敗案例：量測事實與假設分開

**已驗證：** S5/S6 漏判 6/10 張重陰影或混合圖；這些圖 v_B≤.8、applied=false，保存的影像與 Untreated 相同。沒有 GMM 或少 tile 回退；問題是 gate 正常地執行了錯誤的跳過決策。
例如 s1_p04_strong_shadow 的 v_B=.60938，S6 CER=41.6949%；s1_p04_shadow_defocus 的 v_B=.49276，CER=41.1864%。固定 Bako／Sauvola 在相同圖都是 0。s1_p08_shadow_defocus 的 v_B=.64917，S6 CER=52.7048%。
**已驗證：** S4 在 s1_p04_strong_shadow 將 `codes` 認成 `cedes`，1 次字符替換／590 字符；其估計文字高度 13 px、窗口 39，固定窗口 51 沒有這個錯誤。所有留出圖合計 1/12016 字符錯誤。
**已驗證：** k=.34 的若干開發候選造成額外錯字，完整 reference/OCR 保留於 development_regressions.md。沒有隱藏不佳候選，也沒有在留出後換 k。
**假設：** 三個開發頁未涵蓋足夠的陰影面積／位置變化，使量化分位差的門檻泛化失敗；v_B 同時受面積、幾何與中位亮度影響，並非遮罩強度的單調真值。仍需更多獨立頁驗證原因。
**假設：** 小窗口可能改變局部筆畫，導致 o/e 錯誤；本次沒有額外分析 OCR 字框與內部切分，不能把它定為唯一機制。

## 圖表與逐圖證據

analysis/ 內有 CER by method、CER vs v_B、Bako block-size、Sauvola window-size、k 比較、runtime vs CER、代表輸出、兩端差值與相對 Fixed 的最差案例，均使用實際結果，另存 PNG/SVG。
例子依「各條件第一個留出頁、S6 對 Untreated 差值兩端、對 Fixed 最差兩張」決定。S6 對 Untreated 的最大差值為 0，標示為平手；不能捏造正的退步。原始 OCR、reference 與最小字符編輯操作存於 examples.md／character_errors.json。
全結果表在 metrics_by_split_condition.csv／per_image.csv；所有 572 次 run（包括開發網格與重跑）另存 all_executed_metrics.csv／all_executed_per_image.csv。原生 Sauvola 是 grayscale + Tesseract method=2；外部二值方法仍用共用 method=0。

## 測試與限制

實作前 29 項測試全通過，新增 15 項後共 44 項全通過。涵蓋固定 seed、有限值與範圍、全黑／均勻／小圖、反射邊界的直接 Sauvola 公式、背景 tile、嚴格 gate、參數邊界、故障回退、shared pipeline、拒絕 holdout 調參與頁級 bootstrap。既有 edgepsf 測試有 ResourceWarning，未影響結果，未修改 B1。
沒有真實拍攝、SmartDoc-QA 的可用本地圖像與核對 transcript；未下載並杜撰對應文字。單一字型、平整紙張、無 JPEG／透視／HDR，生成器與校正假設相近，屬偏樂觀測試。原 Windows Bako binary 未做 parity。
Block 掃描同時改 stride 以維持 1 pixel overlap，不能將速度變化純歸因 block。多個固定方法 dev/holdout 全零，資料不足以識別精度差異。不能宣稱 adaptive 比 fixed 好，也不能推論所有陰影都可完全消除。

## 下一步

Jing-Hua：取得真實開發圖與核對 transcript；在更多頁面、陰影覆蓋比例、硬邊與字型上重新校準。這批留出頁已被分析，下一版應準備新的獨立評估頁。再做原始 C++ parity、SmartDoc-QA 預定子集與真實相機驗證。
報告應展示 Bako RGB 場、Sauvola 公式、split/凍結、主表與 CPU，以及 gate 漏判與 o→e 失敗例。明列合成限制與負結果；不要只挑零錯誤圖片。

原生控制組在 shared runner 中以 untreated 函式提供共用灰階；它獨立使用 OCR method=2，因此該 run 的原始 delta 欄是自身對照。正式跨方法配對以 analysis/ 的表格為準，與主實驗的輸入、transcript、模型 hash 已核對完全相同。

首次整批 CPU 計時在完成前被終止（exit 143），只留下文字進度、沒有完整計時表，不引用該次數字。已加入逐圖 checkpoint，重新以每批 5 張執行完整的預熱＋三次 protocol；可重複同一命令續跑，並檢查設定／manifest hash。

## 前處理 CPU 計時（已實際完成）

Intel i7-10750H / WSL2；20 張留出圖各方法預熱一次、重複三次、每圖取最小，再跨影像取中位數。包含 gate、文字高度與背景統計，排除讀圖、PNG 存檔和 OCR。

| 方法 | median min CPU ms | median min wall ms |
|---|---:|---:|
| untreated | 6.8 | 6.8 |
| S1_bako_reference_port | 2042.8 | 2044.3 |
| Fixed_Bako_tuned | 855.2 | 856.7 |
| S2_sauvola_fixed | 33.0 | 33.0 |
| S3_bako_resolution | 744.2 | 744.3 |
| S4_sauvola_adaptive | 72.3 | 60.3 |
| S5_gated_fixed | 59.3 | 59.3 |
| S6_gated_adaptive | 56.8 | 56.8 |
| severity | 51.6 | 52.0 |

固定 Sauvola 在本合成集達到零錯誤，前處理 CPU 約 33 ms；固定 Bako 約 855 ms，原始設定移植約 2043 ms。解析度 Bako 約 744 ms，無額外 CER 改善。S6 約 57 ms 的中位數來自 16/20 張跳過校正，不能忽略其錯誤率較高。
CPU 與 wall 的差異可能來自 OpenCV 部分操作使用多個執行緒；GMM 本身固定單執行緒。這些數字不是端到端 OCR CPU 時間。原生 Sauvola 的額外工作發生在 OCR 內，不能只拿其前處理灰階成本比較整體速度。
此 WSL 會話沒有獨立確認 Windows 主機的電源／省電狀態；計時作為本機參考，正式跨機報告仍應在確認電源條件後重測。不同平台／字型／圖像不可直接合併。
