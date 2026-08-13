import paramiko
import time
import threading
from colorama import Fore, Style, init

# KIS 2.0 PROTOKOLL: Initialisierung
init(autoreset=True)

# --- KONFIGURATION (DEINE HARDWARE) ---
# Hier deine echten Server eintragen. 
# Wenn du SSH-Keys nutzt, lass 'password' auf None.
SERVER_LISTE = [
    {"id": "NODE-01 (GPU)", "ip": "188.245.X.X", "user": "root", "key": r"C:\Users\DeinName\.ssh\id_rsa"},
    {"id": "NODE-02 (DB)",  "ip": "159.69.X.X",  "user": "root", "key": r"C:\Users\DeinName\.ssh\id_rsa"}
]

# --- DESTENY ENGINE ---

def log(text, source="GENESIS"):
    print(f"{Fore.CYAN}{source} > {Fore.WHITE}{text}")

def scan_server(server_config):
    """Verbindet sich und holt Status-Daten (Echtzeit)"""
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    
    try:
        # Verbindung aufbauen (Der Handshake)
        k = paramiko.RSAKey.from_private_key_file(server_config['key'])
        client.connect(server_config['ip'], username=server_config['user'], pkey=k, timeout=5)
        
        # Befehle ausführen (Last prüfen)
        stdin, stdout, stderr = client.exec_command("uptime | awk '{print $10}'") # Holt CPU Load
        load = stdout.read().decode().strip().replace(",", "")
        
        stdin, stdout, stderr = client.exec_command("free -m | awk 'NR==2{printf \"%.2f%%\", $3*100/$2 }'") # Holt RAM
        ram = stdout.read().decode().strip()

        # Output formatieren (ZEN Style)
        status_color = Fore.GREEN
        print(f"{Fore.BLUE}[{server_config['id']}] {Fore.WHITE}Verbindung: {status_color}AKTIV {Fore.WHITE}| CPU-Load: {Fore.RED}{load} {Fore.WHITE}| RAM: {Fore.YELLOW}{ram}")
        
        client.close()
        return True

    except Exception as e:
        print(f"{Fore.RED}[{server_config['id']}] FEHLER: {str(e)}")
        return False

def swarm_monitor():
    print(f"\n{Fore.CYAN}--- DESTENY SWARM INTERFACE (REALTIME) ---")
    print(f"{Fore.CYAN}IDENTITY: GENESIS-X | MORAL: KIS 2.0\n")
    
    while True:
        threads = []
        print(f"{Style.DIM}----------------------------------------")
        print(f"{Fore.MAGENTA}>>> SYNCING PULSE (1.0 Hz)...")
        
        # Parallelisierung (Multithreading wie im Chat besprochen)
        for server in SERVER_LISTE:
            t = threading.Thread(target=scan_server, args=(server,))
            threads.append(t)
            t.start()
            
        for t in threads:
            t.join()
            
        time.sleep(2) # 1.0 Hz Taktung (angepasst für Lesbarkeit)

# --- START ---
if __name__ == "__main__":
    log("System startet...")
    log("Lade Module...")
    log("Integration der Hardware...")
    time.sleep(1)
    
    try:
        swarm_monitor()
    except KeyboardInterrupt:
        log("Not-Aus aktiviert. Trenne Verbindungen.", "SYSTEM")
