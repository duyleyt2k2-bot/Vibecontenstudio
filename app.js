(() => {
  const STORAGE_STATE = "vibe_studio_clean_state_v12";
  const $ = (s) => document.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function loadJSON(key, fb) {
    try { const r = localStorage.getItem(key); return r ? JSON.parse(r) : fb; }
    catch { return fb; }
  }
  function saveJSON(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch {}
  }

  const DATA = window.VIBE_DATA || {};
  const niches = Array.isArray(DATA.niches) ? DATA.niches : [];
  const styles = Array.isArray(DATA.videoVisualStyles) ? DATA.videoVisualStyles : [];
  const voices = Array.isArray(DATA.viralVoices) ? DATA.viralVoices : [];

  const saved = loadJSON(STORAGE_STATE, {});
  const state = {
    step: 1,
    nicheId: saved.nicheId || niches[0]?.id || "us-15",
    visualStyle: saved.visualStyle || "blockframe_3d",
    voice: saved.voice || "en-US-BrianNeural",
    renderMode: saved.renderMode || "full",
    aiStatus: { configured: false, provider: "gemini", model: "gemini-2.5-flash", maskedKey: "" },
    plan: saved.plan || {
      aiPowered: false,
      provider: "sample",
      model: "sample",
      title: "Why Focus Disappears",
      summaryVi: "Kịch bản mẫu sẵn — hãy nhập chủ đề ở Bước 1 để AI viết kịch bản gốc bằng API Key của bạn.",
      hashtags: ["#tiktokus", "#storytime", "#facts"],
      scenes: [
        { type: "focal", label: "01 · 3-SEC HOOK", dur: 8, title: "STOP SCROLLING FOR 60 SECONDS", spoken: "Stop scrolling right now because the quiet habit draining your energy every morning hides in plain sight.", action: "scroll_phone", pose: "shock", cameraShot: "hero" },
        { type: "context", label: "02 · HIDDEN TRAP", dur: 14, title: "THE TRAP MOST PEOPLE MISS", spoken: "Most people blame weak willpower, yet your brain is reacting to a carefully engineered reward loop designed to keep your thumb moving.", action: "brain_trap", pose: "talk", cameraShot: "closeup" },
        { type: "chart", label: "03 · PROOF & CONTRAST", dur: 15, title: "OLD WAY VS NEW SYSTEM", chartLabelA: "Autopilot", chartValA: 24, chartLabelB: "Intentional", chartValB: 91, spoken: "Compare the gap. Starting your morning reactively leaves barely twenty-four percent deep focus, while protecting the first thirty minutes pushes clarity above ninety percent.", action: "versus_battle", pose: "talk", cameraShot: "wide" },
        { type: "steps", label: "04 · 3 CLEAR STEPS", dur: 18, title: "3 MOVES TO TRY TODAY", steps: ["Keep phone out of bedroom", "Finish one quiet task first", "Track 7 straight days"], spoken: "Try these three simple moves. Step one: charge your phone outside the bedroom. Step two: finish one quiet priority before opening any feed. Step three: track your focus for seven straight days.", action: "steps_climb", pose: "talk", cameraShot: "track" },
        { type: "verdict", label: "05 · SAVE & QUESTION", dur: 11, title: "SAVE THIS BEFORE TONIGHT", spoken: "Save this breakdown before tonight so you remember step two tomorrow, and tell me in the comments which habit is hardest to break.", action: "save_celebrate", pose: "happy", cameraShot: "closeup" }
      ]
    },
    meta: saved.meta || {
      title: "Why Focus Disappears",
      sourceCredit: "@vibestudio.us",
      visualStyle: saved.visualStyle || "blockframe_3d",
      thumbProxy: ""
    }
  };

  const sourceVideo = $("#source-video");
  const engine = new window.VibeStudioEngine($("#studio-canvas"), sourceVideo);
  let lastExportUrl = "";
  let rendering = false;

  function toast(msg) {
    const el = $("#toast");
    if (!el) return;
    el.textContent = msg;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.textContent = ""; }, 4200);
  }

  function isLocalServer() {
    return location.protocol === "http:" || location.protocol === "https:";
  }

  async function apiJson(url, opts = {}) {
    const resp = await fetch(url, opts);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.error || `HTTP ${resp.status}`);
      err.data = data;
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function persistState() {
    saveJSON(STORAGE_STATE, {
      nicheId: state.nicheId,
      visualStyle: state.visualStyle,
      voice: state.voice,
      renderMode: state.renderMode,
      plan: state.plan,
      meta: state.meta
    });
  }

  // ======================================================
  // STEPPER NAVIGATION (CHỈ 3 BƯỚC RÕ RÀNG: 1 -> 2 -> 3)
  // ======================================================
  function goToStep(stepNum) {
    state.step = Number(stepNum) || 1;
    engine.stop();
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
    const target = $(`#step-${state.step}`);
    if (target) target.classList.add("active");

    document.querySelectorAll("#main-stepper .step-pill").forEach((btn) => {
      const n = Number(btn.dataset.step);
      btn.classList.toggle("active", n === state.step);
      btn.classList.toggle("done", n < state.step);
    });

    if (state.step === 2) {
      renderSceneEditors();
      drawPreviewFrame();
    }
  }

  $("#main-stepper").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-step]");
    if (btn) goToStep(Number(btn.dataset.step));
  });

  // ======================================================
  // AI API KEY SETTINGS MODAL (GEMINI / OPENAI)
  // ======================================================
  function renderAiStatusBadge() {
    const dot = $("#ai-status-dot");
    const txt = $("#ai-status-text");
    const st = state.aiStatus;
    if (st.configured) {
      dot.className = "status-dot ok";
      txt.textContent = `AI: ${st.provider === "openai" ? "OpenAI" : "Gemini"} (${st.maskedKey})`;
    } else {
      dot.className = "status-dot warn";
      txt.textContent = "Cài đặt API Key";
    }
  }

  async function refreshAiStatus() {
    if (!isLocalServer()) return;
    try {
      const data = await apiJson("/api/ai/status");
      state.aiStatus = data;
      renderAiStatusBadge();
    } catch {}
  }

  function openAiModal(notice = "") {
    $("#ai-provider-select").value = state.aiStatus.provider || "gemini";
    $("#ai-model-input").value = state.aiStatus.model || "";
    $("#ai-key-input").value = "";
    $("#ai-masked-hint").textContent = state.aiStatus.maskedKey
      ? `(Đang lưu: ${state.aiStatus.maskedKey} — để trống nếu giữ nguyên)`
      : "(Chưa lưu Key nào)";
    $("#ai-modal-msg").innerHTML = notice ? `<span style="color:var(--amber)">${esc(notice)}</span>` : "";
    $("#ai-modal").classList.remove("hidden");
  }

  function closeAiModal() {
    $("#ai-modal").classList.add("hidden");
  }

  $("#btn-open-ai-modal").addEventListener("click", () => openAiModal());
  $("#btn-close-ai-modal").addEventListener("click", closeAiModal);
  $("#ai-modal").addEventListener("click", (e) => {
    if (e.target === $("#ai-modal")) closeAiModal();
  });

  $("#btn-save-ai").addEventListener("click", async () => {
    const provider = $("#ai-provider-select").value;
    const apiKey = $("#ai-key-input").value.trim();
    const model = $("#ai-model-input").value.trim();
    const msg = $("#ai-modal-msg");
    msg.innerHTML = `<span class="muted">Đang lưu vào file .env cục bộ...</span>`;
    try {
      const data = await apiJson("/api/ai/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, apiKey, model })
      });
      state.aiStatus = data;
      renderAiStatusBadge();
      $("#ai-key-input").value = "";
      msg.innerHTML = data.configured
        ? `<span style="color:var(--green)">✓ Đã lưu API Key an toàn (${esc(data.provider)} · ${esc(data.maskedKey)})!</span>`
        : `<span style="color:var(--amber)">Đã lưu cấu hình nhưng chưa có API Key.</span>`;
      toast("✓ Đã lưu cài đặt API Key!");
    } catch (err) {
      msg.innerHTML = `<span style="color:var(--red)">Lỗi: ${esc(err.message)}</span>`;
    }
  });

  $("#btn-test-ai").addEventListener("click", async () => {
    const provider = $("#ai-provider-select").value;
    const apiKey = $("#ai-key-input").value.trim();
    const model = $("#ai-model-input").value.trim();
    const msg = $("#ai-modal-msg");
    msg.innerHTML = `<span class="muted">⏳ Đang gọi thử tới ${esc(provider.toUpperCase())}...</span>`;
    try {
      const r = await apiJson("/api/ai/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, apiKey, model })
      });
      msg.innerHTML = `<span style="color:var(--green)">✅ Kết nối thành công tới <b>${esc(r.provider)} / ${esc(r.model)}</b>! Bấm "Lưu API Key" để dùng ngay.</span>`;
    } catch (err) {
      msg.innerHTML = `<span style="color:var(--red)">❌ ${esc(err.message)}</span>`;
    }
  });

  $("#btn-clear-ai").addEventListener("click", async () => {
    const provider = $("#ai-provider-select").value;
    try {
      const data = await apiJson("/api/ai/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "clear", provider })
      });
      state.aiStatus = data;
      renderAiStatusBadge();
      $("#ai-masked-hint").textContent = "(Đã xóa Key)";
      $("#ai-modal-msg").innerHTML = `<span class="muted">Đã xóa API Key của ${esc(provider)}.</span>`;
    } catch (err) {
      toast("Lỗi xóa Key: " + err.message);
    }
  });

  // ======================================================
  // STEP 1: NICHE PICKER, CSV EXPORT (UTF-8 BOM) & AI SCRIPT GENERATION
  // ======================================================
  function initSelectors() {
    const nSel = $("#niche-select");
    nSel.innerHTML = niches.map((n) => `<option value="${esc(n.id)}">${esc(n.name)}</option>`).join("");
    nSel.value = state.nicheId;

    const sSel = $("#visual-style-select");
    sSel.innerHTML = styles.map((s) => `<option value="${esc(s.id)}">${s.icon} ${esc(s.name)}</option>`).join("");
    sSel.value = state.visualStyle;

    const vSel = $("#voice-select");
    vSel.innerHTML = voices.map((v) => `<option value="${esc(v.id)}">${esc(v.name)}</option>`).join("");
    vSel.value = state.voice;

    $("#render-mode").value = state.renderMode;
    syncNicheHint();
  }

  function syncNicheHint(applyPreset = false) {
    const n = niches.find((x) => x.id === state.nicheId) || niches[0];
    if (!n) return;
    $("#niche-hint").textContent = `RPM Mỹ: ${n.rpmUS} · ${n.audiencePain}`;

    const bank = DATA.nicheContentBanks?.[n.id];
    const subWrap = $("#quick-subtopics");
    if (subWrap && bank?.subTopics?.length) {
      subWrap.innerHTML = bank.subTopics.slice(0, 4).map((t) =>
        `<button type="button" class="btn ghost tiny" data-pick-topic="${esc(t)}">💡 ${esc(t)}</button>`
      ).join("");
    }

    if (applyPreset) {
      const preset = DATA.nicheStudioPresets?.[n.id];
      if (preset?.visualStyle) {
        state.visualStyle = preset.visualStyle;
        $("#visual-style-select").value = state.visualStyle;
        state.meta.visualStyle = state.visualStyle;
      }
      if (preset?.voice) {
        state.voice = preset.voice;
        $("#voice-select").value = state.voice;
      }
      persistState();
    }
  }

  $("#niche-select").addEventListener("change", () => {
    state.nicheId = $("#niche-select").value;
    syncNicheHint(true);
  });

  $("#quick-subtopics").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-pick-topic]");
    if (!btn) return;
    $("#topic-or-url").value = btn.dataset.pickTopic;
    toast("✓ Đã điền chủ đề gợi ý!");
  });

  // UTF-8 BOM CSV export (tuân thủ nội quy dự án)
  $("#btn-export-csv").addEventListener("click", () => {
    const headers = ["ID", "Ten Ngach", "Nhom", "Canh Tranh", "RPM US", "Tim Kiem/Thang", "Tu Khoa YouTube"];
    const csvCell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = [
      headers.join(","),
      ...niches.map((n) => [n.id, n.name, n.category, n.competition, n.rpmUS, n.monthlySearchesUS, n.youtubeSearchQuery].map(csvCell).join(","))
    ];
    const blob = new Blob(["\uFEFF" + rows.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "vibe-15-us-niches.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    toast("✓ Đã xuất danh sách 15 ngách ra CSV chuẩn UTF-8 BOM!");
  });

  async function runGenerateScript(allowFallback = false) {
    if (!isLocalServer()) return toast("Hãy mở ứng dụng qua Vibe-Content-Studio.vbs hoặc start-studio.bat!");
    const n = niches.find((x) => x.id === state.nicheId) || niches[0];
    const topicOrUrl = $("#topic-or-url").value.trim() || n?.youtubeSearchQuery || n?.name || "";
    const competitorScript = $("#competitor-script-input").value.trim();

    const btn = $("#btn-generate-script");
    const statusBox = $("#step1-status");
    btn.disabled = true;
    btn.textContent = allowFallback ? "⏳ Đang tạo bản mẫu..." : "⏳ AI đang đọc nội dung & viết kịch bản gốc (+7%)...";
    statusBox.className = "score-box warn";
    statusBox.textContent = allowFallback
      ? "Đang chuẩn bị kịch bản mẫu để bạn test thử luồng dựng video..."
      : "Đang kết nối tới AI bằng API Key của bạn (tự đọc phụ đề YouTube nếu bạn dán link)...";

    try {
      const data = await apiJson("/api/ai/generate-script", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nicheName: n?.name || "",
          topicOrUrl,
          competitorScript,
          visualStyle: state.visualStyle,
          allowFallback
        })
      });

      state.plan = {
        aiPowered: Boolean(data.aiPowered),
        provider: data.provider || "demo",
        model: data.model || "demo",
        title: data.title || topicOrUrl,
        summaryVi: data.summaryVi || "",
        hookReasonVi: data.hookReasonVi || "",
        hashtags: data.hashtags || ["#tiktokus", "#storytime"],
        yourWords: data.yourWords || 170,
        totalSec: data.totalSec || 66,
        scenes: data.scenes || []
      };
      state.meta = {
        ...(data.meta || {}),
        visualStyle: state.visualStyle
      };
      persistState();
      statusBox.className = "hidden";
      goToStep(2);
      toast(data.aiPowered
        ? `✅ AI (${data.provider}/${data.model}) đã viết xong kịch bản gốc ${data.yourWords} từ!`
        : "✓ Đã tạo xong kịch bản mẫu — bạn có thể sửa chữ rồi bấm Tạo Video MP4!");
    } catch (err) {
      statusBox.className = "score-box fail";
      statusBox.textContent = err.message;
      if (err.data?.apiKeyRequired) {
        openAiModal("Bạn chưa nhập API Key! Hãy dán Gemini API Key (miễn phí) hoặc OpenAI Key rồi bấm Lưu.");
      }
    } finally {
      btn.disabled = false;
      btn.textContent = "✨ AI Viết Kịch Bản Gốc (+7%) →";
    }
  }

  $("#btn-generate-script").addEventListener("click", () => runGenerateScript(false));
  $("#btn-demo-offline").addEventListener("click", () => runGenerateScript(true));

  // ======================================================
  // STEP 2: CLEAN SCENE EDITOR & 9:16 LIVE PREVIEW
  // ======================================================
  function renderSceneEditors() {
    const p = state.plan;
    const badge = $("#script-ai-badge");
    badge.textContent = p.aiPowered ? `🤖 AI Thật: ${p.provider} / ${p.model}` : "📋 Bản mẫu Demo";
    badge.className = p.aiPowered ? "pill good" : "pill warn";

    const totalSec = (p.scenes || []).reduce((s, x) => s + (Number(x.dur) || 10), 0);
    $("#duration-pill").textContent = `~${Math.round(totalSec)}s · ${(p.scenes || []).length} cảnh`;
    $("#script-summary-vi").textContent = p.summaryVi || "Chỉnh sửa lời thoại tiếng Anh bên dưới nếu muốn, rồi bấm Tạo Video MP4 Ngay.";

    const poseOptions = [
      ["talk", "🗣 Nói"],
      ["cry", "😢 Khóc / Buồn"],
      ["angry", "😠 Tức giận"],
      ["shock", "😲 Sốc"],
      ["happy", "🎉 Vui"],
      ["phone", "📱 Cầm ĐT"]
    ];
    const list = $("#scene-editor-list");
    list.innerHTML = (p.scenes || []).map((sc, i) => `
      <div class="scene-card-mini">
        <div class="row-between" style="margin:0">
          <strong style="font-size:12.5px;color:var(--accent-2)">${esc(sc.label || `Cảnh ${i + 1}`)} <small class="muted" style="font-weight:400">(~${sc.dur || 10}s)</small></strong>
          <select data-scene-pose="${i}" style="width:auto;margin:0;padding:4px 8px;font-size:12px" title="Lệnh cảm xúc cho nhân vật ở cảnh này">
            ${poseOptions.map(([v, l]) => `<option value="${v}" ${(sc.pose || "talk") === v ? "selected" : ""}>${l}</option>`).join("")}
          </select>
        </div>
        <textarea rows="2" data-scene-spoken="${i}" style="margin:0;font-size:13px">${esc(sc.spoken || sc.body || "")}</textarea>
      </div>
    `).join("");
  }

  $("#scene-editor-list").addEventListener("input", (e) => {
    const ta = e.target.closest("[data-scene-spoken]");
    if (!ta) return;
    const i = Number(ta.dataset.sceneSpoken);
    if (!state.plan.scenes[i]) return;
    state.plan.scenes[i].spoken = ta.value;
    state.plan.scenes[i].body = ta.value.slice(0, 150);
    persistState();
  });

  $("#scene-editor-list").addEventListener("change", (e) => {
    const sel = e.target.closest("[data-scene-pose]");
    if (!sel) return;
    const i = Number(sel.dataset.scenePose);
    if (!state.plan.scenes[i]) return;
    state.plan.scenes[i].pose = sel.value;
    persistState();
    drawPreviewFrame();
  });

  async function syncBrollIfNeeded() {
    if (!isLocalServer()) return;
    try {
      const st = await apiJson(`/api/broll-status?nicheId=${encodeURIComponent(state.nicheId)}`);
      if (st.clips?.length) engine.setBrollClips(st.clips);
    } catch {}
  }

  function drawPreviewFrame() {
    state.meta.visualStyle = state.visualStyle;
    engine.drawStaticFrame(state.plan, state.meta, state.renderMode, true);
  }

  $("#visual-style-select").addEventListener("change", () => {
    state.visualStyle = $("#visual-style-select").value;
    state.meta.visualStyle = state.visualStyle;
    persistState();
    drawPreviewFrame();
  });

  $("#voice-select").addEventListener("change", () => {
    state.voice = $("#voice-select").value;
    persistState();
  });

  $("#render-mode").addEventListener("change", () => {
    state.renderMode = $("#render-mode").value;
    persistState();
    drawPreviewFrame();
  });

  $("#btn-preview-play").addEventListener("click", () => {
    state.meta.visualStyle = state.visualStyle;
    $("#preview-hint").textContent = "▶ Đang chạy xem nháp 9:16...";
    engine.playOrRecord(state.plan, state.meta, {
      renderMode: "fast",
      record: false,
      bgmStyle: "doc-pulse",
      capcutPolish: true,
      onDone: () => { $("#preview-hint").textContent = "Đã chạy xong xem nháp."; }
    });
  });

  $("#btn-preview-stop").addEventListener("click", () => {
    engine.stop();
    drawPreviewFrame();
    $("#preview-hint").textContent = "Đã dừng xem nháp.";
  });

  $("#btn-back-step1").addEventListener("click", () => goToStep(1));

  // ======================================================
  // STEP 3: ONE-CLICK MP4 RENDER WITH REAL PROGRESS %
  // ======================================================
  async function startRenderMp4() {
    if (rendering) return;
    if (!isLocalServer()) return toast("Hãy mở ứng dụng qua Vibe-Content-Studio.vbs hoặc start-studio.bat!");

    rendering = true;
    goToStep(3);
    $("#export-ready-box").classList.add("hidden");
    $("#export-error-box").classList.add("hidden");
    $("#render-bar").style.width = "8%";
    $("#render-pct-pill").textContent = "8%";
    $("#render-status-text").textContent = "⏳ Đang khởi động tạo giọng đọc Mỹ thật và dựng khung hình...";

    const poll = setInterval(async () => {
      try {
        const pd = await apiJson("/api/render-progress");
        if (pd.active && typeof pd.pct === "number") {
          $("#render-bar").style.width = Math.max(8, pd.pct) + "%";
          $("#render-pct-pill").textContent = `${pd.pct}%`;
          if (pd.msg) $("#render-status-text").textContent = `⚡ ${pd.msg}`;
        }
      } catch {}
    }, 450);

    try {
      const n = niches.find((x) => x.id === state.nicheId);
      const brollKeywords = DATA.nicheBrollKeywords?.[state.nicheId] || [];
      const data = await apiJson("/api/render-real-mp4", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nicheId: state.nicheId,
          brollKeywords,
          fallbackQuery: n?.youtubeSearchQuery || "",
          fileName: `VIBE_${state.visualStyle.toUpperCase()}_${Date.now()}.mp4`,
          scenes: state.plan.scenes,
          meta: state.meta,
          voice: state.voice,
          rate: "+4%",
          bgmStyle: "doc-pulse",
          renderMode: state.renderMode,
          visualStyle: state.visualStyle,
          channelHandle: "vibestudio.us"
        })
      });

      const vidResp = await fetch(data.videoUrl);
      const blob = await vidResp.blob();
      if (lastExportUrl) URL.revokeObjectURL(lastExportUrl);
      lastExportUrl = URL.createObjectURL(blob);

      $("#render-bar").style.width = "100%";
      $("#render-pct-pill").textContent = "100%";
      $("#render-status-text").textContent = `✅ Hoàn tất! Video MP4 đã sẵn sàng (${data.durationSec}s · ${data.sizeMB} MB).`;
      $("#exported-video").src = lastExportUrl;
      const dl = $("#btn-download-mp4");
      dl.href = lastExportUrl;
      dl.download = data.fileName || "vibe-video-9x16.mp4";

      $("#export-meta-summary").innerHTML = `
        <strong>🎉 Xuất Video Thành Công!</strong><br>
        Thời lượng: <b>${data.durationSec} giây</b> · Dung lượng: <b>${data.sizeMB} MB</b><br>
        Phong cách: <code>${esc(data.visualStyle)}</code> · Nguồn kịch bản: <b>${state.plan.aiPowered ? esc(`${state.plan.provider}/${state.plan.model}`) : "Bản mẫu"}</b>
      `;
      $("#export-ready-box").classList.remove("hidden");
      toast("✅ Đã xuất xong video MP4!");
    } catch (err) {
      $("#render-pct-pill").textContent = "Lỗi";
      $("#render-status-text").textContent = "Không xuất được video.";
      const eb = $("#export-error-box");
      eb.classList.remove("hidden");
      eb.textContent = "⚠ Lỗi xuất MP4: " + err.message;
    } finally {
      clearInterval(poll);
      rendering = false;
    }
  }

  $("#btn-render-mp4").addEventListener("click", startRenderMp4);
  $("#btn-back-step2").addEventListener("click", () => goToStep(2));
  $("#btn-new-video").addEventListener("click", () => {
    $("#topic-or-url").value = "";
    $("#competitor-script-input").value = "";
    goToStep(1);
  });

  $("#btn-copy-caption").addEventListener("click", async () => {
    const tags = (state.plan.hashtags || ["#tiktokus", "#storytime"]).join(" ");
    const txt = `${state.plan.title || ""}\n\nSave this & tell me your thoughts below!\n\n${tags}`;
    try { await navigator.clipboard.writeText(txt); toast("✓ Đã copy Tiêu đề & Hashtag!"); }
    catch { toast("Đã chuẩn bị Caption!"); }
  });

  async function refreshCustomCharacters() {
    if (!isLocalServer()) return;
    try {
      const data = await apiJson("/api/characters");
      const list = Array.isArray(data.characters) ? data.characters : [];
      const sSel = $("#visual-style-select");
      if (!sSel || !list.length) return;
      for (const ch of list) {
        const badge = ch.videoCount > 0
          ? `${ch.videoCount} clip Muse .mp4`
          : (ch.imageCount > 0 ? `${ch.imageCount} ảnh tự tải` : "thả clip .mp4 / ảnh vào thư mục");
        const existing = sSel.querySelector(`option[value="${CSS.escape(ch.id)}"]`);
        if (existing) {
          existing.textContent = `🎬 ${ch.name} (${badge})`;
        } else {
          const opt = document.createElement("option");
          opt.value = ch.id;
          opt.textContent = `🎬 ${ch.name} (${badge})`;
          sSel.insertBefore(opt, sSel.children[1] || null);
        }
      }
      if (state.visualStyle) sSel.value = state.visualStyle;
    } catch {}
  }

  // Boot
  initSelectors();
  refreshAiStatus();
  refreshCustomCharacters();
  syncBrollIfNeeded();
  goToStep(1);
})();
