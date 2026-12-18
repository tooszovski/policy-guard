import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRAPPER = os.path.join(ROOT, "plugins", "policy-guard", "bin", "guarded-headless")
HOOK = os.path.join(ROOT, "plugins", "policy-guard", "scripts", "stop_failure_breaker.py")
HOOKS_JSON = os.path.join(ROOT, "plugins", "policy-guard", "hooks", "hooks.json")
STUB = os.path.join(ROOT, "tests", "stubs", "claude")

T_1200 = 1767268800
STUB_OUT = "STUB claude -p hello\n"
MANUAL = ("account_on_hold", "authentication_failed", "oauth_org_not_allowed")


class BreakerBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="policy-guard-test-")
        self.marker = os.path.join(self.tmp, "state", "breaker.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def base_env(self):
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("GUARDED_HEADLESS_") and k != "STUB_EXIT"
        }
        env["TZ"] = "UTC"
        return env

    def run_hook(self, payload, env_extra=None, raw=None):
        env = self.base_env()
        env["GUARDED_HEADLESS_BREAKER_FILE"] = self.marker
        env.update(env_extra or {})
        data = raw if raw is not None else json.dumps(payload)
        return subprocess.run(
            [sys.executable, "-I", HOOK], input=data, env=env, capture_output=True, text=True, timeout=10
        )

    def run_wrapper(self, env_extra=None):
        env = self.base_env()
        env["GUARDED_HEADLESS_CLAUDE_BIN"] = STUB
        env["GUARDED_HEADLESS_BREAKER_FILE"] = self.marker
        env["GUARDED_HEADLESS_TEST_NOW"] = str(T_1200)
        env.update(env_extra or {})
        return subprocess.run(
            [WRAPPER, "-p", "hello"], env=env, capture_output=True, text=True, timeout=10
        )

    def write_marker(self, category, when):
        os.makedirs(os.path.dirname(self.marker), exist_ok=True)
        with open(self.marker, "w", encoding="utf-8") as f:
            json.dump({"category": category, "time": when}, f)


class HookTest(BreakerBase):
    def test_each_category_writes_marker(self):
        for category in ("rate_limit",) + MANUAL:
            with self.subTest(category=category):
                if os.path.exists(self.marker):
                    os.remove(self.marker)
                payload = {
                    "hook_event_name": "StopFailure",
                    "session_id": "SECRET-SESSION",
                    "error": category,
                    "error_details": "SECRET-DETAILS",
                    "last_assistant_message": "SECRET-MESSAGE",
                }
                result = self.run_hook(payload)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
                with open(self.marker, "r", encoding="utf-8") as f:
                    text = f.read()
                data = json.loads(text)
                self.assertEqual(sorted(data), ["category", "time"])
                self.assertEqual(data["category"], category)
                self.assertIsInstance(data["time"], int)
                self.assertNotIn("SECRET", text)

    def test_unknown_error_no_marker(self):
        for value in ("server_error", "billing_error", "unknown", "nonsense", "", None, 5):
            with self.subTest(value=value):
                result = self.run_hook({"hook_event_name": "StopFailure", "error": value})
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
                self.assertFalse(os.path.exists(self.marker))

    def test_bad_input_exits_zero_silently(self):
        for raw in ("", "not json", "[1,2]", "null"):
            with self.subTest(raw=raw):
                result = self.run_hook(None, raw=raw)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
                self.assertFalse(os.path.exists(self.marker))

    def test_unwritable_path_exits_zero_silently(self):
        blocker = os.path.join(self.tmp, "file")
        with open(blocker, "w") as f:
            f.write("x")
        result = self.run_hook(
            {"error": "rate_limit"}, {"GUARDED_HEADLESS_BREAKER_FILE": os.path.join(blocker, "sub", "m.json")}
        )
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_default_path_uses_xdg_state_home(self):
        self.run_hook({"error": "account_on_hold"}, {"GUARDED_HEADLESS_BREAKER_FILE": "", "XDG_STATE_HOME": self.tmp})
        default = os.path.join(self.tmp, "guarded-headless", "breaker.json")
        self.assertTrue(os.path.exists(default))

    def test_rate_limit_does_not_replace_manual_marker(self):
        self.write_marker("account_on_hold", 1000)
        self.run_hook({"error": "rate_limit"})
        with open(self.marker, "r", encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"category": "account_on_hold", "time": 1000})

    def test_hooks_json_registers_stop_failure(self):
        with open(HOOKS_JSON, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data["hooks"]["StopFailure"]
        command = entries[0]["hooks"][0]["command"]
        self.assertIn("stop_failure_breaker.py", command)
        self.assertIn("PreToolUse", data["hooks"])


class WrapperBreakerTest(BreakerBase):
    def test_no_marker_starts(self):
        result = self.run_wrapper({"GUARDED_HEADLESS_QUIET_HOURS": "off"})
        self.assertEqual((result.stdout, result.returncode), (STUB_OUT, 0))
        self.assertNotIn("breaker", result.stderr)

    def test_rate_limit_active_refuses(self):
        self.write_marker("rate_limit", T_1200 - 59 * 60)
        result = self.run_wrapper()
        self.assertEqual((result.stdout, result.returncode), ("", 77))
        self.assertIn("rate_limit", result.stderr)

    def test_rate_limit_expired_starts(self):
        self.write_marker("rate_limit", T_1200 - 60 * 60)
        result = self.run_wrapper()
        self.assertEqual((result.stdout, result.returncode), (STUB_OUT, 0))

    def test_backoff_env_changes_window(self):
        self.write_marker("rate_limit", T_1200 - 20 * 60)
        self.assertEqual(self.run_wrapper({"GUARDED_HEADLESS_BACKOFF_MIN": "10"}).returncode, 0)
        self.assertEqual(self.run_wrapper({"GUARDED_HEADLESS_BACKOFF_MIN": "30"}).returncode, 77)

    def test_backoff_env_invalid(self):
        for value in ("abc", "-1"):
            with self.subTest(value=value):
                result = self.run_wrapper({"GUARDED_HEADLESS_BACKOFF_MIN": value})
                self.assertEqual(result.returncode, 64)

    def test_manual_clear_never_expires(self):
        for category in MANUAL:
            with self.subTest(category=category):
                self.write_marker(category, 1000)
                result = self.run_wrapper()
                self.assertEqual((result.stdout, result.returncode), ("", 77))
                self.assertIn(category, result.stderr)
                self.assertIn(self.marker, result.stderr)
                self.assertIn("rm ", result.stderr)

    def test_removed_marker_starts(self):
        self.write_marker("account_on_hold", 1000)
        os.remove(self.marker)
        result = self.run_wrapper()
        self.assertEqual((result.stdout, result.returncode), (STUB_OUT, 0))

    def test_broken_marker_refuses(self):
        os.makedirs(os.path.dirname(self.marker))
        for text in ("", "not json", "[]", '{"category": "weird", "time": 1}', '{"category": "rate_limit"}'):
            with self.subTest(text=text):
                with open(self.marker, "w", encoding="utf-8") as f:
                    f.write(text)
                result = self.run_wrapper()
                self.assertEqual((result.stdout, result.returncode), ("", 77))
                self.assertIn(self.marker, result.stderr)
                self.assertIn("rm ", result.stderr)

    def test_default_marker_path(self):
        default = os.path.join(self.tmp, "guarded-headless", "breaker.json")
        os.makedirs(os.path.dirname(default))
        with open(default, "w", encoding="utf-8") as f:
            json.dump({"category": "account_on_hold", "time": 1000}, f)
        result = self.run_wrapper({"GUARDED_HEADLESS_BREAKER_FILE": "", "XDG_STATE_HOME": self.tmp})
        self.assertEqual(result.returncode, 77)

    def test_help_lists_breaker(self):
        result = subprocess.run([WRAPPER, "--guard-help"], capture_output=True, text=True, timeout=10)
        for name in ("GUARDED_HEADLESS_BREAKER_FILE", "GUARDED_HEADLESS_BACKOFF_MIN", "77"):
            self.assertIn(name, result.stdout)


if __name__ == "__main__":
    unittest.main()
