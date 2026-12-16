import os
import sys
import io
import json
import time
import asyncio
import datetime
import subprocess
import traceback
import feedparser
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from google import genai
from google.genai import types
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
                    "visual_prompt": "Modern Indian television news studio broadcast background, glowing globe, blue and red lighting, clean professional graphic, no text",
                    "narration": f"Namaskar, swagat hai aapka aaj {TODAY_STR} ke vishesh Hindi news bulletin mein. Aaiye nazar dalte hain desh aur duniya ki sabse badi khabron par."
                },
                {
                    "headline": "Bharat Mein Digital Aur AI Kranti Ka Naya Daur",
                    "visual_prompt": "Futuristic digital India technology network, glowing circuit lines over map of India, dark blue sleek aesthetic, no text",
                    "narration": "Bharat mein technology aur artificial intelligence ke kshetra mein tezi se naye badlav ho rahe hain, jisse yuvaon aur startups ko naye avsar mil rahe hain."
                },
                {
                    "headline": "Desh Bhar Ke Mausam Aur Kisanon Ke Liye Zaroori Update",
                    "visual_prompt": "Lush green Indian agricultural fields at sunrise with dramatic weather clouds and satellite radar waves, cinematic broadcast visual, no text",
                    "narration": "Mausam vibhag ne uttar aur madhya Bharat ke kai rajyon mein badalte mausam ko lekar update jari kiya hai. Kisanon ko fasal suraksha ki salah di gayi hai."
                },
                {
                    "headline": "Khel Jagat Aur Vigyan Ke Pramukh Samachar",
                    "visual_prompt": "Cricket stadium floodlights and space rocket launch split concept, vibrant dramatic lighting, broadcast graphic style, no text",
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
                "visual_prompt": "Cute 3D Pixar style illustration of a clever little white rabbit talking bravely to a big lion in a colorful sunlit Indian jungle, no text",
                "narration": "Ek ghane jungle mein ek ghamandi sher rehta tha. Ek din ek chhote se chalak khargosh ne apni buddhimatta se poore jungle ke jaanwaron ki jaan bacha li. Seekh: Buddhimatta taqat se badi hoti hai."
            },
            {
                "headline": "Kahani 2: Imandar Lakadhara",
                "visual_prompt": "Colorful 3D storybook illustration of a humble Indian woodcutter near a sparkling blue river with a glowing golden axe, magical forest background, no text",
                "narration": "Ek gareeb lakadhare ki kulhadi nadi mein gir gayi. Jal devta ne uski imandari se khush hokar use sone, chandi aur lohe teeno kulhadiyan de di. Seekh: Imandari ka fal hamesha meetha hota hai."
            },
            {
                "headline": "Kahani 3: Ekta Mein Bal Hai",
                "visual_prompt": "Warm colorful 3D storybook illustration of an elderly Indian farmer teaching his four sons with a bundle of wooden sticks in a village courtyard, no text",
                "narration": "Ek kisan ne apne charon beton ko lakdiyon ka gathhar todne ko diya. Akeli lakdi aasani se toot gayi, par gathhar koi nahi tod paya. Seekh: Miljul kar rehne se har mushkil aasan ho jati hai."
            },
            {
                "headline": "Fun GK Paheli: Batao Main Kaun Hoon?",
                "visual_prompt": "Playful colorful 3D quiz background with glowing golden question marks, stars, and a cheerful cartoon owl professor, no text",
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
            {{
              "headline": "Chhoti Screen Headline 1 (max 55 chars)",
              "visual_prompt": "English prompt describing a clean news broadcast illustration for this news (strictly no text inside image)",
              "narration": "Anchor ki poori Hindi narration is khabar par..."
            }}
          ]
        }}
        Rules:
        - Kam se kam 8 segments likho.
        - Har segment mein ek short English 'visual_prompt' zaroor do (bina kisi text/words ke).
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
            {{
              "headline": "Kahani 1: Sher Aur Chuha",
              "visual_prompt": "Colorful 3D Pixar style storybook illustration of a lion and a cute little mouse in a sunny forest, no text",
              "narration": "Ek samay ki baat hai..."
            }}
          ]
        }}
        Rules:
        - Kam se kam 10 segments likho.
        - Har segment mein ek colorful 3D storybook 'visual_prompt' English mein do (bina kisi text/words ke).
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


def generate_segment_art(client, visual_prompt: str, idx: int) -> Image.Image | None:
    if not client or not visual_prompt:
        return None
    try:
        res = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=f"{visual_prompt}, vibrant high contrast digital art, clean composition, no text, no watermark",
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="16:9",
            ),
        )
        if res.generated_images:
            img_bytes = res.generated_images[0].image.image_bytes
            log(f"Generated custom AI illustration for segment {idx:02d}")
            return Image.open(io.BytesIO(img_bytes)).convert("RGB")
    except Exception as e:
        log(f"Note: Skipping AI art for segment {idx:02d} (using gradient card): {e}")
    return None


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


def get_audio_duration(mp3_path: str) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", mp3_path
            ],
            stderr=subprocess.DEVNULL,
        ).decode().strip()
        return max(1.0, float(out))
    except Exception:
        return 10.0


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
    lg_size = int((46 if w > h else 40) * scale)
    sm_size = int((28 if w > h else 24) * scale)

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


def make_gradient_bg(w: int, h: int, top_color: tuple, bottom_color: tuple) -> Image.Image:
    base = Image.new("RGB", (w, h), top_color)
    draw = ImageDraw.Draw(base)
    for y in range(h):
        ratio = y / max(1, h - 1)
        r = int(top_color[0] * (1 - ratio) + bottom_color[0] * ratio)
        g = int(top_color[1] * (1 - ratio) + bottom_color[1] * ratio)
        b = int(top_color[2] * (1 - ratio) + bottom_color[2] * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return base


def render_card(
    headline: str,
    badge: str,
    size: tuple,
    bg_color: tuple,
    accent_color: tuple,
    out_path: str,
    art_img: Image.Image | None = None,
    seg_idx: int = 0,
    total_segs: int = 1,
):
    w, h = size
    is_landscape = w > h

    # 1. Rich background (AI art blurred backdrop or smooth gradient)
    if art_img is not None:
        bg = art_img.resize((w, h), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(14))
        dark_overlay = Image.new("RGBA", (w, h), (10, 14, 24, 155))
        img = Image.alpha_composite(bg.convert("RGBA"), dark_overlay).convert("RGB")
    else:
        darker = (max(5, bg_color[0] // 2), max(5, bg_color[1] // 2), max(10, bg_color[2] // 2))
        img = make_gradient_bg(w, h, bg_color, darker)

    draw = ImageDraw.Draw(img)
    font_lg, font_sm = load_fonts(w, h)

    # 2. Top LIVE header bar
    header_h = 88 if is_landscape else 110
    draw.rectangle([0, 0, w, header_h], fill=accent_color)
    draw.text((36, 26 if is_landscape else 38), f"● LIVE  |  {badge}  |  {TODAY_STR}", fill=(255, 255, 255), font=font_sm)
    counter_txt = f"{seg_idx + 1}/{total_segs}"
    draw.text((w - 130, 26 if is_landscape else 38), counter_txt, fill=(255, 235, 130), font=font_sm)

    # 3. Layout: Split panel with AI illustration + Glass headline card
    if is_landscape:
        if art_img is not None:
            # Left AI illustration frame + Right headline panel
            art_box = (44, 125, 570, 595)
            art_resized = art_img.resize((art_box[2] - art_box[0], art_box[3] - art_box[1]), Image.Resampling.LANCZOS)
            img.paste(art_resized, (art_box[0], art_box[1]))
            draw.rounded_rectangle(art_box, radius=20, outline=(255, 210, 55), width=4)

            card_box = (600, 125, w - 44, 595)
            max_chars = 24
        else:
            card_box = (60, 145, w - 60, 575)
            max_chars = 36

        draw.rounded_rectangle(card_box, radius=24, fill=(18, 24, 40), outline=(255, 210, 55), width=4)
        lines = wrap_lines(headline or badge, max_chars)
        y_text = card_box[1] + 55
        for line in lines[:5]:
            draw.text((card_box[0] + 34, y_text), line, fill=(255, 255, 255), font=font_lg)
            y_text += 66
    else:
        # 9:16 Vertical Shorts Layout: Top illustration + Bottom headline card
        if art_img is not None:
            art_box = (44, 145, w - 44, 540)
            art_resized = art_img.resize((art_box[2] - art_box[0], art_box[3] - art_box[1]), Image.Resampling.LANCZOS)
            img.paste(art_resized, (art_box[0], art_box[1]))
            draw.rounded_rectangle(art_box, radius=22, outline=(255, 210, 55), width=4)
            card_box = (44, 575, w - 44, h - 135)
        else:
            card_box = (44, 280, w - 44, h - 220)

        draw.rounded_rectangle(card_box, radius=24, fill=(18, 24, 40), outline=(255, 210, 55), width=4)
        lines = wrap_lines(headline or badge, 21)
        y_text = card_box[1] + 55
        for line in lines[:5]:
            draw.text((card_box[0] + 32, y_text), line, fill=(255, 255, 255), font=font_lg)
            y_text += 60

    # 4. Bottom ticker bar (animated progress bar draws right above this in FFmpeg)
    footer_h = 74 if is_landscape else 90
    draw.rectangle([0, h - footer_h, w, h], fill=(10, 12, 20))
    footer_txt = "Subscribe for Daily Live Updates • Like & Share" if is_landscape else "Subscribe • Like & Share Live"
    draw.text((36, h - footer_h + 20), footer_txt, fill=(255, 220, 80), font=font_sm)

    img.save(out_path, format="PNG")


def render_cover_thumbnail(
    mode: str,
    thumb_headline: str,
    bg_color: tuple,
    accent_color: tuple,
    out_path: str,
    art_img: Image.Image | None = None,
):
    w, h = 1280, 720
    if art_img is not None:
        bg = art_img.resize((w, h), Image.Resampling.LANCZOS)
        tint = Image.new("RGBA", (w, h), (10, 15, 30, 145))
        img = Image.alpha_composite(bg.convert("RGBA"), tint).convert("RGB")
    else:
        img = make_gradient_bg(w, h, bg_color, (8, 12, 24))

    draw = ImageDraw.Draw(img)
    font_xl, font_sm = load_fonts(w, h, scale=1.35)

    draw.rectangle([14, 14, w - 14, h - 14], outline=(255, 210, 40), width=8)

    slot_label = "LIVE AT 8:00 PM • BREAKING HINDI NEWS" if mode == "news" else "LIVE AT 8:35 PM • KIDS MORAL STORIES"
    draw.rounded_rectangle([48, 44, w - 48, 134], radius=18, fill=accent_color)
    draw.text((76, 68), slot_label, fill=(255, 255, 255), font=font_sm)

    lines = wrap_lines(thumb_headline, 26)
    y_text = 195
    for line in lines[:3]:
        draw.text((64, y_text), line, fill=(255, 255, 255), font=font_xl)
        y_text += 95

    draw.rounded_rectangle([48, h - 135, w - 48, h - 45], radius=16, fill=(255, 210, 40))
    draw.text((76, h - 112), f"{TODAY_STR}  |  WATCH LIVE NOW", fill=(15, 20, 35), font=font_sm)

    img.save(out_path, format="PNG")


def build_videos(
    segments: list,
    audio_files: list,
    badge: str,
    bg_color: tuple,
    accent_color: tuple,
    art_images: list,
):
    os.makedirs("build", exist_ok=True)
    concat_16_9 = []
    concat_9_16 = []
    total = len(segments)

    for idx, (seg, mp3) in enumerate(zip(segments, audio_files)):
        img_16 = f"build/card16_{idx:02d}.png"
        img_9 = f"build/card9_{idx:02d}.png"
        vid_16 = f"build/part16_{idx:02d}.mp4"
        vid_9 = f"build/part9_{idx:02d}.mp4"

        headline = seg.get("headline", badge)
        art = art_images[idx] if idx < len(art_images) else None

        render_card(headline, badge, (1280, 720), bg_color, accent_color, img_16, art, idx, total)
        render_card(headline, badge, (720, 1280), bg_color, accent_color, img_9, art, idx, total)

        dur = get_audio_duration(mp3)

        # Render with smooth animated progress bar at the bottom so video has live motion
        for img, vid, w, bar_y in [(img_16, vid_16, 1280, 636), (img_9, vid_9, 720, 1180)]:
            vf_progress = (
                f"drawbox=x=0:y={bar_y}:w='iw*min(1,t/{dur:.2f})':h=10:color=0xFFD228:t=fill"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loop", "1", "-framerate", "15", "-i", img, "-i", mp3,
                    "-vf", vf_progress,
                    "-c:v", "libx264", "-preset", "ultrafast",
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
    log(f"=== Starting upgraded prepare_show.py in '{mode}' mode ===")

    data = generate_script(mode)

    if mode == "news":
        voice = "hi-IN-MadhurNeural"
        badge = "HINDI NEWS LIVE"
        bg_color = (14, 28, 58)
        accent_color = (195, 22, 34)
        broadcast_id = os.environ.get("NEWS_BROADCAST_ID", "").strip()
        stream_key = os.environ.get("NEWS_KEY_16_9", "").strip()
    else:
        voice = "hi-IN-SwaraNeural"
        badge = "KIDS MORAL STORIES"
        bg_color = (38, 18, 74)
        accent_color = (225, 110, 20)
        broadcast_id = os.environ.get("KIDS_BROADCAST_ID", "").strip()
        stream_key = os.environ.get("KIDS_KEY_16_9", "").strip()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    img_client = genai.Client(api_key=api_key) if api_key else None

    art_images = []
    for idx, seg in enumerate(data["segments"]):
        art = generate_segment_art(img_client, seg.get("visual_prompt", ""), idx)
        art_images.append(art)

    audio_files = asyncio.run(synthesize_segments(data["segments"], voice, "build/audio"))
    build_videos(data["segments"], audio_files, badge, bg_color, accent_color, art_images)

    thumb_path = "build/thumb_cover.png"
    thumb_headline = data.get("thumb_headline") or data["segments"][0].get("headline", badge)
    cover_art = art_images[0] if art_images else None
    render_cover_thumbnail(mode, thumb_headline, bg_color, accent_color, thumb_path, cover_art)

    schedule_or_update_broadcast(mode, broadcast_id, stream_key, data, thumb_path)

    log(f"=== Completed upgraded prepare_show.py for '{mode}' ===")


if __name__ == "__main__":
    main()
