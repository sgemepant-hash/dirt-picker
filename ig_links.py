import os
import time
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
TARGET_USERNAME = os.environ["TARGET_USERNAME"].strip()
IG_USER = os.environ.get("IG_USER", "").strip()
IG_PASS = os.environ.get("IG_PASS", "").strip()

def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "disable_web_page_preview": True
    }
    res = requests.post(url, json=payload)
    if res.status_code != 200:
        print(f"Telegram error: {res.text}")

def send_debug_photo(photo_path, caption):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    with open(photo_path, "rb") as img:
        requests.post(url, data={"chat_id": CHAT_ID, "caption": caption}, files={"photo": img})

def main():
    if not IG_USER or not IG_PASS:
        print("ERROR: IG_USER or IG_PASS secret is missing or empty!")
        return

    video_links = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            locale="en-US"
        )
        page = context.new_page()
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        print(f"Logging in as {IG_USER}...")
        page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)

        # Dismiss cookie banner if present
        for btn_text in ["Allow all cookies", "Accept All", "Decline optional cookies", "Only allow essential cookies"]:
            btn = page.locator(f'button:has-text("{btn_text}")')
            if btn.count() > 0:
                btn.first.click()
                page.wait_for_timeout(1500)
                break

        # Match either classic (name="username") or newer React (name="email" / type="text") login inputs
        user_input = page.locator('input[name="username"], input[name="email"], input[type="text"]').first
        pass_input = page.locator('input[name="password"], input[name="pass"], input[type="password"]').first

        if user_input.count() == 0:
            print(f"Login inputs not found! Page title: '{page.title()}' | URL: {page.url}")
            page.screenshot(path="debug.png")
            send_debug_photo("debug.png", f"IG blocked login render on GitHub IP.\nTitle: {page.title()}\nURL: {page.url}")
            browser.close()
            return

        user_input.fill(IG_USER)
        pass_input.fill(IG_PASS)
        pass_input.press("Enter")
        page.wait_for_timeout(8000)

        print(f"Post-login URL: {page.url} | Title: {page.title()}")
        if "accounts/login" in page.url or "challenge" in page.url or "two_factor" in page.url or "suspended" in page.url:
            page.screenshot(path="debug.png")
            send_debug_photo("debug.png", f"Login stopped at checkpoint/error.\nURL: {page.url}")
            browser.close()
            return

        print(f"Opening @{TARGET_USERNAME} reels...")
        page.goto(f"https://www.instagram.com/{TARGET_USERNAME}/reels/", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)

        if "accounts/login" in page.url:
            print("Redirected back to login page.")
            browser.close()
            return

        unchanged_scrolls = 0
        last_count = 0

        while unchanged_scrolls < 5:
            hrefs = page.eval_on_selector_all(
                'a[href*="/reel/"], a[href*="/p/"]',
                "els => els.map(e => e.getAttribute('href'))"
            )
            for href in hrefs:
                if href and ("/reel/" in href or "/p/" in href):
                    clean_path = href.split("?")[0]
                    shortcode = [part for part in clean_path.split("/") if part][-1]
                    video_links.add(f"https://www.instagram.com/reel/{shortcode}/")

            current_count = len(video_links)
            print(f"Collected {current_count} links so far...")

            if current_count == last_count:
                unchanged_scrolls += 1
            else:
                unchanged_scrolls = 0
                last_count = current_count

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(2500)

        browser.close()

    sorted_links = sorted(video_links)
    if not sorted_links:
        print("No video links found.")
        return

    print(f"Sending {len(sorted_links)} links to Telegram...")
    for i in range(0, len(sorted_links), 30):
        batch = "\n".join(sorted_links[i:i + 30])
        send_message(batch)
        time.sleep(1)

    print("Done! All links sent to Telegram.")

if __name__ == "__main__":
    main()
