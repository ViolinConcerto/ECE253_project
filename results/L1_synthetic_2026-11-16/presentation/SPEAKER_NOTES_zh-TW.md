# L1 Progress Update — 中文講稿與使用說明

投影片為英文，這份講稿與 PowerPoint speaker notes 為中文。約 5–7 分鐘；短版可用第 1、2、5、7、8、10 頁。
所有結果是合成資料；PDF/PPTX 與原始 PNG 均由實驗 CSV 生成。PPTX 投影片為完整圖像，講稿可編輯；圖表另附 SVG。

## 1. Low-light enhancement for document OCR

這次完成的是低光分支的合成實驗。研究問題是依影像調強度能否比調好的固定參數更好，並非只把照片變亮。所有數據都來自實際執行，還沒有真實手機驗證。

## 2. Controlled experiment and fair comparison

共 60 張圖，拆分單位是原始文字頁。開發集 24 張、留出集 36 張，不能把同頁不同條件當成獨立頁。低光使用增益加 Poisson–Gaussian 模型，仍缺少手機 ISP 和 JPEG 的影響。

## 3. Methods and adaptive decisions

Gamma 依排除文字後的背景亮度，朝正常開發頁的目標亮度調整。CLAHE 用背景噪聲估計降低 clip limit。Fixed 全執行，Gated 只改是否執行，Adaptive 再改強度，才能隔離不同貢獻。

## 4. Development parameter sweep

這張圖只使用開發集。選型目標是按頁平均 CER 最低，並要求正常圖相對 Untreated 增幅不超過 0.5 個百分點。所有候選都保留，沒有利用留出結果重選參數。

## 5. Held-out OCR results

留出原圖 CER 為 25.13%。固定 Gamma 8.41%，固定 CLAHE 25.42%。相同算子比較中，自適應 8.41%，固定 8.41%。原生 Sauvola 的 CER 是 2.35%，顯示只調整 OCR 內部二值化也很有競爭力。主實驗仍統一 Otsu，沒有針對某方法偷換 OCR。

## 6. Which conditions are difficult?

平均值可能掩蓋高噪聲與混合陰影的問題。這裡分開看每個條件。低光增強不會恢復已丟失的訊號，也沒有執行其他組員的陰影校正。噪聲感知 CLAHE 的 CER 略降，但 WER 比原圖高，因此不能宣稱所有指標都改善。

## 7. Visible changes versus recognition

前兩列為第一個留出頁的預定條件，最後一列是固定 CLAHE 相對原圖差值最大的案例：l1_p10_very_dim，字符錯誤由 11 到 315。若差值非正就不能稱為退步。畫面固定亮度顯示範圍，沒有自動曝光美化。

## 8. Why adaptation can lose its effect

Gamma 的公式目標來自正常開發頁，但低光算出的值常小於 0.25，受到 proposal 的範圍限制後變成相同的固定值。因此有做自適應演算法不代表實際參數有明顯改變。右圖顯示噪聲增加時 CLAHE 強度下降，是否提升 OCR 仍要看結果。

## 9. Preprocessing cost

每張圖預熱一次、重複三次取最小，再跨圖取中位數。這是同機前處理 CPU 比較，不是端到端速度，也不能直接和其他組員的 Mac 或 WSL 時間比較。主機省電狀態未獨立確認。

## 10. Findings and next steps

信賴區間按原始頁分組重抽，不把 36 張當成 36 個獨立樣本。正常圖的 pooled 增幅僅是描述，開發選型採按頁限制。Matched Adaptive 與 Fixed 的 CER 差和其 bootstrap 區間皆為零，因為逐圖錯誤數相同。這輪結果是 progress update 的已完成部分；下一步是真實相機資料和全管線整合，不能宣稱完成最終專案。
