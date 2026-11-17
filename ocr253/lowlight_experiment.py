"""Development-only grids and frozen L1 selection; no holdout-driven tuning."""
from __future__ import annotations
import argparse
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
import numpy as np
from .lowlight import background_stats
from .prep import load_rgb, to_gray


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_csv(p):
    with Path(p).open(newline='') as f:
        return list(csv.DictReader(f))


def write_new(p, value):
    p = Path(p)
    if p.exists():
        raise FileExistsError(f'refusing to overwrite {p}')
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, indent=2))


def prepare(data, out):
    data, out = Path(data), Path(out)
    rows = read_csv(data/'dev.csv')
    if not rows or any(r['split'] != 'dev' for r in rows):
        raise ValueError('prepare accepts development data only')
    normal = [r for r in rows if r['condition'] == 'normal']
    if len({r['page_id'] for r in normal}) != len(normal) or not normal:
        raise ValueError('one normal reference per dev page required')
    stats = [background_stats(to_gray(load_rgb(data/r['image_path']))) for r in normal]
    if any(s['background'] is None for s in stats):
        raise ValueError('invalid normal background support')
    calibration = dict(target=float(np.median([s['background'] for s in stats])/255.),
        gate_background=.9*min(s['background'] for s in stats), gate_gap=.9*min(s['gap'] for s in stats),
        gate_rule='enhance if background or text/background gap below 90% of minimum normal dev value',
        normal_page_ids=[r['page_id'] for r in normal], normal_statistics=stats,
        dev_manifest_sha256=sha(data/'dev.csv'))
    specs=[dict(label='untreated',method='untreated',params={})]
    # Tie order is declared BEFORE OCR: weaker correction first within each family.
    specs += [dict(label=f'gamma_{g}',method='gamma',params=dict(gamma=g)) for g in [.85,.7,.55,.4,.25]]
    specs += [dict(label=f'clahe_{c}',method='clahe',params=dict(clip_limit=c,tile_grid=[8,8])) for c in [1,2,4]]
    specs += [dict(label='gamma_adaptive',method='adaptive_gamma',params=dict(target=calibration['target']))]
    specs += [dict(label=f'clahe_auto_c{c}_k{k}',method='adaptive_clahe',
                   params=dict(clip_max=c,knee=k,tile_grid=[8,8])) for c in [1,2,4] for k in [3,6,12]]
    write_new(out/'l1_calibration.json',calibration)
    write_new(out/'l1_dev_grid.json',dict(methods=specs))
    print(json.dumps(calibration,indent=2))


def page_cer(rows):
    pages={}
    for r in rows:
        e,n=pages.setdefault(r['page_id'],[0,0]);pages[r['page_id']]=[e+int(r['char_edits']),n+int(r['ref_chars'])]
    if not pages:
        raise ValueError('empty page set')
    return float(np.mean([e/n for e,n in pages.values()]))


def select(rows, labels):
    if not rows or any(r['split'] != 'dev' or r['status'] != 'ok' for r in rows):
        raise ValueError('selection requires successful development rows only')
    base={r['image_id']:r for r in rows if r['method_label']=='untreated'}
    if not base:
        raise ValueError('Untreated required')
    records=[]
    for label in labels:
        rs=[r for r in rows if r['method_label']==label]
        if len(rs)!=len(base) or {r['image_id'] for r in rs}!=set(base):
            raise ValueError('unpaired or duplicate results')
        normal=[r for r in rs if r['condition']=='normal']
        clean_delta=page_cer(normal)-page_cer([base[r['image_id']] for r in normal])
        records.append(dict(label=label,page_cer=page_cer(rs),clean_delta=clean_delta,eligible=clean_delta<=.005+1e-12))
    eligible=[r for r in records if r['eligible']]
    return (min(eligible,key=lambda r:r['page_cer'])['label'] if eligible else 'untreated'), records


def freeze(results, config_dir, out):
    config_dir=Path(config_dir)
    rows=read_csv(results)
    grid=json.loads((config_dir/'l1_dev_grid.json').read_text())['methods']
    lookup={s['label']:s for s in grid}
    cal=json.loads((config_dir/'l1_calibration.json').read_text())
    gf,ga=select(rows,[s['label'] for s in grid if s['method']=='gamma'])
    cf,ca=select(rows,[s['label'] for s in grid if s['method']=='clahe'])
    ac,aa=select(rows,[s['label'] for s in grid if s['method']=='adaptive_clahe'])
    # Normal-light constraint also applies to adaptive gamma.
    ag,ag_audit=select(rows,['gamma_adaptive'])
    # Identity is a real candidate; select it on ties when processing adds no gain.
    best,all_fixed=select(rows,['untreated',gf,cf])
    def relabel(label, source):
        return {**lookup[source],'label':label}
    specs=[lookup['untreated'],relabel('Gamma_fixed',gf),relabel('CLAHE_fixed',cf),
           relabel('Gamma_adaptive',ag),relabel('CLAHE_noise_adaptive',ac)]
    for policy in ['fixed','gated','adaptive']:
        label='L1_'+policy.capitalize()
        if best=='untreated':
            specs.append(dict(label=label,method='untreated',params={}))
            continue
        operator=lookup[best]['method']
        adaptive_source = ag if operator=='gamma' else ac
        adaptive = {'identity': True} if adaptive_source == 'untreated' else lookup[adaptive_source]['params']
        specs.append(dict(label=label,method='l1_system',params=dict(policy=policy,operator=operator,
            fixed_params=lookup[best]['params'],adaptive_params=adaptive,
            gate_background=cal['gate_background'],gate_gap=cal['gate_gap'])))
    audit=dict(frozen_at_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        only_development_used=True,page_ids=sorted({r['page_id'] for r in rows}),
        objective='minimize equal-page CER; normal CER increase <=0.005; ties use predeclared weak-first grid order; matched operator ties favor identity',
        selection=dict(gamma=gf,clahe=cf,adaptive_gamma=ag,adaptive_clahe=ac,matched_fixed=best),
        candidate_tables=dict(gamma=ga,clahe=ca,adaptive_gamma=ag_audit,adaptive_clahe=aa,matched=all_fixed),
        calibration=cal,evidence_sha256={str(p):sha(p) for p in [results,config_dir/'l1_dev_grid.json',config_dir/'l1_calibration.json',
            'ocr253/lowlight.py','ocr253/lowlight_synth.py','ocr253/lowlight_experiment.py']})
    write_new(out,dict(methods=specs))
    audit['frozen_config_sha256']=sha(out)
    write_new(Path(out).with_suffix('.audit.json'),audit)
    print(json.dumps(audit['selection'],indent=2))


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('prepare');a.add_argument('--data',default='data/synthetic/l1_v1');a.add_argument('--out',default='configs')
    a=sub.add_parser('freeze');a.add_argument('--results',required=True);a.add_argument('--config-dir',default='configs');a.add_argument('--out',default='configs/l1_frozen.json')
    a=p.parse_args()
    if a.command=='prepare':prepare(a.data,a.out)
    else:freeze(a.results,a.config_dir,a.out)

if __name__=='__main__':main()
