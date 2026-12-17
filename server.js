const http = require("http");
const https = require("https");
const fs = require("fs");
const path = require("path");
const os = require("os");
const { spawn } = require("child_process");
const licenseCore = require("./license-core");
const scriptPlus7 = require("./script-plus7");
const aiClient = require("./ai-client");

const PORT = Number(process.env.PORT) || 3000;
const ROOT = __dirname;
const MIME = {
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".mp3": "audio/mpeg",
  ".webm": "video/webm",
  ".mp4": "video/mp4"
};

const ALLOWED_VOICES = new Set([
  "en-US-AvaNeural",
  "en-US-AndrewNeural",
  "en-US-EmmaNeural",
  "en-US-BrianNeural",
  "en-US-ChristopherNeural",
  "en-US-RogerNeural"
]);

function fetchUrl(targetUrl, asBuffer = false, redirectLeft = 3) {
  return new Promise((resolve, reject) => {
    const req = https.get(targetUrl, {
      headers: {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9"
      }
    }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirectLeft > 0) {
        const nextUrl = new URL(res.headers.location, targetUrl).toString();
        res.resume();
        return resolve(fetchUrl(nextUrl, asBuffer, redirectLeft - 1));
      }
      if (res.statusCode >= 400) {
        res.resume();
        return reject(new Error(`HTTP ${res.statusCode} khi đọc ${targetUrl}`));
      }
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => {
        const buf = Buffer.concat(chunks);
        resolve(asBuffer ? buf : buf.toString("utf8"));
      });
    });
    req.on("error", reject);
    req.setTimeout(12000, () => {
      req.destroy(new Error("Quá thời gian kết nối."));
    });
  });
}

function readJsonBody(req, maxBytes = 120_000_000) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on("data", (c) => {
      size += c.length;
      if (size > maxBytes) {
        req.destroy(new Error("Dữ liệu gửi lên quá lớn."));
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => {
      try {
        const raw = Buffer.concat(chunks).toString("utf8");
        resolve(raw ? JSON.parse(raw) : {});
      } catch {
        reject(new Error("JSON không hợp lệ"));
      }
    });
    req.on("error", reject);
  });
}

function sendJson(res, status, obj) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(obj));
}

function extractYouTubeId(url) {
  const m = String(url || "").match(/(?:youtube\.com\/(?:watch\?v=|shorts\/|embed\/|live\/)|youtu\.be\/)([A-Za-z0-9_-]{11})/);
  return m ? m[1] : null;
}

function unescapeJsonString(raw) {
  if (!raw) return "";
  try { return JSON.parse(`"${raw.replace(/"/g, '\\"')}"`); }
  catch { return raw.replace(/\\n/g, " ").replace(/\\u0026/g, "&"); }
}

async function fetchYouTubeSuggest(query) {
  if (!query) return [];
  try {
    const q = encodeURIComponent(query.trim().slice(0, 70));
    const raw = await fetchUrl(`https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&hl=en&gl=us&q=${q}`);
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed[1]) ? parsed[1].slice(0, 8) : [];
  } catch {
    return [];
  }
}

function findMatches(text, dict) {
  const lower = String(text || "").toLowerCase();
  return dict.filter((kw) => lower.includes(kw));
}

function pickCoreKeyword(title, keywords) {
  if (Array.isArray(keywords) && keywords.length) {
    const clean = keywords.find((k) => k && k.length >= 4 && k.length <= 36);
    if (clean) return clean;
  }
  const stop = new Set(["the", "this", "that", "with", "from", "your", "have", "what", "how", "why", "and", "for", "you", "are", "was", "were", "into", "about", "after", "before"]);
  const words = String(title || "").replace(/[^a-zA-Z0-9\s]/g, " ").split(/\s+/).filter((w) => w.length > 2 && !stop.has(w.toLowerCase()));
  return words.slice(0, 3).join(" ") || "productivity tips";
}

function buildAutoFacelessPlan(meta, analysis) {
  const cleanTitle = meta.title.replace(/\|.*$/, "").trim();
  const shortTitle = cleanTitle.length > 38 ? cleanTitle.slice(0, 35).trim() + "..." : cleanTitle;
  const viewsShort = meta.views >= 1e6
    ? (meta.views / 1e6).toFixed(1) + "M"
    : meta.views >= 1000
      ? Math.round(meta.views / 1000) + "K"
      : "massive";
  const viewsSpoken = meta.views >= 1e6
    ? `${(meta.views / 1e6).toFixed(1)} million views`
    : meta.views >= 1000
      ? `${Math.round(meta.views / 1000)} thousand views`
      : "massive viral views";

  let sceneCount = 5;
  if (meta.durationSec >= 720 || analysis.politics.hit || analysis.celebrity.hit) sceneCount = 6;

  // Audience-First 0-5s Hook: Lead with WHY it got huge views + direct promise "I'll teach you how"
  const hookTitle = `${viewsShort.toUpperCase()} VIEWS — HERE'S HOW TO COPY IT`;
  const focalNote = `Why did ${meta.channel} pull ${viewsSpoken}? Stay 60s — I'll teach you the exact 3-part formula behind "${shortTitle}".`;

  const descSnippet = (meta.description || "").replace(/https?:\/\/\S+/g, "").replace(/\s+/g, " ").trim().slice(0, 125);

  const scenes = [
    {
      type: "focal",
      label: "01 · 3-SEC VIRAL HOOK",
      dur: 6,
      title: hookTitle,
      body: focalNote,
      spoken: `Stop scrolling. This single video pulled ${viewsSpoken}, and it was not luck. Give me sixty seconds and I will teach you the exact formula behind it so you can use it yourself.`
    },
    {
      type: "context",
      label: "02 · OPEN LOOP & SECRET",
      dur: 13,
      title: "MOST PEOPLE MISS THIS IN SECOND 4",
      body: descSnippet.length > 35
        ? `Everyone thinks it blew up just for the topic. Wrong — watch how they hook pain points right away, and step 3 at the end is the real secret.`
        : `Everyone thinks this went viral just because of luck. Wrong — the real hook happens in the first four seconds, and step three is what keeps viewers locked in.`,
      spoken: `Most people think this blew up just because of the topic. Wrong. The real reason viewers could not scroll away happens in the first four seconds, and trick number three at the end is the one almost nobody talks about.`
    },
    {
      type: "chart",
      label: "03 · PROOF & CONTRAST",
      dur: 17,
      title: "SURFACE COPY VS REAL FORMULA",
      chartLabelA: "Blind Surface Copy",
      chartValA: 24,
      chartLabelB: "Retention Formula",
      chartValB: 91,
      body: `Copying the surface gets ~24% watch-through. Pairing a proof hook with an open loop jumps retention toward 91% in the first 15 seconds.`,
      spoken: `Look at this gap. Copying the surface topic gets barely twenty-four percent retention. Pairing an instant proof hook with a curiosity loop pushes early watch-through above ninety percent.`
    }
  ];

  if (sceneCount >= 6) {
    scenes.push({
      type: "insight",
      label: "04 · WHY VIEWERS STAY",
      dur: 11,
      title: analysis.celebrity.hit ? "THE FAMILIAR-NAME SHORTCUT" : "THE 3-SECOND VISUAL RESET",
      body: analysis.celebrity.hit
        ? "Using a familiar brand or public figure borrows instant trust — then flipping expectations makes people stay to hear your verdict."
        : "Every three seconds, the brain asks: should I swipe? Changing visuals, charts, and payoff beats resets attention automatically.",
      spoken: analysis.celebrity.hit
        ? `Notice how they borrowed a familiar name right up front. That stops the thumb instantly, and flipping what people expect forces them to stay for the payoff.`
        : `Remember this rule: every three seconds, a viewer decides whether to swipe away. Resetting the visual with proof and motion keeps their eyes locked in.`
    });
  }

  scenes.push({
    type: "steps",
    label: sceneCount >= 6 ? "05 · STEAL THIS BLUEPRINT" : "04 · STEAL THIS BLUEPRINT",
    dur: 16,
    title: "3 STEPS TO DO THIS YOURSELF",
    steps: [
      "Open with proof + promise what you will teach in 3 seconds",
      "Create an open loop before revealing the #1 breakdown point",
      "Give 3 actionable steps viewers immediately want to Save"
    ],
    spoken: `Here is how you use this exact playbook today. Step one: open with proof and promise what you will teach in three seconds. Step two: plant a curiosity loop before giving the answer. Step three: end with three clear moves people immediately hit save on.`
  });

  scenes.push({
    type: "verdict",
    label: sceneCount >= 6 ? "06 · SAVE & DEBATE CTA" : "05 · SAVE & DEBATE CTA",
    dur: 9,
    title: "SAVE THIS BEFORE YOUR NEXT POST",
    body: `Save this breakdown so you don't lose step 2 — and tell me below: did the hook or the data proof hook you harder?`,
    spoken: `Hit save before your next post so you do not forget step two. Now tell me honestly in the comments: did the opening hook or the data proof keep you watching longer?`
  });

  const totalSec = scenes.reduce((s, x) => s + x.dur, 0);
  const fullNarration = scenes.map((s) => s.spoken).join(" ");

  return {
    sceneCount: scenes.length,
    totalSec,
    audienceRetentionMode: true,
    reasonForScenes: `Tự thiết kế ${scenes.length} cảnh giữ chân khán giả (${totalSec}s): 0–5s đập thẳng lý do video triệu view + lời hứa dạy cách làm → mở vòng lặp tò mò → chứng minh bằng biểu đồ → dạy 3 bước dễ bấm Lưu (Save) → câu hỏi kéo bình luận.`,
    scenes,
    fullNarration
  };
}

async function handleAnalyzeYouTube(req, res) {
  const body = await readJsonBody(req);
  const url = String(body.url || "").trim();
  const nicheName = String(body.nicheName || "").trim();
  const videoId = extractYouTubeId(url);
  if (!videoId) {
    return sendJson(res, 400, { error: "Link YouTube chưa đúng định dạng (cần dạng youtube.com/watch?v=... hoặc youtu.be/... hoặc /shorts/...)." });
  }

  let title = "";
  let channel = "";
  let views = 0;
  let durationSec = 0;
  let publishDate = "";
  let description = "";
  let keywords = [];

  // 1. Fetch oEmbed (fast & reliable title + channel)
  try {
    const oembedRaw = await fetchUrl(`https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=${videoId}&format=json`);
    const oe = JSON.parse(oembedRaw);
    title = oe.title || "";
    channel = oe.author_name || "";
  } catch {}

  // 2. Fetch watch HTML for views, publish date, duration, description, keywords
  try {
    const html = await fetchUrl(`https://www.youtube.com/watch?v=${videoId}`);
    const mViews = html.match(/"viewCount":"(\d+)"/);
    if (mViews) views = Number(mViews[1]) || 0;

    const mDur = html.match(/"lengthSeconds":"(\d+)"/);
    if (mDur) durationSec = Number(mDur[1]) || 0;

    const mDate = html.match(/"publishDate":"([^"]+)"/) || html.match(/"uploadDate":"([^"]+)"/);
    if (mDate) publishDate = mDate[1].slice(0, 10);

    const mDesc = html.match(/"shortDescription":"((?:\\.|[^"\\])*)"/);
    if (mDesc) description = unescapeJsonString(mDesc[1]);

    const mTitle = html.match(/"title":"((?:\\.|[^"\\])*)"/);
    if (!title && mTitle) title = unescapeJsonString(mTitle[1]);

    const mAuthor = html.match(/"author":"((?:\\.|[^"\\])*)"/);
    if (!channel && mAuthor) channel = unescapeJsonString(mAuthor[1]);

    const mKw = html.match(/"keywords":\[([^\]]{1,1200})\]/);
    if (mKw) {
      keywords = mKw[1].split(",").map((s) => s.trim().replace(/^"|"$/g, "")).filter(Boolean).slice(0, 12);
    }
  } catch {}

  if (!title) {
    return sendJson(res, 502, { error: "Không đọc được thông tin video YouTube này (video có thể đang bị ẩn/riêng tư hoặc mạng tạm chặn)." });
  }

  const channelHandle = channel ? (channel.startsWith("@") ? channel : "@" + channel.replace(/\s+/g, "")) : "@YouTubeCreator";
  const coreKeyword = pickCoreKeyword(title, keywords);
  const liveSuggestions = await fetchYouTubeSuggest(coreKeyword);

  // Velocity & Recent Viral Score
  let daysOld = 30;
  if (publishDate) {
    const diff = (Date.now() - new Date(publishDate).getTime()) / (1000 * 3600 * 24);
    if (!Number.isNaN(diff) && diff > 0) daysOld = Math.max(1, Math.round(diff));
  }
  const viewsPerDay = views > 0 ? Math.round(views / daysOld) : 0;
  let viralScore = 55;
  if (viewsPerDay >= 20000) viralScore = 95;
  else if (viewsPerDay >= 5000) viralScore = 88;
  else if (viewsPerDay >= 1500) viralScore = 79;
  else if (viewsPerDay >= 400) viralScore = 70;
  else if (views >= 100000) viralScore = 74;
  if (liveSuggestions.length >= 6) viralScore = Math.min(98, viralScore + 4);

  const recentTrendLabel =
    daysOld <= 30 && viewsPerDay >= 2000 ? `🔥 Đang bùng nổ mạnh (~${viewsPerDay.toLocaleString("vi-VN")} view/ngày trong ${daysOld} ngày qua)` :
    daysOld <= 90 && viewsPerDay >= 500 ? `📈 Viral tốt gần đây (~${viewsPerDay.toLocaleString("vi-VN")} view/ngày · đăng ${daysOld} ngày trước)` :
    views >= 100000 ? `💎 Chủ đề xanh có nhu cầu bền vững (${views.toLocaleString("vi-VN")} tổng view · ~${viewsPerDay.toLocaleString("vi-VN")} view/ngày)` :
    `⚖️ Mức tăng trưởng trung bình (${views.toLocaleString("vi-VN")} view · ~${viewsPerDay.toLocaleString("vi-VN")} view/ngày)`;

  const combined = `${title} ${description} ${keywords.join(" ")}`;
  const viralReasons = [];
  if (viewsPerDay >= 1500) viralReasons.push(`Tốc độ hút view thực tế cao (~${viewsPerDay.toLocaleString("vi-VN")} lượt xem/ngày) chứng tỏ thuật toán YouTube đang đẩy mạnh chủ đề này.`);
  if (/(\$|\d+%|\d+[kmb]\b|\d+\s*(seconds|sec|min|days|hours))/i.test(title)) viralReasons.push("Tiêu đề cài con số/tiền bạc cụ thể giúp tăng tỷ lệ bấm xem (CTR) ở tệp Mỹ 18–40.");
  if (findMatches(combined, ["why", "fail", "lost", "mistake", "scam", "trap", "truth", "secret", "hidden", "stop", "never", "don't", "killed", "dark"]).length) {
    viralReasons.push("Đánh vào tâm lý sợ mất mát / bóc trần sự thật ẩn (Loss Aversion & Curiosity Gap) — giữ chân người xem rất tốt.");
  }
  if (liveSuggestions.length >= 4) {
    viralReasons.push(`Từ khóa trọng tâm "${coreKeyword}" đang có ${liveSuggestions.length} cụm gợi ý tìm kiếm nóng trực tiếp trên YouTube Mỹ.`);
  }
  if (!viralReasons.length) viralReasons.push("Đánh đúng nỗi đau thực dụng của tệp Mỹ 18–40, phù hợp làm lại góc nhìn phân tích sâu Faceless.");

  const polHits = findMatches(combined, ["trump", "biden", "obama", "election", "democrat", "republican", "congress", "senate", "government", "tax", "tariff", "inflation", "fed", "policy", "war", "boycott"]);
  const relHits = findMatches(combined, ["god", "bible", "jesus", "church", "islam", "muslim", "christian", "buddha", "religion", "pastor", "faith"]);
  const celHits = findMatches(combined, ["elon", "musk", "mrbeast", "taylor swift", "bezos", "zuckerberg", "altman", "apple", "nike", "starbucks", "tesla", "amazon", "google", "openai", "netflix", "subway", "mcdonald", "huberman", "mkbhd", "ceo", "billionaire"]);

  const politics = polHits.length
    ? { hit: true, level: "warn", label: `Có liên quan (${polHits.slice(0, 4).join(", ")})`, advice: "Cảnh báo: Chuyển sang góc nhìn số liệu kinh tế/tài chính trung lập, không đứng phe đảng để tránh bóp tương tác." }
    : { hit: false, level: "good", label: "Không dính chính trị", advice: "Sạch chính trị, giữ RPM quảng cáo Mỹ cao." };

  const religion = relHits.length
    ? { hit: true, level: "bad", label: `Có nhắc tôn giáo (${relHits.slice(0, 4).join(", ")})`, advice: "Nhạy cảm cao: Tránh tranh cãi đức tin; nên đổi ví dụ hoặc bỏ qua video này." }
    : { hit: false, level: "good", label: "Không dính tôn giáo", advice: "Không đụng chạm đức tin, an toàn lâu dài." };

  const celebrity = celHits.length
    ? { hit: true, level: "cat", label: `Có đòn bẩy Nhân vật / Hãng lớn (${celHits.slice(0, 4).join(", ")})`, advice: "Lợi thế kéo view US mạnh! Chỉ phân tích số liệu công khai, không vu khống." }
    : { hit: false, level: "good", label: "Không phụ thuộc người nổi tiếng", advice: "Tập trung trực tiếp vào vấn đề người xem — bền vững lâu dài." };

  let verdict = { code: "GO", title: "✅ NÊN LÀM — Tiềm năng tốt & an toàn RPM Mỹ", detail: "Chủ đề sạch nhạy cảm, có tín hiệu tìm kiếm Mỹ rõ và rất hợp làm Faceless Commentary >= 65s." };
  if (religion.hit) {
    verdict = { code: "SKIP", title: "⛔ CÂN NHẮC BỎ — Dính yếu tố tôn giáo nhạy cảm", detail: "Dễ phát sinh tranh cãi độc hại hoặc bị giới hạn quảng cáo; nên chọn video khác sạch hơn." };
  } else if (politics.hit) {
    verdict = { code: "CAUTION", title: "⚠️ LÀM ĐƯỢC NHƯNG PHẢI TRUNG LẬP", detail: "Video có yếu tố chính sách/chính trị — tool đã tự chỉnh kịch bản sang góc độ số liệu thực tế an toàn cho bạn." };
  }

  const meta = { videoId, url, title, channel: channelHandle, channelRaw: channel, views, durationSec, publishDate, daysOld, viewsPerDay, description, keywords, coreKeyword, thumbProxy: `/api/yt-thumb?id=${videoId}` };
  const analysis = { viralScore, recentTrendLabel, viralReasons, politics, religion, celebrity, verdict, liveSuggestions, nicheName };
  const autoPlan = buildAutoFacelessPlan(meta, analysis);

  sendJson(res, 200, { meta, analysis, autoPlan });
}

async function handleTrends(req, res, parsedUrl) {
  const q = parsedUrl.searchParams.get("q") || "";
  const suggestions = await fetchYouTubeSuggest(q);
  sendJson(res, 200, { query: q, region: "US", suggestions });
}

async function handleThumbProxy(req, res, parsedUrl) {
  const id = String(parsedUrl.searchParams.get("id") || "");
  if (!/^[A-Za-z0-9_-]{11}$/.test(id)) {
    res.writeHead(400);
    return res.end("Invalid video id");
  }
  try {
    const img = await fetchUrl(`https://i.ytimg.com/vi/${id}/hqdefault.jpg`, true);
    res.writeHead(200, { "Content-Type": "image/jpeg", "Cache-Control": "public, max-age=3600" });
    res.end(img);
  } catch {
    res.writeHead(404);
    res.end("Thumbnail unavailable");
  }
}

function isAllowedImageHost(hostname) {
  const h = String(hostname || "").toLowerCase();
  return h === "i.ytimg.com" || h.endsWith(".tiktokcdn.com") || h.endsWith(".tiktokcdn-us.com") || h.endsWith(".tiktokcdn-eu.com") || h.endsWith(".muscdn.com");
}

async function handleImgProxy(req, res, parsedUrl) {
  const rawUrl = String(parsedUrl.searchParams.get("url") || "").trim();
  let target;
  try { target = new URL(rawUrl); } catch { res.writeHead(400); return res.end("Invalid url"); }
  if (target.protocol !== "https:" || !isAllowedImageHost(target.hostname)) {
    res.writeHead(403);
    return res.end("Host not allowed");
  }
  try {
    const img = await fetchUrl(target.toString(), true);
    res.writeHead(200, { "Content-Type": "image/jpeg", "Cache-Control": "public, max-age=3600" });
    res.end(img);
  } catch {
    res.writeHead(404);
    res.end("Image unavailable");
  }
}

function extractTikTokVideoUrls(html) {
  const found = new Map();
  const decoded = String(html || "").replace(/%2F/gi, "/").replace(/%3A/gi, ":").replace(/&amp;/g, "&");
  const re = /https?:\/\/(?:www\.|m\.)?tiktok\.com\/@([a-zA-Z0-9._]{2,30})\/video\/(\d{10,24})/g;
  for (const m of decoded.matchAll(re)) {
    const handle = m[1];
    const vid = m[2];
    const cleanUrl = `https://www.tiktok.com/@${handle}/video/${vid}`;
    if (!found.has(vid)) found.set(vid, { videoId: vid, handle, url: cleanUrl });
  }
  return Array.from(found.values());
}

async function fetchTikTokOembed(videoUrl) {
  const raw = await fetchUrl(`https://www.tiktok.com/oembed?url=${encodeURIComponent(videoUrl)}`);
  return JSON.parse(raw);
}

function collectShortsLockups(obj, out = []) {
  if (!obj || typeof obj !== "object" || out.length >= 24) return out;
  if (obj.shortsLockupViewModel) {
    out.push(obj.shortsLockupViewModel);
    return out;
  }
  if (Array.isArray(obj)) {
    for (const item of obj) collectShortsLockups(item, out);
  } else {
    for (const k of Object.keys(obj)) collectShortsLockups(obj[k], out);
  }
  return out;
}

async function handleDiscoverTikTokVideos(req, res) {
  const body = await readJsonBody(req, 1_000_000);
  const query = String(body.query || "").trim();
  const nicheName = String(body.nicheName || "").trim();
  if (!query) return sendJson(res, 400, { error: "Thiếu từ khóa tìm video TikTok." });

  // Fetch vertical 9:16 TikTok-style / Shorts US viral hits (90% of US TikTok creators cross-post vertical hits here)
  const verticalVideos = [];
  const seen = new Set();
  const urlsToTry = [
    `https://www.youtube.com/results?search_query=${encodeURIComponent(query + " shorts")}&hl=en&gl=US`,
    `https://www.youtube.com/results?search_query=${encodeURIComponent(query)}&sp=CAMSAhAB&hl=en&gl=US`
  ];

  for (const searchUrl of urlsToTry) {
    if (verticalVideos.length >= 8) break;
    try {
      const html = await fetchUrl(searchUrl);
      const marker = "var ytInitialData = ";
      const start = html.indexOf(marker);
      if (start < 0) continue;
      const from = start + marker.length;
      const end = html.indexOf(";</script>", from);
      if (end <= from) continue;
      const initialData = JSON.parse(html.slice(from, end));

      // 1) Collect true 9:16 Vertical Shorts (shortsLockupViewModel) first!
      for (const s of collectShortsLockups(initialData, [])) {
        const id = s.onTap?.innertubeCommand?.reelWatchEndpoint?.videoId || s.entityId?.replace(/^shorts-shelf-item-/, "");
        if (!id || !/^[A-Za-z0-9_-]{11}$/.test(id) || seen.has(id)) continue;
        seen.add(id);
        const title = s.overlayMetadata?.primaryText?.content || s.accessibilityText || "";
        const viewText = s.overlayMetadata?.secondaryText?.content || "Vertical US Hit";
        const views = parseCompactViews(viewText);
        if (!title) continue;
        let score = 78;
        if (views >= 1000000) score += 18;
        else if (views >= 200000) score += 13;
        else if (views >= 50000) score += 8;
        verticalVideos.push({
          platform: "tiktok-vertical",
          videoId: id,
          url: `https://www.youtube.com/shorts/${id}`,
          thumbProxy: `/api/yt-thumb?id=${id}`,
          title: title.slice(0, 130),
          hashtags: ["#" + query.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 20), "#tiktokus"],
          channel: "US Vertical Creator",
          viewText,
          views,
          publishedText: "Video dọc 9:16 US",
          lengthText: "Shorts / TikTok",
          episodePotential: 1,
          pickReason: "🎵 Video dọc 9:16 chuẩn nhịp TikTok Mỹ — soi cách giật Hook 3s đầu rồi kéo dài thành bản phân tích sâu 65–75s người thật sạch 100%!",
          score: Math.min(98, score)
        });
        if (verticalVideos.length >= 10) break;
      }

      // 2) Also include top matching videoRenderer items
      if (verticalVideos.length < 8) {
        for (const v of collectVideoRenderers(initialData, [])) {
          const id = v.videoId;
          if (!id || seen.has(id)) continue;
          seen.add(id);
          const title = v.title?.runs?.map((r) => r.text).join("") || v.title?.simpleText || "";
          const channel = v.ownerText?.runs?.[0]?.text || v.longBylineText?.runs?.[0]?.text || "US Creator";
          const viewText = v.viewCountText?.simpleText || v.shortViewCountText?.simpleText || "";
          const publishedText = v.publishedTimeText?.simpleText || "Gần đây";
          const lengthText = v.lengthText?.simpleText || "9:16";
          const views = parseCompactViews(viewText);
          const durSec = parseLengthToSec(lengthText);
          if (!title) continue;
          let score = 68;
          if (durSec > 0 && durSec <= 95) score += 14;
          if (views >= 500000) score += 14;
          else if (views >= 100000) score += 10;
          verticalVideos.push({
            platform: "tiktok-vertical",
            videoId: id,
            url: `https://www.youtube.com/watch?v=${id}`,
            thumbProxy: `/api/yt-thumb?id=${id}`,
            title,
            hashtags: ["#" + query.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 20), "#tiktokus"],
            channel,
            viewText: viewText || "Vertical US Hit",
            views,
            publishedText,
            lengthText,
            episodePotential: 2,
            pickReason: "🔥 Video chủ đề đang hút view Mỹ — tách Hook 3s mạnh nhất + dựng kịch bản gốc 65s+ người thật sạch.",
            score: Math.min(97, score)
          });
          if (verticalVideos.length >= 10) break;
        }
      }
    } catch {}
  }

  verticalVideos.sort((a, b) => b.score - a.score);
  const tagSlug = query.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 26) || "tips";
  sendJson(res, 200, {
    ok: true,
    platform: "tiktok",
    query,
    nicheName,
    count: verticalVideos.length,
    videos: verticalVideos,
    fallbackLinks: {
      tiktokTag: `https://www.tiktok.com/tag/${encodeURIComponent(tagSlug)}`,
      googleTikTok: `https://www.google.com/search?q=${encodeURIComponent(`site:tiktok.com/@ "${query}"`)}`
    }
  });
}

async function resolveShortTikTokUrl(rawUrl) {
  if (!/vm\.tiktok\.com|vt\.tiktok\.com|tiktok\.com\/t\//i.test(rawUrl)) return rawUrl;
  return new Promise((resolve) => {
    try {
      const req = https.get(rawUrl, {
        headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0" }
      }, (res) => {
        res.resume();
        if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
          resolve(new URL(res.headers.location, rawUrl).toString().split("?")[0]);
        } else {
          resolve(rawUrl);
        }
      });
      req.on("error", () => resolve(rawUrl));
      req.setTimeout(6000, () => { req.destroy(); resolve(rawUrl); });
    } catch { resolve(rawUrl); }
  });
}

async function handleAnalyzeTikTok(req, res) {
  const body = await readJsonBody(req);
  let url = String(body.url || "").trim();
  const nicheName = String(body.nicheName || "").trim();
  if (!/tiktok\.com/i.test(url)) {
    return sendJson(res, 400, { error: "Link chưa đúng định dạng TikTok (VD: https://www.tiktok.com/@username/video/123456...)." });
  }

  url = await resolveShortTikTokUrl(url);
  const mId = url.match(/\/@([a-zA-Z0-9._]+)\/video\/(\d+)/);
  const videoId = mId ? mId[2] : String(Date.now());
  const urlHandle = mId ? mId[1] : "tiktokcreator";

  let oe;
  try {
    oe = await fetchTikTokOembed(url);
  } catch (err) {
    return sendJson(res, 502, { error: "Không đọc được video TikTok này qua oEmbed công khai (video có thể đang ẩn/riêng tư hoặc link chưa có /video/ID): " + err.message });
  }

  const rawCaption = String(oe.title || "").trim();
  const hashtags = (rawCaption.match(/#[a-zA-Z0-9_]+/g) || []).slice(0, 10);
  const title = rawCaption.replace(/#[a-zA-Z0-9_]+/g, "").replace(/\s+/g, " ").trim() || `Viral TikTok by @${urlHandle}`;
  const channelHandle = "@" + (oe.author_unique_id || urlHandle);
  const channelRaw = oe.author_name || urlHandle;
  const thumbUrl = oe.thumbnail_url || "";
  const thumbProxy = thumbUrl ? `/api/img-proxy?url=${encodeURIComponent(thumbUrl)}` : "";

  const keywords = hashtags.map((h) => h.replace(/^#/, ""));
  const coreKeyword = pickCoreKeyword(title, keywords);
  const liveSuggestions = await fetchYouTubeSuggest(coreKeyword);

  const combined = `${title} ${rawCaption} ${keywords.join(" ")}`;
  const polHits = findMatches(combined, ["trump", "biden", "obama", "election", "democrat", "republican", "congress", "senate", "government", "tax", "tariff", "inflation", "fed", "policy", "war", "boycott"]);
  const relHits = findMatches(combined, ["god", "bible", "jesus", "church", "islam", "muslim", "christian", "buddha", "religion", "pastor", "faith"]);
  const celHits = findMatches(combined, ["elon", "musk", "mrbeast", "taylor swift", "bezos", "zuckerberg", "altman", "apple", "nike", "starbucks", "tesla", "amazon", "google", "openai", "netflix", "subway", "mcdonald", "huberman", "mkbhd", "ceo", "billionaire"]);

  const politics = polHits.length
    ? { hit: true, level: "warn", label: `Có liên quan (${polHits.slice(0, 4).join(", ")})`, advice: "Cảnh báo: Chuyển sang góc nhìn số liệu thực tế trung lập, không đứng phe đảng." }
    : { hit: false, level: "good", label: "Không dính chính trị", advice: "Sạch chính trị, giữ RPM quảng cáo Mỹ cao." };
  const religion = relHits.length
    ? { hit: true, level: "bad", label: `Có nhắc tôn giáo (${relHits.slice(0, 4).join(", ")})`, advice: "Nhạy cảm cao: Tránh tranh cãi đức tin; nên đổi ví dụ hoặc bỏ qua video này." }
    : { hit: false, level: "good", label: "Không dính tôn giáo", advice: "Không đụng chạm đức tin, an toàn lâu dài." };
  const celebrity = celHits.length
    ? { hit: true, level: "cat", label: `Có đòn bẩy Nhân vật / Hãng lớn (${celHits.slice(0, 4).join(", ")})`, advice: "Lợi thế kéo view US mạnh! Chỉ phân tích số liệu công khai, không vu khống." }
    : { hit: false, level: "good", label: "Không phụ thuộc người nổi tiếng", advice: "Tập trung trực tiếp vào vấn đề người xem — bền vững lâu dài." };

  const viralScore = Math.min(95, 76 + (liveSuggestions.length >= 4 ? 10 : 4) + (hashtags.length >= 2 ? 6 : 2));
  const recentTrendLabel = `🎵 Nguồn đối thủ TikTok Mỹ (${hashtags.slice(0, 3).join(" ") || coreKeyword}) — Cùng nền tảng, bám chuẩn Hook 3s!`;
  const viralReasons = [
    `Video đang nằm trực tiếp trên TikTok Mỹ của kênh ${channelHandle} — học được ngay nhịp Hook 3s đầu và chủ đề khán giả Mỹ đang bàn tán.`,
    hashtags.length ? `Bộ hashtag đối thủ đang dùng: ${hashtags.slice(0, 5).join(" ")} — rất hợp đối chiếu kéo tệp cùng ngách.` : "Nội dung đánh trực diện vào nỗi đau/tò mò của tệp 18–40 Mỹ.",
    liveSuggestions.length >= 3 ? `Chủ đề "${coreKeyword}" còn có ${liveSuggestions.length} cụm tìm kiếm nóng trên YouTube/Google Mỹ — cực hợp để làm bản 65s+ đào sâu phần đối thủ TikTok chưa nói!` : "Hãy khai thác góc nhìn sâu hơn (số liệu + 3 bước làm thực tế) thay vì làm ngắn nông giống video gốc.",
    "🛡️ Quy tắc an toàn Creator Rewards: TUYỆT ĐỐI KHÔNG cắt re-up clip TikTok gốc này (bot TikTok quét vân tay rất gắt). Kịch bản bên dưới sẽ dựng lại 100% bằng video người thật sạch + giọng Mỹ gốc!"
  ];

  let verdict = { code: "GO", title: "✅ NÊN LÀM BẢN ĐÀO SÂU GỐC (65s+ Người Thật)", detail: "Lấy ý tưởng & Hook từ đối thủ TikTok này, nhưng đào sâu số liệu + 3 bước thực chiến và dựng bằng 100% clip người thật sạch để ăn trọn RPM Creator Rewards!" };
  if (religion.hit) {
    verdict = { code: "SKIP", title: "⛔ CÂN NHẮC BỎ — Dính yếu tố tôn giáo nhạy cảm", detail: "Dễ phát sinh tranh cãi hoặc bị giới hạn phân phối." };
  } else if (politics.hit) {
    verdict = { code: "CAUTION", title: "⚠️ LÀM ĐƯỢC NHƯNG PHẢI TRUNG LẬP", detail: "Chuyển sang góc độ số liệu trung lập." };
  }

  const meta = {
    platform: "tiktok",
    videoId,
    url,
    title,
    channel: channelHandle,
    channelRaw,
    views: 250000,
    durationSec: 65,
    publishDate: "",
    daysOld: 14,
    viewsPerDay: 18000,
    description: rawCaption,
    keywords,
    hashtags,
    coreKeyword,
    thumbUrl,
    thumbProxy
  };
  const analysis = { viralScore, recentTrendLabel, viralReasons, politics, religion, celebrity, verdict, liveSuggestions, nicheName };

  // Build Transformative Counter-Angle / Deep-Dive Script specifically for TikTok-sourced ideas
  const shortTopic = title.length > 44 ? title.slice(0, 41).trim() + "..." : title;
  const scenes = [
    {
      type: "focal",
      label: "01 · TIKTOK TREND HOOK (0-6s)",
      dur: 6,
      title: "EVERYONE SAW THIS VIRAL TAKE — HERE IS THE MISSING PIECE",
      body: `This topic ("${shortTopic}") is blowing up on US TikTok right now. Stay 60 seconds — I'll show you the part almost nobody explains.`,
      spoken: `Stop scrolling. Everybody on TikTok is talking about this right now, but almost everyone misses the most important part. Give me sixty seconds and I will show you the three-step breakdown they left out.`
    },
    {
      type: "context",
      label: "02 · OPEN LOOP & REAL CAUSE",
      dur: 13,
      title: "WHY THE SURFACE ADVICE FAILS",
      body: `Short clips only show the flashy result. The real difference happens behind the scenes — and step three is the exact move that changes your results.`,
      spoken: `Short viral clips only show the surface result, so ninety percent of people try it and quit in three days. Wrong move. The real shift happens underneath, and step three at the end is what actually makes it stick.`
    },
    {
      type: "chart",
      label: "03 · DATA & CONTRAST PROOF",
      dur: 17,
      title: "VIRAL HYPE VS REAL SYSTEM",
      chartLabelA: "Copying Surface Trend",
      chartValA: 19,
      chartLabelB: "Using Full 3-Step System",
      chartValB: 88,
      body: `Following a 15-second trend blindly works ~19% of the time. Applying the structured 3-step method behind "${coreKeyword}" pushes real consistency near 88%.`,
      spoken: `Look at this real gap. Following a quick trend without the system behind it works less than nineteen percent of the time. Applying the structured three-step method pushes real consistency close to eighty-eight percent.`
    },
    {
      type: "steps",
      label: "04 · THE 3-STEP PLAYBOOK",
      dur: 18,
      title: "3 MOVES THEY DIDN'T SHOW YOU",
      steps: [
        `Audit the hidden trap inside "${coreKeyword}" before copying anyone`,
        "Replace random guessing with one repeatable daily benchmark",
        "Track one measurable metric for 7 days to lock in momentum"
      ],
      spoken: `Here are the three moves the viral video did not show you. Step one: spot the hidden trap before copying anyone blindly. Step two: replace random guessing with one simple daily benchmark. Step three: track one clear number for seven straight days so results actually compound.`
    },
    {
      type: "verdict",
      label: "05 · SAVE & DEBATE CTA",
      dur: 11,
      title: "SAVE THIS BEFORE IT GETS BURIED",
      body: `Save this deeper breakdown so you keep step 2 — and tell me below: did the viral trend work for you, or did you hit this exact wall?`,
      spoken: `Hit save right now before this gets buried in your feed. Now tell me honestly in the comments: did the original viral trend work for you, or did you hit this exact wall too?`
    }
  ];
  const totalSec = scenes.reduce((s, x) => s + x.dur, 0);
  const autoPlan = {
    sceneCount: scenes.length,
    totalSec,
    audienceRetentionMode: true,
    reasonForScenes: `Tự chuyển hóa từ trend TikTok (${channelHandle}) thành bản đào sâu gốc ${totalSec}s (5 cảnh giữ chân + 100% footage người thật sạch): 0–6s bắt đúng trend đang nóng + hứa chỉ ra phần đối thủ chưa nói → chứng minh số liệu → 3 bước làm thật → kéo Save & Comment!`,
    scenes,
    fullNarration: scenes.map((s) => s.spoken).join(" ")
  };

  sendJson(res, 200, { meta, analysis, autoPlan });
}

async function handleTTS(req, res) {
  const body = await readJsonBody(req);
  const text = String(body.text || "").trim().slice(0, 2200);
  const voice = ALLOWED_VOICES.has(body.voice) ? body.voice : "en-US-BrianNeural";
  const rate = /^[+-]\d{1,2}%$/.test(String(body.rate || "")) ? body.rate : "+4%";
  if (!text) return sendJson(res, 400, { error: "Nội dung đọc đang trống." });

  const tmpFile = path.join(os.tmpdir(), `vibe-tts-${Date.now()}-${Math.random().toString(36).slice(2)}.mp3`);
  const workerPath = path.join(ROOT, "tts_worker.py");

  await new Promise((resolve, reject) => {
    const child = spawn("python", [workerPath, voice, rate, tmpFile], { windowsHide: true });
    let errOut = "";
    child.stderr.on("data", (d) => { errOut += d.toString(); });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) resolve();
      else reject(new Error(errOut || `Python TTS thoát mã ${code}`));
    });
    child.stdin.write(text);
    child.stdin.end();
  });

  try {
    const mp3 = fs.readFileSync(tmpFile);
    res.writeHead(200, { "Content-Type": "audio/mpeg", "Content-Length": mp3.length });
    res.end(mp3);
  } finally {
    fs.unlink(tmpFile, () => {});
  }
}

function findCapCutExe() {
  const localApp = process.env.LOCALAPPDATA || "";
  const candidates = [
    path.join(localApp, "CapCut", "Apps", "CapCut.exe"),
    path.join(localApp, "CapCut", "CapCut.exe"),
    "C:\\Program Files\\CapCut\\CapCut.exe",
    "C:\\Program Files (x86)\\CapCut\\CapCut.exe"
  ];
  for (const p of candidates) {
    try { if (fs.existsSync(p)) return p; } catch {}
  }
  return null;
}

async function handleExportCapCut(req, res) {
  const body = await readJsonBody(req, 150_000_000);
  const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
  const exportDir = path.join(ROOT, "exports", `capcut-pack-${stamp}`);
  fs.mkdirSync(exportDir, { recursive: true });

  const savedFiles = [];
  let videoPath = "";

  if (body.videoBase64) {
    const clean = String(body.videoBase64).replace(/^data:[^;]+;base64,/, "");
    videoPath = path.join(exportDir, "01-video-faceless-9x16.webm");
    fs.writeFileSync(videoPath, Buffer.from(clean, "base64"));
    savedFiles.push("01-video-faceless-9x16.webm");
  }

  if (body.voiceBase64) {
    const clean = String(body.voiceBase64).replace(/^data:[^;]+;base64,/, "");
    const voicePath = path.join(exportDir, "02-giong-doc-my-rieng.mp3");
    fs.writeFileSync(voicePath, Buffer.from(clean, "base64"));
    savedFiles.push("02-giong-doc-my-rieng.mp3");
  }

  if (body.guideText) {
    fs.writeFileSync(path.join(exportDir, "03-HUONG-DAN-EDIT-CAPCUT.txt"), String(body.guideText), "utf8");
    savedFiles.push("03-HUONG-DAN-EDIT-CAPCUT.txt");
  }

  if (body.projectJson) {
    fs.writeFileSync(path.join(exportDir, "04-du-an-goc-khang-cao.json"), JSON.stringify(body.projectJson, null, 2), "utf8");
    savedFiles.push("04-du-an-goc-khang-cao.json");
  }

  // Open Explorer highlighting the exported video file so user can drag directly into CapCut
  if (videoPath) {
    spawn("explorer.exe", ["/select,", videoPath], { detached: true, stdio: "ignore" }).unref();
  } else {
    spawn("explorer.exe", [exportDir], { detached: true, stdio: "ignore" }).unref();
  }

  // Launch CapCut Desktop if installed
  const capcutExe = findCapCutExe();
  let launchedCapCut = false;
  if (capcutExe && body.launchCapCut !== false) {
    try {
      spawn(capcutExe, [], { detached: true, stdio: "ignore" }).unref();
      launchedCapCut = true;
    } catch {}
  }

  sendJson(res, 200, {
    ok: true,
    exportDir,
    savedFiles,
    capcutFound: Boolean(capcutExe),
    launchedCapCut
  });
}

function detectLocalGoogleDriveDir(customPath) {
  const candidates = [];
  if (customPath) candidates.push(customPath);
  const userProfile = process.env.USERPROFILE || "";
  candidates.push(
    "G:\\My Drive",
    "G:\\Drive của tôi",
    "H:\\My Drive",
    "H:\\Drive của tôi",
    path.join(userProfile, "Google Drive"),
    path.join(userProfile, "My Drive")
  );
  for (const dir of candidates) {
    try { if (dir && fs.existsSync(dir)) return dir; } catch {}
  }
  return null;
}

function postJsonHttps(targetUrl, payloadObj, redirectLeft = 3) {
  return new Promise((resolve, reject) => {
    const data = JSON.stringify(payloadObj);
    const u = new URL(targetUrl);
    const req = https.request({
      hostname: u.hostname,
      port: u.port || 443,
      path: u.pathname + u.search,
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Content-Length": Buffer.byteLength(data)
      }
    }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirectLeft > 0) {
        res.resume();
        return resolve(fetchUrl(res.headers.location, false, redirectLeft - 1));
      }
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    });
    req.on("error", reject);
    req.setTimeout(45000, () => req.destroy(new Error("Quá thời gian tải lên Google Drive.")));
    req.write(data);
    req.end();
  });
}

async function handleLoopSave(req, res) {
  const body = await readJsonBody(req, 150_000_000);
  const rawName = String(body.fileName || "edit1.webm").replace(/[^a-zA-Z0-9._-]/g, "");
  if (!rawName.endsWith(".webm")) return sendJson(res, 400, { error: "Tên file không hợp lệ." });
  const loopDir = path.join(ROOT, "exports", "loop");
  fs.mkdirSync(loopDir, { recursive: true });
  const outPath = path.join(loopDir, rawName);
  const clean = String(body.videoBase64 || "").replace(/^data:[^;]+;base64,/, "");
  const buf = Buffer.from(clean, "base64");
  fs.writeFileSync(outPath, buf);
  sendJson(res, 200, { ok: true, fileName: rawName, filePath: outPath, sizeBytes: buf.length });
}

async function handleLoopDelete(req, res) {
  const body = await readJsonBody(req, 1_000_000);
  const rawName = String(body.fileName || "").replace(/[^a-zA-Z0-9._-]/g, "");
  const loopDir = path.resolve(ROOT, "exports", "loop");
  const target = path.resolve(loopDir, rawName);
  if (!rawName || !target.startsWith(loopDir)) {
    return sendJson(res, 400, { error: "Đường dẫn xóa không hợp lệ." });
  }
  let deleted = false;
  if (fs.existsSync(target)) {
    fs.unlinkSync(target);
    deleted = true;
  }
  sendJson(res, 200, { ok: true, fileName: rawName, deleted });
}

async function handleGDriveStatus(req, res) {
  const detected = detectLocalGoogleDriveDir();
  sendJson(res, 200, { localDriveFound: Boolean(detected), localDrivePath: detected || "" });
}

async function handleUploadGDrive(req, res) {
  const body = await readJsonBody(req, 150_000_000);
  const fileName = String(body.fileName || `PASSED_${Date.now()}.webm`).replace(/[^a-zA-Z0-9._-]/g, "");
  const cleanVideo = String(body.videoBase64 || "").replace(/^data:[^;]+;base64,/, "");
  if (!cleanVideo) return sendJson(res, 400, { error: "Thiếu dữ liệu video để đẩy lên Google Drive." });

  // Always archive a local PASSED copy first
  const passedDir = path.join(ROOT, "exports", "passed-96plus");
  fs.mkdirSync(passedDir, { recursive: true });
  const localPassedVideo = path.join(passedDir, fileName);
  fs.writeFileSync(localPassedVideo, Buffer.from(cleanVideo, "base64"));

  const cleanVoice = body.voiceBase64 ? String(body.voiceBase64).replace(/^data:[^;]+;base64,/, "") : "";
  if (cleanVoice) {
    fs.writeFileSync(path.join(passedDir, fileName.replace(/\.webm$/i, ".mp3")), Buffer.from(cleanVoice, "base64"));
  }
  if (body.projectJson) {
    fs.writeFileSync(path.join(passedDir, fileName.replace(/\.webm$/i, ".json")), JSON.stringify(body.projectJson, null, 2), "utf8");
  }

  // Method 1: Google Apps Script Web App URL (if configured by user)
  const webAppUrl = String(body.webAppUrl || "").trim();
  const isMp4File = /\.mp4$/i.test(fileName);
  const videoMime = isMp4File ? "video/mp4" : "video/webm";
  if (webAppUrl && webAppUrl.startsWith("https://script.google.com/")) {
    try {
      const respText = await postJsonHttps(webAppUrl, {
        fileName,
        mimeType: videoMime,
        base64: cleanVideo,
        folderName: "VibeContentStudio_Passed"
      });
      let parsed = {};
      try { parsed = JSON.parse(respText); } catch {}
      return sendJson(res, 200, {
        ok: true,
        method: "apps-script",
        driveUrl: parsed.url || "",
        localPassedVideo,
        message: "Đã tải thẳng lên Google Drive qua Apps Script Web App!"
      });
    } catch (err) {
      return sendJson(res, 502, { error: "Lỗi đẩy qua Apps Script: " + err.message, localPassedVideo });
    }
  }

  // Method 2: Google Drive for Desktop synced folder (G:\My Drive or G:\Drive của tôi or custom folder)
  const localDrive = detectLocalGoogleDriveDir(String(body.localDriveDir || "").trim());
  if (localDrive) {
    try {
      const destDir = path.join(localDrive, "VibeContentStudio_Passed");
      fs.mkdirSync(destDir, { recursive: true });
      const destVideo = path.join(destDir, fileName);
      fs.copyFileSync(localPassedVideo, destVideo);
      if (cleanVoice) {
        fs.copyFileSync(path.join(passedDir, fileName.replace(/\.webm$/i, ".mp3")), path.join(destDir, fileName.replace(/\.webm$/i, ".mp3")));
      }
      spawn("explorer.exe", ["/select,", destVideo], { detached: true, stdio: "ignore" }).unref();
      return sendJson(res, 200, {
        ok: true,
        method: "local-gdrive-sync",
        destVideo,
        localPassedVideo,
        message: `Đã lưu thẳng vào Google Drive trên máy (${destVideo}) — Google Drive đang tự đồng bộ lên mây!`
      });
    } catch (err) {
      return sendJson(res, 500, { error: "Không ghi được vào ổ Google Drive: " + err.message, localPassedVideo });
    }
  }

  // Fallback: Saved locally in exports/passed-96plus & open Explorer + Drive web
  spawn("explorer.exe", ["/select,", localPassedVideo], { detached: true, stdio: "ignore" }).unref();
  sendJson(res, 200, {
    ok: true,
    method: "local-archive-ready",
    localPassedVideo,
    message: "Đã lưu bản đạt >=96 vào exports/passed-96plus. Để tự bay thẳng lên Google Drive, hãy cài Google Drive Desktop (ổ G:) hoặc dán link Google Apps Script Web App."
  });
}

function parseCompactViews(str) {
  const s = String(str || "").toLowerCase().replace(/,/g, "").trim();
  const m = s.match(/([\d.]+)\s*([kmb])?/);
  if (!m) return 0;
  let num = parseFloat(m[1]) || 0;
  if (m[2] === "k") num *= 1e3;
  else if (m[2] === "m") num *= 1e6;
  else if (m[2] === "b") num *= 1e9;
  return Math.round(num);
}

function parseLengthToSec(str) {
  const parts = String(str || "").trim().split(":").map((n) => Number(n) || 0);
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  return 0;
}

function collectVideoRenderers(obj, out = []) {
  if (!obj || typeof obj !== "object" || out.length >= 24) return out;
  if (obj.videoRenderer && obj.videoRenderer.videoId) {
    out.push(obj.videoRenderer);
    return out;
  }
  if (Array.isArray(obj)) {
    for (const item of obj) collectVideoRenderers(item, out);
  } else {
    for (const k of Object.keys(obj)) collectVideoRenderers(obj[k], out);
  }
  return out;
}

function simplifySearchQuery(q) {
  const stop = new Set(["the", "this", "that", "with", "from", "your", "have", "what", "how", "why", "and", "for", "you", "not", "worth", "buying", "under", "about", "into", "that", "actually", "really", "usa", "us"]);
  const words = String(q || "").replace(/[^a-zA-Z0-9\s]/g, " ").split(/\s+/).filter((w) => w.length >= 3 && !stop.has(w.toLowerCase()));
  return words.slice(0, 3).join(" ") || String(q || "").split(/\s+/).slice(0, 2).join(" ");
}

async function fetchYouTubeSearchBatch(query, sp) {
  const spPart = sp ? `&sp=${sp}` : "";
  const searchUrl = `https://www.youtube.com/results?search_query=${encodeURIComponent(query)}${spPart}&hl=en&gl=US`;
  const html = await fetchUrl(searchUrl);
  const marker = "var ytInitialData = ";
  const start = html.indexOf(marker);
  if (start < 0) return [];
  const from = start + marker.length;
  const end = html.indexOf(";</script>", from);
  if (end <= from) return [];
  try {
    const initialData = JSON.parse(html.slice(from, end));
    return collectVideoRenderers(initialData, []);
  } catch {
    return [];
  }
}

async function handleDiscoverVideos(req, res) {
  const body = await readJsonBody(req, 1_000_000);
  const query = String(body.query || "").trim();
  const mode = String(body.mode || "recent-hot"); // recent-hot | evergreen-top | long-series
  if (!query) return sendJson(res, 400, { error: "Thiếu từ khóa tìm kiếm." });

  // Verified working YouTube search filter tokens (sp):
  // recent-hot: This month (EgIIBA==) — CAMSBAgDEAE= was returning 0 videos for long queries!
  // long-series: 4-20 min videos + This month (EgYIAxABGAE=)
  // evergreen-top: This year (EgIIBQ==)
  const spMap = {
    "recent-hot": "EgIIBA%3D%3D",
    "evergreen-top": "EgIIBQ%3D%3D",
    "long-series": "EgYIAxABGAE%3D"
  };
  const primarySp = spMap[mode] || spMap["recent-hot"];
  const shortQ = simplifySearchQuery(query);

  // 4-tier automatic fallback cascade so it NEVER returns 0 videos for valid niche queries!
  const attempts = [
    { q: query, sp: primarySp, note: "" },
    { q: query, sp: "EgIIBQ%3D%3D", note: "Đã tự mở rộng sang video nổi bật trong năm qua để có thêm lựa chọn chất lượng." },
    { q: query, sp: "", note: "Đã tự nới lỏng bộ lọc thời gian để lấy đủ video nhiều lượt xem nhất cho từ khóa này." },
    ...(shortQ && shortQ.toLowerCase() !== query.toLowerCase()
      ? [{ q: shortQ, sp: "", note: `Từ khóa gốc quá hẹp — máy đã tự rút gọn thành "${shortQ}" để lấy đủ video hot.` }]
      : [])
  ];

  const seen = new Set();
  const videos = [];
  let usedFallbackNote = "";

  for (const step of attempts) {
    if (videos.length >= 6) break;
    let rawVideos = [];
    try { rawVideos = await fetchYouTubeSearchBatch(step.q, step.sp); } catch {}
    if (rawVideos.length && !videos.length && step.note) usedFallbackNote = step.note;

    for (const v of rawVideos) {
      const id = v.videoId;
      if (!id || seen.has(id)) continue;
      seen.add(id);

      const title = v.title?.runs?.map((r) => r.text).join("") || v.title?.simpleText || "";
      const channel = v.ownerText?.runs?.[0]?.text || v.longBylineText?.runs?.[0]?.text || "Unknown";
      const viewText = v.viewCountText?.simpleText || v.shortViewCountText?.simpleText || "";
      const publishedText = v.publishedTimeText?.simpleText || "";
      const lengthText = v.lengthText?.simpleText || "";
      const views = parseCompactViews(viewText);
      const durSec = parseLengthToSec(lengthText);

      // Recommend how many 65s TikTok episodes can be extracted from this 1 YouTube video!
      let episodePotential = 1;
      let pickReason = "Video ngắn — thích hợp làm 1 tập phản biện/phân tích nhanh.";
      if (durSec >= 900) {
        episodePotential = 5;
        pickReason = "🔥 Mỏ vàng dài >=15p — tách được 4–5 tập TikTok 65s riêng biệt (không lo cạn ý tưởng)!";
      } else if (durSec >= 480) {
        episodePotential = 3;
        pickReason = "✅ Độ dài đẹp 8–15p — dễ tách thành 3 tập TikTok (Hook bẫy / Biểu đồ / 3 bước).";
      } else if (durSec >= 180) {
        episodePotential = 2;
        pickReason = "👍 Độ dài 3–8p — làm được 1–2 tập phân tích sắc gọn.";
      }

      // Rank best candidate videos by views + optimal 7-25m length + recency
      let score = 60;
      if (views >= 500000) score += 22;
      else if (views >= 100000) score += 16;
      else if (views >= 30000) score += 10;
      else if (views >= 10000) score += 5;
      if (durSec >= 420 && durSec <= 1500) score += 12;
      if (/day|week|month|hour/i.test(publishedText)) score += 6;

      if (title) {
        videos.push({
          videoId: id,
          url: `https://www.youtube.com/watch?v=${id}`,
          thumbProxy: `/api/yt-thumb?id=${id}`,
          title,
          channel,
          viewText: viewText || "Chưa rõ view",
          views,
          publishedText: publishedText || "Gần đây",
          lengthText: lengthText || "—",
          durSec,
          episodePotential,
          pickReason,
          score: Math.min(99, score)
        });
      }
      if (videos.length >= 12) break;
    }
  }

  videos.sort((a, b) => b.score - a.score);
  const tagSlug = query.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 26) || "tips";
  sendJson(res, 200, {
    query,
    mode,
    count: videos.length,
    usedFallbackNote,
    videos: videos.slice(0, 10),
    fallbackLinks: {
      youtubeSearch: `https://www.youtube.com/results?search_query=${encodeURIComponent(query)}`,
      tiktokTag: `https://www.tiktok.com/tag/${encodeURIComponent(tagSlug)}`,
      googleTikTok: `https://www.google.com/search?q=${encodeURIComponent(`site:tiktok.com/@ "${query}"`)}`
    }
  });
}

async function checkSingleTikTokHandle(handle) {
  const clean = String(handle || "").replace(/^@/, "").replace(/[^a-zA-Z0-9._]/g, "").toLowerCase();
  if (!clean) return { handle: "", status: "invalid", label: "Tên không hợp lệ" };
  const profileUrl = `https://www.tiktok.com/@${clean}`;
  try {
    const html = await fetchUrl(profileUrl);
    const hasUser = html.includes(`"uniqueId":"${clean}"`) || html.includes(`"uniqueId": "${clean}"`);
    const notFound = html.includes("Couldn't find this account") || html.includes('"statusCode":10202') || html.includes('"statusCode":10221');
    if (hasUser) {
      return { handle: clean, url: profileUrl, status: "taken", label: "❌ Đã có người dùng trên TikTok" };
    }
    if (notFound) {
      return { handle: clean, url: profileUrl, status: "available", label: "✅ Chưa thấy trùng — Có thể đặt được!" };
    }
    return { handle: clean, url: profileUrl, status: "check-manual", label: "🔎 Cần bấm mở kiểm tra trực tiếp" };
  } catch (err) {
    if (String(err.message || "").includes("404")) {
      return { handle: clean, url: profileUrl, status: "available", label: "✅ Trống (HTTP 404) — Đặt được!" };
    }
    return { handle: clean, url: profileUrl, status: "check-manual", label: "🔎 TikTok giới hạn quét — Bấm mở kiểm tra 1 chạm" };
  }
}

async function handleCheckTikTokChannel(req, res) {
  const body = await readJsonBody(req, 500_000);
  const handles = Array.isArray(body.handles) ? body.handles.slice(0, 6) : [];
  const keyword = String(body.keyword || "").trim();
  const [results, suggestions] = await Promise.all([
    Promise.all(handles.map(checkSingleTikTokHandle)),
    keyword ? fetchYouTubeSuggest(keyword) : Promise.resolve([])
  ]);
  sendJson(res, 200, { ok: true, results, liveKeywordSuggestions: suggestions });
}

async function handleScanTikTokCompetitors(req, res) {
  const body = await readJsonBody(req, 500_000);
  const keyword = String(body.keyword || "").trim();
  if (!keyword) return sendJson(res, 400, { error: "Thiếu từ khóa ngách để quét đối thủ TikTok." });

  const handles = new Map();
  // Scan public DuckDuckGo HTML index for TikTok channels/videos matching this niche keyword
  const queries = [
    `site:tiktok.com/@ "${keyword}"`,
    `site:tiktok.com ${keyword} tips`
  ];

  for (const q of queries) {
    try {
      const html = await fetchUrl(`https://html.duckduckgo.com/html/?q=${encodeURIComponent(q)}`);
      const matches = html.matchAll(/tiktok\.com\/@([a-zA-Z0-9._]{2,30})/g);
      for (const m of matches) {
        const h = m[1].toLowerCase();
        if (!["tiktok", "search", "discover", "explore", "tag", "music"].includes(h)) {
          if (!handles.has(h)) handles.set(h, `https://www.tiktok.com/@${h}`);
        }
      }
    } catch {}
  }

  const list = Array.from(handles.entries()).slice(0, 25).map(([handle, url]) => ({ handle, url }));
  const count = list.length;

  let verdict;
  if (count === 0) {
    verdict = {
      level: "warn",
      title: "🔎 Không lấy đủ mẫu từ công cụ tìm kiếm (hoặc ngách cực mới)",
      detail: "Hãy bấm nút 'Soi kênh TikTok qua Google' bên cạnh để đối chiếu nhanh bằng mắt — nếu thấy khoảng 5–12 kênh làm thì CHỐT NGAY!"
    };
  } else if (count <= 12) {
    verdict = {
      level: "pass",
      title: `✅ CHỐT NGÁCH ĐƯỢC! Quét thấy ${count} đối thủ trực tiếp trên TikTok (≤ 12 kênh)`,
      detail: "Mật độ đối thủ tầm trung — có người làm chứng tỏ có nhu cầu thật, nhưng chưa bị bão hòa nên kênh mới hoàn toàn có cửa bật view!"
    };
  } else if (count <= 20) {
    verdict = {
      level: "warn",
      title: `⚠️ CẠNH TRANH KHÁ ĐÔNG (${count} đối thủ trực tiếp)`,
      detail: "Vẫn làm được nếu bạn đi sâu vào 1 nhánh con cụ thể hơn (bấm 1 trong 5 nhánh con ở Bước 1B để chọn góc ngách ít đụng hàng hơn)."
    };
  } else {
    verdict = {
      level: "fail",
      title: `⛔ NGÁCH NÀY ĐANG RẤT ĐÔNG (${count}+ đối thủ trực tiếp)`,
      detail: "Khó bật kênh mới nếu làm chủ đề chung — hãy thu hẹp từ khóa ngách hoặc chọn ngách khác có mật độ ≤ 10–12 đối thủ."
    };
  }

  sendJson(res, 200, { ok: true, keyword, count, competitors: list, verdict });
}

async function handleSaveCarousel(req, res) {
  const body = await readJsonBody(req, 60_000_000);
  const slides = Array.isArray(body.slides) ? body.slides.slice(0, 10) : [];
  if (!slides.length) return sendJson(res, 400, { error: "Không có ảnh slide để lưu." });

  const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
  const outDir = path.join(ROOT, "exports", `carousel-5-anh-${stamp}`);
  fs.mkdirSync(outDir, { recursive: true });

  const saved = [];
  slides.forEach((dataUrl, i) => {
    const clean = String(dataUrl || "").replace(/^data:[^;]+;base64,/, "");
    const fname = `slide-0${i + 1}.png`;
    fs.writeFileSync(path.join(outDir, fname), Buffer.from(clean, "base64"));
    saved.push(fname);
  });

  if (body.captionText) {
    fs.writeFileSync(path.join(outDir, "caption-va-hashtag.txt"), String(body.captionText), "utf8");
    saved.push("caption-va-hashtag.txt");
  }

  spawn("explorer.exe", [outDir], { detached: true, stdio: "ignore" }).unref();
  sendJson(res, 200, { ok: true, outDir, saved });
}

const NICHE_BROLL_DEFAULTS = {
  "us-01": ["laptop", "office", "typing", "working", "coffee", "desk"],
  "us-02": ["money", "laptop", "coffee", "business", "desk", "thinking"],
  "us-03": ["office", "meeting", "stressed", "business", "laptop", "walking"],
  "us-04": ["desk", "keyboard", "headphones", "laptop", "coffee", "working"],
  "us-05": ["apartment", "living-room", "kitchen", "home", "cleaning", "morning"],
  "us-06": ["phone", "tired", "stressed", "morning", "laptop", "walking"],
  "us-07": ["sleeping", "stretching", "workout", "running", "coffee", "tired"],
  "us-08": ["city", "shopping", "coffee", "business", "office", "street"],
  "us-09": ["phone", "typing", "stressed", "credit-card", "laptop", "night"],
  "us-10": ["bridge", "city", "airplane", "architecture", "traffic", "construction"],
  "us-11": ["cinema", "night", "city", "neon", "film", "dark"],
  "us-12": ["tokyo", "neon", "night", "city", "japan", "street"],
  "us-13": ["night", "rain", "city", "street", "dark", "shadow"],
  "us-14": ["japan", "temple", "mountain", "morning", "meditation", "forest"],
  "us-15": ["city", "forest", "night", "street", "mountain", "cinema"]
};

const SAFE_MIXKIT_FALLBACKS = ["people", "office", "phone", "laptop", "coffee", "walking", "city", "working"];

function resolveKeywordsForNiche(nicheId, customKeywords = [], fallbackQuery = "") {
  const stop = new Set(["for", "the", "and", "with", "how", "why", "tips", "usa", "us", "tutorial", "explained", "best", "under", "from", "your"]);
  let kws = Array.isArray(customKeywords) && customKeywords.length ? customKeywords.slice(0, 6) : [];
  if (!kws.length && NICHE_BROLL_DEFAULTS[nicheId]) kws = NICHE_BROLL_DEFAULTS[nicheId].slice();
  if (!kws.length && fallbackQuery) {
    kws = String(fallbackQuery).toLowerCase().replace(/[^a-z0-9\s]/g, " ").split(/\s+/).filter((w) => w.length >= 3 && !stop.has(w)).slice(0, 6);
  }
  const merged = [];
  for (const k of [...kws, ...SAFE_MIXKIT_FALLBACKS]) {
    const clean = String(k || "").toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-|-$/g, "");
    if (clean && !merged.includes(clean)) merged.push(clean);
  }
  return merged;
}

async function fetchMixkitMp4sForKeyword(kw, limit = 2) {
  const slug = String(kw || "phone").toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-|-$/g, "");
  const url = `https://mixkit.co/free-stock-video/${slug}/`;
  try {
    const html = await fetchUrl(url);
    const matches = html.match(/https:\/\/assets\.mixkit\.co\/videos\/\d+\/\d+-(?:720|1080|360)\.mp4/g) || [];
    const byId = new Map();
    for (const m of matches) {
      const idM = m.match(/\/videos\/(\d+)\//);
      if (!idM) continue;
      const id = idM[1];
      // Prefer 720p (fast download + sharp 720x1280), fallback 1080p then 360p
      if (!byId.has(id) || m.includes("-720.mp4")) byId.set(id, m);
    }
    return Array.from(byId.values()).slice(0, limit);
  } catch {
    return [];
  }
}

function listLocalBrollClips(nicheId) {
  const cleanId = String(nicheId || "us-06").replace(/[^a-zA-Z0-9_-]/g, "");
  const dir = path.join(ROOT, "broll-library", cleanId);
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir)
    .filter((f) => /\.(mp4|webm|jpg|jpeg|png)$/i.test(f))
    .sort()
    .map((f) => ({ name: f, url: `/broll-library/${cleanId}/${f}`, absPath: path.join(dir, f) }));
}

async function ensureBrollOnDisk(nicheId, keywords = [], force = false, fallbackQuery = "") {
  const cleanId = String(nicheId || "us-06").replace(/[^a-zA-Z0-9_-]/g, "");
  const dir = path.join(ROOT, "broll-library", cleanId);
  fs.mkdirSync(dir, { recursive: true });

  const existing = listLocalBrollClips(cleanId);
  if (!force && existing.length >= 6) {
    return { nicheId: cleanId, cached: true, clips: existing };
  }

  const kwPool = resolveKeywordsForNiche(cleanId, keywords, fallbackQuery);
  const urls = [];
  const seen = new Set();
  for (const kw of kwPool) {
    const found = await fetchMixkitMp4sForKeyword(kw, 2);
    for (const u of found) {
      if (!seen.has(u)) { seen.add(u); urls.push({ kw, url: u }); }
      if (urls.length >= 6) break;
    }
    if (urls.length >= 6) break;
  }

  const clips = [];
  for (let i = 0; i < urls.length; i++) {
    const fname = `real_human_${String(i + 1).padStart(2, "0")}_${urls[i].kw.replace(/[^a-z0-9]/gi, "")}.mp4`;
    const outPath = path.join(dir, fname);
    try {
      if (force || !fs.existsSync(outPath) || fs.statSync(outPath).size < 20000) {
        const buf = await fetchUrl(urls[i].url, true);
        if (buf.length > 20000) fs.writeFileSync(outPath, buf);
      }
      if (fs.existsSync(outPath) && fs.statSync(outPath).size > 20000) {
        clips.push({ name: fname, url: `/broll-library/${cleanId}/${fname}`, absPath: outPath });
      }
    } catch {}
  }

  const finalClips = clips.length ? clips : listLocalBrollClips(cleanId);
  return { nicheId: cleanId, cached: false, clips: finalClips };
}

async function handleBrollStatus(req, res, parsedUrl) {
  const all = parsedUrl.searchParams.get("all") === "1";
  const nicheId = String(parsedUrl.searchParams.get("nicheId") || "us-01").replace(/[^a-zA-Z0-9_-]/g, "");
  const clips = listLocalBrollClips(nicheId);
  if (!all) {
    return sendJson(res, 200, { ok: true, nicheId, count: clips.length, clips });
  }
  const summary = {};
  let readyNiches = 0;
  for (const id of Object.keys(NICHE_BROLL_DEFAULTS)) {
    const list = listLocalBrollClips(id);
    summary[id] = list.length;
    if (list.length >= 4) readyNiches++;
  }
  sendJson(res, 200, { ok: true, nicheId, count: clips.length, clips, readyNiches, totalBuiltIn: Object.keys(NICHE_BROLL_DEFAULTS).length, summary });
}

async function handleFetchBroll(req, res) {
  const body = await readJsonBody(req, 500_000);
  const resObj = await ensureBrollOnDisk(body.nicheId || "us-06", body.keywords || [], Boolean(body.force), body.fallbackQuery || "");
  sendJson(res, 200, { ok: true, ...resObj });
}

async function handleSyncAllBroll(req, res) {
  const body = await readJsonBody(req, 500_000);
  const customList = Array.isArray(body.niches) && body.niches.length
    ? body.niches
    : Object.keys(NICHE_BROLL_DEFAULTS).map((id) => ({ id, keywords: NICHE_BROLL_DEFAULTS[id] }));

  const report = [];
  for (const item of customList.slice(0, 20)) {
    const r = await ensureBrollOnDisk(item.id, item.keywords || [], false, item.fallbackQuery || "");
    report.push({ nicheId: r.nicheId, count: r.clips.length, cached: r.cached });
  }
  const readyCount = report.filter((r) => r.count >= 4).length;
  sendJson(res, 200, { ok: true, readyCount, total: report.length, report });
}

async function handleUploadBroll(req, res) {
  const body = await readJsonBody(req, 120_000_000);
  const nicheId = String(body.nicheId || "us-06").replace(/[^a-zA-Z0-9_-]/g, "");
  const rawName = String(body.fileName || `user_${Date.now()}.mp4`).replace(/[^a-zA-Z0-9._-]/g, "");
  if (!/\.(mp4|webm|jpg|jpeg|png)$/i.test(rawName)) return sendJson(res, 400, { error: "Chỉ hỗ trợ .mp4, .webm, .jpg, .png" });
  const dir = path.join(ROOT, "broll-library", nicheId);
  fs.mkdirSync(dir, { recursive: true });
  const outPath = path.join(dir, `user_${Date.now()}_${rawName}`);
  const clean = String(body.base64 || "").replace(/^data:[^;]+;base64,/, "");
  fs.writeFileSync(outPath, Buffer.from(clean, "base64"));
  const fname = path.basename(outPath);
  sendJson(res, 200, { ok: true, clip: { name: fname, url: `/broll-library/${nicheId}/${fname}`, absPath: outPath } });
}

let lastRenderProgress = { pct: 0, msg: "Sẵn sàng", active: false, updatedAt: 0 };

async function handleRenderRealMp4(req, res) {
  const body = await readJsonBody(req, 5_000_000);
  const nicheId = String(body.nicheId || "us-06").replace(/[^a-zA-Z0-9_-]/g, "");
  const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
  const outDir = path.join(ROOT, "exports", `real-human-${nicheId}-${stamp}`);
  fs.mkdirSync(outDir, { recursive: true });

  const visualStyle = String(body.visualStyle || "real-human");
  const builtInCharStyles = new Set(["blockframe_3d", "wwe_stickman_3d", "stickman", "boxman", "clay", "animal", "anime_host", "noir_detective", "cyber_samurai", "nhan_vat_a"]);
  const customCharDir = path.join(ROOT, "assets", "characters", visualStyle.replace(/[^a-zA-Z0-9_-]/g, ""));
  const isCharOrMuseStyle = builtInCharStyles.has(visualStyle) || fs.existsSync(customCharDir);

  // Collect real-human B-roll files from local library (auto-fetch only when needed!)
  let clips = listLocalBrollClips(nicheId);
  if (!isCharOrMuseStyle && clips.length < 4) {
    const fetched = await ensureBrollOnDisk(nicheId, body.brollKeywords || [], false, body.fallbackQuery || "");
    clips = fetched.clips || [];
  }
  const brollPaths = clips.map((c) => c.absPath);
  if (!isCharOrMuseStyle && !brollPaths.length) {
    return sendJson(res, 400, { error: "Chưa có clip người thật nào trong kho! Hãy kiểm tra kết nối mạng và bấm '🌐 Tự Tải 6 Clip Video Người Thật'." });
  }

  // Save YouTube or TikTok thumbnail locally if available
  let thumbPath = "";
  const vid = String(body.meta?.videoId || "");
  const rawThumbUrl = String(body.meta?.thumbUrl || "");
  if (/^[A-Za-z0-9_-]{11}$/.test(vid) && body.meta?.platform !== "tiktok") {
    try {
      const tb = await fetchUrl(`https://i.ytimg.com/vi/${vid}/hqdefault.jpg`, true);
      thumbPath = path.join(outDir, "source_thumb.jpg");
      fs.writeFileSync(thumbPath, tb);
    } catch {}
  } else if (rawThumbUrl) {
    try {
      const parsedT = new URL(rawThumbUrl);
      if (parsedT.protocol === "https:" && isAllowedImageHost(parsedT.hostname)) {
        const tb = await fetchUrl(rawThumbUrl, true);
        thumbPath = path.join(outDir, "source_thumb.jpg");
        fs.writeFileSync(thumbPath, tb);
      }
    } catch {}
  }

  const outFileName = String(body.fileName || `REAL_HUMAN_${nicheId}.mp4`).replace(/[^a-zA-Z0-9._-]/g, "");
  const outputPath = path.join(outDir, outFileName.endsWith(".mp4") ? outFileName : outFileName + ".mp4");
  const jobPath = path.join(outDir, "job.json");
  // Resolve optional per-sentence storyboard frames into safe local absolute paths
  const rawStoryboard = Array.isArray(body.sentenceStoryboard) ? body.sentenceStoryboard : [];
  const resolvedStoryboard = rawStoryboard.map((s) => {
    let imgAbs = "";
    if (s && s.imageUrl && String(s.imageUrl).startsWith("/exports/")) {
      const candidate = path.resolve(ROOT, String(s.imageUrl).replace(/^\/+/, ""));
      if (candidate.startsWith(path.join(ROOT, "exports")) && fs.existsSync(candidate)) {
        imgAbs = candidate;
      }
    }
    return { ...s, imagePath: imgAbs || (s?.imagePath && fs.existsSync(s.imagePath) ? s.imagePath : "") };
  });

  fs.writeFileSync(jobPath, JSON.stringify({
    outputPath,
    thumbPath,
    brollPaths,
    scenes: body.scenes || [],
    sentenceStoryboard: resolvedStoryboard,
    meta: body.meta || {},
    voice: ALLOWED_VOICES.has(body.voice) ? body.voice : "en-US-BrianNeural",
    rate: body.rate || "+5%",
    bgmStyle: body.bgmStyle || "doc-pulse",
    renderMode: body.renderMode || "full",
    visualStyle: body.visualStyle || "real-human",
    channelHandle: body.channelHandle || "vibestudio.us"
  }, null, 2), "utf8");

  lastRenderProgress = { pct: 5, msg: "Đang khởi động bộ dựng MP4...", active: true, updatedAt: Date.now() };
  const resultJson = await new Promise((resolve, reject) => {
    const child = spawn("python", [path.join(ROOT, "mp4_renderer.py"), jobPath], {
      windowsHide: true,
      env: { ...process.env, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8" }
    });
    let stdout = "", stderr = "";
    child.stdout.on("data", (d) => { stdout += d.toString("utf8"); });
    child.stderr.on("data", (d) => {
      const chunk = d.toString("utf8");
      stderr += chunk;
      for (const line of chunk.split(/\r?\n/)) {
        const m = line.match(/^PROGRESS:(\d+):(.*)$/);
        if (m) {
          lastRenderProgress = { pct: Number(m[1]), msg: m[2].trim(), active: true, updatedAt: Date.now() };
        }
      }
    });
    child.on("error", (err) => { lastRenderProgress.active = false; reject(err); });
    child.on("close", (code) => {
      lastRenderProgress = { pct: code === 0 ? 100 : 0, msg: code === 0 ? "Hoàn tất!" : "Lỗi dựng MP4", active: false, updatedAt: Date.now() };
      if (code === 0) resolve(stdout.trim());
      else reject(new Error(stderr.replace(/^PROGRESS:.*\r?\n?/gm, "").trim() || `mp4_renderer.py thoát mã ${code}`));
    });
  });

  const parsed = JSON.parse(resultJson);
  const relUrl = "/exports/" + path.relative(path.join(ROOT, "exports"), parsed.outputPath).replace(/\\/g, "/");
  sendJson(res, 200, { ...parsed, videoUrl: relUrl, fileName: path.basename(parsed.outputPath) });
}

async function handleRewriteScriptPlus7(req, res) {
  const body = await readJsonBody(req, 2_000_000);
  let competitorScript = String(body.competitorScript || "").trim();
  let transcriptSource = competitorScript ? "manual" : "metadata-estimate";
  const url = String(body.url || "").trim();
  const videoId = body.videoId || extractYouTubeId(url) || "";

  // Auto-fetch real YouTube transcript captions if user did not paste custom transcript
  if (!competitorScript && videoId) {
    const cap = await scriptPlus7.fetchYouTubeTranscript(videoId, fetchUrl);
    if (cap.text && scriptPlus7.countWords(cap.text) >= 20) {
      competitorScript = cap.text;
      transcriptSource = `${cap.source} (${cap.lang})`;
    }
  }

  // Fallback to competitor description if still empty
  if (!competitorScript && body.description && scriptPlus7.countWords(body.description) >= 20) {
    competitorScript = String(body.description).replace(/https?:\/\/\S+/g, "").trim();
    transcriptSource = "video-description";
  }

  const result = scriptPlus7.buildOriginalPlus7Script({
    competitorScript,
    transcriptSource,
    title: body.title || "",
    channel: body.channel || "",
    description: body.description || "",
    durationSec: Number(body.durationSec) || 0,
    nicheName: body.nicheName || "",
    requestedEpisodes: Number(body.episodeCount) || 0,
    ensureMin65s: body.ensureMin65s !== false
  });
  sendJson(res, 200, result);
}

async function handleGenerateSentenceFrames(req, res) {
  const body = await readJsonBody(req, 5_000_000);
  const sentences = Array.isArray(body.sentences) ? body.sentences : [];
  if (!sentences.length) return sendJson(res, 400, { error: "Chưa có danh sách câu thoại để vẽ ảnh Storyboard." });

  const nicheId = String(body.nicheId || "us-13").replace(/[^a-zA-Z0-9_-]/g, "");
  const visualStyle = String(body.visualStyle || "noir_detective").replace(/[^a-zA-Z0-9_-]/g, "");
  const batchId = String(body.batchId || `sb-${nicheId}-${Date.now()}`).replace(/[^a-zA-Z0-9_-]/g, "");
  const outDir = path.join(ROOT, "exports", "storyboards", batchId);
  fs.mkdirSync(outDir, { recursive: true });

  const clips = listLocalBrollClips(nicheId);
  const brollPaths = clips.map((c) => c.absPath);
  const jobPath = path.join(outDir, "storyboard_job.json");
  fs.writeFileSync(jobPath, JSON.stringify({
    outDir,
    visualStyle,
    brollPaths,
    channelHandle: body.channelHandle || "vibestudio.us",
    sentences
  }, null, 2), "utf8");

  const resultJson = await new Promise((resolve, reject) => {
    const child = spawn("python", [path.join(ROOT, "storyboard_renderer.py"), jobPath], {
      windowsHide: true,
      env: { ...process.env, PYTHONUTF8: "1", PYTHONIOENCODING: "utf-8" }
    });
    let stdout = "", stderr = "";
    child.stdout.on("data", (d) => { stdout += d.toString("utf8"); });
    child.stderr.on("data", (d) => { stderr += d.toString("utf8"); });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) resolve(stdout.trim());
      else reject(new Error(stderr || `storyboard_renderer.py thoát mã ${code}`));
    });
  });

  const parsed = JSON.parse(resultJson);
  const frames = (parsed.frames || []).map((fr) => {
    const relUrl = "/exports/" + path.relative(path.join(ROOT, "exports"), fr.imagePath).replace(/\\/g, "/");
    return { ...fr, imageUrl: `${relUrl}?v=${Date.now()}` };
  });
  sendJson(res, 200, { ok: true, batchId, visualStyle, outDir, count: frames.length, frames });
}

async function handleUploadSentenceImage(req, res) {
  const body = await readJsonBody(req, 30_000_000);
  const batchId = String(body.batchId || `sb-custom-${Date.now()}`).replace(/[^a-zA-Z0-9_-]/g, "");
  const idx = Math.max(1, Math.min(99, Number(body.idx) || 1));
  const rawName = String(body.fileName || `custom_${idx}.png`).replace(/[^a-zA-Z0-9._-]/g, "");
  const ext = path.extname(rawName).toLowerCase();
  if (![".png", ".jpg", ".jpeg", ".webp"].includes(ext)) {
    return sendJson(res, 400, { error: "Chỉ hỗ trợ ảnh .png, .jpg, .jpeg, .webp" });
  }
  const outDir = path.join(ROOT, "exports", "storyboards", batchId);
  fs.mkdirSync(outDir, { recursive: true });
  const fname = `sentence_${String(idx).padStart(2, "0")}_custom_${Date.now()}${ext}`;
  const outPath = path.join(outDir, fname);
  const clean = String(body.base64 || "").replace(/^data:[^;]+;base64,/, "");
  fs.writeFileSync(outPath, Buffer.from(clean, "base64"));
  const relUrl = "/exports/" + path.relative(path.join(ROOT, "exports"), outPath).replace(/\\/g, "/");
  sendJson(res, 200, { ok: true, batchId, idx, imagePath: outPath, imageUrl: relUrl });
}

async function handleAiGenerateScript(req, res) {
  const body = await readJsonBody(req, 2_000_000);
  const nicheName = String(body.nicheName || "").trim();
  const topicOrUrl = String(body.topicOrUrl || "").trim();
  let competitorScript = String(body.competitorScript || "").trim();
  const visualStyle = String(body.visualStyle || "blockframe_3d").trim();
  const allowFallback = Boolean(body.allowFallback);

  let competitorTitle = "";
  let competitorChannel = "";
  let videoId = extractYouTubeId(topicOrUrl) || "";
  let thumbProxy = "";
  let platform = "topic";

  // 1. Auto-read metadata & transcript if user pasted a YouTube or TikTok URL
  if (videoId) {
    platform = "youtube";
    thumbProxy = `/api/yt-thumb?id=${videoId}`;
    try {
      const oe = JSON.parse(await fetchUrl(`https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=${videoId}&format=json`));
      competitorTitle = oe.title || "";
      competitorChannel = oe.author_name || "";
    } catch {}
    if (!competitorScript) {
      const cap = await scriptPlus7.fetchYouTubeTranscript(videoId, fetchUrl);
      if (cap.text) competitorScript = cap.text;
    }
  } else if (/tiktok\.com/i.test(topicOrUrl)) {
    platform = "tiktok";
    try {
      const oe = await fetchTikTokOembed(topicOrUrl);
      competitorTitle = oe.title || "";
      competitorChannel = oe.author_name ? `@${oe.author_name}` : "@TikTokCreator";
      if (oe.thumbnail_url) thumbProxy = `/api/img-proxy?url=${encodeURIComponent(oe.thumbnail_url)}`;
    } catch {}
  } else {
    competitorTitle = topicOrUrl;
  }

  const competitorWords = scriptPlus7.countWords(competitorScript) || 160;
  const aiStatus = aiClient.getPublicAiStatus();
  const hasInlineKey = Boolean(String(body.apiKey || "").trim());

  // 2. Use REAL AI API Key (Gemini or OpenAI) when configured!
  if (aiStatus.configured || hasInlineKey) {
    const aiResult = await aiClient.generateOriginalScriptWithAI({
      provider: body.provider || undefined,
      apiKey: body.apiKey || undefined,
      model: body.model || undefined,
      nicheName,
      topic: topicOrUrl,
      competitorTitle,
      competitorChannel,
      competitorScript,
      competitorWords,
      visualStyle
    });
    return sendJson(res, 200, {
      ...aiResult,
      meta: {
        platform,
        videoId,
        title: aiResult.title || competitorTitle || nicheName,
        sourceCredit: competitorChannel || "@OriginalAI",
        thumbProxy,
        visualStyle
      },
      competitorWords,
      transcriptFound: Boolean(competitorScript)
    });
  }

  // 3. No API Key yet -> tell UI clearly unless user explicitly asked for offline demo fallback
  if (!allowFallback) {
    return sendJson(res, 400, {
      error: "Chưa cấu hình API Key! Hãy bấm '⚙️ Cài đặt API Key' ở góc trên để dán Gemini API Key (miễn phí tại aistudio.google.com) hoặc OpenAI API Key.",
      apiKeyRequired: true
    });
  }

  // Optional demo template fallback (clearly labeled as offline demo!)
  const p7 = scriptPlus7.buildOriginalPlus7Script({
    competitorScript,
    transcriptSource: competitorScript ? "manual" : "demo-fallback",
    title: competitorTitle || nicheName,
    channel: competitorChannel || "@Demo",
    durationSec: 65,
    nicheName,
    requestedEpisodes: 1,
    ensureMin65s: true
  });
  const ep = p7.episodes[0];
  return sendJson(res, 200, {
    ok: true,
    aiPowered: false,
    provider: "offline-demo",
    model: "template-demo",
    title: ep.title,
    summaryVi: "Chế độ Demo mẫu (chưa gắn API Key). Hãy gắn Gemini hoặc OpenAI API Key để AI tự viết kịch bản sáng tạo riêng cho mọi chủ đề!",
    hookReasonVi: "Mở đầu 3 giây theo khung giữ chân chuẩn Mỹ 18–40.",
    hashtags: ["#tiktokus", "#storytime", "#facts", "#viral"],
    yourWords: ep.wordCount,
    targetWords: p7.yours.targetPlus7Words,
    totalSec: ep.estSec,
    scenes: ep.scenes,
    meta: {
      platform,
      videoId,
      title: ep.title,
      sourceCredit: competitorChannel || "@Demo",
      thumbProxy,
      visualStyle
    },
    competitorWords: p7.competitor.words,
    transcriptFound: Boolean(competitorScript)
  });
}

const PRO_PROTECTED_ENDPOINTS = new Set([
  "/api/render-real-mp4",
  "/api/sync-all-broll",
  "/api/export-capcut",
  "/api/upload-gdrive",
  "/api/save-carousel"
]);
const LICENSE_ENFORCED = process.env.ENFORCE_LICENSE === "1" || fs.existsSync(path.join(ROOT, "release-mode.flag"));

http.createServer(async (req, res) => {
  try {
    const parsedUrl = new URL(req.url || "/", `http://127.0.0.1:${PORT}`);
    const p = parsedUrl.pathname;

    // License endpoints (always accessible)
    if (p === "/api/license/status" && req.method === "GET") {
      return sendJson(res, 200, { ok: true, ...licenseCore.getLicenseStatus() });
    }
    if (p === "/api/license/activate" && req.method === "POST") {
      const body = await readJsonBody(req, 200_000);
      const r = licenseCore.activateLicense(body.key || "");
      return sendJson(res, r.ok ? 200 : 400, r);
    }
    if (p === "/api/license/deactivate" && req.method === "POST") {
      return sendJson(res, 200, licenseCore.deactivateLicense());
    }

    // AI API Key endpoints (Gemini / OpenAI)
    if (p === "/api/ai/status" && req.method === "GET") {
      return sendJson(res, 200, { ok: true, ...aiClient.getPublicAiStatus() });
    }
    if (p === "/api/ai/config" && req.method === "POST") {
      const body = await readJsonBody(req, 100_000);
      const st = body.action === "clear"
        ? aiClient.clearAiKey(body.provider)
        : aiClient.saveAiConfig(body);
      return sendJson(res, 200, { ok: true, ...st });
    }
    if (p === "/api/ai/test" && req.method === "POST") {
      const body = await readJsonBody(req, 100_000);
      const r = await aiClient.testAiConnection(body);
      return sendJson(res, 200, r);
    }
    if (p === "/api/ai/generate-script" && req.method === "POST") {
      return await handleAiGenerateScript(req, res);
    }
    if (p === "/api/characters" && req.method === "GET") {
      const charRoot = path.join(ROOT, "assets", "characters");
      const builtInDirs = new Set(["stickman", "boxman", "clay", "animal", "anime_host", "noir_detective", "cyber_samurai"]);
      const list = [];
      if (fs.existsSync(charRoot)) {
        for (const ent of fs.readdirSync(charRoot, { withFileTypes: true })) {
          if (!ent.isDirectory() || builtInDirs.has(ent.name)) continue;
          const files = fs.readdirSync(path.join(charRoot, ent.name));
          const videoCount = files.filter((f) => /\.(mp4|mov|webm)$/i.test(f)).length;
          const imageCount = files.filter((f) => /\.(png|jpg|jpeg|webp)$/i.test(f)).length;
          const pretty = ent.name.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
          list.push({ id: ent.name, name: pretty, videoCount, imageCount });
        }
      }
      return sendJson(res, 200, { ok: true, characters: list });
    }

    // Server-side PRO license enforcement (active in commercial release builds only; open in dev/GitHub clone)
    if (LICENSE_ENFORCED && PRO_PROTECTED_ENDPOINTS.has(p) && req.method === "POST") {
      const st = licenseCore.getLicenseStatus();
      if (!st.valid) {
        return sendJson(res, 402, {
          error: "Tính năng PRO yêu cầu kích hoạt Key bản quyền hợp lệ! Hãy gửi Mã Máy cho Admin để nhận Key.",
          licenseRequired: true,
          machineId: st.machineId
        });
      }
    }

    if (p === "/api/analyze-youtube" && req.method === "POST") return await handleAnalyzeYouTube(req, res);
    if (p === "/api/analyze-tiktok" && req.method === "POST") return await handleAnalyzeTikTok(req, res);
    if (p === "/api/discover-videos" && req.method === "POST") return await handleDiscoverVideos(req, res);
    if (p === "/api/discover-tiktok-videos" && req.method === "POST") return await handleDiscoverTikTokVideos(req, res);
    if (p === "/api/check-tiktok-channel" && req.method === "POST") return await handleCheckTikTokChannel(req, res);
    if (p === "/api/scan-tiktok-competitors" && req.method === "POST") return await handleScanTikTokCompetitors(req, res);
    if (p === "/api/save-carousel" && req.method === "POST") return await handleSaveCarousel(req, res);
    if (p === "/api/broll-status" && req.method === "GET") return await handleBrollStatus(req, res, parsedUrl);
    if (p === "/api/fetch-broll" && req.method === "POST") return await handleFetchBroll(req, res);
    if (p === "/api/sync-all-broll" && req.method === "POST") return await handleSyncAllBroll(req, res);
    if (p === "/api/upload-broll" && req.method === "POST") return await handleUploadBroll(req, res);
    if (p === "/api/render-real-mp4" && req.method === "POST") return await handleRenderRealMp4(req, res);
    if (p === "/api/render-progress" && req.method === "GET") return sendJson(res, 200, { ok: true, ...lastRenderProgress });
    if (p === "/api/rewrite-script-plus7" && req.method === "POST") return await handleRewriteScriptPlus7(req, res);
    if (p === "/api/generate-sentence-frames" && req.method === "POST") return await handleGenerateSentenceFrames(req, res);
    if (p === "/api/upload-sentence-image" && req.method === "POST") return await handleUploadSentenceImage(req, res);
    if (p === "/api/trends" && req.method === "GET") return await handleTrends(req, res, parsedUrl);
    if (p === "/api/yt-thumb" && req.method === "GET") return await handleThumbProxy(req, res, parsedUrl);
    if (p === "/api/img-proxy" && req.method === "GET") return await handleImgProxy(req, res, parsedUrl);
    if (p === "/api/tts" && req.method === "POST") return await handleTTS(req, res);
    if (p === "/api/export-capcut" && req.method === "POST") return await handleExportCapCut(req, res);
    if (p === "/api/loop-save" && req.method === "POST") return await handleLoopSave(req, res);
    if (p === "/api/loop-delete" && req.method === "POST") return await handleLoopDelete(req, res);
    if (p === "/api/gdrive-status" && req.method === "GET") return await handleGDriveStatus(req, res);
    if (p === "/api/upload-gdrive" && req.method === "POST") return await handleUploadGDrive(req, res);

    // Static files (STRICTLY block .env, seller-admin, private keys, license.key!)
    const rel = p === "/" ? "index.html" : p.replace(/^\/+/, "");
    const lowerRel = rel.toLowerCase();
    if (lowerRel === ".env" || lowerRel.startsWith(".env.") || lowerRel.includes("/.env") || lowerRel.startsWith("seller-admin") || lowerRel.endsWith(".pem") || lowerRel.endsWith(".key") || lowerRel.includes("private")) {
      res.writeHead(403);
      return res.end("Forbidden");
    }
    const fullPath = path.resolve(ROOT, rel);
    if (!fullPath.startsWith(ROOT)) {
      res.writeHead(403);
      return res.end("Forbidden");
    }
    fs.readFile(fullPath, (err, data) => {
      if (err) {
        res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
        return res.end("Not found");
      }
      const ext = path.extname(fullPath).toLowerCase();
      res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream" });
      res.end(data);
    });
  } catch (err) {
    sendJson(res, 500, { error: err.message || "Lỗi máy chủ cục bộ." });
  }
}).listen(PORT, "127.0.0.1", () => {
  console.log(`Vibe Content Studio v7 đang chạy tại: http://localhost:${PORT}`);
});
