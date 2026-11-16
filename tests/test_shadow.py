import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
try:
    import cv2
except ImportError:
    cv2 = None
from ocr253.shadow import bako, bako_rgb, sauvola_gray, sauvola
from ocr253.prep import to_gray

@unittest.skipUnless(cv2, 'optional S1 OpenCV dependency missing')
class TestFixedShadow(unittest.TestCase):
    def test_bako_deterministic_finite_range_and_color(self):
        rgb=np.random.default_rng(8).integers(70,240,(63,79,3),dtype=np.uint8)
        a,alpha,info=bako_rgb(rgb,block_size=21,stride=20,seed=4)
        b,_,_=bako_rgb(rgb,block_size=21,stride=20,seed=4)
        np.testing.assert_array_equal(a,b)
        self.assertEqual(a.shape,rgb.shape)
        self.assertTrue(np.isfinite(alpha).all()); self.assertTrue((alpha>0).all())
        self.assertGreaterEqual(a.min(),0); self.assertLessEqual(a.max(),255)
        self.assertEqual(info['reference_rgb'].__len__(),3)

    def test_uniform_rgb_and_black_failure(self):
        rgb=np.full((60,80,3),[230,210,190],dtype=np.uint8)
        a,_,_=bako_rgb(rgb)
        np.testing.assert_allclose(a,rgb,atol=.001)
        out,info=bako(np.zeros_like(rgb))
        self.assertFalse(info['applied']); self.assertIn('reference',info['fallback'])
        self.assertTrue(np.isfinite(out).all())

    def test_too_small_and_bad_parameters_fallback(self):
        rgb=np.full((10,15,3),220,dtype=np.uint8)
        out,info=bako(rgb)
        np.testing.assert_array_equal(out,to_gray(rgb)); self.assertIn('smaller',info['fallback'])
        with self.assertRaises(ValueError): bako_rgb(np.zeros((40,40,3)),stride=25)
        with self.assertRaises(ValueError): bako_rgb(np.zeros((40,40,3)),block_size=20)
        with self.assertRaises(ValueError): bako(np.full((30,30,3),np.nan))

    def test_sauvola_matches_direct_reflected_formula(self):
        g=np.random.default_rng(4).uniform(0,255,(13,17))
        win=7; k=.34; norm=g/255; p=np.pad(norm,win//2,mode='reflect')
        expected=np.zeros(g.shape)
        for y,x in np.ndindex(g.shape):
            tile=p[y:y+win,x:x+win]; t=tile.mean()*(1+k*(tile.std()/.5-1))
            expected[y,x]=255 if norm[y,x]>t else 0
        np.testing.assert_array_equal(sauvola_gray(g,win,k),expected)

    def test_sauvola_polarity_and_bounds(self):
        g=np.full((40,50),240.); g[15:25,20:24]=20
        out=sauvola_gray(g,31,.2)
        self.assertEqual(out[20,21],0); self.assertEqual(out[0,0],255)
        self.assertEqual(set(np.unique(out)),{0.,255.})
        for window,k in [(20,.2),(31,-1),(31,float('nan'))]:
            with self.assertRaises(ValueError): sauvola_gray(g,window,k)
        # A window may exceed the image size; reflect borders still work.
        self.assertTrue(np.isfinite(sauvola_gray(g[:2,:2],51)).all())

    def test_shared_pipeline_s1_registration_and_info(self):
        from ocr253.run import main
        with tempfile.TemporaryDirectory() as t:
            d=Path(t); rgb=np.full((60,80,3),230,dtype=np.uint8); rgb[20:30,20:30]=30
            Image.fromarray(rgb).save(d/'image.png'); (d/'ref.txt').write_text('test')
            (d/'methods.json').write_text(json.dumps({'methods':[
                {'label':'bako','method':'s1_bako','params':{}},
                {'label':'sauvola','method':'s1_sauvola','params':{}}]}))
            code=main(['--image',str(d/'image.png'),'--ref',str(d/'ref.txt'),
                       '--methods-config',str(d/'methods.json'),'--out',str(d/'out'),'--no-ocr'])
            self.assertEqual(code,0)
            with (d/'out/results.csv').open() as f: rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r['status']=='ocr_not_run' for r in rows))
            self.assertTrue(json.loads(rows[1]['method_info'])['terminal'])


@unittest.skipUnless(cv2, 'optional S1 OpenCV dependency missing')
class TestAdaptiveShadow(unittest.TestCase):
    def test_background_statistic_formula_and_text_exclusion(self):
        from ocr253.shadow import background_statistics
        g=np.repeat(np.linspace(90,240,256)[None,:],256,axis=0)
        g[::16,20:220]=15
        info=background_statistics(g)
        med=np.array(info['tile_medians'])
        self.assertGreaterEqual(info['n_tiles'],4)
        self.assertAlmostEqual(info['v_B'],(np.percentile(med,90)-np.percentile(med,10))/(np.median(med)+1e-6))
        self.assertGreater(med.min(),60)
        flat=background_statistics(np.full((256,256),210.))
        self.assertEqual(flat['v_B'],0)

    def test_fewer_than_four_valid_tiles(self):
        from ocr253.shadow import background_statistics,gated_bako
        info=background_statistics(np.full((64,128),220.))
        self.assertIsNone(info['v_B']); self.assertEqual(info['n_tiles'],2)
        rgb=np.full((64,128,3),220,dtype=np.uint8)
        for adaptive in [False,True]:
            out,decision=gated_bako(rgb,.1,adaptive=adaptive)
            self.assertFalse(decision['applied']); self.assertIn('fallback',decision)
            np.testing.assert_array_equal(out,to_gray(rgb))

    def test_strict_gate_and_shared_threshold(self):
        from ocr253.shadow import gated_bako
        rgb=np.full((256,256,3),220,dtype=np.uint8)
        with patch('ocr253.shadow.background_statistics',return_value={'v_B':.1,'n_tiles':16}):
            for adaptive in [False,True]:
                out,info=gated_bako(rgb,.1,adaptive=adaptive)
                self.assertFalse(info['applied'])
        with patch('ocr253.shadow.background_statistics',return_value={'v_B':.11,'n_tiles':16}):
            with patch('ocr253.shadow.bako',return_value=(to_gray(rgb),{'applied':True})) as fn:
                gated_bako(rgb,.1); self.assertEqual(fn.call_count,1)
        with self.assertRaises(ValueError): gated_bako(rgb,float('nan'))

    def test_parameter_bounds_text_height_and_missing_components(self):
        from ocr253.shadow import resolution_block,adaptive_window,text_height
        self.assertEqual(resolution_block((10,20,3),41)[0],21)
        self.assertEqual(resolution_block((10000,20000,3),41)[0],121)
        self.assertEqual(resolution_block((800,1600,3),41)[0],41)
        g=np.full((256,256),230.)
        for i in range(20):
            y=10+(i//10)*50; x=10+(i%10)*23; g[y:y+20,x:x+8]=20
        height,info=text_height(g); self.assertEqual(height,20)
        win,info=adaptive_window(g,3); self.assertEqual(win,61)
        self.assertEqual(adaptive_window(g,100)[0],151)
        win,info=adaptive_window(np.full((80,90),230.)); self.assertEqual(win,51)
        self.assertTrue(info['window_fallback'])
        with self.assertRaises(ValueError): adaptive_window(g,-2)

    def test_processing_failure_returns_untreated_with_reason(self):
        from ocr253.shadow import gated_bako
        rgb=np.full((256,256,3),220,dtype=np.uint8)
        with patch('ocr253.shadow.background_statistics',return_value={'v_B':.5,'n_tiles':16}):
            with patch('ocr253.shadow.bako',side_effect=RuntimeError('injected failure')):
                out,info=gated_bako(rgb,.1)
                np.testing.assert_array_equal(out,to_gray(rgb)); self.assertEqual(info['fallback'],'injected failure')

class TestDevelopmentSelection(unittest.TestCase):
    def test_rejects_holdout_and_uses_equal_page_mean(self):
        from ocr253.shadow_experiment import choose_fixed,page_mean
        rows=[dict(page_id='a',cer=.2),dict(page_id='a',cer=.4),dict(page_id='b',cer=.9)]
        self.assertAlmostEqual(page_mean(rows),.6)
        with self.assertRaises(ValueError): choose_fixed([dict(split='holdout')],[])

    def test_clean_constraint_and_identity_fallback(self):
        from ocr253.shadow_experiment import choose_fixed
        rows=[]
        for method,values in [('untreated',[.0,.5]),('bad',[.01,.0]),('good',[.001,.1])]:
            for i,value in enumerate(values):
                rows.append(dict(split='dev',page_id='p',image_id=str(i),condition=['normal','strong_shadow'][i],method_label=method,cer=value))
        winner,_=choose_fixed(rows,['bad','good']); self.assertEqual(winner,'good')
        winner,_=choose_fixed(rows,['bad']); self.assertEqual(winner,'untreated')

class TestShadowAnalysis(unittest.TestCase):
    def test_exact_character_alignment_and_page_bootstrap(self):
        from ocr253.shadow_analysis import character_alignment,bootstrap_pairs
        from ocr253.metrics import edit_distance
        a,b='A small map.','A smal1 maps'
        self.assertEqual(len(character_alignment(a,b)),edit_distance(a,b))
        rows=[]
        for page in range(5):
            for condition in ['normal','strong_shadow']:
                for label,edits in [('untreated',20),('fixed',10),('adaptive',0)]:
                    rows.append(dict(page_id=f'p{page}',image_id=f'p{page}_{condition}',
                        split='holdout',condition=condition,method_label=label,cer=edits/100,
                        char_edits=str(edits),ref_chars='100'))
        output=bootstrap_pairs(rows,'fixed',seed=8,n=200)
        r=next(r for r in output if r['method']=='adaptive' and r['baseline']=='untreated' and r['condition']=='all')
        self.assertEqual(r['n_pages'],5)
        self.assertAlmostEqual(r['page_delta_cer_pp'],-20)
        self.assertAlmostEqual(r['pooled_ci95_low_pp'],-20)
        self.assertAlmostEqual(r['pooled_ci95_high_pp'],-20)

class TestTimingResume(unittest.TestCase):
    def test_checkpoint_resume_preserves_all_image_method_pairs(self):
        from ocr253.shadow_analysis import benchmark
        with tempfile.TemporaryDirectory() as t:
            d=Path(t)
            for i in range(2):Image.fromarray(np.full((20,30,3),200+i,dtype=np.uint8)).save(d/f'{i}.png')
            with (d/'manifest.csv').open('w',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=['image_id','page_id','condition','image_path'])
                writer.writeheader()
                writer.writerows(dict(image_id=str(i),page_id='p',condition='normal',image_path=f'{i}.png') for i in range(2))
            (d/'config.json').write_text(json.dumps({'methods':[dict(label='untreated',method='untreated',params={})]}))
            benchmark(d/'manifest.csv',d/'config.json',d/'out',max_images=1)
            self.assertFalse((d/'out/timing_per_image.csv').exists())
            benchmark(d/'manifest.csv',d/'config.json',d/'out',max_images=1)
            with (d/'out/timing_per_image.csv').open() as f:rows=list(csv.DictReader(f))
            self.assertEqual([r['image_id'] for r in rows],['0','1'])
            self.assertTrue(all(len(json.loads(r['cpu_samples']))==3 for r in rows))

if __name__=='__main__': unittest.main()
