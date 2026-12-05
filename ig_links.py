import os
import time
import urllib.parse
import requests
import instaloader

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
TARGET_USERNAME = os.environ["TARGET_USERNAME"]
IG_SESSIONID = os.environ.get("IG_SESSIONID", "").strip()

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
    L = instaloader.Instaloader(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )

    if IG_SESSIONID:
        print("Injecting full Instagram session...")
        # Extract numeric user ID from the start of sessionid (format: <user_id>%3A... or <user_id>:...)
        decoded_session = urllib.parse.unquote(IG_SESSIONID)
        ds_user_id = decoded_session.split(":")[0]

        cookies = {
            "sessionid": IG_SESSIONID,
            "ds_user_id": ds_user_id,
            "csrftoken": "missing",
        }
        for name, val in cookies.items():
            L.context._session.cookies.set(name, val, domain=".instagram.com", path="/")

        # Forces instaloader out of anonymous_session mode
        L.context.username = ds_user_id
        test_user = L.test_login()
        if test_user:
            L.context.username = test_user
            print(f"Authenticated as @{test_user}")
        else:
            print("Warning: sessionid rejected or expired—Instagram may have invalidated the session from a new IP.")

    print(f"Scanning @{TARGET_USERNAME}...")
    profile = instaloader.Profile.from_username(L.context, TARGET_USERNAME)

    video_links = []
    for post in profile.get_posts():
        if post.is_video:
            link = f"https://www.instagram.com/reel/{post.shortcode}/"
            video_links.append(link)
            print(f"Grabbed ({len(video_links)}): {link}")
            time.sleep(2)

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
