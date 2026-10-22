// Tool Dịch - Client JavaScript Engine

// Toast notification helper
function showToast(message, type = "info") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    document.body.appendChild(container);
  }
  const toast = document.createElement("div");
  toast.className = "toast";
  if (type === "success") toast.style.borderLeftColor = "var(--success)";
  if (type === "error") toast.style.borderLeftColor = "var(--danger)";
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(100%)";
    toast.style.transition = "all 0.3s";
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

// ---------------- DASHBOARD LOGIC ----------------
async function loadNovels() {
  const grid = document.getElementById("novels-grid");
  if (!grid) return;

  try {
    const res = await fetch("/api/novels");
    const json = await res.json();
    if (!json.success || !json.data.length) {
      grid.innerHTML = `
        <div style="grid-column: 1/-1; text-align: center; padding: 3rem; color: var(--text-muted);">
          <p style="font-size: 1.1rem; margin-bottom: 0.5rem;">Chưa có bộ truyện nào được tải lên.</p>
          <p style="font-size: 0.9rem;">Hãy kéo thả file TXT hoặc PDF ở trên để bắt đầu dịch!</p>
        </div>
      `;
      return;
    }

    grid.innerHTML = json.data.map(n => {
      const pct = n.total_chapters > 0 ? Math.round((n.completed_chapters / n.total_chapters) * 100) : 0;
      const genreNames = {
        xianxia: "Tiên Hiệp",
        urban: "Đô Thị",
        fantasy: "Tây Phương",
        lightnovel: "Light Novel"
      };
      const langNames = { zh: "Trung", ja: "Nhật", en: "Anh" };

      return `
        <div class="novel-card">
          <div>
            <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 0.5rem;">
              <span class="badge">${genreNames[n.genre] || n.genre}</span>
              <span class="badge">${langNames[n.source_lang] || n.source_lang}</span>
            </div>
            <h3>${n.title}</h3>
            <p style="font-size: 0.85rem; color: var(--text-muted);">Tác giả: ${n.author || 'Chưa rõ'}</p>
          </div>

          <div style="margin-top: 1rem;">
            <div style="display: flex; justify-content: space-between; font-size: 0.8rem; color: var(--text-muted);">
              <span>Tiến độ: ${n.completed_chapters}/${n.total_chapters} chương</span>
              <span>${pct}%</span>
            </div>
            <div class="progress-bar-bg">
              <div class="progress-bar-fill" style="width: ${pct}%"></div>
            </div>

            <div style="display: flex; gap: 0.5rem; margin-top: 1rem; flex-wrap: wrap;">
              <a href="/reader?novel_id=${n.id}" class="btn btn-primary btn-sm" style="flex: 1; justify-content: center;">Đọc & Dịch</a>
              <a href="/glossary?novel_id=${n.id}" class="btn btn-secondary btn-sm" title="Quản lý từ điển">Từ Điển</a>
              <a href="/api/novels/${n.id}/export/epub" class="btn btn-success btn-sm" title="Xuất file EPUB">EPUB</a>
              <button onclick="deleteNovel('${n.id}', '${n.title}')" class="btn btn-danger btn-sm" title="Xóa">✕</button>
            </div>
          </div>
        </div>
      `;
    }).join("");
  } catch (err) {
    console.error(err);
    showToast("Lỗi khi tải danh sách truyện", "error");
  }
}

async function deleteNovel(id, title) {
  if (!confirm(`Bạn có chắc muốn xóa truyện "${title}" cùng toàn bộ bản dịch không?`)) return;
  try {
    const res = await fetch(`/api/novels/${id}`, { method: "DELETE" });
    const json = await res.json();
    if (json.success) {
      showToast("Đã xóa truyện thành công", "success");
      loadNovels();
    }
  } catch (e) {
    showToast("Lỗi khi xóa truyện", "error");
  }
}

function initUpload() {
  const form = document.getElementById("upload-form");
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  if (!form || !dropzone || !fileInput) return;

  dropzone.onclick = () => fileInput.click();

  fileInput.onchange = () => {
    if (fileInput.files.length) {
      document.getElementById("selected-file-name").textContent = `Đã chọn: ${fileInput.files[0].name}`;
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
      document.getElementById("selected-file-name").textContent = `Đã chọn: ${fileInput.files[0].name}`;
    }
  };

  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!fileInput.files.length) {
      showToast("Vui lòng chọn file tiểu thuyết (TXT/PDF)", "error");
      return;
    }

    const btn = document.getElementById("btn-submit-upload");
    btn.disabled = true;
    btn.textContent = "Đang bóc tách chương...";

    const formData = new FormData(form);
    try {
      const res = await fetch("/api/novels/upload", {
        method: "POST",
        body: formData
      });
      const json = await res.json();
      if (json.success) {
        showToast(`Bóc tách thành công ${json.data.total_chapters} chương!`, "success");
        form.reset();
        document.getElementById("selected-file-name").textContent = "";
        loadNovels();
      } else {
        showToast(json.detail || "Lỗi khi tải file", "error");
      }
    } catch (err) {
      showToast("Lỗi kết nối khi tải file", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Nạp Truyện & Phân Tách Chương";
    }
  };
}

// ---------------- READER & SPLIT-VIEW LOGIC ----------------
let currentNovelId = null;
let currentChapterId = null;
let chaptersList = [];
let syncScrollEnabled = true;

async function initReader() {
  const urlParams = new URLSearchParams(window.location.search);
  currentNovelId = urlParams.get("novel_id");
  if (!currentNovelId) return;

  try {
    const res = await fetch(`/api/novels/${currentNovelId}`);
    const json = await res.json();
    if (!json.success) {
      showToast("Không tìm thấy truyện", "error");
      return;
    }

    const novel = json.data;
    document.getElementById("reader-novel-title").textContent = novel.title;
    chaptersList = novel.chapters || [];

    const select = document.getElementById("chapter-select");
    select.innerHTML = chaptersList.map(c => `
      <option value="${c.id}">Chương ${c.chapter_index}: ${c.title} ${c.status === 'completed' ? '✓' : ''}</option>
    `).join("");

    select.onchange = () => loadChapter(select.value);

    // Load first chapter
    if (chaptersList.length) {
      const targetChap = urlParams.get("chapter_id") || chaptersList[0].id;
      select.value = targetChap;
      loadChapter(targetChap);
    }

    // Setup sync scroll
    const leftPane = document.getElementById("left-pane-content");
    const rightPane = document.getElementById("right-pane-content");
    if (leftPane && rightPane) {
      let isSyncingLeft = false;
      let isSyncingRight = false;

      leftPane.onscroll = () => {
        if (!syncScrollEnabled || isSyncingLeft) return;
        isSyncingRight = true;
        const pct = leftPane.scrollTop / (leftPane.scrollHeight - leftPane.clientHeight);
        rightPane.scrollTop = pct * (rightPane.scrollHeight - rightPane.clientHeight);
        setTimeout(() => { isSyncingRight = false; }, 50);
      };

      rightPane.onscroll = () => {
        if (!syncScrollEnabled || isSyncingRight) return;
        isSyncingLeft = true;
        const pct = rightPane.scrollTop / (rightPane.scrollHeight - rightPane.clientHeight);
        leftPane.scrollTop = pct * (leftPane.scrollHeight - leftPane.clientHeight);
        setTimeout(() => { isSyncingLeft = false; }, 50);
      };
    }

    // Setup Quick Glossary Selection Popup
    setupSelectionGlossary();

  } catch (e) {
    console.error(e);
    showToast("Lỗi khởi tạo trình đọc", "error");
  }
}

async function loadChapter(chapterId) {
  currentChapterId = chapterId;
  const leftContent = document.getElementById("left-pane-content");
  const rightTextarea = document.getElementById("right-translated-text");
  const translatedTitleInput = document.getElementById("translated-title-input");

  leftContent.textContent = "Đang tải...";
  rightTextarea.value = "Đang tải...";

  try {
    const res = await fetch(`/api/novels/chapter/${chapterId}`);
    const json = await res.json();
    if (json.success) {
      const chap = json.data;
      leftContent.textContent = chap.original_text;
      rightTextarea.value = chap.translated_text || "";
      translatedTitleInput.value = chap.translated_title || "";

      document.getElementById("chap-status-badge").textContent = chap.status === "completed" ? "Đã dịch" : "Chưa dịch";
      document.getElementById("chap-status-badge").className = chap.status === "completed" ? "badge badge-success" : "badge";
    }
  } catch (err) {
    showToast("Lỗi tải nội dung chương", "error");
  }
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
      showToast("Đã lưu bản dịch!", "success");
      document.getElementById("chap-status-badge").textContent = "Đã dịch";
      document.getElementById("chap-status-badge").className = "badge badge-success";
    }
  } catch (e) {
    showToast("Lỗi lưu chương", "error");
  }
}

async function translateCurrentChapter() {
  if (!currentChapterId) return;
  const btn = document.getElementById("btn-translate-single");
  btn.disabled = true;
  btn.textContent = "AI Đang Dịch...";

  try {
    const res = await fetch(`/api/translate/chapter/${currentChapterId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({})
    });
    const json = await res.json();
    if (json.success) {
      showToast("Dịch chương thành công!", "success");
      loadChapter(currentChapterId);
    } else {
      showToast(json.detail || "Lỗi khi dịch chương", "error");
    }
  } catch (e) {
    showToast("Lỗi mạng khi gọi dịch", "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "⚡ Dịch Chương Này";
  }
}

function prevChapter() {
  const select = document.getElementById("chapter-select");
  if (select.selectedIndex > 0) {
    select.selectedIndex--;
    loadChapter(select.value);
  }
}

function nextChapter() {
  const select = document.getElementById("chapter-select");
  if (select.selectedIndex < select.options.length - 1) {
    select.selectedIndex++;
    loadChapter(select.value);
  }
}

// ---------------- QUICK GLOSSARY FROM SELECTION ----------------
function setupSelectionGlossary() {
  document.addEventListener("mouseup", () => {
    const selection = window.getSelection();
    const text = selection.toString().trim();
    const popup = document.getElementById("glossary-popup-btn");
    if (!popup) return;

    if (text.length > 0 && text.length < 50) {
      popup.style.display = "block";
      popup.onclick = () => openQuickGlossaryModal(text);
    } else {
      setTimeout(() => { popup.style.display = "none"; }, 200);
    }
  });
}

function openQuickGlossaryModal(term) {
  const modal = document.getElementById("quick-glossary-modal");
  if (!modal) return;
  document.getElementById("quick-glossary-orig").value = term;
  document.getElementById("quick-glossary-trans").value = "";
  modal.classList.add("active");
}

async function submitQuickGlossary() {
  const orig = document.getElementById("quick-glossary-orig").value.trim();
  const trans = document.getElementById("quick-glossary-trans").value.trim();
  const category = document.getElementById("quick-glossary-category").value;
  if (!orig || !trans) {
    showToast("Vui lòng điền đủ từ gốc và từ dịch", "error");
    return;
  }

  try {
    const res = await fetch(`/api/novels/${currentNovelId}/glossary`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        original_term: orig,
        translated_term: trans,
        category: category
      })
    });
    const json = await res.json();
    if (json.success) {
      showToast(`Đã lưu "${orig}" -> "${trans}" vào Từ Điển!`, "success");
      document.getElementById("quick-glossary-modal").classList.remove("active");
    }
  } catch (e) {
    showToast("Lỗi lưu từ điển", "error");
  }
}

// ---------------- WEBSOCKET BATCH TRANSLATE ----------------
let ws = null;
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

  const logBox = document.getElementById("batch-logs");
  logBox.innerHTML = "<p>Đang kết nối WebSocket tới máy chủ...</p>";

  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${protocol}//${window.location.host}/ws/translate/${currentNovelId}`);

  ws.onopen = () => {
    logBox.innerHTML += "<p style='color: var(--success);'>Đã kết nối! Bắt đầu dịch...</p>";
    ws.send(JSON.stringify({
      action: "start_batch",
      start_chapter_index: startIdx,
      end_chapter_index: endIdx
    }));
  };

  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.event === "chapter_translating") {
      logBox.innerHTML += `<p>⏳ Đang dịch Chương ${data.chapter_index}: ${data.title} (${data.current}/${data.total})...</p>`;
      document.getElementById("batch-progress-fill").style.width = `${data.percentage}%`;
      logBox.scrollTop = logBox.scrollHeight;
    } else if (data.event === "chapter_done") {
      logBox.innerHTML += `<p style='color: var(--success);'>✓ Hoàn thành Chương ${data.chapter_index}: ${data.translated_title}</p>`;
      document.getElementById("batch-progress-fill").style.width = `${data.percentage}%`;
      logBox.scrollTop = logBox.scrollHeight;
    } else if (data.event === "chapter_error") {
      logBox.innerHTML += `<p style='color: var(--danger);'>✕ Lỗi Chương ${data.chapter_index}: ${data.error}</p>`;
      logBox.scrollTop = logBox.scrollHeight;
    } else if (data.event === "batch_completed") {
      logBox.innerHTML += "<p style='color: var(--accent); font-weight: bold;'>🎉 Đã hoàn thành toàn bộ đợt dịch!</p>";
      showToast("Hoàn thành đợt dịch hàng loạt!", "success");
      loadChapter(currentChapterId);
    }
  };

  ws.onerror = () => {
    logBox.innerHTML += "<p style='color: var(--danger);'>Lỗi kết nối WebSocket.</p>";
  };
}

// ---------------- GLOSSARY PAGE LOGIC ----------------
async function initGlossaryPage() {
  const select = document.getElementById("glossary-novel-select");
  if (!select) return;

  const urlParams = new URLSearchParams(window.location.search);
  const paramNovelId = urlParams.get("novel_id");

  try {
    const res = await fetch("/api/novels");
    const json = await res.json();
    if (!json.success || !json.data.length) return;

    select.innerHTML = json.data.map(n => `
      <option value="${n.id}">${n.title}</option>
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
      tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 2rem;">Chưa có thuật ngữ nào trong từ điển bộ này.</td></tr>`;
      return;
    }

    tbody.innerHTML = json.data.map(item => `
      <tr>
        <td style="font-weight: 600;">${item.original_term}</td>
        <td style="color: var(--accent); font-weight: 600;">${item.translated_term}</td>
        <td><span class="badge">${item.category}</span></td>
        <td style="color: var(--text-muted); font-size: 0.85rem;">${item.notes || '-'}</td>
        <td>
          <button onclick="deleteGlossaryItem('${item.id}', '${novelId}')" class="btn btn-danger btn-sm">Xóa</button>
        </td>
      </tr>
    `).join("");
  } catch (e) {
    showToast("Lỗi tải từ điển", "error");
  }
}

async function deleteGlossaryItem(itemId, novelId) {
  try {
    const res = await fetch(`/api/glossary/${itemId}`, { method: "DELETE" });
    const json = await res.json();
    if (json.success) {
      showToast("Đã xóa mục từ điển", "success");
      loadGlossaryTable(novelId);
    }
  } catch (e) {
    showToast("Lỗi xóa từ điển", "error");
  }
}

// ---------------- SETTINGS LOGIC ----------------
async function initSettingsPage() {
  const form = document.getElementById("settings-form");
  if (!form) return;

  try {
    const res = await fetch("/api/settings");
    const json = await res.json();
    if (json.success) {
      const d = json.data;
      document.getElementById("gemini_api_keys").value = d.gemini_api_keys || "";
      document.getElementById("groq_api_keys").value = d.groq_api_keys || "";
      document.getElementById("deepseek_api_key").value = d.deepseek_api_key || "";
      document.getElementById("ollama_base_url").value = d.ollama_base_url || "";
      document.getElementById("active_provider").value = d.active_provider || "gemini";
      document.getElementById("active_model").value = d.active_model || "gemini-2.5-flash";

      document.getElementById("gemini-count-badge").textContent = `${d.gemini_count} keys đang hoạt động`;
      document.getElementById("groq-count-badge").textContent = `${d.groq_count} keys đang hoạt động`;
    }
  } catch (e) {
    showToast("Lỗi tải cài đặt", "error");
  }

  form.onsubmit = async (e) => {
    e.preventDefault();
    const payload = {
      gemini_api_keys: document.getElementById("gemini_api_keys").value,
      groq_api_keys: document.getElementById("groq_api_keys").value,
      deepseek_api_key: document.getElementById("deepseek_api_key").value,
      ollama_base_url: document.getElementById("ollama_base_url").value,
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
        showToast("Đã lưu toàn bộ cài đặt!", "success");
        initSettingsPage();
      }
    } catch (e) {
      showToast("Lỗi lưu cài đặt", "error");
    }
  };
}

// Auto init on page load
document.addEventListener("DOMContentLoaded", () => {
  initUpload();
  loadNovels();
  initReader();
  initGlossaryPage();
  initSettingsPage();
});
