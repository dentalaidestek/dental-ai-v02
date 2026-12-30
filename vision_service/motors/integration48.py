"""MOTOR 8 — ENTEGRASYON MOTORU (v1)

"Tüm motorların çıktısını tek entegre raporda birleştiren" motor:

- Birincil tespitler (48 bulgu motorları + derived48) +
- Görsel analiz motoru varyant kanıtları (visual_analyzer) +
- Bitişik bulgu motoru önerileri (adjacent_finder)

→ diş bazında entegre rapor + görsel özet + ClinicalEvidenceBundle uyumlu
  adapter payload üretir.

Katı kurallar:
- Yeni bulgu icat etmez; birincil bulgu listesini yeniden düzenler/anotar.
- Bitişik adaylar asla birincil bulgu gibi sunulmaz (candidate_only kalır).
- Güven skorları eklenmez/ortalanmaz (pipeline fusion_policy ile uyumlu).
- Hasta kimliği içermez; sadece FDI + bulgu + kanıt.
"""
from __future__ import annotations

from vision_service.cv_signals import bbox_iou
from vision_service.motors.catalog import FINDING_CATALOG

INTEGRATION_VERSION = "integration48_v1"

#: Bulgu kodu -> vision_adapter TOOTH_STATES durumu.
STATE_BY_CODE = {
    "CARIES": "CARIES", "DEEP_CARIES": "CARIES", "RECURRENT_CARIES": "CARIES",
    "FILLING": "FILLING", "INLAY_ONLAY": "FILLING",
    "CROWN": "CROWN", "IMPLANT_SUPPORTED_CROWN": "CROWN", "BRIDGE": "CROWN",
    "ROOT_CANAL_TREATED": "ROOT_CANAL", "ENDO_POST": "ROOT_CANAL",
    "MISSING_TOOTH": "EXTRACTED", "RESIDUAL_ROOT": "EXTRACTED",
    "IMPLANT": "IMPLANT",
}
DEFAULT_STATE = "OTHER"


def _finding_id(finding: dict) -> tuple:
    return (
        str(finding.get("finding_code")),
        str(finding.get("fdi") or ""),
        tuple(float(v) for v in (finding.get("bbox") or [])[:4]),
    )


def build_per_tooth(findings: list[dict]) -> dict:
    """FDI bazında bulgu gruplaması + aynı dişteki bileşen bulgu notları."""
    per_tooth: dict[str, list[dict]] = {}
    for finding in findings:
        code = str(finding.get("finding_code") or "")
        if code not in FINDING_CATALOG:
            continue
        fdi = str(finding.get("fdi")) if finding.get("fdi") is not None else "FDI yok"
        per_tooth.setdefault(fdi, []).append({
            "finding_code": code,
            "label_tr": FINDING_CATALOG[code][0],
            "category": FINDING_CATALOG[code][1],
            "confidence": finding.get("confidence"),
            "bbox": finding.get("bbox"),
            "verification_status": finding.get("verification_status"),
            "supporting_motors": finding.get("supporting_motors") or [],
        })
    return dict(sorted(per_tooth.items()))


def detect_component_conflicts(findings: list[dict]) -> list[dict]:
    """Aynı dişte üst üste binen farklı kodlar -> 'bileşen bulgu olabilir' notu."""
    conflicts: list[dict] = []
    ordered = [f for f in findings if str(f.get("finding_code") or "") in FINDING_CATALOG]
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            if str(a.get("finding_code")) == str(b.get("finding_code")):
                continue
            if a.get("fdi") is None or b.get("fdi") is None or str(a.get("fdi")) != str(b.get("fdi")):
                continue
            iou = bbox_iou(a.get("bbox"), b.get("bbox"))
            if iou >= 0.30:
                conflicts.append({
                    "fdi": str(a.get("fdi")),
                    "codes": [str(a.get("finding_code")), str(b.get("finding_code"))],
                    "iou": round(iou, 3),
                    "note_tr": (
                        f"Diş {a.get('fdi')}: '{FINDING_CATALOG[str(a.get('finding_code'))][0]}' ve "
                        f"'{FINDING_CATALOG[str(b.get('finding_code'))][0]}' aynı bölgede üst üste biniyor — "
                        "tek lezyonun bileşen bulguları olabilir; hekim doğrulaması önerilir."
                    ),
                })
    return conflicts


def build_adapter_payload(findings: list[dict]) -> list[dict]:
    """ai_motor.vision_adapter.build_from_vision_result ile uyumlu payload."""
    payload: list[dict] = []
    for index, finding in enumerate(findings):
        code = str(finding.get("finding_code") or "")
        if code not in FINDING_CATALOG:
            continue
        fdi = str(finding.get("fdi") or "")
        if not fdi or not fdi.isdigit():
            continue
        entry: dict = {
            "fdi_tooth": fdi,
            "condition": FINDING_CATALOG[code][0],
            "state": STATE_BY_CODE.get(code, DEFAULT_STATE),
        }
        if finding.get("confidence") is not None:
            try:
                entry["confidence"] = max(0.0, min(1.0, float(finding["confidence"])))
            except (TypeError, ValueError):
                pass
        payload.append(entry)
    return payload


def build_summary_tr(findings: list[dict], visual_evidence: list[dict], adjacent_candidates: list[dict], conflicts: list[dict]) -> list[str]:
    """Kullanıcıya gösterilecek Türkçe entegre özet satırları."""
    lines: list[str] = []
    variant_map = {}
    for ev in visual_evidence:
        best = ev.get("visual_evidence", {}).get("best_variant") or {}
        variant_map[(ev.get("finding_code"), str(ev.get("fdi")))] = best
    for fdi, items in sorted(build_per_tooth(findings).items()):
        for item in items:
            key = (item["finding_code"], fdi)
            best = variant_map.get(key)
            line = f"Diş {fdi}: {item['label_tr']}"
            if item.get("verification_status") == "second_motor_confirmed":
                line += " (2 motorla doğrulandı)"
            if best and best.get("name_tr"):
                line += f" — görsel analiz: '{best['name_tr']}' varyantı en benzer (benzerlik {best['match']:.2f})"
            lines.append(line)
    for candidate in adjacent_candidates:
        target_fdi = candidate.get("target_fdi")
        where = f"diş {target_fdi}" if target_fdi else candidate.get("relation", "").lower().replace("_", " ")
        line = (
            f"Öneri ({candidate['prior_rate']}): {candidate['trigger_fdi'] or ''} "
            f"{FINDING_CATALOG.get(candidate.get('trigger_code'), ('?',))[0]} bulgusuna bağlı olarak "
            f"{where} için {candidate['target_label_tr']} taraması — "
            f"{candidate['action_tr']}"
        )
        if candidate.get("rescan_status") == "independent_support":
            line += " (bağımsız kontrol motoru desteği var)"
        lines.append(line.replace("  ", " ").strip())
    for conflict in conflicts:
        lines.append(conflict["note_tr"])
    if not lines:
        lines.append("Öne çıkan bulgu raporlanmadı.")
    return lines


def integrate_report(findings: list[dict], visual_evidence: list[dict], adjacent_candidates: list[dict]) -> dict:
    """Entegre rapor: diş bazında gruplama + kanıt + öneriler + adapter payload."""
    evidence_index: dict[tuple, dict] = {}
    for ev in visual_evidence:
        evidence_index[_finding_id({**ev, "finding_code": ev.get("finding_code")})] = ev
    annotated_findings: list[dict] = []
    for finding in findings:
        code = str(finding.get("finding_code") or "")
        if code not in FINDING_CATALOG:
            annotated_findings.append(finding)
            continue
        ev = evidence_index.get(_finding_id(finding))
        annotated = dict(finding)
        if ev:
            annotated["visual_evidence"] = ev["visual_evidence"]
        annotated_findings.append(annotated)
    conflicts = detect_component_conflicts(findings)
    per_tooth = build_per_tooth(findings)
    return {
        "integration_version": INTEGRATION_VERSION,
        "finding_count": len([f for f in findings if str(f.get("finding_code") or "") in FINDING_CATALOG]),
        "per_tooth": per_tooth,
        "visual_evidence_count": len(visual_evidence),
        "adjacent_suggestion_count": len(adjacent_candidates),
        "adjacent_suggestions": adjacent_candidates,
        "component_conflicts": conflicts,
        "adapter_payload": build_adapter_payload(findings),
        "summary_tr": build_summary_tr(findings, visual_evidence, adjacent_candidates, conflicts),
        "candidate_policy": (
            "Bitişik bulgu önerileri bağımsız tarama önerisidir; görüntüde bulgu olarak gösterilmez. "
            "Görsel analiz kanıtı varyant benzerlik notudur, tanı değildir. "
            "Güven skorları hiçbir motorda eklenmez veya ortalanmaz."
        ),
    }
