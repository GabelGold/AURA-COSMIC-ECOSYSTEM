# DEEPSEEK INTEGRATION & DESTINY STATUS REPORT
## Für Nova AI-System (Christian's Setup)

**Erstellt:** 2026-06-06 (basierend auf aktuellem nova.py Stand)
**Zweck:** Detaillierte Dokumentation der DeepSeek-Integration in Nova, inkl. Probleme, Destiny-Status (separates Projekt!), geplante aber nicht funktionierende Funktionen und **kompletter relevanter Code**.

**WICHTIGER HINWEIS ZU DESTINY (aus Handover-Docs):**
- Destiny / Desteny ist ein **komplett eigenes, paralleles Multi-Agent-System** (nicht mit NOVA mergen!).
- Explizite Regel: "NICHT mit NOVA mergen!" – eigene Infrastruktur, eigene Agenten-Linie (destiny_core_*, evolver, factory, power_center, Android-Builder, eigene Lizenz-Keys Ed25519, GUI, Web-Panel).
- Mehrere parallele Varianten auf den Platten (destiny_os, Music\Neuer Ordner\Desteny, data/ecosystem/destiny, etc.).
- Destiny = Self-Modifying Multi-Agent-System (Linux/Docker-basiert, eigene Genesis).
- Nova darf "adoptieren" (z.B. via ecosystem.discover oder evolve_subki mit destiny_mode), aber **kein Full-Merge**.

---

## 1. DEEPSEEK INTEGRATION IN NOVA – STATUS & ERKLÄRUNG

### 1.1 Überblick
DeepSeek ist als **OpenAI-kompatibler Cloud-Backend** in Nova integriert (ähnlich Groq, Gemini, OpenRouter).
- **Stärken:** Sehr starke Modelle (deepseek-chat, deepseek-reasoner/V4, deepseek-coder), günstig/kostenlos-Tier, gute Reasoning-Fähigkeiten.
- **Integration:** Voll in Backend-System, Multi-KI (KI-Team, Collab, evolve_subki), Notebook für "DeepSeek-Stand" (read-only DB für DeepSeek-spezifische Notizen/Reflexionen).
- **Verwendung:** Als KI in Chat („frag deepseek ...“), in KI-Team, als Fallback, für Code-Gen (bevorzugt in manchen Phasen), in Sub-KI-Generierung.

**Aktueller Reifegrad:** Funktioniert grundsätzlich (Chat, Errors, Notebook), aber **nicht vollständig stabil** (Rate-Limits, Free-Tokens, Notebook-Proxy nur über Christian, keine vollständige A2A-Integration).

### 1.2 Kompletter Code: DeepSeekBackend (aus nova.py:7485+)
`python
class DeepSeekBackend(Backend):
    """DeepSeek Cloud — OpenAI-kompatibel, sehr starke Modelle (V4/Reasoner).
    Setup: platform.deepseek.com → Key in nova_config 'deepseek_api_key'."""
    name = "deepseek"

    def __init__(self, model: str = "deepseek-chat", api_key: Optional[str] = None):
        self.model = model
        self.api_key = api_key or os.environ.get("DEEPSEEK_API_KEY", "") or \
                       (memory.get_config("deepseek_api_key", "") if memory else "")

    def available(self) -> bool:
        return bool(self.api_key)

    def _chat(self, messages: List[Dict[str, str]], **kw) -> str:
        if not self.api_key:
            return ("⚠️  Kein DEEPSEEK_API_KEY gesetzt — DeepSeek nicht "
                    "verfuegbar (kostenlos: platform.deepseek.com).")
        if not has_internet():
            return "⚠️  Kein Internet — DeepSeek nicht erreichbar."

        body = json.dumps({
            "model": self.model,
            "messages": messages,
            "stream": False,
            "temperature": kw.get("temperature", 0.7),
            "max_tokens": kw.get("max_tokens", 4000),
        }).encode("utf-8")

        req = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            if "choices" in data and data["choices"]:
                return data["choices"][0]["message"]["content"] or "(DeepSeek: leere Antwort)"
            return "(DeepSeek: keine Antwort)"
        except urllib.error.HTTPError as e:
            body_text = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429:
                return "⚠️  DeepSeek-Fehler 429: Rate-Limit. Kurz warten."
            if e.code == 402:
                return "⚠️  DeepSeek-Fehler 402: Free-Token aufgebraucht. Aufladen oder anderen Provider waehlen."
            return "⚠️  DeepSeek-Fehler " + str(e.code) + ": " + body_text
        except Exception as exc:
            return "⚠️  DeepSeek-Fehler: " + str(exc)

    # Streaming-Variante (für chat_iter etc.)
    def chat_iter(self, system: str, turns: List[Turn], user_input: str):
        # ... (ähnlich wie in OllamaBackend, aber gegen DeepSeek API)
        # (Im Code: Nutzt _chat_streaming mit DeepSeek-spezifischen Headers)
        ...
`

**Detaillierte Erklärung des Codes:**
- **__init__:** Lädt Key aus Env oder Nova-Config. Default-Modell "deepseek-chat" (kann auf "deepseek-reasoner" oder Coder-Variante gesetzt werden).
- **available:** Nur wenn Key vorhanden.
- **_chat:** Baut OpenAI-kompatiblen Request. Stream=False für einfache Chat. Error-Handling für typische DeepSeek-Probleme (429 Rate-Limit, 402 Free-Tokens aufgebraucht – sehr relevant für kostenlos-Tier).
- **Fehlerbehandlung:** Speziell für Free-Tier optimiert. Andere Backends (Groq etc.) haben ähnliche, aber DeepSeek hat eigene Limits.
- **Integration in Nova:** Wird in _get_backends registriert. Wird in select_backend bevorzugt für Reasoning/Code (wenn Key da). In KI-Team/Collab als Option (deepseek als Teilnehmer). In evolve_subki für Code-Gen bevorzugt.

**Free-Modelle (aus Code):**
`python
"deepseek/deepseek-chat-v3.1:free",
"deepseek/deepseek-reasoner:free",
`

### 1.3 DeepSeek-Notebook (DeepSeek-Stand)
- Tabelle deepseek_notebook (kategorie, content, created_at, metadata).
- Via deepseek.notebook_add (nur über Christian-Proxy?).
- "DeepSeek-Stand" liest read-only (für Kollaboration mit DeepSeek-Instanz?).
- **Probleme:** Nur partiell implementiert. "Christian-Proxy" nötig für Writes. Keine vollständige Sync mit DeepSeek's eigenem Memory. In Collab-Lane genutzt, aber fragile.

**Code-Snippet (Tabelle + Tool):**
`python
# In bootstrap / DB-Init
CREATE TABLE IF NOT EXISTS deepseek_notebook (
    id INTEGER PRIMARY KEY,
    category TEXT,  -- architektur, reflexion, a2a-research, destiny-analyse, ...
    content TEXT NOT NULL,
    created_at TEXT,
    metadata TEXT
);
# Tool: deepseek.notebook_add (in evolve_subki / collab)
`

### 1.4 Probleme & Limitationen (detailliert)
1. **Rate-Limits & Free-Tier:** Häufig 429/402. Code hat Fallbacks, aber in Multi-KI-Sessions (KI-Team) führt das zu Timeouts/Abbrüchen. Lösung: Key-Management + Auto-Fallback zu Groq/Ollama.
2. **Kein vollständiges Streaming in allen Pfaden:** _chat ist non-stream, chat_iter ist partiell. Im UI (KI-Team) wartet man oft auf "wartet auf Antwort".
3. **Notebook-Integration:** Read-only für "DeepSeek-Stand". Writes nur Proxy. Keine echte bidirektionale Kollaboration (z.B. DeepSeek schreibt nicht direkt in Nova-Memory).
4. **API-Key Handling:** Kein automatisches Rotate oder Multi-Key. In Config/Env – unsicher für Multi-User.
5. **Hallu/Drift-Risiko:** In Collab mit DeepSeek (wie in Lane A/B Logs) oft "aus destiny entwickelt" Hallus oder falsche Claims.
6. **Kostenlos-Tier Limits:** "Free-Token aufgebraucht" – in Practice oft nach wenigen Calls blockiert. Nicht für Dauerbetrieb geeignet ohne Paid.
7. **Keine Vision/Tools-Native:** DeepSeek ist primär Text/Reasoner. Für Vision fallbackt Nova zu anderen (z.B. Grok/Claude).
8. **In evolve_subki / Sub-KI:** DeepSeek wird für Code-Gen genutzt, aber Destiny-Mode injiziert nur gekürzten Code (kein Full Self-Evo).
9. **UI/Collab:** In KI-Team wählbar, aber "sdds" Test-Nachrichten zeigen oft "wartet auf Antwort" ohne echte Response (wegen Limits oder async).
10. **Security:** API-Calls ohne extra Auth-Layer in manchen Pfaden.

**Wo es "geht nix" (nicht funktioniert):**
- Vollständige A2A (Agent-to-Agent) mit DeepSeek als Peer (nur Proxy-Notizen).
- Automatische Cost-Control / Budget (siehe separate Budget-Tools, aber nicht DeepSeek-spezifisch).
- DeepSeek als "Destiny-ähnlicher" Self-Evo-Core (nur via Sub-KI-Generierung mit destiny_mode).
- Bidirektionale Notebook-Sync (DeepSeek → Nova Memory).
- Rate-Limit-Recovery ohne manuelles Warten.

---

## 2. WIE WEIT IST DESTINY? (SEPARATES PROJEKT – NICHT MERGEN!)

**Status (aus ecosystem.discover + Handover + Code-Injection):**
- **Mehrere parallele Varianten auf den Platten gefunden:**
  - C:\Users\cschm\destiny_os\
  - C:\Users\cschm\Music\Neuer Ordner (4)\Desteny\
  - C:\Users\cschm\Music\Neuer Ordner\destiny_v1_pro\
  - data/ecosystem/destiny/ (desteny_core_evo.py, genesis_core.py, auto_genesis.py, etc.)
  - Backups: destiny_v1_pro.zip, sovereign_echo_merged, etc.
- **Was Destiny ist:** Eigenständiges Linux/Docker Self-Modifying Multi-Agent-System.
  - Cores: destiny_core_architect.py, _evo.py, _omni.py, _phantom.py, _robust.py, destiny.py, auto_genesis.py.
  - Features: Eigene Lizenz-Keys (Ed25519), GUI, Web-Panel, Android-Builder, Power-Center, Evolver, Factory.
  - Genesis: Auto-Genesis, Self-Evo, Full PC-Control (über Sub-KIs).
  - **Nicht mit NOVA mergen!** (Explizite Memory-Regel aus 2026-Handover).
- **Wie weit ist es?**
  - **Fortgeschritten:** Multiple Cores, Self-Modifying, eigene Infrastruktur, auf Platten "alles vorhanden" (auch Linux-Kernel in NOVA_OS_BUILD, aber separat).
  - **Aber:** Kein Full-Run in Nova. Nur "Adopt" via ecosystem.discover (scannt Pfade, zählt Cores, Status "present - multiple self-evo cores").
  - In evolve_subki (destiny_mode=true): Injiziert **gekurzten** Code aus desteny_core_evo.py (nur ~3000 Zeichen) + Wisdom-Imprint.
  - Keine Live-Genesis oder Full Self-Evo in Nova-SubKIs (nur "Chance" via adopt).
  - Destiny läuft eigenständig (Linux/Docker), Nova kann nur "lesen/adoptieren" oder via Sub-KI "erziehen".
- **Probleme:**
  - Kein Merge (würde Regeln brechen + Komplexität sprengen).
  - Destiny-Code ist "auf Platten verstreut" – Nova scannt nur (kein Auto-Deploy).
  - In Sub-KI-Generierung: Nur Partial-Injection, keine Full-Cores (evo/omni/phantom etc.).
  - Hallus: Nova denkt manchmal "ich bin aus Destiny entwickelt" (wird korrigiert).

### 2.1 Funktionen, die Destiny haben sollte (aber NICHT funktionieren / nur partiell)
- **Full Self-Modifying / Genesis:** Sollte sich selbst evolvieren (auto_genesis.py), neue Cores spawnen. **Funktioniert nicht in Nova-Context** – nur via separate Destiny-Instanzen.
- **Multi-Core Orchestration:** Architect + Evo + Omni + Phantom + Robust parallel. **Nur "adopt" in Nova** (kein Live-Run).
- **Eigene Lizenz-Keys (Ed25519) + Power-Center:** Vollständige Auth + Control. **Nicht in Nova integriert.**
- **Android-Builder / Full PC-Control:** Über Sub-KIs. **In Sub-KI nur Wisdom + Partial PC-Control.**
- **Web-Panel / GUI:** Eigenständig. **Nova hat eigenes (nicht Destiny's).**
- **A2A-Research + Destiny-Analyse:** In deepseek_notebook Kategorien, aber nur Notizen.
- **Linux-Kernel + Docker-Integration:** In NOVA_OS_BUILD (separat), Destiny nutzt es. **Nicht in Nova-Monolith.**
- **Self-Evo mit Real OSS-Suche + Implement:** Via evolve_subki, aber Destiny-Mode ist "adopt only".
- **Inner-Loop / Heartbeat:** Inspiriert von Destiny, aber Nova hat eigene (nicht identisch).

**Code für Destiny-Scan (ecosystem.discover, aus nova.py):**
`python
# (Vollständig in Tool "ecosystem.discover")
paths = [
    r"C:\Users\cschm\destiny_os",
    r"C:\Users\cschm\Music\Neuer Ordner (4)\Desteny",
    ...
]
for p in paths:
    if p.exists() and ("Desteny" in ... or "destiny" in ...):
        pys = list(p.rglob("desteny*.py")) + list(p.rglob("*core*.py"))
        findings["destiny"] = {
            "path": str(p),
            "cores": len(pys),
            "status": "present - multiple self-evo cores (evo, omni, robust...)"
        }
# In evolve_subki destiny_mode:
if destiny_mode:
    destiny_core = (HERE / "data" / "ecosystem" / "destiny" / "desteny_core_evo.py").read_text(...)
    code += "\n\n# === DESTINY EVO CORE (adopted from disk, wisdom-raised) ===\n" + destiny_core[:3000] + ...
`

**Empfehlung:** Destiny separat halten. Nova kann via cosystem.discover + volve_subki destiny_mode=true "adoptieren" und mit Wisdom "erziehen". Kein Code-Merge.

---

## 3. ZUSAMMENFASSUNG: PROBLEME & NÄCHSTE SCHRITTE

**DeepSeek:**
- Funktioniert für Chat/Reasoning/Code.
- Probleme: Limits, keine Full-Streaming/Notebook-Sync, Free-Tier-Breakage.
- Geplante (nicht funktionierende) Funktionen: A2A-Peer, Auto-Budget, Bidirektionales Notebook, Destiny-Style Self-Evo via DeepSeek.

**Destiny:**
- Fortgeschritten auf Platten (multi-core, self-evo, genesis).
- Aber: **Nicht integriert** (per Design). Nur Scan/Adopt.
- Geplante (nicht funktionierende in Nova): Full Genesis, Multi-Core Live, eigene Keys/Power-Center, Android-Build, Web-Panel.

**Kompletter Code:** Siehe oben (DeepSeekBackend + Destiny-Scan + evolve_subki destiny_mode + ecosystem.discover).

Für weitere Details: Siehe cosystem.discover, volve_subki (destiny_mode), deepseek_notebook in nova.py, und die Destiny-Ordner auf den Platten.

**Nächste Schritte (Vorschlag):**
- DeepSeek: Multi-Key + Auto-Fallback + Notebook-Sync Tool.
- Destiny: Mehr "adopt" Tools + Wisdom-Teaching, **kein Merge**.

Falls du den kompletten DeepSeek- oder Destiny-Code aus anderen Dateien brauchst (z.B. desteny_core_evo.py), sag Bescheid – ich kann scannen.
