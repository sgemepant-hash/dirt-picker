import os
import re
import subprocess
import time
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
MAX_LINKS_PER_ACCOUNT = 12

RAW_USERNAMES = os.environ.get("TARGET_USERNAMES") or os.environ.get("TARGET_USERNAME", "")
USERNAMES = [u.strip().lstrip("@") for u in RAW_USERNAMES.split(",") if u.strip()]

def rotate_warp():
    print("Rotating Cloudflare WARP IP...")
    subprocess.run(["warp-cli", "--accept-tos", "disconnect"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    subprocess.run(["warp-cli", "--accept-tos", "connect"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(5)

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

def scrape_preview_12(browser, username):
    video_links = []
    seen = set()

    def add_shortcode(code):
        if len(video_links) >= MAX_LINKS_PER_ACCOUNT:
            return
        if not code or len(code) < 5:
            return
        full_url = f"https://www.instagram.com/reel/{code}/"
        if full_url not in seen:
            seen.add(full_url)
            video_links.append(full_url)

    # Fresh isolated browser context per account so cookies/storage don't carry over
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        viewport={"width": 1280, "height": 1400},
        locale="en-US"
    )
    page = context.new_page()
    page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

    def handle_response(response):
        if len(video_links) >= MAX_LINKS_PER_ACCOUNT:
            return
        try:
            url = response.url
            if any(k in url for k in ["graphql", "/api/v1/feed/", "/api/v1/clips/", "web_profile_info"]):
                text = response.text()
                for match in re.finditer(r'"code"\s*:\s*"([A-Za-z0-9_-]{8,15})"', text):
                    add_shortcode(match.group(1))
                for match in re.finditer(r'"shortcode"\s*:\s*"([A-Za-z0-9_-]{8,15})"', text):
                    add_shortcode(match.group(1))
        except Exception:
            pass

    page.on("response", handle_response)

    for tab_url in [
        f"https://www.instagram.com/{username}/",
        f"https://www.instagram.com/{username}/reels/"
    ]:
        if len(video_links) >= MAX_LINKS_PER_ACCOUNT:
            break

        print(f"[@{username}] Loading no-login preview: {tab_url}")
        page.goto(tab_url, wait_until="domcontentloaded")
        page.wait_for_timeout(4500)

        for selector in [
            'button:has-text("Allow all cookies")',
            'button:has-text("Decline optional cookies")',
            'div[role="dialog"] svg[aria-label="Close"]',
            '[aria-label="Close"]'
        ]:
            el = page.locator(selector)
            if el.count() > 0:
                try:
                    el.first.click(timeout=1000)
                    page.wait_for_timeout(500)
                except Exception:
                    pass

        if "accounts/login" in page.url:
            print(f"[@{username}] Redirected to login on {tab_url}.")
            continue

        hrefs = page.eval_on_selector_all(
            'a[href*="/reel/"], a[href*="/p/"]',
            "els => els.map(e => e.getAttribute('href'))"
        )
        for href in hrefs:
            if len(video_links) >= MAX_LINKS_PER_ACCOUNT:
                break
            if href and ("/reel/" in href or "/p/" in href):
                clean_path = href.split("?")[0]
                parts = [part for part in clean_path.split("/") if part]
                if parts:
                    add_shortcode(parts[-1])

    context.close()
    return video_links[:MAX_LINKS_PER_ACCOUNT]

def main():
    if not USERNAMES:
        print("ERROR: No usernames found in TARGET_USERNAMES!")
        return

    print(f"Grabbing top {MAX_LINKS_PER_ACCOUNT} preview links for {len(USERNAMES)} accounts...")
    total_sent = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            proxy={"server": "socks5://127.0.0.1:40000"},
            args=["--disable-blink-features=AutomationControlled"]
        )

        for acc_idx, username in enumerate(USERNAMES, start=1):
            print(f"\n--- Account {acc_idx}/{len(USERNAMES)}: @{username} ---")
            if acc_idx > 1:
                rotate_warp()

            links = scrape_preview_12(browser, username)

            # One automatic retry with a fresh WARP IP if Instagram threw a login redirect
            if not links:
                print(f"[@{username}] 0 links on first try—rotating WARP and retrying once...")
                rotate_warp()
                links = scrape_preview_12(browser, username)

            if not links:
                print(f"[@{username}] 0 links found after retry.")
                send_message(f"⚠️ @{username}: 0 preview links found.")
                continue

            send_message(f"📂 @{username} ({len(links)} links):")
            time.sleep(1.2)

            for idx, link in enumerate(links, start=1):
                send_message(link)
                total_sent += 1
                print(f"[@{username}] Sent ({idx}/{len(links)}): {link}")
                time.sleep(1.2)

        browser.close()

    send_message(f"✅ Finished: {total_sent}/{len(USERNAMES) * MAX_LINKS_PER_ACCOUNT} links delivered across {len(USERNAMES)} accounts.")
    print("\nDone! All 8 accounts processed.")

if __name__ == "__main__":
    main()
