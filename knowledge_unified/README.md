# Tek Bilgi Deposu (knowledge_unified)

Sahip emri (2027-01-01): tüm işlenmiş bilgi TEK yerde, cümle cümle, birebir tekrarsız.

- `units.jsonl.gz` — tek dosya; tüm bilgi birimleri (cümle bazlı, provenanslı)
- `stats.json` — dürüst muhasebe (okunan/kept/tekrar/gürültü)
- `manifest.json` — kaynak kaynak hesap + notlar

Kaynaklar: ders notları units_full (17.424 → cümlelere bölündü) + LLM-tohumlu 1.814 +
klavuz kartları (dental_rag/knowledge_base) + PubMed/derin genişletme (76.175; treatment_reference
paket kopyası hariç) + LiteraDent tedavi referansları 72 (bibliyografik) + public_health 47 ve
denetim 37 (karantina bayraklı; candidate_only/clinical_use=false → yükleyici retrieval'a ALMAZ).

Yükleyici: `app/specialists/knowledge_pack.py` bu depoyu TEK kaynak olarak okur
(`SPECIALIST_UNIFIED_ROOT` ile yol ezilebilir). specialty=literature havuzu tüm uzmanlıklara
çapraz-sözcüksiz erişilebilir (sadece sözcüksel skor).

Sınav disiplini: DUS/TYT soruları, cevap anahtarları ve deneme kayıtları bu depoya HİÇ girmez.
