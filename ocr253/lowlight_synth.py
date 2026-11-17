"""Authored L1 diagnostic data; page split fixed before parameter selection.

Does not touch pilot_v1 or other teammates' data. Use --verify to check an
existing generation, --out NEW_DIRECTORY to create a separate dataset version.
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

PASSAGES = [
"The town library keeps a printed list of books that need small repairs. Each entry includes the title, shelf number, date, and a short note about the damage. Volunteers inspect loose pages and torn covers before the library opens on Saturday. They place completed forms in a tray near the window. During winter the room becomes dark before the afternoon work is finished. A phone photograph helps the evening staff read the list from another desk. The original paper remains available for checking uncertain words. Clear copies save time and reduce the chance that a damaged book returns to the wrong shelf.",
"An engineering team records water temperatures at several points along a cooling pipe. Every measurement includes a location code, a time, and the instrument setting. The printed instructions explain how long to wait before reading the display. Students work in pairs so one person can hold the probe while the other writes the result. At the end of the session they photograph the worksheet for their report. A weak ceiling lamp can make the smaller labels difficult to read. Accurate copies must preserve decimal points and units as well as ordinary words. The supervisor compares unusual values with the paper record before approving the results.",
"The market office distributes a schedule to farmers who deliver produce before sunrise. It lists the entrance gate, unloading area, and expected arrival time for each vehicle. Drivers keep the sheet inside a folder beside the steering wheel. After a long journey they sometimes photograph the schedule under a small cabin light. The photograph must show both the names and the numbers clearly. A missing digit can send a delivery to the wrong building. Office staff check changes against the original list every morning. They also retain earlier copies to explain delays and correct invoices when the final quantities differ from the first estimate.",
"A music teacher prepares short printed instructions for students who borrow instruments. The sheet describes how to open the case, clean the mouthpiece, and report a missing part. Each paragraph has a small heading followed by a few sentences. Students often photograph the sheet after an evening rehearsal. Light from a desk lamp may be enough for the large heading but leave smaller text noisy. The teacher asks students to keep the paper until the instrument is returned. A useful digital copy should preserve every instruction without adding punctuation or joining separate words. The school stores the forms with the dates of each loan.",
"The coastal museum maintains a catalog of objects recovered from old fishing boats. Each description gives the material, approximate age, and place where the object was found. Researchers compare the printed catalog with handwritten field notes, but only the printed descriptions are included in this study. Photographs allow visiting students to review the material at home. Some pictures are taken in a storage room where the lights are deliberately dim. The catalog contains small numbers next to ordinary text. Staff verify uncertain readings before adding them to the public database. A reliable copy supports both historical research and the careful tracking of fragile objects.",
"A neighborhood kitchen prints a checklist for volunteers who prepare meals each Friday. The first section lists ingredients and the number of portions required. Later sections describe cleaning tasks and storage temperatures. The coordinator checks each delivery against the list before cooking begins. Volunteers sometimes photograph the sheet in a hallway with poor lighting. Small letters near the bottom can become hard to distinguish from random spots. The paper remains the authoritative record when a digital copy is unclear. Keeping names, quantities, and punctuation intact helps the next shift continue the work. Changes to the menu are recorded on a separate sheet with a new date.",
"The railway maintenance office posts instructions beside a cabinet of measuring tools. Workers sign a printed form when they remove an instrument and again when it is returned. Each row contains a tool code, date, and inspection result. During overnight work the cabinet is lit by a small portable lamp. A photograph of the form gives the next team a quick record of missing equipment. The image must retain narrow strokes and short labels. Staff compare questionable entries with the original before ordering replacements. Accurate records prevent unnecessary purchases and help locate a tool that has been moved to another section of the station.",
"A botanical garden keeps printed descriptions of plants in a small research greenhouse. The labels record the species, planting date, and preferred watering schedule. Visitors may photograph the descriptions for later reading. On cloudy afternoons the available light is low even when the text appears clear to a person nearby. Photographs can contain dark backgrounds and visible noise around thin characters. The garden staff maintain verified text for each description. They use those references to check the accuracy of digital records. Good results should preserve unfamiliar names as carefully as common words. The study keeps difficult examples rather than removing them after errors are discovered.",
"The repair shop issues a printed receipt for each bicycle brought in for service. It includes the owner's name, frame number, reported problem, and estimated completion date. Mechanics consult the receipt while inspecting brakes and wheels. A customer may take a quick picture in the dim entrance before leaving. Brightening the picture can make some letters easier to see, but it may also reveal noise. Staff check the final work against the original receipt. Every change in cost is recorded with a date and initials. Keeping a faithful digital copy helps resolve questions without requiring the customer to return to the shop immediately.",
"A local science club shares printed instructions for observing the night sky. Members read the sheets under weak lamps to protect their vision. The text explains where to point a small telescope and how to record the observation time. Photographs are useful when several people need the same instructions. Low illumination makes fine lettering and punctuation difficult for automatic recognition. The club keeps a clear reference copy for checking digital text. Members compare their records after the session and mark uncertain observations for another visit. Accurate instructions reduce confusion during a short period of clear weather and help new observers learn a consistent method of recording results."
]
CONDITIONS = [('normal', 1., 1.5, 0.), ('dim', .20, 2., 0.),
              ('very_dim', .06, 3., 0.), ('dim_high_noise', .20, 8., 0.),
              ('very_dim_high_noise', .06, 6., 0.), ('dim_shadow', .20, 2., .55)]


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def verify(out):
    out = Path(out)
    meta = json.loads((out/'generation.json').read_text())
    for relative, expected in meta['file_sha256'].items():
        if digest(out/relative) != expected:
            raise ValueError(f'dataset differs: {relative}')
    return meta


def generate(out, seed=253160, font_serif='/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf',
             font_sans='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError('Use --verify for an existing dataset or choose an empty --out')
    out.mkdir(parents=True, exist_ok=True)
    rows, pages = [], []
    for idx, passage in enumerate(PASSAGES):
        page = f'l1_p{idx+1:02d}'
        split = 'dev' if idx < 4 else 'holdout'
        size = [26,30,26,30,24,28,32,24,28,32][idx]
        fp = font_serif if idx % 2 == 0 else font_sans
        lines, coverage, font = render_page(passage, fp, size, width=1500, margin=70)
        ref = out/f'{page}.txt'
        ref.write_text('\n'.join(lines)+'\n')
        scene = np.stack([p+(i-p)*coverage for p,i in zip(PAPER_RGB, INK_RGB)], axis=-1)/255.
        h,w = coverage.shape
        yy,xx = np.mgrid[:h,:w]
        # Distinct page-specific geometry, determined before any OCR results.
        geom_rng = np.random.default_rng(seed+idx*100)
        cx = geom_rng.uniform(.35,.65)
        shape = 1/(1+np.exp((xx/(w-1)-cx)/.08))
        for ci, (condition, gain, read_sigma, shadow_strength) in enumerate(CONDITIONS):
            capture_seed = seed+idx*100+ci+1
            rng = np.random.default_rng(capture_seed)
            signal = scene*gain*(1-shadow_strength*shape[...,None])
            # Photon counts are generated in linear intensity; read noise in 8-bit units.
            rgb = rng.poisson(signal*4000)/4000 + rng.normal(0,read_sigma/255.,signal.shape)
            rgb = np.clip(np.rint(rgb*255),0,255).astype(np.uint8)
            image_id = f'{page}_{condition}'
            name = f'{image_id}.png'
            Image.fromarray(rgb).save(out/name)
            rows.append(dict(image_id=image_id,page_id=page,source='synthetic',condition=condition,
                split=split,image_path=name,transcript_path=ref.name,gain=gain,read_sigma=read_sigma,
                photon_scale=4000,shadow_strength=shadow_strength,seed=capture_seed,font_size=size,
                image_sha256=digest(out/name)))
        pages.append(dict(page_id=page,split=split,font=str(font),font_sha256=digest(font),
                          font_size=size,words=len(passage.split()),size=[w,h],shadow_center=float(cx)))
    for split in ['dev','holdout']:
        with (out/f'{split}.csv').open('w',newline='') as f:
            wr=csv.DictWriter(f,fieldnames=list(rows[0])); wr.writeheader()
            wr.writerows(r for r in rows if r['split']==split)
    meta=dict(seed=seed,pages=pages,conditions=CONDITIONS,
              model='linear RGB gain * smooth optional shadow -> Poisson(4000*signal)/4000 + Gaussian read noise -> uint8',
              limitations='Authored text; two fonts, flat uniform paper, no camera ISP/JPEG. Synthetic diagnostic only; not 24 real pages.',
              file_sha256={p.name:digest(p) for p in sorted(out.iterdir())})
    (out/'generation.json').write_text(json.dumps(meta,indent=2))
    print(f'Generated {len(rows)} images: 4 dev pages / 6 holdout pages in {out}')


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--out',default='data/synthetic/l1_v1')
    ap.add_argument('--seed',type=int,default=253160); ap.add_argument('--verify',action='store_true')
    ap.add_argument('--font-serif',default='/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf')
    ap.add_argument('--font-sans',default='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    a=ap.parse_args()
    if a.verify:
        verify(a.out); print('All dataset hashes match')
    else:
        generate(a.out,a.seed,a.font_serif,a.font_sans)

if __name__=='__main__': main()
