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
