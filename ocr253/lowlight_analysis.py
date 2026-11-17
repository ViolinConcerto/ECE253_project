"""L1 grouped metrics, page bootstrap, repeat timing, plots and presentation.

All analysis is descriptive. This module never changes frozen methods.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import platform
import time
from pathlib import Path
import numpy as np
from PIL import Image
from .lowlight_experiment import read_csv, sha
from .prep import load_rgb, to_uint8
from .methods import METHODS

LABELS=['untreated','Gamma_fixed','CLAHE_fixed','Gamma_adaptive','CLAHE_noise_adaptive','L1_Fixed','L1_Gated','L1_Adaptive','Native_Sauvola']
NAMES=['Untreated','Fixed gamma','Fixed CLAHE','Adaptive gamma','Noise-aware CLAHE','Matched Fixed','Matched Gated','Matched Adaptive','Native Sauvola']
NAME=dict(zip(LABELS,NAMES))
CONDITIONS=['normal','dim','very_dim','dim_high_noise','very_dim_high_noise','dim_shadow']


def write_csv(path, rows):
    if not rows:
        raise ValueError(f'no rows for {path}')
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)


def pooled(rows, metric='char'):
    return sum(int(r[metric+'_edits']) for r in rows)/sum(int(r['ref_chars' if metric=='char' else 'ref_words']) for r in rows)


def bootstrap(rows, left, right, samples=10000):
    pages=sorted({r['page_id'] for r in rows})
    def counts(label):
        return np.array([[sum(int(r['char_edits']) for r in rows if r['method_label']==label and r['page_id']==p),
                          sum(int(r['ref_chars']) for r in rows if r['method_label']==label and r['page_id']==p)] for p in pages])
    a,b=counts(left),counts(right)
    if np.any(a[:,1]==0) or not np.array_equal(a[:,1],b[:,1]):
        raise ValueError('bootstrap requires paired page lengths')
    indices=np.random.default_rng(2531606).integers(0,len(pages),(samples,len(pages)))
    aa,bb=a[indices].sum(axis=1),b[indices].sum(axis=1)
    delta=aa[:,0]/aa[:,1]-bb[:,0]/bb[:,1]
    return dict(left=left,right=right,n_pages=len(pages),delta_cer=float(a[:,0].sum()/a[:,1].sum()-b[:,0].sum()/b[:,1].sum()),
                ci_low=float(np.quantile(delta,.025)),ci_high=float(np.quantile(delta,.975)),samples=samples,seed=2531606)


def timing(data, config, out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    if (out/'timing_raw.csv').exists():raise FileExistsError('timing already exists')
    specs=json.loads(Path(config).read_text())['methods']
    records=[]
    for item in read_csv(Path(data)/'holdout.csv'):
        rgb=load_rgb(Path(data)/item['image_path'])
        for spec in specs:
            fn=METHODS[spec['method']]
            fn(rgb,**spec['params']) # discarded warm-up
            hashes=[]
            for repeat in range(3):
                t,c=time.perf_counter(),time.process_time()
                result=fn(rgb,**spec['params'])
                cpu=(time.process_time()-c)*1000;wall=(time.perf_counter()-t)*1000
                g=result[0] if isinstance(result,tuple) else result
                digest=hashlib.sha256(to_uint8(g).tobytes()).hexdigest();hashes.append(digest)
                records.append(dict(image_id=item['image_id'],method=spec['label'],repeat=repeat+1,cpu_ms=cpu,wall_ms=wall,pixel_sha256=digest))
            if len(set(hashes))!=1:raise ValueError('non-deterministic image during timing')
        print('timed',item['image_id'],flush=True)
    write_csv(out/'timing_raw.csv',records)
    summary=[]
    for spec in specs:
        group=[r for r in records if r['method']==spec['label']]
        ids=sorted({r['image_id'] for r in group})
        summary.append(dict(method=spec['label'],n_images=len(ids),median_min_cpu_ms=float(np.median([min(r['cpu_ms'] for r in group if r['image_id']==i) for i in ids])),
            median_min_wall_ms=float(np.median([min(r['wall_ms'] for r in group if r['image_id']==i) for i in ids]))))
    write_csv(out/'timing_summary.csv',summary)
    (out/'protocol.json').write_text(json.dumps(dict(warmup=1,repeats=3,reduction='minimum per image then median across images',
        includes='statistics, gating, preprocessing',excludes='image IO, PNG encoding, OCR',platform=platform.platform(),
        processor=platform.processor(),config_sha256=sha(config),manifest_sha256=sha(Path(data)/'holdout.csv'),
        power_state='host power state not independently verified; within-machine exploratory comparison'),indent=2))


def analyze(data, root, config):
    root=Path(root);out=root/'analysis';out.mkdir(exist_ok=True)
    allrows=[]
    for run in ['dev_final','holdout','native_dev','native_holdout']:
        allrows += read_csv(root/run/'results.csv')
    if any(r['status']!='ok' for r in allrows):raise ValueError('failed final OCR')
    normalizations=[]
    # Independently recompute raw edit counts from saved text, not rounded ratios.
    from .metrics import score
    for run in ['dev_final','holdout','native_dev','native_holdout']:
        for r in read_csv(root/run/'results.csv'):
            ref=(Path(data)/f"{r['page_id']}.txt").read_text()
            hyp=(root/run/r['ocr_text']).read_text()
            scored=score(ref,hyp)
            for k in ['char_edits','word_edits','ref_chars','ref_words']:
                if scored[k]!=int(r[k]):raise ValueError(f'raw text score mismatch: {run} {r["image_id"]} {k}')
    metrics=[]
    for split in ['dev','holdout']:
        rows=[r for r in allrows if r['split']==split]
        for cond in ['all']+CONDITIONS:
            for label in LABELS:
                rs=[r for r in rows if r['method_label']==label and (cond=='all' or r['condition']==cond)]
                pages=sorted({r['page_id'] for r in rs})
                if not rs:continue
                base={r['image_id']:r for r in rows if r['method_label']=='untreated'}
                metrics.append(dict(split=split,condition=cond,method=label,n_images=len(rs),n_pages=len(pages),
                    pooled_cer=pooled(rs),pooled_wer=pooled(rs,'word'),page_cer=float(np.mean([pooled([r for r in rs if r['page_id']==p]) for p in pages])),
                    char_edits=sum(int(r['char_edits']) for r in rs),ref_chars=sum(int(r['ref_chars']) for r in rs),
                    worse=sum(int(r['char_edits'])>int(base[r['image_id']]['char_edits']) for r in rs),
                    better=sum(int(r['char_edits'])<int(base[r['image_id']]['char_edits']) for r in rs)))
    write_csv(out/'metrics.csv',metrics)
    held=[r for r in allrows if r['split']=='holdout']
    comparisons=[('L1_Adaptive','L1_Fixed'),('L1_Gated','L1_Fixed'),('L1_Adaptive','L1_Gated'),('L1_Adaptive','untreated'),
                 ('Gamma_adaptive','Gamma_fixed'),('CLAHE_noise_adaptive','CLAHE_fixed')]
    cis=[bootstrap(held,a,b) for a,b in comparisons]
    write_csv(out/'paired_bootstrap.csv',cis)
    decisions=[]
    for split in ['dev','holdout']:
        for label in LABELS:
            rs=[r for r in allrows if r['split']==split and r['method_label']==label]
            infos=[json.loads(r.get('method_info') or '{}') for r in rs]
            if not any(infos):continue
            decisions.append(dict(split=split,method=label,n=len(rs),applied=sum(i.get('applied',False) for i in infos),
                                  fallback=sum('fallback' in i for i in infos),gamma_bound_hits=sum(i.get('bound_hit',False) for i in infos),
                                  gamma_lower_hits=sum(i.get('gamma_raw',1)<.25 for i in infos),gamma_upper_hits=sum(i.get('gamma_raw',1)>1 for i in infos)))
    write_csv(out/'decisions.csv',decisions)
    # Compare tuned Fixed against Adaptive to select an actual failure, never a fictional one.
    fixed={r['image_id']:r for r in held if r['method_label']=='L1_Fixed'}
    delta=sorted([dict(image_id=r['image_id'],condition=r['condition'],fixed_edits=int(fixed[r['image_id']]['char_edits']),
                       adaptive_edits=int(r['char_edits']),ref_chars=int(r['ref_chars']),
                       delta_cer=(int(r['char_edits'])-int(fixed[r['image_id']]['char_edits']))/int(r['ref_chars']))
                  for r in held if r['method_label']=='L1_Adaptive'],key=lambda r:r['delta_cer'],reverse=True)
    write_csv(out/'adaptive_vs_fixed_per_image.csv',delta)
    baseline={r['image_id']:r for r in held if r['method_label']=='untreated'}
    per_image=[dict(image_id=r['image_id'],method=r['method_label'],condition=r['condition'],
                    edits=int(r['char_edits']),untreated_edits=int(baseline[r['image_id']]['char_edits']),
                    delta_cer=(int(r['char_edits'])-int(baseline[r['image_id']]['char_edits']))/int(r['ref_chars']))
               for r in held]
    write_csv(out/'method_vs_untreated_per_image.csv',per_image)
    clahe_fail=max([r for r in per_image if r['method']=='CLAHE_fixed'],key=lambda r:r['delta_cer'])
    (out/'failure_cases.json').write_text(json.dumps(dict(clahe_fixed_vs_untreated=clahe_fail,adaptive_vs_fixed=delta[0]),indent=2))
    (out/'verification.json').write_text(json.dumps(dict(raw_text_scores_verified=len(allrows),
        no_final_errors=True,bootstrap_unit='original page; all six conditions resampled together',
        caveat='Six synthetic holdout pages: exploratory intervals, not evidence for real camera transfer',
        config_sha256=sha(config)),indent=2))
    plots(data,root,metrics,delta)
    print(json.dumps([r for r in metrics if r['split']=='holdout' and r['condition']=='all'],indent=2))


def plots(data,root,metrics,deltas):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False})
    out=root/'analysis'
    def save(fig,name):
        fig.savefig(out/f'{name}.png',dpi=170,bbox_inches='tight');fig.savefig(out/f'{name}.svg',bbox_inches='tight');plt.close(fig)
    held=[r for r in metrics if r['split']=='holdout' and r['condition']=='all']
    fig,ax=plt.subplots(figsize=(11,5));bars=ax.barh([NAME[r['method']] for r in held],[100*r['pooled_cer'] for r in held],color=['#718096' if r['method']=='untreated' else '#246c91' for r in held])
    ax.bar_label(bars,fmt='%.2f%%',padding=3);ax.invert_yaxis();ax.set_xlabel('Pooled CER (%) — lower is better');ax.set_xlim(0,max(1,max(100*r['pooled_cer'] for r in held))*1.2)
    ax.set_title('L1 synthetic holdout: 6 pages, 36 captures');save(fig,'holdout_cer')
    fig,ax=plt.subplots(figsize=(12,5));x=np.arange(len(CONDITIONS));labels=['untreated','Gamma_fixed','CLAHE_fixed','Gamma_adaptive','CLAHE_noise_adaptive']
    for j,label in enumerate(labels):
        values=[100*next(r['pooled_cer'] for r in metrics if r['split']=='holdout' and r['condition']==c and r['method']==label) for c in CONDITIONS]
        ax.bar(x+(j-2)*.16,values,.16,label=NAME[label])
    ax.set_xticks(x,[c.replace('_','\n') for c in CONDITIONS]);ax.set_ylabel('Pooled CER (%)');ax.legend(ncol=3,fontsize=9);ax.set_title('Brightness gain and noise interact');save(fig,'cer_by_condition')
    grid=read_csv(root/'dev_grid/results.csv')
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for ax,prefix in zip(axes,['gamma_','clahe_']):
        labels=list(dict.fromkeys(r['method_label'] for r in grid if r['method'] in (['gamma'] if prefix=='gamma_' else ['clahe'])))
        ax.plot(labels,[100*pooled([r for r in grid if r['method_label']==l]) for l in labels],'o-',color='#246c91')
        ax.set_ylabel('Development pooled CER (%)');ax.tick_params(axis='x',rotation=25);ax.set_title('Fixed '+('gamma' if prefix=='gamma_' else 'CLAHE')+' grid')
    save(fig,'development_grids')
    # Image comparisons: first held-out source page, prescribed conditions, plus actual worst relative case.
    first=sorted({r['page_id'] for r in read_csv(Path(data)/'holdout.csv')})[0]
    failure=json.loads((out/'failure_cases.json').read_text())['clahe_fixed_vs_untreated']
    ids=[f'{first}_dim',f'{first}_very_dim_high_noise',failure['image_id']]
    methods=['untreated','Gamma_fixed','CLAHE_fixed','L1_Adaptive']
    fig,axes=plt.subplots(3,4,figsize=(12,5.5))
    for i,image_id in enumerate(ids):
        for j,label in enumerate(methods):
            arr=np.asarray(Image.open(root/'holdout/prepared'/f'{image_id}__{label}.png'))
            axes[i,j].imshow(arr[80:min(225,arr.shape[0]),70:min(570,arr.shape[1])],cmap='gray',vmin=0,vmax=255)
            axes[i,j].set_axis_off()
            row=next(r for r in read_csv(root/'holdout/results.csv') if r['image_id']==image_id and r['method_label']==label)
            axes[i,j].set_title(f"{NAME[label]}\n{row['char_edits']} full-page character edits",fontsize=9)
            if j==0:axes[i,j].text(-.03,.5,['Dim','Very dim + noise','CLAHE difficult case'][i],ha='right',va='center',rotation=90,transform=axes[i,j].transAxes,fontsize=9)
    fig.suptitle('Same pixel crops, fixed display range [0,255] (no automatic brightening)')
    fig.tight_layout();save(fig,'image_comparison')
    final_rows=read_csv(root/'holdout/results.csv')
    gi=[json.loads(r['method_info']) for r in final_rows if r['method_label']=='Gamma_adaptive' and r.get('method_info')]
    ci=[json.loads(r['method_info']) for r in final_rows if r['method_label']=='CLAHE_noise_adaptive' and r.get('method_info')]
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    valid=[i for i in gi if 'gamma' in i]
    axes[0].scatter([i['background'] for i in valid],[i['gamma'] for i in valid],color='#246c91')
    axes[0].axhline(.25,color='#b45309',ls='--',label='proposal lower bound')
    axes[0].set(xlabel='Estimated background (0–255)',ylabel='Applied gamma',title='Adaptive gamma can hit its bound')
    axes[0].legend(fontsize=9)
    valid=[i for i in ci if 'clip_limit' in i]
    axes[1].scatter([i['sigma_hat'] for i in valid],[i['clip_limit'] for i in valid],color='#246c91')
    axes[1].set(xlabel='Estimated noise std (gray levels)',ylabel='Applied CLAHE clip limit',title='Noise-aware strength decisions')
    save(fig,'adaptive_parameters')
    timing_path=root/'timing/timing_summary.csv'
    if timing_path.exists():
        ts=read_csv(timing_path)
        fig,ax=plt.subplots(figsize=(10,4));bars=ax.barh([NAME[r['method']] for r in ts],[float(r['median_min_cpu_ms']) for r in ts],color='#246c91');ax.bar_label(bars,fmt='%.1f',padding=3)
        ax.invert_yaxis();ax.set_xlabel('Preprocessing CPU ms: median of per-image minima');ax.set_title('Includes statistics and gating; excludes IO and OCR');save(fig,'runtime')


def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['timing','analyze']);p.add_argument('--data',default='data/synthetic/l1_v1');p.add_argument('--config',default='configs/l1_frozen.json');p.add_argument('--root',default='results/L1_synthetic_2026-11-16')
    a=p.parse_args()
    if a.command=='timing':timing(a.data,a.config,Path(a.root)/'timing')
    else:analyze(a.data,a.root,a.config)

if __name__=='__main__':main()
