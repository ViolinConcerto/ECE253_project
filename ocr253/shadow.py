"""S1 shadow correction. Bako source-port attribution/license: third_party/bako.

The port follows the released algorithm, including its reference-field lookup
(which differs from the paper's nearest input RGB description). It is not a
bit-exact reproduction of the Windows/OpenCV 3 binary. See docs/s1/REFERENCE.md.
OpenCV is optional: existing B1/E1 imports do not require it.
"""
from __future__ import annotations

import threading
import numpy as np
from .prep import to_gray, to_uint8

_CV_LOCK = threading.RLock()


def _cv():
    import cv2
    return cv2


def _rgb(image):
    a = np.asarray(image)
    if a.ndim != 3 or a.shape[2] != 3 or min(a.shape[:2]) == 0:
        raise ValueError('expected nonempty H x W x 3 RGB')
    if not np.isfinite(a).all() or a.min() < 0 or a.max() > 255:
        raise ValueError('RGB must be finite and within [0,255]')
    return a.astype(np.float32)


def _odd(value, name, minimum=3):
    if int(value) != value or value < minimum or int(value) % 2 != 1:
        raise ValueError(f'{name} must be an odd integer >= {minimum}')
    return int(value)


def _cluster_background(samples, clusters, max_iters, em_eps, seed):
    """OpenCV diagonal GMM, k-means initialized, brightest RGB-sum mean."""
    cv = _cv()
    data = np.ascontiguousarray(samples, dtype=np.float32).reshape(-1, 3)
    if len(data) < clusters:
        raise ValueError('too few samples for GMM')
    # EM is singular on a completely uniform patch; the exact answer is known.
    if np.max(np.ptp(data, axis=0)) < 1e-5:
        return data[0].copy()
    cv.setRNGSeed(int(seed) % (2**31 - 1))
    model = cv.ml.EM_create()
    model.setClustersNumber(clusters)
    model.setCovarianceMatrixType(cv.ml.EM_COV_MAT_DIAGONAL)
    model.setTermCriteria((cv.TERM_CRITERIA_COUNT | cv.TERM_CRITERIA_EPS, max_iters, em_eps))
    ok, _, _, _ = model.trainEM(data)
    means = model.getMeans()
    if not ok or means is None or not np.isfinite(means).all():
        raise ValueError('GMM failed to produce finite means')
    return means[np.argmax(means.sum(axis=1))].astype(np.float32)


def bako_rgb(rgb, block_size=21, stride=20, clusters=3, local_samples=150,
             global_samples=1000, max_iters=100, em_eps=0.1, seed=253,
             epsilon=1e-6):
    """Return corrected RGB, alpha RGB map, and actual settings. No grayscale yet.

    Full blocks reuse a deterministic without-replacement sample pattern;
    clipped border blocks use all pixels, matching the released source.
    """
    a = _rgb(rgb)
    b = _odd(block_size, 'block_size')
    for val, name in [(stride, 'stride'), (clusters, 'clusters'),
                      (local_samples, 'local_samples'), (global_samples, 'global_samples'),
                      (max_iters, 'max_iters')]:
        if int(val) != val or val < 1:
            raise ValueError(f'{name} must be a positive integer')
    if stride >= b or local_samples > b*b or clusters > min(local_samples, global_samples):
        raise ValueError('require overlapping blocks and enough samples for all clusters')
    if not np.isfinite([em_eps, epsilon]).all() or em_eps <= 0 or epsilon <= 0:
        raise ValueError('em_eps and epsilon must be finite and positive')
    h, w = a.shape[:2]
    if min(h, w) < b:
        raise ValueError('image smaller than Bako block')
    cv = _cv()
    rng = np.random.default_rng(seed)
    indices = rng.choice(b*b, local_samples, replace=False)
    ys, xs = range(0, h, stride), range(0, w, stride)
    field = np.empty((len(ys), len(xs), 3), np.float32)
    # The shared runner is sequential. Lock RNG use so concurrent callers also
    # produce deterministic clusters; restore the caller's thread setting.
    with _CV_LOCK:
        threads = cv.getNumThreads()
        cv.setNumThreads(1)
        try:
            for iy, y in enumerate(ys):
                for ix, x in enumerate(xs):
                    patch = a[max(0,y-b//2):min(h,y+b//2+1),
                              max(0,x-b//2):min(w,x+b//2+1)].reshape(-1,3)
                    samples = patch[indices] if len(patch) == b*b else patch
                    field[iy, ix] = _cluster_background(samples, clusters, max_iters, em_eps,
                                                       seed + iy*len(xs) + ix)
            flat = a.reshape(-1,3)
            glob = flat[rng.choice(len(flat), min(global_samples,len(flat)), replace=False)]
            center = _cluster_background(glob, clusters, max_iters, em_eps, seed)
            ref_index = int(np.argmin(np.sum((flat - center)**2, axis=1)))
            field = cv.medianBlur(field, 3)
            field = cv.GaussianBlur(field, (3,3), 2.5, borderType=cv.BORDER_DEFAULT)
            local = cv.resize(field, (w,h), interpolation=cv.INTER_LANCZOS4)
        finally:
            cv.setNumThreads(threads)
    # Released NormalizeShadowMap uses the interpolated field at ref_index.
    reference = local.reshape(-1,3)[ref_index].copy()
    if np.any(reference <= epsilon):
        raise ValueError('nonpositive global background reference')
    alpha = np.maximum(local / reference, epsilon)
    corrected = np.clip(a / alpha, 0, 255)
    if not np.isfinite(corrected).all():
        raise ValueError('nonfinite correction')
    return corrected, alpha, {
        'algorithm': 'Bako released-source Python/OpenCV port', 'block_size': b,
        'stride': stride, 'overlap_pixels': b-stride, 'clusters': clusters,
        'local_samples': local_samples, 'global_samples': global_samples,
        'max_iters': max_iters, 'em_eps': em_eps, 'seed': seed,
        'reference_rgb': reference.tolist(), 'reference_index': ref_index,
        'median_kernel': 3, 'gaussian_kernel': 3, 'gaussian_sigma': 2.5,
        'resize': 'Lanczos4', 'epsilon': epsilon,
    }


def bako(rgb, **params):
    """Shared pipeline adapter; numerical/data failure falls back to Untreated."""
    _rgb(rgb)  # reject corrupt inputs instead of hiding them as successful OCR
    try:
        corrected, _, info = bako_rgb(rgb, **params)
        # Shared to_gray expects integer RGB; explicitly quantize RGB once.
        return to_gray(to_uint8(corrected)), {**info, 'applied': True}
    except (ValueError, RuntimeError, _cv().error) as exc:
        return to_gray(rgb), {'applied': False, 'fallback': str(exc), 'requested': params}


def sauvola_gray(gray, window=51, k=0.34):
    """Normalized [0,1], population std, R=0.5; reflect borders; white=255."""
    window = _odd(window, 'window')
    if not np.isfinite(k) or not 0 <= k <= 1:
        raise ValueError('k must be finite in [0,1]')
    g = np.asarray(gray, dtype=np.float64) / 255.0
    if g.ndim != 2 or g.size == 0 or not np.isfinite(g).all() or g.min()<0 or g.max()>1:
        raise ValueError('gray must be nonempty, finite, in [0,255]')
    cv = _cv()
    mean = cv.boxFilter(g, -1, (window,window), borderType=cv.BORDER_REFLECT_101)
    sq = cv.boxFilter(g*g, -1, (window,window), borderType=cv.BORDER_REFLECT_101)
    std = np.sqrt(np.maximum(sq-mean*mean, 0))
    threshold = mean * (1 + k * (std/0.5 - 1))
    # Equality is foreground, matching the usual threshold definition.
    return np.where(g > threshold, 255.0, 0.0).astype(np.float32)


def sauvola(rgb, window=51, k=0.34):
    return sauvola_gray(to_gray(rgb), window, k), {
        'window': window, 'k': k, 'R_normalized': 0.5,
        'border': 'reflect101', 'terminal': True, 'applied': True,
    }


def background_statistics(gray, tile=64, min_bg_frac=0.25, min_tiles=4, epsilon=1e-6):
    """Exclude coarse text + 3px edges. Full tiles only, matching shared policy.

    Same masking rule as noise.estimate_noise, implemented with spatial OpenCV
    Gaussian filtering to avoid an FFT per S1 estimate. Logs all valid medians.
    """
    g = np.asarray(gray,dtype=np.float64)
    if g.ndim!=2 or g.size==0 or not np.isfinite(g).all() or g.min()<0 or g.max()>255:
        raise ValueError('gray must be finite in [0,255]')
    if int(tile)!=tile or tile<4 or not 0.25<=min_bg_frac<=1 or min_tiles<4 or epsilon<=0:
        raise ValueError('invalid background tile policy')
    ny,nx=g.shape[0]//tile,g.shape[1]//tile
    if ny*nx==0:
        return {'v_B':None,'n_tiles':0,'n_tiles_total':0,'reason':'image smaller than one tile','tile_medians':[]}
    cv=_cv()
    s=cv.GaussianBlur(g,(13,13),2,borderType=cv.BORDER_REFLECT)
    core=s[:ny*tile,:nx*tile]
    blocks=core.reshape(ny,tile,nx,tile).transpose(0,2,1,3).reshape(ny,nx,-1)
    high=np.percentile(blocks,90,axis=2)
    delta=max(8., .1*float(np.percentile(s,95)-np.percentile(s,5)))
    text=np.zeros(g.shape,bool)
    text[:ny*tile,:nx*tile]=core < np.repeat(np.repeat(high,tile,0),tile,1)-delta
    from .noise import _dilate
    usable=~_dilate(text,3)
    medians=[]
    for y in range(ny):
        for x in range(nx):
            sl=np.s_[y*tile:(y+1)*tile,x*tile:(x+1)*tile]
            valid=usable[sl]
            if valid.mean()>=min_bg_frac:
                medians.append(float(np.median(g[sl][valid])))
    info={'n_tiles':len(medians),'n_tiles_total':ny*nx,'tile_medians':medians,
          'tile':tile,'min_bg_frac':min_bg_frac,'text_dilation':3,'delta':delta}
    if len(medians)<min_tiles:
        return {**info,'v_B':None,'reason':f'only {len(medians)} background tiles (< {min_tiles})'}
    q10,q90=np.percentile(medians,[10,90]); median=float(np.median(medians))
    return {**info,'v_B':float((q90-q10)/(median+epsilon)),
            'q10':float(q10),'q90':float(q90),'median':median}


def shadow_severity(rgb, **params):
    """Untreated diagnostic adapter; no enhancement, explicit stats in CSV."""
    g=to_gray(rgb)
    return g,background_statistics(g,**params)


def resolution_block(shape, base_block=41, reference_long_side=1600):
    if not np.isfinite([base_block,reference_long_side]).all() or base_block<=0 or reference_long_side<=0:
        raise ValueError('resolution rule parameters must be finite and positive')
    raw=base_block*max(shape[:2])/reference_long_side
    bounded=float(np.clip(raw,21,121))
    b=int(round((bounded-1)/2))*2+1
    return b,{'raw_block':raw,'block_bound_hit':raw<21 or raw>121,
              'base_block':base_block,'reference_long_side':reference_long_side}


def text_height(gray):
    """Median height of locally dark connected components, no transcript used.

    Local Sauvola w=51,k=.2 makes the estimator independent of candidate output
    windows. Connected components reject tiny noise and large shadow fragments.
    """
    cv=_cv(); foreground=(sauvola_gray(gray,51,.2)==0).astype(np.uint8)
    _,_,stats,_=cv.connectedComponentsWithStats(foreground,connectivity=8)
    keep=[]
    h,w=foreground.shape
    for x,y,cw,ch,area in stats[1:]:
        if 4<=ch<=min(150,h*.2) and 1<=cw<=min(150,w*.15) and area>=5 and .08<=cw/ch<=3:
            keep.append(int(ch))
    if len(keep)<8:
        return None,{'n_components':len(keep),'text_height_reason':'fewer than 8 plausible text components'}
    return float(np.median(keep)),{'n_components':len(keep)}


def adaptive_window(gray, factor=3.0):
    if not np.isfinite(factor) or factor<=0:
        raise ValueError('window factor must be positive and finite')
    height,info=text_height(gray)
    raw=51. if height is None else height*factor
    bounded=float(np.clip(raw,15,151)); window=int(round((bounded-1)/2))*2+1
    return window,{**info,'text_height':height,'window_raw':raw,'window':window,
                   'window_bound_hit':raw<15 or raw>151,'window_factor':factor,
                   'window_fallback':height is None}


def adaptive_sauvola(rgb, factor=3., k=.34):
    g=to_gray(rgb)
    window,info=adaptive_window(g,factor)
    return sauvola_gray(g,window,k),{**info,'k':k,'R_normalized':.5,'terminal':True,'applied':True}


def resolution_bako(rgb, base_block=41, reference_long_side=1600, **params):
    b,info=resolution_block(rgb.shape,base_block,reference_long_side)
    out,decision=bako(rgb,block_size=b,stride=b-1,**params)
    return out,{**info,**decision}


def gated_bako(rgb, tau_B, adaptive=False, block_size=41, base_block=41,
               reference_long_side=1600, **params):
    if not np.isfinite(tau_B) or tau_B<0:
        raise ValueError('tau_B must be nonnegative and finite')
    g=to_gray(rgb); stats=background_statistics(g)
    info={**stats,'tau_B':tau_B,'adaptive':adaptive}
    if stats['v_B'] is None:
        return g,{**info,'applied':False,'fallback':stats['reason']}
    if stats['v_B']<=tau_B:
        return g,{**info,'applied':False,'gate':'v_B <= tau_B'}
    try:
        if adaptive:
            out,decision=resolution_bako(rgb,base_block,reference_long_side,**params)
        else:
            out,decision=bako(rgb,block_size=block_size,stride=block_size-1,**params)
        return out,{**info,**decision,'gate':'v_B > tau_B'}
    except (ValueError,RuntimeError,_cv().error) as exc:
        return g,{**info,'applied':False,'fallback':str(exc)}
