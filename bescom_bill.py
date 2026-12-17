import json
import os
import re

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

URL = "https://bescom.trm.ieasybill.com:444/AccountSummary/QuickPaymentView"


def _read_captcha(element):
    """Return the captcha text; it may be in value/textContent/innerText/innerHTML."""
    for attr in ("value", "textContent", "innerText", "innerHTML"):
        val = (element.get_attribute(attr) or "").strip()
        if val:
            return val
    return (element.text or "").strip()


def get_bill_amount(account_id, headless=False):
    """Look up the bill for an account id.

    Returns a dict:
        {"status": "success", "error": None,  "bill_amount": 1510}
        {"status": "failed",  "error": "...", "bill_amount": None}
    """

    def failed(message):
        return {"status": "failed", "error": message, "bill_amount": None}

    account_id = str(account_id or "").strip()
    if not account_id:
        return failed("account id is required")

    options = webdriver.ChromeOptions()
    options.add_argument("--ignore-certificate-errors")
    if headless:
        options.add_argument("--headless=new")
        # needed when running as root inside a container
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1280,1024")
    chrome_bin = os.environ.get("CHROME_BIN")
    if chrome_bin:
        options.binary_location = chrome_bin

    driver = None
    try:
        driver = webdriver.Chrome(options=options)
        driver.get(URL)

        account_field = WebDriverWait(driver, 15).until(
            EC.visibility_of_element_located((By.ID, "txtCAccountId"))
        )
        account_field.clear()
        account_field.send_keys(account_id)

        captcha = WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.ID, "captcha"))
        )
        try:
            captcha_value = WebDriverWait(driver, 10).until(
                lambda _: _read_captcha(captcha) or False
            )
        except TimeoutException:
            return failed("could not read captcha")

        text_box = driver.find_element(By.ID, "textBox")
        text_box.clear()
        text_box.send_keys(captcha_value)

        old_page = driver.find_element(By.TAG_NAME, "html")
        WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.ID, "btnquickpay"))
        ).click()

        # wait for either the error popup or navigation to the result page
        def popup_or_navigated(d):
            if d.find_elements(By.XPATH, '//*[@id="swal2-title"]'):
                return "popup"
            if EC.staleness_of(old_page)(d):
                return "navigated"
            return False

        try:
            result = WebDriverWait(driver, 30).until(popup_or_navigated)
        except TimeoutException:
            result = ""

        if result == "popup":
            return failed("invalid account id")

        net_amount = WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.XPATH, '//*[@id="lblNetAmount"]'))
        )
        raw = (net_amount.text or net_amount.get_attribute("textContent") or "").strip()

        # e.g. "₹1510/-" -> 1510
        match = re.search(r"\d[\d,]*", raw)
        if not match:
            return failed(f"could not parse bill amount from {raw!r}")

        return {
            "status": "success",
            "error": None,
            "bill_amount": int(match.group().replace(",", "")),
        }

    except TimeoutException:
        return failed("timed out waiting for the page")
    except WebDriverException as exc:
        return failed(f"browser error: {exc.msg or exc.__class__.__name__}")
    finally:
        if driver is not None:
            driver.quit()


if __name__ == "__main__":
    account = input("Enter account id: ")
    print(json.dumps(get_bill_amount(account), ensure_ascii=False))
