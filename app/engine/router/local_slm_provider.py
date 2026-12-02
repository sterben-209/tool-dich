# File: app/engine/router/local_slm_provider.py
from __future__ import annotations

import asyncio
import json
import os
import random
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional


@dataclass(slots=True)
class LocalSLMConfig:
    model_path: str = "storage/models/qwen2.5-7b-instruct-q4_k_m.gguf"
    server_url: str = "http://127.0.0.1:8089/v1/chat/completions"
    n_ctx: int = 8192
    n_gpu_layers: int = -1  # -1 = offload toàn bộ layer lên GPU; 0 = chạy qua RAM với CPU AVX2
    n_threads: int = max(2, (os.cpu_count() or 4) - 1)
    temperature: float = 0.35
    top_p: float = 0.9


class AdaptiveEndpointRateLimiter:
    """
    Bộ điều tiết chống Cooldown IP cho Google Android Client ('at') và Pollinations
    khi dịch hàng loạt (Batch Translation 50-100 chương liên tục).
    """

    ANDROID_USER_AGENTS = (
        "GoogleTranslate/6.28.0.05.421483610 (Linux; U; Android 12; Pixel 6)",
        "GoogleTranslate/6.46.0.04.477692541 (Linux; U; Android 13; Pixel 7 Pro)",
        "GoogleTranslate/7.12.0.06.561284320 (Linux; U; Android 14; Pixel 8)",
    )

    def __init__(self) -> None:
        self._recent_chunk_timestamps: list[float] = []

    def pick_android_user_agent(self) -> str:
        return random.choice(self.ANDROID_USER_AGENTS)

    async def wait_before_chunk(self, is_batch: bool = False) -> None:
        now = asyncio.get_running_loop().time()
        self._recent_chunk_timestamps = [
            ts for ts in self._recent_chunk_timestamps if now - ts < 60.0
        ]
        self._recent_chunk_timestamps.append(now)
        burst_count = len(self._recent_chunk_timestamps)

        if not is_batch and burst_count <= 25:
            # Chế độ dịch lẻ 1 chương: giữ nguyên khoảng nghỉ 50ms để đạt tốc độ 5.27s
            await asyncio.sleep(0.05)
            return

        # Chế độ Batch liên tục: chèn Jitter ngẫu nhiên để bảo vệ địa chỉ IP máy chủ cục bộ
        base_delay = 0.18 if burst_count < 60 else 0.38
        jitter = random.uniform(0.04, 0.16)
        await asyncio.sleep(base_delay + jitter)


class LocalGGUFProvider:
    """
    Nhà cung cấp dịch thuật & nhuận sắc văn học Offline bằng mô hình GGUF 4-bit
    (Qwen-2.5-7B-Instruct hoặc Llama-3.2-3B-Instruct hoặc bất kỳ OpenAI-compatible local server nào).
    Tự động pass-through an toàn nếu không có mô hình hoặc server tắt.
    """

    def __init__(self, config: Optional[LocalSLMConfig] = None) -> None:
        self.config = config or LocalSLMConfig()
        self._inproc_llm: Any = None
        self._inproc_lock = asyncio.Lock()

    def is_available(self) -> bool:
        if os.path.isfile(self.config.model_path):
            return True
        return self._ping_local_server()

    def _ping_local_server(self) -> bool:
        health_url = self.config.server_url.replace("/v1/chat/completions", "/health")
        try:
            req = urllib.request.Request(health_url, method="GET")
            with urllib.request.urlopen(req, timeout=0.8) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _ensure_inproc_model(self) -> Any:
        if self._inproc_llm is not None:
            return self._inproc_llm
        if not os.path.isfile(self.config.model_path):
            raise FileNotFoundError(
                f"Không tìm thấy mô hình GGUF tại: {self.config.model_path}"
            )
        try:
            from llama_cpp import Llama  # type: ignore
        except ImportError:
            raise ImportError(
                "Thư viện llama-cpp-python chưa được cài đặt trên môi trường này."
            )

        self._inproc_llm = Llama(
            model_path=self.config.model_path,
            n_ctx=self.config.n_ctx,
            n_gpu_layers=self.config.n_gpu_layers,
            n_threads=self.config.n_threads,
            n_batch=512,
            verbose=False,
        )
        return self._inproc_llm

    def _call_server_sync(self, system_prompt: str, user_prompt: str, max_tokens: int = 2048) -> str:
        payload = {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "max_tokens": max_tokens,
            "cache_prompt": True,
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.config.server_url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90.0) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            content = (
                body.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            return content

    def _call_inproc_sync(self, system_prompt: str, user_prompt: str, max_tokens: int = 2048) -> str:
        llm = self._ensure_inproc_model()
        response = llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.config.temperature,
            top_p=self.config.top_p,
            max_tokens=max_tokens,
        )
        return (
            response.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )

    async def generate_literary_text(
        self, system_prompt: str, user_prompt: str, max_tokens: int = 2048
    ) -> str:
        """Thực thi suy luận bất đồng bộ, không gây nghẽn Event Loop của ứng dụng."""
        if self._ping_local_server():
            return await asyncio.to_thread(
                self._call_server_sync, system_prompt, user_prompt, max_tokens
            )
        async with self._inproc_lock:
            return await asyncio.to_thread(
                self._call_inproc_sync, system_prompt, user_prompt, max_tokens
            )

    async def repolish_flagged_paragraphs(
        self,
        paragraphs: list[str],
        flagged_indices: list[int],
        system_context: str,
        dominant_pov: str = "first_person",
    ) -> list[str]:
        """
        Chỉ nhận các đoạn văn bị chấm điểm thấp từ Giai đoạn 5 để viết lại
        thành văn phong tiểu thuyết mượt mà, giữ nguyên 100% số đoạn.
        Tự động trả về nguyên bản nếu không có local SLM (Zero Crash).
        """
        if not flagged_indices or not self.is_available():
            return paragraphs

        updated = list(paragraphs)
        pov_note = (
            "Ngôi thứ nhất (xưng 'tôi' hoặc đại từ tự xưng trong Story Bible)"
            if dominant_pov == "first_person"
            else "Ngôi thứ ba khách quan"
        )
        sys_prompt = (
            "Bạn là biên tập viên văn học Việt Nam chuyên nghiệp. Nhiệm vụ của bạn là viết lại "
            "các đoạn văn dịch thô dưới đây thành tiếng Việt thuần văn học, giàu nhịp điệu, "
            "thoát ly cấu trúc bị động máy móc nhưng bảo toàn tuyệt đối ý nghĩa, lời thoại "
            f"và tên riêng.\nNgôi kể chủ đạo: {pov_note}.\n{system_context}"
        )

        for start in range(0, len(flagged_indices), 5):
            chunk_indices = flagged_indices[start : start + 5]
            numbered_input = "\n\n".join(
                f"@@PARA_{idx}@@\n{updated[idx]}" for idx in chunk_indices
            )
            user_prompt = (
                "Hãy nhuận sắc các đoạn văn sau và giữ nguyên thẻ đánh dấu @@PARA_số@@ "
                "ở đầu mỗi đoạn:\n\n" + numbered_input
            )
            try:
                rewritten_blob = await self.generate_literary_text(
                    sys_prompt, user_prompt, max_tokens=1536
                )
                for idx in chunk_indices:
                    marker = f"@@PARA_{idx}@@"
                    if marker in rewritten_blob:
                        after = rewritten_blob.split(marker, 1)[1]
                        cleaned_para = after.split("@@PARA_", 1)[0].strip()
                        if cleaned_para and not cleaned_para.startswith("{"):
                            updated[idx] = cleaned_para
            except Exception:
                continue
        return updated
