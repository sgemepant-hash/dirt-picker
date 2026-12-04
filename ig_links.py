import os
import time
import requests
import instaloader

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
TARGET_USERNAME = os.environ["TARGET_USERNAME"]
IG_USER = os.environ.get("IG_USER", "")
IG_PASS = os.environ.get("IG_PASS", "")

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
    L = instaloader.Instaloader()

    if IG_USER and IG_PASS:
        print(f"Logging in as {IG_USER}...")
        L.login(IG_USER, IG_PASS)

    print(f"Scanning @{TARGET_USERNAME}...")
    profile = instaloader.Profile.from_username(L.context, TARGET_USERNAME)

    video_links = []
    for post in profile.get_posts():
        if post.is_video:
            link = f"https://www.instagram.com/reel/{post.shortcode}/"
            video_links.append(link)
            print(f"Grabbed ({len(video_links)}): {link}")
            time.sleep(1.5)  # Slightly slower delay to reduce datacenter IP rate-limits

    if not video_links:
        print("No videos found. Instagram likely blocked the unauthenticated datacenter IP—add IG_USER and IG_PASS secrets.")
        return

    print(f"Sending {len(video_links)} links to Telegram...")
    chunk_size = 30
    for i in range(0, len(video_links), chunk_size):
        batch = "\n".join(video_links[i:i + chunk_size])
        send_message(batch)
        time.sleep(1)

    print("Done!")

if __name__ == "__main__":
    main()
