# NOVA — Kurzanleitung (für den Alltag)

**Nur das, was du täglich brauchst.** Alles Weitere steht unten unter „Wenn du mehr willst“.

---

## Dein Weg (jeden Tag)

### 1. Starten
- Doppelklick auf dem Desktop: **NOVA** oder **Nova 2026 Start**
- Warte, bis der Browser aufgeht (manchmal 30–90 Sekunden)
- Adresse: **http://127.0.0.1:18791**

Fertig. Es läuft **nur ein** Server. Mehrere Browser-Fenster sind okay.

### 2. Mit Nova reden
- Im Browser den **Chat** öffnen
- Einfach tippen und Enter — wie mit einem Partner
- Beispiele:
  - „Was kannst du gerade?“
  - „Erinnerst du dich an …?“
  - „Mach X“ (dann nutzt sie Werkzeuge, wenn nötig)

### 3. Hilfe holen (überall)
- Unten rechts: **🔍 Hilfe**
- Oder Taste **F1** / **Strg+K**
- Suchbegriff eintippen (z. B. `chat`, `maus`, `neustart`)

### 4. Beenden
- Desktop: **Nova Beenden**  
  oder Fenster schließen und fertig — Server kann im Hintergrund laufen

---

## Wenn etwas nicht geht

| Problem | Was du tust |
|--------|-------------|
| Seite lädt nicht | 1 Minute warten, Seite neu laden (F5) |
| Chat antwortet nicht | Ollama muss laufen; sonst: NOVA neu starten |
| Zwei Novas / Chaos | `tools\Ensure-Nova-SingleInstance.ps1` ausführen |
| Komplett tot | Desktop **NOVA** nochmal, oder PC-Neustart und NOVA starten |

**Neustart (sauber, ein Server):**  
Rechtsklick PowerShell im Ordner `C:\Users\cschm\NOVA\tools` →  
`Ensure-Nova-SingleInstance.ps1 -Restart`

---

## Wichtige Seiten

| Seite | Link |
|------|------|
| Start / Chat | http://127.0.0.1:18791 |
| Home | http://127.0.0.1:18791/home |
| Diese Anleitung | http://127.0.0.1:18791/bedienungsanleitung |
| Status (Technik) | http://127.0.0.1:18791/health |

---

## Wenn du mehr willst (nicht jeden Tag)

Nur öffnen, wenn du es brauchst — nicht für den Morgen-Start.

### Zuschauen (Maus)
Nova kann den Mauszeiger bewegen, damit du siehst, was sie tut.
- Im Chat: „Zeig mir was, schau-Modus, winke mit der Maus“
- Tastatur/Klicks nur, wenn du es freigibst (sonst tippt sie woanders)

### Partner & Destiny
- Tieferes Gespräch: „Partner-Modus an“
- Sie soll wachsen: „Bau dich weiter an …“  
  (legt Dateien unter `nova_pkg/growth/` an — sicher)

### Notfall-Eid & Experimente
Nur im eigenen Netz/PC, mit Eid:
1. „Notfall-Eid ablegen“
2. Dann z. B. Geräte-Status oder lokaler Check  
**Nie:** fremde Systeme angreifen.

### Desktop-Icons
- **NOVA** / **Nova 2026 Start** → starten  
- **Nova Beenden** → alles stoppen  
- Nach Windows-Login kann Autostart greifen

---

## Merksätze

1. **Ein Server, viele Fenster** — nicht zweimal starten.  
2. **Chat ist der Hauptweg** — nicht 20 Tools auswendig lernen.  
3. **F1 = Hilfe** auf jeder Seite.  
4. **Stockt es → warten oder einmal sauber neu starten.**

---

*Stand: 2026-08-02 · für Christian, Alltag zuerst*
