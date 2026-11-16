# Bako 來源、移植範圍與可比性

原論文：Bako et al., *Removing Shadows from Images of Documents*, ACCV 2016 (LNCS 2017), DOI 10.1007/978-3-319-54187-7_12。

- [作者論文](https://web.ece.ucsb.edu/~psen/Papers/ACCV16_RemovingShadows.pdf)
- [作者專案頁](https://civc.ucsb.edu/graphics/Papers/ACCV2016_DocShadow/)：本次直接存取回傳 502，搜尋索引仍列有 Source Code。
- [原始程式的公開鏡像](https://github.com/tigerdeeda/Removing-Shadows-from-Images-of-Documents-by-Steve-Bako)，commit `662a5fd7c0d72f8e5fd17beff32df3f0e42572b8`。README 聲明 Steve Bako 初版，鏡像帳號並非已驗證的作者帳號。
- 下載的原始 `ShadowRemover.cpp/.h`、完整 README 授權與 SHA256 放在 `third_party/bako/`。授權允許非商業用途的再散布與修改，須保留聲明。本次課程用途依此保留全文。

原始套件是 Windows 10 / Visual Studio 2013 / OpenCV 3.0；本機是 Linux，無對應 Windows 環境，原碼含 `sprintf_s`、`fopen_s`、舊常數和 OpenMP。未宣稱原 Windows executable 已在本機驗證。選擇 Python/OpenCV 語意移植，而非用形態學近似冒充 Bako。沒有需要假裝參考程式完全不存在。

`ocr253/shadow.py:bako_rgb` 對照原碼：

1. `GetBlock`：以 stride 網格點為中心取 RGB 方塊，邊界裁切。
2. `ClusterBlock`：完整方塊使用共用的無放回抽樣位置，邊界塊全取。OpenCV EM，三群、對角共變異、k-means 初始化、最多 100 次、epsilon 0.1。
3. `CalculatePaperStatistics`：選 RGB 總和最大的群中心為局部背景。
4. `FindReferenceIndex`：全圖抽樣 1000 點做相同 GMM；選最亮群，再在整張輸入尋找 RGB 歐氏距離最近的實際像素位置。
5. 低解析背景場做 3×3 median、3×3 Gaussian sigma=2.5，Lanczos4 放大。
6. `NormalizeShadowMap` **實際以放大後背景場在 reference_index 的 RGB 為全域參考**；不是直接使用原圖最近點的 RGB。這和論文簡述不同。本移植遵循原碼並記錄 reference_rgb。
7. alpha = local / reference；RGB / alpha，裁至 [0,255]；RGB 四捨五入為 uint8 後才呼叫共用 BT.601 灰階。

原始預設：block=21、stride=20（相鄰方塊重疊 1 pixel）、local samples=150、global=1000、clusters=3、downsampling=1。可調 block/stride 的實驗明確叫 `bako_port_*`，S1 標為 reference-settings **port**，不稱原二進位參考結果。

明確差異／保護：

- NumPy PCG64 seed=253 取代 C++ default_random_engine，OpenCV 每次 GMM 也固定可追溯的 seed；不同 OpenCV 版本、RNG、初始化細節使逐像素結果不保證等同原程式。
- 以單執行緒執行 EM，避免 OpenMP 排程影響；鎖定執行後還原 OpenCV thread 設定。
- 完全均勻塊直接使用其精確 RGB；避免退化 GMM。
- 太小的圖、GMM 失敗、非正參考色等退回 Untreated 並寫入 fallback。無效輸入的 NaN/維度則明確報錯。
- 原碼只限制 alpha<=0；移植使用正 epsilon 下限，也避免近零除法。輸出明確量化與裁切。
- 不處理使用者指定的圖表遮罩；本次資料只有文字，限制在此範圍。

尚缺：在 Windows 原環境或可攜 C++ build 上以相同抽樣與 RNG 做數值 parity。現有測試驗證數學性質、穩定性和流程，不可當成原二進位等價證明。原始與解析度校準之比較均使用同一個移植核心，因此可隔離尺度設定的影響。

另外，移植的局部抽樣與全域抽樣使用同一個 PCG64 串流；改變 block size 也可能改變後續全域抽樣序列。原 C++ 分別建立 default_random_engine。這是已揭露的抽樣差異；嚴格隔離 block 的未來消融應固定共用全域樣本。本次所有 block 候選 CER 都為零，不能由此辨認細微的參數優劣。
