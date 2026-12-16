(() => {
  const STORAGE_NICHES = "vibe_studio_niches_v4";
  const STORAGE_CHECKS = "vibe_studio_checks_v4";
  const STORAGE_GDRIVE = "vibe_studio_gdrive_v4";
  const STORAGE_ROADMAP = "vibe_studio_roadmap_v5";
  const STORAGE_PLUS7 = "vibe_studio_plus7_v10";

  const $ = (s) => document.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function loadJSON(key, fallback) {
    try { const r = localStorage.getItem(key); return r ? JSON.parse(r) : fallback; }
    catch { return fallback; }
  }
  function saveJSON(key, val) { localStorage.setItem(key, JSON.stringify(val)); }

  // Auto-merge newly added built-in niches (e.g. us-11..us-14 hot character niches) while keeping user's custom niches!
  let niches = (() => {
    const saved = loadJSON(STORAGE_NICHES, null);
    if (!Array.isArray(saved) || !saved.length) return window.VIBE_DATA.niches.slice();
    const existingIds = new Set(saved.map((n) => n.id));
    const merged = saved.slice();
    window.VIBE_DATA.niches.forEach((n) => {
      if (!existingIds.has(n.id)) merged.push(n);
    });
    return merged;
  })();
  let checks = loadJSON(STORAGE_CHECKS, {});
  let gdriveCfg = loadJSON(STORAGE_GDRIVE, { localDriveDir: "", webAppUrl: "" });
  let roadmapState = loadJSON(STORAGE_ROADMAP, {
    channelName: "WorkFlow Audit",
    channelHandle: "workflowaudit.us",
    day: 1,
    followers: 0,
    doneTasks: {}
  });

  const sourceVideo = $("#source-video");
  const engine = new window.VibeStudioEngine($("#studio-canvas"), sourceVideo);
  let lastExportUrl = null;
  let lastExportBlob = null;
  let lastExportInfo = null;
  let sourceVideoUrl = null;
  let voiceUrl = null;
  let lastVoiceBlob = null;
  let lastVoiceDuration = 0;
  let hasVoice = false;
  let voiceDirty = true;
  let lastRadarPayload = null;
  let loopRunning = false;
  let selectedNicheId = niches[0]?.id || "us-01";
  const expandedNiches = new Set();
  let activeBrollClips = [];
  let discoverPlatform = "youtube"; // "youtube" | "tiktok"
  let selectedVisualStyle = localStorage.getItem("vibe_visual_style_v8") || "real-human";
  let plus7Data = loadJSON(STORAGE_PLUS7, null);
  let sentenceStoryboard = (plus7Data?.activeSentences && Array.isArray(plus7Data.activeSentences)) ? plus7Data.activeSentences : [];
  let sbBatchId = plus7Data?.sbBatchId || "";

  // Audience-First high-retention default plan (>= 65s)
  let currentMeta = {
    sourceCredit: "@ProductivityLabUS",
    viewsLabel: "1.4M views",
    title: "AI Workflow Reality Check",
    thumbProxy: "",
    visualStyle: selectedVisualStyle,
    clipStart: 0,
    clipEnd: 5
  };
  let currentPlan = {
    sceneCount: 5,
    totalSec: 66,
    audienceRetentionMode: true,
    reasonForScenes: "Thiết kế 5 cảnh giữ chân khán giả (66s): 0–5s đập thẳng lý do video 1.4M view + lời hứa dạy công thức → mở vòng lặp tò mò → biểu đồ đối lập → 3 bước dễ Lưu (Save) → CTA tranh luận.",
    scenes: [
      { type: "focal", label: "01 · 3-SEC VIRAL HOOK", dur: 6, title: "1.4M VIEWS — HERE'S HOW TO COPY IT", body: "Why did 1.4M Americans watch this? Stay 60s — I'll teach you the exact 3-step formula behind it.", spoken: "Stop scrolling. This single video pulled 1.4 million views, and it was not luck. Give me sixty seconds and I will teach you the exact formula behind it so you can use it yourself." },
      { type: "context", label: "02 · OPEN LOOP & SECRET", dur: 13, title: "MOST PEOPLE MISS THIS IN SECOND 4", body: "Everyone thinks it blew up just for the AI tool. Wrong — the real trick happens in second 4, and step 3 at the end is the real secret.", spoken: "Most people think this blew up just because of the AI tool. Wrong. The real reason viewers could not scroll away happens in the first four seconds, and step three at the end is the one almost nobody talks about." },
      { type: "chart", label: "03 · PROOF & CONTRAST", dur: 18, title: "SURFACE COPY VS REAL FORMULA", chartLabelA: "Blind Surface Copy", chartValA: 24, chartLabelB: "Retention Formula", chartValB: 91, body: "Copying the surface topic gets ~24% watch-through. Pairing a proof hook with an open loop jumps retention to 91%.", spoken: "Look at this gap. Copying the surface topic gets barely twenty-four percent retention. Pairing an instant proof hook with a curiosity loop pushes early watch-through above ninety percent." },
      { type: "steps", label: "04 · STEAL THIS BLUEPRINT", dur: 19, title: "3 STEPS TO DO THIS YOURSELF", steps: ["Open with proof + promise what you will teach in 3 seconds", "Plant an open curiosity loop before giving the answer", "Give 3 clear steps viewers immediately hit Save on"], spoken: "Here is how you use this exact playbook today. Step one: open with proof and promise what you will teach in three seconds. Step two: plant a curiosity loop before giving the answer. Step three: give three clear moves people immediately hit save on." },
      { type: "verdict", label: "05 · SAVE & DEBATE CTA", dur: 10, title: "SAVE THIS BEFORE YOUR NEXT POST", body: "Save this breakdown so you don't lose step 2 — tell me below: did the hook or the chart keep you watching?", spoken: "Hit save before your next post so you do not forget step two. Now tell me honestly in the comments: did the opening hook or the data proof keep you watching longer?" }
    ]
  };

  function toast(msg) {
    const el = $("#toast");
    el.textContent = msg;
    clearTimeout(toast.t);
    toast.t = setTimeout(() => { el.textContent = ""; }, 4500);
  }

  function isLocalServer() {
    return location.protocol === "http:" || location.protocol === "https:";
  }

  function isCapCutPolishOn() {
    return Boolean($("#chk-capcut-polish")?.checked);
  }

  async function parseApiJson(resp) {
    const raw = await resp.text();
    let data = {};
    try { data = raw ? JSON.parse(raw) : {}; }
    catch {
      if (resp.status === 404 || raw.trim() === "Not found") {
        throw new Error("Máy chủ bản cũ vẫn đang chạy trên cổng 3000! Hãy nhấp đúp chạy lại start-studio.bat rồi bấm Ctrl+F5.");
      }
      throw new Error(`Máy chủ trả về phản hồi không hợp lệ (HTTP ${resp.status}): ${raw.slice(0, 80)}`);
    }
    if (!resp.ok) {
      if (resp.status === 402 || data.licenseRequired) {
        if (typeof openLicenseModal === "function") openLicenseModal(true);
      }
      throw new Error(data.error || `Lỗi máy chủ HTTP ${resp.status}`);
    }
    return data;
  }

  function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }

  function appendLoopLog(line) {
    const box = $("#loop-log");
    box.classList.remove("hidden");
    const ts = new Date().toLocaleTimeString("vi-VN");
    box.textContent += `[${ts}] ${line}\n`;
    box.scrollTop = box.scrollHeight;
  }

  // Navigation
  $("#main-tabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (btn) switchTab(btn.dataset.tab);
  });

  function switchTab(id) {
    document.querySelectorAll(".tab[data-tab]").forEach((t) => t.classList.toggle("active", t.dataset.tab === id));
    document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === "panel-" + id));
    if (id === "studio") refreshStudioUI();
    if (id === "roadmap") renderRoadmapPanel();
  }

  $("#btn-toggle-guide").addEventListener("click", () => $("#guide-body").classList.toggle("hidden"));

  // ======================================================
  // GOOGLE DRIVE CONFIG & AUTO-DETECTION
  // ======================================================
  async function initGoogleDriveUI() {
    $("#gdrive-local-dir").value = gdriveCfg.localDriveDir || "";
    $("#gdrive-webapp-url").value = gdriveCfg.webAppUrl || "";

    if (!isLocalServer()) {
      $("#gdrive-detect-pill").textContent = "Mở start-studio.bat để kết nối Drive";
      return;
    }
    try {
      const r = await fetch("/api/gdrive-status");
      const d = await parseApiJson(r);
      if (d.localDriveFound) {
        $("#gdrive-detect-pill").textContent = `✓ Đã thấy Google Drive: ${d.localDrivePath}`;
        $("#gdrive-detect-pill").className = "pill good";
        if (!gdriveCfg.localDriveDir) {
          $("#gdrive-local-dir").value = d.localDrivePath;
          gdriveCfg.localDriveDir = d.localDrivePath;
          saveJSON(STORAGE_GDRIVE, gdriveCfg);
        }
      } else {
        $("#gdrive-detect-pill").textContent = "Chưa thấy ổ G: — có thể dán Apps Script URL";
        $("#gdrive-detect-pill").className = "pill warn";
      }
    } catch (err) {
      $("#gdrive-detect-pill").textContent = "⚠ Cần chạy lại start-studio.bat (server cũ)";
      $("#gdrive-detect-pill").className = "pill bad";
    }
  }

  $("#btn-save-gdrive-cfg").addEventListener("click", () => {
    gdriveCfg = {
      localDriveDir: $("#gdrive-local-dir").value.trim(),
      webAppUrl: $("#gdrive-webapp-url").value.trim()
    };
    saveJSON(STORAGE_GDRIVE, gdriveCfg);
    toast("✓ Đã lưu cấu hình Google Drive vào localStorage.");
  });

  async function uploadPassedVideoToGDrive(fileName) {
    if (!lastExportBlob) return { ok: false, error: "Chưa có video để đẩy." };
    if (!isLocalServer()) return { ok: false, error: "Cần mở qua start-studio.bat (http://localhost:3000)." };

    const videoBase64 = await blobToBase64(lastExportBlob);
    const voiceBase64 = lastVoiceBlob ? await blobToBase64(lastVoiceBlob) : null;
    const resp = await fetch("/api/upload-gdrive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        fileName,
        videoBase64,
        voiceBase64,
        localDriveDir: $("#gdrive-local-dir").value.trim(),
        webAppUrl: $("#gdrive-webapp-url").value.trim(),
        projectJson: { savedAt: new Date().toISOString(), meta: currentMeta, plan: currentPlan, info: lastExportInfo, radar: lastRadarPayload }
      })
    });
    const data = await parseApiJson(resp);

    const statusBox = $("#gdrive-upload-status");
    statusBox.classList.remove("hidden");
    statusBox.innerHTML = `<div class="score-box pass" style="margin:0">
      <strong>☁️ ${esc(data.message)}</strong><br>
      ${data.driveUrl ? `<a href="${esc(data.driveUrl)}" target="_blank" rel="noopener" style="color:var(--green);font-weight:700">Mở video trên Google Drive ↗</a><br>` : ""}
      File lưu cục bộ: <code>${esc(data.localPassedVideo || "")}</code>
    </div>`;
    return data;
  }

  $("#btn-upload-gdrive").addEventListener("click", async () => {
    if (!lastExportBlob || !lastExportInfo) return toast("Chưa có video đã xuất!");
    const ev = evaluateExportedVideo();
    if (ev && (ev.policyScore < 96 || ev.viralScore < 96 || ev.naturalScore < 96)) {
      toast("⚠ Video hiện tại chưa đạt >= 96 cả 3 mục — nên bấm 'Tự Sửa & Chạy Lại Vòng Lặp' trước khi đẩy Drive!");
    }
    const btn = $("#btn-upload-gdrive");
    btn.disabled = true;
    btn.textContent = "⏳ Đang đẩy video lên Google Drive...";
    try {
      const res = await uploadPassedVideoToGDrive(`VIBE_PASSED_${Date.now()}.webm`);
      toast("✓ " + (res.message || "Đã đẩy lên Google Drive!"));
    } catch (err) {
      toast("Lỗi đẩy Drive: " + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "☁️ Đẩy Video Hiện Tại Lên Google Drive";
    }
  });

  // ======================================================
  // STEP 1A: COLLAPSIBLE ACCORDION 10 NICHES
  // ======================================================
  function renderNiches() {
    const q = ($("#niche-search").value || "").trim().toLowerCase();
    const cat = $("#niche-category-filter").value;
    const comp = $("#niche-comp-filter").value;

    const filtered = niches.filter((n) => {
      const t = n.triggers || {};
      const blob = [n.name, n.category, n.audiencePain, n.viralWhy, n.monthlySearchesUS, n.recentViralTrend, t.politics, t.religion, t.celebrity, n.youtubeSearchQuery].join(" ").toLowerCase();
      return (!q || blob.includes(q)) && (!cat || n.category === cat) && (!comp || n.competition === comp);
    });

    $("#niche-stats").innerHTML =
      `<span class="pill">Hiển thị: ${filtered.length} / ${niches.length} ngách</span>` +
      `<span class="pill cat">Bấm mũi tên ▸ để xem chi tiết từng ngách</span>` +
      `<span class="pill good">Bấm "Chọn ngách này" để tự thu gọn &amp; săn video đúng ngách</span>`;

    $("#niche-list").innerHTML = filtered.length
      ? filtered.map((n, idx) => {
          const ytUrl = "https://www.youtube.com/results?search_query=" + encodeURIComponent(n.youtubeSearchQuery);
          const tr = n.triggers || { politics: "Không", religion: "Không", celebrity: "Thấp", brandSafe: "Cao" };
          const isOpen = expandedNiches.has(n.id);
          const isSelected = n.id === selectedNicheId;
          return `<article class="niche-acc ${isOpen ? "open" : ""} ${isSelected ? "selected" : ""}" data-niche-id="${esc(n.id)}">
            <div class="niche-acc-head" data-toggle-acc="${esc(n.id)}">
              <div class="niche-acc-left">
                <span class="acc-arrow" aria-hidden="true">▸</span>
                <div style="min-width:0">
                  <div class="niche-acc-title">${esc(n.name)}</div>
                  <div class="niche-acc-sub">
                    <span class="pill cat" style="padding:2px 8px;font-size:11px">${esc(n.category)}</span>
                    <span class="pill good" style="padding:2px 8px;font-size:11px">${esc(n.rpmUS)}</span>
                    <span class="pill" style="padding:2px 8px;font-size:11px">🔎 ${esc(n.monthlySearchesUS || "~100K/tháng")}</span>
                    <span class="pill warn" style="padding:2px 8px;font-size:11px">${esc(n.recentViralTrend || "Ổn định")}</span>
                  </div>
                </div>
              </div>
              <div class="btn-row" style="flex-shrink:0">
                <button type="button" class="btn tiny ${isSelected ? "success" : "primary"}" data-select-niche="${esc(n.name)}">${isSelected ? "✓ Đang chọn · Săn video ↓" : "Chọn ngách này →"}</button>
              </div>
            </div>

            <div class="niche-acc-body">
              <p class="kv" style="margin-bottom:8px"><b>Nỗi đau tệp Mỹ 18–40:</b> ${esc(n.audiencePain)}</p>
              <div class="viral-box" style="margin-bottom:8px"><b style="color:var(--accent-2)">🔥 Vì sao dễ Viral:</b> ${esc(n.viralWhy || "")}</div>
              <div class="trigger-grid" style="margin-bottom:8px">
                <div class="trigger-chip"><strong>🏛 Chính trị:</strong>${esc(tr.politics)}</div>
                <div class="trigger-chip"><strong>⛪ Tôn giáo:</strong>${esc(tr.religion)}</div>
                <div class="trigger-chip"><strong>🌟 Người nổi tiếng / Hãng lớn:</strong>${esc(tr.celebrity)}</div>
                <div class="trigger-chip"><strong>🛡 An toàn kiếm tiền:</strong>${esc(tr.brandSafe)}</div>
              </div>
              <p class="kv" style="margin-bottom:8px"><b>Định dạng TikTok gốc (&ge;60s):</b> ${esc(n.tiktokFormat)}</p>
              <div id="live-trend-${idx}" class="hidden" style="font-size:12.5px;color:#cfd6eb;background:var(--bg-elev);border:1px solid var(--line);border-radius:9px;padding:8px;margin-bottom:8px"></div>
              <div class="btn-row">
                <a class="btn tiny secondary" href="${ytUrl}" target="_blank" rel="noopener">Mở YouTube ↗</a>
                <button type="button" class="btn tiny ghost" data-live-trend="${idx}" data-query="${esc(n.youtubeSearchQuery)}">📊 Quét từ khóa nóng US</button>
                <button type="button" class="btn tiny success" data-select-niche="${esc(n.name)}">✓ Chốt làm ngách này →</button>
              </div>
            </div>
          </article>`;
        }).join("")
      : `<div class="card">Không tìm thấy ngách phù hợp.</div>`;
  }

  $("#btn-expand-all-niches").addEventListener("click", () => {
    niches.forEach((n) => expandedNiches.add(n.id));
    renderNiches();
  });

  $("#btn-collapse-all-niches").addEventListener("click", () => {
    expandedNiches.clear();
    renderNiches();
  });

  $("#btn-reopen-niches").addEventListener("click", () => {
    $("#step1a-wrapper").classList.remove("hidden");
    $("#active-niche-bar").classList.add("hidden");
    $("#step1a-wrapper").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  $("#niche-search").addEventListener("input", renderNiches);
  $("#niche-category-filter").addEventListener("change", renderNiches);
  $("#niche-comp-filter").addEventListener("change", renderNiches);

  $("#niche-list").addEventListener("click", async (e) => {
    const selBtn = e.target.closest("[data-select-niche]");
    if (selBtn) {
      e.stopPropagation();
      selectActiveNiche(selBtn.dataset.selectNiche, { collapseList: true, autoDiscover: true });
      return;
    }

    const trBtn = e.target.closest("[data-live-trend]");
    if (trBtn) {
      e.stopPropagation();
      const idx = trBtn.dataset.liveTrend;
      const query = trBtn.dataset.query;
      const box = $("#live-trend-" + idx);
      box.classList.remove("hidden");
      if (!isLocalServer()) { box.innerHTML = "Mở bằng <code>start-studio.bat</code> để quét từ khóa YouTube US."; return; }
      box.textContent = "Đang quét cụm từ khóa người Mỹ đang gõ trên YouTube...";
      try {
        const resp = await fetch("/api/trends?q=" + encodeURIComponent(query));
        const data = await resp.json();
        box.innerHTML = data.suggestions?.length
          ? `<strong style="color:var(--green)">🔥 Người Mỹ đang tìm trên YouTube (${data.suggestions.length} cụm):</strong><br>` + data.suggestions.map((s) => `<span class="pill" style="margin:3px 4px 0 0">${esc(s)}</span>`).join("")
          : "Không lấy được gợi ý.";
      } catch (err) { box.textContent = "Lỗi: " + err.message; }
      return;
    }

    const toggle = e.target.closest("[data-toggle-acc]");
    if (toggle) {
      const id = toggle.dataset.toggleAcc;
      if (expandedNiches.has(id)) expandedNiches.delete(id);
      else expandedNiches.add(id);
      renderNiches();
    }
  });

  $("#btn-toggle-add").addEventListener("click", () => $("#add-niche-form").classList.toggle("hidden"));
  $("#btn-cancel-add").addEventListener("click", () => $("#add-niche-form").classList.add("hidden"));
  $("#add-niche-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    niches.unshift({
      id: "custom-" + Date.now(),
      name: fd.get("name").trim(),
      category: fd.get("category"),
      competition: fd.get("competition"),
      rpmUS: (fd.get("rpmUS") || "Đang khảo sát").trim(),
      monthlySearchesUS: (fd.get("monthlySearchesUS") || "~80,000 lượt tìm/tháng (Mỹ)").trim(),
      recentViralTrend: "📈 Ngách mới thêm",
      youtubeSearchQuery: fd.get("youtubeSearchQuery").trim(),
      monetization: "Creator Rewards + Affiliate",
      audiencePain: fd.get("audiencePain").trim(),
      viralWhy: "Đánh trúng nhu cầu thực tế tệp Mỹ 18–40.",
      triggers: { politics: "Kiểm tra bằng Radar", religion: "Không", celebrity: "Tùy video", brandSafe: "An toàn" },
      tiktokFormat: fd.get("tiktokFormat").trim()
    });
    saveJSON(STORAGE_NICHES, niches);
    e.currentTarget.reset();
    e.currentTarget.classList.add("hidden");
    renderNiches();
    toast("Đã lưu ngách mới.");
  });

  $("#btn-export-csv").addEventListener("click", () => {
    const headers = ["TenNgach", "Nhom", "CanhTranh", "RPM_US", "LuotTimKiemMy_Thang", "DoViralGanDay", "ViSaoViral", "ChinhTri", "TonGiao", "NguoiNoiTieng", "TuKhoaYouTube"];
    const csvCell = (s) => '"' + String(s ?? "").replaceAll('"', '""') + '"';
    const rows = niches.map((n) => {
      const tr = n.triggers || {};
      return [n.name, n.category, n.competition, n.rpmUS, n.monthlySearchesUS, n.recentViralTrend, n.viralWhy, tr.politics, tr.religion, tr.celebrity, n.youtubeSearchQuery].map(csvCell).join(",");
    });
    downloadFile("vibe-10-ngach-us-v4.csv", "\uFEFF" + headers.join(",") + "\r\n" + rows.join("\r\n"), "text/csv;charset=utf-8;");
    toast("Đã xuất CSV chuẩn UTF-8 BOM.");
  });

  // ======================================================
  // STEP 1B: CONNECTED SOURCING STATION FOR SELECTED NICHE
  // ======================================================
  function selectActiveNiche(nicheName, { collapseList = false, autoDiscover = false } = {}) {
    const nicheObj = niches.find((n) => n.name === nicheName) || niches[0];
    if (!nicheObj) return;
    selectedNicheId = nicheObj.id;

    // Sync Step 1A active bar
    $("#active-niche-title").textContent = nicheObj.name;
    $("#active-niche-meta").textContent = `${nicheObj.category} · ${nicheObj.rpmUS} · ${nicheObj.monthlySearchesUS || ""}`;
    if (collapseList) {
      $("#step1a-wrapper").classList.add("hidden");
      $("#active-niche-bar").classList.remove("hidden");
    }

    // Sync Step 1B Sourcing Station
    const bank = (window.VIBE_DATA.nicheContentBanks && window.VIBE_DATA.nicheContentBanks[nicheObj.id]) || {
      subTopics: [nicheObj.youtubeSearchQuery, nicheObj.youtubeSearchQuery + " mistakes", nicheObj.youtubeSearchQuery + " breakdown"],
      redditSubs: ["productivity", "personalfinance"],
      pickRule: "Ưu tiên video dài 8–20 phút, đăng trong 60 ngày qua, view gấp >= 3 lần số sub để tách thành 3–5 tập TikTok."
    };
    $("#sourcing-niche-title").textContent = nicheObj.name;
    $("#sourcing-niche-pill").textContent = nicheObj.category;
    $("#sourcing-pick-rule").textContent = bank.pickRule;
    const preset = (window.VIBE_DATA.nicheStudioPresets && window.VIBE_DATA.nicheStudioPresets[nicheObj.id]) || null;
    $("#discover-query").value = discoverPlatform === "tiktok"
      ? (preset?.tiktokQuery || nicheObj.youtubeSearchQuery)
      : nicheObj.youtubeSearchQuery;

    $("#sourcing-subtopics").innerHTML = bank.subTopics.map((topic) =>
      `<button type="button" class="btn tiny secondary" data-subtopic="${esc(topic)}">🔍 ${esc(topic)}</button>`
    ).join("");

    const gNewsUrl = "https://news.google.com/search?q=" + encodeURIComponent(nicheObj.youtubeSearchQuery) + "&hl=en-US&gl=US&ceid=US:en";
    const ttTagSlug = (nicheObj.youtubeSearchQuery || "tips").toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 24);
    $("#sourcing-external-links").innerHTML =
      `<a class="btn tiny ghost" href="https://www.tiktok.com/tag/${encodeURIComponent(ttTagSlug)}" target="_blank" rel="noopener">🎵 TikTok #${esc(ttTagSlug)} ↗</a>` +
      bank.redditSubs.map((sub) =>
        `<a class="btn tiny ghost" href="https://www.reddit.com/r/${encodeURIComponent(sub)}/top/?t=month" target="_blank" rel="noopener">🟠 Reddit r/${esc(sub)} (Top tháng) ↗</a>`
      ).join("") +
      `<a class="btn tiny ghost" href="${gNewsUrl}" target="_blank" rel="noopener">📰 Google News Mỹ ↗</a>`;

    // Sync Step 1C Radar to the EXACT same niche
    $("#radar-niche").value = nicheObj.name;
    $("#radar-niche-label").textContent = nicheObj.name;

    // Sync Step 1B-1 Channel Builder A -> Z for this exact niche
    loadChannelBuilderForNiche(nicheObj);

    // Sync Step 3 Real-Human B-Roll Library, Voice & BGM Preset for THIS EXACT NICHE (all 10 + custom!)
    const brollLabel = $("#broll-active-niche");
    if (brollLabel) brollLabel.textContent = nicheObj.name;
    if (preset && $("#voice-select")?.options?.length) {
      $("#voice-select").value = preset.voice;
      $("#bgm-select").value = preset.bgm;
      if ($("#voice-rate")) $("#voice-rate").value = preset.rate || "+5%";
      const vObj = window.VIBE_DATA.viralVoices.find((x) => x.id === preset.voice);
      if (vObj && $("#voice-desc")) $("#voice-desc").innerHTML = `<b>Phong cách:</b> ${esc(vObj.style)} · <b>Hợp nhất cho:</b> ${esc(vObj.bestFor)}`;
      const bObj = window.VIBE_DATA.royaltyFreeBgm.find((x) => x.id === preset.bgm);
      if (bObj && $("#bgm-desc")) $("#bgm-desc").textContent = bObj.desc;
      if (preset.visualStyle) {
        selectedVisualStyle = preset.visualStyle;
        currentMeta.visualStyle = selectedVisualStyle;
        if (typeof renderVisualStylePicker === "function") renderVisualStylePicker();
      }
      markVoiceDirty();
    }
    loadBrollStatusForNiche(nicheObj.id);

    renderNiches();

    if (collapseList) {
      $("#sourcing-station").scrollIntoView({ behavior: "smooth", block: "start" });
      toast(`✓ Đã chốt ngách "${nicheObj.name}" — tự đồng bộ Xây Kênh, Săn Video YT/TikTok, Giọng Mỹ & Kho B-Roll!`);
    }
    if (autoDiscover && isLocalServer()) {
      runDiscoverVideos();
    }
  }

  // ======================================================
  // STEP 1B-1: CHANNEL BUILDER A -> Z, TIKTOK HANDLE SCAN, HASHTAGS >10K & AVATAR/BG CANVAS
  // ======================================================
  let currentChannelBp = null;

  function switchStep1bSubtab(sub) {
    document.querySelectorAll("#step1b-subtabs .tab").forEach((t) => t.classList.toggle("active", t.dataset.subtab === sub));
    $("#subpanel-channel").classList.toggle("hidden", sub !== "channel");
    $("#subpanel-videos").classList.toggle("hidden", sub !== "videos");
  }

  $("#step1b-subtabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-subtab]");
    if (btn) switchStep1bSubtab(btn.dataset.subtab);
  });

  function loadChannelBuilderForNiche(nicheObj) {
    const bp = (window.VIBE_DATA.channelBlueprints && window.VIBE_DATA.channelBlueprints[nicheObj.id]) || window.VIBE_DATA.channelBlueprints["us-01"];
    currentChannelBp = bp;

    $("#ch-saturation").textContent = bp.saturation;
    const primaryTag = (bp.hashtags?.[0]?.tag || "aitools").replace(/^#/, "");
    $("#link-tiktok-niche-search").href = "https://www.tiktok.com/tag/" + encodeURIComponent(primaryTag);
    $("#link-google-tiktok-search").href = "https://www.google.com/search?q=" + encodeURIComponent(`site:tiktok.com "${bp.hotKeywords?.[0]?.kw || nicheObj.youtubeSearchQuery}"`);

    $("#ch-hot-keywords").innerHTML = bp.hotKeywords.map((item) =>
      `<button type="button" class="btn tiny secondary" data-hot-kw="${esc(item.kw)}">🔥 ${esc(item.kw)} <span style="opacity:0.75;font-weight:400">(${esc(item.vol)})</span></button>`
    ).join("");

    $("#ch-avoid-keywords").innerHTML = bp.avoidKeywords.map((x) => `<li>${esc(x)}</li>`).join("");

    renderSuggestedNames(bp.suggestedNames, null);

    $("#ch-hashtags").innerHTML = bp.hashtags.map((h) =>
      `<span class="pill cat">${esc(h.tag)} <small style="opacity:0.8">· ${esc(h.posts)}</small></span>`
    ).join("");

    $("#ch-bio-preview").textContent = bp.bioTemplate;

    const pb = window.VIBE_DATA.channelLaunchPlaybook;
    $("#ch-launch-playbook").innerHTML = `
      <div class="guide-step"><strong>🖼 Ảnh hay Video?</strong>${esc(pb.photoVsVideo)}</div>
      <div class="guide-step"><strong>⏱ Video ngắn hay dài?</strong>${esc(pb.shortVsLong)}</div>
      <div class="guide-step"><strong>📆 Ngày đăng mấy bài?</strong>${esc(pb.frequency)}</div>
      <div class="guide-step"><strong>⏰ Giờ vàng Mỹ (Giờ VN)</strong>${esc(pb.bestTimesVN)}</div>
    `;

    // Sync Branding Generator inputs & draw Avatar + Banner immediately
    const first = bp.suggestedNames[0] || { name: nicheObj.name };
    $("#brand-name-input").value = first.name;
    $("#brand-mono-input").value = bp.monogram || "VC";
    $("#brand-theme-select").value = bp.theme || "violet";
    $("#brand-tagline-input").value = bp.tagline || "US INSIGHTS · DAILY BREAKDOWNS";
    drawChannelBranding();
  }

  function renderSuggestedNames(list, scanResults) {
    $("#ch-suggested-names").innerHTML = list.map((item, idx) => {
      const res = scanResults ? scanResults[idx] : null;
      const badgeCls = !res ? "pill" : res.status === "available" ? "pill good" : res.status === "taken" ? "pill bad" : "pill warn";
      const badgeTxt = !res ? "Chưa quét" : res.label;
      const ttUrl = `https://www.tiktok.com/@${encodeURIComponent(item.handle)}`;
      return `<div class="saved-item">
        <div class="row-between" style="margin:0">
          <div>
            <strong>${esc(item.name)}</strong> <code style="margin-left:4px">@${esc(item.handle)}</code>
            <span class="${badgeCls}" style="margin-left:6px;padding:2px 8px;font-size:11px">${esc(badgeTxt)}</span>
          </div>
          <div class="btn-row">
            <button type="button" class="btn tiny success" data-pin-channel="${esc(item.name)}" data-pin-handle="${esc(item.handle)}">📌 Chốt tên kênh này</button>
            <button type="button" class="btn tiny secondary" data-use-brand-name="${esc(item.name)}">Dùng vẽ Avatar</button>
            <a class="btn tiny ghost" href="${ttUrl}" target="_blank" rel="noopener">Kiểm chứng tên trống ↗</a>
          </div>
        </div>
      </div>`;
    }).join("");
  }

  $("#ch-hot-keywords").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-hot-kw]");
    if (!btn) return;
    $("#discover-query").value = btn.dataset.hotKw;
    switchStep1bSubtab("videos");
    runDiscoverVideos();
  });

  $("#ch-suggested-names").addEventListener("click", (e) => {
    const pin = e.target.closest("[data-pin-channel]");
    if (pin) {
      roadmapState.channelName = pin.dataset.pinChannel;
      roadmapState.channelHandle = pin.dataset.pinHandle;
      saveJSON(STORAGE_ROADMAP, roadmapState);
      $("#brand-name-input").value = roadmapState.channelName;
      const initials = roadmapState.channelName.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
      if (initials) $("#brand-mono-input").value = initials;
      drawChannelBranding();
      renderPinnedChannelBar();
      toast(`📌 Đã chốt kênh "${roadmapState.channelName}" (@${roadmapState.channelHandle})! Sang Bước 2 để xem việc Ngày ${roadmapState.day}.`);
      return;
    }
    const btn = e.target.closest("[data-use-brand-name]");
    if (!btn) return;
    const nm = btn.dataset.useBrandName;
    $("#brand-name-input").value = nm;
    const initials = nm.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    if (initials) $("#brand-mono-input").value = initials;
    drawChannelBranding();
    toast(`Đã đổi ảnh Avatar & Background sang tên "${nm}"!`);
  });

  function renderPinnedChannelBar() {
    const bar = $("#pinned-channel-bar");
    if (!roadmapState.channelName) { bar.classList.add("hidden"); return; }
    bar.classList.remove("hidden");
    bar.innerHTML = `
      <div class="row-between" style="margin:0">
        <div>
          <strong>📌 Kênh đã chốt: ${esc(roadmapState.channelName)} (<code>@${esc(roadmapState.channelHandle)}</code>)</strong> · Đang ở <b>Ngày ${roadmapState.day}</b> (${roadmapState.followers.toLocaleString("vi-VN")} Follow)<br>
          <small style="opacity:0.9">Ghi nhớ: Mở link kiểm chứng trên TikTok mà báo <b>"Không thể tìm thấy tài khoản này"</b> = <b>Tên đang TRỐNG, đăng ký kênh được ngay!</b></small>
        </div>
        <button type="button" class="btn success tiny" id="btn-go-roadmap-from-pin">📅 Sang Bước 2 · Việc Ngày ${roadmapState.day} →</button>
      </div>
    `;
    $("#btn-go-roadmap-from-pin").addEventListener("click", () => switchTab("roadmap"));
  }

  $("#btn-scan-tt-competitors").addEventListener("click", async () => {
    const kw = $("#discover-query").value.trim() || currentChannelBp?.hotKeywords?.[0]?.kw || "ai workflow";
    if (!isLocalServer()) return toast("Mở qua start-studio.bat (http://localhost:3000) để quét đối thủ TikTok!");
    const btn = $("#btn-scan-tt-competitors");
    const box = $("#tt-competitor-result");
    btn.disabled = true;
    btn.textContent = "⏳ Đang quét đối thủ TikTok...";
    box.classList.remove("hidden");
    box.innerHTML = `<span class="muted">Đang quét các tài khoản TikTok đang làm từ khóa <code>${esc(kw)}</code>...</span>`;
    try {
      const resp = await fetch("/api/scan-tiktok-competitors", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keyword: kw })
      });
      const data = await parseApiJson(resp);
      const cls = data.verdict.level === "pass" ? "pass" : data.verdict.level === "warn" ? "warn" : "fail";
      box.innerHTML = `
        <div class="score-box ${cls}" style="margin:0 0 8px">
          <strong>${esc(data.verdict.title)}</strong><br>${esc(data.verdict.detail)}
        </div>
        ${data.competitors?.length ? `
          <div style="font-size:12.5px">
            <strong style="display:block;margin-bottom:4px">Các kênh TikTok tìm thấy (${data.count} kênh):</strong>
            <div class="niche-meta">${data.competitors.map((c) => `<a class="pill" href="${esc(c.url)}" target="_blank" rel="noopener" style="text-decoration:none">@${esc(c.handle)} ↗</a>`).join("")}</div>
          </div>
        ` : ""}
      `;
      toast(`✓ Quét xong: phát hiện ${data.count} đối thủ TikTok cho "${kw}".`);
    } catch (err) {
      box.innerHTML = `<div class="score-box fail" style="margin:0">Lỗi quét đối thủ: ${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "🎯 Quét Số Lượng Đối Thủ TikTok Ngay";
    }
  });

  $("#btn-scan-tiktok-names").addEventListener("click", async () => {
    if (!currentChannelBp) return;
    if (!isLocalServer()) return toast("Mở qua start-studio.bat (http://localhost:3000) để quét trùng tên trên TikTok!");
    const btn = $("#btn-scan-tiktok-names");
    btn.disabled = true;
    btn.textContent = "⏳ Đang quét 5 tên trên TikTok...";
    try {
      const handles = currentChannelBp.suggestedNames.map((x) => x.handle);
      const resp = await fetch("/api/check-tiktok-channel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ handles, keyword: $("#discover-query").value })
      });
      const data = await parseApiJson(resp);
      renderSuggestedNames(currentChannelBp.suggestedNames, data.results);
      toast("✓ Đã quét xong 5 tên kênh trên TikTok!");
    } catch (err) {
      toast("Lỗi quét TikTok: " + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "🔍 Quét Trùng 5 Tên Trên TikTok Ngay";
    }
  });

  $("#btn-check-custom-handle").addEventListener("click", async () => {
    const raw = $("#custom-tiktok-handle").value.trim();
    if (!raw) return toast("Hãy nhập tên @handle bạn muốn kiểm tra.");
    if (!isLocalServer()) return toast("Mở qua start-studio.bat (http://localhost:3000) để quét!");
    const box = $("#custom-handle-result");
    box.textContent = "⏳ Đang kiểm tra trên TikTok...";
    try {
      const resp = await fetch("/api/check-tiktok-channel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ handles: [raw] })
      });
      const data = await parseApiJson(resp);
      const r = data.results?.[0];
      box.innerHTML = r
        ? `<code>@${esc(r.handle)}</code> → <strong>${esc(r.label)}</strong> · <a href="${esc(r.url)}" target="_blank" rel="noopener" style="color:var(--accent-2)">Mở kiểm chứng ↗</a>`
        : "Không có kết quả.";
    } catch (err) { box.textContent = "Lỗi: " + err.message; }
  });

  $("#btn-copy-hashtags").addEventListener("click", async () => {
    if (!currentChannelBp) return;
    const text = currentChannelBp.hashtags.slice(0, 5).map((h) => h.tag).join(" ");
    try { await navigator.clipboard.writeText(text); toast("✓ Đã copy 5 Hashtag chuẩn: " + text); }
    catch { toast("Hashtag: " + text); }
  });

  $("#btn-copy-bio").addEventListener("click", async () => {
    if (!currentChannelBp) return;
    try { await navigator.clipboard.writeText(currentChannelBp.bioTemplate); toast("✓ Đã copy Bio tiếng Anh!"); }
    catch { toast("Hãy bôi đen ô Bio rồi nhấn Ctrl+C."); }
  });

  // Procedural Channel Avatar (800x800) & Background (1920x1080 & 1080x1920) Designer
  const BRAND_THEMES = {
    violet: { bg1: "#0c0f24", bg2: "#22164a", glow1: "rgba(124,92,255,0.55)", glow2: "rgba(46,229,157,0.35)", accent: "#a58bff", accent2: "#2ee59d" },
    emerald: { bg1: "#071813", bg2: "#103529", glow1: "rgba(46,229,157,0.52)", glow2: "rgba(56,189,248,0.32)", accent: "#2ee59d", accent2: "#38bdf8" },
    gold: { bg1: "#16120a", bg2: "#2e220f", glow1: "rgba(255,190,79,0.52)", glow2: "rgba(124,92,255,0.28)", accent: "#ffbe4f", accent2: "#ffe08a" },
    crimson: { bg1: "#1a0a10", bg2: "#38111e", glow1: "rgba(255,92,119,0.55)", glow2: "rgba(255,190,79,0.30)", accent: "#ff5c77", accent2: "#ffbe4f" }
  };

  function drawBrandArt(canvas, mode) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width, H = canvas.height;
    const name = ($("#brand-name-input").value || "Vibe Studio").trim();
    const mono = ($("#brand-mono-input").value || "VS").trim().toUpperCase();
    const tagline = ($("#brand-tagline-input").value || "US INSIGHTS · DAILY BREAKDOWNS").trim().toUpperCase();
    const th = BRAND_THEMES[$("#brand-theme-select").value] || BRAND_THEMES.violet;

    // Background gradient
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, th.bg1);
    g.addColorStop(1, th.bg2);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    // Studio glows
    const r1 = ctx.createRadialGradient(W * 0.25, H * 0.25, 10, W * 0.25, H * 0.25, Math.max(W, H) * 0.55);
    r1.addColorStop(0, th.glow1); r1.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = r1; ctx.fillRect(0, 0, W, H);

    const r2 = ctx.createRadialGradient(W * 0.8, H * 0.82, 10, W * 0.8, H * 0.82, Math.max(W, H) * 0.55);
    r2.addColorStop(0, th.glow2); r2.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = r2; ctx.fillRect(0, 0, W, H);

    // Subtle geometric grid
    ctx.strokeStyle = "rgba(255,255,255,0.05)";
    ctx.lineWidth = Math.max(1, W / 800);
    const step = Math.round(W / 16);
    for (let x = 0; x < W; x += step) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = 0; y < H; y += step) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }

    if (mode === "avatar") {
      // Glowing outer ring
      ctx.strokeStyle = th.accent;
      ctx.lineWidth = 22;
      ctx.beginPath(); ctx.arc(W / 2, H / 2, W * 0.43, 0, Math.PI * 2); ctx.stroke();

      ctx.strokeStyle = th.accent2;
      ctx.lineWidth = 6;
      ctx.beginPath(); ctx.arc(W / 2, H / 2, W * 0.37, 0, Math.PI * 2); ctx.stroke();

      // Big sharp Monogram
      ctx.fillStyle = "#ffffff";
      ctx.font = "900 280px system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(mono, W / 2, H / 2 - 22);

      // Small channel subtitle
      ctx.fillStyle = th.accent2;
      ctx.font = "800 44px system-ui, sans-serif";
      ctx.fillText(name.toUpperCase().slice(0, 18), W / 2, H * 0.74);
    } else if (mode === "banner16x9") {
      // Horizontal YouTube Banner / Channel Background
      ctx.strokeStyle = th.accent;
      ctx.lineWidth = 8;
      ctx.strokeRect(46, 46, W - 92, H - 92);

      // Left Monogram emblem
      const ex = W * 0.2, ey = H * 0.5;
      ctx.fillStyle = "rgba(255,255,255,0.06)";
      ctx.beginPath(); ctx.arc(ex, ey, H * 0.24, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = th.accent2; ctx.lineWidth = 8; ctx.stroke();

      ctx.fillStyle = "#ffffff";
      ctx.font = `900 ${Math.round(H * 0.2)}px system-ui, sans-serif`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(mono, ex, ey + 6);

      // Right Channel Name + Tagline
      ctx.textAlign = "left";
      ctx.fillStyle = th.accent2;
      ctx.font = `800 ${Math.round(H * 0.042)}px system-ui, sans-serif`;
      ctx.fillText("US FACELESS INSIGHTS CHANNEL", W * 0.36, H * 0.36);

      ctx.fillStyle = "#ffffff";
      ctx.font = `900 ${Math.round(H * 0.115)}px system-ui, sans-serif`;
      ctx.fillText(name.toUpperCase().slice(0, 22), W * 0.36, H * 0.51);

      ctx.fillStyle = "#d9e0f5";
      ctx.font = `700 ${Math.round(H * 0.044)}px system-ui, sans-serif`;
      ctx.fillText(tagline.slice(0, 40), W * 0.36, H * 0.65);
    } else {
      // Vertical 9:16 TikTok Background Wallpaper (1080x1920)
      ctx.strokeStyle = th.accent;
      ctx.lineWidth = 10;
      ctx.strokeRect(54, 54, W - 108, H - 108);

      ctx.fillStyle = "rgba(255,255,255,0.06)";
      ctx.beginPath(); ctx.arc(W / 2, H * 0.35, 190, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = th.accent2; ctx.lineWidth = 10; ctx.stroke();

      ctx.fillStyle = "#ffffff";
      ctx.font = "900 175px system-ui, sans-serif";
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(mono, W / 2, H * 0.35 + 8);

      ctx.fillStyle = "#ffffff";
      ctx.font = "900 84px system-ui, sans-serif";
      ctx.fillText(name.toUpperCase().slice(0, 20), W / 2, H * 0.55);

      ctx.fillStyle = th.accent2;
      ctx.font = "800 36px system-ui, sans-serif";
      ctx.fillText(tagline.slice(0, 34), W / 2, H * 0.62);

      ctx.fillStyle = "rgba(255,255,255,0.65)";
      ctx.font = "700 28px system-ui, sans-serif";
      ctx.fillText("DAILY 60-SECOND BREAKDOWNS · US", W / 2, H * 0.86);
    }
  }

  function drawChannelBranding() {
    drawBrandArt($("#canvas-avatar"), "avatar");
    drawBrandArt($("#canvas-banner"), "banner16x9");
  }

  ["brand-name-input", "brand-mono-input", "brand-theme-select", "brand-tagline-input"].forEach((id) => {
    $("#" + id).addEventListener("input", drawChannelBranding);
  });

  function downloadCanvasPng(canvas, filename) {
    const a = document.createElement("a");
    a.href = canvas.toDataURL("image/png");
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  $("#btn-dl-avatar").addEventListener("click", () => {
    drawBrandArt($("#canvas-avatar"), "avatar");
    downloadCanvasPng($("#canvas-avatar"), `avatar-${($("#brand-mono-input").value || "kenh").toLowerCase()}-800x800.png`);
    toast("✓ Đã tải Ảnh Đại Diện Kênh (800×800 PNG)!");
  });

  $("#btn-dl-banner-16x9").addEventListener("click", () => {
    const hd = document.createElement("canvas");
    hd.width = 1920; hd.height = 1080;
    drawBrandArt(hd, "banner16x9");
    downloadCanvasPng(hd, `banner-youtube-1920x1080.png`);
    toast("✓ Đã tải Ảnh Bìa Ngang 1920×1080 PNG!");
  });

  $("#btn-dl-bg-9x16").addEventListener("click", () => {
    const vert = document.createElement("canvas");
    vert.width = 1080; vert.height = 1920;
    drawBrandArt(vert, "bg9x16");
    downloadCanvasPng(vert, `background-tiktok-1080x1920.png`);
    toast("✓ Đã tải Ảnh Nền Dọc TikTok 1080×1920 PNG!");
  });

  // ======================================================
  // STEP 2: DAILY CHANNEL ROADMAP (DAY 1 -> 10,000 FOLLOWERS)
  // ======================================================
  function getDayPlan(day) {
    const d = Math.max(1, Number(day) || 1);
    if (d <= 2) {
      return {
        phase: "Giai đoạn 1 · Warm-up & Định vị tệp Mỹ (Ngày 1–3)",
        goal: "Chưa đăng bài! Dạy thuật toán TikTok nhận diện tài khoản thuộc tệp người Mỹ 18–40 đúng ngách để tránh bị kẹt 0 view.",
        schedule: "Warm-up 15–20 phút/ngày (Chưa đăng)",
        tasks: d === 1
          ? [
              { id: "t1", title: "Tạo tài khoản TikTok Mỹ, gắn Avatar 800×800 và Bio tiếng Anh từ Bước 1B", detail: "Dùng đúng tên kênh đã kiểm chứng trống tên." },
              { id: "t2", title: "Lướt tìm 5–7 từ khóa ngách trên TikTok (xem hết 15 video Mỹ)", detail: "Thả tim ~10 video, bình luận thật bằng tiếng Anh ở 4–5 video lớn." },
              { id: "t3", title: "KHÔNG đăng bài nào trong Ngày 1", detail: "Tránh bị hệ thống gắn cờ tài khoản bot mới tạo." }
            ]
          : [
              { id: "t1", title: "Warm-up tiếp 20 phút: Follow 8–10 kênh Mỹ lớn cùng ngách", detail: "Giúp bảng tin FYP hiện toàn nội dung tiếng Anh đúng ngách." },
              { id: "t2", title: "Vào Bước 1B Săn Video → Quét sẵn 2 video YouTube đối thủ ngon cho Ngày 3 & 4", detail: "Ưu tiên video dài 8–20p để tách được nhiều tập." },
              { id: "t3", title: "Dựng nháp trước Bộ 5 Ảnh Carousel mở màn cho Ngày 3", detail: "Bấm nút xanh bên dưới để vào Xưởng tạo sẵn 5 ảnh." }
            ],
        shortcuts: [
          { label: "🏗 Mở Bước 1B lấy Avatar & Bio", action: "open-channel" },
          { label: "🖼 Vào Xưởng Tạo Sẵn Bộ 5 Ảnh Carousel", action: "open-carousel" }
        ]
      };
    }
    if (d === 3) {
      return {
        phase: "Giai đoạn 1 · Warm-up & Bài Mở Màn (Ngày 3)",
        goal: "Đăng bài đầu tiên bằng Bộ 5 Ảnh Photo Carousel để kéo lượt Lưu (Save) & vượt mốc 200–500 view mở màn thật mượt.",
        schedule: "Đăng 1 bài lúc 07:00 SÁNG giờ VN (19:00 tối Mỹ)",
        tasks: [
          { id: "t1", title: "Warm-up đúng ngách Mỹ 15 phút trước khi đăng", detail: "Xem hết 5 video cùng ngách, bình luận 2 câu tự nhiên." },
          { id: "t2", title: "Tạo & Đăng 1 Bộ 5 Ảnh Photo Carousel (1080×1350) + nhạc trend nhẹ trong app TikTok", detail: "Gắn đúng 4–5 hashtag (>10K bài) từ Bước 1B." },
          { id: "t3", title: "Trả lời mọi bình luận trong 60 phút đầu sau khi đăng", detail: "Tín hiệu tương tác sớm giúp TikTok đẩy sang vòng phân phối thứ 2." }
        ],
        shortcuts: [
          { label: "🖼 Mở Xưởng Tạo Bộ 5 Ảnh Carousel Hôm Nay →", action: "open-carousel" }
        ]
      };
    }
    if (d <= 14) {
      const isEven = d % 2 === 0;
      return {
        phase: "Giai đoạn 2 · Kéo Nhanh 1.000 Follow Đầu (Ngày 4–14)",
        goal: isEven
          ? "Ngày chẵn: Pha 1 Video Ngắn 35s (kéo tỷ lệ xem hết >65%) + 1 Bộ 5 Ảnh Carousel (kéo Save & Follow cực mạnh)."
          : "Ngày lẻ: Pha 1 Video Dài >=65s (luyện giữ chân & chuẩn bị kiếm tiền) + 1 Video Ngắn 35s (kéo đề xuất nhanh).",
        schedule: "Đăng 2 bài: 07:00 SÁNG VN & 20:00 TỐI VN",
        tasks: isEven
          ? [
              { id: "t1", title: "Bài sáng (07:00 VN): Dựng & đăng 1 Video Ngắn ~35 giây (giọng Mỹ + Tự Edit CapCut)", detail: "Video ngắn dễ đạt Completion Rate cao giúp kênh mới bung view nhanh." },
              { id: "t2", title: "Bài tối (20:00 VN): Tạo & đăng 1 Bộ 5 Ảnh Photo Carousel (1080×1350)", detail: "Tóm tắt 3 bước/bí mật để kéo người xem bấm Lưu (Save) & Follow." },
              { id: "t3", title: "Trả lời bình luận & theo dõi giữ chân giây 0–3 trong TikTok Analytics", detail: "Nếu >60% rớt ở giây 2, rút ngắn Hook xuống dưới 7 từ." }
            ]
          : [
              { id: "t1", title: "Bài sáng (07:00 VN): Dựng & đăng 1 Video Dài >= 65 giây (chạy Vòng Lặp đạt >= 96 điểm)", detail: "Tập cho thuật toán đẩy video dài đúng tệp Mỹ chịu nghe phân tích sâu." },
              { id: "t2", title: "Bài tối (20:00 VN): Dựng & đăng 1 Video Ngắn ~35 giây (tách từ 1 ý nhỏ trong video YouTube)", detail: "Giữ tần suất đều đặn 2 bài/ngày cách nhau >= 6 tiếng." },
              { id: "t3", title: "Lưu lại file dự án gốc (.json) và kiểm tra giữ chân 3 giây đầu", detail: "Đảm bảo 0 gậy Unoriginal Content." }
            ],
        shortcuts: isEven
          ? [
              { label: "⚡ Mở Xưởng Tạo Video Ngắn 35s (Bài sáng) →", action: "open-short35" },
              { label: "🖼 Mở Xưởng Tạo Bộ 5 Ảnh Carousel (Bài tối) →", action: "open-carousel" }
            ]
          : [
              { label: "🎬 Mở Xưởng Tạo Video Dài >=65s (Bài sáng) →", action: "open-full65" },
              { label: "⚡ Mở Xưởng Tạo Video Ngắn 35s (Bài tối) →", action: "open-short35" }
            ]
      };
    }
    if (d <= 30) {
      const hasCarousel = d % 3 === 0;
      return {
        phase: "Giai đoạn 3 · Tăng Tốc 1.000 → 5.000 Follow (Ngày 15–30)",
        goal: "Chuyển trọng tâm 80% sang Video Dài >=65s theo dạng Chuỗi nhiều tập (Part 1, Part 2, Part 3) để người xem bấm Follow chờ phần sau!",
        schedule: "Đăng 2 bài: 07:00 SÁNG VN & 20:00 TỐI VN",
        tasks: [
          { id: "t1", title: "Bài sáng (07:00 VN): 1 Video Dài 65–80s (tách tập từ video YouTube 10–20p, đạt kiểm duyệt >= 96)", detail: "Chạy Vòng lặp tự edit >= 96 và lưu lên Google Drive." },
          { id: "t2", title: hasCarousel ? "Bài tối (20:00 VN): 1 Bộ 5 Ảnh Carousel tổng hợp để kéo thêm lượt Lưu (Save)" : "Bài tối (20:00 VN): 1 Video Dài 65–75s hoặc Reply bằng Video cho 1 comment hay", detail: "Trả lời comment bằng video kéo tương tác kênh cực mạnh." },
          { id: "t3", title: "Nhân bản định dạng thắng: Xem video nào cao view nhất tuần → làm Part 2 ngay", detail: "Không đổi ngách khi đã có video chạm >10K view." }
        ],
        shortcuts: hasCarousel
          ? [
              { label: "🎬 Mở Xưởng Video Dài >=65s (Bài sáng) →", action: "open-full65" },
              { label: "🖼 Mở Xưởng 5 Ảnh Carousel (Bài tối) →", action: "open-carousel" }
            ]
          : [
              { label: "🎬 Mở Xưởng Video Dài >=65s (Chạy vòng lặp >=96) →", action: "open-full65" },
              { label: "🧭 Săn Video YouTube Dài Tách 3–5 Tập →", action: "open-sourcing" }
            ]
      };
    }
    return {
      phase: "Giai đoạn 4 · Nước Rút 5.000 → 10.000+ Follow & Bật Creator Rewards (Ngày 31+)",
      goal: "Chuyển 100% sang Video Dài 65–90s chuẩn Originality (>= 96 điểm) để cán mốc 10K Follow + 100K view/30 ngày và bật kiếm tiền USD!",
      schedule: "Đăng 1–2 Video Dài >=65s/ngày (07:00 sáng & 20:00 tối VN)",
      tasks: [
        { id: "t1", title: "Xuất 1–2 Video Dài 65–90s đạt >= 96/100 cả 3 mục & lưu bản gốc lên Google Drive", detail: "Bật nhãn AI đúng quy định nếu dùng giọng đọc AI." },
        { id: "t2", title: "Ghim 3 video giữ chân cao nhất lên đầu trang cá nhân TikTok", detail: "Tối ưu tỷ lệ khách vào profile bấm Follow." },
        { id: "t3", title: "Kiểm tra điều kiện Creator Rewards (10.000 Follow + 100.000 view/30 ngày) để gửi đơn bật kiếm tiền", detail: "Khi đã bật kiếm tiền: tuyệt đối giữ 0 gậy Unoriginal Content." }
      ],
      shortcuts: [
        { label: "🎬 Mở Xưởng Video Dài >=65s & Vòng Lặp >=96 →", action: "open-full65" },
        { label: "✅ Kiểm Tra Bước 4 & Google Drive →", action: "open-policy" }
      ]
    };
  }

  function renderRoadmapPanel() {
    $("#rm-channel-name").value = `${roadmapState.channelName || "Kênh Mỹ"} (@${roadmapState.channelHandle || "handle"})`;
    $("#rm-current-day").value = roadmapState.day;
    $("#rm-followers").value = roadmapState.followers;

    const pct = Math.min(100, Math.round((roadmapState.followers / 10000) * 100));
    $("#rm-follow-pct").textContent = `${roadmapState.followers.toLocaleString("vi-VN")} / 10.000 Follow (${pct}%)`;
    $("#rm-follow-bar").style.width = pct + "%";

    const plan = getDayPlan(roadmapState.day);
    $("#rm-phase-label").textContent = plan.phase;
    $("#rm-today-title").textContent = `📌 Nhiệm Vụ Cụ Thể Hôm Nay — Ngày ${roadmapState.day}`;
    $("#rm-today-goal").textContent = plan.goal;
    $("#rm-today-schedule").textContent = plan.schedule;

    const dayKey = "day_" + roadmapState.day;
    const doneMap = roadmapState.doneTasks[dayKey] || {};
    $("#rm-today-tasks").innerHTML = plan.tasks.map((t) => `
      <label class="check-item">
        <input type="checkbox" data-rm-task="${t.id}" ${doneMap[t.id] ? "checked" : ""}>
        <span>${esc(t.title)}<small>${esc(t.detail)}</small></span>
      </label>
    `).join("");

    $("#rm-today-shortcuts").innerHTML = plan.shortcuts.map((s) =>
      `<button type="button" class="btn primary tiny" data-rm-action="${esc(s.action)}">${esc(s.label)}</button>`
    ).join("");

    $("#rm-phases-grid").innerHTML = `
      <div class="guide-step" style="${roadmapState.day <= 3 ? "border-color:var(--green)" : ""}"><strong>GĐ 1 · Ngày 1–3</strong>Warm-up tệp Mỹ 15–20p/ngày. Ngày 3 đăng bài mở màn bằng <b>1 Bộ 5 Ảnh Carousel</b>.</div>
      <div class="guide-step" style="${roadmapState.day >= 4 && roadmapState.day <= 14 ? "border-color:var(--green)" : ""}"><strong>GĐ 2 · Ngày 4–14</strong>Kéo 1.000 Follow đầu: Pha <b>Video Ngắn 35s + Bộ 5 Ảnh Carousel + Video Dài 65s</b> (2 bài/ngày).</div>
      <div class="guide-step" style="${roadmapState.day >= 15 && roadmapState.day <= 30 ? "border-color:var(--green)" : ""}"><strong>GĐ 3 · Ngày 15–30</strong>Tăng tốc 1K → 5K Follow: <b>80% Video Dài &ge;65s</b> tách tập (Part 1/2/3) + 20% Ảnh Carousel.</div>
      <div class="guide-step" style="${roadmapState.day >= 31 ? "border-color:var(--green)" : ""}"><strong>GĐ 4 · Ngày 31 → 10K</strong><b>100% Video Dài 65–90s (&ge;96 điểm)</b> → Đạt 10K Follow &amp; 100K view/30 ngày → Bật Creator Rewards!</div>
    `;
  }

  $("#rm-current-day").addEventListener("input", () => {
    roadmapState.day = Math.max(1, Math.min(120, Number($("#rm-current-day").value) || 1));
    saveJSON(STORAGE_ROADMAP, roadmapState);
    renderRoadmapPanel();
    renderPinnedChannelBar();
  });

  $("#rm-followers").addEventListener("input", () => {
    roadmapState.followers = Math.max(0, Number($("#rm-followers").value) || 0);
    saveJSON(STORAGE_ROADMAP, roadmapState);
    renderRoadmapPanel();
    renderPinnedChannelBar();
  });

  $("#btn-day-prev").addEventListener("click", () => {
    roadmapState.day = Math.max(1, roadmapState.day - 1);
    saveJSON(STORAGE_ROADMAP, roadmapState);
    renderRoadmapPanel();
    renderPinnedChannelBar();
  });

  $("#btn-day-next").addEventListener("click", () => {
    roadmapState.day = Math.min(120, roadmapState.day + 1);
    saveJSON(STORAGE_ROADMAP, roadmapState);
    renderRoadmapPanel();
    renderPinnedChannelBar();
    toast(`🎉 Đã chuyển sang Ngày ${roadmapState.day}! Xem nhiệm vụ mới hôm nay nhé.`);
  });

  $("#rm-today-tasks").addEventListener("change", (e) => {
    const cb = e.target.closest("[data-rm-task]");
    if (!cb) return;
    const dk = "day_" + roadmapState.day;
    roadmapState.doneTasks[dk] = roadmapState.doneTasks[dk] || {};
    roadmapState.doneTasks[dk][cb.dataset.rmTask] = cb.checked;
    saveJSON(STORAGE_ROADMAP, roadmapState);
  });

  function switchStudioFormat(fmt) {
    document.querySelectorAll("#studio-format-tabs .tab").forEach((t) => t.classList.toggle("active", t.dataset.studioFmt === fmt));
    $("#studio-video-panel").classList.toggle("hidden", fmt !== "video");
    $("#studio-carousel-panel").classList.toggle("hidden", fmt !== "carousel");
    if (fmt === "carousel") renderCarouselSlides();
  }

  $("#studio-format-tabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-studio-fmt]");
    if (btn) switchStudioFormat(btn.dataset.studioFmt);
  });

  $("#rm-today-shortcuts").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-rm-action]");
    if (!btn) return;
    const act = btn.dataset.rmAction;
    if (act === "open-channel") { switchTab("niches"); switchStep1bSubtab("channel"); }
    else if (act === "open-sourcing") { switchTab("niches"); switchStep1bSubtab("videos"); }
    else if (act === "open-carousel") { switchTab("studio"); switchStudioFormat("carousel"); }
    else if (act === "open-short35") { switchTab("studio"); switchStudioFormat("video"); $("#render-mode").value = "short35"; refreshStudioUI(); toast("Đã chọn sẵn chế độ ⚡ Video Ngắn ~35 giây!"); }
    else if (act === "open-full65") { switchTab("studio"); switchStudioFormat("video"); $("#render-mode").value = "full"; refreshStudioUI(); toast("Đã chọn sẵn chế độ 🎬 Video Dài >= 65 giây!"); }
    else if (act === "open-policy") { switchTab("policy"); }
  });

  // ======================================================
  // STEP 3B: 5-PHOTO TIKTOK CAROUSEL GENERATOR (1080x1350 PNG)
  // ======================================================
  let carouselDataUrls = [];

  function drawSingleCarouselSlide(canvas, sc, idx, total) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width, H = canvas.height;
    const th = BRAND_THEMES[$("#brand-theme-select").value] || BRAND_THEMES.violet;

    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, th.bg1);
    g.addColorStop(1, th.bg2);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    const glow = ctx.createRadialGradient(W * 0.8, H * 0.2, 20, W * 0.8, H * 0.2, 540);
    glow.addColorStop(0, th.glow1); glow.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = glow; ctx.fillRect(0, 0, W, H);

    ctx.strokeStyle = th.accent;
    ctx.lineWidth = 6;
    ctx.strokeRect(42, 42, W - 84, H - 84);

    ctx.fillStyle = "rgba(255,255,255,0.1)";
    ctx.fillRect(76, 82, 165, 50);
    ctx.fillStyle = th.accent2;
    ctx.font = "800 28px system-ui, sans-serif";
    ctx.fillText(`SLIDE 0${idx + 1}/0${total}`, 92, 116);

    ctx.fillStyle = "rgba(255,255,255,0.72)";
    ctx.font = "700 26px system-ui, sans-serif";
    const handleTxt = "@" + (roadmapState.channelHandle || "vibe.us");
    ctx.fillText(handleTxt, W - 76 - ctx.measureText(handleTxt).width, 116);

    const wrap = (txt, maxW, font) => {
      ctx.font = font;
      const words = String(txt || "").split(/\s+/).filter(Boolean);
      const lines = [];
      let cur = "";
      for (const w of words) {
        const test = cur ? cur + " " + w : w;
        if (cur && ctx.measureText(test).width > maxW) { lines.push(cur); cur = w; }
        else cur = test;
      }
      if (cur) lines.push(cur);
      return lines;
    };

    const titleLines = wrap(sc.title || `PART ${idx + 1}`, W - 152, "900 68px system-ui, sans-serif");
    ctx.fillStyle = "#ffffff";
    let y = 260;
    titleLines.slice(0, 3).forEach((ln) => { ctx.fillText(ln, 76, y); y += 80; });

    ctx.fillStyle = th.accent2;
    ctx.fillRect(76, y + 10, 160, 10);
    y += 72;

    if (sc.type === "chart") {
      const valA = Number(sc.chartValA) || 24;
      const valB = Number(sc.chartValB) || 91;
      const maxW = W - 260;

      ctx.fillStyle = "#ff8095";
      ctx.font = "800 34px system-ui, sans-serif";
      ctx.fillText(`${sc.chartLabelA || "Option A"}: ${valA}%`, 76, y);
      ctx.fillStyle = "#ff5c77";
      ctx.fillRect(76, y + 20, Math.max(40, (valA / 100) * maxW), 64);

      y += 140;
      ctx.fillStyle = "#2ee59d";
      ctx.font = "800 34px system-ui, sans-serif";
      ctx.fillText(`${sc.chartLabelB || "Option B"}: ${valB}%`, 76, y);
      ctx.fillStyle = "#2ee59d";
      ctx.fillRect(76, y + 20, Math.max(40, (valB / 100) * maxW), 64);
      y += 145;
    }

    if (sc.type === "steps" && Array.isArray(sc.steps)) {
      sc.steps.slice(0, 3).forEach((st, i) => {
        ctx.fillStyle = "rgba(255,255,255,0.08)";
        ctx.fillRect(76, y - 38, W - 152, 148);
        ctx.fillStyle = th.accent2;
        ctx.font = "900 36px system-ui, sans-serif";
        ctx.fillText(`0${i + 1}`, 102, y + 18);
        ctx.fillStyle = "#f3f5fb";
        const sLines = wrap(st, W - 270, "700 36px system-ui, sans-serif");
        let sy = y + 12;
        sLines.slice(0, 2).forEach((ln) => { ctx.fillText(ln, 175, sy); sy += 46; });
        y += 174;
      });
    } else {
      const bodyLines = wrap(sc.body || sc.spoken || "", W - 152, "700 44px system-ui, sans-serif");
      ctx.fillStyle = "#e4eafb";
      bodyLines.slice(0, 7).forEach((ln) => { ctx.fillText(ln, 76, y); y += 60; });
    }

    ctx.fillStyle = idx === total - 1 ? th.accent2 : th.accent;
    ctx.fillRect(76, H - 170, W - 152, 84);
    ctx.fillStyle = idx === total - 1 ? "#071411" : "#ffffff";
    ctx.font = "900 34px system-ui, sans-serif";
    const foot = idx === total - 1 ? "SAVE THIS & FOLLOW FOR PART 2" : "SWIPE FOR THE NEXT SECRET  →";
    ctx.fillText(foot, W / 2 - ctx.measureText(foot).width / 2, H - 117);
  }

  function renderCarouselSlides() {
    const grid = $("#carousel-preview-grid");
    const scenes = (currentPlan.scenes || []).slice(0, 5);
    carouselDataUrls = [];
    grid.innerHTML = scenes.map((sc, i) => `
      <div class="card" style="padding:10px;margin:0;text-align:center">
        <strong style="font-size:12.5px;display:block;margin-bottom:6px">Slide 0${i + 1} · ${esc(sc.label || "")}</strong>
        <canvas id="car-slide-${i}" width="1080" height="1350" style="width:100%;aspect-ratio:4/5;border-radius:10px;border:1px solid var(--line);display:block;margin-bottom:8px"></canvas>
        <button type="button" class="btn secondary tiny" data-dl-slide="${i}" style="width:100%">⬇ Tải Slide 0${i + 1} (.png)</button>
      </div>
    `).join("");

    scenes.forEach((sc, i) => {
      const c = $("#car-slide-" + i);
      if (!c) return;
      drawSingleCarouselSlide(c, sc, i, scenes.length);
      carouselDataUrls[i] = c.toDataURL("image/png");
    });
  }

  $("#carousel-preview-grid").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-dl-slide]");
    if (!btn) return;
    const idx = Number(btn.dataset.dlSlide);
    const c = $("#car-slide-" + idx);
    if (c) downloadCanvasPng(c, `tiktok-carousel-slide-0${idx + 1}.png`);
  });

  $("#btn-refresh-carousel").addEventListener("click", () => {
    renderCarouselSlides();
    toast("✓ Đã vẽ lại trọn bộ 5 ảnh Photo Carousel theo kịch bản hiện tại!");
  });

  $("#btn-save-carousel-pack").addEventListener("click", async () => {
    if (!carouselDataUrls.length) renderCarouselSlides();
    if (!isLocalServer()) return toast("Mở qua start-studio.bat để lưu trọn bộ 5 ảnh vào thư mục!");
    const btn = $("#btn-save-carousel-pack");
    btn.disabled = true;
    btn.textContent = "⏳ Đang lưu 5 ảnh 1080×1350...";
    try {
      const tags = (currentChannelBp?.hashtags || []).slice(0, 5).map((h) => h.tag).join(" ");
      const captionText = `${currentPlan.scenes[0]?.title || ""}\r\n\r\nSave this before your next post! Follow @${roadmapState.channelHandle} for daily breakdowns.\r\n\r\n${tags}`;
      const resp = await fetch("/api/save-carousel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slides: carouselDataUrls, captionText })
      });
      const data = await parseApiJson(resp);
      const st = $("#carousel-save-status");
      st.classList.remove("hidden");
      st.innerHTML = `<div class="score-box pass" style="margin:0"><strong>✓ Đã lưu trọn bộ 5 ảnh + file Caption &amp; Hashtag!</strong><br>Thư mục vừa mở: <code>${esc(data.outDir)}</code></div>`;
      toast("✓ Đã lưu 5 ảnh Photo Carousel và mở thư mục!");
    } catch (err) { toast("Lỗi lưu Carousel: " + err.message); }
    finally { btn.disabled = false; btn.textContent = "📦 Lưu Trọn Bộ 5 Ảnh + Hashtag Vào Máy"; }
  });

  function renderPlatformStrategyBox() {
    const ps = window.VIBE_DATA.platformStrategy;
    if (!ps) return;
    const ul = $("#platform-strategy-list");
    const box = $("#fair-use-rule-box");
    if (ul) ul.innerHTML = ps.youtubeVsTiktok.map((line) => `<li style="margin-bottom:5px">${esc(line)}</li>`).join("");
    if (box) box.textContent = ps.fairUse2to3SecRule;
  }

  function setDiscoverPlatform(plat) {
    discoverPlatform = plat === "tiktok" ? "tiktok" : "youtube";
    document.querySelectorAll("#discover-platform-tabs .tab").forEach((t) => t.classList.toggle("active", t.dataset.platform === discoverPlatform));
    const modeWrap = $("#discover-mode-wrap");
    if (modeWrap) modeWrap.style.opacity = discoverPlatform === "tiktok" ? "0.45" : "1";
    $("#discover-mode").disabled = discoverPlatform === "tiktok";
    const activeNiche = niches.find((n) => n.id === selectedNicheId) || niches[0];
    const preset = (window.VIBE_DATA.nicheStudioPresets && window.VIBE_DATA.nicheStudioPresets[selectedNicheId]) || null;
    if (activeNiche) {
      $("#discover-query").value = discoverPlatform === "tiktok"
        ? (preset?.tiktokQuery || activeNiche.youtubeSearchQuery)
        : activeNiche.youtubeSearchQuery;
    }
    $("#btn-discover-videos").textContent = discoverPlatform === "tiktok"
      ? "🎵 Quét Video Đối Thủ TikTok Mỹ Ngay"
      : "🔥 Quét Video YouTube Mỹ Cho Ngách Này";
  }

  $("#discover-platform-tabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-platform]");
    if (!btn) return;
    setDiscoverPlatform(btn.dataset.platform);
    if (isLocalServer()) runDiscoverVideos();
  });

  async function runDiscoverVideos() {
    const query = $("#discover-query").value.trim();
    const mode = $("#discover-mode").value;
    const activeNiche = niches.find((n) => n.id === selectedNicheId) || niches[0];
    if (!query) return toast("Hãy nhập từ khóa hoặc bấm vào 1 nhánh chủ đề con ở trên.");
    if (!isLocalServer()) return toast("Hãy mở bằng start-studio.bat (http://localhost:3000) để tự quét video!");

    const isTT = discoverPlatform === "tiktok";
    const btn = $("#btn-discover-videos");
    const box = $("#discover-results");
    btn.disabled = true;
    btn.textContent = isTT ? "⏳ Đang quét video đối thủ TikTok Mỹ..." : "⏳ Đang quét video YouTube Mỹ...";
    box.innerHTML = `<div class="card" style="grid-column:1 / -1"><p class="muted" style="margin:0">Đang tìm các video đang nổi bật trên <b>${isTT ? "TikTok Mỹ" : "YouTube Mỹ"}</b> cho từ khóa <code>${esc(query)}</code>...</p></div>`;

    try {
      const endpoint = isTT ? "/api/discover-tiktok-videos" : "/api/discover-videos";
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, mode, nicheName: activeNiche?.name || "" })
      });
      const data = await parseApiJson(resp);
      if (!data.videos?.length) {
        const fb = data.fallbackLinks || {
          youtubeSearch: `https://www.youtube.com/results?search_query=${encodeURIComponent(query)}`,
          tiktokTag: `https://www.tiktok.com/tag/${encodeURIComponent(query.toLowerCase().replace(/[^a-z0-9]/g, ""))}`,
          googleTikTok: `https://www.google.com/search?q=${encodeURIComponent(`site:tiktok.com/@ "${query}"`)}`
        };
        box.innerHTML = `<div class="card" style="grid-column:1 / -1">
          <p style="margin:0 0 10px">Chưa quét được video cho cụm từ <code>${esc(query)}</code> — bạn có thể bấm <strong>mở trực tiếp YouTube / TikTok</strong> bên dưới để chọn 1 video bất kỳ rồi copy link dán vào <b>Bước 1C</b>:</p>
          <div class="btn-row">
            <a class="btn tiny success" href="${esc(fb.youtubeSearch || ("https://www.youtube.com/results?search_query=" + encodeURIComponent(query)))}" target="_blank" rel="noopener">🎬 Mở tìm trực tiếp trên YouTube Mỹ ↗</a>
            <a class="btn tiny primary" href="${esc(fb.tiktokTag)}" target="_blank" rel="noopener">🎵 Mở Hashtag trên TikTok ↗</a>
            <a class="btn tiny secondary" href="${esc(fb.googleTikTok)}" target="_blank" rel="noopener">🔎 Tìm Video TikTok qua Google ↗</a>
          </div>
        </div>`;
        return;
      }

      const fallbackNoteBar = data.usedFallbackNote ? `
        <div class="score-box warn" style="grid-column:1 / -1;margin:0;padding:8px 12px;font-size:12.5px">
          💡 <strong>Tự động nới bộ lọc:</strong> ${esc(data.usedFallbackNote)}
        </div>` : "";

      const ttLiveBar = isTT && data.fallbackLinks ? `
        <div class="trim-box" style="grid-column:1 / -1;margin:0;border-color:rgba(124,92,255,0.45)">
          <div class="row-between" style="margin-bottom:6px">
            <strong style="font-size:13px;color:var(--accent-2)">🎵 Mở trực tiếp kho Video TikTok Mỹ + Dán link TikTok đối thủ vào Bước 1C</strong>
            <div class="btn-row">
              <a class="btn tiny primary" href="${esc(data.fallbackLinks.tiktokTag)}" target="_blank" rel="noopener">🎵 Mở Hashtag TikTok ↗</a>
              <a class="btn tiny secondary" href="${esc(data.fallbackLinks.googleTikTok)}" target="_blank" rel="noopener">🔎 Soi Video TikTok qua Google ↗</a>
            </div>
          </div>
          <small class="muted">Bên dưới là các <strong>video dọc 9:16 chuẩn TikTok/Shorts Mỹ</strong> đang hút view cho từ khóa này (bấm chọn phân tích ngay) — hoặc mở nút <b>Mở Hashtag TikTok ↗</b> ở trên, copy link video đối thủ <code>tiktok.com/@.../video/...</code> dán vào <b>Bước 1C</b> bên dưới để máy đọc trực tiếp qua TikTok oEmbed chính chủ!</small>
        </div>` : "";

      box.innerHTML = fallbackNoteBar + ttLiveBar + data.videos.map((v) => `
        <article class="niche-card" style="padding:13px">
          <div class="yt-preview-row" style="margin-bottom:8px;align-items:flex-start">
            ${v.thumbProxy ? `<img class="yt-thumb" src="${esc(v.thumbProxy)}" alt="Thumbnail" style="width:130px;object-fit:cover">` : ""}
            <div style="flex:1;min-width:160px">
              <div class="niche-meta" style="margin-bottom:4px">
                <span class="pill ${isTT ? "cat" : "good"}">${isTT ? "🎵 Format TikTok 9:16" : "🎬 YouTube Mỹ"} · ${v.score}/100</span>
                <span class="pill good">${isTT ? "Học Hook 3s + Đào sâu 65s" : `Tách được ~${v.episodePotential} tập TikTok`}</span>
              </div>
              <strong style="font-size:13.5px;display:block;line-height:1.35">${esc(v.title)}</strong>
              <small class="muted" style="display:block;margin-top:3px">${esc(v.channel)} · ${esc(v.viewText)} · ${esc(v.lengthText)} · ${esc(v.publishedText)}</small>
              ${v.hashtags?.length ? `<div style="margin-top:4px;font-size:11.5px;color:var(--accent-2)">${esc(v.hashtags.slice(0, 4).join(" "))}</div>` : ""}
            </div>
          </div>
          <p class="kv" style="font-size:12.5px;margin-bottom:8px">${esc(v.pickReason)}</p>
          <div class="btn-row" style="margin-top:auto">
            <button type="button" class="btn tiny primary" data-analyze-discovered="${esc(v.url)}">🤖 Chọn &amp; Phân Tích Video Này Ngay →</button>
            <a class="btn tiny ghost" href="${esc(v.url)}" target="_blank" rel="noopener">Xem gốc ↗</a>
          </div>
        </article>
      `).join("");
      toast(`✓ Đã quét ra ${data.videos.length} video ${isTT ? "TikTok Mỹ" : "YouTube Mỹ"} đáng làm!`);
    } catch (err) {
      box.innerHTML = `<div class="score-box fail" style="grid-column:1 / -1;margin:0"><strong>Lỗi quét video:</strong> ${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = isTT ? "🎵 Quét Video Đối Thủ TikTok Mỹ Ngay" : "🔥 Quét Video YouTube Mỹ Cho Ngách Này";
    }
  }

  $("#sourcing-subtopics").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-subtopic]");
    if (!btn) return;
    $("#discover-query").value = btn.dataset.subtopic;
    runDiscoverVideos();
  });

  $("#btn-discover-videos").addEventListener("click", runDiscoverVideos);

  $("#discover-results").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-analyze-discovered]");
    if (!btn) return;
    $("#radar-url").value = btn.dataset.analyzeDiscovered;
    $("#viral-radar-card").scrollIntoView({ behavior: "smooth", block: "start" });
    $("#viral-radar-form").requestSubmit();
  });

  // ======================================================
  // STEP 1C: AUTO YOUTUBE ANALYZER
  // ======================================================
  $("#btn-demo-yt-link").addEventListener("click", () => {
    $("#radar-url").value = "https://www.youtube.com/watch?v=aircAruvnKk";
    toast("Đã điền link YouTube mẫu — bấm '🤖 Quét & Tự Phân Tích Video Này Ngay'!");
  });

  $("#viral-radar-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = $("#radar-url").value.trim();
    const nicheName = $("#radar-niche").value;
    if (!isLocalServer()) return toast("Mở bằng start-studio.bat (http://localhost:3000) để tự đọc link YouTube & TikTok!");

    const isTikTok = /tiktok\.com/i.test(url);
    const btn = $("#btn-run-radar");
    btn.disabled = true;
    btn.textContent = isTikTok
      ? "⏳ Đang đọc video TikTok đối thủ & viết kịch bản đào sâu 65s..."
      : "⏳ Máy đang đọc kênh YouTube, độ viral & viết kịch bản giữ chân 3-5s đầu...";
    const box = $("#radar-result");
    box.classList.remove("hidden");
    box.innerHTML = `<p class="muted">Đang kết nối ${isTikTok ? "TikTok" : "YouTube"}...</p>`;

    try {
      const endpoint = isTikTok ? "/api/analyze-tiktok" : "/api/analyze-youtube";
      const resp = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url, nicheName })
      });
      const data = await parseApiJson(resp);
      lastRadarPayload = data;
      renderAutoRadarReport(data);
      toast(`✓ Đã phân tích xong video ${isTikTok ? "TikTok" : "YouTube"}!`);
    } catch (err) {
      box.innerHTML = `<div class="score-box fail" style="margin:0"><strong>Lỗi:</strong> ${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "🤖 Quét & Phân Tích Ngay";
    }
  });

  function renderAutoRadarReport({ meta, analysis, autoPlan }) {
    const verdictClass = analysis.verdict.code === "GO" ? "pass" : analysis.verdict.code === "CAUTION" ? "warn" : "fail";
    const viewsStr = meta.views > 0 ? meta.views.toLocaleString("vi-VN") + " lượt xem" : "Không công khai";
    const durMin = meta.durationSec > 0 ? `${Math.floor(meta.durationSec / 60)}p ${meta.durationSec % 60}s` : "—";

    const box = $("#radar-result");
    box.innerHTML = `
      <div class="score-box ${verdictClass}" style="margin:0 0 12px">
        <strong>${esc(analysis.verdict.title)}</strong><br>${esc(analysis.verdict.detail)}
      </div>
      <div class="yt-preview-row">
        <img class="yt-thumb" src="${esc(meta.thumbProxy)}" alt="Thumbnail YouTube">
        <div style="flex:1;min-width:220px">
          <div class="niche-meta" style="margin-bottom:6px">
            <span class="pill cat">Kênh: ${esc(meta.channel)}</span>
            <span class="pill good">Điểm Viral: ${analysis.viralScore}/100</span>
            <span class="pill">👁 ${esc(viewsStr)}</span>
            <span class="pill">⏱ ${esc(durMin)}</span>
            ${meta.publishDate ? `<span class="pill">📅 ${esc(meta.publishDate)}</span>` : ""}
          </div>
          <h3 style="margin-bottom:4px">${esc(meta.title)}</h3>
          <p class="kv" style="margin:0"><b>Độ Viral gần đây:</b> ${esc(analysis.recentTrendLabel)}</p>
        </div>
      </div>
      <div class="viral-box" style="margin-bottom:10px">
        <strong style="display:block;margin-bottom:4px;color:var(--accent-2)">🔥 Vì sao video này lên xu hướng?</strong>
        <ul class="bullet-list" style="margin:0">${analysis.viralReasons.map((r) => `<li style="margin-bottom:4px">${esc(r)}</li>`).join("")}</ul>
      </div>
      <div class="trim-box" style="margin-bottom:10px">
        <strong style="font-size:13px;display:block;margin-bottom:5px">🔎 Từ khóa trọng tâm <code>${esc(meta.coreKeyword)}</code> — Người Mỹ đang tìm:</strong>
        ${analysis.liveSuggestions?.length ? analysis.liveSuggestions.map((s) => `<span class="pill" style="margin:3px 4px 0 0">${esc(s)}</span>`).join("") : `<span class="muted">Ít cụm tìm kiếm trực tiếp.</span>`}
      </div>
      <div class="trigger-grid" style="margin-bottom:12px">
        <div class="trigger-chip"><strong>🏛 Chính trị: <span class="pill ${analysis.politics.level}" style="padding:1px 7px">${esc(analysis.politics.label)}</span></strong>${esc(analysis.politics.advice)}</div>
        <div class="trigger-chip"><strong>⛪ Tôn giáo: <span class="pill ${analysis.religion.level}" style="padding:1px 7px">${esc(analysis.religion.label)}</span></strong>${esc(analysis.religion.advice)}</div>
        <div class="trigger-chip" style="grid-column:1 / -1"><strong>🌟 Người nổi tiếng / Hãng lớn: <span class="pill ${analysis.celebrity.level}" style="padding:1px 7px">${esc(analysis.celebrity.label)}</span></strong>${esc(analysis.celebrity.advice)}</div>
      </div>
      <div class="trim-box" style="border-color:rgba(46,229,157,0.4);margin-bottom:12px">
        <strong style="color:var(--green);display:block;margin-bottom:4px">👁 Kịch bản Giữ Chân Khán Giả (${autoPlan.sceneCount} cảnh · ${autoPlan.totalSec}s):</strong>
        <p class="muted" style="margin:0 0 6px">${esc(autoPlan.reasonForScenes)}</p>
        <p class="kv" style="margin:0"><b>Hook 3–5s đầu:</b> <code>${esc(autoPlan.scenes[0]?.title || "")}</code></p>
      </div>
      <div class="btn-row">
        <button type="button" class="btn primary" id="btn-go-plus7-from-radar">✍️ Đọc Kịch Bản Đối Thủ &amp; Viết Bản Gốc +7% (Chia Tập · Vẽ Ảnh Từng Câu) ↓</button>
        <button type="button" class="btn success" id="btn-accept-to-studio">🚀 Chốt nhanh sang Xưởng Video →</button>
      </div>
    `;
    $("#btn-go-plus7-from-radar").addEventListener("click", () => {
      $("#plus7-script-card").scrollIntoView({ behavior: "smooth", block: "start" });
      runRewritePlus7();
    });
    $("#btn-accept-to-studio").addEventListener("click", () => applyRadarToStudio({ meta, analysis, autoPlan }));
  }

  async function applyRadarToStudio({ meta, autoPlan }) {
    currentMeta = {
      platform: meta.platform || "youtube",
      sourceCredit: meta.channel,
      viewsLabel: meta.platform === "tiktok"
        ? "Viral TikTok US"
        : (meta.views > 0 ? (meta.views >= 1e6 ? (meta.views / 1e6).toFixed(1) + "M views" : Math.round(meta.views / 1000) + "K views") : ""),
      title: meta.title,
      thumbProxy: meta.thumbProxy || "",
      thumbUrl: meta.thumbUrl || "",
      videoId: meta.videoId || "",
      visualStyle: selectedVisualStyle,
      clipStart: 0,
      clipEnd: 5
    };
    currentPlan = JSON.parse(JSON.stringify(autoPlan));
    clearManualVideoOverride(false);
    await engine.setThumbUrl(meta.thumbProxy);

    hasVoice = false;
    voiceDirty = true;
    lastVoiceBlob = null;
    lastVoiceDuration = 0;
    await engine.setVoiceBlob(null);
    $("#voice-ready-pill").textContent = "Sẽ tự tạo giọng khi Xem/Xuất";
    $("#voice-ready-pill").className = "pill warn";

    const banner = $("#handoff-banner");
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <strong>✓ Đã nạp video đối thủ:</strong> <code>${esc(meta.channel)}</code> — <em>${esc(meta.title)}</em>.<br>
      👉 Bấm thẳng <b>🔄 Chạy Vòng Lặp Tự Edit (edit1→edit2...) Đạt &ge; 96 &amp; Đẩy Drive</b> ở Ô 3 bên phải để máy tự dựng, tự kiểm duyệt, xóa bản lỗi và đẩy bản đạt chuẩn lên Google Drive!
    `;
    switchTab("studio");
    refreshStudioUI();
    buildSentencesFromCurrentPlan(true);
    toast("✓ Đã nạp xong sang Xưởng & tự động đạo diễn từng câu!");
  }

  // ======================================================
  // STEP 2: VOICES, SCENES & PROMISE-BASED RENDERER
  // ======================================================
  function markVoiceDirty() {
    voiceDirty = true;
    $("#voice-ready-pill").textContent = "Sẽ tự tạo giọng mới khi Xem/Xuất";
    $("#voice-ready-pill").className = "pill warn";
    updateReadyStrip();
  }

  function initVoicesAndBgm() {
    const vSel = $("#voice-select");
    vSel.innerHTML = window.VIBE_DATA.viralVoices.map((v) => `<option value="${esc(v.id)}">${esc(v.name)}</option>`).join("");
    vSel.value = "en-US-BrianNeural";
    const updateVoiceDesc = () => {
      const v = window.VIBE_DATA.viralVoices.find((x) => x.id === vSel.value);
      if (v) $("#voice-desc").innerHTML = `<b>Phong cách:</b> ${esc(v.style)} · <b>Hợp nhất cho:</b> ${esc(v.bestFor)}`;
    };
    vSel.addEventListener("change", () => { updateVoiceDesc(); markVoiceDirty(); });
    $("#voice-rate").addEventListener("change", markVoiceDirty);
    updateVoiceDesc();

    const bSel = $("#bgm-select");
    bSel.innerHTML = window.VIBE_DATA.royaltyFreeBgm.map((b) => `<option value="${esc(b.id)}">${esc(b.name)}</option>`).join("");
    const updateBgmDesc = () => {
      const b = window.VIBE_DATA.royaltyFreeBgm.find((x) => x.id === bSel.value);
      if (b) $("#bgm-desc").textContent = b.desc;
      updateReadyStrip();
    };
    bSel.addEventListener("change", updateBgmDesc);
    updateBgmDesc();
  }

  async function requestTTS(text, voice, rate) {
    if (!isLocalServer()) throw new Error("Hãy mở bằng start-studio.bat (http://localhost:3000) để Python edge-tts tạo giọng Mỹ!");
    const resp = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, voice, rate })
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.error || "Lỗi tạo giọng đọc.");
    }
    return await resp.blob();
  }

  async function ensureVoiceReady(force = false) {
    if (hasVoice && !voiceDirty && !force && lastVoiceBlob) return true;
    const voice = $("#voice-select").value;
    const rate = $("#voice-rate").value;
    const fullText = currentPlan.scenes.map((s) => (s.spoken || `${s.title}. ${s.body || (s.steps || []).join(". ")}`).trim()).filter(Boolean).join(" ");

    const btn = $("#btn-gen-voice");
    btn.disabled = true;
    btn.textContent = "⏳ Đang tự tạo giọng đọc Mỹ (.mp3)...";
    $("#voice-ready-pill").textContent = "⏳ Đang tạo giọng Mỹ...";
    $("#voice-ready-pill").className = "pill cat";

    try {
      const mp3Blob = await requestTTS(fullText, voice, rate);
      const dur = await engine.setVoiceBlob(mp3Blob);
      lastVoiceBlob = mp3Blob;
      lastVoiceDuration = dur;
      hasVoice = true;
      voiceDirty = false;
      if (voiceUrl) URL.revokeObjectURL(voiceUrl);
      voiceUrl = URL.createObjectURL(mp3Blob);
      const audio = $("#voice-preview-audio");
      audio.src = voiceUrl;
      audio.classList.remove("hidden");
      const dlVoice = $("#btn-download-voice-mp3");
      dlVoice.href = voiceUrl;
      dlVoice.classList.remove("hidden");
      $("#voice-ready-pill").textContent = `✓ Đã ghép giọng thật (${Math.round(dur)}s)`;
      $("#voice-ready-pill").className = "pill good";
      updateReadyStrip();
      return true;
    } catch (err) {
      $("#voice-ready-pill").textContent = "⚠ Lỗi tạo giọng";
      $("#voice-ready-pill").className = "pill bad";
      toast("⚠ " + err.message);
      return false;
    } finally {
      btn.disabled = false;
      btn.textContent = "🎙 Tự Tạo Giọng Đọc Cho Toàn Bộ Video (.mp3)";
    }
  }

  $("#btn-audition-voice").addEventListener("click", async () => {
    const v = window.VIBE_DATA.viralVoices.find((x) => x.id === $("#voice-select").value);
    const btn = $("#btn-audition-voice");
    btn.disabled = true;
    btn.textContent = "⏳ Đang tạo mẫu...";
    try {
      const mp3Blob = await requestTTS(v.sampleText, v.id, $("#voice-rate").value);
      const audio = $("#voice-preview-audio");
      audio.src = URL.createObjectURL(mp3Blob);
      audio.classList.remove("hidden");
      audio.play().catch(() => {});
    } catch (err) { toast(err.message); }
    finally { btn.disabled = false; btn.textContent = "🔊 Nghe thử giọng này"; }
  });

  $("#btn-gen-voice").addEventListener("click", async () => {
    if (await ensureVoiceReady(true)) toast(`✓ Tạo xong giọng Mỹ (${Math.round(lastVoiceDuration)}s)!`);
  });

  function renderDynamicScenes() {
    const list = $("#dynamic-scene-list");
    $("#scene-reason-text").textContent = currentPlan.reasonForScenes || "";
    list.innerHTML = currentPlan.scenes.map((sc, i) => `
      <div class="scene-card" data-scene-idx="${i}">
        <div class="scene-head">
          <span class="scene-tag">${esc(sc.label || ("Cảnh " + (i + 1)))}</span>
          <label style="margin:0;width:95px">Giây<input type="number" data-field="dur" min="3" max="35" value="${sc.dur}"></label>
        </div>
        <label>Tiêu đề trên màn hình<input data-field="title" value="${esc(sc.title || "")}"></label>
        ${sc.type === "chart" ? `
          <div class="grid-2">
            <label>Cột Đỏ<input data-field="chartLabelA" value="${esc(sc.chartLabelA || "")}"></label>
            <label>% Cột Đỏ<input type="number" data-field="chartValA" min="1" max="100" value="${sc.chartValA || 24}"></label>
            <label>Cột Xanh<input data-field="chartLabelB" value="${esc(sc.chartLabelB || "")}"></label>
            <label>% Cột Xanh<input type="number" data-field="chartValB" min="1" max="100" value="${sc.chartValB || 91}"></label>
          </div>` : ""}
        ${sc.type === "steps"
          ? `<label>3 bước (mỗi bước 1 dòng)<textarea data-field="steps" rows="3">${esc((sc.steps || []).join("\n"))}</textarea></label>`
          : `<label>Nội dung chữ chạy trên cảnh<textarea data-field="body" rows="2">${esc(sc.body || "")}</textarea></label>`}
        <label>Lời đọc tiếng Anh (6 giọng Mỹ sẽ đọc)<textarea data-field="spoken" rows="2">${esc(sc.spoken || "")}</textarea></label>
      </div>
    `).join("");
    updateDurationBadge();
  }

  $("#dynamic-scene-list").addEventListener("input", (e) => {
    const card = e.target.closest("[data-scene-idx]");
    if (!card) return;
    const sc = currentPlan.scenes[Number(card.dataset.sceneIdx)];
    const field = e.target.dataset.field;
    if (!sc || !field) return;
    if (field === "dur" || field === "chartValA" || field === "chartValB") sc[field] = Number(e.target.value) || 1;
    else if (field === "steps") sc.steps = e.target.value.split("\n").map((s) => s.trim()).filter(Boolean);
    else sc[field] = e.target.value;
    if (field === "spoken") markVoiceDirty();
    updateDurationBadge();
    if (!engine.playing) engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value === "fast", isCapCutPolishOn());
  });

  function updateDurationBadge() {
    const tot = Math.round(currentPlan.scenes.reduce((s, x) => s + (Number(x.dur) || 0), 0));
    currentPlan.totalSec = tot;
    const b = $("#total-duration-badge");
    b.textContent = tot >= 60 ? `${currentPlan.scenes.length} cảnh · ${tot}s (Đạt >= 60s)` : `${currentPlan.scenes.length} cảnh · ${tot}s (Thiếu — cần >= 60s)`;
    b.className = "pill " + (tot >= 60 ? "good" : "warn");
    updateReadyStrip();
  }

  function updateReadyStrip() {
    const visualStatus = sourceVideo.src ? "Clip .mp4 riêng" : currentMeta.thumbProxy ? `Ảnh HD YouTube (${currentMeta.sourceCredit})` : "Khung phân tích mẫu";
    const bgmObj = window.VIBE_DATA.royaltyFreeBgm.find((b) => b.id === $("#bgm-select").value);
    const voiceObj = window.VIBE_DATA.viralVoices.find((v) => v.id === $("#voice-select").value);
    const styleObj = (window.VIBE_DATA.videoVisualStyles || []).find((x) => x.id === selectedVisualStyle);
    $("#ready-strip").innerHTML = `
      <div>🎭 <b>Phong cách dựng:</b> ${esc(styleObj ? `${styleObj.icon} ${styleObj.name}` : "Người thật 3.8s")}</div>
      <div>🟢 <b>Hình ảnh Cảnh 1:</b> ${esc(visualStatus)}</div>
      <div>🟢 <b>Kịch bản giữ chân:</b> ${currentPlan.scenes.length} cảnh · ${currentPlan.totalSec}s</div>
      <div>${hasVoice && !voiceDirty ? "🟢" : "🔵"} <b>Giọng đọc Mỹ:</b> ${hasVoice && !voiceDirty ? `Sẵn sàng (${Math.round(lastVoiceDuration)}s)` : `Tự tạo ${esc(voiceObj?.name || "")} khi chạy`}</div>
      <div>${isCapCutPolishOn() ? "🟢" : "🟡"} <b>Tự Edit CapCut:</b> ${isCapCutPolishOn() ? "Bật (SFX + Pop Captions + Zoom 3s)" : "Đang tắt (nên bật để đạt >= 96 điểm)"}</div>
      <div>🟢 <b>Nhạc nền sạch:</b> ${esc(bgmObj ? bgmObj.name : "Tắt")}</div>
    `;
  }

  function refreshStudioUI() {
    renderDynamicScenes();
    updateReadyStrip();
    if (!engine.playing) engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value === "fast", isCapCutPolishOn());
  }

  function clearManualVideoOverride(notify = true) {
    if (sourceVideoUrl) { URL.revokeObjectURL(sourceVideoUrl); sourceVideoUrl = null; }
    sourceVideo.removeAttribute("src");
    sourceVideo.load();
    $("#source-video-wrap").classList.add("hidden");
    $("#source-video-input").value = "";
    updateReadyStrip();
    if (notify) { engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value === "fast", isCapCutPolishOn()); toast("Đã dùng lại ảnh YouTube tự động."); }
  }

  $("#source-video-input").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (sourceVideoUrl) URL.revokeObjectURL(sourceVideoUrl);
    sourceVideoUrl = URL.createObjectURL(file);
    sourceVideo.src = sourceVideoUrl;
    $("#source-video-wrap").classList.remove("hidden");
    sourceVideo.onloadeddata = () => {
      currentMeta.clipStart = Number($("#clip-start").value) || 0;
      currentMeta.clipEnd = currentMeta.clipStart + (Number($("#clip-len").value) || 4);
      sourceVideo.currentTime = currentMeta.clipStart;
      setTimeout(() => { updateReadyStrip(); engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value === "fast", isCapCutPolishOn()); }, 120);
    };
  });

  $("#btn-clear-override-video").addEventListener("click", () => clearManualVideoOverride(true));
  ["clip-start", "clip-len", "render-mode", "chk-capcut-polish"].forEach((id) => {
    $("#" + id).addEventListener("input", () => {
      currentMeta.clipStart = Number($("#clip-start").value) || 0;
      currentMeta.clipEnd = currentMeta.clipStart + Math.min(6, Math.max(2, Number($("#clip-len").value) || 4));
      updateReadyStrip();
      if (!engine.playing) engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value === "fast", isCapCutPolishOn());
    });
  });

  function setRenderBusy(busy) {
    $("#btn-preview-live").disabled = busy;
    $("#btn-export-video").disabled = busy;
    $("#btn-render-real-mp4").disabled = busy;
    $("#btn-auto-loop-96").disabled = busy;
    $("#btn-retry-loop-step3").disabled = busy;
  }

  // ======================================================
  // REAL-HUMAN B-ROLL LIBRARY & PRO FFmpeg MP4 SPLICER (SYNCED ALL 10 NICHES + CUSTOM)
  // ======================================================
  function getKeywordsForSelectedNiche() {
    const activeNiche = niches.find((n) => n.id === selectedNicheId);
    const mapped = window.VIBE_DATA.nicheBrollKeywords && window.VIBE_DATA.nicheBrollKeywords[selectedNicheId];
    if (mapped && mapped.length) return mapped;
    // Derive English keywords dynamically for any custom niche added by the user!
    const raw = (activeNiche?.youtubeSearchQuery || activeNiche?.name || "people office laptop").toLowerCase();
    const stop = new Set(["for", "the", "and", "with", "how", "why", "tips", "usa", "us", "tutorial", "explained", "best", "under", "from", "your"]);
    const derived = raw.replace(/[^a-z0-9\s]/g, " ").split(/\s+/).filter((w) => w.length >= 3 && !stop.has(w)).slice(0, 6);
    return derived.length ? derived : ["people", "office", "phone", "laptop", "coffee", "walking"];
  }

  function renderBrollStrip() {
    const pill = $("#broll-count-pill");
    pill.textContent = `${activeBrollClips.length} clip người thật`;
    pill.className = "pill " + (activeBrollClips.length >= 4 ? "good" : "warn");
    $("#broll-strip").innerHTML = activeBrollClips.length
      ? activeBrollClips.map((c, i) => `<span class="pill good">🎞 #${i + 1} ${esc(c.name)}</span>`).join("")
      : `<span class="muted" style="font-size:12.5px">Ngách này chưa có clip trong ổ cứng — bấm <b>🌐 Tự Tải 6 Clip Người Thật</b> (hoặc bấm <b>🔄 Đồng Bộ Sẵn Cả 10 Ngách</b>, hoặc vòng lặp &ge;96 sẽ tự tải!).</span>`;
    if (engine && typeof engine.setBrollClips === "function") {
      engine.setBrollClips(activeBrollClips);
    }
    updateReadyStrip();
  }

  async function loadBrollStatusForNiche(nicheId) {
    if (!isLocalServer()) { activeBrollClips = []; renderBrollStrip(); return; }
    try {
      const resp = await fetch(`/api/broll-status?nicheId=${encodeURIComponent(nicheId)}&all=1`);
      const data = await parseApiJson(resp);
      activeBrollClips = data.clips || [];
      const syncPill = $("#broll-sync-all-pill");
      if (syncPill && typeof data.readyNiches === "number") {
        syncPill.textContent = `Đã đồng bộ ${data.readyNiches}/${data.totalBuiltIn} ngách`;
        syncPill.className = "pill " + (data.readyNiches >= data.totalBuiltIn ? "good" : "cat");
      }
      renderBrollStrip();
    } catch {
      renderBrollStrip();
    }
  }

  async function ensureRealHumanBroll(force = false) {
    if (!force && activeBrollClips.length >= 4) return true;
    if (!isLocalServer()) {
      toast("Mở bằng start-studio.bat (http://localhost:3000) để tự tải kho video người thật!");
      return false;
    }
    const activeNiche = niches.find((n) => n.id === selectedNicheId);
    const btn = $("#btn-fetch-human-broll");
    btn.disabled = true;
    btn.textContent = "⏳ Đang tải 6 clip video người thật miễn phí (Mixkit)...";
    try {
      const kws = getKeywordsForSelectedNiche();
      const resp = await fetch("/api/fetch-broll", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ nicheId: selectedNicheId, keywords: kws, fallbackQuery: activeNiche?.youtubeSearchQuery || "", force })
      });
      const data = await parseApiJson(resp);
      activeBrollClips = data.clips || [];
      renderBrollStrip();
      loadBrollStatusForNiche(selectedNicheId);
      toast(`✓ Đã nạp ${activeBrollClips.length} clip video người thật cho ngách đang chọn!`);
      return activeBrollClips.length >= 1;
    } catch (err) {
      toast("Lỗi tải B-roll người thật: " + err.message);
      return false;
    } finally {
      btn.disabled = false;
      btn.textContent = "🌐 Tự Tải 6 Clip Người Thật Cho Ngách Này";
    }
  }

  $("#btn-fetch-human-broll").addEventListener("click", () => ensureRealHumanBroll(true));

  $("#btn-sync-all-broll").addEventListener("click", async () => {
    if (!isLocalServer()) return toast("Mở qua start-studio.bat (http://localhost:3000) để đồng bộ 10 ngách!");
    const btn = $("#btn-sync-all-broll");
    btn.disabled = true;
    btn.textContent = "⏳ Đang đồng bộ B-roll người thật cho cả 10 ngách (chờ ~30–60s)...";
    try {
      const payloadNiches = niches.map((n) => ({
        id: n.id,
        keywords: (window.VIBE_DATA.nicheBrollKeywords && window.VIBE_DATA.nicheBrollKeywords[n.id]) || [],
        fallbackQuery: n.youtubeSearchQuery || n.name
      }));
      const resp = await fetch("/api/sync-all-broll", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ niches: payloadNiches })
      });
      const data = await parseApiJson(resp);
      await loadBrollStatusForNiche(selectedNicheId);
      toast(`✅ Đã đồng bộ xong kho clip người thật cho ${data.readyCount}/${data.total} ngách!`);
    } catch (err) {
      toast("Lỗi đồng bộ 10 ngách: " + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "🔄 Đồng Bộ Sẵn B-Roll Cả 10 Ngách";
    }
  });

  $("#broll-upload-input").addEventListener("change", async (e) => {
    const files = Array.from(e.target.files || []);
    if (!files.length || !isLocalServer()) return;
    for (const f of files) {
      try {
        const b64 = await blobToBase64(f);
        const resp = await fetch("/api/upload-broll", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ nicheId: selectedNicheId, fileName: f.name, base64: b64 })
        });
        const data = await parseApiJson(resp);
        if (data.clip) activeBrollClips.unshift(data.clip);
      } catch (err) { toast("Lỗi thêm clip: " + err.message); }
    }
    renderBrollStrip();
    toast(`✓ Đã thêm ${files.length} video/ảnh người thật vào kho cắt ghép!`);
  });

  function renderVisualStylePicker() {
    const list = window.VIBE_DATA.videoVisualStyles || [];
    const wrap = $("#visual-style-picker");
    if (!wrap) return;
    currentMeta.visualStyle = selectedVisualStyle;
    const active = list.find((s) => s.id === selectedVisualStyle) || list[0];
    const pill = $("#active-visual-style-pill");
    if (pill && active) pill.textContent = `${active.icon} ${active.name.split("(")[0].trim()}`;

    wrap.innerHTML = list.map((st) => {
      const is3D = st.group.includes("3D");
      const isChar = is3D || st.group.includes("2D") || st.group.includes("Nhân Vật");
      const badgeCls = is3D ? "warn" : (isChar ? "cat" : "good");
      const badgeTxt = is3D ? "🧱 3D Đạo Diễn" : (isChar ? "🎬 Đạo Diễn 3D-Depth" : "🎥 Người Thật/Review");
      return `
      <button type="button" class="style-option-card ${st.id === selectedVisualStyle ? "active" : ""}" data-visual-style="${esc(st.id)}">
        <div class="style-option-head">
          <strong>${st.icon} ${esc(st.name)}</strong>
          <span class="pill ${badgeCls}" style="padding:1px 7px;font-size:10.5px">${badgeTxt}</span>
        </div>
        <small>${esc(st.desc)}</small>
      </button>`;
    }).join("");
  }

  $("#visual-style-picker").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-visual-style]");
    if (!btn) return;
    selectedVisualStyle = btn.dataset.visualStyle;
    localStorage.setItem("vibe_visual_style_v8", selectedVisualStyle);
    currentMeta.visualStyle = selectedVisualStyle;
    renderVisualStylePicker();
    updateReadyStrip();
    if (!engine.playing) engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value === "fast", isCapCutPolishOn());
    const st = (window.VIBE_DATA.videoVisualStyles || []).find((x) => x.id === selectedVisualStyle);
    toast(`🎭 Đã chọn phong cách: ${st?.icon || ""} ${st?.name || selectedVisualStyle}`);
  });

  async function renderRealHumanMp4({ renderMode = "full", fileName = "", useSentenceStoryboard = false } = {}) {
    if (!isLocalServer()) throw new Error("Cần mở qua start-studio.bat (http://localhost:3000) để ghép MP4 người thật bằng FFmpeg!");
    if (activeBrollClips.length < 1) {
      const ok = await ensureRealHumanBroll(false);
      if (!ok) throw new Error("Không tải được clip người thật.");
    }

    const activeNiche = niches.find((n) => n.id === selectedNicheId);
    const defaultHandle = roadmapState.channelHandle || currentChannelBp?.suggestedNames?.[0]?.handle || "vibestudio.us";
    const styleObj = (window.VIBE_DATA.videoVisualStyles || []).find((x) => x.id === selectedVisualStyle);
    const sbPayload = useSentenceStoryboard && sentenceStoryboard.length >= 2 ? sentenceStoryboard : [];

    $("#render-progress-wrap").classList.remove("hidden");
    $("#render-bar").style.width = "8%";
    $("#render-pct").textContent = "8%";
    $("#render-status-text").textContent = sbPayload.length
      ? `🎬 Đang khởi động dựng ${sbPayload.length} câu Storyboard thành phim 24fps...`
      : `🎬 Đang khởi động xuất MP4 phong cách ${styleObj?.icon || ""} ${styleObj?.name || selectedVisualStyle}...`;

    const pollTimer = setInterval(async () => {
      try {
        const pr = await fetch("/api/render-progress");
        const pd = await pr.json();
        if (pd && pd.active && typeof pd.pct === "number") {
          $("#render-bar").style.width = Math.max(8, pd.pct) + "%";
          $("#render-pct").textContent = `${pd.pct}%`;
          if (pd.msg) $("#render-status-text").textContent = `⚡ ${pd.msg}`;
        }
      } catch {}
    }, 450);

    let data;
    try {
      const resp = await fetch("/api/render-real-mp4", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          nicheId: selectedNicheId,
          brollKeywords: getKeywordsForSelectedNiche(),
          fallbackQuery: activeNiche?.youtubeSearchQuery || "",
          fileName: fileName || `VIBE_${sbPayload.length ? "STORYBOARD_" : ""}${selectedVisualStyle.toUpperCase()}_${selectedNicheId}_${Date.now()}.mp4`,
          scenes: currentPlan.scenes,
          sentenceStoryboard: sbPayload,
          meta: currentMeta,
          voice: $("#voice-select").value,
          rate: $("#voice-rate").value,
          bgmStyle: $("#bgm-select").value,
          renderMode,
          visualStyle: selectedVisualStyle,
          channelHandle: defaultHandle
        })
      });
      data = await parseApiJson(resp);
    } finally {
      clearInterval(pollTimer);
    }
    const vidResp = await fetch(data.videoUrl);
    const mp4Blob = await vidResp.blob();

    $("#render-bar").style.width = "100%";
    $("#render-pct").textContent = "100%";
    return { blob: mp4Blob, data };
  }

  $("#btn-render-real-mp4").addEventListener("click", async () => {
    const renderMode = $("#render-mode").value;
    setRenderBusy(true);
    $("#export-result").classList.add("hidden");
    try {
      const { blob, data } = await renderRealHumanMp4({ renderMode });
      commitExportedBlob(blob, data.durationSec, {
        fastMode: renderMode !== "full",
        capcutPolish: true,
        editLabel: data.fileName,
        realHumanClips: data.brollClipsUsed,
        realHumanCuts: data.totalCuts,
        isMp4: true
      });
      toast(`✓ Đã xuất xong MP4 cắt ghép người thật (${data.durationSec}s · ${data.totalCuts} cú cắt cảnh · ${data.sizeMB} MB)!`);
    } catch (err) {
      toast("⚠ Lỗi xuất MP4 người thật: " + err.message);
      $("#render-status-text").textContent = "⚠ " + err.message;
    } finally {
      setRenderBusy(false);
    }
  });

  function renderVideoToBlob({ renderMode, fastMode, capcutPolish, statusPrefix }) {
    const mode = renderMode || (fastMode ? "fast" : "full");
    return new Promise((resolve) => {
      let renderedDuration = 0;
      $("#render-progress-wrap").classList.remove("hidden");
      $("#render-status-text").textContent = statusPrefix || "🎬 Đang ghi hình 9:16...";
      engine.playOrRecord(currentPlan, currentMeta, {
        renderMode: mode,
        record: true,
        bgmStyle: $("#bgm-select").value,
        capcutPolish,
        onProgress: (pct, cur, tot) => {
          renderedDuration = tot;
          $("#render-bar").style.width = pct + "%";
          $("#render-pct").textContent = `${pct}% (${Math.floor(cur)}s/${Math.round(tot)}s)`;
        },
        onDone: (blob) => resolve({ blob, renderedDuration })
      });
    });
  }

  function commitExportedBlob(blob, renderedDuration, { fastMode, capcutPolish, editLabel = "", realHumanClips = 0, realHumanCuts = 0, isMp4 = false }) {
    lastExportBlob = blob;
    lastExportInfo = {
      editLabel,
      fastMode,
      capcutPolish,
      isMp4,
      realHumanClips: realHumanClips || 0,
      realHumanCuts: realHumanCuts || 0,
      durationSec: Math.round(renderedDuration),
      sizeMB: Number((blob.size / (1024 * 1024)).toFixed(2)),
      hasVoice: Boolean(lastVoiceBlob) || isMp4,
      voiceDuration: Math.round(lastVoiceDuration || renderedDuration),
      voiceId: $("#voice-select").value,
      voiceName: window.VIBE_DATA.viralVoices.find((v) => v.id === $("#voice-select").value)?.name || "",
      bgmId: $("#bgm-select").value,
      sceneCount: currentPlan.scenes.length,
      hookTitle: currentPlan.scenes[0]?.title || "",
      hookSpoken: currentPlan.scenes[0]?.spoken || "",
      scene2Spoken: currentPlan.scenes[1]?.spoken || "",
      lastCtaSpoken: currentPlan.scenes[currentPlan.scenes.length - 1]?.spoken || "",
      usedCustomMp4: Boolean(sourceVideo.src),
      usedYouTubeThumb: Boolean(currentMeta.thumbProxy),
      aiLabelConfirmed: Boolean(checks.aiLabel)
    };

    if (lastExportUrl) URL.revokeObjectURL(lastExportUrl);
    lastExportUrl = URL.createObjectURL(blob);
    $("#exported-video").src = lastExportUrl;
    $("#download-video-link").href = lastExportUrl;
    const ext = isMp4 ? "mp4" : "webm";
    $("#download-video-link").download = editLabel || `vibe-faceless-us-${fastMode ? "short" : "full"}-${Date.now()}.${ext}`;
    $("#download-video-link").textContent = isMp4 ? "⬇ Tải Video MP4 Người Thật Về Máy (.mp4)" : "⬇ Tải Video Về Máy (.webm)";
    $("#export-result").classList.remove("hidden");
    $("#render-status-text").textContent = isMp4
      ? `✓ Xuất xong MP4 người thật (${lastExportInfo.sizeMB} MB · ${lastExportInfo.durationSec}s · ${lastExportInfo.realHumanCuts} cú cắt cảnh)`
      : `✓ Xuất xong (${lastExportInfo.sizeMB} MB · ${lastExportInfo.durationSec}s · Có giọng Mỹ)`;
  }

  $("#btn-preview-live").addEventListener("click", async () => {
    const renderMode = $("#render-mode").value;
    setRenderBusy(true);
    $("#render-progress-wrap").classList.remove("hidden");
    $("#render-status-text").textContent = "⏳ Đang tự tạo giọng đọc Mỹ...";
    const voiceOk = await ensureVoiceReady(false);
    $("#render-status-text").textContent = voiceOk ? "▶ Đang phát xem trước (có giọng + nhạc + SFX)..." : "▶ Đang phát xem trước...";
    engine.playOrRecord(currentPlan, currentMeta, {
      renderMode,
      record: false,
      bgmStyle: $("#bgm-select").value,
      capcutPolish: isCapCutPolishOn(),
      onProgress: (pct, cur, tot) => {
        $("#render-bar").style.width = pct + "%";
        $("#render-pct").textContent = `${pct}% (${Math.floor(cur)}s/${Math.round(tot)}s)`;
      },
      onDone: () => { setRenderBusy(false); $("#render-status-text").textContent = "Đã chạy xong xem trước."; }
    });
  });

  $("#btn-stop-live").addEventListener("click", () => {
    loopRunning = false;
    engine.stop();
    setRenderBusy(false);
    $("#render-status-text").textContent = "Đã dừng.";
    engine.drawStaticFrame(currentPlan, currentMeta, $("#render-mode").value, isCapCutPolishOn());
  });

  $("#btn-export-video").addEventListener("click", async () => {
    if (!window.MediaRecorder) return toast("Hãy mở bằng Chrome hoặc Edge.");
    const renderMode = $("#render-mode").value;
    const fastMode = renderMode === "fast";
    const capcutPolish = isCapCutPolishOn();
    setRenderBusy(true);
    $("#export-result").classList.add("hidden");
    $("#render-progress-wrap").classList.remove("hidden");
    $("#render-status-text").textContent = "⏳ Đang tự tạo giọng đọc Mỹ...";
    if (!(await ensureVoiceReady(false))) { setRenderBusy(false); return; }

    const { blob, renderedDuration } = await renderVideoToBlob({
      renderMode,
      capcutPolish,
      statusPrefix: renderMode === "short35"
        ? "⚡ Đang xuất Video Ngắn ~35s (kéo Follow kênh mới)..."
        : fastMode ? "🎬 Đang ghi video test..." : "🎬 Đang xuất video đầy đủ (>= 65s)..."
    });
    setRenderBusy(false);
    if (!blob) return;
    commitExportedBlob(blob, renderedDuration, { fastMode, capcutPolish });
    toast("✓ Xuất xong! Chuyển sang Bước 4 để kiểm duyệt >= 96 điểm.");
  });

  // ======================================================
  // AUTO QUALITY LOOP (edit1 -> edit2 -> ... UNTIL ALL 3 >= 96 -> GDRIVE!)
  // ======================================================
  function applyAutoRepairForNextEdit(ev) {
    const fixes = [];

    // 1. Fix Policy < 96: enforce Full Mode (>= 65s), clean BGM, confirm AI label
    if (ev.policyScore < 96) {
      if ($("#render-mode").value !== "full") {
        $("#render-mode").value = "full";
        fixes.push("Chuyển sang chế độ Bản đầy đủ (>= 65 giây) để đủ chuẩn TikTok Creator Rewards");
      }
      if (currentPlan.totalSec < 64) {
        currentPlan.scenes.forEach((sc, i) => { if (i > 0) sc.dur = Math.max(sc.dur, 14); });
        fixes.push("Tăng thời lượng kịch bản vượt mốc 65 giây");
      }
      if ($("#bgm-select").value === "none") {
        $("#bgm-select").value = "doc-pulse";
        fixes.push("Bật nhạc nền gốc 100% không bản quyền");
      }
      checks.aiLabel = true;
      checks.saveRaw = true;
      saveJSON(STORAGE_CHECKS, checks);
      fixes.push("Đánh dấu bật nhãn AI của TikTok khi đăng");
    }

    // 2. Fix Viral & Audience Retention < 96: upgrade 0-5s Hook, Open Loop & Save CTA
    if (ev.viralScore < 96) {
      const viewsLabel = currentMeta.viewsLabel || "1.5M views";
      const s0 = currentPlan.scenes[0];
      if (s0) {
        s0.title = `${viewsLabel.toUpperCase()} — STEAL THIS FORMULA`;
        s0.body = `Why did ${currentMeta.sourceCredit} pull ${viewsLabel}? Stay 60s — I'll teach you the exact 3-step blueprint.`;
        s0.spoken = `Stop scrolling. This video pulled ${viewsLabel}, and it was not luck. Stay for sixty seconds and I will teach you the exact three-step formula behind it so you can use it yourself.`;
      }
      const s1 = currentPlan.scenes[1];
      if (s1) {
        s1.title = "THE SECRET HAPPENS IN SECOND 4";
        s1.spoken = `Most people think it went viral because of the topic. Wrong. The real trick happens in second four, and step three at the end is what locks viewers in.`;
      }
      const last = currentPlan.scenes[currentPlan.scenes.length - 1];
      if (last) {
        last.title = "SAVE THIS BEFORE YOUR NEXT POST";
        last.spoken = `Hit save right now so you do not forget step two. Tell me in the comments: would you test trick one or trick three first?`;
      }
      voiceDirty = true;
      fixes.push("Viết lại Hook 3–5s đầu theo góc nhìn khán giả (nêu số view + hứa dạy công thức) + cài Open Loop & Save CTA");
    }

    // 3. Fix Naturalness / CapCut Polish < 96: enable CapCut Auto-Edit Engine (SFX + Pop Captions + 3s Zoom)
    if (ev.naturalScore < 96) {
      if (!$("#chk-capcut-polish").checked) {
        $("#chk-capcut-polish").checked = true;
      }
      fixes.push("Bật Tự Edit Chuẩn CapCut (Whoosh/Pop SFX chuyển cảnh + Phụ đề Pop chữ to viền đen + Zoom 3s/nhịp + đổi nền từng cảnh)");
    }

    renderDynamicScenes();
    updateReadyStrip();
    return fixes;
  }

  async function runAutoQualityLoop96() {
    if (loopRunning) return;
    if (!window.MediaRecorder) return toast("Hãy mở bằng Chrome hoặc Edge.");
    if (!isLocalServer()) return toast("Cần mở bằng start-studio.bat (http://localhost:3000) để tự lưu/xóa edit1, edit2 và đẩy Google Drive!");

    loopRunning = true;
    setRenderBusy(true);
    $("#loop-log").textContent = "";
    $("#loop-log").classList.remove("hidden");
    $("#gdrive-upload-status").classList.add("hidden");

    const MAX_ATTEMPTS = 4;
    let passed = false;

    try {
      // If user already has a failing video in Step 3, repair immediately before edit1; otherwise render edit1 -> audit -> repair -> edit2
      if (lastExportInfo) {
        const currentEv = evaluateExportedVideo();
        if (currentEv && (currentEv.policyScore < 96 || currentEv.viralScore < 96 || currentEv.naturalScore < 96)) {
          appendLoopLog(`Phát hiện bản hiện tại chưa đạt >= 96 (${currentEv.policyScore}/${currentEv.viralScore}/${currentEv.naturalScore}). Bắt đầu tự sửa lỗi trước khi dựng edit1...`);
          const fixes = applyAutoRepairForNextEdit(currentEv);
          fixes.forEach((f) => appendLoopLog("  → Tự sửa: " + f));
        }
      }

      for (let attempt = 1; attempt <= MAX_ATTEMPTS && loopRunning; attempt++) {
        const editFile = `edit${attempt}.mp4`;
        appendLoopLog(`=== BẮT ĐẦU VÒNG ${attempt}: Cắt ghép video người thật ${editFile} ===`);

        // Ensure real-human B-roll clips are loaded for this niche!
        if (activeBrollClips.length < 4) {
          appendLoopLog("  → Tự động tải 6 clip video người thật miễn phí bản quyền (Mixkit)...");
          const bOk = await ensureRealHumanBroll(false);
          if (!bOk) {
            appendLoopLog("❌ Không tải được clip người thật.");
            break;
          }
        }

        const renderMode = $("#render-mode").value === "fast" ? "full" : $("#render-mode").value;
        const { blob, data } = await renderRealHumanMp4({ renderMode, fileName: editFile });
        if (!blob || !loopRunning) break;

        commitExportedBlob(blob, data.durationSec, {
          fastMode: renderMode !== "full",
          capcutPolish: true,
          editLabel: editFile,
          realHumanClips: data.brollClipsUsed,
          realHumanCuts: data.totalCuts,
          isMp4: true
        });
        appendLoopLog(`Đã dựng xong ${editFile} (${lastExportInfo.sizeMB} MB · ${lastExportInfo.durationSec}s · ${data.brollClipsUsed} clip người thật / ${data.totalCuts} cú cắt). Đang đưa vào Bước 4 kiểm duyệt...`);

        const ev = evaluateExportedVideo();
        renderStep3Review();
        appendLoopLog(`📊 Kết quả kiểm duyệt ${editFile}: Chính sách ${ev.policyScore}/100 | Hút View ${ev.viralScore}/100 | Tự nhiên ${ev.naturalScore}/100`);

        if (ev.policyScore >= 96 && ev.viralScore >= 96 && ev.naturalScore >= 96) {
          passed = true;
          appendLoopLog(`✅ CHÚC MỪNG! ${editFile} ĐẠT >= 96/100 CẢ 3 MỤC! Đang lưu & đẩy lên Google Drive...`);
          const finalName = `PASSED_${editFile.replace(".mp4", "")}_${ev.policyScore}-${ev.viralScore}-${ev.naturalScore}.mp4`;
          const upRes = await uploadPassedVideoToGDrive(finalName);
          appendLoopLog(`☁️ Google Drive: ${upRes.message}`);
          switchTab("policy");
          toast(`✅ ${editFile} đạt >= 96/100 cả 3 mục và đã đẩy Google Drive!`);
          break;
        } else {
          appendLoopLog(`❌ ${editFile} KHÔNG ĐẠT >= 96 → Bỏ bản này, đang tự sửa để dựng edit${attempt + 1}.mp4...`);
          const fixes = applyAutoRepairForNextEdit(ev);
          fixes.forEach((f) => appendLoopLog("  → Tự sửa: " + f));
        }
      }

      if (!passed && loopRunning) {
        appendLoopLog("⚠ Đã hết số vòng lặp tự động tối đa. Hãy kiểm tra yếu tố nhạy cảm (tôn giáo/chính trị) của video gốc ở Bước 1.");
      }
    } catch (err) {
      appendLoopLog("⚠ Lỗi trong vòng lặp: " + err.message);
      toast("Lỗi vòng lặp: " + err.message);
    } finally {
      loopRunning = false;
      setRenderBusy(false);
    }
  }

  $("#btn-auto-loop-96").addEventListener("click", runAutoQualityLoop96);
  $("#btn-retry-loop-step3").addEventListener("click", () => {
    switchTab("studio");
    runAutoQualityLoop96();
  });

  $("#btn-save-project").addEventListener("click", () => {
    downloadFile(`vibe-project-v4-${Date.now()}.json`, JSON.stringify({ savedAt: new Date().toISOString(), meta: currentMeta, plan: currentPlan, radar: lastRadarPayload }, null, 2), "application/json;charset=utf-8;");
    toast("Đã lưu file dự án gốc (.json).");
  });

  // ======================================================
  // STEP 3: STRICT >= 96 EVALUATOR + VIEWER RETENTION SIMULATION + CAPCUT
  // ======================================================
  function evaluateExportedVideo() {
    if (!lastExportInfo) return null;
    const info = lastExportInfo;
    const radar = lastRadarPayload?.analysis;

    // 1. Policy & Copyright Score (Target >= 96)
    let policyScore = 100;
    const policyIssues = [];
    const policyWins = [];

    if (info.durationSec < 60) {
      policyScore -= 35;
      policyIssues.push(`Thời lượng mới ${info.durationSec}s (< 60s) — CHƯA ĐỦ điều kiện kiếm tiền TikTok Creator Rewards.`);
    } else {
      policyWins.push(`Độ dài ${info.durationSec}s đạt chuẩn > 60s kiếm tiền TikTok Creator Rewards.`);
    }

    if (info.usedCustomMp4) {
      policyScore -= 8;
      policyIssues.push("Có chèn file .mp4 ngoài: chỉ nên cắt 2–6s tắt âm gốc trong khung bình luận.");
    } else {
      policyWins.push("Khung Commentary + đồ họa tự dựng 100% sạch bản quyền hình ảnh.");
    }

    if (info.bgmId !== "none") policyWins.push("Nhạc nền tạo sinh gốc 100% không bản quyền.");
    else { policyScore -= 4; policyIssues.push("Đang tắt nhạc nền — nên bật 1 trong 4 bản nhạc gốc sạch bản quyền."); }

    if (radar?.religion?.hit) {
      policyScore -= 30;
      policyIssues.push("Video gốc dính chủ đề Tôn giáo nhạy cảm → không an toàn kiếm tiền.");
    } else if (radar?.politics?.hit) {
      policyScore -= 4;
      policyIssues.push("Chủ đề có yếu tố kinh tế/chính sách — kịch bản đã chuyển sang trung lập số liệu.");
    } else {
      policyWins.push("Sạch nhạy cảm Chính trị & Tôn giáo — chuẩn Brand-Safe US.");
    }

    if (!checks.aiLabel) {
      policyScore -= 6;
      policyIssues.push("Chưa xác nhận bật nhãn 'AI-generated content' của TikTok khi đăng.");
    } else {
      policyWins.push("Đã xác nhận quy tắc gắn nhãn AI Content chuẩn TikTok.");
    }

    // 2. Viral & Viewer Retention Score (Target >= 96 — judged from REAL US VIEWER POV!)
    let viralScore = 44;
    const viralNotes = [];
    const viewerCritique = [];

    if (info.hasVoice) {
      viralScore += 18;
      viralNotes.push(`Có giọng đọc tiếng Anh Mỹ rõ nét (${info.voiceDuration}s) — giữ tai người nghe ngay giây 1.`);
    } else {
      viewerCritique.push("❌ Thiếu giọng đọc: Khán giả Mỹ sẽ vuốt qua sau 1.5 giây.");
    }

    const hookCombined = `${info.hookTitle} ${info.hookSpoken}`.toLowerCase();
    const hasProofAndPromise = /(views|million|thousand|\d+[km%]|teach|formula|blueprint|how to|copy|steal|secret|stop)/i.test(hookCombined);
    const hookWords = info.hookTitle.trim().split(/\s+/).filter(Boolean).length;

    if (hasProofAndPromise && hookWords <= 10) {
      viralScore += 16;
      viewerCritique.push("✅ 0–5s Đầu (Giữ chân cực mạnh): Đập thẳng vào bằng chứng lượt xem + lời hứa 'dạy đúng công thức' khiến khán giả dừng ngón tay ngay.");
    } else {
      viralScore += 6;
      viewerCritique.push("⚠ 0–5s Đầu chưa đủ sắc: Cần nhấn ngay *tại sao video đó triệu view + tôi sẽ chỉ bạn cách làm* thay vì kể lan man.");
    }

    const hasOpenLoop = /(wrong|secret|second|step 3|step three|nobody|wait|loop|trick)/i.test(info.scene2Spoken || "");
    if (hasOpenLoop) {
      viralScore += 10;
      viewerCritique.push("✅ 5–15s (Open Loop): Có câu phá vỡ suy nghĩ thông thường + nhá hàng bí mật ở bước 3 khiến người xem phải ở lại.");
    } else {
      viralScore += 4;
      viewerCritique.push("⚠ 5–15s thiếu vòng lặp tò mò (Open Loop): Nên nhá hàng bước 3 ở cuối để khán giả không thoát giữa chừng.");
    }

    const hasSaveCta = /(save|comment|tell me|below|honestly|first)/i.test(info.lastCtaSpoken || "");
    if (info.sceneCount >= 5 && hasSaveCta) {
      viralScore += 10;
      viewerCritique.push("✅ Cuối video (Save & Comment): Có 3 bước dễ bấm Lưu (Save) + câu hỏi 2 chiều kích thích bình luận FYP.");
    } else {
      viralScore += 5;
      viewerCritique.push("⚠ Cuối video cần thêm kêu gọi Lưu video (Save) và câu hỏi tranh luận rõ ràng hơn.");
    }
    viralScore = Math.min(99, viralScore);

    // 3. Naturalness / Visual Acting Motion & CapCut Polish Score (Target >= 96 — NO static text slideshows!)
    let naturalScore = 54;
    if (info.hasVoice) naturalScore += 8;
    if (info.capcutPolish) naturalScore += 12;
    const is2DAction = ["blockframe_3d", "wwe_stickman_3d", "stickman", "boxman", "clay", "animal", "noir_detective", "cyber_samurai"].includes(selectedVisualStyle);
    if ((info.realHumanClips || 0) >= 4) {
      naturalScore += 24;
      viewerCritique.push(is2DAction
        ? `✅ Hoạt họa hành động 2D toàn màn hình (nhân vật diễn xuất khớp giọng Mỹ theo từng cảnh, KHÔNG hộp chữ che màn hình) + phụ đề Pop & SFX → giữ mắt khán giả Mỹ cực mạnh!`
        : `✅ Đã cắt ghép ${info.realHumanClips} clip video/ảnh NGƯỜI THẬT (${info.realHumanCuts} cú cắt cảnh) phủ full màn hình không hộp chữ + phụ đề Pop & SFX → chân thật như dựng tay trên CapCut!`);
    } else {
      viewerCritique.push("❌ CHƯA DỰNG BẢN MP4 HOẠT HỌA 2D / NGƯỜI THẬT: Bắt buộc dùng nút '🎬 Xuất Video MP4' hoặc chạy Vòng lặp >= 96 để xuất bản chuyển động thật!");
    }
    naturalScore = Math.min(98, naturalScore);

    const allPassed96 = policyScore >= 96 && viralScore >= 96 && naturalScore >= 96;
    const verdict = allPassed96
      ? { cls: "pass", title: "✅ ĐẠT CHUẨN >= 96/100 CẢ 3 MỤC — Sẵn sàng lưu & đẩy Google Drive!", summary: "Video đạt đủ chuẩn thời lượng >60s, kịch bản giữ chân khán giả từ 3–5s đầu, có giọng Mỹ chuẩn và hiệu ứng Tự Edit CapCut (SFX + Pop Captions + Zoom 3s)." }
      : { cls: "fail", title: "⛔ CHƯA ĐẠT >= 96/100 CẢ 3 MỤC — Cần bấm 'Tự Sửa & Chạy Lại Vòng Lặp'!", summary: "Bấm nút xanh phía trên để máy tự xóa bản chưa đạt, tự khắc phục các mục dưới 96 và dựng lại edit tiếp theo tới khi đạt >= 96." };

    return { policyScore, viralScore, naturalScore, allPassed96, policyIssues, policyWins, viralNotes, viewerCritique, verdict };
  }

  function renderStep3Review() {
    if (!lastExportBlob || !lastExportInfo) return;
    const ev = evaluateExportedVideo();
    if (!ev) return;

    $("#review-video-empty").classList.add("hidden");
    const rv = $("#review-video");
    rv.src = lastExportUrl;
    rv.classList.remove("hidden");
    $("#review-meta-pill").textContent = `${lastExportInfo.editLabel || "Video"} · ${lastExportInfo.durationSec}s · ${lastExportInfo.sizeMB} MB`;

    checks.len60 = lastExportInfo.durationSec >= 60;
    checks.noReup = !lastExportInfo.usedCustomMp4;
    checks.newScript = true;
    checks.audioClean = lastExportInfo.bgmId !== "none";
    checks.noDuetStitch = true;
    saveJSON(STORAGE_CHECKS, checks);
    renderPolicy();

    const colorOf = (n) => (n >= 96 ? "var(--green)" : n >= 80 ? "var(--amber)" : "var(--red)");

    $("#auto-video-audit").innerHTML = `
      <h2>📊 Báo Cáo Kiểm Duyệt (Mục tiêu &ge; 96/100 cả 3 mục)</h2>
      <div class="score-box ${ev.verdict.cls}" style="margin:0 0 12px">
        <strong>${esc(ev.verdict.title)}</strong><br>${esc(ev.verdict.summary)}
      </div>

      <div class="grid-3" style="margin-bottom:12px">
        <div class="trim-box" style="margin:0;text-align:center">
          <small class="muted">1. An toàn Chính sách</small>
          <div style="font-size:26px;font-weight:900;color:${colorOf(ev.policyScore)}">${ev.policyScore}/100</div>
        </div>
        <div class="trim-box" style="margin:0;text-align:center">
          <small class="muted">2. Giữ Chân &amp; Hút View</small>
          <div style="font-size:26px;font-weight:900;color:${colorOf(ev.viralScore)}">${ev.viralScore}/100</div>
        </div>
        <div class="trim-box" style="margin:0;text-align:center">
          <small class="muted">3. Độ Tự Nhiên (CapCut)</small>
          <div style="font-size:26px;font-weight:900;color:${colorOf(ev.naturalScore)}">${ev.naturalScore}/100</div>
        </div>
      </div>

      <div class="viral-box" style="margin-bottom:12px">
        <strong style="color:var(--accent-2);display:block;margin-bottom:6px">👁 Đánh Giá Ở Vị Trí Khán Giả Mỹ (18–40): Họ Có Ở Lại Nghe Hết Không?</strong>
        <ul class="bullet-list" style="margin:0">${ev.viewerCritique.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      </div>

      <div class="grid-2">
        <div class="trim-box" style="margin:0">
          <strong style="color:var(--green);display:block;margin-bottom:6px">✓ Điểm đã đạt chuẩn:</strong>
          <ul class="bullet-list">${[...ev.policyWins, ...ev.viralNotes].map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        </div>
        <div class="trim-box" style="margin:0;border-color:rgba(255,190,79,0.35)">
          <strong style="color:var(--amber);display:block;margin-bottom:6px">⚠ Điểm cần khắc phục để vượt &ge; 96:</strong>
          <ul class="bullet-list">${ev.policyIssues.length ? ev.policyIssues.map((x) => `<li>${esc(x)}</li>`).join("") : "<li>Không còn lỗi chính sách nào!</li>"}</ul>
        </div>
      </div>
    `;
  }

  async function exportAndOpenCapCut(triggerBtn) {
    if (!lastExportBlob || !lastExportInfo) return toast("Hãy xuất xong video ở Bước 2 trước!");
    if (!isLocalServer()) return toast("Cần mở bằng start-studio.bat (http://localhost:3000)!");
    const oldTxt = triggerBtn.textContent;
    triggerBtn.disabled = true;
    triggerBtn.textContent = "⏳ Đang đóng gói & mở CapCut...";
    try {
      const ev = evaluateExportedVideo();
      const videoBase64 = await blobToBase64(lastExportBlob);
      const voiceBase64 = lastVoiceBlob ? await blobToBase64(lastVoiceBlob) : null;
      const guideText = `Video: ${currentMeta.title}\r\nDiem: Policy ${ev.policyScore} | Viral ${ev.viralScore} | Tu nhien ${ev.naturalScore}\r\nKeo 01-video-faceless-9x16.webm vao CapCut de tinh chinh them B-roll/MP4 neu muon.`;
      const resp = await fetch("/api/export-capcut", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ videoBase64, voiceBase64, guideText, projectJson: { meta: currentMeta, plan: currentPlan, info: lastExportInfo }, launchCapCut: true })
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Lỗi mở CapCut.");
      const st = $("#capcut-launch-status");
      st.classList.remove("hidden");
      st.innerHTML = `<div class="score-box pass" style="margin:0"><strong>✓ Đã lưu gói file &amp; ${data.launchedCapCut ? "đang mở CapCut!" : "mở thư mục!"}</strong><br><code>${esc(data.exportDir)}</code></div>`;
      toast("✓ Đã mở CapCut máy tính!");
    } catch (err) { toast("Lỗi: " + err.message); }
    finally { triggerBtn.disabled = false; triggerBtn.textContent = oldTxt; }
  }

  $("#btn-send-video-step3").addEventListener("click", () => {
    renderStep3Review();
    switchTab("policy");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
  $("#btn-open-capcut-quick").addEventListener("click", (e) => { renderStep3Review(); exportAndOpenCapCut(e.currentTarget); });
  $("#btn-open-capcut-step3").addEventListener("click", (e) => exportAndOpenCapCut(e.currentTarget));

  function renderPolicy() {
    $("#policy-donts").innerHTML = window.VIBE_DATA.policyDonts.map((x) => `<li>${esc(x)}</li>`).join("");
    $("#policy-dos").innerHTML = window.VIBE_DATA.policyDos.map((x) => `<li>${esc(x)}</li>`).join("");
    $("#policy-checklist").innerHTML = window.VIBE_DATA.policyChecklist.map((item) => `
      <label class="check-item">
        <input type="checkbox" data-check="${item.id}" ${checks[item.id] ? "checked" : ""}>
        <span>${esc(item.title)}<small>${esc(item.detail)}</small></span>
      </label>
    `).join("");
    updatePolicyScore();
  }

  function updatePolicyScore() {
    const list = window.VIBE_DATA.policyChecklist;
    const passed = list.filter((i) => checks[i.id]).length;
    const pct = Math.round((passed / list.length) * 100);
    const box = $("#policy-score-box");
    box.className = "score-box " + (pct === 100 ? "pass" : pct >= 70 ? "warn" : "fail");
    box.innerHTML = `<strong>Checklist tự kiểm duyệt: ${pct}% (${passed}/${list.length})</strong>`;
  }

  $("#policy-checklist").addEventListener("change", (e) => {
    const cb = e.target.closest("[data-check]");
    if (!cb) return;
    checks[cb.dataset.check] = cb.checked;
    saveJSON(STORAGE_CHECKS, checks);
    updatePolicyScore();
    if (lastExportInfo) renderStep3Review();
  });

  function renderSkills() {
    $("#skills-explained").innerHTML = window.VIBE_DATA.skillsUsed.map((s, idx) => `
      <article class="card">
        <div class="niche-meta" style="margin-bottom:8px"><span class="pill cat">Skill #${idx + 1}</span><span class="pill"><code>${esc(s.path)}</code></span></div>
        <h3>${esc(s.name)}</h3>
        <p class="kv"><b>Vai trò:</b> ${esc(s.role)}</p>
        <p class="kv" style="margin-top:6px"><b>Tại sao tiết kiệm token:</b> ${esc(s.whySavesTokens)}</p>
      </article>
    `).join("");
  }

  function downloadFile(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // ======================================================
  // COMMERCIAL LICENSE ACTIVATION & PURCHASE STOREFRONT
  // ======================================================
  let licenseState = { activated: false, valid: false, machineId: "VCS-LOCAL-DEMO", storeConfig: null };

  function renderLicenseUI() {
    const btn = $("#btn-license-status");
    const st = licenseState;
    if (btn) {
      if (st.valid) {
        const expLabel = st.expiresAt === "LIFETIME" ? "Vĩnh viễn" : `Còn ${st.daysLeft} ngày`;
        btn.textContent = `👑 ${st.plan || "PRO"} · ${expLabel}`;
        btn.style.borderColor = "rgba(46,229,157,0.55)";
        btn.style.color = "#6ee7b7";
      } else {
        btn.textContent = "🔒 Kích Hoạt Key PRO";
        btn.style.borderColor = "rgba(255,190,79,0.6)";
        btn.style.color = "#ffbe4f";
      }
    }

    $("#lic-machine-id").textContent = st.machineId || "VCS-LOCAL";
    const cfg = st.storeConfig || {};
    if (cfg.brandName) $("#lic-brand-badge").textContent = cfg.brandName;

    const sumBox = $("#lic-active-summary");
    if (st.valid) {
      sumBox.classList.remove("hidden");
      sumBox.innerHTML = `
        <div class="row-between" style="margin:0">
          <div>
            <strong>✅ BẢN QUYỀN ĐANG HOẠT ĐỘNG (${esc(st.plan || "PRO")})</strong><br>
            <small>Khách hàng: <b>${esc(st.buyer || "")}</b> · Hạn dùng: <b>${st.expiresAt === "LIFETIME" ? "Vĩnh viễn (Lifetime)" : esc(st.expiresAt) + ` (còn ${st.daysLeft} ngày)`}</b></small>
          </div>
          <span class="pill good">Đã mở khóa 100%</span>
        </div>
      `;
      $("#lic-modal-title").textContent = "👑 Thông Tin Bản Quyền Đang Kích Hoạt";
    } else {
      sumBox.classList.add("hidden");
      $("#lic-modal-title").textContent = "🔑 Kích Hoạt Bản Quyền Phần Mềm";
    }

    const plans = Array.isArray(cfg.plans) ? cfg.plans : [];
    $("#lic-plans-grid").innerHTML = plans.map((pl, idx) => `
      <div class="lic-plan-card ${idx === 1 ? "featured" : ""}">
        <span class="pill ${idx === 1 ? "good" : "cat"}" style="align-self:flex-start">${esc(pl.badge || pl.id)}</span>
        <strong style="font-size:14px">${esc(pl.name)}</strong>
        <div class="lic-price">${esc(pl.price)}</div>
        <ul class="bullet-list" style="font-size:12px;margin:4px 0 0;padding-left:16px">
          ${(pl.features || []).map((f) => `<li style="margin-bottom:4px">${esc(f)}</li>`).join("")}
        </ul>
      </div>
    `).join("");

    $("#lic-contact-box").innerHTML = `
      <strong style="color:var(--green);display:block;margin-bottom:4px">💳 Cách mua Key bản quyền (${esc(cfg.sellerName || "Admin")}):</strong>
      <div>📞 <b>Liên hệ:</b> ${esc(cfg.contactZalo || "Liên hệ người bán")}</div>
      ${cfg.bankInfo ? `<div>🏦 <b>Thanh toán:</b> ${esc(cfg.bankInfo)}</div>` : ""}
      <div style="margin-top:4px;color:var(--muted)">${esc(cfg.contactNote || "")}</div>
      ${cfg.buyUrl ? `<div style="margin-top:8px"><a class="btn primary tiny" href="${esc(cfg.buyUrl)}" target="_blank" rel="noopener">🛒 Mở Trang Thanh Toán / Đặt Mua Ngay ↗</a></div>` : ""}
    `;
  }

  function openLicenseModal(showWarning = false) {
    renderLicenseUI();
    $("#license-modal").classList.remove("hidden");
    if (showWarning && !licenseState.valid) {
      $("#lic-msg").innerHTML = `<span style="color:var(--amber)">⚠️ Tính năng xuất Video MP4 Người Thật / CapCut / Google Drive yêu cầu Key bản quyền PRO. Hãy gửi <b>Mã Máy</b> ở trên cho Admin để kích hoạt!</span>`;
    }
  }

  function closeLicenseModal() {
    $("#license-modal").classList.add("hidden");
  }

  async function initLicenseSystem() {
    if (!isLocalServer()) return;
    try {
      const resp = await fetch("/api/license/status");
      const data = await resp.json();
      if (data && data.machineId) {
        licenseState = data;
        renderLicenseUI();
        // Auto-show purchase/activation modal on first open for unlicensed buyers!
        if (!licenseState.valid) {
          openLicenseModal(false);
        }
      }
    } catch {}
  }

  $("#btn-license-status").addEventListener("click", () => openLicenseModal(false));
  $("#btn-close-lic-modal").addEventListener("click", closeLicenseModal);
  $("#btn-continue-trial").addEventListener("click", () => {
    closeLicenseModal();
    toast("👀 Đang dùng chế độ Xem Trước — cần kích hoạt Key PRO để xuất MP4 người thật & đồng bộ Drive.");
  });
  $("#btn-copy-machine-id").addEventListener("click", async () => {
    const id = licenseState.machineId || $("#lic-machine-id").textContent;
    try { await navigator.clipboard.writeText(id); toast("✓ Đã copy Mã Máy: " + id); }
    catch { toast("Mã Máy: " + id); }
  });
  $("#btn-activate-key").addEventListener("click", async () => {
    const key = $("#lic-key-input").value.trim();
    const msg = $("#lic-msg");
    if (!key) { msg.innerHTML = `<span style="color:var(--red)">Vui lòng dán Key bản quyền vào ô phía trên.</span>`; return; }
    msg.innerHTML = `<span class="muted">⏳ Đang xác thực chữ ký số Ed25519...</span>`;
    try {
      const resp = await fetch("/api/license/activate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key })
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        msg.innerHTML = `<span style="color:var(--red)">❌ ${esc(data.reason || data.error || "Key không hợp lệ.")}</span>`;
        return;
      }
      licenseState = { ...licenseState, ...data, valid: true, activated: true };
      renderLicenseUI();
      $("#lic-key-input").value = "";
      msg.innerHTML = `<span style="color:var(--green)">✅ Kích hoạt thành công gói <b>${esc(data.plan)}</b>! Toàn bộ tính năng PRO đã mở khóa!</span>`;
      toast("✅ Đã kích hoạt bản quyền PRO thành công!");
    } catch (err) {
      msg.innerHTML = `<span style="color:var(--red)">Lỗi kết nối: ${esc(err.message)}</span>`;
    }
  });

  // ======================================================
  // STEP 1D & BOX 2.5: ORIGINAL +7% SCRIPT ENGINE -> SUMMARY -> EPISODES -> PER-SENTENCE STORYBOARD -> ANIMATION MP4
  // ======================================================
  const SB_ACTIONS = [
    ["scroll_phone", "📱 Hook / Lướt ĐT"],
    ["brain_trap", "⚠️ Cảnh báo Bẫy"],
    ["eureka_reveal", "💡 Lật Mở Bí Mật"],
    ["versus_battle", "⚔️ Đối Đầu VS"],
    ["office_laptop", "💻 Hệ Thống / Tiền"],
    ["steps_climb", "🚀 Nhảy Bậc 3 Bước"],
    ["brain_charge", "⚡ Nạp Năng Lượng"],
    ["save_celebrate", "🔖 Chốt Save & CTA"]
  ];
  const SB_POSES = [
    ["talk", "🗣 Nói giải thích"],
    ["shock", "😲 Sốc / Kịch tính"],
    ["phone", "📱 Cầm ĐT / Chỉ trỏ"],
    ["happy", "🎉 Vui / Chốt hạ"]
  ];
  const SB_SHOTS = [
    ["wide", "🎥 Toàn cảnh Dolly"],
    ["closeup", "🔍 Cận mặt (Letterbox)"],
    ["track", "🎞 Pan ngang hành động"],
    ["hero", "⚡ Cận cảnh Hero Punch"]
  ];

  function persistPlus7State() {
    saveJSON(STORAGE_PLUS7, {
      ...(plus7Data || {}),
      activeSentences: sentenceStoryboard,
      sbBatchId
    });
  }

  async function runRewritePlus7() {
    if (!isLocalServer()) return toast("Mở qua Vibe-Content-Studio.vbs hoặc start-studio.bat (http://localhost:3000) để viết kịch bản +7%!");
    const btn = $("#btn-run-plus7");
    const pill = $("#p7-status-pill");
    const box = $("#p7-result");
    const manualScript = $("#p7-competitor-script").value.trim();
    const epCount = Number($("#p7-episode-count").value) || 0;
    const ensureMin65s = $("#p7-min65-mode").value === "1";
    const meta = lastRadarPayload?.meta || currentMeta || {};
    const activeNiche = niches.find((n) => n.id === selectedNicheId);

    btn.disabled = true;
    btn.textContent = "⏳ Đang đọc Transcript đối thủ & viết bản gốc +7%...";
    pill.textContent = "⏳ Đang xử lý +7%...";
    pill.className = "pill cat";
    box.classList.remove("hidden");
    box.innerHTML = `<p class="muted">Đang trích xuất phụ đề đối thủ, viết lại kịch bản gốc dài hơn +7%, tóm tắt phân cảnh chính &amp; chia tập...</p>`;

    try {
      const resp = await fetch("/api/rewrite-script-plus7", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: $("#radar-url").value.trim() || meta.url || "",
          videoId: meta.videoId || "",
          title: meta.title || activeNiche?.name || "",
          channel: meta.channel || meta.sourceCredit || "",
          description: meta.description || "",
          durationSec: meta.durationSec || 0,
          nicheName: activeNiche?.name || "",
          competitorScript: manualScript,
          episodeCount: epCount,
          ensureMin65s
        })
      });
      const data = await parseApiJson(resp);
      plus7Data = data;
      if (data.competitor?.scriptPreview && !manualScript) {
        $("#p7-competitor-script").value = data.competitor.scriptPreview;
      }
      persistPlus7State();
      renderPlus7Result(data);
      pill.textContent = `✓ Đã viết bản gốc +${data.yours.diffPercent}% (${data.episodeCount} tập)`;
      pill.className = "pill good";
      toast(`✅ Đã viết kịch bản gốc của bạn dài hơn +${data.yours.diffPercent}% (${data.yours.words} từ · ${data.episodeCount} tập)!`);
    } catch (err) {
      pill.textContent = "⚠ Lỗi xử lý";
      pill.className = "pill bad";
      box.innerHTML = `<div class="score-box fail" style="margin:0"><strong>Lỗi:</strong> ${esc(err.message)}</div>`;
    } finally {
      btn.disabled = false;
      btn.textContent = "✨ Đọc Kịch Bản Đối Thủ & Viết Bản Gốc +7% Ngay";
    }
  }

  function renderPlus7Result(data) {
    const box = $("#p7-result");
    if (!data || !data.yours) { box.classList.add("hidden"); return; }
    box.classList.remove("hidden");
    const srcLabel = data.transcriptSource === "manual"
      ? "Kịch bản bạn dán tay"
      : data.transcriptSource.startsWith("youtube-captions")
        ? `Phụ đề thật YouTube (${data.transcriptSource})`
        : data.transcriptSource === "video-description"
          ? "Mô tả video đối thủ"
          : "Ước tính từ độ dài & tiêu đề video đối thủ";

    box.innerHTML = `
      <div class="p7-compare-grid">
        <div class="p7-metric-box">
          <small class="muted">📊 Video Đối Thủ (${esc(srcLabel)})</small>
          <strong>${data.competitor.words} từ · ~${data.competitor.estSec} giây</strong>
        </div>
        <div class="p7-metric-box" style="border-color:rgba(46,229,157,0.5)">
          <small style="color:var(--green)">✨ Kịch Bản Gốc CỦA BẠN (Dài hơn +7%)</small>
          <strong style="color:var(--green)">${data.yours.words} từ · ~${data.yours.estSec} giây (+${data.yours.diffPercent}%)</strong>
        </div>
        <div class="p7-metric-box" style="border-color:rgba(124,92,255,0.45)">
          <small style="color:var(--accent-2)">🛡 Độ Gốc &amp; Quy Mô Sản Xuất</small>
          <strong>${data.yours.originalityScore}% Chữ Mới · ${data.episodeCount} Tập · ${data.yours.sentenceCount} Câu</strong>
        </div>
      </div>

      <div class="trim-box" style="margin-bottom:12px">
        <div class="row-between" style="margin-bottom:6px">
          <strong style="color:var(--green)">📝 Toàn Văn Kịch Bản Gốc +7% Của Bạn (Có thể chỉnh sửa tùy ý)</strong>
          <button type="button" class="btn secondary tiny" id="btn-copy-p7-script">📋 Copy Kịch Bản +7%</button>
        </div>
        <textarea id="p7-yours-script-edit" rows="5">${esc(data.yours.scriptText)}</textarea>
      </div>

      <div class="trim-box" style="margin-bottom:12px;border-color:rgba(124,92,255,0.4)">
        <strong style="color:var(--accent-2);display:block;margin-bottom:8px">📋 Tóm Tắt Các Phân Cảnh Chính (Từ Kịch Bản +7% Của Bạn)</strong>
        <div class="guide-steps" style="margin-top:0">
          ${(data.keyScenesSummary || []).map((sc) => `
            <div class="guide-step">
              <strong>${esc(sc.name)} (~${sc.estSec}s · ${sc.sentenceCount} câu)</strong>
              <div style="margin-bottom:4px">${esc(sc.role)}</div>
              <small class="muted">“${esc(sc.keyLine.slice(0, 95))}${sc.keyLine.length > 95 ? "..." : ""}”</small>
            </div>
          `).join("")}
        </div>
      </div>

      <div class="trim-box" style="margin:0;border-color:rgba(56,189,248,0.45)">
        <strong style="color:#38bdf8;display:block;margin-bottom:8px">✂️ Đã Chia Tách Thành ${data.episodeCount} Tập Video (Chọn 1 Tập → Sang Xưởng Vẽ Ảnh Từng Câu &amp; Ghép Animation)</strong>
        <div class="p7-episode-grid">
          ${(data.episodes || []).map((ep, idx) => `
            <div class="niche-card" style="padding:12px">
              <div class="row-between" style="margin-bottom:4px">
                <span class="pill good">Tập ${ep.epNumber}/${ep.totalEpisodes}</span>
                <span class="pill cat">${ep.sentenceCount} câu · ~${ep.estSec}s · ${ep.wordCount} từ</span>
              </div>
              <strong style="font-size:13.5px">${esc(ep.title)}</strong>
              <small class="muted" style="line-height:1.45">${esc(ep.scriptText.slice(0, 145))}...</small>
              <div class="btn-row" style="margin-top:6px">
                <button type="button" class="btn primary tiny" data-load-p7-ep="${idx}" style="flex:1">🎨 Nạp Tập ${ep.epNumber} → Vẽ Ảnh Từng Câu &amp; Ghép Animation →</button>
              </div>
            </div>
          `).join("")}
        </div>
      </div>
    `;

    $("#btn-copy-p7-script").addEventListener("click", async () => {
      const txt = $("#p7-yours-script-edit").value;
      try { await navigator.clipboard.writeText(txt); toast("✓ Đã copy kịch bản gốc +7%!"); }
      catch { toast("Đã chọn kịch bản!"); }
    });

    box.querySelectorAll("[data-load-p7-ep]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const epIdx = Number(btn.dataset.loadP7Ep);
        loadPlus7EpisodeToStudio(epIdx);
      });
    });
  }

  function autoDirectSentenceBeat(text, sceneType, idx, total, prevShot = "") {
    const s = String(text || "").toLowerCase();
    const isFirst = idx === 0;
    const isLast = idx === total - 1;
    let action = "eureka_reveal";
    let pose = "talk";
    let cameraShot = "wide";

    if (isFirst || /stop scrolling|wait|imagine|nobody tells|million views|golden hour/.test(s)) {
      action = "scroll_phone";
      pose = /shock|trap|wrong|never/.test(s) ? "shock" : "talk";
      cameraShot = "hero";
    } else if (isLast || /save this|comment|follow|part two|bookmark|tell me|would you/.test(s)) {
      action = "save_celebrate";
      pose = "happy";
      cameraShot = "closeup";
    } else if (/mistake|trap|wrong|fail|danger|warning|scam|lose|waste|burnout|shadow|dark|disappear|vanish|destroy/.test(s)) {
      action = "brain_trap";
      pose = "shock";
      cameraShot = "closeup";
    } else if (/versus|vs|compare|percent|%|gap|difference|instead of|double|triple|proof|data|autopilot/.test(s)) {
      action = "versus_battle";
      pose = "talk";
      cameraShot = "wide";
    } else if (/step one|step two|step three|first|second|third|playbook|blueprint|rule|move/.test(s)) {
      action = "steps_climb";
      pose = /step three|third/.test(s) ? "happy" : "talk";
      cameraShot = "wide";
    } else if (/system|tool|workflow|money|income|career|business|desk|laptop|room|build|phone|screen/.test(s)) {
      action = "office_laptop";
      pose = /phone|screen/.test(s) ? "phone" : "talk";
      cameraShot = "track";
    } else if (/secret|reveal|real reason|behind|twist|turns out|truth|why|realize|understand/.test(s)) {
      action = "eureka_reveal";
      pose = "talk";
      cameraShot = "closeup";
    } else {
      const cycleActions = ["eureka_reveal", "office_laptop", "brain_charge", "versus_battle", "steps_climb"];
      action = sceneType === "chart" ? "versus_battle" : sceneType === "steps" ? "steps_climb" : cycleActions[idx % cycleActions.length];
      pose = ["talk", "phone", "shock", "talk"][idx % 4];
      cameraShot = ["wide", "closeup", "track", "hero"][idx % 4];
    }

    // Never repeat the exact same camera framing twice in a row (keeps visual storytelling fluid!)
    if (cameraShot === prevShot) {
      const alt = { wide: "closeup", closeup: "track", track: "wide", hero: "closeup" };
      cameraShot = alt[cameraShot] || "wide";
    }
    return { action, pose, cameraShot };
  }

  function loadPlus7EpisodeToStudio(epIdx) {
    const ep = plus7Data?.episodes?.[epIdx];
    if (!ep) return;
    currentPlan = {
      sceneCount: ep.scenes.length,
      totalSec: ep.estSec,
      audienceRetentionMode: true,
      reasonForScenes: `Kịch bản gốc +7% (${ep.title} · ${ep.sentenceCount} câu thoại đã tự động đạo diễn Hành động · Dáng · Góc máy!).`,
      scenes: JSON.parse(JSON.stringify(ep.scenes))
    };
    let prevShot = "";
    sentenceStoryboard = JSON.parse(JSON.stringify(ep.sentences || [])).map((s, idx, arr) => {
      const d = autoDirectSentenceBeat(s.text, s.sceneType, idx, arr.length, prevShot);
      prevShot = d.cameraShot;
      return { ...s, action: d.action, pose: d.pose, cameraShot: d.cameraShot };
    });
    sbBatchId = `sb-${selectedNicheId}-ep${ep.epNumber}-${Date.now()}`;
    persistPlus7State();

    hasVoice = false;
    voiceDirty = true;
    lastVoiceBlob = null;
    engine.setVoiceBlob(null);
    $("#voice-ready-pill").textContent = "Sẽ tự tạo giọng cho từng câu";
    $("#voice-ready-pill").className = "pill warn";

    const banner = $("#handoff-banner");
    banner.classList.remove("hidden");
    banner.innerHTML = `
      <strong>✨ Đã nạp &amp; Tự Động Đạo Diễn Tập ${ep.epNumber} (${sentenceStoryboard.length} câu):</strong><br>
      🤖 Máy đang tự vẽ sẵn toàn bộ ảnh Storyboard 9:16 ở <b>Ô 2.5</b> bên dưới — xong bạn chỉ cần bấm <b>⚡ Tự Động Hóa 1-Click</b> hoặc <b>🎬 Xuất MP4</b>!
    `;
    switchTab("studio");
    switchStudioFormat("video");
    refreshStudioUI();
    renderSentenceStoryboardGrid();
    setTimeout(() => {
      $("#sentence-storyboard-card")?.scrollIntoView({ behavior: "smooth", block: "start" });
      if (isLocalServer()) generateSentenceFrames(null);
    }, 180);
    toast(`🤖 Đã nạp Tập ${ep.epNumber} — đang tự động đạo diễn & vẽ ${sentenceStoryboard.length} ảnh Storyboard!`);
  }

  function buildSentencesFromCurrentPlan(silent = false) {
    const rawSents = [];
    (currentPlan.scenes || []).forEach((sc) => {
      const txt = String(sc.spoken || sc.body || sc.title || "").trim();
      const parts = txt.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || [txt];
      parts.forEach((p) => {
        const clean = p.trim();
        if (clean.split(/\s+/).length >= 3) {
          rawSents.push({ text: clean, sceneType: sc.type || "context" });
        }
      });
    });
    const total = rawSents.length || 1;
    let prevShot = "";

    sentenceStoryboard = rawSents.map((item, idx) => {
      const words = item.text.split(/\s+/).length;
      const dir = autoDirectSentenceBeat(item.text, item.sceneType, idx, total, prevShot);
      prevShot = dir.cameraShot;
      return {
        idx: idx + 1,
        id: `sent_${idx + 1}`,
        text: item.text,
        words,
        estSec: Math.max(2.2, Number((words / 2.45 + 0.35).toFixed(2))),
        sceneType: item.sceneType,
        sceneLabel: `CÂU ${String(idx + 1).padStart(2, "0")}/${String(total).padStart(2, "0")}`,
        action: dir.action,
        pose: dir.pose,
        cameraShot: dir.cameraShot,
        title: item.text.split(/\s+/).slice(0, 6).join(" ").toUpperCase(),
        imageUrl: "",
        imagePath: "",
        isCustomImage: false
      };
    });
    sbBatchId = `sb-${selectedNicheId}-${Date.now()}`;
    persistPlus7State();
    renderSentenceStoryboardGrid();
    if (!silent) toast(`🤖 Đã tự động đọc kịch bản Ô 2 → đạo diễn xong ${sentenceStoryboard.length} câu (Hành động · Dáng · Góc máy)!`);
  }

  function renderSentenceStoryboardGrid() {
    const grid = $("#sentence-storyboard-grid");
    const pill = $("#sb-count-pill");
    if (!grid || !pill) return;
    const painted = sentenceStoryboard.filter((s) => s.imageUrl).length;
    pill.textContent = `${sentenceStoryboard.length} câu · ${painted}/${sentenceStoryboard.length} ảnh sẵn sàng`;
    pill.className = painted === sentenceStoryboard.length && sentenceStoryboard.length > 0 ? "pill good" : "pill cat";

    if (!sentenceStoryboard.length) {
      grid.innerHTML = `<div class="trim-box" style="grid-column:1 / -1;margin:0">
        <p class="muted" style="margin:0">Chưa có danh sách câu Storyboard — hãy chạy <b>Bước 1D (Viết kịch bản gốc +7%)</b> ở Bước 1, hoặc bấm nút <b>✂️ Tách Kịch Bản Hiện Tại Thành Từng Câu</b> ở ngay phía trên!</p>
      </div>`;
      return;
    }

    grid.innerHTML = sentenceStoryboard.map((s, i) => `
      <div class="sb-card" data-sb-idx="${i}">
        <div class="sb-card-top">
          <div class="sb-thumb-wrap">
            ${s.imageUrl ? `<img src="${esc(s.imageUrl)}" alt="Câu ${s.idx}">` : `<span>Câu ${s.idx}<br>Chưa vẽ ảnh</span>`}
          </div>
          <div style="flex:1;min-width:0">
            <div class="row-between" style="margin-bottom:4px">
              <strong style="font-size:12.5px;color:#38bdf8">Câu ${String(s.idx).padStart(2, "0")} · ~${s.estSec}s</strong>
              <span class="pill ${s.isCustomImage ? "good" : "cat"}" style="padding:1px 7px;font-size:10.5px">${s.isCustomImage ? "Ảnh riêng" : esc(s.cameraShot.toUpperCase())}</span>
            </div>
            <textarea rows="3" data-sb-field="text" data-sb-i="${i}" style="margin:0;font-size:12px;padding:6px 8px">${esc(s.text)}</textarea>
          </div>
        </div>
        <div class="sb-controls-row">
          <label style="margin:0;font-size:11px">Hành động
            <select data-sb-field="action" data-sb-i="${i}">
              ${SB_ACTIONS.map(([v, l]) => `<option value="${v}" ${s.action === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
          </label>
          <label style="margin:0;font-size:11px">Dáng NV
            <select data-sb-field="pose" data-sb-i="${i}">
              ${SB_POSES.map(([v, l]) => `<option value="${v}" ${s.pose === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
          </label>
          <label style="margin:0;font-size:11px">Góc máy
            <select data-sb-field="cameraShot" data-sb-i="${i}">
              ${SB_SHOTS.map(([v, l]) => `<option value="${v}" ${s.cameraShot === v ? "selected" : ""}>${l}</option>`).join("")}
            </select>
          </label>
        </div>
        <div class="btn-row">
          <button type="button" class="btn secondary tiny" data-sb-redraw="${i}">🔄 Vẽ lại ảnh câu ${s.idx}</button>
          <button type="button" class="btn ghost tiny" data-sb-copy-director="${i}">🎬 Prompt Đạo Diễn</button>
          <label class="btn ghost tiny" style="margin:0;cursor:pointer">
            📁 Ảnh riêng
            <input type="file" accept="image/*" class="hidden" data-sb-upload="${i}">
          </label>
        </div>
      </div>
    `).join("");
  }

  async function generateSentenceFrames(onlyIndex = null) {
    if (!isLocalServer()) return toast("Mở qua Vibe-Content-Studio.vbs (http://localhost:3000) để vẽ ảnh Storyboard!");
    if (!sentenceStoryboard.length) buildSentencesFromCurrentPlan();
    if (!sentenceStoryboard.length) return;

    const btn = $("#btn-gen-all-sentence-frames");
    const stBar = $("#sb-status-bar");
    btn.disabled = true;
    stBar.classList.remove("hidden");
    stBar.innerHTML = `<div class="score-box warn" style="margin:0">⏳ Đang vẽ ảnh 9:16 theo phong cách <b>${esc(selectedVisualStyle)}</b> cho ${onlyIndex === null ? `toàn bộ ${sentenceStoryboard.length} câu` : `Câu ${onlyIndex + 1}`}...</div>`;

    try {
      const targetList = onlyIndex === null ? sentenceStoryboard : [sentenceStoryboard[onlyIndex]];
      if (!sbBatchId) sbBatchId = `sb-${selectedNicheId}-${Date.now()}`;
      const resp = await fetch("/api/generate-sentence-frames", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          batchId: sbBatchId,
          nicheId: selectedNicheId,
          visualStyle: selectedVisualStyle,
          channelHandle: roadmapState.channelHandle || "vibestudio.us",
          sentences: targetList
        })
      });
      const data = await parseApiJson(resp);
      sbBatchId = data.batchId || sbBatchId;
      const byIdx = new Map((data.frames || []).map((f) => [Number(f.idx), f]));
      sentenceStoryboard = sentenceStoryboard.map((s) => {
        const hit = byIdx.get(Number(s.idx));
        if (!hit) return s;
        return { ...s, imageUrl: hit.imageUrl, imagePath: hit.imagePath, isCustomImage: false };
      });
      persistPlus7State();
      renderSentenceStoryboardGrid();
      stBar.innerHTML = `<div class="score-box pass" style="margin:0">✅ Đã vẽ xong ${data.count} ảnh Storyboard 9:16! Xem kiểm tra từng câu bên dưới, rồi bấm <b>🎬 Ghép Ảnh Từng Câu Thành Video Animation (.mp4)</b>!</div>`;
      toast(`🎨 Đã vẽ xong ${data.count} ảnh Storyboard theo từng câu!`);
    } catch (err) {
      stBar.innerHTML = `<div class="score-box fail" style="margin:0">⚠ Lỗi vẽ ảnh Storyboard: ${esc(err.message)}</div>`;
      toast("Lỗi vẽ ảnh Storyboard: " + err.message);
    } finally {
      btn.disabled = false;
    }
  }

  $("#btn-run-plus7").addEventListener("click", runRewritePlus7);
  $("#btn-sync-sentences-from-plan").addEventListener("click", () => buildSentencesFromCurrentPlan(false));
  $("#btn-gen-all-sentence-frames").addEventListener("click", () => generateSentenceFrames(null));

  $("#btn-auto-direct-and-draw").addEventListener("click", async () => {
    buildSentencesFromCurrentPlan(true);
    await generateSentenceFrames(null);
  });

  $("#btn-auto-full-pipeline").addEventListener("click", async () => {
    const autoBtn = $("#btn-auto-full-pipeline");
    autoBtn.disabled = true;
    try {
      // Step 1: Always sync latest edited script from Box 2 above + Auto-Direct all beats
      buildSentencesFromCurrentPlan(true);
      // Step 2: Auto-draw all storyboard frames
      await generateSentenceFrames(null);
      // Step 3: Auto-render full 30fps Animation MP4!
      const renderMode = $("#render-mode").value;
      setRenderBusy(true);
      $("#export-result").classList.add("hidden");
      const { blob, data } = await renderRealHumanMp4({ renderMode, useSentenceStoryboard: true });
      commitExportedBlob(blob, data.durationSec, {
        fastMode: renderMode !== "full",
        capcutPolish: true,
        editLabel: data.fileName,
        realHumanClips: data.brollClipsUsed,
        realHumanCuts: data.totalCuts,
        isMp4: true
      });
      toast(`⚡ Tự động hóa 1-Click thành công! Đã xuất phim ${data.durationSec}s (${data.sizeMB} MB · ${data.sentenceAnimatedCount} câu)!`);
    } catch (err) {
      toast("⚠ Lỗi tự động hóa 1-Click: " + err.message);
      $("#render-status-text").textContent = "⚠ " + err.message;
    } finally {
      setRenderBusy(false);
      autoBtn.disabled = false;
    }
  });

  function makeDirectorPromptFallback(s) {
    return s.directorPrompt || `[DIRECTOR CINEMA SHOT · 7 REALISM RULES] Scene line: "${s.text}". Acting: Natural composed breathing, intentional eye gaze shifting smoothly to lens, minimal weighted gesture matching genuine emotion (ZERO random or exaggerated motion). Camera: Smooth slow ${s.cameraShot || "dolly"} with cubic ease-in-out and zero shake. Continuity: Maintain exact anatomy, wardrobe, and cinematic lighting.`;
  }

  $("#btn-copy-all-director-prompts").addEventListener("click", async () => {
    if (!sentenceStoryboard.length) buildSentencesFromCurrentPlan();
    if (!sentenceStoryboard.length) return toast("Chưa có câu thoại để tạo Prompt Đạo Diễn.");
    const full = sentenceStoryboard.map((s) => `=== CÂU ${String(s.idx).padStart(2, "0")} (~${s.estSec}s) ===\n${makeDirectorPromptFallback(s)}`).join("\n\n");
    try {
      await navigator.clipboard.writeText(full);
      toast(`🎬 Đã copy trọn bộ ${sentenceStoryboard.length} Director Motion Prompts (chuẩn 7 nguyên tắc Đạo Diễn)!`);
    } catch {
      toast("Đã tạo xong bộ Prompt Đạo Diễn!");
    }
  });

  $("#sentence-storyboard-grid").addEventListener("input", (e) => {
    const el = e.target.closest("[data-sb-field]");
    if (!el) return;
    const i = Number(el.dataset.sbI);
    const f = el.dataset.sbField;
    if (!sentenceStoryboard[i]) return;
    sentenceStoryboard[i][f] = el.value;
    if (f === "text") {
      sentenceStoryboard[i].title = el.value.split(/\s+/).slice(0, 6).join(" ").toUpperCase();
    }
    persistPlus7State();
  });

  $("#sentence-storyboard-grid").addEventListener("click", async (e) => {
    const dirBtn = e.target.closest("[data-sb-copy-director]");
    if (dirBtn) {
      const s = sentenceStoryboard[Number(dirBtn.dataset.sbCopyDirector)];
      if (!s) return;
      try {
        await navigator.clipboard.writeText(makeDirectorPromptFallback(s));
        toast(`🎬 Đã copy Prompt Đạo Diễn Câu ${s.idx}!`);
      } catch { toast(`Prompt Câu ${s.idx} đã sẵn sàng.`); }
      return;
    }
    const btn = e.target.closest("[data-sb-redraw]");
    if (!btn) return;
    generateSentenceFrames(Number(btn.dataset.sbRedraw));
  });

  $("#sentence-storyboard-grid").addEventListener("change", async (e) => {
    const inp = e.target.closest("[data-sb-upload]");
    if (!inp || !inp.files?.[0]) return;
    const i = Number(inp.dataset.sbUpload);
    const s = sentenceStoryboard[i];
    if (!s) return;
    try {
      if (!sbBatchId) sbBatchId = `sb-${selectedNicheId}-${Date.now()}`;
      const b64 = await blobToBase64(inp.files[0]);
      const resp = await fetch("/api/upload-sentence-image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ batchId: sbBatchId, idx: s.idx, fileName: inp.files[0].name, base64: b64 })
      });
      const data = await parseApiJson(resp);
      sentenceStoryboard[i].imageUrl = data.imageUrl;
      sentenceStoryboard[i].imagePath = data.imagePath;
      sentenceStoryboard[i].isCustomImage = true;
      persistPlus7State();
      renderSentenceStoryboardGrid();
      toast(`✓ Đã thay ảnh riêng cho Câu ${s.idx}!`);
    } catch (err) {
      toast("Lỗi tải ảnh câu: " + err.message);
    }
  });

  $("#btn-render-storyboard-mp4").addEventListener("click", async () => {
    if (!sentenceStoryboard.length) buildSentencesFromCurrentPlan();
    if (!sentenceStoryboard.length) return toast("Chưa có câu thoại để dựng phim Animation!");
    // Auto-generate storyboard images first if none have been rendered yet
    const hasAnyImg = sentenceStoryboard.some((s) => s.imageUrl);
    if (!hasAnyImg) {
      await generateSentenceFrames(null);
    }
    const renderMode = $("#render-mode").value;
    setRenderBusy(true);
    $("#export-result").classList.add("hidden");
    try {
      const { blob, data } = await renderRealHumanMp4({ renderMode, useSentenceStoryboard: true });
      commitExportedBlob(blob, data.durationSec, {
        fastMode: renderMode !== "full",
        capcutPolish: true,
        editLabel: data.fileName,
        realHumanClips: data.brollClipsUsed,
        realHumanCuts: data.totalCuts,
        isMp4: true
      });
      toast(`🎬 Đã ghép xong ${data.sentenceAnimatedCount || sentenceStoryboard.length} câu thành phim Animation MP4 (${data.durationSec}s · ${data.sizeMB} MB)!`);
    } catch (err) {
      toast("⚠ Lỗi ghép Storyboard MP4: " + err.message);
      $("#render-status-text").textContent = "⚠ " + err.message;
    } finally {
      setRenderBusy(false);
    }
  });

  initVoicesAndBgm();
  renderVisualStylePicker();
  renderPlatformStrategyBox();
  renderNiches();
  selectActiveNiche(niches[0]?.name, { collapseList: false, autoDiscover: false });
  renderPinnedChannelBar();
  renderRoadmapPanel();
  if (plus7Data && plus7Data.yours) renderPlus7Result(plus7Data);
  renderSentenceStoryboardGrid();
  initGoogleDriveUI();
  initLicenseSystem();
  renderDynamicScenes();
  renderPolicy();
  renderSkills();
  updateReadyStrip();
  engine.drawStaticFrame(currentPlan, currentMeta, false, isCapCutPolishOn());
})();
