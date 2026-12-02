# models.py
import os
from langchain_mistralai import ChatMistralAI
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_openai import ChatOpenAI
from config import get_settings

settings = get_settings()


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

    # 1. Anthropic Claude (Direct or OpenRouter)
    if "claude" in clean_lower:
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
        return ChatGoogleGenerativeAI(
            model=clean_name,
            api_key=settings.gemini_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 5. Mistral / Codestral
    if "mistral" in clean_lower or "codestral" in clean_lower:
        return ChatMistralAI(
            model=clean_name,
            api_key=settings.mistral_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 6. Groq
    if clean_lower.startswith("groq/"):
        target_model = clean_name.replace("groq/", "")
        from langchain_groq import ChatGroq
        return ChatGroq(
            model=target_model,
            api_key=settings.groq_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # Default fallback
    return ChatGoogleGenerativeAI(
        model=clean_name,
        api_key=settings.gemini_api_key.get_secret_value(),
        temperature=temperature,
        timeout=timeout,
        max_retries=1,
    )


# ── Ranked Ultra-Cheap Native-Vision OpenRouter Stack (UI & Code Quality Critical) ──
# 1. GLM-5.3 Flash       — tuned for landing pages, visual fidelity & screenshot-to-code (~$0.036/$0.08-0.50 per M)
# 2. DeepSeek V4.1 Flash — fast fallback with strong React/TS reliability (~$0.05/$0.20 per M)
# 3. GPT-6 Luna          — rock-solid structured output fallback (~$0.10/$0.50 per M)
# Note: Avoid `:floor` routing — it pins to congested slow providers that stall 95s+ mid-stream.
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
svg_craft_model_candidates = [or_glm_svg_craft, or_deepseek_flash, or_gpt_luna]

# 1. Fast & Cheap Utility Stack (Guardrail, Title, Summary, Clarify, Text Router)
# Uses FREE Google Gemini Flash Lite first (zero impact on UI quality), failing over immediately on 503/429.
fast_gemini = ChatGoogleGenerativeAI(
    model="gemini-flash-lite-latest",
    api_key=settings.gemini_api_key.get_secret_value(),
    timeout=20,
    max_retries=0,
)

fast_override = getattr(settings, "fast_model_name", None) or os.getenv("FAST_MODEL")
if fast_override:
    try:
        fast_model = build_chat_model(fast_override, timeout=20, max_retries=0).with_fallbacks(
            [fast_gemini, or_deepseek_flash, or_gpt_luna]
        )
        print(f"[models] Custom fast model configured: {fast_override}")
    except Exception as e:
        print(f"[models] Error configuring custom fast model {fast_override}: {e}. Using default.")
        fast_model = fast_gemini.with_fallbacks([or_deepseek_flash, or_gpt_luna])
else:
    fast_model = fast_gemini.with_fallbacks([or_deepseek_flash, or_gpt_luna])

# 2. Free-First Utility Reasoning Stack (syntax_fixer, ast_validator, qa_agent, content_inventory, micro-patches)
# Drops flaky Gemini 3.5 models; uses free gemini-flash-lite-latest first with instant OpenRouter failover.
gemini_primary = ChatGoogleGenerativeAI(
    model="gemini-flash-lite-latest",
    api_key=settings.gemini_api_key.get_secret_value(),
    timeout=45,
    max_retries=0,
)
gemini_lite = gemini_primary

reasoning_model_candidates = [gemini_primary] + openrouter_ranked_stack
reasoning_model = gemini_primary.with_fallbacks(openrouter_ranked_stack)

# 3. High-Quality Design & Blueprint Stack (planner, synthesize, visual_refiner)
# Runs directly on the ranked OpenRouter stack (DeepSeek V4.1 Flash primary -> GLM-5.3 Flash -> GPT-6 Luna).
design_model_candidates = list(openrouter_ranked_stack)
design_model = or_deepseek_flash.with_fallbacks([or_glm_flash, or_gpt_luna])

# 4. Primary Codegen Stack (generate_code) — NO Gemini Direct in codegen
coder_override = (getattr(settings, "coder_model", None) or os.getenv("CODER_MODEL") or "").strip()
if coder_override:
    try:
        frontier_coder_primary = build_chat_model(
            coder_override,
            timeout=90,
            max_retries=0,
            max_tokens=32768,
        )
        primary_slug = coder_override.replace("openrouter/", "").strip().lower()
        coder_fallback_models = [
            m for m in openrouter_ranked_stack
            if (getattr(m, "model_name", "") or "").strip().lower() != primary_slug
        ]
        coder_model = frontier_coder_primary.with_fallbacks(coder_fallback_models)
        print(f"[models] Primary codegen model active: {coder_override} (fallbacks: {[m.model_name for m in coder_fallback_models]})")
    except Exception as e:
        print(f"[models] Failed to load custom coder {coder_override}: {e}. Using ranked OpenRouter stack.")
        frontier_coder_primary = or_deepseek_flash
        coder_fallback_models = [or_glm_flash, or_gpt_luna]
        coder_model = frontier_coder_primary.with_fallbacks(coder_fallback_models)
else:
    frontier_coder_primary = or_deepseek_flash
    coder_fallback_models = [or_glm_flash, or_gpt_luna]
    coder_model = frontier_coder_primary.with_fallbacks(coder_fallback_models)

coder_model_candidates = [frontier_coder_primary, *coder_fallback_models]

# 5. Vision Review & Multimodal Planning/Synthesis (visual_critic, multimodal planner/synthesize/router)
# Keeps native-vision GLM-5.3 Flash -> GPT-6 Luna first for screenshot analysis.
critic_override = getattr(settings, "critic_model", None) or os.getenv("CRITIC_MODEL")
if critic_override:
    try:
        custom_critic = build_chat_model(critic_override, timeout=90, max_retries=0, max_tokens=4096)
        critic_vision_model = custom_critic.with_fallbacks(openrouter_vision_stack)
        print(f"[models] Custom critic vision model active: {critic_override}")
    except Exception as e:
        print(f"[models] Failed to load custom critic {critic_override}: {e}. Using vision OpenRouter stack.")
        critic_vision_model = or_glm_flash.with_fallbacks([or_gpt_luna, or_deepseek_flash])
else:
    critic_vision_model = or_glm_flash.with_fallbacks([or_gpt_luna, or_deepseek_flash])

# 6. Parallel Specialist Workers (Product / Research / Design)
# Free Gemini Lite first, instant failover to DeepSeek V4.1 Flash -> GPT-6 Luna on 503/429.
worker_model = gemini_lite.with_fallbacks([or_deepseek_flash, or_gpt_luna])

from openai import AsyncOpenAI
from groq import AsyncGroq

embedding_model = GoogleGenerativeAIEmbeddings(
    model="gemini-embedding-001",
    api_key=settings.gemini_api_key.get_secret_value(),
    output_dimensionality=768
)

# 4. Audio Transcription Models (OpenAI Whisper with Groq Fallback)
openai_client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
groq_client = AsyncGroq(api_key=settings.groq_api_key.get_secret_value())

async def transcribe_audio_whisper(filename: str, audio_bytes: bytes, content_type: str = "audio/webm") -> str:
    """
    Transcribes audio using OpenAI Whisper (whisper-1), with fallback to Groq Whisper (whisper-large-v3).
    """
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
