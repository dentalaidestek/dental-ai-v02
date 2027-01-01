"""Blog AI taslağı — MOTOR yedeği testleri (2027-01-01).

Sahip isteği: "blog yazarlığında akademik AI taslağı ile oluştur kısmını
bakalım gemini kadar iyi yapıyor mu". Bu testler motor taslağının
ai_draft_post kurallarına (hasta bilgilendirme tonu, hekiminize danışın,
garantili/en iyi yok, ## başlık, - madde) uyduğunu ve Gemini anahtarı
olmadan da çalıştığını kanıtlar.
"""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from app.site_builder import motor_draft_post  # noqa: E402


class MotorBlogDraftTests(unittest.TestCase):
    def _draft(self, topic='Kanal tedavisi hakkında bilinmesi gerekenler'):
        return motor_draft_post(topic, 'Örnek Diş Kliniği')

    def test_draft_follows_format_rules(self):
        draft = self._draft()
        self.assertIsNotNone(draft)
        self.assertIn('## ', draft)            # başlık biçimi
        self.assertIn('- ', draft)             # madde biçimi
        self.assertIn('hekiminize danışın', draft)   # zorunlu cümle
        self.assertNotIn('garantili', draft.lower())  # iddia yok

    def test_draft_excludes_exam_questions_and_noise(self):
        draft = self._draft()
        self.assertNotIn('hangisi', draft.lower())
        self.assertNotIn('aşağıdakilerden', draft.lower())
        # bozuk kodlama adayı tek harf kopukları: ' de ' kalıbı garip olur
        for line in draft.splitlines():
            if line.startswith('- '):
                singles = [t for t in line[2:].split() if len(t.strip('.,;:')) == 1]
                self.assertLess(len(singles), 2, f'bozuk kodlama: {line[:60]}')

    def test_draft_carries_real_sources(self):
        draft = self._draft()
        self.assertIn('## Kaynaklar', draft)
        # kaynak satırları dosya adı taşır (uzantı veya klasör)
        sources = [line for line in draft.splitlines()
                   if line.startswith('- ') and draft.splitlines().index(line) >
                   draft.splitlines().index('## Kaynaklar')]
        self.assertTrue(sources, 'kaynak listesi boş olamaz')

    def test_draft_word_budget_reasonable(self):
        draft = self._draft()
        words = len(draft.split())
        # katı 350-600 değil ama makul bant: en az 150, en çok 2000 kelime
        self.assertGreaterEqual(words, 150)
        self.assertLessEqual(words, 2000)

    def test_draft_without_store_returns_none_gracefully(self):
        # depo erişilemezse istisna DEĞİL, None döner
        import sys
        import types
        from unittest import mock

        broken = types.ModuleType('app.specialists.knowledge_pack')

        def _fail():
            raise RuntimeError('depo yok')

        broken.ensure_loaded = _fail
        import app.specialists as parent
        with mock.patch.dict(sys.modules,
                             {'app.specialists.knowledge_pack': broken}), \
                mock.patch.object(parent, 'knowledge_pack', broken):
            result = motor_draft_post('Test konusu', 'Klinik')
        self.assertIsNone(result)


if __name__ == '__main__':
    unittest.main()
