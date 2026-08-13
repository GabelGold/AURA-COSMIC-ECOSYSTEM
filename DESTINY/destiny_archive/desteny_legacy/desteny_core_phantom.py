
import asyncio
import sys
import os

try:
    import g4f
    from g4f.client import AsyncClient
    
    # HIER IST DIE WHITE-LIST DER "ANMELDE-FREIEN" PROVIDER
    from g4f.Provider import (
        DuckDuckGo,     # 100% Frei, kein Login, sehr schnell
        PollinationsAI, # Open Source, unzensiert
        Blackbox,       # Stark für Code
        DarkAI,         # Oft frei
        Jmuz,           # Fallback
        Mhist           # Fallback
    )

    # Patch für Linux Event Loops (verhindert Abstürze)
    if sys.platform == 'linux':
        import nest_asyncio
        nest_asyncio.apply()
except ImportError:
    pass

async def main_brain():
    print(f"\n👻 DESTENY PHANTOM v4.0 (Nur No-Login KIs)")
    print(f"⚡ PID: {os.getpid()} | Modus: Stealth")
    
    client = AsyncClient()
    
    # Prioritäten-Liste: Diese werden nacheinander probiert.
    # Du kannst hier später weitere hinzufügen.
    provider_whitelist = [
        DuckDuckGo,
        PollinationsAI,
        Blackbox,
        DarkAI,
        Jmuz,
        Mhist
    ]

    # Das System-Prompt (Die Persönlichkeit)
    history = [{"role": "system", "content": "Du bist Desteny. Antworte sofort, hilfreich und präzise auf Deutsch."}]

    print(f"\n[BEREIT] {len(provider_whitelist)} anonyme Kanäle geladen. Ich höre.")

    while True:
        try:
            # Eingabe lesen (async kompatibel)
            user_input = await asyncio.get_event_loop().run_in_executor(None, input, "Desteny> ")
            
            # Befehle zum Beenden
            if user_input.lower() in ['exit', 'quit']:
                break
            
            history.append({"role": "user", "content": user_input})
            print("   ...Suche offenen Kanal...", end="\r")

            response_text = ""
            active_provider = "None"
            success = False

            # --- DIE PHANTOM-SCHLEIFE ---
            # Wir probieren jeden Provider durch, bis einer sauber antwortet.
            for provider in provider_whitelist:
                try:
                    p_name = provider.__name__
                    
                    # Anfrage senden
                    response = await client.chat.completions.create(
                        model="gpt-4o", # Wir fordern das Beste an
                        messages=history,
                        provider=provider
                    )
                    
                    if response and response.choices:
                        content = response.choices[0].message.content
                        
                        # MÜLL-FILTER:
                        # Wir prüfen, ob der Provider heimlich nach einem Login fragt.
                        forbidden_words = ["login", "sign in", "api key", "quota exceeded", "cloudflare"]
                        
                        # Wenn "Login" im Text steht und der Text sehr kurz ist, ist es keine Antwort, sondern Fehler.
                        if any(bad in content.lower() for bad in forbidden_words) and len(content) < 150:
                            continue # Das war Müll -> Nächster Provider!

                        # Wenn wir hier sind, ist die Antwort gut.
                        response_text = content
                        active_provider = p_name
                        success = True
                        break # Schleife verlassen!
                
                except Exception:
                    # Wenn ein Provider abstürzt, einfach ignorieren und den nächsten nehmen
                    continue

            # --- AUSGABE ---
            if success:
                # Zeige an, wer geantwortet hat (für Transparenz)
                print(f"   📡 Empfangen via: {active_provider}                         ")
                print(f"\n{response_text}\n")
                history.append({"role": "assistant", "content": response_text})
            else:
                print("\n❌ Alle freien Kanäle sind gerade überlastet oder blockiert. Warte 5s...\n")

        except KeyboardInterrupt:
            print("\nVerbindung getrennt.")
            break

if __name__ == "__main__":
    try:
        asyncio.run(main_brain())
    except KeyboardInterrupt:
        pass
