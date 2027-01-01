#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""case_flow.py — VAKA AKIŞI: motor, olgu girdisini VAKA YAPISINDA yanıtlar.

Sahip emri (2027-01-01): "sesli muayene sorusunu KENDİSİ anlayıp o yapıya
göre cevap vermeli". Bu katman, understanding.py vaka/sesli tip dediğinde
devreye girer (bilgi sorularına KARIŞMAZ) ve cevabı klinik olgu sırasıyla
kurar:

  1. ANAMNEZ KARTLARI   — motordan çıkan olgular (belirti, süre, ilaç, alerji,
                          gebelik, olumsuzlama; konuşmacı tespiti)
  2. EKSİK ANAMNEZ      — 7 alandan eksik olan 'sorgulanmalı' olarak çıkar
                          (academic_adapter iskeleti, dalın kendi katmanı)
  3. TANI ADAYLARI      — belirti kümesinden adaylar; HER ADAY Tek Bilgi
                          Deposunda DOĞRULANIR (kanıt yoksa aday gösterilmez)
  4. TEDAVİ/KARAR       — doğrulanan adayların TEDAVİ/KARAR KURALI birimleri
  5. RİSK BAYRAKLARI    — deterministik kural çiftleri (ilaç×işlem; academic_adapter)
  6. NETLEŞTİRME        — hekimin sorması gereken sorular
  7. KAYNAKLAR          — dosya + sayfa (uydurma yok)

Tüm erişim app.specialists (Tek Bilgi Deposu, knowledge_unified, 114.563
birim) üzerinden; ağ çağrısı yoktur. Bilgi yoksa dürüst boşluk bırakılır.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from dental_rag.understanding import Understanding, SYMPTOM_TR, understand

ANAMNESIS_FIELDS_TR = {
    'chief_complaint': 'ana şikayet',
    'medical_history': 'tıbbi öykü',
    'medications': 'kullandığı ilaçlar',
    'allergies': 'alerji durumu',
    'dental_history': 'diş hekimliği öyküsü',
    'family_history': 'aile öyküsü',
    'oral_habits': 'ağız alışkanlıkları',
}

# deterministik risk çiftleri (academic_adapter.OFFLINE_RISK_RULES ile aynı
# disiplin: hasta terimi × işlem terimi; yeni risk ÜRETMEZ)
RISK_RULES = (
    ('MRONJ riski',
     ('bisfosfonat', 'denosumab', 'zoledron', 'alendronat'),
     ('çekim', 'implant', 'cerrahi', 'çektir', 'soket', 'sallan'),
     'Antirezorptif ilaç öyküsü + çekim/cerrahi planı veya sallanan diş: MRONJ riski hekim kontrolü gerektirir.'),
    ('Kanama riski',
     ('warfarin', 'apiksaban', 'rivaroksaban', 'dabigatran', 'kan sulandır', 'kumadin', 'aspirin'),
     ('çekim', 'cerrahi', 'implant', 'çektir', 'kanama'),
     'Antikoagülan kullanımı + cerrahi planı: kanama kontrolü gerektirir.'),
    ('Alerji × ilaç riski',
     ('alerji', 'alerjim', 'tahammül', 'döküntü'),
     ('anestezi', 'iğne', 'lidokain', 'artikain', 'penisilin', 'antibiyotik', 'sefalosporin'),
     'Bildirilen alerji + anestezi/antibiyotik planı: çapraz alerji kontrolü gerektirir.'),
    ('Gebelik × görüntüleme/ilaç',
     ('gebe', 'hamile', 'gebelik', 'emzir'),
     ('film', 'röntgen', 'radyografi', 'antibiyotik', 'anestezi', 'sedasyon',
      'tedavi', 'dolgu', 'plan'),
     'Gebelik bildirimi + görüntüleme/tedavi planı: tıbbi gereklilik ve güvenlik kontrolü gerektirir.'),
    ('Diyabet × iyileşme',
     ('diyabet', 'şeker hastası', 'metformin', 'insülin'),
     ('çekim', 'implant', 'cerrahi', 'çektir', 'soket'),
     'Diyabet öyküsü + cerrahi plan: iyileşme ve enfeksiyon kontrolü gerektirir.'),
)


@dataclass
class CaseAnswer:
    """Vaka yapısında motor cevabı (dict ve metin olarak da alınabilir)."""
    query: str
    anlama: dict
    anamnez_kartlari: list[dict] = field(default_factory=list)
    eksik_anamnez: list[str] = field(default_factory=list)
    tani_adaylari: list[dict] = field(default_factory=list)   # [{ad, kanıt: [birim]}]
    tedavi: list[dict] = field(default_factory=list)          # [{bölüm, birim}]
    riskler: list[dict] = field(default_factory=list)
    netlestirme: list[str] = field(default_factory=list)
    kaynaklar: list[dict] = field(default_factory=list)
    birim_sayisi: int = 0

    def to_json(self) -> dict:
        return self.__dict__.copy()


def _pack_and_routing():
    from app.specialists import knowledge_pack, routing
    knowledge_pack.ensure_loaded()
    return knowledge_pack, routing


def _unit_json(item) -> dict:
    page = f', s.{item.source_page}' if getattr(item, 'source_page', None) else ''
    return {
        'ifade': (item.statement or '')[:400],
        'detay': (item.details or '')[:300] if hasattr(item, 'details') else '',
        'kaynak': (item.source_file or '') + page,
        'uzmanlik': item.specialty,
        'tur': item.unit_kind,
    }


def _retrieve(specialty: str, query: str, top_k: int = 6):
    pack, _ = _pack_and_routing()
    try:
        return [i for i in pack.retrieve_multi(specialty, [query], top_k=top_k)
                if getattr(i, 'clinical_use', True)]
    except Exception:
        return []


def answer_case(text: str, und: Understanding | None = None) -> CaseAnswer:
    """Vaka girdisi → vaka yapısında yanıt. Motorun kendi yoludur."""
    und = und or understand(text)
    pack, routing = _pack_and_routing()
    a = CaseAnswer(query=text, anlama=und.to_json())

    # ---- 1) ANAMNEZ KARTLARI ---------------------------------------------
    kart: dict = {}
    if und.belirtiler:
        kart['ana şikayet'] = ', '.join(
            SYMPTOM_TR.get(s, s) for s in und.belirtiler[:6])
    if und.sure:
        kart['süre'] = und.sure
    if und.yas:
        kart['yaş'] = und.yas
    if und.konum:
        kart['konum'] = und.konum
    if und.ilaclar:
        kart['kullandığı ilaçlar'] = ', '.join(und.ilaclar) + (
            ' (' + ', '.join(und.dozlar) + ')' if und.dozlar else '')
    if und.alerji:
        kart['alerji durumu'] = 'bildirildi (%s)' % ('olumsuz beyan' if und.olumsuzlama
                                                      else 'var')
    if und.gebelik:
        kart['gebelik/emzirme'] = 'bildirildi'
    if und.olumsuzlama:
        kart['olumsuzlama sinyali'] = 'var (metinde)'
    if und.korku:
        kart['hasta iletişimi'] = 'korku/endişe var'
    for k, v in kart.items():
        a.anamnez_kartlari.append({'alan': k, 'değer': v})

    # ---- 2) EKSİK ANAMNEZ (7 alan iskeleti) ------------------------------
    field_map = {'ana şikayet': 'chief_complaint', 'kullandığı ilaçlar': 'medications',
                 'alerji durumu': 'allergies'}
    present = {field_map.get(x['alan']) for x in a.anamnez_kartlari}
    for key, label in ANAMNESIS_FIELDS_TR.items():
        if key not in present:
            a.eksik_anamnez.append(label)
            a.netlestirme.append(f'{label.capitalize()} sorgulanmalı.')

    # ---- 3) TANI ADAYLARI (depoda DOĞRULANIR) ----------------------------
    seen_sources: list[dict] = []
    for cand_name in und.tani_adaylari[:4]:
        # adayın sorgu ifadeleri understanding.DIAGNOSIS_CANDIDATES'tan
        queries = None
        from dental_rag.understanding import DIAGNOSIS_CANDIDATES
        for name, _req, qs, _min in DIAGNOSIS_CANDIDATES:
            if name == cand_name:
                queries = qs
                break
        if not queries:
            continue
        evidence = []
        for spec in _candidate_specialties(und, cand_name):
            for q in queries[:2]:
                for item in _retrieve(spec, q, top_k=4):
                    stmt = (item.statement or '').strip()
                    if not stmt or any(e['ifade'][:80] == stmt[:80] for e in evidence):
                        continue
                    evidence.append(_unit_json(item))
                    if len(evidence) >= 4:
                        break
                if len(evidence) >= 4:
                    break
            if len(evidence) >= 4:
                break
        if evidence:      # kanıtı olmayan aday GÖSTERİLMEZ (uydurma yok)
            a.tani_adaylari.append({'ad': cand_name, 'kanit': evidence})
            for e in evidence:
                seen_sources.append(e)

    # ---- 4) TEDAVİ / KARAR KURALLARI --------------------------------------
    for cand in a.tani_adaylari[:2]:
        bolum = {'bolum': '%s — tedavi/karar birimleri' % cand['ad'], 'birim': []}
        for spec in _candidate_specialties(und, cand['ad'])[:2]:
            for item in _retrieve(spec, '%s tedavi' % cand['ad'], top_k=5):
                uj = _unit_json(item)
                if uj['ifade'] and uj['ifade'][:80] not in {
                        e['ifade'][:80] for e in seen_sources}:
                    bolum['birim'].append(uj)
                if len(bolum['birim']) >= 4:
                    break
            if len(bolum['birim']) >= 4:
                break
        if bolum['birim']:
            a.tedavi.append(bolum)
            for e in bolum['birim']:
                seen_sources.append(e)

    # ---- 5) RİSK BAYRAKLARI (deterministik) ------------------------------
    folded = (text or '').casefold().translate(str.maketrans('çğıöşü', 'cgiosu'))
    for risk_id, patient_terms, proc_terms, explanation in RISK_RULES:
        p_hit = any(t in folded for t in patient_terms)
        c_hit = any(t in folded for t in proc_terms)
        if p_hit and c_hit:
            a.riskler.append({'risk': risk_id, 'aciklama': explanation})

    # ---- 6) NETLEŞTİRME SORULARI ------------------------------------------
    if und.ilaclar and und.dozlar:
        a.netlestirme.append('İlaç dozlarını kutusundan doğrulayın.')
    if und.alerji:
        a.netlestirme.append('Alerji geçmişini teyit edin.')
    if und.korku:
        a.netlestirme.append('Hasta iletişim ihtiyacı: korku/endişe var; '
                             'ara verip sakinleşme planlanmalı.')

    # ---- 7) KAYNAKLAR ------------------------------------------------------
    seen: set[str] = set()
    for e in seen_sources:
        key = e['kaynak'][:120]
        if key not in seen:
            seen.add(key)
            a.kaynaklar.append({'kaynak': e['kaynak'], 'kanit': e['ifade'][:140]})
    a.birim_sayisi = len(seen_sources)
    return a


def _candidate_specialties(und: Understanding, cand_name: str) -> list[str]:
    """Aday tanı için arama yapılacak uzmanlıklar: önce aday-adı sinyali,
    sonra anlamanın belirti sinyalleri, sonra genel diş hekimliği."""
    from dental_rag.understanding import DIAGNOSIS_CANDIDATES
    order = []
    cand_map = {'irreversibl pulpitis': ['endodontics'],
                'reversibl pulpitis': ['endodontics', 'restorative'],
                'akut apikal periodontit': ['endodontics'],
                'kronik periodontit': ['periodontology'],
                'alveolit / kuru soket': ['oral_surgery'],
                'çekim sonrası kanama': ['oral_surgery'],
                'diş kırığı': ['oral_surgery', 'restorative'],
                'periapikal abse': ['endodontics', 'oral_surgery']}
    order += cand_map.get(cand_name, [])
    order += [s for s, _ in sorted(und.uzmanlik_sinyali.items(),
                                   key=lambda kv: -kv[1])[:2]]
    order.append('general_dentistry')
    return list(dict.fromkeys(order))[:4]


def render_case(ans: CaseAnswer) -> str:
    """Vaka cevabını insan-okur metne döker (konsol/rapor için)."""
    lines = ['─' * 66, 'SORU   : %s' % ans.query[:200]]
    u = ans.anlama
    lines.append('ANLAMA : tip=%s | gerekçe: %s' % (
        u.get('tip'), '; '.join(u.get('tip_gerekceleri', [])[:2])))
    lines.append('─' * 66)
    if ans.anamnez_kartlari:
        lines.append('▸ ANAMNEZ (motordan çıkan olgular)')
        for k in ans.anamnez_kartlari:
            lines.append('  • %s: %s' % (k['alan'], k['değer']))
    if ans.eksik_anamnez:
        lines.append('▸ EKSİK ANAMNEZ (sorgulanmalı)')
        for e in ans.eksik_anamnez:
            lines.append('  • %s' % e)
    if ans.tani_adaylari:
        lines.append('▸ TANI ADAYLARI (depo kanıtıyla)')
        for c in ans.tani_adaylari:
            lines.append('  • %s' % c['ad'])
            for e in c['kanit'][:2]:
                lines.append('      - %s [%s]' % (e['ifade'][:90], e['kaynak'][:60]))
    if ans.tedavi:
        lines.append('▸ TEDAVİ / KARAR BİRİMLERİ (depodan)')
        for b in ans.tedavi:
            lines.append('  ▸ %s' % b['bolum'])
            for e in b['birim'][:3]:
                lines.append('      - %s [%s]' % (e['ifade'][:90], e['kaynak'][:60]))
    if ans.riskler:
        lines.append('▸ RİSK BAYRAKLARI')
        for r in ans.riskler:
            lines.append('  • %s: %s' % (r['risk'], r['aciklama']))
    if ans.netlestirme:
        lines.append('▸ HEKİM NETLEŞTİRMESİ')
        for q in ans.netlestirme:
            lines.append('  • %s' % q)
    lines.append('─' * 66)
    lines.append('[%d kanıt birimi kullanıldı — uydurma yok]' % ans.birim_sayisi)
    return '\n'.join(lines)


if __name__ == '__main__':
    import sys
    sys.path.insert(0, '/home/z/my-project/repo306')
    for q in sys.argv[1:]:
        print(render_case(answer_case(q)))
        print()
