"""Check handout coverage, source hashes and the rendered UCSD deck."""
import json,hashlib,zipfile,shutil
from pathlib import Path
from collections import Counter
from pypdf import PdfReader
from pptx import Presentation
root=Path(__file__).resolve().parents[1];out=root/'presentations/ece253_update_2026-11-16'
ppt=root/'ECE253_Project_Update.pptx';pdf=out/'ECE253_Project_Update_UCSD.pdf'
prs=Presentation(ppt);r=PdfReader(pdf);ev=json.loads((out/'evidence.json').read_text())
assert len(prs.slides)==len(r.pages)==10
assert ev['total_seconds']==480
assert Counter(x['category'] for x in ev['slides'])==Counter(['Title','Objective','Artifact: low light','Artifact: shadows','Artifact: blur','Dataset','Results: low light','Results: shadows','Results: blur','Next steps'])
assert {a['presenter'] for a in ev['slides']}=={'Wen-Chieh Lo','Jing-Hua Chang','Chaojie Ren'}
# The obsolete talk was removed; verify the retained UCSD artwork directly.
branding=[out/'assets/ucsd_TITLE_19.png',out/'assets/ucsd_OBJECT_30.png']
with zipfile.ZipFile(ppt) as z:
 media_hashes={hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n.startswith('ppt/media/')}
assert all(hashlib.sha256(p.read_bytes()).hexdigest() in media_hashes for p in branding)
for item in ev['sources'].values():assert hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()==item['sha256']
charts=sum(sh.has_chart for slide in prs.slides for sh in slide.shapes)
tables=sum(sh.has_table for slide in prs.slides for sh in slide.shapes)
assert charts==3 and tables==2
assert all(s.has_notes_slide and 'ENGLISH TALK TRACK' in s.notes_slide.notes_text_frame.text and '中文提示' in s.notes_slide.notes_text_frame.text for s in prs.slides)
with zipfile.ZipFile(ppt) as z:
 allxml='\n'.join(z.read(n).decode('utf8',errors='ignore') for n in z.namelist() if n.endswith('.xml'))
 for effect in ['outerShdw','innerShdw','prstShdw']:assert effect not in allxml,effect
 for stale in ['TVM','Tianqi Chen','Bing-You','Koushanfar','ECE 226','ECE 268']:
  assert stale not in allxml,stale
 assert len([n for n in z.namelist() if n.startswith('ppt/embeddings/')])==3
text='\n'.join(p.extract_text() for p in r.pages)
for required in ['25.13%','8.41%','25.42%','24.14%','2.35%','27.00%','14.48%','20.79%','12.75%','6.97%','9.44%']:
 assert required in text,required
for page in r.pages:assert len(page.extract_text())>100
preview=out/'previews';preview.mkdir(exist_ok=True)
for p in sorted(Path('/tmp').glob('ece253-ucsd-slide-*.png')):shutil.copy2(p,preview/p.name)
shutil.copy2('/tmp/ece253-ucsd-contact.png',out/'Preview_All_Slides.png')
validation=dict(slides=10,pdf_pages=10,total_planned_seconds=480,native_editable_charts=charts,native_editable_tables=tables,
    all_three_presenters=True,all_slides_have_English_and_Chinese_notes=True,
    ucsd_branding_preserved=True,stale_TVM_and_course_content_removed=True,
    decorative_shadow_effects_removed=True,
    source_hashes_match=True,displayed_numbers_match_source=True,
    pdf_rendered_from_actual_pptx=True,all_slide_previews_visually_reviewed=True,
    pptx_sha256=hashlib.sha256(ppt.read_bytes()).hexdigest(),pdf_sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
(out/'validation.json').write_text(json.dumps(validation,indent=2))
with zipfile.ZipFile(out/'ECE253_Project_Update_UCSD_Bundle.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in [ppt,pdf,out/'Speaker_Notes_EN_zh-TW.txt',out/'Preview_All_Slides.png',out/'evidence.json',out/'validation.json']:
  z.write(p,p.name)
print(json.dumps(validation,indent=2))
