import pytest
from test_mobile_chat_actions import chat, _SESSION_TOKEN
from app import main
from sqlmodel import Session,select
import io,json,hashlib
from PIL import Image


def course(engine,ident=1,owner=1):
    with Session(engine) as s:s.add(main.StudyCourse(id=ident,owner_user_id=owner,title='Synthetic course'));s.commit()


def test_mobile_academic_router_source_parses_and_registers_each_route_once():
    import ast
    from pathlib import Path
    from app.mobile_academic_api import router

    source_path = Path(main.__file__).with_name("mobile_academic_api.py")
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    declared = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue
            owner = decorator.func.value
            if not isinstance(owner, ast.Name) or owner.id != "router" or not decorator.args:
                continue
            route_path = decorator.args[0]
            if isinstance(route_path, ast.Constant) and isinstance(route_path.value, str):
                declared.append((decorator.func.attr.upper(), route_path.value))

    registered = [
        (method, route.path)
        for route in router.routes
        for method in (route.methods or ())
    ]
    assert declared, "the native Academic adapter must declare routes"
    assert len(declared) == len(set(declared)), "duplicate route decorators register shadow endpoints"
    assert len(registered) == len(set(registered)), "FastAPI router must not register duplicate method/path pairs"


def test_native_academic_course_crud_and_ownership(chat):
    client,engine=chat
    result=client.post('/api/mobile/v1/academic/library',json={'title':'Synthetic new course','description':'Synthetic description','request_key':'synthetic-course-crud-key-0001'})
    assert result.status_code==200,result.text
    ident=result.json()['course']['id']
    assert client.put(f'/api/mobile/v1/academic/courses/{ident}',json={'title':'Renamed synthetic course'}).status_code==200
    assert client.get('/api/mobile/v1/academic/library?q=Renamed').json()['items'][0]['id']==ident
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    assert client.get(f'/api/mobile/v1/academic/courses/{ident}/workspace').status_code==404
    assert client.delete(f'/api/mobile/v1/academic/courses/{ident}').status_code==404
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[1]
    assert client.delete(f'/api/mobile/v1/academic/courses/{ident}').status_code==200


def test_native_study_run_is_durable_owned_and_reuses_request_key(chat,monkeypatch):
    from app import academic_study_runs
    client,engine=chat;course(engine)
    monkeypatch.setattr(main,'course_v2_ready',lambda *a,**kw:True)
    monkeypatch.setattr(academic_study_runs,'wake',lambda *a,**kw:None)
    values={'message':'Synthetic question','request_key':'synthetic-request-key-0001'}
    path='/api/mobile/v1/academic/courses/1/runs'
    first=client.post(path,json=values);assert first.status_code==202,first.text
    ident=first.json()['run']['id']
    assert client.post(path,json=values).json()['run']['id']==ident
    assert client.post(path,json={**values,'message':'Different question'}).status_code==409
    receipt=client.get(path+'/receipt',params={'request_key':values['request_key']});assert receipt.status_code==200 and receipt.json()['run']['id']==ident
    assert client.get(path+'/active').json()['run']['id']==ident
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    assert client.get(path+f'/{ident}').status_code==404
    assert client.get(path+'/receipt',params={'request_key':values['request_key']}).status_code==404


def test_native_academic_upload_keeps_web_validation_and_durable_index_job(chat,monkeypatch):
    client,engine=chat;course(engine)
    monkeypatch.setattr(main,'_wake_academic_modal_indexer',lambda:True)
    monkeypatch.setattr(main,'storage_persist_file',lambda *a,**kw:None)
    raw=io.BytesIO();Image.new('RGB',(12,12),'white').save(raw,format='PNG')
    path='/api/mobile/v1/academic/courses/1/materials'
    assert client.post(path,files={'files':('invalid.pdf',b'not a PDF','application/pdf')}).status_code==400
    result=client.post(path,data={'original_filename':'Synthetic.png'},files={'files':('cache-random.png',raw.getvalue(),'image/png')});assert result.status_code==200,result.text
    data=client.get('/api/mobile/v1/academic/courses/1/workspace').json()
    assert data['max_file_bytes']==150*1024*1024 and data['materials'][0]['name']=='Synthetic.png'
    assert 'file_path' not in str(data)
    ident=data['materials'][0]['id'];assert client.get(path+f'/{ident}/file').status_code==200
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2];assert client.get(path+f'/{ident}/file').status_code==404
    assert client.delete(path+f'/{ident}').status_code==404


def test_native_quiz_keeps_key_hidden_until_first_choice_and_shows_grounded_explanation(chat):
    from app.academic_quiz import pack_evidence,render_quiz
    client,engine=chat;course(engine)
    question={'stem':'Synthetic ölçüm modeli için hangi seçenek geçerlidir?','options':['Alpha','Beta','Gamma','Delta','Epsilon'],'correct':'B','rationale':'Synthetic source explanation','fact':'Synthetic measurement fact','source':'Synthetic notes page 1','material_id':1,'page':1}
    quiz={'questions':[question]};content=render_quiz(quiz)
    with Session(engine) as s:
        versions=main._study_source_versions(s,1,1)
        s.add(main.StudyChatMessage(id=11,course_id=1,owner_user_id=1,role='ASSISTANT',content=content,source_evidence_json=pack_evidence('[]',quiz,content,versions)));s.commit()
    path='/api/mobile/v1/academic/courses/1'
    before=client.get(path+'/quizzes');assert before.status_code==200,before.text
    assert before.json()['quizzes'][0]['questions'][0]['result'] is None
    assert 'Synthetic source explanation' not in before.text and 'correct_choice' not in before.text
    answer=client.post(path+'/quizzes/11/answers',json={'number':1,'choice':'C'});assert answer.status_code==200,answer.text
    assert answer.json()['result']['correct'] is False and answer.json()['result']['correct_choice']=='B'
    after=client.get(path+'/quizzes').json()['quizzes'][0]['questions'][0]
    assert after['rationale']=='Synthetic source explanation'
    assert client.post(path+'/quizzes/11/answers',json={'number':1,'choice':'B'}).json()['result']['selected']=='C'
    timeline=client.get(path+'/timeline').json()['items'];assert timeline[0]['content']=='' and timeline[0]['quiz']
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2];assert client.get(path+'/quizzes').status_code==404


def test_native_academic_feedback_is_persisted_and_owner_scoped(chat):
    client,engine=chat;course(engine)
    with Session(engine) as s:s.add(main.StudyChatMessage(id=11,course_id=1,owner_user_id=1,role='ASSISTANT',content='Synthetic answer'));s.commit()
    path='/api/mobile/v1/academic/courses/1/messages/11/feedback'
    assert client.post(path,json={'vote':'like'}).status_code==200
    assert client.get('/api/mobile/v1/academic/courses/1/timeline').json()['items'][0]['vote']=='like'
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2];assert client.post(path,json={'vote':'dislike'}).status_code==404


def test_native_academic_learning_and_clear_preserve_web_ownership(chat):
    client,engine=chat;course(engine)
    with Session(engine) as s:s.add(main.StudyChatMessage(id=11,course_id=1,owner_user_id=1,role='ASSISTANT',content='Synthetic answer'));s.commit()
    path='/api/mobile/v1/academic/courses/1'
    response=client.get(path+'/learning');assert response.status_code==200 and 'practiced_facts' in response.json()['learning']
    assert response.headers['cache-control']=='private, no-store'
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    assert client.delete(path+'/timeline').status_code==404
    assert client.get(path+'/learning').status_code==404
    assert client.get(path+'/materials/1/pages/1/text').status_code==404
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[1]
    assert client.delete(path+'/timeline').status_code==200
    assert client.get(path+'/timeline').json()['items']==[]



def test_native_academic_run_cancel_is_owner_course_scoped_and_idempotent(chat,monkeypatch):
    from app import academic_study_runs
    client,engine=chat;course(engine);course(engine,ident=2)
    monkeypatch.setattr(main,'course_v2_ready',lambda *a,**kw:True)
    monkeypatch.setattr(academic_study_runs,'wake',lambda *a,**kw:None)
    path='/api/mobile/v1/academic/courses/1/runs'
    created=client.post(path,json={'message':'Synthetic cancellable question','request_key':'synthetic-cancel-key-0001'})
    assert created.status_code==202,created.text
    ident=created.json()['run']['id'];cancel_path=path+f'/{ident}/cancel'

    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    foreign=client.post(cancel_path)
    assert foreign.status_code==404

    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[1]
    cross_course=client.post(f'/api/mobile/v1/academic/courses/2/runs/{ident}/cancel')
    assert cross_course.status_code==404
    still_queued=client.get(path+f'/{ident}')
    assert still_queued.status_code==200 and still_queued.json()['run']['status']=='QUEUED'

    cancelled=client.post(cancel_path)
    assert cancelled.status_code==200,cancelled.text
    assert cancelled.headers['cache-control']=='private, no-store'
    assert cancelled.json()['run']['status']=='CANCELLED'
    assert cancelled.json()['run']['partial']==''
    repeated=client.post(cancel_path)
    assert repeated.status_code==200 and repeated.json()['run']['status']=='CANCELLED'


def test_cancelled_academic_run_rejects_late_completion(chat,monkeypatch):
    import pytest
    from app import academic_study_runs
    client,engine=chat;course(engine)
    monkeypatch.setattr(main,'course_v2_ready',lambda *a,**kw:True)
    monkeypatch.setattr(academic_study_runs,'wake',lambda *a,**kw:None)
    path='/api/mobile/v1/academic/courses/1/runs'
    created=client.post(path,json={'message':'Synthetic cancellable work','request_key':'synthetic-late-cancel-0001'})
    assert created.status_code==202,created.text
    ident=created.json()['run']['id']
    with Session(engine) as s:
        row=s.get(academic_study_runs.StudyRun,ident)
        row.status='RUNNING';row.partial_text='Synthetic visible checkpoint';s.add(row);s.commit()
    cancelled=client.post(path+f'/{ident}/cancel')
    assert cancelled.status_code==200,cancelled.text
    assert cancelled.json()['run']['status']=='CANCELLED'
    assert cancelled.json()['run']['partial']==''
    with Session(engine) as s:
        with pytest.raises(ValueError,match='iptal edildi|sohbet değişti'):
            academic_study_runs.complete_in_transaction(s,run_id=ident,owner=1,course=1,message_id=999)

def test_native_academic_course_create_receipt_is_idempotent_and_owner_scoped(chat):
    client,engine=chat
    path='/api/mobile/v1/academic/library'
    receipt_path=path+'/receipt'
    payload={'title':'Synthetic receipt course','description':'Synthetic description','request_key':'synthetic-course-create-key-0001'}

    first=client.post(path,json=payload)
    assert first.status_code==200,first.text
    course_id=first.json()['course']['id']
    second=client.post(path,json={**payload,'title':'  Synthetic   receipt course  ','description':' Synthetic description '})
    assert second.status_code==200,second.text
    assert second.json()['course']['id']==course_id
    receipt=client.get(receipt_path,params={'request_key':payload['request_key']})
    assert receipt.status_code==200 and receipt.json()['workspace']['course']['id']==course_id

    changed=client.post(path,json={**payload,'description':'Different synthetic description'})
    assert changed.status_code==409
    with Session(engine) as session:
        owned=session.exec(select(main.StudyCourse).where(
            main.StudyCourse.owner_user_id==1,
            main.StudyCourse.title=='Synthetic receipt course',
        )).all()
        assert len(owned)==1

    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    hidden=client.get(receipt_path,params={'request_key':payload['request_key']})
    assert hidden.status_code==200 and hidden.json()['workspace'] is None
    other=client.post(path,json=payload)
    assert other.status_code==200,other.text
    assert other.json()['course']['id']!=course_id

    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[1]
    assert client.delete(f"/api/mobile/v1/academic/courses/{course_id}").status_code==200
    deleted=client.get(receipt_path,params={'request_key':payload['request_key']})
    assert deleted.status_code==410


def test_native_academic_course_receipt_requires_valid_key_and_unique_schema(chat):
    client,engine=chat
    path='/api/mobile/v1/academic/library'
    assert client.post(path,json={'title':'Synthetic course','description':''}).status_code==422
    assert client.post(path,json={'title':'Synthetic course','description':'','request_key':'short'}).status_code==422
    assert client.get(path+'/receipt',params={'request_key':'short'}).status_code==422
    assert any(
        getattr(item,'name',None)=='uq_studycoursecreatereceipt_owner_key'
        and {column.name for column in item.columns}=={'owner_user_id','request_key'}
        for item in main.StudyCourseCreateReceipt.__table__.constraints
    )


def _synthetic_png(seed=0):
    image=Image.new('RGB',(12,12),(0,0,0))
    if seed:
        image.putpixel((0,0),(255,255,255))
    raw=io.BytesIO()
    image.save(raw,format='PNG',compress_level=0)
    return raw.getvalue()


def test_native_academic_upload_receipt_is_content_bound_idempotent_and_owner_scoped(chat,monkeypatch):
    client,engine=chat;course(engine)
    monkeypatch.setattr(main,'_wake_academic_modal_indexer',lambda:True)
    monkeypatch.setattr(main,'storage_persist_file',lambda *a,**kw:None)
    path='/api/mobile/v1/academic/courses/1/materials'
    receipt_path=path+'/receipt'
    request_key='synthetic-academic-upload-key-0001'
    original=_synthetic_png(0);different=_synthetic_png(1)
    assert len(original)==len(different) and original!=different

    payload={'original_filename':'Synthetic.png','request_key':request_key}
    first=client.post(path,data=payload,files={'files':('cache-random.png',original,'image/png')})
    assert first.status_code==200,first.text
    first_receipt=first.json()['receipt']
    material_id=first_receipt['material_id']
    assert first_receipt['course_id']==1 and first_receipt['request_key']==request_key
    assert first_receipt['content_sha256']==hashlib.sha256(original).hexdigest()
    assert len(first_receipt['payload_hash'])==64

    replay=client.post(path,data=payload,files={'files':('another-cache-name.png',original,'image/png')})
    assert replay.status_code==200,replay.text
    assert replay.json()['receipt']==first_receipt
    workspace=client.get('/api/mobile/v1/academic/courses/1/workspace').json()
    assert [item['id'] for item in workspace['materials']]==[material_id]

    changed=client.post(path,data=payload,files={'files':('cache-random.png',different,'image/png')})
    assert changed.status_code==409,changed.text
    assert client.get('/api/mobile/v1/academic/courses/1/workspace').json()['materials'][0]['id']==material_id

    lookup=client.get(receipt_path,params={'request_key':request_key})
    assert lookup.status_code==200 and lookup.json()['receipt']==first_receipt
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    assert client.get(receipt_path,params={'request_key':request_key}).status_code==404
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[1]
    assert client.delete(path+f'/{material_id}').status_code==200
    assert client.get(receipt_path,params={'request_key':request_key}).status_code==410


def test_native_academic_upload_receipt_validates_keys_and_has_unique_owner_course_schema(chat):
    client,engine=chat;course(engine)
    path='/api/mobile/v1/academic/courses/1/materials'
    assert client.post(path,data={'request_key':'short'},files={'files':('x.png',_synthetic_png(),'image/png')}).status_code==422
    assert client.get(path+'/receipt',params={'request_key':'short'}).status_code==422
    assert any(
        getattr(item,'name',None)=='uq_studymaterialuploadreceipt_owner_course_key'
        and {column.name for column in item.columns}=={'owner_user_id','course_id','request_key'}
        for item in main.StudyMaterialUploadReceipt.__table__.constraints
    )



def test_native_upload_failure_returns_json_and_replays_durable_receipt(chat,monkeypatch):
    """Canlıda beklenmeyen hata düz metin 500 döndürüyordu; istemci her koşulda
    JSON almalı, fiş commitsiz kalmışsa aktarım başarıya bağlanmalı."""
    client,engine=chat;course(engine)
    monkeypatch.setattr(main,'storage_persist_file',lambda *a,**kw:None)
    monkeypatch.setattr(main,'upload_study_materials',lambda *a,**kw:(_ for _ in ()).throw(RuntimeError('Synthetic live crash')))
    path='/api/mobile/v1/academic/courses/1/materials'
    key='synthetic-upload-key-0009'
    body={'original_filename':'Synthetic.png','request_key':key}
    result=client.post(path,data=body,files={'files':('cache-random.png',b'not a PDF','application/pdf')})
    assert result.status_code==500,result.text
    assert result.headers['content-type'].startswith('application/json'),result.text
    payload=result.json();assert payload['ok'] is False and payload['error']
    # Kalıcı fiş ve kaynak daha önce commitsiz kalmış olsun
    from app.academic_material_upload_receipts import StudyMaterialUploadReceipt,material_upload_payload_hash
    with Session(engine) as s:
        s.add(main.StudyMaterial(id=99,course_id=1,owner_user_id=1,original_filename='Synthetic.png',
            display_name='Synthetic.png',stored_filename='study_1_x.png',file_path='study/1/99.png',
            material_type='IMAGE',mime_type='image/png',size_bytes=100));s.commit()
        payload_hash=material_upload_payload_hash(owner_user_id=1,course_id=1,filename='Synthetic.png',
            mime_type='image/png',size_bytes=100,content_sha256='a'*64)
        s.add(StudyMaterialUploadReceipt(owner_user_id=1,course_id=1,request_key=key,
            payload_hash=payload_hash,content_sha256='a'*64,material_id=99));s.commit()
    result=client.post(path,data=body,files={'files':('cache-random.png',b'not a PDF','application/pdf')})
    assert result.status_code==200,result.text
    assert result.json()['receipt']['material_id']==99
    # Yabancı kullanıcı kendi dersinde replay yapamaz
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[2]
    assert client.post(path,data=body,files={'files':('cache-random.png',b'not a PDF','application/pdf')}).status_code==500
    client.headers['Authorization']='Bearer ' + _SESSION_TOKEN[1]


def test_native_upload_failure_keeps_validation_errors_untouched(chat,monkeypatch):
    """Doğrulama hataları (HTTPException) aynen korunur; catch-all bunları maskelemez."""
    from fastapi import HTTPException
    client,engine=chat;course(engine)
    monkeypatch.setattr(main,'storage_persist_file',lambda *a,**kw:None)
    def reject(*a,**kw):raise HTTPException(400,'Synthetic validation error')
    monkeypatch.setattr(main,'upload_study_materials',reject)
    path='/api/mobile/v1/academic/courses/1/materials'
    bad=client.post(path,files={'files':('invalid.pdf',b'not a PDF','application/pdf')})
    assert bad.status_code==400,bad.text
    assert bad.headers['content-type'].startswith('application/json'),bad.text
    assert bad.json()['detail']=='Synthetic validation error'
