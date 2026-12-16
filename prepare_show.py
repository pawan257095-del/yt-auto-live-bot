import os
import sys
import json
import time
import asyncio
import datetime
import subprocess
import traceback
import feedparser
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
import edge_tts

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NOW_IST = datetime.datetime.now(IST)
TODAY_STR = NOW_IST.strftime("%d %B %Y")


def log(msg: str):
    ts = datetime.datetime.now(IST).strftime("%H:%M:%S IST")
    print(f"[{ts}] {msg}", flush=True)


def get_youtube_service():
    raw_token = os.environ.get("YT_TOKEN_JSON", "").strip()
    if not raw_token:
        raise ValueError("YT_TOKEN_JSON environment variable missing or empty.")

    token_data = json.loads(raw_token)
    creds = Credentials.from_authorized_user_info(token_data)
    if creds.expired and creds.refresh_token:
        log("Refreshing expired YouTube OAuth access token...")
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def fetch_top_news() -> str:
    feeds = [
        "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi",
        "https://feeds.feedburner.com/ndtvkhabar-latest",
        "https://www.amarujala.com/rss/breaking-news.xml",
    ]
    headlines = []
    for url in feeds:
        try:
            d = feedparser.parse(url)
            for entry in d.entries[:5]:
                title = entry.get("title", "").strip()
                if title and title not in headlines:
                    headlines.append(title)
        except Exception as e:
            log(f"Warning: RSS feed failed ({url}): {e}")

    if not headlines:
        return (
            "- Bharat mein digital infrastructure aur AI technology ka tezi se vistar.\n"
            "- Desh bhar mein mausam aur kisanon ke liye nayi sarkari yojanaon ki ghoshna.\n"
            "- Khel jagat mein Bharatiya team ki shandaar tayari aur aagami muqable.\n"
            "- Shiksha aur yuvaon ke liye naye rozgar aur startup avsar."
        )
    return "\n".join(f"- {h}" for h in headlines[:12])


def get_fallback_content(mode: str) -> dict:
    if mode == "news":
        return {
            "yt_title": f"Breaking Hindi News Live | {TODAY_STR} Ki Badi Khabrein | Top Headlines",
            "yt_description": f"Aaj {TODAY_STR} ki desh aur duniya ki sabse badi khabrein aur mukhya samachar live dekhein.",
            "thumb_headline": f"Aaj {TODAY_STR} Ki Sabse Badi Khabrein",
            "tags": ["Hindi News Live", "Breaking News", "Aaj Ki Taaza Khabar", "India News Live"],
            "segments": [
                {
                    "headline": f"Aaj {TODAY_STR} Ki Sabse Badi Khabrein Live",
                    "narration": f"Namaskar, swagat hai aapka aaj {TODAY_STR} ke vishesh Hindi news bulletin mein. Aaiye nazar dalte hain desh aur duniya ki sabse badi khabron par."
                },
                {
                    "headline": "Bharat Mein Digital Aur AI Kranti Ka Naya Daur",
                    "narration": "Bharat mein technology aur artificial intelligence ke kshetra mein tezi se naye badlav ho rahe hain, jisse yuvaon aur startups ko naye avsar mil rahe hain."
                },
                {
                    "headline": "Desh Bhar Ke Mausam Aur Kisanon Ke Liye Zaroori Update",
                    "narration": "Mausam vibhag ne uttar aur madhya Bharat ke kai rajyon mein badalte mausam ko lekar update jari kiya hai. Kisanon ko fasal suraksha ki salah di gayi hai."
                },
                {
                    "headline": "Khel Jagat Aur Vigyan Ke Pramukh Samachar",
                    "narration": "Khel aur antariksh vigyan ke kshetra mein Bharat lagatar naye kirtiman sthapit kar raha hai. Hamare saath jude rehne ke liye channel ko subscribe zaroor karein."
                },
            ],
        }
    return {
        "yt_title": f"Kids Hindi Moral Stories Live | {TODAY_STR} | Panchatantra Kahaniyan & Fun GK",
        "yt_description": f"Bachhon ke liye seekh bhari Hindi moral stories, Panchatantra kahaniyan aur mazedaar paheliyan live!",
        "thumb_headline": "3 Moral Stories + Fun GK Paheliyan",
        "tags": ["Hindi Moral Stories", "Kids Kahaniyan", "Panchatantra Stories", "Bachhon Ki Kahani"],
        "segments": [
            {
                "headline": "Kahani 1: Chalak Khargosh Aur Sher",
                "narration": "Ek ghane jungle mein ek ghamandi sher rehta tha. Ek din ek chhote se chalak khargosh ne apni buddhimatta se poore jungle ke jaanwaron ki jaan bacha li. Seekh: Buddhimatta taqat se badi hoti hai."
            },
            {
                "headline": "Kahani 2: Imandar Lakadhara",
                "narration": "Ek gareeb lakadhare ki kulhadi nadi mein gir gayi. Jal devta ne uski imandari se khush hokar use sone, chandi aur lohe teeno kulhadiyan de di. Seekh: Imandari ka fal hamesha meetha hota hai."
            },
            {
                "headline": "Kahani 3: Ekta Mein Bal Hai",
                "narration": "Ek kisan ne apne charon beton ko lakdiyon ka gathhar todne ko diya. Akeli lakdi aasani se toot gayi, par gathhar koi nahi tod paya. Seekh: Miljul kar rehne se har mushkil aasan ho jati hai."
            },
            {
                "headline": "Fun GK Paheli: Batao Main Kaun Hoon?",
                "narration": "Paheli: Aisi kaun si cheez hai jo jitni zyada badhti hai, utni hi kam hoti jati hai? Sochiye... Sahi jawab hai: Hamari Umra! Video pasand aaye toh like aur subscribe zaroor karein."
            },
        ],
    }


def generate_script(mode: str) -> dict:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        log("Warning: GEMINI_API_KEY missing, using fallback content.")
        return get_fallback_content(mode)

    client = genai.Client(api_key=api_key)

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
          "thumb_headline": "Thumbnail ke liye 4-6 words ki catchy headline",
          "tags": ["Hindi News Live", "Breaking News", "Aaj Ki Taaza Khabar", "India News"],
          "segments": [
            {{"headline": "Chhoti Screen Headline 1 (max 55 chars)", "narration": "Anchor ki poori Hindi narration is khabar par..."}},
            {{"headline": "Chhoti Screen Headline 2 (max 55 chars)", "narration": "Doosri khabar ki vistaar se jankari..."}}
          ]
        }}
        Rules:
        - Kam se kam 8 segments likho.
        - Narration saaf Hinglish ya aasan Hindi words mein likho taaki TTS engine bina atke clearly padh sake.
        - Koi markdown ya extra text JSON ke bahar mat likho.
        """
    else:
        prompt = f"""
        Aaj {TODAY_STR} ke liye bachhon ke liye 3 mazedaar Hindi Moral Stories (Panchatantra/Akbar-Birbal style) aur 5 Fun GK Riddles likho (total ~12-15 min narration jo loop mein 80 min chalega).
        Sirf valid JSON return karo is exact format mein:
        {{
          "yt_title": "Kids Hindi Moral Stories Live | {TODAY_STR} | Panchatantra Kahaniyan & Fun GK",
          "yt_description": "Bachhon ke liye seekh bhari Hindi kahaniyan aur mazedaar paheliyan live!",
          "thumb_headline": "3 Moral Stories + Fun GK Quiz",
          "tags": ["Hindi Moral Stories", "Kids Kahaniyan", "Panchatantra Stories", "Bachhon Ki Kahani"],
          "segments": [
            {{"headline": "Kahani 1: Sher Aur Chuha", "narration": "Ek samay ki baat hai..."}},
            {{"headline": "Fun GK Paheli #1", "narration": "Batao woh kaun si cheez hai..."}}
          ]
        }}
        Rules:
        - Kam se kam 10 segments likho.
        - Har kahani ke ant mein ek achhi moral seekh zaroor ho.
        - Narration saaf Hinglish ya aasan Hindi words mein likho taaki TTS clearly padh sake.
        """

    for attempt in range(1, 4):
        try:
            log(f"Calling Gemini API (attempt {attempt}/3) for mode={mode}...")
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            text = (resp.text or "").strip()
            if text.startswith("```"):
                text = text.strip("`").replace("json", "", 1).strip()
            data = json.loads(text)
            if isinstance(data.get("segments"), list) and len(data["segments"]) >= 2:
                log(f"Generated {len(data['segments'])} segments successfully.")
                return data
        except Exception as e:
            log(f"Gemini attempt {attempt} failed: {e}")
            time.sleep(3 * attempt)

    log("All Gemini attempts failed. Switching to safe fallback content.")
    return get_fallback_content(mode)


async def synthesize_single_segment(text: str, voice: str, out_path: str):
    clean_text = text.strip() or "Swagat hai aapka hamare live stream mein."
    for attempt in range(1, 4):
        try:
            communicate = edge_tts.Communicate(clean_text, voice, rate="+4%")
            await communicate.save(out_path)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 500:
                return
        except Exception as e:
            log(f"TTS retry {attempt}/3 for {out_path}: {e}")
            await asyncio.sleep(2 * attempt)

    log(f"Generating fallback silent audio for {out_path}")
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "5", "-c:a", "libmp3lame", out_path
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def synthesize_segments(segments: list, voice: str, out_dir: str) -> list:
    os.makedirs(out_dir, exist_ok=True)
    audio_files = []
    for idx, seg in enumerate(segments):
        mp3_path = os.path.join(out_dir, f"seg_{idx:02d}.mp3")
        await synthesize_single_segment(seg.get("narration", ""), voice, mp3_path)
        audio_files.append(mp3_path)
    return audio_files


def load_fonts(w: int, h: int, scale: float = 1.0):
    font_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    reg_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    lg_size = int((52 if w > h else 44) * scale)
    sm_size = int((30 if w > h else 26) * scale)

    font_lg = ImageFont.load_default()
    font_sm = ImageFont.load_default()

    for path in font_candidates:
        if os.path.exists(path):
            font_lg = ImageFont.truetype(path, lg_size)
            break
    for path in reg_candidates:
        if os.path.exists(path):
            font_sm = ImageFont.truetype(path, sm_size)
            break
    return font_lg, font_sm


def wrap_lines(text: str, max_chars: int) -> list:
    words = (text or "").strip().split()
    lines, cur = [], ""
    for word in words:
        if len((cur + " " + word).strip()) <= max_chars:
            cur = (cur + " " + word).strip()
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def render_card(headline: str, badge: str, size: tuple, bg_color: tuple, accent_color: tuple, out_path: str):
    w, h = size
    img = Image.new("RGB", (w, h), bg_color)
    draw = ImageDraw.Draw(img)
    font_lg, font_sm = load_fonts(w, h)

    header_h = 100 if w > h else 120
    draw.rectangle([0, 0, w, header_h], fill=accent_color)
    draw.text((36, 30 if w > h else 42), f"LIVE • {badge} • {TODAY_STR}", fill=(255, 255, 255), font=font_sm)

    margin = 55 if w > h else 40
    box_top = int(h * 0.28)
    box_bottom = int(h * 0.72)
    draw.rounded_rectangle(
        [margin, box_top, w - margin, box_bottom],
        radius=24,
        fill=(22, 28, 44),
        outline=(255, 205, 50),
        width=4,
    )

    lines = wrap_lines(headline or badge, 34 if w > h else 21)
    y_text = box_top + 48
    line_step = 70 if w > h else 62
    for line in lines[:4]:
        draw.text((margin + 36, y_text), line, fill=(255, 255, 255), font=font_lg)
        y_text += line_step

    footer_h = 76 if w > h else 95
    draw.rectangle([0, h - footer_h, w, h], fill=(12, 14, 22))
    footer_txt = "Subscribe for Daily Live Updates • Like & Share" if w > h else "Subscribe • Like & Share Live"
    draw.text((36, h - footer_h + 22), footer_txt, fill=(255, 220, 80), font=font_sm)

    img.save(out_path, format="PNG")


def render_cover_thumbnail(mode: str, thumb_headline: str, bg_color: tuple, accent_color: tuple, out_path: str):
    w, h = 1280, 720
    img = Image.new("RGB", (w, h), bg_color)
    draw = ImageDraw.Draw(img)
    font_xl, font_sm = load_fonts(w, h, scale=1.35)

    # Outer border
    draw.rectangle([14, 14, w - 14, h - 14], outline=(255, 210, 40), width=8)

    # Top LIVE pill badge
    slot_label = "LIVE AT 8:00 PM • BREAKING HINDI NEWS" if mode == "news" else "LIVE AT 8:35 PM • KIDS MORAL STORIES"
    draw.rounded_rectangle([48, 44, w - 48, 134], radius=18, fill=accent_color)
    draw.text((76, 68), slot_label, fill=(255, 255, 255), font=font_sm)

    # Big center headline
    lines = wrap_lines(thumb_headline, 26)
    y_text = 195
    for line in lines[:3]:
        draw.text((64, y_text), line, fill=(255, 255, 255), font=font_xl)
        y_text += 95

    # Bottom date & CTA strip
    draw.rounded_rectangle([48, h - 135, w - 48, h - 45], radius=16, fill=(255, 210, 40))
    draw.text((76, h - 112), f"{TODAY_STR}  |  WATCH LIVE NOW", fill=(15, 20, 35), font=font_sm)

    img.save(out_path, format="PNG")


def build_videos(segments: list, audio_files: list, badge: str, bg_color: tuple, accent_color: tuple):
    os.makedirs("build", exist_ok=True)
    concat_16_9 = []
    concat_9_16 = []

    for idx, (seg, mp3) in enumerate(zip(segments, audio_files)):
        img_16 = f"build/card16_{idx:02d}.png"
        img_9 = f"build/card9_{idx:02d}.png"
        vid_16 = f"build/part16_{idx:02d}.mp4"
        vid_9 = f"build/part9_{idx:02d}.mp4"

        headline = seg.get("headline", badge)
        render_card(headline, badge, (1280, 720), bg_color, accent_color, img_16)
        render_card(headline, badge, (720, 1280), bg_color, accent_color, img_9)

        for img, vid in [(img_16, vid_16), (img_9, vid_9)]:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loop", "1", "-framerate", "2", "-i", img, "-i", mp3,
                    "-c:v", "libx264", "-tune", "stillimage", "-preset", "ultrafast",
                    "-r", "30", "-g", "60",
                    "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                    "-pix_fmt", "yuv420p", "-shortest", vid
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        concat_16_9.append(f"file '{os.path.abspath(vid_16)}'")
        concat_9_16.append(f"file '{os.path.abspath(vid_9)}'")

    with open("build/list16.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(concat_16_9))
    with open("build/list9.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(concat_9_16))

    log("Concatenating 16:9 and 9:16 master videos...")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "build/list16.txt", "-c", "copy", "show_16_9.mp4"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "build/list9.txt", "-c", "copy", "show_9_16.mp4"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    log("Master videos ready: show_16_9.mp4 & show_9_16.mp4")


def build_rich_description(mode: str, data: dict) -> str:
    highlights = "\n".join(
        f"• {s.get('headline', '').strip()}"
        for s in data.get("segments", [])
        if s.get("headline")
    )
    hashtags = (
        "#HindiNews #LiveNews #BreakingNews #AajKiTaazaKhabar #IndiaNews"
        if mode == "news"
        else "#HindiStories #MoralStories #KidsKahaniyan #Panchatantra #KidsLearning"
    )
    return f"{data['yt_description']}\n\nAaj Ke Mukhya Highlights:\n{highlights}\n\n{hashtags}"[:4900]


def schedule_or_update_broadcast(mode: str, existing_broadcast_id: str, stream_key: str, data: dict, thumb_path: str):
    try:
        yt = get_youtube_service()
        now_ist = datetime.datetime.now(IST)
        target_id = None
        rich_desc = build_rich_description(mode, data)

        if existing_broadcast_id:
            bc_resp = yt.liveBroadcasts().list(part="id,status", id=existing_broadcast_id).execute()
            items = bc_resp.get("items", [])
            if items and items[0]["status"]["lifeCycleStatus"] in ["ready", "created", "testing", "live"]:
                target_id = existing_broadcast_id
                log(f"Using existing upcoming broadcast: {target_id}")

        if not target_id:
            hour, minute = (20, 0) if mode == "news" else (20, 35)
            start_time = now_ist.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if start_time <= now_ist:
                start_time = now_ist + datetime.timedelta(minutes=3)

            log(f"Creating new daily broadcast scheduled for {start_time.isoformat()}...")
            new_bc = yt.liveBroadcasts().insert(
                part="snippet,status,contentDetails",
                body={
                    "snippet": {
                        "title": data["yt_title"][:100],
                        "description": rich_desc,
                        "scheduledStartTime": start_time.isoformat(),
                    },
                    "status": {
                        "privacyStatus": "public",
                        "selfDeclaredMadeForKids": False,
                    },
                    "contentDetails": {
                        "enableAutoStart": True,
                        "enableAutoStop": True,
                        "enableDvr": True,
                    },
                },
            ).execute()
            target_id = new_bc["id"]
            log(f"Created new broadcast ID: {target_id}")

            if stream_key:
                streams = yt.liveStreams().list(part="id,cdn", mine=True).execute()
                for s in streams.get("items", []):
                    if s.get("cdn", {}).get("ingestionInfo", {}).get("streamName") == stream_key:
                        yt.liveBroadcasts().bind(
                            part="id,contentDetails",
                            id=target_id,
                            streamId=s["id"],
                        ).execute()
                        log(f"Bound broadcast {target_id} to stream {s['id']}")
                        break

        vid_list = yt.videos().list(part="snippet", id=target_id).execute()
        if vid_list.get("items"):
            snippet = vid_list["items"][0]["snippet"]
            snippet["title"] = data["yt_title"][:100]
            snippet["description"] = rich_desc
            snippet["tags"] = data.get("tags", [])[:15]
            yt.videos().update(part="snippet", body={"id": target_id, "snippet": snippet}).execute()
            log(f"Updated YouTube title, description & tags for {target_id}")

        if os.path.exists(thumb_path):
            try:
                yt.thumbnails().set(
                    videoId=target_id,
                    media_body=MediaFileUpload(thumb_path, mimetype="image/png"),
                ).execute()
                log(f"Uploaded custom HD thumbnail for {target_id}")
            except HttpError as te:
                log(f"Warning: Thumbnail upload skipped: {te}")

    except Exception as e:
        log(f"Warning: YouTube metadata/broadcast update encountered an error: {e}")
        traceback.print_exc()


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("news", "kids"):
        raise SystemExit("Usage: python prepare_show.py [news|kids]")

    mode = sys.argv[1]
    log(f"=== Starting prepare_show.py in '{mode}' mode ===")

    data = generate_script(mode)

    if mode == "news":
        voice = "hi-IN-MadhurNeural"
        badge = "HINDI NEWS LIVE"
        bg_color = (12, 24, 48)
        accent_color = (190, 22, 34)
        broadcast_id = os.environ.get("NEWS_BROADCAST_ID", "").strip()
        stream_key = os.environ.get("NEWS_KEY_16_9", "").strip()
    else:
        voice = "hi-IN-SwaraNeural"
        badge = "KIDS MORAL STORIES"
        bg_color = (34, 18, 66)
        accent_color = (220, 110, 20)
        broadcast_id = os.environ.get("KIDS_BROADCAST_ID", "").strip()
        stream_key = os.environ.get("KIDS_KEY_16_9", "").strip()

    audio_files = asyncio.run(synthesize_segments(data["segments"], voice, "build/audio"))
    build_videos(data["segments"], audio_files, badge, bg_color, accent_color)

    thumb_path = "build/thumb_cover.png"
    thumb_headline = data.get("thumb_headline") or data["segments"][0].get("headline", badge)
    render_cover_thumbnail(mode, thumb_headline, bg_color, accent_color, thumb_path)

    schedule_or_update_broadcast(mode, broadcast_id, stream_key, data, thumb_path)

    log(f"=== Completed prepare_show.py for '{mode}' ===")


if __name__ == "__main__":
    main()
