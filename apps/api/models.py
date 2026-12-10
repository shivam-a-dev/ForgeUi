# models.py
import os
from collections.abc import Sequence
from contextvars import ContextVar, Token
from typing import Any, Literal
from langchain_core.runnables import Runnable, RunnableConfig
from langchain_mistralai import ChatMistralAI
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_openai import ChatOpenAI
from config import get_settings

settings = get_settings()

ModelTier = Literal["free", "pro"]
current_model_tier: ContextVar[ModelTier] = ContextVar("forge_model_tier", default="free")


def get_model_tier() -> ModelTier:
    tier = current_model_tier.get()
    return "pro" if tier == "pro" else "free"


def set_model_tier(tier: str | None) -> Token[ModelTier]:
    normalized: ModelTier = "pro" if (tier or "").strip().lower() == "pro" else "free"
    return current_model_tier.set(normalized)


def reset_model_tier(token: Token[ModelTier]) -> None:
    current_model_tier.reset(token)


class TieredModelProxy(Runnable[Any, Any]):
    """
    Context-aware LangChain Runnable proxy that dynamically routes every call
    to `free_model` when `current_model_tier == 'free'` and `pro_model` when `'pro'`.
    Preserves tier isolation across `.with_structured_output()`, `.bind_tools()`, and `.with_fallbacks()`.
    """

    def __init__(self, free_llm: Any, pro_llm: Any, label: str = "tiered"):
        super().__init__()
        self._free_llm = free_llm
        self._pro_llm = pro_llm
        self._label = label

    def _active(self) -> Any:
        return self._pro_llm if get_model_tier() == "pro" else self._free_llm

    @property
    def model_name(self) -> str:
        active = self._active()
        return str(getattr(active, "model_name", getattr(active, "model", self._label)))

    def invoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        return self._active().invoke(input, config=config, **kwargs)

    async def ainvoke(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any) -> Any:
        return await self._active().ainvoke(input, config=config, **kwargs)

    def stream(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any):
        return self._active().stream(input, config=config, **kwargs)

    async def astream(self, input: Any, config: RunnableConfig | None = None, **kwargs: Any):
        async for chunk in self._active().astream(input, config=config, **kwargs):
            yield chunk

    def with_structured_output(self, *args: Any, **kwargs: Any) -> "TieredModelProxy":
        return TieredModelProxy(
            self._free_llm.with_structured_output(*args, **kwargs),
            self._pro_llm.with_structured_output(*args, **kwargs),
            label=f"{self._label}:structured",
        )

    def bind_tools(self, *args: Any, **kwargs: Any) -> "TieredModelProxy":
        return TieredModelProxy(
            self._free_llm.bind_tools(*args, **kwargs),
            self._pro_llm.bind_tools(*args, **kwargs),
            label=f"{self._label}:tools",
        )

    def with_fallbacks(self, fallbacks: Sequence[Any], **kwargs: Any) -> "TieredModelProxy":
        return TieredModelProxy(
            self._free_llm.with_fallbacks(fallbacks, **kwargs),
            self._pro_llm.with_fallbacks(fallbacks, **kwargs),
            label=f"{self._label}:fallbacks",
        )


class TieredCandidateList(Sequence[Any]):
    """
    Dynamic sequence of LLM candidates that returns strictly free-tier models on 'free'
    and ranked OpenRouter frontier models on 'pro'.
    """

    def __init__(self, free_candidates: list[Any], pro_candidates: list[Any]):
        self._free = list(free_candidates)
        self._pro = list(pro_candidates)

    def _active(self) -> list[Any]:
        return self._pro if get_model_tier() == "pro" else self._free

    def __getitem__(self, index: Any) -> Any:
        return self._active()[index]

    def __len__(self) -> int:
        return len(self._active())

    def __iter__(self):
        return iter(self._active())

    def __repr__(self) -> str:
        tier = get_model_tier()
        names = [getattr(m, "model_name", getattr(m, "model", type(m).__name__)) for m in self._active()]
        return f"TieredCandidateList(tier={tier!r}, models={names!r})"


def _default_openrouter_extra_body(model_slug: str) -> dict | None:
    """
    Caps or disables hidden reasoning tokens on OpenRouter thinking models so output budgets
    and latency go toward actual code/JSON instead of burning 10k+ hidden reasoning tokens.
    """
    lower = model_slug.lower()
    if "deepseek" in lower or "gpt-6" in lower:
        return {"reasoning": {"enabled": False}}
    if "glm-5" in lower or "z-ai/glm" in lower:
        # GLM-5.3 Flash requires reasoning to stay enabled; cap it at 512 tokens
        return {"reasoning": {"max_tokens": 512}}
    if "gemini-4" in lower:
        return {"reasoning": {"effort": "low"}}
    return None


def build_chat_model(
    model_name: str,
    temperature: float = 0.0,
    timeout: int = 120,
    max_retries: int = 2,
    max_tokens: int | None = None,
    extra_body: dict | None = None,
):
    """
    Universal factory that instantiates any LLM provider by model name or prefix.
    Allows seamlessly replacing models later via environment variables (e.g. CODER_MODEL, CRITIC_MODEL)
    without touching graph or node orchestration code.

    Supported formats:
    - 'claude-3-7-sonnet', 'claude-3-5-sonnet', 'claude-*':
        Uses ChatAnthropic if anthropic API key is available, or OpenRouter fallback.
    - 'gpt-4o', 'gpt-4o-mini', 'o1', 'o3-*':
        Uses ChatOpenAI with OpenAI direct API key.
    - 'openrouter/<provider>/<model>' or '<provider>/<model>':
        Uses ChatOpenAI with OpenRouter endpoint.
    - 'gemini-*':
        Uses ChatGoogleGenerativeAI with Google Gemini API key.
    - 'mistral-*', 'codestral-*':
        Uses ChatMistralAI with Mistral API key.
    """
    clean_name = model_name.strip()
    clean_lower = clean_name.lower()

    # 1. Anthropic Claude (Direct API; explicit `openrouter/...` goes straight to branch #3)
    if "claude" in clean_lower and not clean_lower.startswith("openrouter/"):
        anthropic_key = (
            getattr(settings, "anthropic_api_key", None)
            and settings.anthropic_api_key.get_secret_value()
        ) or os.getenv("ANTHROPIC_API_KEY")

        if anthropic_key:
            try:
                from langchain_anthropic import ChatAnthropic
                return ChatAnthropic(
                    model=clean_name,
                    api_key=anthropic_key,
                    temperature=temperature,
                    timeout=timeout,
                    max_retries=2,
                )
            except ImportError:
                print("[models] langchain-anthropic not installed; falling back to OpenRouter for Claude.")

        # Fallback to OpenRouter for Claude if OpenRouter key exists
        openrouter_key = (
            settings.openrouter_api_key.get_secret_value()
            if settings.openrouter_api_key else os.getenv("OPENROUTER_API_KEY")
        )
        if openrouter_key:
            openrouter_model = clean_name if "/" in clean_name else f"anthropic/{clean_name}"
            return ChatOpenAI(
                model=openrouter_model,
                api_key=openrouter_key,
                base_url="https://openrouter.ai/api/v1",
                temperature=temperature,
                timeout=timeout,
                max_retries=2,
            )

    # 2. OpenAI Direct (GPT-4o, o3, etc.)
    if any(clean_lower.startswith(prefix) for prefix in ("gpt-", "o1", "o3", "chatgpt")):
        openai_key = (
            settings.openai_api_key.get_secret_value()
            if settings.openai_api_key else os.getenv("OPENAI_API_KEY")
        )
        return ChatOpenAI(
            model=clean_name,
            api_key=openai_key,
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 2b. NVIDIA NIM (Nemotron / MiniMax / NVIDIA Build API — OpenAI-compatible)
    if clean_lower.startswith("nvidia/") or clean_lower.startswith("nim/"):
        target_model = clean_name.replace("nim/", "")
        nv_key = (
            settings.nv_api_key.get_secret_value()
            if getattr(settings, "nv_api_key", None)
            else (os.getenv("NVIDIA_API_KEY") or os.getenv("NV_API_KEY"))
        )
        nv_kwargs: dict = dict(
            model=target_model,
            api_key=nv_key,
            base_url="https://integrate.api.nvidia.com/v1",
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )
        if max_tokens is not None:
            nv_kwargs["max_tokens"] = max_tokens
        effective_extra = (
            extra_body
            if extra_body is not None
            else {"chat_template_kwargs": {"enable_thinking": False}}
        )
        if effective_extra:
            nv_kwargs["extra_body"] = effective_extra
        return ChatOpenAI(**nv_kwargs)

    # 3. OpenRouter explicitly prefixed
    if clean_lower.startswith("openrouter/") or ("/" in clean_name and not clean_lower.startswith("groq/")):
        target_model = clean_name.replace("openrouter/", "")
        openrouter_key = (
            settings.openrouter_api_key.get_secret_value()
            if settings.openrouter_api_key else os.getenv("OPENROUTER_API_KEY")
        )
        kwargs: dict = dict(
            model=target_model,
            api_key=openrouter_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )
        effective_extra = extra_body if extra_body is not None else _default_openrouter_extra_body(target_model)
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if effective_extra:
            kwargs["extra_body"] = effective_extra
        return ChatOpenAI(**kwargs)

    # 4. Google Gemini
    if "gemini" in clean_lower:
        g_kwargs: dict = dict(
            model=clean_name,
            api_key=settings.gemini_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )
        if max_tokens is not None:
            g_kwargs["max_output_tokens"] = max_tokens
        # Cap reasoning/thinking tokens so agent loops stay fast and never burn 50k+ hidden thinking tokens
        if any(tag in clean_lower for tag in ("gemini-4", "gemini-3")):
            if "lite" not in clean_lower:
                g_kwargs["thinking_level"] = (os.getenv("GEMINI_THINKING_LEVEL") or "low").strip().lower()
        elif "gemini-2.5" in clean_lower and "lite" not in clean_lower:
            g_kwargs["thinking_budget"] = int(os.getenv("GEMINI_THINKING_BUDGET") or "1024")
        return ChatGoogleGenerativeAI(**g_kwargs)

    # 5. Mistral / Codestral
    if "mistral" in clean_lower or "codestral" in clean_lower:
        return ChatMistralAI(
            model=clean_name,
            api_key=settings.mistral_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 6. Groq (OpenAI-compatible LPU endpoint — zero extra langchain_groq dependency)
    if clean_lower.startswith("groq/"):
        target_model = clean_name.replace("groq/", "")
        groq_kwargs: dict = dict(
            model=target_model,
            api_key=settings.groq_api_key.get_secret_value(),
            base_url="https://api.groq.com/openai/v1",
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )
        if max_tokens is not None:
            groq_kwargs["max_tokens"] = max_tokens
        if extra_body:
            groq_kwargs["extra_body"] = extra_body
        return ChatOpenAI(**groq_kwargs)

    # Default fallback
    return ChatGoogleGenerativeAI(
        model=clean_name,
        api_key=settings.gemini_api_key.get_secret_value(),
        temperature=temperature,
        timeout=timeout,
        max_retries=1,
    )


# ── Fast Free Utility Helpers (Guardrail, Router, Clarify, Summary, Titles, Specialist Workers) ──
# Uses ultra-fast free NVIDIA Nemotron Lightning (0.82s) first with instant OpenRouter fallback.
free_nemotron_lightning = build_chat_model(
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    temperature=0.0,
    timeout=30,
    max_retries=0,
    max_tokens=8192,
)
free_gemini_lite = ChatGoogleGenerativeAI(
    model="gemini-3.1-flash-lite",
    api_key=settings.gemini_api_key.get_secret_value(),
    timeout=25,
    max_retries=0,
)

# ── UNIFIED FLAGSHIP OPENROUTER STACK (Standard 3-Build Beta + Unlimited Pro) ──
# 1. DeepSeek V4.1 Flash — fast, reliable multi-file React/TS (~$0.05/$0.20 per M)
# 2. GLM-5.3 Flash       — native vision, tuned for landing pages & visual fidelity (~$0.036/$0.08-0.50 per M)
# 3. GPT-6 Luna          — rock-solid structured output fallback (~$0.10/$0.50 per M)
# Standard accounts are protected by a strict 3-successful-build Beta quota in Postgres;
# Approved Pro accounts & Admin get unlimited builds (and optional PRO_CODER_MODEL override).
or_glm_flash = build_chat_model(
    "openrouter/z-ai/glm-5.3-flash",
    timeout=90,
    max_retries=0,
    max_tokens=32768,
    extra_body={"reasoning": {"max_tokens": 512}},
)
or_glm_svg_craft = build_chat_model(
    "openrouter/z-ai/glm-5.3-flash",
    timeout=60,
    max_retries=0,
    max_tokens=6144,
    extra_body={"reasoning": {"max_tokens": 1024}},
)
or_deepseek_flash = build_chat_model(
    "openrouter/deepseek/deepseek-v4.1-flash",
    timeout=90,
    max_retries=0,
    max_tokens=32768,
)
or_gpt_luna = build_chat_model(
    "openrouter/openai/gpt-6-luna",
    timeout=60,
    max_retries=0,
    max_tokens=32768,
)

openrouter_ranked_stack = [or_deepseek_flash, or_glm_flash, or_gpt_luna]
openrouter_vision_stack = [or_glm_flash, or_gpt_luna, or_deepseek_flash]
pro_svg_craft_candidates = [or_glm_svg_craft, or_deepseek_flash, or_gpt_luna]

# 1. Fast & Cheap Utility Stack (Guardrail, Title, Summary, Clarify, Text Router)
fast_override = getattr(settings, "fast_model_name", None) or os.getenv("FAST_MODEL")
if fast_override:
    try:
        shared_fast_model = build_chat_model(fast_override, timeout=20, max_retries=0).with_fallbacks(
            [free_nemotron_lightning, free_gemini_lite]
        )
        print(f"[models] Custom fast model configured: {fast_override}")
    except Exception as e:
        print(f"[models] Error configuring custom fast model {fast_override}: {e}. Using default.")
        shared_fast_model = free_nemotron_lightning.with_fallbacks([free_gemini_lite])
else:
    shared_fast_model = free_nemotron_lightning.with_fallbacks([free_gemini_lite])

fast_model = TieredModelProxy(shared_fast_model, shared_fast_model, label="fast_model")

# 2. Direct Paid Google AI Studio Shared Stack (zero OpenRouter dependency)
gemini_primary = free_gemini_lite
gemini_lite = free_gemini_lite

_gemini_38_shared = build_chat_model("gemini-3.8-flash", temperature=0.0, timeout=90, max_retries=0, max_tokens=16384)
_gemini_4_shared = build_chat_model("gemini-4-hydrogen", temperature=0.0, timeout=90, max_retries=0, max_tokens=24576)
direct_gemini_shared_stack = [_gemini_38_shared, _gemini_4_shared]

shared_reasoning_candidates = list(direct_gemini_shared_stack)
shared_reasoning_model = _gemini_38_shared.with_fallbacks([_gemini_4_shared])

reasoning_model_candidates = TieredCandidateList(shared_reasoning_candidates, shared_reasoning_candidates)
reasoning_model = TieredModelProxy(
    shared_reasoning_model,
    shared_reasoning_model,
    label="reasoning_model",
)

# 3. High-Quality Design & Blueprint Stack (planner, synthesize, visual_refiner)
shared_design_candidates = list(direct_gemini_shared_stack)
shared_design_model = _gemini_38_shared.with_fallbacks([_gemini_4_shared])

design_model_candidates = TieredCandidateList(shared_design_candidates, shared_design_candidates)
design_model = TieredModelProxy(
    shared_design_model,
    shared_design_model,
    label="design_model",
)

# 4. Legacy Codegen Stack (generate_code fallback) — also wired to Paid Gemini
base_coder_primary = _gemini_4_shared
base_coder_fallbacks = [_gemini_38_shared]
standard_coder_candidates = [base_coder_primary, *base_coder_fallbacks]
standard_coder_model = base_coder_primary.with_fallbacks(base_coder_fallbacks)
pro_coder_candidates = list(standard_coder_candidates)
pro_coder_model = standard_coder_model

print(
    "[models] Direct Paid Google AI Studio Stack Ready | "
    "Design/Critic: gemini-3.8-flash | Builder/Coder: gemini-4-hydrogen"
)

coder_model_candidates = TieredCandidateList(standard_coder_candidates, pro_coder_candidates)
coder_model = TieredModelProxy(
    standard_coder_model,
    pro_coder_model,
    label="coder_model",
)

# 4b. Unified Multimodal Tool-Calling Builder Agent Stack (Direct Paid Google AI Studio)
# Both Standard (3-build Beta quota) and Pro (Unlimited) receive the exact same flagship UI craft:
#   Primary:   gemini-4-hydrogen (Gemini 4 workhorse: $1.50/$7.50 per 1M, ~$0.15 implicit cached, 1M ctx)
#   Fallbacks: gemini-3.8-flash -> gemini-4-neon -> gemini-3.1-pro-preview-customtools
# Optional env overrides: BUILDER_AGENT_MODEL (both tiers), PRO_AGENT_MODEL, STANDARD_AGENT_MODEL
_shared_agent_override = (os.getenv("BUILDER_AGENT_MODEL") or "").strip()
_pro_agent_slug = (
    os.getenv("PRO_AGENT_MODEL")
    or _shared_agent_override
    or "gemini-4-hydrogen"
).strip()
_std_agent_slug = (
    os.getenv("STANDARD_AGENT_MODEL")
    or _shared_agent_override
    or "gemini-4-hydrogen"
).strip()

_agent_pro_primary = build_chat_model(_pro_agent_slug, temperature=0.0, timeout=110, max_retries=0, max_tokens=40960)
_agent_std_primary = (
    _agent_pro_primary
    if _std_agent_slug == _pro_agent_slug
    else build_chat_model(_std_agent_slug, temperature=0.0, timeout=110, max_retries=0, max_tokens=40960)
)
_agent_gemini_38_flash_fb = build_chat_model("gemini-3.8-flash", temperature=0.0, timeout=110, max_retries=0, max_tokens=40960)
_agent_gemini_4_neon_fb = build_chat_model("gemini-4-neon", temperature=0.0, timeout=110, max_retries=0, max_tokens=40960)
_agent_gemini_31_pro_fb = build_chat_model("gemini-3.1-pro-preview-customtools", temperature=0.0, timeout=110, max_retries=0, max_tokens=40960)


def _dedupe_candidates(items: list) -> list:
    out, seen = [], set()
    for m in items:
        key = str(getattr(m, "model", getattr(m, "model_name", id(m))))
        if key not in seen:
            seen.add(key)
            out.append(m)
    return out


builder_agent_pro_candidates = _dedupe_candidates([
    _agent_pro_primary,
    _agent_gemini_38_flash_fb,
    _agent_gemini_4_neon_fb,
    _agent_gemini_31_pro_fb,
])
builder_agent_std_candidates = _dedupe_candidates([
    _agent_std_primary,
    _agent_gemini_38_flash_fb,
    _agent_gemini_4_neon_fb,
    _agent_gemini_31_pro_fb,
])
builder_agent_candidates = TieredCandidateList(builder_agent_std_candidates, builder_agent_pro_candidates)
builder_agent_model = TieredModelProxy(
    builder_agent_std_candidates[0].with_fallbacks(builder_agent_std_candidates[1:]),
    builder_agent_pro_candidates[0].with_fallbacks(builder_agent_pro_candidates[1:]),
    label="builder_agent_model",
)
print(
    f"[models] Unified Builder Agent Ready (Direct Google AI Studio) | "
    f"Standard: {_std_agent_slug} | Pro: {_pro_agent_slug}"
)

svg_craft_model_candidates = TieredCandidateList(pro_svg_craft_candidates, pro_svg_craft_candidates)

# 5. Adversarial Vision Critic (visual_critic — Direct Paid Gemini 3.8 Flash -> Gemini 4 Hydrogen)
critic_override = getattr(settings, "critic_model", None) or os.getenv("CRITIC_MODEL")
if critic_override:
    try:
        custom_critic = build_chat_model(critic_override, timeout=90, max_retries=0, max_tokens=4096)
        shared_critic_vision_model = custom_critic.with_fallbacks(direct_gemini_shared_stack)
        print(f"[models] Custom critic vision model active: {critic_override}")
    except Exception as e:
        print(f"[models] Failed to load custom critic {critic_override}: {e}. Using direct Gemini vision stack.")
        shared_critic_vision_model = _gemini_38_shared.with_fallbacks([_gemini_4_shared])
else:
    shared_critic_vision_model = _gemini_38_shared.with_fallbacks([_gemini_4_shared])

critic_vision_model = TieredModelProxy(
    shared_critic_vision_model,
    shared_critic_vision_model,
    label="critic_vision_model",
)

# 6. Parallel Specialist Workers (Product / Research / Design — $0 Free Nemotron -> Gemini Flash Lite)
worker_model = free_nemotron_lightning.with_fallbacks([free_gemini_lite])

from openai import AsyncOpenAI
from groq import AsyncGroq

embedding_model = GoogleGenerativeAIEmbeddings(
    model="gemini-embedding-001",
    api_key=settings.gemini_api_key.get_secret_value(),
    output_dimensionality=768
)

# 7. Audio Transcription Models (Free tier: Groq Whisper ONLY; Pro tier: OpenAI Whisper with Groq fallback)
openai_client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
groq_client = AsyncGroq(api_key=settings.groq_api_key.get_secret_value())

async def transcribe_audio_whisper(
    filename: str,
    audio_bytes: bytes,
    content_type: str = "audio/webm",
    use_pro: bool = False,
) -> str:
    """
    Transcribes uploaded audio:
    - Standard/Free users: uses free Groq Whisper (whisper-large-v3) directly ($0 cost).
    - Pro users: uses OpenAI Whisper (whisper-1) with Groq fallback.
    """
    if not use_pro:
        transcription = await groq_client.audio.transcriptions.create(
            model="whisper-large-v3",
            file=(filename, audio_bytes),
        )
        return transcription.text.strip()

    try:
        transcription = await openai_client.audio.transcriptions.create(
            model="whisper-1",
            file=(filename, audio_bytes, content_type),
        )
        return transcription.text.strip()
    except Exception as openai_err:
        print(f"[Whisper] OpenAI transcription error: {openai_err}. Attempting Groq fallback...")
        try:
            transcription = await groq_client.audio.transcriptions.create(
                model="whisper-large-v3",
                file=(filename, audio_bytes),
            )
            return transcription.text.strip()
        except Exception as groq_err:
            print(f"[Whisper] Groq fallback error: {groq_err}")
            raise openai_err
