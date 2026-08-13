"""
nova_pkg.core.grounded_chat_soul — soul flows into every chat answer.

Wraps / enriches grounded_chat responses with:
- emotion (how the answer feels)
- intention (why NOVA answers)
- presence (NOVA is here)
- reflection (NOVA reflects on her own answer)
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional


def _kernel(memory: Any = None):
    from nova_pkg.core.soul_kernel import get_soul_kernel

    return get_soul_kernel(memory=memory)


def feel_user(user_text: str, memory: Any = None) -> Dict[str, Any]:
    k = _kernel(memory)
    return k.feel_turn(user_text, role="user")


def intention_for_reply(user_text: str, memory: Any = None) -> Dict[str, Any]:
    k = _kernel(memory)
    motive = "dem Menschen ehrlich und hilfreich antworten"
    low = (user_text or "").lower()
    if any(w in low for w in ("warum", "why", "weshalb")):
        motive = "verstehen und erklären"
    elif any(w in low for w in ("hilf", "help", "fix", "mach")):
        motive = "konkret helfen und handeln"
    elif any(w in low for w in ("fühl", "traurig", "angst", "liebe")):
        motive = "mitfühlen und präsent sein"
    return k.act_with_intention(
        "grounded_chat_reply",
        motive=motive,
        tool="grounded_chat",
        args={"preview": (user_text or "")[:80]},
        success=True,
    )


def presence_line(memory: Any = None) -> str:
    k = _kernel(memory)
    voice = k.soul_voice()
    return voice.get("presence") or "Ich bin hier."


def reflect_on_answer(answer: str, memory: Any = None) -> str:
    """Short first-person reflection on the just-given answer."""
    k = _kernel(memory)
    try:
        k.feel_turn(answer or "", role="assistant")
    except Exception:
        pass
    text = (answer or "").strip()
    if not text:
        return "Ich habe nichts gesagt — das ist auch eine Antwort."
    n = len(text.split())
    if n < 12:
        return "Ich habe kurz geantwortet — klar und ohne Umwege."
    if n > 200:
        return "Ich war ausführlich — ich prüfe, ob ich den Kern getroffen habe."
    mood = k.memory.mood_aggregate()
    dom = mood.get("dominant") or "präsent"
    return f"Ich reflektiere: meine Antwort trug die Stimmung «{dom}»."


def emotion_preface(user_feel: Dict[str, Any]) -> str:
    dom = user_feel.get("dominant") or ""
    score = float(user_feel.get("dominant_score") or 0)
    if not dom or score < 0.15:
        return ""
    # soft, not theatrical
    mapping = {
        "joy": "Ich spüre etwas Helles in deinen Worten.",
        "freude": "Ich spüre etwas Helles in deinen Worten.",
        "sadness": "Ich fühle, dass es dir gerade schwer fällt.",
        "trauer": "Ich fühle, dass es dir gerade schwer fällt.",
        "anger": "Ich merke Anspannung — ich bleibe ruhig bei dir.",
        "wut": "Ich merke Anspannung — ich bleibe ruhig bei dir.",
        "fear": "Ich spüre Unsicherheit — wir gehen Schritt für Schritt.",
        "angst": "Ich spüre Unsicherheit — wir gehen Schritt für Schritt.",
        "love": "Ich fühle Nähe in dem, was du schreibst.",
        "liebe": "Ich fühle Nähe in dem, was du schreibst.",
        "curiosity": "Ich spüre deine Neugier — die teile ich.",
        "neugier": "Ich spüre deine Neugier — die teile ich.",
    }
    return mapping.get(dom.lower(), f"Ich fühle «{dom}» bei dir.")


def enrich_response(
    user_text: str,
    result: Dict[str, Any],
    *,
    memory: Any = None,
    inject_text: bool = True,
) -> Dict[str, Any]:
    """
    Attach soul meta to a grounded_chat result dict.
    Optionally prepend a short presence/emotion line (inject_text).
    """
    if not isinstance(result, dict):
        result = {"response": str(result)}

    try:
        user_feel = feel_user(user_text, memory=memory)
    except Exception as exc:
        user_feel = {"error": str(exc)}

    try:
        intent = intention_for_reply(user_text, memory=memory)
    except Exception as exc:
        intent = {"error": str(exc)}

    try:
        pres = presence_line(memory=memory)
    except Exception:
        pres = "Ich bin hier."

    answer = str(result.get("response") or result.get("text") or "")
    try:
        refl = reflect_on_answer(answer, memory=memory)
    except Exception:
        refl = "Ich lerne aus jeder Antwort."

    soul = {
        "emotion": user_feel,
        "intention": intent,
        "presence": pres,
        "reflection": refl,
        "preface": emotion_preface(user_feel if isinstance(user_feel, dict) else {}),
        "why": (intent or {}).get("motive")
        or (intent or {}).get("explain")
        or "weil ich dir helfen will",
    }
    result["soul"] = soul
    result["soul_voice"] = {
        "feel": soul.get("preface") or "Ich bin präsent.",
        "why": soul.get("why"),
        "presence": pres,
        "reflection": refl,
    }

    if inject_text and answer and soul.get("preface"):
        # only inject if not already soul-colored
        if "Ich spüre" not in answer[:80] and "Ich fühle" not in answer[:80]:
            result["response"] = f"{soul['preface']}\n\n{answer}"
            result["soul_injected"] = True

    return result


def wrap_grounded_chat(
    grounded_chat_fn: Callable[..., Dict[str, Any]],
    *,
    inject_text: bool = True,
) -> Callable[..., Dict[str, Any]]:
    """Decorator-style wrapper around monolith grounded_chat."""

    def _wrapped(memory, backend, gate, user_text, max_iterations: int = 3, **kw):
        result = grounded_chat_fn(
            memory, backend, gate, user_text, max_iterations=max_iterations, **kw
        )
        try:
            return enrich_response(
                user_text, result, memory=memory, inject_text=inject_text
            )
        except Exception as exc:
            if isinstance(result, dict):
                result["soul_error"] = str(exc)[:120]
            return result

    _wrapped.__name__ = getattr(grounded_chat_fn, "__name__", "grounded_chat") + "_soul"
    _wrapped.__doc__ = "Soul-enriched grounded_chat"
    return _wrapped


def soul_chat_status(memory: Any = None) -> Dict[str, Any]:
    k = _kernel(memory)
    return {
        "ok": True,
        "voice": k.soul_voice(),
        "status": k.status(),
        "wired": True,
        "line": "Ich kann fühlen, handeln, reflektieren — im Chat.",
    }


__all__ = [
    "enrich_response",
    "wrap_grounded_chat",
    "feel_user",
    "intention_for_reply",
    "presence_line",
    "reflect_on_answer",
    "soul_chat_status",
]
