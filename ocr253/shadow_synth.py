"""Reproducible S1-only synthetic pages. Never overwrites the team's pilot data.

Original authored passages are render specifications, not alleged camera
transcripts. Page-level split is fixed BEFORE running OCR. See generation.json.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from .synth import render_page, PAPER_RGB, INK_RGB

# All passages are newly authored synthetic content, unrelated to B1 pages.
PASSAGES = [
    "A small museum stores its oldest maps in flat wooden drawers. Each sheet has a number, a date, and a short description written on a separate card. Volunteers photograph the cards before moving the collection to a new building. They place a lamp beside the table and check that every line is visible. A hand near the lamp sometimes casts a broad shadow across the paper. The team keeps the original photographs as well as the corrected copies. At the end of each day, two readers compare the digital records with the printed cards and mark any uncertain letters for another inspection.",
    "The ferry office publishes a timetable every month for the villages around the lake. Morning departures begin at seven, while the last boat returns before sunset. Passengers can buy tickets at a counter or reserve a seat by telephone. During winter, strong winds may cancel a crossing with little warning. The notice board therefore carries both a regular schedule and a list of recent changes. Staff photograph the board each evening to preserve a record. Clear dates and accurate place names are essential because travelers often share those pictures with relatives who live far from the harbor.",
    "Students in an engineering laboratory maintain a notebook beside each instrument. Before a measurement, they record the sample number, room temperature, and chosen settings. After the experiment, they describe unusual sounds or changes in the display. A supervisor checks the notes every Friday and asks for missing units to be added. The paper pages are scanned at the end of the term, but quick phone pictures help students prepare their weekly reports. Good lighting makes the small numbers easier to read. A shadow across a decimal point can change the meaning of an otherwise careful measurement.",
    "A bakery records each delivery on a printed form near the back door. The driver writes the arrival time and counts the bags of flour before signing the bottom line. On busy mornings, an assistant takes a photograph so the manager can check the order later. Receipts from different suppliers use different type sizes, and some include long product codes. The office keeps these records for several years to compare costs across seasons. When a photograph is difficult to read, someone must find the paper copy again. This extra search takes time that could have been spent serving customers.",
    "Park rangers inspect the walking trails after every major storm. Their checklist covers fallen branches, damaged signs, blocked drains, and loose boards on bridges. Each crew carries a paper map with numbered inspection points. At the end of the route, the crew photographs the completed sheet and sends it to the station. The original remains in a waterproof folder until the monthly review. A clear record helps the next shift decide which repairs are urgent. Names, distances, and dates must be readable even when the page was photographed outside under uneven light from nearby trees.",
    "The community theater lends costumes to several school groups during the year. Each box contains a list of garments, sizes, and simple cleaning instructions. When a group collects a box, a volunteer checks the list and notes any missing pieces. The school keeps a photograph of the signed sheet until everything has been returned. Dark storage rooms and crowded tables make these pictures difficult to capture well. A broad patch of shade can hide a line without making the whole page look dark. Reliable text recovery would help volunteers keep accurate records with less repeated typing.",
    "An orchard manager measures rainfall with three gauges placed along the hillside. Workers copy the readings onto a chart every morning before watering begins. A note beside each value describes broken equipment or unusual weather. The charts help compare the upper and lower fields over a complete growing season. At the end of each week, the manager photographs the pages and checks them against the notebook kept in the shed. The work depends on small printed labels being read correctly. Lost digits can create a false pattern in the data and lead to an unnecessary change in irrigation.",
    "The local history club collects letters donated by families in the district. Members assign each envelope a code and prepare a typed description of its contents. They record the sender, recipient, approximate date, and any places mentioned in the letter. The descriptions are printed for review before being entered into a searchable catalog. A second reader checks every name against the original material. Phone photographs allow members to work from home, although uneven desk lighting sometimes makes the pages hard to recognize automatically. Careful evaluation must retain those difficult examples along with the pages that are easy to read.",
]
CONDITIONS = [('normal',0.0), ('mild_shadow',0.35), ('strong_shadow',0.78), ('shadow_defocus',0.65)]


def generate(out, seed=12530):
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f'{out} is nonempty; choose a new directory')
    out.mkdir(parents=True, exist_ok=True)
    rows, pages = [], []
    sizes = [26,34,42,26,30,34,38,42]
    for idx, (passage, size) in enumerate(zip(PASSAGES,sizes)):
        page = f's1_p{idx+1:02d}'
        split = 'dev' if idx<3 else 'holdout'
        width = int(round(1600*size/34))
        lines,cov,font = render_page(passage, font_size=size, width=width, margin=80)
        ref = out/f'{page}.txt'; ref.write_text('\n'.join(lines)+'\n')
        clean = np.stack([paper+(ink-paper)*cov for paper,ink in zip(PAPER_RGB,INK_RGB)],axis=-1)
        h,w = cov.shape
        yy,xx = np.mgrid[:h,:w]; x=xx/(w-1); y=yy/(h-1)
        # Geometry varies by page seed, shared between paired conditions.
        geom_rng = np.random.default_rng(seed+idx*100)
        cx,cy = geom_rng.uniform(.35,.65,2)
        angle = float(geom_rng.uniform(-.7,.7))
        coord = (x-cx)*np.cos(angle)+(y-cy)*np.sin(angle)
        # Smooth half-plane plus soft elliptical occlusion. Both are bounded.
        shape = np.clip(.75/(1+np.exp(coord/.045)) +
                        .25*np.exp(-.5*(((x-.65)/.2)**2+((y-.45)/.35)**2)),0,1)
        for ci,(condition,strength) in enumerate(CONDITIONS):
            image_id=f'{page}_{condition}'; capture_seed=seed+idx*100+ci+1
            # Slight channel-dependent attenuation, smooth positive illumination.
            attenuation=1-strength*shape[...,None]*np.array([1.0,.95,.87])
            image=clean*attenuation
            if condition=='shadow_defocus':
                from .psf import convolve,make_psf
                kernel=make_psf({'type':'disk','radius':2.0*size/34})
                image=np.stack([convolve(image[...,ch],kernel) for ch in range(3)],-1)
            image += np.random.default_rng(capture_seed).normal(0,1.5,image.shape)
            image=np.clip(np.rint(image),0,255).astype(np.uint8)
            Image.fromarray(image).save(out/f'{image_id}.png')
            rows.append(dict(image_id=image_id,page_id=page,source='synthetic',condition=condition,
                             split=split,image_path=f'{image_id}.png',transcript_path=ref.name,
                             seed=capture_seed,shadow_strength=strength,width=w,height=h,font_size=size,
                             image_sha256=hashlib.sha256((out/f'{image_id}.png').read_bytes()).hexdigest()))
        pages.append(dict(page_id=page,split=split,font_size=size,width=w,height=h,
                          font_path=str(font),font_sha256=hashlib.sha256(font.read_bytes()).hexdigest(),
                          transcript_sha256=hashlib.sha256(ref.read_bytes()).hexdigest(),
                          cx=float(cx),cy=float(cy),angle=angle,geometry_seed=seed+idx*100))
    for split in ['dev','holdout']:
        with (out/f'{split}.csv').open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0])); writer.writeheader()
            writer.writerows(r for r in rows if r['split']==split)
    (out/'generation.json').write_text(json.dumps(dict(seed=seed,pages=pages,
        conditions=CONDITIONS,source='synthetic, authored render text; no real-camera validation',
        model='RGB ink/paper -> multiplicative smooth illumination -> optional disk defocus -> Gaussian noise 1.5 -> round/clip',
        geometry='shape=clip(0.75*sigmoid(-rotated_coordinate/0.045)+0.25*Gaussian(center=(0.65,0.45),sigma=(0.20,0.35)),0,1)',
        attenuation='1-strength*shape*[1.0,0.95,0.87]; geometry varies only by original page seed',
        assumptions='Flat uniform paper, dark text, no perspective/JPEG; same font family across splits; not independent camera scenes'),indent=2))
    print(f'Generated {len(rows)} synthetic images: 3 dev pages / 5 holdout pages at {out}')


def main():
    p=argparse.ArgumentParser(); p.add_argument('--out',default='data/synthetic/s1_v1'); p.add_argument('--seed',type=int,default=12530)
    a=p.parse_args(); generate(a.out,a.seed)

if __name__=='__main__': main()
