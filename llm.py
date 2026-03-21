"""
LLM Provider 抽象层
支持通过环境变量为不同 Bot 独立配置 LLM 提供商和模型。

── 环境变量规则 ──────────────────────────────────────────
get_llm("news") 读取 NEWS_LLM_PROVIDER / NEWS_LLM_MODEL / NEWS_LLM_API_KEY
                未设置时 fallback 到全局 LLM_PROVIDER / LLM_MODEL / LLM_API_KEY
get_llm("xhs")  读取 XHS_LLM_PROVIDER ...（同上规则）
get_llm()       读取全局 LLM_PROVIDER / LLM_MODEL / LLM_API_KEY

── 支持的 Provider ───────────────────────────────────────
  anthropic  — Claude 系列（默认：claude-haiku-4-5）
  openai     — OpenAI GPT 系列（默认：gpt-4o-mini）
  deepseek   — DeepSeek（默认：deepseek-chat，即 V3）
  groq       — Groq 托管开源模型（默认：llama-3.3-70b-versatile，有免费额度）

── 成本参考（~7500 tokens/天）────────────────────────────
  anthropic  claude-haiku-4-5         $1/M in + $5/M out    ≈ $0.41/月
  openai     gpt-4o-mini              $0.15/M in + $0.60/M out ≈ $0.07/月
  deepseek   deepseek-chat            $0.27/M in + $1.10/M out ≈ $0.13/月
  groq       llama-3.3-70b-versatile  免费额度               ≈ $0/月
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


def _create_llm(prefix: str = "") -> LLMProvider:
    """
    prefix 示例：'NEWS_'、'XHS_'、''（全局）
    读取 {prefix}LLM_PROVIDER，未设置时 fallback 到全局 LLM_PROVIDER。
    """
    def env(key: str) -> str | None:
        return os.environ.get(f"{prefix}{key}") or os.environ.get(key)

    provider = (env("LLM_PROVIDER") or "anthropic").lower()

    if provider == "anthropic":
        api_key = env("ANTHROPIC_API_KEY") or env("LLM_API_KEY")
        if not api_key:
            raise RuntimeError(f"使用 anthropic provider 需要设置 {prefix}ANTHROPIC_API_KEY")
        model = env("LLM_MODEL") or "claude-haiku-4-5"
        return AnthropicProvider(api_key=api_key, model=model)

    elif provider == "openai":
        api_key = env("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError(f"使用 openai provider 需要设置 {prefix}LLM_API_KEY")
        model = env("LLM_MODEL") or "gpt-4o-mini"
        return OpenAICompatibleProvider(api_key=api_key, model=model)

    elif provider == "deepseek":
        api_key = env("LLM_API_KEY")
        if not api_key:
            raise RuntimeError(f"使用 deepseek provider 需要设置 {prefix}LLM_API_KEY")
        model = env("LLM_MODEL") or "deepseek-chat"
        return OpenAICompatibleProvider(
            api_key=api_key, model=model, base_url="https://api.deepseek.com"
        )

    elif provider == "groq":
        api_key = env("LLM_API_KEY")
        if not api_key:
            raise RuntimeError(f"使用 groq provider 需要设置 {prefix}LLM_API_KEY")
        model = env("LLM_MODEL") or "llama-3.3-70b-versatile"
        return OpenAICompatibleProvider(
            api_key=api_key, model=model, base_url="https://api.groq.com/openai/v1"
        )

    else:
        raise ValueError(
            f"不支持的 LLM_PROVIDER: '{provider}'，"
            f"可选值: anthropic | openai | deepseek | groq"
        )


# 命名注册表：bot name → LLMProvider 实例（懒初始化）
_registry: dict[str, LLMProvider] = {}


def get_llm(name: str = "default") -> LLMProvider:
    """
    获取指定 Bot 的 LLM 实例（懒初始化 + 缓存）。

    name 对应的环境变量前缀：
      get_llm("news")    → NEWS_LLM_PROVIDER, NEWS_LLM_MODEL, NEWS_LLM_API_KEY
      get_llm("xhs")     → XHS_LLM_PROVIDER,  XHS_LLM_MODEL,  XHS_LLM_API_KEY
      get_llm()          → LLM_PROVIDER, LLM_MODEL, LLM_API_KEY（全局默认）
      get_llm("default") → 同上

    未设置 bot 专属变量时，自动 fallback 到全局 LLM_* 变量。
    """
    if name not in _registry:
        prefix = "" if name == "default" else f"{name.upper()}_"
        _registry[name] = _create_llm(prefix)
    return _registry[name]
