# Changelog

## 1.0.0-beta — 2026-08-13

### Live-Analyse
- Laufende Instanz: `C:\Users\cschm\NOVA\nova.py --serve --port 18791`
- Aktive DB: `C:\Users\cschm\NOVA\data\nova_memory.sqlite` (~211 MB, 97 Tabellen)
- `AI_SYSTEM` bleibt ältere Linie (3,80 MB, eigene 166-MB-DB) — nicht gemerged
- Persönliche DBs und `nova_token.txt` nicht übernommen

### Neu gegenüber der Blaupause
- `AURA/aura_web.py` — Status-UI auf Port 18794
- `TOOLS/health_check.py`, `TOOLS/auto_updater.py`
- `AURA/a2a_economy.py` — lokales Ledger (kein echtes Geld)
- `LICENSE` (MIT), `.gitignore`, `pyproject.toml`, `setup.py`, `.env.example`
- Leere Schema-DB statt Live-Memory
- Nova-Start dieser Kopie auf Port **18793** (Live bleibt 18791)
- NLOS `PROJECT_ROOT` relativ statt fest `D:\NaturalLanguageOS`

### Installationen
- `I:\AURA_ECO_MAIN`
- `G:\AURA_ECO_BACKUP`

### GitHub
- Öffentliches Repo `GabelGold/AURA-COSMIC-ECOSYSTEM`
- Tag `v1.0.0-beta`
