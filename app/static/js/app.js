// Tool Dịch - Client JavaScript Engine (Cyber-Library Obsidian Edition)

let allNovelsList = [];
let allGlossaryTerms = [];
let activeGenreFilter = 'all';
let activeGlossaryCategory = 'all';

// Toast Notification Helper
function showToast(message, type = "info") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    document.body.appendChild(container);
  }
  const toast = document.createElement("div");
  toast.className = "toast";
  if (type === "success") {
    toast.style.borderLeftColor = "var(--accent-emerald)";
    toast.innerHTML = `<span>✓</span> <span>${message}</span>`;
  } else if (type === "error") {
    toast.style.borderLeftColor = "var(--accent-rose)";
    toast.innerHTML = `<span>✕</span> <span>${message}</span>`;
  } else {
    toast.innerHTML = `<span>ℹ</span> <span>${message}</span>`;
  }
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(100%)";
    toast.style.transition = "all 0.3s cubic-bezier(0.4, 0, 0.2, 1)";
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

const DEFAULT_COVER_DATA_URI =
  "data:image/svg+xml;charset=UTF-8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 260"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0f172a"/><stop offset="100%" stop-color="#1e293b"/></linearGradient></defs><rect width="180" height="260" fill="url(#g)"/><text x="50%" y="48%" dominant-baseline="middle" text-anchor="middle" font-size="44">📚</text><text x="50%" y="64%" dominant-baseline="middle" text-anchor="middle" fill="#94a3b8" font-family="sans-serif" font-size="13">Tool Dịch</text></svg>'
  );

const PROVIDER_MODELS = {
  free: [
    ["gemini-2.5-flash", "Auto Best (Gemini / Kilo / Local / Pollinations)"],
    ["baidu/ernie-5.5-flash-preview:free", "baidu/ernie-5.5-flash-preview:free (Kilo Free)"],
    ["openai", "openai (Pollinations Keyless)"]
  ],
  gemini: [
    ["gemini-2.5-flash", "gemini-2.5-flash (Chuẩn vàng - Nhanh, mượt, văn phong đẹp)"],
    ["gemini-2.0-flash", "gemini-2.0-flash (Tốc độ cực cao)"],
    ["gemini-1.5-pro", "gemini-1.5-pro (Văn học cổ điển cao cấp)"]
  ],
  groq: [
    ["llama-3.3-70b-versatile", "llama-3.3-70b-versatile (Groq Cloud 300 tok/s)"]
  ],
  ollama: [
    ["qwen2.5:14b", "qwen2.5:14b (Ollama Local Offline)"],
    ["qwen2.5:7b", "qwen2.5:7b (Ollama Nhẹ / Nhanh)"],
    ["llama3.1:8b", "llama3.1:8b (Ollama Local)"]
  ],
  local_slm: [
    ["local-gguf", "local-gguf (Local GGUF Model Offline)"]
  ],
  kilo: [
    ["baidu/ernie-5.5-flash-preview:free", "baidu/ernie-5.5-flash-preview:free (Kilo Free - 2.6s, 1M ctx)"],
    ["kilo-auto/free", "kilo-auto/free (Kilo Auto Router - Không cần key)"]
  ],
  ovh: [
    ["DeepSeek-V4.1-Flash-1017", "DeepSeek-V4.1-Flash-1017 (OVHcloud Free - Không cần key)"],
    ["Meta-Llama-3_3-70B-Instruct", "Meta-Llama-3_3-70B-Instruct (OVHcloud Free - Không cần key)"]
  ],
  pollinations: [
    ["openai", "openai / gpt-4o-mini (Pollinations Free AI)"],
    ["mistral", "mistral-large (Pollinations Free AI)"],
    ["qwen", "qwen-2.5 (Pollinations Free AI)"]
  ],
  google_free: [
    ["gtx-engine", "gtx-engine (Google Web Translate Free)"]
  ],
  deepseek: [
    ["deepseek-chat", "deepseek-chat (DeepSeek V3 - Trả phí)"],
    ["deepseek-reasoner", "deepseek-reasoner (DeepSeek R1 - Trả phí)"]
  ]
};

let _cachedSettingsPromise = null;
function fetchSettingsCached(forceRefresh = false) {
  if (forceRefresh || !_cachedSettingsPromise) {
    _cachedSettingsPromise = fetch("/api/settings")
      .then((res) => res.json())
      .catch((err) => {
        _cachedSettingsPromise = null;
        throw err;
      });
  }
  return _cachedSettingsPromise;
}

function syncModelOptions(providerVal, modelSelectEl, preferredModel = null) {
  if (!modelSelectEl) return;
  const options = PROVIDER_MODELS[providerVal] || PROVIDER_MODELS.free;
  modelSelectEl.innerHTML = options
    .map(([val, label]) => `<option value="${escapeHtml(val)}">${escapeHtml(label)}</option>`)
    .join("");
  const target = preferredModel && options.some(([val]) => val === preferredModel)
    ? preferredModel
    : options[0][0];
  modelSelectEl.value = target;
}

// Global Key Status Checker for Navbar
async function updateGlobalKeyStatus(forceRefresh = false) {
  const countEl = document.getElementById("nav-key-count");
  if (!countEl) return;
  try {
    const json = await fetchSettingsCached(forceRefresh);
    if (json.success && json.data) {
      const gCount = json.data.gemini_count || 0;
      const grCount = json.data.groq_count || 0;
      const total = gCount + grCount;
      const freeMode = json.data.free_mode !== false;
      const pill = document.getElementById("nav-key-status");
      if (total > 0) {
        countEl.textContent = `${total} Free Keys (${json.data.active_provider.toUpperCase()})`;
      } else if (freeMode) {
        countEl.textContent = `🆓 Free Mode (${json.data.active_provider.toUpperCase()})`;
        if (pill) {
          pill.style.background = "rgba(16, 185, 129, 0.12)";
          pill.style.borderColor = "rgba(16, 185, 129, 0.35)";
          pill.style.color = "var(--accent-emerald)";
        }
      } else {
        countEl.textContent = `Chưa có Key (Nhấn để cấu hình)`;
        if (pill) {
          pill.style.background = "rgba(245, 158, 11, 0.12)";
          pill.style.borderColor = "rgba(245, 158, 11, 0.3)";
          pill.style.color = "var(--accent-amber)";
        }
      }
    }
  } catch (e) {
    countEl.textContent = "Kiểm tra Key thất bại";
  }
}

// ---------------- DASHBOARD & INGESTION LOGIC ----------------
function switchIngestionTab(tab) {
  const uploadForm = document.getElementById("upload-form");
  const crawlSection = document.getElementById("crawl-section");
  const btnFile = document.getElementById("tab-btn-file");
  const btnCrawl = document.getElementById("tab-btn-crawl");

  if (tab === "file") {
    if (uploadForm) uploadForm.style.display = "block";
    if (crawlSection) crawlSection.style.display = "none";
    if (btnFile) { btnFile.className = "btn btn-primary btn-sm"; }
    if (btnCrawl) { btnCrawl.className = "btn btn-secondary btn-sm"; }
  } else {
    if (uploadForm) uploadForm.style.display = "none";
    if (crawlSection) crawlSection.style.display = "block";
    if (btnFile) { btnFile.className = "btn btn-secondary btn-sm"; }
    if (btnCrawl) { btnCrawl.className = "btn btn-primary btn-sm"; }
  }
}

async function previewWebCrawl() {
  const urlInput = document.getElementById("crawl-url-input");
  const maxChapInput = document.getElementById("crawl-max-chapters");
  const btn = document.getElementById("btn-preview-crawl");
  const previewBox = document.getElementById("crawl-preview-box");
  const progressBox = document.getElementById("crawl-progress-box");
  const statusText = document.getElementById("crawl-status-text");

  const url = urlInput ? urlInput.value.trim() : "";
  if (!url) {
    showToast("Vui lòng nhập liên kết trang truyện cần xem trước", "error");
    return;
  }

  const maxChapters = parseInt(maxChapInput ? maxChapInput.value : 15, 10) || 15;

  btn.disabled = true;
  btn.innerHTML = `<span>⏳</span> Đang đọc...`;
  if (progressBox) progressBox.style.display = "block";
  if (statusText) statusText.textContent = "⏳ Đang kết nối máy chủ nguồn, đọc cấu trúc truyện và nhận diện ngôn ngữ...";
  if (previewBox) previewBox.style.display = "none";

  try {
    const res = await fetch("/api/crawler/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: url,
        max_chapters: Math.min(maxChapters, 5)
      })
    });
    const json = await res.json();
    if (json.success) {
      const d = json.data;
      if (progressBox) progressBox.style.display = "none";
      if (previewBox) {
        previewBox.style.display = "block";
        const chaptersHtml = (d.chapters_preview || []).map((c, i) => `
          <li style="color: var(--text-secondary); font-size: 0.85rem; padding: 0.25rem 0; border-bottom: 1px dashed var(--border-subtle);">
            ${i + 1}. <strong style="color: var(--text-primary);">${escapeHtml(c.title)}</strong> (${c.length} ký tự)
          </li>
        `).join("");

        previewBox.innerHTML = `
          <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 0.8rem; flex-wrap: wrap; gap: 0.5rem;">
            <div>
              <h4 style="font-size: 1.15rem; font-weight: 700; color: var(--accent-cyan); margin-bottom: 0.2rem;">${escapeHtml(d.title)}</h4>
              <p style="font-size: 0.88rem; color: var(--text-secondary);">Tác giả: <b>${escapeHtml(d.author)}</b> | Tìm thấy: <b>${d.total_chapters} chương</b></p>
            </div>
            <span class="badge badge-cyan" style="font-size: 0.82rem;">${escapeHtml(d.lang_name)}</span>
          </div>
          <div style="margin-bottom: 1rem;">
            <p style="font-size: 0.82rem; font-weight: 600; color: var(--text-dim); text-transform: uppercase; margin-bottom: 0.4rem;">Xem trước các chương:</p>
            <ul style="list-style: none; padding-left: 0; max-height: 140px; overflow-y: auto;">
              ${chaptersHtml}
            </ul>
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 0.6rem;">
            <button type="button" onclick="document.getElementById('crawl-preview-box').style.display='none'" class="btn btn-secondary btn-sm">Đóng</button>
            <button type="button" onclick="triggerWebCrawl()" class="btn btn-primary btn-sm">🚀 Xác Nhận Cào Toàn Bộ Vào Tủ Sách</button>
          </div>
        `;
      }
      showToast(`✓ Đã đọc thông tin truyện: ${d.title} (${d.lang_name})`, "success");
    } else {
      showToast(json.detail || "Không đọc được dữ liệu từ link này", "error");
      if (statusText) statusText.textContent = `❌ ${json.detail || "Lỗi xem trước"}`;
    }
  } catch (err) {
    showToast("Lỗi kết nối khi xem trước truyện", "error");
    if (statusText) statusText.textContent = "❌ Không thể kết nối tới máy chủ nguồn";
  } finally {
    btn.disabled = false;
    btn.innerHTML = `🔍 Xem Trước`;
  }
}

async function triggerWebCrawl() {
  const urlInput = document.getElementById("crawl-url-input");
  const maxChapInput = document.getElementById("crawl-max-chapters");
  const btn = document.getElementById("btn-start-crawl");
  const progressBox = document.getElementById("crawl-progress-box");
  const statusText = document.getElementById("crawl-status-text");

  const url = urlInput ? urlInput.value.trim() : "";
  if (!url) {
    showToast("Vui lòng nhập liên kết trang truyện cần cào", "error");
    return;
  }

  const maxChapters = parseInt(maxChapInput ? maxChapInput.value : 15, 10) || 15;

  btn.disabled = true;
  btn.innerHTML = `<span>⏳</span> Đang cào...`;
  if (progressBox) progressBox.style.display = "block";
  if (statusText) statusText.textContent = "⏳ Đang kết nối máy chủ nguồn, cào chương và tự động nhận diện ngôn ngữ...";

  try {
    const res = await fetch("/api/crawler/ingest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: url,
        max_chapters: maxChapters
      })
    });
    const json = await res.json();
    if (json.success) {
      const data = json.data;
      showToast(`🎉 Cào thành công bộ truyện "${data.title}" (${data.total_chapters} chương, ${data.source_lang.toUpperCase()})!`, "success");
      if (urlInput) urlInput.value = "";
      if (progressBox) progressBox.style.display = "none";
      const previewBox = document.getElementById("crawl-preview-box");
      if (previewBox) previewBox.style.display = "none";
      await loadNovels();
    } else {
      showToast(json.detail || "Lỗi khi cào truyện từ link web", "error");
      if (statusText) statusText.textContent = `❌ ${json.detail || "Cào truyện thất bại"}`;
    }
  } catch (err) {
    showToast("Lỗi kết nối khi cào truyện từ link web", "error");
    if (statusText) statusText.textContent = "❌ Lỗi kết nối mạng khi tải dữ liệu từ trang đích";
  } finally {
    btn.disabled = false;
    btn.innerHTML = `⚡ Cào & Nạp Vào Tủ Sách`;
  }
}

function selectGenreCard(genre, element) {
  const input = document.getElementById("selected-genre-input");
  if (input) input.value = genre;
  document.querySelectorAll(".genre-card").forEach(c => c.classList.remove("active"));
  if (element) element.classList.add("active");
}

function initUpload() {
  const form = document.getElementById("upload-form");
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const titleInput = document.getElementById("novel-title-input");
  if (!form || !dropzone || !fileInput) return;

  dropzone.onclick = () => fileInput.click();

  fileInput.onchange = () => {
    if (fileInput.files.length) {
      const file = fileInput.files[0];
      document.getElementById("selected-file-name").textContent = `📁 Đã chọn: ${file.name} (${(file.size / (1024 * 1024)).toFixed(2)} MB)`;
      if (titleInput && !titleInput.value) {
        // Auto fill title from filename without extension
        titleInput.value = file.name.replace(/\.[^/.]+$/, "");
      }
    }
  };

  dropzone.ondragover = (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  };
  dropzone.ondragleave = () => dropzone.classList.remove("dragover");
  dropzone.ondrop = (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files.length) {
      fileInput.files = e.dataTransfer.files;
      const file = fileInput.files[0];
      document.getElementById("selected-file-name").textContent = `📁 Đã chọn: ${file.name} (${(file.size / (1024 * 1024)).toFixed(2)} MB)`;
      if (titleInput && !titleInput.value) {
        titleInput.value = file.name.replace(/\.[^/.]+$/, "");
      }
    }
  };

  // Support Ctrl+V paste of screenshot on Dashboard
  window.addEventListener("paste", (e) => {
    // Only trigger if dashboard upload form is visible and not typing in text input
    if (document.getElementById("upload-form")?.style.display === "none") return;
    if (document.activeElement && (document.activeElement.tagName === "INPUT" || document.activeElement.tagName === "TEXTAREA")) return;
    const items = (e.clipboardData || (e.originalEvent && e.originalEvent.clipboardData))?.items;
    if (!items) return;
    for (const item of items) {
      if (item.type && item.type.indexOf("image") !== -1) {
        const blob = item.getAsFile();
        if (blob) {
          const file = new File([blob], `screenshot_${Date.now()}.png`, { type: blob.type });
          const dt = new DataTransfer();
          dt.items.add(file);
          fileInput.files = dt.files;
          document.getElementById("selected-file-name").textContent = `📷 Ảnh chụp Clipboard: ${file.name} (${(file.size / 1024).toFixed(1)} KB) - Tự động chạy OCR`;
          if (titleInput && !titleInput.value) {
            titleInput.value = "Bản Dịch OCR " + new Date().toLocaleDateString("vi-VN");
          }
          showToast("📷 Đã nhận diện ảnh từ clipboard! Nhấn 'Nạp Truyện' để chạy OCR.", "info");
        }
        break;
      }
    }
  });

  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!fileInput.files.length) {
      showToast("Vui lòng kéo thả hoặc chọn file tiểu thuyết (.epub / .txt / .pdf / ảnh scan)", "error");
      return;
    }

    const btn = document.getElementById("btn-submit-upload");
    btn.disabled = true;
    btn.innerHTML = `<span>⏳</span> Đang bóc tách chương & nạp vào thư viện...`;

    const formData = new FormData(form);
    try {
      const res = await fetch("/api/novels/upload", {
        method: "POST",
        body: formData
      });
      const json = await res.json();
      if (json.success) {
        showToast(`🎉 Nạp thành công! Bóc tách được ${json.data.total_chapters} chương.`, "success");
        form.reset();
        document.getElementById("selected-file-name").textContent = "";
        loadNovels();
      } else {
        showToast(json.detail || "Lỗi khi xử lý file tiểu thuyết", "error");
      }
    } catch (err) {
      showToast("Lỗi kết nối khi tải file lên máy chủ", "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = `🚀 Nạp Truyện & Phân Tách Chương Tự Động`;
    }
  };
}

async function loadNovels() {
  const grid = document.getElementById("novels-grid");
  if (!grid) return;

  try {
    const res = await fetch("/api/novels");
    const json = await res.json();
    if (!json.success || !json.data.length) {
      allNovelsList = [];
      grid.innerHTML = `
        <div style="grid-column: 1/-1; text-align: center; padding: 4rem 2rem; color: var(--text-secondary); background: var(--bg-surface); border-radius: var(--card-radius); border: 1px dashed var(--border-medium);">
          <div style="font-size: 2.5rem; margin-bottom: 0.8rem;">📚</div>
          <p style="font-size: 1.15rem; font-weight: 600; color: var(--text-primary); margin-bottom: 0.4rem;">Tủ sách đang trống</p>
          <p style="font-size: 0.9rem;">Hãy kéo thả file truyện TXT hoặc PDF ở khung bên trên để bắt đầu dịch nhé!</p>
        </div>
      `;
      return;
    }

    allNovelsList = json.data;
    renderNovelCards(allNovelsList);
  } catch (err) {
    console.error(err);
    showToast("Lỗi khi tải danh sách tủ sách", "error");
  }
}

function renderNovelCards(novels) {
  const grid = document.getElementById("novels-grid");
  if (!grid) return;

  if (!novels.length) {
    grid.innerHTML = `
      <div style="grid-column: 1/-1; text-align: center; padding: 3rem; color: var(--text-secondary);">
        <p>Không tìm thấy bộ truyện nào phù hợp với bộ lọc hiện tại.</p>
      </div>
    `;
    return;
  }

  const genreNames = {
    xianxia: "⚔️ Tiên Hiệp",
    urban: "🏙️ Đô Thị",
    fantasy: "🏰 Tây Phương",
    western_fantasy: "🏰 Tây Phương",
    lightnovel: "🌸 Light Novel",
    modern_school: "🌸 Light Novel"
  };
  const langFlags = { zh: "🇨🇳 Trung", ja: "🇯🇵 Nhật", en: "🇬🇧 Anh", vi: "🇻🇳 Việt", auto: "🌐 Tự động" };

  grid.innerHTML = novels.map(n => {
    const pct = n.total_chapters > 0 ? Math.round((n.completed_chapters / n.total_chapters) * 100) : 0;
    const coverUrl = n.cover_image || DEFAULT_COVER_DATA_URI;
    return `
      <div class="novel-card" style="display: flex; flex-direction: column; justify-content: space-between;">
        <div style="display: flex; gap: 1.1rem; align-items: flex-start;">
          <!-- Cover Thumbnail -->
          <div style="width: 88px; min-width: 88px; height: 130px; border-radius: var(--radius-sm); overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.35); border: 1px solid var(--border-subtle); background: #111827; flex-shrink: 0;">
            <img src="${coverUrl}" alt="Bìa sách" style="width: 100%; height: 100%; object-fit: cover;" onerror="this.onerror=null;this.src=DEFAULT_COVER_DATA_URI;">
          </div>

          <!-- Info -->
          <div style="flex: 1; min-width: 0;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.4rem; gap: 0.4rem; flex-wrap: wrap;">
              <span class="badge badge-cyan">${genreNames[n.genre] || n.genre}</span>
              <span class="badge">${langFlags[n.source_lang] || n.source_lang}</span>
            </div>
            <h3 style="font-size: 1.05rem; margin: 0.2rem 0 0.3rem 0; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;" title="${escapeHtml(n.title)}">
              ${escapeHtml(n.title)}
            </h3>
            <p style="font-size: 0.82rem; color: var(--text-secondary); margin: 0;">Tác giả: <span style="color: var(--text-primary); font-weight: 500;">${escapeHtml(n.author || 'Chưa rõ')}</span></p>
          </div>
        </div>

        <div style="margin-top: 1.2rem;">
          <div style="display: flex; justify-content: space-between; font-size: 0.82rem; color: var(--text-secondary); margin-bottom: 0.2rem;">
            <span>Tiến độ: <b>${n.completed_chapters}</b>/${n.total_chapters} chương</span>
            <span style="font-weight: 700; color: ${pct === 100 ? 'var(--accent-emerald)' : 'var(--accent-cyan)'};">${pct}%</span>
          </div>

          <div class="progress-bar-bg">
            <div class="progress-bar-fill" style="width: ${pct}%"></div>
          </div>

          <div style="display: flex; gap: 0.4rem; margin-top: 1rem; flex-wrap: wrap;">
            <a href="/reader?novel_id=${n.id}" class="btn btn-primary btn-sm" style="flex: 1; justify-content: center;">
              📖 Đọc
            </a>
            <a href="/glossary?novel_id=${n.id}" class="btn btn-secondary btn-sm" title="Quản lý từ điển">
              Từ Điển
            </a>
            <a href="/api/novels/${n.id}/export/epub" download class="btn btn-success btn-sm" title="Tải sách điện tử EPUB (Mobi/Kindle)">
              📥 EPUB
            </a>
            <a href="/api/novels/${n.id}/export/txt" download class="btn btn-secondary btn-sm" title="Tải file TXT">
              TXT
            </a>
            <button onclick="deleteNovel('${n.id}', '${escapeJs(n.title)}')" class="btn btn-danger btn-sm" title="Xóa truyện">
              ✕
            </button>
          </div>
        </div>
      </div>
    `;
  }).join("");
}

function filterByGenre(genre, element) {
  activeGenreFilter = genre;
  document.querySelectorAll(".filter-pill").forEach(p => p.classList.remove("active"));
  if (element) element.classList.add("active");
  filterNovelCards();
}

function filterNovelCards() {
  const query = (document.getElementById("shelf-search-input")?.value || "").toLowerCase().trim();
  const filtered = allNovelsList.filter(n => {
    const matchGenre = activeGenreFilter === 'all' || n.genre === activeGenreFilter;
    const matchQuery = !query || n.title.toLowerCase().includes(query) || (n.author && n.author.toLowerCase().includes(query));
    return matchGenre && matchQuery;
  });
  renderNovelCards(filtered);
}

async function deleteNovel(id, title) {
  if (!confirm(`Bạn có chắc chắn muốn xóa bộ truyện "${title}" và toàn bộ các chương đã dịch không? Thao tác này không thể hoàn tác.`)) return;
  try {
    const res = await fetch(`/api/novels/${id}`, { method: "DELETE" });
    const json = await res.json();
    if (json.success) {
      showToast(`Đã xóa bộ truyện "${title}"`, "success");
      loadNovels();
    } else {
      showToast(json.detail || "Không thể xóa truyện", "error");
    }
  } catch (e) {
    showToast("Lỗi kết nối khi xóa truyện", "error");
  }
}

// ---------------- DUAL SPLIT-VIEW READER LOGIC ----------------
let currentNovelId = null;
let currentChapterId = null;
let chaptersList = [];
let novelGlossary = [];
let syncScrollEnabled = true;
let hasUnsavedChanges = false;
let currentSelectionText = "";

async function initReader() {
  const urlParams = new URLSearchParams(window.location.search);
  currentNovelId = urlParams.get("novel_id");
  if (!currentNovelId) return;

  // Restore typography & view mode preferences
  const savedFont = localStorage.getItem("tool_dich_reader_font") || "serif";
  setReaderFont(savedFont);
  const savedSize = localStorage.getItem("tool_dich_reader_size") || "18";
  changeFontSize(savedSize);
  const savedViewMode = localStorage.getItem("tool_dich_reader_view") || "split";
  setReaderViewMode(savedViewMode);

  updateReaderEnginePill();

  try {
    // 1. Fetch Novel Info & Chapters
    const res = await fetch(`/api/novels/${currentNovelId}`);
    const json = await res.json();
    if (!json.success) {
      showToast("Không tìm thấy thông tin bộ truyện này", "error");
      return;
    }

    const novel = json.data;
    document.getElementById("reader-novel-title").textContent = novel.title;
    chaptersList = novel.chapters || [];

    // Setup EPUB & TXT export buttons in Reader Studio
    const exportReaderEpubBtn = document.getElementById("btn-export-reader-epub");
    if (exportReaderEpubBtn) {
      exportReaderEpubBtn.href = `/api/novels/${currentNovelId}/export/epub`;
      exportReaderEpubBtn.download = `${novel.title || 'novel'}.epub`;
    }
    const exportReaderTxtBtn = document.getElementById("btn-export-reader-txt");
    if (exportReaderTxtBtn) {
      exportReaderTxtBtn.href = `/api/novels/${currentNovelId}/export/txt`;
      exportReaderTxtBtn.download = `${novel.title || 'novel'}.txt`;
    }

    // 2. Fetch Glossary for term highlighting
    try {
      const gRes = await fetch(`/api/novels/${currentNovelId}/glossary`);
      const gJson = await gRes.json();
      if (gJson.success) {
        novelGlossary = gJson.data || [];
      }
    } catch (_) {}

    // 3. Populate Chapter Select Dropdown
    const select = document.getElementById("chapter-select");
    select.innerHTML = chaptersList.map(c => {
      const scoreStr = c.status === 'completed' && c.literary_score ? ` ✓ [${c.literary_score}đ]` : (c.status === 'completed' ? ' ✓' : '');
      return `<option value="${c.id}">Chương ${c.chapter_index}: ${escapeHtml(c.title)}${scoreStr}</option>`;
    }).join("");

    select.onchange = () => loadChapter(select.value);

    // 4. Load initial target chapter
    if (chaptersList.length) {
      const targetChap = urlParams.get("chapter_id") || chaptersList[0].id;
      select.value = targetChap;
      loadChapter(targetChap);
    }

    // 5. Setup Synchronized Scrolling
    setupSynchronizedScrolling();

    // 6. Setup Mouse Selection & Floating Capsule
    setupSelectionGlossary();

    // 7. Track unsaved edits in right pane
    const rightTextarea = document.getElementById("right-translated-text");
    if (rightTextarea) {
      rightTextarea.addEventListener("input", () => {
        markUnsaved(true);
        updateWordCounts();
      });
    }

    // 8. Register Keyboard Shortcuts
    setupKeyboardShortcuts();

  } catch (e) {
    console.error(e);
    showToast("Lỗi khởi tạo trình đọc", "error");
  }
}

function setupSynchronizedScrolling() {
  const leftPane = document.getElementById("left-pane-content");
  const rightPane = document.getElementById("right-translated-text") || document.getElementById("right-pane-wrapper");
  if (!leftPane || !rightPane) return;

  let isSyncingLeft = false;
  let isSyncingRight = false;

  leftPane.onscroll = () => {
    if (!syncScrollEnabled || isSyncingLeft) return;
    isSyncingRight = true;
    const maxLeft = leftPane.scrollHeight - leftPane.clientHeight;
    if (maxLeft > 0) {
      const pct = leftPane.scrollTop / maxLeft;
      rightPane.scrollTop = pct * (rightPane.scrollHeight - rightPane.clientHeight);
    }
    setTimeout(() => { isSyncingRight = false; }, 40);
  };

  rightPane.onscroll = () => {
    if (!syncScrollEnabled || isSyncingRight) return;
    isSyncingLeft = true;
    const maxRight = rightPane.scrollHeight - rightPane.clientHeight;
    if (maxRight > 0) {
      const pct = rightPane.scrollTop / maxRight;
      leftPane.scrollTop = pct * (leftPane.scrollHeight - leftPane.clientHeight);
    }
    setTimeout(() => { isSyncingLeft = false; }, 40);
  };
}

function toggleSyncScroll(enabled) {
  syncScrollEnabled = enabled;
  showToast(enabled ? "Đã khóa cuộn song song" : "Đã mở khóa cuộn độc lập");
}

function setReaderFont(fontType) {
  const left = document.getElementById("left-pane-content");
  const rightWrapper = document.getElementById("right-pane-wrapper");
  const rightTextarea = document.getElementById("right-translated-text");
  const btnSerif = document.getElementById("btn-font-serif");
  const btnSans = document.getElementById("btn-font-sans");

  const removeClass = fontType === "sans" ? "font-serif" : "font-sans";
  const addClass = fontType === "sans" ? "font-sans" : "font-serif";

  if (left) { left.classList.remove(removeClass); left.classList.add(addClass); }
  if (rightWrapper) { rightWrapper.classList.remove(removeClass); rightWrapper.classList.add(addClass); }
  if (rightTextarea) { rightTextarea.classList.remove(removeClass); rightTextarea.classList.add(addClass); }

  if (btnSans) btnSans.classList.toggle("active", fontType === "sans");
  if (btnSerif) btnSerif.classList.toggle("active", fontType !== "sans");
  localStorage.setItem("tool_dich_reader_font", fontType);
}

function setReaderViewMode(mode) {
  const container = document.querySelector(".split-container");
  if (!container) return;
  container.classList.remove("view-trans-only", "view-orig-only");
  if (mode === "trans") container.classList.add("view-trans-only");
  else if (mode === "orig") container.classList.add("view-orig-only");

  document.getElementById("btn-view-split")?.classList.toggle("active", mode === "split");
  document.getElementById("btn-view-trans")?.classList.toggle("active", mode === "trans");
  document.getElementById("btn-view-orig")?.classList.toggle("active", mode === "orig");
  localStorage.setItem("tool_dich_reader_view", mode);
}

function changeFontSize(size) {
  document.documentElement.style.setProperty("--reader-font-size", `${size}px`);
  const slider = document.getElementById("reader-font-size-slider");
  const display = document.getElementById("font-size-val");
  if (slider) slider.value = size;
  if (display) display.textContent = `${size}px`;
  localStorage.setItem("tool_dich_reader_size", size);
}

function markUnsaved(isUnsaved) {
  hasUnsavedChanges = isUnsaved;
  const indicator = document.getElementById("unsaved-indicator");
  if (indicator) {
    indicator.style.display = isUnsaved ? "inline-block" : "none";
  }
}

async function loadChapter(chapterId) {
  currentChapterId = chapterId;
  const leftContent = document.getElementById("left-pane-content");
  const rightTextarea = document.getElementById("right-translated-text");
  const translatedTitleInput = document.getElementById("translated-title-input");

  leftContent.innerHTML = `<div style="text-align: center; color: var(--text-secondary); padding: 3rem;">Đang tải nội dung chương...</div>`;
  rightTextarea.value = "";
  markUnsaved(false);

  try {
    const res = await fetch(`/api/novels/chapter/${chapterId}`);
    const json = await res.json();
    if (json.success) {
      const chap = json.data;

      // Render Numbered Paragraphs and highlight glossary matches
      renderOriginalParagraphs(chap.original_text);

      rightTextarea.value = chap.translated_text || "";
      translatedTitleInput.value = chap.translated_title || "";

      const badge = document.getElementById("chap-status-badge");
      if (badge) {
        if (chap.status === "completed") {
          const scoreText = chap.literary_score ? ` (Thẩm mỹ: ${chap.literary_score}đ)` : "";
          badge.textContent = `Đã dịch ✓${scoreText}`;
          badge.className = "badge badge-success";
        } else {
          badge.textContent = "Chưa dịch";
          badge.className = "badge";
        }
      }

      updateWordCounts();
    }
  } catch (err) {
    showToast("Lỗi khi tải nội dung chương", "error");
  }
}

function renderOriginalParagraphs(rawText) {
  const leftContent = document.getElementById("left-pane-content");
  if (!leftContent || !rawText) return;

  const rawParagraphs = rawText.split(/\n+/).map(p => p.trim()).filter(p => p.length > 0);
  if (!rawParagraphs.length) {
    leftContent.innerHTML = `<p style="color: var(--text-secondary);">Chương này không có nội dung.</p>`;
    return;
  }

  // Pre-sort glossary by length descending so longer phrases match first
  const sortedTerms = [...novelGlossary].sort((a, b) => b.original_term.length - a.original_term.length);

  leftContent.innerHTML = rawParagraphs.map((p, idx) => {
    let highlightedText = escapeHtml(p);

    if (sortedTerms.length > 0) {
      // Escape for regex and highlight
      sortedTerms.forEach(t => {
        if (!t.original_term) return;
        const escTerm = t.original_term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const reg = new RegExp(`(${escTerm})`, 'g');
        highlightedText = highlightedText.replace(reg, `<span class="glossary-match" title="Thuật ngữ: ${escapeHtml(t.translated_term)} (${escapeHtml(t.category)})">$1</span>`);
      });
    }

    return `
      <div class="orig-p" id="p-${idx + 1}">
        <span class="p-num">${idx + 1}</span>
        <div class="p-text">${highlightedText}</div>
      </div>
    `;
  }).join("");
}

function updateWordCounts() {
  const leftContent = document.getElementById("left-pane-content");
  const rightTextarea = document.getElementById("right-translated-text");

  const origWordCount = document.getElementById("orig-word-count");
  const transWordCount = document.getElementById("trans-word-count");

  if (origWordCount && leftContent) {
    const raw = leftContent.innerText || "";
    origWordCount.textContent = `${raw.replace(/\s+/g, '').length} ký tự`;
  }

  if (transWordCount && rightTextarea) {
    const words = rightTextarea.value.trim().split(/\s+/).filter(w => w.length > 0);
    transWordCount.textContent = `${words.length} từ`;
  }
}

function copyOriginalText() {
  const leftContent = document.getElementById("left-pane-content");
  if (!leftContent) return;
  navigator.clipboard.writeText(leftContent.innerText).then(() => {
    showToast("Đã sao chép toàn bộ văn bản gốc vào Clipboard!", "success");
  });
}

async function saveCurrentChapter() {
  if (!currentChapterId) return;
  const translatedTitle = document.getElementById("translated-title-input").value;
  const translatedText = document.getElementById("right-translated-text").value;

  try {
    const res = await fetch(`/api/novels/chapter/${currentChapterId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        translated_title: translatedTitle,
        translated_text: translatedText
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast("💾 Đã lưu bản dịch thành công!", "success");
      markUnsaved(false);
      const badge = document.getElementById("chap-status-badge");
      if (badge) {
        const scoreText = json.literary_score ? ` (Thẩm mỹ: ${json.literary_score}đ)` : "";
        badge.textContent = `Đã dịch ✓${scoreText}`;
        badge.className = "badge badge-success";
      }
    }
  } catch (e) {
    showToast("Lỗi lưu chương", "error");
  }
}

async function translateCurrentChapter() {
  if (!currentChapterId) return;
  const btn = document.getElementById("btn-translate-single");
  btn.disabled = true;
  btn.innerHTML = `<span>⏳</span> AI Đang Dịch...`;

  try {
    const res = await fetch(`/api/translate/chapter/${currentChapterId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({})
    });
    const json = await res.json();
    if (json.success) {
      const provider = json.meta?.provider || "";
      if (provider === "google_free") {
        showToast("⚡ Dịch chương thành công (Đã tự động trau chuốt qua bộ lọc Hậu Kỳ Văn Học)!", "success");
      } else {
        showToast("⚡ Dịch AI thành công!", "success");
      }
      loadChapter(currentChapterId);
    } else {
      showToast(json.error || json.detail || "Lỗi khi dịch chương", "error");
    }
  } catch (e) {
    showToast("Lỗi kết nối khi gọi dịch AI", "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = `⚡ Dịch Chương Này`;
  }
}

function prevChapter() {
  const select = document.getElementById("chapter-select");
  if (select && select.selectedIndex > 0) {
    select.selectedIndex--;
    loadChapter(select.value);
  }
}

function nextChapter() {
  const select = document.getElementById("chapter-select");
  if (select && select.selectedIndex < select.options.length - 1) {
    select.selectedIndex++;
    loadChapter(select.value);
  }
}

// ---------------- QUICK GLOSSARY FROM MOUSE SELECTION ----------------
function setupSelectionGlossary() {
  const capsule = document.getElementById("floating-glossary-capsule");
  const capsuleText = document.getElementById("capsule-selected-text");
  if (!capsule) return;

  document.addEventListener("mouseup", (e) => {
    // If clicking inside the capsule or modal, ignore
    if (capsule.contains(e.target) || document.getElementById("quick-glossary-modal")?.contains(e.target)) {
      return;
    }

    const selection = window.getSelection();
    const text = selection ? selection.toString().trim() : "";

    if (text.length > 0 && text.length <= 40) {
      currentSelectionText = text;
      capsuleText.textContent = text.length > 15 ? text.substring(0, 15) + "..." : text;

      // Position capsule right above the mouse or selection
      const x = Math.min(window.innerWidth - 220, Math.max(20, e.clientX - 60));
      const y = Math.max(80, e.clientY - 45);

      capsule.style.left = `${x}px`;
      capsule.style.top = `${y}px`;
      capsule.style.display = "block";
    } else {
      capsule.style.display = "none";
    }
  });
}

function triggerQuickGlossaryModal() {
  const modal = document.getElementById("quick-glossary-modal");
  const capsule = document.getElementById("floating-glossary-capsule");
  if (capsule) capsule.style.display = "none";
  if (!modal) return;

  document.getElementById("quick-glossary-orig").value = currentSelectionText;
  document.getElementById("quick-glossary-trans").value = "";
  document.getElementById("quick-glossary-notes").value = "";
  modal.classList.add("active");
  setTimeout(() => document.getElementById("quick-glossary-trans").focus(), 150);
}

async function submitQuickGlossary() {
  const orig = document.getElementById("quick-glossary-orig").value.trim();
  const trans = document.getElementById("quick-glossary-trans").value.trim();
  const category = document.getElementById("quick-glossary-category").value;
  const notes = document.getElementById("quick-glossary-notes").value.trim();

  if (!orig || !trans) {
    showToast("Vui lòng điền đủ từ gốc và bản dịch tiếng Việt", "error");
    return;
  }

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/glossary`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        original_term: orig,
        translated_term: trans,
        category: category,
        notes: notes
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast(`✨ Đã ghim: "${orig}" ➔ "${trans}" vào Từ Điển!`, "success");
      document.getElementById("quick-glossary-modal").classList.remove("active");

      // Update local glossary and re-render current chapter
      novelGlossary.push(json.data);
      const leftContent = document.getElementById("left-pane-content");
      if (leftContent) {
        renderOriginalParagraphs(leftContent.innerText);
      }
    }
  } catch (e) {
    showToast("Lỗi khi lưu thuật ngữ vào từ điển", "error");
  }
}

// ---------------- KEYBOARD SHORTCUTS ----------------
function setupKeyboardShortcuts() {
  document.addEventListener("keydown", (e) => {
    // If inside a text input/textarea, only handle Ctrl+S or Esc
    const isEditing = e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA";

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveCurrentChapter();
      return;
    }

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "d") {
      e.preventDefault();
      translateCurrentChapter();
      return;
    }

    if (e.key === "Escape") {
      document.querySelectorAll(".modal-overlay").forEach(m => m.classList.remove("active"));
      const capsule = document.getElementById("floating-glossary-capsule");
      if (capsule) capsule.style.display = "none";
      return;
    }

    if (!isEditing) {
      if (e.key === "j" || ((e.ctrlKey || e.metaKey) && e.key === "ArrowLeft")) {
        e.preventDefault();
        prevChapter();
      } else if (e.key === "k" || ((e.ctrlKey || e.metaKey) && e.key === "ArrowRight")) {
        e.preventDefault();
        nextChapter();
      }
    }
  });
}

// ---------------- WEBSOCKET BATCH TRANSLATION ----------------
let ws = null;
let batchStartTime = null;
let batchWordsTranslated = 0;

function openBatchModal() {
  const modal = document.getElementById("batch-modal");
  if (modal) modal.classList.add("active");
}
function closeBatchModal() {
  const modal = document.getElementById("batch-modal");
  if (modal) modal.classList.remove("active");
}

function startBatchTranslate() {
  if (!currentNovelId) return;
  const startIdx = parseInt(document.getElementById("batch-start-chap").value) || 1;
  const endIdx = parseInt(document.getElementById("batch-end-chap").value) || 99999;
  closeBatchModal();

  const hud = document.getElementById("batch-hud-drawer");
  const logBox = document.getElementById("batch-logs");
  const chapterInfo = document.getElementById("hud-chapter-info");
  const speedCounter = document.getElementById("hud-speed-counter");

  if (hud) hud.classList.add("active");
  if (logBox) logBox.innerHTML = "<p>🔌 Đang mở kết nối WebSocket tới máy chủ dịch...</p>";

  batchStartTime = Date.now();
  batchWordsTranslated = 0;

  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${protocol}//${window.location.host}/ws/translate/${currentNovelId}`);

  ws.onopen = () => {
    if (logBox) logBox.innerHTML += "<p style='color: var(--accent-emerald);'>✓ Đã kết nối! Bắt đầu dịch tự động...</p>";
    ws.send(JSON.stringify({
      action: "start_batch",
      start_chapter_index: startIdx,
      end_chapter_index: endIdx
    }));
  };

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.event === "chapter_translating") {
      if (chapterInfo) chapterInfo.textContent = `Đang dịch: Chương ${data.chapter_index}: ${data.title} (${data.current}/${data.total})`;
      document.getElementById("batch-progress-fill").style.width = `${data.percentage}%`;
      if (logBox) {
        logBox.innerHTML += `<p>⏳ Đang dịch Chương ${data.chapter_index}: ${data.title}...</p>`;
        logBox.scrollTop = logBox.scrollHeight;
      }
    } else if (data.event === "chapter_done") {
      document.getElementById("batch-progress-fill").style.width = `${data.percentage}%`;
      batchWordsTranslated += 2500; // estimated words per chapter
      const elapsedMins = (Date.now() - batchStartTime) / 60000;
      const wpm = elapsedMins > 0 ? Math.round(batchWordsTranslated / elapsedMins) : 1200;
      if (speedCounter) speedCounter.textContent = `⚡ ~${wpm.toLocaleString()} từ/phút`;

      if (logBox) {
        logBox.innerHTML += `<p style='color: var(--accent-emerald);'>✓ Hoàn thành: Chương ${data.chapter_index}: ${data.translated_title}</p>`;
        logBox.scrollTop = logBox.scrollHeight;
      }
    } else if (data.event === "chapter_error") {
      if (logBox) {
        logBox.innerHTML += `<p style='color: var(--accent-rose);'>✕ Lỗi Chương ${data.chapter_index}: ${data.error}</p>`;
        logBox.scrollTop = logBox.scrollHeight;
      }
    } else if (data.event === "batch_completed") {
      if (chapterInfo) chapterInfo.textContent = `🎉 Hoàn thành toàn bộ đợt dịch!`;
      document.getElementById("batch-progress-fill").style.width = `100%`;
      showToast("🎉 Đã hoàn thành toàn bộ đợt dịch hàng loạt!", "success");
      loadChapter(currentChapterId);
    }
  };

  ws.onerror = () => {
    if (logBox) logBox.innerHTML += "<p style='color: var(--accent-rose);'>✕ Lỗi kết nối WebSocket.</p>";
  };
}

function stopBatchTranslate() {
  if (ws) {
    ws.close();
    ws = null;
  }
  const hud = document.getElementById("batch-hud-drawer");
  if (hud) hud.classList.remove("active");
  showToast("Đã dừng tiến trình dịch hàng loạt");
}

function toggleLogDrawer() {
  const container = document.getElementById("batch-logs-container");
  if (container) {
    container.style.display = container.style.display === "none" ? "block" : "none";
  }
}

// ---------------- LIVING GLOSSARY PAGE LOGIC ----------------
async function initGlossaryPage() {
  const select = document.getElementById("glossary-novel-select");
  if (!select) return;

  const urlParams = new URLSearchParams(window.location.search);
  const paramNovelId = urlParams.get("novel_id");

  try {
    const res = await fetch("/api/novels");
    const json = await res.json();
    if (!json.success || !json.data.length) {
      document.getElementById("glossary-table-body").innerHTML = `
        <tr><td colspan="5" style="text-align: center; color: var(--text-secondary); padding: 3rem;">Chưa có bộ truyện nào được nạp vào hệ thống.</td></tr>
      `;
      return;
    }

    select.innerHTML = json.data.map(n => `
      <option value="${n.id}">${escapeHtml(n.title)}</option>
    `).join("");

    if (paramNovelId) select.value = paramNovelId;
    select.onchange = () => loadGlossaryTable(select.value);
    loadGlossaryTable(select.value);

  } catch (e) {
    console.error(e);
  }
}

async function loadGlossaryTable(novelId) {
  const tbody = document.getElementById("glossary-table-body");
  if (!tbody || !novelId) return;

  try {
    const res = await fetch(`/api/novels/${novelId}/glossary`);
    const json = await res.json();
    if (!json.success || !json.data.length) {
      allGlossaryTerms = [];
      document.getElementById("total-terms-count").textContent = "0";
      tbody.innerHTML = `
        <tr><td colspan="5" style="text-align: center; color: var(--text-secondary); padding: 3rem;">
          Chưa có thuật ngữ nào trong từ điển của bộ này. Hãy nhấn <b>"+ Thêm Thuật Ngữ Mới"</b> để tạo!
        </td></tr>
      `;
      return;
    }

    allGlossaryTerms = json.data;
    document.getElementById("total-terms-count").textContent = allGlossaryTerms.length;
    renderGlossaryRows(allGlossaryTerms);

  } catch (e) {
    showToast("Lỗi khi tải từ điển", "error");
  }
}

function renderGlossaryRows(terms) {
  const tbody = document.getElementById("glossary-table-body");
  const novelId = document.getElementById("glossary-novel-select")?.value;
  if (!tbody) return;

  if (!terms.length) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-secondary); padding: 2rem;">Không tìm thấy thuật ngữ nào phù hợp.</td></tr>`;
    return;
  }

  const catBadges = {
    character: `<span class="badge badge-cyan">👤 Nhân vật</span>`,
    skill: `<span class="badge badge-purple">⚔️ Chiêu thức / Pháp bảo</span>`,
    sect: `<span class="badge badge-amber">🏛️ Môn phái / Thế lực</span>`,
    location: `<span class="badge badge-success">📍 Địa danh</span>`,
    rank: `<span class="badge">🎖️ Cảnh giới / Xưng hô</span>`,
    item: `<span class="badge">📦 Vật phẩm</span>`,
    other: `<span class="badge">🏷️ Chung</span>`
  };

  tbody.innerHTML = terms.map(item => `
    <tr>
      <td style="font-weight: 700; color: var(--accent-cyan); font-size: 0.98rem;">${escapeHtml(item.original_term)}</td>
      <td style="font-weight: 600; color: var(--text-primary); font-size: 0.98rem;">${escapeHtml(item.translated_term)}</td>
      <td>${catBadges[item.category] || `<span class="badge">${item.category}</span>`}</td>
      <td style="color: var(--text-secondary); font-size: 0.85rem;">${escapeHtml(item.notes || '-')}</td>
      <td style="text-align: right;">
        <button onclick="deleteGlossaryItem('${item.id}', '${novelId}')" class="btn btn-danger btn-sm" title="Xóa thuật ngữ">✕</button>
      </td>
    </tr>
  `).join("");
}

function filterGlossaryByCategory(cat, element) {
  activeGlossaryCategory = cat;
  document.querySelectorAll(".filter-pill").forEach(p => p.classList.remove("active"));
  if (element) element.classList.add("active");
  filterGlossaryTable();
}

function filterGlossaryTable() {
  const query = (document.getElementById("glossary-search-input")?.value || "").toLowerCase().trim();
  const filtered = allGlossaryTerms.filter(t => {
    const matchCat = activeGlossaryCategory === "all" || t.category === activeGlossaryCategory;
    const matchQuery = !query || t.original_term.toLowerCase().includes(query) || t.translated_term.toLowerCase().includes(query) || (t.notes && t.notes.toLowerCase().includes(query));
    return matchCat && matchQuery;
  });
  renderGlossaryRows(filtered);
}

function openAddTermModal() {
  document.getElementById("add-term-orig").value = "";
  document.getElementById("add-term-trans").value = "";
  document.getElementById("add-term-notes").value = "";
  document.getElementById("add-term-modal").classList.add("active");
  setTimeout(() => document.getElementById("add-term-orig").focus(), 100);
}
function closeAddTermModal() {
  document.getElementById("add-term-modal").classList.remove("active");
}

async function saveNewGlossaryTerm() {
  const novelId = document.getElementById("glossary-novel-select")?.value;
  const orig = document.getElementById("add-term-orig").value.trim();
  const trans = document.getElementById("add-term-trans").value.trim();
  const cat = document.getElementById("add-term-cat").value;
  const notes = document.getElementById("add-term-notes").value.trim();

  if (!orig || !trans) {
    showToast("Vui lòng điền đủ từ gốc và từ dịch", "error");
    return;
  }

  try {
    const res = await fetch(`/api/novels/${novelId}/glossary`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        original_term: orig,
        translated_term: trans,
        category: cat,
        notes: notes
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast(`Đã thêm thuật ngữ "${orig}" ➔ "${trans}"`, "success");
      closeAddTermModal();
      loadGlossaryTable(novelId);
    }
  } catch (e) {
    showToast("Lỗi khi thêm thuật ngữ", "error");
  }
}

async function deleteGlossaryItem(itemId, novelId) {
  if (!confirm("Bạn có chắc chắn muốn xóa thuật ngữ này khỏi từ điển không?")) return;
  try {
    const res = await fetch(`/api/glossary/${itemId}`, { method: "DELETE" });
    const json = await res.json();
    if (json.success) {
      showToast("Đã xóa mục từ điển thành công", "success");
      loadGlossaryTable(novelId);
    }
  } catch (e) {
    showToast("Lỗi xóa từ điển", "error");
  }
}

function exportGlossaryJson() {
  if (!allGlossaryTerms.length) {
    showToast("Từ điển trống, không có dữ liệu để xuất", "error");
    return;
  }
  const novelTitle = document.getElementById("glossary-novel-select")?.selectedOptions[0]?.text || "glossary";
  const blob = new Blob([JSON.stringify(allGlossaryTerms, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${novelTitle}_glossary.json`;
  a.click();
  URL.revokeObjectURL(url);
  showToast("Đã tải xuống file từ điển JSON!", "success");
}

// ---------------- SETTINGS & API KEY RADAR LOGIC ----------------
async function initSettingsPage() {
  const form = document.getElementById("settings-form");
  if (!form) return;

  const providerEl = document.getElementById("active_provider");
  const modelEl = document.getElementById("active_model");
  if (providerEl && modelEl && !providerEl.dataset.boundSync) {
    providerEl.dataset.boundSync = "1";
    providerEl.addEventListener("change", () => {
      syncModelOptions(providerEl.value, modelEl);
    });
  }

  try {
    const json = await fetchSettingsCached(false);
    if (json.success && json.data) {
      const d = json.data;
      document.getElementById("gemini_api_keys").value = d.gemini_api_keys || "";
      document.getElementById("groq_api_keys").value = d.groq_api_keys || "";
      document.getElementById("deepseek_api_key").value = d.deepseek_api_key || "";
      document.getElementById("ollama_base_url").value = d.ollama_base_url || "";
      const slmPathEl = document.getElementById("local_slm_model_path");
      if (slmPathEl) slmPathEl.value = d.local_slm_model_path || "";
      const slmUrlEl = document.getElementById("local_slm_server_url");
      if (slmUrlEl) slmUrlEl.value = d.local_slm_server_url || "";
      const freeModeEl = document.getElementById("free_mode");
      if (freeModeEl) freeModeEl.checked = d.free_mode !== false;

      const curProvider = d.active_provider || "free";
      if (providerEl) providerEl.value = curProvider;
      syncModelOptions(curProvider, modelEl, d.active_model || null);

      document.getElementById("gemini-count-badge").textContent = `${d.gemini_count} keys đang nạp`;
      document.getElementById("groq-count-badge").textContent = `${d.groq_count} keys đang nạp`;
    }
  } catch (e) {
    showToast("Lỗi khi tải cài đặt từ máy chủ", "error");
  }

  testAllConnections(true);

  if (!form.dataset.boundSubmit) {
    form.dataset.boundSubmit = "1";
    form.onsubmit = async (e) => {
      e.preventDefault();
      const payload = {
        gemini_api_keys: document.getElementById("gemini_api_keys").value,
        groq_api_keys: document.getElementById("groq_api_keys").value,
        deepseek_api_key: document.getElementById("deepseek_api_key").value,
        ollama_base_url: document.getElementById("ollama_base_url").value,
        local_slm_model_path: document.getElementById("local_slm_model_path")?.value,
        local_slm_server_url: document.getElementById("local_slm_server_url")?.value,
        free_mode: document.getElementById("free_mode") ? document.getElementById("free_mode").checked : true,
        active_provider: document.getElementById("active_provider").value,
        active_model: document.getElementById("active_model").value
      };

      try {
        const res = await fetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const json = await res.json();
        if (json.success) {
          showToast("💾 Đã lưu toàn bộ cấu hình API Keys & Mô hình thành công!", "success");
          await fetchSettingsCached(true);
          initSettingsPage();
          updateGlobalKeyStatus(false);
        }
      } catch (e) {
        showToast("Lỗi kết nối khi lưu cài đặt", "error");
      }
    };
  }
}

async function testAllConnections(silent = false) {
  if (!silent) {
    showToast("⚡ Đang kiểm tra trạng thái tất cả các engine miễn phí & API Keys...");
  }
  try {
    const res = await fetch("/api/settings/status");
    const json = await res.json();
    if (json.success && json.data) {
      const s = json.data;
      const summaryEl = document.getElementById("provider-status-summary");
      const items = [
        `🆓 <b>Free Mode:</b> ${s.free_mode ? '<span style="color:var(--accent-emerald)">Đang BẬT</span>' : 'Đang TẮT'}`,
        `💎 <b>Gemini Free Pool:</b> ${s.gemini?.ready ? `<span style="color:var(--accent-emerald)">Sẵn sàng (${s.gemini.key_count} keys)</span>` : '<span style="color:var(--text-dim)">Chưa có key</span>'}`,
        `⚡ <b>Groq Free Pool:</b> ${s.groq?.ready ? `<span style="color:var(--accent-emerald)">Sẵn sàng (${s.groq.key_count} keys)</span>` : '<span style="color:var(--text-dim)">Chưa có key</span>'}`,
        `🖥️ <b>Ollama Local:</b> ${s.ollama?.ready ? `<span style="color:var(--accent-emerald)">Online (${(s.ollama.models || []).slice(0, 3).join(', ') || 'sẵn sàng'})</span>` : '<span style="color:var(--text-dim)">Offline</span>'}`,
        `📦 <b>Local GGUF SLM:</b> ${s.local_slm?.ready ? '<span style="color:var(--accent-emerald)">Sẵn sàng</span>' : '<span style="color:var(--text-dim)">Chưa có model</span>'}`,
        `⚡ <b>Kilo Free AI (200 req/h, không cần key):</b> ${s.kilo?.ready ? '<span style="color:var(--accent-emerald)">Sẵn sàng</span>' : '<span style="color:var(--accent-amber)">Đang cooldown</span>'}`,
        `☁️ <b>OVHcloud Free AI (không cần key):</b> ${s.ovh?.ready ? '<span style="color:var(--accent-emerald)">Sẵn sàng</span>' : '<span style="color:var(--accent-amber)">Đang cooldown</span>'}`,
        `🌟 <b>Pollinations & Google GTX (Không cần key):</b> <span style="color:var(--accent-emerald)">Luôn sẵn sàng</span>`
      ];
      if (summaryEl) {
        summaryEl.style.display = "block";
        summaryEl.innerHTML = items.join("<br>");
      }
      if (!silent) {
        const keyTotal = (s.gemini?.key_count || 0) + (s.groq?.key_count || 0);
        if (keyTotal > 0 || s.ollama?.ready || s.local_slm?.ready) {
          showToast("✓ Hệ thống đã sẵn sàng các engine AI miễn phí chất lượng cao!", "success");
        } else {
          showToast("🆓 Chưa có Key/Local Model — hệ thống sẽ chạy bằng Kilo / OVH / Pollinations Free AI!", "info");
        }
      }
    }
  } catch (e) {
    if (!silent) showToast("Lỗi khi kiểm tra kết nối", "error");
  }
}

// ---------------- STORY BIBLE (HỒ SƠ NHÂN VẬT & BỐI CẢNH) ----------------
let currentStoryBibleData = null;

async function openStoryBibleModal() {
  if (!currentNovelId) {
    showToast("Vui lòng mở một bộ truyện trước", "error");
    return;
  }
  const modal = document.getElementById("modal-story-bible");
  if (!modal) return;
  modal.style.display = "flex";
  await loadStoryBibleData();
}

function closeStoryBibleModal() {
  const modal = document.getElementById("modal-story-bible");
  if (modal) modal.style.display = "none";
}

async function loadStoryBibleData() {
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible`);
    const json = await res.json();
    if (json.success && json.data) {
      currentStoryBibleData = json.data;
      
      // Fill settings
      const genreSelect = document.getElementById("sb-genre-select");
      if (genreSelect && json.data.genre) {
        const gNorm = json.data.genre === "light_novel" ? "lightnovel" : (json.data.genre === "fantasy" ? "western_fantasy" : json.data.genre);
        genreSelect.value = gNorm;
      }
      
      const pronounsInput = document.getElementById("sb-pronouns-input");
      if (pronounsInput) pronounsInput.value = json.data.default_pronoun_pair || "tôi - cậu";
      
      const worldInput = document.getElementById("sb-world-setting-input");
      if (worldInput) worldInput.value = json.data.world_setting || "";

      // Fill character list
      renderStoryBibleCharacters(json.data.characters || []);

      // Update summary count
      try {
        const sRes = await fetch(`/api/novels/${currentNovelId}/summaries`);
        const sJson = await sRes.json();
        if (sJson.success && sJson.data) {
          const sCountEl = document.getElementById("sb-summary-count");
          if (sCountEl) sCountEl.textContent = sJson.data.length;
        }
      } catch (_) {}

      // Update relations count & table
      await loadStoryBibleRelations();
    }
  } catch (e) {
    showToast("Lỗi nạp Story Bible", "error");
  }
}

async function loadStoryBibleRelations() {
  if (!currentNovelId) return;
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/relations`);
    const json = await res.json();
    if (json.success && json.data) {
      renderStoryBibleRelations(json.data);
    }
  } catch (e) {
    console.warn("Lỗi nạp quan hệ nhân vật:", e);
  }
}

function renderStoryBibleRelations(relations) {
  const tbody = document.getElementById("sb-relations-tbody");
  const countEl = document.getElementById("sb-rel-count");
  if (countEl) countEl.textContent = relations.length;
  if (!tbody) return;

  if (relations.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-dim); padding: 1.5rem;">Chưa có quan hệ nhân vật nào. Bấm <strong>➕ Thêm Quan Hệ Cặp Đôi</strong> để thiết lập!</td></tr>`;
    return;
  }

  tbody.innerHTML = relations.map(r => {
    let pronounsDisplay = "";
    if (r.pronoun_a_to_b || r.pronoun_b_to_a) {
      pronounsDisplay = `<span style="color: #a7f3d0; font-weight: 600;">${escapeHtml(r.char_a)} gọi: <em>"${escapeHtml(r.pronoun_a_to_b || '')}"</em> | ${escapeHtml(r.char_b)} gọi: <em>"${escapeHtml(r.pronoun_b_to_a || '')}"</em></span>`;
    } else {
      pronounsDisplay = `<span style="color: var(--text-dim);">(Mặc định)</span>`;
    }

    return `
      <tr style="border-bottom: 1px solid var(--border-subtle);">
        <td style="padding: 0.6rem 0.8rem; font-weight: 600; color: var(--accent-cyan);">${escapeHtml(r.char_a)}</td>
        <td style="padding: 0.6rem 0.8rem; font-weight: 600; color: var(--accent-cyan);">${escapeHtml(r.char_b)}</td>
        <td style="padding: 0.6rem 0.8rem;"><span class="badge" style="background: rgba(148,163,184,0.12); color: #cbd5e1;">${escapeHtml(r.relation_type || "bạn_học")}</span></td>
        <td style="padding: 0.6rem 0.8rem; font-size: 0.82rem;">${pronounsDisplay}</td>
        <td style="padding: 0.6rem 0.8rem; color: var(--text-secondary); font-size: 0.8rem;">${escapeHtml(r.context_note || "")}</td>
        <td style="padding: 0.6rem 0.8rem; text-align: right;">
          <button onclick="deleteStoryRelation('${r.id}')" class="btn btn-secondary btn-sm" style="padding: 0.15rem 0.45rem; font-size: 0.72rem; color: var(--accent-rose);">Xóa</button>
        </td>
      </tr>
    `;
  }).join("");
}

function showAddRelationRow() {
  const box = document.getElementById("sb-add-relation-box");
  if (box) box.style.display = box.style.display === "none" ? "block" : "none";
}

async function saveNewRelation() {
  const char1 = document.getElementById("new-rel-char1").value.trim();
  const char2 = document.getElementById("new-rel-char2").value.trim();
  const relType = document.getElementById("new-rel-type").value.trim() || "bạn_bè";
  const aToB = document.getElementById("new-rel-a-to-b").value.trim();
  const bToA = document.getElementById("new-rel-b-to-a").value.trim();
  const note = document.getElementById("new-rel-note").value.trim();

  if (!char1 || !char2) {
    showToast("Vui lòng nhập tên của cả 2 nhân vật", "error");
    return;
  }

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/relation`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        char_a: char1,
        char_b: char2,
        relation_type: relType,
        pronoun_a_to_b: aToB,
        pronoun_b_to_a: bToA,
        context_note: note
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast(`Đã thêm quan hệ ${char1} ↔ ${char2}`, "success");
      document.getElementById("new-rel-char1").value = "";
      document.getElementById("new-rel-char2").value = "";
      document.getElementById("new-rel-type").value = "";
      document.getElementById("new-rel-a-to-b").value = "";
      document.getElementById("new-rel-b-to-a").value = "";
      document.getElementById("new-rel-note").value = "";
      showAddRelationRow();
      await loadStoryBibleRelations();
    }
  } catch (e) {
    showToast("Lỗi khi thêm quan hệ nhân vật", "error");
  }
}

async function deleteStoryRelation(relId) {
  if (!confirm("Bạn có chắc muốn xóa quan hệ này?")) return;
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/relation/${relId}`, {
      method: "DELETE"
    });
    const json = await res.json();
    if (json.success) {
      showToast("Đã xóa quan hệ nhân vật", "success");
      await loadStoryBibleRelations();
    }
  } catch (e) {
    showToast("Lỗi khi xóa quan hệ", "error");
  }
}

function renderStoryBibleCharacters(characters) {
  const tbody = document.getElementById("sb-characters-tbody");
  const countEl = document.getElementById("sb-char-count");
  if (countEl) countEl.textContent = characters.length;
  if (!tbody) return;

  if (characters.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-dim); padding: 1.5rem;">Chưa có nhân vật nào. Hãy nhấn <strong>🔍 Tự Động Quét Lại</strong> để quét nhanh từ truyện!</td></tr>`;
    return;
  }

  tbody.innerHTML = characters.map(c => {
    let genderBadge = `<span class="badge" style="background: rgba(148,163,184,0.15); color: #94a3b8;">Chưa rõ</span>`;
    if (c.gender === 'female') {
      genderBadge = `<span class="badge" style="background: rgba(244,63,94,0.15); color: #fda4af;">♀ Nữ</span>`;
    } else if (c.gender === 'male') {
      genderBadge = `<span class="badge" style="background: rgba(56,189,248,0.15); color: #7dd3fc;">♂ Nam</span>`;
    }

    return `
      <tr style="border-bottom: 1px solid var(--border-subtle);">
        <td style="padding: 0.6rem 0.8rem; font-weight: 600;">${escapeHtml(c.name)}</td>
        <td style="padding: 0.6rem 0.8rem;">${genderBadge}</td>
        <td style="padding: 0.6rem 0.8rem; color: var(--accent-cyan);">${escapeHtml(c.pronoun_other || "cậu")}</td>
        <td style="padding: 0.6rem 0.8rem; color: var(--text-secondary); font-size: 0.8rem;">${escapeHtml(c.notes || "")}</td>
        <td style="padding: 0.6rem 0.8rem; text-align: right;">
          <button onclick="deleteStoryCharacter('${c.id}')" class="btn btn-secondary btn-sm" style="padding: 0.15rem 0.45rem; font-size: 0.72rem; color: var(--accent-rose);">Xóa</button>
        </td>
      </tr>
    `;
  }).join("");
}

function showAddCharRow() {
  const box = document.getElementById("sb-add-char-box");
  if (box) box.style.display = box.style.display === "none" ? "block" : "none";
}

async function saveNewCharacter() {
  const name = document.getElementById("new-char-name").value.trim();
  const gender = document.getElementById("new-char-gender").value;
  const pronoun = document.getElementById("new-char-pronoun").value.trim() || (gender === "female" ? "cậu" : "cậu");
  const notes = document.getElementById("new-char-notes").value.trim();

  if (!name) {
    showToast("Vui lòng nhập tên nhân vật", "error");
    return;
  }

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/character`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: name,
        gender: gender,
        pronoun_other: pronoun,
        notes: notes
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast(`Đã thêm nhân vật ${name}`, "success");
      document.getElementById("new-char-name").value = "";
      document.getElementById("new-char-notes").value = "";
      showAddCharRow();
      await loadStoryBibleData();
    }
  } catch (e) {
    showToast("Lỗi khi thêm nhân vật", "error");
  }
}

async function deleteStoryCharacter(charId) {
  if (!confirm("Bạn có chắc muốn xóa nhân vật này khỏi Story Bible?")) return;
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/character/${charId}`, {
      method: "DELETE"
    });
    const json = await res.json();
    if (json.success) {
      showToast("Đã xóa nhân vật", "success");
      await loadStoryBibleData();
    }
  } catch (e) {
    showToast("Lỗi khi xóa nhân vật", "error");
  }
}

async function triggerAutoScanStoryBible() {
  const btn = document.getElementById("btn-scan-sb");
  if (btn) {
    btn.textContent = "⏳ Đang quét...";
    btn.disabled = true;
  }
  showToast("🔍 Đang phân tích các chương để phát hiện nhân vật và đại từ xưng hô...");
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/scan`, {
      method: "POST"
    });
    const json = await res.json();
    if (json.success) {
      const discovered = json.data.discovered_characters || [];
      showToast(`✓ Đã phát hiện ${discovered.length} nhân vật và cập nhật bối cảnh thành công!`, "success");
      await loadStoryBibleData();
    }
  } catch (e) {
    showToast("Lỗi khi quét Story Bible", "error");
  } finally {
    if (btn) {
      btn.textContent = "🔍 Tự Động Quét Lại";
      btn.disabled = false;
    }
  }
}

async function triggerAiEnrichStoryBible() {
  const btn = document.getElementById("btn-ai-enrich-sb");
  if (btn) {
    btn.textContent = "⏳ AI đang phân tích...";
    btn.disabled = true;
  }
  showToast("🤖 Đang dùng AI LLM trích xuất nhân vật & thuật ngữ (hỗ trợ Tiếng Nhật, Trung, Anh)...");
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/ai-enrich`, {
      method: "POST"
    });
    const json = await res.json();
    if (json.success) {
      const d = json.data || {};
      const charsCount = (d.discovered_characters || []).length;
      const gloCount = d.added_glossary || 0;
      showToast(`✓ Hoàn tất: ${charsCount} nhân vật & ${gloCount} thuật ngữ mới!`, "success");
      await loadStoryBibleData();
    }
  } catch (e) {
    showToast("Lỗi khi chạy AI Story Bible", "error");
  } finally {
    if (btn) {
      btn.textContent = "🤖 AI Quét Sâu (JA/ZH/EN)";
      btn.disabled = false;
    }
  }
}

async function saveSelectionAsStyleExemplar() {
  if (!currentNovelId) return;
  const textarea = document.getElementById("right-translated-text");
  if (!textarea) return;

  let excerpt = "";
  const start = textarea.selectionStart || 0;
  const end = textarea.selectionEnd || 0;
  if (end > start) {
    excerpt = textarea.value.slice(start, end).trim();
  }
  if (!excerpt) {
    excerpt = textarea.value.split("\n\n").find(p => p.trim().length > 20) || "";
  }
  if (!excerpt || excerpt.trim().length < 15) {
    showToast("Vui lòng chọn hoặc có ít nhất 1 đoạn bản dịch (>15 ký tự) để lưu làm Văn Mẫu AI", "error");
    return;
  }

  const genre = document.getElementById("sb-genre-select")?.value || currentStoryBibleData?.genre || "lightnovel";
  const btn = document.getElementById("btn-save-style-exemplar");
  if (btn) btn.disabled = true;

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/style-exemplar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scene_tone: `${genre}_custom`,
        archetype_tags: `${genre},user_edited`,
        keywords: excerpt.slice(0, 60),
        literal_draft_vi: excerpt.slice(0, 400),
        literary_master_vi: excerpt.slice(0, 600),
        rhythm_notes: "Lưu từ bản biên tập trong Reader Studio"
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast("✨ Đã lưu đoạn văn vào Ngân hàng Văn Mẫu AI (Style Exemplar)!", "success");
    } else {
      showToast(json.message || "Không thể lưu văn mẫu", "error");
    }
  } catch (e) {
    showToast("Lỗi kết nối khi lưu văn mẫu", "error");
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function saveStoryBibleSettings() {
  const genre = document.getElementById("sb-genre-select").value;
  const pronouns = document.getElementById("sb-pronouns-input").value.trim();
  const world = document.getElementById("sb-world-setting-input").value.trim();

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/story-bible/settings`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        genre: genre,
        default_pronoun_pair: pronouns,
        world_setting: world
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast("✓ Đã lưu cấu hình Story Bible", "success");
      closeStoryBibleModal();
    }
  } catch (e) {
    showToast("Lỗi khi lưu cấu hình Story Bible", "error");
  }
}

// ---------------- ROLLING NARRATIVE MEMORY & DB MAINTENANCE ----------------

function switchStoryBibleTab(tab) {
  const charPanel = document.getElementById("sb-panel-characters");
  const relPanel = document.getElementById("sb-panel-relations");
  const memPanel = document.getElementById("sb-panel-memory");
  const charBtn = document.getElementById("sb-tab-characters-btn");
  const relBtn = document.getElementById("sb-tab-relations-btn");
  const memBtn = document.getElementById("sb-tab-memory-btn");

  // Reset panels
  if (charPanel) charPanel.style.display = "none";
  if (relPanel) relPanel.style.display = "none";
  if (memPanel) memPanel.style.display = "none";

  // Reset buttons
  [charBtn, relBtn, memBtn].forEach(b => {
    if (b) {
      b.classList.remove("btn-primary");
      b.classList.add("btn-secondary");
    }
  });

  if (tab === "characters") {
    if (charPanel) charPanel.style.display = "block";
    if (charBtn) { charBtn.classList.add("btn-primary"); charBtn.classList.remove("btn-secondary"); }
  } else if (tab === "relations") {
    if (relPanel) relPanel.style.display = "block";
    if (relBtn) { relBtn.classList.add("btn-primary"); relBtn.classList.remove("btn-secondary"); }
    loadStoryBibleRelations();
  } else if (tab === "memory") {
    if (memPanel) memPanel.style.display = "block";
    if (memBtn) { memBtn.classList.add("btn-primary"); memBtn.classList.remove("btn-secondary"); }
    loadChapterSummaries();
  }
}

async function loadChapterSummaries() {
  if (!currentNovelId) return;
  const container = document.getElementById("sb-summaries-container");
  const countEl = document.getElementById("sb-summary-count");
  if (!container) return;

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/summaries`);
    const json = await res.json();
    if (json.success && json.data) {
      const summaries = json.data;
      if (countEl) countEl.textContent = summaries.length;

      if (summaries.length === 0) {
        container.innerHTML = `<div style="text-align: center; color: var(--text-dim); padding: 2rem;">Chưa có tóm tắt chương nào. Nhấn <strong>⚡ Quét Tóm Tắt Còn Thiếu</strong> để tạo ngay!</div>`;
        return;
      }

      container.innerHTML = summaries.map(s => `
        <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 0.75rem 0.9rem;">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.3rem;">
            <strong style="color: var(--accent-cyan); font-size: 0.9rem;">
              Chương ${s.chapter_index}: ${escapeHtml(s.translated_title || s.title || "")}
            </strong>
            ${s.active_characters ? `<span class="badge" style="font-size: 0.7rem;">👥 ${escapeHtml(s.active_characters)}</span>` : ""}
          </div>
          <p style="margin: 0; font-size: 0.85rem; color: var(--text-secondary); line-height: 1.5;">
            ${escapeHtml(s.summary_text)}
          </p>
        </div>
      `).join("");
    }
  } catch (e) {
    showToast("Lỗi nạp danh sách tóm tắt", "error");
  }
}

async function populateMissingSummaries() {
  if (!currentNovelId) return;
  const btn = document.getElementById("btn-populate-summaries");
  if (btn) { btn.textContent = "⏳ Đang tạo..."; btn.disabled = true; }
  showToast("⚡ Đang quét và sinh tóm tắt mạch truyện cho các chương đã hoàn thành...");
  try {
    const res = await fetch(`/api/novels/${currentNovelId}/summaries/populate`, { method: "POST" });
    const json = await res.json();
    if (json.success) {
      showToast(json.message || "Đã sinh tóm tắt thành công", "success");
      await loadChapterSummaries();
    }
  } catch (e) {
    showToast("Lỗi sinh tóm tắt", "error");
  } finally {
    if (btn) { btn.textContent = "⚡ Quét Tóm Tắt Còn Thiếu"; btn.disabled = false; }
  }
}

async function triggerOptimizeDatabase() {
  showToast("🧹 Đang thực hiện dọn dẹp phân mảnh & thu hồi dung lượng đĩa SQLite...");
  try {
    const res = await fetch("/api/novels/optimize-db", { method: "POST" });
    const json = await res.json();
    if (json.success) {
      showToast(`✓ Đã tối ưu hóa! Kích thước database SQLite hiện tại: ${json.db_size_mb} MB (Zero-Bloat)`, "success");
    }
  } catch (e) {
    showToast("Lỗi tối ưu hóa database", "error");
  }
}

// ---------------- OCR MODAL & CLIPBOARD LOGIC ----------------
let ocrPasteListener = null;

function openOcrModal() {
  const modal = document.getElementById("modal-ocr");
  if (!modal) return;
  modal.style.display = "flex";

  const resultContainer = document.getElementById("ocr-result-container");
  if (resultContainer) resultContainer.style.display = "none";
  const extractedTextarea = document.getElementById("ocr-extracted-text");
  if (extractedTextarea) extractedTextarea.value = "";

  if (!ocrPasteListener) {
    ocrPasteListener = (e) => {
      const items = (e.clipboardData || (e.originalEvent && e.originalEvent.clipboardData))?.items;
      if (!items) return;
      for (const item of items) {
        if (item.type && item.type.indexOf("image") !== -1) {
          const blob = item.getAsFile();
          handleOcrFileSelect(blob);
          break;
        }
      }
    };
    window.addEventListener("paste", ocrPasteListener);
  }
}

function closeOcrModal() {
  const modal = document.getElementById("modal-ocr");
  if (modal) modal.style.display = "none";
  if (ocrPasteListener) {
    window.removeEventListener("paste", ocrPasteListener);
    ocrPasteListener = null;
  }
}

async function handleOcrFileSelect(file) {
  if (!file) return;
  showToast("🔍 Đang nhận diện chữ qua mô hình thần kinh RapidOCR...", "info");

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/ocr/recognize", {
      method: "POST",
      body: formData
    });
    const json = await res.json();
    if (json.success) {
      const data = json.data;
      showToast(`✓ Đã nhận diện thành công ${data.char_count} ký tự (${data.lang_name})!`, "success");

      const resultContainer = document.getElementById("ocr-result-container");
      const extractedTextarea = document.getElementById("ocr-extracted-text");
      const langBadge = document.getElementById("ocr-lang-badge");

      if (resultContainer) resultContainer.style.display = "block";
      if (extractedTextarea) extractedTextarea.value = data.text;
      if (langBadge) {
        langBadge.textContent = data.lang_name;
        langBadge.title = `Độ tin cậy: ${(data.confidence * 100).toFixed(0)}%`;
      }
    } else {
      showToast(json.detail || "Không nhận diện được ký tự nào", "error");
    }
  } catch (err) {
    showToast("Lỗi kết nối khi gửi ảnh OCR", "error");
  }
}

function applyOcrToLeftPane() {
  const extractedText = document.getElementById("ocr-extracted-text")?.value || "";
  if (!extractedText.trim()) {
    showToast("Không có nội dung văn bản để chèn", "error");
    return;
  }

  const leftPane = document.getElementById("left-pane-content");
  if (leftPane) {
    const paragraphs = extractedText.split("\n\n").filter(p => p.trim());
    leftPane.innerHTML = paragraphs.map((p, idx) => `
      <div class="orig-p" id="p-${idx + 1}">
        <span class="p-num">${idx + 1}</span>
        <div class="p-text">${escapeHtml(p)}</div>
      </div>
    `).join("");

    const wordCount = document.getElementById("orig-word-count");
    if (wordCount) {
      wordCount.textContent = `${extractedText.length} chữ`;
    }

    // Persist OCR original text to backend database for current chapter
    if (currentChapterId) {
      fetch(`/api/novels/chapter/${currentChapterId}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ original_text: extractedText })
      }).then(() => {
        showToast("💾 Đã tự động cập nhật văn bản gốc chương vào cơ sở dữ liệu!", "success");
      }).catch(err => {
        console.error("Lỗi cập nhật original_text:", err);
      });
    }

    showToast("📋 Đã chèn văn bản OCR vào khung nguyên tác!", "success");
    closeOcrModal();
  }
}

// ---------------- QUICK ENGINE MODAL IN READER STUDIO ----------------
let currentEngineSettings = null;

async function updateReaderEnginePill(forceRefresh = false) {
  const label = document.getElementById("engine-status-label");
  const indicator = document.getElementById("engine-status-indicator");
  if (!label || !indicator) return;

  try {
    const json = await fetchSettingsCached(forceRefresh);
    if (json.success && json.data) {
      currentEngineSettings = json.data;
      const gCount = json.data.gemini_count || 0;
      const provider = json.data.active_provider;
      const freeMode = json.data.free_mode !== false;

      if (provider === "free" || (freeMode && gCount === 0 && (json.data.groq_count || 0) === 0 && provider === "gemini")) {
        label.textContent = "🆓 Free Mode AI (Tự động)";
        indicator.style.background = "var(--accent-emerald)";
      } else if (provider === "gemini" && gCount > 0) {
        label.textContent = "✨ Gemini AI (Văn học)";
        indicator.style.background = "var(--accent-cyan)";
      } else if (provider === "deepseek" && json.data.deepseek_api_key && !freeMode) {
        label.textContent = "🔥 DeepSeek AI";
        indicator.style.background = "var(--accent-amber)";
      } else if (provider === "groq" && (json.data.groq_count || 0) > 0) {
        label.textContent = "⚡ Groq Llama 3.3";
        indicator.style.background = "var(--accent-purple)";
      } else if (provider === "ollama") {
        label.textContent = "🖥️ Ollama Local";
        indicator.style.background = "var(--accent-emerald)";
      } else if (provider === "local_slm") {
        label.textContent = "📦 Local GGUF";
        indicator.style.background = "var(--accent-emerald)";
      } else if (provider === "kilo") {
        label.textContent = "⚡ Kilo Free AI";
        indicator.style.background = "var(--accent-cyan)";
      } else if (provider === "ovh") {
        label.textContent = "☁️ OVHcloud Free AI";
        indicator.style.background = "var(--accent-cyan)";
      } else if (provider === "pollinations") {
        label.textContent = "🌟 Pollinations Free AI";
        indicator.style.background = "var(--accent-cyan)";
      } else {
        label.textContent = "🌐 Google Free (Bấm để bật AI)";
        indicator.style.background = "#94a3b8";
      }
    }
  } catch (e) {
    console.error("Lỗi cập nhật engine pill:", e);
  }
}

async function openQuickEngineModal() {
  const modal = document.getElementById("modal-quick-engine");
  if (!modal) return;
  modal.style.display = "flex";

  const keyInput = document.getElementById("quick-gemini-key-input");
  const select = document.getElementById("quick-active-provider-select");
  const modelSelect = document.getElementById("quick-active-model-select");
  const freeCheckbox = document.getElementById("quick-free-mode-checkbox");

  if (select && modelSelect && !select.dataset.boundSync) {
    select.dataset.boundSync = "1";
    select.addEventListener("change", () => {
      syncModelOptions(select.value, modelSelect);
    });
  }

  try {
    const json = await fetchSettingsCached(true);
    if (json.success && json.data) {
      currentEngineSettings = json.data;
      if (keyInput) keyInput.value = json.data.gemini_api_keys || "";
      const prov = json.data.active_provider || "free";
      if (select) select.value = prov;
      if (modelSelect) syncModelOptions(prov, modelSelect, json.data.active_model || null);
      if (freeCheckbox) freeCheckbox.checked = json.data.free_mode !== false;
    }
  } catch (e) {
    console.error(e);
  }
}

function closeQuickEngineModal() {
  const modal = document.getElementById("modal-quick-engine");
  if (modal) modal.style.display = "none";
}

async function saveQuickEngineSettings() {
  const keyInput = document.getElementById("quick-gemini-key-input");
  const select = document.getElementById("quick-active-provider-select");
  const modelSelect = document.getElementById("quick-active-model-select");
  const freeCheckbox = document.getElementById("quick-free-mode-checkbox");

  const geminiKey = keyInput ? keyInput.value.trim() : "";
  const provider = select ? select.value : "free";
  const freeMode = freeCheckbox ? freeCheckbox.checked : true;
  const fallbackModel = (PROVIDER_MODELS[provider] && PROVIDER_MODELS[provider][0][0]) || "gemini-2.5-flash";
  const chosenModel = modelSelect && modelSelect.value ? modelSelect.value : fallbackModel;

  try {
    const res = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        gemini_api_keys: geminiKey,
        free_mode: freeMode,
        active_provider: provider,
        active_model: chosenModel
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast("💾 Đã kích hoạt cấu hình AI Engine thành công!", "success");
      closeQuickEngineModal();
      await fetchSettingsCached(true);
      await updateReaderEnginePill(false);
      updateGlobalKeyStatus(false);
    } else {
      showToast("Không thể lưu cấu hình", "error");
    }
  } catch (e) {
    showToast("Lỗi kết nối khi lưu cấu hình", "error");
  }
}

// Helpers
function escapeHtml(str) {
  if (!str) return "";
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#039;");
}
function escapeJs(str) {
  if (!str) return "";
  return String(str).replace(/'/g, "\\'").replace(/"/g, '\\"');
}

// Global Document Initializer
document.addEventListener("DOMContentLoaded", () => {
  updateGlobalKeyStatus();
  initUpload();
  loadNovels();
  initReader();
  initGlossaryPage();
  initSettingsPage();
});
