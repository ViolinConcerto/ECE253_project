"""Presentation artifacts built only from recorded L1 experiment outputs."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
from .lowlight_experiment import read_csv


def build(root,config):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from pptx import Presentation
    from pptx.util import Inches
    root=Path(root);out=root/'presentation';out.mkdir(exist_ok=True)
    metrics=read_csv(root/'analysis/metrics.csv')
    summary={r['method']:r for r in metrics if r['split']=='holdout' and r['condition']=='all'}
    clean={r['method']:r for r in metrics if r['split']=='holdout' and r['condition']=='normal'}
    times={r['method']:float(r['median_min_cpu_ms']) for r in read_csv(root/'timing/timing_summary.csv')}
    audit=json.loads(Path(config).with_suffix('.audit.json').read_text())
    selection=audit['selection']
    cis=read_csv(root/'analysis/paired_bootstrap.csv')
    worst=read_csv(root/'analysis/adaptive_vs_fixed_per_image.csv')[0]
    clahe_case=json.loads((root/'analysis/failure_cases.json').read_text())['clahe_fixed_vs_untreated']
    decisions=read_csv(root/'analysis/decisions.csv')
    gd=next(r for r in decisions if r['split']=='holdout' and r['method']=='Gamma_adaptive')
    cer=lambda m:100*float(summary[m]['pooled_cer'])
    delta=cer('L1_Adaptive')-cer('L1_Fixed')
    outcome='Adaptive improves CER over tuned Fixed' if delta < -1e-8 else ('Adaptive and tuned Fixed tie' if abs(delta)<1e-8 else 'Adaptive does not beat tuned Fixed')
    claim=f'Matched Adaptive {cer("L1_Adaptive"):.2f}% vs Fixed {cer("L1_Fixed"):.2f}% CER'
    presentations=[]
    notes=[]
    # Matplotlib produces vector PDF pages and high-resolution PPTX slide images.
    def slide(title,subtitle,lines=None,plot=None,note=''):
        fig=plt.figure(figsize=(13.3333,7.5),facecolor='#f5f7fa')
        fig.text(.055,.91,title,fontsize=27,weight='bold',color='#17324d')
        fig.text(.055,.855,subtitle,fontsize=13,color='#526579')
        fig.text(.055,.035,'ECE 253 | Wen-Chieh Lo | Progress update | SYNTHETIC DATA ONLY',fontsize=10,color='#526579')
        fig.text(.94,.035,str(len(presentations)+1),fontsize=10,color='#526579')
        if lines:
            for i,line in enumerate(lines):
                fig.text(.065,.75-i*.095,line,fontsize=19,color='#17324d',va='top')
        if plot:
            ax=fig.add_axes([.055,.105,.89,.67]);ax.imshow(plt.imread(root/'analysis'/plot));ax.axis('off')
        p=out/f'slide_{len(presentations)+1:02d}.png';fig.savefig(p,dpi=150)
        presentations.append((fig,p));notes.append((title,note))
    slide('Low-light enhancement for document OCR','Implemented Gamma / CLAHE and evaluated fixed versus adaptive processing.',[
        'Question: does image-dependent enhancement improve OCR?',
        'Completed: implementation, parameter sweep, freeze, holdout tests.',
        'Deliverables: raw OCR, CER/WER, runtime, plots and failure cases.',
        'Scope: 10 synthetic pages; real phone validation remains next.',
        'Main finding: '+outcome+'.'],note='這次完成的是低光分支的合成實驗。研究問題是依影像調強度能否比調好的固定參數更好，並非只把照片變亮。所有數據都來自實際執行，還沒有真實手機驗證。')
    slide('Controlled experiment and fair comparison','All variants of the same source page stay in one split.',[
        '10 authored English pages, two font families, 24–32 px text.',
        '4 development pages / 6 held-out pages; 6 conditions per page.',
        'Normal, dim, very dim, two high-noise cases, dim + shadow.',
        'Linear gain + Poisson photon noise + Gaussian read noise.',
        'Tesseract 5.5.4, fixed English model, OEM1 / PSM6 / Otsu.',
        'Select on development pages → freeze → evaluate holdout.'],note='共 60 張圖，拆分單位是原始文字頁。開發集 24 張、留出集 36 張，不能把同頁不同條件當成獨立頁。低光使用增益加 Poisson–Gaussian 模型，仍缺少手機 ISP 和 JPEG 的影響。')
    slide('Methods and adaptive decisions','The fixed grids follow Revised Proposal §5.',[
        'Gamma grid: 0.25, 0.40, 0.55, 0.70, 0.85.',
        'CLAHE: clip limit 1 / 2 / 4, fixed 8 × 8 tile grid.',
        'Adaptive gamma: background brightness → gamma in [0.25, 1].',
        'Noise-aware CLAHE: higher estimated noise → lower clip limit.',
        'Matched Fixed / Gated / Adaptive share the same operator.',
        'Gated and Adaptive share identical brightness / contrast rules.'],note='Gamma 依排除文字後的背景亮度，朝正常開發頁的目標亮度調整。CLAHE 用背景噪聲估計降低 clip limit。Fixed 全執行，Gated 只改是否執行，Adaptive 再改強度，才能隔離不同貢獻。')
    slide('Development parameter sweep','Chosen before any held-out OCR: '+str(selection['gamma'])+'; '+str(selection['clahe']),
        plot='development_grids.png',note='這張圖只使用開發集。選型目標是按頁平均 CER 最低，並要求正常圖相對 Untreated 增幅不超過 0.5 個百分點。所有候選都保留，沒有利用留出結果重選參數。')
    slide('Held-out OCR results',claim+' — lower CER is better.',plot='holdout_cer.png',note=f'留出原圖 CER 為 {cer("untreated"):.2f}%。固定 Gamma {cer("Gamma_fixed"):.2f}%，固定 CLAHE {cer("CLAHE_fixed"):.2f}%。相同算子比較中，自適應 {cer("L1_Adaptive"):.2f}%，固定 {cer("L1_Fixed"):.2f}%。原生 Sauvola 的 CER 是 {cer("Native_Sauvola"):.2f}%，顯示只調整 OCR 內部二值化也很有競爭力。主實驗仍統一 Otsu，沒有針對某方法偷換 OCR。')
    slide('Which conditions are difficult?','Report single-artifact and mixed conditions separately.',plot='cer_by_condition.png',
        note='平均值可能掩蓋高噪聲與混合陰影的問題。這裡分開看每個條件。低光增強不會恢復已丟失的訊號，也沒有執行其他組員的陰影校正。噪聲感知 CLAHE 的 CER 略降，但 WER 比原圖高，因此不能宣稱所有指標都改善。')
    slide('Visible changes versus recognition','Identical crops and display range; visual brightness alone is not OCR evidence.',plot='image_comparison.png',
        note=f'前兩列為第一個留出頁的預定條件，最後一列是固定 CLAHE 相對原圖差值最大的案例：{clahe_case["image_id"]}，字符錯誤由 {clahe_case["untreated_edits"]} 到 {clahe_case["edits"]}。若差值非正就不能稱為退步。畫面固定亮度顯示範圍，沒有自動曝光美化。')
    slide('Why adaptation can lose its effect',f'Gamma reached the 0.25 lower bound on {gd["gamma_lower_hits"]}/{gd["n"]} held-out inputs.',plot='adaptive_parameters.png',
        note='Gamma 的公式目標來自正常開發頁，但低光算出的值常小於 0.25，受到 proposal 的範圍限制後變成相同的固定值。因此有做自適應演算法不代表實際參數有明顯改變。右圖顯示噪聲增加時 CLAHE 強度下降，是否提升 OCR 仍要看結果。')
    slide('Preprocessing cost','Warm-up + three repetitions; gating and statistics included; IO / OCR excluded.',plot='runtime.png',
        note='每張圖預熱一次、重複三次取最小，再跨圖取中位數。這是同機前處理 CPU 比較，不是端到端速度，也不能直接和其他組員的 Mac 或 WSL 時間比較。主機省電狀態未獨立確認。')
    ci=next(r for r in cis if r['left']=='L1_Adaptive' and r['right']=='L1_Fixed')
    ci_text=f'Paired ΔCER: {100*float(ci["delta_cer"]):+.2f} pp; 95% CI [{100*float(ci["ci_low"]):+.2f}, {100*float(ci["ci_high"]):+.2f}]'
    normal_delta=100*(float(clean['L1_Adaptive']['pooled_cer'])-float(clean['untreated']['pooled_cer']))
    slide('Findings and next steps','Evidence now, limitations and next steps.',[
        f'Gamma: {cer("untreated"):.2f}% → {cer("Gamma_fixed"):.2f}% CER; adaptive ties Fixed.',
        f'Native Sauvola control: {cer("Native_Sauvola"):.2f}% CER on the same gray inputs.',
        f'Normal-image pooled CER change (Adaptive): {normal_delta:+.2f} pp.',
        'Six synthetic holdout pages: exploratory uncertainty only.',
        'Next: real low-light captures, fresh evaluation pages, full pipeline.',
        'Keep negative results; do not retune on these held-out pages.'],
        note='信賴區間按原始頁分組重抽，不把 36 張當成 36 個獨立樣本。正常圖的 pooled 增幅僅是描述，開發選型採按頁限制。Matched Adaptive 與 Fixed 的 CER 差和其 bootstrap 區間皆為零，因為逐圖錯誤數相同。這輪結果是 progress update 的已完成部分；下一步是真實相機資料和全管線整合，不能宣稱完成最終專案。')
    with PdfPages(out/'L1_progress_update.pdf') as pdf:
        for fig,_ in presentations:pdf.savefig(fig)
    prs=Presentation();prs.slide_width=Inches(13.3333);prs.slide_height=Inches(7.5)
    for (fig,p),(title,note) in zip(presentations,notes):
        s=prs.slides.add_slide(prs.slide_layouts[6]);s.shapes.add_picture(str(p),0,0,width=prs.slide_width,height=prs.slide_height)
        s.notes_slide.notes_text_frame.text=title+'\n'+note
        plt.close(fig)
    prs.save(out/'L1_progress_update.pptx')
    text=['# L1 Progress Update — 中文講稿與使用說明','',
          '投影片為英文，這份講稿與 PowerPoint speaker notes 為中文。約 5–7 分鐘；短版可用第 1、2、5、7、8、10 頁。',
          '所有結果是合成資料；PDF/PPTX 與原始 PNG 均由實驗 CSV 生成。PPTX 投影片為完整圖像，講稿可編輯；圖表另附 SVG。','']
    for i,(title,note) in enumerate(notes,1):text += [f'## {i}. {title}','',note,'']
    (out/'SPEAKER_NOTES_zh-TW.md').write_text('\n'.join(text))
    print('Wrote',out/'L1_progress_update.pptx',out/'L1_progress_update.pdf')


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='results/L1_synthetic_2026-11-16');p.add_argument('--config',default='configs/l1_frozen.json');a=p.parse_args();build(a.root,a.config)

if __name__=='__main__':main()
