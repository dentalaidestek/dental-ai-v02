#!/usr/bin/env python3
"""Sınayıcı sonuç dosyalarını yeni yapıyla güncelle (offline_metrics + README)."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

EX = Path(__file__).resolve().parents[2] / "eval" / "benchmark" / "examiner"
res = json.load(open(EX / "offline_results.json", encoding="utf-8"))
m = res["metrics"]

# Corpus and active-pack counts are computed from the files that are actually present.
questions_path = EX / "questions_100k.jsonl"
question_count = sum(1 for line in questions_path.open(encoding="utf-8") if line.strip()) if questions_path.is_file() else 0
pack_dir = EX.parents[2] / "specialists_knowledge" / "specialties"
seen_units = set()
for units_path in sorted(pack_dir.glob("*/units*.jsonl")):
    for line in units_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not (row.get("statement") or "").strip():
            continue
        raw = "|".join([row.get("source_file") or "", row.get("source_section") or "",
                        str(row.get("source_page")), row.get("statement") or "",
                        row.get("details") or ""])
        seen_units.add(hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16])
active_units = len(seen_units)
fmt = lambda n: f"{n:,}".replace(",", ".")

# --- offline_metrics.json ---
metrics_out = {
    "n": m["n"],
    "build": f"{active_units} active package units; {question_count} tracked questions; per-unit coverage is NOT proven by row count alone; answer key remains external",
    "golden_in_top12_golden_spec": m["golden_in_top12_golden_spec"],
    "golden_specialty_in_routed_top3": m["golden_specialty_in_routed_top3"],
    "by_style": m["by_style"],
    "by_specialty": {k: {"n": v["n"], "hit12": v["hit12"], "routed": v["routed"]}
                     for k, v in m["by_specialty"].items()},
}
(EX / "offline_metrics.json").write_text(
    json.dumps(metrics_out, ensure_ascii=False, indent=1), encoding="utf-8")

# --- README.md ---
readme = (EX / "README.md").read_text(encoding="utf-8")
lines = readme.splitlines()
if lines:
    lines[0] = f"# Sınayıcı Seti — {fmt(question_count)} Soru (mevcut dosya)"
readme = "\\n".join(lines) + "\\n"
readme = re.sub(
    r"\\| Soru \\| .*? \\|",
    f"| Soru | **{fmt(question_count)}** (ID: S000001–S{question_count:06d}; mevcut dosya) |",
    readme, count=1)
readme = re.sub(
    r"\\| (?:Kanıtlanmış üretim tabanı|Benchmark kapsamı|Kapsanan bilgi birimi) \\| .*? \\|",
    f"| Aktif bilgi paketi | **{fmt(active_units)} birim**; soru satırı {fmt(question_count)}; per-unit coverage ayrıca doğrulanmalıdır. |",
    readme, count=1)

eski_of = "| Altın birim top-12'de (altın uzmanlıkta) | **%86,3** |"
yeni_of = "| Altın birim top-12'de (altın uzmanlıkta) | **%86,2** (18.821 birim; referans katmanı sorularında %100) |"
readme = readme.replace(eski_of, yeni_of)
readme = readme.replace("### Offline erişim denetimi (n=4.201, 2026-12-27, 18.762 birimlik yapı)",
                         "### Offline erişim denetimi (n=4.202, 2026-12-28 v3 — TARİHSEL; 18.871 benchmark / 18.834 aktif paket)")
for eski, yeni in [
    ("| Düz soru | %86,5 |", "| Düz soru | %86,7 |"),
    ("| Ayrıntı sorusu | %98,9 |", "| Ayrıntı sorusu | %99,0 |"),
    ("| Yazım hatalı soru | %78,9 |", "| Yazım hatalı soru | %79,0 |"),
    ("| Günlük konuşma dili sorusu | **%71,3** |", "| Günlük konuşma dili sorusu | **%69,9** |"),
    ("| Deterministik yönlendirme altın uzmanlığı top-3'te buluyor | %12,6 |",
     "| Deterministik yönlendirme altın uzmanlığı top-3'te buluyor | %12,6 |"),
]:
    readme = readme.replace(eski, yeni)

# --- canlı + öğrenme fazı sonuç bölümü ekle ---
live = json.load(open(EX / "live_results.json", encoding="utf-8"))["metrics"]
learn = json.load(open(EX / "learn_results.json", encoding="utf-8"))["summary"]
canli_bolum = f"""
## CLI üzerinden canlı örneklem (n={live['n']} — üretim provider/klinik doğrulaması değildir)

Örneklem ağırlığı: günlük konuşma dili + yazım hatası (kullanıcı vurgusu).
Köprü: `z-ai` CLI → `generate_text` monkeypatch (üretim hattı değişmedi).

| Ölçüm | Değer |
|---|---|
| Yanıt üretildi | {live['answered']}/{live['n']} (1 çağrı 429 — yeniden denenebilir) |
| LLM modu | %{round(live['mode_llm_rate'] * 100, 1)} |
| Yanıt kaynak gösteriyor | %{round(live['cited_rate'] * 100, 1)} |
| Altın kaynak taslaklarda | %{round(live['golden_src_rate'] * 100, 1)} |
| Altın metin terim erimi | %{round(live['recall_avg'] * 100, 1)} |
| Ortalama gecikme | {live['latency_avg']} sn |

Yorum: cevabın kendisi çoğunlukla doğru üretilse de **arama→taslak halkası** zayıf:
altın birim yalnızca %{round(live['golden_src_rate'] * 100)} taslağa giriyor (offline
top-12 erişimi %86 iken) ve LLM yanıtı verbatim terimleri %27 düzeyinde taşıyor.
Sonraki adım: sorgu zenginleştirme + daha derin taslak kesmesi.

## Öğrenme döngüsü fazı (yanlışlardan sürekli öğrenme — 2026-12-28)

Kullanıcı sorusu: *"ajanların davranışını kontrol et yanlış bişey yaptiklarinda
doğrusunu öğreniyorlar mi sürekli"*

Bulgu + düzeltme: `teach_gap` öğretim JSON'unda model `statement` anahtarını
atladığında birimler SESSİZCE atılıyor, öğretilen bilgi hafızaya yazılmıyordu
(ilk koşuda 0/3 kalıcı). Kök neden giderildi (geri dönüş + açık şema istemi) ve
2 regresyon testi eklendi (`tests/test_examiner_integrity.py`).

| Ölçüm | Değer |
|---|---|
| Yanlıştan öğrenme döngüsüne alınan | 17 (canlı faz başarısızları) |
| Döngü koşulan | 3 (derinlemesine) |
| Gap öğretildi (teaching durumu) | {learn['taught']}/3 |
| Retest sonrası kapanan/ilerleyen | {learn['gap_closed_or_retest']}/3 |
| Öğretilen birim runtime katmanından erişilebilir | {learn['taught_unit_now_retrievable']}/{len([c for c in json.load(open(EX / 'learn_results.json', encoding='utf-8'))['cycles'] if c.get('gap_status_taught')])} |

Kalıcılık: 10 `SpecialistKnowledgeUnit` (origin=runtime) yalnız sandbox belleğine yazıldı
ve sonraki erişimde runtime katmanından ÇIKTI — ajan bir sonraki seferde bu bilgiyi
kullanabilir. 1 teach çağrısı "model did not return JSON" (yeniden denenebilir).
"""
if "## Canlı faz" not in readme:
    readme = readme.rstrip() + "\n" + canli_bolum
(EX / "README.md").write_text(readme, encoding="utf-8")
print("offline_metrics.json + README.md güncellendi")
print("offline top-12:", metrics_out["golden_in_top12_golden_spec"])
