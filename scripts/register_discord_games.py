"""Register the slash commands of the Discord games on the one configured server.

Shows what would be sent; only --apply sends it. Reads DISCORD_CLIENT_ID, DISCORD_BOT_TOKEN
and DISCORD_GAMES_GUILD_ID from the environment. See docs/DISCORD_GAMES.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="send the commands to Discord")
    args = parser.parse_args()

    from game.config import _env_str
    from game.discord_interactions import command_definitions
    from game.discord_support import _discord_bot_request

    app_id, guild_id = _env_str("DISCORD_CLIENT_ID"), _env_str("DISCORD_GAMES_GUILD_ID")
    commands = command_definitions()
    if not args.apply:
        print(json.dumps(commands, indent=2))
        print("\nNothing sent. Run again with --apply.")
        return 0
    if not (app_id and guild_id):
        print("DISCORD_CLIENT_ID and DISCORD_GAMES_GUILD_ID are required.")
        return 1
    path = f"/applications/{app_id}/guilds/{guild_id}/commands"
    existing = {c["name"] for c in json.loads(_discord_bot_request("GET", path))}
    foreign = existing - {c["name"] for c in commands}
    if foreign:  # a bulk PUT would delete them
        print(f"Stopped: this app already has other commands here: {', '.join(sorted(foreign))}")
        return 1
    _discord_bot_request("PUT", path, commands)
    print(f"Registered {len(commands)} commands.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
