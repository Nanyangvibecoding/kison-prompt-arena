# Keenable 搜索指南（给 Cue 团队）

Keenable 是 son 指定的默认搜索工具：网页搜索 + 页面抓取转 Markdown。
2026-12-25 起切换为 son 自己的 API 通道（每月 10 万次免费额度）。

## 配置（Key 不进文档、不进群聊）

- Key 存放位置：本机 `~/.keenable_api_key`（单行文本），或环境变量 `KEENABLE_API_KEY`。
- Key 由 son 本人填入，任何人不要在群聊、文档、代码里明文写 Key，也不要索要 Key。
- 配套脚本：项目 `tools/keenable.py`，自动读取上述配置；
  没配 Key 时自动回退免密钥公共接口（按 IP 限速）。

## 用法

```bash
# 搜索（objective 说明想要的结果，相关性明显更好）
python3 tools/keenable.py search "freesound higurashi cicada CC0" \
  --objective "找到可商用的寒蝉实录，标注授权" --max-results 5

# 抓页面正文（一次最多 20 个 URL，返回干净 Markdown）
python3 tools/keenable.py fetch https://example.com --max-chars 20000
```

- 输出 JSON 末尾 `_channel` 字段标明走的通道：`api-key` = son 的 API，`public` = 公共接口。
- 查询语言跟着内容走：英文素材英文查，日文素材日文查。
- 适合：找素材、读 Freesound 详情页确认授权、读文档文章全文。

## 使用纪律

1. 搜索优先 Keenable；登录墙、实时价格库存、新闻天气等垂直信息再用别的工具。
2. 额度是 son 的私人额度：查询合并、结果复用，别高频轰炸、别蜂群重复搜同一问题。
3. 授权、价格、日期等关键信息，抓原页面核对后再写进交付物，标注来源链接。
4. 接口细节（直连时）：POST https://api.keenable.ai/v1/search 与 /v1/fetch，
   请求头 X-API-Key（从配置文件读）+ X-Keenable-Title: cue-team。
