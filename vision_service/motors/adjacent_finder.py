"""MOTOR 7 — BİTİŞİK BULGU MOTORU (v1)

"Bitişik/beraber görülen bulguları yüksek oranla öneren" motor: mevcut
bulgulardan yola çıkarak, literatürde sık birlikte görülen komşu bulguları
ikinci tarama önerisi olarak üretir.

Katı kurallar:
- Bu motorun önerileri ASLA kullanıcıya görünür bulgu olamaz:
  her aday `candidate_only: True` + `display_eligible: False` ile üretilir.
- Aday bulgunun bağımsız bir kontrol motoruyla aynı bölgede desteklenmesi
  `rescan_status: "independent_support"` işaretler; yine de aday kalır
  (fusion_policy: güven skorları eklenmez/ortalanmaz).
- Prior oranları literatürden gelir; uydurma yüzde yok.

Sayısal dayanaklar:
- Kanal tedavili dişte apikal lezyon: panoramikte %17.6-38
  (Pak 2012 %36; Özbaş 2011 %37.99; Ali 2022 panoramik %17.6).
- Gömülü 3. molar komşusu 2. molarda eksternal kök rezorpsiyonu: ~%20-47.7
  (Hamad 2024 >%20; Eren 2025 %23.4; IJDDT çalışması %47.7).
- Gömülü 3. molar komşusu 2. molarda çürük/servikal rezorpsiyon: %44.7 (Enabulele 2017).
"""
from __future__ import annotations

import uuid

from vision_service.cv_signals import apical_bbox
from vision_service.motors.catalog import FINDING_CATALOG

FINDER_VERSION = "adjacent_finder_v1"

#: Geçerli komşuluk ilişkileri.
RELATIONS = ("SAME_TOOTH", "SAME_TOOTH_APEX", "ADJACENT_TOOTH", "MARGIN_CONTACT", "ARCH_SEGMENT", "ANATOMIC_REGION")

#: Prior etiketleri (nitel ölçek + opsiyonel literatür aralığı).
RATE_LABELS = ("COK_YUKSEK", "YUKSEK", "ORTA")


def _rule(rule_id, trigger_codes, target_code, relation, rate_label, rationale_tr, action_tr, rate_pct=None, note_tr=None, zone_tr=None):
    return {
        "rule_id": rule_id,
        "trigger_codes": tuple(trigger_codes),
        "target_code": target_code,
        "relation": relation,
        "rate_label": rate_label,
        "rate_pct": rate_pct,          # literatür aralığı [lo, hi] veya None
        "note_tr": note_tr,
        "zone_tr": zone_tr,            # ANATOMIC_REGION için bölge açıklaması
        "rationale_tr": rationale_tr,
        "action_tr": action_tr,
    }


ADJACENT_RULES: list[dict] = [
    _rule(
        "ADJ-001",
        ("ROOT_CANAL_TREATED", "ENDO_POST"),
        "PERIAPICAL_RADIOLUCENCY", "SAME_TOOTH_APEX", "YUKSEK",
        "Kanal tedavili dişlerde apikal lezyon yaygın birlikteliktir.",
        "Kanal tedavili dişlerin apikal bölgesi yeniden incelensin; lezyon şüphesi varsa periapikal film önerilir.",
        rate_pct=[17.6, 38.0],
        note_tr="Panoramikte %17.6-38 aralığı raporlanmış (Pak 2012 %36; Özbaş 2011 %37.99; Ali 2022 panoramik %17.6).",
    ),
    _rule(
        "ADJ-002",
        ("DEEP_CARIES",),
        "PERIAPICAL_RADIOLUCENCY", "SAME_TOOTH_APEX", "YUKSEK",
        "Pulpaya ulaşan derin çürük pulpal nekroz yoluyla apikal patolojiye yol açabilir.",
        "Derin çürük tespit edilen dişin apikal bölgesi kontrol edilsin.",
    ),
    _rule(
        "ADJ-003",
        ("CARIES", "DEEP_CARIES"),
        "WIDENED_PDL", "SAME_TOOTH", "ORTA",
        "İnflamasyonun erken işareti olarak PDL genişlemesi çürük ile aynı dişte görülebilir.",
        "Çürük şüpheli dişte PDL aralığı kontrol edilsin.",
    ),
    _rule(
        "ADJ-004",
        ("CARIES", "DEEP_CARIES"),
        "LOSS_OF_LAMINA_DURA", "SAME_TOOTH", "ORTA",
        "İnflamatuvar sürecin lamina dura üzerindeki etkisi aynı dişte aranmalıdır.",
        "Çürük şüpheli dişte lamina dura bütünlüğü kontrol edilsin.",
    ),
    _rule(
        "ADJ-005",
        ("FILLING", "INLAY_ONLAY"),
        "RECURRENT_CARIES", "MARGIN_CONTACT", "YUKSEK",
        "Restorasyon marjında sekonder çürük sık birlikteliktir.",
        "Dolgu kenarları marjinal çürük için yeniden incelensin.",
    ),
    _rule(
        "ADJ-006",
        ("CROWN", "BRIDGE"),
        "RECURRENT_CARIES", "MARGIN_CONTACT", "YUKSEK",
        "Kron/köprü marjı altında gizli sekonder çürük riski yüksektir.",
        "Kron/köprü marj hatları yeniden incelensin.",
    ),
    _rule(
        "ADJ-007",
        ("IMPLANT", "IMPLANT_SUPPORTED_CROWN"),
        "PERI_IMPLANT_BONE_LOSS", "SAME_TOOTH", "YUKSEK",
        "İmplant çevresi kemik kaybı implant bulgularıyla sık birlikte değerlendirilir.",
        "İmplant servikal bölgesinde kemik seviyesi kontrol edilsin.",
    ),
    _rule(
        "ADJ-008",
        ("IMPACTED_THIRD_MOLAR",),
        "EXTERNAL_ROOT_RESORPTION", "ADJACENT_TOOTH", "YUKSEK",
        "Gömülü 3. moların komşusu 2. moların distal kökünde eksternal rezorpsiyon sık görülür.",
        "Gömülü 3. moların mesial komşusu (2. molar) kök rezorpsiyonu için taransın.",
        rate_pct=[20.0, 47.7],
        note_tr="Hamad 2024 >%20; Eren 2025 %23.4; konumsal altgrupta %47.7'ye kadar raporlanmış.",
    ),
    _rule(
        "ADJ-009",
        ("IMPACTED_THIRD_MOLAR",),
        "CARIES", "ADJACENT_TOOTH", "YUKSEK",
        "Gömülü 3. molara komşu 2. molarda distal/servikal çürük sık görülür.",
        "Komşu 2. moların distal yüzeyi çürük için taransın.",
        rate_pct=[44.7, 44.7],
        note_tr="Enabulele 2017: %44.7.",
    ),
    _rule(
        "ADJ-010",
        ("IMPACTED_TOOTH", "UNERUPTED_TOOTH"),
        "JAW_RADIOLUCENT_LESION", "MARGIN_CONTACT", "ORTA",
        "Gömülü diş çevresinde folikül genişlemesi/kistik dönüşüm olasılığı arama kriteridir.",
        "Gömülü diş çevresinde genişleyen folikül/kistik alan kontrol edilsin.",
    ),
    _rule(
        "ADJ-011",
        ("PERIAPICAL_RADIOLUCENCY",),
        "LOSS_OF_LAMINA_DURA", "SAME_TOOTH", "YUKSEK",
        "Apikal lezyonun hemen komşu işareti lamina dura kaybıdır.",
        "Apikal lezyonlu dişte lamina dura bütünlüğü doğrulansın.",
    ),
    _rule(
        "ADJ-012",
        ("PERIAPICAL_RADIOLUCENCY",),
        "CONDENSING_OSTEITIS_PATTERN", "SAME_TOOTH", "ORTA",
        "Apikal inflamasyona sklerotik kemik yanıtı eşlik edebilir.",
        "Aynı dişin apikal çevresinde sklerotik yanıt kontrol edilsin.",
    ),
    _rule(
        "ADJ-013",
        ("HORIZONTAL_BONE_LOSS",),
        "CALCULUS", "ARCH_SEGMENT", "YUKSEK",
        "Kemik kaybı ile radyografik diş taşı klasik birliktelik gösterir.",
        "Kemik kaybı segmentinde servikal/interproksimal diş taşı taransın.",
    ),
    _rule(
        "ADJ-014",
        ("VERTICAL_BONE_LOSS", "HORIZONTAL_BONE_LOSS"),
        "FURCATION_BONE_LOSS", "SAME_TOOTH", "ORTA",
        "Molarda periodontal kemik kaybı furkasyon bölgesine yayılabilir.",
        "Kemik kaybı tespit edilen molarlarda furka bölgesi kontrol edilsin.",
    ),
    _rule(
        "ADJ-015",
        ("ROOT_CANAL_TREATED",),
        "UNDERFILLED_ROOT_CANAL", "SAME_TOOTH", "ORTA",
        "Kanal dolgusu uzunluğu/yoğunluğu ikinci bakışta yeniden ölçülmelidir.",
        "Kanal dolgusunun apex'e ulaşması yeniden ölçülsün.",
    ),
    _rule(
        "ADJ-016",
        ("RETAINED_PRIMARY_TOOTH", "IMPACTED_TOOTH"),
        "MIXED_DENSITY_JAW_LESION", "MARGIN_CONTACT", "ORTA",
        "Persistan/gömülü diş çevresinde fibro-osseous veya kistik mikst lezyon olasılığı düşük ama önemlidir.",
        "İlgili segmentte mikst dansiteli lezyon kontrol edilsin.",
    ),
    _rule(
        "ADJ-017",
        ("MISSING_TOOTH",),
        "HORIZONTAL_BONE_LOSS", "MARGIN_CONTACT", "ORTA",
        "Uzun süreli dişsiz segmentte kret/kemik seviyesi kaybı beklenir.",
        "Dişsiz segmentte kret rezorpsiyonu kontrol edilsin.",
    ),
    _rule(
        "ADJ-018",
        ("IMPACTED_THIRD_MOLAR", "IMPACTED_TOOTH"),
        "MANDIBULAR_CANAL_PROXIMITY", "ANATOMIC_REGION", "ORTA",
        "Mandibulada gömülü dişin mandibular kanala yakınlığı cerrahi planda kritiktir.",
        "Gömülü diş ile mandibular kanal arası mesafe değerlendirilsin.",
        zone_tr="Mandibular kanal bölgesi",
    ),
    _rule(
        "ADJ-019",
        ("PERIAPICAL_RADIOLUCENCY",),
        "MAXILLARY_SINUS_OPACIFICATION", "ANATOMIC_REGION", "ORTA",
        "Üst molar/premolar apikal lezyonları sinüs tabanına uzanıp odontojenik sinüs reaksiyonu yapabilir.",
        "Üst posterior apikal lezyonda sinüs tabanı ilişkisi kontrol edilsin.",
        zone_tr="Maksiller sinüs tabanı",
    ),
    _rule(
        "ADJ-020",
        ("PERIAPICAL_RADIOLUCENCY",),
        "EXTERNAL_ROOT_RESORPTION", "SAME_TOOTH", "ORTA",
        "Kronik apikal lezyon inflamatuar kök rezorpsiyonuna yol açabilir.",
        "Apikal lezyonlu kök ucunda rezorpsiyon kontrol edilsin.",
    ),
]


def _fdi_neighbor(fdi: str, step: int = -1) -> str | None:
    """Aynı kadranda komşu diş FDI'sı. Mesial yön (step=-1): 48→47, 37→36."""
    text = str(fdi)
    if len(text) != 2 or not text.isdigit():
        return None
    quadrant = int(text[0])
    position = int(text[1])
    max_pos = 8 if quadrant <= 4 else 5
    nxt = position + step
    if 1 <= nxt <= max_pos:
        return f"{quadrant}{nxt}"
    return None


def _teeth_by_fdi(teeth: list[dict]) -> dict:
    return {str(t.get("fdi")): t for t in teeth if t.get("fdi")}


def _candidate_bbox(rule: dict, trigger: dict, teeth_index: dict, teeth: list[dict]):
    relation = rule["relation"]
    if relation == "SAME_TOOTH_APEX":
        tooth = teeth_index.get(str(trigger.get("fdi")))
        return apical_bbox(tooth) if tooth else None
    if relation == "ADJACENT_TOOTH":
        neighbor = _fdi_neighbor(str(trigger.get("fdi")), step=-1)
        tooth = teeth_index.get(str(neighbor)) if neighbor else None
        if tooth:
            return list(tooth.get("bbox") or [])
        return None
    if relation == "MARGIN_CONTACT" and trigger.get("bbox"):
        bbox = trigger["bbox"]
        dx = (bbox[2] - bbox[0]) * 0.15
        dy = (bbox[3] - bbox[1]) * 0.15
        return [bbox[0] - dx, bbox[1] - dy, bbox[2] + dx, bbox[3] + dy]
    return None


def find_adjacent_findings(findings: list[dict], teeth: list[dict], controls: list[dict] | None = None) -> list[dict]:
    """Kuralları çalıştırır; aday bitişik bulgu önerileri üretir (görünmez adaylar)."""
    teeth_index = _teeth_by_fdi(teeth)
    controls = controls or []
    candidates: list[dict] = []
    seen: set[tuple] = set()
    for finding in findings:
        code = str(finding.get("finding_code") or "").upper()
        fdi = finding.get("fdi")
        for rule in ADJACENT_RULES:
            if code not in rule["trigger_codes"]:
                continue
            target_fdi: str | None
            if rule["relation"] in ("SAME_TOOTH", "SAME_TOOTH_APEX", "MARGIN_CONTACT"):
                target_fdi = str(fdi) if fdi else None
            elif rule["relation"] == "ADJACENT_TOOTH":
                target_fdi = _fdi_neighbor(str(fdi), step=-1) if fdi else None
            else:
                target_fdi = None
            key = (rule["rule_id"], str(fdi), str(target_fdi))
            if key in seen or (target_fdi is None and rule["relation"] in ("SAME_TOOTH", "SAME_TOOTH_APEX", "MARGIN_CONTACT", "ADJACENT_TOOTH")):
                continue
            if target_fdi is not None and target_fdi not in teeth_index and rule["relation"] != "MARGIN_CONTACT":
                # Komşu diş görüntüde yoksa öneri üretme (net FDI atfı imkânsız).
                continue
            seen.add(key)
            rate_note = rule.get("note_tr") or ""
            rate_text = rule["rate_label"]
            if rule.get("rate_pct"):
                rate_text = f"{rate_text} (~%{rule['rate_pct'][0]:g}-{rule['rate_pct'][1]:g})"
            if rule.get("rate_pct") and rate_note:
                rate_text = f"{rate_text}. {rate_note}"
            bbox = _candidate_bbox(rule, finding, teeth_index, teeth)
            # Bağımsız kontrol motoru desteği aynı bölgede var mı?
            support = None
            for ctrl in controls:
                if str(ctrl.get("finding_code") or "").upper() != rule["target_code"]:
                    continue
                if target_fdi is not None and str(ctrl.get("fdi") or "") != str(target_fdi):
                    continue
                support = ctrl
                break
            candidate = {
                "candidate_id": f"adj-{uuid.uuid4().hex[:8]}",
                "rule_id": rule["rule_id"],
                "trigger_code": code,
                "trigger_fdi": str(fdi) if fdi else None,
                "target_code": rule["target_code"],
                "target_fdi": target_fdi,
                "target_label_tr": FINDING_CATALOG[rule["target_code"]][0],
                "relation": rule["relation"],
                "prior_rate": rate_text,
                "rationale_tr": rule["rationale_tr"],
                "action_tr": rule["action_tr"],
                "suggest_bbox": bbox,
                "candidate_only": True,
                "display_eligible": False,
                "rescan_status": "independent_support" if support else "unscanned",
                "candidate_version": FINDER_VERSION,
            }
            candidates.append(candidate)
    return candidates
