"""
Network user-mode driver — local probes, latency, reachability.
"""
from __future__ import annotations

import socket
import time
from typing import Any, Dict, List, Optional, Tuple


class NetDriver:
    name = "net"

    def probe_tcp(self, host: str, port: int, timeout: float = 0.7) -> Dict[str, Any]:
        t0 = time.perf_counter()
        try:
            with socket.create_connection((host, int(port)), timeout=timeout):
                ms = (time.perf_counter() - t0) * 1000
                return {"ok": True, "host": host, "port": port, "latency_ms": round(ms, 1)}
        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000
            return {
                "ok": False,
                "host": host,
                "port": port,
                "latency_ms": round(ms, 1),
                "error": str(exc)[:120],
            }

    def probe_local_stack(self) -> Dict[str, Any]:
        targets = [
            ("127.0.0.1", 18791, "nova_http"),
            ("127.0.0.1", 11434, "ollama"),
            ("1.1.1.1", 53, "internet_dns"),
        ]
        results = []
        for host, port, label in targets:
            r = self.probe_tcp(host, port)
            r["label"] = label
            results.append(r)
        online = any(r["ok"] and r["label"] == "internet_dns" for r in results)
        return {
            "driver": self.name,
            "probes": results,
            "internet_hint": online,
            "nova_up": any(r["ok"] and r["label"] == "nova_http" for r in results),
            "ollama_up": any(r["ok"] and r["label"] == "ollama" for r in results),
        }

    def status(self) -> Dict[str, Any]:
        return self.probe_local_stack()
