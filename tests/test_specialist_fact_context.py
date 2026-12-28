"""SpecialistAgentAdapter must not flatten voice semantics into patient facts."""
import unittest

from app.clinical_evidence_bundle import (
    ClinicalDataState,
    ClinicalFact,
    ClinicalUncertaintyLevel,
    ClinicalVerificationStatus,
    FactSource,
    FactVerification,
    Speaker,
    SpeakerAttribution,
)
from app.specialists.clinical_evidence import _fact_lines


class SpecialistFactContextTests(unittest.TestCase):
    def test_historical_family_fact_is_explicitly_not_patient_current_fact(self):
        fact = ClinicalFact(
            id="family-history", field="family_history", value="Ailede diyabet öyküsü",
            speaker=Speaker.FAMILY, source=FactSource.TRANSCRIPT,
            quote="Annemde diyabet vardı", verification=FactVerification.MODEL_GENERATED,
            verification_status=ClinicalVerificationStatus.QUOTE_ANCHORED,
            speaker_attribution=SpeakerAttribution.MODEL_INFERRED,
            data_state=ClinicalDataState.HISTORICAL, fdi_tooth="36",
            timestamp="00:12.4", source_reference="voice_exam:entry-42",
            uncertainty_level=ClinicalUncertaintyLevel.HIGH,
            uncertainty_note="Hekim teyidi gerekli",
            provenance_note="Aile öyküsü beyanı",
        )
        rendered = "\n".join(_fact_lines([fact]))
        for expected in (
            # 00'ın kanıt-bağlamı etiketleri (clinical_evidence._fact_lines):
            "konuşmacı=family", "GEÇMİŞ", "AİLE KONUŞMACISI",
            "FDI=36", "timestamp=00:12.4", "source_reference=voice_exam:entry-42", "uncertainty_level=HIGH",
            "belirsizlik_notu=Hekim teyidi gerekli", "provenance=Aile öyküsü beyanı",
            "ONAYSIZ / MODEL-ÇIKIMLI",
        ):
            self.assertIn(expected, rendered)


if __name__ == "__main__":
    unittest.main()
