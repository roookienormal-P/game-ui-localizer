# 游戏 UI 多语言本地化 API

个人项目源于游戏出海过程中反复翻译、校对和替换 UI 图片的需求。Coze 原型完成了批量多语言处理、译文编辑、单项重生成和原尺寸下载。本仓库是独立 API 实现，用火山方舟处理图片，不依赖 Coze 沙箱或对象存储。

## 启动

需要 Python 3.10+ 和开通视觉模型、Seedream 图生图模型的火山方舟账号。模型 ID 可使用自己账号支持的版本或推理接入点 ID。

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export ARK_API_KEY='your-ark-key'
export ARK_VISION_MODEL='your-vision-model-id'
export ARK_IMAGE_MODEL='your-seedream-model-id'
export LOCALIZER_TOKEN='replace-with-a-long-random-token'
python app.py
```

默认在 `127.0.0.1:8000` 监听。对外部署时，用 HTTPS 反向代理限制请求速率与并发，按需给调用方发放访问令牌。模型费用由部署者配置的方舟账号承担。上传的图片会发送给方舟推理。

## API

| 路径 | 功能 |
| --- | --- |
| `GET /health` | 返回服务存活状态 |
| `POST /v1/translate` | 识别图中的简体中文并返回目标语译文 |
| `POST /v1/localize` | 生成原尺寸 PNG，可传入人工校订后的 `translation` |

POST 请求需发送 `Authorization: Bearer <LOCALIZER_TOKEN>`。JSON 字段为 `language`（en、zh-TW、vi、th、ko、ja、fr、de、es）和 `image_base64`（静态 PNG、JPEG 或 WebP 的 Base64）。每次处理一张图和一个语种。调用方可按图片和语种逐项调用。响应的 `image_base64` 可直接解码为 PNG。生成式编辑可能改变细节，交付前需校对成图文字和版式。

```sh
python -c 'import base64,json,sys; print(json.dumps({"language":"en","image_base64":base64.b64encode(open(sys.argv[1],"rb").read()).decode()}))' input.png |
  curl --fail-with-body -sS http://127.0.0.1:8000/v1/localize \
    -H "Authorization: Bearer $LOCALIZER_TOKEN" \
    -H 'Content-Type: application/json' --data-binary @- > result.json
python -c 'import base64,json; open("result.png","wb").write(base64.b64decode(json.load(open("result.json"))["image_base64"]))'
```

[火山方舟图片生成 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh)
