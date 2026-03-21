import json

from llm import get_llm


def summarize_article(title: str, content_snippet: str, lang: str = "en") -> dict:
    """
    调用 LLM 生成中文标题和摘要。
    返回 {"title_cn": str, "summary_cn": str}
    lang: "en" 需要翻译标题，"zh" 保留原标题
    """
    title_instruction = "保留原中文标题不变" if lang == "zh" else "将标题翻译成简洁的中文"

    prompt = f"""请根据以下AI新闻的标题和内容，用中文输出：
1. 标题：{title_instruction}
2. 摘要：2-3句话，简明扼要，突出核心事件、技术亮点和影响

标题：{title}
内容：{content_snippet[:800] if content_snippet else "（无正文内容）"}

请严格按照以下 JSON 格式输出，不要有任何其他文字：
{{"title_cn": "...", "summary_cn": "..."}}"""

    try:
        text = get_llm("news").generate(prompt, max_tokens=400)
        # 提取 JSON 部分（防止模型输出额外文字）
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            data = json.loads(text[start:end])
            return {
                "title_cn": data.get("title_cn", title),
                "summary_cn": data.get("summary_cn", ""),
            }
    except Exception as e:
        print(f"[summarizer] 处理失败（{title[:30]}...）: {e}")

    return {"title_cn": title, "summary_cn": ""}
