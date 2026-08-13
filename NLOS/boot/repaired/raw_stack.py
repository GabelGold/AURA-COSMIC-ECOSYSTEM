"""
H8: Raw Network Stack (simulated packet parsing + LLM decision).

Parses fake/raw packets and lets the kernel decide forward/block.
"""

import socket
import struct
import time
from typing import Dict, Any, Callable

class RawNetworkStack:
    def __init__(self, kernel: Any, on_decision: Callable[[Dict[str, Any]], None]):
        self.kernel = kernel
        self.on_decision = on_decision
        self.running = False
        self.thread = None
        self.captured = []

    def _parse_packet(self, raw: bytes) -> Dict[str, Any]:
        # Very simplified Ethernet + IP + UDP/TCP header parse
        if len(raw) < 20:
            return {"type": "invalid", "raw": raw.hex()[:32]}

        # Fake Ethernet
        dst_mac = raw[0:6].hex()
        src_mac = raw[6:12].hex()
        eth_type = struct.unpack("!H", raw[12:14])[0]

        # IP (assume IPv4)
        ihl = raw[14] & 0x0F
        proto = raw[23]
        src_ip = ".".join(map(str, raw[26:30]))
        dst_ip = ".".join(map(str, raw[30:34]))

        payload = raw[34:].decode(errors="ignore")[:128]

        return {
            "eth_type": eth_type,
            "src_mac": src_mac,
            "dst_mac": dst_mac,
            "proto": proto,
            "src": src_ip,
            "dst": dst_ip,
            "payload": payload
        }

    def _packet_loop(self):
        # Use UDP for demo (raw AF_PACKET requires admin on Windows)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setblocking(False)
        try:
            sock.bind(("0.0.0.0", 0))
        except:
            pass

        while self.running:
            try:
                data, addr = sock.recvfrom(2048)
                parsed = self._parse_packet(data)
                parsed["from_addr"] = addr

                # Let the kernel (Mistral) decide
                decision = self.kernel.probelogits_forward(
                    f"Network packet from {parsed.get('src')} to {parsed.get('dst')}: {parsed.get('payload')[:60]}"
                )

                action = "FORWARD" if decision.get("is_safe", True) else "BLOCK"
                event = {
                    "type": "NET_PACKET",
                    "parsed": parsed,
                    "decision": decision,
                    "action": action,
                    "ts": time.time()
                }
                self.captured.append(event)
                if len(self.captured) > 200:
                    self.captured = self.captured[-100:]

                self.on_decision(event)
            except BlockingIOError:
                time.sleep(0.05)
            except Exception:
                time.sleep(0.1)

    def start(self):
        self.running = True
        self.thread = __import__("threading").Thread(target=self._packet_loop, daemon=True)
        self.thread.start()
        print("[NET] Raw network stack (demo UDP) started. LLM decides FORWARD/BLOCK.")

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=1)

    def get_rules(self) -> list:
        return self.captured[-20:]

# Global helper
raw_stack = None
