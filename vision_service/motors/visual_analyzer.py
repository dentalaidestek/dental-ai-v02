"""MOTOR 6 — GÖRSEL ANALİZ MOTORU (v1)

"Bulguları en ince ayrıntısına kadar bilen, görselden analiz edip örneklerle
kıyaslayan" motor: her bulgu bölgesini (crop) bilinen görünüm şekli (varyant)
profilleriyle karşılaştırır ve kanıt ekler.

Katı kurallar (pipeline fusion_policy ile uyumlu):
- Bu motor ASLA bulgunun güven skorunu değiştirmez, eklemez, ortalamasını almaz.
- Sadece `visual_evidence` metadata ekler: en iyi varyant eşleşmesi, varyant
  skorları, özellik profili, görünmeyen benzerler (lookalike) uyarısı.
- Görsel kanıt kullanıcıya "varyant benzerliği" olarak sunulur; tanı iddiası
  değildir.
"""
from __future__ import annotations

import math
from pathlib import Path

from vision_service.cv_signals import clip_bbox, line_score, load_gray, patch_stats
from vision_service.motors.visual_variants import VARIANT_LIBRARY

ANALYZER_VERSION = "visual_analyzer_v1"


def _cv2():
    try:
        import cv2
        import numpy as np
        return cv2, np
    except Exception:
        return None, None


def extract_crop_features(gray, bbox, tooth=None) -> dict:
    """Bulgu bölgesinden sayısal görsel özellikler çıkarır (0-1 normalize)."""
    cv2, np = _cv2()
    if gray is None or np is None or not bbox or len(bbox) != 4:
        return {}
    h, w = gray.shape[:2]
    clipped = clip_bbox(bbox, w, h)
    if not clipped:
        return {}
    x1, y1, x2, y2 = clipped
    if (x2 - x1) < 6 or (y2 - y1) < 6:
        return {}
    patch = gray[y1:y2, x1:x2].astype("float32")

    stats = patch_stats(gray, bbox)
    if not stats:
        return {}

    # Kontrast: p90-p10, 255'e normalize
    contrast = min(1.0, max(0.0, (stats["p90"] - stats["p10"]) / 255.0))

    # Kenar keskinliği: ortalama gradyan büyüklüğü
    gy, gx = np.gradient(patch)
    grad_mag = float(np.hypot(gx, gy).mean()) / 128.0
    edge_sharpness = min(1.0, max(0.0, grad_mag))

    # Border kontrastı: iç komponent ile çevre halka farkı
    border_contrast = 0.0
    inner_mean = stats["p50"]
    ring_w = max(3, int(min(x2 - x1, y2 - y1) * 0.35))
    rx1, ry1 = max(0, x1 - ring_w), max(0, y1 - ring_w)
    rx2, ry2 = min(w, x2 + ring_w), min(h, y2 + ring_w)
    if (rx2 - rx1) > (x2 - x1) + 4 and (ry2 - ry1) > (y2 - y1) + 4:
        ring = gray[ry1:ry2, rx1:rx2].astype("float32")
        ring_mean = float(ring.mean())
        border_contrast = min(1.0, max(0.0, abs(ring_mean - inner_mean) / 128.0))

    # Dairesellik: en büyük karanlık/açık komponentin bbox doldurma oranı
    circularity = 0.0
    try:
        p10, p90 = stats["p10"], stats["p90"]
        if stats["dark_fraction"] >= stats["bright_fraction"]:
            mask = (patch <= (p10 + 0.25 * (stats["p50"] - p10) if stats["p50"] > p10 else p10)).astype("uint8")
        else:
            mask = (patch >= stats["p90"]).astype("uint8")
        if mask.sum() >= 12:
            ys, xs = np.nonzero(mask)
            bw = float(xs.max() - xs.min() + 1)
            bh = float(ys.max() - ys.min() + 1)
            fill = float(mask.sum()) / max(1.0, bw * bh)
            # dairesel doldurma ~ pi/4 ≈ 0.785; fill'i 0.785'e göre ölçekle
            circularity = min(1.0, max(0.0, fill / 0.785))
    except Exception:
        circularity = 0.0

    # Linearite: Hough hat skoru (post/fracture/wire pattern'leri için)
    linearity = line_score(gray, bbox)

    # Doku entropisi (0-8 -> 0-1)
    hist = cv2.calcHist([gray[y1:y2, x1:x2]], [0], None, [64], [0, 256]).ravel()
    p = hist / max(1.0, float(hist.sum()))
    entropy = -float(sum(pv * math.log2(pv) for pv in p if pv > 0)) / 6.0
    texture_entropy = min(1.0, max(0.0, entropy))

    # Boy oranı: diş genişliğine göre
    size_ratio = 0.5
    if tooth and tooth.get("bbox") and len(tooth["bbox"]) == 4:
        tooth_w = max(1.0, float(tooth["bbox"][2]) - float(tooth["bbox"][0]))
        size_ratio = min(1.0, max(0.0, (x2 - x1) / tooth_w))

    return {
        "dark_fraction": stats["dark_fraction"],
        "bright_fraction": stats["bright_fraction"],
        "contrast": contrast,
        "border_contrast": border_contrast,
        "circularity": circularity,
        "linearity": linearity,
        "size_ratio": size_ratio,
        "edge_sharpness": edge_sharpness,
        "texture_entropy": texture_entropy,
    }


def _soft_hit(value: float, lo: float, hi: float, margin: float = 0.12) -> float:
    """Aralık içi=1.0; marjin içine kadar lineer 0.5'e düşer; dışında 0."""
    if lo <= value <= hi:
        return 1.0
    span = max(1e-6, hi - lo)
    excess = (lo - value) if value < lo else (value - hi)
    if excess > margin * span:
        return 0.0
    return max(0.0, 0.5 - 0.5 * (excess / (margin * span)))


def match_variant(features: dict, profile: dict) -> float:
    """Varyant profili ile özellikler arasındaki yumuşak eşleşme skoru (0-1)."""
    tested = 0
    total = 0.0
    for key, value in profile.items():
        if key == "density":
            tested += 1
            continue  # density bilgi amaçlı; sayısal eşleşme alttan gelir
        feats = features.get(key)
        if feats is None or not isinstance(value, tuple) or len(value) != 2:
            continue
        tested += 1
        total += _soft_hit(float(feats), float(value[0]), float(value[1]))
    if tested == 0:
        return 0.5  # profilsiz varyant: nötr skor, sıralama en sonda
    return total / tested


def analyze_finding(gray, finding: dict, tooth=None) -> dict:
    """Tek bulgu için görsel kanıt üretir. Güven skoruna asla dokunmaz."""
    code = str(finding.get("finding_code") or "").upper()
    entry = VARIANT_LIBRARY.get(code)
    if entry is None or not entry.get("variants"):
        return {}
    bbox = finding.get("bbox") or []
    if not bbox or len(bbox) != 4:
        return {}
    features = extract_crop_features(gray, bbox, tooth=tooth)
    if not features:
        return {}
    scored = []
    for variant in entry["variants"]:
        score = match_variant(features, variant.get("profile", {}))
        scored.append({
            "variant_id": variant["variant_id"],
            "name_tr": variant["name_tr"],
            "match": round(score, 3),
        })
    scored.sort(key=lambda x: (x["match"], x["variant_id"]), reverse=True)
    best = scored[0]
    best_variant = next(v for v in entry["variants"] if v["variant_id"] == best["variant_id"])
    evidence = {
        "analyzer_version": ANALYZER_VERSION,
        "features": {k: round(v, 3) for k, v in features.items()},
        "best_variant": {"variant_id": best["variant_id"], "name_tr": best["name_tr"], "match": best["match"]},
        "variant_scores": scored[:3],
        "exemplar_tr": (best_variant.get("exemplars_tr") or [None])[0],
        "lookalikes_tr": best_variant.get("lookalikes_tr") or [],
        "note_tr": (
            f"Görsel analiz: '{best['name_tr']}' görünüm şekli en benzer (benzerlik {best['match']:.2f}). "
            "Bu bir varyant benzerlik notudur, tanı değildir."
        ),
    }
    return evidence


def analyze_findings(image_path: str, findings: list[dict], teeth: list[dict]) -> list[dict]:
    """Tüm bulgular için görsel kanıt üretir; bulguların kendisini değiştirmez."""
    gray = load_gray(image_path)
    if gray is None:
        return []
    teeth_by_fdi = {str(t.get("fdi")): t for t in teeth if t.get("fdi")}
    results = []
    for finding in findings:
        code = str(finding.get("finding_code") or "").upper()
        if code not in VARIANT_LIBRARY:
            continue
        tooth = teeth_by_fdi.get(str(finding.get("fdi"))) if finding.get("fdi") else None
        evidence = analyze_finding(gray, finding, tooth=tooth)
        if evidence:
            results.append({
                "finding_code": code,
                "fdi": finding.get("fdi"),
                "bbox": list(finding.get("bbox") or []),
                "visual_evidence": evidence,
            })
    return results
