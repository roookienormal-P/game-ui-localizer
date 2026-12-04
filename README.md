# Game UI Localizer · 游戏 UI 本地化 API

**上传一张中文游戏 UI 截图，校对翻译，再生成同尺寸的海外版本。** 适用于活动签到、任务奖励、弹窗等包含文字的游戏素材。运营可以先拿到译文，确认活动名、道具名和按钮用语，再把修正后的文案写回图片。

![自制游戏签到界面的中文原图、英文成图与泰文成图](docs/demo.jpg)

从左到右为中文原图、英文和泰文成图，来自原 Coze 项目实跑。原型用两张自制 UI 验证了英、泰共四张 PNG 产物，尺寸与输入一致。独立 API 复用了识别、校译、生成和原尺寸导出的流程，可接入各自的模型账号。

## 支持哪些模型

两步分别选供应商，可以混搭。供应商、模型和密钥由部署者配置。

| 环节 | 选项 | 模型要求 |
| --- | --- | --- |
| 看图并翻译 | `ark`（默认）、`openai`、`openai-compatible` | Chat Completions 能接收 Base64 图片 |
| 编辑原图 | `ark`（默认）、`openai` | 方舟 Seedream 参考图生成，或 OpenAI GPT Image 的 JSON 图像编辑接口 |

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
