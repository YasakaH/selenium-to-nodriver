"""Tests for check.py. Run with:  python -m unittest discover -s tests -v"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import check  # noqa: E402

SAMPLE = (ROOT / "examples" / "selenium_script.py").read_text(encoding="utf-8")


def suggestions(source):
    findings, found, _ = check.analyse(source)
    return findings, found


def by_line(findings, line):
    return [f.nodriver for f in findings if f.line == line]


class MigrationReportTests(unittest.TestCase):
    def test_sample_script(self):
        f, found = suggestions(SAMPLE)
        self.assertTrue(found)
        self.assertEqual(by_line(f, 1), ["import nodriver as uc"])
        self.assertEqual(by_line(f, 11), ["await uc.start()"])
        self.assertEqual(by_line(f, 13), ['tab = await browser.get("https://example.com/login")'])
        self.assertEqual(by_line(f, 15), ["await tab.select('#username')"])
        self.assertEqual(by_line(f, 16), ["await box.clear_input()"])
        self.assertEqual(by_line(f, 17), ['await box.send_keys("demo-user")'])
        self.assertEqual(by_line(f, 22), ["await tab.select('.welcome', timeout=15)"])
        self.assertEqual(by_line(f, 27), ['await tab.select_all("tr")'])
        self.assertEqual(by_line(f, 34), ["browser.stop()"])

    def test_chained_call_reports_find_then_action(self):
        f, _ = suggestions(SAMPLE)
        self.assertEqual(by_line(f, 19), ['await tab.select("button[type=submit]")', "await el.click()"])

    def test_name_locator_becomes_attribute_selector(self):
        f, _ = suggestions(SAMPLE)
        self.assertIn("await tab.select('[name=\"password\"]')", by_line(f, 18))

    def test_unsupported_line_is_marked_manual(self):
        f, _ = suggestions(SAMPLE)
        frame = [x for x in f if x.line == 33]
        self.assertEqual(len(frame), 1)
        self.assertEqual(frame[0].kind, "manual")

    def test_aliases_and_other_style(self):
        src = (
            "import selenium.webdriver as wd\n"
            "from selenium.webdriver.common.by import By as B\n"
            "d = wd.Chrome()\n"
            "d.get('https://example.com')\n"
            "d.find_element(B.CLASS_NAME, 'item').click()\n"
            "d.quit()\n"
        )
        f, found = suggestions(src)
        self.assertTrue(found)
        self.assertEqual(by_line(f, 3), ["await uc.start()"])
        self.assertEqual(by_line(f, 5), ["await tab.select('.item')", "await el.click()"])

    def test_non_selenium_file_is_ignored(self):
        f, found = suggestions("import os\ndriver = os.getcwd()\nprint(driver)\n")
        self.assertFalse(found)
        self.assertEqual(f, [])

    def test_plain_variables_named_driver_are_not_matched(self):
        f, found = suggestions("driver = object()\ndriver.get('x')\n")
        self.assertEqual(f, [])

    def test_cli_output_matches_saved_report(self):
        out = subprocess.run(
            [sys.executable, str(ROOT / "check.py"), "examples/selenium_script.py"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout
        saved = (ROOT / "examples" / "sample_report.txt").read_text(encoding="utf-8")
        self.assertEqual(out, saved)
        self.assertIn("migration guide, not an automatic conversion", out)

    def test_cli_stdin_and_markdown(self):
        out = subprocess.run(
            [sys.executable, str(ROOT / "check.py"), "-", "--markdown"],
            input=SAMPLE, cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout
        self.assertIn("| Line | Selenium | nodriver equivalent | Notes |", out)

    def test_syntax_error_exits_with_code_2(self):
        r = subprocess.run(
            [sys.executable, str(ROOT / "check.py"), "-"],
            input="def broken(:\n", capture_output=True, text=True,
        )
        self.assertEqual(r.returncode, 2)
        self.assertIn("not valid Python", r.stderr)


if __name__ == "__main__":
    unittest.main()
