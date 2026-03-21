"""
小红书博主投资建议生成器

流程：
  增量笔记+评论（今日抓取） + 博主思想模型（NotebookLM 输出）
    → DeepSeek（via get_llm("xhs")）
    → 投资参考建议文本
"""

from llm import get_llm
from xhs_context import load_context


def generate_advice(data: dict) -> str:
    """
    根据今日抓取数据和已保存的博主思想模型，生成投资参考建议。

    data: fetch_blogger_data() 的返回值
    """
    context = load_context()
    notes = data["notes"]
    date = data.get("date", "")
    blogger_name = data["blogger"].get("name", "该博主")

    # 构建笔记+评论摘要
    notes_text = ""
    for i, note in enumerate(notes, 1):
        notes_text += f"\n【笔记{i}】{note['title']}（点赞 {note['likes']}）\n"
        notes_text += f"{note['content'][:600]}\n"
        if note["comments"]:
            comments_preview = " / ".join(note["comments"][:8])
            notes_text += f"读者评论：{comments_preview}\n"

    # 博主思想模型部分（可选）
    if context:
        context_section = f"""
博主长期思想模型（来自 NotebookLM 积累分析）：
{context}

"""
    else:
        context_section = "（暂无博主思想模型，建议先用 /xhs_context 存入 NotebookLM 摘要以提升分析质量）\n\n"

    prompt = f"""你是一位专业的股票/经济内容分析师。请分析以下小红书博主的最新内容，提炼其核心观点并给出投资参考。
{context_section}
博主：{blogger_name}
日期：{date}
今日发布内容：
{notes_text}

请按以下结构输出分析（中文，简洁准确）：

**今日核心观点**
（2-3 条，概括博主在笔记中表达的主要判断）

**市场情绪信号**
（从评论内容判断散户/读者的情绪倾向：乐观/悲观/分歧/观望）

**投资参考要点**
（结合博主一贯思路，今日内容对具体操作的参考意义，如行业方向、时间节点等）

**风险提示**
（博主观点的局限性、潜在偏差或需要验证的关键假设）

注意：以上分析仅供参考，不构成投资建议，请结合自身判断决策。"""

    return get_llm("xhs").generate(prompt, max_tokens=1500)
