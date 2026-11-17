# Wen-Chieh 的低光分支：怎麼向組員解釋

## 你完成的是什麼

對應 revised proposal 的 Gamma correction 與 CLAHE，完成固定參數掃描、
亮度自適應 Gamma、噪聲感知 CLAHE、共同門控、開發選型、凍結和合成留出評估。
實驗沒有更動 OCR 模型，也沒有使用留出 transcript 決定影像怎麼處理。
這輪是 progress update 的合成證據，真實手機照片與全組管線整合仍待完成。

## Gamma

對共用灰度 g/255 做冪次轉換：output=255×(g/255)^gamma。
小於 1 會增亮。固定網格是 .25/.4/.55/.7/.85。
它不會創造新的文字訊號；嚴重低光造成的噪聲與量化損失仍然存在。

自適應版本先排除文字及邊緣，再估背景亮度 m_B。正常開發照片的背景
中位數提供目標 b*，使用 gamma=log(b*)/log(m_B/255)，加 epsilon 避免
log(0)，最後限制在 [.25,1]。每張決定都記錄在 `method_info`。

如果公式算出低於 .25，實際都套 .25，這時自適應和固定強度可能等效。
必須報告 bound-hit，不能只因函式叫 adaptive 就宣稱成功改善。

## CLAHE

在局部 tile 裡做 histogram equalization，限制每個 histogram bin 的累積量，
再內插相鄰映射。tile grid 固定 8×8，固定 clip limit 比較 1/2/4。
clip limit 太大可能放大背景噪聲；數字大小也依 OpenCV 的定義與版本。

噪聲感知版本直接重用 B1 的背景噪聲估計 `estimate_noise`：
clip=clip(clip_max/(1+(sigma_hat/knee)^2),1,clip_max)。
clip_max 和 knee 只用開發集 OCR CER 選，噪聲越高強度越低。
沒有用影像 MAE、PSNR 或視覺漂亮程度代替 OCR 選參。

## 門控與強度要分開比較

正常開發頁提供背景亮度和文字／背景差的正常下限；低於正常最小值的
90% 才啟用。這個 90% 是事前規則，沒有用留出結果重選。

- Untreated：共用灰度直接 OCR。
- Fixed：選定算子一定執行，固定強度。
- Gated：同樣固定強度，但可跳過正常影像。
- Adaptive：相同 gate，再按輸入調強度。

共同系統至少需要四個背景 tile，各至少 25% 背景像素；不足或缺少文字
支援就退回 Untreated 並記錄原因。正常跳過與無法估計的 fallback 分開統計。
獨立 Gamma／CLAHE 基線和共同系統都有留存，避免比較到不同算子卻說
是自適應強度的效果。

## 為什麼使用兩套 Sauvola 名稱

你的分支沒有實作組員的外部 Sauvola。Native Sauvola 控制是把同一灰度
直接送進 Tesseract，將 thresholding_method 改成 2。它用來看問題是否
主要出在 OCR 內部的二值化。主實驗仍固定 Otsu，沒有幫某個方法特別換 OCR。

## 可以講與不能推論的內容

可以講實作、參數、合成條件、獨立頁級拆分、所有正負結果與 CPU 成本。
如果某方法變差，就展示該圖的原始 OCR 和編輯數。CLAHE 放大噪聲是合理
解釋，但光看 CER 不能證明唯一失敗機制；還可能涉及二值化和行切分。

不能把 60 張合成圖說成 60 次真實拍攝，不能把 36 張留出變體說成 36 個
獨立文件，也不能把這個小型實驗的信賴區間當成真實手機效能保證。
若分析留出結果後修改設計，下一輪需要新的獨立評估資料。
