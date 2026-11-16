"""S1 development-only selection and frozen configurations (no evaluator changes)."""
from __future__ import annotations
import argparse
import csv
import datetime
import hashlib
import json
from pathlib import Path
import numpy as np


def read_rows(path):
    with Path(path).open() as f:
        rows=list(csv.DictReader(f))
    if not rows or any(r['status']!='ok' for r in rows):
        raise ValueError(f'incomplete/failed OCR rows: {path}')
    return rows


def page_mean(rows, metric='cer'):
    pages={}
    for r in rows:
        pages.setdefault(r['page_id'],[]).append(float(r[metric]))
    return float(np.mean([np.mean(v) for v in pages.values()]))


def choose_fixed(rows, labels):
    """Tie breaks by declared candidate order, never by heldout or runtime."""
    if any(r['split']!='dev' for r in rows):
        raise ValueError('parameter selection accepts dev rows only')
    base={r['image_id']:r for r in rows if r['method_label']=='untreated'}
    records=[]
    for label in labels:
        selected=[r for r in rows if r['method_label']==label]
        if {r['image_id'] for r in selected}!=set(base):
            raise ValueError(f'unpaired images for {label}')
        normal=[r for r in selected if r['condition']=='normal']
        base_normal=[base[r['image_id']] for r in normal]
        if not normal:
            raise ValueError('clean development images required')
        regression=page_mean(normal)-page_mean(base_normal)
        records.append(dict(label=label,page_mean_cer=page_mean(selected),
                            clean_delta_cer=regression,eligible=regression<=.005+1e-12))
    eligible=[r for r in records if r['eligible']]
    # Explicit identity option if all candidates violate the regression rule.
    winner=min(eligible,key=lambda r:r['page_mean_cer'])['label'] if eligible else 'untreated'
    return winner,records


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def freeze(dev_fixed,dev_adaptive,out):
    a,b=read_rows(dev_fixed),read_rows(dev_adaptive)
    if any(r['split']!='dev' for r in a+b):
        raise ValueError('freeze rejects holdout data')
    configs={}
    for path in ['configs/s1_fixed_grid.json','configs/s1_adaptive_grid.json']:
        for spec in json.loads(Path(path).read_text())['methods']:
            configs[spec['label']]=spec
    # Predeclared tie-break order favors middle, then smaller, then larger scale.
    bf,rb=choose_fixed(a,['bako_port_b41','bako_port_b21','bako_port_b61'])
    sf,rs=choose_fixed(a,[f'sauvola_w{w}_k{k}' for k in [.2,.34] for w in [51,31,91]])
    res,rr=choose_fixed(b,[f'resolution_base{v}' for v in [41,21,61]])
    ad,ra=choose_fixed(b,[f'adaptive_w_f{f}_k{k}' for k in [.2,.34] for f in [3.,2.,4.]])
    best,all_fixed=choose_fixed(a,[bf,sf])
    severity={r['image_id']:json.loads(r['method_info']) for r in b if r['method_label']=='severity'}
    base={r['image_id']:r for r in a if r['method_label']=='untreated'}
    maps=[{r['image_id']:r for r in data if r['method_label']==label} for data,label in [(a,bf),(b,res)]]
    if any(set(m)!=set(base) for m in maps) or set(severity)!=set(base):
        raise ValueError('gating calibration requires identical images')
    gates=[]
    for tau in [.05,.1,.2,.35,.5,.8,1.2]:
        objectives=[]; clean=[]; applied=0
        for methodmap in maps:
            simulated=[]
            for key,original in base.items():
                v=severity[key]['v_B']; apply=v is not None and v>tau
                simulated.append(methodmap[key] if apply else original)
                applied+=int(apply)
            objectives.append(page_mean(simulated))
            clean.append(page_mean([r for r in simulated if r['condition']=='normal'])-
                         page_mean([r for r in base.values() if r['condition']=='normal']))
        gates.append(dict(tau_B=tau,joint_page_mean_cer=float(np.mean(objectives)),
                          fixed_page_mean_cer=objectives[0],adaptive_page_mean_cer=objectives[1],
                          clean_deltas=clean,n_applied_both=applied,eligible=max(clean)<=.005+1e-12))
    valid=[r for r in gates if r['eligible']]
    if not valid:
        raise ValueError('no feasible gate, preserve identity and inspect development failures')
    chosen=min(valid,key=lambda r:(r['joint_page_mean_cer'],r['n_applied_both'],-r['tau_B']))
    tau=chosen['tau_B']
    fixed_block=configs[bf]['params'].get('block_size',41)
    res_base=configs[res]['params'].get('base_block',41)
    def relabel(label,source):
        return {**configs[source],'label':label}
    primary=[dict(label='untreated',method='untreated',params={}),
             relabel('S1_bako_reference_port','bako_port_b21'),
             relabel('Fixed_Bako_tuned',bf),relabel('S2_sauvola_fixed',sf),
             relabel('S3_bako_resolution',res),relabel('S4_sauvola_adaptive',ad),
             dict(label='S5_gated_fixed',method='s1_gated_bako',params=dict(tau_B=tau,adaptive=False,block_size=fixed_block,seed=253)),
             dict(label='S6_gated_adaptive',method='s1_gated_bako',params=dict(tau_B=tau,adaptive=True,base_block=res_base,reference_long_side=1600,seed=253)),
             dict(label='severity',method='s1_severity',params={})]
    target=Path(out)
    if target.exists():
        raise FileExistsError('refusing to change frozen parameters')
    target.write_text(json.dumps(dict(methods=primary),indent=2))
    audit=dict(frozen_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        only_development_used=True,development_page_ids=sorted({r['page_id'] for r in a}),
        objective='equal page mean CER, clean regression <=0.005; tie order predeclared in selector',
        gate_objective='mean of matched fixed/adaptive development page CER; tie: fewer applications, higher tau',
        tuned_bako=bf,tuned_sauvola=sf,tuned_resolution=res,tuned_window=ad,
        tuned_fixed=best,tuned_fixed_primary_label='Fixed_Bako_tuned' if best==bf else 'S2_sauvola_fixed',
        tau_B=tau,candidate_tables=dict(bako=rb,sauvola=rs,resolution=rr,window=ra,all_fixed=all_fixed,gates=gates),
        frozen_config_sha256=sha(target),
        evidence_sha256={str(p):sha(p) for p in [dev_fixed,dev_adaptive,
            'data/synthetic/s1_v1/dev.csv','configs/s1_fixed_grid.json','configs/s1_adaptive_grid.json',
            'ocr253/shadow.py','ocr253/shadow_synth.py','ocr253/shadow_experiment.py']})
    target.with_suffix('.audit.json').write_text(json.dumps(audit,indent=2))
    print(json.dumps({k:audit[k] for k in ['tuned_bako','tuned_sauvola','tuned_resolution','tuned_window','tuned_fixed','tau_B']},indent=2))


def main():
    p=argparse.ArgumentParser(); p.add_argument('--dev-fixed',required=True);p.add_argument('--dev-adaptive',required=True);p.add_argument('--out',default='configs/s1_frozen.json')
    a=p.parse_args();freeze(a.dev_fixed,a.dev_adaptive,a.out)
if __name__=='__main__':main()
