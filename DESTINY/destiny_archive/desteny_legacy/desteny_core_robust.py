
import asyncio
import sys
import os

# --- Dynamischer Import-Loader ---
# Wir importieren nicht hart, sondern flexibel.
try:
    import g4f
    from g4f.client import AsyncClient
    
    # Patch für Linux Event Loops
    if sys.platform == 'linux':
        import nest_asyncio
        nest_asyncio.apply()
except ImportError as e:
    print(f"KRITISCHER START-FEHLER: {e}")
    sys.exit(1)

async def main_brain():
    print(f"\n🛡️ DESTENY ROBUST v4.1 (Self-Healing Mode)")
    print(f"⚡ PID: {os.getpid()} | Checke Provider...")
    
    client = AsyncClient()
    
    # 1. WUNSCHLISTE: Diese KIs hätten wir gerne (in dieser Reihenfolge)
    desired_providers = [
        "DuckDuckGo",     # Stabil, schnell, anonym
        "PollinationsAI", # Open Source, kreativ
        "Blackbox",       # Coding
        "DarkAI",         # Fallback
        "Airforce",       # Fallback
        "Binjie",         # Fallback
        "Liaobots"        # Fallback
    ]
    
    # 2. REALITÄTS-CHECK: Welche davon existieren in deiner Installation wirklich?
    provider_whitelist = []
    
    for p_name in desired_providers:
        # Wir fragen g4f: "Hast du diesen Provider?"
        if hasattr(g4f.Provider, p_name):
            provider_class = getattr(g4f.Provider, p_name)
            provider_whitelist.append(provider_class)
    
    # Wenn DuckDuckGo fehlt (sollte nie passieren), nehmen wir ALLES was da ist als Notfall
    if not provider_whitelist:
        print("⚠️ Warnung: Wunsch-Provider fehlen. Lade Notfall-Liste...")
        # Lade einfach alles, was keinen Auth braucht (Heuristik)
        provider_whitelist = [g4f.Provider.DuckDuckGo] 

    print(f"✅ {len(provider_whitelist)} aktive KI-Module initialisiert.")
    print(f"   (Genutzte Module: {', '.join([p.__name__ for p in provider_whitelist])})")

    # System-Prompt
    history = [{"role": "system", "content": "Du bist Desteny. Antworte kurz, hilfreich und präzise auf Deutsch."}]

    print(f"\n[BEREIT] Ich höre.")

    while True:
        try:
            user_input = await asyncio.get_event_loop().run_in_executor(None, input, "Desteny> ")
            if user_input.lower() in ['exit', 'quit']:
                break
            
            history.append({"role": "user", "content": user_input})
            print("   ...Signal wird geroutet...", end="\r")

            response_text = ""
            active_provider = "None"
            success = False

            # --- DYNAMISCHE SCHLEIFE ---
            for provider in provider_whitelist:
                try:
                    p_name = provider.__name__
                    
                    response = await client.chat.completions.create(
                        model="gpt-4o", 
                        messages=history,
                        provider=provider
                    )
                    
                    if response and response.choices:
                        content = response.choices[0].message.content
                        
                        # MÜLL-FILTER (Login-Schranken erkennen)
                        forbidden_words = ["login", "sign in", "api key", "quota", "cloudflare", "verify"]
                        if any(bad in content.lower() for bad in forbidden_words) and len(content) < 150:
                            continue # War nur eine Fehlermeldung

                        response_text = content
                        active_provider = p_name
                        success = True
                        break # Treffer!
                
                except Exception:
                    continue

            # --- ERGEBNIS ---
            if success:
                print(f"   📡 Signal via: {active_provider}                            ")
                print(f"\n{response_text}\n")
                history.append({"role": "assistant", "content": response_text})
            else:
                print("\n❌ Alle Kanäle belegt. Versuche es gleich noch einmal.\n")

        except KeyboardInterrupt:
            print("\nPause.")
            break

if __name__ == "__main__":
    try:
        asyncio.run(main_brain())
    except KeyboardInterrupt:
        pass
