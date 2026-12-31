#!/usr/bin/env python3
"""
selenium-to-nodriver: a line-by-line migration report for Selenium scripts.

  python check.py script.py
  python check.py script.py --markdown
  cat script.py | python check.py -

It reads the file with Python's ast module and lists each Selenium call it
recognises, with a nodriver equivalent and notes. It does not rewrite code.
Standard library only; Python 3.9+.
"""
from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional

VERSION = "0.2.0"

SAMPLE = "https://haniniverse74.gumroad.com/l/nodriver-free-sample"
COOKBOOK = "https://versatilesparks.qzz.io/books/cookbook/?ref=github"
PLAYBOOK = "https://versatilesparks.qzz.io/books/playbook/?ref=github"


@dataclass
class Finding:
    line: int
    source: str
    nodriver: str
    notes: str = ""
    kind: str = "mapped"  # mapped | review | manual
    col: int = 0
    end_col: int = 0


@dataclass
class Names:
    """Names bound by Selenium imports, so other libraries are not matched by accident."""
    modules: Dict[str, str] = field(default_factory=dict)      # alias -> dotted selenium module
    symbols: Dict[str, str] = field(default_factory=dict)      # alias -> selenium symbol (webdriver, By, Keys...)
    drivers: set = field(default_factory=set)                  # variables holding a WebDriver
    elements: set = field(default_factory=set)                 # variables holding a WebElement
    tabs: set = field(default_factory=set)                     # variables holding a nodriver tab (after driver.get)
    options: set = field(default_factory=set)                  # ChromeOptions()/Options() variables
    waits: Dict[str, str] = field(default_factory=dict)        # WebDriverWait variable -> timeout text
    ec_aliases: set = field(default_factory=set)
    by_aliases: set = field(default_factory=set)
    keys_aliases: set = field(default_factory=set)
    action_aliases: set = field(default_factory=set)
    select_aliases: set = field(default_factory=set)
    uses_asyncio_run: bool = False


def dotted(node: ast.AST) -> Optional[str]:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def src(node: ast.AST, text: str) -> str:
    seg = ast.get_source_segment(text, node)
    return " ".join(seg.split()) if seg else ""


class Collector(ast.NodeVisitor):
    def __init__(self):
        self.n = Names()

    def visit_Import(self, node):
        for a in node.names:
            if a.name == "selenium" or a.name.startswith("selenium."):
                self.n.modules[a.asname or a.name.split(".")[0]] = a.name if a.asname else "selenium"
                if not a.asname and a.name != "selenium":
                    self.n.modules["selenium"] = "selenium"

    def visit_ImportFrom(self, node):
        mod = node.module or ""
        if mod == "selenium" or mod.startswith("selenium."):
            for a in node.names:
                name = a.asname or a.name
                self.n.symbols[name] = a.name
                if a.name == "By":
                    self.n.by_aliases.add(name)
                elif a.name == "Keys":
                    self.n.keys_aliases.add(name)
                elif a.name == "expected_conditions":
                    self.n.ec_aliases.add(name)
                elif a.name == "ActionChains":
                    self.n.action_aliases.add(name)
                elif a.name == "Select":
                    self.n.select_aliases.add(name)


def resolve(name: str, n: Names) -> str:
    """Turn an alias back into its selenium path, e.g. wd.Chrome -> selenium.webdriver.Chrome."""
    head, _, rest = name.partition(".")
    if head in n.modules:
        base = n.modules[head]
        if base == "selenium" and head != "selenium" and not rest:
            return "selenium"
        return base + ("." + rest if rest else "")
    if head in n.symbols:
        return "selenium." + n.symbols[head] + ("." + rest if rest else "")
    return name


def is_by(node: ast.AST, n: Names) -> Optional[str]:
    d = dotted(node)
    if not d:
        return None
    head, _, attr = d.rpartition(".")
    if head and (head in n.by_aliases or resolve(head, n).endswith("common.by.By") or head.endswith("By")):
        return attr
    return None


def css_for(by: Optional[str], value_node: ast.AST, text: str) -> Optional[str]:
    """Return a CSS selector expression for a (By, value) pair, or None if there is no direct CSS form."""
    v = src(value_node, text)
    is_str = isinstance(value_node, ast.Constant) and isinstance(value_node.value, str)
    raw = value_node.value if is_str else None
    if by in (None, "CSS_SELECTOR"):
        return v
    if by == "ID":
        return repr("#" + raw) if is_str else f'"#" + {v}'
    if by == "CLASS_NAME":
        return repr("." + raw) if is_str else f'"." + {v}'
    if by == "NAME":
        return repr(f'[name="{raw}"]') if is_str else f"'[name=\"' + {v} + '\"]'"
    if by == "TAG_NAME":
        return v
    return None


class Reporter(ast.NodeVisitor):
    def __init__(self, text: str, names: Names):
        self.text = text
        self.n = names
        self.lines = text.splitlines()
        self.out: List[Finding] = []
        self.seen_lines = set()

    def add(self, node, nodriver, notes="", kind="mapped"):
        line = getattr(node, "lineno", 0)
        col = getattr(node, "col_offset", 0)
        end_col = getattr(node, "end_col_offset", 0) or 0
        source = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else src(node, self.text)
        self.out.append(Finding(line, source, nodriver, notes, kind, col, end_col))

    # ---------- imports ----------
    def visit_Import(self, node):
        if any(a.name == "selenium" or a.name.startswith("selenium.") for a in node.names):
            self.add(node, "import nodriver as uc", "nodriver is async: browser calls are awaited inside async functions.")

    def visit_ImportFrom(self, node):
        mod = node.module or ""
        if not (mod == "selenium" or mod.startswith("selenium.")):
            return
        imported = [a.name for a in node.names]
        if mod == "selenium" and "webdriver" in imported:
            self.add(node, "import nodriver as uc", "nodriver is async: browser calls are awaited inside async functions.")
        elif mod.endswith("common.by"):
            self.add(node, "(no import needed)", "nodriver takes CSS selectors as plain strings, e.g. \"#id\" or \".class\".")
        elif mod.endswith("common.keys"):
            self.add(node, "(no direct Keys class)", "Type text with await element.send_keys(\"text\"). Special keys are sent through the DevTools protocol (nodriver.cdp.input_), which needs manual work.", "review")
        elif mod.endswith("expected_conditions"):
            self.add(node, "(no import needed)", "Replace waits with await tab.select(selector, timeout=...) and check the result for None.")
        elif mod.endswith("support") and "expected_conditions" in imported:
            self.add(node, "(no import needed)", "Replace waits with await tab.select(selector, timeout=...) and check the result for None.")
        elif mod.endswith("support.ui") or mod.endswith("support"):
            self.add(node, "(no import needed)", "Waiting is built in: await tab.select(selector, timeout=...) waits for the element.")
        elif mod.endswith("chrome.options") or mod.endswith("chrome.service") or ".options" in mod:
            self.add(node, "(no import needed)", "Pass settings to uc.start(): headless=True, user_data_dir=..., browser_args=[...], browser_executable_path=...")
        elif mod.endswith("action_chains"):
            self.add(node, "(no direct ActionChains)", "Use element methods such as await el.mouse_move(), await el.mouse_click(), await el.mouse_drag(), or nodriver.cdp.input_.", "review")
        elif mod.endswith("support.select") or "Select" in imported:
            self.add(node, "(no Select class)", "For a <select>, click the option element, or use await option.select_option() on the option element.", "review")
        else:
            self.add(node, "(check manually)", f"No standard nodriver replacement listed for {mod}.", "manual")

    # ---------- assignments: remember what each variable holds ----------
    def visit_Assign(self, node):
        value = node.value
        targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        if isinstance(value, ast.Call):
            f = dotted(value.func) or ""
            rf = resolve(f, self.n)
            if rf.startswith("selenium.webdriver.") and rf.split(".")[-1] in ("Chrome", "Firefox", "Edge", "Safari", "Remote"):
                self.n.drivers.update(targets)
            elif f.split(".")[-1] in ("ChromeOptions", "Options") and (f.split(".")[0] in self.n.symbols or f.split(".")[0] in self.n.modules):
                self.n.options.update(targets)
            elif f.split(".")[-1] == "WebDriverWait" and (f.split(".")[0] in self.n.symbols or f.split(".")[0] in self.n.modules):
                timeout = src(value.args[1], self.text) if len(value.args) > 1 else "?"
                for t in targets:
                    self.n.waits[t] = timeout
                self.add(node, "(no wait object needed)", f"nodriver waits inside tab.select(selector, timeout={timeout}).")
            elif isinstance(value.func, ast.Attribute):
                base = value.func.value
                if isinstance(base, ast.Name) and base.id in self.n.drivers and value.func.attr in ("find_element",):
                    self.n.elements.update(targets)
                elif isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name) and base.value.id in self.n.drivers and base.attr == "switch_to":
                    pass
                elif isinstance(base, ast.Name) and base.id in self.n.drivers and value.func.attr == "get":
                    self.n.tabs.update(targets)
        elif isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name) and value.value.id in self.n.drivers:
            pass
        self.generic_visit(node)

    # ---------- calls ----------
    def visit_Call(self, node):
        f = dotted(node.func)
        if f:
            self.handle_call(node, f)
        elif isinstance(node.func, ast.Attribute):
            self.handle_chained(node)
        self.generic_visit(node)

    def locator(self, call: ast.Call):
        """Read (By, value) from find_element(...) / (By.X, value) tuple."""
        args = call.args
        if len(args) == 2:
            return is_by(args[0], self.n) or ("CSS_SELECTOR" if isinstance(args[0], ast.Constant) else None), args[1]
        if len(args) == 1:
            return "CSS_SELECTOR", args[0]
        return None, None

    def locator_from_tuple(self, node):
        if isinstance(node, ast.Tuple) and len(node.elts) == 2:
            return is_by(node.elts[0], self.n), node.elts[1]
        return None, None

    def find_equiv(self, by, value_node, owner="tab", many=False):
        method = "select_all" if many else "select"
        if by == "XPATH":
            if many:
                return f"await {owner}.xpath({src(value_node, self.text)})", "tab.xpath() returns a list of matching elements."
            return f"(await {owner}.xpath({src(value_node, self.text)}))[0]", "xpath() returns a list; check it is not empty before taking [0]."
        if by in ("LINK_TEXT", "PARTIAL_LINK_TEXT"):
            return f"await {owner}.find({src(value_node, self.text)})", "find() searches by visible text and returns None when nothing matches."
        css = css_for(by, value_node, self.text)
        if css is None:
            return f"await {owner}.{method}(...)", "Could not translate this locator automatically.", 
        note = "" if many else "Returns None if nothing matches before the timeout (default 10 s). Check the result."
        return f"await {owner}.{method}({css})", note

    def handle_chained(self, node: ast.Call):
        """Handle driver.find_element(...).click() and similar chains."""
        attr = node.func
        inner = attr.value
        if not (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)):
            return
        base = inner.func.value
        if not isinstance(base, ast.Name):
            return
        m = attr.attr
        if base.id in self.n.drivers and inner.func.attr in ("find_element", "find_elements"):
            found = "el"
        elif base.id in self.n.elements and inner.func.attr in ("find_element", "find_elements"):
            found = "el"
        else:
            return
        args = ", ".join(src(a, self.text) for a in node.args)
        table = {
            "click": (f"await {found}.click()", ""),
            "send_keys": (f"await {found}.send_keys({args})", ""),
            "clear": (f"await {found}.clear_input()", ""),
        }
        if m in table:
            eq, note = table[m]
            self.add(node, eq, (note + f" Here `{found}` is the element found by the {inner.func.attr}() on the same line.").strip())

    def handle_call(self, node: ast.Call, f: str):
        n = self.n
        rf = resolve(f, n)
        parts = f.split(".")
        head = parts[0]
        last = parts[-1]

        # webdriver.Chrome(...)
        if rf.startswith("selenium.webdriver.") and last in ("Chrome", "Firefox", "Edge", "Safari", "Remote"):
            opts = [src(a, self.text) for a in node.args] + [k.arg for k in node.keywords if k.arg]
            note = "Returns a Browser. Keep it: browser = await uc.start()."
            if last != "Chrome":
                note += f" nodriver drives Chrome/Chromium (and Edge); {last} options do not carry over."
            if any("option" in (o or "") for o in opts):
                note += " Move options to uc.start() arguments (see the options lines)."
            self.add(node, "await uc.start()", note, "mapped" if last in ("Chrome", "Edge") else "review")
            return

        # Options()
        if last in ("ChromeOptions", "Options") and (head in n.symbols or head in n.modules) and "selenium" in rf:
            self.add(node, "(no options object)", "Pass settings directly: await uc.start(headless=True, user_data_dir=..., browser_args=[...]).")
            return

        # options.add_argument / add_experimental_option / binary_location
        if head in n.options and isinstance(node.func, ast.Attribute):
            if last == "add_argument" and node.args:
                a = node.args[0]
                val = a.value if isinstance(a, ast.Constant) else None
                if val and val.startswith("--headless"):
                    self.add(node, "await uc.start(headless=True)", "")
                elif val and val.startswith("--user-data-dir="):
                    self.add(node, f"await uc.start(user_data_dir={val.split('=', 1)[1]!r})", "Simple rename. Profiles that lose logins or are shared between browsers: see Cookbook recipe 3, " + COOKBOOK, "review")
                elif val and val.startswith("--proxy-server="):
                    self.add(node, "(proxy setting found)", "Chrome's --proxy-server flag has no place for a proxy username and password. The free sample shows nodriver's proxy login: " + SAMPLE + " . Proxy pools: see the Playbook, " + PLAYBOOK, "review")
                elif val:
                    self.add(node, f"await uc.start(browser_args=[{val!r}])", "browser_args is a list of Chrome flags.")
                else:
                    self.add(node, "await uc.start(browser_args=[...])", "", "review")
            elif last == "add_experimental_option":
                self.add(node, "(check manually)", "nodriver does not use ChromeDriver options. Many of these exist to hide automation in ChromeDriver, which nodriver does not use.", "review")
            elif last == "binary_location" or (isinstance(node.func, ast.Attribute) and last == "binary_location"):
                self.add(node, "await uc.start(browser_executable_path=...)", "")
            return
        if isinstance(node.func, ast.Attribute) and last == "binary_location":
            return

        # driver.<method>
        if head in n.drivers and len(parts) >= 2:
            attr_path = parts[1:]
            m = attr_path[0]
            if m == "switch_to" and len(attr_path) == 2:
                self.add(node, "(check manually)", f"switch_to.{attr_path[1]}: frames and windows are handled differently in nodriver (browser.tabs, tab.get_frames()).", "manual")
                return
            table = {
                "quit": ("browser.stop()", "stop() is synchronous (no await). Put it in a finally block."),
                "close": ("await tab.close()", "Closes the current tab. Use browser.stop() to close the whole browser."),
                "save_screenshot": (f"await tab.save_screenshot({', '.join(src(a, self.text) for a in node.args) or ''})", "Saves a JPEG by default; pass format=\"png\" for PNG."),
                "get_screenshot_as_file": (f"await tab.save_screenshot({', '.join(src(a, self.text) for a in node.args)})", "Saves a JPEG by default; pass format=\"png\" for PNG."),
                "execute_script": (f"await tab.evaluate({src(node.args[0], self.text) if node.args else '...'})", "Runs JavaScript in the page. Objects come back in a nested form; use JSON.stringify in the script and json.loads in Python. Arguments to the script need manual rewriting.", "mapped" if len(node.args) <= 1 else "review"),
                "implicitly_wait": ("(remove)", "nodriver waits inside select()/find() through their timeout argument. Waiting for the right page state: see Cookbook recipe 9, " + COOKBOOK),
                "set_page_load_timeout": ("(remove)", "No direct equivalent; wait for the element you need with tab.select(selector, timeout=...).", "review"),
                "back": ("await tab.back()", ""),
                "forward": ("await tab.forward()", ""),
                "refresh": ("await tab.reload()", ""),
                "maximize_window": ("await tab.maximize()", ""),
                "minimize_window": ("await tab.minimize()", ""),
                "set_window_size": (f"await tab.set_window_size({', '.join(src(a, self.text) for a in node.args)})", "Argument order differs: set_window_size(left=0, top=0, width=1280, height=1024).", "review"),
                "get_cookies": ("await browser.cookies.get_all()", "Simple rename. Saving and reusing cookies between runs: see Cookbook recipes 20 and 21, " + COOKBOOK),
                "delete_all_cookies": ("await browser.cookies.clear()", ""),
                "add_cookie": ("await browser.cookies.set_all([...])", "Takes CDP CookieParam objects; needs manual rewriting.", "review"),
                "get_cookie": ("await browser.cookies.get_all()", "Filter the returned list by cookie name.", "review"),
                "delete_cookie": ("(check manually)", "No direct single-cookie delete listed; see nodriver.cdp.network.", "manual"),
                "switch_to": ("(check manually)", "Frames and windows are handled differently in nodriver.", "manual"),
            }
            if m == "get":
                url = src(node.args[0], self.text) if node.args else "..."
                self.add(node, f"tab = await browser.get({url})", "browser.get() returns the tab. Use that tab for select(), evaluate() and screenshots.")
                return
            if m in ("find_element", "find_elements"):
                by, val = self.locator(node)
                if val is None:
                    self.add(node, "(check manually)", "Could not read the locator.", "manual")
                    return
                eq, note = self.find_equiv(by, val, many=(m == "find_elements"))
                self.add(node, eq, note)
                return
            if m in table:
                eq, note, *k = table[m]
                self.add(node, eq, note, k[0] if k else "mapped")
                return
            self.add(node, "(check manually)", f"No standard nodriver replacement listed for driver.{m}().", "manual")
            return

        # element.<method>
        if head in n.elements and len(parts) == 2:
            m = parts[1]
            table = {
                "click": (f"await {head}.click()", ""),
                "send_keys": (f"await {head}.send_keys({', '.join(src(a, self.text) for a in node.args)})", "For special keys such as Keys.ENTER, see the Keys note." if any("Keys" in src(a, self.text) or (dotted(a) or "").split(".")[0] in n.keys_aliases for a in node.args) else ""),
                "clear": (f"await {head}.clear_input()", ""),
                "get_attribute": (f"{head}.attrs.get({src(node.args[0], self.text) if node.args else '...'})", "attrs holds the HTML attributes from when the element was found; call await element.update() to refresh. Properties such as 'value' may need evaluate().", "review"),
                "is_displayed": ("(check manually)", "No direct equivalent; check with JavaScript through tab.evaluate().", "manual"),
                "screenshot": (f"await {head}.save_screenshot(...)", ""),
                "find_element": ("", ""),
                "find_elements": ("", ""),
            }
            if m in ("find_element", "find_elements"):
                by, val = self.locator(node)
                if val is not None:
                    eq, note = self.find_equiv(by, val, owner=head, many=(m == "find_elements"))
                    eq = eq.replace(f"{head}.select", f"{head}.query_selector").replace(f"{head}.select_all", f"{head}.query_selector_all")
                    self.add(node, eq, "Search inside an element with query_selector()/query_selector_all(). " + note)
                    return
            if m in table:
                eq, note, *k = table[m]
                self.add(node, eq, note, k[0] if k else "mapped")
                return
            self.add(node, "(check manually)", f"No standard nodriver replacement listed for element.{m}().", "manual")
            return

        # wait.until(EC.presence_of_element_located((By.X, v)))
        if head in n.waits and last == "until" and node.args:
            timeout = n.waits[head]
            cond = node.args[0]
            if isinstance(cond, ast.Call):
                cname = (dotted(cond.func) or "").split(".")[-1]
                by, val = self.locator_from_tuple(cond.args[0]) if cond.args else (None, None)
                if val is not None and cname in (
                    "presence_of_element_located", "visibility_of_element_located",
                    "element_to_be_clickable", "presence_of_all_elements_located",
                    "visibility_of_all_elements_located",
                ):
                    many = "all_elements" in cname
                    eq, note = self.find_equiv(by, val, many=many)
                    eq = eq[:-1] + f", timeout={timeout})" if eq.endswith(")") and "xpath" not in eq and ".find(" not in eq else eq
                    extra = {
                        "visibility_of_element_located": " select() waits for the element to exist in the page, not for it to be visible.",
                        "element_to_be_clickable": " select() waits for the element to exist in the page, not for it to be clickable.",
                    }.get(cname, "")
                    self.add(node, eq, (note + extra).strip(), "review" if extra else "mapped")
                    return
            self.add(node, f"(check manually)", f"Rewrite this wait with tab.select(selector, timeout={timeout}) or tab.find(), and check for None.", "manual")
            return

        # ActionChains / Select
        if head in n.action_aliases or rf.endswith("ActionChains"):
            self.add(node, "(check manually)", "No ActionChains in nodriver; use element mouse methods or nodriver.cdp.input_.", "manual")
            return
        if (head in n.select_aliases or rf.endswith("support.select.Select")) and last == "Select":
            self.add(node, "(check manually)", "No Select class in nodriver; click the option or use option.select_option().", "manual")

    # ---------- attribute reads: driver.title, element.text ----------
    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name):
            base = node.value.id
            if base in self.n.drivers and node.attr in ("title", "page_source", "current_url", "current_window_handle", "window_handles"):
                eq = {
                    "title": 'await tab.evaluate("document.title")',
                    "page_source": "await tab.get_content()",
                    "current_url": 'await tab.evaluate("location.href")',
                    "current_window_handle": "tab.target.target_id",
                    "window_handles": "[t.target.target_id for t in browser.tabs]",
                }[node.attr]
                self.add(node, eq, "")
            elif base in self.n.elements and node.attr == "text":
                self.add(node, f"{base}.text", "Element.text is a property in nodriver too (no await).")
        self.generic_visit(node)


def analyse(text: str, filename: str = "<input>"):
    tree = ast.parse(text, filename)
    c = Collector()
    c.visit(tree)
    r = Reporter(text, c.n)
    r.visit(tree)
    # de-duplicate exact duplicates on the same line with the same suggestion
    seen = set()
    out = []
    for f in sorted(r.out, key=lambda f: (f.line, f.end_col, f.col)):
        key = (f.line, f.nodriver)
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    selenium_found = bool(c.n.modules or c.n.symbols)
    if selenium_found:
        flagged = {f.line for f in out}
        for f in scan_deeper_topics(text):
            # skip lines that already carry the same pointer
            topic_words = {"Browser profile": "recipe 3", "Proxy setup": "proxy", "Saved sessions": "recipe 2", "Retry logic": "recipe 10"}
            marker = topic_words.get(f.notes.split(":")[0], "\x00")
            same = [g for g in out if g.line == f.line and g.notes and (marker in g.notes or "Playbook" in g.notes and marker == "proxy")]
            if not same:
                out.append(f)
        out.sort(key=lambda f: (f.line, f.end_col, f.col))
    return out, selenium_found, c.n


DEEPER_TOPICS = [
    ("proxy", "Proxy setup", "(proxy topic)", "Proxy handling in nodriver differs from Selenium. " + "The free sample shows nodriver's proxy login: " + SAMPLE + " . Proxy pools: see the Playbook, " + PLAYBOOK),
    ("retry", "Retry logic", "(retry logic)", "Retries are a design topic, not a 1:1 rename. See Cookbook recipe 10, " + COOKBOOK),
    ("backoff", "Retry logic", "(retry logic)", "Retries are a design topic, not a 1:1 rename. See Cookbook recipe 10, " + COOKBOOK),
    ("session", "Saved sessions", "(session handling)", "Keeping a login between runs needs more than a rename. See Cookbook recipe 21, " + COOKBOOK),
    ("user-data-dir", "Browser profile", "(profile handling)", "Profile folders can lose logins or clash when shared. See Cookbook recipe 3, " + COOKBOOK),
    ("user_data_dir", "Browser profile", "(profile handling)", "Profile folders can lose logins or clash when shared. See Cookbook recipe 3, " + COOKBOOK),
    ("undetected", "Stealth", "(stealth)", "Detection behaviour differs between tools. See Cookbook recipe 28, " + COOKBOOK),
    ("stealth", "Stealth", "(stealth)", "Detection behaviour differs between tools. See Cookbook recipe 28, " + COOKBOOK),
    ("docker", "Deployment", "(deployment)", "Running browsers in containers is a deployment topic. See the Playbook, " + PLAYBOOK),
]


def scan_deeper_topics(text: str):
    """Flag lines that touch proxies, retries, sessions, profiles, stealth or deployment."""
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        for key, label, marker, note in DEEPER_TOPICS:
            if key in low:
                out.append(Finding(i, line.strip(), marker, label + ": " + note, "review"))
                break
    return out


def structure_notes(n: Names) -> List[str]:
    notes = [
        "nodriver is async. Put the browser steps in `async def main():`, add `await` to each nodriver call (except `browser.stop()`), and run it with `uc.loop().run_until_complete(main())`.",
        "`await tab.select(...)` and `await tab.find(...)` return None when nothing matches, so check the result before using it.",
    ]
    return notes


def render_text(findings, filename, selenium_found, n) -> str:
    lines = [f"Selenium to nodriver migration report: {filename}", "=" * 60]
    if not selenium_found:
        lines.append("No Selenium imports found. Nothing to report.")
        return "\n".join(lines) + "\n"
    labels = {"mapped": "", "review": " [review]", "manual": " [manual]"}
    for f in findings:
        lines.append("")
        lines.append(f"Line {f.line}: {f.source}")
        lines.append(f"  nodriver: {f.nodriver}{labels[f.kind]}")
        if f.notes:
            lines.append(f"  notes:    {f.notes}")
    counts = {k: sum(1 for f in findings if f.kind == k) for k in ("mapped", "review", "manual")}
    lines += ["", "-" * 60,
              f"{len(findings)} Selenium lines found: {counts['mapped']} with a direct equivalent, "
              f"{counts['review']} to review, {counts['manual']} to rewrite manually.", ""]
    lines.append("Before you start:")
    for s in structure_notes(n):
        lines.append(f"  - {s}")
    lines += [
        "",
        "This is a migration guide, not an automatic conversion. Check the result against your own site.",
        "Works with nodriver and zendriver. Free authenticated-proxy sample: https://haniniverse74.gumroad.com/l/nodriver-free-sample?ref=pypi",
    ]
    return "\n".join(lines) + "\n"


def render_markdown(findings, filename, selenium_found, n) -> str:
    out = [f"# Selenium to nodriver migration report: `{filename}`", ""]
    if not selenium_found:
        out.append("No Selenium imports found. Nothing to report.")
        return "\n".join(out) + "\n"
    out += ["| Line | Selenium | nodriver equivalent | Notes |", "|---|---|---|---|"]
    labels = {"mapped": "", "review": " *(review)*", "manual": " *(manual)*"}
    esc = lambda s: s.replace("|", "\\|").replace("`", "'")
    for f in findings:
        out.append(f"| {f.line} | `{esc(f.source)}` | `{esc(f.nodriver)}`{labels[f.kind]} | {esc(f.notes)} |")
    out += ["", "Before you start:", ""]
    for s in structure_notes(n):
        out.append(f"- {s}")
    out += [
        "",
        "This is a migration guide, not an automatic conversion. Works with nodriver and zendriver. "
        "Free authenticated-proxy sample: https://haniniverse74.gumroad.com/l/nodriver-free-sample?ref=pypi",
    ]
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="Print a line-by-line Selenium to nodriver migration report.")
    p.add_argument("file", help="Selenium script to scan, or - for standard input")
    p.add_argument("--markdown", action="store_true", help="print the report as a Markdown table")
    p.add_argument("--version", action="version", version=f"selenium-to-nodriver {VERSION}")
    a = p.parse_args(argv)
    if a.file == "-":
        text, name = sys.stdin.read(), "<stdin>"
    else:
        try:
            with open(a.file, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as e:
            print(f"Cannot read {a.file}: {e.strerror}", file=sys.stderr)
            return 2
        name = a.file
    try:
        findings, found, n = analyse(text, name)
    except SyntaxError as e:
        print(f"{name} is not valid Python: line {e.lineno}: {e.msg}", file=sys.stderr)
        return 2
    sys.stdout.write((render_markdown if a.markdown else render_text)(findings, name, found, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
