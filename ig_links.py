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

def main():
    video_links = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900}
        )
        page = context.new_page()

        # Log in natively from GitHub's IP so the session isn't flagged for an IP jump
        if IG_USER and IG_PASS:
            print(f"Logging in as {IG_USER}...")
            page.goto("https://www.instagram.com/accounts/login/", wait_until="networkidle")
            page.wait_for_timeout(3000)

            page.fill('input[name="username"]', IG_USER)
            page.fill('input[name="password"]', IG_PASS)
            page.click('button[type="submit"]')
            page.wait_for_timeout(6000)

            if "challenge" in page.url or "two_factor" in page.url:
                print(f"Blocked by checkpoint/2FA at URL: {page.url}")
                browser.close()
                return
            print("Login step completed.")

        print(f"Opening @{TARGET_USERNAME} profile...")
        page.goto(f"https://www.instagram.com/{TARGET_USERNAME}/reels/", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)

        if "accounts/login" in page.url:
            print("Redirected to login page—burner credentials failed or hit a checkpoint.")
            browser.close()
            return

        # Scroll down repeatedly to load all Reels/video posts in the DOM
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
        print("No video links found. Check if the target profile has Reels or if the account is private.")
        return

    print(f"Sending {len(sorted_links)} links to Telegram...")
    for i in range(0, len(sorted_links), 30):
        batch = "\n".join(sorted_links[i:i + 30])
        send_message(batch)
        time.sleep(1)

    print("Done! All links sent to Telegram.")

if __name__ == "__main__":
    main()
