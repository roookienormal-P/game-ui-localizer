# Game UI Localizer · 游戏 UI 本地化 API

**上传一张中文游戏 UI 截图，校对翻译，再生成同尺寸的海外版本。** 适用于活动签到、任务奖励、弹窗等包含文字的游戏素材。运营可以先拿到译文，确认活动名、道具名和按钮用语，再把修正后的文案写回图片。

![自制游戏签到界面的中文原图、英文成图与泰文成图](docs/demo.jpg)

从左到右为中文原图、英文和泰文成图，来自原 Coze 项目实跑。原型用两张自制 UI 验证了英、泰共四张 PNG 产物，尺寸与输入一致。独立 API 复用了识别、校译、生成和原尺寸导出的流程，可接入各自的模型账号。

## 支持哪些模型

两步分别选供应商，可以混搭。供应商、模型和密钥由部署者配置。

| 环节 | 选项 | 模型要求 |
| --- | --- | --- |
| 看图并翻译 | `ark`（默认）、`openai`、`deepseek`、`gemini`、`openai-compatible` | 视觉模型接收截图并返回译文 |
| 编辑原图 | `ark`（默认）、`openai`、`gemini`、`openai-compatible` | 接收参考图并返回编辑后的图片 |

## 本地启动

需要 Python 3.10+。以下示例用方舟识别翻译，用 OpenAI 编辑图片。把模型 ID 和凭据换成你账号中已开通的配置。

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

export LOCALIZER_TOKEN='replace-with-a-long-random-token'
export VISION_PROVIDER=ark
export ARK_API_KEY='your-ark-key'
export ARK_VISION_MODEL='your-ark-vision-model-id'
export IMAGE_PROVIDER=openai
export OPENAI_API_KEY='your-openai-key'
export OPENAI_IMAGE_MODEL='your-gpt-image-model-id'
python app.py
```

- **全用方舟**。两步保持默认的 `ark`，设置 `ARK_API_KEY`、`ARK_VISION_MODEL`、`ARK_IMAGE_MODEL`。原有配置可以继续运行。
- **全用 OpenAI**。两步设为 `openai`，设置 `OPENAI_API_KEY`、`OPENAI_VISION_MODEL`、`OPENAI_IMAGE_MODEL`。
- **使用其他兼容视觉模型**。设 `VISION_PROVIDER=openai-compatible`，并配置 `VISION_BASE_URL`（HTTPS 接口根路径，结尾通常是 `/v1`）、`VISION_API_KEY` 和 `VISION_MODEL`。兼容范围取决于供应商是否实现了带图片输入的 Chat Completions。

`VISION_*` 和 `IMAGE_*` 下的 `BASE_URL`、`API_KEY`、`MODEL` 可分别覆盖对应供应商配置。接口地址由服务端环境变量指定。图片会发送到所选的模型供应商，计费在部署者配置的账号下。

### DeepSeek 识别与翻译，Gemini 编辑图片

```sh
export VISION_PROVIDER=deepseek
export DEEPSEEK_API_KEY='your-deepseek-key'
export DEEPSEEK_VISION_MODEL=deepseek-flash

export IMAGE_PROVIDER=gemini
export GEMINI_API_KEY='your-gemini-key'
export GEMINI_IMAGE_MODEL='your-gemini-image-edit-model-id'
python app.py
```

也可以把 `VISION_PROVIDER` 设为 `gemini`，配置 `GEMINI_VISION_MODEL` 使用 Gemini 看图。编辑阶段需要选支持参考图编辑的 Gemini 图像模型。DeepSeek 的视觉接入使用支持图片输入的 `deepseek-flash`。这一步输出译文，可搭配任意已接入的图像编辑模型。

### 接入其他模型或 API

| 如果供应商支持 | 配置方式 |
| --- | --- |
| 带 Base64 图片输入的 Chat Completions | `VISION_PROVIDER=openai-compatible`，设置 `VISION_BASE_URL`、`VISION_API_KEY`、`VISION_MODEL` |
| 接受 JSON `images[].image_url` 且返回 `data[0].b64_json` 的图像编辑端点 | `IMAGE_PROVIDER=openai-compatible`，设置 `IMAGE_BASE_URL`、`IMAGE_API_KEY`、`IMAGE_MODEL` |
| 其他协议、认证、异步任务或 OCR 服务 | 在部署端实现下方适配器 |

适配器是部署者安装的 Python 函数。两个阶段可分别替换：

- `VISION_ADAPTER=your_module:translate` 接收 `(prompt: str, png: bytes)`，返回译文字符串。可先用 OCR 提取文字，再调用纯文本模型翻译。
- `IMAGE_ADAPTER=your_module:edit` 接收 `(prompt: str, png: bytes)`，返回处理后的图片字节。主程序会校验图片并转成原尺寸 PNG。

把模块放在项目目录或装入运行环境，在函数内调用自己的供应商 SDK 或 HTTP 接口。若其中一步设置了适配器，服务启动时直接用该函数。密钥和适配器都由部署端提供。可接入的基础条件是模型具备相应能力，调用方式与返回格式由适配器转换。

[DeepSeek 视觉 API](https://api-docs.deepseek.com/guides/vision/) · [Gemini 图像生成与编辑](https://ai.google.dev/gemini-api/docs/image-generation)

## 调用 API

服务默认监听 `127.0.0.1:8000`。POST 需要 `Authorization: Bearer <LOCALIZER_TOKEN>`。

| 路径 | 功能 |
| --- | --- |
| `GET /health` | 检查服务是否运行 |
| `POST /v1/translate` | 输入图片和目标语种，返回译文 |
| `POST /v1/localize` | 输入图片和目标语种，可传入已校对的 `translation`，返回原尺寸 PNG |

POST 的 JSON 字段为 `language`（en、zh-TW、vi、th、ko、ja、fr、de、es）与 `image_base64`（静态 PNG、JPEG、WebP）。可对多图多语种逐项调用。传入人工译文时，`/v1/localize` 直接用它编辑图片。交付前仍需核对成图的文字和版式。

```sh
python -c 'import base64,json,sys; print(json.dumps({"language":"en","image_base64":base64.b64encode(open(sys.argv[1],"rb").read()).decode()}))' input.png |
  curl --fail-with-body -sS http://127.0.0.1:8000/v1/localize \
    -H "Authorization: Bearer $LOCALIZER_TOKEN" \
    -H 'Content-Type: application/json' --data-binary @- > result.json
python -c 'import base64,json; open("result.png","wb").write(base64.b64decode(json.load(open("result.json"))["image_base64"]))'
```

这是可自行运行的 API。若对外部署，可在服务前加 HTTPS 反向代理与请求限流。

[下载源码](https://github.com/roookienormal-P/game-ui-localizer/archive/refs/heads/main.zip) · [火山方舟图像接口](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh) · [OpenAI 图像编辑接口](https://developers.openai.com/api/reference/resources/images/methods/edit)
