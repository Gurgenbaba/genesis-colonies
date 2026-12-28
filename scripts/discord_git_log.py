"""One German line per merge into main and per deploy, for the Discord git log (GC-DISCORD-LOGS-001).

Runs in .github/workflows/discord-git-log.yml. Uses the pull request title and never a commit message.
Always exits with 0, because a red run on main could hold back a deploy. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from game.discord_text import NO_PINGS, SUPPRESS_EMBEDS, plain  # noqa: E402

# Railway environments that are worth a line, with the name shown in Discord.
UNIVERSES = {"Genesis-Colonies / production": "Beta", "Genesis-Colonies-U2 / production": "UNI 1"}
FAILED = ("failure", "error")
USER_AGENT = "Genesis-Colonies/1.0 (+https://www.genesis-colonies.de)"

PRIVATE = re.compile(
    r"\S+@\S+\.\S+"  # mail address
    r"|\b\w+://\S+"  # link
    r"|\b(?:\d{1,3}\.){3}\d{1,3}\b"  # IP address
    r"|\b(?:gh[a-z]_|github_pat_|sk[-_]|xox)[\w-]+"  # token by its beginning
    r"|(?=[\w.-]*\d)[\w.-]{24,}"  # anything long with a digit
)


def _http(url: str, *, token: str = "", payload: Optional[Dict[str, Any]] = None) -> Any:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read() or b"null")


def clean_title(title: object) -> str:
    text = re.sub(r"\s*\((?:GC-[\w-]+[,\s]*)+\)\s*$", "", str(title or ""))  # internal ticket number
    return plain(PRIVATE.sub("[…]", text), 150)


def find_pull(api: str, token: str, sha: str, message: str = "") -> Optional[Dict[str, Any]]:
    merged = re.match(r"Merge pull request #(\d+) ", message) or re.search(r"\(#(\d+)\)$", message.split("\n")[0])
    if merged:
        try:
            pull = _http(f"{api}/pulls/{merged[1]}", token=token)
            if pull.get("merge_commit_sha") == sha:
                return pull
        except urllib.error.HTTPError:
            pass  # the number was an issue, not a pull request
    pulls = [pull for pull in _http(f"{api}/commits/{sha}/pulls", token=token) if pull.get("merged_at")]
    return pulls[0] if pulls else None


def describe(pull: Optional[Dict[str, Any]], repo_url: str, sha: str) -> str:
    if pull:
        return f"**{clean_title(pull['title'])}** · [#{int(pull['number'])}](<{repo_url}/pull/{int(pull['number'])}>)"
    return f"Stand [{sha[:7]}](<{repo_url}/commit/{sha}>)"


def push_line(event: Dict[str, Any], api: str, token: str) -> Optional[str]:
    if event.get("deleted") or not event.get("head_commit"):
        return None
    sha, repo_url = str(event["after"]), event["repository"]["html_url"]
    pull = find_pull(api, token, sha, str(event["head_commit"].get("message") or ""))
    if pull:
        return f"🔀 {describe(pull, repo_url, sha)} · von {plain(pull['user']['login'])}"
    count = len(event.get("commits") or [])
    changes = "1 Änderung" if count == 1 else f"{count} Änderungen"
    return f"🔀 {changes} direkt auf main · {describe(None, repo_url, sha)} · von {plain(event['sender']['login'])}"


def deploy_line(event: Dict[str, Any], api: str, token: str) -> Optional[str]:
    status, deployment = event["deployment_status"], event["deployment"]
    universe, state = UNIVERSES.get(deployment.get("environment")), status.get("state")
    if not universe or state not in ("success", *FAILED):
        return None
    # Railway repeats the same state for one deploy; only the first one gets a line.
    same = ("success",) if state == "success" else FAILED
    known = _http(f"{api}/deployments/{int(deployment['id'])}/statuses?per_page=100", token=token)
    if any(s["state"] in same and s["id"] < status["id"] for s in known):
        return None
    sha = str(deployment["sha"])
    what = describe(find_pull(api, token, sha), event["repository"]["html_url"], sha)
    if state == "success":
        return f"🚀 **{universe}** ist aktualisiert · {what}"
    return f"❌ Deploy auf **{universe}** fehlgeschlagen · {what}"


def main() -> int:
    webhook = os.environ.get("DISCORD_GIT_WEBHOOK_URL", "").strip()
    if not webhook:
        print("DISCORD_GIT_WEBHOOK_URL fehlt: nichts gesendet.")
        return 0
    step = "GitHub"
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        api = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}"
        build = {"push": push_line, "deployment_status": deploy_line}[os.environ["GITHUB_EVENT_NAME"]]
        line = build(event, api, os.environ.get("GITHUB_TOKEN", ""))
        if not line:
            print("Nichts zu melden.")
            return 0
        step = "Discord"
        _http(f"{webhook.split('?')[0]}?wait=true", payload={
            "content": line, "allowed_mentions": NO_PINGS, "flags": SUPPRESS_EMBEDS,
        })
        print("Gesendet.")
    except Exception as exc:  # the text of an exception could contain the webhook address
        reason = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else type(exc).__name__
        hint = " Der Webhook wurde in Discord entfernt." if step == "Discord" and reason == "HTTP 404" else ""
        print(f"::warning title=Discord-Git-Log::{step}: {reason}.{hint}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
