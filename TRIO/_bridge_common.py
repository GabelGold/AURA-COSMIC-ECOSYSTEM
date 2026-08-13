#!/usr/bin/env python3
"""Shared stdlib HTTP helper for TRIO bridges. No keys on disk."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

CFG_PATH = Path(__file__).with_name("trio_config.json")


def load_cfg() -> Dict[str, Any]:
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def provider_cfg(name: str) -> Dict[str, Any]:
    return load_cfg()["providers"][name]


def api_key(name: str) -> str:
    env = provider_cfg(name)["env_key"]
    return os.environ.get(env, "").strip()


def post_json(url: str, body: Dict[str, Any], headers: Dict[str, str], timeout: int = 60) -> Dict[str, Any]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
        return json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc


def require_key(name: str) -> Optional[str]:
    key = api_key(name)
    if not key:
        env = provider_cfg(name)["env_key"]
        print(f"{name}: kein Schlüssel. Setzen Sie ${env} und erneut versuchen.")
        return None
    return key
