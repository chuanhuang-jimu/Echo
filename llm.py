"""
LLM Provider 抽象层
支持通过环境变量切换不同的 LLM 提供商，无需修改业务代码。

支持的 Provider（通过 LLM_PROVIDER 环境变量设置）：
  anthropic  — Claude 系列（默认：claude-haiku-4-5）
  openai     — OpenAI GPT 系列（默认：gpt-4o-mini）
  deepseek   — DeepSeek（默认：deepseek-chat，即 V3）
  groq       — Groq 托管开源模型（默认：llama-3.3-70b-versatile，有免费额度）

成本参考（~7500 tokens/天 的新闻摘要场景）：
  anthropic  claude-haiku-4-5         $1/M in + $5/M out   ≈ $0.41/月
  openai     gpt-4o-mini              $0.15/M in + $0.60/M out ≈ $0.07/月
  deepseek   deepseek-chat            $0.27/M in + $1.10/M out ≈ $0.13/月
  groq       llama-3.3-70b-versatile  免费额度              ≈ $0/月
"""

import os
from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, max_tokens: int = 400) -> str:
        """发送 prompt，返回纯文本响应。出错时抛出异常。"""


class AnthropicProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "claude-haiku-4-5"):
        import anthropic
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def generate(self, prompt: str, max_tokens: int = 400) -> str:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        return next((b.text for b in response.content if b.type == "text"), "")


class OpenAICompatibleProvider(LLMProvider):
    """覆盖 OpenAI、DeepSeek、Groq 等兼容 OpenAI API 的服务商。"""

    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        import openai
        self.client = openai.OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def generate(self, prompt: str, max_tokens: int = 400) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""


def _create_llm() -> LLMProvider:
    provider = os.getenv("LLM_PROVIDER", "anthropic").lower()

    if provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("LLM_API_KEY")
        if not api_key:
            raise RuntimeError("使用 anthropic provider 需要设置 ANTHROPIC_API_KEY")
        model = os.getenv("LLM_MODEL", "claude-haiku-4-5")
        return AnthropicProvider(api_key=api_key, model=model)

    elif provider == "openai":
        api_key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("使用 openai provider 需要设置 LLM_API_KEY 或 OPENAI_API_KEY")
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        return OpenAICompatibleProvider(api_key=api_key, model=model)

    elif provider == "deepseek":
        api_key = os.environ.get("LLM_API_KEY")
        if not api_key:
            raise RuntimeError("使用 deepseek provider 需要设置 LLM_API_KEY")
        model = os.getenv("LLM_MODEL", "deepseek-chat")
        return OpenAICompatibleProvider(
            api_key=api_key, model=model, base_url="https://api.deepseek.com"
        )

    elif provider == "groq":
        api_key = os.environ.get("LLM_API_KEY")
        if not api_key:
            raise RuntimeError("使用 groq provider 需要设置 LLM_API_KEY")
        model = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
        return OpenAICompatibleProvider(
            api_key=api_key, model=model, base_url="https://api.groq.com/openai/v1"
        )

    else:
        raise ValueError(
            f"不支持的 LLM_PROVIDER: '{provider}'，"
            f"可选值: anthropic | openai | deepseek | groq"
        )


_llm_instance: LLMProvider | None = None


def get_llm() -> LLMProvider:
    """获取全局 LLM 实例（单例，首次调用时按环境变量初始化）。"""
    global _llm_instance
    if _llm_instance is None:
        _llm_instance = _create_llm()
    return _llm_instance
