"""S1 paired analysis, page bootstrap, actual-data plots and CPU benchmarks."""
from __future__ import annotations
import argparse
import csv
import difflib
import hashlib
import json
import time
from pathlib import Path
import numpy as np
from .shadow_experiment import read_rows,page_mean,sha


def write_csv(path,rows):
    if not rows: return
    with Path(path).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def groups(rows,key):
    out={}
    for r in rows: out.setdefault(r[key],[]).append(r)
    return out


def summarize(rows,fixed_label):
    base={(r['split'],r['image_id']):r for r in rows if r['method_label']=='untreated'}
    fixed={(r['split'],r['image_id']):r for r in rows if r['method_label']==fixed_label}
    output=[]
    # Report separately by source AND split AND condition.
    keys=sorted({(r['source'],r['split'],r['method_label']) for r in rows})
    for source,split,label in keys:
        available=[r for r in rows if (r['source'],r['split'],r['method_label'])==(source,split,label)]
        for condition in ['all']+sorted({r['condition'] for r in available}):
            selected=available if condition=='all' else [r for r in available if r['condition']==condition]
            paired_base=[base[(split,r['image_id'])] for r in selected]
            paired_fixed=[fixed[(split,r['image_id'])] for r in selected]
            if len({r['image_id'] for r in selected})!=len(selected):raise ValueError('duplicate image-method rows')
            ce=sum(int(r['char_edits']) for r in selected);nc=sum(int(r['ref_chars']) for r in selected)
            we=sum(int(r['word_edits']) for r in selected);nw=sum(int(r['ref_words']) for r in selected)
            deltas=[float(r['cer'])-float(b['cer']) for r,b in zip(selected,paired_base)]
            normal=[r for r in selected if r['condition']=='normal']
            normal_base=[base[(split,r['image_id'])] for r in normal]
            output.append(dict(source=source,split=split,condition=condition,method=label,
                n_images=len(selected),n_pages=len({r['page_id'] for r in selected}),
                char_edits=ce,ref_chars=nc,word_edits=we,ref_words=nw,
                pooled_cer=ce/nc,pooled_wer=we/nw,
                page_mean_cer=page_mean(selected),page_mean_wer=page_mean(selected,'wer'),
                image_mean_cer=float(np.mean([float(r['cer']) for r in selected])),
                image_mean_wer=float(np.mean([float(r['wer']) for r in selected])),
                pooled_improvement_vs_untreated_pp=100*(sum(int(r['char_edits']) for r in paired_base)/sum(int(r['ref_chars']) for r in paired_base)-ce/nc),
                pooled_improvement_vs_tuned_fixed_pp=100*(sum(int(r['char_edits']) for r in paired_fixed)/sum(int(r['ref_chars']) for r in paired_fixed)-ce/nc),
                improvement_vs_untreated_pp=100*(page_mean(paired_base)-page_mean(selected)),
                improvement_vs_tuned_fixed_pp=100*(page_mean(paired_fixed)-page_mean(selected)),
                fraction_improved=float(np.mean(np.array(deltas)<-1e-9)),
                fraction_worsened=float(np.mean(np.array(deltas)>1e-9)),
                normal_regression_pp=100*(page_mean(normal)-page_mean(normal_base)) if normal else '',
                mean_single_run_method_cpu_ms=float(np.mean([float(r['method_cpu_ms']) for r in selected])),
                mean_single_run_ocr_wall_ms=float(np.mean([float(r['ocr_wall_ms']) for r in selected]))))
    return output


def bootstrap_pairs(rows,fixed_label,seed=25306,n=10000):
    hold=[r for r in rows if r['split']=='holdout']; bymethod=groups(hold,'method_label')
    output=[]
    for label,rs in bymethod.items():
        for base_label in ['untreated',fixed_label]:
            base={r['image_id']:r for r in bymethod[base_label]}
            for condition in ['all']+sorted({r['condition'] for r in rs}):
                use=rs if condition=='all' else [r for r in rs if r['condition']==condition]
                pages=groups(use,'page_id');ids=sorted(pages)
                if len(ids)<4: continue
                rng=np.random.default_rng(seed);indices=rng.integers(0,len(ids),(n,len(ids)))
                page_deltas=[];edits=[];ref=[]
                for page in ids:
                    pr=pages[page];br=[base[r['image_id']] for r in pr]
                    page_deltas.append(page_mean(pr)-page_mean(br))
                    edits.append(sum(int(r['char_edits'])-int(b['char_edits']) for r,b in zip(pr,br)))
                    ref.append(sum(int(r['ref_chars']) for r in pr))
                d=np.array(page_deltas);e=np.array(edits);den=np.array(ref)
                page_dist=d[indices].mean(axis=1);pooled_dist=e[indices].sum(axis=1)/den[indices].sum(axis=1)
                pl,ph=np.percentile(page_dist,[2.5,97.5]);cl,ch=np.percentile(pooled_dist,[2.5,97.5])
                output.append(dict(method=label,baseline=base_label,condition=condition,n_pages=len(ids),
                    seed=seed,resamples=n,page_delta_cer_pp=100*d.mean(),page_ci95_low_pp=100*pl,page_ci95_high_pp=100*ph,
                    pooled_delta_cer_pp=100*e.sum()/den.sum(),pooled_ci95_low_pp=100*cl,pooled_ci95_high_pp=100*ch))
    return output


def benchmark(manifest,config,out,repeats=3,max_images=0):
    from .methods import METHODS
    from .prep import load_rgb,to_uint8
    specs=json.loads(Path(config).read_text())['methods']
    with Path(manifest).open() as f:items=list(csv.DictReader(f))
    target=Path(out);target.mkdir(parents=True,exist_ok=True)
    if (target/'timing_per_image.csv').exists():raise FileExistsError('timing output exists')
    checkpoint=target/'timing_progress.json'
    signature={'manifest_sha256':sha(manifest),'config_sha256':sha(config),'repeats':repeats}
    progress=json.loads(checkpoint.read_text()) if checkpoint.exists() else {'signature':signature,'rows':[]}
    if progress['signature']!=signature:raise ValueError('cannot resume timing with changed inputs/settings')
    rows=progress['rows'];complete={r['image_id'] for r in rows};new_images=0
    for item in items:
        if item['image_id'] in complete:continue
        if max_images and new_images>=max_images:
            print('checkpoint saved; rerun the same timing command to continue',flush=True)
            return
        rgb=load_rgb(Path(manifest).parent/item['image_path'])
        for spec in specs:
            fn=METHODS[spec['method']];params=spec['params']
            warm=fn(rgb,**params);warm=warm[0] if isinstance(warm,tuple) else warm
            digest=hashlib.sha256(to_uint8(warm).tobytes()).hexdigest()
            cpus=[];walls=[]
            for rep in range(repeats):
                c0,t0=time.process_time(),time.perf_counter();result=fn(rgb,**params)
                walls.append((time.perf_counter()-t0)*1000);cpus.append((time.process_time()-c0)*1000)
                result=result[0] if isinstance(result,tuple) else result
                if hashlib.sha256(to_uint8(result).tobytes()).hexdigest()!=digest:
                    raise ValueError(f'nondeterministic {item["image_id"]} {spec["label"]}')
            rows.append(dict(image_id=item['image_id'],page_id=item['page_id'],condition=item['condition'],
                             method=spec['label'],min_cpu_ms=min(cpus),min_wall_ms=min(walls),
                             cpu_samples=json.dumps(cpus),wall_samples=json.dumps(walls),prepared_pixels_sha256=digest))
        checkpoint.write_text(json.dumps({'signature':signature,'rows':rows},indent=2))
        new_images+=1
        print('timed',item['image_id'],flush=True)
    write_csv(target/'timing_per_image.csv',rows)
    summary=[dict(method=label,n_images=len(rs),median_min_cpu_ms=float(np.median([r['min_cpu_ms'] for r in rs])),
                  median_min_wall_ms=float(np.median([r['min_wall_ms'] for r in rs]))) for label,rs in groups(rows,'method').items()]
    write_csv(target/'timing_summary.csv',summary)
    (target/'protocol.json').write_text(json.dumps(dict(warmup=1,repeats=repeats,scope='preprocessing including gating/statistics; excludes load, PNG save, OCR',
            aggregation='per image-method minimum of 3, then median across images',manifest_sha256=sha(manifest),config_sha256=sha(config)),indent=2))


def character_alignment(reference,hypothesis):
    """Minimal Levenshtein alignment for qualitative examples, same unit costs."""
    n,m=len(reference),len(hypothesis);dp=np.zeros((n+1,m+1),dtype=np.int32)
    dp[:,0]=np.arange(n+1);dp[0,:]=np.arange(m+1)
    for i in range(1,n+1):
        for j in range(1,m+1):
            dp[i,j]=min(dp[i-1,j]+1,dp[i,j-1]+1,dp[i-1,j-1]+(reference[i-1]!=hypothesis[j-1]))
    operations=[];i,j=n,m
    while i or j:
        if i and j and dp[i,j]==dp[i-1,j-1]+(reference[i-1]!=hypothesis[j-1]):
            if reference[i-1]!=hypothesis[j-1]:operations.append(dict(op='substitute',ref_index=i-1,hyp_index=j-1,ref=reference[i-1],hyp=hypothesis[j-1]))
            i-=1;j-=1
        elif i and dp[i,j]==dp[i-1,j]+1:
            operations.append(dict(op='delete',ref_index=i-1,ref=reference[i-1]));i-=1
        else:
            operations.append(dict(op='insert',ref_index=i,hyp_index=j-1,hyp=hypothesis[j-1]));j-=1
    return list(reversed(operations))


def analyze(root,config):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from PIL import Image
    from .metrics import normalize_text
    root=Path(root);audit=json.loads(Path(config).with_suffix('.audit.json').read_text())
    if sha(config)!=audit['frozen_config_sha256']:raise ValueError('frozen config changed')
    primary=[]
    for name in ['dev_final','holdout']:
        for r in read_rows(root/name/'results.csv'):
            r['_run']=str(root/name);primary.append(r)
    for split in ['dev','holdout']:
        for r in read_rows(root/f'native_{split}'/'results.csv'):
            r['_run']=str(root/f'native_{split}');primary.append(r)
    fixed=audit['tuned_fixed_primary_label'];out=root/'analysis';out.mkdir(exist_ok=True)
    stats=summarize(primary,fixed);write_csv(out/'metrics_by_split_condition.csv',stats)
    write_csv(out/'paired_bootstrap.csv',bootstrap_pairs(primary,fixed))
    write_csv(out/'matched_gated_adaptive_bootstrap.csv',[r for r in bootstrap_pairs(primary,'S5_gated_fixed') if r['method']=='S6_gated_adaptive' and r['baseline']=='S5_gated_fixed'])
    write_csv(out/'matched_sauvola_bootstrap.csv',[r for r in bootstrap_pairs(primary,'S2_sauvola_fixed') if r['method']=='S4_sauvola_adaptive' and r['baseline']=='S2_sauvola_fixed'])
    sev={(r['split'],r['image_id']):json.loads(r['method_info']) for r in primary if r['method_label']=='severity'}
    base={(r['split'],r['image_id']):r for r in primary if r['method_label']=='untreated'}
    fixedmap={(r['split'],r['image_id']):r for r in primary if r['method_label']==fixed}
    per=[]
    for r in primary:
        s=sev[(r['split'],r['image_id'])];info=json.loads(r['method_info'] or '{}')
        per.append({k:r[k] for k in ['image_id','page_id','source','split','condition','method_label','cer','wer','char_edits','ref_chars','word_edits','ref_words','params','method_info','method_cpu_ms','ocr_wall_ms','prepared_image','ocr_text']})
        per[-1].update(v_B=s['v_B'],n_tiles=s['n_tiles'],applied=info.get('applied',''),fallback=info.get('fallback',''),
            improvement_vs_untreated_pp=100*(float(base[(r['split'],r['image_id'])]['cer'])-float(r['cer'])),
            improvement_vs_tuned_fixed_pp=100*(float(fixedmap[(r['split'],r['image_id'])]['cer'])-float(r['cer'])))
    write_csv(out/'per_image.csv',per)
    # Preserve every executed run, including repeated dev baselines and grids.
    all_metrics=[];all_images=[]
    for runname in ['dev_fixed','dev_adaptive','dev_final','holdout','native_dev','native_holdout']:
        runrows=read_rows(root/runname/'results.csv')
        runlabels={r['method_label'] for r in runrows}
        reference_rows=[r for r in primary if r['split']==runrows[0]['split'] and
                        r['method_label'] in ['untreated',fixed] and r['method_label'] not in runlabels]
        for r in summarize(runrows+reference_rows,fixed):
            if r['method'] in runlabels:all_metrics.append(dict(run=runname,**r))
        for r in runrows:
            split,key=r['split'],r['image_id'];ss=sev[(split,key)]
            all_images.append(dict(run=runname,**r,v_B=ss['v_B'],n_tiles=ss['n_tiles'],
                improvement_vs_untreated_pp=100*(float(base[(split,key)]['cer'])-float(r['cer'])),
                improvement_vs_tuned_fixed_pp=100*(float(fixedmap[(split,key)]['cer'])-float(r['cer']))))
    write_csv(out/'all_executed_metrics.csv',all_metrics)
    write_csv(out/'all_executed_per_image.csv',all_images)
    severity_rows=[]
    for split in ['dev','holdout']:
        for condition in sorted({r['condition'] for r in primary}):
            vals=[v['v_B'] for (sp,key),v in sev.items() if sp==split and base[(sp,key)]['condition']==condition and v['v_B'] is not None]
            if vals:severity_rows.append(dict(split=split,condition=condition,n=len(vals),q10=float(np.percentile(vals,10)),median=float(np.median(vals)),q90=float(np.percentile(vals,90)),min=min(vals),max=max(vals)))
    write_csv(out/'severity_distribution.csv',severity_rows)
    decisions=[]
    for split in ['dev','holdout']:
        for label in ['S5_gated_fixed','S6_gated_adaptive']:
            for condition in sorted({r['condition'] for r in primary}):
                rs=[r for r in primary if r['split']==split and r['method_label']==label and r['condition']==condition]
                infos=[json.loads(r['method_info']) for r in rs]
                decisions.append(dict(split=split,method=label,condition=condition,n=len(rs),applied=sum(bool(i.get('applied')) for i in infos),fallback=sum('fallback' in i for i in infos)))
    write_csv(out/'gating_summary.csv',decisions)
    labels=[m['label'] for m in json.loads(Path(config).read_text())['methods'] if m['label']!='severity']+['Tesseract_native_Sauvola']
    display=[s for s in stats if s['split']=='holdout' and s['condition']=='all' and s['method'] in labels]
    colors=plt.get_cmap('tab10')(np.linspace(0,1,len(display)))
    def save(fig,name):
        fig.tight_layout();fig.savefig(out/f'{name}.png',dpi=160);fig.savefig(out/f'{name}.svg');plt.close(fig)
    fig,ax=plt.subplots(figsize=(11,5));ax.bar([r['method'] for r in display],[100*r['pooled_cer'] for r in display],color=colors)
    ax.set_ylabel('Pooled CER (%)');ax.set_title('Synthetic holdout: 5 original pages, 20 images');ax.tick_params(axis='x',labelrotation=35);save(fig,'cer_by_method')
    fig,ax=plt.subplots(figsize=(9,5))
    for label in labels:
        rs=[r for r in primary if r['split']=='holdout' and r['method_label']==label]
        ax.scatter([sev[('holdout',r['image_id'])]['v_B'] for r in rs],[100*float(r['cer']) for r in rs],label=label,s=23,alpha=.65)
    ax.axvline(audit['tau_B'],color='black',ls='--',label='frozen gate');ax.set(xlabel='Estimated shadow severity v_B',ylabel='Per-image CER (%)');ax.legend(fontsize=7);save(fig,'cer_vs_severity')
    dev=read_rows(root/'dev_fixed/results.csv')
    fig,ax=plt.subplots(figsize=(7,4))
    for condition in ['all','normal','strong_shadow','shadow_defocus']:
        vals=[]
        for b in [21,41,61]:
            rs=[r for r in dev if r['method_label']==f'bako_port_b{b}' and (condition=='all' or r['condition']==condition)]
            vals.append(100*page_mean(rs))
        ax.plot([21,41,61],vals,'o-',label=condition)
    ax.set(xlabel='Bako block size (stride = block - 1)',ylabel='Development page mean CER (%)',title='Reference-source port sensitivity (not original binary)');ax.legend();save(fig,'bako_block_sensitivity')
    fig,ax=plt.subplots(figsize=(7,4))
    for k in [.2,.34]:
        ax.plot([31,51,91],[100*page_mean([r for r in dev if r['method_label']==f'sauvola_w{w}_k{k}']) for w in [31,51,91]],'o-',label=f'k={k}')
    ax.set(xlabel='Sauvola window size',ylabel='Development page mean CER (%)');ax.legend();save(fig,'sauvola_window_sensitivity')
    fig,ax=plt.subplots(figsize=(7,4))
    for w in [31,51,91]:
        ax.plot([.2,.34],[100*page_mean([r for r in dev if r['method_label']==f'sauvola_w{w}_k{k}']) for k in [.2,.34]],'o-',label=f'window={w}')
    ax.set(xlabel='Sauvola k',ylabel='Development page mean CER (%)');ax.legend();save(fig,'sauvola_k_comparison')
    # Timing only comes from the dedicated warmed repeated benchmark.
    with (root/'timing/timing_summary.csv').open() as f:timing={r['method']:r for r in csv.DictReader(f)}
    fig,ax=plt.subplots(figsize=(9,5))
    for r in display:
        if r['method'] not in timing:continue
        x=float(timing[r['method']]['median_min_cpu_ms']);y=100*r['pooled_cer']
        ax.scatter(x,y);ax.annotate(r['method'],(x,y),fontsize=7,xytext=((-5,8) if r['method']=='S1_bako_reference_port' else (2,5+12*(labels.index(r['method'])%5))),ha=('right' if r['method']=='S1_bako_reference_port' else 'left'),textcoords='offset points',arrowprops=dict(arrowstyle='-',lw=.4))
    ax.set_xscale('log');ax.set(xlabel='Median min-of-3 preprocessing CPU ms (gate included; OCR excluded)',ylabel='Synthetic holdout pooled CER (%)');save(fig,'runtime_vs_cer')
    fig,ax=plt.subplots(figsize=(8,4))
    conditions=sorted({s['condition'] for s in severity_rows if s['split']=='holdout'})
    ax.boxplot([[v['v_B'] for (sp,key),v in sev.items() if sp=='holdout' and base[(sp,key)]['condition']==c] for c in conditions],tick_labels=conditions)
    ax.axhline(audit['tau_B'],ls='--',color='black');ax.set(ylabel='v_B',title='Synthetic holdout shadow severity');save(fig,'severity_distribution')
    # Deterministic examples: first heldout page in each condition, then extrema.
    held=[r for r in primary if r['split']=='holdout' and r['method_label']=='S6_gated_adaptive']
    ranked=sorted(held,key=lambda r:(float(r['cer'])-float(base[('holdout',r['image_id'])]['cer']),r['image_id']))
    best=[r['image_id'] for r in ranked[:2]];worst=[r['image_id'] for r in ranked[-2:]]
    representative=[sorted([r['image_id'] for r in held if r['condition']==c])[0] for c in conditions]
    example_methods=['untreated','Fixed_Bako_tuned','S2_sauvola_fixed','S4_sauvola_adaptive','S6_gated_adaptive']
    def collage(ids,name):
        fig,axs=plt.subplots(len(ids),len(example_methods),figsize=(20,1.9*len(ids)),squeeze=False)
        for i,key in enumerate(ids):
            for j,label in enumerate(example_methods):
                row=next(r for r in primary if r['split']=='holdout' and r['image_id']==key and r['method_label']==label)
                axs[i,j].imshow(Image.open(Path(row['_run'])/row['prepared_image']),cmap='gray',vmin=0,vmax=255)
                axs[i,j].set_title(f'{key}\n{label}: {row["char_edits"]}/{row["ref_chars"]} char edits',fontsize=7);axs[i,j].axis('off')
        save(fig,name)
    collage(representative,'representative_outputs');collage(best+worst,'best_improvements_worst_regressions')
    fixed_regressions=sorted(held,key=lambda r:(-float(r['cer']),r['image_id']))[:2]
    worst_fixed=[r['image_id'] for r in fixed_regressions]
    collage(worst_fixed,'worst_regressions_vs_tuned_fixed')
    examples=sorted(set(representative+best+worst+worst_fixed));alignments=[];text=['# Qualitative examples (synthetic holdout)\n',
        'Selection: first page in each condition; two smallest/largest S6 minus Untreated CER (image ID tie-break). Largest delta can be a tie rather than a regression.\n']
    manifest=Path('data/synthetic/s1_v1/holdout.csv')
    with manifest.open() as f:items={r['image_id']:r for r in csv.DictReader(f)}
    for key in examples:
        ref=(manifest.parent/items[key]['transcript_path']).read_text();normref=normalize_text(ref)
        text.extend([f'## {key}\n','Reference:\n```text\n'+ref+'```\n'])
        for label in example_methods:
            row=next(r for r in primary if r['split']=='holdout' and r['image_id']==key and r['method_label']==label)
            hyp=(Path(row['_run'])/row['ocr_text']).read_text();ops=character_alignment(normref,normalize_text(hyp))
            if len(ops)!=int(row['char_edits']):raise ValueError('qualitative alignment disagrees with shared metric')
            alignments.append(dict(image_id=key,method=label,char_edits=int(row['char_edits']),operations=ops))
            text.extend([f'### {label}: CER {100*float(row["cer"]):.3f}%, WER {100*float(row["wer"]):.3f}%, {row["char_edits"]} character edits\n','```text\n'+hyp+'```\n'])
    (out/'examples.md').write_text('\n'.join(text));(out/'character_errors.json').write_text(json.dumps(alignments,indent=2))
    # All development candidate regressions retained, including unselected k=.34.
    devbase={r['image_id']:r for r in dev if r['method_label']=='untreated'}
    failures=sorted([r for r in dev if float(r['cer'])>float(devbase[r['image_id']]['cer'])],key=lambda r:(-(float(r['cer'])-float(devbase[r['image_id']]['cer'])),r['image_id'],r['method_label']))
    failtext=['# Actual development regressions (all candidates; never used as holdout)\n']
    with Path('data/synthetic/s1_v1/dev.csv').open() as f:devitems={r['image_id']:r for r in csv.DictReader(f)}
    for r in failures:
        ref=(Path('data/synthetic/s1_v1')/devitems[r['image_id']]['transcript_path']).read_text()
        hyp=(root/'dev_fixed'/r['ocr_text']).read_text()
        failtext.extend([f'## {r["image_id"]} / {r["method_label"]}: {r["char_edits"]} edits; CER {r["cer"]}\n','Reference:\n```text\n'+ref+'```\n','OCR:\n```text\n'+hyp+'```\n'])
    (out/'development_regressions.md').write_text('\n'.join(failtext))
    import cv2,platform,sys,PIL
    (out/'analysis_info.json').write_text(json.dumps(dict(python=sys.version,numpy=np.__version__,opencv=cv2.__version__,pillow=PIL.__version__,matplotlib=matplotlib.__version__,platform=platform.platform(),bootstrap_seed=25306,bootstrap_resamples=10000,
        fixed_comparator=fixed,example_selection=dict(best=best,worst=worst,representative=representative),
        note='Only five authored synthetic holdout pages; bootstrap intervals are exploratory, not evidence for real cameras.',
        results_sha256={str(p):sha(p) for p in root.glob('*/results.csv')}),indent=2))
    print('Analysis written to',out)
    for r in display:print(r['method'],f"CER={r['pooled_cer']:.6f} WER={r['pooled_wer']:.6f}",f"pageCER={r['page_mean_cer']:.6f}")


def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    a=s.add_parser('timing');a.add_argument('--manifest',required=True);a.add_argument('--config',default='configs/s1_frozen.json');a.add_argument('--out',required=True);a.add_argument('--max-images',type=int,default=0,help='checkpoint after this many new images; repeat command to resume')
    a=s.add_parser('analyze');a.add_argument('--root',default='results/S1_synthetic_2026-11-15');a.add_argument('--config',default='configs/s1_frozen.json')
    a=p.parse_args()
    if a.command=='timing':benchmark(a.manifest,a.config,a.out,max_images=a.max_images)
    else:analyze(a.root,a.config)
if __name__=='__main__':main()
