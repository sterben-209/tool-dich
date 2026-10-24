import asyncio
import json
import time
from typing import List, Dict, Optional, Tuple, AsyncGenerator
import httpx
from app.core.logger import logger
from app.core.database import get_setting
from app.engine.cleaner.post_editor import post_edit_translation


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
        
    async def translate_single_line(self, text: str, source_lang: str = "auto", target_lang: str = "vi") -> str:
        """Dịch 1 câu hoặc tiêu đề siêu tốc bằng Google GTX qua POST, đảm bảo không giới hạn độ dài URL"""
        if not text or not text.strip():
            return text
        try:
            url = "https://translate.googleapis.com/translate_a/single"
            params = {"client": "gtx", "sl": source_lang, "tl": target_lang, "dt": "t"}
            data = {"q": text.strip()}
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(url, params=params, data=data, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
                if resp.status_code == 200:
                    res_data = resp.json()
                    trans = "".join(item[0] for item in res_data[0] if item and item[0])
                    return trans.strip()
        except Exception as e:
            logger.warning(f"Lỗi translate_single_line: {e}")
        return text.strip()

    async def reload_keys(self):
        """Nạp lại danh sách key từ database hoặc biến môi trường"""
        gemini_keys_str = await get_setting("gemini_api_keys", "")
        if gemini_keys_str:
            self.gemini_pool.set_keys(gemini_keys_str.split(","))
            
        groq_keys_str = await get_setting("groq_api_keys", "")
        if groq_keys_str:
            self.groq_pool.set_keys(groq_keys_str.split(","))
            
        deepseek_keys_str = await get_setting("deepseek_api_key", "")
        if deepseek_keys_str:
            self.deepseek_pool.set_keys(deepseek_keys_str.split(","))

    async def translate(
        self,
        system_prompt: str,
        user_content: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.3,
        glossary_items: Optional[List[Dict[str, str]]] = None,
        novel_characters: Optional[List[Dict[str, Any]]] = None,
        pronoun_pair: Optional[str] = None
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Dịch văn bản với cơ chế tự động xoay key, fallback và hậu kỳ văn phong toàn hệ thống"""
        await self.reload_keys()
        
        target_provider = provider or (await get_setting("active_provider", "gemini"))
        target_model = model or (await get_setting("active_model", "gemini-2.5-flash"))
        
        # Thử gọi Provider chính
        success, text, meta = await self._call_provider(
            provider=target_provider,
            model=target_model,
            system_prompt=system_prompt,
            user_content=user_content,
            temperature=temperature
        )
        
        # Nếu thất bại do hết lượt trên toàn bộ key, tự động chuyển sang Provider dự phòng
        if not success and target_provider != "groq" and len(self.groq_pool.keys) > 0:
            logger.info("Chuyển sang Provider dự phòng Groq...")
            success, text, meta = await self._call_provider(
                provider="groq",
                model="llama-3.3-70b-versatile",
                system_prompt=system_prompt,
                user_content=user_content,
                temperature=temperature
            )

        # Nếu vẫn không có key hoặc thất bại -> Tự động Fallback sang Free Engine (Google GTX - 100% Ổn định, Siêu tốc, Không Cần API Key)
        if not success and target_provider not in ["google_free", "gtx"]:
            logger.info("Chuyển sang Google Translate Web GTX (Miễn Phí 100% - Không Cần API Key)...")
            success, text, meta = await self._call_provider(
                provider="google_free",
                model="gtx-engine",
                system_prompt=system_prompt,
                user_content=user_content,
                temperature=temperature
            )
            
        # Áp dụng Bộ Hậu Kỳ Văn Phong Toàn Hệ Thống (Chuẩn hóa từ mượn compa, đa nghĩa position/status, xưng hô giới tính và chú thích)
        if success and text:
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
        temperature: float
    ) -> Tuple[bool, str, Dict[str, Any]]:
        if provider == "gemini":
            return await self._call_gemini(model, system_prompt, user_content, temperature)
        elif provider == "groq":
            return await self._call_groq(model, system_prompt, user_content, temperature)
        elif provider == "deepseek":
            return await self._call_deepseek(model, system_prompt, user_content, temperature)
        elif provider == "ollama":
            return await self._call_ollama(model, system_prompt, user_content, temperature)
        elif provider == "pollinations":
            return await self._call_pollinations(model, system_prompt, user_content, temperature)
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
                        "parts": [{"text": user_content}]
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
                {"role": "user", "content": user_content}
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
                {"role": "user", "content": user_content}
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

    async def _call_pollinations(
        self,
        model: str,
        system_prompt: str,
        user_content: str,
        temperature: float
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Gọi Pollinations.ai - Dịch bằng AI LLM Miễn Phí 100%, KHÔNG CẦN BẤT KỲ API KEY NÀO"""
        start_time = time.time()

        # Với văn bản quá dài (>3500 ký tự), Pollinations Free sẽ bị tràn trần output token.
        # Tự động định tuyến sang Google GTX để dịch đầy đủ 100% nội dung không bị cụt câu.
        if len(user_content) > 3500:
            logger.info(f"Nội dung dài ({len(user_content)} ký tự) vượt trần Pollinations Free. Tự động dùng Google GTX để bảo toàn đầy đủ...")
            return await self._call_google_free(user_content)

        url = "https://text.pollinations.ai/"
        target_model = model if model and model in ["openai", "mistral", "qwen", "searchgpt"] else "openai"
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            "model": target_model,
            "private": True
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    text = resp.text.strip()
                    
                    # Kiểm tra xem có bị trả về JSON hoặc thinking dump hay không
                    if text.startswith("{") or text.startswith("["):
                        try:
                            data = json.loads(text)
                            if isinstance(data, dict):
                                extracted = data.get("content") or data.get("text") or (data.get("message") and data["message"].get("content"))
                                if extracted and isinstance(extracted, str):
                                    text = extracted.strip()
                                else:
                                    logger.warning(f"Pollinations trả về JSON reasoning không có content -> Fallback sang Google GTX...")
                                    return await self._call_google_free(user_content)
                        except Exception:
                            pass
                    
                    # Lọc sạch các tag <think>...</think> nếu là reasoning model
                    if "<think>" in text and "</think>" in text:
                        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
                    elif text.startswith("<think>"):
                        text = re.sub(r'^<think>.*?(?:\n\n|\Z)', '', text, flags=re.DOTALL).strip()
                        
                    # Nếu text rỗng hoặc vẫn dính cấu trúc JSON rác
                    if not text or text.startswith('{"role"') or '"reasoning":' in text[:200]:
                        logger.warning("Pollinations text không hợp lệ -> Fallback sang Google GTX...")
                        return await self._call_google_free(user_content)

                    elapsed = time.time() - start_time
                    return True, text, {
                        "provider": "pollinations",
                        "model": target_model,
                        "elapsed_seconds": round(elapsed, 2)
                    }
                elif resp.status_code in [402, 429]:
                    logger.warning(f"Pollinations bị giới hạn tần suất ({resp.status_code}) -> Chuyển sang Google GTX...")
                    return await self._call_google_free(user_content)
                else:
                    logger.warning(f"Pollinations Error {resp.status_code}: {resp.text} -> Chuyển sang Google GTX...")
                    return await self._call_google_free(user_content)
        except Exception as e:
            logger.error(f"Lỗi kết nối Pollinations.ai: {e} -> Chuyển sang Google GTX...")
            return await self._call_google_free(user_content)

    async def _call_google_free(
        self,
        user_content: str
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Dịch bằng Google Translate Web (GTX) - 100% Miễn Phí, Siêu Tốc, KHÔNG CẦN API KEY, Xử Lý Chia Đoạn Thông Minh"""
        start_time = time.time()
        url = "https://translate.googleapis.com/translate_a/single"

        # Tách từng đoạn sạch sẽ, giữ cấu trúc đối thoại
        raw_paras = user_content.split("\n")
        paragraphs = [p.strip() for p in raw_paras if p.strip()]
        translated_paragraphs = []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                current_chunk = []
                current_len = 0

                for p in paragraphs:
                    if current_len + len(p) > 1400 and current_chunk:
                        chunk_text = "\n\n".join(current_chunk)
                        params = {"client": "gtx", "sl": "auto", "tl": "vi", "dt": "t"}
                        data = {"q": chunk_text}
                        resp = await client.post(url, params=params, data=data, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
                        if resp.status_code == 200:
                            res_data = resp.json()
                            trans = "".join(item[0] for item in res_data[0] if item and item[0])
                            # Tách lại theo các đoạn
                            translated_paragraphs.extend([t.strip() for t in trans.split("\n\n") if t.strip()])
                        current_chunk = [p]
                        current_len = len(p)
                    else:
                        current_chunk.append(p)
                        current_len += len(p) + 2

                if current_chunk:
                    chunk_text = "\n\n".join(current_chunk)
                    params = {"client": "gtx", "sl": "auto", "tl": "vi", "dt": "t"}
                    data = {"q": chunk_text}
                    resp = await client.post(url, params=params, data=data, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
                    if resp.status_code == 200:
                        res_data = resp.json()
                        trans = "".join(item[0] for item in res_data[0] if item and item[0])
                        translated_paragraphs.extend([t.strip() for t in trans.split("\n\n") if t.strip()])

            # Hậu xử lý văn phong Light Novel và định dạng thoại
            final_paragraphs = []
            for tp in translated_paragraphs:
                # Sửa ngoặc kép chuẩn
                tp = tp.replace("“ ", "“").replace(" ”", "”").replace(" ‘", "‘").replace(" ’", "’")
                tp = tp.replace("66 ", "“").replace("99 ", "”")
                tp = tp.replace("--", "—")
                final_paragraphs.append(tp)

            final_text = "\n\n".join(final_paragraphs)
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
            logger.error(f"Lỗi Google Translate GTX: {err_msg}")
            return False, f"Lỗi Google Translate Free: {err_msg}", {}


# Singleton instance
router = LLMRouter()
