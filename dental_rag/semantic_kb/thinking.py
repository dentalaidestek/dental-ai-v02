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


# ---------------------------------------------------------------------------
# ADAY HİJYENİ (v3) — hasta TANISI olmayan kartlar hipotez havuzuna giremez.
# 500-vaka eksik testi (hyp_deficiency_report.json) kanıtı: başarısız vakaların
# top-6'sını yönetim/tedavi/bağlantı kartları dolduruyordu (ör. "Sistemik
# Hastalığın Belirtisi Olarak Periodontitis" 268 vakada, "CAR-T Hücre Tedavisi"
# 153 vakada). Bunlar hasta tanısı DEĞİL; sistemik durumun dental yönetimi /
# ilişki derlemesi / saf tedavi kartıdır. Üç oy katmanında da TEK süzgeç.
# ---------------------------------------------------------------------------
_NOISE_TAILS = (
    "yönetim", "yönetimi", "dental hazırlık", "dental etkiler", "ilişkisi",
    "endikasyonları", "endikasyonlar", "yaklaşım", "genel çerçeve",
    "genel bakış", "klinik uygulamalar", "ayırtıcı tanı", "ayırıcı tanı",
    "diş hekimliğinde", "ajanları", "tedavi öncesi",
)
_NOISE_ANYWHERE = ("belirtisi olarak",)
_TREAT_TAILS = ("tedavi", "tedavisi", "terapi", "terapisi", "kullanımı",
                "hazırlığı", "değerlendirmesi")


def is_diagnosis_card(name: str) -> bool:
    """Kart hasta tanısı olarak hipotez olabilir mi?

    Saf tedavi/yönetim/bağlantı kartları hariç; 'X Tedavisi Sonrası Y' biçimli
    TEDAVİ SONRASI DURUM kartları tanıdır (korunur).
    """
    n = norm_tr(name)
    parts = n.split("—")
    head = parts[0].strip()
    core = re.sub(r"\s*\([^)]*\)$", "", head).strip()
    # em-dash sonundaki ek yönetim/tedavi bağlamıysa kart yönetim kartıdır:
    # "Stabil Anjina Pektoris — İlaç Tedavisi ve Dental Etkileşimler"
    tail = parts[-1].strip() if len(parts) > 1 else ""
    if tail and any(w in tail for w in ("tedavi", "terapi", "yönetim", "etkileşim",
                                         "etkiler", "kullanım", "bazlı", "yaklaşım")):
        return False
    if any(p in n for p in _NOISE_ANYWHERE):
        return False
    # "X Komplikasyonları" tanı kartlarıdır (kemik grefti komplikasyonu vb.);
    # yalnız adında tedavi/terapi de geçenler yönetim kartıdır (CAR-T ...).
    if core.endswith("komplikasyonları") and any(
            w in core for w in ("tedavi", "terapi", "kullanım")):
        return False
    if any(core.endswith(t) for t in _NOISE_TAILS if t != "komplikasyonları"):
        return False
    if any(core.endswith(t) for t in _TREAT_TAILS) and "sonrası" not in core \
            and "sonrasi" not in core:
        return False
    # parantez içi tamamen tedavi/yönetim bağlamı: "Meme Kanseri (Sistemik Tedavi)"
    m = re.search(r"\(([^)]*)\)$", head)
    if m and any(w in m.group(1) for w in ("tedavi", "yönetim", "kullanım", "hazırlık")):
        return False
    return True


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
        # ADAY HİJYENİ v3: is_diagnosis_card() süzgeci burada da uygulanır —
        # yönetim/tedavi/bağlantı kartları (hasta tanısı değil) aday havuzundan
        # çıkar; 500-vaka eksik testi gürültünün ana kaynağı bunlardı.
        # v3 JENERİK TOKEN TEMİZLİĞİ: "hastalık", "değişiklik", "minimal" gibi
        # kart adı tokenları her birimde geçtiği için (c) tarayıcısında gürültü
        # üretir ("Lepra (Hansen Hastalığı)" → 'hastalığ' üzerinden perio biriminden
        # oy alıyordu). Bu tokenlar eşleştirmede kullanılmaz; kart (a) varlık
        # köprüsü ve (b) disease_links yollarıyla hâlâ aday kalır.
        _GENERIC_NAME_TOKENS = {
            "hastalığ", "hastalık", "hastal", "değişiklik", "degisiklik",
            "minimal", "genel", "klinik", "belirt", "tablo", "tablos",
            "sendrom", "sendromu", "durum", "olgu", "hastalarda", "hastane",
        }
        # v3 IDF: birimler üzerinden ters-belge-sıklığı — "ağrı/enfeksiyon/kemik"
        # gibi yaygın tokenlar düşük, "lökoplaki/periradiküler" gibi ayırt edici
        # tokenlar yüksek ağırlık taşır. Kart adı eşleşmesi ayırt edicilikle
        # puanlanır (500-vaka eksik testinin 2. tur gürültü kaynağı).
        import math as _math
        from collections import Counter as _Counter
        df: dict[str, int] = _Counter()
        for u in self.kb.units:
            for t in set(tokens((u.get("statement") or "") + " "
                                + (u.get("details") or "") + " "
                                + (u.get("topic") or ""))):
                df[t] += 1
        n_units = max(1, len(self.kb.units))
        self._idf: dict[str, float] = {
            t: _math.log(n_units / c) for t, c in df.items()}
        self._idf_default = _math.log(n_units)  # hiçbir birimde geçmeyen token
        self._card_tokens: dict[str, set[str]] = {}
        self._card_idf_sum: dict[str, float] = {}
        for d in self.kb.entities["diseases"]:
            if not is_diagnosis_card(d["name"]):
                continue
            toks = {t for t in tokens(d["name"])
                    if len(t) >= 5 and t not in _GENERIC_NAME_TOKENS}
            if toks:
                self._card_tokens[d["name"]] = toks
                self._card_idf_sum[d["name"]] = sum(
                    self._idf.get(t, self._idf_default) for t in toks)

        # v3 (d) KATMANI — KART-TANIMI BM25 DİZİNİ: her tanı kartının tanım
        # birimleri (entity_units köprüsü) tek belge halinde; bulgu metni
        # doğrudan kart TANIMINDA aranır. Not-birimleri gürültülü olduğundan
        # (a)(b)(c) katmanlarının ulaşamadığı kartlar (ör. periradiküler kist
        # — pedo pulpa notları üzerinden değil, kendi tanımı üzerinden) bu
        # katmanla aday olur.
        self._def_names: list[str] = []
        def_texts: list[str] = []
        for d in self.kb.entities["diseases"]:
            if not is_diagnosis_card(d["name"]):
                continue
            parts = []
            for uu in self.kb.entity_units(d["name"], top_k=12):
                parts.append((uu.get("statement") or "") + " "
                             + (uu.get("details") or ""))
            text = " ".join(parts)[:3000]
            if len(text) >= 60:
                self._def_names.append(d["name"])
                def_texts.append(text)
        self._def_tf: list[dict] = []
        for t in def_texts:
            tf = defaultdict(int)
            for tok in tokens(t):
                if len(tok) >= 3:
                    tf[tok] += 1
            self._def_tf.append(tf)
        n_docs = max(1, len(self._def_tf))
        ddf: dict[str, int] = defaultdict(int)
        for tf in self._def_tf:
            for t in tf:
                ddf[t] += 1
        self._def_idf: dict[str, float] = {t: _math.log(n_docs / c) for t, c in ddf.items()}
        self._def_len = [sum(tf.values()) for tf in self._def_tf]
        self._def_avg = max(1.0, sum(self._def_len) / n_docs)

    # jenerik semptom kelimeleri — tek başlarına tanı KARTI tanımlamaz
    _SYMPTOM_GENERIC = {
        "ağrı", "ağrilar", "sızı", "şişlik", "şiş", "kızarıklık", "kızarık",
        "kanama", "enfeksiyon", "ateş", "ödem", "hassasiyet", "iltihap",
        "süpürasyon", "akıntı", "lezyon", "ülser", "rahatsızlık", "hastalık",
        "bulgu", "belirti", "şikayet", "problemi", "bozukluk", "rahatsız",
    }

    def _search_card_defs(self, query: str, top_k: int = 6) -> list[tuple[str, float]]:
        """(d) katmanı: bulgu metnini kart TANIM belgelerinde ara (BM25).

        Ayırt edicilik şartı: eşleşen tokenların içinde en az BİR adet
        jenerik-semptom olmayan token olmalı ("ağrı+şişlik" tek başına
        apse/enfeksiyon kartlarını tetikleyemez; "pulpa" veya "protez"
        gibi ayırt edici bir token da eşleşmeli).
        """
        q = {t for t in tokens(query) if len(t) >= 3 and t not in QUERY_STOP}
        if not q:
            return []
        k1, b = 1.4, 0.72
        out: list[tuple[str, float]] = []
        for i, tf in enumerate(self._def_tf):
            score = 0.0
            matched = set()
            for t in q:
                if t not in tf:
                    continue
                matched.add(t)
                idf = self._def_idf.get(t, 0.0)
                score += idf * (tf[t] * (k1 + 1)) / (
                    tf[t] + k1 * (1 - b + b * self._def_len[i] / self._def_avg))
            if score > 0 and (matched - self._SYMPTOM_GENERIC):
                out.append((self._def_names[i], score))
        out.sort(key=lambda x: -x[1])
        return out[:top_k]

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
            if is_diagnosis_card(dis["name"]):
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
                spec_mult = 1.8 if u.get("specialty") in specialties else 1.0
                # (b) disease_links — metin destekliyse tam, değilse zayıf işaret oyu
                for dname in (u.get("disease_links") or []):
                    dcard = card.get(norm_tr(dname))
                    if dcard is None:  # tanı kartı değil (yönetim/tedavi/bağlantı) → aday olamaz
                        continue
                    name_toks = {t for t in tokens(dname) if len(t) >= 5}
                    supported = bool(name_toks & unit_toks)
                    raw[dcard["name"]].append(
                        min(s / 4.0, 3.0) * spec_mult * (1.0 if supported else 0.3))
                    if supported:
                        text_supported[dcard["name"]] = True
                # (c) metin tarayıcı — birim metninde geçen kart adları.
                # v3 AYRIMI: eşleşmenin İFADE metninde geçen kısmı varsa tam oy
                # (birim gerçekten o konuyu anlatıyor); eşleşme YALNIZ konu
                # başlığında kalıyorsa (kartın kendi bölüm başlığı üzerinden
                # kendine oy vermesi) kart adının ≥%75'i kapsanmadan tam oy yok.
                stmt_toks = set(tokens((u.get("statement") or "") + " "
                                       + (u.get("details") or "")))
                _idf = self._idf
                _idf_default = self._idf_default
                for dname, name_toks in self._card_tokens.items():
                    inter = name_toks & unit_toks
                    if not inter:
                        continue
                    # IDF-ağırlıklı kapsama: yalnız yaygın kelimeler ("ağrı",
                    # "enfeksiyon") eşleşmişse kapsam düşük kalır.
                    wsum = self._card_idf_sum[dname]
                    if wsum <= 0:
                        continue
                    wcov = sum(_idf.get(t, _idf_default) for t in inter) / wsum
                    in_stmt = bool(inter & stmt_toks)
                    diag_mult = 1.3 if u.get("role") == "TEŞHİS" else 1.0
                    if in_stmt and wcov >= 0.20:
                        raw[dname].append(min(s / 3.5, 3.0) * (0.35 + 0.65 * wcov)
                                          * spec_mult * diag_mult)
                        text_supported[dname] = True
                    elif wcov >= 0.75:
                        raw[dname].append(min(s / 5.0, 1.0) * spec_mult)
                        text_supported[dname] = True
            # (d) kart-tanımı oyları — bulgu, kartın kendi tanım metnine
            # benziyorsa doğrudan aday olur (not-gürültüsünden bağımsız).
            for dname, s_def in self._search_card_defs(f, top_k=6):
                if dname in card:
                    raw[dname].append(min(s_def / 6.0, 2.8))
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
                    dcard = card.get(norm_tr(dname))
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
