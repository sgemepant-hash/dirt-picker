import os
import time
import requests
import instaloader

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
TARGET_USERNAME = os.environ["TARGET_USERNAME"]
IG_SESSIONID = os.environ.get("IG_SESSIONID", "")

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

    if IG_SESSIONID:
        print("Injecting Instagram session cookie...")
        L.context._session.cookies.set(
            "sessionid",
            IG_SESSIONID,
            domain=".instagram.com",
            path="/"
        )

    print(f"Scanning @{TARGET_USERNAME}...")
    profile = instaloader.Profile.from_username(L.context, TARGET_USERNAME)

    video_links = []
    for post in profile.get_posts():
        if post.is_video:
            link = f"https://www.instagram.com/reel/{post.shortcode}/"
            video_links.append(link)
            print(f"Grabbed ({len(video_links)}): {link}")
            time.sleep(2)  # Safer delay for cloud IPs

    if not video_links:
        print("No videos found.")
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
