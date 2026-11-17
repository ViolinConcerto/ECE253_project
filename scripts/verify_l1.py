"""Completion audit for the recorded L1 progress experiment."""
import datetime as dt
import hashlib
import json
import sys
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ocr253.lowlight_experiment import read_csv,sha
from ocr253.lowlight_synth import verify

root=Path('results/L1_synthetic_2026-11-16');data=Path('data/synthetic/l1_v1')
verify(data)
manifest={s:read_csv(data/f'{s}.csv') for s in ['dev','holdout']}
assert len(manifest['dev'])==24 and len(manifest['holdout'])==36
assert not ({r['page_id'] for r in manifest['dev']} & {r['page_id'] for r in manifest['holdout']})
for s,rows in manifest.items():
    for p in {r['page_id'] for r in rows}:
        assert len([r for r in rows if r['page_id']==p])==6
    assert all(r['split']==s for r in rows)
audit=json.loads(Path('configs/l1_frozen.audit.json').read_text())
assert audit['only_development_used']
assert set(audit['page_ids'])=={r['page_id'] for r in manifest['dev']}
assert audit['frozen_config_sha256']==sha('configs/l1_frozen.json')
for path,expected in audit['evidence_sha256'].items():assert sha(path)==expected,path
model_hashes=set();total=0
for run,n in [('dev_grid',456),('dev_final',192),('holdout',288),('native_dev',24),('native_holdout',36)]:
    rows=read_csv(root/run/'results.csv');assert len(rows)==n,(run,len(rows))
    assert all(r['status']=='ok' for r in rows),run
    info=json.loads((root/run/'run_info.json').read_text())
    assert info['tesseract']['version_line']=='tesseract 5.5.4'
    model_hashes.add(info['tesseract']['model']['sha256'])
    for item in info['inputs']:
        assert sha(item['image_path'])==item['image_sha256']
        assert sha(item['transcript_path'])==item['transcript_sha256']
    if run in ['holdout','native_holdout']:
        assert dt.datetime.fromisoformat(info['created'])>dt.datetime.fromisoformat(audit['frozen_at_utc'])
    total+=len(rows)
assert len(model_hashes)==1
config=json.loads(Path('configs/l1_frozen.json').read_text())['methods']
matched={s['label']:s for s in config if s['label'].startswith('L1_')}
if matched['L1_Fixed']['method']=='l1_system':
    for key in ['operator','fixed_params','adaptive_params','gate_background','gate_gap']:
        assert matched['L1_Gated']['params'][key]==matched['L1_Adaptive']['params'][key]
verification=json.loads((root/'analysis/verification.json').read_text())
assert verification['raw_text_scores_verified']==540
for p in ['analysis/metrics.csv','analysis/paired_bootstrap.csv','analysis/adaptive_parameters.png',
          'analysis/holdout_cer.png','analysis/image_comparison.png','analysis/runtime.png',
          'timing/timing_raw.csv','timing/timing_summary.csv','presentation/L1_progress_update.pdf',
          'presentation/L1_progress_update.pptx','presentation/SPEAKER_NOTES_zh-TW.md','NOTES.md','tests.log']:
    assert (root/p).stat().st_size>0,p
with zipfile.ZipFile(root/'presentation/L1_progress_update.pptx') as z:
    slides=[n for n in z.namelist() if n.startswith('ppt/slides/slide') and n.endswith('.xml')]
    notes=[n for n in z.namelist() if n.startswith('ppt/notesSlides/notesSlide') and n.endswith('.xml')]
    assert len(slides)==10 and len(notes)==10
    for n in notes:assert len(z.read(n))>100
assert 'Ran 41 tests' in (root/'tests.log').read_text() and '\nOK\n' in (root/'tests.log').read_text()
raw=read_csv(root/'timing/timing_raw.csv');assert len(raw)==36*8*3
for key in {(r['image_id'],r['method']) for r in raw}:
    rs=[r for r in raw if (r['image_id'],r['method'])==key]
    assert len(rs)==3 and len({r['pixel_sha256'] for r in rs})==1
summary=dict(audited_ocr_rows=total,verified_final_raw_text_scores=540,holdout_pages=6,
             slides=10,tests=41,freeze_hashes_unchanged=True,all_inputs_match=True,
             model_sha256=next(iter(model_hashes)),timing_rows=len(raw))
(root/'completion_audit.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
