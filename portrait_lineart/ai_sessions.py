"""Subscription AI CLI sessions (Codex, Claude Code, Antigravity) and daily consumption tracking.

Runs the user's installed subscription CLIs strictly without API-key env vars
so AIRA can generate plotter SVG drawings and display live quota/token consumption
using the same session accounts as Moru Dots.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
USAGE_FILE = ROOT / ".aira_usage.json"
DEFAULT_BUDGET = 250_000

_API_ENV_RE = re.compile(
    r"^(OPENAI_API_KEY|CODEX_API_KEY|CODEX_ACCESS_TOKEN|ANTHROPIC_API_KEY|ANTHROPIC_AUTH_TOKEN|"
    r"ANTHROPIC_BASE_URL|CLAUDE_CODE_USE_(BEDROCK|VERTEX|FOUNDRY)|GEMINI_API_KEY|GOOGLE_API_KEY|"
    r"GOOGLE_GENAI_USE_VERTEXAI|ELECTRON_RUN_AS_NODE)$",
    re.IGNORECASE,
)

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
_LOCK = threading.RLock()


def _clean_env() -> Dict[str, str]:
    return {k: v for k, v in os.environ.items() if not _API_ENV_RE.match(k)}


def _local_day(now: Optional[float] = None) -> str:
    return datetime.fromtimestamp(now if now is not None else time.time()).strftime("%Y-%m-%d")


def _compact_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1000:
        fmt = f"{n / 1000:.0f}" if n >= 10_000 else f"{n / 1000:.1f}".rstrip("0").rstrip(".")
        return fmt + "k"
    return str(int(n))


def _format_reset_short(ts_ms: Optional[float], now_ms: float) -> str:
    if not ts_ms or ts_ms <= now_ms:
        return ""
    mins = max(1, round((ts_ms - now_ms) / 60_000))
    if mins < 60:
        return f"resets in {mins}m"
    hours, rem_m = divmod(mins, 60)
    if hours < 24:
        return f"resets in {hours}h {rem_m}m" if rem_m else f"resets in {hours}h"
    days, rem_h = divmod(hours, 24)
    return f"resets in {days}d {rem_h}h" if rem_h else f"resets in {days}d"


def _parse_iso_ms(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp() * 1000.0
    except ValueError:
        return None


def find_cli(provider: str) -> Optional[str]:
    names = {
        "antigravity": ("agy", "agy.exe"),
        "codex": ("codex", "codex.exe"),
        "claude": ("claude", "claude.exe", "claude.cmd"),
    }.get(provider)
    if not names:
        return None

    for name in names:
        found = shutil.which(name)
        if found and Path(found).is_file():
            return str(Path(found).resolve())

    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None
    roaming_app = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    candidates: List[Path] = []

    if provider == "antigravity":
        if local_app:
            candidates.append(local_app / "agy" / "bin" / "agy.exe")
        candidates.append(home / ".local" / "bin" / "agy.exe")
    elif provider == "codex":
        if local_app:
            codex_bin = local_app / "OpenAI" / "Codex" / "bin"
            candidates.append(codex_bin / "codex.exe")
            if codex_bin.is_dir():
                subs = sorted(
                    (p / "codex.exe" for p in codex_bin.iterdir() if p.is_dir() and (p / "codex.exe").is_file()),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                candidates.extend(subs)
        if roaming_app:
            npm_root = roaming_app / "npm"
            candidates.append(npm_root / "codex.cmd")
            arch_pkg = npm_root / "node_modules" / "@openai" / "codex-win32-x64" / "vendor" / "x86_64-pc-windows-msvc" / "codex" / "codex.exe"
            candidates.append(arch_pkg)
        candidates.append(home / ".local" / "bin" / "codex.exe")
    elif provider == "claude":
        candidates.append(home / ".local" / "bin" / "claude.exe")
        if roaming_app:
            candidates.append(roaming_app / "npm" / "claude.cmd")
            candidates.append(roaming_app / "npm" / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.exe")

    for path in candidates:
        try:
            if path.is_file():
                return str(path.resolve())
        except OSError:
            continue
    return None


def _cmd_for(exe: str, args: List[str]) -> List[str]:
    if exe.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", exe, *args]
    return [exe, *args]


class UsageStore:
    def __init__(self, file_path: Path = USAGE_FILE) -> None:
        self.file = file_path
        self.day = _local_day()
        self.daily_budget = DEFAULT_BUDGET
        self.preferred_provider = "auto"
        self.entries: Dict[str, Dict[str, Any]] = {}
        self._agy_cache: Optional[Dict[str, Any]] = None
        self._agy_cache_at = 0.0
        self._load()

    def _ensure_day(self) -> None:
        today = _local_day()
        if self.day != today:
            self.day = today
            self.entries = {}

    def _load(self) -> None:
        if not self.file.is_file():
            return
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
            budget = int(data.get("dailyTokenBudget", DEFAULT_BUDGET))
            if 50_000 <= budget <= 5_000_000:
                self.daily_budget = budget
            pref = str(data.get("preferredProvider", "auto"))
            if pref in ("auto", "codex", "claude", "antigravity", "cloudflare"):
                self.preferred_provider = pref
            if data.get("day") == _local_day() and isinstance(data.get("entries"), dict):
                self.day = data["day"]
                self.entries = data["entries"]
        except Exception:
            pass

    def _save(self) -> None:
        payload = {
            "day": self.day,
            "dailyTokenBudget": self.daily_budget,
            "preferredProvider": self.preferred_provider,
            "entries": self.entries,
        }
        tmp = self.file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.file)

    def record(self, key: str, input_tokens: int = 0, output_tokens: int = 0, requests: int = 1, drawings: int = 0, estimated: bool = False) -> None:
        with _LOCK:
            self._ensure_day()
            prev = self.entries.get(key) or {
                "inputTokens": 0, "outputTokens": 0, "totalTokens": 0,
                "requests": 0, "drawings": 0, "estimated": False, "updatedAt": 0,
            }
            in_tok = max(0, int(input_tokens))
            out_tok = max(0, int(output_tokens))
            tot_tok = in_tok + out_tok
            self.entries[key] = {
                "inputTokens": prev["inputTokens"] + in_tok,
                "outputTokens": prev["outputTokens"] + out_tok,
                "totalTokens": prev["totalTokens"] + tot_tok,
                "requests": prev["requests"] + max(0, int(requests)),
                "drawings": prev.get("drawings", 0) + max(0, int(drawings)),
                "estimated": bool(prev["estimated"] or estimated),
                "updatedAt": int(time.time() * 1000),
            }
            self._save()

    def record_cloudflare(self) -> None:
        self.record("cloudflare", requests=1, drawings=1)

    def configure(self, preferred_provider: Optional[str] = None, daily_budget: Optional[int] = None, reset_today: bool = False) -> None:
        with _LOCK:
            self._ensure_day()
            if preferred_provider in ("auto", "codex", "claude", "antigravity", "cloudflare"):
                self.preferred_provider = preferred_provider
            if daily_budget is not None:
                budget = int(daily_budget)
                if 50_000 <= budget <= 5_000_000:
                    self.daily_budget = budget
            if reset_today:
                self.day = _local_day()
                self.entries = {}
            self._save()

    def get_antigravity_quota(self, force: bool = False) -> Optional[Dict[str, Any]]:
        exe = find_cli("antigravity")
        if not exe:
            return None
        now = time.time()
        if not force and self._agy_cache is not None and (now - self._agy_cache_at) < 30.0:
            return self._agy_cache
        try:
            res = subprocess.run(
                _cmd_for(exe, ["usage", "--json"]),
                env=_clean_env(),
                cwd=str(Path.home()),
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=_CREATE_NO_WINDOW,
            )
            parsed = json.loads(res.stdout or "{}")
            groups = parsed.get("command", {}).get("data", {}).get("groups")
            if isinstance(groups, list):
                self._agy_cache = {"groups": groups, "fetchedAt": int(now * 1000)}
                self._agy_cache_at = now
                return self._agy_cache
        except Exception:
            pass
        return self._agy_cache

    def session_statuses(self, refresh: bool = False) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}

        # Codex
        codex_exe = find_cli("codex")
        codex_connected = False
        codex_detail = "CLI not installed"
        if codex_exe:
            try:
                res = subprocess.run(
                    _cmd_for(codex_exe, ["login", "status"]),
                    env=_clean_env(),
                    cwd=str(Path.home()),
                    capture_output=True,
                    text=True,
                    timeout=8,
                    creationflags=_CREATE_NO_WINDOW,
                )
                combined = f"{res.stdout}\n{res.stderr}".strip()
                codex_connected = "logged in" in combined.lower()
                codex_detail = "ChatGPT subscription" if codex_connected else "Signed out · click Sign in"
            except Exception:
                codex_detail = "Status unavailable"
        out["codex"] = {
            "id": "codex",
            "label": "Codex",
            "installed": bool(codex_exe),
            "connected": codex_connected,
            "detail": codex_detail,
        }

        # Claude Code
        claude_exe = find_cli("claude")
        claude_connected = False
        claude_detail = "CLI not installed"
        if claude_exe:
            try:
                res = subprocess.run(
                    _cmd_for(claude_exe, ["auth", "status", "--json"]),
                    env=_clean_env(),
                    cwd=str(Path.home()),
                    capture_output=True,
                    text=True,
                    timeout=8,
                    creationflags=_CREATE_NO_WINDOW,
                )
                data = json.loads(res.stdout or "{}")
                claude_connected = bool(data.get("loggedIn"))
                if claude_connected:
                    tier = str(data.get("subscriptionType") or data.get("authMethod") or "Pro").title()
                    claude_detail = f"Claude {tier}"
                else:
                    claude_detail = "Signed out · click Sign in"
            except Exception:
                claude_detail = "Status unavailable"
        out["claude"] = {
            "id": "claude",
            "label": "Claude Code",
            "installed": bool(claude_exe),
            "connected": claude_connected,
            "detail": claude_detail,
        }

        # Antigravity
        agy_exe = find_cli("antigravity")
        agy_quota = self.get_antigravity_quota(force=refresh) if agy_exe else None
        agy_connected = bool(agy_exe and agy_quota and agy_quota.get("groups"))
        agy_detail = "Google CLI session" if agy_connected else ("Signed out · click Sign in" if agy_exe else "CLI not installed")
        out["antigravity"] = {
            "id": "antigravity",
            "label": "Antigravity",
            "installed": bool(agy_exe),
            "connected": agy_connected,
            "detail": agy_detail,
            "quota": agy_quota,
        }
        return out

    def _build_token_item(self, item_id: str, label: str, sublabel: str, key: str, connected: bool) -> Dict[str, Any]:
        entry = self.entries.get(key) or {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0, "requests": 0, "estimated": False}
        total = int(entry["totalTokens"])
        reqs = int(entry["requests"])
        pct = min(100, round((total / max(1, self.daily_budget)) * 100))
        tone = "hot" if pct >= 90 else ("warm" if pct >= 65 else "calm")
        tok_txt = f"{'~' if entry.get('estimated') and total > 0 else ''}{_compact_tokens(total)} tok"
        req_txt = f"{reqs} {'req' if reqs == 1 else 'reqs'}"

        if not connected and total == 0:
            summary = "Not signed in"
        elif reqs == 0:
            summary = "0 tok · 0 reqs today"
        else:
            summary = f"{tok_txt} · {req_txt} ({pct}% of {_compact_tokens(self.daily_budget)})"

        detail = (
            f"{_compact_tokens(entry['inputTokens'])} in / {_compact_tokens(entry['outputTokens'])} out · {req_txt}"
            if reqs > 0
            else ("Ready for Describe / SVG generation" if connected else "Connect session above to use")
        )
        return {
            "id": item_id,
            "label": label,
            "sublabel": sublabel,
            "connected": connected,
            "percent": pct,
            "tone": tone,
            "summary": summary,
            "detail": detail,
        }

    def snapshot(self, refresh: bool = False, cloudflare_configured: bool = False) -> Dict[str, Any]:
        with _LOCK:
            self._ensure_day()
            sessions = self.session_statuses(refresh=refresh)
            now_ms = time.time() * 1000.0
            consumption: List[Dict[str, Any]] = []

            consumption.append(self._build_token_item(
                "codex", "Codex · ChatGPT", sessions["codex"]["detail"], "codex", sessions["codex"]["connected"]
            ))
            consumption.append(self._build_token_item(
                "claude", "Claude · Pro", sessions["claude"]["detail"], "claude", sessions["claude"]["connected"]
            ))

            agy_entry = self.entries.get("antigravity") or {"totalTokens": 0, "requests": 0}
            agy_quota = sessions["antigravity"].get("quota")
            if sessions["antigravity"]["connected"] and agy_quota and agy_quota.get("groups"):
                for group in agy_quota["groups"]:
                    buckets = group.get("buckets") or []
                    weekly = next((b for b in buckets if b.get("window") == "weekly" or "weekly" in str(b.get("id", "")).lower()), None)
                    five_h = next((b for b in buckets if b.get("window") == "5h" or "5h" in str(b.get("id", "")).lower()), None)
                    active_b = [b for b in buckets if not b.get("disabled") and isinstance(b.get("remaining_fraction"), (int, float))]
                    min_rem = min((max(0.0, min(1.0, float(b["remaining_fraction"]))) for b in active_b), default=0.0)
                    pct = max(0, min(100, round((1.0 - min_rem) * 100)))
                    exhausted = any(float(b["remaining_fraction"]) <= 0 for b in active_b)
                    w_pct = round(max(0.0, min(1.0, float(weekly["remaining_fraction"]))) * 100) if weekly and isinstance(weekly.get("remaining_fraction"), (int, float)) else None
                    f_pct = round(max(0.0, min(1.0, float(five_h["remaining_fraction"]))) * 100) if five_h and not five_h.get("disabled") and isinstance(five_h.get("remaining_fraction"), (int, float)) else None
                    w_reset = _parse_iso_ms(weekly.get("reset_time")) if weekly else None
                    f_reset = _parse_iso_ms(five_h.get("reset_time")) if five_h else None

                    parts = []
                    if f_pct is not None:
                        parts.append(f"5h {f_pct}% left")
                    if w_pct is not None:
                        parts.append(f"Weekly {w_pct}% left")
                    summary = f"Weekly 0% left · {_format_reset_short(w_reset, now_ms)}".strip(" ·") if (exhausted and w_pct == 0) else (" · ".join(parts) or f"{100 - pct}% left")

                    detail_parts = []
                    if f_pct is not None:
                        r = _format_reset_short(f_reset, now_ms)
                        detail_parts.append(f"5h: {f_pct}% left" + (f" ({r})" if r else ""))
                    if w_pct is not None:
                        r = _format_reset_short(w_reset, now_ms)
                        detail_parts.append(f"Weekly: {w_pct}% left" + (f" ({r})" if r else ""))
                    if agy_entry["requests"] > 0:
                        detail_parts.append(f"AIRA today: ~{_compact_tokens(agy_entry['totalTokens'])} tok · {agy_entry['requests']} reqs")

                    name = str(group.get("name") or "Models")
                    consumption.append({
                        "id": f"antigravity:{name.lower().replace(' ', '-')}",
                        "label": f"Antigravity · {name}",
                        "sublabel": "Google CLI quota",
                        "connected": True,
                        "percent": pct,
                        "tone": "hot" if (exhausted or pct >= 90) else ("warm" if pct >= 65 else "calm"),
                        "summary": summary,
                        "detail": " · ".join(detail_parts) or "Live CLI quota",
                    })
            else:
                consumption.append(self._build_token_item(
                    "antigravity", "Antigravity", sessions["antigravity"]["detail"], "antigravity", sessions["antigravity"]["connected"]
                ))

            cf_entry = self.entries.get("cloudflare") or {"drawings": 0, "requests": 0}
            cf_draws = int(cf_entry.get("drawings", cf_entry.get("requests", 0)))
            cf_pct = min(100, round((cf_draws / 90.0) * 100))
            consumption.append({
                "id": "cloudflare",
                "label": "Cloudflare · Workers AI",
                "sublabel": "FLUX.2 [klein] · ~90/day free",
                "connected": cloudflare_configured,
                "percent": cf_pct,
                "tone": "hot" if cf_pct >= 90 else ("warm" if cf_pct >= 65 else "calm"),
                "summary": f"{cf_draws} / ~90 drawings today" if cloudflare_configured else "Optional API key",
                "detail": "Resets 00:00 UTC · API token in Settings" if cloudflare_configured else "Use sessions above for zero-API drawing",
            })

            return {
                "day": self.day,
                "dailyTokenBudget": self.daily_budget,
                "preferredProvider": self.preferred_provider,
                "sessions": {k: {sk: sv for sk, sv in v.items() if sk != "quota"} for k, v in sessions.items()},
                "consumption": consumption,
            }


USAGE = UsageStore()


def launch_login(provider: str) -> Dict[str, Any]:
    exe = find_cli(provider)
    if not exe:
        raise FileNotFoundError(f"{provider} CLI was not found on this computer.")
    args_map = {
        "codex": ["login"],
        "claude": ["auth", "login"],
        "antigravity": ["acp", "--login"],
    }
    args = args_map.get(provider)
    if not args:
        raise ValueError(f"Unsupported session provider: {provider}")
    subprocess.Popen(
        _cmd_for(exe, args),
        env=_clean_env(),
        cwd=str(Path.home()),
        creationflags=_CREATE_NEW_CONSOLE,
    )
    return {"ok": True, "provider": provider, "message": f"Opened {provider} sign-in terminal. Complete login there, then click Refresh."}


# --------------------------------------------------------------------------- #
# Session-powered SVG generation & plotter path tessellation
# --------------------------------------------------------------------------- #
_SVG_PROMPT = (
    "Output ONLY valid SVG XML (no markdown code fences, no explanation) with viewBox=\"0 0 512 512\" "
    "for a mechanical pen plotter drawing of: {subject}.\n"
    "Rules:\n"
    "- Center the drawing inside x=48..464, y=48..464.\n"
    "- Use crisp continuous contours and recognizable interior details using <path>, <circle>, <ellipse>, <rect>, <polyline>, or <line> elements.\n"
    "- Every drawable element MUST use fill=\"none\" stroke=\"#000000\" stroke-width=\"2\" (no solid fills, no gradients, no text elements, no border frame).\n"
    "- Keep total paths/shapes clean (around 12 to 85 elements) so a pen arm plots smoothly."
)


def _pick_session_provider(preferred: str = "auto") -> str:
    statuses = USAGE.session_statuses(refresh=False)
    if preferred in ("codex", "claude", "antigravity"):
        if not statuses[preferred]["connected"]:
            raise RuntimeError(f"{statuses[preferred]['label']} is not signed in. Open Settings → AI Sessions to connect.")
        return preferred
    # Auto order: prefer connected Codex -> Claude -> Antigravity (with remaining quota)
    if statuses["codex"]["connected"]:
        return "codex"
    if statuses["claude"]["connected"]:
        return "claude"
    if statuses["antigravity"]["connected"]:
        return "antigravity"
    raise RuntimeError("No AI session is signed in and Cloudflare API key is not configured. Open Settings → AI Sessions.")


def generate_svg_drawing(subject: str, provider: str = "auto") -> Dict[str, Any]:
    clean_subject = " ".join(str(subject or "").split())[:280]
    if not clean_subject:
        raise ValueError("Describe what to draw first.")
    chosen = _pick_session_provider(provider)
    exe = find_cli(chosen)
    if not exe:
        raise RuntimeError(f"{chosen} CLI is not installed.")

    prompt = _SVG_PROMPT.format(subject=clean_subject)
    t0 = time.time()
    in_tok = max(1, len(prompt) // 4)
    out_tok = 0
    svg_raw = ""

    if chosen == "antigravity":
        res = subprocess.run(
            _cmd_for(exe, ["-p", "--output-format", "json", "--sandbox", "--disable-slash-commands", prompt]),
            env=_clean_env(),
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=90,
            creationflags=_CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            raise RuntimeError((res.stderr or res.stdout or "Antigravity failed to generate drawing.")[:300])
        data = json.loads(res.stdout)
        svg_raw = str(data.get("response") or data.get("text") or "")
        u = data.get("usage") or {}
        in_tok = int(u.get("input_tokens") or in_tok)
        out_tok = int(u.get("output_tokens") or max(1, len(svg_raw) // 4))
    elif chosen == "claude":
        res = subprocess.run(
            _cmd_for(exe, ["-p", "--output-format", "json", "--tools", "", prompt]),
            env=_clean_env(),
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=90,
            creationflags=_CREATE_NO_WINDOW,
        )
        if res.returncode != 0:
            raise RuntimeError((res.stderr or res.stdout or "Claude Code failed to generate drawing.")[:300])
        data = json.loads(res.stdout)
        svg_raw = str(data.get("result") or data.get("text") or "")
        u = data.get("usage") or {}
        in_tok = int(u.get("input_tokens") or in_tok)
        out_tok = int(u.get("output_tokens") or max(1, len(svg_raw) // 4))
    elif chosen == "codex":
        with tempfile.TemporaryDirectory(prefix="aira-codex-") as tmp:
            out_file = Path(tmp) / "svg_out.txt"
            res = subprocess.run(
                _cmd_for(exe, ["exec", "-s", "read-only", "--ephemeral", "--skip-git-repo-check", "--json", "-o", str(out_file), "-"]),
                input=prompt,
                env=_clean_env(),
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=110,
                creationflags=_CREATE_NO_WINDOW,
            )
            if out_file.is_file():
                svg_raw = out_file.read_text(encoding="utf-8", errors="ignore")
            for line in (res.stdout or "").splitlines():
                try:
                    ev = json.loads(line)
                    if isinstance(ev, dict) and isinstance(ev.get("usage"), dict):
                        u = ev["usage"]
                        in_tok = int(u.get("input_tokens") or in_tok)
                        out_tok = int(u.get("output_tokens") or out_tok)
                except Exception:
                    continue
            if not svg_raw and res.returncode != 0:
                raise RuntimeError((res.stderr or res.stdout or "Codex failed to generate drawing.")[:300])
            if out_tok == 0:
                out_tok = max(1, len(svg_raw) // 4)

    USAGE.record(chosen, input_tokens=in_tok, output_tokens=out_tok, requests=1, drawings=1, estimated=(out_tok == max(1, len(svg_raw) // 4)))

    strokes, line_image = svg_to_plotter_strokes(svg_raw, size=1024)
    if not strokes:
        raise RuntimeError(f"{chosen} did not return valid SVG contours. Try again or rephrase the subject.")

    page = cv2.cvtColor(line_image, cv2.COLOR_GRAY2RGB)
    return {
        "strokes": strokes,
        "size": 1024,
        "line_image": line_image,
        "page": page,
        "info": {
            "engine": f"session-{chosen}",
            "provider": chosen,
            "subject": clean_subject,
            "stroke_count": len(strokes),
            "timings": {"total": round(time.time() - t0, 2)},
        },
    }


def _parse_transform(raw: str) -> np.ndarray:
    m = np.eye(3, dtype=np.float64)
    if not raw:
        return m
    for fn, args_str in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", raw):
        vals = [float(v) for v in re.findall(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", args_str)]
        t = np.eye(3, dtype=np.float64)
        name = fn.lower()
        if name == "translate" and vals:
            t[0, 2] = vals[0]
            t[1, 2] = vals[1] if len(vals) > 1 else 0.0
        elif name == "scale" and vals:
            t[0, 0] = vals[0]
            t[1, 1] = vals[1] if len(vals) > 1 else vals[0]
        elif name == "rotate" and vals:
            rad = math.radians(vals[0])
            c, s = math.cos(rad), math.sin(rad)
            if len(vals) >= 3:
                cx, cy = vals[1], vals[2]
                t = np.array([[c, -s, cx - c * cx + s * cy], [s, c, cy - s * cx - c * cy], [0, 0, 1]], dtype=np.float64)
            else:
                t = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)
        elif name == "matrix" and len(vals) >= 6:
            a, b, c, d, e, f = vals[:6]
            t = np.array([[a, c, e], [b, d, f], [0, 0, 1]], dtype=np.float64)
        m = m @ t
    return m


def _apply_matrix(pts: List[Tuple[float, float]], mat: np.ndarray) -> np.ndarray:
    arr = np.asarray(pts, dtype=np.float64)
    hom = np.column_stack([arr, np.ones(len(arr), dtype=np.float64)])
    out = (mat @ hom.T).T[:, :2]
    return out


_PATH_TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")


def _tessellate_path(d: str) -> List[List[Tuple[float, float]]]:
    tokens = _PATH_TOKEN_RE.findall(d or "")
    strokes: List[List[Tuple[float, float]]] = []
    cur: List[Tuple[float, float]] = []
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    last_ctrl: Optional[Tuple[float, float]] = None
    last_cmd = ""
    i = 0

    def is_num(idx: int) -> bool:
        return idx < len(tokens) and not tokens[idx].isalpha()

    def num() -> float:
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    def finish_cur() -> None:
        nonlocal cur
        if len(cur) >= 2:
            strokes.append(cur)
        cur = []

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        else:
            cmd = "L" if last_cmd == "M" else ("l" if last_cmd == "m" else last_cmd)
        if not cmd:
            break

        if cmd in ("M", "m"):
            first = True
            while is_num(i):
                x, y = num(), num()
                if cmd == "m":
                    x += cx
                    y += cy
                if first:
                    finish_cur()
                    cx, cy = x, y
                    sx, sy = x, y
                    cur = [(cx, cy)]
                    first = False
                else:
                    cx, cy = x, y
                    cur.append((cx, cy))
            last_ctrl = None
        elif cmd in ("L", "l"):
            while is_num(i):
                x, y = num(), num()
                if cmd == "l":
                    x += cx
                    y += cy
                cx, cy = x, y
                cur.append((cx, cy))
            last_ctrl = None
        elif cmd in ("H", "h"):
            while is_num(i):
                x = num() + (cx if cmd == "h" else 0.0)
                cx = x
                cur.append((cx, cy))
            last_ctrl = None
        elif cmd in ("V", "v"):
            while is_num(i):
                y = num() + (cy if cmd == "v" else 0.0)
                cy = y
                cur.append((cx, cy))
            last_ctrl = None
        elif cmd in ("C", "c"):
            while is_num(i):
                x1, y1, x2, y2, x3, y3 = num(), num(), num(), num(), num(), num()
                if cmd == "c":
                    x1 += cx; y1 += cy; x2 += cx; y2 += cy; x3 += cx; y3 += cy
                p0x, p0y = cx, cy
                for s in range(1, 13):
                    t = s / 12.0
                    u = 1.0 - t
                    px = u**3 * p0x + 3 * u**2 * t * x1 + 3 * u * t**2 * x2 + t**3 * x3
                    py = u**3 * p0y + 3 * u**2 * t * y1 + 3 * u * t**2 * y2 + t**3 * y3
                    cur.append((px, py))
                last_ctrl = (x2, y2)
                cx, cy = x3, y3
        elif cmd in ("S", "s"):
            while is_num(i):
                x2, y2, x3, y3 = num(), num(), num(), num()
                if cmd == "s":
                    x2 += cx; y2 += cy; x3 += cx; y3 += cy
                if last_cmd in ("C", "c", "S", "s") and last_ctrl is not None:
                    x1, y1 = 2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]
                else:
                    x1, y1 = cx, cy
                p0x, p0y = cx, cy
                for s in range(1, 13):
                    t = s / 12.0
                    u = 1.0 - t
                    px = u**3 * p0x + 3 * u**2 * t * x1 + 3 * u * t**2 * x2 + t**3 * x3
                    py = u**3 * p0y + 3 * u**2 * t * y1 + 3 * u * t**2 * y2 + t**3 * y3
                    cur.append((px, py))
                last_ctrl = (x2, y2)
                cx, cy = x3, y3
        elif cmd in ("Q", "q"):
            while is_num(i):
                x1, y1, x2, y2 = num(), num(), num(), num()
                if cmd == "q":
                    x1 += cx; y1 += cy; x2 += cx; y2 += cy
                p0x, p0y = cx, cy
                for s in range(1, 11):
                    t = s / 10.0
                    u = 1.0 - t
                    px = u**2 * p0x + 2 * u * t * x1 + t**2 * x2
                    py = u**2 * p0y + 2 * u * t * y1 + t**2 * y2
                    cur.append((px, py))
                last_ctrl = (x1, y1)
                cx, cy = x2, y2
        elif cmd in ("T", "t"):
            while is_num(i):
                x2, y2 = num(), num()
                if cmd == "t":
                    x2 += cx; y2 += cy
                if last_cmd in ("Q", "q", "T", "t") and last_ctrl is not None:
                    x1, y1 = 2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]
                else:
                    x1, y1 = cx, cy
                p0x, p0y = cx, cy
                for s in range(1, 11):
                    t = s / 10.0
                    u = 1.0 - t
                    px = u**2 * p0x + 2 * u * t * x1 + t**2 * x2
                    py = u**2 * p0y + 2 * u * t * y1 + t**2 * y2
                    cur.append((px, py))
                last_ctrl = (x1, y1)
                cx, cy = x2, y2
        elif cmd in ("A", "a"):
            while is_num(i):
                rx, ry, xrot, large_arc, sweep, x, y = num(), num(), num(), num(), num(), num(), num()
                if cmd == "a":
                    x += cx; y += cy
                pts = _arc_points(cx, cy, rx, ry, xrot, bool(large_arc), bool(sweep), x, y)
                cur.extend(pts)
                cx, cy = x, y
            last_ctrl = None
        elif cmd in ("Z", "z"):
            if cur and (cur[-1][0] != sx or cur[-1][1] != sy):
                cur.append((sx, sy))
            cx, cy = sx, sy
            finish_cur()
            last_ctrl = None
        last_cmd = cmd

    finish_cur()
    return strokes


def _arc_points(x1: float, y1: float, rx: float, ry: float, phi_deg: float, f_a: bool, f_s: bool, x2: float, y2: float) -> List[Tuple[float, float]]:
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [(x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi_deg % 360.0)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx + sp * dy
    y1p = -sp * dx + cp * dy
    lam = (x1p / rx) ** 2 + (y1p / ry) ** 2
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = max(0.0, (rx * ry) ** 2 - (rx * y1p) ** 2 - (ry * x1p) ** 2)
    den = (rx * y1p) ** 2 + (ry * x1p) ** 2
    fac = math.sqrt(num / den) if den > 1e-12 else 0.0
    if f_a == f_s:
        fac = -fac
    cxp = fac * (rx * y1p / ry)
    cyp = fac * (-ry * x1p / rx)
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0

    def vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        ang = math.acos(max(-1.0, min(1.0, dot / mag))) if mag > 1e-12 else 0.0
        return -ang if (ux * vy - uy * vx) < 0 else ang

    theta1 = vec_angle(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dtheta = vec_angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not f_s and dtheta > 0:
        dtheta -= 2 * math.pi
    elif f_s and dtheta < 0:
        dtheta += 2 * math.pi

    steps = max(6, int(abs(dtheta) / (math.pi / 14)) + 1)
    pts: List[Tuple[float, float]] = []
    for k in range(1, steps + 1):
        th = theta1 + dtheta * (k / steps)
        px = cp * (rx * math.cos(th)) - sp * (ry * math.sin(th)) + cx
        py = sp * (rx * math.cos(th)) + cp * (ry * math.sin(th)) + cy
        pts.append((px, py))
    return pts


def svg_to_plotter_strokes(svg_text: str, size: int = 1024) -> Tuple[List[np.ndarray], np.ndarray]:
    match = re.search(r"<svg\b[\s\S]*?</svg>", svg_text or "", re.IGNORECASE)
    if not match:
        return [], np.full((size, size), 255, np.uint8)
    raw_svg = match.group(0)
    root = ET.fromstring(raw_svg)

    vb = root.attrib.get("viewBox", "")
    vb_nums = [float(v) for v in re.findall(r"[-+]?(?:\d*\.\d+|\d+)", vb)]
    if len(vb_nums) >= 4 and vb_nums[2] > 0 and vb_nums[3] > 0:
        vx, vy, vw, vh = vb_nums[:4]
    else:
        vx, vy = 0.0, 0.0
        vw = float(re.sub(r"[^\d.]", "", root.attrib.get("width", "512")) or 512)
        vh = float(re.sub(r"[^\d.]", "", root.attrib.get("height", "512")) or 512)

    raw_strokes: List[np.ndarray] = []

    def walk(node: ET.Element, parent_mat: np.ndarray) -> None:
        mat = parent_mat @ _parse_transform(node.attrib.get("transform", ""))
        tag = node.tag.split("}")[-1].lower()
        if tag == "path":
            for pts in _tessellate_path(node.attrib.get("d", "")):
                raw_strokes.append(_apply_matrix(pts, mat))
        elif tag in ("polyline", "polygon"):
            nums = [float(v) for v in re.findall(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?", node.attrib.get("points", ""))]
            pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            if tag == "polygon" and len(pts) >= 2:
                pts.append(pts[0])
            if len(pts) >= 2:
                raw_strokes.append(_apply_matrix(pts, mat))
        elif tag == "line":
            x1, y1 = float(node.attrib.get("x1", 0)), float(node.attrib.get("y1", 0))
            x2, y2 = float(node.attrib.get("x2", 0)), float(node.attrib.get("y2", 0))
            raw_strokes.append(_apply_matrix([(x1, y1), (x2, y2)], mat))
        elif tag == "rect":
            x, y = float(node.attrib.get("x", 0)), float(node.attrib.get("y", 0))
            w, h = float(node.attrib.get("width", 0)), float(node.attrib.get("height", 0))
            if w > 0 and h > 0:
                raw_strokes.append(_apply_matrix([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], mat))
        elif tag in ("circle", "ellipse"):
            cx = float(node.attrib.get("cx", 0))
            cy = float(node.attrib.get("cy", 0))
            rx = float(node.attrib.get("rx", node.attrib.get("r", 0)))
            ry = float(node.attrib.get("ry", node.attrib.get("r", 0)))
            if rx > 0 and ry > 0:
                pts = [(cx + rx * math.cos(2 * math.pi * k / 40), cy + ry * math.sin(2 * math.pi * k / 40)) for k in range(41)]
                raw_strokes.append(_apply_matrix(pts, mat))

        for child in node:
            walk(child, mat)

    walk(root, np.eye(3, dtype=np.float64))

    if not raw_strokes:
        return [], np.full((size, size), 255, np.uint8)

    scale = min((size - 64) / max(1.0, vw), (size - 64) / max(1.0, vh))
    ox = (size - vw * scale) / 2.0 - vx * scale
    oy = (size - vh * scale) / 2.0 - vy * scale

    scaled: List[np.ndarray] = []
    line_img = np.full((size, size), 255, np.uint8)
    for st in raw_strokes[:140]:
        if len(st) < 2:
            continue
        pts = np.column_stack([st[:, 0] * scale + ox, st[:, 1] * scale + oy])
        scaled.append(pts)
        cv2.polylines(line_img, [np.round(pts).astype(np.int32)], False, 0, thickness=3, lineType=cv2.LINE_AA)

    return scaled, line_img
