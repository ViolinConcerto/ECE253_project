"""Build the 8-minute, 10-slide ECE253 team update in the supplied UCSD template.

Native text, charts, tables and block diagrams remain editable. Images are
limited to UCSD branding and labelled document crops. No experiment is rerun.
"""
from __future__ import annotations
import csv
import hashlib
import io
import json
import sys
import zipfile
from lxml import etree
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.oxml.xmlchemy import OxmlElement
from pptx.oxml.ns import qn
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_TICK_MARK
from pptx.chart.data import CategoryChartData
from PIL import Image
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
OUT=ROOT/'presentations/ece253_update_2026-11-16'
ASSETS=OUT/'assets'
TEMPLATE=ROOT/'ECE253_Project_Update.pptx'
SHADOW=Path('/home/laurentlo/ECE253_project-shadow-review')
NAVY='182B49';BLUE='2F5597';GOLD='C69214';TEAL='007C91';INK='243746';MUTED='526579';PALE='EEF3F8';WHITE='FFFFFF';RED='A44736'


def read(path):
    with Path(path).open(newline='') as f:return list(csv.DictReader(f))


def cer(rows,label):
    rs=[r for r in rows if r['method_label']==label and r['status']=='ok']
    assert rs,label
    return sum(int(r['char_edits']) for r in rs)/sum(int(r['ref_chars']) for r in rs)


def rgb(c):return RGBColor.from_string(c)


def textbox(slide,text,x,y,w,h,size=17,color=INK,bold=False,align=PP_ALIGN.LEFT):
    shape=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h))
    tf=shape.text_frame;tf.clear();tf.word_wrap=True
    tf.margin_left=tf.margin_right=Inches(.015)
    tf.margin_top=tf.margin_bottom=Inches(.015)
    for i,line in enumerate(text.split('\n')):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph();p.alignment=align
        p.space_before=Pt(0);p.space_after=Pt(1);p.line_spacing=1.05
        r=p.add_run();r.text=line;r.font.name='Calibri';r.font.size=Pt(size);r.font.color.rgb=rgb(color);r.font.bold=bold
    return shape


def box(slide,x,y,w,h,fill=PALE,line=None,rounded=True):
    sh=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
    sh.fill.solid();sh.fill.fore_color.rgb=rgb(fill)
    if line:sh.line.color.rgb=rgb(line)
    else:sh.line.fill.background()
    if rounded:
        try:sh.adjustments[0]=.08
        except Exception:pass
    return sh


def fit_picture(slide,path,x,y,w,h):
    with Image.open(path) as im:iw,ih=im.size
    ratio=min(w/iw,h/ih);dw,dh=iw*ratio,ih*ratio
    return slide.shapes.add_picture(str(path),Inches(x+(w-dw)/2),Inches(y+(h-dh)/2),width=Inches(dw),height=Inches(dh))


def arrow(slide,x,y,w=.32):
    sh=slide.shapes.add_shape(MSO_SHAPE.CHEVRON,Inches(x),Inches(y),Inches(w),Inches(.25));sh.fill.solid();sh.fill.fore_color.rgb=rgb(GOLD);sh.line.fill.background()


def pipeline(slide,labels,x=.7,y=3.7,w=8.6,h=.62,size=13):
    gap=.26;bw=(w-gap*(len(labels)-1))/len(labels)
    for i,label in enumerate(labels):
        xx=x+i*(bw+gap);box(slide,xx,y,bw,h,PALE)
        textbox(slide,label,xx+.04,y+.09,bw-.08,h-.12,size,NAVY,True,PP_ALIGN.CENTER)
        if i<len(labels)-1:arrow(slide,xx+bw+.025,y+h/2-.125,.21)


def takeaway(slide,text,color=TEAL):
    box(slide,.69,4.50,8.62,.50,fill=PALE,rounded=False)
    sh=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(.69),Inches(4.5),Inches(.045),Inches(.5));sh.fill.solid();sh.fill.fore_color.rgb=rgb(color);sh.line.fill.background()
    textbox(slide,text,.83,4.57,8.30,.35,14,color,True)


def potential_issue(slide,text):
    border=box(slide,.69,4.50,8.62,.50,fill=PALE,line=TEAL,rounded=False)
    border.fill.background()
    border.line.width=Pt(1.25)
    textbox(slide,text,.83,4.57,8.30,.35,14,TEAL,True)


def conclusion(slide,text):
    color='C00000'
    border=box(slide,.69,4.50,8.62,.50,fill=PALE,line=color,rounded=False)
    border.fill.background()
    border.line.width=Pt(1.25)
    textbox(slide,text,.83,4.57,8.30,.35,14,color,True)


def set_numbered_list(shape,items):
    tf=shape.text_frame
    tf.clear()
    tf.word_wrap=True
    tf.margin_left=tf.margin_right=Inches(.015)
    tf.margin_top=tf.margin_bottom=Inches(.015)
    for i,item in enumerate(items):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        p.level=0
        p.space_before=Pt(0)
        p.space_after=Pt(6)
        p.line_spacing=1.05
        p.font.name='Calibri'
        p.font.size=Pt(14)
        p.font.color.rgb=rgb(INK)
        props=p._p.get_or_add_pPr()
        props.set('marL',str(Inches(.22)))
        props.set('indent',str(-Inches(.20)))
        for tag in ['a:buNone','a:buChar','a:buAutoNum','a:buFont']:
            for el in list(props.findall(qn(tag))):props.remove(el)
        bullet_font=OxmlElement('a:buFont');bullet_font.set('typeface','Calibri')
        props.insert_element_before(bullet_font,'a:buNone','a:buAutoNum','a:buChar','a:buBlip','a:tabLst','a:defRPr','a:extLst')
        auto=OxmlElement('a:buAutoNum');auto.set('type','arabicPeriod')
        if i==0:auto.set('startAt','1')
        props.insert_element_before(auto,'a:tabLst','a:defRPr','a:extLst')
        run=p.add_run();run.text=item;run.font.name='Calibri';run.font.size=Pt(14);run.font.color.rgb=rgb(INK)


def chart(slide,labels,values,colors,x=.68,y=1.45,w=5.85,h=2.85,max_value=None):
    data=CategoryChartData();data.categories=labels;data.add_series('Pooled CER',values)
    ch=slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED,Inches(x),Inches(y),Inches(w),Inches(h),data).chart
    ch.has_legend=False;ch.has_title=False
    ch.chart_style=10
    plot=ch.plots[0];plot.gap_width=55;plot.has_data_labels=True
    plot.data_labels.position=XL_LABEL_POSITION.OUTSIDE_END;plot.data_labels.number_format='0.00%';plot.data_labels.font.name='Calibri';plot.data_labels.font.size=Pt(12)
    for p,c in zip(ch.series[0].points,colors):p.format.fill.solid();p.format.fill.fore_color.rgb=rgb(c);p.format.line.fill.background()
    ch.category_axis.reverse_order=True;ch.category_axis.tick_labels.font.size=Pt(12);ch.category_axis.tick_labels.font.name='Calibri'
    ch.category_axis.major_tick_mark=XL_TICK_MARK.NONE;ch.category_axis.minor_tick_mark=XL_TICK_MARK.NONE
    ch.value_axis.minimum_scale=0;ch.value_axis.maximum_scale=max_value or max(values)*1.25
    ch.value_axis.tick_labels.number_format='0%';ch.value_axis.tick_labels.font.size=Pt(11)
    ch.value_axis.has_major_gridlines=True
    ch.value_axis.major_gridlines.format.line.color.rgb=rgb('DCE4EB')
    return ch


def label_card(slide,heading,body,x=6.8,y=1.45,w=2.5,h=2.85):
    box(slide,x,y,w,h)
    textbox(slide,heading,x+.16,y+.16,w-.32,.50,17,NAVY,True)
    text= textbox(slide,'',x+.16,y+.76,w-.32,h-.86,14,INK)
    set_numbered_list(text,body)


def native_table(slide,headers,rows,x,y,w,h,widths=None,size=13):
    table=slide.shapes.add_table(len(rows)+1,len(headers),Inches(x),Inches(y),Inches(w),Inches(h)).table
    if widths:
        for col,width in zip(table.columns,widths):col.width=Inches(width)
    for ri,row in enumerate([headers]+rows):
        for ci,value in enumerate(row):
            cell=table.cell(ri,ci);cell.text=str(value);cell.margin_left=Inches(.09);cell.margin_right=Inches(.07);cell.margin_top=Inches(.035);cell.margin_bottom=Inches(.03)
            cell.fill.solid();cell.fill.fore_color.rgb=rgb(NAVY if ri==0 else ('F0F4F8' if ri%2 else WHITE))
            for p in cell.text_frame.paragraphs:
                p.space_after=Pt(0)
                for r in p.runs:r.font.name='Calibri';r.font.size=Pt(size);r.font.bold=ri==0;r.font.color.rgb=rgb(WHITE if ri==0 else INK)
    return table


def build():
    OUT.mkdir(parents=True,exist_ok=True);ASSETS.mkdir(exist_ok=True)
    original_hash=hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()
    l1root=ROOT/'results/L1_synthetic_2026-11-16';s1root=SHADOW/'results/S1_synthetic_2026-11-15';b1root=ROOT/'results/B1_noise_k_v2_synth_2026-11-15'
    sourcepaths={'L1':l1root/'holdout/results.csv','L1_native':l1root/'native_holdout/results.csv','S1':s1root/'holdout/results.csv','B1':b1root/'eval2_set/results.csv'}
    l1=read(sourcepaths['L1']);l1native=read(sourcepaths['L1_native']);s1=read(sourcepaths['S1']);b1=read(sourcepaths['B1'])
    prs=Presentation(TEMPLATE)
    # Remove the original talk entirely; retain the supplied master, layouts,
    # logo artwork and palette. Avoid old TVM content / links in unused slides.
    for sid in list(prs.slides._sldIdLst):
        prs.part.drop_rel(sid.rId);prs.slides._sldIdLst.remove(sid)
    for surface in [prs.slide_master]+list(prs.slide_layouts):
        for sh in list(surface.shapes):
            if sh.is_placeholder and sh.placeholder_format.idx>=10:
                el=sh._element;el.getparent().remove(el)
            elif not sh.is_placeholder and sh.has_text_frame:
                sh.text='' # clear instructor, stale course and old footer text
    prs.core_properties.title='ECE 253 Project Update — Adaptive Document Preprocessing for OCR'
    prs.core_properties.subject='Handout 4 — 8-minute project update, November 2026'
    prs.core_properties.author='Wen-Chieh Lo; Jing-Hua Chang; Chaojie Ren'
    prs.core_properties.keywords='ECE253, UCSD, OCR, low light, shadows, blur, synthetic preliminary results'
    prs.core_properties.comments='UCSD layout reused from ECE253_Project_Update.pptx.'
    agenda=[];evidence=[]
    def slide(title,category,presenter,seconds,source='',english='',chinese='',title_slide=False):
        layout=prs.slide_layouts[0 if title_slide else 1]
        s=prs.slides.add_slide(layout)
        for sh in list(s.shapes):
            if sh.is_placeholder:sh._element.getparent().remove(sh._element)
        if not title_slide:
            textbox(s,title,.69,.28,7.95,.66,26,NAVY,True)
        # Native replacement footer: old ECE226/268 images and text are not used.
        box(s,0,5.28,10,.345,BLUE,rounded=False)
        textbox(s,'ECE 253  |  Digital Image Processing  |  Fall 2026',.19,5.35,7.7,.21,9,WHITE)
        textbox(s,str(len(prs.slides)),9.25,5.35,.48,.21,9,WHITE,align=PP_ALIGN.RIGHT)
        if source:textbox(s,source,.70,5.06,8.55,.16,7.5,MUTED)
        s.notes_slide.notes_text_frame.text=f'SLIDE {len(prs.slides)} | {category}\nPRESENTER: {presenter}\nTARGET: {seconds} seconds\n\nENGLISH TALK TRACK\n{english}\n\n中文提示\n{chinese}\n\nEVIDENCE\n{source}'
        agenda.append(dict(slide=len(prs.slides),category=category,title=title,presenter=presenter,seconds=seconds,english=english,chinese=chinese))
        return s

    s=slide('Adaptive Document Image Preprocessing','Title','Wen-Chieh Lo',20,title_slide=True,
        english='Hello, we are Team Adaptive OCR: Wen-Chieh Lo, Jing-Hua Chang, and Chaojie Ren. Our project studies document preprocessing under low light, local shadows, and blur. Today we will show our methods, synthetic preliminary results, and the remaining steps toward real-camera validation.',
        chinese='三人介紹與題目。這是全組 ECE253 的 project update；目前結果都是合成資料。標題使用描述性隊名 Adaptive OCR，可直接編輯。')
    textbox(s,'Adaptive Document\nImage Preprocessing',.65,1.25,8.25,1.05,30,NAVY,True,PP_ALIGN.CENTER)
    textbox(s,'Robust OCR under Low Light, Local Shadows, and Blur',.65,2.46,8.25,.40,19,INK,align=PP_ALIGN.CENTER)
    textbox(s,'Team Adaptive OCR\nWen-Chieh Lo  •  Jing-Hua Chang  •  Chaojie Ren',.70,3.10,8.30,.65,17,INK,align=PP_ALIGN.CENTER)
    textbox(s,'ECE 253 Project Update  |  November 2026',2.8,4.15,6.2,.40,15,MUTED,align=PP_ALIGN.CENTER)
    textbox(s,'Preliminary experiments: synthetic data only',2.8,4.67,6.2,.30,12,TEAL,True,PP_ALIGN.CENTER)

    s=slide('Objective and evaluation','Objective','Wen-Chieh Lo',45,'Basis: revised proposal §§1, 5; shared Tesseract configuration and CER/WER implementation.',
        english='Our objective is to improve recognition of printed English documents without retraining or changing the OCR model. Each member studies two classical methods for one artifact. We divide the evaluation into four groups: one, Untreated; two, Fixed; three, Gated; and four, Adaptive. The primary metric is pooled character error rate: total character edits divided by total reference characters. We also report word error rate, clean-image regressions, and CPU cost. Parameters are selected on development pages and frozen before evaluation. Our clean-image criterion allows at most a half-percentage-point CER increase on normal development images.',
        chinese='說明系統目標與 CER/WER。Fixed、Gated、Adaptive 用同算子和規則隔離效果；0.5 個百分點是開發選型約束。全組組合系統目前尚未完成。')
    textbox(s,'Improve OCR accuracy without retraining the recognizer.',.72,1.29,8.55,.46,21,NAVY,True)
    pipeline(s,['RGB crop','Image-aware\npreprocessing','Fixed Tesseract','CER / WER'],y=2.0,h=.70,size=15)
    textbox(s,'Primary: pooled CER = total character edits / total reference characters',.78,2.94,8.35,.48,18,INK)
    textbox(s,'Also report WER, normal-image regression, paired differences and CPU time.',.78,3.56,8.35,.55,17,INK)
    textbox(s,'Four evaluation groups',.73,4.20,8.55,.30,15,NAVY,True)
    for group_index,group_label in enumerate(['Untreated','Fixed','Gated','Adaptive']):
        x=.69+group_index*2.20
        box(s,x,4.56,2.02,.48,PALE,line=TEAL,rounded=False)
        textbox(s,f'{group_index+1}. {group_label}',x+.04,4.65,1.94,.28,16,NAVY,True,PP_ALIGN.CENTER)

    s=slide('Artifact 1: Low light','Artifact: low light','Wen-Chieh Lo',40,'Methods: revised proposal §5.1–5.2; example crops: L1 synthetic source page l1_p05.',
        english='Low light reduces the signal level while photon and read noise obscure fine strokes. We compare gamma correction, a global intensity transform, with CLAHE, which enhances local contrast. The gamma grid ranges from point two five to point eight five. Our adaptive gamma targets normal-development background brightness and is bounded between point two five and one. Noise-aware CLAHE lowers its clip limit as estimated background noise increases. Both methods can amplify undesirable variation, and neither can recover information already lost during capture.',
        chinese='你的方法頁：global Gamma、local CLAHE；自適應依背景亮度／噪聲。下方圖片是已記錄的 L1 合成輸入，正常與極低光高噪聲。')
    textbox(s,'Low signal + noise → weak strokes and unstable binarization',.74,1.25,8.45,.43,19,NAVY,True)
    for x,name,cap in [(.75,'l1_actual_normal.png','Normal reference'),(5.13,'l1_actual_very_dim_high_noise.png','Very dim + noise')]:
        fit_picture(s,ASSETS/name,x,1.90,4.1,1.0);textbox(s,cap,x,2.96,4.1,.29,13,MUTED,align=PP_ALIGN.CENTER)
    box(s,.73,3.46,4.10,.76);textbox(s,'Gamma\nGlobal tone; adaptive gamma',.88,3.55,3.80,.58,16,NAVY)
    box(s,5.13,3.46,4.10,.76);textbox(s,'CLAHE\nLocal contrast; noise-aware clip limit',5.28,3.55,3.80,.58,16,NAVY)
    potential_issue(s,'Potential issue: brightening can reveal noise without improving recognition.')

    # Illustrative shadow field, explicitly independent of the S1 evaluation.
    from ocr253.synth import render_page,PAPER_RGB,INK_RGB
    _,cov,_=render_page('Uneven illumination changes the background while text remains on the page. Local correction should preserve the printed characters.',font_path='/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf',font_size=32,width=1300,margin=60)
    scene=np.stack([p+(i-p)*cov for p,i in zip(PAPER_RGB,INK_RGB)],axis=-1)
    xx=np.arange(scene.shape[1])/scene.shape[1];shade=1-.78/(1+np.exp((xx-.55)/.07))
    Image.fromarray(np.clip(scene*shade[None,:,None],0,255).astype(np.uint8)).crop((60,65,1200,min(195,scene.shape[0]))).save(ASSETS/'shadow_illustrative.png')
    s=slide('Artifact 2: Local shadows','Artifact: shadows','Jing-Hua Chang',40,'Methods: S1 shadow.py and docs/s1/REFERENCE.md on feature/shadow-removal. Illustration is not an evaluation sample.',
        english='A shadow changes illumination locally, so one global correction may leave one region too dark or another too bright. We compare a Python and OpenCV port of Bako shadow removal with Sauvola binarization. Bako estimates local and reference paper colors in RGB and normalizes the illumination field. Sauvola uses local means and standard deviations to separate text from background. We adapt Bako scale to resolution and Sauvola windows to text height. Colored paper, hard boundaries, and incorrect shadow gating remain important risks.',
        chinese='Jing-Hua 負責。Bako 是發布程式的移植，尚未與原 Windows binary 做數值 parity。不要稱原始二進位已驗證。Sauvola 是外部二值化方法，與 L1 的 Tesseract 原生控制不同。')
    textbox(s,'Spatially varying illumination → local text/background ambiguity',.74,1.25,8.50,.43,19,NAVY,True)
    fit_picture(s,ASSETS/'shadow_illustrative.png',.80,1.95,8.4,1.0)
    box(s,.73,3.38,4.10,.84);textbox(s,'Bako correction\nEstimate RGB background → normalize',.87,3.48,3.83,.60,16,NAVY)
    box(s,5.13,3.38,4.10,.84);textbox(s,'Sauvola binarization\nLocal threshold → binary text',5.27,3.48,3.83,.60,16,NAVY)
    potential_issue(s,'Potential issue: a gate that skips a shadowed page can erase the benefit of correction.')

    s=slide('Artifact 3: Defocus and motion blur','Artifact: blur','Chaojie Ren',40,'Methods: B1 edgepsf.py / methods.py; illustrations use disk r=3 or motion L=15 at 0°, not scored examples.',
        english='Blur spreads character strokes through a point-spread function, or PSF. We compare two independent methods on the same blurred inputs. Unsharp masking boosts high-frequency residuals without estimating a blur model, while Wiener deconvolution attempts a regularized inverse. The adaptive branch measures text-edge widths in four directions and chooses a disk or motion PSF from a lookup table. Estimated noise controls regularization. The main risks are noise amplification, ringing, and incorrect PSF length or direction. Long horizontal motion is especially difficult because the edge-width cue can saturate.',
        chinese='Chaojie 負責。先比較 unsharp 與 Wiener，再說文字邊緣 PSF 和噪聲 K。圖片為標示參數的示意，不是新評估結果。')
    textbox(s,'Blur mixes neighboring strokes and punctuation.',.74,1.26,8.35,.42,19,NAVY,True)
    for x,name,cap in [(.75,'sharp','Sharp'),(3.62,'defocus','Defocus'),(6.49,'motion','Motion')]:
        fit_picture(s,ASSETS/f'blur_illustrative_{name}.png',x,1.96,2.73,.72);textbox(s,cap,x,2.78,2.73,.28,13,MUTED,align=PP_ALIGN.CENTER)
    textbox(s,'Compare independently on the same blurred inputs',.73,3.10,8.50,.25,12,MUTED,align=PP_ALIGN.CENTER)
    for method_x,method_title,method_description in [(.73,'Unsharp masking','Boost edges; no PSF required'),(5.13,'Wiener deconvolution','Estimated PSF + noise-aware K')]:
        box(s,method_x,3.46,4.10,.84,PALE)
        method_text=textbox(s,method_title+'\n'+method_description,method_x+.14,3.56,3.82,.60,16,NAVY)
        method_text.text_frame.paragraphs[0].runs[0].font.bold=True
    potential_issue(s,'Potential issue: PSF errors cause ringing, and deblurring can amplify noise.')

    s=slide('Datasets and collection plan','Dataset','Jing-Hua Chang',55,'Current: L1 l1_v1; S1 s1_v1; B1 eval2_v1. Planned targets: revised proposal §4.',
        english='Our current evidence comes from three separate synthetic experiments, not one shared benchmark. Low light uses ten authored pages, with four development and six held-out pages across six conditions. Shadows use eight pages split into three development and five held-out pages, each with four conditions. The latest blur evaluation uses twenty-one variants of one fresh page, with separate calibration passages. These CER values should not be compared across artifacts. Next, we plan twenty-four real printed pages, ten conditions per page, split into eight development and sixteen held-out pages. We also plan a predefined SmartDoc-QA subset of up to ninety images.',
        chinese='強調目前三批不同資料，不能直接跨分支比較錯誤率大小。實拍 24 頁／240 張與 SmartDoc-QA 最多 90 張仍是計畫，沒有完成。B1 一張新評估頁不是 21 個獨立文件。')
    native_table(s,['Current synthetic data','Development','Evaluation'],[
        ['Low light: 10 pages / 60 images','4 pages / 24 images','6 held-out pages / 36 images'],
        ['Shadows: 8 pages / 32 images','3 pages / 12 images','5 held-out pages / 20 images'],
        ['Blur: latest evaluation set','Separate calibration passages','1 fresh page / 21 variants']],.73,1.38,8.52,1.70,[3.25,2.43,2.84],12.5)
    textbox(s,'Planned real data',.77,3.22,3.1,.35,18,NAVY,True)
    textbox(s,'24 pages × 10 conditions = 240 photographs\n8 development / 16 held-out pages; verified transcripts',.78,3.66,8.25,.65,16,INK)
    takeaway(s,'Planned: up to 90 SmartDoc-QA images; external testing is pending.')

    a=cer(l1,'Gamma_fixed');b=cer(l1,'Gamma_adaptive');native=cer(l1native,'Native_Sauvola')
    s=slide('Preliminary results: Low light','Results: low light','Wen-Chieh Lo',65,'Source: L1_synthetic_2026-11-16/holdout and native_holdout; 6 held-out pages / 36 images.',
        english=f'On six held-out synthetic pages, untreated CER is {100*cer(l1,"untreated"):.2f} percent. Fixed gamma reduces this to {100*a:.2f} percent. Adaptive gamma reaches the same result, so we do not yet show an additional benefit from adaptation. On thirty of thirty-six inputs, its formula reaches the proposal lower bound of point two five, making it behave like fixed gamma. Fixed CLAHE gives {100*cer(l1,"CLAHE_fixed"):.2f} percent CER, while noise-aware CLAHE gives {100*cer(l1,"CLAHE_noise_adaptive"):.2f} percent; its word error rate nevertheless increases versus untreated. A separate native Sauvola control reaches {100*native:.2f} percent on the same gray inputs. This is a strong reminder that the recognizer binarization strategy matters.',
        chinese='你的主要結果。Gamma有效但 adaptive 沒額外收益；30/36 觸及 .25 下限。噪聲感知 CLAHE 的 CER 小幅改善但 WER 反而高，不能說全面提升。原生 Sauvola 是單獨控制，主對照保持 Otsu。')
    chart(s,['Untreated','Fixed gamma','Adaptive gamma','Fixed CLAHE','Noise-aware CLAHE','Native Sauvola'],[cer(l1,'untreated'),a,b,cer(l1,'CLAHE_fixed'),cer(l1,'CLAHE_noise_adaptive'),native],[MUTED,BLUE,TEAL,BLUE,TEAL,GOLD],max_value=.32)
    label_card(s,'Why the tie?',['30/36 inputs hit γ = 0.25.','Normal-image CER is 0% for all methods.','Native Sauvola is a separate OCR control.'])
    conclusion(s,'Gamma improves CER; adaptation adds cost without an accuracy gain.')

    s=slide('Preliminary results: Local shadows','Results: shadows','Jing-Hua Chang',60,'Source: S1_synthetic_2026-11-15/holdout; 5 held-out synthetic pages / 20 images; Bako is a source port.',
        english=f'For shadows, untreated CER is {100*cer(s1,"untreated"):.2f} percent on five held-out synthetic pages. Both tuned fixed Bako and fixed Sauvola reach zero CER on this small set. Gated and adaptive Bako reach {100*cer(s1,"S6_gated_adaptive"):.2f} percent, which improves on untreated but loses to fixed correction. The gate skips six of ten strong-shadow or mixed-artifact images. For example, one page has a shadow score of point six one, below the point eight threshold, and is incorrectly left untreated. These results do not support adaptation outperforming tuned fixed processing. The zero-error controls are also optimistic because the synthetic paper and shadow model closely match the correction assumptions.',
        chinese='固定 Bako/Sauvola 零錯誤是小型合成集結果，不能推論真實文件都能完美恢復。Gated/Adaptive 的主要問題是 6/10 困難圖被 gate 跳過；不是 GMM 失敗。結果應保留作負結果。')
    chart(s,['Untreated','Fixed Bako port','Fixed Sauvola','Gated Bako','Adaptive Bako'],[cer(s1,'untreated'),cer(s1,'Fixed_Bako_tuned'),cer(s1,'S2_sauvola_fixed'),cer(s1,'S5_gated_fixed'),cer(s1,'S6_gated_adaptive')],[MUTED,BLUE,BLUE,GOLD,TEAL],max_value=.34)
    label_card(s,'Gate failure',['6/10 difficult inputs were skipped.','Example: vB = 0.61; threshold = 0.80.','Zero CER on this small synthetic set is optimistic.'])
    conclusion(s,'Fixed correction wins; shadow gating needs new development evidence.')

    s=slide('Preliminary results: Blur','Results: blur','Chaojie Ren',65,'Source: B1_noise_k_v2_synth_2026-11-15/eval2_set; 1 fresh page / 21 variants; estimated PSF methods only.',
        english=f'The latest blur experiment evaluates twenty-one variants of a fresh synthetic page. Using an estimated PSF, CER falls from {100*cer(b1,"untreated"):.2f} percent untreated to {100*cer(b1,"wiener_edge"):.2f} percent with fixed regularization. The first noise-adaptive rule reaches {100*cer(b1,"wiener_edge_auto_v1"):.2f} percent, while the newer per-family rule reaches {100*cer(b1,"wiener_edge_auto_v2"):.2f} percent. The newer rule was calibrated using true PSFs, and it is less tolerant of errors in the estimated PSF. Horizontal motion length is repeatedly estimated as nineteen pixels rather than the true fifteen. We will calibrate regularization with PSF estimation inside the loop and investigate a length cue that does not saturate. This single evaluation page cannot establish broad generalization.',
        chinese='只在相同 21 張圖比較估計 PSF；不把 known-PSF 的 18 張結果混入此主表。v2 9.44% 比 v1 6.97% 差。主要錯誤是水平運動 L15 被估成 L19；下一輪把估計誤差納入 K 校準。')
    chart(s,['Untreated','Estimated PSF, fixed K','Estimated PSF, auto v1','Estimated PSF, auto v2'],[cer(b1,'untreated'),cer(b1,'wiener_edge'),cer(b1,'wiener_edge_auto_v1'),cer(b1,'wiener_edge_auto_v2')],[MUTED,BLUE,TEAL,GOLD],max_value=.27)
    label_card(s,'PSF mismatch',['True horizontal motion: L = 15 px.','Estimated length: L = 19 px.','True-PSF calibration misses estimation errors.'])
    conclusion(s,'Noise-adaptive Wiener helps, but PSF estimation remains the bottleneck.')

    s=slide('Next steps toward the final project','Next steps','Chaojie Ren',50,'Plan: revised proposal §§4–6. Real-data collection, full-pipeline freeze and external evaluation remain pending.',
        english='The next priority is real-camera evidence with verified transcripts and page-level splits. Wen-Chieh will recalibrate low-light targets and noise-aware enhancement. Jing-Hua will improve shadow gating and validate the Bako port on more realistic documents. Chaojie will improve motion-length estimation and calibrate Wiener parameters with the estimated PSF in the loop. We will then integrate shadow correction, deblurring, low-light enhancement, and optional terminal Sauvola. After freezing the complete pipeline, we will evaluate real held-out pages, the predefined external subset, stage ablations, clean-image regressions, and CPU runtime. At this update, the branch experiments exist, but a final combined-system improvement has not yet been established.',
        chinese='結尾講清楚三人各自下一步與共同整合；Bako→灰度→去模糊→低光→可選Sauvola是待完成的計畫。依 handout，預計總長8分鐘，每位都要發言，實際排練需落在7:45–8:15。')
    native_table(s,['Owner','Next experiment'],[
        ['Wen-Chieh Lo','Real low-light calibration; inspect gamma bound hits'],
        ['Jing-Hua Chang','Shadow-gate coverage; Bako port validation'],
        ['Chaojie Ren','Motion-length cue; calibrate K with estimated PSF']],.73,1.35,8.52,1.57,[2.2,6.32],14)
    pipeline(s,['RGB Bako','Gray + deblur','Low-light','Optional\nSauvola'],y=3.32,h=.68,size=14)
    takeaway(s,'Collect → calibrate → freeze → held-out / external tests → ablations.')

    assert len(prs.slides)==10 and sum(a['seconds'] for a in agenda)==480
    target=ROOT/'ECE253_Project_Update_UCSD.pptx';prs.save(target)
    # python-pptx preserves old extended document properties. Remove the old
    # talk's title index and update counts, as well as replacing visible slides.
    with zipfile.ZipFile(target) as z:
        package={n:z.read(n) for n in z.namelist()}
    # Disable template-inherited drop shadows as well as direct shape effects.
    shadow_tags={etree.QName('http://schemas.openxmlformats.org/drawingml/2006/main',name).text
                 for name in ['outerShdw','innerShdw','prstShdw']}
    for name,blob in list(package.items()):
        if name.startswith('ppt/') and name.endswith('.xml'):
            tree=etree.fromstring(blob)
            effects=[el for el in tree.iter() if el.tag in shadow_tags]
            for el in effects:el.getparent().remove(el)
            if effects:package[name]=etree.tostring(tree,xml_declaration=True,encoding='UTF-8',standalone=True)
    app=etree.fromstring(package['docProps/app.xml'])
    ns='http://schemas.openxmlformats.org/officeDocument/2006/extended-properties'
    for name in ['TitlesOfParts','HeadingPairs']:
        for el in app.findall('{'+ns+'}'+name):app.remove(el)
    for name,value in [('Slides','10'),('Notes','10'),('HiddenSlides','0'),('TotalTime','8'),('Company','University of California San Diego')]:
        el=app.find('{'+ns+'}'+name)
        if el is None:el=etree.SubElement(app,'{'+ns+'}'+name)
        el.text=value
    package['docProps/app.xml']=etree.tostring(app,xml_declaration=True,encoding='UTF-8',standalone=True)
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        for name,blob in package.items():z.writestr(name,blob)
    # No old talk remains in slide text, notes, masters or layouts.
    surfaces=list(prs.slides)+list(prs.slide_layouts)+[prs.slide_master]
    texts='\n'.join(sh.text for sf in surfaces for sh in sf.shapes if sh.has_text_frame)
    for forbidden in ['TVM','ECE 226','ECE 268','Koushanfar','Bing-You']:
        assert forbidden not in texts,forbidden
    assert hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()==original_hash
    sources={key:dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest()) for key,path in sourcepaths.items()}
    summary={'L1':{m:cer(l1,m) for m in ['untreated','Gamma_fixed','Gamma_adaptive','CLAHE_fixed','CLAHE_noise_adaptive']},
             'L1_native':cer(l1native,'Native_Sauvola'),
             'S1':{m:cer(s1,m) for m in ['untreated','Fixed_Bako_tuned','S2_sauvola_fixed','S5_gated_fixed','S6_gated_adaptive']},
             'B1':{m:cer(b1,m) for m in ['untreated','wiener_edge','wiener_edge_auto_v1','wiener_edge_auto_v2']}}
    (OUT/'evidence.json').write_text(json.dumps(dict(template_filename=TEMPLATE.name,template_sha256=original_hash,pptx=str(target),sources=sources,
        results=summary,slides=[{k:v for k,v in a.items() if k not in ['english','chinese']} for a in agenda],
        total_seconds=480,scope='Three distinct synthetic experiments; no pooled cross-artifact comparison; no real-camera validation'),indent=2))
    notes=['ECE 253 PROJECT UPDATE — UCSD TEMPLATE','',
           '10 slides / planned 8:00 total. Rehearse to stay within 7:45–8:15.',
           'English script is the spoken track; Chinese text is a preparation aid.',
           'Presenter assignments are proposed and editable. Team name: Adaptive OCR.',
           'All quantitative results are synthetic; real collection and combined-system results remain pending.','']
    word_count=0
    for a in agenda:
        words=len(a['english'].split());word_count+=words
        notes += [f"SLIDE {a['slide']}: {a['title']}",f"Presenter: {a['presenter']} | Target: {a['seconds']} s | English words: {words}",
                  '',a['english'],'','中文提示：'+a['chinese'],'','-'*72,'']
    notes += [f'TOTAL ENGLISH WORDS: {word_count}',f'Planned speaking rate: {word_count/8:.1f} words/minute, including pauses and transitions.','',
              'HANDOUT CHECK: Title 1; Objective/metrics 1; Artifacts 3; Dataset 1; Preliminary results 3; Next steps 1.',
              'All three members have assigned speaking roles. Data boundaries, limitations, images, and block diagrams are included.',
              'Class logistics from Handout 4: update sessions Nov 18–20, 7–10pm; attend entire assigned session; upload deadline midnight Nov 20, 2026.']
    (OUT/'Speaker_Notes_EN_zh-TW.txt').write_text('\n'.join(notes)+'\n')
    print('Saved',target,'slides',len(prs.slides),'seconds',sum(a['seconds'] for a in agenda),'English words',word_count)

if __name__=='__main__':build()
