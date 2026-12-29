# -*- coding: utf-8 -*-
"""ÇOK ADIMLI KLİNİK DÜŞÜNME MOTORU — beyin eklentisi (2026-12-29).

Sahip emri: "geliştir sistemi önceden geliştirilmiş beynin üzerine eklemeler
yaparak geliştir senin gibi düşünebilsin."

Bu modül, mevcut ClinicalReasoner'ın (tek adımlı: soru→cevap) ÜZERİNE eklenen
çok adımlı düşünme katmanıdır. Mevcut katman DEĞİŞTİRİLMEZ; aşağıdaki adımlar
eklenir:

  ADIM 1 ANLAMA   — vaka metninden bulgu/ bağlam çıkarımı
  ADIM 2 HİPOTEZ   — aday hastalıkların üretilmesi (varlık köprüsü + BM25 oybirliği)
  ADIM 3 KANİT     — her hipotez için destekleyici bilgi birimleri (rol filtreli)
  ADIM 4 AYIRIM    — ilk iki hipotezin karşılaştırılması (örtüşen/ayırt edici kanıt)
  ADIM 5 TAKİP     — bilgi kazancı yüksek netleştirme soruları (sorgulayıcı anamnez)
  ADIM 6 KALİBRASYON — kanıt tabanlı güven bandı (aşırı güven engellenir)

NEDEN GEREKLİ (49-vaka pilotunun ölçülmüş zayıflıkları, on_dusunme_tarzi_kaydi.md):
  T3 serbest çağrışım  %14.3  → ADIM 2 hipotez üretimini deterministik yapar
  T6 özgüven kalibresiz     → ADIM 6 güveni kanıt miktarına bağlar
  T4 sorgulayıcı anamnez     → ADIM 5 hangi sorunun ayırt edici olduğunu hesaplar
  T5 çapraz-tutarlılık %14.3 → deterministik hat = aynı girdi her zaman aynı iz

DÜRÜSTLÜK: Bu motor istatistiksel aday üretimi + kanıt eşleştirmedir; öznel
bilinç üretmez. Kanıt yoksa "kanıt yok" der — hasta başı uydurma yok.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .store import SemanticKB, norm_tr, tokens, QUERY_STOP
from .reasoner import ClinicalReasoner, detect_specialties, INTENTS, SPECIALTY_TR

# Kanıt seviyesi ağırlıkları (LiteraDent kanıt kartlarının kendi sınıflaması)
EVIDENCE_WEIGHT = {
    "sistematik derleme / meta-analiz": 1.00,
    "randomize kontrollü çalışma": 0.90,
    "klinik çalışma": 0.75,
    "klinik veya gözlemsel çalışma": 0.75,
    "derleme": 0.60,
    "vaka serisi": 0.50,
    "uzman görüşü": 0.40,
}

# ADIM 6 — güven bantları. Bantlar KANITLA hesaplanır; 90+ yalnız
# "çoklu bulgu eşleşmesi + sistemli kanıt + net ayrım" üçlüsüyle mümkündür.
CONFIDENCE_BANDS = [
    (39, "DÜŞÜK", "Belirsiz — netleştirme sorularına ihtiyaç var"),
    (59, "ORTA", "Hipotez düzeyinde destek — ayırt edici kanıt eksik"),
    (79, "YÜKSEK", "Tanı için güçlü kanıt birliği — klinik doğrulama önerilir"),
    (100, "ÇOK YÜKSEK", "Çoklu bulgu + sistemli kanıt net ayrım"),
]

# ADIM 5 — netleştirme sorusu şablonları. {x} bulgu adı yerine geçer.
FOLLOWUP_TEMPLATES = [
    "{x} mevcut mu?",
    "{x} ne kadar süredir mevcut?",
    "{x} bölgede ağrı/şişlik eşlik ediyor mu?",
    "{x} ile ilgili daha önce tedavi yapıldı mı?",
]

# Ayırt edici TERİM filtresi — soru KLİNİK BULGU için sorulmalı; yardımcı
# fiil kökleri, jenerik klinik kelimeler ve tek-hece parçalar elenir.
DISC_STOP = {
    "adlandır", "adlandir", "görül", "gorul", "edil", "yapıl", "yapil",
    "tanımlan", "tanimlan", "kullanıl", "kullanil", "uygulan", "geliş", "gelis",
    "oluş", "olus", "belirt", "bulgulan", "değerlendir", "degerlendir",
    "düşünül", "dusunul", "dikkat", "kaynak", "yayın", "yayin", "dergi",
    "tedavi", "tani", "teşhis", "bulgu", "vaka", "hasta", "diş", "dis",
    "klinik", "olgu", "yönetim", "yonetim", "sınıflamas", "siniflamas",
    "hastalık", "hastalik", "sebep", "neden", "sonuç", "sonuc", "örnek",
    "ornek", "tarafından", "tarafindan", "göre", "gore", "gibi", "dolayı",
    "dolayi", "beraber", "birlikte", "ayrıca", "ayrica", "ancak", "lakin",
}

FINDING_RE = re.compile(r"\s*[,;.]\s*|\s+ve\s+|\s+ile\s+")


def _evidence_weight(level: str | None) -> float:
    if not level:
        return 0.55
    return EVIDENCE_WEIGHT.get(norm_tr(str(level)), 0.55)


# ==========================================================================
@dataclass
class Hypothesis:
    """ADIM 2-3-4 çıktısı: bir aday hastalık + kanıt hesabı."""
    name: str
    score: float = 0.0
    n_matched_findings: int = 0
    matched_findings: list[str] = field(default_factory=list)
    evidence_units: list[dict] = field(default_factory=list)
    evidence_weight: float = 0.0
    pmids: list[int] = field(default_factory=list)

    @property
    def calibrator(self) -> float:
        """Kanıt kalitesi çarpanı (0.40–1.00)."""
        return self.evidence_weight


class ClinicalThinkingEngine:
    """Çok adımlı klinik düşünme motoru (deterministik düşünce izi üretir)."""

    def __init__(self, kb: SemanticKB | None = None):
        self.kb = kb or SemanticKB()
        self.reasoner = ClinicalReasoner(self.kb)
        # (c) katmanı için ön-hesap: hastalık kartı adı → içerik token kümesi.
        # Meta-kartlar ("— Ayırıcı Tanı", "— Yönetim", "Endikasyonları" gibi
        # ders/derleme kartları) HASTALIK değildir: aday havuzundan çıkarılır.
        # Pilotta kanıtlandı (R0009/R0011 izlemleri): bu kartlar hipotez
        # listesinde gürültü olarak LLM'i saptırıyor.
        _META_TAIL = (
            "ayırtıcı tanı", "yönetim", "ayırıcı tanı", "endikasyonları",
            "endikasyonlar", "genel çerçeve", "diş hekimliğinde", "genel bakış",
            "klinik uygulamalar", "general", "yaklaşım",
        )
        self._card_tokens: dict[str, set[str]] = {}
        for d in self.kb.entities["diseases"]:
            nm = norm_tr(d["name"])
            if any(nm.endswith(t) for t in _META_TAIL):
                continue
            toks = {t for t in tokens(d["name"]) if len(t) >= 5}
            if toks:
                self._card_tokens[d["name"]] = toks

    # ------------------------------------------------------------------
    # ADIM 1 — ANLAMA: vaka metninden bulgu ve bağlam çıkarımı
    # ------------------------------------------------------------------
    def understand(self, text: str, structured: dict | None = None) -> dict:
        """Serbest metin + (varsa) yapılandırılmış girdiden bulgu listesi kurar.

        Yapılandırılmış girdi alanları (cases_500 biçimi): chief_complaint,
        history_present_ill, clinical_findings, imaging_findings, indications,
        medical_history, medications, allergies.
        """
        findings: list[str] = []
        if structured:
            for key in ("chief_complaint", "clinical_findings", "imaging_findings",
                        "indications"):
                v = structured.get(key)
                if isinstance(v, list):
                    findings.extend(str(x).strip() for x in v if str(x).strip())
                elif isinstance(v, str) and v.strip():
                    findings.append(v.strip())
            for key in ("medical_history", "medications", "allergies"):
                v = structured.get(key)
                if isinstance(v, list) and v:
                    findings.extend(str(x).strip() for x in v if str(x).strip())
        # serbest metin: cümlelere böl; demografik/anlamsız cümleleri at
        _DEMO_RE = re.compile(r"^\W*\d{1,3}\s+(yaşında|yasinda)\b"
                              r"|^\W*(erkektir|erkeğim|kadındır|kadınım|bayan|bay)\W*$",
                              re.IGNORECASE)
        if text:
            for chunk in re.split(r"(?<=[.!?])\s+", text):
                c = chunk.strip()
                if not (8 <= len(c) <= 400):
                    continue
                if _DEMO_RE.search(c) and len(c) < 70:
                    continue  # "8 yaşında erkek." → bulgu değil demografi
                findings.append(c)
        # token imzasıyla tekilleştir (nokta/boşluk farkı yüzünden çift saymayı önler)
        seen_sig, out = set(), []
        for f in findings:
            sig = " ".join(sorted(set(tokens(f)) - QUERY_STOP))[:100]
            if not sig:
                continue
            if sig not in seen_sig:
                seen_sig.add(sig)
                out.append(f)
        findings = out
        specialties = detect_specialties(text or " ".join(findings))
        return {"findings": findings, "specialties": specialties,
                "n_findings": len(findings)}

    # ------------------------------------------------------------------
    # ADIM 2 — HİPOTEZ: aday hastalıkların deterministik üretilmesi
    # ------------------------------------------------------------------
    def hypothesize(self, findings: list[str], specialties: list[str],
                    top_k: int = 6) -> list[Hypothesis]:
        """Üç oylama katmanı:
        (a) VARLIK KÖPRÜSÜ — bulgu metninde hastalık adı geçiyorsa güçlü oy;
        (b) BM25 OYBİRLİĞİ — bulgu BM25 ile aratılır; dönen birimlerin
            disease_links'leri bulgu-bazlı oy alır (metinsel destek şartıyla);
        (c) METİN TARAYICI — dönen birimlerin METNİNDE geçen hastalık kartı
            adları oy alır (link metadata'sı gürültülüyse metin gerçeği).
        Ayrı bulgulardan oy alan aday öne çıkar (tek bulgunun ezberi yetmez)."""
        votes: dict[str, float] = defaultdict(float)
        voter_findings: dict[str, set[str]] = defaultdict(set)
        card = {}

        for dis in self.kb.entities["diseases"]:
            card[norm_tr(dis["name"])] = dis

        def add_vote(dname: str, weight: float, finding_key: str):
            votes[dname] += weight
            voter_findings[dname].add(finding_key)

        for f in findings:
            fl = norm_tr(f)
            # (a) varlık köprüsü — bulgu metninde ad geçiyorsa en güçlü sinyal
            for dname, dcard in card.items():
                core = dname.split("—")[0].strip()
                core = re.sub(r"\s*\(.*\)$", "", core).strip()
                if len(core) >= 5 and core in fl:
                    add_vote(dcard["name"], 6.0, f[:80])
            # (b)+(c) — bulgu başına BM25 havuzu üzerinden UZLAŞILI oylama:
            # tek birimin metadata-link'i adayı taşıyamaz; ya ad birim METNİNDE
            # geçmeli (text_supported) ya da birden fazla birim uzlaşmalı.
            raw: dict[str, list[float]] = defaultdict(list)
            text_supported: dict[str, bool] = defaultdict(bool)
            for u, s in self.kb.search(f, top_k=10):
                unit_toks = set(tokens((u.get("statement") or "") + " "
                                       + (u.get("details") or "") + " "
                                       + (u.get("topic") or "")))
                spec_mult = 1.5 if u.get("specialty") in specialties else 1.0
                # (b) disease_links — metin destekliyse tam, değilse zayıf işaret oyu
                for dname in (u.get("disease_links") or []):
                    dcard = card.get(norm_tr(dname)) or self.kb.disease(dname)
                    if dcard is None:
                        continue
                    name_toks = {t for t in tokens(dname) if len(t) >= 5}
                    supported = bool(name_toks & unit_toks)
                    raw[dcard["name"]].append(
                        min(s / 4.0, 3.0) * spec_mult * (1.0 if supported else 0.3))
                    if supported:
                        text_supported[dcard["name"]] = True
                # (c) metin tarayıcı — birim metninde geçen TÜM kart adları
                for dname, name_toks in self._card_tokens.items():
                    inter = name_toks & unit_toks
                    if not inter:
                        continue
                    coverage = len(inter) / len(name_toks)
                    diag_mult = 1.3 if u.get("role") == "TEŞHİS" else 1.0
                    raw[dname].append(min(s / 3.5, 3.5) * (0.5 + 0.5 * coverage)
                                      * spec_mult * diag_mult)
                    text_supported[dname] = True
            # uzlaşı hükmü uygula
            for dname, wlist in raw.items():
                wlist.sort(reverse=True)
                if text_supported[dname]:
                    w = wlist[0] + (wlist[1] * 0.5 if len(wlist) > 1 else 0.0)
                    add_vote(dname, w, f[:80])
                elif len(wlist) >= 2:  # iki+ birim metadata'da uzlaşıyor
                    add_vote(dname, wlist[0] * 0.6, f[:80])

        if not votes and specialties:
            # bulgu→hastalık köprüsü zayıfsa: uzmanlık bağlamlı genel arama
            q = " ".join(findings[:3]) or specialties[0]
            for u, s in self.kb.search(q, top_k=10):
                for dname in (u.get("disease_links") or []):
                    dcard = card.get(norm_tr(dname)) or self.kb.disease(dname)
                    if dcard is None:
                        continue
                    votes[dcard["name"]] += min(s / 6.0, 1.5)
                    voter_findings[dcard["name"]].add("(uzmanlık bağlamı)")

        ranked = sorted(votes.items(), key=lambda x: (-x[1], x[0]))[:top_k]
        hyps: list[Hypothesis] = []
        for name, sc in ranked:
            d = self.kb.disease(name) or card.get(norm_tr(name), {})
            hyps.append(Hypothesis(
                name=name, score=round(sc, 3),
                n_matched_findings=len(voter_findings.get(name, ())),
                matched_findings=sorted(voter_findings.get(name, ())),
                evidence_weight=_evidence_weight(d.get("evidence_level")),
                pmids=list(d.get("pmids", []))[:6],
            ))
        return hyps

    # ------------------------------------------------------------------
    # ADIM 3 — KANİT: her hipotez için destekleyici birimler
    # ------------------------------------------------------------------
    def gather_evidence(self, hyps: list[Hypothesis], findings: list[str],
                        per_hyp: int = 4) -> None:
        """Hipotezleri yerinde doldurur: kanıt birimleri + eşleşen bulgular.
        Rol önceliği: TEŞHİS > ENDİKASYON > TANIM > diğerleri."""
        for h in hyps:
            units: dict[str, tuple[float, dict]] = {}
            # varlık köprüsüyle bağlı birimler (en güçlü)
            for u in self.kb.entity_units(h.name, top_k=8):
                units[u["uid"]] = (8.0, u)
            # hipotez adıyla içerik araması
            for u, s in self.kb.search(h.name, top_k=10):
                prev = units.get(u["uid"])
                if prev is None or s > prev[0]:
                    units[u["uid"]] = (s, u)
            # rol önceliği + bulgu örtüşmesi ile sırala
            def unit_key(item: tuple[float, dict]):
                s, u = item
                role_bonus = {"TEŞHİS": 4.0, "ENDİKASYON": 2.0, "TANIM": 1.5}.get(u["role"], 0.0)
                ftk = set(tokens(" ".join(findings))) - QUERY_STOP
                ovl = len(ftk & set(tokens(u["statement"] + " " + (u["details"] or ""))))
                return -(s + role_bonus + ovl)
            best = sorted(units.values(), key=unit_key)
            h.evidence_units = [u for _, u in best[:per_hyp]]

    # ------------------------------------------------------------------
    # ADIM 4 — AYIRIM: ilk iki hipotezin karşılaştırması
    # ------------------------------------------------------------------
    def discriminate(self, hyps: list[Hypothesis]) -> dict | None:
        if len(hyps) < 2:
            return None
        a, b = hyps[0], hyps[1]

        def ftk(h: Hypothesis) -> set[str]:
            out = set()
            for u in h.evidence_units:
                out |= set(tokens(u["statement"] + " " + (u["details"] or "")))
            return out - QUERY_STOP

        fa, fb = ftk(a), ftk(b)
        only_a = sorted(fa - fb)[:12]
        only_b = sorted(fb - fa)[:12]
        overlap = sorted(fa & fb)[:12]
        margin = (a.score - b.score) / max(a.score, 1e-9)
        return {
            "hypothesis_a": a.name, "hypothesis_b": b.name,
            "distinctive_for_a": only_a, "distinctive_for_b": only_b,
            "shared_terms": overlap, "score_margin": round(margin, 3),
            "separable": margin >= 0.25 or bool(only_a and only_b),
        }

    # ------------------------------------------------------------------
    # ADIM 5 — TAKİP: bilgi kazançlı netleştirme soruları
    # ------------------------------------------------------------------
    def followup_questions(self, hyps: list[Hypothesis], disc: dict | None,
                           max_q: int = 3) -> list[dict]:
        """A'yı B'den ayıracak BULGUYA odaklı sorular üretir (T4).
        Yalnızca: ayrım yoksa VEYA güven bandı yüksek değilse.
        Hipotez adının kendi parçaları (ör. 'birleşik', 'lezyon') soruya
        girmez — soru KLİNİK BULGU hakkında olmalı, ad hakkında değil."""
        if len(hyps) < 2 or disc is None:
            return []
        # her iki hipotez adının tüm parçaları yasaklıdır
        banned = set()
        for name in (disc["hypothesis_a"], disc["hypothesis_b"]):
            banned |= {t for t in tokens(name) if len(t) >= 4}
            banned |= set(norm_tr(name).replace("(", " ").replace(")", " ").split())

        def usable(t: str) -> bool:
            return (len(t) >= 6 and t.isalpha() and t not in banned
                    and not any(t in b or b in t for b in banned)
                    and not any(t.startswith(s) or s.startswith(t) for s in DISC_STOP))

        qs: list[dict] = []
        b_terms = [t for t in disc["distinctive_for_b"] if usable(t)]
        a_terms = [t for t in disc["distinctive_for_a"] if usable(t)]
        # B'ye özgü klinik terimler: 'X var mı?' cevabı A/B ayrımını netleştirir
        for t in sorted(b_terms, key=len, reverse=True):
            qs.append({"question": FOLLOWUP_TEMPLATES[0].format(x=t),
                       "discriminates": f"{disc['hypothesis_b']} lehine",
                       "information_gain": "yüksek" if not disc["separable"] else "orta"})
            if len(qs) >= max_q:
                break
        if not qs:
            for t in sorted(a_terms, key=len, reverse=True):
                qs.append({"question": FOLLOWUP_TEMPLATES[0].format(x=t),
                           "discriminates": f"{disc['hypothesis_a']} aleyhine",
                           "information_gain": "orta"})
                if len(qs) >= max_q:
                    break
        return qs

    # ------------------------------------------------------------------
    # ADIM 6 — KALİBRASYON: kanıt tabanlı güven bandı
    # ------------------------------------------------------------------
    def calibrate(self, hyps: list[Hypothesis], disc: dict | None) -> dict:
        """Güven formülü (aşırı güveni ENGELLEMEK için tasarlandı):
           raw = 25 × kanıt_kalitesi
               + 7 × (eşleşen bulgu sayısı, tavan 5)
               + 4 × (kanıt birimi sayısı, tavan 4)
               + ayrım payı (net ayrım +10, değilse +0)
           Tavan 100; hiçbir koşulda kanıtsız 75+ verilmez.
        """
        if not hyps:
            return {"score": 0, "band": "YOK", "note": "Hipotez üretilemedi — korpus desteği yok"}
        top = hyps[0]
        second = hyps[1] if len(hyps) > 1 else None
        raw = 25.0 * top.calibrator
        raw += 7.0 * min(top.n_matched_findings, 5)
        raw += 4.0 * min(len(top.evidence_units), 4)
        if disc and disc["separable"] and disc["score_margin"] >= 0.25:
            raw += 10.0
        raw = max(0.0, min(raw, 100.0))
        # asla tek kaynaklı + tek bulgulu vakaya 90+ verilmez
        if top.n_matched_findings <= 1 and len(top.evidence_units) <= 1:
            raw = min(raw, 59.0)
        score = int(round(raw))
        band = next(b for lim, b, _ in CONFIDENCE_BANDS if score <= lim)
        note = next(n for lim, _, n in CONFIDENCE_BANDS if score <= lim)
        out = {
            "score": score, "band": band, "note": note,
            "driver": {
                "evidence_weight": round(top.calibrator, 2),
                "matched_findings": top.n_matched_findings,
                "evidence_units": len(top.evidence_units),
                "separable_from_second": bool(disc and disc["separable"]),
                "second_hypothesis": second.name if second else None,
            },
        }
        return out

    # ------------------------------------------------------------------
    # ANA GİRİŞ — tam düşünce izi
    # ------------------------------------------------------------------
    def think(self, query: str, structured: dict | None = None) -> dict:
        u = self.understand(query, structured)
        hyps = self.hypothesize(u["findings"], u["specialties"])
        self.gather_evidence(hyps, u["findings"])
        disc = self.discriminate(hyps)
        conf = self.calibrate(hyps, disc)
        fu = self.followup_questions(hyps, disc) if conf["score"] < 80 else []
        trace = {
            "steps": {
                "1_anlama": {"n_findings": u["n_findings"],
                             "findings": u["findings"][:10],
                             "specialties": u["specialties"]},
                "2_hipotez": [{"name": h.name, "score": h.score,
                               "matched": h.n_matched_findings,
                               "evidence_level_weight": round(h.calibrator, 2)}
                              for h in hyps],
                "3_kanit": {h.name: [{"statement": x["statement"][:180],
                                      "role": x["role"],
                                      "topic": x["topic"],
                                      "source": (x.get("source_file") or "")[:100]}
                             for x in h.evidence_units[:3]]
                            for h in hyps[:3]},
                "4_ayirim": disc,
                "5_takip": fu,
                "6_kalibrasyon": conf,
            },
            "top_hypothesis": hyps[0].name if hyps else None,
            "pmids": hyps[0].pmids if hyps else [],
        }
        return trace

    # ------------------------------------------------------------------
    def render_trace(self, trace: dict, kanit_only: bool = False) -> str:
        """İnsan-okunur düşünce izi (LLM katmanına bağlam olarak verilir).

        kanit_only=True → KANIT ODAKLI İZ: hipotez listesi (ADIM 2) ve
        ayırım (ADIM 4) YAZILMAZ. Gerekçe (pilot n=10 A/B): hipotez
        sıralamasının marjinal tanı katkısı 0 ve gürültülü adaylar LLM'i
        saptırıyor (R0009 IgG4 vakası); kanıt birimleri + kalibrasyon ise
        ölçülen değer katıyor. Kanıt-odaklı iz bu değeri korur, gürültüyü keser.
        """
        L: list[str] = []
        s = trace["steps"]
        L.append("— DÜŞÜNCE İZİ (deterministik, kanıt zincirli) —")
        L.append(f"ADIM 1 ANLAMA: {s['1_anlama']['n_findings']} bulgu; "
                 f"uzmanlık: {', '.join(s['1_anlama']['specialties'])}")
        for f in s["1_anlama"]["findings"][:6]:
            L.append(f"  • {f[:140]}")
        if not kanit_only:
            L.append("ADIM 2 HİPOTEZLER:")
            for h in s["2_hipotez"]:
                L.append(f"  • {h['name']} (skor {h['score']}, {h['matched']} bulgu eşleşmesi)")
        L.append("ADIM 3 KANİT:")
        for hname, units in s["3_kanit"].items():
            for x in units:
                L.append(f"  • {x['statement'][:150]} ({x['role']})")
        if not kanit_only and s["4_ayirim"]:
            d = s["4_ayirim"]
            L.append(f"ADIM 4 AYIRIM: {d['hypothesis_a']} vs {d['hypothesis_b']} "
                     f"(marj {d['score_margin']}, ayrılabilir: {d['separable']})")
        c = s["6_kalibrasyon"]
        L.append(f"ADIM 6 KALİBRASYON: güven {c['score']}/100 [{c['band']}] — {c['note']}")
        if s["5_takip"]:
            L.append("ADIM 5 TAKİP SORULARI:")
            for q in s["5_takip"]:
                L.append(f"  ? {q['question']} ({q['discriminates']})")
        return "\n".join(L)
