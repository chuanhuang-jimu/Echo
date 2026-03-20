import json
import os
import anthropic

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


def summarize_article(title: str, content_snippet: str, lang: str = "en") -> dict:
    """
    调用 Claude API 生成中文标题和摘要。
    返回 {"title_cn": str, "summary_cn": str}
    lang: "en" 需要翻译标题，"zh" 保留原标题
    """
    if lang == "zh":
        title_instruction = "保留原中文标题不变"
    else:
        title_instruction = "将标题翻译成简洁的中文"

    prompt = f"""请根据以下AI新闻的标题和内容，用中文输出：
1. 标题：{title_instruction}
2. 摘要：2-3句话，简明扼要，突出核心事件、技术亮点和影响

标题：{title}
内容：{content_snippet[:800] if content_snippet else "（无正文内容）"}

请严格按照以下 JSON 格式输出，不要有任何其他文字：
{{"title_cn": "...", "summary_cn": "..."}}"""

    client = _get_client()
    try:
        response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "")
        # 提取 JSON 部分（防止模型输出额外文字）
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            data = json.loads(text[start:end])
            return {
                "title_cn": data.get("title_cn", title),
                "summary_cn": data.get("summary_cn", ""),
            }
    except (json.JSONDecodeError, anthropic.APIError, KeyError) as e:
        print(f"[summarizer] 处理失败（{title[:30]}...）: {e}")

    # 降级：返回原标题，无摘要
    return {"title_cn": title, "summary_cn": ""}
