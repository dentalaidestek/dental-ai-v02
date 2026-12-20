"""V51: kısa sohbet (selamlama/teşekkür/veda) hızlı yanıt yolu sözleşmeleri.

'selam' gibi mesajlar artık kaynak taraması gerektirmez: normal çalışma boru
hattı (Gemini yorumlama + gömme + tarama + üretim) yerine anında kısa ve sıcak
bir yanıt alır. Bu dosya tanıyıcının doğruluğunu (yanlış POZİTİF özellikle
yasak), yanıt metinlerini ve kuyruk aşaması etiketini korur.
"""
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlmodel import Session, select

from app import academic_smalltalk as smalltalk
from app.academic_smalltalk import is_smalltalk, smalltalk_reply


@pytest.mark.parametrize('message', [
    'selam', 'Selaamm', 'selaaam', 'selamlar', 'merhaba', 'Merhaba 🙂',
    'hey', 'mrb', 'slm', 'hello', 'hi', 'sa', 'günaydın', 'iyi akşamlar',
    'selam nasılsın', 'nasılsın', 'naber', 'nbr', 'ne haber', 'nasıl gidiyor',
    'iyi misin', 'teşekkür ederim', 'çok teşekkürler', 'sağol', 'saol',
    'eyvallah', 'tşk', 'eline sağlık', 'harika', 'süper', 'mükemmel',
    'görüşürüz', 'hoşça kal', 'bay bay', 'iyi geceler', 'bye',
    'sen kimsin', 'ne yapabilirsin', 'adın ne',
    'saol kanka', 'sağol abi', 'napıyorsun', 'eyvallah dostum',
])
def test_pure_smalltalk_is_recognized(message):
    assert is_smalltalk(message), message
    assert smalltalk_reply(message, has_notes=True) is not None


@pytest.mark.parametrize('message', [
    # Gerçek çalışma istekleri ve sorular — asla hızlı yola düşmemeli.
    'ccc', 'selam notları özetle', 'notlarımı özetle', '5 soru hazırla',
    'eksiklerimden 5 soru oluştur', 'soru sor', 'quiz yapalım',
    'Stafne kemik kisti nedir', 'implant nedir', 'bu derste kaç konu var',
    'Bu ders notlarından 20 zorlayıcı çoktan seçmeli soru hazırla',
    'radyoloji notlarını özetle', 'pdf hazırla', 'devam et',
    'bölüm bölüm anlat', 'her başlığı tek paragrafla anlat',
    # Selamlama + gerçek içerik karışımı: selam var diye hızlı yol tutmaz.
    'selam bir şey soracağım implant nedir', 'selam implant nedir',
    'selamlar, ilk konuyu anlat', 'selam nasılsın konu anlat',
    'selamun aleyküm bana konu anlat', 'hello can you summarize chapter 3',
    # Uzun/bağlamsız metinler normal boru hattına düşer.
    'selam, dün yüklediğim pdfin ikinci sayfasındaki tabloyu açıklayabilir misin',
    'selam?',
])
def test_study_requests_and_questions_stay_on_full_pipeline(message):
    assert not is_smalltalk(message), message
    assert smalltalk_reply(message, has_notes=True) is None


def test_replies_are_short_warm_and_action_guiding():
    greeting = smalltalk_reply('Selaamm', has_notes=True)
    assert greeting is not None and 'Merhaba' in greeting
    assert 'Kaynaklar taranıyor' not in greeting
    assert len(greeting) < 400, 'kısa sohbet yanıtı kısa kalmalı'
    thanks = smalltalk_reply('teşekkür ederim', has_notes=True)
    assert thanks is not None and 'Rica ederim' in thanks
    farewell = smalltalk_reply('görüşürüz', has_notes=True)
    assert farewell is not None and 'Görüşürüz' in farewell
    identity = smalltalk_reply('sen kimsin', has_notes=True)
    assert identity is not None and 'asistan' in identity.lower()
    how = smalltalk_reply('nasılsın', has_notes=True)
    assert how is not None and 'İyiyim' in how


def test_reply_without_notes_points_to_sources_first():
    reply = smalltalk_reply('selam', has_notes=False)
    assert reply is not None and 'not eklenmemiş' in reply
    assert 'Kaynaklar' in reply, 'kullanıcı kaynak sekmesine yönlendirilir'


def test_claim_stage_label_differs_for_smalltalk(monkeypatch):
    """Kuyruktan alınan 'selam' çalışması 'Kaynaklar taranıyor' demez."""
    from datetime import datetime, timezone
    from app import academic_study_runs as runs
    from app.academic_study_runs import StudyRun, claim
    # Üretim PostgreSQL naive UTC datetimelerle çalışır; sqlite testi tz-uyumlu ister.
    monkeypatch.setattr(runs, 'now', lambda: datetime.now(timezone.utc))
    engine = create_engine('sqlite:///:memory:')
    StudyRun.__table__.create(engine)
    stamp = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add(StudyRun(owner_user_id=1, course_id=3, request_key='synthetic-smalltalk-0001',
                             epoch='e1', question='selam', created_at=stamp, updated_at=stamp))
        session.add(StudyRun(owner_user_id=1, course_id=4, request_key='synthetic-study-0001',
                             epoch='e1', question='Stafne kisti nedir?', created_at=stamp, updated_at=stamp))
        session.commit()
    greeting = claim(engine)
    assert greeting is not None and greeting.stage == 'Yanıt hazırlanıyor'
    study = claim(engine)
    assert study is not None and study.stage == 'Kaynaklar taranıyor'


def test_fast_path_precedes_the_full_pipeline_in_handler():
    """Hızlı yol, yorumlama/tarama çağrılarından ÖNCE koşmalı; aksi hâlde
    'selam' yine dakikalar süren tam boru hattına düşer."""
    source = Path('app/main.py').read_text(encoding='utf-8')
    start = source.index('def _run_owned_study_request')
    body = source[start:]
    smalltalk_at = body.index('smalltalk_reply(clean_message')
    understanding_at = body.index('understand_study_request')
    embedding_at = body.index('prepare_query_embedding')
    assert smalltalk_at < understanding_at, 'hızlı yol yorumlamadan önce'
    assert smalltalk_at < embedding_at, 'hızlı yol gömmeye ihtiyaç duymaz'


def test_study_root_guard_blocks_lookalikes():
    # 'sorucağım' gibi soru kökleri ve sayılar hızlı yolu kapatır.
    for word in ('soru', 'sorucağım', 'soracağım', 'özetle', 'özetleeee', 'sınavım'):
        assert smalltalk._is_study_word(word), word
    # Küçük sohbet kelimeleri çalışma kökü sayılmamalı.
    for word in ('selam', 'merhaba', 'nasılsın', 'teşekkürler', 'görüşürüz', 'hey'):
        assert not smalltalk._is_study_word(word), word


def test_smalltalk_exchange_persists_messages_and_completes_run(monkeypatch):
    """Hızlı yolun kalıcı kaydı uçtan uca: soru+yanıt mesajı düşer, kuyruktaki
    çalışma AYNI işlemde 'Tamamlandı' olur. (V51 canlı hatası: complete_in_
    transaction 'course' parametresi yanlış adla çağrılıp tüm selamları
    FAILED ediyordu — bu test o sınıfı yakalar.)"""
    import json

    from app import main as web
    from app.academic_learning import StudyLearningState, get_or_create_state
    from app.academic_study_runs import StudyRun, claim

    engine = create_engine('sqlite:///:memory:')
    web.User.__table__.create(engine)
    web.StudyCourse.__table__.create(engine)
    web.StudyChatMessage.__table__.create(engine)
    StudyLearningState.__table__.create(engine)
    StudyRun.__table__.create(engine)
    monkeypatch.setattr(web, 'engine', engine)
    with Session(engine) as s:
        s.add(web.User(id=1, username='u1', email='a@b.c', display_name='U',
                       role='USER', is_active=True))
        s.add(web.StudyCourse(id=3, owner_user_id=1, title='Ders', description=''))
        s.commit()
        state = get_or_create_state(s, 1, 3)
        s.commit()
        s.add(StudyRun(owner_user_id=1, course_id=3, request_key='synthetic-exchange-key-0001',
                       epoch=state.epoch, question='selam'))
        s.commit()
    run = claim(engine)
    assert run is not None and run.stage == 'Yanıt hazırlanıyor'
    user = type('U', (), {'id': 1, 'is_active': True})()
    response = web._smalltalk_exchange(user, 3, 'selam', 'Merhaba! 🙂', run_id=run.id)
    payload = json.loads(response.body)
    assert payload['ok'] is True and payload['answer'].startswith('Merhaba')
    with Session(engine) as s:
        row = s.get(StudyRun, run.id)
        assert row.status == 'DONE' and row.stage == 'Tamamlandı'
        assert row.assistant_message_id is not None
        messages = list(s.exec(select(web.StudyChatMessage)).all())
        assert [(m.role, m.mode) for m in messages] == [('USER', 'SMALLTALK'), ('ASSISTANT', 'SMALLTALK')]


# V59: konusu olmayan çok kısa istekler. 'Evet anlat' gibi mesajlar hangi konunun
# istendiğini söylemediği için tam boru hattına (konu tahmini) gönderilmez; tek
# seferde, kaynak iddiası taşımayan bir yönlendirme sorusu alır — anında ve
# sağlayıcı durumundan bağımsız.
@pytest.mark.parametrize('message', ['Evet anlat', 'evet anlat', 'anlat', 'ANLAT',
                                     'özetle', 'ozetle', 'evet özetle',
                                     'anlat lütfen', 'anlatır mısın'])
def test_subjectless_short_requests_get_instant_guidance(message):
    assert not is_smalltalk(message), message
    reply = smalltalk_reply(message, has_notes=True)
    assert reply is not None, message
    assert 'Hangi konudan' in reply


@pytest.mark.parametrize('message', [
    # Konu belirten gerçek çalışma istekleri hızlı yola DÜŞMEMELİ.
    'panoramik filmi anlat', 'radyoloji notlarını özetle', 'notları özetle',
    'bölüm bölüm anlat', 'her başlığı tek paragrafla anlat',
    'devam et', 'devam', '5 soru anlat', 'anlat bakalım radyolojiyi',
    # Soru, rakam ya da uzun metin içeren istekler tam boru hattında kalır.
    'anlat?', 'ne anlat', 'anlatmak istediğim konu panoramik film',
])
def test_concrete_requests_stay_on_full_pipeline(message):
    assert not is_smalltalk(message), message
    assert smalltalk_reply(message, has_notes=True) is None, message


def test_subjectless_request_without_notes_points_to_sources():
    reply = smalltalk_reply('Evet anlat', has_notes=False)
    assert reply is not None and 'not eklenmedi' in reply
    assert 'Kaynaklar' in reply, 'kullanıcı kaynak sekmesine yönlendirilir'
