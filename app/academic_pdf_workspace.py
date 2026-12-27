"""Owned generated-PDF workspace: structure, bounded revision, AI elaboration, source registration.

The generated PDF is a deterministic render of the message content, so this
module edits structured text blocks and image tokens, never raw PDF bytes.
Revisions live in their own rows; the original answer content stays untouched.
Every entry point re-checks ownership and course fences.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

from sqlmodel import Session, select

from app.academic_pdf import IMAGE_TOKEN, MAX_PDF_TEXT, _cells, AcademicPDFError, pdf_filename

MAX_REVISION_CHARS = min(200_000, MAX_PDF_TEXT)
MAX_SECTIONS = 120
MAX_BLOCKS_PER_SECTION = 200
MAX_BLOCK_CHARS = 6_000
MAX_TABLE_CHARS = 24_000
MAX_IMAGES = 8
MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_IMAGE_DIMENSION = 1600
ALLOWED_IMAGE_MIMES = {'image/jpeg', 'image/png', 'image/webp'}
ELABORATE_MAX_SECTIONS = 6
ELABORATE_MIN_WORDS = 90
ELABORATE_MAX_PARAGRAPHS = 24
ELABORATE_MIN_PARAGRAPH_CHARS = 80
ELABORATE_MAX_PARAGRAPH_CHARS = 2_000
ELABORATE_NOTES_CHARS = 500
_elaborate_slots = threading.BoundedSemaphore(1)

ELABORATE_SYSTEM = (
    'Sen Türkçe yazan diş hekimliği akademik içerik uzmanısın. Verilen ders belgesinin '
    'yetersiz veya eksik başlıklarını, mevcut anlatımı ASLA değiştirmeden veya silmeden '
    'yalnızca ekleyerek zenginleştirirsin. Eklemeler verilen başlığın konusuyla sınırlıdır; '
    'başka başlığın konusuna girmez. Aynı bilgiyi tekrarlamazsın. Tanım, sınıflandırma, '
    'klinik bulgu, tedavi yaklaşımı gibi tam cümlelerden kurulu, sınavda işe yarayan '
    'akademik paragraflar yazarsın. Yalnızca istenen JSON çıktısını döndürürsün.'
)

ELABORATE_SCHEMA = {'type': 'object', 'properties': {'additions': {
    'type': 'array', 'items': {'type': 'object', 'properties': {
        'index': {'type': 'integer'}, 'paragraphs': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['index', 'paragraphs'], 'additionalProperties': False}}},
    'required': ['additions'], 'additionalProperties': False}


class AcademicPdfWorkspaceError(ValueError):
    pass


def parse_sections(content):
    """Mirror academic_pdf._render line classification so edits re-render identically."""
    sections = [{'heading': None, 'level': 0, 'blocks': []}]
    lines = (content or '').splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if index + 1 < len(lines) and '|' in line:
            separators = _cells(lines[index + 1])
            header = _cells(line)
            if len(header) > 1 and len(header) == len(separators) and all(
                    re.fullmatch(r':?-{3,}:?', cell) for cell in separators):
                rows = [header]
                index += 2
                while index < len(lines) and lines[index].strip() and '|' in lines[index] \
                        and len(_cells(lines[index])) == len(header):
                    rows.append(_cells(lines[index]))
                    index += 1
                sections[-1]['blocks'].append(
                    {'kind': 'table', 'text': '\n'.join('|'.join(row) for row in rows)})
                continue
        index += 1
        if not line or line.startswith('```') or re.fullmatch(r'[-_]{3,}', line):
            continue
        heading = re.match(r'^(#{1,6})\s+(.*)$', line)
        if heading:
            sections.append({'heading': heading.group(2).strip()[:200],
                             'level': len(heading.group(1)), 'blocks': []})
            continue
        token = IMAGE_TOKEN.fullmatch(line)
        if token:
            sections[-1]['blocks'].append({'kind': 'image', 'token': token.group(1)})
            continue
        bullet = re.match(r'^[-*•]\s+(.*)$', line)
        sections[-1]['blocks'].append(
            {'kind': 'bullet', 'text': bullet.group(1)} if bullet else {'kind': 'body', 'text': line})
    return [section for section in sections
            if section['heading'] is not None or section['blocks']]


_SOURCES_HEADING = 'kaynaklar'
_CIT_PDF = re.compile(r'[\wÇĞİÖŞÜçğıöşü@._\- ]{1,120}?\.pdf', re.I)
_CIT_PAGE = re.compile(r's\.\s*(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?')
_PAGE_TRAIL = re.compile(r'\s*[—–-]\s*[^.\n]{0,90}?özet\w*\s*Sayfa\s*\d{1,4}\s*$', re.I)
# Kaynak span'i: opsiyonel 'Kaynak:' öneki + .pdf ile biten ad (1-7 kelime) +
# ardışık sayfa referansları ('s. 302 (patogenez); s. 303' gibi).
_CIT_SPAN = re.compile(
    r'(?:\b[kK]aynak(?:lar)?\s*[:\-]?\s*)?'
    r'(?:[\wÇĞİÖŞÜçğıöşü@._\-]+(?:\s+[\wÇĞİÖŞÜçğıöşü@._\-]+){0,6}\.pdf'
    r'|[\wÇĞİÖŞÜçğıöşü@._\-]+\.pdf)'
    r'(?:\s*[,;]\s*(?:s\.\s*)?\d{1,4}(?:\s*[-–]\s*\d{1,4})?(?![\w-])(?:\s*\([^)\n]{0,80}\))?)*',
    re.I)


def _collect_citation_pages(span, collected):
    name = _CIT_PDF.search(span)
    if not name:
        return
    key = name.group(0).strip(' ,;:')
    pages = collected.setdefault(key, set())
    # Adın sonrasındaki tüm sayfa numaraları ('s. 3-4; 37, 39' biçimleri) span'e
    # sayfa grubu olarak girdiği için güvenle toplanır.
    for match in re.finditer(r'(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?', span[name.end():]):
        first, last = match.group(1), match.group(2)
        if last:
            pages.update(range(int(first), int(last) + 1))
        else:
            pages.add(int(first))


def _strip_citation_spans(text, collected):
    """Sayfa referansı taşıyan (veya 'Kaynak:' ile başlayan) kaynak span'lerini
    metinden ayıklar; toplama için collected'a yazar. Sayfa referansı olmayan
    sıradan .pdf geçen cümlelere dokunmaz."""
    pieces, pos, changed = [], 0, False
    for match in _CIT_SPAN.finditer(text):
        span = match.group(0)
        if not (_CIT_PAGE.search(span) or span.strip().lower().startswith('kaynak')):
            continue
        _collect_citation_pages(span, collected)
        pieces.append(text[pos:match.start()])
        pos = match.end()
        changed = True
    if not changed:
        return None
    pieces.append(text[pos:])
    text = ' '.join(''.join(pieces).split())
    text = re.sub(r'\s+([.,;:])', r'\1', text)
    text = re.sub(r'([.,;:])\s*\1+', r'\1', text)
    return re.sub(r'^[.,;:]\s*', '', text).strip()


def _compress_pages(pages):
    values = sorted(pages)
    result, index = [], 0
    while index < len(values):
        start = index
        while index + 1 < len(values) and values[index + 1] == values[index] + 1:
            index += 1
        result.append(str(values[start]) if index == start else f'{values[start]}-{values[index]}')
        index += 1
    return result


def clean_sections(sections):
    """Satır içi kaynak cümlelerini gövdeden ayıklar ve sayfa referanslarını
    belgenin SONUNA tek 'Kaynaklar' bölümü olarak yazar: aynı PDF tek satırda,
    sayfaları birleştirilmiş listelenir; adlar ve sayfa numaraları gövde
    metnine sızmaz. 'Kaynaklar' başlıklı bölüm kullanıcı denetimine bırakılır
    (içeriği temizlenmez, yeniden eklenmez) — işlem idempotenttir."""
    collected = {}
    has_sources_section = any(str(sec.get('heading') or '').strip().casefold() == _SOURCES_HEADING
                              for sec in sections)
    cleaned = []
    for section in sections:
        heading = str(section.get('heading') or '').strip()
        if heading.casefold() == _SOURCES_HEADING:
            cleaned.append(section)
            continue
        blocks = []
        for block in section['blocks']:
            if block['kind'] not in ('body', 'bullet'):
                blocks.append(dict(block))
                continue
            text = _PAGE_TRAIL.sub('', str(block.get('text', ''))).strip()
            if _CIT_PDF.search(text):
                stripped = _strip_citation_spans(text, collected)
                if stripped is None:
                    blocks.append({**block, 'text': text})
                    continue
                if not stripped:
                    continue
                text = stripped
            blocks.append({**block, 'text': text})
        cleaned.append({**section, 'heading': section.get('heading'), 'blocks': blocks})
    if collected and not has_sources_section:
        lines = []
        for name in sorted(collected):
            refs = _compress_pages(collected[name])
            lines.append(name + (' — s. ' + ', '.join(refs) if refs else ''))
        cleaned.append({'heading': 'Kaynaklar', 'level': 2,
                        'blocks': [{'kind': 'bullet', 'text': line} for line in lines]})
    return cleaned


def _table_is_placeholder(text):
    """Boş veya şablon tablo: hücresiz, tamamen boş ya da yalnız
    Başlık/hücre yer tutucularından oluşan tablo kaydedilemez."""
    rows = [_cells(line) for line in str(text).splitlines() if line.strip()]
    data = [row for row in rows if not all(re.fullmatch(r':?-{3,}:?', cell) for cell in row)]
    cells = [cell.strip().casefold() for row in data for cell in row]
    if not cells or all(not cell for cell in cells):
        return True
    return len(data) >= 2 and all(cell in {'başlık', 'hücre'} for cell in cells)


def assemble_content(sections):
    out = []
    for section in sections:
        if section.get('heading'):
            out.append('#' * max(1, min(6, int(section.get('level') or 2))) + ' ' + str(section['heading']))
        for block in section['blocks']:
            if block['kind'] == 'bullet':
                out.append('- ' + str(block['text']))
            elif block['kind'] == 'image':
                out.append('[[DAI-IMG:' + str(block['token']) + ']]')
            else:
                out.append(str(block['text']))
        out.append('')
    return '\n'.join(out).strip() + '\n'


def _section_words(section):
    return sum(len(str(block.get('text', '')).split()) for block in section['blocks']
               if block['kind'] in ('body', 'bullet'))


STRUCTURE_MARKER = '<!-- dai-pdf-structure:v3 -->'
_LEGACY_STRUCTURE_MARKER = '<!-- dai-pdf-structure:v2 -->'


def structure_current(content):
    """True when revision content was written by the current block editor.

    V53-V54 döneminin font tabanlı ekstraksiyonu tablo hücrelerini gövde
    metnine eritir ve aynı-Y satırlarını birleştirirdi; o çağın v2 marker'lı
    revizyonları artık geçerli yapı sayılmaz. v2 içeriği yine de temiz
    olabilir (V55+ parse yolu): _revision_usable içerik temizse revizyonu
    devralır, çöpse orijinal içerikten taze yapı çıkarır.
    """
    return isinstance(content, str) and content.lstrip().startswith(STRUCTURE_MARKER)


def structure_legacy(content):
    return isinstance(content, str) and content.lstrip().startswith(_LEGACY_STRUCTURE_MARKER)


def markerless_content(content):
    text = str(content or '').lstrip()
    for marker in (STRUCTURE_MARKER, _LEGACY_STRUCTURE_MARKER):
        if text.startswith(marker):
            return text[len(marker):].lstrip('\n')
    return text


def _revision_usable(revision):
    """v3 her zaman; v2 yalnızca içeriği tablo/madde yapısı taşıyorsa (parse
    dönemi). Font-dönemi çöpü (tablosuz, maddesiz erimiş metin) devralınmaz."""
    if revision is None or structure_current(revision.content):
        return revision is not None
    if not structure_legacy(revision.content):
        return False
    try:
        sections = parse_sections(markerless_content(revision.content))
    except Exception:
        return False
    tables = sum(1 for sec in sections for block in sec['blocks'] if block['kind'] == 'table')
    bullets = sum(1 for sec in sections for block in sec['blocks'] if block['kind'] == 'bullet')
    return bool(tables) or bullets >= 3


def _validate_sections(sections):
    if not isinstance(sections, list) or not 1 <= len(sections) <= MAX_SECTIONS:
        raise AcademicPdfWorkspaceError('Belge bölüm sayısı sınır dışında.')
    for section in sections:
        if not isinstance(section, dict) or set(section) - {'heading', 'level', 'blocks'}:
            raise AcademicPdfWorkspaceError('Belge bölümü doğrulanamadı.')
        heading = section.get('heading')
        if heading is not None and (not isinstance(heading, str) or len(heading) > 200):
            raise AcademicPdfWorkspaceError('Başlık sınır dışında.')
        blocks = section.get('blocks')
        if not isinstance(blocks, list) or len(blocks) > MAX_BLOCKS_PER_SECTION:
            raise AcademicPdfWorkspaceError('Bölüm blok sayısı sınır dışında.')
        for block in blocks:
            if not isinstance(block, dict) or block.get('kind') not in ('body', 'bullet', 'table', 'image'):
                raise AcademicPdfWorkspaceError('Belge bloğu doğrulanamadı.')
            if block['kind'] == 'image':
                if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', str(block.get('token', ''))):
                    raise AcademicPdfWorkspaceError('Görsel anahtarı doğrulanamadı.')
                continue
            if block['kind'] == 'table' and _table_is_placeholder(block.get('text', '')):
                raise AcademicPdfWorkspaceError('Boş tablo kaydedilemez; hücreleri doldurun veya tabloyu silin.')
            text = block.get('text')
            limit = MAX_TABLE_CHARS if block['kind'] == 'table' else MAX_BLOCK_CHARS
            if not isinstance(text, str) or len(text) > limit or '\x00' in text:
                raise AcademicPdfWorkspaceError('Metin bloğu sınır dışında.')
    content = assemble_content(sections)
    if len(content) > MAX_REVISION_CHARS:
        raise AcademicPdfWorkspaceError('Düzenlenmiş belge çok uzun.')
    return STRUCTURE_MARKER + '\n' + content


def _decode_image(data_b64, mime):
    import base64
    try:
        raw = base64.b64decode(str(data_b64), validate=True)
    except Exception:
        raise AcademicPdfWorkspaceError('Görsel verisi çözümlenemedi.')
    if not raw or len(raw) > 4 * MAX_IMAGE_BYTES:
        raise AcademicPdfWorkspaceError('Görsel boyutu sınır dışında.')
    from PIL import Image
    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except Exception:
        raise AcademicPdfWorkspaceError('Görsel dosyası okunamadı.')
    if image.mode not in ('RGB', 'L'):
        image = image.convert('RGB')
    if max(image.size) > MAX_IMAGE_DIMENSION:
        image.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION))
    output = BytesIO()
    image.save(output, format='JPEG', quality=85)
    data = output.getvalue()
    if len(data) > MAX_IMAGE_BYTES:
        raise AcademicPdfWorkspaceError('Görsel boyutu sınır dışında.')
    return data


def _revision_images_path(user_id):
    from app import main as web
    return web.UPLOAD_DIR / 'study' / 'pdf-images' / f'user_{user_id}'


def _store_image(user_id, message_id, token, data):
    from app import main as web
    directory = _revision_images_path(user_id)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f'msg{message_id}_{token}.jpg'
    destination.write_bytes(data)
    web.storage_persist_file(destination, content_type='image/jpeg')
    return {'token': token, 'path': str(destination), 'mime': 'image/jpeg', 'size': len(data)}


def _load_revision_images(stored):
    from app import main as web
    images = {}
    for entry in stored:
        try:
            local = web.storage_ensure_local(Path(entry['path']))
            images[entry['token']] = local.read_bytes()
        except Exception:
            continue
    return images


def _page_measured_lines(page):
    """Group a PDF page's text runs into visual lines with their font size.

    Returns top-to-bottom [(font_size, text)]. Table cells and paragraph lines
    that share the body size are merged later, so a table never explodes into
    per-cell/per-word blocks in the editor.
    """
    pieces = []

    def visitor(text, cm, tm, font_dict, font_size):
        cleaned = ' '.join((text or '').split())
        if not cleaned:
            return
        try:
            # Page position = text matrix mapped through the current transform;
            # tm alone is text-space and NOT comparable across text objects.
            pieces.append((round(float(cm[5]) + float(tm[5]), 1), float(cm[4]) + float(tm[4]),
                           float(font_size or 0), cleaned))
        except (TypeError, ValueError, IndexError):
            return

    page.extract_text(visitor_text=visitor)
    lines = {}
    for y, x, size, text in pieces:
        anchor = next((known for known in lines if abs(known - y) <= 2.5), None)
        if anchor is None:
            anchor = y
            lines[anchor] = []
        lines[anchor].append((x, size, text))
    measured = []
    for y in sorted(lines, reverse=True):
        parts = sorted(lines[y])
        text = ' '.join(part[2] for part in parts).strip()
        size = max(part[1] for part in parts)
        if text:
            measured.append((size, text))
    return measured


def _sentence_chunks(text, limit=1400):
    """Split merged body text into editor-friendly sentence-boundary blocks."""
    parts = re.split(r'(?<=[.!?])\s+', text.strip())
    chunks, buffer = [], ''
    for part in parts:
        candidate = (buffer + ' ' + part).strip() if buffer else part
        if len(candidate) > limit and buffer:
            chunks.append(buffer)
            buffer = part
        else:
            buffer = candidate
        while len(buffer) > MAX_BLOCK_CHARS:
            chunks.append(buffer[:MAX_BLOCK_CHARS])
            buffer = buffer[MAX_BLOCK_CHARS:].lstrip()
    if buffer:
        chunks.append(buffer)
    return chunks


def _measured_lines_to_sections(measured):
    """Headings are the lines drawn noticeably larger than the median body size.

    Consecutive same-size large lines merge into one heading; body-size lines
    (paragraphs AND table cells) merge into sentence-chunked blocks. This keeps
    the structure faithful without splitting words, cell headers or page refs
    into their own blocks.
    """
    sizes = sorted(size for size, _ in measured if size > 0)
    body = sizes[len(sizes) // 2] if sizes else 0.0
    sections = [{'heading': None, 'level': 0, 'blocks': []}]
    current = sections[0]
    body_buffer, heading_buffer, heading_size = [], [], 0.0

    def flush_body():
        nonlocal body_buffer
        if not body_buffer:
            return
        text = ' '.join(item[1] for item in body_buffer).strip()
        body_buffer = []
        for chunk in _sentence_chunks(text):
            current['blocks'].append({'kind': 'body', 'text': chunk})

    def flush_heading():
        nonlocal heading_buffer, heading_size, current
        if not heading_buffer:
            return
        flush_body()
        heading = ' '.join(item[1] for item in heading_buffer).strip()[:200]
        heading_buffer = []
        current = {'heading': heading, 'level': 2, 'blocks': []}
        sections.append(current)

    for size, text in measured:
        if _FOOTER_LINE.fullmatch(text):
            continue
        letters = [ch for ch in text if ch.isalpha()]
        upper_ratio = (sum(ch.isupper() for ch in letters) / len(letters)) if letters else 0.0
        colon_ok = text.endswith(':') and len(text) <= 60 and upper_ratio > 0.6
        is_heading = size > 0 and size > body + 0.6 and len(text) <= 120 and (
            colon_ok or not text.endswith(('.', ',', ';', ':')))
        if is_heading:
            if heading_buffer and abs(size - heading_size) <= 0.4:
                heading_buffer.append((size, text))
            else:
                flush_heading()
                heading_buffer, heading_size = [(size, text)], size
            continue
        if heading_buffer:
            flush_heading()
        body_buffer.append((size, text))
        if len(body_buffer) >= 4000:
            flush_body()
    flush_heading()
    flush_body()
    return [section for section in sections if section['heading'] is not None or section['blocks']]


REMOTE_EXTRACTION_MAX_LINES = 4000
REMOTE_EXTRACTION_MAX_PAGES = 200
_FOOTER_LINE = re.compile(r'^(?:Dental AI Akademik(?:\s+\d{1,4})?|\d{1,4}|Sayfa\s+\d+(?:\s*/\s*\d+)?)$')


def remote_sections(content, owner, course_id):
    """Editable text extracted from stored remote PDF bytes (Claude-rendered).

    Structure is rebuilt from rendered font sizes: headings are the lines drawn
    larger than the median body size; table cells merge into the surrounding
    body so the editor shows whole paragraphs, never per-word fragments. The
    original answer text and the stored bytes are not modified anywhere.
    """
    from app.academic_remote_pdf import manifest, read
    from pypdf import PdfReader
    data = manifest(content, owner=owner, course=course_id)
    measured = []
    for part in range(len(data['files'])):
        raw = read(content, owner=owner, course=course_id, part=part)
        reader = PdfReader(BytesIO(raw))
        if len(reader.pages) > REMOTE_EXTRACTION_MAX_PAGES:
            raise AcademicPdfWorkspaceError('Belge sayfa sınırını aşıyor; bu PDF düzenlenemiyor.')
        for page in reader.pages:
            for size, text in _page_measured_lines(page):
                if not text or _FOOTER_LINE.fullmatch(text):
                    continue
                measured.append((size, text))
                if len(measured) >= REMOTE_EXTRACTION_MAX_LINES:
                    raise AcademicPdfWorkspaceError('Belge metni sınırı aşıyor; bu PDF düzenlenemiyor.')
    return _measured_lines_to_sections(measured)


def load_workspace(session: Session, user, course_id: int, message_id: int):
    from app import main as web
    course = web._owned_study_course(session, user, course_id)
    if not course:
        raise AcademicPdfWorkspaceError('Ders bulunamadı veya erişim yetkiniz yok.')
    message = session.exec(select(web.StudyChatMessage).where(
        web.StudyChatMessage.id == message_id, web.StudyChatMessage.course_id == course_id,
        web.StudyChatMessage.owner_user_id == user.id, web.StudyChatMessage.role == 'ASSISTANT',
    )).first()
    if not message or not message.mode.endswith('_PDF'):
        raise AcademicPdfWorkspaceError('PDF bulunamadı veya erişim yetkiniz yok.')
    revision = session.exec(select(web.AcademicPdfRevision).where(
        web.AcademicPdfRevision.owner_user_id == user.id,
        web.AcademicPdfRevision.course_id == course_id,
        web.AcademicPdfRevision.message_id == message_id,
    )).first()
    if revision is not None and not _revision_usable(revision):
        # Font-dönemi (v2) çöp revizyonu: tablolar metne erimiş, satırlar iç
        # içe. Yok say ki editör orijinal içerikten taze yapı çıkarsın; sonraki
        # kaydetme bu satırın üzerine yazar. Temiz v2 (parse dönemi) devralınır.
        revision = None
    stored_images = json.loads(revision.images_json) if revision else []
    content = revision.content if revision else message.content
    editable = True
    extracted = False
    try:
        from app.academic_remote_pdf import is_remote
        from app.academic_pdf_tools import is_recipe
        if is_recipe(content):
            editable = False
        elif is_remote(content):
            extracted = True
    except Exception:
        editable = False
    sections = []
    if editable and extracted:
        try:
            sections = remote_sections(content, user.id, course_id)
            if not sections or sum(len(str(block.get('text', ''))) for section in sections
                                   for block in section['blocks']) < 200:
                editable = False
                sections = []
        except Exception as exc:
            import logging
            logging.getLogger('uvicorn.error.academic').warning(
                'Academic PDF structure extraction failed type=%s', type(exc).__name__)
            editable = False
            sections = []
    elif editable:
        sections = clean_sections(parse_sections(markerless_content(content)))
    used_tokens = {block['token'] for section in sections for block in section['blocks']
                   if block['kind'] == 'image'} if editable else set()
    stored_images = [entry for entry in stored_images if entry.get('token') in used_tokens] if editable else []
    return {'course_id': course_id, 'message_id': message_id, 'course_title': course.title,
            'editable': editable, 'extracted': extracted, 'has_revision': revision is not None,
            'updated_at': revision.updated_at if revision else None,
            'sections': sections, 'images': stored_images}


def save_revision(session: Session, user, course_id: int, message_id: int, payload):
    from datetime import datetime as _dt
    from app import main as web
    course = web._owned_study_course(session, user, course_id)
    if not course:
        raise AcademicPdfWorkspaceError('Ders bulunamadı veya erişim yetkiniz yok.')
    message = session.exec(select(web.StudyChatMessage).where(
        web.StudyChatMessage.id == message_id, web.StudyChatMessage.course_id == course_id,
        web.StudyChatMessage.owner_user_id == user.id, web.StudyChatMessage.role == 'ASSISTANT',
    )).first()
    if not message or not message.mode.endswith('_PDF'):
        raise AcademicPdfWorkspaceError('PDF bulunamadı veya erişim yetkiniz yok.')
    revision = session.exec(select(web.AcademicPdfRevision).where(
        web.AcademicPdfRevision.owner_user_id == user.id,
        web.AcademicPdfRevision.course_id == course_id,
        web.AcademicPdfRevision.message_id == message_id,
    )).first()
    if revision is not None and not _revision_usable(revision):
        # Çöp eski yapı revizyonunu temele alma; satırı sil ki aynı anahtarla
        # marker'lı yeni satır çakışmasın ve load taze içeriği görsün.
        session.delete(revision)
        session.flush()
        revision = None
    stored_images = json.loads(revision.images_json) if revision else []
    content = revision.content if revision else message.content
    remote = False
    try:
        from app.academic_remote_pdf import is_remote
        from app.academic_pdf_tools import is_recipe
        if is_recipe(content):
            raise AcademicPdfWorkspaceError('Bu PDF türü düzenlenemiyor; yalnızca AI üretimi belgeler düzenlenebilir.')
        remote = is_remote(content)
    except AcademicPdfWorkspaceError:
        raise
    except Exception:
        pass
    sections = payload.get('sections')
    if remote and (not isinstance(sections, list) or not sections):
        try:
            sections = remote_sections(content, user.id, course_id)
        except Exception:
            raise AcademicPdfWorkspaceError('PDF içeriği okunamadı; düzenleme kaydedilemedi.')
    sections = clean_sections(sections)
    content = _validate_sections(sections)
    used_tokens = {block['token'] for section in sections for block in section['blocks']
                   if block['kind'] == 'image'}
    existing = {entry['token']: entry for entry in stored_images}
    new_images = payload.get('images') or []
    if not isinstance(new_images, list) or len(new_images) > MAX_IMAGES:
        raise AcademicPdfWorkspaceError('Görsel sayısı sınır dışında.')
    fresh = dict(existing)
    for entry in new_images:
        token = str(entry.get('token', ''))
        if not re.fullmatch(r'[A-Za-z0-9_-]{8,64}', token):
            raise AcademicPdfWorkspaceError('Görsel anahtarı geçersiz veya zaten kullanılıyor.')
        if entry.get('mime') not in ALLOWED_IMAGE_MIMES:
            raise AcademicPdfWorkspaceError('Görsel türü desteklenmiyor.')
        data = _decode_image(entry.get('data_b64'), entry['mime'])
        if token in fresh:
            # Aynı anahtarla birebir aynı görseli yeniden göndermek idempotent
            # kabul edilir (kaydedilmiş baytlar eşleşiyorsa sessizce atlanır);
            # farklı içerik gerçek çakışmadır ve reddedilir.
            import hashlib as _hashlib
            same = False
            stored_path = fresh[token].get('path')
            if stored_path:
                try:
                    local = web.storage_ensure_local(Path(stored_path))
                    same = _hashlib.sha256(local.read_bytes()).hexdigest() == _hashlib.sha256(data).hexdigest()
                except Exception:
                    same = False
            if not same:
                raise AcademicPdfWorkspaceError('Görsel anahtarı geçersiz veya zaten kullanılıyor.')
            continue
        fresh[token] = _store_image(user.id, message_id, token, data)
    missing = used_tokens - set(fresh)
    if missing:
        raise AcademicPdfWorkspaceError('Tanımsız görsel anahtarı kullanıldı.')
    kept = [entry for token, entry in fresh.items() if token in used_tokens]
    orphan = [entry for token, entry in existing.items() if token not in used_tokens]
    now = _dt.utcnow().replace(tzinfo=None)
    if revision is None:
        revision = web.AcademicPdfRevision(owner_user_id=user.id, course_id=course_id,
                                           message_id=message_id, content=content,
                                           images_json=json.dumps(kept), created_at=now, updated_at=now)
        session.add(revision)
    else:
        revision.content = content
        revision.images_json = json.dumps(kept)
        revision.updated_at = now
        session.add(revision)
    session.commit()
    for entry in orphan:
        try:
            web.storage_delete(Path(entry['path']))
        except Exception:
            pass
    return load_workspace(session, user, course_id, message_id)


def _elaborate_call(prompt):
    from app import main as web
    from copy import copy
    from app.study_provider import GeminiStudyProvider, StudyProviderError, get_provider, target_available
    from app.academic_provider_config import academic_target
    target = academic_target('planner')
    model = target.model
    provider = GeminiStudyProvider() if target.provider == 'gemini' else copy(get_provider(target.provider))
    if not provider.api_key or not target_available(target):
        raise AcademicPdfWorkspaceError('Detaylandırma sağlayıcısı şu anda kullanılamıyor. Lütfen tekrar deneyin.')
    try:
        provider.timeout = max(10, min(int(web.os.getenv('STUDY_ACADEMIC_PLANNER_TIMEOUT_SECONDS', '75')), 75))
    except ValueError:
        provider.timeout = 75
    provider.max_attempts = 1
    provider.capacity_retry = True
    provider.response_schema = ELABORATE_SCHEMA
    provider.cache_static_system = True
    try:
        return provider.generate(model=model, system_prompt=ELABORATE_SYSTEM, history=[],
                                 prompt=prompt, temperature=0, max_output_tokens=4096)
    except StudyProviderError as exc:
        if target.provider != 'gemini' and _quota_failure(exc):
            # Anthropic kotası dolduğunda yapılandırılmış Gemini yedeği dener;
            # o da yoksa kota mesajıyla biter.
            alt = GeminiStudyProvider()
            if alt.api_key:
                try:
                    return alt.generate(model=GeminiStudyProvider.DEFAULT_MODEL if hasattr(GeminiStudyProvider, 'DEFAULT_MODEL') else model,
                                        system_prompt=ELABORATE_SYSTEM, history=[],
                                        prompt=prompt, temperature=0, max_output_tokens=4096)
                except StudyProviderError:
                    pass
        if _quota_failure(exc):
            raise AcademicPdfWorkspaceError('Yapay zekâ kredisi doldu; detaylandırma şimdilik yapılamıyor. Kredi yüklendikten sonra tekrar dene.')
        raise AcademicPdfWorkspaceError('Detaylandırma tamamlanamadı. Lütfen tekrar deneyin.')


def _quota_failure(exc):
    """Provider kota/kredi/billing hataları (Anthropic 400 reason=billing vb.)."""
    text = ' '.join([str(getattr(exc, 'reason', '')), str(getattr(exc, 'failure', '')), str(exc)]).casefold()
    return any(word in text for word in ('billing', 'credit', 'quota', 'exceeded', 'insufficient'))


def elaborate_pdf(session: Session, user, course_id: int, message_id: int, notes: str):
    from app import main as web
    workspace = load_workspace(session, user, course_id, message_id)
    if not workspace['editable']:
        raise AcademicPdfWorkspaceError('Bu PDF türü detaylandırılamıyor; yalnızca AI üretimi belgeler genişletilebilir.')
    sections = workspace['sections']
    candidates = [index for index, section in enumerate(sections)
                  if section['blocks'] and _section_words(section) < ELABORATE_MIN_WORDS]
    if not candidates:
        return {**workspace, 'expanded': 0, 'message': 'Belgenin tüm bölümleri yeterli uzunlukta; ekleme gerekmedi.'}
    candidates = candidates[:ELABORATE_MAX_SECTIONS]
    clean_notes = ' '.join(str(notes or '').split())[:ELABORATE_NOTES_CHARS]
    listing = json.dumps([{'index': index, 'heading': sections[index]['heading'],
                           'current_text': ' '.join(str(block.get('text', '')) for block in sections[index]['blocks']
                                                    if block['kind'] in ('body', 'bullet'))[:1200]}
                          for index in candidates], ensure_ascii=False)
    prompt = (f'Ders başlığı: {workspace["course_title"]}\n'
              + (f'Öğrencinin vurgusu: {clean_notes}\n' if clean_notes else '')
              + f'Zenginleştirilecek bölümler (yalnız bu indexlere ekleme yap): {listing}\n'
              'Her bölüm için mevcut anlatıyı değiştirmeden 1-3 yeni akademik paragraf yaz. '
              'JSON: {"additions":[{"index":<int>,"paragraphs":["<paragraf>", ...]}]}')
    if not _elaborate_slots.acquire(timeout=5):
        raise AcademicPdfWorkspaceError('Detaylandırma şu anda başka bir istekle meşgul. Lütfen tekrar deneyin.')
    try:
        raw = _elaborate_call(prompt)
    finally:
        _elaborate_slots.release()
    try:
        additions = json.loads(raw).get('additions') or []
    except Exception:
        raise AcademicPdfWorkspaceError('Detaylandırma yanıtı doğrulanamadı. Lütfen tekrar deneyin.')
    allowed = set(candidates)
    seen_paragraphs = set()
    applied = 0
    for entry in additions[:ELABORATE_MAX_SECTIONS]:
        if not isinstance(entry, dict) or entry.get('index') not in allowed:
            continue
        paragraphs = entry.get('paragraphs')
        if not isinstance(paragraphs, list):
            continue
        texts = []
        for paragraph in paragraphs[:6]:
            if not isinstance(paragraph, str):
                continue
            text = ' '.join(paragraph.split())
            if not ELABORATE_MIN_PARAGRAPH_CHARS <= len(text) <= ELABORATE_MAX_PARAGRAPH_CHARS:
                continue
            if text.casefold() in seen_paragraphs:
                continue
            seen_paragraphs.add(text.casefold())
            texts.append(text)
        if not texts or applied + len(texts) > ELABORATE_MAX_PARAGRAPHS:
            continue
        section = sections[entry['index']]
        last_editable = max((position for position, block in enumerate(section['blocks'])
                             if block['kind'] in ('body', 'bullet')), default=len(section['blocks']))
        section['blocks'][last_editable:last_editable] = [
            {'kind': 'body', 'text': text} for text in texts]
        applied += len(texts)
    if not applied:
        raise AcademicPdfWorkspaceError('Detaylandırma uygun içerik üretemedi. Lütfen tekrar deneyin.')
    payload = {'sections': sections, 'images': [], 'notes': None}
    result = save_revision(session, user, course_id, message_id, payload)
    return {**result, 'expanded': applied}


def pdf_bytes_for_source(session: Session, user, course_id: int, message_id: int, part: int = 0):
    """Render the owned PDF bytes (revision first), mirroring the download route."""
    from app import main as web
    course = web._owned_study_course(session, user, course_id)
    if not course:
        raise AcademicPdfWorkspaceError('Ders bulunamadı veya erişim yetkiniz yok.')
    message = session.exec(select(web.StudyChatMessage).where(
        web.StudyChatMessage.id == message_id, web.StudyChatMessage.course_id == course_id,
        web.StudyChatMessage.owner_user_id == user.id, web.StudyChatMessage.role == 'ASSISTANT',
    )).first()
    if not message or not message.mode.endswith('_PDF'):
        raise AcademicPdfWorkspaceError('PDF bulunamadı veya erişim yetkiniz yok.')
    revision = session.exec(select(web.AcademicPdfRevision).where(
        web.AcademicPdfRevision.owner_user_id == user.id,
        web.AcademicPdfRevision.course_id == course_id,
        web.AcademicPdfRevision.message_id == message_id,
    )).first()
    if revision is not None and not _revision_usable(revision):
        revision = None  # çöp eski yapı revizyonu kaynak PDF'e de yansımasın
    title = course.title
    content = revision.content if revision else message.content
    from app.academic_remote_pdf import is_remote, manifest, read, check_dependencies
    from app.academic_pdf_tools import is_recipe, render_owned_recipe, recipe_data
    if is_remote(content):
        files = manifest(content, user.id, course_id)['files']
        if not 0 <= part < len(files):
            raise AcademicPdfWorkspaceError('PDF çıktısı bulunamadı.')
        title = files[part]['name']
        check_dependencies(session, content, owner=user.id, course=course_id,
                           message_model=web.StudyChatMessage, material_model=web.StudyMaterial)
        return title, read(content, owner=user.id, course=course_id, part=part)
    if is_recipe(content):
        outputs = recipe_data(content)['outputs']
        if not 0 <= part < len(outputs):
            raise AcademicPdfWorkspaceError('PDF çıktısı bulunamadı.')
        title = outputs[part]['name']
        return title, render_owned_recipe(session, message_model=web.StudyChatMessage,
            material_model=web.StudyMaterial, owner_user_id=user.id, course_id=course_id,
            content=content, part=part, title=title)
    if part:
        raise AcademicPdfWorkspaceError('PDF çıktısı bulunamadı.')
    images = {}
    if revision:
        images = _load_revision_images(json.loads(revision.images_json))
    # Çağrı anında import: modül bu testlerde geç bağlanabildiğinden
    # modül-seviyesi bağlama, test mock'u kalıcı olarak yapışabilir.
    from app.academic_pdf import render_pdf
    return title, render_pdf(title, content, images=images)


def register_pdf_as_source(session: Session, user, course_id: int, message_id: int, part: int = 0):
    from app import main as web
    course = web._owned_study_course(session, user, course_id)
    if not course:
        raise AcademicPdfWorkspaceError('Ders bulunamadı veya erişim yetkiniz yok.')
    title, data = pdf_bytes_for_source(session, user, course_id, message_id, part)
    if not data or len(data) > 8 * 1024 * 1024 or not data.startswith(b'%PDF'):
        raise AcademicPdfWorkspaceError('PDF çıktısı doğrulanamadı.')
    filename = pdf_filename(title)
    stored_name = f'study_{course_id}_{uuid.uuid4().hex}.pdf'
    directory = web.UPLOAD_DIR / 'study' / f'user_{user.id}' / f'course_{course_id}'
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / stored_name
    destination.write_bytes(data)
    if not web._study_file_has_valid_signature(destination, '.pdf'):
        raise AcademicPdfWorkspaceError('PDF çıktısı doğrulanamadı.')
    web.storage_persist_file(destination, content_type='application/pdf')
    material = web.StudyMaterial(
        course_id=course_id, owner_user_id=user.id, original_filename=filename,
        display_name=filename, stored_filename=stored_name, file_path=str(destination),
        material_type='PDF', mime_type='application/pdf', size_bytes=len(data))
    session.add(material)
    session.flush()
    web.enqueue_material_v2(session, material)
    if web.legacy_indexing_required():
        web.work_jobs.enqueue(session, kind='LEGACY_INDEX', resource_type='COURSE', resource_id=course_id)
    course.updated_at = web._utcnow_naive()
    session.add(course)
    session.commit()
    return {'id': material.id, 'name': material.display_name, 'mime': material.mime_type,
            'size': material.size_bytes, 'index_status': material.index_status,
            'created_at': material.created_at,
            'url': f'/api/mobile/v1/academic/courses/{course_id}/materials/{material.id}/file'}
