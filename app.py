"""Self-hosted game UI localization API with configurable model providers."""
import base64
import binascii
import hmac
from importlib import import_module
import io
import json
import os
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image, ImageOps

ARK = "https://ark.cn-beijing.volces.com/api/v3"
LANGUAGES = {
    "en": "English", "zh-TW": "Traditional Chinese", "vi": "Vietnamese",
    "th": "Thai", "ko": "Korean", "ja": "Japanese", "fr": "French",
    "de": "German", "es": "Spanish",
}
MAX_BODY = 12 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 16_000_000


OPENAI = "https://api.openai.com/v1"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
DEEPSEEK = "https://api.deepseek.com"
GEMINI_DEFAULT_MODELS = {"VISION": "gemini-3.1-flash-lite", "IMAGE": "gemini-3.1-flash-image"}
SUPPORTED = {
    "VISION": {"ark", "openai", "openai-compatible", "gemini", "deepseek"},
    "IMAGE": {"ark", "openai", "openai-compatible", "gemini"},
}


class ModelError(Exception):
    """The configured provider could not produce a usable result."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Provider:
    kind: str
    base_url: str
    api_key: str
    model: str

    def request(self, endpoint, payload):
        if self.kind == "gemini":
            authorization = {"x-goog-api-key": self.api_key}
        else:
            authorization = {"Authorization": "Bearer " + self.api_key}
            payload = {"model": self.model, **payload}
        request = Request(
            self.base_url + endpoint,
            data=json.dumps(payload).encode(),
            headers={
                **authorization,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        limit = 32 * 1024 * 1024
        try:
            with build_opener(NoRedirect()).open(request, timeout=90) as response:
                body = response.read(limit + 1)
            if len(body) > limit:
                raise ModelError("Model response exceeds 32 MiB.")
            return json.loads(body)
        except (OSError, ValueError) as error:
            raise ModelError("Model request failed or returned invalid JSON.") from error


    def gemini_parts(self, prompt, png, output):
        result = self.request("/models/" + quote(self.model, safe="") + ":generateContent", {
            "contents": [{"role": "user", "parts": [
                {"text": prompt},
                {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png).decode()}},
            ]}],
            "generationConfig": {"responseModalities": output},
        })
        return result["candidates"][0]["content"]["parts"]

    def translate(self, prompt, png):
        try:
            if self.kind == "gemini":
                return "\n".join(
                    part["text"] for part in self.gemini_parts(prompt, png, ["TEXT"])
                    if "text" in part and not part.get("thought")
                )
            result = self.request("/chat/completions", {
                "messages": [{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": data_url(png)}},
                    {"type": "text", "text": prompt},
                ]}],
            })
            return result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise ModelError("The vision model returned an invalid response.") from error

    def edit(self, prompt, png):
        try:
            if self.kind == "gemini":
                encoded = next(
                    part["inlineData"]["data"]
                    for part in self.gemini_parts(prompt, png, ["TEXT", "IMAGE"])
                    if not part.get("thought") and part.get("inlineData", {}).get("mimeType", "").startswith("image/")
                )
            elif self.kind == "ark":
                result = self.request("/images/generations", {
                    "image": data_url(png), "prompt": prompt, "size": "2K", "response_format": "b64_json",
                })
                encoded = result["data"][0]["b64_json"]
            else:
                reference = data_url(png)
                if len(reference) > 20 * 1024 * 1024:
                    raise ModelError("PNG reference exceeds the image edit data URL limit.")
                result = self.request("/images/edits", {
                    "images": [{"image_url": reference}], "prompt": prompt,
                })
                encoded = result["data"][0]["b64_json"]
            return base64.b64decode(encoded, validate=True)
        except (KeyError, IndexError, TypeError, ValueError, StopIteration) as error:
            raise ModelError("The image model returned an invalid response.") from error


def data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode()


def load_adapter(spec, stage):
    module_name, separator, attribute = spec.partition(":")
    if not separator or not module_name or not attribute.isidentifier():
        raise ValueError(f"Set {stage}_ADAPTER to module:function.")
    try:
        function = getattr(import_module(module_name), attribute)
    except (ImportError, AttributeError) as error:
        raise ValueError(f"Cannot load {stage}_ADAPTER.") from error
    if not callable(function):
        raise ValueError(f"{stage}_ADAPTER must point to a function.")

    def call(prompt, png):
        try:
            return function(prompt, png)
        except Exception as error:
            raise ModelError(f"{stage.lower()} adapter failed.") from error

    return call


def provider(stage):
    shared_key = os.getenv("MODEL_API_KEY")
    shared_provider = os.getenv("MODEL_PROVIDER") or ("gemini" if shared_key else "ark")
    kind = os.getenv(stage + "_PROVIDER") or shared_provider
    if kind not in SUPPORTED[stage]:
        raise ValueError(f"Unsupported {stage}_PROVIDER: {kind}")
    if kind == "ark":
        default_url, default_key, default_model = ARK, "ARK_API_KEY", "ARK_" + stage + "_MODEL"
    elif kind == "gemini":
        default_url, default_key, default_model = GEMINI, "GEMINI_API_KEY", "GEMINI_" + stage + "_MODEL"
    elif kind == "deepseek":
        default_url, default_key, default_model = DEEPSEEK, "DEEPSEEK_API_KEY", "DEEPSEEK_VISION_MODEL"
    elif kind == "openai":
        default_url, default_key, default_model = OPENAI, "OPENAI_API_KEY", "OPENAI_" + stage + "_MODEL"
    else:
        default_url, default_key, default_model = "", "", ""

    base_url = (os.getenv(stage + "_BASE_URL") or default_url).rstrip("/")
    api_key = os.getenv(stage + "_API_KEY")
    if not api_key and kind == shared_provider:
        api_key = shared_key
    if not api_key and default_key:
        api_key = os.getenv(default_key)
    model = os.getenv(stage + "_MODEL") or (os.getenv(default_model) if default_model else None)
    if not model and kind == "gemini":
        model = GEMINI_DEFAULT_MODELS[stage]
    parsed = urlsplit(base_url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(f"{stage}_BASE_URL must be an HTTPS API base URL without credentials, query or fragment.")
    if not api_key or not model:
        raise ValueError(f"Set {stage}_API_KEY and {stage}_MODEL or their provider-specific equivalents.")
    return Provider(kind, base_url, api_key, model)


def model_operation(stage):
    spec = os.getenv(stage + "_ADAPTER")
    if spec:
        return load_adapter(spec, stage)
    config = provider(stage)
    return config.translate if stage == "VISION" else config.edit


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


def localize(data, translate_only, vision, editor):
    if not isinstance(data, dict) or data.get("language") not in LANGUAGES:
        raise ValueError("Choose a supported language.")
    image = input_image(data.get("image_base64"))
    language = LANGUAGES[data["language"]]
    png = png_bytes(image)
    translation = data.get("translation")
    if translation is not None and (
        not isinstance(translation, str) or not translation.strip() or len(translation) > 4000
    ):
        raise ValueError("translation must contain 1–4000 characters.")
    if translation is None or translate_only:
        prompt = (
            f"Read the visible Simplified Chinese game UI text and translate it into {language}. "
            "Return only the translated lines in reading order. If no text exists, return NO_TEXT."
        )
        translated = vision(prompt, png)
        if not isinstance(translated, str):
            raise ModelError("The vision model returned invalid text.")
        translation = translated.strip()
        if not translation or translation == "NO_TEXT" or len(translation) > 4000:
            raise ModelError("The vision model returned no usable translation.")
    if translate_only:
        return {"translation": translation}

    prompt = (
        f"Replace the Chinese text in this game UI with the following {language} lines. "
        "Keep the illustrations, colors, controls and layout. Render the supplied wording exactly.\n"
        + translation
    )
    try:
        raw = editor(prompt, png)
        if not isinstance(raw, bytes) or len(raw) > 32 * 1024 * 1024:
            raise ModelError("The image model returned invalid or oversized image data.")
        with Image.open(io.BytesIO(raw)) as generated:
            if generated.width * generated.height > Image.MAX_IMAGE_PIXELS:
                raise ModelError("The image model returned too many pixels.")
            resized = generated.convert("RGBA").resize(image.size, Image.Resampling.LANCZOS)
    except (KeyError, IndexError, TypeError, ValueError, OSError, Image.DecompressionBombError) as error:
        raise ModelError("The image model returned an invalid image.") from error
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
            mode = data.get("mode", "image")
            if mode not in ("image", "translate"):
                raise ValueError("mode must be image or translate.")
            translate_only = self.path == "/v1/translate" or mode == "translate"
            result = localize(data, translate_only, self.server.vision, self.server.editor)
        except (ValueError, UnicodeError) as error:
            return self.reply(400, {"error": str(error) if type(error) is ValueError else "Invalid request or image."})
        except ModelError:
            return self.reply(502, {"error": "Model service failed or returned an invalid response."})
        self.reply(200, result)


class Server(HTTPServer):
    def __init__(self, address, vision, editor):
        self.vision = vision
        self.editor = editor
        super().__init__(address, Handler)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(20)
        return connection, address


if __name__ == "__main__":
    if not os.environ.get("LOCALIZER_TOKEN"):
        raise SystemExit("Set LOCALIZER_TOKEN before starting the server.")
    try:
        vision, editor = model_operation("VISION"), model_operation("IMAGE")
    except ValueError as error:
        raise SystemExit(str(error)) from error
    address = (os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000")))
    Server(address, vision, editor).serve_forever()
