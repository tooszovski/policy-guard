import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRAPPER = os.path.join(ROOT, "plugins", "policy-guard", "bin", "guarded-headless")
STUB = os.path.join(ROOT, "tests", "stubs", "claude")

T_0300 = "1767236400"
T_0100 = "1767229200"
T_0700 = "1767250800"
T_1200 = "1767268800"

NO_SOURCE = "guarded-headless: note: no usage source is configured; the usage check is skipped.\n"
NO_DATA = "guarded-headless: note: the usage file has no usable data; the usage check is skipped.\n"
STUB_OUT = "STUB claude -p hello\n"


def quiet(window, local):
    return "guarded-headless: not started: quiet hours %s (local time %s).\n" % (window, local)


def snapshot(used, resets_at=1767272400, captured_at=1767268500):
    five_hour = {"used_percentage": used}
    if resets_at is not None:
        five_hour["resets_at"] = resets_at
    data = {"rate_limits": {"five_hour": five_hour}}
    if captured_at is not None:
        data["captured_at"] = captured_at
    return json.dumps(data)


class ClaudeGuardedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="policy-guard-test-")
        self.usage = os.path.join(self.tmp, "usage.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_wrapper(self, env_extra, args=("-p", "hello")):
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("GUARDED_HEADLESS_") and k != "STUB_EXIT"
        }
        env["TZ"] = "UTC"
        env["GUARDED_HEADLESS_CLAUDE_BIN"] = STUB
        env["GUARDED_HEADLESS_BREAKER_FILE"] = os.path.join(self.tmp, "no-such-breaker.json")
        env.update(env_extra)
        return subprocess.run(
            [WRAPPER] + list(args), env=env, capture_output=True, text=True, timeout=10
        )

    def check(self, result, stdout, stderr, code):
        self.assertEqual(result.stdout, stdout)
        self.assertEqual(result.stderr, stderr)
        self.assertEqual(result.returncode, code)

    def run_usage(self, content, env_extra=None):
        if content is not None:
            with open(self.usage, "w", encoding="utf-8") as f:
                f.write(content)
        env = {"GUARDED_HEADLESS_USAGE_FILE": self.usage, "GUARDED_HEADLESS_TEST_NOW": T_1200}
        env.update(env_extra or {})
        return self.run_wrapper(env)

    def test_01_quiet_hours_inside(self):
        self.check(self.run_wrapper({"GUARDED_HEADLESS_TEST_NOW": T_0300}), "", quiet("01:00-07:00", "03:00"), 75)

    def test_02_quiet_hours_start_inclusive(self):
        self.check(self.run_wrapper({"GUARDED_HEADLESS_TEST_NOW": T_0100}), "", quiet("01:00-07:00", "01:00"), 75)

    def test_03_quiet_hours_end_exclusive(self):
        self.check(self.run_wrapper({"GUARDED_HEADLESS_TEST_NOW": T_0700}), STUB_OUT, NO_SOURCE, 0)

    def test_04_outside_quiet_hours(self):
        self.check(self.run_wrapper({"GUARDED_HEADLESS_TEST_NOW": T_1200}), STUB_OUT, NO_SOURCE, 0)

    def test_05_quiet_hours_off(self):
        env = {"GUARDED_HEADLESS_QUIET_HOURS": "off", "GUARDED_HEADLESS_TEST_NOW": T_0300}
        self.check(self.run_wrapper(env), STUB_OUT, NO_SOURCE, 0)

    def test_06_window_across_midnight_inside(self):
        env = {"GUARDED_HEADLESS_QUIET_HOURS": "22:00-06:00", "GUARDED_HEADLESS_TEST_NOW": T_0300}
        self.check(self.run_wrapper(env), "", quiet("22:00-06:00", "03:00"), 75)

    def test_07_window_across_midnight_outside(self):
        env = {"GUARDED_HEADLESS_QUIET_HOURS": "22:00-06:00", "GUARDED_HEADLESS_TEST_NOW": T_1200}
        self.check(self.run_wrapper(env), STUB_OUT, NO_SOURCE, 0)

    def test_08_configuration_error(self):
        result = self.run_wrapper({"GUARDED_HEADLESS_QUIET_HOURS": "25:00-07:00"})
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.startswith("guarded-headless: configuration error:"))
        self.assertEqual(result.returncode, 64)

    def test_09_exit_code_of_cli(self):
        env = {"STUB_EXIT": "3", "GUARDED_HEADLESS_TEST_NOW": T_1200}
        self.check(self.run_wrapper(env), STUB_OUT, NO_SOURCE, 3)

    def test_10_cli_not_found(self):
        env = {"GUARDED_HEADLESS_CLAUDE_BIN": "/nonexistent/claude", "GUARDED_HEADLESS_TEST_NOW": T_1200}
        self.check(self.run_wrapper(env), "", NO_SOURCE + "guarded-headless: the claude CLI was not found.\n", 127)

    def test_11_usage_above_limit(self):
        msg = "guarded-headless: not started: 5-hour usage is 92.0 %, limit is 90 %. The window resets at 13:00 local time.\n"
        self.check(self.run_usage(snapshot(92)), "", msg, 76)

    def test_12_usage_at_limit(self):
        msg = "guarded-headless: not started: 5-hour usage is 90.0 %, limit is 90 %. The window resets at 13:00 local time.\n"
        self.check(self.run_usage(snapshot(90)), "", msg, 76)

    def test_13_usage_below_limit(self):
        self.check(self.run_usage(snapshot(89.9)), STUB_OUT, "", 0)

    def test_14_custom_limit(self):
        msg = "guarded-headless: not started: 5-hour usage is 50.0 %, limit is 40 %. The window resets at 13:00 local time.\n"
        result = self.run_usage(snapshot(50), {"GUARDED_HEADLESS_USAGE_MAX_PERCENT": "40"})
        self.check(result, "", msg, 76)

    def test_15_window_reset(self):
        msg = "guarded-headless: note: the 5-hour window of the snapshot has reset; the usage check passes.\n"
        self.check(self.run_usage(snapshot(95, resets_at=1767265200)), STUB_OUT, msg, 0)

    def test_16_stale_snapshot(self):
        msg = "guarded-headless: note: the usage snapshot is 120 minutes old; the real usage can be higher.\n"
        self.check(self.run_usage(snapshot(40, captured_at=1767261600)), STUB_OUT, msg, 0)

    def test_17_file_absent(self):
        self.check(self.run_usage(None), STUB_OUT, NO_DATA, 0)

    def test_18_file_absent_strict(self):
        msg = "guarded-headless: not started: the usage file has no usable data (strict mode).\n"
        self.check(self.run_usage(None, {"GUARDED_HEADLESS_USAGE_STRICT": "1"}), "", msg, 76)

    def test_19_no_five_hour_data(self):
        self.check(self.run_usage('{"rate_limits":{}}'), STUB_OUT, NO_DATA, 0)

    def test_20_quiet_hours_first(self):
        result = self.run_usage(snapshot(92), {"GUARDED_HEADLESS_TEST_NOW": T_0300})
        self.check(result, "", quiet("01:00-07:00", "03:00"), 75)

    def test_usage_without_resets_at(self):
        msg = "guarded-headless: not started: 5-hour usage is 92.0 %, limit is 90 %.\n"
        self.check(self.run_usage(snapshot(92, resets_at=None)), "", msg, 76)

    def test_age_from_file_mtime(self):
        with open(self.usage, "w", encoding="utf-8") as f:
            f.write(snapshot(40, captured_at=None))
        os.utime(self.usage, (1767261600, 1767261600))
        result = self.run_wrapper({"GUARDED_HEADLESS_USAGE_FILE": self.usage, "GUARDED_HEADLESS_TEST_NOW": T_1200})
        msg = "guarded-headless: note: the usage snapshot is 120 minutes old; the real usage can be higher.\n"
        self.check(result, STUB_OUT, msg, 0)

    def test_invalid_json_usage(self):
        self.check(self.run_usage("not json"), STUB_OUT, NO_DATA, 0)

    def test_arguments_pass_unchanged(self):
        args = ("-p", "two words", "--allowedTools", "Read", "--guard-help")
        result = self.run_wrapper({"GUARDED_HEADLESS_TEST_NOW": T_1200}, args)
        self.check(result, "STUB claude -p two words --allowedTools Read --guard-help\n", NO_SOURCE, 0)

    def test_invalid_numbers(self):
        for env in (
            {"GUARDED_HEADLESS_USAGE_MAX_PERCENT": "abc"},
            {"GUARDED_HEADLESS_USAGE_MAX_PERCENT": "101"},
            {"GUARDED_HEADLESS_USAGE_MAX_AGE_MIN": "-1"},
            {"GUARDED_HEADLESS_USAGE_STRICT": "yes"},
            {"GUARDED_HEADLESS_TEST_NOW": "soon"},
            {"GUARDED_HEADLESS_QUIET_HOURS": "0100-0700"},
        ):
            with self.subTest(env=env):
                result = self.run_wrapper(env)
                self.assertEqual(result.returncode, 64)
                self.assertTrue(result.stderr.startswith("guarded-headless: configuration error:"))

    def test_guard_help(self):
        result = subprocess.run([WRAPPER, "--guard-help"], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        for name in (
            "GUARDED_HEADLESS_QUIET_HOURS",
            "GUARDED_HEADLESS_USAGE_FILE",
            "GUARDED_HEADLESS_USAGE_MAX_PERCENT",
            "GUARDED_HEADLESS_USAGE_MAX_AGE_MIN",
            "GUARDED_HEADLESS_USAGE_STRICT",
            "GUARDED_HEADLESS_CLAUDE_BIN",
            "GUARDED_HEADLESS_TEST_NOW",
        ):
            self.assertIn(name, result.stdout)
        self.assertIn("It is not a method to make a prohibited use look permitted.", result.stdout)


if __name__ == "__main__":
    unittest.main()
