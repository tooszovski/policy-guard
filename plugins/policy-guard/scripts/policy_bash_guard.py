import json
import re
import sys

MAX_INPUT = 1000000
MAX_COMMAND = 100000

RULES = [
    (
        "oauth-token-literal",
        re.compile(r"sk-ant-oat\d{2}-[A-Za-z0-9_\-]{16,}"),
        "Policy guard [oauth-token-literal]: The command contains a literal Claude subscription OAuth token. Use a subscription token only with the unmodified Claude Code binary and only for your own work. Compliant option: remove the token from the command. For a script or a product, use a Claude Console API key.",
    ),
    (
        "oauth-token-to-http-client",
        re.compile(r"\b(curl|wget|http|https|xh|nc|ncat)\b[^\n;|&]*\$\{?CLAUDE_CODE_OAUTH_TOKEN\b", re.I),
        "Policy guard [oauth-token-to-http-client]: The command sends CLAUDE_CODE_OAUTH_TOKEN to an HTTP client. A subscription token is not permitted outside the unmodified Claude Code binary. Compliant option: call the API with a Claude Console API key, or run the unmodified claude CLI.",
    ),
    (
        "direct-api-bearer",
        re.compile(r"\A(?=.*\bapi\.anthropic\.com\b)(?=.*\bauthorization:\s*bearer\b)", re.I | re.S),
        "Policy guard [direct-api-bearer]: The command calls api.anthropic.com with a Bearer token. A direct API call with a subscription token is not permitted. Compliant option: use the x-api-key header with a Claude Console API key.",
    ),
    (
        "credential-file-access",
        re.compile(r"(?<![\w-])\.credentials\.json\b"),
        "Policy guard [credential-file-access]: The command touches the Claude Code credentials file. Do not read, copy or move stored Claude logins. Compliant option: each person signs in with /login in the unmodified Claude Code binary.",
    ),
    (
        "keychain-credential-read",
        re.compile(r"\bsecurity\s+(find-generic-password|find-internet-password|dump-keychain)\b[^\n]*\bclaude", re.I),
        "Policy guard [keychain-credential-read]: The command reads a Claude entry from the macOS Keychain. Do not extract stored Claude logins. Compliant option: each person signs in with /login in the unmodified Claude Code binary.",
    ),
    (
        "claude-ai-session-api",
        re.compile(r"\A(?=.*\bclaude\.ai/api/)(?=.*(\bcookie\b|\s-b\s|sessionKey))", re.I | re.S),
        "Policy guard [claude-ai-session-api]: The command calls the claude.ai web API with a session cookie. Do not collect or use Claude.ai session tokens in scripts. Compliant option: use the Claude API with a Claude Console API key.",
    ),
    (
        "binary-tamper",
        re.compile(r"\b(sed\s+(-[a-z]*i|--in-place)|perl\s+-[a-z]*i|patch|bspatch|codesign\s+--remove-signature|install_name_tool)\b[^\n]*(@anthropic-ai/claude-code|claude-code/cli\.js|\.local/share/claude/versions/|\.local/bin/claude(?![\w-]))", re.I),
        "Policy guard [binary-tamper]: The command changes the files of the Claude Code program. Claude Code must run as published by Anthropic, with all its sign-in methods. Compliant option: reinstall the official release and change behavior only through settings.",
    ),
    (
        "account-rotation-loop",
        re.compile(r"\b(for|while|until)\b.*\bdo\b.*\b(CLAUDE_CONFIG_DIR|CLAUDE_CODE_OAUTH_TOKEN)=", re.S),
        "Policy guard [account-rotation-loop]: The command runs a loop that switches Claude accounts or tokens. Do not rotate subscriptions to get around usage limits. Compliant option: use one login for each person, or a Claude Console API key for automation.",
    ),
    (
        "setup-token",
        re.compile(r"\bclaude\s+setup-token\b"),
        "Policy guard [setup-token]: The command creates a long-lived subscription OAuth token. Use this token only with the unmodified Claude Code binary and only for your own work. Do not share it and do not put it in a token pool. Compliant option: for a product or a shared service, use a Claude Console API key.",
    ),
]


def decide(raw):
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("hook_event_name") != "PreToolUse" or data.get("tool_name") != "Bash":
        return None
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str):
        return None
    command = command[:MAX_COMMAND]
    matched = [(rule_id, reason) for rule_id, pattern, reason in RULES if pattern.search(command)]
    if not matched:
        return None
    reason = matched[0][1]
    if len(matched) > 1:
        reason += " Also matched: " + ", ".join(rule_id for rule_id, _ in matched[1:]) + "."
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }
    }


def main():
    try:
        raw = sys.stdin.read(MAX_INPUT)
        result = decide(raw)
        if result is not None:
            sys.stdout.write(json.dumps(result, separators=(",", ":")) + "\n")
            sys.stdout.flush()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
