"""Write a human-readable L1 report from verified artifacts, never typed scores."""
import csv
import json
from pathlib import Path

ROOT=Path('results/L1_synthetic_2026-11-16')
def read(p):
    with Path(p).open(newline='') as f:return list(csv.DictReader(f))
metrics=read(ROOT/'analysis/metrics.csv')
held={r['method']:r for r in metrics if r['split']=='holdout' and r['condition']=='all'}
dev={r['method']:r for r in metrics if r['split']=='dev' and r['condition']=='all'}
clean={r['method']:r for r in metrics if r['split']=='holdout' and r['condition']=='normal'}
timing={r['method']:r for r in read(ROOT/'timing/timing_summary.csv')}
decisions=read(ROOT/'analysis/decisions.csv')
ci=read(ROOT/'analysis/paired_bootstrap.csv')
freeze=json.loads(Path('configs/l1_frozen.audit.json').read_text())
verification=json.loads((ROOT/'analysis/verification.json').read_text())
model=json.loads((ROOT/'holdout/run_info.json').read_text())
count=sum(len(read(ROOT/run/'results.csv')) for run in ['dev_grid','dev_final','holdout','native_dev','native_holdout'])
pct=lambda row,k='pooled_cer':100*float(row[k])
lines=['# L1 低光合成實驗 — Wen-Chieh Lo','',
'日期：2026-11-16（Pacific）。分支：`feature/low-light`。依據 Revised Project Proposal §4–6。','',
'本輪完成低光分支的合成實驗與 progress update 素材。真實手機拍攝、SmartDoc-QA、全組 Bako／deblur／L1 組合仍未完成。','',
'## 可追溯的實驗設計','',
'- 10 個自行撰寫的英文文字頁、兩種字型、24–32 px；4 頁開發／6 頁留出。',
'- 每頁正常、低光、極低光、低光高噪聲、極低光高噪聲、低光加陰影，共 60 張。',
'- gain + Poisson 光子噪聲 + Gaussian 讀出噪聲；平整紙張，無手機 ISP／JPEG。',
'- Gamma 五個固定值、CLAHE 三個 clip limit、兩種自適應、同算子的 Fixed／Gated／Adaptive。',
'- 只在開發集挑參，以按頁平均 CER 最低及正常圖增幅 ≤0.5 pp 為準；凍結後才開始留出 OCR。',
'- 主實驗使用共用 Tesseract 5.5.4／OEM1／PSM6／DPI300／Otsu。另跑相同灰度的原生 Sauvola。',
f'- 共 {count} 次記錄的 OCR（包含基線、網格、最終重跑及診斷控制，不代表 {count} 張獨立影像）。',
f'- 英語模型 SHA256：`{model["tesseract"]["model"]["sha256"]}`。',
f'- 凍結 UTC 時間：`{freeze["frozen_at_utc"]}`。',
f'- 選定參數：`{json.dumps(freeze["selection"],ensure_ascii=False)}`。','',
'完整事前規則見 [PROTOCOL](../../docs/l1/PROTOCOL.md)；重現見 [REPRODUCE](../../docs/l1/REPRODUCE.md)。','',
'## 主結果','',
'| 方法 | Dev CER % | Holdout CER % | Holdout WER % | 按頁 CER % | 變差／36 | 前處理 CPU ms |',
'|---|---:|---:|---:|---:|---:|---:|']
for label,row in held.items():
    cpu=f'{float(timing[label]["median_min_cpu_ms"]):.1f}' if label in timing else '—（在 OCR 內）'
    lines.append(f'| {label} | {pct(dev[label]):.4f} | {pct(row):.4f} | {pct(row,"pooled_wer"):.4f} | {pct(row,"page_cer"):.4f} | {row["worse"]} | {cpu} |')
lines += ['', 'CPU 包含背景統計與 gating，排除讀圖、PNG、OCR；每圖預熱一次＋三次取最小，再跨圖取中位數。相同環境內探索比較，主機電源狀態未獨立確認。','',
'## 分條件結果','',
'| 條件 | 原圖 CER % | 固定 Gamma | 固定 CLAHE | 自適應 Gamma | 噪聲感知 CLAHE | Matched Adaptive |','|---|---:|---:|---:|---:|---:|---:|']
for condition in ['normal','dim','very_dim','dim_high_noise','very_dim_high_noise','dim_shadow']:
    d={r['method']:r for r in metrics if r['split']=='holdout' and r['condition']==condition}
    vals=[f'{pct(d[m]):.3f}' for m in ['untreated','Gamma_fixed','CLAHE_fixed','Gamma_adaptive','CLAHE_noise_adaptive','L1_Adaptive']]
    lines.append('| '+condition+' | '+' | '.join(vals)+' |')
lines += ['', '## 固定與自適應的公平對照','',
'| 左方法 − 右方法 | ΔCER pp | 頁級 bootstrap 95% CI pp |','|---|---:|---:|']
for r in ci:
    lines.append(f'| {r["left"]} − {r["right"]} | {100*float(r["delta_cer"]):+.4f} | [{100*float(r["ci_low"]):+.4f}, {100*float(r["ci_high"]):+.4f}] |')
lines += ['', '每次重抽整個原始頁，六種條件一起抽；10,000 次，seed 2531606。僅六個獨立合成留出頁，CI 只供探索。','',
'## 決策、正常圖及失敗案例','',
'| 方法 | 執行／36 | fallback | Gamma 下限命中 | Gamma 上限命中 | 正常圖 pooled CER Δ pp |','|---|---:|---:|---:|---:|---:|']
for r in decisions:
    if r['split']!='holdout':continue
    label=r['method'];cd=pct(clean[label])-pct(clean['untreated'])
    lines.append(f'| {label} | {r["applied"]} | {r["fallback"]} | {r["gamma_lower_hits"]} | {r["gamma_upper_hits"]} | {cd:+.4f} |')
case=json.loads((ROOT/'analysis/failure_cases.json').read_text())
x=case['clahe_fixed_vs_untreated'];y=case['adaptive_vs_fixed']
delta=pct(held['L1_Adaptive'])-pct(held['L1_Fixed'])
conclusion=('自適應優於調好的 Fixed' if delta < -1e-8 else ('自適應與調好的 Fixed 相同，未見額外精度收益' if abs(delta)<1e-8 else '自適應不如調好的 Fixed'))
lines += ['',f'- 實測結論：{conclusion}。Matched ΔCER={delta:+.4f} pp。',
f'- 固定 CLAHE 相對原圖差值最大的圖：`{x["image_id"]}`，字符錯誤 {x["untreated_edits"]} → {x["edits"]}，ΔCER {100*float(x["delta_cer"]):+.3f} pp。差值非正時不稱為退步。',
f'- Matched Adaptive 相對 Fixed 差值最大的圖：`{y["image_id"]}`，字符錯誤 {y["fixed_edits"]} → {y["adaptive_edits"]}。相同即平手。',
'- Gamma 公式若低於 0.25，就失去進一步調強度的空間；這是本次 bound-hit 的直接觀測。',
'- CLAHE 增強可能改變噪聲、二值化和文字切分。CER 與圖片支持變差現象，尚未證明唯一因果機制。',
'- 本輪沒有依留出結果改方法、門檻或參數；下一版需新的獨立評估頁。','',
'## 驗證','',
f'- 獨立重算 {verification["raw_text_scores_verified"]} 份最終原始 OCR 的字符／詞編輯數，與結果表一致。',
'- 全部開發候選及最終方法 status=ok；輸入 hashes、版本和模型保存在各 run_info.json。',
'- 完整測試見 tests.log；資料檔案雜湊通過 --verify；計時三次準備後像素雜湊相同。',
'- 原有 smoke test 改成私有暫存合成 fixture，以便 clone 缺 PNG 時仍可跑，不改其他組員的 pilot 資料。','',
'## Progress update 使用方式','',
'直接開 [PowerPoint](presentation/L1_progress_update.pptx) 或 [PDF](presentation/L1_progress_update.pdf)。',
'中文講稿在 [SPEAKER_NOTES_zh-TW.md](presentation/SPEAKER_NOTES_zh-TW.md)，也已放入 PowerPoint notes。',
'投影片標示合成限制；實驗原始表與 SVG／PNG 在 analysis/。','',
'下一步：真實低光照片與 transcript、獨立頁級拆分、重新校準目標及噪聲映射，再接全組管線與外部資料。']
(ROOT/'NOTES.md').write_text('\n'.join(lines)+'\n')
print('Wrote',ROOT/'NOTES.md')
