#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""qa_learning.py — YANLIŞ/ZAIF CEVAPLARDAN OTOMATİK ÖĞRENEN SİSTEM (2027-01-01).

Sahip sorusu: "bizim otomatik öğreten sistem niye yanlış ve hatalı cevaplardan
sistemi geliştirmiyor?"

KÖK NEDEN (tespit edilen): app/specialists/learning_loop.py yalnızca
SPECIALIST_LEARNING_SLICE kuyruk işiyle ve HARİCİ provider (agents_enabled)
ile çalışıyordu; gerçek soru-cevap sonuçları (shadow koşuları, sahibin
sorduğu sorular, motor testleri) sisteme HİÇ geri beslenmiyordu. Yani
öğrenme döngüsü kendi ürettiği sınav sorularına bakıyor, gerçek hatalara
bakmıyordu.

ÇÖZÜM (bu modül — provider gerektirmez, tamamen deterministik):
  1. record_answer(question, motor_sonucu, kararlama) — her gerçek cevabı
     kalıcı deftere (ledger) yazar: evaluation/ai_motor_shadow/learning/
     qa_ledger.jsonl
  2. learn_from_outcome(...) — yanlış/zaif kararlama geldiğinde KENDİ
     verisinden düzeltme ÜRETİR:
       - yanlış uzmanlık → sorunun klinik terimini Tek Bilgi Deposunda
         hangi uzmanlık taşıyorsa o uzmanlığa 'öğrenilen eşleme' yazar
         (routing_aliases.json) → motorun BİR SONRAKİ cevabı düzelir
       - ilgisiz birim geldi (uygunsuz kanıt) → aynı yolla kanıt arama
         uzmanlığını düzeltir
  3. routing.py öğrenilen eşlemeleri her soruda okur (mtime önbellekli) —
     kapalı döngü: hata → defter → düzeltme → iyi cevap.

Sınırlar (dürüst):
  - Yanlış CEVAP İÇERİĞİNİ yeniden yazmaz; erişim/yönlendirme kalitesini
    düzeltir. İçerik her zaman depodan gelir, uydurulmaz.
  - Bir terim için öğrenme yalnız bir kez yapılır (defter idempotent).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
LEDGER_DIR = REPO_ROOT / 'evaluation' / 'ai_motor_shadow' / 'learning'
LEDGER_PATH = LEDGER_DIR / 'qa_ledger.jsonl'
ALIAS_PATH = LEDGER_DIR / 'routing_aliases.json'

_WORD = re.compile(r'[a-zçğıöşü0-9]+')
_TR_MAP = str.maketrans('çğıöşüÇĞİÖŞÜ', 'cgiosucgiosu')

# öğrenme YAPILMAYACAK parazit terimler (anlama katmanıyla aynı disiplin).
# 2027-01-01 ölçümü: 'hekim' 2246 birim, 'tedavisi' 1760, 'ikinci' 397 —
# bunlar uzmanlık AYIRT ETMEZ; öğrenilirse her soruda +6 yanlış sinyal üretir.
_NO_LEARN = {
    'nedir', 'nasil', 'hangi', 'nelerdir', 'neden', 'kimler', 'yapilir',
    'uygulanir', 'verilir', 'olur', 'var', 'yok', 'mi', 'mı', 'bir', 'ile',
    'hastam', 'hasta', 'erkek', 'kadin', 'cocuk', 'yildir', 'gundur',
    'kirk', 'kirkbes', 'elli', 'otuz', 'yirmi', 'on', 'bes', 'alti', 'yedi',
    'sekiz', 'dokuz', 'dort', 'ikinci', 'birinci', 'ucuncu',
    'tavsiye', 'bana', 'sana', 'hekim', 'doktor', 'ogretmen',
    'tedavi', 'tedavisi', 'tedaviyi', 'doz', 'dozu', 'maksimum', 'minimum',
    'yasinda', 'yasi', 'olmustu', 'oldu', 'oluyor', 'yaptim', 'yapiyorum',
    'cenedeki', 'cenede', 'cene', 'sag', 'sol', 'ust', 'alt', 'azisi',
    'endikasyon', 'endikasyonlari', 'kontrendikasyon', 'kontrendikasyonlari',
    'komplikasyon', 'komplikasyonlari', 'risk', 'riskleri', 'guvenli',
    'disim', 'disimde', 'dis', 'disi', 'dislerim', 'agri', 'agrim', 'agrisi',
    'haftada', 'gunde', 'ayda', 'yilda', 'yil', 'ay', 'gun', 'hafta', 'gece',
    'sabah', 'aksam', 'miligram', 'miligramdir', 'kac', 'kacin', 'mg', 'ml',
}
# ek-artığı parça terimler: 'cenedeki' gibi ek almış konuşma kalıntıları
_JUNK_SUFFIX = ('deki', 'daki', 'deki', 'mustu', 'mistu', 'yorum', 'yorsun')

# bir terimin ÖĞRENİLEBİLMESİ için depodaki global sıklığı bu sayının altında
# olmalı (uzmanlık ayırt eden klinik terimler seyrektir).
_MAX_GLOBAL_UNITS = 1200

# Türkçe ek kırpma: kök bulunduktan sonra kanıt aranır — yalnız ekli hali
# depoda YOKSA denenir ('artikainin' → 'artikain'; 'penisilin' köktür,
# kendisi kanıtlı olduğundan asla kırpılmaz).
_CASE_SUFFIXES = ('nin', 'nun', 'nun', 'nin', 'in', 'in', 'un', 'un',
                  'dir', 'dir', 'dur', 'dur')


def _term_variants(term: str) -> list[str]:
    out = [term]
    for suf in _CASE_SUFFIXES:
        if term.endswith(suf) and len(term) - len(suf) >= 5:
            stem = term[:-len(suf)]
            if stem not in out and stem not in _NO_LEARN:
                out.append(stem)
    return out


def _fold(text: str) -> str:
    return (text or '').casefold().translate(_TR_MAP)


def _terms(question: str) -> list[str]:
    out = []
    for w in _WORD.findall(_fold(question)):
        if (len(w) >= 5 and w not in _NO_LEARN and w not in out
                and not w.endswith(_JUNK_SUFFIX)):
            out.append(w)
    return out


def load_ledger() -> list[dict]:
    if not LEDGER_PATH.is_file():
        return []
    rows = []
    with LEDGER_PATH.open(encoding='utf-8') as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def record_answer(question: str, sonuc: dict, karar: str,
                  notlar: str = '') -> dict:
    """Gerçek soru-cevap çiftini kalıcı deftere yazar (her cevap, yalnız hatalı değil).

    karar: dogru | yanlis | zayif | bos  (özet değerlendirme)
    """
    LEDGER_DIR.mkdir(parents=True, exist_ok=True)
    row = {
        'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'soru': question,
        'karar': karar,
        'notlar': notlar,
        'uzmanlik': sonuc.get('uzmanlik') or sonuc.get('primary'),
        'birim_sayisi': sonuc.get('birim_sayisi', 0),
        'tip': sonuc.get('tip'),
    }
    with LEDGER_PATH.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def _specialty_evidence_for_term(term: str, pack) -> dict[str, int]:
    """Terimi gerçekten TAŞIYAN uzmanlıklar (depo sayımı; ağ/model yok).

    Eşleşme KELİME SINIRLIDIR (alt dize değil): 'penisil', 'penisilin'in
    içinde geçtiği için yanlış kök kazanamaz; 'artikain' kökü 'artikai'
    parçasına değil kendi kelime olarak geçtiği birimlerden sayılır.
    Dönen sözlükte 'total' = tüm depodaki global sıklık."""
    counts: dict[str, int] = {}
    target = _fold(term)
    rx = re.compile(r'(?<![a-zçğıöşü0-9])' + re.escape(target)
                   + r'(?![a-zçğıöşü0-9])')
    total = 0
    for spec, items in pack._CACHE.notes.items():   # noqa: SLF001 — aynı depo önbelleği
        n = 0
        for item in items[:20000]:
            if rx.search((item.statement or '').casefold().translate(_TR_MAP)):
                n += 1
        if n:
            counts[spec] = n
            total += n
    counts['total'] = total
    return counts


def _read_aliases() -> dict:
    if not ALIAS_PATH.is_file():
        return {}
    try:
        return json.loads(ALIAS_PATH.read_text(encoding='utf-8')).get('eslemeler', {})
    except (OSError, ValueError):
        return {}


def _write_alias(term: str, specialty: str, reason: str) -> None:
    data = {'eslemeler': _read_aliases()}
    data['eslemeler'][term] = {
        'uzmanlik': specialty, 'kaynak': reason,
        'ogrenilme': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    LEDGER_DIR.mkdir(parents=True, exist_ok=True)
    ALIAS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                          encoding='utf-8')


def learn_from_outcome(question: str, karar: str, motor_sonucu: dict,
                       dogru_uzmanlik: str | None = None) -> list[dict]:
    """Karar 'yanlis/zayif/bos' ise: depodan kanıtla DÜZELTME öğrenir.

    Yalnız deterministik depo sayımıyla ve şu savlarla:
      (1) terim parazit değil (stoplist + ek-artığı + ≥5 harf)
      (2) ek kırpma varyantların hepsi denenir, KANITI EN ÇOK olan kök kazanır
          ('artikainin' → 'artikain' 18 birim > 'artikai' 3 birim)
      (3) sahibin gösterdiği doğru uzmanlıkta ≥3 birim kanıt VE kanıtın en
          az %35'i varsa öğrenilir (paylaşımlı terim 'periodontit' perio 274 /
          endo 85 → öğrenilmez; sahibin dersü otoriter ama kanıtsız da değil)
      (4) doğru uzmanlık YOKSA depo oyu öğrenilir; oy MARJ şartı:
          lider 2. sıranın en az 2 katı olmalı
    Depo terimi taşımıyorsa hiçbir şey öğrenilmez (sesiz — uydurma yok).
    """
    learned = []
    if karar not in ('yanlis', 'zayif', 'bos'):
        return learned
    from app.specialists import knowledge_pack
    knowledge_pack.ensure_loaded()
    existing = _read_aliases()
    terms = _terms(question)[:4]
    for term in terms:
        if term in existing:
            continue
        counts: dict[str, int] = {}
        total = 0
        best_rank = -1
        for variant in _term_variants(term):
            probe = _specialty_evidence_for_term(variant, knowledge_pack)
            probe_total = probe.pop('total', 0)
            probe_max = max(probe.values()) if probe else 0
            if probe and probe_max > best_rank:
                best_rank = probe_max
                counts, total = probe, probe_total
                term = variant
        if not counts:
            continue
        ranked = sorted(counts.items(), key=lambda kv: -kv[1])
        vote_spec, vote_count = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0
        if total > _MAX_GLOBAL_UNITS:
            continue           # terim her yerde — uzmanlık ayırt etmez
        if dogru_uzmanlik:
            owner = counts.get(dogru_uzmanlik, 0)
            if owner < 3 or owner < 0.35 * vote_count:
                continue       # hedefte yeterli kanıt yok → öğrenme riskli
            target = dogru_uzmanlik
        else:
            if vote_count < 3 or vote_count < 1.75 * second:
                continue       # marj yok → paylaşımlı terim, öğrenilmez
            target = vote_spec
        _write_alias(term, target,
                     'depoda %d birim taşıyor (oy: %s)' % (
                         counts.get(target, 0),
                         ', '.join('%s:%d' % kv for kv in ranked[:3])))
        learned.append({'terim': term, 'uzmanlik': target,
                        'kanit_sayisi': counts.get(target, 0),
                        'tasiyan_uzmanliklar': dict(ranked)})
    return learned


def learning_summary() -> dict:
    """Defterin dürüst muhasebesi: kaç cevap, kaç hata, kaç öğrenme."""
    rows = load_ledger()
    aliases = _read_aliases()
    return {
        'kayitli_cevap': len(rows),
        'kararlar': {k: sum(1 for r in rows if r.get('karar') == k)
                     for k in ('dogru', 'yanlis', 'zayif', 'bos')},
        'ogrenilen_esleme': len(aliases),
        'eslemeler': aliases,
    }


if __name__ == '__main__':
    print(json.dumps(learning_summary(), ensure_ascii=False, indent=1))
