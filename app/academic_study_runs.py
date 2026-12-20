"""Durable, event-woken study requests. No idle API calls or automatic paid retries."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from sqlalchemy import UniqueConstraint,update,func
from sqlmodel import SQLModel,Field,Session,select
from app.academic_learning import now,get_or_create_state,state


class StudyRun(SQLModel,table=True):
    __table_args__=(UniqueConstraint('owner_user_id','course_id','request_key'),)
    id:int|None=Field(default=None,primary_key=True)
    owner_user_id:int=Field(index=True)
    course_id:int=Field(index=True)
    request_key:str
    epoch:str
    question:str
    status:str=Field(default='QUEUED',index=True)
    stage:str='Sırada'
    partial_text:str=''
    assistant_message_id:int|None=None
    error:str|None=None
    created_at:datetime=Field(default_factory=now)
    updated_at:datetime=Field(default_factory=now)


_pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='academic-study')
_lock=threading.Lock()
_running={}


def enqueue(session,*,owner,course,question,key):
    if session.get_bind().dialect.name=='postgresql':
        from sqlalchemy import text
        session.execute(text('SELECT pg_advisory_xact_lock(:owner,:course)'),{'owner':owner,'course':course})
    existing=session.exec(select(StudyRun).where(StudyRun.owner_user_id==owner,
        StudyRun.course_id==course,StudyRun.request_key==key)).first()
    if existing:
        if existing.question!=question:raise ValueError('İstek anahtarı başka bir çalışma için kullanılmış.')
        return existing
    active=session.exec(select(StudyRun).where(StudyRun.owner_user_id==owner,
        StudyRun.status.in_(['QUEUED','RUNNING']))).all()
    if any(row.course_id==course for row in active) or len(active)>=2:
        raise ValueError('Önce devam eden çalışmanın bitmesini bekle.')
    if session.exec(select(func.count()).select_from(StudyRun).where(StudyRun.status=='QUEUED')).one()>=64:
        raise ValueError('Çalışma sırası dolu. Kısa süre sonra tekrar dene.')
    current=get_or_create_state(session,owner,course)
    run=StudyRun(owner_user_id=owner,course_id=course,request_key=key,epoch=current.epoch,question=question)
    session.add(run);session.flush()
    return run


def claim(engine):
    with Session(engine,expire_on_commit=False) as session:
        row=session.exec(select(StudyRun).where(StudyRun.status=='QUEUED')
            .order_by(StudyRun.created_at,StudyRun.id).with_for_update(skip_locked=True).limit(1)).first()
        if row is None:return None
        # 'Kaynaklar taranıyor': yanıt için ders notlarının taranması — indeks
        # hazırlama durumu ('Kaynaklar hazırlanıyor') ile karıştırılmasın.
        # 'selam' gibi kısa sohbet mesajları kaynak taramaz: hızlı yanıt yoluna
        # girer, aşama etiketi de bunu 'Yanıt hazırlanıyor' olarak söyler.
        from app.academic_smalltalk import is_smalltalk
        row.status='RUNNING'
        row.stage='Yanıt hazırlanıyor' if is_smalltalk(row.question) else 'Kaynaklar taranıyor'
        row.updated_at=now()
        session.add(row);session.commit();return row


# Sonuçlanmayan çalışmanın kullanıcıya gösterdiği kısa metin. Aynı metin zaman
# çizelgesindeki kalıcı işaret satırına da yazılır: web arayüzü işareti balon
# olarak gösterdiğinden iki taraf birebir aynı cümleyi görür.
TERMINAL_NOTICE_MODES={
    'STUDY_FAILED':'Akademik AI bu işlemi tamamlayamadı.',
    'STUDY_CANCELLED':'İşlem durduruldu.',
    'STUDY_INTERRUPTED':'Akademik AI bu işlemi tamamlayamadı.',
}


def _notice_in_transaction(session,*,run,mode):
    """Sonuçlanmayan çalışmayı sohbete KALICI olarak kaydet.

    Soru ve kısa sonuç satırı, çalışmayı bitiren durum güncellemesiyle AYNI
    commit'te sıradan sohbet satırları olarak yazılır. Böylece başarısız deneme
    kronolojik yerinde kalır (ChatGPT gibi): yeni mesajlar üstüne gelince
    yukarıda durur ve sohbete her girişte listenin sonuna sabitlenmez.
    """
    if not run.question or not run.question.strip() or run.assistant_message_id is not None:
        return
    current=state(session,run.owner_user_id,run.course_id)
    if not current or current.epoch!=run.epoch:
        # Sohbet bu çalışma sürerken sıfırlandı; yeni satır yazmak yanlış olur.
        return
    from app import main
    question=run.question.strip()[:8000]
    session.add(main.StudyChatMessage(course_id=run.course_id,owner_user_id=run.owner_user_id,
        role='USER',content=question,mode=mode))
    # Yarıda kesilen çalışmanın kaydedilmiş kısmi yanıtı ('güvenli kontrol
    # noktası') normal bir yanıt balonu olarak korunur; kısa sonuç satırı onun
    # altına iner. İptal edilen çalışmanın kısmisi temizlenmiş olur.
    partial=(run.partial_text or '').strip()
    if partial:
        session.add(main.StudyChatMessage(course_id=run.course_id,owner_user_id=run.owner_user_id,
            role='ASSISTANT',content=partial[:8000],mode=mode+'_PARTIAL'))
    session.add(main.StudyChatMessage(course_id=run.course_id,owner_user_id=run.owner_user_id,
        role='ASSISTANT',content=TERMINAL_NOTICE_MODES[mode],mode=mode))


def fail_in_transaction(session,*,run_id,owner,course,question,error):
    """Run'ı FAILED işaretle ve soruyu + kısa sonuç satırını aynı commit'te yaz."""
    row=session.exec(select(StudyRun).where(StudyRun.id==run_id,StudyRun.owner_user_id==owner,
        StudyRun.course_id==course).with_for_update()).first()
    if row is None or row.status!='RUNNING':
        return
    row.status='FAILED';row.error=error;row.stage='Tamamlanamadı';row.updated_at=now()
    session.add(row)
    _notice_in_transaction(session,run=row,mode='STUDY_FAILED')


def complete_in_transaction(session,*,run_id,owner,course,message_id):
    row=session.exec(select(StudyRun).where(StudyRun.id==run_id,StudyRun.owner_user_id==owner,
        StudyRun.course_id==course).with_for_update()).first()
    current=state(session,owner,course)
    if row is None or row.status!='RUNNING' or not current or row.epoch!=current.epoch:
        raise ValueError('Çalışma iptal edildi veya sohbet değişti.')
    row.status='DONE';row.stage='Tamamlandı';row.assistant_message_id=message_id
    row.partial_text='';row.updated_at=now();session.add(row)


def checkpoint(engine,run_id,*,stage,partial=None):
    values={'stage':stage,'updated_at':now()}
    if partial is not None:values['partial_text']=partial[:240000]
    with Session(engine) as session:
        changed=session.execute(update(StudyRun).where(StudyRun.id==run_id,
            StudyRun.status=='RUNNING').values(**values)).rowcount
        session.commit()
    if not changed:raise ValueError('Çalışma artık etkin değil.')


def _hidden_content(pdf,collected):
    return pdf or collected.lstrip().startswith(('<!--ACADEMIC_', '### Soru '))


def _generation_stage(pdf,collected):
    """Aşama etiketi: PDF isteği gerçek bir PDF üretir; '### Soru' gizli quiz
    akışıdır ve kullanıcıya 'Sorular hazırlanıyor' olarak açıklanır — 'PDF
    hazırlanıyor' ifadesi quiz seti için yanlış anlaşılıyor."""
    if pdf or collected.lstrip().startswith('<!--ACADEMIC_'):return 'PDF hazırlanıyor'
    if collected.lstrip().startswith('### Soru '):return 'Sorular hazırlanıyor'
    return 'Yanıt hazırlanıyor'


def generation(engine,run_id,iterator,*,pdf=False):
    # Fail before opening the provider stream if the user canceled during retrieval.
    checkpoint(engine,run_id,stage=_generation_stage(pdf,''))
    collected='';last=time.monotonic();completed=False
    try:
        for part in iterator:
            collected+=part
            if time.monotonic()-last>=2:
                hidden=_hidden_content(pdf,collected)
                checkpoint(engine,run_id,stage=_generation_stage(pdf,collected),
                    partial=None if hidden else collected)
                last=time.monotonic()
            yield part
        # Persist the final streamed chunk even when it arrived within the last
        # two-second checkpoint interval. Do not expose structured/private payloads.
        hidden=_hidden_content(pdf,collected)
        if collected and not hidden:
            checkpoint(engine,run_id,stage='Yanıt hazırlanıyor',partial=collected)
        completed=True
    finally:
        # A failed checkpoint means cancellation won. Explicitly close the provider
        # iterator so its HTTP/SSE response and upstream generation are released.
        if not completed:
            close=getattr(iterator,'close',None)
            if callable(close):
                try: close()
                except Exception: pass


def _drain(engine):
    from app import main
    from starlette.requests import Request
    from starlette.background import BackgroundTasks
    while True:
        run=claim(engine)
        if run is None:return
        try:
            with Session(engine) as session:
                user=session.get(main.User,run.owner_user_id)
                current=state(session,run.owner_user_id,run.course_id)
                if not user or not user.is_active or not current or current.epoch!=run.epoch:
                    raise ValueError('Çalışmaya erişim artık geçerli değil.')
                session.expunge(user)
            request=Request({'type':'http','headers':[], 'state':{'academic_run_id':run.id}})
            background=BackgroundTasks()
            # Executor threads do not inherit the HTTP storage-reader scope.
            # Pin downloaded files for this job only, including its background
            # tasks, then release readers before claiming another job.
            from app.object_cache import scope
            with scope():
                response=main._run_owned_study_request(request,run.course_id,background,run.question,user=user)
                if background.tasks:
                    import asyncio
                    asyncio.run(background())
            payload=json.loads(response.body)
            with Session(engine) as session:
                fail_in_transaction(session,run_id=run.id,owner=run.owner_user_id,course=run.course_id,
                    question=run.question,error=payload.get('error','Çalışma tamamlanamadı. Yeniden deneyebilirsin.'))
                session.commit()
        except Exception:
            # Do not store provider/user exception text or restart a paid call.
            with Session(engine) as session:
                fail_in_transaction(session,run_id=run.id,owner=run.owner_user_id,course=run.course_id,
                    question=run.question,error='Çalışma tamamlanamadı. Önceki kayıtların korunuyor.')
                session.commit()


def wake(engine):
    key=id(engine)
    with _lock:
        futures=[future for future in _running.get(key,[]) if not future.done()]
        added=[]
        while len(futures)<2:
            future=_pool.submit(_drain,engine);futures.append(future);added.append(future)
        _running[key]=futures
    def finished(future):
        try:
            with Session(engine) as session:
                pending=session.exec(select(StudyRun.id).where(StudyRun.status=='QUEUED').limit(1)).first()
            if pending:wake(engine)
        except Exception:pass
    for future in added:future.add_done_callback(finished)


def recover(engine):
    # Interrupted work is visible and needs an explicit retry, never silently billed again.
    with Session(engine) as session:
        rows=session.exec(select(StudyRun).where(StudyRun.status=='RUNNING',
            StudyRun.updated_at<now()-timedelta(minutes=15))).all()
        for row in rows:
            row.status='INTERRUPTED';row.stage='Kesildi — ilerleme korundu'
            row.error='Sunucu yeniden başladı. Çalışma otomatik tekrarlanmadı; kaydedilmiş ilerleme korunuyor.'
            row.updated_at=now();session.add(row)
            _notice_in_transaction(session,run=row,mode='STUDY_INTERRUPTED')
        session.commit()
    wake(engine)



def cancel_run(session, *, run_id, owner, course):
    """Cancel one owned job without affecting other users or their jobs."""
    row=session.exec(select(StudyRun).where(StudyRun.id==run_id,
        StudyRun.owner_user_id==owner,StudyRun.course_id==course).with_for_update()).first()
    if row is None:return None
    if row.status in ('QUEUED','RUNNING'):
        row.status='CANCELLED';row.stage='Kullanıcı tarafından iptal edildi'
        row.error='Bu çalışma iptal edildi.';row.partial_text='';row.updated_at=now()
        session.add(row)
        # Kullanıcı iptali sohbete kalıcı 'İşlem durduruldu' satırı olarak iner;
        # INTERRUPTED iptal edilirse yarıda kesildi satırı zaten yazılmıştır.
        _notice_in_transaction(session,run=row,mode='STUDY_CANCELLED')
    return row


def erase(session,owner,course=None,*,purge=False):
    from sqlalchemy import delete
    query=delete(StudyRun) if purge else update(StudyRun).values(status='CANCELLED',partial_text='',question='',
        error='Sohbet temizlendi.')
    query=query.where(StudyRun.owner_user_id==owner)
    if course is not None:query=query.where(StudyRun.course_id==course)
    session.execute(query)


def payload(session,row):
    if row.status=='RUNNING' and row.updated_at<now()-timedelta(minutes=15):
        row.status='INTERRUPTED';row.stage='Kesildi — ilerleme korundu'
        row.error='Çalışma kesildi. Kaydedilmiş ilerleme korunuyor; otomatik tekrarlanmadı.'
        session.add(row)
        _notice_in_transaction(session,run=row,mode='STUDY_INTERRUPTED')
        session.commit()
    result={'id':row.id,'status':row.status,'stage':row.stage,'question':row.question,
        'partial':row.partial_text,'error':row.error}
    if row.status=='DONE':
        from app import main
        from app.academic_pdf import pdf_artifact
        message=session.exec(select(main.StudyChatMessage).where(main.StudyChatMessage.id==row.assistant_message_id,
            main.StudyChatMessage.owner_user_id==row.owner_user_id,main.StudyChatMessage.course_id==row.course_id)).first()
        if message is None:return {**result,'status':'CANCELLED','error':'Çalışmanın sohbet kaydı artık mevcut değil.'}
        automatic='_LONG_PDF' in message.mode;updated='_EDITED_PDF' in message.mode
        result['answer']=('Yanıt çok uzun olduğu için PDF şeklinde oluşturulmuştur.' if automatic else
            'İstediğin değişiklikler uygulanarak PDF güncellendi.' if updated else 'İstediğin PDF hazır.') if message.mode.endswith('_PDF') else message.content
        result['message_id']=message.id
        if not message.mode.endswith('_PDF'):
            from app.academic_quiz_interactions import _loaded,_public,_saved_choices
            versions=main._study_source_versions(session,row.owner_user_id,row.course_id)
            restored=_loaded([message],versions)
            quiz=restored[0].get('quiz') if restored else None
            if quiz:
                selected=_saved_choices(session,row.owner_user_id,row.course_id,message.id,quiz,versions)
                result['quiz']=_public(message.id,quiz,selected)
        if message.mode.endswith('_PDF'):
            result['artifact']=pdf_artifact(row.course_id,message.id,'Ders notları',content=message.content,
                automatic=automatic,updated=updated)
    return result
