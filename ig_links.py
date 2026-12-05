import os
import re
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
    while True:
        res = requests.post(url, json=payload)
        if res.status_code == 200:
            break
        elif res.status_code == 429:
            retry_after = res.json().get("parameters", {}).get("retry_after", 5)
            print(f"Telegram rate limit hit—waiting {retry_after}s...")
            time.sleep(retry_after + 1)
        else:
            print(f"Telegram error: {res.text}")
            break

def send_debug_photo(photo_path, caption):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    with open(photo_path, "rb") as img:
        requests.post(url, data={"chat_id": CHAT_ID, "caption": caption[:1024]}, files={"photo": img})

def main():
    if not IG_USER or not IG_PASS:
        print("ERROR: IG_USER or IG_PASS secret is missing or empty!")
        return

    video_links = []
    seen = set()

    def add_shortcode(code):
        if not code or len(code) < 5:
            return
        full_url = f"https://www.instagram.com/reel/{code}/"
        if full_url not in seen:
            seen.add(full_url)
            video_links.append(full_url)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 1400},
            locale="en-US"
        )
        page = context.new_page()
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        # Intercept Instagram's internal GraphQL / API feed responses directly
        def handle_response(response):
            try:
                url = response.url
                if any(k in url for k in ["graphql", "/api/v1/feed/", "/api/v1/clips/", "web_profile_info"]):
                    text = response.text()
                    # Extract video post shortcodes from JSON payloads
                    for match in re.finditer(r'"code"\s*:\s*"([A-Za-z0-9_-]{8,15})"', text):
                        add_shortcode(match.group(1))
                    for match in re.finditer(r'"shortcode"\s*:\s*"([A-Za-z0-9_-]{8,15})"', text):
                        add_shortcode(match.group(1))
            except Exception:
                pass

        page.on("response", handle_response)

        print(f"Logging in as {IG_USER}...")
        page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)

        for btn_text in ["Allow all cookies", "Accept All", "Decline optional cookies", "Only allow essential cookies"]:
            btn = page.locator(f'button:has-text("{btn_text}")')
            if btn.count() > 0:
                btn.first.click()
                page.wait_for_timeout(1500)
                break

        user_input = page.locator('input[name="username"], input[name="email"], input[type="text"]').first
        pass_input = page.locator('input[name="password"], input[name="pass"], input[type="password"]').first

        user_input.fill(IG_USER)
        pass_input.fill(IG_PASS)
        pass_input.press("Enter")
        page.wait_for_timeout(8000)

        print(f"Post-login URL: {page.url}")

        # Dismiss "Save your login info?" if shown
        not_now = page.locator('button:has-text("Not Now"), div[role="button"]:has-text("Not Now")')
        if not_now.count() > 0:
            not_now.first.click()
            page.wait_for_timeout(2000)

        # Open main profile page (captures all posts + Reels via API interception)
        profile_url = f"https://www.instagram.com/{TARGET_USERNAME}/"
        print(f"Opening {profile_url}...")
        page.goto(profile_url, wait_until="domcontentloaded")
        page.wait_for_timeout(6000)

        # Scroll down to trigger all GraphQL pagination calls
        unchanged_scrolls = 0
        last_count = 0

        while unchanged_scrolls < 8:
            # Also grab any visible <a> hrefs in the DOM as a backup
            hrefs = page.eval_on_selector_all(
                'a[href*="/reel/"], a[href*="/p/"]',
                "els => els.map(e => e.getAttribute('href'))"
            )
            for href in hrefs:
                if href and ("/reel/" in href or "/p/" in href):
                    clean_path = href.split("?")[0]
                    parts = [part for part in clean_path.split("/") if part]
                    if parts:
                        add_shortcode(parts[-1])

            current_count = len(video_links)
            print(f"Collected {current_count} links so far...")

            if current_count == last_count:
                unchanged_scrolls += 1
                page.evaluate("window.scrollBy(0, -500)")
                page.wait_for_timeout(1000)
            else:
                unchanged_scrolls = 0
                last_count = current_count

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.keyboard.press("End")
            page.wait_for_timeout(4000)

        if not video_links:
            print(f"Still 0 links. Current URL: {page.url} | Title: {page.title()}")
            page.screenshot(path="debug.png")
            send_debug_photo("debug.png", f"0 links found.\nURL: {page.url}\nTitle: {page.title()}")
            browser.close()
            return

        browser.close()

    print(f"Sending {len(video_links)} links individually to Telegram...")
    for idx, link in enumerate(video_links, start=1):
        send_message(link)
        print(f"Sent ({idx}/{len(video_links)}): {link}")
        time.sleep(1.2)

    print("Done! All links sent individually to Telegram.")

if __name__ == "__main__":
    main()
