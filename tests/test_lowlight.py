import csv
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from ocr253.lowlight import (gamma, gamma_from_background, clip_from_noise, background_stats,
                            clahe, adaptive_gamma, l1_system)
from ocr253.lowlight_experiment import select
from ocr253.lowlight_synth import verify
from ocr253.prep import to_gray, to_uint8
try:
    import cv2
except ImportError:
    cv2=None

class TestGammaMath(unittest.TestCase):
    def test_identity_and_formula(self):
        rgb=np.random.default_rng(253).integers(0,256,(15,17,3),dtype=np.uint8)
        np.testing.assert_allclose(gamma(rgb,1),to_gray(rgb),atol=1e-5)
        np.testing.assert_allclose(gamma(rgb,.5),np.sqrt(to_gray(rgb)/255.)*255,rtol=1e-6)
    def test_monotone_endpoints_and_rejection(self):
        rgb=np.repeat(np.arange(256,dtype=np.uint8)[None,:,None],3,axis=2)
        out=gamma(rgb,.25)[0]
        self.assertEqual(out[0],0);self.assertEqual(out[-1],255)
        self.assertTrue(np.all(np.diff(out)>0))
        for g in [0,1.2,np.nan]:
            with self.assertRaises(ValueError):gamma(rgb,g)
    def test_target_mapping_and_bounds(self):
        g,raw=gamma_from_background(51,.6)
        self.assertAlmostEqual((51/255)**g,.6)
        self.assertEqual(gamma_from_background(1,.9)[0],.25)
        self.assertEqual(gamma_from_background(250,.8)[0],1)
    def test_noise_monotonicity_bounds(self):
        vals=[clip_from_noise(s,4,6) for s in [0,1,3,6,30]]
        self.assertEqual(vals[0],4);self.assertEqual(vals[-1],1)
        self.assertTrue(all(a>=b for a,b in zip(vals,vals[1:])))

@unittest.skipUnless(cv2,'L1 OpenCV dependency missing')
class TestLowlightMethods(unittest.TestCase):
    def page(self):
        g=np.full((384,512),220,dtype=np.uint8)
        for y in range(50,330,40):
            for x in range(40,450,30):g[y:y+20,x:x+5]=30
        return np.repeat(g[...,None],3,axis=2)
    def test_background_excludes_text(self):
        s=background_stats(to_gray(self.page()))
        self.assertEqual(s['background'],220)
        self.assertGreater(s['gap'],50);self.assertGreaterEqual(s['n_tiles'],4)
    def test_fallback_for_small_and_blank(self):
        for rgb in [np.zeros((15,15,3),np.uint8),np.full((256,256,3),200,np.uint8)]:
            out,info=adaptive_gamma(rgb,.9)
            np.testing.assert_array_equal(out,to_gray(rgb))
            self.assertFalse(info['applied']);self.assertIn('fallback',info)
    def test_clahe_matches_opencv(self):
        rgb=self.page()
        expected=cv2.createCLAHE(2,(8,8)).apply(to_uint8(to_gray(rgb)))
        np.testing.assert_array_equal(clahe(rgb,2),expected)
    def test_matched_gate_same_decision(self):
        rgb=self.page()
        params=dict(operator='gamma',fixed_params={'gamma':.7},adaptive_params={'target':.9},gate_background=200,gate_gap=50)
        a,ia=l1_system(rgb,policy='gated',**params)
        b,ib=l1_system(rgb,policy='adaptive',**params)
        self.assertFalse(ia['applied']);self.assertFalse(ib['applied'])
        np.testing.assert_array_equal(a,b)
        dark=(rgb*.2).astype(np.uint8)
        for p in ['gated','adaptive']:
            _,i=l1_system(dark,policy=p,**params)
            self.assertTrue(i['applied'])
    def test_unsupported_background_falls_back_for_fixed(self):
        rgb=np.zeros((8,8,3),np.uint8)
        out,i=l1_system(rgb,'fixed','gamma',{'gamma':.5},{'target':.9},200,50)
        self.assertFalse(i['applied']);self.assertIn('fallback',i)

class TestSelectionIsolation(unittest.TestCase):
    def rows(self):
        return [dict(split='dev',status='ok',image_id=p,page_id=p,condition='normal',
                 method_label=label,char_edits=str(edits),ref_chars='1000')
                for label,edits in [('untreated',0),('good',4),('bad',6)] for p in ['p1','p2']]
    def test_clean_constraint_and_identity(self):
        win,a=select(self.rows(),['bad','good']);self.assertEqual(win,'good')
        self.assertFalse(a[0]['eligible'])
        self.assertEqual(select(self.rows(),['bad'])[0],'untreated')
    def test_reject_holdout_and_unpaired(self):
        rows=self.rows();rows[0]['split']='holdout'
        with self.assertRaises(ValueError):select(rows,['good'])
        rows=self.rows()[:-1]
        with self.assertRaises(ValueError):select(rows,['bad'])
    def test_dataset_tampering_is_detected(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'x.txt').write_text('original')
            (p/'generation.json').write_text(json.dumps({'file_sha256':{'x.txt':hashlib.sha256(b'original').hexdigest()}}))
            verify(p);(p/'x.txt').write_text('changed')
            with self.assertRaises(ValueError):verify(p)

if __name__=='__main__':unittest.main()
