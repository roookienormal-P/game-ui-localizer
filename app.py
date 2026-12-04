"""Self-hosted game UI localization API backed by Volcengine Ark."""
import base64
import binascii
import hmac
import io
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

ARK = "https://ark.cn-beijing.volces.com/api/v3"
LANGUAGES = {
    "en": "English", "zh-TW": "Traditional Chinese", "vi": "Vietnamese",
    "th": "Thai", "ko": "Korean", "ja": "Japanese", "fr": "French",
    "de": "German", "es": "Spanish",
}
MAX_BODY = 12 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 16_000_000


def ark(endpoint, payload):
    request = Request(
        ARK + endpoint,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": "Bearer " + os.environ["ARK_API_KEY"],
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        return json.loads(response.read(32 * 1024 * 1024 + 1))


def png_bytes(image):
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def input_image(encoded):
    try:
        with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as image:
            if image.format not in {"PNG", "JPEG", "WEBP"} or image.n_frames != 1:
                raise ValueError("Use a static PNG, JPEG or WebP image.")
            if image.width * image.height > Image.MAX_IMAGE_PIXELS:
                raise ValueError("Image exceeds 16 million pixels.")
            return ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, TypeError, binascii.Error, Image.DecompressionBombError) as error:
        raise ValueError("Invalid image.") from error


def localize(data, translate_only):
    if not isinstance(data, dict) or data.get("language") not in LANGUAGES:
        raise ValueError("Choose a supported language.")
    image = input_image(data.get("image_base64"))
    language = LANGUAGES[data["language"]]
    reference = "data:image/png;base64," + base64.b64encode(png_bytes(image)).decode()
    translation = data.get("translation")
    if translation is not None and (
        not isinstance(translation, str) or not translation.strip() or len(translation) > 4000
    ):
        raise ValueError("translation must contain 1–4000 characters.")
    if translation is None or translate_only:
        result = ark("/chat/completions", {
            "model": os.environ["ARK_VISION_MODEL"],
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": reference}},
                {"type": "text", "text": (
                    f"Read the visible Simplified Chinese game UI text and translate it into {language}. "
                    "Return only the translated lines in reading order. If no text exists, return NO_TEXT."
                )},
            ]}],
        })
        translation = result["choices"][0]["message"]["content"].strip()
        if not translation or translation == "NO_TEXT":
            raise ValueError("No translatable text was returned.")
    if translate_only:
        return {"translation": translation}

    result = ark("/images/generations", {
        "model": os.environ["ARK_IMAGE_MODEL"],
        "image": reference,
        "prompt": (
            f"Replace the Chinese text in this game UI with the following {language} lines. "
            "Keep the illustrations, colors, controls and layout. Render the supplied wording exactly.\n"
            + translation
        ),
        "size": "2K",
        "response_format": "b64_json",
    })
    raw = base64.b64decode(result["data"][0]["b64_json"], validate=True)
    with Image.open(io.BytesIO(raw)) as generated:
        resized = generated.convert("RGBA").resize(image.size, Image.Resampling.LANCZOS)
    return {
        "translation": translation, "width": image.width, "height": image.height,
        "mime_type": "image/png", "image_base64": base64.b64encode(png_bytes(resized)).decode(),
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        output = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(output)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(output)

    def do_GET(self):
        if self.path == "/health":
            self.reply(200, {"status": "ok"})
        else:
            self.reply(404, {"error": "Not found."})

    def do_POST(self):
        if self.path not in {"/v1/translate", "/v1/localize"}:
            return self.reply(404, {"error": "Not found."})
        expected = ("Bearer " + os.environ["LOCALIZER_TOKEN"]).encode()
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected):
            return self.reply(401, {"error": "Invalid authorization."})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "Use application/json."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.reply(400, {"error": "Invalid Content-Length."})
        if not 0 < size <= MAX_BODY:
            return self.reply(413, {"error": "Request must contain at most 12 MiB."})
        try:
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get("language"), str):
                raise ValueError("Provide a JSON object with a language string.")
            result = localize(data, self.path == "/v1/translate")
        except (ValueError, UnicodeError) as error:
            return self.reply(400, {"error": str(error) if type(error) is ValueError else "Invalid request or image."})
        except (OSError, KeyError, IndexError, AttributeError, TypeError):
            return self.reply(502, {"error": "Model service failed or returned an invalid response."})
        self.reply(200, result)


if __name__ == "__main__":
    required = ("ARK_API_KEY", "ARK_VISION_MODEL", "ARK_IMAGE_MODEL", "LOCALIZER_TOKEN")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise SystemExit("Missing environment variables: " + ", ".join(missing))
    class Server(HTTPServer):
        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(20)
            return connection, address

    Server((os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000"))), Handler).serve_forever()
