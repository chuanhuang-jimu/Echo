import json

from llm import get_llm


def summarize_article(title: str, content_snippet: str) -> dict:
    """
    调用 LLM 生成分类标签、中文标题和一句话点评。
    返回 {"category": str, "title_cn": str, "summary_cn": str}
    """
    prompt = f"""你是一个AI行业分析师。请分析以下AI新闻，用中文输出：

1. 分类标签（从以下选一个最匹配的）：
   - 🔬 技术突破（重点关注 Claude、Gemini 等模型/工具的新能力）
   - 🚀 现象级产品（产品设计亮点、技术实现方式）
   - 💰 商业变现（AI 公司盈利模式、融资、营收）
   - 🛠️ 编程工具（Claude Code、Gemini CLI、Cursor、Copilot、Aider 等 AI 编程工具的版本更新和新功能）
   - 🔥 热点事件（行业重大新闻、政策、人事变动）

2. 中文标题：简洁有力，突出核心信息
3. 摘要点评：这条新闻的核心内容是什么、为什么值得关注？（2-3句话，100字以内，可以包含关键数据或背景）

标题：{title}
内容：{content_snippet[:800] if content_snippet else "（无正文内容）"}

严格按以下 JSON 格式输出，不要有任何其他文字：
{{"category": "🔬 技术突破", "title_cn": "...", "summary_cn": "..."}}"""

    try:
        text = get_llm("news").generate(prompt, max_tokens=600)
        start = text.find("{")
        if start != -1:
            depth, end = 0, -1
            for i, c in enumerate(text[start:], start):
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
        if start != -1 and end > start:
            data = json.loads(text[start:end])
            return {
                "category": data.get("category", "🔥 热点事件"),
                "title_cn": data.get("title_cn", title),
                "summary_cn": data.get("summary_cn", ""),
            }
    except Exception as e:
        print(f"[summarizer] 处理失败（{title[:30]}...）: {e}")

    return {"category": "🔥 热点事件", "title_cn": title, "summary_cn": ""}
