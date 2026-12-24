"""Options of the models module.

Moved from ``kazsocial/options/areas/intelligence.py`` (areas models); the ids keep their prefixes.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_M = "models"

OPTIONS: tuple[Option, ...] = (
    Option(
        'model.provider.openai_compatible',
        _M,
        B('Any OpenAI-compatible endpoint', 'أي خدمة متوافقة مع واجهة OpenAI'),
        'py:kazsocial.modules.models.adapters.openai_compatible:OpenAICompatibleProvider',
        notes=('The OpenAI-compatible HTTP API (/v1/chat/completions, /v1/embeddings, /v1/audio, '
               '/v1/images) that gateways and servers such as LiteLLM, SGLang and LocalAI serve. Port '
               "from Kazma's kazma-core/kazma_core/provider_adapters.py. "
               'The endpoint is not known to be on the organisation machine, so this provider is outside.'),
    ),
    Option(
        'model.provider.openai',
        _M,
        B('OpenAI', 'نماذج OpenAI'),
        'py:kazsocial.modules.models.adapters.openai:OpenAIProvider',
        notes=('The OpenAI API (platform.openai.com/docs/api-reference): Responses and Chat '
               'Completions, Embeddings, Audio, Images and Batch; data residency through regional '
               'projects.'),
    ),
    Option(
        'model.provider.azure_openai',
        _M,
        B('Azure OpenAI', 'خدمة Azure OpenAI'),
        'py:kazsocial.modules.models.adapters.azure_openai:AzureOpenAIProvider',
        notes=('Azure OpenAI in Azure AI Foundry: deployments per region and data zone, Microsoft '
               "Entra ID or key sign-in, the same request shapes as OpenAI's API."),
    ),
    Option(
        'model.provider.azure_ai_foundry',
        _M,
        B('Azure AI Foundry models', 'نماذج Azure AI Foundry'),
        'py:kazsocial.modules.models.adapters.azure_ai_foundry:AzureAIFoundryProvider',
        notes=('The Azure AI Model Inference API: serverless and managed deployments of Jais, Llama, '
               'Mistral, Phi, Cohere and other catalogue models.'),
    ),
    Option(
        'model.provider.anthropic',
        _M,
        B('Anthropic Claude', 'نماذج Claude من Anthropic'),
        'py:kazsocial.modules.models.adapters.anthropic:AnthropicProvider',
        notes=('The Anthropic Messages API: streaming, tool use, structured outputs, prompt caching, '
               'token counting and Message Batches.'),
    ),
    Option(
        'model.provider.google_gemini',
        _M,
        B('Google Gemini API', 'واجهة Gemini من Google'),
        'py:kazsocial.modules.models.adapters.google_gemini:GeminiProvider',
        notes=('The Gemini API (generativelanguage.googleapis.com): generateContent and its stream, '
               'embedContent, Imagen, context caching and batch mode.'),
    ),
    Option(
        'model.provider.google_vertex',
        _M,
        B('Google Vertex AI', 'منصة Vertex AI من Google'),
        'py:kazsocial.modules.models.adapters.google_vertex:VertexAIProvider',
        notes=('Vertex AI: Gemini and partner models per region (including Gulf regions where '
               'offered), text embeddings, the Ranking API, Imagen and batch prediction.'),
    ),
    Option(
        'model.provider.aws_bedrock',
        _M,
        B('Amazon Bedrock', 'منصة Amazon Bedrock'),
        'py:kazsocial.modules.models.adapters.aws_bedrock:BedrockProvider',
        notes=('Bedrock Runtime: Converse and ConverseStream, InvokeModel for Titan and Cohere '
               'embeddings, Rerank, Nova Canvas images and batch inference; IAM roles and per-region '
               'endpoints.'),
    ),
    Option(
        'model.provider.mistral',
        _M,
        B('Mistral AI', 'نماذج Mistral AI'),
        'py:kazsocial.modules.models.adapters.mistral:MistralProvider',
        notes="Mistral's La Plateforme API: chat, embeddings and batch; the same models can run on premises.",
    ),
    Option(
        'model.provider.cohere',
        _M,
        B('Cohere', 'نماذج Cohere'),
        'py:kazsocial.modules.models.adapters.cohere:CohereProvider',
        notes='The Cohere v2 API: Chat, Embed (multilingual, Arabic included) and Rerank.',
    ),
    Option(
        'model.provider.deepseek',
        _M,
        B('DeepSeek', 'نماذج DeepSeek'),
        'py:kazsocial.modules.models.adapters.deepseek:DeepSeekProvider',
        notes=('The DeepSeek API (OpenAI-compatible): chat and reasoning models, disk context '
               'caching. Reasoning tokens count against max_tokens.'),
    ),
    Option(
        'model.provider.qwen_dashscope',
        _M,
        B('Qwen (Alibaba Cloud Model Studio)', 'نماذج Qwen عبر Alibaba Cloud'),
        'py:kazsocial.modules.models.adapters.qwen_dashscope:QwenDashScopeProvider',
        notes=('The DashScope / Model Studio API (international endpoint, OpenAI-compatible mode): '
               'Qwen chat, text-embedding, gte-rerank, Paraformer speech recognition, CosyVoice and '
               'Wanx images.'),
    ),
    Option(
        'model.provider.xai',
        _M,
        B('xAI Grok', 'نماذج Grok من xAI'),
        'py:kazsocial.modules.models.adapters.xai:XAIProvider',
        notes='The xAI API (OpenAI-compatible): Grok chat, tool use and image generation.',
    ),
    Option(
        'model.provider.groq',
        _M,
        B('Groq', 'منصة Groq'),
        'py:kazsocial.modules.models.adapters.groq:GroqProvider',
        notes='The GroqCloud API (OpenAI-compatible): open models, Whisper transcription and text to speech.',
    ),
    Option(
        'model.provider.together',
        _M,
        B('Together AI', 'منصة Together AI'),
        'py:kazsocial.modules.models.adapters.together:TogetherProvider',
        notes='The Together API: open chat models, embeddings, rerank and image generation.',
    ),
    Option(
        'model.provider.openrouter',
        _M,
        B('OpenRouter', 'منصة OpenRouter'),
        'py:kazsocial.modules.models.adapters.openrouter:OpenRouterProvider',
        notes=('The OpenRouter API (OpenAI-compatible): many providers behind one key, with provider '
               'routing and data-policy filters (no-training, zero retention).'),
    ),
    Option(
        'model.provider.fireworks',
        _M,
        B('Fireworks AI', 'منصة Fireworks AI'),
        'py:kazsocial.modules.models.adapters.fireworks:FireworksProvider',
        notes='The Fireworks AI API (OpenAI-compatible): open models and embeddings.',
    ),
    Option(
        'model.provider.cerebras',
        _M,
        B('Cerebras', 'منصة Cerebras'),
        'py:kazsocial.modules.models.adapters.cerebras:CerebrasProvider',
        notes='The Cerebras Inference API (OpenAI-compatible).',
    ),
    Option(
        'model.provider.perplexity',
        _M,
        B('Perplexity Sonar', 'نماذج Sonar من Perplexity'),
        'py:kazsocial.modules.models.adapters.perplexity:PerplexityProvider',
        notes='The Perplexity Sonar API: answers grounded in web search, with their sources.',
    ),
    Option(
        'model.provider.nvidia_nim',
        _M,
        B('NVIDIA NIM', 'خدمات NVIDIA NIM'),
        'py:kazsocial.modules.models.adapters.nvidia_nim:NvidiaNimProvider',
        notes=('NIM microservices, hosted or on premises (OpenAI-compatible), with NeMo Retriever '
               'embedding and reranking services.'),
    ),
    Option(
        'model.provider.ibm_watsonx',
        _M,
        B('IBM watsonx.ai', 'منصة IBM watsonx.ai'),
        'py:kazsocial.modules.models.adapters.ibm_watsonx:WatsonxProvider',
        notes='The watsonx.ai API: hosts the ALLaM Arabic models; on premises through Cloud Pak for Data.',
    ),
    Option(
        'model.provider.oci_genai',
        _M,
        B('Oracle Cloud Generative AI', 'خدمة Oracle Cloud للذكاء التوليدي'),
        'py:kazsocial.modules.models.adapters.oci_genai:OciGenerativeAIProvider',
        notes='The OCI Generative AI service, with dedicated clusters; check which Gulf regions offer it.',
    ),
    Option(
        'model.provider.ollama',
        _M,
        B('Ollama (local)', 'Ollama (محلي)'),
        'py:kazsocial.modules.models.adapters.ollama:OllamaProvider',
        status=Status.WIRED,
        notes=(
            'The Ollama REST API (/api/chat). A local model: check_address allows loopback, '
            'and private addresses only when allow_private is set. Public addresses are refused.'
        ),
        local=True,
    ),
    Option(
        'model.provider.vllm',
        _M,
        B('vLLM server', 'خادم vLLM'),
        'py:kazsocial.modules.models.adapters.vllm:VLLMProvider',
        notes="vLLM's OpenAI-compatible server, with /score and /rerank and Whisper transcription.",
        local=True,
    ),
    Option(
        'model.provider.llamacpp',
        _M,
        B('llama.cpp server', 'خادم llama.cpp'),
        'py:kazsocial.modules.models.adapters.llamacpp:LlamaCppProvider',
        notes="llama-server's OpenAI-compatible endpoints, /embedding and /rerank.",
        local=True,
    ),
    Option(
        'model.provider.lmstudio',
        _M,
        B('LM Studio', 'برنامج LM Studio'),
        'py:kazsocial.modules.models.adapters.lmstudio:LMStudioProvider',
        notes="LM Studio's local server (OpenAI-compatible and its REST API).",
        local=True,
    ),
    Option(
        'model.provider.hf_tgi',
        _M,
        B('Hugging Face TGI', 'خادم Hugging Face لتوليد النصوص'),
        'py:kazsocial.modules.models.adapters.hf_tgi:HuggingFaceTGIProvider',
        notes="Text Generation Inference's Messages API (OpenAI-compatible), self-hosted.",
        local=True,
    ),
    Option(
        'model.provider.hf_tei',
        _M,
        B('Hugging Face TEI', 'خادم Hugging Face للتمثيلات المتجهية'),
        'py:kazsocial.modules.models.adapters.hf_tei:HuggingFaceTEIProvider',
        notes='Text Embeddings Inference (/embed, /rerank), self-hosted.',
        local=True,
    ),
    Option(
        'model.provider.hf_inference',
        _M,
        B('Hugging Face Inference Providers', 'مزوّدو الاستدلال في Hugging Face'),
        'py:kazsocial.modules.models.adapters.hf_inference:HuggingFaceInferenceProvider',
        notes=('The Hugging Face router (OpenAI-compatible chat) and the feature-extraction and '
               'text-to-image tasks.'),
    ),
    Option(
        'model.provider.voyage',
        _M,
        B('Voyage AI', 'نماذج Voyage AI'),
        'py:kazsocial.modules.models.adapters.voyage:VoyageProvider',
        notes='The Voyage AI API: embeddings and rerankers, multilingual.',
    ),
    Option(
        'model.provider.jina',
        _M,
        B('Jina AI', 'نماذج Jina AI'),
        'py:kazsocial.modules.models.adapters.jina:JinaProvider',
        notes='The Jina AI API: embeddings and rerankers, multilingual.',
    ),
    Option(
        'model.provider.sentence_transformers',
        _M,
        B('Local embeddings (Sentence Transformers)', 'تمثيلات متجهية محلية (Sentence Transformers)'),
        'py:kazsocial.modules.models.adapters.sentence_transformers:SentenceTransformersProvider',
        notes=('The sentence-transformers library in process: bi-encoders and cross-encoder '
               'rerankers; offline installs ship the weights in the image.'),
        local=True,
    ),
    Option(
        'model.provider.faster_whisper',
        _M,
        B('Local speech to text (faster-whisper)', 'تحويل الكلام إلى نص محليًا (faster-whisper)'),
        'py:kazsocial.modules.models.adapters.faster_whisper:FasterWhisperProvider',
        notes='The faster-whisper library (CTranslate2) in process; Arabic and English.',
        local=True,
    ),
    Option(
        'model.provider.piper',
        _M,
        B('Local text to speech (Piper)', 'تحويل النص إلى كلام محليًا (Piper)'),
        'py:kazsocial.modules.models.adapters.piper:PiperProvider',
        notes='The Piper neural voices in process, with its Arabic voices.',
        local=True,
    ),
    Option(
        'model.provider.elevenlabs',
        _M,
        B('ElevenLabs', 'خدمة ElevenLabs'),
        'py:kazsocial.modules.models.adapters.elevenlabs:ElevenLabsProvider',
        notes='The ElevenLabs API: text to speech and speech to text (Scribe).',
    ),
    Option(
        'model.provider.deepgram',
        _M,
        B('Deepgram', 'خدمة Deepgram'),
        'py:kazsocial.modules.models.adapters.deepgram:DeepgramProvider',
        notes='The Deepgram API: pre-recorded transcription and Aura text to speech.',
    ),
    Option(
        'model.provider.azure_speech',
        _M,
        B('Azure AI Speech', 'خدمة Azure AI Speech'),
        'py:kazsocial.modules.models.adapters.azure_speech:AzureSpeechProvider',
        notes=('Azure AI Speech: fast and batch transcription and neural voices, with Gulf Arabic '
               'locales (ar-KW, ar-SA, ar-AE, ar-QA, ar-BH, ar-OM).'),
    ),
    Option(
        'model.provider.google_speech',
        _M,
        B('Google Cloud speech', 'خدمات الكلام في Google Cloud'),
        'py:kazsocial.modules.models.adapters.google_speech:GoogleSpeechProvider',
        notes='Google Cloud Speech-to-Text v2 (Chirp) and Text-to-Speech.',
    ),
    Option(
        'model.provider.aws_speech',
        _M,
        B('Amazon Transcribe and Polly', 'خدمتا Amazon Transcribe وPolly'),
        'py:kazsocial.modules.models.adapters.aws_speech:AwsSpeechProvider',
        notes='Amazon Transcribe (Gulf Arabic ar-AE included) and Amazon Polly voices.',
    ),
    Option(
        'model.provider.stability',
        _M,
        B('Stability AI', 'نماذج Stability AI'),
        'py:kazsocial.modules.models.adapters.stability:StabilityProvider',
        notes='The Stability AI REST API: image generation and editing.',
    ),
    Option(
        'model.store.postgres',
        _M,
        B('Model settings and usage in Postgres', 'إعدادات النماذج واستهلاكها في Postgres'),
        'py:kazsocial.modules.models.adapters.store:PostgresModelStore',
        notes=("model_providers, model_routes, model_usage and model_budgets, through the platform's "
               'DatabasePort (kazsocial.modules.storage.ports), under row security.'),
    ),
    Option(
        'model.gateway.complete',
        _M,
        B('Routed chat completions', 'إكمال المحادثة الموجَّه'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.complete',
        requires=('model.routing', 'model.budgets', 'model.accounting'),
    ),
    Option(
        'model.streaming',
        _M,
        B('Streaming answers', 'الإجابات المتدفقة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.stream',
    ),
    Option(
        'model.token_counting',
        _M,
        B('Token counting', 'عدّ الرموز'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.count_tokens',
    ),
    Option(
        'model.gateway.embed',
        _M,
        B('Routed embeddings', 'التمثيلات المتجهية الموجَّهة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.embed',
    ),
    Option(
        'model.gateway.rerank',
        _M,
        B('Routed reranking', 'إعادة الترتيب الموجَّهة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.rerank',
    ),
    Option(
        'model.gateway.transcribe',
        _M,
        B('Routed speech to text', 'تحويل الكلام إلى نص الموجَّه'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.transcribe',
    ),
    Option(
        'model.gateway.speech',
        _M,
        B('Routed text to speech', 'تحويل النص إلى كلام الموجَّه'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.synthesise',
    ),
    Option(
        'model.gateway.images',
        _M,
        B('Routed image generation', 'توليد الصور الموجَّه'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.generate_image',
    ),
    Option(
        'model.routing',
        _M,
        B('Model routing per tenant', 'توجيه النماذج لكل جهة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.resolve_route',
    ),
    Option(
        'model.routing.fallbacks',
        _M,
        B('Model fallbacks', 'النماذج البديلة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.call_with_fallbacks',
        requires=('model.routing', 'model.routing.fallback_notice'),
    ),
    Option(
        'model.routing.fallback_notice',
        _M,
        B('Fallback notice', 'التنبيه عند استخدام البديل'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.notify_fallback',
    ),
    Option(
        'model.routing.test',
        _M,
        B('Route test', 'اختبار المسار'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.test_route',
    ),
    Option(
        'model.policy.local_only',
        _M,
        B('Local-only mode', 'وضع النماذج المحلية فقط'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.local_only',
        notes='No outside model at all: only self-hosted and in-process providers.',
    ),
    Option(
        'model.policy.residency',
        _M,
        B('Processing region', 'منطقة المعالجة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.enforce_residency',
    ),
    Option(
        'model.policy.pii_redaction',
        _M,
        B('Personal data hidden from outside models', 'إخفاء البيانات الشخصية عن النماذج الخارجية'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.redact_for_outside',
    ),
    Option(
        'model.prompt_caching',
        _M,
        B('Prompt caching', 'التخزين المؤقت للتعليمات'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.apply_cache_hints',
    ),
    Option(
        'model.structured_output',
        _M,
        B('Structured output', 'المخرجات المنظَّمة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.validate_structured',
    ),
    Option(
        'model.retry_policy',
        _M,
        B('Retry policy', 'سياسة إعادة المحاولة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.retry_policy',
    ),
    Option(
        'model.circuit_breaker',
        _M,
        B('Circuit breaker for failing providers', 'قاطع الدائرة للمزوّدين المتعثرين'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.breaker_open',
    ),
    Option(
        'model.health',
        _M,
        B('Provider health', 'حالة المزوّدين'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.provider_health',
    ),
    Option(
        'model.budgets',
        _M,
        B('Model budgets per tenant', 'ميزانيات النماذج لكل جهة'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.reserve_budget',
        notes="Port from Kazma's x_api/ai_budget.py (daily spend reservations).",
    ),
    Option(
        'model.pricing',
        _M,
        B('Model prices', 'أسعار النماذج'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.price',
    ),
    Option(
        'model.accounting',
        _M,
        B('Token accounting', 'محاسبة الرموز'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.settle',
    ),
    Option(
        'model.usage_report',
        _M,
        B('Model usage report', 'تقرير استهلاك النماذج'),
        'py:kazsocial.modules.models.services.model_gateway:ModelGateway.usage_report',
    ),
    Option(
        'model.role.drafting',
        _M,
        B('Model role: Drafting posts', 'دور النموذج: صياغة المنشورات'),
        'py:kazsocial.modules.models.ports:ModelRole.DRAFTING',
    ),
    Option(
        'model.role.replying',
        _M,
        B('Model role: Replying', 'دور النموذج: كتابة الردود'),
        'py:kazsocial.modules.models.ports:ModelRole.REPLYING',
    ),
    Option(
        'model.role.classification',
        _M,
        B('Model role: Classification', 'دور النموذج: التصنيف'),
        'py:kazsocial.modules.models.ports:ModelRole.CLASSIFICATION',
    ),
    Option(
        'model.role.embeddings',
        _M,
        B('Model role: Embeddings', 'دور النموذج: التمثيلات المتجهية'),
        'py:kazsocial.modules.models.ports:ModelRole.EMBEDDINGS',
    ),
    Option(
        'model.role.reranking',
        _M,
        B('Model role: Reranking', 'دور النموذج: إعادة الترتيب'),
        'py:kazsocial.modules.models.ports:ModelRole.RERANKING',
    ),
    Option(
        'model.role.moderation',
        _M,
        B('Model role: Moderation', 'دور النموذج: الإشراف على المحتوى'),
        'py:kazsocial.modules.models.ports:ModelRole.MODERATION',
    ),
    Option(
        'model.role.translation',
        _M,
        B('Model role: Translation', 'دور النموذج: الترجمة'),
        'py:kazsocial.modules.models.ports:ModelRole.TRANSLATION',
    ),
    Option(
        'model.role.vision',
        _M,
        B('Model role: Image understanding', 'دور النموذج: فهم الصور'),
        'py:kazsocial.modules.models.ports:ModelRole.VISION',
    ),
    Option(
        'model.role.speech_to_text',
        _M,
        B('Model role: Speech to text', 'دور النموذج: تحويل الكلام إلى نص'),
        'py:kazsocial.modules.models.ports:ModelRole.SPEECH_TO_TEXT',
    ),
    Option(
        'model.role.text_to_speech',
        _M,
        B('Model role: Text to speech', 'دور النموذج: تحويل النص إلى كلام'),
        'py:kazsocial.modules.models.ports:ModelRole.TEXT_TO_SPEECH',
    ),
    Option(
        'model.role.image_generation',
        _M,
        B('Model role: Image generation', 'دور النموذج: توليد الصور'),
        'py:kazsocial.modules.models.ports:ModelRole.IMAGE_GENERATION',
    ),
    Option(
        'model.role.summarisation',
        _M,
        B('Model role: Summarisation', 'دور النموذج: التلخيص'),
        'py:kazsocial.modules.models.ports:ModelRole.SUMMARISATION',
    ),
    Option(
        'model.role.extraction',
        _M,
        B('Model role: Fact extraction', 'دور النموذج: استخراج الحقائق'),
        'py:kazsocial.modules.models.ports:ModelRole.EXTRACTION',
    ),
    Option(
        'model.role.reviewing',
        _M,
        B('Model role: Draft review', 'دور النموذج: مراجعة المسودات'),
        'py:kazsocial.modules.models.ports:ModelRole.REVIEWING',
    ),
    Option(
        'model.role.judging',
        _M,
        B('Model role: Evaluation judge', 'دور النموذج: التحكيم في التقييمات'),
        'py:kazsocial.modules.models.ports:ModelRole.JUDGING',
    ),
    Option(
        'model.role.agent',
        _M,
        B('Model role: Planning and tool use', 'دور النموذج: التخطيط واستخدام الأدوات'),
        'py:kazsocial.modules.models.ports:ModelRole.AGENT',
    ),
    Option(
        'model.role.ocr',
        _M,
        B('Model role: Reading text in images', 'دور النموذج: قراءة النص في الصور'),
        'py:kazsocial.modules.models.ports:ModelRole.OCR',
    ),
    Option(
        'model.capabilities',
        _M,
        B('Model capabilities', 'قدرات النماذج'),
        'py:kazsocial.modules.models.ports:ModelCapability',
    ),
    Option(
        'model.residency',
        _M,
        B('Processing region choices', 'خيارات منطقة المعالجة'),
        'py:kazsocial.modules.models.ports:Residency',
    ),
    Option('model.data.providers', _M, B('Model providers', 'مزوّدو النماذج'), 'table:model_providers'),
    Option('model.data.routes', _M, B('Model routes', 'مسارات النماذج'), 'table:model_routes'),
    Option('model.data.usage', _M, B('Model usage', 'استهلاك النماذج'), 'table:model_usage'),
    Option('model.data.budgets', _M, B('Model budgets', 'ميزانيات النماذج'), 'table:model_budgets'),
    # --- language detection (moved from the agent) ---
    # --- language detection (moved from the agent) ---
    Option(
        'model.language.script',
        _M,
        B('Language by script', 'تحديد اللغة من نوع الحروف'),
        'py:kazsocial.modules.models.adapters.language:ScriptLanguageDetector',
        notes=('No model: counts Arabic and Latin letters (kazsocial.kernel.text.direction_of_text) and '
               'reads mixed text; the fallback that always works offline.'),
    ),
    Option(
        'model.language.fasttext',
        _M,
        B('fastText language identification', 'تحديد اللغة بنموذج fastText'),
        'py:kazsocial.modules.models.adapters.language:FastTextLanguageDetector',
        notes="fastText's lid.176 model in process (fasttext); shipped in offline images.",
    ),
    Option(
        'model.language.lingua',
        _M,
        B('Lingua language detection', 'تحديد اللغة بمكتبة Lingua'),
        'py:kazsocial.modules.models.adapters.language:LinguaLanguageDetector',
        notes='The lingua-language-detector library in process; strong on short texts.',
    ),
    Option(
        'model.language.cld3',
        _M,
        B('CLD3 language detection', 'تحديد اللغة بمكتبة CLD3'),
        'py:kazsocial.modules.models.adapters.language:Cld3LanguageDetector',
        notes="Google's Compact Language Detector 3 (gcld3) in process.",
    ),
    Option(
        'model.language.model',
        _M,
        B('Language and dialect by a model', 'تحديد اللغة واللهجة بنموذج'),
        'py:kazsocial.modules.models.adapters.language:ModelLanguageDetector',
        notes="The tenant's classification route (a ChatModelPort given by wiring), with structured output.",
    ),
)
