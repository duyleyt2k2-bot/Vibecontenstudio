(() => {
  const W = 720;
  const H = 1280;
  const FPS = 30;

  function clamp(v, min, max) { return Math.max(min, Math.min(max, v)); }
  function easeOutCubic(t) { return 1 - Math.pow(1 - clamp(t, 0, 1), 3); }
  const easeOut = easeOutCubic;

  function roundRect(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function wrapLines(ctx, text, maxWidth) {
    const words = String(text || "").trim().split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const lines = [];
    let current = words[0];
    for (let i = 1; i < words.length; i++) {
      const next = current + " " + words[i];
      if (ctx.measureText(next).width <= maxWidth) current = next;
      else { lines.push(current); current = words[i]; }
    }
    lines.push(current);
    return lines;
  }

  function drawKineticText(ctx, text, x, y, maxWidth, lineHeight, progress, align = "left", baseColor = "#e6ecff", activeColor = "#2ee59d") {
    const words = String(text || "").trim().split(/\s+/).filter(Boolean);
    if (!words.length) return y;
    const activeIdx = Math.min(words.length - 1, Math.floor(clamp(progress, 0, 0.999) * words.length));

    const lines = [];
    let line = [];
    let lineStr = "";
    words.forEach((w, idx) => {
      const test = lineStr ? lineStr + " " + w : w;
      if (line.length && ctx.measureText(test).width > maxWidth) {
        lines.push(line);
        line = [{ w, idx }];
        lineStr = w;
      } else {
        line.push({ w, idx });
        lineStr = test;
      }
    });
    if (line.length) lines.push(line);

    let cy = y;
    lines.forEach((ln) => {
      const fullStr = ln.map((o) => o.w).join(" ");
      const totalW = ctx.measureText(fullStr).width;
      let cx = align === "center" ? x - totalW / 2 : x;

      ln.forEach((o, i) => {
        const piece = o.w + (i < ln.length - 1 ? " " : "");
        const isPast = o.idx <= activeIdx;
        const isNow = o.idx === activeIdx;
        if (isNow) {
          const pw = ctx.measureText(o.w).width;
          ctx.fillStyle = "rgba(124, 92, 255, 0.34)";
          roundRect(ctx, cx - 6, cy - lineHeight * 0.78, pw + 12, lineHeight * 0.96, 8);
          ctx.fill();
        }
        ctx.fillStyle = isNow ? activeColor : (isPast ? baseColor : "rgba(182, 193, 224, 0.55)");
        ctx.fillText(piece, cx, cy);
        cx += ctx.measureText(piece).width;
      });
      cy += lineHeight;
    });
    return cy;
  }

  function drawBackground(ctx, t, sceneIdx = 0, capcutPolish = false) {
    const palettes = [
      ["#090c17", "#141a33", "rgba(124, 92, 255, 0.26)", "rgba(255, 92, 119, 0.16)"],
      ["#08101c", "#122138", "rgba(56, 189, 248, 0.24)", "rgba(46, 229, 157, 0.16)"],
      ["#0d0a1a", "#1c1438", "rgba(168, 85, 247, 0.25)", "rgba(255, 190, 79, 0.15)"],
      ["#071411", "#0f2922", "rgba(46, 229, 157, 0.24)", "rgba(124, 92, 255, 0.15)"],
      ["#140b14", "#271429", "rgba(255, 92, 119, 0.24)", "rgba(255, 190, 79, 0.16)"],
      ["#090d1a", "#17203d", "rgba(99, 102, 241, 0.26)", "rgba(46, 229, 157, 0.18)"]
    ];
    const pal = capcutPolish ? palettes[sceneIdx % palettes.length] : palettes[0];

    const grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, pal[0]);
    grad.addColorStop(0.55, pal[1]);
    grad.addColorStop(1, "#07090f");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    const ox1 = 160 + Math.sin(t * 0.75 + sceneIdx) * 90;
    const oy1 = 240 + Math.cos(t * 0.55) * 70;
    const g1 = ctx.createRadialGradient(ox1, oy1, 10, ox1, oy1, 340);
    g1.addColorStop(0, pal[2]);
    g1.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, W, H);

    const ox2 = 560 + Math.cos(t * 0.65 + sceneIdx) * 90;
    const oy2 = 980 + Math.sin(t * 0.6) * 70;
    const g2 = ctx.createRadialGradient(ox2, oy2, 10, ox2, oy2, 360);
    g2.addColorStop(0, pal[3]);
    g2.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, W, H);

    ctx.strokeStyle = "rgba(255, 255, 255, 0.032)";
    ctx.lineWidth = 1;
    const offset = (t * 16) % 48;
    for (let x = 0; x < W; x += 48) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
    for (let y = offset; y < H; y += 48) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }

    // CapCut-style floating ambient motion particles to eliminate static feel
    if (capcutPolish) {
      for (let i = 0; i < 14; i++) {
        const px = ((i * 97 + t * (18 + (i % 4) * 7)) % (W + 40)) - 20;
        const py = ((i * 151 - t * (14 + (i % 3) * 8)) % (H + 40) + H + 40) % (H + 40) - 20;
        const r = 2 + (i % 3) * 1.6;
        ctx.fillStyle = i % 2 === 0 ? "rgba(46, 229, 157, 0.24)" : "rgba(165, 139, 255, 0.22)";
        ctx.beginPath();
        ctx.arc(px, py, r, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  // CapCut-style bold viral pop captions (3-word chunks with crisp black outline & active word pop)
  function drawCapCutPopCaptions(ctx, spokenText, progress) {
    const words = String(spokenText || "").trim().split(/\s+/).filter(Boolean);
    if (!words.length) return;
    const activeIdx = Math.min(words.length - 1, Math.floor(clamp(progress, 0, 0.999) * words.length));
    const chunkIdx = Math.floor(activeIdx / 3);
    const chunk = words.slice(chunkIdx * 3, chunkIdx * 3 + 3);
    const localActive = activeIdx - chunkIdx * 3;

    const y = H - 155;
    ctx.save();
    ctx.font = "900 42px system-ui, sans-serif";
    ctx.lineJoin = "round";
    ctx.lineWidth = 10;

    // Measure chunk total width
    const pieces = chunk.map((w) => w.toUpperCase());
    const widths = pieces.map((w) => ctx.measureText(w).width);
    const spaceW = 16;
    const totalW = widths.reduce((a, b) => a + b, 0) + spaceW * (pieces.length - 1);
    let cx = W / 2 - totalW / 2;

    // Subtle dark pill behind caption for guaranteed readability
    ctx.fillStyle = "rgba(6, 8, 15, 0.72)";
    roundRect(ctx, cx - 22, y - 44, totalW + 44, 62, 16);
    ctx.fill();

    pieces.forEach((word, i) => {
      const isNow = i === localActive;
      ctx.save();
      if (isNow) {
        const midX = cx + widths[i] / 2;
        ctx.translate(midX, y - 10);
        ctx.scale(1.1, 1.1);
        ctx.translate(-midX, -(y - 10));
      }
      ctx.strokeStyle = "#05070d";
      ctx.strokeText(word, cx, y);
      ctx.fillStyle = isNow ? "#ffdd3c" : "#ffffff";
      ctx.fillText(word, cx, y);
      ctx.restore();
      cx += widths[i] + spaceW;
    });
    ctx.restore();
  }

  // Synthesized CapCut-style Whoosh + Pop Transition SFX (100% copyright-free)
  function scheduleCapCutSfx(audioCtx, dest, sceneStartTimes) {
    const nodes = [];
    const baseT = audioCtx.currentTime + 0.06;

    // Create short white-noise buffer for silky Whoosh sweep
    const sr = audioCtx.sampleRate;
    const noiseLen = Math.floor(sr * 0.24);
    const noiseBuf = audioCtx.createBuffer(1, noiseLen, sr);
    const data = noiseBuf.getChannelData(0);
    for (let i = 0; i < noiseLen; i++) data[i] = (Math.random() * 2 - 1) * Math.sin((i / noiseLen) * Math.PI);

    sceneStartTimes.forEach((sec, idx) => {
      const when = baseT + sec;

      // 1. Soft Whoosh transition
      const nSrc = audioCtx.createBufferSource();
      nSrc.buffer = noiseBuf;
      const bp = audioCtx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(320, when);
      bp.frequency.exponentialRampToValueAtTime(1900, when + 0.2);
      bp.Q.value = 1.6;
      const ng = audioCtx.createGain();
      ng.gain.setValueAtTime(0.001, when);
      ng.gain.linearRampToValueAtTime(0.16, when + 0.06);
      ng.gain.exponentialRampToValueAtTime(0.001, when + 0.23);
      nSrc.connect(bp);
      bp.connect(ng);
      ng.connect(dest);
      ng.connect(audioCtx.destination);
      nSrc.start(when);
      nodes.push(nSrc);

      // 2. Crisp UI Pop accent
      const pop = audioCtx.createOscillator();
      const pg = audioCtx.createGain();
      pop.type = "sine";
      pop.frequency.setValueAtTime(idx === 0 ? 520 : 440, when + 0.03);
      pop.frequency.exponentialRampToValueAtTime(idx === 0 ? 880 : 660, when + 0.11);
      pg.gain.setValueAtTime(0.001, when + 0.03);
      pg.gain.linearRampToValueAtTime(0.12, when + 0.05);
      pg.gain.exponentialRampToValueAtTime(0.001, when + 0.14);
      pop.connect(pg);
      pg.connect(dest);
      pg.connect(audioCtx.destination);
      pop.start(when + 0.03);
      pop.stop(when + 0.16);
      nodes.push(pop);
    });
    return nodes;
  }

  function drawHud(ctx, totalProgress, sceneLabel, totalSec, currentSec) {
    ctx.fillStyle = "rgba(255,255,255,0.12)";
    roundRect(ctx, 36, 36, W - 72, 8, 99);
    ctx.fill();

    const pGrad = ctx.createLinearGradient(36, 0, W - 36, 0);
    pGrad.addColorStop(0, "#7c5cff");
    pGrad.addColorStop(1, "#2ee59d");
    ctx.fillStyle = pGrad;
    roundRect(ctx, 36, 36, Math.max(12, (W - 72) * clamp(totalProgress, 0, 1)), 8, 99);
    ctx.fill();

    ctx.fillStyle = "rgba(23, 28, 46, 0.9)";
    ctx.strokeStyle = "rgba(124, 92, 255, 0.55)";
    ctx.lineWidth = 1.5;
    roundRect(ctx, 36, 62, 290, 38, 99);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#2ee59d";
    ctx.beginPath(); ctx.arc(58, 81, 5.5, 0, Math.PI * 2); ctx.fill();

    ctx.fillStyle = "#e8edff";
    ctx.font = "700 16px system-ui, sans-serif";
    ctx.fillText(sceneLabel || "COMMENTARY", 74, 87);

    ctx.fillStyle = "#98a2bd";
    ctx.font = "600 17px ui-monospace, Consolas, monospace";
    const stamp = `${String(Math.floor(currentSec)).padStart(2, "0")}s / ${Math.round(totalSec)}s`;
    ctx.fillText(stamp, W - 36 - ctx.measureText(stamp).width, 87);

    const bars = 28;
    const startX = 48;
    const gap = (W - 96) / bars;
    for (let i = 0; i < bars; i++) {
      const h = 8 + Math.abs(Math.sin(currentSec * 6.5 + i * 0.65)) * 22;
      ctx.fillStyle = i / bars <= totalProgress ? "rgba(124, 92, 255, 0.72)" : "rgba(255, 255, 255, 0.12)";
      roundRect(ctx, startX + i * gap, H - 56 - h, gap * 0.55, h, 4);
      ctx.fill();
    }
  }

  function drawCoverMedia(ctx, media, x, y, w, h, zoom = 1) {
    const mw = media.videoWidth || media.naturalWidth || 1280;
    const mh = media.videoHeight || media.naturalHeight || 720;
    const mr = mw / mh;
    const tr = w / h;
    let sx = 0, sy = 0, sw = mw, sh = mh;
    if (mr > tr) { sw = mh * tr; sx = (mw - sw) / 2; }
    else { sh = mw / tr; sy = (mh - sh) / 2; }

    // Apply smooth Ken Burns zoom
    const zsw = sw / zoom;
    const zsh = sh / zoom;
    const zsx = sx + (sw - zsw) / 2;
    const zsy = sy + (sh - zsh) / 2;
    ctx.drawImage(media, zsx, zsy, zsw, zsh, x, y, w, h);
  }

  // Preload real Studio-quality transparent character sprites (28 poses across 7 studio characters)
  const CINEMA_2D_SET = new Set(["blockframe_3d", "wwe_stickman_3d", "stickman", "boxman", "clay", "animal", "noir_detective", "cyber_samurai"]);
  const CHAR_SPRITES = {};
  ["stickman", "boxman", "clay", "animal", "anime_host", "noir_detective", "cyber_samurai"].forEach((st) => {
    CHAR_SPRITES[st] = {};
    ["talk", "shock", "phone", "happy"].forEach((pose) => {
      const im = new Image();
      im.src = `./assets/characters/${st}/${pose}.png`;
      CHAR_SPRITES[st][pose] = im;
    });
  });

  function springOut(u) {
    u = clamp(u, 0, 1);
    return u >= 1 ? 1 : 1 - Math.exp(-7.5 * u) * Math.cos(u * 11.5);
  }

  function drawStudioSpritePreview(ctx, style, pose, cx, footY, targetH, t, flip = false, jump = false, isPaper = false, shotLocalT = 1.0, slideDir = 0) {
    const im = CHAR_SPRITES[style]?.[pose] || CHAR_SPRITES[style]?.talk;
    if (!im || !im.complete || !im.naturalWidth) return;
    // Silky-smooth continuous 60fps time (NEVER quantized to 10fps stutter!)
    const at = t;
    const enterU = easeOutCubic(clamp(shotLocalT / 0.45, 0, 1));
    const slideX = (1 - enterU) * (18 * slideDir);

    // Director Rule 1 & 4: Calm grounded breathing & subtle poise (NO frantic bounce!)
    const breathe = Math.sin(at * 1.7) * 0.010;
    const jumpY = jump ? (Math.sin(at * 2.2) * 0.5 + 0.5) * (targetH * 0.022) : 0;
    const swayX = Math.sin(at * 0.65) * (targetH * 0.011);
    const aspect = im.naturalWidth / im.naturalHeight;
    const drawH = targetH;
    const drawW = targetH * aspect;

    // Articulated 3-segment smooth body (Legs + Torso + Head) right inside 60fps Live Preview!
    const ih = im.naturalHeight, iw = im.naturalWidth;
    const neckY = ih * 0.38, waistY = ih * 0.65;
    const s = drawH / ih;
    const torsoAng = Math.sin(at * 0.85) * 0.024 * (flip ? -1 : 1);
    const headAng = torsoAng * 0.65 + Math.sin(at * 1.15 - 0.35) * 0.036 * (flip ? -1 : 1);
    const legAng = Math.sin(at * 0.65) * 0.018;

    ctx.save();
    // Soft ground shadow
    ctx.fillStyle = isPaper ? "rgba(60, 50, 40, 0.28)" : "rgba(4, 6, 16, 0.48)";
    ctx.beginPath();
    ctx.ellipse(cx + swayX, footY, drawW * 0.34, 12, 0, 0, Math.PI * 2);
    ctx.fill();

    const waistWorldX = cx + swayX;
    const waistWorldY = footY - (ih - waistY) * s - jumpY - Math.sin(at * 2.1) * (targetH * 0.008);

    // 1. Left & Right Legs pivoting smoothly at hips
    const halfW = iw * 0.5;
    [-1, 1].forEach((side) => {
      ctx.save();
      const hipOffX = side * iw * 0.10 * s * (flip ? -1 : 1);
      ctx.translate(waistWorldX + hipOffX, waistWorldY);
      ctx.rotate(side * legAng);
      if (flip) ctx.scale(-1, 1);
      const sx = side < 0 ? 0 : halfW;
      ctx.drawImage(im, sx, waistY - 4, halfW, ih - waistY + 4, (sx - iw * 0.5) * s - side * iw * 0.10 * s, -4 * s, halfW * s, (ih - waistY + 4) * s);
      ctx.restore();
    });

    // 2. Upper Torso & Arms pivoting smoothly at waist
    ctx.save();
    ctx.translate(waistWorldX, waistWorldY);
    ctx.rotate(torsoAng);
    ctx.scale(flip ? -1 : 1, 1 + breathe);
    ctx.drawImage(im, 0, neckY - 4, iw, waistY - neckY + 10, -drawW / 2, -(waistY - neckY + 4) * s, drawW, (waistY - neckY + 10) * s);

    // 3. Head pivoting smoothly at neck (child of torso = real Forward Kinematics!)
    ctx.translate(0, -(waistY - neckY) * s);
    ctx.rotate(headAng - torsoAng);
    ctx.drawImage(im, 0, 0, iw, neckY + 6, -drawW / 2, -neckY * s, drawW, (neckY + 6) * s);
    ctx.restore();
    ctx.restore();
  }

  function drawFull2DActionPreview(ctx, vStyle, scene, p, t) {
    const isPaper = vStyle === "stickman";
    const SHOT_LEN = 4.2;
    const shotIdx = Math.floor(t / SHOT_LEN);
    const shotLocalT = t - shotIdx * SHOT_LEN;
    const shotP = 0.5 * (1 - Math.cos(Math.PI * clamp(shotLocalT / SHOT_LEN, 0, 1)));
    const shotKind = shotIdx % 4;
    const slideDir = shotIdx % 2 === 0 ? -1 : 1;
    const isClose = (shotKind === 1 || shotKind === 3) && scene.type !== "chart" && scene.type !== "steps";

    // Silky-smooth Virtual Film Dolly Camera (ZERO jitter!)
    const hhX = Math.sin(t * 0.75) * 2.2;
    const hhY = Math.cos(t * 0.65) * 1.8;
    let camZ = 1.01 + shotP * 0.07, camCx = W * 0.5, camCy = H * 0.5;
    if (scene.type !== "chart" && scene.type !== "steps") {
      if (shotKind === 1) { camZ = 1.18 + shotP * 0.08; camCx = 285; camCy = 560; }
      else if (shotKind === 2) { camZ = 1.07 + shotP * 0.055; camCx = 335 + shotP * 36; camCy = 540; }
      else if (shotKind === 3) { camZ = 1.20 + shotP * 0.08; camCx = 290; camCy = 540; }
    }

    ctx.save();
    ctx.translate(W / 2, H / 2);
    ctx.scale(camZ, camZ);
    ctx.translate(-camCx + hhX, -camCy + hhY);

    if (isPaper) {
      ctx.fillStyle = "#f4efe2";
      ctx.fillRect(0, 0, W, 860);
      ctx.fillStyle = "#dac49e";
      ctx.fillRect(0, 860, W, H - 860);
      ctx.strokeStyle = "#24201c";
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(0, 860); ctx.lineTo(W, 860); ctx.stroke();
      ctx.strokeStyle = "rgba(110, 88, 62, 0.55)";
      ctx.lineWidth = 2;
      [918, 982, 1050, 1122].forEach((y) => { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); });
      ctx.fillStyle = "#8a6042"; ctx.strokeStyle = "#1c1612"; ctx.lineWidth = 3.5;
      ctx.beginPath(); ctx.moveTo(485, 680); ctx.lineTo(720, 680); ctx.lineTo(720, 742); ctx.lineTo(506, 742); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#6c4830";
      ctx.fillRect(506, 742, 214, 22); ctx.strokeRect(506, 742, 214, 22);
      ctx.fillRect(518, 764, 18, 118); ctx.strokeRect(518, 764, 18, 118);
    } else if (vStyle === "noir_detective") {
      // Film-Noir Rainy City + Amber Streetlamp Cone
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, "#080c18"); g.addColorStop(0.55, "#161f36"); g.addColorStop(1, "#0a0d16");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      [[20, 95, 390], [125, 110, 480], [255, 85, 340], [360, 125, 510], [505, 95, 420], [615, 115, 460]].forEach(([bx, bw, bh]) => {
        ctx.fillStyle = "rgba(14, 18, 32, 0.92)";
        ctx.fillRect(bx, 880 - bh, bw, bh);
      });
      ctx.fillStyle = "rgba(255, 194, 98, 0.14)";
      ctx.beginPath(); ctx.moveTo(95, 140); ctx.lineTo(155, 140); ctx.lineTo(490, 900); ctx.lineTo(-30, 900); ctx.closePath(); ctx.fill();
      ctx.fillStyle = "#0e121e"; ctx.fillRect(0, 880, W, H - 880);
    } else {
      // Theatrical Japanese Twilight Moon + Mount Fuji + Red Torii
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, vStyle === "cyber_samurai" ? "#120822" : "#12102a");
      g.addColorStop(0.55, vStyle === "cyber_samurai" ? "#3c1330" : "#28184c");
      g.addColorStop(1, "#121024");
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "rgba(255, 168, 208, 0.22)";
      ctx.beginPath(); ctx.arc(W * 0.52, 340, 125, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "rgba(255, 240, 224, 0.80)";
      ctx.beginPath(); ctx.arc(W * 0.52, 340, 72, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "rgba(38, 22, 62, 0.88)";
      ctx.beginPath(); ctx.moveTo(60, 880); ctx.lineTo(325, 540); ctx.lineTo(395, 540); ctx.lineTo(660, 880); ctx.closePath(); ctx.fill();
      ctx.fillStyle = "#171b34"; ctx.fillRect(0, 880, W, H - 880);
      ctx.strokeStyle = "rgba(255, 168, 208, 0.55)"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(0, 880); ctx.lineTo(W, 880); ctx.stroke();
    }

    if (scene.type === "chart") {
      ctx.fillStyle = "rgba(242, 74, 102, 0.9)";
      roundRect(ctx, 85, 390, 168, 120, 16); ctx.fill();
      ctx.fillStyle = "rgba(32, 212, 144, 0.92)";
      roundRect(ctx, 465, 260, 168, 250, 16); ctx.fill();
      drawStudioSpritePreview(ctx, vStyle, shotIdx % 2 ? "shock" : "phone", 178, 885, 390, t, false, false, isPaper, shotLocalT, -1);
      drawStudioSpritePreview(ctx, vStyle, shotIdx % 2 ? "talk" : "happy", 542, 885, 405, t + 0.4, true, shotIdx % 2 === 0, isPaper, shotLocalT, 1);
      ctx.fillStyle = "#ffc63e";
      ctx.beginPath(); ctx.arc(W / 2, 460, 40, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#120e1c"; ctx.font = "900 28px system-ui, sans-serif";
      ctx.fillText("VS", W / 2 - 19, 470);
    } else if (scene.type === "steps") {
      const stepIdx = p < 0.33 ? 0 : p < 0.66 ? 1 : 2;
      [[54, 790, "#7c5cff", "STEP 01"], [256, 650, "#38bdf8", "STEP 02"], [468, 510, "#2ee59d", "STEP 03"]].forEach(([x, y, c, lbl], i) => {
        ctx.fillStyle = i <= stepIdx ? c : (isPaper ? "#d2cabe" : "rgba(40,46,78,0.85)");
        roundRect(ctx, x, y, 198, 910 - y, 14); ctx.fill();
        ctx.fillStyle = "#0a101c"; ctx.font = "900 22px system-ui, sans-serif";
        ctx.fillText(lbl, x + 20, y + 42);
      });
      const pts = [[152, 790], [356, 650], [566, 510]];
      let ax = pts[stepIdx][0], ay = pts[stepIdx][1], pose = stepIdx === 2 ? "happy" : "talk";
      if (p >= 0.27 && p < 0.36) {
        const u = (p - 0.27) / 0.09;
        ax = pts[0][0] + (pts[1][0] - pts[0][0]) * u;
        ay = pts[0][1] + (pts[1][1] - pts[0][1]) * u - Math.sin(u * Math.PI) * 110;
        pose = "happy";
      } else if (p >= 0.60 && p < 0.69) {
        const u = (p - 0.60) / 0.09;
        ax = pts[1][0] + (pts[2][0] - pts[1][0]) * u;
        ay = pts[1][1] + (pts[2][1] - pts[1][1]) * u - Math.sin(u * Math.PI) * 110;
        pose = "happy";
      }
      drawStudioSpritePreview(ctx, vStyle, pose, ax, ay, stepIdx === 2 ? 275 : 315, t, false, stepIdx === 2, isPaper, shotLocalT, 0);
    } else if (scene.type === "verdict") {
      ctx.fillStyle = "#ffc63e";
      ctx.beginPath();
      ctx.moveTo(455, 420); ctx.lineTo(605, 420); ctx.lineTo(605, 625); ctx.lineTo(530, 570); ctx.lineTo(455, 625); ctx.closePath();
      ctx.fill();
      ctx.fillStyle = "#181016"; ctx.font = "900 28px system-ui, sans-serif";
      ctx.fillText("SAVE!", 488, 510);
      drawStudioSpritePreview(ctx, vStyle, shotIdx % 2 === 0 ? "happy" : "talk", 252, 888, 495, t, false, shotIdx % 2 === 0, isPaper, shotLocalT, slideDir);
    } else if (scene.type === "focal") {
      const pose = ["phone", "shock", "talk", "phone"][shotIdx % 4];
      drawStudioSpritePreview(ctx, vStyle, pose, 260, 888, 495, t, false, false, isPaper, shotLocalT, slideDir);
      [["99+", "#ff4c72", 440, 380], ["DOPAMINE", "#8b5cf6", 465, 448], ["VIRAL!", "#ffc244", 435, 518]].forEach(([lbl, col, bx, by], k) => {
        const dy = Math.sin(t * 5 + k) * 14;
        ctx.fillStyle = col;
        roundRect(ctx, bx, by + dy, 134, 42, 20); ctx.fill();
        ctx.fillStyle = "#10121a"; ctx.font = "900 17px system-ui, sans-serif";
        ctx.fillText(lbl, bx + 20, by + dy + 27);
      });
    } else {
      ctx.fillStyle = "rgba(255, 228, 96, 0.25)";
      ctx.beginPath(); ctx.arc(515, 430, 105, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#ffe870";
      ctx.beginPath(); ctx.arc(515, 420, 62, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#16c286";
      roundRect(ctx, 405, 550, 224, 58, 16); ctx.fill();
      ctx.fillStyle = "#081612"; ctx.font = "900 20px system-ui, sans-serif";
      ctx.fillText("THE REAL SECRET", 428, 586);
      const pose = ["talk", "shock", "happy", "phone"][shotIdx % 4];
      drawStudioSpritePreview(ctx, vStyle, pose, 255, 888, 500, t, false, false, isPaper, shotLocalT, slideDir);
    }
    ctx.restore();

    // Foreground 3D Parallax FX (Rain / Sakura Petals / Cinema Letterbox!)
    if (vStyle === "noir_detective") {
      ctx.strokeStyle = "rgba(180, 220, 255, 0.30)"; ctx.lineWidth = 2;
      for (let k = 0; k < 22; k++) {
        const rx = ((k * 73 - t * 300) % (W + 120) + (W + 120)) % (W + 120) - 60;
        const ry = (k * 131 + t * 880) % (H + 120) - 60;
        ctx.beginPath(); ctx.moveTo(rx, ry); ctx.lineTo(rx - 12, ry + 38); ctx.stroke();
      }
    } else if (vStyle === "cyber_samurai" || vStyle === "animal") {
      for (let k = 0; k < 14; k++) {
        const px = (k * 89 + t * (90 + (k % 3) * 30)) % (W + 50) - 25;
        const py = (k * 113 + t * (115 + (k % 4) * 25)) % (H + 50) - 25;
        ctx.fillStyle = k % 3 ? "rgba(255, 168, 208, 0.72)" : "rgba(255, 224, 128, 0.6)";
        ctx.beginPath(); ctx.ellipse(px, py, 8, 5, t + k, 0, Math.PI * 2); ctx.fill();
      }
    }
    if (!isPaper && isClose) {
      ctx.fillStyle = "rgba(4, 5, 10, 0.88)";
      ctx.fillRect(0, 0, W, 24);
      ctx.fillRect(0, H - 24, W, 24);
    }

    // Clean cinema framing in Live Preview (NO bulky top title clutter!)
  }

  function drawBlockframe3DPreview(ctx, scene, p, t) {
    const ep = 0.5 * (1 - Math.cos(Math.PI * clamp(p, 0, 1)));
    const isNight = scene.type === "context" || scene.type === "insight";
    const g = ctx.createLinearGradient(0, 0, 0, H);
    if (isNight) {
      g.addColorStop(0, "#081026"); g.addColorStop(0.52, "#122a52"); g.addColorStop(1, "#204e6e");
    } else {
      g.addColorStop(0, "#1c305c"); g.addColorStop(0.52, "#926276"); g.addColorStop(1, "#f6b26c");
    }
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);

    // Atmospheric Sun / Moon
    ctx.fillStyle = isNight ? "rgba(215, 238, 255, 0.25)" : "rgba(255, 224, 158, 0.28)";
    ctx.beginPath(); ctx.arc(W * 0.65, 290, 130, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = isNight ? "rgba(230, 245, 255, 0.85)" : "rgba(255, 238, 195, 0.92)";
    ctx.beginPath(); ctx.arc(W * 0.65, 290, 56, 0, Math.PI * 2); ctx.fill();

    // Smooth cinematic dolly push-in (ZERO shake!)
    const camZ = 1.0 + ep * 0.085;
    ctx.save();
    ctx.translate(W / 2, H / 2);
    ctx.scale(camZ, camZ);
    ctx.translate(-W / 2, -H / 2);

    // 3D Ground & Perspective Road
    ctx.fillStyle = isNight ? "#183a34" : "#4e5460";
    ctx.fillRect(0, 790, W, H - 790);
    ctx.fillStyle = isNight ? "#243444" : "#363a46";
    ctx.beginPath(); ctx.moveTo(W * 0.36, 790); ctx.lineTo(W * 0.64, 790); ctx.lineTo(W * 0.92, H); ctx.lineTo(W * 0.08, H); ctx.closePath(); ctx.fill();

    // 3D Buildings / Midnight Forest Obelisk depth backdrop
    if (isNight) {
      ctx.fillStyle = "#1a1e2c"; ctx.fillRect(W / 2 - 28, 280, 56, 510);
      ctx.fillStyle = "#1a5c56";
      [[40, 560, 110, 110], [570, 540, 115, 115], [140, 620, 88, 88], [495, 615, 92, 92]].forEach(([x, y, w, h]) => {
        ctx.fillStyle = "#382a24"; ctx.fillRect(x + w * 0.38, y + h, w * 0.24, 130);
        ctx.fillStyle = "#1a5c56"; ctx.fillRect(x, y, w, h);
        ctx.fillStyle = "#267a6c"; ctx.fillRect(x + 14, y - 34, w - 28, 42);
      });
    } else {
      [[10, 320, 155, 470, "#6c5c70"], [555, 290, 160, 500, "#5c627c"], [150, 420, 110, 370, "#56526a"], [460, 400, 115, 390, "#765c68"]].forEach(([x, y, w, h, c]) => {
        ctx.fillStyle = c; ctx.fillRect(x, y, w, h);
        ctx.fillStyle = "rgba(255, 214, 138, 0.85)";
        ctx.fillRect(x + 22, y + 60, w - 44, 24);
        ctx.fillRect(x + 22, y + 130, w - 44, 24);
      });
    }

    // Grounded Blockframe 3D Actor (calm natural breathing, subtle head turn, intentional eye gaze!)
    const breath = Math.sin(t * 1.7) * 3;
    const cx = W / 2, footY = 1040;
    ctx.fillStyle = "rgba(6, 8, 16, 0.35)";
    ctx.beginPath(); ctx.ellipse(cx, footY, 96, 20, 0, 0, Math.PI * 2); ctx.fill();

    // Legs & Shoes
    ctx.fillStyle = "#30384e";
    ctx.fillRect(cx - 58, 810, 50, 205); ctx.fillRect(cx + 8, 810, 50, 205);
    ctx.fillStyle = "#24222a";
    ctx.fillRect(cx - 60, 1000, 54, 34); ctx.fillRect(cx + 6, 1000, 54, 34);

    // Olive Jacket + Red Inner Shirt + Calm Purposeful Arm
    ctx.save();
    ctx.translate(cx, 810 + breath);
    ctx.fillStyle = "#c42e34"; ctx.fillRect(-72, -205, 144, 205);
    ctx.fillStyle = "#588e4a"; ctx.fillRect(-78, -205, 52, 205); ctx.fillRect(26, -205, 52, 205);
    ctx.fillStyle = "#eef0f5"; ctx.fillRect(-30, -214, 60, 18);
    // Left arm grounded
    ctx.fillStyle = "#4c7d40"; ctx.fillRect(-124, -195, 44, 175);
    ctx.fillStyle = "#f4caa6"; ctx.fillRect(-120, -22, 38, 36);
    // Right arm subtle calm gesture
    const armLift = Math.sin(ep * Math.PI) * 0.24;
    ctx.save();
    ctx.translate(92, -180);
    ctx.rotate(-armLift);
    ctx.fillStyle = "#4c7d40"; ctx.fillRect(-16, -10, 44, 175);
    ctx.fillStyle = "#f4caa6"; ctx.fillRect(-12, 162, 38, 36);
    ctx.restore();

    // 3D Neck + Head + Layered Hair + Expressive Gaze & Blink
    ctx.fillStyle = "#e0b290"; ctx.fillRect(-26, -238, 52, 32);
    ctx.save();
    ctx.translate(0, -235);
    ctx.rotate(Math.sin(t * 0.9) * 0.03);
    // Face block + side depth
    ctx.fillStyle = "#d9a984"; ctx.fillRect(72, -165, 22, 165);
    ctx.fillStyle = "#f4caa6"; ctx.fillRect(-84, -165, 168, 165);
    // Layered 3D hair
    ctx.fillStyle = "#7a4224"; ctx.fillRect(-92, -205, 184, 52);
    ctx.fillStyle = "#92522e"; ctx.fillRect(-88, -222, 118, 42);
    ctx.fillStyle = "#7a4224"; ctx.fillRect(-94, -160, 18, 70); ctx.fillRect(76, -160, 18, 70);
    // Gaze + Blink
    const bc = t % 3.8;
    const blink = bc >= 3.60 && bc <= 3.76;
    const gazeX = (ep - 0.5) * 6;
    [-34, 34].forEach((ex) => {
      if (blink) {
        ctx.strokeStyle = "#38241a"; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.moveTo(ex - 14, -92); ctx.lineTo(ex + 14, -92); ctx.stroke();
      } else {
        ctx.fillStyle = "#fafafa"; ctx.beginPath(); ctx.ellipse(ex, -92, 13, 15, 0, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#18161e"; ctx.beginPath(); ctx.arc(ex + gazeX, -92, 8, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.arc(ex + gazeX - 3, -95, 2.8, 0, Math.PI * 2); ctx.fill();
      }
      ctx.fillStyle = "#522e1a"; ctx.fillRect(ex - 16, -120, 32, 7);
    });
    // Calm speech mouth
    const mOpen = 4 + Math.abs(Math.sin(t * 4.5)) * 8;
    ctx.fillStyle = "#52201c";
    roundRect(ctx, -16, -48, 32, mOpen, 6); ctx.fill();
    ctx.restore();
    ctx.restore();
    ctx.restore();
  }

  function drawWwe3DPreview(ctx, scene, p, t) {
    // Fast 60fps canvas preview of the 3D WWE Arena & 2 Stickman Wrestlers
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#070a18");
    g.addColorStop(0.45, "#1d1a3c");
    g.addColorStop(1, "#0a0c14");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    // Sweeping stadium spotlights
    const sw = Math.sin(t * 1.4) * 70;
    ctx.fillStyle = "rgba(255, 210, 72, 0.12)";
    ctx.beginPath(); ctx.moveTo(140, 20); ctx.lineTo(170, 20); ctx.lineTo(420 + sw, 820); ctx.lineTo(180 + sw, 820); ctx.fill();
    ctx.fillStyle = "rgba(72, 162, 255, 0.12)";
    ctx.beginPath(); ctx.moveTo(550, 20); ctx.lineTo(580, 20); ctx.lineTo(540 - sw, 820); ctx.lineTo(300 - sw, 820); ctx.fill();

    // Perspective WWE ring canvas & apron
    ctx.fillStyle = "#e0e3ec";
    ctx.beginPath(); ctx.moveTo(130, 620); ctx.lineTo(590, 620); ctx.lineTo(665, 815); ctx.lineTo(55, 815); ctx.closePath(); ctx.fill();
    ctx.fillStyle = "#161822";
    ctx.fillRect(55, 815, 610, 125);
    ctx.fillStyle = "#dc202e";
    ctx.fillRect(75, 838, 570, 16);
    ctx.fillStyle = "#f8cc3a";
    ctx.fillRect(250, 868, 220, 24);

    // 3 Tiers of WrestleMania Red/White/Blue ropes
    ["#e82a36", "#f2f4fa", "#3080fa"].forEach((rc, i) => {
      const ry = 540 + i * 38;
      ctx.strokeStyle = rc;
      ctx.lineWidth = 6;
      ctx.beginPath(); ctx.moveTo(118, ry); ctx.lineTo(602, ry); ctx.stroke();
    });

    // 2 Stickman Wrestlers (Roman Red/Black vs Cody White/Blue/Gold)
    const bob = Math.abs(Math.sin(t * 6)) * 10;
    const drawStick = (x, y, bodyCol, accentCol, dir) => {
      ctx.save();
      ctx.translate(x, y - bob);
      ctx.strokeStyle = bodyCol; ctx.lineWidth = 16; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(0, -110); ctx.lineTo(0, -40); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, -40); ctx.lineTo(-26, 20); ctx.moveTo(0, -40); ctx.lineTo(26, 20); ctx.stroke();
      ctx.strokeStyle = accentCol; ctx.lineWidth = 14;
      ctx.beginPath(); ctx.moveTo(0, -95); ctx.lineTo(dir * 48, -72); ctx.moveTo(0, -95); ctx.lineTo(-dir * 32, -62); ctx.stroke();
      ctx.fillStyle = bodyCol;
      ctx.fillRect(-20, -155, 40, 40);
      ctx.fillStyle = accentCol;
      ctx.fillRect(-20, -150, 40, 10);
      ctx.restore();
    };
    drawStick(250 + Math.sin(t * 3) * 18, 725, "#262834", "#e42634", 1);
    drawStick(470 - Math.sin(t * 3) * 18, 725, "#edf1fa", "#fcce34", -1);
  }

  function drawScene(ctx, scene, p, t, meta, sourceVideo, thumbImg) {
    const enter = easeOutCubic(Math.min(1, p * 4.5));
    const slideY = (1 - enter) * 26;
    ctx.save();
    ctx.globalAlpha = clamp(p * 6, 0, 1);

    const vStyle = meta?.visualStyle || "real-human";
    if (vStyle === "blockframe_3d") {
      drawBlockframe3DPreview(ctx, scene, p, t);
      ctx.restore();
      return;
    }
    if (vStyle === "wwe_stickman_3d") {
      drawWwe3DPreview(ctx, scene, p, t);
      ctx.restore();
      return;
    }
    if (CINEMA_2D_SET.has(vStyle)) {
      drawFull2DActionPreview(ctx, vStyle, scene, p, t);
      ctx.restore();
      return;
    }

    if (scene.type === "focal") {
      ctx.font = "900 42px system-ui, sans-serif";
      ctx.fillStyle = "#ffffff";
      const hLines = wrapLines(ctx, scene.title || "BREAKDOWN CASE STUDY", W - 80);
      let hy = 170 + slideY;
      hLines.slice(0, 3).forEach((ln) => { ctx.fillText(ln, 40, hy); hy += 50; });

      const vx = 40, vy = hy + 16, vw = W - 80, vh = 430;
      ctx.save();
      roundRect(ctx, vx, vy, vw, vh, 22);
      ctx.clip();

      if (sourceVideo && sourceVideo.readyState >= 2) {
        drawCoverMedia(ctx, sourceVideo, vx, vy, vw, vh, 1.0);
      } else if (thumbImg && thumbImg.complete && thumbImg.naturalWidth > 0) {
        // Automatic Ken Burns cinematic zoom on the chosen YouTube video's HD frame — ZERO manual file upload!
        drawCoverMedia(ctx, thumbImg, vx, vy, vw, vh, 1 + p * 0.14);
      } else {
        ctx.fillStyle = "#192038";
        ctx.fillRect(vx, vy, vw, vh);
        ctx.fillStyle = "#98a2bd";
        ctx.font = "600 22px system-ui, sans-serif";
        ctx.fillText("Dán link YouTube ở Bước 1 để tự nạp hình ảnh", vx + 60, vy + vh / 2);
      }

      // Vignette + scanning focus line
      const vg = ctx.createLinearGradient(0, vy, 0, vy + vh);
      vg.addColorStop(0, "rgba(9,12,23,0.55)");
      vg.addColorStop(0.3, "rgba(9,12,23,0)");
      vg.addColorStop(0.7, "rgba(9,12,23,0)");
      vg.addColorStop(1, "rgba(9,12,23,0.82)");
      ctx.fillStyle = vg;
      ctx.fillRect(vx, vy, vw, vh);

      // Subtle red analytical focus reticle
      const rx = vx + vw * (0.45 + Math.sin(p * Math.PI) * 0.08);
      const ry = vy + vh * 0.48;
      ctx.strokeStyle = "rgba(255, 92, 119, 0.85)";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(rx, ry, 58 + Math.sin(t * 6) * 5, 0, Math.PI * 2);
      ctx.stroke();

      ctx.restore();

      ctx.strokeStyle = "#ff5c77";
      ctx.lineWidth = 4;
      roundRect(ctx, vx, vy, vw, vh, 22);
      ctx.stroke();

      ctx.fillStyle = "rgba(255, 92, 119, 0.94)";
      roundRect(ctx, vx + 18, vy + 18, 228, 34, 8);
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.font = "800 15px system-ui, sans-serif";
      ctx.fillText("● ANALYZING CASE STUDY", vx + 28, vy + 40);

      // Source credit + real YouTube views proof pill (NO giant body box — let real-human video fill the screen!)
      const credit = `Ref: ${meta.sourceCredit || "@YouTube"}${meta.viewsLabel ? " · " + meta.viewsLabel : ""}`;
      ctx.font = "600 15px system-ui, sans-serif";
      const cw = Math.min(vw - 32, ctx.measureText(credit).width + 24);
      ctx.fillStyle = "rgba(9, 12, 23, 0.88)";
      roundRect(ctx, vx + 16, vy + vh - 46, cw, 30, 8);
      ctx.fill();
      ctx.fillStyle = "#d9e0f5";
      ctx.fillText(credit, vx + 28, vy + vh - 26);
    }

    else if (scene.type === "context" || scene.type === "insight") {
      // CLEAN REAL-HUMAN / REVIEW SCENE: 1-line punchy top headline ONLY — middle 80% stays 100% open for moving real-human video clips!
      const accent = scene.type === "insight" ? "#ffbe4f" : "#a58bff";
      ctx.fillStyle = "rgba(12, 16, 30, 0.72)";
      roundRect(ctx, 44, 122 + slideY, 240, 34, 10);
      ctx.fill();
      ctx.fillStyle = accent;
      ctx.font = "800 16px system-ui, sans-serif";
      ctx.fillText(scene.type === "insight" ? "HIDDEN INSIGHT" : "THE REAL TRAP", 60, 145 + slideY);

      ctx.font = "900 42px system-ui, sans-serif";
      const titleLines = wrapLines(ctx, scene.title || "WHAT MOST PEOPLE MISS", W - 88);
      let ty = 204 + slideY;
      titleLines.slice(0, 2).forEach((ln) => {
        ctx.fillStyle = "rgba(0,0,0,0.75)";
        ctx.fillText(ln, 47, ty + 3);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(ln, 44, ty);
        ty += 48;
      });
    }

    else if (scene.type === "chart") {
      ctx.font = "900 42px system-ui, sans-serif";
      const titleLines = wrapLines(ctx, scene.title || "REALITY CHECK", W - 88);
      let ty = 158 + slideY;
      titleLines.slice(0, 2).forEach((ln) => {
        ctx.fillStyle = "rgba(0,0,0,0.75)";
        ctx.fillText(ln, 47, ty + 3);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(ln, 44, ty);
        ty += 48;
      });

      // Semi-transparent floating data card so real-human video stays visible underneath!
      const cardY = ty + 20;
      const cardH = 360;
      ctx.fillStyle = "rgba(12, 16, 30, 0.62)";
      ctx.strokeStyle = "rgba(46, 229, 157, 0.5)";
      ctx.lineWidth = 2;
      roundRect(ctx, 44, cardY, W - 88, cardH, 22);
      ctx.fill();
      ctx.stroke();

      const grow = easeOutCubic(clamp((p - 0.06) / 0.45, 0, 1));
      const valA = clamp(Number(scene.chartValA) || 24, 1, 100);
      const valB = clamp(Number(scene.chartValB) || 91, 1, 100);
      const baseY = cardY + cardH - 72;
      const maxBarH = 200;

      const hA = (valA / 100) * maxBarH * grow;
      ctx.fillStyle = "#ff5c77";
      roundRect(ctx, 130, baseY - hA, 150, Math.max(10, hA), 14);
      ctx.fill();
      ctx.fillStyle = "#ff8fa3";
      ctx.font = "900 38px system-ui, sans-serif";
      const txtA = `${Math.round(valA * grow)}%`;
      ctx.fillText(txtA, 205 - ctx.measureText(txtA).width / 2, baseY - hA - 14);
      ctx.fillStyle = "#eef2ff";
      ctx.font = "700 18px system-ui, sans-serif";
      const lblA = scene.chartLabelA || "Before";
      ctx.fillText(lblA, 205 - ctx.measureText(lblA).width / 2, baseY + 34);

      const hB = (valB / 100) * maxBarH * grow;
      ctx.fillStyle = "#2ee59d";
      roundRect(ctx, 440, baseY - hB, 150, Math.max(10, hB), 14);
      ctx.fill();
      ctx.fillStyle = "#2ee59d";
      ctx.font = "900 38px system-ui, sans-serif";
      const txtB = `${Math.round(valB * grow)}%`;
      ctx.fillText(txtB, 515 - ctx.measureText(txtB).width / 2, baseY - hB - 14);
      ctx.fillStyle = "#ffffff";
      ctx.font = "700 18px system-ui, sans-serif";
      const lblB = scene.chartLabelB || "After";
      ctx.fillText(lblB, 515 - ctx.measureText(lblB).width / 2, baseY + 34);
    }

    else if (scene.type === "steps") {
      // Compact sleek floating step pills (NO giant dark text walls blocking the real-human footage!)
      ctx.font = "900 40px system-ui, sans-serif";
      const titleLines = wrapLines(ctx, scene.title || "3 STEPS TO APPLY TODAY", W - 88);
      let ty = 152 + slideY;
      titleLines.slice(0, 2).forEach((ln) => {
        ctx.fillStyle = "rgba(0,0,0,0.75)";
        ctx.fillText(ln, 47, ty + 3);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(ln, 44, ty);
        ty += 46;
      });

      const items = (Array.isArray(scene.steps) ? scene.steps : String(scene.body || "").split("\n"))
        .map((s) => s.replace(/^\s*\d+[\.\)\-:]?\s*/, "").trim())
        .filter(Boolean)
        .slice(0, 3);

      let sy = ty + 18;
      items.forEach((stepText, idx) => {
        const sp = easeOutCubic(clamp((p - idx * 0.22) / 0.26, 0, 1));
        if (sp <= 0.01) return;
        ctx.save();
        ctx.globalAlpha = sp;
        const ox = (1 - sp) * 36;
        const pillH = 74;
        ctx.fillStyle = "rgba(10, 14, 28, 0.64)";
        ctx.strokeStyle = idx === 2 ? "rgba(46, 229, 157, 0.72)" : "rgba(124, 92, 255, 0.65)";
        ctx.lineWidth = 2;
        roundRect(ctx, 44 + ox, sy, W - 88, pillH, 16);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = idx === 2 ? "#2ee59d" : "#7c5cff";
        roundRect(ctx, 58 + ox, sy + 15, 44, 44, 11);
        ctx.fill();
        ctx.fillStyle = idx === 2 ? "#091511" : "#ffffff";
        ctx.font = "900 22px system-ui, sans-serif";
        ctx.fillText("0" + (idx + 1), 67 + ox, sy + 45);

        ctx.fillStyle = "#ffffff";
        ctx.font = "700 23px system-ui, sans-serif";
        const shortTxt = stepText.length > 44 ? stepText.slice(0, 42) + "..." : stepText;
        ctx.fillText(shortTxt, 118 + ox, sy + 45);
        ctx.restore();
        sy += pillH + 14;
      });
    }

    else if (scene.type === "verdict") {
      const pulse = 1 + Math.sin(t * 5) * 0.025;
      ctx.font = "900 48px system-ui, sans-serif";
      const vLines = wrapLines(ctx, scene.title || "SAVE THIS BEFORE POSTING", W - 88);
      let vy = 195 + slideY;
      vLines.slice(0, 2).forEach((ln) => {
        const lx = W / 2 - ctx.measureText(ln).width / 2;
        ctx.fillStyle = "rgba(0,0,0,0.78)";
        ctx.fillText(ln, lx + 3, vy + 3);
        ctx.fillStyle = "#ffffff";
        ctx.fillText(ln, lx, vy);
        vy += 56;
      });

      const pw = 450 * pulse;
      const ph = 70;
      const px = W / 2 - pw / 2;
      const py = 860;
      const cGrad = ctx.createLinearGradient(px, py, px + pw, py);
      cGrad.addColorStop(0, "#7c5cff");
      cGrad.addColorStop(1, "#19b87a");
      ctx.fillStyle = cGrad;
      roundRect(ctx, px, py, pw, ph, 18);
      ctx.fill();

      ctx.fillStyle = "#ffffff";
      ctx.font = "800 24px system-ui, sans-serif";
      const ctaBtn = "SAVE THIS & COMMENT BELOW";
      ctx.fillText(ctaBtn, W / 2 - ctx.measureText(ctaBtn).width / 2, py + 44);
    }

    // Draw Cinema Review / Mature Anime Review Host layer on Live Preview Canvas!
    if (vStyle !== "real-human") {
      drawPreviewVisualStyle(ctx, vStyle, scene, t);
    }

    ctx.restore();
  }

  function drawPreviewVisualStyle(ctx, vStyle, scene, t) {
    if (vStyle === "movie-review") {
      ctx.fillStyle = "rgba(4, 5, 10, 0.92)";
      ctx.fillRect(0, 0, W, 24);
      ctx.fillRect(0, H - 28, W, 28);
      ctx.fillStyle = "rgba(18, 12, 24, 0.88)";
      ctx.strokeStyle = "#ffc648";
      ctx.lineWidth = 2;
      roundRect(ctx, W - 252, 114, 216, 36, 12); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#ffd65c";
      ctx.font = "800 15px system-ui, sans-serif";
      ctx.fillText("TOP 9.4/10 · REVIEW", W - 236, 138);
    } else if (vStyle === "anime-review") {
      // Crisp Japanese Anime edge speedlines + BADASS Mature Anime Reviewer Sprite (NOT childish!)
      ctx.save();
      for (let k = 0; k < 22; k++) {
        const ang = (k / 22) * Math.PI * 2 + t * 0.3;
        ctx.strokeStyle = k % 2 === 0 ? "rgba(255, 107, 157, 0.34)" : "rgba(56, 189, 248, 0.30)";
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(W / 2 + Math.cos(ang) * 455, H / 2 + Math.sin(ang) * 455);
        ctx.lineTo(W / 2 + Math.cos(ang) * 760, H / 2 + Math.sin(ang) * 760);
        ctx.stroke();
      }
      ctx.restore();
      ctx.fillStyle = "rgba(26, 12, 42, 0.88)";
      ctx.strokeStyle = "#ff6b9d";
      ctx.lineWidth = 2;
      roundRect(ctx, W - 252, 114, 216, 36, 12); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#ffb8d6";
      ctx.font = "800 15px system-ui, sans-serif";
      ctx.fillText("ANIME · CARTOON REVIEW", W - 238, 138);

      const pose = scene.type === "context" ? "shock" : (scene.type === "verdict" ? "happy" : (scene.type === "focal" ? "phone" : "talk"));
      drawStudioSpritePreview(ctx, "anime_host", pose, W - 155, 975, 360, t, false, false, false);
    }
  }

  // 100% Royalty-Free Built-in Procedural US Studio BGM Synthesizer (0% copyright risk forever!)
  function scheduleProceduralBgm(audioCtx, dest, styleId, totalSec, hasVoice) {
    if (!styleId || styleId === "none") return [];
    const master = audioCtx.createGain();
    master.gain.value = hasVoice ? 0.075 : 0.24;
    master.connect(dest);
    master.connect(audioCtx.destination);

    const presets = {
      "doc-pulse": { tempo: 96, chords: [[110, 164.81, 220, 261.63], [87.31, 130.81, 174.61, 220], [98, 146.83, 196, 246.94], [82.41, 123.47, 164.81, 196]], wave: "triangle" },
      "lofi-tech": { tempo: 84, chords: [[130.81, 196, 246.94, 329.63], [110, 164.81, 220, 261.63], [146.83, 220, 261.63, 349.23], [98, 146.83, 196, 293.66]], wave: "sine" },
      "tension-beat": { tempo: 112, chords: [[92.5, 138.59, 185, 220], [87.31, 130.81, 174.61, 207.65], [92.5, 138.59, 185, 233.08], [82.41, 123.47, 164.81, 196]], wave: "sawtooth" },
      "clean-chill": { tempo: 100, chords: [[146.83, 220, 277.18, 329.63], [123.47, 185, 246.94, 293.66], [110, 164.81, 220, 277.18], [98, 146.83, 196, 246.94]], wave: "sine" },
      "wwe-arena": { tempo: 128, chords: [[82.41, 123.47, 164.81, 246.94], [65.41, 98, 130.81, 196], [73.42, 110, 146.83, 220], [61.74, 92.5, 123.47, 185]], wave: "sawtooth" }
    };
    const cfg = presets[styleId] || presets["doc-pulse"];
    const beatDur = 60 / cfg.tempo;
    const barDur = beatDur * 4;
    const nodes = [];
    const t0 = audioCtx.currentTime + 0.05;

    // Low-pass filter for warm modern editorial mix
    const filter = audioCtx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = styleId === "tension-beat" ? 520 : 950;
    filter.connect(master);

    for (let bar = 0; bar * barDur < totalSec; bar++) {
      const chord = cfg.chords[bar % cfg.chords.length];
      const start = t0 + bar * barDur;
      const dur = Math.min(barDur, totalSec - bar * barDur + 0.2);

      // Warm chord pad
      chord.forEach((freq, idx) => {
        const osc = audioCtx.createOscillator();
        const g = audioCtx.createGain();
        osc.type = idx === 0 ? "sine" : cfg.wave;
        osc.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, start);
        g.gain.linearRampToValueAtTime(idx === 0 ? 0.34 : 0.12, start + 0.25);
        g.gain.exponentialRampToValueAtTime(0.001, start + dur);
        osc.connect(g);
        g.connect(filter);
        osc.start(start);
        osc.stop(start + dur + 0.05);
        nodes.push(osc);
      });

      // Soft modern documentary pulse on beats 1 & 3
      for (let b = 0; b < 4; b += 2) {
        const bt = start + b * beatDur;
        if (bt - t0 >= totalSec) break;
        const kick = audioCtx.createOscillator();
        const kg = audioCtx.createGain();
        kick.type = "sine";
        kick.frequency.setValueAtTime(105, bt);
        kick.frequency.exponentialRampToValueAtTime(42, bt + 0.14);
        kg.gain.setValueAtTime(0.32, bt);
        kg.gain.exponentialRampToValueAtTime(0.001, bt + 0.18);
        kick.connect(kg);
        kg.connect(master);
        kick.start(bt);
        kick.stop(bt + 0.2);
        nodes.push(kick);
      }
    }
    return nodes;
  }

  class StudioEngine {
    constructor(canvas, sourceVideo) {
      this.canvas = canvas;
      this.canvas.width = W;
      this.canvas.height = H;
      this.ctx = canvas.getContext("2d");
      this.sourceVideo = sourceVideo;
      this.thumbImg = null;
      this.raf = null;
      this.playing = false;
      this.recording = false;
      this.voiceBuffer = null;
      this.audioCtx = null;
      this.activeSources = [];
      this.brollVideos = [];
      this.lastStaticArgs = null;
    }

    setBrollClips(clips = []) {
      // Stop old preview B-roll videos
      this.brollVideos.forEach((v) => { try { v.pause(); v.removeAttribute("src"); v.load(); } catch {} });
      this.brollVideos = [];
      (clips || []).slice(0, 6).forEach((c) => {
        if (!c || !c.url) return;
        const isImg = /\.(jpg|jpeg|png|webp)$/i.test(c.url);
        if (isImg) {
          const im = new Image();
          im.crossOrigin = "anonymous";
          im.onload = () => { if (!this.playing && this.lastStaticArgs) this.drawStaticFrame(...this.lastStaticArgs); };
          im.src = c.url;
          this.brollVideos.push({ kind: "img", el: im });
        } else {
          const v = document.createElement("video");
          v.muted = true;
          v.playsInline = true;
          v.loop = true;
          v.preload = "auto";
          v.crossOrigin = "anonymous";
          v.onloadeddata = () => {
            v.currentTime = Math.min(0.8, (v.duration || 2) * 0.25);
            if (!this.playing && this.lastStaticArgs) this.drawStaticFrame(...this.lastStaticArgs);
          };
          v.src = c.url;
          this.brollVideos.push({ kind: "vid", el: v });
        }
      });
    }

    drawBrollOrBg(ctx, elapsed, sceneIdx, meta, capcutPolish) {
      const vStyle = meta?.visualStyle || "real-human";
      const is2D = CINEMA_2D_SET.has(vStyle);
      if (!is2D && this.brollVideos.length) {
        const cutSec = vStyle === "movie-review" ? 2.6 : (vStyle === "anime-review" ? 2.8 : 3.8);
        const cutIdx = Math.floor(elapsed / cutSec) % this.brollVideos.length;
        const item = this.brollVideos[cutIdx];
        const ready = item.kind === "img" ? (item.el.complete && item.el.naturalWidth > 0) : (item.el.readyState >= 2);
        if (ready) {
          if (item.kind === "vid" && this.playing && item.el.paused) {
            item.el.play().catch(() => {});
          }
          const localCutT = (elapsed % cutSec) / cutSec;
          drawCoverMedia(ctx, item.el, 0, 0, W, H, 1.0 + localCutT * 0.06);
          // Subtle top + bottom cinema scrim so text & Pop captions pop without hiding the human!
          const topG = ctx.createLinearGradient(0, 0, 0, 320);
          topG.addColorStop(0, "rgba(6, 9, 18, 0.72)");
          topG.addColorStop(1, "rgba(6, 9, 18, 0)");
          ctx.fillStyle = topG;
          ctx.fillRect(0, 0, W, 320);
          const botG = ctx.createLinearGradient(0, H - 360, 0, H);
          botG.addColorStop(0, "rgba(6, 9, 18, 0)");
          botG.addColorStop(1, "rgba(6, 9, 18, 0.80)");
          ctx.fillStyle = botG;
          ctx.fillRect(0, H - 360, W, 360);
          return;
        }
      }
      drawBackground(ctx, elapsed, sceneIdx, capcutPolish);
    }

    async setThumbUrl(url) {
      if (!url) { this.thumbImg = null; return; }
      return new Promise((resolve) => {
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.onload = () => { this.thumbImg = img; resolve(true); };
        img.onerror = () => { this.thumbImg = null; resolve(false); };
        img.src = url;
      });
    }

    async decodeAudioBlob(blob) {
      const AudioContextCls = window.AudioContext || window.webkitAudioContext;
      const tmpCtx = new AudioContextCls();
      try {
        return await tmpCtx.decodeAudioData(await blob.arrayBuffer());
      } finally {
        tmpCtx.close().catch(() => {});
      }
    }

    async setVoiceBlob(blob) {
      this.voiceBuffer = blob ? await this.decodeAudioBlob(blob) : null;
      return this.voiceBuffer ? this.voiceBuffer.duration : 0;
    }

    buildScaledScenes(scenes, mode) {
      if (mode === true || mode === "fast") {
        return scenes.map((s) => ({ ...s, dur: s.type === "focal" ? 3.5 : 2.8 }));
      }
      if (mode === "short35") {
        // Fast punchy 32-38s TikTok Short format for new channel growth (Days 4-14)
        const count = Math.max(1, scenes.length);
        const per = 30 / Math.max(1, count - 1);
        return scenes.map((s, idx) => ({ ...s, dur: idx === 0 ? 4.5 : Math.max(5.5, Number(per.toFixed(1))) }));
      }
      return scenes;
    }

    drawStaticFrame(plan, meta, renderMode = "full", capcutPolish = false) {
      this.lastStaticArgs = [plan, meta, renderMode, capcutPolish];
      const timeline = this.buildScaledScenes(plan.scenes || [], renderMode);
      if (!timeline.length) return;
      const total = timeline.reduce((s, x) => s + x.dur, 0);
      try {
        this.drawBrollOrBg(this.ctx, 1.2, 0, meta, capcutPolish);
        drawScene(this.ctx, timeline[0], 0.55, 1.2, meta, this.sourceVideo, this.thumbImg);
        if (capcutPolish) drawCapCutPopCaptions(this.ctx, timeline[0].spoken || timeline[0].body, 0.45);
        if (meta?.visualStyle !== "blockframe_3d" && meta?.visualStyle !== "wwe_stickman_3d") drawHud(this.ctx, 0.12, timeline[0].label, total, 1.2);
      } catch (err) {
        console.error("drawStaticFrame error:", err);
      }
    }

    stop() {
      this.playing = false;
      if (this.raf) cancelAnimationFrame(this.raf);
      this.raf = null;
      this.activeSources.forEach((s) => { try { s.stop(); } catch {} });
      this.activeSources = [];
      if (this.audioCtx) { this.audioCtx.close().catch(() => {}); this.audioCtx = null; }
      if (this.sourceVideo && !this.sourceVideo.paused) this.sourceVideo.pause();
      this.brollVideos.forEach((item) => { if (item.kind === "vid" && !item.el.paused) item.el.pause(); });
    }

    async playOrRecord(plan, meta, { fastMode = false, renderMode = null, record = false, bgmStyle = "doc-pulse", capcutPolish = false, onProgress = null, onDone = null } = {}) {
      this.stop();
      const effectiveMode = renderMode || (fastMode ? "fast" : "full");
      let timeline = this.buildScaledScenes(plan.scenes || [], effectiveMode);
      let totalSec = timeline.reduce((s, x) => s + x.dur, 0);
      if (effectiveMode === "full" && this.voiceBuffer && this.voiceBuffer.duration > totalSec) {
        const ratio = (this.voiceBuffer.duration + 1) / totalSec;
        timeline = timeline.map((sc) => ({ ...sc, dur: sc.dur * ratio }));
        totalSec = timeline.reduce((s, x) => s + x.dur, 0);
      }

      // Compute scene start timestamps for SFX transitions
      const sceneStarts = [];
      let stAcc = 0;
      timeline.forEach((sc) => { sceneStarts.push(stAcc); stAcc += sc.dur; });

      this.playing = true;
      this.recording = record;

      const hasVideo = this.sourceVideo && this.sourceVideo.readyState >= 2;
      if (hasVideo) {
        this.sourceVideo.muted = true;
        this.sourceVideo.currentTime = clamp(meta.clipStart || 0, 0, Math.max(0, (this.sourceVideo.duration || 10) - 0.5));
        try { await this.sourceVideo.play(); } catch {}
      }

      const AudioContextCls = window.AudioContext || window.webkitAudioContext;
      const audioCtx = new AudioContextCls();
      this.audioCtx = audioCtx;
      if (audioCtx.state === "suspended") {
        await audioCtx.resume().catch(() => {});
      }
      const dest = audioCtx.createMediaStreamDestination();

      const keepAlive = audioCtx.createOscillator();
      const kGain = audioCtx.createGain();
      kGain.gain.value = 0.00001;
      keepAlive.connect(kGain);
      kGain.connect(dest);
      keepAlive.start();
      this.activeSources.push(keepAlive);

      if (this.voiceBuffer) {
        const vSrc = audioCtx.createBufferSource();
        vSrc.buffer = this.voiceBuffer;
        const comp = audioCtx.createDynamicsCompressor();
        comp.threshold.value = -18;
        comp.ratio.value = 3;
        const vGain = audioCtx.createGain();
        vGain.gain.value = 1.45;
        vSrc.connect(comp);
        comp.connect(vGain);
        vGain.connect(dest);
        vGain.connect(audioCtx.destination);
        vSrc.start(audioCtx.currentTime + 0.08);
        this.activeSources.push(vSrc);
      }

      const bgmNodes = scheduleProceduralBgm(audioCtx, dest, bgmStyle, totalSec, Boolean(this.voiceBuffer));
      this.activeSources.push(...bgmNodes);

      if (capcutPolish) {
        const sfxNodes = scheduleCapCutSfx(audioCtx, dest, sceneStarts);
        this.activeSources.push(...sfxNodes);
      }

      let recorder = null;
      const chunks = [];
      if (record) {
        const videoStream = this.canvas.captureStream(FPS);
        const mixedStream = new MediaStream([...videoStream.getVideoTracks(), ...dest.stream.getAudioTracks()]);
        const preferred = ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"]
          .find((m) => window.MediaRecorder && MediaRecorder.isTypeSupported(m));
        recorder = new MediaRecorder(mixedStream, preferred ? { mimeType: preferred, videoBitsPerSecond: 4500000 } : { videoBitsPerSecond: 4500000 });
        recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size > 0) chunks.push(ev.data); };
        recorder.start(250);
      }

      const startPerf = performance.now();

      const tick = () => {
        if (!this.playing) return;
        const elapsed = (performance.now() - startPerf) / 1000;
        if (elapsed >= totalSec) {
          this.drawBrollOrBg(this.ctx, totalSec, timeline.length - 1, meta, capcutPolish);
          const last = timeline[timeline.length - 1];
          drawScene(this.ctx, last, 1, totalSec, meta, this.sourceVideo, this.thumbImg);
          if (capcutPolish) drawCapCutPopCaptions(this.ctx, last.spoken || last.body, 0.99);
          drawHud(this.ctx, 1, last.label, totalSec, totalSec);
          if (onProgress) onProgress(100, totalSec, totalSec);

          if (recorder && recorder.state !== "inactive") {
            recorder.onstop = () => {
              const blob = new Blob(chunks, { type: recorder.mimeType || "video/webm" });
              this.stop();
              this.recording = false;
              if (onDone) onDone(blob);
            };
            recorder.stop();
          } else {
            this.stop();
            if (onDone) onDone(null);
          }
          return;
        }

        let acc = 0;
        let currentScene = timeline[0];
        let currentIdx = 0;
        let localElapsed = 0;
        for (let i = 0; i < timeline.length; i++) {
          const sc = timeline[i];
          if (elapsed < acc + sc.dur) { currentScene = sc; currentIdx = i; localElapsed = elapsed - acc; break; }
          acc += sc.dur;
        }

        if (hasVideo) {
          if (currentScene.type === "focal") {
            if (this.sourceVideo.paused) this.sourceVideo.play().catch(() => {});
            if (this.sourceVideo.currentTime >= (meta.clipEnd || (meta.clipStart || 0) + 5)) {
              this.sourceVideo.currentTime = meta.clipStart || 0;
            }
          } else if (!this.sourceVideo.paused) {
            this.sourceVideo.pause();
          }
        }

        const p = clamp(localElapsed / currentScene.dur, 0, 1);
        this.drawBrollOrBg(this.ctx, elapsed, currentIdx, meta, capcutPolish);

        // CapCut-style 3-second subtle camera push-in rhythm & transition flash
        this.ctx.save();
        if (capcutPolish) {
          const beatPhase = (localElapsed % 3) / 3;
          const camScale = 1 + Math.sin(beatPhase * Math.PI) * 0.022;
          this.ctx.translate(W / 2, H / 2);
          this.ctx.scale(camScale, camScale);
          this.ctx.translate(-W / 2, -H / 2);
        }
        drawScene(this.ctx, currentScene, p, elapsed, meta, this.sourceVideo, this.thumbImg);
        this.ctx.restore();

        if (capcutPolish) {
          drawCapCutPopCaptions(this.ctx, currentScene.spoken || currentScene.body, p);
          // Crisp 0.18s transition glow flash on scene cut
          if (localElapsed < 0.18) {
            const flashAlpha = (1 - localElapsed / 0.18) * 0.22;
            this.ctx.fillStyle = `rgba(165, 139, 255, ${flashAlpha.toFixed(3)})`;
            this.ctx.fillRect(0, 0, W, H);
          }
        }

        drawHud(this.ctx, elapsed / totalSec, currentScene.label, totalSec, elapsed);
        if (onProgress) onProgress(Math.min(99, Math.round((elapsed / totalSec) * 100)), elapsed, totalSec);
        this.raf = requestAnimationFrame(tick);
      };

      this.raf = requestAnimationFrame(tick);
    }
  }

  window.VibeStudioEngine = StudioEngine;
})();
