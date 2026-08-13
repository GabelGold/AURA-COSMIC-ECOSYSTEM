# NOVA ULTIMATE – Spec aus den gefundenen Quellen

**Gewählte Linie:** `C:\Users\cschm\NOVA`  
**Package:** `nova_pkg.__version__ = 9.0.0-modular`  
**Monolith-Marker:** `NOVA_VERSION = "8.0-ULTIMATE-REBUILD"`  
**Monolith:** `nova_pkg/monolith.py` · 4 247 168 Bytes · 2026-08-04 12:33  
**Einstieg:** `nova.py` (dünn, 3768 Bytes, 2026-08-02)

## Prinzipien (aus dem Dateikopf)

- Portable Personal Memory, KI austauschbar
- Single-file-Herkunft, stdlib-first; die modulare Form ist ein Strangler Fig
- Kein Bare-Metal-Kernel in Nova (Owner-Kernel: `E:\kernel_project`)

## Grobe Monolith-Karte

| Bereich | ca. Zeile (Kommentar) |
|---|---|
| Color / Terminal | 70 |
| Environment | 150 |
| Memory (SQLite, 20+ Tabellen) | 290 |
| Backends | 1450 |
| Council | 1900 |
| System Bridge | 2200 |
| Personality / Context Card | 2900–3200 |
| Watchman | 3450 |
| Anti-Hallucination + Agent | 4100 |
| Features | 4400 |
| Capability Engine | 5500 |
| KIOS | 7800 |
| Shell | 8600 |
| MCP / HTTP | 8900–9400 |
| Entry | 11800 |

## Versionslinie (gemessen)

| Datum | Pfad | Größe |
|---|---|---|
| 2026-05-14…15 | `AI_SYSTEM\Nova Sammlung\NOVA_1.0` … `NOVA_7.0` | 0,66–0,96 MB |
| 2026-06-08 | `AI_SYSTEM\nova.py` | 3,80 MB |
| 2026-07-29 | `F:\NOVA_ADMIN_STICK\payload\NOVA\nova.py` | 4,19 MB |
| 2026-08-04 | `C:\Users\cschm\NOVA\nova_pkg\monolith.py` | 4,25 MB |

## Start

```text
python nova.py --serve
# http://127.0.0.1:18791/
```

## Bewusst nicht in der Blaupause

- Live-`nova_memory.sqlite` (166 MB)
- `nova_token.txt`
- `tools\`-Junction (u. a. 290 MB i686-elf-tools.zip)
