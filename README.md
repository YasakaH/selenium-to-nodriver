# selenium-to-nodriver

A small command-line checker that reads a Selenium or `undetected-chromedriver` (Python) script and prints a line-by-line migration report: the Selenium line, the [nodriver](https://github.com/ultrafunkamsterdam/nodriver) / [zendriver](https://github.com/cdpdriver/zendriver) equivalent, and notes. It does not change your code.

No dependencies, only the Python standard library (Python 3.9 or newer). Your script is read locally and never uploaded anywhere.

## Run it

Install from PyPI:

```bash
pip install selenium-to-nodriver
selenium-to-nodriver my_script.py
```

Or straight from GitHub, without installing anything permanently:

```bash
uvx --from git+https://github.com/YasakaH/selenium-to-nodriver selenium-to-nodriver my_script.py
# or
pipx run --spec git+https://github.com/YasakaH/selenium-to-nodriver selenium-to-nodriver my_script.py
```

Or clone and run the file directly:

```bash
git clone https://github.com/YasakaH/selenium-to-nodriver
cd selenium-to-nodriver
python check.py my_script.py
python check.py my_script.py --markdown   # Markdown table
cat my_script.py | python check.py -       # read from standard input
```

## What it recognises

- imports from `selenium`
- `webdriver.Chrome(...)` and other drivers, `Options()` / `ChromeOptions()`, `add_argument("--headless...")`, `--user-data-dir`, `--proxy-server`
- `driver.get()`, `quit()`, `close()`, `back()`, `forward()`, `refresh()`, window size and maximize
- `find_element()` / `find_elements()` with `By.ID`, `By.NAME`, `By.CLASS_NAME`, `By.TAG_NAME`, `By.CSS_SELECTOR`, `By.XPATH`, `By.LINK_TEXT`, including chained calls such as `driver.find_element(...).click()`
- element `click()`, `send_keys()`, `clear()`, `text`, `get_attribute()`
- `implicitly_wait()`, `WebDriverWait(...).until(EC.presence_of_element_located(...))` and similar conditions
- `driver.title`, `current_url`, `page_source`, `execute_script()`, screenshots, cookies
- `switch_to`, frames, `ActionChains`, `Select` and `Keys` are marked for manual rewriting

Lines it cannot map are marked `[manual]`, and lines that need a closer look are marked `[review]`. It is a migration guide, not an automatic conversion, and it never rewrites your code.

Simple 1:1 renames are shown directly, for example `driver.get()` to `await browser.get()` or `driver.quit()` to `browser.stop()`. Lines about proxies, retries, saved sessions, browser profiles, stealth or deployment are flagged with a one-line explanation and a pointer to the matching Cookbook recipe or the Playbook, instead of a full replacement.

The nodriver equivalents were checked against nodriver 0.50.99.

## Sample input

[`examples/selenium_script.py`](examples/selenium_script.py):

```python
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

options = Options()
options.add_argument("--headless=new")
options.add_argument("--user-data-dir=./profiles/account-1")

driver = webdriver.Chrome(options=options)
driver.implicitly_wait(5)
driver.get("https://example.com/login")

box = driver.find_element(By.ID, "username")
box.clear()
box.send_keys("demo-user")
driver.find_element(By.NAME, "password").send_keys("demo-pass")
driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()

wait = WebDriverWait(driver, 15)
heading = wait.until(EC.presence_of_element_located((By.CLASS_NAME, "welcome")))
print(heading.text)
print(driver.title)
print(driver.current_url)

rows = driver.find_elements(By.TAG_NAME, "tr")
print(len(rows))
link = driver.find_element(By.XPATH, "//a[@id='next']")
driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
driver.save_screenshot("after-login.png")
cookies = driver.get_cookies()
driver.switch_to.frame("details")
driver.quit()
```

## Sample output

```text
$ python check.py examples/selenium_script.py
Selenium to nodriver migration report: examples/selenium_script.py
============================================================

Line 1: from selenium import webdriver
  nodriver: import nodriver as uc
  notes:    nodriver is async: browser calls are awaited inside async functions.

Line 2: from selenium.webdriver.common.by import By
  nodriver: (no import needed)
  notes:    nodriver takes CSS selectors as plain strings, e.g. "#id" or ".class".

Line 3: from selenium.webdriver.chrome.options import Options
  nodriver: (no import needed)
  notes:    Pass settings to uc.start(): headless=True, user_data_dir=..., browser_args=[...], browser_executable_path=...

Line 4: from selenium.webdriver.support.ui import WebDriverWait
  nodriver: (no import needed)
  notes:    Waiting is built in: await tab.select(selector, timeout=...) waits for the element.

Line 5: from selenium.webdriver.support import expected_conditions as EC
  nodriver: (no import needed)
  notes:    Replace waits with await tab.select(selector, timeout=...) and check the result for None.

Line 7: options = Options()
  nodriver: (no options object)
  notes:    Pass settings directly: await uc.start(headless=True, user_data_dir=..., browser_args=[...]).

Line 8: options.add_argument("--headless=new")
  nodriver: await uc.start(headless=True)

Line 9: options.add_argument("--user-data-dir=./profiles/account-1")
  nodriver: await uc.start(user_data_dir='./profiles/account-1') [review]
  notes:    Simple rename. Profiles that lose logins or are shared between browsers: see Cookbook recipe 3, https://versatilesparks.qzz.io/books/cookbook/?ref=github

Line 11: driver = webdriver.Chrome(options=options)
  nodriver: await uc.start()
  notes:    Returns a Browser. Keep it: browser = await uc.start(). Move options to uc.start() arguments (see the options lines).

Line 12: driver.implicitly_wait(5)
  nodriver: (remove)
  notes:    nodriver waits inside select()/find() through their timeout argument. Waiting for the right page state: see Cookbook recipe 9, https://versatilesparks.qzz.io/books/cookbook/?ref=github

Line 13: driver.get("https://example.com/login")
  nodriver: tab = await browser.get("https://example.com/login")
  notes:    browser.get() returns the tab. Use that tab for select(), evaluate() and screenshots.

Line 15: box = driver.find_element(By.ID, "username")
  nodriver: await tab.select('#username')
  notes:    Returns None if nothing matches before the timeout (default 10 s). Check the result.

Line 16: box.clear()
  nodriver: await box.clear_input()

Line 17: box.send_keys("demo-user")
  nodriver: await box.send_keys("demo-user")

Line 18: driver.find_element(By.NAME, "password").send_keys("demo-pass")
  nodriver: await tab.select('[name="password"]')
  notes:    Returns None if nothing matches before the timeout (default 10 s). Check the result.

Line 18: driver.find_element(By.NAME, "password").send_keys("demo-pass")
  nodriver: await el.send_keys("demo-pass")
  notes:    Here `el` is the element found by the find_element() on the same line.

Line 19: driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
  nodriver: await tab.select("button[type=submit]")
  notes:    Returns None if nothing matches before the timeout (default 10 s). Check the result.

Line 19: driver.find_element(By.CSS_SELECTOR, "button[type=submit]").click()
  nodriver: await el.click()
  notes:    Here `el` is the element found by the find_element() on the same line.

Line 21: wait = WebDriverWait(driver, 15)
  nodriver: (no wait object needed)
  notes:    nodriver waits inside tab.select(selector, timeout=15).

Line 22: heading = wait.until(EC.presence_of_element_located((By.CLASS_NAME, "welcome")))
  nodriver: await tab.select('.welcome', timeout=15)
  notes:    Returns None if nothing matches before the timeout (default 10 s). Check the result.

Line 24: print(driver.title)
  nodriver: await tab.evaluate("document.title")

Line 25: print(driver.current_url)
  nodriver: await tab.evaluate("location.href")

Line 27: rows = driver.find_elements(By.TAG_NAME, "tr")
  nodriver: await tab.select_all("tr")

Line 29: link = driver.find_element(By.XPATH, "//a[@id='next']")
  nodriver: (await tab.xpath("//a[@id='next']"))[0]
  notes:    xpath() returns a list; check it is not empty before taking [0].

Line 30: driver.execute_script("window.scrollTo(0, document.body.scrollHeight)")
  nodriver: await tab.evaluate("window.scrollTo(0, document.body.scrollHeight)")
  notes:    Runs JavaScript in the page. Objects come back in a nested form; use JSON.stringify in the script and json.loads in Python. Arguments to the script need manual rewriting.

Line 31: driver.save_screenshot("after-login.png")
  nodriver: await tab.save_screenshot("after-login.png")
  notes:    Saves a JPEG by default; pass format="png" for PNG.

Line 32: cookies = driver.get_cookies()
  nodriver: await browser.cookies.get_all()
  notes:    Simple rename. Saving and reusing cookies between runs: see Cookbook recipes 20 and 21, https://versatilesparks.qzz.io/books/cookbook/?ref=github

Line 33: driver.switch_to.frame("details")
  nodriver: (check manually) [manual]
  notes:    switch_to.frame: frames and windows are handled differently in nodriver (browser.tabs, tab.get_frames()).

Line 34: driver.quit()
  nodriver: browser.stop()
  notes:    stop() is synchronous (no await). Put it in a finally block.

------------------------------------------------------------
29 Selenium lines found: 27 with a direct equivalent, 1 to review, 1 to rewrite manually.

Before you start:
  - nodriver is async. Put the browser steps in `async def main():`, add `await` to each nodriver call (except `browser.stop()`), and run it with `uc.loop().run_until_complete(main())`.
  - `await tab.select(...)` and `await tab.find(...)` return None when nothing matches, so check the result before using it.

This is a migration guide, not an automatic conversion. Check the result against your own site.
```

The full output is also saved in [`examples/sample_report.txt`](examples/sample_report.txt).

## Tests

```bash
python -m unittest discover -s tests -v
```

## Learn more

- Free 4-page sample: https://haniniverse74.gumroad.com/l/nodriver-free-sample
- Python Browser Automation Cookbook: https://versatilesparks.qzz.io/books/cookbook/
- Browser Automation Playbook: https://versatilesparks.qzz.io/books/playbook/

## License

MIT


## Works with nodriver and zendriver

Because `zendriver` is an actively maintained fork of `nodriver`, every async pattern, CSS selector, and CDP call in the report applies to both libraries.

## Further Reading

- **Free 4-page sample (Authenticated Proxies in Chrome 157 & nodriver):** https://haniniverse74.gumroad.com/l/nodriver-free-sample?ref=github
- **Python Browser Automation Cookbook (30 production recipes):** https://haniniverse74.gumroad.com/l/python-browser-automation-cookbook?ref=github
- **Browser Automation Playbook (58 recipes + 5 case studies):** https://haniniverse74.gumroad.com/l/browser-automation-playbook?ref=github
