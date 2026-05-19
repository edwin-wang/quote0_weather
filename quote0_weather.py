import os
import re
import time
import base64
from io import BytesIO
from datetime import datetime

import requests
import schedule
import cairosvg
from PIL import Image, ImageDraw, ImageFont
from dotenv import load_dotenv

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# =========================
# config
# =========================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_BOLD_FONT = os.path.join(BASE_DIR, "dejavu-sans-bold.ttf")

METEOCONS_VERSION = "3.0.0-next.10"
METEOCONS_STYLE = "monochrome"
METEOCONS_CACHE_DIR = os.path.join(BASE_DIR, "meteocons_cache")

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

CURRENT_WEATHER_FIELDS = [
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "weather_code",
    "wind_speed_10m",
    "is_day",
]

DAILY_WEATHER_FIELDS = [
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
]

load_dotenv(os.path.join(BASE_DIR, ".env"))

DOT_API_KEY = os.getenv("DOT_API_KEY")
DOT_DEVICE_ID = os.getenv("DOT_DEVICE_ID")

CITY = os.getenv("CITY", "Shanghai")
LATITUDE = float(os.getenv("LATITUDE", "31.2304"))
LONGITUDE = float(os.getenv("LONGITUDE", "121.4737"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Shanghai")
UPDATE_EVERY_MINUTES = int(os.getenv("UPDATE_EVERY_MINUTES", "30"))

QUOTE0_WIDTH = 296
QUOTE0_HEIGHT = 152


# =========================
# HTTP session with retry
# =========================

def create_http_session():
    retry = Retry(
        total=5,
        connect=3,
        read=3,
        status=5,
        backoff_factor=2,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
        raise_on_status=False,
    )

    adapter = HTTPAdapter(max_retries=retry)

    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    return session


HTTP = create_http_session()


# =========================
# weather code
# =========================

WEATHER_CODE_MAP = {
    0: "Clear",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Cloudy",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Showers",
    82: "Heavy showers",
    95: "Thunderstorm",
    96: "Thunderstorm hail",
    99: "Severe storm",
}


# =========================
# Open-Meteo code -> Meteocons icon
# =========================

def weather_code_to_meteocon(weather_code, is_day=True):
    day_suffix = "day" if is_day else "night"

    mapping = {
        0: f"clear-{day_suffix}",

        1: f"partly-cloudy-{day_suffix}",
        2: f"partly-cloudy-{day_suffix}",
        3: "overcast",

        45: "fog",
        48: "fog",

        51: "drizzle",
        53: "drizzle",
        55: "drizzle",

        61: "rain",
        63: "rain",
        65: "rain",

        71: "snow",
        73: "snow",
        75: "snow",

        80: "rain",
        81: "rain",
        82: "rain",

        95: "thunderstorms",
        96: "thunderstorms-rain",
        99: "thunderstorms-rain",
    }

    return mapping.get(weather_code, "not-available")


# =========================
# font
# =========================

def load_font(size):
    if os.path.exists(LOCAL_BOLD_FONT):
        return ImageFont.truetype(LOCAL_BOLD_FONT, size)

    fallback_fonts = [
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/usr/share/fonts/google-noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    ]

    for font_path in fallback_fonts:
        if os.path.exists(font_path):
            return ImageFont.truetype(font_path, size)

    print("WARNING: No TrueType font found. Falling back to default Pillow font.")
    return ImageFont.load_default()


# =========================
# Open-Meteo request URL
# =========================

def build_weather_params():
    return {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "current": ",".join(CURRENT_WEATHER_FIELDS),
        "daily": ",".join(DAILY_WEATHER_FIELDS),
        "forecast_days": 7,
        "timezone": TIMEZONE,
    }


def build_weather_request_url():
    request = requests.Request(
        "GET",
        OPEN_METEO_FORECAST_URL,
        params=build_weather_params(),
    )
    return request.prepare().url


# =========================
# get Open-Meteo
# =========================

def get_weather():
    response = HTTP.get(
        OPEN_METEO_FORECAST_URL,
        params=build_weather_params(),
        timeout=20,
    )

    if response.status_code >= 400:
        raise RuntimeError(
            f"Open-Meteo failed: HTTP {response.status_code}, "
            f"url={response.url}, body={response.text[:300]}"
        )

    data = response.json()
    current = data["current"]
    daily = data["daily"]

    weather_code = int(current["weather_code"])

    forecast = []
    day_count = min(
        len(daily.get("time", [])),
        len(daily.get("weather_code", [])),
        len(daily.get("temperature_2m_max", [])),
        len(daily.get("temperature_2m_min", [])),
        7,
    )

    for i in range(day_count):
        forecast.append({
            "date": daily["time"][i],
            "weather_code": int(daily["weather_code"][i]),
            "temp_max": round(daily["temperature_2m_max"][i]),
            "temp_min": round(daily["temperature_2m_min"][i]),
        })

    return {
        "city": CITY,
        "temperature": round(current["temperature_2m"]),
        "apparent_temperature": round(current["apparent_temperature"]),
        "humidity": current["relative_humidity_2m"],
        "wind_speed": round(current["wind_speed_10m"]),
        "condition": WEATHER_CODE_MAP.get(weather_code, f"Code {weather_code}"),
        "weather_code": weather_code,
        "is_day": bool(current.get("is_day", 1)),
        "time": current["time"],
        "forecast": forecast,
    }


# =========================
# Meteocons download and convert
# =========================

def meteocon_svg_url(icon_name):
    return (
        f"https://cdn.meteocons.com/"
        f"{METEOCONS_VERSION}/svg-static/"
        f"{METEOCONS_STYLE}/{icon_name}.svg"
    )


def sanitize_svg_for_black_icon(svg_text):
    svg_text = svg_text.replace("currentColor", "#000000")

    if re.search(r'\bcolor="[^"]*"', svg_text):
        svg_text = re.sub(
            r'\bcolor="[^"]*"',
            'color="#000000"',
            svg_text,
            count=1,
        )
    else:
        svg_text = re.sub(
            r"<svg\b",
            '<svg color="#000000"',
            svg_text,
            count=1,
        )

    return svg_text


def get_meteocon_png(icon_name, size=96):
    os.makedirs(METEOCONS_CACHE_DIR, exist_ok=True)

    png_path = os.path.join(
        METEOCONS_CACHE_DIR,
        f"{METEOCONS_STYLE}_{icon_name}_{size}.png",
    )

    if os.path.exists(png_path) and os.path.getsize(png_path) > 0:
        return png_path

    if os.path.exists(png_path):
        os.remove(png_path)

    url = meteocon_svg_url(icon_name)
    print(f"Downloading Meteocon: {url}")

    response = HTTP.get(url, timeout=20)

    if response.status_code >= 400:
        raise RuntimeError(
            f"Meteocons failed: HTTP {response.status_code}, "
            f"url={url}, body={response.text[:300]}"
        )

    svg_text = sanitize_svg_for_black_icon(response.text)

    tmp_png_path = png_path + ".tmp"

    try:
        cairosvg.svg2png(
            bytestring=svg_text.encode("utf-8"),
            write_to=tmp_png_path,
            output_width=size,
            output_height=size,
        )
        os.replace(tmp_png_path, png_path)
    finally:
        if os.path.exists(tmp_png_path):
            try:
                os.remove(tmp_png_path)
            except OSError:
                pass

    return png_path


def paste_meteocon(base_image, weather_code, is_day, x, y, size):
    icon_name = weather_code_to_meteocon(weather_code, is_day=is_day)

    try:
        png_path = get_meteocon_png(icon_name, size=size)
    except Exception as e:
        print(f"WARNING: Failed to download/convert Meteocon '{icon_name}': {e}")
        return False

    icon = Image.open(png_path).convert("RGBA")
    icon.thumbnail((size, size), Image.LANCZOS)

    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    offset_x = (size - icon.width) // 2
    offset_y = (size - icon.height) // 2
    canvas.alpha_composite(icon, (offset_x, offset_y))

    alpha = canvas.getchannel("A")
    mask = alpha.point(lambda p: 255 if p > 10 else 0, mode="1")

    bw_icon = Image.new("1", (size, size), 1)
    black = Image.new("1", (size, size), 0)
    bw_icon.paste(black, (0, 0), mask)

    base_image.paste(bw_icon, (x, y))
    return True


# =========================
# icon fallback
# =========================

def draw_fallback_icon(draw, weather_code, x, y, size):
    cx = x + size // 2
    cy = y + size // 2

    if weather_code == 0:
        draw.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], outline=0, width=4)
        draw.line([cx, y + 3, cx, y + 17], fill=0, width=3)
        draw.line([cx, y + size - 17, cx, y + size - 3], fill=0, width=3)
        draw.line([x + 3, cy, x + 17, cy], fill=0, width=3)
        draw.line([x + size - 17, cy, x + size - 3, cy], fill=0, width=3)
        return

    if weather_code in [95, 96, 99]:
        draw.polygon(
            [
                (cx + 5, y + 8),
                (cx - 20, cy + 5),
                (cx, cy + 5),
                (cx - 10, y + size - 5),
                (cx + 24, cy - 8),
                (cx + 4, cy - 8),
            ],
            fill=0,
        )
        return

    draw.ellipse([x + 8, y + 30, x + 42, y + 64], outline=0, width=4)
    draw.ellipse([x + 30, y + 18, x + 74, y + 64], outline=0, width=4)
    draw.line([x + 20, y + 64, x + 82, y + 64], fill=0, width=4)


# =========================
# 6 day forecast
# =========================

def weekday_short(date_str):
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    labels = ["M", "T", "W", "T", "F", "S", "S"]
    return labels[dt.weekday()]


def draw_6day_forecast(image, draw, forecast, start_x, start_y, font_small):
    """
    紧凑版 6 天天气预报：
    第1行：星期
    第2行：小图标
    第3行：最高温
    """
    if not forecast:
        return

    col_width = 24
    icon_size = 22

    for i, day in enumerate(forecast[1:7]):
        x = start_x + i * col_width

        # weekday
        label = weekday_short(day["date"])
        draw.text((x + 11, start_y), label, font=font_small, fill=0)

        # 图标
        ok = paste_meteocon(
            image,
            day["weather_code"],
            True,
            x + 4,
            start_y + 8,
            icon_size,
        )
        if not ok:
            # 简单 fallback：小黑点占位，避免空白
            draw.ellipse([x + 8, start_y + 15, x + 12, start_y + 19], fill=0)

        # 温度（显示最高温）
        temp_text = str(day["temp_max"])
        bbox = draw.textbbox((0, 0), temp_text, font=font_small)
        text_w = bbox[2] - bbox[0]
        draw.text((x + (col_width - text_w) // 2 + 3, start_y + 28), temp_text, font=font_small, fill=0)


# =========================
# image generation
# =========================

def create_weather_image(weather):
    image = Image.new("1", (QUOTE0_WIDTH, QUOTE0_HEIGHT), 1)
    draw = ImageDraw.Draw(image)

    font_city = load_font(20)
    font_temp = load_font(30)
    font_condition = load_font(18)
    font_body = load_font(15)
    font_small = load_font(8)
    font_update = load_font(10)

    # 外边框
    #draw.rectangle([0, 0, QUOTE0_WIDTH - 1, QUOTE0_HEIGHT - 1], outline=0)

    # 顶部城市名
    draw.text((10, 7), weather["city"], font=font_city, fill=0)

    # 右上角 6 天天气预报
    forecast = weather.get("forecast", [])
    draw_6day_forecast(
        image=image,
        draw=draw,
        forecast=forecast,
        start_x=150,
        start_y=2,
        font_small=font_small,
    )

    # 左侧当前天气大图标
    icon_size = 85
    icon_x = 11
    icon_y = 30

    has_icon = paste_meteocon(
        image,
        weather["weather_code"],
        weather.get("is_day", True),
        icon_x,
        icon_y,
        icon_size,
    )

    if not has_icon:
        draw_fallback_icon(
            draw,
            weather["weather_code"],
            icon_x,
            icon_y,
            icon_size,
        )

    # 左下角大温度
    temp_text = f'{weather["temperature"]}°C'
    draw.text((15, 111), temp_text, font=font_temp, fill=0)

    # 右侧当前天气详情
    right_x = 120
    y = 45

    draw.text((right_x, y), weather["condition"], font=font_condition, fill=0)
    y += 24

    draw.text(
        (right_x, y),
        f'Feels {weather["apparent_temperature"]}°C',
        font=font_body,
        fill=0,
    )
    y += 19

    draw.text(
        (right_x, y),
        f'Humidity {weather["humidity"]}%',
        font=font_body,
        fill=0,
    )
    y += 19

    draw.text(
        (right_x, y),
        f'Wind {weather["wind_speed"]} km/h',
        font=font_body,
        fill=0,
    )

    # 右下角更新时间，带日期
    updated_text = datetime.now().strftime("Updated %m-%d %H:%M")
    bbox = draw.textbbox((0, 0), updated_text, font=font_small)
    text_w = bbox[2] - bbox[0]

    draw.text(
        (QUOTE0_WIDTH - text_w - 30, QUOTE0_HEIGHT - 17),
        updated_text,
        font=font_update,
        fill=0,
    )

    return image


def image_to_base64_png(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


# =========================
# Quote/0 API
# =========================

def update_quote0(image_base64, link_url):
    if not DOT_API_KEY:
        raise RuntimeError("DOT_API_KEY is missing in .env")

    if not DOT_DEVICE_ID:
        raise RuntimeError("DOT_DEVICE_ID is missing in .env")

    url = f"https://dot.mindreset.tech/api/authV2/open/device/{DOT_DEVICE_ID}/image"

    payload = {
        "refreshNow": True,
        "image": image_base64,
        "link": link_url,
        "border": 0,
        "ditherType": "NONE",
    }

    headers = {
        "Authorization": f"Bearer {DOT_API_KEY}",
        "Content-Type": "application/json",
    }

    response = HTTP.post(url, json=payload, headers=headers, timeout=20)

    try:
        body = response.json()
    except Exception:
        body = response.text

    if response.status_code == 404 and "图像 API 内容" in str(body):
        raise RuntimeError(
            "设备中还没有添加 Image API 内容。请在 Dot. App → Content Studio / 内容工坊中添加 Image API 到该设备。"
        )

    if response.status_code >= 400:
        raise RuntimeError(f"Quote/0 API failed: {response.status_code}, {body}")

    return body

def job():
    try:
        print("Fetching weather...")
        weather = get_weather()
        print("Weather:", weather)

        print("Rendering image...")
        image = create_weather_image(weather)

        preview_path = os.path.join(BASE_DIR, "preview.png")
        image.save(preview_path)
        print(f"Preview saved: {preview_path}")

        print("Uploading to Quote/0...")
        image_base64 = image_to_base64_png(image)

        weather_request_url = build_weather_request_url()
        print("Weather request URL:", weather_request_url)

        result = update_quote0(image_base64, weather_request_url)
        print("Updated successfully:", result)

    except Exception as e:
        print("Update failed:", e)


def main():
    job()

    schedule.every(UPDATE_EVERY_MINUTES).minutes.do(job)

    print(f"Scheduler started. Updating every {UPDATE_EVERY_MINUTES} minutes.")

    while True:
        schedule.run_pending()
        time.sleep(1)


if __name__ == "__main__":
    main()
