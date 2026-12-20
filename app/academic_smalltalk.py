"""Kısa sohbet (selamlama, teşekkür, veda vb.) için kaynak taraması gerektirmeyen
hızlı yanıt yolu.

Akademik çalışma akışı gerçek çalışma istekleri içindir: yorumlama + gömme +
tarama + üretim. 'selam' gibi bir mesaj bu boru hattının HİÇBİRİNÜ gerektirmez;
eski davranış tam boru hattını çalıştırdığı için basit bir selamlama bile
19-51 saniye sürüyor ve aşama etiketi 'Kaynaklar taranıyor' diyordu. Bu modül
yalnızca kesin küçük sohbet mesajlarını tanır ve anında, sıcak, kısa bir yanıt
döndürür. Tanıma bilinçli olarak dardır: şüpheli her mesaj normal boru hattına
düşer (yanlış NEGATİF güvenlidir; yanlış POZİTİF gerçek çalışmayı bozar).
"""
from __future__ import annotations

import re

# Çalışma isteği belirten kökler: mesajda bunlardan biri geçiyorsa bu küçük
# sohbet DEĞİLDİR — normal boru hattı (yorumlama + tarama + üretim) işler.
_STUDY_ROOTS = (
    'soru', 'soruş', 'sora', 'sordu', 'özet', 'ozet', 'anlat', 'açıkla', 'acikla',
    'öğret', 'ogret', 'hazır', 'quiz', 'sınav', 'sinav', 'deneme', 'çöz', 'coz',
    'karşılaştır', 'karsilastir', 'tablo', 'liste', 'madde', 'başlık', 'baslik',
    'konu', 'ders', 'not', 'pdf', 'sayfa', 'bölüm', 'bolum', 'devam', 'tekrar',
    'ezber', 'çalış', 'calis', 'incele', 'çıkar', 'cikar', 'üret', 'uret',
    'yaz', 'bul', 'ara', 'göster', 'goster', 'eksik', 'fark', 'doldur',
    'öğren', 'ogren', 'test',
)

# Tek kelimelik kalıplar kelime listesinde eşleşir; çok kelimeli kalıplar
# normalize edilmiş tam metinde alt dizi olarak aranır.
_WORDS_BY_KIND = {
    'greeting': ('selam', 'selamlar', 'slm', 'merhaba', 'mrb', 'hey', 'hello',
                 'hi', 'sa', 'günaydın', 'gunaydin', 'bye', 'baybay'),
    'thanks': ('teşekkür', 'tesekkur', 'teşekkürler', 'sağol', 'sagol', 'saol',
               'eyvallah', 'tşk', 'tsk', 'thanks', 'harika', 'süper', 'super',
               'mükemmel', 'bravo'),
    'how_are_you': ('nasılsın', 'nasilsin', 'naber', 'nbr', 'napıyorsun', 'napiyorsun'),
}
_PHRASES_BY_KIND = {
    'greeting': ('selamün aleyküm', 'selamun aleyküm', 'selamın aleyküm',
                  'iyi günler', 'iyi öğlenler', 'iyi akşamlar', 'iyi aksamlar',
                  'iyi geceler'),
    'thanks': ('eline sağlık', 'eline saglik', 'thank you', 'çok sağol',
               'cok sagol', 'çok teşekkür', 'cok tesekkur'),
    'farewell': ('görüşürüz', 'gorusuruz', 'hoşça kal', 'hosca kal', 'bay bay',
                 'iyi çalışmalar', 'iyi calismalar', 'görüşmek üzere',
                 'gorusmek uzere', 'bye bye'),
    'how_are_you': ('ne haber', 'nasıl gidiyor', 'nasil gidiyor',
                    'keyifler nasıl', 'iyi misin'),
    'identity': ('sen kimsin', 'kimsin', 'adın ne', 'adin ne', 'nesin',
                 'ne işe yararsın', 'ne ise yararsin', 'ne yapabilirsin',
                 'neler yapabilirsin', 'kim olduğunu anlat', 'kendini tanıt',
                 'kendini tanit'),
}

_WORD_RE = re.compile(r'[a-zçğıöşü0-9]+', re.IGNORECASE)
_MAX_WORDS = 6
_MAX_CHARS = 60

# Selamlamaya eşlik edebilen, tek başına anlam taşımayan dolgu kelimeleri.
_FILLERS = frozenset((
    'bir', 'şey', 'çok', 'cok', 'ya', 'da', 'de', 've', 'ben', 'sen',
    'bu', 'şimdi', 'ederim', 'olmuş', 'olmus', 'iyi',
    # Günlük hitap şekilleri: kalıbın yanında geçebilir, tek başına anlam taşımaz.
    'kanka', 'kanki', 'kankam', 'abi', 'abla', 'bro', 'dostum', 'usta',
))
# Tüm küçük sohbet belirteçleri ve kalıp kelimeleri: izin verilen kelime havuzu.
_ALL_TOKENS = frozenset(t for tokens in _WORDS_BY_KIND.values() for t in tokens)
_PHRASE_WORDS = frozenset(
    word for phrases in _PHRASES_BY_KIND.values() for phrase in phrases for word in phrase.split()
)
_ALLOWED_WORDS = _ALL_TOKENS | _PHRASE_WORDS | _FILLERS


def _normalize(message: str) -> str:
    return re.sub(r'\s+', ' ', (message or '').strip()).lower()


def _collapse(word: str) -> str:
    """'selaaamm' → 'selam': günlük dildeki uzatılmış harfleri sıkıştırır."""
    return re.sub(r'(.)\1+', r'\1', word)


def _word_matches(word: str, tokens: frozenset[str] | tuple[str, ...]) -> bool:
    collapsed = _collapse(word)
    for token in tokens:
        if word == token or collapsed == token:
            return True
        if len(token) >= 5 and (word.startswith(token) or collapsed.startswith(token)):
            return True
    return False


def _is_allowed_word(word: str) -> bool:
    return _word_matches(word, _ALLOWED_WORDS)


def _is_study_word(word: str) -> bool:
    collapsed = _collapse(word)
    return any(word.startswith(root) or collapsed.startswith(root) for root in _STUDY_ROOTS)


# Konusu olmayan çok kısa istekler: 'Evet anlat', 'anlat', 'özetle', 'anlatır
# mısın'. Hangi konunun istendiğini söylemeyen bu mesajlar tam boru hattında
# (yorumlama + tarama + üretim) konu tahminine kalır; bunun yerine tek seferde,
# kaynak iddiası taşımayan bir yönlendirme sorusu döndürülür — anında ve
# sağlayıcı durumundan bağımsız. Eşleşme bilinçli olarak dardır: izinli kelime
# havuzunun dışında tek bir kelime varsa (örn. 'panoramik filmi anlat') mesaj
# gerçek bir çalışma isteğidir. 'devam' bilinçli olarak kök değildir: 'devam et'
# önceki anlatımı sürdürme isteği olarak tam boru hattında kalmalıdır.
_UNCLEAR_WORDS = (
    'evet', 'hayır', 'hayir', 'tamam', 'ok', 'okey', 'okay', 'olur',
    'aynı', 'ayni', 'lütfen', 'lutfen', 'anlat', 'özetle', 'ozetle',
    'misin', 'mısın', 'eder', 'ederim',
)
_UNCLEAR_ROOTS = ('anlat', 'özetle', 'ozetle')
_UNCLEAR_MAX_WORDS = 4
_UNCLEAR_MAX_CHARS = 40


def _unclear_instruction_reply(text: str, *, has_notes: bool) -> str | None:
    """Konusuz kısa istek ('Evet anlat' gibi) için yönlendirme sorusu.

    Gerçek çalışma istekleriyle karışmayı önlemek için mesajdaki her kelime
    izinli havuzla eşleşmeli ve en az bir anlatım kökü bulunmalıdır.
    """
    if not text or len(text) > _UNCLEAR_MAX_CHARS:
        return None
    if '?' in text or any(ch.isdigit() for ch in text):
        return None
    words = _WORD_RE.findall(text)
    if not words or len(words) > _UNCLEAR_MAX_WORDS:
        return None
    if not any(_word_matches(word, _UNCLEAR_ROOTS) for word in words):
        return None
    if not all(_word_matches(word, _UNCLEAR_WORDS) for word in words):
        return None
    if not has_notes:
        return ('Henüz bu derse not eklenmedi. "Kaynaklar" sekmesinden bir PDF '
                'veya fotoğraf ekleyince istediğin konuyu anlatmaya başlayabilirim.')
    return ('Tabii! 🙂 Hangi konudan başlayalım? İstediğin konuyu yaz — örneğin '
            '"periapikal teknikleri anlat" gibi — notlarından seçip anlatırım.')


def _kind(message: str) -> str | None:
    """Mesajın küçük sohbet türü; küçük sohbet değilse None."""
    words = _WORD_RE.findall(message)
    for kind, tokens in _WORDS_BY_KIND.items():
        if any(_word_matches(word, tokens) for word in words):
            return kind
    collapsed_text = re.sub(r'\s+', ' ', ' '.join(_collapse(w) for w in message.split()))
    for kind, phrases in _PHRASES_BY_KIND.items():
        if any(phrase in message or phrase in collapsed_text for phrase in phrases):
            return kind
    return None


def is_smalltalk(message: str) -> bool:
    """Mesaj kesin olarak kısa sohbet mi?

    Kurallar: kısa (≤6 kelime, ≤60 karakter), rakam ve soru işareti yok, çalışma
    kökü yok, tanıdık bir küçük sohbet kalıbı bire bir mevcut ve kalan HER kelime
    ya küçük sohbet kalıbı ya da dolgu ('selam bir şey soracağım...' gibi
    karışık mesajlar bu yüzden normal boru hattına düşer).
    """
    text = _normalize(message)
    if not text or len(text) > _MAX_CHARS:
        return False
    if '?' in text or any(ch.isdigit() for ch in text):
        return False
    words = _WORD_RE.findall(text)
    if not words or len(words) > _MAX_WORDS:
        return False
    if any(_is_study_word(word) for word in words):
        return False
    if _kind(text) is None:
        return False
    return all(_is_allowed_word(word) for word in words)


def smalltalk_reply(message: str, *, has_notes: bool) -> str | None:
    """Küçük sohbet mesajına anında, sıcak ve kısa bir yanıt üret.

    Küçük sohbet değilse None döner; çağıran yer normal boru hattını çalıştırır.
    Yanıtlar kaynak iddiası içermez: selamlaşır ve çalışma olanaklarını
    hatırlatır. Not yoksa kullanıcıya önce kaynak eklemesini hatırlatır.
    """
    text = _normalize(message)
    if not is_smalltalk(text):
        # Konusuz kısa istekler ('Evet anlat') selamlama değildir ama yine de
        # tam boru hattına konu tahmini için gönderilmez: hangi konu istendiği
        # sorulur.
        return _unclear_instruction_reply(text, has_notes=has_notes)
    if not has_notes:
        return ('Merhaba! 🙂 Bu derse henüz not eklenmemiş. "Kaynaklar" sekmesinden '
                'bir PDF veya fotoğraf ekleyince notlarından çalışmaya başlayabilirim.')
    kind = _kind(text)
    if kind == 'identity':
        return ('Ben Dental AI Akademik asistanıyım. 🦷 Bu derse yüklediğin notlardan '
                'konu anlatır, özet çıkarır ve sınavına yönelik soru hazırlarım. '
                'Ne yapmak istersin?')
    if kind == 'how_are_you':
        return ('İyiyim, teşekkürler! 😊 Sen nasıl çalışmak istersin — konu anlatımı, '
                'özet mi yoksa soru mu?')
    if kind == 'farewell':
        return 'Görüşürüz! 👋 Notlarına geri döndüğünde kaldığın yerden devam edebilirsin.'
    if kind == 'thanks':
        return ('Rica ederim! 😊 Devam etmek istersen notlarından yeni bir konu '
                'anlatımı, özet ya da soru seti hazırlayabilirim.')
    return ('Merhaba! 🙂 Notlarından çalışmaya hazırım — bir konuyu anlatmamı, özet '
            'çıkarmamı veya soru hazırlamamı istersen yazman yeterli.')
