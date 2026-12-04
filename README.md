# Game UI Localizer · 游戏 UI 本地化 API

**Game UI Localizer 是一款面向轻度向游戏的批量多语言本地化处理工具，适用于带文字的图标、美术字和 Banner。** 运营可以快速生成多个语种的素材初稿并校对译文，减少美术团队逐图改字和重复出图的工作，缓解多语种素材集中交付时的产能压力。

![自制游戏签到界面的中文原图、英文成图与泰文成图](docs/demo.jpg)

从左到右为中文原图、英文和泰文成图，来自原 Coze 项目实跑。原型用两张自制 UI 验证了英、泰共四张 PNG 产物，尺寸与输入一致。独立 API 复用了识别、校译、生成和原尺寸导出的流程，可接入各自的模型账号。

## v0.2 · 一次请求生成本地化图片

默认用 **一把 Gemini API Key** 启动。服务会用视觉模型识别、翻译，再用图像模型编辑原图，两步都由同一个 Gemini 账号调用。调用方只需请求 `POST /v1/localize`。

### 启动

需要 Python 3.10+ 和已开通图像编辑模型的 Gemini API 账号。

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export MODEL_API_KEY='your-gemini-key'
export LOCALIZER_TOKEN='replace-with-a-long-random-token'
python app.py
```

`MODEL_API_KEY` 用于访问模型，`LOCALIZER_TOKEN` 用于保护本地接口。默认监听 `127.0.0.1:8000`。图片会发往配置的供应商，模型费用由该账号承担。

### 调用

| `POST /v1/localize` 的 JSON 字段 | 用法 |
| --- | --- |
| `image_base64` | 静态 PNG、JPEG 或 WebP 的 Base64 |
| `language` | en、zh-TW、vi、th、ko、ja、fr、de、es |
| `mode` | 可省略，默认生成图片。设为 `translate` 可先取译文校对 |
| `translation` | 可省略。在默认模式下传入已校对译文，会直接用它编辑图片 |

正常生成时，响应包含译文、宽高和 PNG 的 `image_base64`。出图后可核对文字和版式。所有调用都使用同一个路径，按需传参。

```sh
python -c 'import base64,json,sys; print(json.dumps({"language":"en","image_base64":base64.b64encode(open(sys.argv[1],"rb").read()).decode()}))' input.png |
  curl --fail-with-body -sS http://127.0.0.1:8000/v1/localize \
    -H "Authorization: Bearer $LOCALIZER_TOKEN" \
    -H 'Content-Type: application/json' --data-binary @- > result.json
python -c 'import base64,json; open("result.png","wb").write(base64.b64decode(json.load(open("result.json"))["image_base64"]))'
```

DeepSeek、火山方舟、OpenAI 和自定义 API 仍可通过高级配置接入。[高级模型配置](docs/providers.md) · [下载源码](https://github.com/roookienormal-P/game-ui-localizer/archive/refs/heads/main.zip)
