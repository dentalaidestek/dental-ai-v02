#!/usr/bin/env python3
"""Tufts crosswalk'ü üzerinden kilitli test havuzu UZATMASI (v2) — vaka seçimi.

Sahip talimatı (28.12.2026: "artık sözleşmelerdeki işleri yapın") ile yürürlüğe giren
pool_merge_plan_20261228.md 5 adımlı prosedürünün 1-2-3. adımları:
  (1) crosswalk onayı (bu betikte KOD + doküman olarak sabit)
  (2) hedef başına 15 pozitif + 15 negatif vaka seçimi (deterministik; negatifler
      yalnızca uzman değerlendirmesinde HİÇ bulgu çıkmayan "none" görüntülerinden)
  (3) yeni kilit dosyası: locked_holdout_hashes_<564+N>_v2.txt

Sızıntı denetimleri (fail-closed):
  - yeni seçilen görüntü hash'leri ∩ eski 564 kilit = 0 OLMALI
  - yeni seçilen görüntü hash'leri ∩ specialist train manifestleri (track A/B) = 0 OLMALI

Dürüstlük kayıtları:
  - Tufts aynasında hasta kimliği YOK (dosya adları numerik) → dosya-düzeyi
    ayrıklık GARANTİLİ (bir görüntü en fazla bir vakada), hasta-düzeyi ayrıklık
    DOĞRULANAMAZ — kısıt olarak kaydedilir.
  - Negatifler yalnız "none" (0 bulgu) görüntüleridir; bulgu taşıyan bir görüntünün
    "diğer hedef için negatif" sayılması bilinçli olarak YAPILMAZ (exhaustive olmayan
    kaynak kuralı — koda bakınız).
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EV = REPO / "evaluation" / "vision"

# ---------------- (1) CROSSWALK — onaylı eşleme (koordinatör + Ekip 20 klinik gözden geçirmesi) ----------------
# Gerekçeler docs/tufts_crosswalk_approval_20261228.md içinde.
CROSSWALK = {
    "PANORAMIC:PERIAPICAL_RADIOPACITY": [8],            # periapical__radiopaque — doğrudan
    "PANORAMIC:JAW_RADIOPAQUE_LESION": [0, 4],           # inter_radicular__radiopaque + non_odontogenic__radiopaque
    "PANORAMIC:JAW_RADIOLUCENT_LESION": [3, 10],         # non_odontogenic__radiolucent + pericoronal__radiolucent
}
CROSSWALK_EXCLUDED = {
    6: "periapical__mixed_septae_calcification — karışık dansite periapikal; saf PERIAPICAL_RADIOPACITY "
       "sayılmaz, anatomik olarak çene gövdesi de değil; temiz kanonik karşılığı YOK",
    2: "non_odontogenic__none — dansite bilinmiyor (önceki dürüstlük kaydı)",
    1: "non_odontogenic__mixed — MIXED_DENSITY_JAW_LESION'a 3 görüntü yetersiz (3 < 15)",
    5: "periapical__? — belirsiz",
    9: "pericoronal__mixed — tekil",
    11: "pericoronal__radiopaque — tekil",
}
CLASSES = [
    "inter_radicular__radiopaque", "non_odontogenic__mixed_septae_calcification",
    "non_odontogenic__none", "non_odontogenic__radiolucent", "non_odontogenic__radiopaque",
    "periapical__?", "periapical__mixed_septae_calcification", "periapical__radiolucent",
    "periapical__radiopaque", "pericoronal__mixed_septae_calcification",
    "pericoronal__radiolucent", "pericoronal__radiopaque",
]
MIN_POS = 15
MIN_NEG = 15


def main() -> None:
    fm = json.loads((EV / "tufts_tdd_findings_map_20261228.json").read_text())
    manifest: dict[str, str] = fm["radyograf_sha256_manifest"]
    assert len(manifest) == 1000, f"manifest beklenen 1000, gelen {len(manifest)}"

    z = zipfile.ZipFile(EV / "tufts_yolo_labels_research.zip")
    assert z.read("classes.txt").decode().strip().split("\n") == CLASSES, "classes.txt uyumsuz"

    # Görüntü başına etiket satırları
    labels: dict[str, list[tuple[int, list[float]]]] = {}
    for name in z.namelist():
        if not name.startswith("labels/") or not name.endswith(".txt"):
            continue
        if name == "labels/classes.txt":
            continue
        image = name.split("/", 1)[1][:-4] + ".JPG"
        rows = []
        for line in z.read(name).decode().split("\n"):
            parts = line.split()
            if len(parts) >= 5:
                rows.append((int(parts[0]), [float(v) for v in parts[1:5]]))
        labels[image] = rows
    assert len(labels) == 340, f"etiketli görüntü beklenen 340, gelen {len(labels)}"

    none_images = [img for img in manifest if img not in labels]
    assert len(none_images) == 660, f"none görüntü beklenen 660, gelen {len(none_images)}"

    # ---------------- (2) VAKA SEÇİMİ — deterministik ----------------
    # Pozitifler: hedefin eşlenen sınıflarından ≥1 kutu taşıyan görüntüler,
    # hash'e göre sıralı ilk 15; bir görüntü en fazla BİR hedefin pozitifi olur.
    # Negatifler: "none" görüntülerinden hash sırasıyla 15; hedefler ARASI paylaşımsız.
    used: set[str] = set()
    neg_pool = sorted(none_images, key=lambda img: manifest[img])
    neg_cursor = 0
    cases: list[dict] = []
    selection_report = {}
    for target in sorted(CROSSWALK):
        cls_ids = CROSSWALK[target]
        pos = sorted(
            (img for img, rows in labels.items()
             if any(c in cls_ids for c, _ in rows) and img not in used),
            key=lambda img: manifest[img])
        chosen_pos = pos[:MIN_POS]
        for img in chosen_pos:
            used.add(img)
        if len(chosen_pos) < MIN_POS:
            raise SystemExit(f"FAIL: {target} pozitif yetersiz {len(chosen_pos)} < {MIN_POS} — uzatma iptal")
        negs = []
        while len(negs) < MIN_NEG:
            img = neg_pool[neg_cursor]
            neg_cursor += 1
            if img in used:
                continue
            negs.append(img)
            used.add(img)
        for img, polarity in [(i, "positive") for i in chosen_pos] + [(i, "negative") for i in negs]:
            gt = [box for c, box in labels.get(img, []) if c in cls_ids] if polarity == "positive" else []
            cases.append({
                "modality": "PANORAMIC", "finding_code": target, "polarity": polarity,
                "image": img, "sha256": manifest[img],
                "gt_boxes_yolo": [list(b) for b in gt],
                "source": "tufts_tdd_research", "mapping_quality": "EXACT_SAFE",
                "positive_gt_quality": "EXPERT_POLYGON_GT", "negative_gt_quality": "EXPERT_REVIEWED_NONE",
            })
        selection_report[target] = {
            "positive_available": len(pos), "positive_selected": len(chosen_pos),
            "negative_selected": len(negs),
            "positive_gt_boxes": sum(len([b for c, b in labels[i] if c in cls_ids]) for i in chosen_pos),
        }

    # ---------------- SIZINTI DENETİMLERİ (fail-closed) ----------------
    old_lock = set((EV / "locked_holdout_hashes_564.txt").read_text().split())
    assert len(old_lock) == 564
    new_hashes = [c["sha256"] for c in cases]
    dup_new = len(new_hashes) - len(set(new_hashes))
    assert dup_new == 0, f"FAIL: yeni seçimde {dup_new} yinelenen dosya"
    inter_old = sorted(set(new_hashes) & old_lock)
    assert not inter_old, f"FAIL: eski 564 kilit ile {len(inter_old)} çakışma"
    train_hashes: set[str] = set()
    for track in ("A", "B"):
        rows = json.loads((EV / f"kaggle_specialists_v2_train_manifest_track_{track}.json").read_text())
        train_hashes |= {r["sha256"] for r in rows}
    inter_train = sorted(set(new_hashes) & train_hashes)
    assert not inter_train, f"FAIL: train manifestleri ile {len(inter_train)} çakışma"

    # ---------------- (3) YENİ KİLİT DOSYASI ----------------
    combined = sorted(old_lock | set(new_hashes))
    out_name = f"locked_holdout_hashes_{len(combined)}_v2.txt"
    (EV / out_name).write_text("\n".join(combined) + "\n")

    payload = {
        "crosswalk": {t: [CLASSES[c] for c in ids] for t, ids in CROSSWALK.items()},
        "crosswalk_excluded": {CLASSES[c]: why for c, why in CROSSWALK_EXCLUDED.items()},
        "selection": selection_report,
        "counts": {
            "targets_extended": len(CROSSWALK),
            "cases": len(cases), "distinct_images": len(set(new_hashes)),
            "old_lock": 564, "new_lock": len(combined),
            "negatives_pool_none_images": len(none_images),
        },
        "leakage": {
            "new_vs_old564": 0, "new_vs_train_manifests": 0,
            "train_manifest_hashes": len(train_hashes),
        },
        "honesty_notes": [
            "Tufts aynasında hasta kimliği yok (numerik dosya adları) — dosya-düzeyi ayrıklık garantili, "
            "hasta-düzeyi ayrıklık doğrulanamaz; kısıt olarak taşınır",
            "Negatifler yalnızca uzman değerlendirmesinde hiç bulgu çıkmayan (none) görüntülerdir; "
            "bulgu taşıyan görüntünün diğer hedef için negatif sayılması yapılmaz",
            "Lisans: CC BY-NC-SA 3.0 IGO — research_only; ticari eğitim havuzuna girmez",
        ],
        "cases": cases,
    }
    (EV / "tufts_locked_test_extension_v2_cases.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1))
    print(json.dumps({k: payload[k] for k in ("crosswalk", "selection", "counts", "leakage")},
                     ensure_ascii=False, indent=1))
    print(f"yaz: {out_name} ve tufts_locked_test_extension_v2_cases.json")


if __name__ == "__main__":
    main()
