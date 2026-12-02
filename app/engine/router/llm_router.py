import asyncio
import json
import re
import time
from typing import Any, List, Dict, Optional, Tuple, AsyncGenerator
import httpx
from app.core.logger import logger
from app.core.database import get_setting
from app.engine.cleaner.post_editor import post_edit_translation
from app.engine.router.local_slm_provider import AdaptiveEndpointRateLimiter, LocalGGUFProvider, LocalSLMConfig

rate_limiter = AdaptiveEndpointRateLimiter()

FREE_PROVIDERS = {"free", "gemini", "groq", "ollama", "local_slm", "local_gguf", "kilo", "ovh", "pollinations", "google_free", "gtx"}

DEFAULT_MODELS = {
    "free": "gemini-2.5-flash",
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "deepseek": "deepseek-chat",
    "ollama": "qwen2.5:14b",
    "local_slm": "local-gguf",
    "local_gguf": "local-gguf",
    "kilo": "baidu/ernie-5.5-flash-preview:free",
    "ovh": "DeepSeek-V4.1-Flash-1017",
    "pollinations": "openai",
    "google_free": "gtx-engine",
    "gtx": "gtx-engine",
}


def _format_llm_user_prompt(user_content: str) -> str:
    """Đóng gói chỉ dẫn đích Tiếng Việt ngay trong user message để LLM nhỏ không trả nhầm ngôn ngữ gốc."""
    stripped = (user_content or "").strip()
    if not stripped:
        return stripped
    # Không bọc thêm nếu caller đã truyền chỉ dẫn biên tập / micro-repair / JSON
    if stripped.startswith("[ĐOẠN ") or "Ngôn ngữ gốc:" in stripped[:120] or "Dịch toàn bộ" in stripped[:120]:
        return stripped
    return (
        "Hãy dịch toàn bộ văn bản nguyên tác dưới đây sang Tiếng Việt hoàn chỉnh, chuẩn văn phong tiểu thuyết "
        "(chỉ trả về bản dịch Tiếng Việt, tuyệt đối không viết lại bằng tiếng gốc):\n\n"
        + stripped
    )


def _is_wrong_source_language_echo(text: str) -> bool:
    """Phát hiện LLM trả nhầm lại văn bản tiếng Nhật/Trung thay vì dịch sang Tiếng Việt."""
    if not text or len(text.strip()) < 60:
        return False
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return False
    from app.engine.parser.language_detector import detect_language
    info = detect_language(stripped)
    return info.get("lang") in ("ja", "zh")


def _clean_llm_output(text: str) -> str:
    """Làm sạch tag suy luận <think>...</think> và JSON wrapper nếu model trả về dư."""
    if not text:
        return ""
    cleaned = text.strip()
    if cleaned.startswith("{") or cleaned.startswith("["):
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                extracted = (
                    data.get("content")
                    or data.get("text")
                    or (data.get("message") and data["message"].get("content"))
                )
                if extracted and isinstance(extracted, str):
                    cleaned = extracted.strip()
                else:
                    return ""
        except Exception:
            pass
    if "<think>" in cleaned and "</think>" in cleaned:
        cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()
    elif cleaned.startswith("<think>"):
        cleaned = re.sub(r"^<think>.*?(?:\n\n|\Z)", "", cleaned, flags=re.DOTALL).strip()
    if not cleaned or cleaned.startswith('{"role"') or '"reasoning":' in cleaned[:200]:
        return ""
    return cleaned


class KeyPool:
    """Quản lý danh sách API Key với trạng thái Cooldown và thuật toán Round-Robin"""
    def __init__(self, name: str):
        self.name = name
        self.keys: List[str] = []
        self.cooldowns: Dict[str, float] = {}  # key -> timestamp hết hạn cooldown
        self.current_idx: int = 0
        self._lock = asyncio.Lock()

    def set_keys(self, keys: List[str]):
        # Lọc bỏ key rỗng hoặc trùng lặp
        cleaned = [k.strip() for k in keys if k and k.strip()]
        self.keys = cleaned
        self.current_idx = 0

    async def get_next_available_key(self) -> Optional[str]:
        async with self._lock:
            if not self.keys:
                return None
            
            now = time.time()
            total_keys = len(self.keys)
            
            # Thử tìm 1 key không bị cooldown
            for _ in range(total_keys):
                candidate = self.keys[self.current_idx % total_keys]
                self.current_idx = (self.current_idx + 1) % total_keys
                
                cooldown_until = self.cooldowns.get(candidate, 0)
                if now >= cooldown_until:
                    return candidate
                    
            # Nếu tất cả các key đều đang bị cooldown, lấy key có cooldown sớm nhất
            earliest_key = min(self.keys, key=lambda k: self.cooldowns.get(k, 0))
            wait_time = max(0.5, self.cooldowns.get(earliest_key, 0) - now)
            logger.warning(f"[{self.name}] Tất cả {total_keys} keys đều đang bị Rate Limit. Chờ {wait_time:.1f}s...")
            if wait_time > 10:
                wait_time = 5.0  # Giới hạn thời gian chờ tối đa
            await asyncio.sleep(wait_time)
            return earliest_key

    def mark_cooldown(self, key: str, duration_seconds: float = 60.0):
        self.cooldowns[key] = time.time() + duration_seconds
        logger.warning(f"[{self.name}] Key ...{key[-6:] if len(key) > 6 else key} bị Rate Limit 429. Cooldown {duration_seconds}s.")


class LLMRouter:
    """Router trung tâm điều phối yêu cầu dịch thuật tới các Provider AI"""
    def __init__(self):
        self.gemini_pool = KeyPool("Gemini")
        self.groq_pool = KeyPool("Groq")
        self.deepseek_pool = KeyPool("DeepSeek")
        self._pollinations_next_ready_ts: float = 0.0
        self._provider_cooldowns: Dict[str, float] = {}
        
    async def translate_single_line(self, text: str, source_lang: str = "auto", target_lang: str = "vi") -> str:
        """Dịch 1 câu hoặc tiêu đề siêu tốc bằng Google Translate qua POST với cơ chế đa client (at, gtx)"""
        if not text or not text.strip():
            return text
        url = "https://translate.googleapis.com/translate_a/single"
        headers = {
            "User-Agent": rate_limiter.pick_android_user_agent()
        }
        for client_type in ["at", "gtx"]:
            try:
                params = {"client": client_type, "sl": source_lang, "tl": target_lang, "dt": "t"}
                data = {"q": text.strip()}
                async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
                    resp = await client.post(url, params=params, data=data)
                    if resp.status_code == 200:
                        res_data = resp.json()
                        trans = "".join(item[0] for item in res_data[0] if item and item[0])
                        if trans.strip():
                            return trans.strip()
            except Exception as e:
                logger.debug(f"translate_single_line ({client_type}) error: {e}")
        return text.strip()

    @staticmethod
    def _split_keys(keys_str: Optional[str]) -> List[str]:
        if not keys_str:
            return []
        return [k.strip() for k in keys_str.replace("\n", ",").split(",") if k.strip()]

    async def reload_keys(self):
        """Nạp lại danh sách key từ database hoặc biến môi trường"""
        gemini_keys_str = await get_setting("gemini_api_keys", "")
        self.gemini_pool.set_keys(self._split_keys(gemini_keys_str))

        groq_keys_str = await get_setting("groq_api_keys", "")
        self.groq_pool.set_keys(self._split_keys(groq_keys_str))

        deepseek_keys_str = await get_setting("deepseek_api_key", "")
        self.deepseek_pool.set_keys(self._split_keys(deepseek_keys_str))

    async def _probe_ollama(self) -> Tuple[bool, List[str]]:
        """Kiểm tra nhanh Ollama local server (timeout 0.8s) và danh sách model đã tải."""
        base_url = (await get_setting("ollama_base_url", "http://localhost:11434")) or "http://localhost:11434"
        url = f"{base_url.rstrip('/')}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=0.8) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
                    return True, models
        except Exception:
            pass
        return False, []

    async def _build_local_slm_provider(self) -> LocalGGUFProvider:
        model_path = (await get_setting("local_slm_model_path", LocalSLMConfig.model_path)) or LocalSLMConfig.model_path
        server_url = (await get_setting("local_slm_server_url", LocalSLMConfig.server_url)) or LocalSLMConfig.server_url
        return LocalGGUFProvider(LocalSLMConfig(model_path=model_path, server_url=server_url))

    async def is_llm_available(self) -> bool:
        """Kiểm tra nhanh xem có bất kỳ LLM chất lượng cao nào (Key Pool hoặc Local) đang sẵn sàng không."""
        await self.reload_keys()
        if self.gemini_pool.keys or self.groq_pool.keys or self.deepseek_pool.keys:
            return True
        ollama_ok, _ = await self._probe_ollama()
        if ollama_ok:
            return True
        slm = await self._build_local_slm_provider()
        return slm.is_available()

    async def check_free_providers_status(self) -> Dict[str, Any]:
        """Báo cáo trạng thái sẵn sàng của toàn bộ các engine miễn phí & key pool."""
        await self.reload_keys()
        ollama_ok, ollama_models = await self._probe_ollama()
        slm = await self._build_local_slm_provider()
        slm_ok = slm.is_available()
        free_mode_val = str(await get_setting("free_mode", "true")).lower() in ("1", "true", "yes", "on")
        return {
            "free_mode": free_mode_val,
            "active_provider": await get_setting("active_provider", "free"),
            "active_model": await get_setting("active_model", "gemini-2.5-flash"),
            "gemini": {"ready": len(self.gemini_pool.keys) > 0, "key_count": len(self.gemini_pool.keys), "free_tier": True},
            "groq": {"ready": len(self.groq_pool.keys) > 0, "key_count": len(self.groq_pool.keys), "free_tier": True},
            "ollama": {"ready": ollama_ok, "models": ollama_models, "free_tier": True},
            "local_slm": {"ready": slm_ok, "model_path": slm.config.model_path, "free_tier": True},
            "kilo": {"ready": time.time() >= self._provider_cooldowns.get("kilo", 0.0), "keyless": True, "free_tier": True, "model": DEFAULT_MODELS["kilo"]},
            "ovh": {"ready": time.time() >= self._provider_cooldowns.get("ovh", 0.0), "keyless": True, "free_tier": True, "model": DEFAULT_MODELS["ovh"]},
            "pollinations": {"ready": True, "keyless": True, "free_tier": True},
            "google_free": {"ready": True, "keyless": True, "free_tier": True},
            "deepseek": {"ready": len(self.deepseek_pool.keys) > 0, "key_count": len(self.deepseek_pool.keys), "free_tier": False},
        }

    def _is_provider_on_cooldown(self, name: str) -> bool:
        return time.time() < self._provider_cooldowns.get(name, 0.0)

    def _mark_provider_cooldown(self, name: str, seconds: float) -> None:
        self._provider_cooldowns[name] = time.time() + max(5.0, seconds)

    async def _build_candidate_chain(
        self,
        target_provider: str,
        target_model: str,
        is_free_mode: bool,
        allow_google_fallback: bool,
        allow_pollinations: bool = True,
    ) -> List[Tuple[str, str]]:
        """
        Xây dựng chuỗi điều phối ưu tiên chất lượng:
        - Nếu Free Mode bật (hoặc provider='free'):
          Gemini Free Key -> Groq Free Key -> Ollama Local -> Local GGUF
          -> Kilo AI Free (200 req/h) -> OVHcloud Free -> Pollinations Keyless AI -> Google GTX (nếu cho phép).
        - Nếu chọn provider cụ thể: thử provider đó trước, sau đó fallback theo chuỗi Free.
        """
        candidates: List[Tuple[str, str]] = []
        seen: set[str] = set()

        def add_candidate(prov: str, mdl: str):
            norm = "local_slm" if prov in ("local_slm", "local_gguf") else ("google_free" if prov in ("google_free", "gtx") else prov)
            if norm in seen:
                return
            if norm == "google_free" and not allow_google_fallback:
                return
            if norm == "gemini" and len(self.gemini_pool.keys) == 0:
                return
            if norm == "groq" and len(self.groq_pool.keys) == 0:
                return
            if norm == "deepseek" and (is_free_mode or len(self.deepseek_pool.keys) == 0):
                return
            if norm == "pollinations" and not allow_pollinations:
                return
            if norm in ("kilo", "ovh") and self._is_provider_on_cooldown(norm):
                return
            seen.add(norm)
            candidates.append((norm, mdl or DEFAULT_MODELS.get(norm, "")))

        ollama_ok, ollama_models = await self._probe_ollama()
        slm = await self._build_local_slm_provider()
        slm_ok = slm.is_available()

        if target_provider and target_provider != "free":
            norm_target = "local_slm" if target_provider in ("local_slm", "local_gguf") else ("google_free" if target_provider in ("google_free", "gtx") else target_provider)
            if norm_target == "ollama" and not ollama_ok:
                logger.info("Ollama chưa chạy, tự động chuyển tiếp trong chuỗi miễn phí...")
            elif norm_target == "local_slm" and not slm_ok:
                logger.info("Local GGUF chưa sẵn sàng, tự động chuyển tiếp trong chuỗi miễn phí...")
            else:
                if not (norm_target == "deepseek" and is_free_mode):
                    preferred_model = target_model if target_model and (
                        norm_target != "ollama" or target_model in ollama_models or not ollama_models
                    ) else (ollama_models[0] if norm_target == "ollama" and ollama_models else DEFAULT_MODELS.get(norm_target, ""))
                    add_candidate(norm_target, preferred_model)

        # Chuỗi Quality-First Free Chain (Key Pools -> Local Offline -> Zero-Key AI Pool -> Google GTX)
        add_candidate("gemini", target_model if target_provider == "gemini" else DEFAULT_MODELS["gemini"])
        add_candidate("groq", target_model if target_provider == "groq" else DEFAULT_MODELS["groq"])
        if ollama_ok:
            ollama_mdl = target_model if target_provider == "ollama" and target_model else (ollama_models[0] if ollama_models else DEFAULT_MODELS["ollama"])
            add_candidate("ollama", ollama_mdl)
        if slm_ok:
            add_candidate("local_slm", DEFAULT_MODELS["local_slm"])
        add_candidate("kilo", target_model if target_provider == "kilo" else DEFAULT_MODELS["kilo"])
        add_candidate("ovh", target_model if target_provider == "ovh" else DEFAULT_MODELS["ovh"])
        add_candidate("pollinations", target_model if target_provider == "pollinations" and target_model in ["openai", "mistral", "qwen", "searchgpt"] else "openai")
        if allow_google_fallback:
            add_candidate("google_free", "gtx-engine")

        return candidates

    @staticmethod
    def _format_vietnamese_title(title: str) -> str:
        """Chuẩn hóa viết hoa đầu dòng, khoảng cách sau dấu hai chấm và dấu câu thừa ở tiêu đề chương."""
        cleaned = (title or "").strip().strip(" \"'“”「」『』«»")
        if not cleaned:
            return ""
        # Thêm khoảng trắng sau dấu hai chấm nếu bị dính chữ (vd: Chương 1:Cấu trúc -> Chương 1: Cấu trúc)
        cleaned = re.sub(r'(?<!http)(?<!https):(?=[A-Za-zÀ-Ỹà-ỹ])', ': ', cleaned)
        cleaned = re.sub(r'\s{2,}', ' ', cleaned).strip()
        # Bỏ dấu chấm đơn ở cuối tiêu đề (giữ nguyên '...' hoặc '?' / '!')
        if cleaned.endswith('.') and not cleaned.endswith('...'):
            cleaned = cleaned[:-1].rstrip()
        # Viết hoa ký tự chữ cái đầu tiên trong tiêu đề (kể cả sau dấu gạch/ngoặc)
        cleaned = re.sub(
            r'^([^A-Za-zÀ-Ỹà-ỹ]*)([a-zà-ỹ])',
            lambda m: f"{m.group(1)}{m.group(2).upper()}",
            cleaned,
            count=1,
            flags=re.UNICODE,
        )
        # Viết hoa chữ cái ngay sau 'Chương X:' / 'Hồi X:' / 'Mở đầu:' nếu bị viết thường
        cleaned = re.sub(
            r'^((?:Chương|Phần|Hồi|Tiết|Lời mở đầu|Mở đầu)[^:\n]*:\s*)([a-zà-ỹ])',
            lambda m: f"{m.group(1)}{m.group(2).upper()}",
            cleaned,
            count=1,
            flags=re.IGNORECASE | re.UNICODE,
        )
        return cleaned

    async def translate_title_smart(
        self,
        title: str,
        source_lang: str = "auto",
        genre: str = "lightnovel",
        provider: Optional[str] = None,
        model: Optional[str] = None,
        free_mode: Optional[bool] = None,
    ) -> str:
        """Dịch tiêu đề chương bằng LLM văn học nếu có (gồm cả Kilo/Local nhanh), fallback GTX có chuẩn hóa."""
        if not title or not title.strip():
            return title

        raw_in = re.sub(r':(?=[A-Za-zÀ-ỹ\u3040-\u30ff\u4e00-\u9fff])', ': ', title.strip())
        raw_in = re.sub(r'\b(of|in|on|at|to|by|for|and|the|with|from)([A-Z][a-z]{2,})\b', r'\1 \2', raw_in)

        kilo_ready = not self._is_provider_on_cooldown("kilo")
        ollama_ok, _ = await self._probe_ollama()
        use_llm = (
            await self.is_llm_available()
            or ollama_ok
            or provider in ("ollama", "local_slm", "local_gguf", "kilo")
            or (kilo_ready and provider not in ("pollinations", "google_free", "gtx"))
        )

        if use_llm:
            sys_prompt = (
                f"Bạn là dịch giả tiểu thuyết thể loại {genre}. "
                f"Hãy dịch chính xác sắc thái, ngắn gọn và chuẩn văn học tiêu đề chương sau từ tiếng '{source_lang}' sang Tiếng Việt, viết hoa đầu tiêu đề tự nhiên. "
                "CHỈ trả về duy nhất tiêu đề tiếng Việt, không ngoặc kép, không dấu chấm cuối câu, không giải thích."
            )
            title_provider = provider if provider not in (None, "free", "pollinations", "google_free", "gtx") else None
            # Nếu chỉ dùng zero-key (không key pool, không local), ưu tiên thẳng Kilo nhanh để không tốn slot 45s Pollinations
            if not title_provider and not await self.is_llm_available() and not ollama_ok and kilo_ready:
                title_provider = "kilo"
            ok, res, _ = await self.translate(
                system_prompt=sys_prompt,
                user_content=raw_in,
                provider=title_provider,
                model=model,
                temperature=0.2,
                run_post_editor=False,
                allow_google_fallback=False,
                free_mode=free_mode,
                allow_pollinations=(provider == "pollinations"),
            )
            if ok and res and res.strip():
                cleaned = self._format_vietnamese_title(res.strip().splitlines()[0])
                if cleaned:
                    return cleaned

        raw_title = await self.translate_single_line(raw_in, source_lang=source_lang if source_lang in ("ja", "zh", "en") else "auto")
        return self._format_vietnamese_title(raw_title) or raw_title

    async def translate(
        self,
        system_prompt: str,
        user_content: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        glossary_items: Optional[List[Dict[str, str]]] = None,
        novel_characters: Optional[List[Dict[str, Any]]] = None,
        pronoun_pair: Optional[str] = None,
        run_post_editor: bool = True,
        allow_google_fallback: bool = True,
        free_mode: Optional[bool] = None,
        allow_pollinations: bool = True,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Dịch văn bản với cơ chế Free Mode Quality-First Chain, xoay key và hậu kỳ văn phong."""
        await self.reload_keys()

        target_provider = provider or (await get_setting("active_provider", "free")) or "free"
        target_model = model or (await get_setting("active_model", "gemini-2.5-flash")) or "gemini-2.5-flash"

        if free_mode is None:
            free_mode_str = await get_setting("free_mode", "true")
            is_free_mode = str(free_mode_str).strip().lower() in ("1", "true", "yes", "on")
        else:
            is_free_mode = free_mode

        # Nếu caller ép rõ provider="deepseek" mà không ép free_mode=True, cho phép chạy DeepSeek nếu có key
        if provider == "deepseek" and free_mode is None:
            is_free_mode = False

        candidates = await self._build_candidate_chain(
            target_provider=target_provider,
            target_model=target_model,
            is_free_mode=is_free_mode,
            allow_google_fallback=allow_google_fallback,
            allow_pollinations=allow_pollinations,
        )

        success = False
        text = ""
        meta: Dict[str, Any] = {}
        last_err = "Không có nhà cung cấp dịch thuật nào khả dụng."

        pollinations_wait = 50.0 if target_provider == "pollinations" else (2.0 if not allow_google_fallback else 10.0)
        for idx, (cand_prov, cand_model) in enumerate(candidates):
            if idx > 0:
                logger.info(f"[LLMRouter] Chuyển sang engine dự phòng ({cand_prov} / {cand_model})...")
            success, text, meta = await self._call_provider(
                provider=cand_prov,
                model=cand_model,
                system_prompt=system_prompt,
                user_content=user_content,
                temperature=temperature,
                pollinations_wait=pollinations_wait,
            )
            if success and text and text.strip():
                meta["free_mode"] = is_free_mode
                break
            last_err = text or last_err

        if not success:
            return False, last_err, meta

        # Áp dụng Bộ Hậu Kỳ Văn Phong Toàn Hệ Thống (nếu được yêu cầu)
        if success and text and run_post_editor:
            text = post_edit_translation(
                text,
                glossary_items=glossary_items,
                novel_characters=novel_characters,
                pronoun_pair=pronoun_pair
            )

        return success, text, meta

    async def _call_provider(
        self,
        provider: str,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float,
        pollinations_wait: float = 10.0,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        if provider == "gemini":
            return await self._call_gemini(model, system_prompt, user_content, temperature)
        elif provider == "groq":
            return await self._call_groq(model, system_prompt, user_content, temperature)
        elif provider == "deepseek":
            return await self._call_deepseek(model, system_prompt, user_content, temperature)
        elif provider == "ollama":
            return await self._call_ollama(model, system_prompt, user_content, temperature)
        elif provider == "kilo":
            return await self._call_kilo(model, system_prompt, user_content, temperature)
        elif provider == "ovh":
            return await self._call_ovh(model, system_prompt, user_content, temperature)
        elif provider == "pollinations":
            return await self._call_pollinations(
                model, system_prompt, user_content, temperature, max_cooldown_wait=pollinations_wait
            )
        elif provider in ["local_slm", "local_gguf"]:
            return await self._call_local_slm(model, system_prompt, user_content)
        elif provider in ["google_free", "gtx"]:
            return await self._call_google_free(user_content)
        else:
            return False, f"Provider '{provider}' không được hỗ trợ", {}

    async def _call_gemini(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float,
        max_retries: int = 5
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Google Gemini API với cơ chế xoay key trong Pool"""
        start_time = time.time()
        
        for attempt in range(max_retries):
            key = await self.gemini_pool.get_next_available_key()
            if not key:
                return False, "Chưa cấu hình Gemini API Key. Vui lòng vào mục Cài Đặt để thêm key.", {}
                
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            payload = {
                "system_instruction": {
                    "parts": [{"text": system_prompt}]
                },
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": _format_llm_user_prompt(user_content)}]
                    }
                ],
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": 8192
                }
            }
            
            try:
                async with httpx.AsyncClient(timeout=90.0) as client:
                    resp = await client.post(url, json=payload)
                    
                    if resp.status_code == 200:
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if candidates and "content" in candidates[0]:
                            parts = candidates[0]["content"].get("parts", [])
                            translated_text = "".join(p.get("text", "") for p in parts)
                            elapsed = time.time() - start_time
                            return True, translated_text.strip(), {
                                "provider": "gemini",
                                "model": model,
                                "elapsed_seconds": round(elapsed, 2)
                            }
                    elif resp.status_code in [429, 503]:
                        # Hết lượt hoặc server quá tải -> cooldown key này và thử key khác
                        self.gemini_pool.mark_cooldown(key, duration_seconds=60.0)
                        logger.warning(f"Gemini API rate limit (429) ở lượt {attempt + 1}. Thử key tiếp theo...")
                        continue
                    else:
                        logger.error(f"Gemini API Error {resp.status_code}: {resp.text}")
                        # Nếu là lỗi do cấu hình hoặc format thì không retry liên tục
                        if resp.status_code in [400, 401, 403]:
                            self.gemini_pool.mark_cooldown(key, duration_seconds=300.0)
            except Exception as e:
                logger.error(f"Lỗi kết nối Gemini API (attempt {attempt + 1}): {e}")
                await asyncio.sleep(1.0)
                
        return False, "Tất cả các Gemini API Keys đều bị giới hạn hoặc lỗi mạng.", {}

    async def _call_groq(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Groq Cloud API"""
        start_time = time.time()
        key = await self.groq_pool.get_next_available_key()
        if not key:
            return False, "Chưa cấu hình Groq API Key.", {}
            
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model or "llama-3.3-70b-versatile",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": _format_llm_user_prompt(user_content)}
            ],
            "temperature": temperature,
            "max_tokens": 8000
        }
        
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    translated_text = data["choices"][0]["message"]["content"]
                    return True, translated_text.strip(), {
                        "provider": "groq",
                        "model": payload["model"],
                        "elapsed_seconds": round(time.time() - start_time, 2)
                    }
                elif resp.status_code == 429:
                    self.groq_pool.mark_cooldown(key, duration_seconds=60.0)
                    return False, "Groq API đạt giới hạn Rate Limit (429).", {}
                else:
                    return False, f"Groq Error {resp.status_code}: {resp.text}", {}
        except Exception as e:
            return False, f"Lỗi kết nối Groq: {e}", {}

    async def _call_deepseek(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi DeepSeek API"""
        start_time = time.time()
        key = await self.deepseek_pool.get_next_available_key()
        if not key:
            return False, "Chưa cấu hình DeepSeek API Key.", {}
            
        url = "https://api.deepseek.com/chat/completions"
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model or "deepseek-chat",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            "temperature": temperature
        }
        
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    translated = data["choices"][0]["message"]["content"]
                    return True, translated.strip(), {
                        "provider": "deepseek",
                        "model": payload["model"],
                        "elapsed_seconds": round(time.time() - start_time, 2)
                    }
                else:
                    return False, f"DeepSeek Error {resp.status_code}: {resp.text}", {}
        except Exception as e:
            return False, f"Lỗi DeepSeek: {e}", {}

    async def _call_ollama(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Ollama cục bộ"""
        start_time = time.time()
        base_url = await get_setting("ollama_base_url", "http://localhost:11434")
        url = f"{base_url.rstrip('/')}/api/chat"
        
        payload = {
            "model": model or "qwen2.5:14b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": _format_llm_user_prompt(user_content)}
            ],
            "stream": False,
            "options": {"temperature": temperature}
        }
        
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    translated = data["message"]["content"]
                    return True, translated.strip(), {
                        "provider": "ollama",
                        "model": payload["model"],
                        "elapsed_seconds": round(time.time() - start_time, 2)
                    }
                else:
                    return False, f"Ollama Error: {resp.status_code}", {}
        except Exception as e:
            return False, f"Không thể kết nối đến Ollama tại {base_url}: {e}", {}

    async def _call_openai_compatible_free(
        self,
        provider_name: str,
        url: str,
        models_to_try: List[str],
        system_prompt: str,
        user_content: str,
        temperature: float,
        max_tokens: int = 8192,
        extra_payload: Optional[Dict[str, Any]] = None,
        timeout: float = 35.0,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi OpenAI-compatible Public Free Endpoint không cần API key kèm cooldown tự động."""
        if self._is_provider_on_cooldown(provider_name):
            return False, f"{provider_name} đang trong thời gian chờ cooldown.", {}

        start_time = time.time()
        formatted_user = _format_llm_user_prompt(user_content)
        last_err = f"{provider_name} không phản hồi."

        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                for mdl in models_to_try:
                    payload: Dict[str, Any] = {
                        "model": mdl,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": formatted_user},
                        ],
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                    }
                    if extra_payload:
                        payload.update(extra_payload)

                    try:
                        resp = await client.post(url, json=payload)
                    except Exception as req_err:
                        last_err = f"{provider_name} ({mdl}) lỗi mạng: {req_err}"
                        logger.debug(last_err)
                        continue

                    if resp.status_code == 200:
                        data = resp.json()
                        msg = (data.get("choices") or [{}])[0].get("message", {})
                        raw_out = (msg.get("content") or "").strip()
                        cleaned = _clean_llm_output(raw_out)
                        if cleaned and not _is_wrong_source_language_echo(cleaned):
                            return True, cleaned, {
                                "provider": provider_name,
                                "model": data.get("model") or mdl,
                                "elapsed_seconds": round(time.time() - start_time, 2),
                            }
                        last_err = f"{provider_name} ({mdl}) trả về nội dung rỗng hoặc sai ngôn ngữ."
                        logger.warning(last_err)
                    elif resp.status_code in (401, 402, 429):
                        ra = resp.headers.get("retry-after") or resp.headers.get("x-ratelimit-reset")
                        try:
                            cooldown_s = min(float(ra), 3600.0) if ra else 45.0
                        except ValueError:
                            cooldown_s = 45.0
                        # Nếu là lỗi 429 theo model (Kilo upstream), thử model kế tiếp trước khi cooldown toàn cổng
                        if provider_name == "kilo" and mdl != models_to_try[-1]:
                            last_err = f"{provider_name} ({mdl}) bị rate-limit ({resp.status_code}), thử model khác..."
                            logger.debug(last_err)
                            continue
                        self._mark_provider_cooldown(provider_name, cooldown_s)
                        last_err = f"{provider_name} giới hạn tần suất ({resp.status_code}), cooldown {cooldown_s:.0f}s."
                        logger.warning(last_err)
                        break
                    else:
                        last_err = f"{provider_name} ({mdl}) HTTP {resp.status_code}: {resp.text[:160]}"
                        logger.debug(last_err)
        except Exception as e:
            last_err = f"Lỗi kết nối {provider_name}: {e}"
            logger.warning(last_err)

        return False, last_err, {}

    async def _call_kilo(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Kilo AI Gateway (200 req/giờ/IP - KHÔNG CẦN API KEY)."""
        preferred = model if model and (":free" in model or model == "kilo-auto/free") else "baidu/ernie-5.5-flash-preview:free"
        models = [preferred]
        for fallback_m in ("baidu/ernie-5.5-flash-preview:free", "kilo-auto/free"):
            if fallback_m not in models:
                models.append(fallback_m)
        return await self._call_openai_compatible_free(
            provider_name="kilo",
            url="https://ai-gateway.kilo.ai/api/v1/chat/completions",
            models_to_try=models,
            system_prompt=system_prompt,
            user_content=user_content,
            temperature=temperature,
            max_tokens=16384,
            extra_payload={"reasoning": {"effort": "low"}},
            timeout=22.0,
        )

    async def _call_ovh(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi OVHcloud AI Endpoints Anonymous Tier (KHÔNG CẦN API KEY)."""
        preferred = model if model and model in (
            "DeepSeek-V4.1-Flash-1017", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-120b", "Mistral-Small-3.2-24B-Instruct-2506"
        ) else "DeepSeek-V4.1-Flash-1017"
        models = [preferred]
        for fallback_m in ("DeepSeek-V4.1-Flash-1017", "Meta-Llama-3_3-70B-Instruct", "gpt-oss-120b"):
            if fallback_m not in models:
                models.append(fallback_m)
        return await self._call_openai_compatible_free(
            provider_name="ovh",
            url="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions",
            models_to_try=models,
            system_prompt=system_prompt,
            user_content=user_content,
            temperature=temperature,
            max_tokens=8192,
            timeout=30.0,
        )

    @staticmethod
    def _parse_pollinations_wait_seconds(body: str, default: float = 45.0) -> float:
        m = re.search(r"Please wait\s+(\d+)\s+seconds", body or "", flags=re.IGNORECASE)
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                pass
        return default

    async def _wait_pollinations_slot(self, max_wait: float = 10.0) -> bool:
        """Chờ slot Pollinations (1 request / 45s / IP) nếu thời gian chờ nằm trong ngưỡng cho phép."""
        remaining = self._pollinations_next_ready_ts - time.time()
        if remaining <= 0:
            return True
        if remaining > max_wait:
            return False
        logger.info(f"[Pollinations] Đang chờ {remaining:.1f}s để qua giới hạn tần suất IP...")
        await asyncio.sleep(remaining + 0.5)
        return True

    @staticmethod
    def _fit_pollinations_system_prompt(system_prompt: str, user_prompt: str, max_total: int = 14000) -> str:
        """Đảm bảo tổng độ dài (system + user) không vượt ngưỡng 16,000 ký tự (HTTP 413) của Pollinations."""
        budget = max(800, max_total - len(user_prompt))
        if len(system_prompt) <= budget:
            return system_prompt
        return system_prompt[:budget].rsplit("\n", 1)[0] + "\nCHỈ TRẢ VỀ BẢN DỊCH TIẾNG VIỆT."

    async def _call_pollinations(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float,
        max_cooldown_wait: float = 10.0,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Pollinations.ai - Dịch bằng AI LLM Miễn Phí 100%, KHÔNG CẦN BẤT KỲ API KEY NÀO"""
        start_time = time.time()
        target_model = model if model and model in ["openai", "mistral", "qwen", "searchgpt"] else "openai"

        # Với văn bản dài (>2200 ký tự), kích hoạt Pollinations Chunked (<=1800 ký tự/khối) để tránh bị cắt cụt câu trả lời
        if len(user_content) > 2200:
            logger.info(f"Nội dung dài ({len(user_content)} ký tự). Kích hoạt Pollinations AI Chunked bảo toàn ngữ cảnh...")
            return await self._call_pollinations_chunked(
                system_prompt=system_prompt,
                user_content=user_content,
                model=target_model,
                temperature=temperature,
            )

        if not await self._wait_pollinations_slot(max_wait=max_cooldown_wait):
            rem = round(self._pollinations_next_ready_ts - time.time(), 1)
            return False, f"Pollinations đang cooldown {rem}s (1 reply / 45s / IP).", {}

        formatted_user = _format_llm_user_prompt(user_content)
        fitted_sys = self._fit_pollinations_system_prompt(system_prompt, formatted_user)
        url = "https://text.pollinations.ai/"
        payload = {
            "messages": [
                {"role": "system", "content": fitted_sys},
                {"role": "user", "content": formatted_user}
            ],
            "model": target_model,
            "temperature": temperature,
            "private": True
        }

        try:
            async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    self._pollinations_next_ready_ts = time.time() + 45.0
                    text = _clean_llm_output(resp.text)
                    if not text or _is_wrong_source_language_echo(text):
                        logger.warning("Pollinations trả về nội dung rỗng hoặc lặp lại ngôn ngữ gốc chưa dịch sang Tiếng Việt.")
                        return False, "Pollinations trả về nội dung chưa được dịch sang Tiếng Việt.", {}

                    elapsed = time.time() - start_time
                    return True, text, {
                        "provider": "pollinations",
                        "model": target_model,
                        "elapsed_seconds": round(elapsed, 2)
                    }
                elif resp.status_code in [402, 429]:
                    wait_s = self._parse_pollinations_wait_seconds(resp.text, default=45.0)
                    self._pollinations_next_ready_ts = time.time() + wait_s + 1.0
                    logger.warning(f"Pollinations bị giới hạn tần suất ({resp.status_code}, chờ ~{wait_s:.0f}s).")
                    if wait_s <= max_cooldown_wait:
                        await asyncio.sleep(wait_s + 1.0)
                        retry_resp = await client.post(url, json=payload)
                        if retry_resp.status_code == 200:
                            self._pollinations_next_ready_ts = time.time() + 45.0
                            text = _clean_llm_output(retry_resp.text)
                            if text:
                                return True, text, {
                                    "provider": "pollinations",
                                    "model": target_model,
                                    "elapsed_seconds": round(time.time() - start_time, 2)
                                }
                    return False, f"Pollinations rate limit ({resp.status_code}).", {}
                else:
                    logger.warning(f"Pollinations Error {resp.status_code}: {resp.text[:200]}")
                    return False, f"Pollinations Error {resp.status_code}", {}
        except Exception as e:
            logger.error(f"Lỗi kết nối Pollinations.ai: {e}")
            return False, f"Lỗi kết nối Pollinations.ai: {e}", {}

    async def _call_pollinations_chunked(
        self,
        system_prompt: str,
        user_content: str,
        model: str = "openai",
        temperature: float = 0.3
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Dịch văn bản dài bằng Pollinations Free theo từng khối ~3500 ký tự kèm ngữ cảnh nối tiếp."""
        start_time = time.time()
        raw_paras = user_content.split("\n")
        paragraphs = [p.strip() for p in raw_paras if p.strip()]
        if not paragraphs:
            return True, "", {"provider": "pollinations", "model": model, "elapsed_seconds": 0}

        chunks: List[str] = []
        current_chunk: List[str] = []
        current_len = 0
        for p in paragraphs:
            if current_len + len(p) > 1800 and current_chunk:
                chunks.append("\n\n".join(current_chunk))
                current_chunk = [p]
                current_len = len(p)
            else:
                current_chunk.append(p)
                current_len += len(p) + 2
        if current_chunk:
            chunks.append("\n\n".join(current_chunk))

        translated_paragraphs: List[str] = []
        url = "https://text.pollinations.ai/"
        base_sys = system_prompt or "Bạn là dịch giả văn học đại tài. Dịch đầy đủ đoạn văn sau sang tiếng Việt tự nhiên, không lược bỏ."

        try:
            async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
                prev_tail = ""
                for idx, chunk in enumerate(chunks):
                    await self._wait_pollinations_slot(max_wait=50.0)
                    sys_for_chunk = base_sys
                    if prev_tail:
                        sys_for_chunk += f"\n\n### ĐOẠN VỪA DỊCH TRƯỚC ĐÓ (GIỮ LIỀN MẠCH XƯNG HÔ & TÔNG GIỌNG):\n{prev_tail}"

                    chunk_text = ""
                    for attempt in range(2):
                        formatted_chunk = _format_llm_user_prompt(chunk)
                        fitted_sys = self._fit_pollinations_system_prompt(sys_for_chunk, formatted_chunk)
                        payload = {
                            "messages": [
                                {"role": "system", "content": fitted_sys},
                                {"role": "user", "content": formatted_chunk}
                            ],
                            "model": model,
                            "temperature": temperature,
                            "private": True
                        }
                        resp = await client.post(url, json=payload)
                        if resp.status_code == 200:
                            self._pollinations_next_ready_ts = time.time() + 45.0
                            cleaned = _clean_llm_output(resp.text)
                            if cleaned and not _is_wrong_source_language_echo(cleaned):
                                chunk_text = cleaned
                                break
                            logger.warning(f"[Pollinations Chunk {idx + 1}/{len(chunks)}] Đầu ra chưa phải Tiếng Việt hoặc rỗng.")
                        elif resp.status_code in [402, 429]:
                            wait_s = self._parse_pollinations_wait_seconds(resp.text, default=45.0)
                            self._pollinations_next_ready_ts = time.time() + wait_s + 1.0
                            logger.warning(f"[Pollinations Chunk {idx + 1}/{len(chunks)}] Rate limit {resp.status_code} (chờ ~{wait_s:.0f}s): {resp.text[:160]}")
                            if attempt == 0 and wait_s <= 50.0:
                                await asyncio.sleep(wait_s + 1.0)
                                continue
                        else:
                            logger.warning(f"[Pollinations Chunk {idx + 1}/{len(chunks)}] HTTP {resp.status_code}: {resp.text[:200]}")
                        await rate_limiter.wait_before_chunk(is_batch=True)

                    if not chunk_text:
                        logger.warning(f"Pollinations Chunked thất bại ở khối {idx + 1}/{len(chunks)}.")
                        return False, f"Pollinations Chunked gián đoạn ở khối {idx + 1}/{len(chunks)}.", {}

                    paras_out = [t.strip() for t in chunk_text.split("\n\n") if t.strip()]
                    translated_paragraphs.extend(paras_out)
                    prev_tail = "\n\n".join(paras_out[-2:])[-500:]

            final_text = "\n\n".join(translated_paragraphs)
            if not final_text.strip():
                return False, "Pollinations Free không trả về nội dung.", {}

            elapsed = round(time.time() - start_time, 2)
            return True, final_text, {
                "provider": "pollinations",
                "model": model,
                "elapsed_seconds": elapsed,
                "chunks": len(chunks),
            }
        except Exception as e:
            return False, f"Lỗi Pollinations Chunked: {e}", {}

    async def _call_local_slm(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Local SLM (GGUF/OpenAI-compatible server) với graceful fallback"""
        start_time = time.time()
        provider = await self._build_local_slm_provider()
        if not provider.is_available():
            logger.warning("Local SLM không khả dụng (chưa nạp file model hoặc server tắt). Tự động chuyển tiếp...")
            return False, "Local SLM không khả dụng.", {}
        try:
            res = await provider.generate_literary_text(system_prompt, user_content, max_tokens=4096)
            res = _clean_llm_output(res)
            if not res:
                return False, "Local SLM trả về rỗng.", {}
            elapsed = time.time() - start_time
            return True, res, {
                "provider": "local_slm",
                "model": model or "local-gguf",
                "elapsed_seconds": round(elapsed, 2)
            }
        except Exception as e:
            logger.error(f"Lỗi Local SLM: {e}")
            return False, str(e), {}

    async def _call_google_free(
        self,
        user_content: str
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Dịch bằng Google Translate Web (hỗ trợ client 'at' và 'gtx') - 100% Miễn Phí, Siêu Tốc, KHÔNG CẦN API KEY"""
        start_time = time.time()
        url = "https://translate.googleapis.com/translate_a/single"
        headers = {
            "User-Agent": rate_limiter.pick_android_user_agent()
        }

        # Tách từng đoạn sạch sẽ, giữ cấu trúc đối thoại
        raw_paras = user_content.split("\n")
        paragraphs = [p.strip() for p in raw_paras if p.strip()]
        if not paragraphs:
            return True, "", {"provider": "google_free", "model": "gtx-engine", "elapsed_seconds": 0}

        # Đóng gói thành các khối ~3000 ký tự (giảm số lượng request, tránh bị Google rate-limit)
        chunks = []
        current_chunk = []
        current_len = 0
        for p in paragraphs:
            if current_len + len(p) > 3000 and current_chunk:
                chunks.append("\n\n".join(current_chunk))
                current_chunk = [p]
                current_len = len(p)
            else:
                current_chunk.append(p)
                current_len += len(p) + 2
        if current_chunk:
            chunks.append("\n\n".join(current_chunk))

        translated_paragraphs = []

        try:
            async with httpx.AsyncClient(timeout=25.0, headers=headers) as client:
                for chunk_str in chunks:
                    chunk_trans = ""
                    # Thử qua client Android 'at' trước, nếu lỗi thì fallback sang 'gtx'
                    for c_type in ["at", "gtx"]:
                        try:
                            params = {"client": c_type, "sl": "auto", "tl": "vi", "dt": "t"}
                            data = {"q": chunk_str}
                            resp = await client.post(url, params=params, data=data)
                            if resp.status_code == 200:
                                res_data = resp.json()
                                chunk_trans = "".join(item[0] for item in res_data[0] if item and item[0])
                                if chunk_trans.strip():
                                    break
                        except Exception as ce:
                            logger.debug(f"Thử dịch qua client {c_type} thất bại: {ce}")

                    if chunk_trans.strip():
                        translated_paragraphs.extend([t.strip() for t in chunk_trans.split("\n\n") if t.strip()])
                    else:
                        logger.warning(f"Google Free không dịch được chunk {len(chunk_str)} ký tự")
                    
                    # Điều tiết thích ứng chống burst rate-limit & IP cooldown
                    await rate_limiter.wait_before_chunk()

            # Hậu xử lý văn phong Light Novel và định dạng thoại
            final_paragraphs = []
            for tp in translated_paragraphs:
                tp = tp.replace("“ ", "“").replace(" ”", "”").replace(" ‘", "‘").replace(" ’", "’")
                tp = tp.replace("66 ", "“").replace("99 ", "”")
                tp = tp.replace("--", "—")
                final_paragraphs.append(tp)

            final_text = "\n\n".join(final_paragraphs)
            if not final_text.strip():
                return False, "Google Free bị hạn chế tạm thời (0 đoạn dịch).", {}

            elapsed = time.time() - start_time
            return True, final_text, {
                "provider": "google_free",
                "model": "gtx-engine",
                "elapsed_seconds": round(elapsed, 2)
            }
        except Exception as e:
            err_msg = str(e)
            if "-3" in err_msg or "name resolution" in err_msg.lower():
                err_msg = "Không có kết nối Internet hoặc lỗi phân giải tên miền DNS (Temporary failure in name resolution). Vui lòng kiểm tra lại mạng."
            elif "timed out" in err_msg.lower():
                err_msg = "Hết thời gian chờ kết nối tới Google Translate (Timeout). Vui lòng thử lại sau giây lát."
            logger.error(f"Lỗi Google Translate: {err_msg}")
            return False, f"Lỗi dịch thuật: {err_msg}", {}


# Singleton instance
router = LLMRouter()
