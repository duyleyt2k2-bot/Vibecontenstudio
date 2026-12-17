// Zero-dependency AI Client (Google Gemini & OpenAI) via native Node.js https
// Keeps API keys strictly local in .env (gitignored) — NEVER hardcoded in public code!

const https = require("https");
const fs = require("fs");
const path = require("path");

const ENV_PATH = path.join(__dirname, ".env");

const DEFAULT_MODELS = {
  gemini: "gemini-2.5-flash",
  openai: "gpt-4o-mini"
};

function parseEnvFile() {
  const out = {};
  if (!fs.existsSync(ENV_PATH)) return out;
  const lines = fs.readFileSync(ENV_PATH, "utf8").split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq <= 0) continue;
    const key = trimmed.slice(0, eq).trim();
    let val = trimmed.slice(eq + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    out[key] = val;
  }
  return out;
}

function getAiConfig(overrides = {}) {
  const fileEnv = parseEnvFile();
  const provider = String(overrides.provider || process.env.AI_PROVIDER || fileEnv.AI_PROVIDER || "gemini").toLowerCase() === "openai"
    ? "openai"
    : "gemini";
  const geminiKey = String(
    (provider === "gemini" && overrides.apiKey) ? overrides.apiKey : (process.env.GEMINI_API_KEY || fileEnv.GEMINI_API_KEY || "")
  ).trim();
  const openaiKey = String(
    (provider === "openai" && overrides.apiKey) ? overrides.apiKey : (process.env.OPENAI_API_KEY || fileEnv.OPENAI_API_KEY || "")
  ).trim();
  const apiKey = provider === "openai" ? openaiKey : geminiKey;
  const model = String(overrides.model || process.env.AI_MODEL || fileEnv.AI_MODEL || DEFAULT_MODELS[provider]).trim() || DEFAULT_MODELS[provider];

  return { provider, apiKey, model, hasGemini: Boolean(geminiKey), hasOpenAI: Boolean(openaiKey) };
}

function maskKey(k) {
  const s = String(k || "").trim();
  if (!s) return "";
  if (s.length <= 10) return s.slice(0, 3) + "***";
  return `${s.slice(0, 6)}...${s.slice(-4)}`;
}

function getPublicAiStatus() {
  const cfg = getAiConfig();
  return {
    configured: Boolean(cfg.apiKey),
    provider: cfg.provider,
    model: cfg.model,
    maskedKey: maskKey(cfg.apiKey),
    hasGemini: cfg.hasGemini,
    hasOpenAI: cfg.hasOpenAI
  };
}

function saveAiConfig({ provider, apiKey, model }) {
  const existing = parseEnvFile();
  const cleanProvider = String(provider || existing.AI_PROVIDER || "gemini").toLowerCase() === "openai" ? "openai" : "gemini";
  const cleanModel = String(model || "").trim();
  const cleanKey = String(apiKey || "").trim();

  const next = {
    AI_PROVIDER: cleanProvider,
    GEMINI_API_KEY: existing.GEMINI_API_KEY || "",
    OPENAI_API_KEY: existing.OPENAI_API_KEY || "",
    AI_MODEL: cleanModel
  };

  // Only overwrite stored key if user supplied a new non-empty value
  if (cleanKey) {
    if (cleanProvider === "openai") next.OPENAI_API_KEY = cleanKey;
    else next.GEMINI_API_KEY = cleanKey;
  }

  const content = [
    "# File luu API Key cuc bo (da chan trong .gitignore - KHONG day len GitHub)",
    `AI_PROVIDER=${next.AI_PROVIDER}`,
    `GEMINI_API_KEY=${next.GEMINI_API_KEY}`,
    `OPENAI_API_KEY=${next.OPENAI_API_KEY}`,
    `AI_MODEL=${next.AI_MODEL}`,
    ""
  ].join("\n");

  fs.writeFileSync(ENV_PATH, content, "utf8");
  return getPublicAiStatus();
}

function clearAiKey(provider) {
  const existing = parseEnvFile();
  const cleanProvider = String(provider || existing.AI_PROVIDER || "gemini").toLowerCase() === "openai" ? "openai" : "gemini";
  if (cleanProvider === "openai") existing.OPENAI_API_KEY = "";
  else existing.GEMINI_API_KEY = "";
  const content = [
    "# File luu API Key cuc bo (da chan trong .gitignore - KHONG day len GitHub)",
    `AI_PROVIDER=${existing.AI_PROVIDER || "gemini"}`,
    `GEMINI_API_KEY=${existing.GEMINI_API_KEY || ""}`,
    `OPENAI_API_KEY=${existing.OPENAI_API_KEY || ""}`,
    `AI_MODEL=${existing.AI_MODEL || ""}`,
    ""
  ].join("\n");
  fs.writeFileSync(ENV_PATH, content, "utf8");
  return getPublicAiStatus();
}

function httpsPostJson(targetUrl, headers, payloadObj, timeoutMs = 45000) {
  return new Promise((resolve, reject) => {
    const bodyStr = JSON.stringify(payloadObj);
    const u = new URL(targetUrl);
    const req = https.request({
      hostname: u.hostname,
      port: u.port || 443,
      path: u.pathname + u.search,
      method: "POST",
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Content-Length": Buffer.byteLength(bodyStr),
        ...headers
      }
    }, (res) => {
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => {
        const raw = Buffer.concat(chunks).toString("utf8");
        let parsed = null;
        try { parsed = JSON.parse(raw); } catch {}
        if (res.statusCode >= 400) {
          const msg = parsed?.error?.message || raw.slice(0, 260) || `HTTP ${res.statusCode}`;
          return reject(new Error(`AI API lỗi (HTTP ${res.statusCode}): ${msg}`));
        }
        resolve(parsed || { raw });
      });
    });
    req.on("error", (err) => reject(new Error("Không kết nối được tới máy chủ AI: " + err.message)));
    req.setTimeout(timeoutMs, () => req.destroy(new Error("Quá thời gian chờ AI phản hồi (45s).")));
    req.write(bodyStr);
    req.end();
  });
}

async function callLLM({ provider, apiKey, model, systemPrompt, userPrompt, jsonMode = true }) {
  const cfg = getAiConfig({ provider, apiKey, model });
  if (!cfg.apiKey) {
    throw new Error("Chưa cấu hình API Key! Hãy bấm nút '⚙️ Cài đặt API Key' ở góc trên để dán Gemini hoặc OpenAI API Key.");
  }

  if (cfg.provider === "openai") {
    const body = {
      model: cfg.model,
      temperature: 0.7,
      messages: [
        { role: "system", content: systemPrompt },
        { role: "user", content: userPrompt }
      ]
    };
    if (jsonMode) body.response_format = { type: "json_object" };
    const data = await httpsPostJson(
      "https://api.openai.com/v1/chat/completions",
      { Authorization: `Bearer ${cfg.apiKey}` },
      body
    );
    const text = data?.choices?.[0]?.message?.content || "";
    return { text, provider: "openai", model: cfg.model };
  }

  // Google Gemini API (v1beta generateContent)
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(cfg.model)}:generateContent?key=${encodeURIComponent(cfg.apiKey)}`;
  const body = {
    systemInstruction: { parts: [{ text: systemPrompt }] },
    contents: [{ role: "user", parts: [{ text: userPrompt }] }],
    generationConfig: {
      temperature: 0.72,
      ...(jsonMode ? { responseMimeType: "application/json" } : {})
    }
  };
  const data = await httpsPostJson(url, {}, body);
  const text = data?.candidates?.[0]?.content?.parts?.map((p) => p.text || "").join("") || "";
  if (!text) {
    throw new Error("Gemini không trả về nội dung (có thể bị giới hạn an toàn hoặc sai model).");
  }
  return { text, provider: "gemini", model: cfg.model };
}

function extractJsonObject(text) {
  const cleaned = String(text || "").trim().replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/i, "").trim();
  try { return JSON.parse(cleaned); } catch {}
  const first = cleaned.indexOf("{");
  const last = cleaned.lastIndexOf("}");
  if (first >= 0 && last > first) {
    return JSON.parse(cleaned.slice(first, last + 1));
  }
  throw new Error("AI trả về JSON chưa đúng cấu trúc. Hãy thử bấm tạo lại.");
}

async function testAiConnection({ provider, apiKey, model } = {}) {
  const res = await callLLM({
    provider,
    apiKey,
    model,
    systemPrompt: "You are a connectivity test.",
    userPrompt: 'Return strictly {"ok":true,"message":"Connected"}',
    jsonMode: true
  });
  const parsed = extractJsonObject(res.text);
  return { ok: true, provider: res.provider, model: res.model, reply: parsed.message || "Connected" };
}

async function generateOriginalScriptWithAI({
  provider,
  apiKey,
  model,
  nicheName = "",
  topic = "",
  competitorTitle = "",
  competitorChannel = "",
  competitorScript = "",
  competitorWords = 160,
  visualStyle = "blockframe_3d"
}) {
  const baseWords = Math.max(150, Number(competitorWords) || 160);
  const targetWords = Math.min(260, Math.max(170, Math.ceil(baseWords * 1.07)));

  const systemPrompt = [
    "You are an elite US TikTok Creator Rewards scriptwriter & film director.",
    "Write 100% ORIGINAL, transformative English scripts for US 18-40 audiences.",
    "NEVER copy competitor sentences verbatim. Transform the core insight into a fresh, punchy, high-retention 65-78 second script.",
    "Always output ONLY valid JSON matching the exact requested schema."
  ].join(" ");

  const userPrompt = `
Create a complete 5-scene original TikTok/Shorts video script package.

Context:
- Niche: ${nicheName || "US Storytelling & Insights"}
- Topic / Idea: ${topic || competitorTitle || "Behavioral psychology & focus"}
- Reference title (for topic inspiration only, DO NOT copy): ${competitorTitle || "N/A"} (${competitorChannel || ""})
- Reference transcript excerpt (extract core ideas only, write 100% fresh wording):
${String(competitorScript || "").slice(0, 2800) || "(No transcript provided — create original research-based breakdown on the topic above)"}
- Target length: ~${targetWords} English words total across the 5 scenes (about +7% deeper than reference, >= 65 seconds spoken at natural US pace).
- Visual style: ${visualStyle}

Return STRICT JSON with this exact schema:
{
  "title": "Short punchy English video title (<= 55 chars)",
  "summaryVi": "Tóm tắt nội dung kịch bản gốc bằng tiếng Việt thật ngắn gọn dễ hiểu (2 câu)",
  "hookReasonVi": "Giải thích ngắn bằng tiếng Việt vì sao 3 giây đầu sẽ giữ chân người xem Mỹ",
  "hashtags": ["#tag1", "#tag2", "#tag3", "#tag4"],
  "scenes": [
    {
      "type": "focal",
      "label": "01 · 3-SEC HOOK",
      "dur": 8,
      "title": "SHORT PUNCHY HOOK TITLE",
      "spoken": "25-35 spoken English words: counter-intuitive hook that stops scrolling in 3 seconds.",
      "action": "scroll_phone",
      "pose": "shock",
      "cameraShot": "hero"
    },
    {
      "type": "context",
      "label": "02 · HIDDEN TRAP",
      "dur": 14,
      "title": "THE TRAP MOST PEOPLE MISS",
      "spoken": "35-45 spoken English words: explain the hidden problem and open a curiosity loop.",
      "action": "brain_trap",
      "pose": "cry",
      "cameraShot": "closeup"
    },
    (Allowed pose values: "talk", "cry", "angry", "shock", "happy", "phone" — pick the exact genuine emotion matching each scene's story!)
    {
      "type": "chart",
      "label": "03 · PROOF & CONTRAST",
      "dur": 15,
      "title": "OLD WAY VS NEW SYSTEM",
      "chartLabelA": "Old Way",
      "chartValA": 24,
      "chartLabelB": "New System",
      "chartValB": 91,
      "spoken": "35-45 spoken English words: sharp contrast with concrete numbers or realistic proof.",
      "action": "versus_battle",
      "pose": "talk",
      "cameraShot": "wide"
    },
    {
      "type": "steps",
      "label": "04 · 3 CLEAR STEPS",
      "dur": 18,
      "title": "3 MOVES TO TRY TODAY",
      "steps": ["Step 1 short phrase", "Step 2 short phrase", "Step 3 short phrase"],
      "spoken": "40-50 spoken English words: deliver 3 clear, practical steps worth saving.",
      "action": "steps_climb",
      "pose": "talk",
      "cameraShot": "track"
    },
    {
      "type": "verdict",
      "label": "05 · SAVE & QUESTION",
      "dur": 11,
      "title": "SAVE THIS & DECIDE",
      "spoken": "22-30 spoken English words: calm save reminder + specific debate question for comments.",
      "action": "save_celebrate",
      "pose": "happy",
      "cameraShot": "closeup"
    }
  ]
}
`.trim();

  const res = await callLLM({ provider, apiKey, model, systemPrompt, userPrompt, jsonMode: true });
  const parsed = extractJsonObject(res.text);
  const rawScenes = Array.isArray(parsed.scenes) ? parsed.scenes : [];
  if (rawScenes.length < 3) {
    throw new Error("AI tạo chưa đủ số cảnh. Vui lòng thử bấm tạo lại.");
  }

  const validTypes = ["focal", "context", "chart", "steps", "verdict"];
  const validActions = new Set(["scroll_phone", "brain_trap", "eureka_reveal", "versus_battle", "office_laptop", "steps_climb", "brain_charge", "save_celebrate"]);
  const validPoses = new Set(["talk", "cry", "angry", "shock", "phone", "happy"]);
  const validShots = new Set(["wide", "closeup", "track", "hero"]);

  const scenes = rawScenes.slice(0, 6).map((sc, idx) => {
    const spoken = String(sc.spoken || sc.body || "").replace(/\s+/g, " ").trim();
    const words = (spoken.match(/[A-Za-z0-9''-]+/g) || []).length;
    const dur = Math.max(6, Math.round(words / 2.45) + 1);
    return {
      type: validTypes.includes(sc.type) ? sc.type : validTypes[Math.min(idx, 4)],
      label: String(sc.label || `0${idx + 1} · SCENE`).slice(0, 28),
      dur,
      title: String(sc.title || `SCENE ${idx + 1}`).toUpperCase().slice(0, 56),
      body: spoken.slice(0, 150),
      spoken,
      chartLabelA: String(sc.chartLabelA || "Old Way").slice(0, 22),
      chartValA: Math.max(5, Math.min(95, Number(sc.chartValA) || 24)),
      chartLabelB: String(sc.chartLabelB || "New System").slice(0, 22),
      chartValB: Math.max(10, Math.min(99, Number(sc.chartValB) || 91)),
      steps: Array.isArray(sc.steps) && sc.steps.length ? sc.steps.slice(0, 3).map((x) => String(x)) : undefined,
      action: validActions.has(sc.action) ? sc.action : "eureka_reveal",
      pose: validPoses.has(sc.pose) ? sc.pose : "talk",
      cameraShot: validShots.has(sc.cameraShot) ? sc.cameraShot : "wide"
    };
  });

  const fullText = scenes.map((s) => s.spoken).join(" ");
  const yourWords = (fullText.match(/[A-Za-z0-9''-]+/g) || []).length;
  const totalSec = scenes.reduce((acc, s) => acc + s.dur, 0);

  return {
    ok: true,
    aiPowered: true,
    provider: res.provider,
    model: res.model,
    title: String(parsed.title || topic || competitorTitle || "Original US Video").trim(),
    summaryVi: String(parsed.summaryVi || "").trim(),
    hookReasonVi: String(parsed.hookReasonVi || "").trim(),
    hashtags: Array.isArray(parsed.hashtags) ? parsed.hashtags.slice(0, 5) : ["#tiktokus", "#storytime", "#facts"],
    yourWords,
    targetWords,
    totalSec,
    scenes
  };
}

module.exports = {
  getAiConfig,
  getPublicAiStatus,
  saveAiConfig,
  clearAiKey,
  testAiConnection,
  generateOriginalScriptWithAI
};
