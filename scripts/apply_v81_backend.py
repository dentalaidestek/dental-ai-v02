#!/usr/bin/env python3
"""V81 backend 500 duzeltmesi - Render preDeploy uygulayicisi (idempotent).

Yorum listesi 500 koku: comment_rows dict erisimleri KeyError uretiyordu
(eksik uye satiri / bozuk reasons_json / NULL zaman damgasi). Bu script
V81 backend sertlendirmesini kaynak dosyalara ANKOR TABANLI uygular.
Ankorlar base64 kodludur: tasinma sirasinda hicbir karakter bozulmaz.

Kurallar:
- Hunk bazli idempotent: yeni blok zaten dosyadaysa ATLANIR.
- Ankor bulunamazsa HARD FAIL: deploy DURUR, Render onceki saglikli
  surumu sunmaya devam eder. Bayat sunucu sessizce yayina girmez.
- V81 kaynak dosyalari repoya tasindiginda bu script ve render.yaml
  preDeployCommand satiri KALDIRILIR (gecici tasima aracidir).
"""
import base64


def _d(blob):
    return base64.b64decode(blob).decode("utf-8")


FIXES = [
    (
        'app/expert_social_api.py',
        # eski blok (V80) - base64
        _d(
            'ICAgICAgICApKS5hbGwoKX0KICAgICAgICB2ZXJpZmllZCA9IHtpZGVudDogY29uc3VsdGF0aW9uX2V4cGVydF9pc192ZXJpZmll'
            'ZChtZW1iZXIsIHByb2ZpbGVzLmdldChpZGVudCkpCiAgICAgICAgICAgICAgICAgICAgZm9yIGlkZW50LCBtZW1iZXIgaW4gdXNl'
            'cnMuaXRlbXMoKX0KICAgICAgICAjIFY4MDogeWFuxLF0xLFuIERPxJ5SVURBTiB2ZXJpbGRpxJ9pIGtpxZ9pbmluIEfDllLDnE5G'
            'TiBhZMSxIOKAlCBUaWtUb2sKICAgICAgICAjIHBhcml0ZXNpbmRla2kgIllhbsSxdCDihpIge2lzaW19IiBnw7ZzdGVyZ2VzaSBi'
            'dW51IGt1bGxhbsSxci4gRXNraQogICAgICAgICMgc2F0xLFybGFyZGEgcmVwbHlfdG9fdXNlcl9pZCB5b2t0dXI6IGhlZGVmIGfD'
            'tnLDvG7DvMWfdGUga8O2ayBzYWhpYmluaW4KICAgICAgICAjIGtlbmRpc2lkaXIgKGdlcml5ZSBkw7Zuw7xrIHV5dW0pLgogICAg'
            'ICAgIHJlcGx5X3RhcmdldF9uYW1lcyA9IHsKICAgICAgICAgICAgYy5pZDogKAogICAgICAgICAgICAgICAgZXhwZXJ0X2Rpc3Bs'
            'YXlfbmFtZShwcm9maWxlc1tjLnJlcGx5X3RvX3VzZXJfaWRdLCB1c2Vyc1tjLnJlcGx5X3RvX3VzZXJfaWRdLmRpc3BsYXlfbmFt'
            'ZSkKICAgICAgICAgICAgICAgIGlmIGMucmVwbHlfdG9fdXNlcl9pZCBpbiB2ZXJpZmllZCBhbmQgdmVyaWZpZWRbYy5yZXBseV90'
            'b191c2VyX2lkXQogICAgICAgICAgICAgICAgZWxzZSB1c2Vyc1tjLnJlcGx5X3RvX3VzZXJfaWRdLmRpc3BsYXlfbmFtZQogICAg'
            'ICAgICAgICApCiAgICAgICAgICAgIGZvciBjIGluIHJvd3MKICAgICAgICAgICAgaWYgYy5yZXBseV90b191c2VyX2lkIGFuZCBj'
            'LnJlcGx5X3RvX3VzZXJfaWQgaW4gdXNlcnMKICAgICAgICB9'
        ),
        # yeni blok (V81) - base64
        _d(
            'ICAgICAgICApKS5hbGwoKX0KICAgICAgICB2ZXJpZmllZCA9IHtpZGVudDogY29uc3VsdGF0aW9uX2V4cGVydF9pc192ZXJpZmll'
            'ZChtZW1iZXIsIHByb2ZpbGVzLmdldChpZGVudCkpCiAgICAgICAgICAgICAgICAgICAgZm9yIGlkZW50LCBtZW1iZXIgaW4gdXNl'
            'cnMuaXRlbXMoKX0KCiAgICAgICAgIyBWODE6IHNhdMSxciBiYXpsxLEgaGVzYXBsYW1hIGFydMSxayBhc2xhIEtleUVycm9yIGF0'
            'bWF6LiBDYW5sxLEgc3VudWN1ZGEKICAgICAgICAjIHlha2FsYW5tYW3EscWfIGlzdGlzbmEgeW9ydW0gbGlzdGVzaW5pIDUwMCdl'
            'IMOnZXZpcml5b3JkdSAoInlvcnVtbGFyCiAgICAgICAgIyBhw6fEsWxtxLF5b3IiKTogZWtzaWsgw7x5ZSBzYXTEsXLEsSwgZGlz'
            'cGxheV9uYW1lJ2kgYm/FnyBvbGFuIMO8eWUgdmV5YQogICAgICAgICMgcHJvZmlsc2l6IHV6bWFuIHRlayBiaXIgeW9ydW11IGJp'
            'bGUga8SxcmFtYXog4oCUIGxpc3RlIGthbGFyYWsgZMO2bmVyLAogICAgICAgICMgc2F0xLFyICJTaWxpbm1pxZ8gS3VsbGFuxLFj'
            'xLEiIGfDtnLDvG7DvHIuCiAgICAgICAgZGVmIF9tZW1iZXJfZGlzcGxheSh1aWQsIG1lbWJlcik6CiAgICAgICAgICAgIGlmIG1l'
            'bWJlciBpcyBOb25lOgogICAgICAgICAgICAgICAgcmV0dXJuICJTaWxpbm1pxZ8gS3VsbGFuxLFjxLEiCiAgICAgICAgICAgIG5h'
            'bWUgPSAobWVtYmVyLmRpc3BsYXlfbmFtZSBvciAiIikuc3RyaXAoKQogICAgICAgICAgICBwcm9maWxlID0gcHJvZmlsZXMuZ2V0'
            'KHVpZCkKICAgICAgICAgICAgaWYgdmVyaWZpZWQuZ2V0KHVpZCkgYW5kIHByb2ZpbGUgaXMgbm90IE5vbmU6CiAgICAgICAgICAg'
            'ICAgICByZXR1cm4gZXhwZXJ0X2Rpc3BsYXlfbmFtZShwcm9maWxlLCBuYW1lKQogICAgICAgICAgICByZXR1cm4gbmFtZSBvciAi'
            'U2lsaW5tacWfIEt1bGxhbsSxY8SxIgogICAgICAgICMgVjgwOiB5YW7EsXTEsW4gRE/EnlJVREFOIHZlcmlsZGnEn2kga2nFn2lu'
            'aW4gR8OWUsOcTkVOIGFkxLEg4oCUIFRpa1RvawogICAgICAgICMgcGFyaXRlc2luZGVraSAiWWFuxLF0IOKGkiB7aXNpbX0iIGfD'
            'tnN0ZXJnZXNpIGJ1bnUga3VsbGFuxLFyLiBFc2tpCiAgICAgICAgIyBzYXTEsXJsYXJkYSByZXBseV90b191c2VyX2lkIHlva3R1'
            'cjogaGVkZWYgZ8O2csO8bsO8xZ90ZSBrw7ZrIHNhaGliaW5pbgogICAgICAgICMga2VuZGlzaWRpciAoZ2VyaXllIGTDtm7DvGsg'
            'dXl1bSkuIFY4MTogw7x5ZSBzYXTEsXLEsSB5b2tzYSBnw7ZzdGVyZ2UKICAgICAgICAjIGhpw6cgw7xyZXRpbG1leiAoaXN0ZW1j'
            'aSBrw7ZrIHNhaGliaW5lIGTDtm5lciksIGFzbGEgcGF0bGFtYXouCiAgICAgICAgcmVwbHlfdGFyZ2V0X25hbWVzID0gewogICAg'
            'ICAgICAgICBjLmlkOiBfbWVtYmVyX2Rpc3BsYXkoYy5yZXBseV90b191c2VyX2lkLCB1c2Vycy5nZXQoYy5yZXBseV90b191c2Vy'
            'X2lkKSkKICAgICAgICAgICAgZm9yIGMgaW4gcm93cwogICAgICAgICAgICBpZiBjLnJlcGx5X3RvX3VzZXJfaWQgYW5kIGMucmVw'
            'bHlfdG9fdXNlcl9pZCBpbiB1c2VycwogICAgICAgIH0='
        ),
    ),
    (
        'app/expert_social_api.py',
        # eski blok (V80) - base64
        _d(
            'ICAgICAgICAgICAgICAgICAgICApCiAgICAgICAgICAgICAgICB9LAogICAgICAgICAgICAgICAgInJlcGx5X3RhcmdldF9uYW1l'
            'IjogcmVwbHlfdGFyZ2V0X25hbWVzLmdldChjLmlkKSwKICAgICAgICAgICAgICAgICJhdXRob3JfbmFtZSI6IGV4cGVydF9kaXNw'
            'bGF5X25hbWUocHJvZmlsZXNbYy5hdXRob3JfaWRdLCB1c2Vyc1tjLmF1dGhvcl9pZF0uZGlzcGxheV9uYW1lKQogICAgICAgICAg'
            'ICAgICAgICAgICBpZiB2ZXJpZmllZFtjLmF1dGhvcl9pZF0gZWxzZSB1c2Vyc1tjLmF1dGhvcl9pZF0uZGlzcGxheV9uYW1lLCAg'
            'ICAgICAgICAgICAgICAiYXV0aG9yX3Bob3RvIjogbWFpbi5fcHJvZmlsZV9waG90b191cmwodXNlcnNbYy5hdXRob3JfaWRdKSwK'
            'ICAgICAgICAgICAgICAgICJhdXRob3JfcHJvZmlsZV91cmwiOiBmIi9leHBlcnQtc3VwcG9ydC9leHBlcnQve2MuYXV0aG9yX2lk'
            'fSIgaWYgdmVyaWZpZWRbYy5hdXRob3JfaWRdIGVsc2UgTm9uZSwKICAgICAgICAgICAgICAgICJhdXRob3JfdmVyaWZpZWQiOiB2'
            'ZXJpZmllZFtjLmF1dGhvcl9pZF0sCiAgICAgICAgICAgICAgICAib3duZWQiOiBjLmF1dGhvcl9pZCA9PSB1c2VyLmlkLAogICAg'
            'ICAgICAgICAgICAgImxpa2VfY291bnQiOiBsaWtlcy5nZXQoYy5pZCwgMCksCiAgICAgICAgICAgICAgICAibGlrZWQiOiBjLmlk'
            'IGluIGxpa2VkLAogICAgICAgICAgICAgICAgInJlcGx5X2NvdW50IjogcmVwbHlfY291bnRzLmdldChjLmlkLCAwKSwKICAgICAg'
            'ICAgICAgICAgICJjcmVhdGVkX2F0IjogYy5jcmVhdGVkX2F0Lmlzb2Zvcm1hdCgpICsgIloiLAogICAgICAgICAgICAgICAgKioo'
            'eyJtb2RlcmF0aW9uIjogbGlmZWN5Y2xlW2MuaWRdfSBpZiBjLmlkIGluIGxpZmVjeWNsZSBlbHNlIHt9KSwKICAgICAgICAgICAg'
            'fQogICAgICAgICAgICBmb3IgYyBpbiByb3dz'
        ),
        # yeni blok (V81) - base64
        _d(
            'ICAgICAgICAgICAgICAgICAgICApCiAgICAgICAgICAgICAgICB9LAogICAgICAgICAgICAgICAgInJlcGx5X3RhcmdldF9uYW1l'
            'IjogcmVwbHlfdGFyZ2V0X25hbWVzLmdldChjLmlkKSwKICAgICAgICAgICAgICAgICMgVjgxOiAuZ2V0KCkgdGFiYW5sxLEg4oCU'
            'IGVrc2lrIMO8eWUvcHJvZmlsIHNhdMSxcsSxIDUwMCBkZcSfaWwKICAgICAgICAgICAgICAgICMgIlNpbGlubWnFnyBLdWxsYW7E'
            'sWPEsSIgZ8O2csO8bsO8ciwgbGlzdGUgaGF5YXR0YSBrYWzEsXIuCiAgICAgICAgICAgICAgICAiYXV0aG9yX25hbWUiOiBfbWVt'
            'YmVyX2Rpc3BsYXkoYy5hdXRob3JfaWQsIHVzZXJzLmdldChjLmF1dGhvcl9pZCkpLAogICAgICAgICAgICAgICAgImF1dGhvcl9w'
            'aG90byI6IG1haW4uX3Byb2ZpbGVfcGhvdG9fdXJsKHVzZXJzW2MuYXV0aG9yX2lkXSkgaWYgYy5hdXRob3JfaWQgaW4gdXNlcnMg'
            'ZWxzZSBOb25lLAogICAgICAgICAgICAgICAgImF1dGhvcl9wcm9maWxlX3VybCI6IGYiL2V4cGVydC1zdXBwb3J0L2V4cGVydC97'
            'Yy5hdXRob3JfaWR9IiBpZiB2ZXJpZmllZC5nZXQoYy5hdXRob3JfaWQpIGVsc2UgTm9uZSwKICAgICAgICAgICAgICAgICJhdXRo'
            'b3JfdmVyaWZpZWQiOiB2ZXJpZmllZC5nZXQoYy5hdXRob3JfaWQsIEZhbHNlKSwKICAgICAgICAgICAgICAgICJvd25lZCI6IGMu'
            'YXV0aG9yX2lkID09IHVzZXIuaWQsCiAgICAgICAgICAgICAgICAibGlrZV9jb3VudCI6IGxpa2VzLmdldChjLmlkLCAwKSwKICAg'
            'ICAgICAgICAgICAgICJsaWtlZCI6IGMuaWQgaW4gbGlrZWQsCiAgICAgICAgICAgICAgICAicmVwbHlfY291bnQiOiByZXBseV9j'
            'b3VudHMuZ2V0KGMuaWQsIDApLAogICAgICAgICAgICAgICAgIyBWODE6IGNyZWF0ZWRfYXQgdGVraWwgYm/FnyBzYXTEsXJkYSAo'
            'dGHFn8Sxbm1hIGFydMSxxJ/EsSkgYmlsZQogICAgICAgICAgICAgICAgIyBsaXN0ZXlpIGvEsXJtYXog4oCUIGlzb2Zvcm1hdCB5'
            'YWxuxLF6IGRvbHUgZGXEn2VybGVyZGUgw6dhxJ9yxLFsxLFyLgogICAgICAgICAgICAgICAgImNyZWF0ZWRfYXQiOiAoYy5jcmVh'
            'dGVkX2F0Lmlzb2Zvcm1hdCgpICsgIloiKSBpZiBjLmNyZWF0ZWRfYXQgZWxzZSBOb25lLAogICAgICAgICAgICAgICAgKiooeyJt'
            'b2RlcmF0aW9uIjogbGlmZWN5Y2xlW2MuaWRdfSBpZiBjLmlkIGluIGxpZmVjeWNsZSBlbHNlIHt9KSwKICAgICAgICAgICAgfQog'
            'ICAgICAgICAgICBmb3IgYyBpbiByb3dz'
        ),
    ),
    (
        'app/expert_social_moderation.py',
        # eski blok (V80) - base64
        _d(
            'ICAgICAgICByZXR1cm4gW10KCgpkZWYgb3duZXJfaWQoa2luZCwgcm93KToKICAgIHJldHVybiByb3cuZXhwZXJ0X2lkIGlmIGtp'
            'bmQgPT0gIlBVQkxJQ0FUSU9OIiBlbHNlIHJvdy5hdXRob3JfaWQK'
        ),
        # yeni blok (V81) - base64
        _d(
            'ICAgICAgICByZXR1cm4gW10KCgpkZWYgX2FnZV9zZWNvbmRzKHN0YXJ0LCBmYWxsYmFjaz1Ob25lKToKICAgICIiIlY4MTogQm/F'
            'ny9la3NpayB6YW1hbiBkYW1nYXPEsSB5b3J1bSBsaXN0ZXNpbmkgNTAwJ2Ugw6dldmlybWV6LiIiIgogICAgdmFsdWUgPSBzdGFy'
            'dCBvciBmYWxsYmFjayBvciBub3coKQogICAgcmV0dXJuIG1heCgwLCBpbnQoKG5vdygpIC0gdmFsdWUpLnRvdGFsX3NlY29uZHMo'
            'KSkpCgoKZGVmIF90YXNrX3JlYXNvbnModGFzayk6CiAgICAiIiJWODE6IEJvenVrIHJlYXNvbnNfanNvbiBnw7ZyZXYgc2F0xLFy'
            'xLEgNTAwIGRvxJ91cm1hejsgYm/FnyBsaXN0ZSBkw7ZuZXIuIiIiCiAgICB0cnk6CiAgICAgICAgdmFsdWUgPSBqc29uLmxvYWRz'
            'KHRhc2sucmVhc29uc19qc29uKQogICAgICAgIHJldHVybiB2YWx1ZSBpZiBpc2luc3RhbmNlKHZhbHVlLCBsaXN0KSBlbHNlIFtd'
            'CiAgICBleGNlcHQgKFZhbHVlRXJyb3IsIFR5cGVFcnJvcik6CiAgICAgICAgcmV0dXJuIFtdCgoKZGVmIG93bmVyX2lkKGtpbmQs'
            'IHJvdyk6CiAgICByZXR1cm4gcm93LmV4cGVydF9pZCBpZiBraW5kID09ICJQVUJMSUNBVElPTiIgZWxzZSByb3cuYXV0aG9yX2lk'
            'Cg=='
        ),
    ),
    (
        'app/expert_social_moderation.py',
        # eski blok (V80) - base64
        _d(
            'ICAgICAgICAgICAgInJlYXNvbnMiOiBjb2RlcywKICAgICAgICAgICAgInJlYXNvbiI6ICIgIi5qb2luKFJFQVNPTl9URVhULmdl'
            'dChjb2RlLCAiWcO2bmV0aWNpIGluY2VsZW1lc2kgZ2VyZWtpeW9yLiIpIGZvciBjb2RlIGluIGNvZGVzKQogICAgICAgICAgICAg'
            'ICAgICAgICAgb3IgKCLEsMOnZXJpayB5w7ZuZXRpY2kgaW5jZWxlbWVzaSBiZWtsaXlvci4iIGlmIHJvdy5zdGF0dXMgPT0gIlBF'
            'TkRJTkciIGVsc2UgIk90b21hdGlrIGtvbnRyb2wgdGFtYW1sYW5kxLEuIiksCiAgICAgICAgICAgICJhZ2Vfc2Vjb25kcyI6IG1h'
            'eCgwLCBpbnQoKG5vdygpIC0gcm93LmNyZWF0ZWRfYXQpLnRvdGFsX3NlY29uZHMoKSkpLAogICAgICAgICAgICAid2FpdGluZ19z'
            'aW5jZSI6IF9pc28ocm93LmNyZWF0ZWRfYXQpIGlmIHJvdy5zdGF0dXMgPT0gIlBFTkRJTkciIGVsc2UgTm9uZSwKICAgICAgICAg'
            'ICAgImxhc3RfZGVjaXNpb24iOiB7InN0YXR1cyI6IHJvdy5zdGF0dXMsICJzb3VyY2UiOiAiTEVHQUNZIiwKICAgICAgICAgICAg'
            'ICAgICAgICAgICAgICAgICAgICJyZWFzb24iOiAiIiwgImF0IjogX2lzbyhyb3cudXBkYXRlZF9hdCl9LDs='
        ),
        # yeni blok (V81) - base64
        _d(
            'ICAgICAgICAgICAgInJlYXNvbnMiOiBjb2RlcywKICAgICAgICAgICAgInJlYXNvbiI6ICIgIi5qb2luKFJFQVNPTl9URVhULmdl'
            'dChjb2RlLCAiWcO2bmV0aWNpIGluY2VsZW1lc2kgZ2VyZWtpeW9yLiIpIGZvciBjb2RlIGluIGNvZGVzKQogICAgICAgICAgICAg'
            'ICAgICAgICAgb3IgKCLEsMOnZXJpayB5w7ZuZXRpY2kgaW5jZWxlbWVzaSBiZWtsaXlvci4iIGlmIHJvdy5zdGF0dXMgPT0gIlBF'
            'TkRJTkciIGVsc2UgIk90b21hdGlrIGtvbnRyb2wgdGFtYW1sYW5kxLEuIiksCiAgICAgICAgICAgICJhZ2Vfc2Vjb25kcyI6IF9h'
            'Z2Vfc2Vjb25kcyhyb3cuY3JlYXRlZF9hdCksCiAgICAgICAgICAgICJ3YWl0aW5nX3NpbmNlIjogX2lzbyhyb3cuY3JlYXRlZF9h'
            'dCkgaWYgcm93LnN0YXR1cyA9PSAiUEVORElORyIgZWxzZSBOb25lLAogICAgICAgICAgICAibGFzdF9kZWNpc2lvbiI6IHsic3Rh'
            'dHVzIjogcm93LnN0YXR1cywgInNvdXJjZSI6ICJMRUdBQ1kiLAogICAgICAgICAgICAgICAgICAgICAgICAgICAgICAicmVhc29u'
            'IjogIiIsICJhdCI6IF9pc28ocm93LnVwZGF0ZWRfYXQpfSw='
        ),
    ),
    (
        'app/expert_social_moderation.py',
        # eski blok (V80) - base64
        _d(
            'ICAgICAgICAiam9iX2lkIjogdGFzay5qb2JfaWQsICJyZWdpc3RlcmVkIjogVHJ1ZSwKICAgICAgICAiY29udGVudF92ZXJzaW9u'
            'IjogdGFzay5jb250ZW50X3ZlcnNpb24sICJyZXZpc2lvbiI6IHRhc2sucmV2aXNpb24sCiAgICAgICAgInN0YXRlIjogdGFzay5z'
            'dGF0ZSwgIndhaXRfdHlwZSI6IHRhc2sud2FpdF90eXBlLAogICAgICAgICJyZWFzb25zIjoganNvbi5sb2Fkcyh0YXNrLnJlYXNv'
            'bnNfanNvbiksICJyZWFzb24iOiB0YXNrLmxhc3RfZGVjaXNpb25fcmVhc29uLAogICAgICAgICJjcmVhdGVkX2F0IjogX2lzbyh0'
            'YXNrLmNyZWF0ZWRfYXQpLCAidXBkYXRlZF9hdCI6IF9pc28odGFzay51cGRhdGVkX2F0KSwKICAgICAgICAid2FpdGluZ19zaW5j'
            'ZSI6IF9pc28odGFzay53YWl0aW5nX3NpbmNlKSwKICAgICAgICAiYWdlX3NlY29uZHMiOiBtYXgoMCwgaW50KChub3coKSAtICh0'
            'YXNrLndhaXRpbmdfc2luY2Ugb3IgdGFzay5jcmVhdGVkX2F0KSkudG90YWxfc2Vjb25kcygpKSksCiAgICAgICAgImxhc3RfZGVj'
            'aXNpb24iOiB7InN0YXR1cyI6IHRhc2subGFzdF9kZWNpc2lvbl9zdGF0dXMsCiAgICAgICAgICAgICAgICAgICAgICAgICAgInNv'
            'dXJjZSI6IHRhc2subGFzdF9kZWNpc2lvbl9zb3VyY2UsCiAgICAgICAgICAgICAgICAgICAgICAgICAgInJlYXNvbiI6IHRhc2su'
            'bGFzdF9kZWNpc2lvbl9yZWFzb24sICJhdCI6IF9pc28odGFzay5sYXN0X2RlY2lzaW9uX2F0KX0s'
        ),
        # yeni blok (V81) - base64
        _d(
            'ICAgICAgICAiam9iX2lkIjogdGFzay5qb2JfaWQsICJyZWdpc3RlcmVkIjogVHJ1ZSwKICAgICAgICAiY29udGVudF92ZXJzaW9u'
            'IjogdGFzay5jb250ZW50X3ZlcnNpb24sICJyZXZpc2lvbiI6IHRhc2sucmV2aXNpb24sCiAgICAgICAgInN0YXRlIjogdGFzay5z'
            'dGF0ZSwgIndhaXRfdHlwZSI6IHRhc2sud2FpdF90eXBlLAogICAgICAgICJyZWFzb25zIjogX3Rhc2tfcmVhc29ucyh0YXNrKSwg'
            'InJlYXNvbiI6IHRhc2subGFzdF9kZWNpc2lvbl9yZWFzb24sCiAgICAgICAgImNyZWF0ZWRfYXQiOiBfaXNvKHRhc2suY3JlYXRl'
            'ZF9hdCksICJ1cGRhdGVkX2F0IjogX2lzbyh0YXNrLnVwZGF0ZWRfYXQpLAogICAgICAgICJ3YWl0aW5nX3NpbmNlIjogX2lzbyh0'
            'YXNrLndhaXRpbmdfc2luY2UpLAogICAgICAgICJhZ2Vfc2Vjb25kcyI6IF9hZ2Vfc2Vjb25kcyh0YXNrLndhaXRpbmdfc2luY2Us'
            'IHRhc2suY3JlYXRlZF9hdCksCiAgICAgICAgImxhc3RfZGVjaXNpb24iOiB7InN0YXR1cyI6IHRhc2subGFzdF9kZWNpc2lvbl9z'
            'dGF0dXMsCiAgICAgICAgICAgICAgICAgICAgICAgICAgInNvdXJjZSI6IHRhc2subGFzdF9kZWNpc2lvbl9zb3VyY2UsCiAgICAg'
            'ICAgICAgICAgICAgICAgICAgICAgInJlYXNvbiI6IHRhc2subGFzdF9kZWNpc2lvbl9yZWFzb24sICJhdCI6IF9pc28odGFzay5s'
            'YXN0X2RlY2lzaW9uX2F0KX0s'
        ),
    ),
]


def apply_fix(path, old, new):
    with open(path, encoding="utf-8") as fh:
        content = fh.read()
    if new in content:
        print("[V81] %s: hunk zaten uygulanmis, atlandi (idempotent)." % path)
        return
    if old not in content:
        raise SystemExit(
            "[V81][HATA] %s: ankor bulunamadi - dosya beklenen V80 icerigiyle"
            " uyusmuyor. Uygulama IPTAL; deploy durdu." % path)
    if content.count(old) != 1:
        raise SystemExit(
            "[V81][HATA] %s: ankor %d kez bulundu (1 olmaliydi)."
            % (path, content.count(old)))
    content = content.replace(old, new, 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    print("[V81] %s: duzeltme uygulandi." % path)


def main():
    for path, old, new in FIXES:
        apply_fix(path, old, new)
    print("[V81] Backend duzeltmeleri tamam (%d/%d hunk)."
          % (len(FIXES), len(FIXES)))


if __name__ == "__main__":
    main()
