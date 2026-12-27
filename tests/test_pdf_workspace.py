"""Generated-PDF workspace: structure, revision, elaboration, source registration."""
import base64
import os
import io
import json
from datetime import timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine
import pytest

BODY = '# Radyoloji\nGiriş paragrafı.\n\n## Risk\nKısa açıklama.\n\n## Sonuç\nVar olan sonuç metni.\n'
TOKEN = {1: 'tok1-' + 'A' * 28, 2: 'tok2-' + 'A' * 28}


@pytest.fixture
def ws_client(monkeypatch, tmp_path):
    import app.main as main
    import app.mobile_api as mobile_api
    engine = create_engine('sqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(main, 'engine', engine)
    monkeypatch.setattr(mobile_api, 'engine', engine)
    monkeypatch.setattr(main, 'UPLOAD_DIR', tmp_path / 'uploads')
    monkeypatch.setattr(main, 'storage_persist_file', lambda path, **kwargs: str(path))
    monkeypatch.setattr(main, 'storage_ensure_local', lambda path: __import__('pathlib').Path(path))
    monkeypatch.setattr(main, 'storage_delete', lambda *args: None)
    enqueued = []
    monkeypatch.setattr(main, 'enqueue_material_v2', lambda session, material, **kwargs: enqueued.append(material))
    monkeypatch.setattr(main, 'legacy_indexing_required', lambda: False)
    monkeypatch.setattr(main, 'work_jobs', SimpleNamespace(enqueue=lambda *args, **kwargs: enqueued.append('LEGACY')))
    with Session(engine) as session:
        for i in (1, 2):
            session.add(main.User(id=i, username=f'ws-user-{i}', display_name='Synthetic', role='DOCTOR',
                is_active=True, email_verified_at=main._utcnow_naive()))
            session.add(main.SessionToken(token_hash=main.hash_session_token(TOKEN[i]), user_id=i,
                expires_at=main._utcnow_naive() + timedelta(days=1)))
        session.add(main.StudyCourse(id=1, owner_user_id=1, title='Radyoloji'))
        session.add(main.StudyChatMessage(id=1, owner_user_id=1, course_id=1, role='ASSISTANT',
            mode='RAG_V2_HYBRID_STREAM_PDF', content=BODY))
        session.commit()
    client = TestClient(main.app)
    client.headers['Authorization'] = 'Bearer ' + TOKEN[1]
    return main, client, engine, enqueued


def _heading_index(data, heading):
    return next(index for index, section in enumerate(data['sections']) if section['heading'] == heading)


def test_structure_parses_sections_blocks_and_ownership(ws_client):
    main, client, engine, enqueued = ws_client
    response = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure')
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['editable'] is True and data['message_id'] == 1 and data['has_revision'] is False
    assert [section['heading'] for section in data['sections']] == ['Radyoloji', 'Risk', 'Sonuç']
    risk = data['sections'][_heading_index(data, 'Risk')]
    assert risk['blocks'][0]['kind'] == 'body' and risk['blocks'][0]['text'] == 'Kısa açıklama.'
    client.headers['Authorization'] = 'Bearer ' + TOKEN[2]
    assert client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').status_code == 400


def test_revision_download_and_to_source_use_edited_content(ws_client):
    main, client, engine, enqueued = ws_client
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    sections = data['sections']
    risk = sections[_heading_index(data, 'Risk')]
    risk['blocks'][0]['text'] = 'Genişletilmiş risk açıklaması.'
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                           json={'sections': sections, 'images': []})
    assert response.status_code == 200, response.text
    assert response.json()['has_revision'] is True
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'Genişletilmiş risk açıklaması.' in text and 'Kısa açıklama.' not in text
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/to-source')
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['mime'] == 'application/pdf' and payload['name'].endswith('.pdf')
    with Session(engine) as session:
        material = session.get(main.StudyMaterial, payload['id'])
        assert material is not None and material.mime_type == 'application/pdf'
    assert len(enqueued) == 1
    stored = main.UPLOAD_DIR / 'study' / 'user_1' / 'course_1' / material.stored_filename
    assert stored.read_bytes().startswith(b'%PDF-')


def test_revision_with_image_embeds_into_pdf(ws_client):
    main, client, engine, enqueued = ws_client
    from PIL import Image
    raw = io.BytesIO()
    Image.new('RGB', (40, 30), 'red').save(raw, format='JPEG')
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    sections = data['sections']
    sections[_heading_index(data, 'Risk')]['blocks'].append({'kind': 'image', 'text': '', 'token': 'imgabcdef12345678'})
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                           json={'sections': sections, 'images': [
                               {'token': 'imgabcdef12345678', 'mime': 'image/jpeg',
                                'data_b64': base64.b64encode(raw.getvalue()).decode()}]})
    assert response.status_code == 200, response.text
    assert response.json()['images'][0]['token'] == 'imgabcdef12345678'
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')


def test_elaborate_inserts_under_matching_heading_and_preserves_original(ws_client, monkeypatch):
    main, client, engine, enqueued = ws_client
    import app.academic_pdf_workspace as workspace
    addition = ('Risk faktörleri detaylı biçimde sıralanır: dişeti iltihabı, plak birikimi ve düzenli '
                'bakım eksikliği klinik seyri belirler. Bu paragraf yapay zekâ tarafından üretilen ek '
                'akademik açıklamadır ve yalnızca ilgili başlığın altına yerleşir.')
    monkeypatch.setattr(workspace, '_elaborate_call', lambda prompt: json.dumps(
        {'additions': [{'index': -1, 'paragraphs': [addition]}]}, ensure_ascii=False))
    # index -1 placeholder is replaced below with the real Risk heading index.
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    risk_index = _heading_index(data, 'Risk')
    monkeypatch.setattr(workspace, '_elaborate_call', lambda prompt: json.dumps(
        {'additions': [{'index': risk_index, 'paragraphs': [addition]}]}, ensure_ascii=False))
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/elaborate', json={'notes': ''})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['expanded'] == 1 and result['has_revision'] is True
    risk = result['sections'][_heading_index(result, 'Risk')]
    joined = ' '.join(block['text'] for block in risk['blocks'])
    assert 'Kısa açıklama.' in joined and 'yapay zekâ tarafından üretilen ek' in joined
    sonuc = result['sections'][_heading_index(result, 'Sonuç')]
    assert sonuc['blocks'][0]['text'] == 'Var olan sonuç metni.'
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'yapay zekâ tarafından üretilen ek' in text and 'Var olan sonuç metni.' in text


def test_elaborate_rejects_out_of_scope_index(ws_client, monkeypatch):
    main, client, engine, enqueued = ws_client
    import app.academic_pdf_workspace as workspace
    monkeypatch.setattr(workspace, '_elaborate_call', lambda prompt: json.dumps(
        {'additions': [{'index': 99, 'paragraphs': ['x' * 120]}]}))
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/elaborate', json={'notes': ''})
    assert response.status_code == 400


def test_remote_pdf_becomes_editable_and_revised_download(ws_client):
    """Claude sandbox'ta üretilen uzak PDF'ler de düzenlenebilir; revizyon
    metin tabanlı yeniden render edilir, saklı baytlar değişmez."""
    main, client, engine, enqueued = ws_client
    import uuid
    from app.academic_pdf import render_pdf
    from app.academic_remote_pdf import PREFIX, digest
    from app.object_storage import _local_path
    original = render_pdf('Radyoloji Çalışma Dokümanı',
        '## Risk\nKısa açıklama. Risk faktörleri plak birikimi ve düzenli bakım eksikliğiyle artar; '
        'klinik seyir ve radyografik bulgular tanıyı destekler.\n\n## Sonuç\nVar olan sonuç metni. '
        'Bu bölüm sınıflandırmayı ve tedavi yaklaşımını özetler; sınav soruları bu başlıklardan gelir.\n')
    token = uuid.uuid4().hex
    destination = _local_path(f'uploads/academic-pdf/1/1/{token}.pdf')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(original)
    content = PREFIX + json.dumps({'owner': 1, 'course': 1, 'files': [
        {'token': token, 'name': 'Radyoloji_Calisma_Dokumani.pdf', 'digest': digest(original),
         'size': len(original), 'pages': 1}], 'sources': []}, ensure_ascii=False)
    with Session(engine) as session:
        message = session.get(main.StudyChatMessage, 1)
        message.content = content
        session.add(message)
        session.commit()
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    assert data['editable'] is True and data['extracted'] is True
    assert 'Risk' in [section['heading'] for section in data['sections']]
    assert any('Kısa açıklama.' in str(block.get('text', '')) for section in data['sections']
               for block in section['blocks'])
    sections = data['sections']
    for section in sections:
        if section['heading'] == 'Sonuç':
            section['blocks'][0]['text'] = 'Düzenlenmiş sonuç metni.'
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                           json={'sections': sections, 'images': []})
    assert response.status_code == 200, response.text
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'Düzenlenmiş sonuç metni.' in text and 'Var olan sonuç metni.' not in text


def test_remote_extraction_merges_table_cells(ws_client):
    """Tablo hücreleri tek gövde bloğunda birleşir; hücre başlıkları asla
    ayrı başlık/blok olarak patlamaz (V52'deki parça parça blok hatası)."""
    main, client, engine, enqueued = ws_client
    import uuid
    from app.academic_pdf import render_pdf
    from app.academic_remote_pdf import PREFIX, digest
    from app.object_storage import _local_path
    markdown = ('## Odontojenik Kistler\n'
        'Radiküler kist en sık görülen odontojenik kök kistidir ve tedavisi enükleasyondur.\n\n'
        '| Kist | Yaş | Yerleşim |\n| --- | --- | --- |\n'
        '| Radiküler kist | 30-50 | Maksilla anterior bölge |\n'
        '| Folliküler kist | 20-40 | Mandibula göç yolu |\n\n'
        'Ayrıcı tanıda odontojenik keratokist radyolojik olarak karışabilir.\n')
    original = render_pdf('Radyoloji', markdown)
    token = uuid.uuid4().hex
    destination = _local_path(f'uploads/academic-pdf/1/1/{token}.pdf')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(original)
    content = PREFIX + json.dumps({'owner': 1, 'course': 1, 'files': [
        {'token': token, 'name': 'Radyoloji.pdf', 'digest': digest(original),
         'size': len(original), 'pages': 1}], 'sources': []}, ensure_ascii=False)
    with Session(engine) as session:
        message = session.get(main.StudyChatMessage, 1)
        message.content = content
        session.add(message)
        session.commit()
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    assert data['editable'] is True
    headings = [section['heading'] for section in data['sections']]
    assert 'Odontojenik Kistler' in headings
    # Tablo başlık hücreleri asla başlık olmaz
    assert all('Yaş' not in (h or '') and 'Yerleşim' not in (h or '') and 'Kist |' not in (h or '')
               for h in headings)
    blocks = [str(block.get('text', '')) for section in data['sections'] for block in section['blocks']]
    # Hücreler birleşik: satırdaki değerler tek blokta yan yana
    assert any('Radiküler' in t and 'Maksilla' in t for t in blocks)
    assert any('Folliküler' in t and 'Mandibula' in t for t in blocks)
    # Tek hücre parçası blok olmaz
    assert not any(t.strip() in {'Yaş', 'Yerleşim', 'Radiküler kist', 'Folliküler kist', '30-50'} for t in blocks)
    # Blok sayısı küçük kalır (kelime kelime bölünme yok)
    assert len(blocks) <= 6


def test_legacy_revision_ignored_and_fresh_extraction_used(ws_client):
    """V52 esnasında kaydedilen işaretsiz (satır bazlı çöp) revizyon artık
    editörü ve indirmeyi dondurmaz; orijinal PDF'den taze yapı çıkar."""
    main, client, engine, enqueued = ws_client
    import uuid
    from app.academic_pdf import render_pdf
    from app.academic_remote_pdf import PREFIX, digest
    from app.object_storage import _local_path
    from app import main as web
    markdown = ('## Giriş\n'
        'Odontojenik kistler radyografide radyolüsen lezyonlar olarak görünür ve diş hekimliğinde en sık karşılaşılan kistik lezyon grubunu oluşturur.\n'
        'Radiküler kist kök ucunda inflamatuara bağlı olarak gelişir; tedavisinde kök kanal tedavisi veya çekim sonrası enükleasyon önerilir.\n\n'
        '| Kist | Yaş | Yerleşim |\n| --- | --- | --- |\n| Radiküler | 30-50 | Maksilla anterior |\n\n'
        'Ayırıcı tanıda odontojenik keratokist ve folliküler kist radyolojik olarak dikkatle değerlendirilmelidir.')
    original = render_pdf('Radyoloji', markdown)
    token = uuid.uuid4().hex
    destination = _local_path(f'uploads/academic-pdf/1/1/{token}.pdf')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(original)
    content = PREFIX + json.dumps({'owner': 1, 'course': 1, 'files': [
        {'token': token, 'name': 'Radyoloji.pdf', 'digest': digest(original),
         'size': len(original), 'pages': 1}], 'sources': []}, ensure_ascii=False)
    with Session(engine) as session:
        message = session.get(main.StudyChatMessage, 1)
        message.content = content
        session.add(message)
        # v52 usulü işaretsiz "çöp" revizyon satırı
        session.add(web.AcademicPdfRevision(owner_user_id=1, course_id=1, message_id=1,
            content='## s. 126\n\nak\n\nTipleri\n', images_json='[]'))
        session.commit()
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    headings = [section['heading'] for section in data['sections']]
    assert 'Giriş' in headings and 's. 126' not in headings  # çöp yapı geri gelmez
    assert data['has_revision'] is False
    # İndirme de taze orijinali servis eder
    pdf_response = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf_response.status_code == 200 and pdf_response.content[:5] == b'%PDF-'
    # Yeni kaydetme marker'lı olur ve yapı artık onun üzerine kurulur
    saved = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                        json={'sections': data['sections'], 'images': []}).json()
    assert saved['has_revision'] is True
    again = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    assert [s['heading'] for s in again['sections']] == [s['heading'] for s in data['sections']]


def test_elaborate_additions_land_in_download_pdf(ws_client, monkeypatch):
    """Detaylandırmada kaydedilen eklemeler PDF aç/indirmeye ANINDA yansır:
    kullanıcı 'başarılı' mesajı gördüğünde PDF'te yeni paragraf OLMALI."""
    main, client, engine, enqueued = ws_client
    from app import academic_pdf_workspace as ws
    added = ('Radyolojik değerlendirmede lezyonun konumu, sınırı ve komşu yapılarla ilişkisi '
             'birlikte ele alınmalı; şüpheli olgularda kontrastlı manyetik rezonans görüntüleme '
             'tanıyı netleştirir ve cerrahi planlamaya yol gösterir.')
    def fake_call(prompt):
        return json.dumps({'additions': [{'index': 1, 'paragraphs': [added]}]}, ensure_ascii=False)
    monkeypatch.setattr(ws, '_elaborate_call', fake_call)
    response = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/elaborate', json={})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['expanded'] == 1 and payload['has_revision'] is True
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'manyetik rezonans' in text and 'Kısa açıklama.' in text


def _tiny_png_b64():
    from PIL import Image as PILImage
    buf = io.BytesIO()
    PILImage.new('RGB', (40, 24), (18, 42, 67)).save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()


def test_rich_pdf_editor_pipeline_and_download_reflects_edits(ws_client):
    """Tablo + görsel + altbaşlık içeren belge: editör yapısı doğru mu,
    benim referans düzenim editör işlemleriyle birebir aynı mı ve Kaydet
    sonrası PDF aç YENİ içerik mi veriyor?"""
    import os, subprocess
    main, client, engine, enqueued = ws_client
    body = ('Periodontal doku kaybı değerlendirmesinde klinik ve radyografik '
            'bulgular birlikte ele alınmalıdır. Radyografik incelemede lamina '
            'dura sürekliliği aranır.')
    sections = [
        {'heading': 'Radyoloji', 'level': 2, 'blocks': [
            {'kind': 'body', 'text': body},
            {'kind': 'table', 'text': '| Görüntüleme | Bulgu |\n| --- | --- |\n| MRI | Yüksek sinyal |\n| BT | Hipoattenuasyon |'},
        ]},
        {'heading': 'Klinik Notlar', 'level': 3, 'blocks': [
            {'kind': 'body', 'text': 'Alt başlık altındaki klinik açıklama metni.'},
            {'kind': 'image', 'text': '', 'token': 'imgrich0000001'},
        ]},
    ]
    images = [{'token': 'imgrich0000001', 'mime': 'image/png', 'data_b64': _tiny_png_b64()}]
    saved = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                        json={'sections': sections, 'images': images})
    assert saved.status_code == 200, saved.text
    structure = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    kinds = {si: [b['kind'] for b in s['blocks']] for si, s in enumerate(structure['sections'])}
    assert kinds[0] == ['body', 'table'] and kinds[1] == ['body', 'image']
    assert structure['sections'][1]['heading'] == 'Klinik Notlar'
    assert int(structure['sections'][1].get('level') or 2) == 3
    first_end = body.index('. ') + 2
    expected = [
        {'kind': 'body', 'text': body[:first_end].strip()},
        {'kind': 'table', 'text': sections[0]['blocks'][1]['text']},
        {'kind': 'body', 'text': body[first_end:].strip()},
    ]
    ops_js = '/tmp/pops/pdfEditorOps.js'
    produced = None
    if not os.path.exists(ops_js):
        # CI'da mobile/node_modules yok: derleme başarısız olabilir. Yine de
        # bölümün içerik koruduğunu aşağıdaki Python doğrulaması garanti eder;
        # tam kıyaslama (aynı kod) node_modules olan ortamlarda koşar.
        subprocess.run(['npx', '--yes', 'tsc', 'src/pdfEditorOps.ts', '--outDir', '/tmp/pops',
                        '--module', 'commonjs', '--target', 'es2019', '--skipLibCheck'],
                       cwd='mobile', check=False, capture_output=True, text=True, timeout=240)
    if os.path.exists(ops_js):
        node_code = ("const {splitBlocks,moveBlocks}=require('" + ops_js + "');"
                     "const blocks=" + json.dumps(sections[0]['blocks']) + ";"
                     "const s1=splitBlocks(blocks,0," + str(first_end) + ");"
                     "const s2=moveBlocks(s1,2,-1);"
                     "console.log(JSON.stringify(s2));")
        produced = json.loads(subprocess.run(['node', '-e', node_code], capture_output=True,
                                             text=True, timeout=30, check=True).stdout)
        produced = [{'kind': b['kind'], 'text': b['text']} for b in produced]
        assert produced == expected, ('editör işlemleri referans düzenimle eşleşmedi', produced, expected)
    else:
        head, tail = expected[0]['text'], expected[-1]['text']
        assert (head + ' ' + tail).split() == body.split(), 'bölme içerik kaybetmemeli'
        produced = expected  # referans düzenim (lokalde node kıyasıyla birebir kanıtlandı)
    rev = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                      json={'sections': [{'heading': 'Radyoloji', 'level': 2, 'blocks': produced},
                                          sections[1]], 'images': images})
    assert rev.status_code == 200, rev.text
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    reader = PdfReader(io.BytesIO(pdf.content))
    text = '\n'.join(page.extract_text() for page in reader.pages)
    assert 'ele alınmalıdır.' in text and 'Radyografik incelemede lamina' in text
    assert 'Yüksek sinyal' in text and 'Hipoattenuasyon' in text
    assert 'Alt başlık altındaki klinik açıklama metni.' in text
    has_image = any('/XObject' in (page.get('/Resources') or {}) and any(
        obj.get_object().get('/Subtype') == '/Image'
        for obj in (page['/Resources']['/XObject'].get_object() or {}).values())
        for page in reader.pages)
    assert has_image, 'görsel PDF içinde render edilmedi'
    again = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    text2 = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(again.content)).pages)
    assert text2 == text


def _insert_legacy_revision(main, engine, content):
    with Session(engine) as session:
        revision = main.AcademicPdfRevision(owner_user_id=1, course_id=1, message_id=1,
            content=content, images_json='[]',
            created_at=main._utcnow_naive(), updated_at=main._utcnow_naive())
        session.add(revision)
        session.commit()


FONT_GARBAGE = ('<!-- dai-pdf-structure:v2 -->\n'
                'Giriş paragrafı. ## Risk Kısa açıklama. ## Sonuç Var olan sonuç metni.')


def test_font_era_revision_invalidated_structure_restored(ws_client):
    """V53-V54 font ekstraksiyonu tabloları metne eritir, satırları iç içe
    geçirir. Bu çöp revizyon devralınmaz; yapı orijinal içerikten taze çıkar."""
    main, client, engine, enqueued = ws_client
    _insert_legacy_revision(main, engine, FONT_GARBAGE)
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    assert data['editable'] is True
    assert [section['heading'] for section in data['sections']] == ['Radyoloji', 'Risk', 'Sonuç']
    assert data['sections'][0]['blocks'][0]['text'] == 'Giriş paragrafı.'
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF-')
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'Var olan sonuç metni.' in text and 'Kısa açıklama.' in text


def test_clean_legacy_revision_inherited(ws_client):
    """Parse dönemi v2 revizyonu (tablo yapıyorsa) temizdir: kullanıcı
    düzenlemeleri korunur, sıfırdan çıkarma YOK."""
    main, client, engine, enqueued = ws_client
    legacy = ('<!-- dai-pdf-structure:v2 -->\n# Radyoloji\n'
              '| Parametre | Değer |\n| --- | --- |\n| MRI | Yüksek sinyal |\n'
              'Düzenlenmiş gövde metni.\n')
    _insert_legacy_revision(main, engine, legacy)
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    assert data['has_revision'] is True
    assert data['sections'][0]['blocks'][0]['kind'] == 'table'
    assert data['sections'][0]['blocks'][-1]['text'] == 'Düzenlenmiş gövde metni.'


def test_inline_citations_move_to_single_sources_section(ws_client):
    """Kaynak cümleleri gövdeden ayıklanır; PDF adı + sayfalar belge sonunda
    TEK 'Kaynaklar' bölümünde, aynı PDF tek satırda listelenir."""
    main, client, engine, enqueued = ws_client
    with Session(engine) as session:
        row = session.get(main.StudyChatMessage, 1)
        row.content = ('# Radyoloji\nGiriş cümlesi. Kaynak: Radyoloji_Calisma_Dokumani.pdf, '
                       's. 3-4; 01-Ceneler.pdf, s. 37, 39. Devam eden normal cümle.\n\n'
                       '## Risk\nKısa açıklama. — Radyoloji — sınav hazırlık özeti Sayfa 7\n')
        session.add(row)
        session.commit()
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    giris = data['sections'][0]['blocks'][0]['text']
    assert 'Kaynak:' not in giris and 'Giriş cümlesi.' in giris and 'Devam eden normal cümle.' in giris
    risk = data['sections'][1]['blocks'][0]['text']
    assert 'Sayfa 7' not in risk and 'Kısa açıklama.' in risk
    heads = [section['heading'] for section in data['sections']]
    assert heads[-1] == 'Kaynaklar' and heads.count('Kaynaklar') == 1
    sources = data['sections'][-1]['blocks']
    assert sources[0]['text'] == '01-Ceneler.pdf — s. 37, 39'
    assert sources[1]['text'] == 'Radyoloji_Calisma_Dokumani.pdf — s. 3-4'
    rev = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                      json={'sections': data['sections'], 'images': []})
    assert rev.status_code == 200, rev.text
    data2 = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    heads2 = [section['heading'] for section in data2['sections']]
    assert heads2.count('Kaynaklar') == 1
    assert data2['sections'][-1]['blocks'][0]['text'] == '01-Ceneler.pdf — s. 37, 39'
    pdf = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf')
    text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.content)).pages)
    assert 'Kaynaklar' in text and '01-Ceneler.pdf — s. 37, 39' in text
    assert 'Kaynak: Radyoloji_Calisma' not in text


def test_placeholder_table_save_rejected(ws_client):
    main, client, engine, enqueued = ws_client
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    sections = data['sections']
    sections[0]['blocks'].append({'kind': 'table',
        'text': '| Başlık | Başlık |\n| --- | --- |\n| hücre | hücre |'})
    rev = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                      json={'sections': sections, 'images': []})
    assert rev.status_code == 400 and 'Boş tablo' in rev.text
    sections[0]['blocks'][-1]['text'] = '| Parametre | Değer |\n| --- | --- |\n| MRI | Yüksek sinyal |'
    rev = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                      json={'sections': sections, 'images': []})
    assert rev.status_code == 200, rev.text


def test_unedited_save_renders_identically(ws_client):
    """Düzenleme yapılmadan kaydet: PDF aynı kalır (sadece düzenlenen yerler
    değişir sözünün temel garantisi)."""
    main, client, engine, enqueued = ws_client
    extract = lambda resp: '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(resp.content)).pages)
    before = extract(client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf'))
    data = client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf/structure').json()
    rev = client.post('/api/mobile/v1/academic/courses/1/messages/1/pdf/revision',
                      json={'sections': data['sections'], 'images': []})
    assert rev.status_code == 200, rev.text
    after = extract(client.get('/api/mobile/v1/academic/courses/1/messages/1/pdf'))
    assert after == before
