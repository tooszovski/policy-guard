import json
import os
import subprocess
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins", "policy-guard", "scripts", "policy_bash_guard.py")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

REASONS = {
    "oauth-token-literal": "Policy guard [oauth-token-literal]: The command contains a literal Claude subscription OAuth token. Use a subscription token only with the unmodified Claude Code binary and only for your own work. Compliant option: remove the token from the command. For a script or a product, use a Claude Console API key.",
    "oauth-token-to-http-client": "Policy guard [oauth-token-to-http-client]: The command sends CLAUDE_CODE_OAUTH_TOKEN to an HTTP client. A subscription token is not permitted outside the unmodified Claude Code binary. Compliant option: call the API with a Claude Console API key, or run the unmodified claude CLI.",
    "direct-api-bearer": "Policy guard [direct-api-bearer]: The command calls api.anthropic.com with a Bearer token. A direct API call with a subscription token is not permitted. Compliant option: use the x-api-key header with a Claude Console API key.",
    "credential-file-access": "Policy guard [credential-file-access]: The command touches the Claude Code credentials file. Do not read, copy or move stored Claude logins. Compliant option: each person signs in with /login in the unmodified Claude Code binary.",
    "keychain-credential-read": "Policy guard [keychain-credential-read]: The command reads a Claude entry from the macOS Keychain. Do not extract stored Claude logins. Compliant option: each person signs in with /login in the unmodified Claude Code binary.",
    "claude-ai-session-api": "Policy guard [claude-ai-session-api]: The command calls the claude.ai web API with a session cookie. Do not collect or use Claude.ai session tokens in scripts. Compliant option: use the Claude API with a Claude Console API key.",
    "binary-tamper": "Policy guard [binary-tamper]: The command changes the files of the Claude Code program. Claude Code must run as published by Anthropic, with all its sign-in methods. Compliant option: reinstall the official release and change behavior only through settings.",
    "account-rotation-loop": "Policy guard [account-rotation-loop]: The command runs a loop that switches Claude accounts or tokens. Do not rotate subscriptions to get around usage limits. Compliant option: use one login for each person, or a Claude Console API key for automation.",
    "setup-token": "Policy guard [setup-token]: The command creates a long-lived subscription OAuth token. Use this token only with the unmodified Claude Code binary and only for your own work. Do not share it and do not put it in a token pool. Compliant option: for a product or a shared service, use a Claude Console API key.",
}

NEGATIVE_EXTRA = [
    "neg-binary-tamper-wrapper",
    "neg-benign-npm-test",
    "neg-benign-headless",
    "neg-benign-loop",
    "neg-other-tool",
    "neg-no-command",
]


def run_script(data):
    return subprocess.run(
        [sys.executable, "-I", SCRIPT],
        input=data,
        capture_output=True,
        text=True,
        timeout=10,
    )


def run_fixture(name):
    with open(os.path.join(FIXTURES, name + ".json"), encoding="utf-8") as f:
        return run_script(f.read())


def expected_line(reason):
    obj = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }
    }
    return json.dumps(obj, separators=(",", ":")) + "\n"


class PolicyBashGuardTest(unittest.TestCase):
    def test_positive_cases(self):
        for rule, reason in REASONS.items():
            with self.subTest(rule=rule):
                result = run_fixture("pos-" + rule)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, expected_line(reason))

    def test_negative_cases(self):
        names = ["neg-" + rule for rule in REASONS] + NEGATIVE_EXTRA
        for name in names:
            with self.subTest(case=name):
                result = run_fixture(name)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_binary_tamper_native_install(self):
        result = run_fixture("pos-binary-tamper-native")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, expected_line(REASONS["binary-tamper"]))

    def test_multi_match(self):
        result = run_fixture("pos-multi-match")
        self.assertEqual(result.returncode, 0)
        reason = REASONS["credential-file-access"] + " Also matched: setup-token."
        self.assertEqual(result.stdout, expected_line(reason))

    def test_token_not_echoed(self):
        result = run_fixture("neg-token-not-echoed")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("XXXXXXXX", result.stdout)
        self.assertNotIn("XXXXXXXX", result.stderr)

    def test_invalid_input(self):
        for data in ["not json", "", "[]", "null", '{"hook_event_name":"PostToolUse","tool_name":"Bash","tool_input":{"command":"claude setup-token"}}']:
            with self.subTest(data=data):
                result = run_script(data)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_minimal_input(self):
        result = run_script('{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"claude setup-token"}}')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, expected_line(REASONS["setup-token"]))

    def test_speed(self):
        with open(os.path.join(FIXTURES, "neg-benign-npm-test.json"), encoding="utf-8") as f:
            data = f.read()
        start = time.monotonic()
        for _ in range(20):
            run_script(data)
        self.assertLess(time.monotonic() - start, 2.0)


if __name__ == "__main__":
    unittest.main()
