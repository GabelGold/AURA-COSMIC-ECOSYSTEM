# AURA COSMIC ECOSYSTEM

**Version:** 1.0.0-beta  
**Owner:** Christian Schmitt  
**Nova:** 9.0.0-modular + Monolith `8.0-ULTIMATE-REBUILD`

KI-Ökosystem aus NOVA, NLOS, DESTINY, AURA, ZOE und TRIO.  
Destiny bleibt ein **eigenes** System und wird nicht in Nova gemerged.

## Voraussetzungen

- Python 3.11+
- Optional: Streamlit (Destiny-GUI), Ollama/Mistral (voller NLOS-Boot)

## Schnellstart

```bat
python TOOLS\live_check.py
python TOOLS\health_check.py
NOVA\start_nova.bat
```

Diese Kopie startet Nova auf **http://127.0.0.1:18793/**  
Die Live-Instanz auf dem Entwicklungsrechner bleibt auf **18791**.

AURA-Status-UI:

```bat
python AURA\aura_web.py
```

http://127.0.0.1:18794/

## Was nicht enthalten ist

- Persönliche `nova_memory.sqlite` (Live ~211 MB)
- API-Keys / `nova_token.txt`
- Owner-Kernel unter `E:\kernel_project`

Die mitgelieferte DB ist **nur Schema**.

## Komponenten

| Ordner | Rolle |
|---|---|
| NOVA | Modularer Assistent |
| DESTINY | Eigenes Offline-OS 1.4.0 |
| NLOS | Userspace Natural-Language-OS |
| AURA | Orchestrierung + Web-Status |
| ZOE | Host-Identität |
| TRIO | Claude / Grok / DeepSeek (Env-Keys) |

## Lizenz

MIT — siehe `LICENSE`.
