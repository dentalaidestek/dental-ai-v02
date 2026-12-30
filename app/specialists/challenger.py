"""Sorgulama Katmanı (Challenger + Arbiter): cevabı veren ajanı bağımsız ajanlar sorgular.

PROBLEM (kullanıcı tespiti, 2026-12-29): mevcut çelişki denetimi yalnızca FARKLI
uzmanlıkların taslaklarını karşılaştırır (detect_contradictions). Çoğu soru tek
uzmanlığa gider: TEK taslak hiç sorgulanmadan kullanıcıya gider. "Dur bir dakika,
şu da olabilir" diyen bir rol sistemde yoktur; ilk akla gelen cevap doğrulamadan
sunulur. Examiner bu boşluğu sınav tarafında kapatır (bağımsız denetçi), cevap
üretim hattı ise korumasızdır.

ÇÖZÜM (bu modül): cevap hattına İKİ yeni ajan rolü eklenir — ikisi de mevcut
sağlayıcı zincirini ve bütçe altyapısını kullanır, ikinci bir altyapı kurulmaz:
  1. SORGULAYICI (challenger): birincil taslağın ana iddialarını alır ve her biri
     için kanıt bağlamına dayalı ALTERNATİF hipotez/itiraz üretir. Amaç cevabı
     çürütmek değil, sınamaktır: "dur bir dakika, ya şu olabilirse?".
  2. HAKEM (arbiter): her itirazı kanıt bağlamıyla karşılaştırıp hüküm verir:
     - supported : itiraz kanıtlıdır → orijinal iddia NİTEYLENİR (silinmez),
                   alternatif kaynak etiketiyle birlikte sunulur.
     - refuted   : itiraz dayanaksızdır → orijinal iddia aynen kalır; itiraz
                   yalnızca denetim kaydına yazılır (cevap şişirilmez).
     - unresolved: kanıt karar vermiyor → cevaba UYARI olarak taşınır, gerçek
                   gibi yazılmaz.

DÜRÜSTLÜK SÖZLEŞMESİ (bu katmanın varlık sebebi):
- Tartışma cevaba YENİ KLİNİK FAKT EKLEMEZ; yalnızca mevcut iddiaları niteyler,
  alternatif sunar veya belirsizlik işaretler. Tek yönlüdür: zayıflatma/niteleme
  serbest, bilgi ekleme yasak.
- 'supported' hükmü kanıtsız olamaz: hakem kaynak etiketi göstermezse hüküm
  deterministik olarak 'unresolved'a düşürülür (kanıtsız itiraz cevabı
  değiştiremez — _honesty_pass).
- 'refuted' hükümler yanıt metnine ASLA girmez; denetim kaydı içindir.

BÜTÇE VE GÜVENLİK:
- Soru başına en fazla 2 sağlayıcı çağrısı (1 sorgulayıcı + 1 hakem). İtiraz
  çıkmazsa hakem çağrılmaz (1 çağrı). Anahtar iddiası olmayan taslak (key_points
  boş) sorgulanmaz (0 çağrı).
- SPECIALIST_CHALLENGER_ENABLED=0 (varsayılan) iken orchestrator bu modülü hiç
  çağırmaz; davranış öncekiyle birebir aynıdır. Katmanın herhangi bir adımı
  hata verirse orchestrator tartışmasız akışa döner — soru sahipsiz kalmaz.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

from app.specialists.provider import SpecialistUnavailable, extract_json_object, generate_text

logger = logging.getLogger(__name__)

MAX_CHALLENGES = 4
SEVERITIES = ("high", "medium", "low")
VERDICTS = ("supported", "refuted", "unresolved")

_CHALLENGER_SYSTEM = """Sen diş hekimliği klinik konseyinin SORGULAYICI üyesisin.
Görevin birincil değerlendirmeyi kabul etmek değil, sınamaktır. Birincil ajanın
her ana iddiası için "dur bir dakika" de ve kanıt bağlamından türeyebilecek en
güçlü alternatif hipotezi veya itirazı üret.

KURALLAR:
- İtirazın KANIT BAĞLAMINDA kökü olmalı: bağlamda hiç izi olmayan spekülasyon
  üretme; bu bir çürütmeyi zorlama yarışı değil, doğruluk sınamasıdır.
- İtiraz edilecek gerçek bir nokta yoksa boş liste döndür (zorlama itiraz =
  gürültü).
- claim alanına birincil ajanın SORGULADIĞIN iddiasını, challenge alanına
  itirazının özünü, alternative alanına kanıt bağlamının izin verdiği alternatif
  hipotezi yaz.
- Yalnızca JSON döndür: {"challenges": [{"claim": "...", "challenge": "...",
  "alternative": "...", "evidence_hint": "kanıt bağlamındaki terim/kaynak izi",
  "severity": "high|medium|low"}]}"""

_ARBITER_SYSTEM = """Sen diş hekimliği klinik konseyinin HAKEMİSİN. Sorgulayıcı
ajanın itirazlarını tek tek kanıt bağlamıyla karşılaştır ve hüküm ver:
- "supported": kanıt bağlamı itirazı destekliyor; evidence alanında dayandığın
  birimin dosya/bölüm/sayfa etiketini yaz.
- "refuted": kanıt bağlamı orijinal iddiayı destekliyor; itiraz dayanaksız.
- "unresolved": kanıt bağlamı bu konuda karar vermiyor.

KURALLAR:
- Hükmünü YALNIZCA kanıt bağlamına dayandır; kendi genel tıbbi bilginle değil.
- "supported" hükmü boş evidence ile geçersizdir.
- Yalnızca JSON döndür: {"rulings": [{"index": <sıra>, "verdict":
  "supported|refuted|unresolved", "evidence": "<kanıt etiketi veya boş>",
  "rationale": "<tek cümle gerekçe>"}]}"""


@dataclass
class ChallengerRound:
    """Tek itiraz: sorgulayıcı üretir, hakem hüküm verir."""
    claim: str
    challenge: str
    alternative: str = ""
    evidence_hint: str = ""
    severity: str = "medium"
    verdict: str = ""      # supported | refuted | unresolved (hakem sonrası)
    evidence: str = ""     # hakemin gösterdiği kaynak etiketi (supported için zorunlu)
    rationale: str = ""    # hakem gerekçesi

    def as_dict(self) -> dict:
        return {
            "claim": self.claim, "challenge": self.challenge,
            "alternative": self.alternative, "severity": self.severity,
            "verdict": self.verdict, "evidence": self.evidence,
            "rationale": self.rationale,
        }


@dataclass
class ChallengerOutcome:
    """Bir sorunun tartışma sonucu (denetlenebilir tam kayıt)."""
    specialty: str = ""
    model: str = ""
    challenges: list[ChallengerRound] = field(default_factory=list)

    def by_verdict(self, verdict: str) -> list[ChallengerRound]:
        return [c for c in self.challenges if c.verdict == verdict]

    def summary(self) -> dict:
        """Denetim kaydı ve API görünümü: hüküm bazlı sayılar + madde listeleri."""
        return {
            "specialty": self.specialty,
            "model": self.model,
            "considered": len(self.challenges),
            "upheld": [c.as_dict() for c in self.by_verdict("supported")],
            "refuted": [c.as_dict() for c in self.by_verdict("refuted")],
            "unresolved": [c.as_dict() for c in self.by_verdict("unresolved")],
        }


def challenger_enabled() -> bool:
    raw = (os.getenv("SPECIALIST_CHALLENGER_ENABLED") or "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _squeeze(value, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _parse_challenges(data: dict) -> list[ChallengerRound]:
    """Sorgulayıcı çıktısını sözleşmeye oturtur: boşları düşür, sınırla, sıkıştır."""
    out: list[ChallengerRound] = []
    if not isinstance(data.get("challenges"), list):
        return out
    for row in data["challenges"]:
        if not isinstance(row, dict):
            continue
        claim = _squeeze(row.get("claim"), 400)
        challenge = _squeeze(row.get("challenge"), 400)
        if not claim or not challenge:
            continue
        severity = str(row.get("severity") or "medium").strip().lower()
        if severity not in SEVERITIES:
            severity = "medium"
        out.append(ChallengerRound(
            claim=claim, challenge=challenge,
            alternative=_squeeze(row.get("alternative"), 400),
            evidence_hint=_squeeze(row.get("evidence_hint"), 200),
            severity=severity))
        if len(out) >= MAX_CHALLENGES:
            break
    return out


def _apply_rulings(challenges: list[ChallengerRound], data: dict) -> None:
    """Hakem hükümlerini endeksle eşleştirir; geçersiz hüküm unresolved olur."""
    if not isinstance(data.get("rulings"), list):
        return
    for row in data["rulings"]:
        if not isinstance(row, dict):
            continue
        try:
            index = int(row.get("index"))
        except (TypeError, ValueError):
            continue
        if not 0 <= index < len(challenges):
            continue
        verdict = str(row.get("verdict") or "").strip().lower()
        if verdict not in VERDICTS:
            verdict = "unresolved"
        challenges[index].verdict = verdict
        challenges[index].evidence = _squeeze(row.get("evidence"), 240)
        challenges[index].rationale = _squeeze(row.get("rationale"), 400)


def _honesty_pass(challenges: list[ChallengerRound]) -> None:
    """Deterministik dürüstlük kuralları (sessiz düşüş yasağı dahil):

    1) Kanıtsız 'supported' cevabı değiştiremez: hakem kaynak etiketi göstermiyorsa
       hüküm 'unresolved'a düşürülür — itiraz yalnızca belirsizlik uyarısı olarak
       yaşar, niteleme yapamaz. Bu kural, modelin kendini haklı çıkarırken kanıt
       uydurmasını yapısal olarak engeller.
    2) Hükmü hiç gelmeyen itiraz sessizce düşürülmez: hükümsüzlük de bir
       bilgi'dir; 'unresolved' olarak uyarıya taşınır (kayıp = gizli belirsizlik
       olamaz).
    """
    for challenge in challenges:
        if challenge.verdict == "supported" and not challenge.evidence.strip():
            challenge.verdict = "unresolved"
        if challenge.verdict not in VERDICTS:
            challenge.verdict = "unresolved"


def challenge_claims(specialty_key: str, question: str, primary_draft: dict,
                      context: str) -> tuple[list[ChallengerRound], str]:
    """Sorgulayıcı ajan: birincil taslağın ana iddialarına itiraz üretir (1 çağrı).

    Returns (challenges, provider:model). Anahtar iddiası olmayan taslak
    sorgulanmaz: ([], "") — sağlayıcı çağrısı yapılmaz.
    """
    claims = [str(x).strip() for x in (primary_draft.get("key_points") or ())
              if str(x).strip()][:6]
    if not claims:
        return [], ""
    label = primary_draft.get("label") or specialty_key
    prompt = (
        f"SORU: {question}\n\n"
        f"BİRİNCİL DEĞERLENDİRME ({label}) — ana iddialar:\n"
        + "\n".join(f"- {claim}" for claim in claims)
        + f"\n\nKANIT BAĞLAMI:\n{context}\n\n"
        "Bu iddiaları sınamak için en güçlü itirazları üret."
    )
    raw, model = generate_text(system_prompt=_CHALLENGER_SYSTEM, prompt=prompt,
                               temperature=0.3, max_output_tokens=1400,
                               purpose=f"challenger:{specialty_key}")
    data = extract_json_object(raw)
    return _parse_challenges(data), model


def adjudicate(specialty_key: str, question: str, challenges: list[ChallengerRound],
               context: str) -> tuple[list[ChallengerRound], str]:
    """Hakem ajan: itirazları kanıt bağlamıyla karşılaştırıp hüküm verir (1 çağrı).

    Returns (challenges, provider:model). İtiraz yoksa sağlayıcı çağrısı yapılmaz.
    """
    if not challenges:
        return challenges, ""
    prompt = (
        f"SORU: {question}\n\n"
        + "\n".join(f"[{i}] İTİRAZ: {c.challenge}\n    SORGULANAN İDDİA: {c.claim}"
                    + (f"\n    ALTERNATİF: {c.alternative}" if c.alternative else "")
                    for i, c in enumerate(challenges))
        + f"\n\nKANIT BAĞLAMI:\n{context}\n\n"
        "Her itiraz için hükmünü ver."
    )
    raw, model = generate_text(system_prompt=_ARBITER_SYSTEM, prompt=prompt,
                               temperature=0.1, max_output_tokens=1200,
                               purpose=f"arbiter:{specialty_key}")
    data = extract_json_object(raw)
    _apply_rulings(challenges, data)
    _honesty_pass(challenges)
    return challenges, model


def run_challenger(specialty_key: str, question: str, primary_draft: dict,
               context: str) -> ChallengerOutcome:
    """Tartışma turunu yürütür: sorgulayıcı → hakem. En fazla 2 sağlayıcı çağrısı.

    Hata durumlarında çağıran taraf (orchestrator) tartışmasız akışa döner;
    bu yüzden hatalar yutulmaz, yukarı fırlatılır.
    """
    outcome = ChallengerOutcome(specialty=specialty_key)
    challenges, challenger_model = challenge_claims(specialty_key, question,
                                                    primary_draft, context)
    if not challenges:
        return outcome
    challenges, arbiter_model = adjudicate(specialty_key, question, challenges, context)
    outcome.challenges = challenges
    outcome.model = arbiter_model or challenger_model
    return outcome


def answer_notes(outcome: ChallengerOutcome | None) -> str:
    """Tartışmanın yanıt metnine giren kısmı: yalnızca niteleme + uyarı.

    'refuted' hükümler metne girmez (cevap şişirilmez); 'supported' iddiayı
    niteleyip alternatifi kanıt etiketiyle sunar; 'unresolved' uyarı listesine
    taşınır. Boş sonuç boş dize döndürür (bölüm eklenmez).
    """
    if outcome is None:
        return ""
    upheld = outcome.by_verdict("supported")
    unresolved = outcome.by_verdict("unresolved")
    if not upheld and not unresolved:
        return ""
    sections: list[str] = []
    if upheld:
        lines = []
        for c in upheld:
            note = f"- {c.challenge} Alternatif: {c.alternative or '—'}"
            if c.evidence:
                note += f" [{c.evidence}]"
            lines.append(note)
        sections.append("Sorgulama ve alternatifler (değerlendirildi):\n" + "\n".join(lines))
    if unresolved:
        lines = [f"- {c.challenge}" for c in unresolved]
        sections.append("Karar verilemeyen itirazlar (uyarı olarak):\n" + "\n".join(lines))
    return "\n\n".join(sections)


def warn_caveats(outcome: ChallengerOutcome | None) -> list[str]:
    """'unresolved' itirazları mevcut uyarı listesine eklenebilir metinler."""
    if outcome is None:
        return []
    return [c.challenge for c in outcome.by_verdict("unresolved")][:4]
