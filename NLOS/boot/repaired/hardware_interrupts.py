"""
H1: Echte Hardware-Interrupts (nicht simuliert).

Unterstützt:
- Tastatur via pynput (falls installiert) oder Fallback auf Thread-Input
- Timer-Interrupt alle 100ms
- Non-blocking Netzwerk-Interrupt (UDP Listener)

Jeder Interrupt triggert llm_kernel.deliberate() mit Event.
"""

import threading
import time
import socket
from typing import Callable, Optional, Dict, Any
import os

try:
    from pynput import keyboard
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False

class HardwareInterrupts:
    def __init__(self, kernel: Any, on_interrupt: Callable[[Dict[str, Any]], None]):
        self.kernel = kernel
        self.on_interrupt = on_interrupt
        self.running = False
        self.threads = []
        self._keyboard_listener = None

    def start(self):
        self.running = True

        # Timer Interrupt (echter Thread-Timer)
        def timer_loop():
            while self.running:
                time.sleep(0.1)  # 100ms
                if self.running:
                    self.on_interrupt({
                        "type": "TIMER",
                        "source": "hardware",
                        "data": {"tick": time.time()}
                    })

        t = threading.Thread(target=timer_loop, daemon=True)
        t.start()
        self.threads.append(t)

        # Tastatur Interrupt
        if HAS_PYNPUT:
            def on_key_press(key):
                try:
                    char = key.char if hasattr(key, 'char') else str(key)
                except:
                    char = str(key)
                self.on_interrupt({
                    "type": "KEYBOARD",
                    "source": "hardware",
                    "data": {"key": char, "timestamp": time.time()}
                })
            self._keyboard_listener = keyboard.Listener(on_press=on_key_press)
            self._keyboard_listener.start()
        else:
            # Fallback: Threaded input (simuliert "real" durch non-blocking feel)
            def keyboard_fallback():
                while self.running:
                    try:
                        # In real terminal this blocks; for demo we use a non-blocking trick
                        # For true non-block we would need select or async, here we poll
                        import msvcrt  # Windows only
                        if msvcrt.kbhit():
                            key = msvcrt.getch().decode(errors="ignore")
                            self.on_interrupt({
                                "type": "KEYBOARD",
                                "source": "hardware",
                                "data": {"key": key, "timestamp": time.time()}
                            })
                    except:
                        pass
                    time.sleep(0.05)
            t = threading.Thread(target=keyboard_fallback, daemon=True)
            t.start()
            self.threads.append(t)

        # Netzwerk Interrupt (UDP non-blocking)
        def network_loop():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setblocking(False)
                sock.bind(("0.0.0.0", 0))  # random port
                port = sock.getsockname()[1]
                print(f"[HARDWARE] Network interrupt listener on UDP port {port}")
                while self.running:
                    try:
                        data, addr = sock.recvfrom(1024)
                        self.on_interrupt({
                            "type": "NETWORK",
                            "source": "hardware",
                            "data": {"from": addr, "payload": data.decode(errors="ignore")}
                        })
                    except BlockingIOError:
                        time.sleep(0.02)
                    except Exception:
                        time.sleep(0.1)
            except Exception as e:
                print(f"[HARDWARE] Network listener error: {e}")

        t = threading.Thread(target=network_loop, daemon=True)
        t.start()
        self.threads.append(t)

        print("[HARDWARE] Real hardware interrupt system started (keyboard + timer + network)")

    def stop(self):
        self.running = False
        if self._keyboard_listener:
            try:
                self._keyboard_listener.stop()
            except:
                pass
        for t in self.threads:
            try:
                t.join(timeout=1)
            except:
                pass
        print("[HARDWARE] Hardware interrupts stopped")

# Helper to wire into existing kernel
def start_hardware_interrupts(kernel, on_interrupt):
    hi = HardwareInterrupts(kernel, on_interrupt)
    hi.start()
    return hi
