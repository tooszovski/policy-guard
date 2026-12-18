import json
import os
import sys
import tempfile
import time

MAX_INPUT = 1000000
CATEGORIES = ("rate_limit", "account_on_hold", "authentication_failed", "oauth_org_not_allowed")
MANUAL = CATEGORIES[1:]


def marker_path():
    path = os.environ.get("GUARDED_HEADLESS_BREAKER_FILE", "")
    if path:
        return path
    state = os.environ.get("XDG_STATE_HOME", "") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(state, "guarded-headless", "breaker.json")


def has_manual_marker(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("category") in MANUAL


def write_marker(path, category):
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory, prefix=".breaker-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"category": category, "time": int(time.time())}, f)
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def main():
    try:
        data = json.loads(sys.stdin.read(MAX_INPUT))
        if not isinstance(data, dict):
            return
        category = data.get("error")
        if not isinstance(category, str) or category not in CATEGORIES:
            return
        path = marker_path()
        if category == "rate_limit" and has_manual_marker(path):
            return
        write_marker(path, category)
    except BaseException:
        return


if __name__ == "__main__":
    main()
    sys.exit(0)
