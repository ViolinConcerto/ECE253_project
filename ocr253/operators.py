"""Six corrections and the frozen OCR-confidence PSF bank.

All first stages receive original RGB/native float gray. Only completed stage
outputs are quantized. Test-time selection receives no transcripts or CER.
"""

import cv2
import numpy as np
from .prep import to_gray, to_uint8
from .psf import convolve, gaussian_kernel, make_psf, wiener_prepare
from .shadow import bako, sauvola_gray

COMBOS = (
    "Untreated",
    "Gamma",
    "Bako",
    "Wiener",
    "Bako_Wiener",
    "Bako_Gamma",
    "Wiener_Gamma",
    "Full",
)


def apply(rgb, setting):
    gray = to_gray(rgb)
    mode = setting["mode"]
    if mode == "identity":
        return to_uint8(gray)
    if mode == "gamma":
        value = float(setting["gamma"])
        if not 0.25 <= value <= 1:
            raise ValueError("gamma must be in [.25,1]")
        output = 255 * (gray.astype(np.float64) / 255) ** value
    elif mode == "clahe_grid":
        return cv2.createCLAHE(float(setting["clip"]), tuple(setting["tiles"])).apply(
            to_uint8(gray)
        )
    elif mode == "bako":
        output = bako(
            rgb, block_size=setting["block"], stride=setting["block"] - 1, seed=253
        )
    elif mode == "sauvola":
        output = sauvola_gray(gray, window=setting["window"], k=setting["k"])
    elif mode == "unsharp":
        g = gray.astype(np.float64)
        output = g + float(setting["amount"]) * (
            g - convolve(g, gaussian_kernel(setting["sigma"]))
        )
    elif mode == "wiener":
        G, H, pad, shape = wiener_prepare(
            gray.astype(float) / 255, make_psf(setting["psf"])
        )
        denominator = np.maximum(np.abs(H) ** 2 + setting["K"], 1e-12)
        output = (
            np.fft.irfft2(np.conj(H) / denominator * G, s=shape)[pad:-pad, pad:-pad]
            * 255
        )
    else:
        raise ValueError(f"Unsupported current-experiment mode: {mode}")
    return to_uint8(output)


def highpass_std(pixels):
    gray = pixels.astype(np.float32)
    return float(np.std(gray - cv2.GaussianBlur(gray, (0, 0), 1)))


def bank_settings(policy):
    result = [dict(label="identity", mode="identity", family="identity")]
    result += [
        dict(
            label=f"disk_r{r}",
            mode="wiener",
            family="disk",
            K=policy["K_disk"],
            psf=dict(type="disk", radius=r),
        )
        for r in [3, 5]
    ]
    result += [
        dict(
            label=f"motion_l{length}_a{angle}",
            mode="wiener",
            family="motion",
            K=policy["K_motion"],
            psf=dict(type="motion", length=length, angle_deg=angle),
        )
        for angle in [0, 45, 90, 135]
        for length in [9, 15, 21]
    ]
    return result


def choose_candidate(candidates, policy):
    identity = next(c for c in candidates if c["setting"]["mode"] == "identity")
    eligible = [
        c
        for c in candidates
        if c is not identity
        and c["highpass_std"] / max(identity["highpass_std"], 1e-9)
        <= policy["ringing_ratio_max"]
    ]
    best = (
        max(eligible, key=lambda c: (c["confidence"], c["setting"]["label"]))
        if eligible
        else identity
    )
    return (
        best
        if best["confidence"] - identity["confidence"]
        >= policy["confidence_gain_threshold"]
        else identity
    )


def wiener_bank(rgb, policy, observe):
    """Select a deconvolution using image statistics and OCR confidence."""
    candidates = []
    for setting in bank_settings(policy):
        pixels = apply(rgb, setting)
        info = observe(pixels)
        candidates.append(
            dict(
                setting=setting,
                pixels=pixels,
                confidence=info["confidence"],
                highpass_std=highpass_std(pixels),
            )
        )
    chosen = choose_candidate(candidates, policy)
    return chosen["pixels"], {k: v for k, v in chosen.items() if k != "pixels"}


def pipeline_outputs(rgb, methods, observe):
    wiener, trace = wiener_bank(rgb, methods["WienerBank"], observe)
    native = {"Untreated": to_uint8(to_gray(rgb)), "Wiener": wiener}
    for method in ["Gamma", "Bako"]:
        native[method] = apply(rgb, methods[method])
    expand = lambda x: np.stack([x, x, x], -1)
    bw = apply(expand(native["Bako"]), trace["setting"])
    gamma = lambda x: apply(expand(x), methods["Gamma"])
    outputs = {
        **native,
        "Bako_Wiener": bw,
        "Bako_Gamma": gamma(native["Bako"]),
        "Wiener_Gamma": gamma(native["Wiener"]),
        "Full": gamma(bw),
    }
    return outputs, trace
