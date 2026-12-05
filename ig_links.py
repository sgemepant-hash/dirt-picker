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
    while True:
        res = requests.post(url, json=payload)
        if res.status_code == 200:
            break
        elif res.status_code == 429:
            # Handle Telegram rate limit automatically
            retry_after = res.json().get("parameters", {}).get("retry_after", 5)
            print(f"Telegram rate limit hit—waiting {retry_after}s...")
            time.sleep(retry_after + 1)
        else:
            print(f"Telegram error: {res.text}")
            break

def main():
    if not IG_USER or not IG_PASS:
        print("ERROR: IG_USER or IG_PASS secret is missing or empty!")
        return

    # Preserve chronological grid order using a list instead of a set
    video_links = []
    seen = set()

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

        user_input = page.locator('input[name="username"], input[name="email"], input[type="text"]').first
        pass_input = page.locator('input[name="password"], input[name="pass"], input[type="password"]').first

        user_input.fill(IG_USER)
        pass_input.fill(IG_PASS)
        pass_input.press("Enter")
        page.wait_for_timeout(8000)

        # Dismiss "Save your login info?" popup if it appears
        not_now = page.locator('button:has-text("Not Now"), div[role="button"]:has-text("Not Now")')
        if not_now.count() > 0:
            not_now.first.click()
            page.wait_for_timeout(2000)

        print(f"Opening @{TARGET_USERNAME} reels...")
        page.goto(f"https://www.instagram.com/{TARGET_USERNAME}/reels/", wait_until="domcontentloaded")
        page.wait_for_timeout(5000)

        # Scroll down aggressively and nudge scroll position to trigger all lazy-loaded batches
        unchanged_scrolls = 0
        last_count = 0

        while unchanged_scrolls < 8:
            hrefs = page.eval_on_selector_all(
                'a[href*="/reel/"], a[href*="/p/"]',
                "els => els.map(e => e.getAttribute('href'))"
            )
            for href in hrefs:
                if href and ("/reel/" in href or "/p/" in href):
                    clean_path = href.split("?")[0]
                    shortcode = [part for part in clean_path.split("/") if part][-1]
                    full_url = f"https://www.instagram.com/reel/{shortcode}/"
                    if full_url not in seen:
                        seen.add(full_url)
                        video_links.append(full_url)

            current_count = len(video_links)
            print(f"Collected {current_count} links so far...")

            if current_count == last_count:
                unchanged_scrolls += 1
                # Small scroll-up then scroll-down nudge to unstick Instagram's IntersectionObserver
                page.evaluate("window.scrollBy(0, -400)")
                page.wait_for_timeout(1000)
            else:
                unchanged_scrolls = 0
                last_count = current_count

            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.keyboard.press("End")
            page.wait_for_timeout(4000)

        browser.close()

    if not video_links:
        print("No video links found.")
        return

    print(f"Sending {len(video_links)} links individually to Telegram...")
    for idx, link in enumerate(video_links, start=1):
        send_message(link)
        print(f"Sent ({idx}/{len(video_links)}): {link}")
        time.sleep(1.2)  # Safe pacing for 118 individual Telegram messages

    print("Done! All links sent individually to Telegram.")

if __name__ == "__main__":
    main()
