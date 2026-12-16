const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = __dirname;
const PUBLIC_KEY_PATH = path.join(ROOT, "license-public.pem");
const LICENSE_FILE_PATH = path.join(ROOT, "license.key");
const STORE_CONFIG_PATH = path.join(ROOT, "store-config.json");

function getMachineId() {
  const cpus = os.cpus() || [];
  const cpuModel = cpus[0]?.model || "cpu";
  const nets = os.networkInterfaces() || {};
  let mac = "";
  for (const name of Object.keys(nets)) {
    for (const iface of nets[name] || []) {
      if (!iface.internal && iface.mac && iface.mac !== "00:00:00:00:00:00") {
        mac = iface.mac;
        break;
      }
    }
    if (mac) break;
  }
  const raw = [os.hostname(), os.platform(), os.arch(), cpuModel, String(os.totalmem()), mac].join("|");
  const hex = crypto.createHash("sha256").update(raw).digest("hex").toUpperCase();
  return `VCS-${hex.slice(0, 4)}-${hex.slice(4, 8)}-${hex.slice(8, 12)}`;
}

function b64urlDecode(str) {
  const pad = str.length % 4 === 0 ? "" : "=".repeat(4 - (str.length % 4));
  return Buffer.from(str.replace(/-/g, "+").replace(/_/g, "/") + pad, "base64");
}

function readStoreConfig() {
  try {
    return JSON.parse(fs.readFileSync(STORE_CONFIG_PATH, "utf8"));
  } catch {
    return {
      brandName: "Vibe Content Studio PRO",
      sellerName: "Admin Vibe Studio",
      contactZalo: "Nhập số Zalo / Link Facebook của bạn trong mục Admin",
      contactNote: "Nhắn Mã Máy (Machine ID) + ảnh chuyển khoản để nhận Key kích hoạt trong 2 phút.",
      buyUrl: "",
      plans: [
        { id: "STARTER", name: "Gói Khởi Nghiệp (30 ngày)", price: "299.000đ / tháng", badge: "Dùng thử nhanh", features: ["Đủ 10 ngách US + Quét YouTube & TikTok", "Cắt ghép MP4 Người Thật + 6 giọng Mỹ", "Xuất CapCut & Google Drive"] },
        { id: "PRO", name: "Gói Chuyên Nghiệp (1 năm)", price: "1.490.000đ / năm", badge: "Phổ biến nhất", features: ["Toàn bộ tính năng PRO không giới hạn", "Đồng bộ B-Roll 10 ngách + ngách riêng", "Tự động vòng lặp >=96 & cập nhật miễn phí"] },
        { id: "AGENCY", name: "Gói Vĩnh Viễn (Lifetime)", price: "2.990.000đ (1 lần)", badge: "Tiết kiệm nhất", features: ["Dùng trọn đời không phí gia hạn", "Tặng kèm bộ Hướng dẫn A–Z + hỗ trợ 1-1", "Ưu tiên mọi bản nâng cấp mới"] }
      ]
    };
  }
}

function verifyLicenseString(keyString, expectedMachineId = getMachineId()) {
  const clean = String(keyString || "").trim();
  if (!clean) return { valid: false, reason: "Chưa nhập Key bản quyền." };
  if (!fs.existsSync(PUBLIC_KEY_PATH)) {
    return { valid: false, reason: "Thiếu file license-public.pem." };
  }
  const parts = clean.split(".");
  if (parts.length !== 3 || parts[0] !== "VCS1") {
    return { valid: false, reason: "Định dạng Key không hợp lệ (cần bắt đầu bằng VCS1.)." };
  }

  try {
    const payloadB64 = parts[1];
    const sigBuf = b64urlDecode(parts[2]);
    const pubPem = fs.readFileSync(PUBLIC_KEY_PATH, "utf8");
    const okSig = crypto.verify(null, Buffer.from(payloadB64, "utf8"), pubPem, sigBuf);
    if (!okSig) {
      return { valid: false, reason: "Key giả mạo hoặc bị chỉnh sửa (sai chữ ký số Ed25519)." };
    }

    const payload = JSON.parse(b64urlDecode(payloadB64).toString("utf8"));
    if (payload.m !== "ANY" && payload.m !== expectedMachineId) {
      return { valid: false, reason: `Key này đã khóa cho máy khác (${payload.m}), không dùng được trên máy này (${expectedMachineId}).` };
    }

    let daysLeft = 9999;
    if (payload.e && payload.e !== "LIFETIME") {
      const expMs = new Date(payload.e + "T23:59:59Z").getTime();
      if (Number.isNaN(expMs) || Date.now() > expMs) {
        return { valid: false, expired: true, payload, reason: `Key bản quyền đã hết hạn vào ngày ${payload.e}. Vui lòng gia hạn!` };
      }
      daysLeft = Math.max(1, Math.ceil((expMs - Date.now()) / (1000 * 3600 * 24)));
    }

    return {
      valid: true,
      plan: payload.p || "PRO",
      buyer: payload.u || "Khách hàng PRO",
      issuedAt: payload.i || "",
      expiresAt: payload.e || "LIFETIME",
      daysLeft,
      machineLocked: payload.m !== "ANY",
      payload
    };
  } catch (err) {
    return { valid: false, reason: "Không đọc được dữ liệu Key: " + err.message };
  }
}

const OWNER_PRIVATE_KEY_PATH = path.join(ROOT, "seller-admin", "private.pem");

function isVerifiedOwnerMachine() {
  try {
    if (!fs.existsSync(OWNER_PRIVATE_KEY_PATH) || !fs.existsSync(PUBLIC_KEY_PATH)) return false;
    const privPem = fs.readFileSync(OWNER_PRIVATE_KEY_PATH, "utf8");
    const pubPem = fs.readFileSync(PUBLIC_KEY_PATH, "utf8");
    const probe = Buffer.from("vibe-owner-check");
    const sig = crypto.sign(null, probe, privPem);
    return crypto.verify(null, probe, pubPem, sig);
  } catch {
    return false;
  }
}

function getLicenseStatus() {
  const machineId = getMachineId();
  const storeConfig = readStoreConfig();

  // Owner PC (holds matching Ed25519 private.pem in seller-admin/) is ALWAYS unlocked forever!
  // Buyer builds NEVER contain seller-admin/ or private.pem, so commercial protection stays 100% intact.
  if (isVerifiedOwnerMachine()) {
    return {
      machineId,
      activated: true,
      valid: true,
      isOwner: true,
      plan: "OWNER LIFETIME",
      buyer: "Chủ Sở Hữu (Admin)",
      issuedAt: "OWNER",
      expiresAt: "LIFETIME",
      daysLeft: 9999,
      machineLocked: false,
      storeConfig
    };
  }

  if (!fs.existsSync(LICENSE_FILE_PATH)) {
    return { machineId, activated: false, valid: false, reason: "Chưa kích hoạt bản quyền (Chế độ Dùng Thử).", storeConfig };
  }
  const savedKey = fs.readFileSync(LICENSE_FILE_PATH, "utf8").trim();
  const res = verifyLicenseString(savedKey, machineId);
  return { machineId, activated: res.valid, ...res, storeConfig };
}

function activateLicense(keyString) {
  const machineId = getMachineId();
  const res = verifyLicenseString(keyString, machineId);
  if (!res.valid) return { ok: false, machineId, ...res };
  fs.writeFileSync(LICENSE_FILE_PATH, String(keyString).trim(), "utf8");
  return { ok: true, machineId, activated: true, ...res };
}

function deactivateLicense() {
  if (fs.existsSync(LICENSE_FILE_PATH)) fs.unlinkSync(LICENSE_FILE_PATH);
  return { ok: true, machineId: getMachineId(), activated: false };
}

module.exports = {
  getMachineId,
  verifyLicenseString,
  getLicenseStatus,
  activateLicense,
  deactivateLicense,
  readStoreConfig,
  PUBLIC_KEY_PATH,
  LICENSE_FILE_PATH,
  STORE_CONFIG_PATH
};
