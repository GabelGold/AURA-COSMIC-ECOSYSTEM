
import asyncio
import sys
import os
import random

# Import G4F sicher
try:
    import g4f
    from g4f.client import AsyncClient
    if sys.platform == 'linux':
        import nest_asyncio
        nest_asyncio.apply()
except ImportError:
    pass

# --- KONFIGURATION (Nur Strings, keine Objekte -> Absturzsicher) ---
MODES = {
    "1": {
        "name": "CODER", 
        "role": "Du bist ein Senior Software Engineer. Schreibe effizienten, sicheren Code.", 
        "provider_names": ["Blackbox", "DeepInfra", "DarkAI", "Liaobots"]
    },
    "2": {
        "name": "RESEARCHER", 
        "role": "Du bist ein Recherche-Assistent. Nutze aktuelle Daten und Fakten.", 
        "provider_names": ["DuckDuckGo", "Bing", "Airforce", "Blackbox"]
    },
    "3": {
        "name": "CREATIVE", 
        "role": "Du bist ein kreativer Autor. Schreibe lebendig und detailliert.", 
        "provider_names": ["PollinationsAI", "Airforce", "Cloudflare"]
    },
    "4": {
        "name": "HACKER", 
        "role": "Du bist ein Security-Analyst. Analysiere Schwachstellen präzise.", 
        "provider_names": ["DarkAI", "Blackbox", "Liaobots", "Binjie"]
    }
}

class DestenyArchitect:
    def __init__(self):
        self.client = AsyncClient()
        self.current_mode = None
        self.history = []
        self.active_providers = [] 
        self.hardware_profile = "Unknown"

    def _resolve_providers(self, names):
        """Wandelt Strings in echte Objekte um."""
        real_providers = []
        for name in names:
            if hasattr(g4f.Provider, name):
                real_providers.append(getattr(g4f.Provider, name))
        return real_providers

    def scan_hardware(self):
        cores = os.cpu_count()
        system = sys.platform
        print(f"   [Scan] Host: {system} | Kerne: {cores}")
        if cores and cores > 4:
            self.hardware_profile = "High-End"
        else:
            self.hardware_profile = "Low-Power"

    async def interview(self):
        print("\n🤖 [ARCHITECT] Initialisierung...")
        self.scan_hardware()
        
        print("\nFür welche Aufgabe benötigst du das System heute?")
        print("   [1] Coden / Entwicklung")
        print("   [2] Recherche / Fakten")
        print("   [3] Kreatives Schreiben")
        print("   [4] Security / Analyse")
        
        choice = await asyncio.get_event_loop().run_in_executor(None, input, ">> Wähle [1-4]: ")
        self.switch_mode(choice.strip())

    def switch_mode(self, choice):
        # Fallback auf Research (2), falls Eingabe ungültig
        config = MODES.get(choice, MODES["2"])
        
        self.current_mode = config["name"]
        
        # Sicherer Provider-Load
        self.active_providers = self._resolve_providers(config["provider_names"])
        
        # Reset Memory
        self.history = [{"role": "system", "content": config["role"]}]
        
        print(f"\n🔄 SYSTEM RESTRUKTURIERUNG: {self.current_mode}")
        print(f"   ⚡ Persönlichkeit geladen.")
        
        if self.active_providers:
            names = [p.__name__ for p in self.active_providers]
            print(f"   ⚡ Aktive Module: {', '.join(names)}")
        else:
            print(f"   ⚠️ Keine Spezial-Module gefunden. Aktiviere Omni-Mode.")

        print(f"   ⚡ Profil '{self.hardware_profile}' aktiv.\n")

    async def run(self):
        print(f"💀 DESTENY ARCHITECT v6.1 ONLINE")
        await self.interview()
        
        print("[BEREIT] System wartet. ('/mode' für Wechsel, 'exit' für Ende)")

        while True:
            try:
                user_input = await asyncio.get_event_loop().run_in_executor(None, input, f"Desteny[{self.current_mode}]> ")
                
                if user_input.lower() in ['exit', 'quit']:
                    break
                
                if user_input.startswith("/mode"):
                    print("\n   ...Initialisiere Umbau...")
                    await self.interview()
                    continue

                self.history.append({"role": "user", "content": user_input})
                print("   ...Verarbeite...", end="\r")

                success = False
                response_text = ""
                used_provider = "None"

                # 1. Whitelist Strategie
                for provider in self.active_providers:
                    try:
                        response = await self.client.chat.completions.create(
                            model="gpt-4o",
                            messages=self.history,
                            provider=provider
                        )
                        content = response.choices[0].message.content
                        
                        # Filter
                        if "login" in content.lower() and len(content) < 150:
                            continue

                        response_text = content
                        used_provider = provider.__name__
                        success = True
                        break
                    except:
                        continue

                # 2. Omni-Fallback
                if not success:
                    try:
                        response = await self.client.chat.completions.create(
                            model="gpt-4o", messages=self.history, provider=None
                        )
                        content = response.choices[0].message.content
                        if content:
                            response_text = content
                            used_provider = "Omni-Swarm"
                            success = True
                    except Exception as e:
                        response_text = f"Systemfehler: {e}"

                print(f"   📡 [{used_provider}]                                    ")
                print(f"\n{response_text}\n")
                self.history.append({"role": "assistant", "content": response_text})

            except KeyboardInterrupt:
                break

if __name__ == "__main__":
    architect = DestenyArchitect()
    try:
        asyncio.run(architect.run())
    except KeyboardInterrupt:
        pass
