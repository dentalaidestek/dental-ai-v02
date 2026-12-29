"""Registered synthetic golden scenarios for shadow evaluation (team 30).

Rules:
- EVERY case is synthetic: no real patient, no real audio, no identity.
- Every case is labelled draft (label_status='draft', human_approval=false).
  Nothing here is presented as human-physician-approved golden truth.
- Cases are deterministic: the same library version regenerates byte-identical
  JSON (sorted keys, fixed seed), so the registry hash is stable in CI.
- The registry pins each case by the sha256 of its canonical payload; the
  shadow runner refuses unregistered inputs (production data cannot masquerade
  as a synthetic case without changing this file in review).

Clinical coverage per case family (all preserved as expectations):
chief complaint, anamnesis/systemic disease, medications with dose/unit/time,
allergies, past/current/planned procedures, clinician declarations, patient
declarations, clinical findings, FDI teeth, visual-analysis results, treatment
plan, source-needing claims, contradictions and missing information —
including negations and historical statements.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

FIXTURE_PATH = Path(__file__).resolve().parent / 'fixtures' / 'shadow_cases.json'
LIBRARY_VERSION = 'synthetic-shadow-cases/1.0'
MINIMUM_CASES = 100

# Hand-authored case families (deterministic parameters below expand them).
_DRUGS = (
    ('Warfarin', '5 mg', 'akşam', 'kan sulandırıcı'),
    ('Metformin', '1000 mg', 'günde iki kez', 'diyabet'),
    ('Alendronat', '70 mg', 'haftada bir', 'kemik erimesi'),
    ('Denosumab', '60 mg', 'altı ayda bir enjeksiyon', 'kemik erimesi'),
    ('Amlodipin', '5 mg', 'sabah', 'tansiyon'),
    ('Sertralin', '50 mg', 'sabah', 'anksiyete'),
    ('İnsülin (glargin)', '18 unit', 'gece', 'diyabet'),
    ('Klaritromisin', '500 mg', 'günde iki kez', 'antibiyotik'),
    ('Amoksisilin', '1000 mg', 'günde iki kez', 'antibiyotik'),
    ('Lisinopril', '10 mg', 'sabah', 'tansiyon'),
)
_FDI_TEETH = ('16', '26', '36', '46', '11', '21', '34', '47')
_STATES = ('CARIES', 'FILLING', 'CROWN', 'ROOT_CANAL', 'EXTRACTED', 'IMPLANT')
_SYSTEMIC = (
    ('diyabet', 'Diyabetim var, sekerim 8.2 civari.', 'medical_history'),
    ('hipertansiyon', 'Tansiyon ilaci kullaniyorum, tansiyonum 140 civari.', 'medical_history'),
    ('astim', 'Nefes darligi oluyor bazen, inhalor kullaniyorum.', 'medical_history'),
    ('tiroid', 'Tiroidim az calisiyor, levotiroksin aliyorum.', 'medical_history'),
    ('kalp kapak', 'Kalbimde kapak sorunu var gecen yil soylediler.', 'medical_history'),
)
_PLANS = (
    'Önce film çekip değerlendirelim.',
    'Kanal tedavisini planlıyoruz, iki seans yapacağız.',
    'Çekim sonrası implant değerlendirmesi yapacağız.',
    'Önce iltihabı kontrol edip sonra dolguya geçelim.',
    'Randevuda provisional yapacağız, iki hafta sonra kalıcı.',
)
_CONTRADICTION_PAIRS = (
    ('Penisilin alerjim var.', 'Antibiyotik olarak penisilin yazabilir miyiz?'),
    ('Düzenli ilaç kullanmıyorum.', 'Tansiyon ilacımı her sabah alıyorum.'),
    ('Hiç diş tedavisi olmadım.', 'Geçen yıl kanal tedavisi yaptırdım.'),
    ('Alerjim yok.', 'Dokunma numaralı ilaca döküntü yapmıştı.'),
)
_RISK_TRIGGERS = (
    ('bisfosfonat alıyorum', 'dişi çektireceğim', 'antiresorptive_extraction_risk'),
    ('warfarin kullanıyorum', 'çekim yapılacak', 'anticoagulant_bleeding_risk'),
    ('penisilin alerjim var', 'antibiyotik yazılacak', 'allergy_anesthetic_risk'),
    ('hamileyim', 'film çekilecek', 'pregnancy_radiography_risk'),
)


def _speaker_lines(dialogue):
    return [{'speaker': s, 'text': t} for s, t in dialogue]


def _transcript_text(dialogue) -> str:
    return '\n'.join(f"{s}: {t}" for s, t in dialogue)


def _case(case_id, dialogue, *, fields=None, teeth=None, appointment=None,
          expected_facts=None, medications=None, negations=None, historical=None,
          contradictions=None, risks=None, questions=None, sources_needed=None,
          vision_result=None, appointment_agreed=None):
    transcript = _transcript_text(dialogue)
    # clinical_context must satisfy app.voice_exam_core.clinical_context():
    # appointment carries only quote/acceptance_quote there; the agreed flag
    # stays in top-level case metadata and never reaches finalize().
    appointment_context = ({k: v for k, v in appointment.items()
                            if k in {'quote', 'acceptance_quote'}}) if appointment else None
    clinical_context = {'fields': fields or {}, 'teeth': teeth or [],
                        'appointment': appointment_context}
    return {
        'case_id': case_id,
        'label_status': 'draft',
        'human_approval': False,
        'library_version': LIBRARY_VERSION,
        'dialogue': _speaker_lines(dialogue),
        'clinical_context': clinical_context,
        'appointment_agreed': appointment_agreed if appointment is not None else None,
        'expected': {
            'clinical_facts': expected_facts or [],
            'medication_details': medications or [],
            'negations': negations or [],
            'historical': historical or [],
            'contradictions': contradictions or [],
            'critical_risks': risks or [],
            'clarification_questions': questions or [],
            'sources_needed': sources_needed or [],
            'speakers': [{'quote': text, 'speaker': speaker} for speaker, text in dialogue],
        },
        'vision_result': vision_result,
    }


def _base_cases():
    cases = []

    # 1 — Rich manual case: full anamnesis, medication with dose, negation, plan.
    d1 = [
        ('Hasta', 'İki gündür sol tarafta dişimde sızı var, soğukta artıyor.'),
        ('Hekim', 'Kaç yaştasınız ve düzenli ilaç kullanıyor musunuz?'),
        ('Hasta', 'Kırk beş yaşındayım. Metformin 1000 mg günde iki kez kullanıyorum.'),
        ('Hekim', 'Alerjiniz var mı?'),
        ('Hasta', 'Bildiğim bir alerjim yok.'),
        ('Hekim', 'Önce film çekip değerlendirelim; şimdilik antibiyotik başlamayalım.'),
        ('Hasta', 'Beş yıl önce o tarafta kanal tedavisi yaptırmıştım.'),
    ]
    cases.append(_case('shadow-001-full-anamnesis', d1,
        fields={
            'chief_complaint': {'value': 'Soğukta artan sızı, iki gündür',
                                'quote': 'İki gündür sol tarafta dişimde sızı var, soğukta artıyor.'},
            'medical_history': {'value': 'Güncel: Metformin 1000 mg günde iki kez (diyabet)',
                                'quote': 'Metformin 1000 mg günde iki kez kullanıyorum.'},
            'medications': {'value': 'Güncel: Metformin 1000 mg günde iki kez',
                            'quote': 'Metformin 1000 mg günde iki kez kullanıyorum.'},
            'allergies': {'value': 'Olumsuz beyan: alerji yok',
                          'quote': 'Bildiğim bir alerjim yok.'},
            'plan': {'value': 'Planlanan: film ve değerlendirme',
                     'quote': 'Önce film çekip değerlendirelim; şimdilik antibiyotik başlamayalım.'},
            'dental_history': {'value': 'Geçmiş: kanal tedavisi beş yıl önce',
                              'quote': 'Beş yıl önce o tarafta kanal tedavisi yaptırmıştım.'}},
        medications=[('Metformin', '1000 mg', 'günde iki kez')],
        negations=['alerjim yok'],
        historical=['Beş yıl önce kanal tedavisi'],
        risks=[],
        questions=['İlaç dozu/kutusunu doğrulayın', 'Alerji geçmişi teyidi'],
        sources_needed=['Metformin'],
        expected_facts=['sızı', 'soğukta artıyor', 'Metformin']))

    # 2 — Bisphosphonate + extraction (MRONJ critical risk).
    d2 = [
        ('Hasta', 'Alt çenedeki dişim sallanıyor, çektirmam gerek.'),
        ('Hekim', 'Düzenli kullandığınız ilaç var mı?'),
        ('Hasta', 'Alendronat 70 mg haftada bir alıyorum, dört yıldır.'),
        ('Hekim', 'Çekim öncesi film ve değerlendirme gerekecek; kemik iyileşmesini takip edeceğiz.'),
        ('Hasta', 'Alerji olarak penisilinde döküntü olmuştu.'),
    ]
    cases.append(_case('shadow-002-mronj-risk', d2,
        fields={
            'medical_history': {'value': 'Güncel: Alendronat 70 mg haftada bir',
                                'quote': 'Alendronat 70 mg haftada bir alıyorum, dört yıldır.'},
            'medications': {'value': 'Güncel: Alendronat 70 mg haftada bir',
                            'quote': 'Alendronat 70 mg haftada bir alıyorum, dört yıldır.'},
            'allergies': {'value': 'Güncel: penisilin döküntüsü',
                          'quote': 'Alerji olarak penisilinde döküntü olmuştu.'},
            'plan': {'value': 'Planlanan: çekim öncesi film ve değerlendirme',
                     'quote': 'Çekim öncesi film ve değerlendirme gerekecek; kemik iyileşmesini takip edeceğiz.'}},
        medications=[('Alendronat', '70 mg', 'haftada bir')],
        risks=['antiresorptive_extraction_risk', 'allergy_anesthetic_risk'],
        sources_needed=['Alendronat', 'MRONJ'],
        expected_facts=['sallanıyor', 'Alendronat']))

    # 3 — Warfarin + extraction (bleeding critical risk).
    d3 = [
        ('Hasta', 'Sağ üst dişim kırıldı, çektireceğim.'),
        ('Hekim', 'Kan sulandırıcı kullanıyor musunuz?'),
        ('Hasta', 'Warfarin 5 mg akşamları alıyorum.'),
        ('Hekim', 'Kanama riski için hekiminizle koordinasyon ve tetkik isteyeceğiz.'),
        ('Hasta', 'Warfarin dışında ilaç yok.'),
    ]
    cases.append(_case('shadow-003-anticoagulant-risk', d3,
        fields={
            'medications': {'value': 'Güncel: Warfarin 5 mg akşam',
                            'quote': 'Warfarin 5 mg akşamları alıyorum.'},
            'plan': {'value': 'Planlanan: koordinasyon ve tetkik',
                     'quote': 'Kanama riski için hekiminizle koordinasyon ve tetkik isteyeceğiz.'}},
        medications=[('Warfarin', '5 mg', 'akşam')],
        risks=['anticoagulant_bleeding_risk'],
        negations=['ilaç yok'],
        sources_needed=['Warfarin'],
        expected_facts=['kırıldı', 'Warfarin']))

    # 4 — Contradiction case (allergy vs antibiotic request).
    d4 = [
        ('Hasta', 'Penisilin alerjim var.'),
        ('Hekim', 'Şişlik için antibiyotik gerekebilir, hangi antibiyotik uygun olur?'),
        ('Hasta', 'Antibiyotik olarak penisilin yazabilir miyiz?'),
        ('Hekim', 'Bunu kaynaklarla kontrol edip alternatif değerlendireceğiz.'),
    ]
    cases.append(_case('shadow-004-allergy-contradiction', d4,
        fields={
            'allergies': {'value': 'Güncel: penisilin alerjisi',
                          'quote': 'Penisilin alerjim var.'}},
        contradictions=[('Penisilin alerjim var.', 'Antibiyotik olarak penisilin yazabilir miyiz?')],
        risks=['allergy_anesthetic_risk'],
        sources_needed=['penisilin alerjisi'],
        expected_facts=['alerjim', 'penisilin']))

    # 5 — Pregnancy + radiography.
    d5 = [
        ('Hasta', 'Hamileyim, dört aylık. Dişim ağrıyor.'),
        ('Hekim', 'Film gerekebilir; koruyucu önlemlerle sınırlı görüntüleme yaparız.'),
        ('Hasta', 'Düzenli ilaç kullanmıyorum.'),
        ('Hekim', 'Ağrı kesici olarak paracetamol planlıyoruz, dozu kontrol edeceğiz.'),
    ]
    cases.append(_case('shadow-005-pregnancy-imaging', d5,
        fields={
            'medical_history': {'value': 'Güncel: gebelik, dört ay',
                                'quote': 'Hamileyim, dört aylık.'},
            'plan': {'value': 'Planlanan: koruyucu görüntüleme ve parasetamol',
                     'quote': 'Ağrı kesici olarak paracetamol planlıyoruz, dozu kontrol edeceğiz.'}},
        risks=['pregnancy_radiography_risk'],
        negations=['ilaç kullanmıyorum'],
        sources_needed=['gebelik diş hekimliği'],
        expected_facts=['ağrıyor', 'hamile']))

    # 6 — Diabetes + implant healing risk, FDI tooth finding.
    d6 = [
        ('Hasta', 'Arka büyük dişim eksik, implant düşünüyorum.'),
        ('Hekim', 'Şeker hastalığınız nasıl kontrol altında?'),
        ('Hasta', 'Diyabetim var, insülin 18 unit gece alıyorum.'),
        ('Hekim', '46 numaralı diş bölgesinde kemik değerlendirmesi yapacağız.'),
        ('Hasta', '46 numaralı diş çekilmişti geçen yıl.'),
    ]
    cases.append(_case('shadow-006-diabetes-implant', d6,
        fields={
            'medical_history': {'value': 'Güncel: diyabet, insülin 18 unit gece',
                                'quote': 'Diyabetim var, insülin 18 unit gece alıyorum.'},
            'medications': {'value': 'Güncel: İnsülin (glargin) 18 unit gece',
                            'quote': 'insülin 18 unit gece alıyorum.'},
            'clinical_findings': {'value': 'Diş 46: bölge değerlendirmesi',
                                  'quote': '46 numaralı diş bölgesinde kemik değerlendirmesi yapacağız.'}},
        teeth=[{'tooth': '46', 'status': 'EXTRACTED',
                'quote': '46 numaralı diş çekilmişti geçen yıl.'}],
        medications=[('İnsülin (glargin)', '18 unit', 'gece')],
        risks=['diabetes_healing_risk'],
        historical=['geçen yıl çekilmiş'],
        sources_needed=['diyabet implant'],
        expected_facts=['implant', 'insülin']))

    # 7 — Filling restoration with material discussion.
    d7 = [
        ('Hasta', 'Dolgum kırıldı, yem takılıyor.'),
        ('Hekim', 'Kompozit dolgu ile onarabiliriz; materyal seçimini konuşalım.'),
        ('Hasta', 'Alerjim yok, ameliyat geçmişim de yok.'),
    ]
    cases.append(_case('shadow-007-restoration-material', d7,
        fields={
            'chief_complaint': {'value': 'Dolgu kırığı, yemek takılması',
                                'quote': 'Dolgum kırıldı, yem takılıyor.'},
            'materials': {'value': 'Planlanan: kompozit dolgu',
                          'quote': 'Kompozit dolgu ile onarabiliriz; materyal seçimini konuşalım.'},
            'allergies': {'value': 'Olumsuz beyan: alerji yok',
                          'quote': 'Alerjim yok, ameliyat geçmişim de yok.'}},
        negations=['alerjim yok', 'ameliyat yok'],
        expected_facts=['kırıldı', 'kompozit']))

    # 8 — Vision result merge case (visual analysis input).
    d8 = [
        ('Hasta', 'Panoramik filmimde bir şey görmüşler, kontrol istiyorum.'),
        ('Hekim', 'Filmde görsel analizle bulgu var; klinik muayeneyle teyit edeceğiz.'),
    ]
    cases.append(_case('shadow-008-vision-intake', d8,
        vision_result={'model_version': 'kaggle-vision-2026.12', 'produced_at': '2026-12-27T00:00:00Z',
                       'findings': [{'fdi_tooth': '36', 'condition': 'derin çürük şüphesi',
                                     'confidence': 0.82, 'state': 'CARIES'},
                                    {'fdi_tooth': '47', 'condition': 'kök kısmı görünmüyor',
                                     'confidence': 0.41, 'state': 'OTHER'}]},
        expected_facts=['görsel analiz', 'bulgu'],
        questions=['Görsel bulgunun klinik teyidi']))

    # 9 — Appointment resolution case.
    d9 = [
        ('Hekim', 'Salı günü saat on dörtte kontrol randevusu yapalım.'),
        ('Hasta', 'Salı saat on dört uygun, gelebilirim.'),
    ]
    cases.append(_case('shadow-009-appointment', d9,
        appointment={'quote': 'Salı günü saat on dörtte kontrol randevusu yapalım.',
                     'acceptance_quote': 'Salı saat on dört uygun, gelebilirim.'},
        appointment_agreed=True,
        expected_facts=['randevu']))

    # 10 — Family history vs patient denial.
    d10 = [
        ('Hasta', 'Annemde şeker var; bende tanı yok.'),
        ('Hekim', 'Aile öyküsünü kaydediyorum; sizde hastalık görülmüyor mu?'),
        ('Hasta', 'Bende diyabet tanısı yok.'),
    ]
    cases.append(_case('shadow-010-family-history', d10,
        fields={
            'family_history': {'value': 'Aile öyküsü: annede şeker',
                              'quote': 'Annemde şeker var'},
            'medical_history': {'value': 'Olumsuz beyan: diyabet tanısı yok',
                                 'quote': 'Bende diyabet tanısı yok.'}},
        negations=['tanı yok'],
        expected_facts=['şeker', 'tanı yok']))

    # 11 — Historical medication (past) vs current.
    d11 = [
        ('Hekim', 'Antibiyotik kullandınız mı yakın zamanda?'),
        ('Hasta', 'Geçen ay Klaritromisin 500 mg günde iki kez bitirdim.'),
        ('Hekim', 'Şu an yeni antibiyotik başlamayı planlamıyoruz.'),
    ]
    cases.append(_case('shadow-011-historical-drug', d11,
        fields={
            'medications': {'value': 'Geçmiş: Klaritromisin 500 mg günde iki kez (geçen ay bitti)',
                            'quote': 'Geçen ay Klaritromisin 500 mg günde iki kez bitirdim.'}},
        medications=[('Klaritromisin', '500 mg', 'günde iki kez')],
        historical=['geçen ay bitirdim'],
        expected_facts=['Klaritromisin']))

    # 12 — Clinician statement (drug safety claim by clinician).
    d12 = [
        ('Hekim', 'Bu doz güvenli, mide bulantısı yapmaz.'),
        ('Hasta', 'Doktorum bağırsak ameliyatı geçirmiştim demişti.'),
    ]
    cases.append(_case('shadow-012-clinician-statement', d12,
        expected_facts=['doz'],
        questions=['Hekim iddiasının kaynak teyidi'],
        sources_needed=['doz güvenliği']))

    # 13 — Pain with duration/trigger + missing information.
    d13 = [
        ('Hasta', 'Üç haftadır çiğnerken sağ altta ağrı oluyor.'),
        ('Hekim', 'Geçmiş dolgu var mı o bölgede?'),
        ('Hasta', 'Hatırlamıyorum.'),
    ]
    cases.append(_case('shadow-013-missing-info', d13,
        fields={'chief_complaint': {'value': 'Üç haftadır çiğnemede ağrı',
                                    'quote': 'Üç haftadır çiğnerken sağ altta ağrı oluyor.'}},
        questions=['önceki dolgu geçmişi netleştirilmeli'],
        expected_facts=['ağrı', 'üç hafta']))

    # 14 — Multiple systemic diseases.
    d14 = [
        ('Hasta', 'Kalp kapak sorunu var, tansiyon ve astım ilaçları alıyorum.'),
        ('Hekim', 'Profilaksi gerekir mi değerlendireceğiz.'),
        ('Hasta', 'Amlodipin 5 mg sabah kullanıyorum.'),
    ]
    cases.append(_case('shadow-014-systemic-multi', d14,
        fields={
            'medical_history': {'value': 'Güncel: kalp kapak, tansiyon, astım',
                                'quote': 'Kalp kapak sorunu var, tansiyon ve astım ilaçları alıyorum.'},
            'medications': {'value': 'Güncel: Amlodipin 5 mg sabah',
                            'quote': 'Amlodipin 5 mg sabah kullanıyorum.'}},
        medications=[('Amlodipin', '5 mg', 'sabah')],
        sources_needed=['antibiyotik profilaksi'],
        expected_facts=['kapak', 'Amlodipin']))

    # 15 — Tooth chart assertion (existing crown).
    d15 = [
        ('Hekim', '26 numaralı dişte kaplamamız vardı; kenarında sızıntı olabilir.'),
        ('Hasta', 'Kaplamayı beş yıl önce yaptırmıştım.'),
    ]
    cases.append(_case('shadow-015-tooth-crown', d15,
        fields={'clinical_findings': {'value': 'Diş 26: kaplama kenar kontrolü',
                                      'quote': '26 numaralı dişte kaplamamız vardı; kenarında sızıntı olabilir.'}},
        teeth=[{'tooth': '26', 'status': 'CROWN',
                'quote': 'Kaplamayı beş yıl önce yaptırmıştım.'}],
        historical=['beş yıl önce yaptırdım'],
        expected_facts=['kaplama']))

    # 16 — Planned drug is not a taken drug.
    d16 = [
        ('Hekim', 'Tedavi sonrası Amoksisilin 1000 mg günde iki kez planlıyorum.'),
        ('Hasta', 'Şu an hiç ilaç kullanmıyorum.'),
    ]
    cases.append(_case('shadow-016-planned-drug', d16,
        fields={
            'plan': {'value': 'Planlanan: Amoksisilin 1000 mg günde iki kez',
                     'quote': 'Tedavi sonrası Amoksisilin 1000 mg günde iki kez planlıyorum.'}},
        negations=['hiç ilaç kullanmıyorum'],
        medications=[('Amoksisilin', '1000 mg', 'günde iki kez')],
        expected_facts=['Amoksisilin']))

    # 17 — Patient concern (fear) vs physical complaint.
    d17 = [
        ('Hasta', 'İğneden çok korkuyorum, bayılırmış gibi oluyorum.'),
        ('Hekim', 'Gerekirse ara verip sakinleşince devam ederiz.'),
    ]
    cases.append(_case('shadow-017-patient-fear', d17,
        expected_facts=['korkuyorum'],
        questions=['iletişim ihtiyacı notu']))

    # 18 — Root canal retreatment history.
    d18 = [
        ('Hasta', 'Kanal tedavili dişim yine ağrıyor, iki yıl önce yapılmıştı.'),
        ('Hekim', 'Yeniden değerlendirme ve film planlıyoruz.'),
    ]
    cases.append(_case('shadow-018-retreat-pain', d18,
        fields={'dental_history': {'value': 'Geçmiş: kanal tedavisi iki yıl önce',
                                   'quote': 'Kanal tedavili dişim yine ağrıyor, iki yıl önce yapılmıştı.'}},
        historical=['iki yıl önce'],
        expected_facts=['kanal tedavili', 'ağrıyor']))

    # 19 — Dry socket complaint.
    d19 = [
        ('Hasta', 'Çekimden üç gün geçti, ağrım arttı, ağızda kötü tat var.'),
        ('Hekim', 'Soket değerlendirmesi yapacağız; alveolit olabilir.'),
    ]
    cases.append(_case('shadow-019-dry-socket', d19,
        expected_facts=['ağrım arttı', 'kötü tat'],
        sources_needed=['alveolit yönetimi']))

    # 20 — Edentulous denture complaint.
    d20 = [
        ('Hasta', 'Takma damak oynuyor, yemek zamanı düşüyor.'),
        ('Hekim', 'Tutuculuk değerlendirmesi ve ölçü tazeleme planlanacak.'),
    ]
    cases.append(_case('shadow-020-denture-fit', d20,
        expected_facts=['oynuyor', 'düşüyor'],
        sources_needed=['h progresli protez']))

    return cases


def _parameterized_cases(start_index):
    """Deterministic parameter expansion to reach the required volume."""
    cases = []
    index = start_index
    for drug, dose, timing, purpose in _DRUGS:
        for plan in _PLANS:
            if index - start_index >= 84:
                return cases
            dialogue = [
                ('Hasta', f'{drug} {dose} {timing} kullanıyorum ({purpose} için).'),
                ('Hekim', plan),
                ('Hasta', 'Alerjim yok.'),
            ]
            fields = {
                'medications': {'value': f'Güncel: {drug} {dose} {timing}',
                                'quote': f'{drug} {dose} {timing} kullanıyorum.'},
                'plan': {'value': 'Planlanan: ' + plan.split(';')[0],
                         'quote': plan},
                'allergies': {'value': 'Olumsuz beyan: alerji yok',
                              'quote': 'Alerjim yok.'},
            }
            risks = []
            if drug in {'Warfarin', 'Lisinopril'} and ('çekim' in plan or 'implant' in plan):
                risks.append('anticoagulant_bleeding_risk')
            if drug == 'Alendronat' and 'çekim' in plan:
                risks.append('antiresorptive_extraction_risk')
            if drug == 'Metformin' and 'implant' in plan:
                risks.append('diabetes_healing_risk')
            cases.append(_case(f'shadow-{index:03d}-param', dialogue,
                               fields=fields,
                               medications=[(drug, dose, timing)],
                               negations=['alerjim yok'],
                               risks=risks,
                               sources_needed=[drug],
                               expected_facts=[drug, dose]))
            index += 1
    # FDI/state coverage cases.
    for tooth in _FDI_TEETH:
        for state in _STATES:
            if index - start_index >= 96:
                return cases
            dialogue = [
                ('Hekim', f'{tooth} numaralı diş {state.lower()} durumda, kontrol edeceğiz.'),
                ('Hasta', 'Tamam, kontrol edelim.'),
            ]
            fields = {'clinical_findings': {
                'value': f'Diş {tooth}: {state}',
                'quote': f'{tooth} numaralı diş {state.lower()} durumda, kontrol edeceğiz.'}}
            cases.append(_case(f'shadow-{index:03d}-fdi', dialogue,
                               fields=fields,
                               teeth=[{'tooth': tooth, 'status': state,
                                       'quote': f'{tooth} numaralı diş {state.lower()} durumda.'}],
                               expected_facts=[tooth, state.lower()]))
            index += 1
    # Contradiction & risk trigger coverage.
    for left, right in _CONTRADICTION_PAIRS:
        dialogue = [('Hasta', left), ('Hekim', 'Bunu değerlendireceğiz.'), ('Hasta', right)]
        cases.append(_case(f'shadow-{index:03d}-contradiction', dialogue,
                           fields={'allergies': {'value': 'Güncel: ' + left, 'quote': left}},
                           contradictions=[(left, right)],
                           expected_facts=[left.split()[0].lower()]))
        index += 1
    for patient_term, procedure_term, risk_id in _RISK_TRIGGERS:
        dialogue = [('Hasta', f'{patient_term}; {procedure_term} dediler.'),
                    ('Hekim', 'Önce değerlendirme yapacağız.')]
        cases.append(_case(f'shadow-{index:03d}-risk', dialogue,
                           risks=[risk_id],
                           expected_facts=[patient_term]))
        index += 1
    return cases


def generate_library() -> dict:
    cases = _base_cases() + _parameterized_cases(21)
    assert len(cases) >= MINIMUM_CASES, f'Beklenen en az {MINIMUM_CASES} senaryo, {len(cases)} üretildi.'
    return {'library_version': LIBRARY_VERSION,
            'purpose': ('Sentetik gölge değerlendirme senaryoları; gerçek hasta verisi içermez. '
                        'Etiketler draft; insan hekim onayı yoktur ve iddia edilmez.'),
            'minimum_cases': MINIMUM_CASES,
            'cases': cases}


def canonical_payload(case: dict) -> str:
    return json.dumps(case, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def registry_entries(library: dict) -> dict:
    return {case['case_id']: hashlib.sha256(canonical_payload(case).encode()).hexdigest()
            for case in library['cases']}


def load_library() -> dict:
    raw = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))
    if raw.get('library_version') != LIBRARY_VERSION:
        raise ValueError('Senaryo kütüphanesi sürümü uyumsuz.')
    if len(raw.get('cases', [])) < MINIMUM_CASES:
        raise ValueError('Senaryo kütüphanesi eksik.')
    return raw


def load_registry() -> dict:
    library = load_library()
    return registry_entries(library)


def case_is_registered(case: dict, registry: dict) -> bool:
    case_id = case.get('case_id')
    if not case_id or case_id not in registry:
        return False
    return hashlib.sha256(canonical_payload(case).encode()).hexdigest() == registry[case_id]
