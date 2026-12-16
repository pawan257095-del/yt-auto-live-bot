import os
import sys
import json
import asyncio
import datetime
import subprocess
import feedparser
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
import edge_tts

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
TODAY_STR = datetime.datetime.now(IST).strftime("%d %B %Y")

def get_youtube_service():
    token_data = json.loads(os.environ["YT_TOKEN_JSON"])
    creds = Credentials.from_authorized_user_info(token_data)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)

def fetch_top_news():
    feeds = [
        "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi",
        "https://feeds.feedburner.com/ndtvkhabar-latest"
    ]
    headlines = []
    for url in feeds:
        try:
            d = feedparser.parse(url)
            for entry in d.entries[:6]:
                headlines.append(entry.title)
        except Exception:
            pass
    return "\n".join(headlines[:10]) or "Bharat aur duniya ki aaj ki mukhya khabrein."

def generate_script(mode: str) -> dict:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    if mode == "news":
        raw_news = fetch_top_news()
        prompt = f"""
        Aaj ki tarikh {TODAY_STR} hai. Neeche di gayi taaza headlines ke aadhar par ek 8-10 minute ka crisp, engaging Hindi News Bulletin script likho (jo loop mein 30 min chalega).
        Headlines:
        {raw_news}

        Sirf valid JSON return karo is exact format mein:
        {{
          "yt_title": "Breaking Hindi News Live | {TODAY_STR} Ki Badi Khabrein | Top Headlines",
          "yt_description": "Aaj {TODAY_STR} ki desh aur duniya ki sabse badi khabrein live dekhein.",
          "tags": ["Hindi News Live", "Breaking News", "Aaj Ki Taaza Khabar", "India News"],
          "segments": [
            {{"headline": "Chhoti Screen Headline 1 (max 55 chars)", "narration": "Anchor ki poori Hindi narration is khabar par..."}},
            {{"headline": "Chhoti Screen Headline 2 (max 55 chars)", "narration": "Doosri khabar ki vistaar se jankari..."}}
          ]
        }}
        Kam se kam 8 segments likho. Roman ya simple Devanagari Hindi use karo jo TTS clearly padh sake.
        """
    else:
        prompt = f"""
        Aaj {TODAY_STR} ke liye bachhon ke liye 3 mazedaar Hindi Moral Stories (Panchatantra/Akbar-Birbal style) aur 5 Fun GK Riddles likho (total ~15-18 min narration jo loop mein 80 min chalega).
        Sirf valid JSON return karo is exact format mein:
        {{
          "yt_title": "Kids Hindi Moral Stories Live | {TODAY_STR} | Panchatantra Kahaniyan & Fun GK",
          "yt_description": "Bachhon ke liye seekh bhari Hindi kahaniyan aur mazedaar paheliyan live!",
          "tags": ["Hindi Moral Stories", "Kids Kahaniyan", "Panchatantra Stories", "Bachhon Ki Kahani"],
          "segments": [
            {{"headline": "Kahani 1: Sher Aur Chuha", "narration": "Ek samay ki baat hai..."}},
            {{"headline": "Fun GK Paheli #1", "narration": "Batao woh kaun si cheez hai..."}}
          ]
        }}
        Kam se kam 10 segments likho.
        """
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    return json.loads(resp.text)

async def synthesize_segments(segments, voice, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    audio_files = []
    for idx, seg in enumerate(segments):
        mp3_path = f"{out_dir}/seg_{idx:02d}.mp3"
        communicate = edge_tts.Communicate(seg["narration"], voice, rate="+5%")
        await communicate.save(mp3_path)
        audio_files.append(mp3_path)
    return audio_files

def render_card(headline: str, badge: str, size: tuple, bg_color: tuple, out_path: str):
    w, h = size
    img = Image.new("RGB", (w, h), bg_color)
    draw = ImageDraw.Draw(img)
    try:
        font_lg = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf", 54 if w > h else 48)
        font_sm = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", 32)
    except Exception:
        font_lg = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    # Header bar
    draw.rectangle([0, 0, w, 110], fill=(180, 20, 30))
    draw.text((40, 32), f"LIVE • {badge} • {TODAY_STR}", fill=(255, 255, 255), font=font_sm)

    # Center headline box
    margin = 60
    draw.rounded_rectangle([margin, h // 3, w - margin, (h // 3) + 280], radius=24, fill=(25, 30, 45), outline=(255, 200, 0), width=4)
    # Simple line wrap
    words = headline.split()
    lines, cur = [], ""
    max_chars = 36 if w > h else 24
    for word in words:
        if len(cur + " " + word) <= max_chars:
            cur = (cur + " " + word).strip()
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)

    y_text = (h // 3) + 45
    for line in lines[:3]:
        draw.text((margin + 40, y_text), line, fill=(255, 255, 255), font=font_lg)
        y_text += 72

    # Bottom ticker
    draw.rectangle([0, h - 80, w, h], fill=(15, 15, 20))
    draw.text((40, h - 58), "Subscribe for Daily Live Updates | Like & Share", fill=(255, 220, 80), font=font_sm)
    img.save(out_path)

def build_videos(segments, audio_files, badge, bg_color):
    os.makedirs("build", exist_ok=True)
    concat_16_9 = []
    concat_9_16 = []

    for idx, (seg, mp3) in enumerate(zip(segments, audio_files)):
        img_16 = f"build/card16_{idx:02d}.png"
        img_9 = f"build/card9_{idx:02d}.png"
        vid_16 = f"build/part16_{idx:02d}.mp4"
        vid_9 = f"build/part9_{idx:02d}.mp4"

        render_card(seg["headline"], badge, (1280, 720), bg_color, img_16)
        render_card(seg["headline"], badge, (720, 1280), bg_color, img_9)

        for img, vid in [(img_16, vid_16), (img_9, vid_9)]:
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img, "-i", mp3,
                "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p",
                "-shortest", vid
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        concat_16_9.append(f"file '{os.path.abspath(vid_16)}'")
        concat_9_16.append(f"file '{os.path.abspath(vid_9)}'")

    with open("build/list16.txt", "w") as f:
        f.write("\n".join(concat_16_9))
    with open("build/list9.txt", "w") as f:
        f.write("\n".join(concat_9_16))

    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "build/list16.txt", "-c", "copy", "show_16_9.mp4"], check=True)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "build/list9.txt", "-c", "copy", "show_9_16.mp4"], check=True)

def update_youtube_metadata(broadcast_id: str, data: dict, thumb_path: str):
    yt = get_youtube_service()
    vid_resp = yt.videos().list(part="snippet", id=broadcast_id).execute()
    if vid_resp.get("items"):
        snippet = vid_resp["items"][0]["snippet"]
        snippet["title"] = data["yt_title"][:100]
        snippet["description"] = data["yt_description"]
        snippet["tags"] = data["tags"]
        yt.videos().update(part="snippet", body={"id": broadcast_id, "snippet": snippet}).execute()
        yt.thumbnails().set(videoId=broadcast_id, media_body=MediaFileUpload(thumb_path)).execute()
        print(f"Updated YouTube metadata & thumbnail for {broadcast_id}")

def main():
    mode = sys.argv[1]  # "news" or "kids"
    data = generate_script(mode)
    voice = "hi-IN-MadhurNeural" if mode == "news" else "hi-IN-SwaraNeural"
    badge = "HINDI NEWS LIVE" if mode == "news" else "KIDS MORAL STORIES"
    bg_color = (12, 24, 48) if mode == "news" else (35, 18, 65)
    broadcast_id = os.environ["NEWS_BROADCAST_ID"] if mode == "news" else os.environ["KIDS_BROADCAST_ID"]

    audio_files = asyncio.run(synthesize_segments(data["segments"], voice, "build/audio"))
    build_videos(data["segments"], audio_files, badge, bg_color)
    update_youtube_metadata(broadcast_id, data, "build/card16_00.png")

if __name__ == "__main__":
    main()
