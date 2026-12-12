const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

const APP_ROOT_URL = (() => {
  const scripts = Array.from(document.getElementsByTagName("script"));
  const script = document.currentScript || scripts.find(el => (el.getAttribute("src") || "").includes("static/js/app.js"));
  if (script) {
    const src = new URL(script.getAttribute("src"), document.baseURI);
    const marker = "/static/js/";
    const index = src.pathname.lastIndexOf(marker);
    if (index >= 0) {
      src.pathname = src.pathname.slice(0, index + 1);
      src.search = "";
      src.hash = "";
      return src;
    }
  }
  return new URL("./", document.baseURI);
})();

const MAX_IMAGE_COUNT = 30;

function appUrl(path) {
  if (typeof path !== "string") return path;
  if (/^(?:[a-z][a-z0-9+.-]*:|\/\/|#)/i.test(path)) return path;
  if (/^(?:api|generated|uploads)\//.test(path)) {
    return new URL(path, APP_ROOT_URL).href;
  }
  return path;
}

const nativeFetch = window.fetch.bind(window);
window.fetch = (resource, options) => {
  if (typeof resource === "string") return nativeFetch(appUrl(resource), options);
  return nativeFetch(resource, options);
};

let imageBase64 = null;
let imageBase64List = [];
let productImageRecords = [];
let activeProductImageId = "";
let currentMode = "set";
let promptWorkflow = "quick";
let latestProfessionalDesignPlan = null;
let latestSpuDesignPlan = null;
let latestSpuPromptGroups = [];
let latestSpuSkus = [];
let spuSkuImageGroups = [];
let isEditingProfessionalPlan = false;
let mainPollController = null;
let currentJobId = null;
let visibilityHandler = null;
let uploadBatchId = 0;
let currentListingTargetLabel = "目标语言";
let currentListingLangCode = "";
let latestResultsData = null;
let latestResultsWorkflow = "quick";
const retryLockedResultIndexes = new Set();
let professionalWriteOptions = [];
let professionalWriteSelectedIndex = 0;
let professionalWriteCacheKey = "";
let autoSpuIdSeed = Date.now().toString(36);
const reduceMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
function applyTheme(theme) {
  const normalized = theme === "dark" ? "dark" : "fresh";
  document.documentElement.dataset.theme = normalized;
  document.body.dataset.theme = normalized;
  const btn = $("#themeToggleBtn");
  if (btn) {
    btn.textContent = normalized === "dark" ? "风格：暗黑" : "风格：清新";
    btn.title = normalized === "dark" ? "当前为暗黑，点击切换清新" : "当前为清新，点击切换暗黑";
  }
}

function initTheme() {
  applyTheme("fresh");
}

initTheme();

function canAnimate() {
  return !!window.gsap && !reduceMotionQuery.matches;
}

function animateIn(targets, vars = {}) {
  if (!canAnimate()) return;
  const nodes = gsap.utils.toArray(targets).filter(Boolean);
  if (!nodes.length) return;
  gsap.from(nodes, {
    autoAlpha: 0,
    y: 12,
    duration: 0.34,
    ease: "power2.out",
    stagger: 0.035,
    clearProps: "transform,opacity,visibility",
    ...vars
  });
}

function animateProgress(width) {
  const fill = $("#progressFill");
  if (!fill) return;
  if (!canAnimate()) {
    fill.style.width = width;
    return;
  }
  gsap.to(fill, { width, duration: 0.45, ease: "power2.out", overwrite: "auto" });
}

function pulseAction(el) {
  if (!canAnimate() || !el) return;
  gsap.fromTo(el, { scale: 0.985 }, { scale: 1, duration: 0.24, ease: "back.out(2)", clearProps: "transform" });
}

function setBusyMotion(isBusy) {
  document.body.classList.toggle("is-generating", !!isBusy);
  if (!canAnimate()) return;
  gsap.to(".config-actions", {
    boxShadow: isBusy ? "0 -20px 42px rgba(72, 219, 251, 0.16)" : "",
    duration: 0.28,
    ease: "power2.out",
    overwrite: "auto",
    clearProps: isBusy ? "" : "boxShadow"
  });
}

function showUiModal(modal) {
  if (!modal) return;
  modal.style.display = "flex";
  if (!canAnimate()) return;
  const panel = modal.querySelector(".modal");
  gsap.killTweensOf([modal, panel]);
  gsap.fromTo(modal, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.16, ease: "power1.out" });
  if (panel) {
    gsap.fromTo(panel, { autoAlpha: 0, y: 16, scale: 0.985 }, {
      autoAlpha: 1,
      y: 0,
      scale: 1,
      duration: 0.26,
      ease: "power2.out",
      clearProps: "transform,opacity,visibility"
    });
  }
}

function hideUiModal(modal, afterClose) {
  if (!modal) return;
  if (!canAnimate() || modal.style.display === "none") {
    modal.style.display = "none";
    if (afterClose) afterClose();
    return;
  }
  const panel = modal.querySelector(".modal");
  gsap.killTweensOf([modal, panel]);
  if (panel) {
    gsap.to(panel, { autoAlpha: 0, y: 8, scale: 0.99, duration: 0.14, ease: "power1.in" });
  }
  gsap.to(modal, {
    autoAlpha: 0,
    duration: 0.16,
    ease: "power1.in",
    onComplete() {
      modal.style.display = "none";
      gsap.set([modal, panel].filter(Boolean), { clearProps: "opacity,visibility,transform" });
      if (afterClose) afterClose();
    }
  });
}

function bindMotionInteractions() {
  if (!canAnimate()) return;
  const closestFromEvent = (e, selector) => {
    const target = e.target;
    return target && typeof target.closest === "function" ? target.closest(selector) : null;
  };
  document.addEventListener("pointerdown", (e) => {
    const target = closestFromEvent(e, ".btn:not(:disabled)");
    if (target) pulseAction(target);
  });
  document.addEventListener("pointerenter", (e) => {
    const target = closestFromEvent(e, ".btn:not(:disabled), .storage-card, .history-item");
    if (!target) return;
    gsap.to(target, { y: -1, duration: 0.18, ease: "power2.out", overwrite: "auto" });
  }, true);
  document.addEventListener("pointerleave", (e) => {
    const target = closestFromEvent(e, ".btn, .storage-card, .history-item");
    if (!target) return;
    gsap.to(target, { y: 0, duration: 0.2, ease: "power2.out", overwrite: "auto", clearProps: "transform" });
  }, true);
}

function bindCardDepthMotion() {
  if (!canAnimate()) return;
  const clamp = gsap.utils.clamp(-1, 1);
  const resultCardFromEvent = (e) => {
    const target = e.target;
    return target && typeof target.closest === "function" ? target.closest(".result-card") : null;
  };
  document.addEventListener("pointermove", (e) => {
    const card = resultCardFromEvent(e);
    if (!card) return;
    const rect = card.getBoundingClientRect();
    const px = clamp(((e.clientX - rect.left) / rect.width - 0.5) * 2);
    const py = clamp(((e.clientY - rect.top) / rect.height - 0.5) * 2);
    card.style.setProperty("--shine-x", `${(px + 0.5) * 100}%`);
    card.style.setProperty("--shine-y", `${(py + 0.5) * 100}%`);
    if (!card._motion) {
      card._motion = {
        rx: gsap.quickTo(card, "rotationX", { duration: 0.28, ease: "power2.out" }),
        ry: gsap.quickTo(card, "rotationY", { duration: 0.28, ease: "power2.out" }),
        y: gsap.quickTo(card, "y", { duration: 0.28, ease: "power2.out" }),
        scale: gsap.quickTo(card, "scale", { duration: 0.28, ease: "power2.out" })
      };
      gsap.set(card, { transformPerspective: 900, transformOrigin: "center" });
    }
    card._motion.rx(-py * 4.5);
    card._motion.ry(px * 5.5);
    card._motion.y(-5);
    card._motion.scale(1.012);
  }, true);
  document.addEventListener("pointerleave", (e) => {
    const card = resultCardFromEvent(e);
    if (!card) return;
    card.style.removeProperty("--shine-x");
    card.style.removeProperty("--shine-y");
    gsap.to(card, {
      rotationX: 0,
      rotationY: 0,
      y: 0,
      scale: 1,
      duration: 0.34,
      ease: "power2.out",
      overwrite: "auto",
      clearProps: "transform"
    });
  }, true);
}

function runIntroMotion() {
  if (!canAnimate()) return;
  const tl = gsap.timeline({ defaults: { duration: 0.36, ease: "power2.out" } });
  tl.from(".header", { autoAlpha: 0, y: -10, clearProps: "transform,opacity,visibility" })
    .from(".config-panel", { autoAlpha: 0, x: -16, clearProps: "transform,opacity,visibility" }, "<0.05")
    .from(".results-header", { autoAlpha: 0, y: -8, clearProps: "transform,opacity,visibility" }, "<0.04")
    .from(".results-panel", { autoAlpha: 0, y: 10, clearProps: "transform,opacity,visibility" }, "<0.08");
}



// Constants

const SIZE_MAP = { "1:1": "1024x1024", "3:4": "1024x1360", "4:3": "1360x1024", "9:16": "1024x1792", "16:9": "1536x1024" };
const TYPE_ORDER = ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"];
const LS_KEY = "ai-image-tool-state";

const CURRENT_JOB_KEY = "ai-image-tool-current-job";
const STATE_STORAGE_KEY = "ai-image-tool-state-storage-v2";
const STORAGE_PAGE_SIZE = 24;
const RATIO_MAP = { "1:1": 1, "3:4": 3 / 4, "4:3": 4 / 3, "9:16": 9 / 16, "16:9": 16 / 9 };
const RATIO_TOLERANCE = 0.06;
const TARGET_COPY_LABELS = {
  ru: ["Название", "Описание", "Ключевые слова"],
  en: ["Product title", "Product description", "Search keywords"],
  th: ["Product title", "Product description", "Search keywords"],
  vi: ["Tên sản phẩm", "Mô tả sản phẩm", "Từ khóa tìm kiếm"],
  pt: ["Titulo do produto", "Descricao", "Palavras-chave"],
  es: ["Titulo del producto", "Descripcion", "Palabras clave"]
};

// Utility Functions

function esc(s) { const d = document.createElement("div"); d.textContent = s; return d.innerHTML; }

function getWindowStore() {
  return window.sessionStorage || window.localStorage;
}

function readWindowState(key) {
  try { return getWindowStore().getItem(key); } catch(e) { return null; }
}

function writeWindowState(key, value) {
  try { getWindowStore().setItem(key, value); } catch(e) {}
}

function removeWindowState(key) {
  try { getWindowStore().removeItem(key); } catch(e) {}
}

function getExpectedRatio(ratio) {
  return RATIO_MAP[ratio] || null;
}

function updateResultAspectRatio() {
  const ratio = $("#ratioSelect")?.value || "3:4";
  const aspect = String(ratio).includes(":") ? String(ratio).replace(":", " / ") : "3 / 4";
  document.documentElement.style.setProperty("--result-aspect-ratio", aspect);
  document.documentElement.style.setProperty("--result-aspect-ratio-value", String(getExpectedRatio(ratio) || 3 / 4));
}

function getSelectedRatioLabel(data) {
  return data?.ratio || $("#ratioSelect")?.value || "";
}

function ratioMismatch(width, height, ratio) {
  const expected = getExpectedRatio(ratio);
  if (!expected || !width || !height) return false;
  const actual = Number(width) / Number(height);
  return Math.abs(actual - expected) / expected > RATIO_TOLERANCE;
}

function humanizeFailure(errorText) {
  const raw = String(errorText || "未知错误");
  const lower = raw.toLowerCase();
  let reason = "生成失败";
  let advice = "建议先单独重试这张图；如果连续失败，缩短提示词或更换服务商。";

  if (lower.includes("timeout") || raw.includes("超时") || raw.includes("轮询超时")) {
    reason = "生成超时";
    advice = "通常是服务商排队或任务卡住，建议重试该图，仍失败时更换服务商。";
  } else if (raw.includes("上传失败") || lower.includes("upload")) {
    reason = "参考图上传失败";
    advice = "建议压缩或更换参考图后重试，避免使用过大的图片。";
  } else if (lower.includes("401") || lower.includes("403") || lower.includes("api key") || raw.includes("密钥")) {
    reason = "接口鉴权失败";
    advice = "请检查对应服务商 API Key 或额度后再重新生成。";
  } else if (lower.includes("429") || raw.includes("频率") || raw.includes("限流") || raw.includes("额度")) {
    reason = "接口限流或额度不足";
    advice = "建议稍等几分钟重试，或切换到另一个服务商。";
  } else if (lower.includes("submit") || raw.includes("提交失败") || raw.includes("无 task_id")) {
    reason = "任务提交失败";
    advice = "建议检查服务商配置，也可以减少参考图数量后重试。";
  } else if (raw.includes("未提取到图片") || raw.includes("missing result")) {
    reason = "服务商没有返回图片";
    advice = "建议重试该图；若再次出现，换一个更明确的提示词或服务商。";
  } else if (raw.includes("服务重启")) {
    reason = "任务被中断";
    advice = "服务重启时这张图没有完成，建议重新生成该图。";
  }

  return { reason, advice, detail: raw };
}

function renderFailureCard(result, label, index = null) {
  const info = humanizeFailure(result?.error);
  const safeIndex = index === null || index === undefined ? "" : esc(String(index));
  return `
    <div class="result-error">
      <span class="err-icon">!</span>
      <span class="err-title">${esc(info.reason)}</span>
      <span class="err-advice">${esc(info.advice)}</span>
      <span class="err-detail" title="${esc(info.detail)}">${esc(info.detail)}</span>
      <button class="btn btn-xs btn-outline result-error-retry" data-index="${safeIndex}" data-action="regenerate" type="button">重新生成</button>
    </div>
    <div class="result-label">${label}</div>
    <div class="result-actions-inline">
      <button class="btn btn-xs btn-outline" data-index="${safeIndex}" data-action="regenerate">重新生成</button>
    </div>`;
}

function bindRatioCheck(card, result, ratio) {
  const img = card.querySelector("img");
  if (!img || !ratio) return;

  const apply = () => {
    const width = result?.width || img.naturalWidth;
    const height = result?.height || img.naturalHeight;
    if (!width || !height) return;
    const mismatch = ratioMismatch(width, height, ratio);
    card.dataset.ratioChecked = "1";
    card.dataset.ratioMismatch = mismatch ? "1" : "0";
    card.classList.toggle("result-card-ratio-warning", mismatch);

    let note = card.querySelector(".ratio-warning");
    if (mismatch && !note) {
      note = document.createElement("div");
      note.className = "ratio-warning";
      card.insertBefore(note, card.querySelector(".result-actions-inline"));
    }
    if (note) {
      note.textContent = mismatch ? `比例可能不符：${width}x${height}，当前选择 ${ratio}` : "";
      if (!mismatch) note.remove();
    }
    updateLaunchCheck(latestResultsData);
  };

  if (img.complete) apply();
  else img.addEventListener("load", apply, { once: true });
}

function updateLaunchCheck(data) {
  if (!data) return;
  latestResultsData = data;
  const results = data.results || [];
  const total = Number(data.total) || Math.max(getImageCount(), results.length);
  const successCount = results.filter(r => r && r.success).length;
  const failedCount = results.filter(r => r && !r.success).length;
  const settledCount = results.filter(Boolean).length;
  const missingCount = Math.max(total - settledCount, 0);
  const ratio = getSelectedRatioLabel(data);
  const mismatchCount = Array.from($$(".result-card[data-ratio-mismatch='1']")).length;

  const checks = [];
  if (missingCount > 0) {
    checks.push(`数量未齐：还差 ${missingCount} 张`);
  } else if (successCount < total) {
    checks.push(`可用数量不足：成功 ${successCount}/${total} 张`);
  } else {
    checks.push(`数量完整：${successCount}/${total} 张可用`);
  }
  checks.push(failedCount === 0 ? "无失败图" : `${failedCount} 张失败，建议按卡片重试`);
  if (ratio) {
    checks.push(mismatchCount === 0 ? `比例检查通过：${ratio}` : `${mismatchCount} 张比例可能不符合 ${ratio}`);
  }

  const status = $("#resultsStatus");
  if (status) {
    status.textContent = `最小上架检查：${checks.join("；")}`;
    status.classList.toggle("status-warning", failedCount > 0 || missingCount > 0 || mismatchCount > 0);
  }
  renderQualityCheckPanel(data);
}

function getFilledPrompts() {
  return Array.from($$("#promptsGrid textarea")).map(el => el.value.trim()).filter(Boolean);
}

function normalizeCheckText(value) {
  if (Array.isArray(value)) return value.map(normalizeCheckText).join(" ");
  if (value && typeof value === "object") return Object.values(value).map(normalizeCheckText).join(" ");
  return String(value || "").trim();
}

function resultMetric(data) {
  const results = data?.results || [];
  const total = Number(data?.total) || Math.max(getImageCount(), results.length);
  const settledCount = results.filter(Boolean).length;
  const successCount = results.filter(r => r && r.success).length;
  const failedCount = results.filter(r => r && !r.success).length;
  return {
    results,
    total,
    successCount,
    failedCount,
    settledCount,
    missingCount: Math.max(total - settledCount, 0),
    mismatchCount: Array.from($$(".result-card[data-ratio-mismatch='1']")).length
  };
}

function qualityState(ok, warnText, okText) {
  return { status: ok ? "ok" : "warn", text: ok ? okText : warnText };
}

function typeCoverageState() {
  if (isFreeMode()) {
    return { status: "ok", text: "自由创作：按 Prompt 生成" };
  } else if (currentMode === "detail") {
    if (isPlanningWorkflow()) {
      return { status: "ok", text: "详情页上下分段已覆盖" };
    }
    return { status: "ok", text: "详情页模式：按长图验收" };
  }
  const counts = getTypeCounts();
  const planText = normalizeCheckText(getActiveDesignPlan()).toLowerCase();
  const promptsText = getFilledPrompts().join(" ").toLowerCase();
  const source = `${planText} ${promptsText}`;
  const expected = [
    { key: "主图", aliases: ["主图", "main image", "hero"] },
    { key: "卖点图", aliases: ["卖点", "selling point", "benefit"] },
    { key: "场景图", aliases: ["场景", "lifestyle", "scene"] }
  ];
  const missing = expected.filter(item => {
    if (counts[item.key] > 0) return false;
    return !item.aliases.some(alias => source.includes(alias.toLowerCase()));
  }).map(item => item.key);
  return missing.length
    ? { status: "warn", text: `缺少 ${missing.join("、")} 覆盖` }
    : { status: "ok", text: "主图/卖点图/场景图有覆盖" };
}

function languageConsistencyState() {
  const langLabel = $("#countrySelect")?.selectedOptions?.[0]?.dataset?.lang || "";
  const langCode = $("#countrySelect")?.selectedOptions?.[0]?.dataset?.langCode || "";
  if (!$("#textToggle")?.checked) return { status: "muted", text: "无图中文字，语言风险较低" };
  if (!langLabel && !langCode) return { status: "muted", text: "未识别目标语言，建议人工复核图中文字" };
  const promptText = getFilledPrompts().join(" ").toLowerCase();
  const hint = `${langLabel} ${langCode}`.trim();
  const explicit = promptText.includes(langCode.toLowerCase()) || (langLabel && promptText.includes(langLabel.toLowerCase()));
  return explicit
    ? { status: "ok", text: `提示词包含目标语言：${hint}` }
    : { status: "warn", text: `需人工确认图中文字符合 ${hint}` };
}

function designPlanCompletenessState() {
  const plan = getActiveDesignPlan();
  if (!plan) return { status: "warn", text: "design_plan 未生成" };
  const images = getPlanImages(plan);
  const hasSpecs = !!normalizeCheckText(plan.design_specs || plan.overall_spec || plan.visual_spec || plan.style_guide);
  const imageFieldsOk = images.length > 0 && images.every(img =>
    normalizeCheckText(img.image_type || img.type) &&
    normalizeCheckText(img.design_content || img.primary_message || img.main_message || img.message)
  );
  const requiredOk = hasSpecs && imageFieldsOk;
  return requiredOk
    ? { status: "ok", text: "design_plan 关键字段完整" }
    : { status: "warn", text: "design_plan 缺少整体规范或图片职责字段" };
}

function getCopyCheckState() {
  const exposed = window.copyCheckState || window.latestCopyCheckState || window.copyCheckResult || window.latestCopyCheckResult;
  const warnings = window.copyCheckWarnings || window.latestCopyCheckWarnings || exposed?.warnings || exposed?.issues;
  if (Array.isArray(warnings)) {
    return warnings.length
      ? { status: "warn", text: `${warnings.length} 条 copy-check 警告` }
      : { status: "ok", text: "copy-check 未发现警告" };
  }
  const domWarnings = Array.from(document.querySelectorAll("[data-copy-check-warning], .copy-check-warning, .copy-warning"))
    .map(el => el.textContent.trim())
    .filter(Boolean);
  if (domWarnings.length) return { status: "warn", text: `${domWarnings.length} 条 copy-check 警告` };
  return { status: "muted", text: "copy-check 状态未接入，按人工复核" };
}

function renderQualityRows(rows) {
  return rows.map(row => `
    <div class="quality-check-row quality-check-${row.status}">
      <span class="quality-check-dot"></span>
      <span>${esc(row.label)}</span>
      <em>${esc(row.text)}</em>
    </div>
  `).join("");
}

function renderQualityCheckPanel(data = latestResultsData) {
  const panel = $("#qualityCheckPanel");
  if (!panel) return;
  if (!data) {
    panel.style.display = "none";
    panel.innerHTML = "";
    return;
  }
  const metric = resultMetric(data);
  const ratio = getSelectedRatioLabel(data);
  const prompts = getFilledPrompts();
  const isProfessional = isProfessionalWorkflow();
  const isSpu = isSpuWorkflow();
  const isPlanning = isPlanningWorkflow();
  const baseRows = [
    {
      label: "比例检查",
      ...qualityState(metric.mismatchCount === 0, `${metric.mismatchCount} 张比例可能不符 ${ratio || "当前比例"}`, ratio ? `符合 ${ratio} 或等待图片尺寸` : "未选择比例")
    },
    {
      label: "数量完整",
      ...qualityState(metric.missingCount === 0 && metric.successCount >= metric.total, `成功 ${metric.successCount}/${metric.total}，未完成 ${metric.missingCount}`, `成功 ${metric.successCount}/${metric.total}`)
    },
    { label: "语言一致性", ...languageConsistencyState() },
    { label: "图型覆盖", ...typeCoverageState() },
    {
      label: "失败图",
      ...qualityState(metric.failedCount === 0, `${metric.failedCount} 张失败，需要重试或替换`, "未发现失败图")
    }
  ];
  const professionalRows = isPlanning ? [
    {
      label: "设计方案",
      ...qualityState(!!getActiveDesignPlan(), "设计方案未生成", "设计方案已生成")
    },
    {
      label: "Prompts 匹配",
      ...qualityState(prompts.length === metric.total, `提示词 ${prompts.length}/${metric.total}`, `提示词 ${prompts.length}/${metric.total}`)
    },
    { label: "字段完整", ...designPlanCompletenessState() },
    ...(isSpu ? [{
      label: "SKU 分组",
      ...qualityState(latestSpuPromptGroups.length > 0, "未生成 SKU 分组", `${latestSpuPromptGroups.length} 个 SKU 分组`)
    }] : []),
    { label: "Copy-check", ...getCopyCheckState() }
  ] : [];
  const warnCount = baseRows.concat(professionalRows).filter(row => row.status === "warn").length;
  panel.style.display = "block";
  panel.innerHTML = `
    <div class="quality-check-head">
      <div>
        <strong>${isPlanning ? `${getWorkflowLabel()}模式验收` : "质量检查"}</strong>
        <span>${warnCount ? `${warnCount} 项需复核` : "当前检查通过"}</span>
      </div>
      <small>${getWorkflowLabel()}模式</small>
    </div>
    <div class="quality-check-list">${renderQualityRows(baseRows)}</div>
    ${professionalRows.length ? `<div class="quality-check-subtitle">${getWorkflowLabel()} checklist</div><div class="quality-check-list">${renderQualityRows(professionalRows)}</div>` : ""}
  `;
}

function formatBytes(bytes) {
  const n = Number(bytes) || 0;
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(1)} GB`;
}

function formatTime(ts) {
  if (!ts) return "-";
  const date = typeof ts === "number" || /^\d+$/.test(String(ts))
    ? new Date(Number(ts) * 1000)
    : new Date(ts);
  return Number.isNaN(date.getTime()) ? "-" : date.toLocaleString();
}

function isProfessionalWorkflow() {
  return promptWorkflow === "professional";
}

function isSpuWorkflow() {
  return promptWorkflow === "spu";
}

function isFreeMode() {
  return currentMode === "free";
}

// Free creation is intentionally isolated from the commerce form. The
// commerce fields may still contain a previous product when the mode changes;
// never let those hidden values leak into a free-creation request or history.
function clearFreeModeCommerceContext() {
  if (!isFreeMode()) return;
  ["#productName", "#extraInfo", "#listingTargetKeywords"].forEach(sel => {
    const el = $(sel);
    if (el) el.value = "";
  });
}

function setFreeModeVisibility() {
  // Free-mode CSS hides commerce panels without overwriting workflow visibility.
  const freePanel = $("#freeCreationPanel");
  if (freePanel) freePanel.style.setProperty("display", isFreeMode() ? "grid" : "none", "important");
  if (isFreeMode()) {
    const typeCounts = $("#typeCounts");
    if (typeCounts) typeCounts.style.setProperty("display", "none", "important");
  }
}

function isPlanningWorkflow() {
  return isProfessionalWorkflow() || isSpuWorkflow();
}

function getWorkflowLabel(workflow = promptWorkflow) {
  if (workflow === "spu") return "SPU";
  if (workflow === "professional") return "专业";
  return "快速";
}

function getActiveDesignPlan() {
  return isSpuWorkflow() ? latestSpuDesignPlan : latestProfessionalDesignPlan;
}

function setActiveDesignPlan(plan) {
  if (isSpuWorkflow()) latestSpuDesignPlan = plan || null;
  else latestProfessionalDesignPlan = plan || null;
}

function getGenerateText() {
  if (isFreeMode()) return "自由生成";
  if (isPlanningWorkflow()) {
    if (!getActiveDesignPlan()) return isSpuWorkflow() ? "分析SPU" : "分析产品";
    return currentMode === "detail" ? "生成详情页长图" : "生成图片";
  }
  return currentMode === "set" ? "一键生成套图" : "生成详情页长图";
}

function setGenerateButtons(disabled, text) {
  ["#generateBtn"].forEach(sel => {
    const btn = $(sel);
    if (!btn) return;
    btn.disabled = disabled;
    btn.textContent = text;
    btn.classList.toggle("is-busy", !!disabled && !!text && text !== getGenerateText());
  });
}

function getImageCount() {
  if (isFreeMode()) {
    const input = $("#freeImageCount");
    const value = Math.min(Math.max(parseInt(input?.value, 10) || 1, 1), MAX_IMAGE_COUNT);
    if (input && String(value) !== input.value) input.value = value;
    return value;
  }
  const v = parseInt($("#imageCount").value, 10) || 1;
  const value = Math.min(Math.max(1, v), MAX_IMAGE_COUNT);
  const input = $("#imageCount");
  if (input && String(value) !== input.value) input.value = value;
  return value;
}

function getTypeCountInputs() {
  return Array.from($$("#typeCounts .type-count-input"));
}

function getTypeCountKeepValue(input) {
  return input?.dataset.type === "主图" ? 1 : 0;
}

function canIncreaseTypeCount(type) {
  const input = getTypeCountInputs().find(inp => inp.dataset.type === type);
  return !!input && getTypeCountTotal() < MAX_IMAGE_COUNT;
}

function getTypeCounts() {
  const counts = {};
  getTypeCountInputs().forEach(inp => {
    counts[inp.dataset.type] = parseInt(inp.value) || 0;
  });
  return counts;
}

function getTypeCountTotal(counts = getTypeCounts()) {
  return Object.values(counts).reduce((sum, value) => sum + (parseInt(value) || 0), 0);
}

function parseSpuSkus() {
  const lines = getSpuSkuNameLines();
  const count = getSpuSkuCount();
  return Array.from({ length: count }, (_, index) => {
    const label = lines[index] || `SKU ${index + 1}`;
    return {
      sku_id: `sku_${index + 1}`,
      sku_label: label,
      sku_delta: label
    };
  });
}

function getSpuSkuNameLines() {
  const inputs = Array.from($$("#spuSkuUploadGrid .spu-sku-label-input"));
  const inputLines = inputs
    .map(input => input.value.trim());
  const raw = ($("#spuSkuInput")?.value || "").trim();
  const legacyLines = raw ? raw.split(/\r?\n/)
    .map(line => line.trim())
    .filter(Boolean)
    : [];
  if (document.activeElement === $("#spuSkuInput") && legacyLines.length) return legacyLines;
  return inputLines.length ? inputLines : legacyLines;
}

function getSpuSkuCount() {
  const input = $("#spuSkuCountInput");
  const raw = parseInt(input?.value, 10);
  if (Number.isFinite(raw) && raw > 0) return Math.min(Math.max(raw, 1), 12);
  const legacyCount = getSpuSkuNameLines().length;
  return Math.min(Math.max(legacyCount || 2, 1), 12);
}

function getSpuId() {
  const entered = ($("#spuIdInput")?.value || "").trim();
  if (entered) return entered;
  const product = ($("#productName")?.value || "").trim().replace(/\s+/g, "_").slice(0, 32);
  return `spu_auto_${product || "product"}_${getSpuSkuCount()}sku_${autoSpuIdSeed}`;
}

function getSpuSkuImageGroups() {
  const skus = parseSpuSkus();
  return skus.map((sku, index) => {
    const group = spuSkuImageGroups[index] || { images: [] };
    const images = Array.isArray(group.images) ? group.images : [];
    return {
      ...sku,
      base64_list: images.map(img => img.base64).filter(Boolean),
      image_names: images.map(img => img.name || "").filter(Boolean),
      image_count: images.filter(img => img.base64).length
    };
  });
}

function getSpuSkuReferenceImages() {
  return getSpuSkuImageGroups().flatMap(group => group.base64_list || []);
}

function hasReadySpuSkuImageInput() {
  return isSpuWorkflow() && getSpuSkuImageGroups()
    .some(group => (group.base64_list || []).length > 0);
}

function getSpuSkuImageSignature() {
  return getSpuSkuImageGroups().map(group => ({
    sku_id: group.sku_id,
    sku_label: group.sku_label,
    image_names: group.image_names || [],
    image_lengths: (group.base64_list || []).map(img => String(img || "").length)
  }));
}

function getActiveReferenceImages() {
  const baseImages = imageBase64List.filter(Boolean);
  const orderedBase = imageBase64 ? [imageBase64, ...baseImages] : baseImages;
  const all = isSpuWorkflow() ? orderedBase.concat(getSpuSkuReferenceImages()) : orderedBase;
  const seen = new Set();
  return all.filter(img => {
    if (!img || seen.has(img)) return false;
    seen.add(img);
    return true;
  });
}

function getActivePrimaryImage() {
  return imageBase64 || getActiveReferenceImages()[0] || null;
}

function getGenerationReferenceImages() {
  return isSpuWorkflow() ? imageBase64List.filter(Boolean) : getActiveReferenceImages();
}

function isPrimaryPublicReference() {
  return !!imageBase64;
}

function getSpuImageCountPerSku() {
  if (isProfessionalDetailMode()) return 2;
  return Math.max(getTypeCountTotal(), 1);
}

function updateSpuCountHint() {
  if (!isSpuWorkflow() || currentMode !== "set") return;
  const skuCount = getSpuSkuCount();
  $("#generateHint").textContent = skuCount
    ? `预计 3-8 分钟 · ${skuCount} 个 SKU × 每 SKU ${Math.max(getTypeCountTotal(), 1)} 张`
    : "请设置 SKU 数量后生成 SPU 视觉方案";
}

function getSpuPromptGroupsFromDom() {
  const groups = [];
  const textareas = Array.from($$("#promptsGrid textarea"));
  const skus = latestSpuSkus.length ? latestSpuSkus : parseSpuSkus();
  const perSku = skus.length ? Math.max(Math.floor(textareas.length / skus.length), 1) : textareas.length;
  skus.forEach((sku, skuIndex) => {
    const start = skuIndex * perSku;
    const count = Math.min(perSku, Math.max(textareas.length - start, 0));
    groups.push({
      sku_id: sku.sku_id || `sku_${skuIndex + 1}`,
      sku_label: sku.sku_label || `SKU ${skuIndex + 1}`,
      sku_delta: sku.sku_delta || sku.sku_label || "",
      prompt_start: start,
      prompt_count: count,
      prompt_indexes: Array.from({ length: count }, (_, i) => start + i)
    });
  });
  return groups;
}

function hasImageInput() {
  if (isFreeMode()) return true;
  return !!getActivePrimaryImage() || hasReadySpuSkuImageInput();
}

function ensurePrimaryImageSelected() {
  if (isFreeMode()) return true;
  if (!imageBase64 && !isSpuWorkflow()) {
    imageBase64 = imageBase64List.find(Boolean) || null;
  }
  return !!getActivePrimaryImage() || hasReadySpuSkuImageInput();
}

function missingImageInputText() {
  if (isFreeMode()) return "";
  return isSpuWorkflow() ? "请先上传产品图或至少一张 SKU 图。" : "请先上传产品图。";
}

function syncImageCountFromTypeCounts() {
  const total = getTypeCountTotal();
  $("#imageCount").value = Math.max(total, 1);
}

function normalizeTypeCountsToTarget(target) {
  target = Math.min(Math.max(parseInt(target) || 1, 1), MAX_IMAGE_COUNT);
  const inputs = getTypeCountInputs();
  if (!inputs.length) return;

  let total = inputs.reduce((sum, inp) => sum + (parseInt(inp.value) || 0), 0);
  if (total <= 0) {
    inputs[0].value = 1;
    total = 1;
  }

  if (total < target) {
    const preferred = inputs.find(inp => inp.dataset.type === "场景图")
      || inputs.find(inp => inp.dataset.type === "卖点图")
      || inputs[0];
    preferred.value = (parseInt(preferred.value) || 0) + (target - total);
  } else if (total > target) {
    let extra = total - target;
    for (const inp of inputs.slice().reverse()) {
      if (extra <= 0) break;
      const current = parseInt(inp.value) || 0;
      const keep = inp === inputs[0] ? 1 : 0;
      const removable = Math.max(current - keep, 0);
      const take = Math.min(removable, extra);
      inp.value = current - take;
      extra -= take;
    }
  }

  inputs.forEach(inp => { inp.max = target; });
}

function syncTypeCountUi() {
  const inputs = getTypeCountInputs();
  if (!inputs.length) return;
  let total = inputs.reduce((sum, inp) => sum + Math.max(parseInt(inp.value, 10) || 0, 0), 0);
  if (total > MAX_IMAGE_COUNT) {
    let excess = total - MAX_IMAGE_COUNT;
    for (const inp of inputs.slice().reverse()) {
      if (excess <= 0) break;
      const current = Math.max(parseInt(inp.value, 10) || 0, 0);
      const keep = getTypeCountKeepValue(inp);
      const removable = Math.max(current - keep, 0);
      const take = Math.min(removable, excess);
      inp.value = current - take;
      excess -= take;
    }
    total = inputs.reduce((sum, inp) => sum + Math.max(parseInt(inp.value, 10) || 0, 0), 0);
  }
  if (total <= 0) {
    inputs[0].value = 1;
    total = 1;
  }
  inputs.forEach(inp => {
    const item = inp.closest(".type-count-item");
    if (!item) return;
    const current = Math.max(parseInt(inp.value, 10) || 0, 0);
    inp.value = current;
    const valueEl = item.querySelector(".type-count-value");
    if (valueEl) valueEl.textContent = String(current);
    const minusBtn = item.querySelector('.type-count-btn[data-step="-1"]');
    const plusBtn = item.querySelector('.type-count-btn[data-step="1"]');
    const nextTotalIfMinus = total - current + Math.max(current - 1, 0);
    if (minusBtn) minusBtn.disabled = current <= 0 || nextTotalIfMinus < 1;
    if (plusBtn) plusBtn.disabled = total >= MAX_IMAGE_COUNT || !canIncreaseTypeCount(inp.dataset.type);
  });
}

function applyTypeCountChange() {
  syncImageCountFromTypeCounts();
  syncTypeCountUi();
  if (typeof syncQuickSetTemplateUi === "function") syncQuickSetTemplateUi();
  updateModeUI();
  saveState();
  updateProfessionalUploadCount();
  renderQualityCheckPanel();
  window.dispatchEvent(new CustomEvent("imageSlotsChanged"));
}

function setTypeCountValue(type, nextValue) {
  const input = getTypeCountInputs().find(inp => inp.dataset.type === type);
  if (!input) return;
  const current = Math.max(parseInt(input.value, 10) || 0, 0);
  const total = getTypeCountTotal();
  let next = Math.max(parseInt(nextValue, 10) || 0, 0);
  next = Math.min(next, current + Math.max(MAX_IMAGE_COUNT - total, 0));
  if (next === current) return;
  if (next > current) {
    input.value = next;
  } else {
    const minAllowed = Math.max(1 - (total - current), 0);
    input.value = Math.max(next, minAllowed);
  }
  applyTypeCountChange();
}

function isTypeCountPickerEnabled() {
  return currentMode === "set";
}

function openTypeCountPopover() {
  const panel = $("#typeCounts");
  const toggle = $("#countPickerToggle");
  if (!panel || !toggle || !isTypeCountPickerEnabled()) return;
  panel.hidden = false;
  panel.style.setProperty("display", "grid", "important");
  $("#countPicker")?.classList.add("is-open");
  toggle.setAttribute("aria-expanded", "true");
  syncTypeCountUi();
  if (typeof syncQuickSetTemplateUi === "function") syncQuickSetTemplateUi();
}

function closeTypeCountPopover() {
  const panel = $("#typeCounts");
  const toggle = $("#countPickerToggle");
  if (!panel || !toggle) return;
  panel.hidden = true;
  panel.style.setProperty("display", "none", "important");
  $("#countPicker")?.classList.remove("is-open");
  toggle.setAttribute("aria-expanded", "false");
}

function getPromptLabels() {
  if (isFreeMode()) {
    return Array.from({ length: getImageCount() }, (_, index) => `自由创作 ${index + 1}`);
  }
  const counts = getTypeCounts();
  const target = isPlanningWorkflow() && currentMode === "set"
    ? getProfessionalImageCount()
    : getImageCount();

  if (isProfessionalDetailMode()) {
    return ["详情页上半段", "详情页下半段"];
  }

  if (isSpuWorkflow() && (latestSpuPromptGroups.length || parseSpuSkus().length)) {
    const baseLabels = [];
    TYPE_ORDER.forEach(t => {
      const c = counts[t] || 0;
      for (let i = 1; i <= c; i++) baseLabels.push(c === 1 ? t : `${t}${i}`);
    });
    while (baseLabels.length < Math.max(getSpuImageCountPerSku(), 1)) {
      baseLabels.push(`图${baseLabels.length + 1}`);
    }
    const groups = latestSpuPromptGroups.length
      ? latestSpuPromptGroups
      : parseSpuSkus().map((sku, index) => ({
          sku_id: sku.sku_id || `sku_${index + 1}`,
          sku_label: sku.sku_label || `SKU ${index + 1}`,
          prompt_count: baseLabels.length
        }));
    return groups.flatMap(group => {
      const skuLabel = group.sku_label || group.sku_id || "SKU";
      const count = group.prompt_count || baseLabels.length;
      return Array.from({ length: count }, (_, i) => `${skuLabel} · ${baseLabels[i] || `图${i + 1}`}`);
    });
  }

  if (currentMode === "detail") {
    return ["详情页长图"];
  }

  const labels = [];
  TYPE_ORDER.forEach(t => {
    const c = counts[t] || 0;
    for (let i = 1; i <= c; i++) {
      labels.push(c === 1 ? t : `${t}${i}`);
    }
  });

  while (labels.length < target) {
    labels.push(`图${labels.length + 1}`);
  }

  return labels.slice(0, target);
}

function normalizeDownloadTypeName(typeName) {
  const raw = String(typeName || "").trim();
  const map = {
    main: "主图",
    selling_point: "卖点",
    sellingPoint: "卖点",
    scene: "场景图",
    size: "尺寸图",
    info: "信息图",
    compare: "对比图",
    accessories: "配件清单图",
    detail: "详情图",
    "主图": "主图",
    "卖点": "卖点",
    "卖点图": "卖点",
    "场景": "场景图",
    "场景图": "场景图",
    "尺寸": "尺寸图",
    "尺寸图": "尺寸图",
    "信息": "信息图",
    "信息图": "信息图",
    "对比": "对比图",
    "对比图": "对比图",
    "配件清单": "配件清单图",
    "配件清单图": "配件清单图",
    "详情图": "详情图",
    "详情页长图": "详情页长图",
  };
  if (map[raw]) return map[raw];
  const compact = raw.replace(/\d+$/, "").trim();
  return map[compact] || compact || "图片";
}

function buildDownloadSlotTypes() {
  if (isFreeMode()) return Array.from({ length: getImageCount() }, () => "自由创作");
  if (isProfessionalDetailMode()) return ["详情页上半段", "详情页下半段"];
  if (currentMode === "detail") return ["详情页长图"];

  const planImages = getPlanImages(getActiveDesignPlan());
  if (isPlanningWorkflow() && planImages.length) {
    return planImages.map(img => normalizeDownloadTypeName(img.image_type || img.type || img.title));
  }

  const counts = getTypeCounts();
  const types = [];
  TYPE_ORDER.forEach(type => {
    const count = counts[type] || 0;
    for (let i = 0; i < count; i++) types.push(normalizeDownloadTypeName(type));
  });
  const target = isPlanningWorkflow() ? getProfessionalImageCount() : getImageCount();
  while (types.length < target) types.push(`图片${types.length + 1}`);
  return types.slice(0, target);
}

function buildDownloadNameInfos(total) {
  const slotTypes = buildDownloadSlotTypes();
  if (isSpuWorkflow()) {
    const skus = latestSpuSkus.length ? latestSpuSkus : parseSpuSkus();
    const groups = latestSpuPromptGroups.length ? latestSpuPromptGroups : getSpuPromptGroupsFromDom();
    const nameByIndex = new Map();
    groups.forEach((group, groupIndex) => {
      const sku = skus[groupIndex] || {};
      const rawSkuLabel = String(group.sku_label || sku.sku_label || "").trim();
      const rawSkuId = String(group.sku_id || sku.sku_id || "").trim();
      const isAutoSkuLabel = /^SKU\s+\d+$/i.test(rawSkuLabel);
      const skuLabel = rawSkuLabel && !isAutoSkuLabel
        ? rawSkuLabel
        : (rawSkuId && !/^sku_\d+$/i.test(rawSkuId) ? rawSkuId : `SKU${groupIndex + 1}`);
      const indexes = Array.isArray(group.prompt_indexes) && group.prompt_indexes.length
        ? group.prompt_indexes
        : Array.from({ length: group.prompt_count || slotTypes.length }, (_, i) => Number(group.prompt_start || 0) + i);
      const perTypeCounts = {};
      indexes.forEach((promptIndex, slotIndex) => {
        const typeName = normalizeDownloadTypeName(slotTypes[slotIndex] || `图片${slotIndex + 1}`);
        perTypeCounts[typeName] = (perTypeCounts[typeName] || 0) + 1;
        nameByIndex.set(Number(promptIndex), {
          skuLabel,
          typeName,
          ordinal: perTypeCounts[typeName],
        });
      });
    });
    return Array.from({ length: total }, (_, index) => nameByIndex.get(index) || {
      skuLabel: `SKU${Math.floor(index / Math.max(slotTypes.length, 1)) + 1}`,
      typeName: normalizeDownloadTypeName(slotTypes[index % Math.max(slotTypes.length, 1)] || "图片"),
      ordinal: 1,
    });
  }

  const perTypeCounts = {};
  return Array.from({ length: total }, (_, index) => {
    const typeName = normalizeDownloadTypeName(slotTypes[index] || `图片${index + 1}`);
    perTypeCounts[typeName] = (perTypeCounts[typeName] || 0) + 1;
    return { typeName, ordinal: perTypeCounts[typeName] };
  });
}

function getDownloadBaseName(index, label = "") {
  const total = latestResultsData?.total || latestResultsData?.results?.length || getPromptLabels().length || getImageCount();
  const info = buildDownloadNameInfos(Math.max(total, index + 1))[index];
  if (!info) return safeDownloadName(label || `图片_${index + 1}`);
  if (info.skuLabel) {
    return safeDownloadName(`${info.skuLabel}_${info.typeName}_${info.ordinal || 1}`);
  }
  return safeDownloadName(`${info.typeName}_${info.ordinal || 1}`);
}

function isProfessionalDetailMode() {
  return isPlanningWorkflow() && currentMode === "detail";
}

function getProfessionalImageCount() {
  if (isProfessionalDetailMode()) return 2;
  return Math.max(getTypeCountTotal(), 1);
}

function getProfessionalTypeCounts() {
  return isProfessionalDetailMode() ? { "详情图": 2 } : getTypeCounts();
}

function _getCountryLang() {
  if (isFreeMode()) {
    return { platform: "", platformLabel: "", country: "", lang: "", countryLabel: "", langLabel: "" };
  }
  const platform = $("#platformSelect").value;
  const platformLabel = $("#platformSelect").selectedOptions[0]?.textContent || platform;
  const cfg = platformConfig[platform];
  const country = $("#countrySelect").value;
  const countryOpt = $("#countrySelect").selectedOptions[0];
  const countryLabel = countryOpt?.textContent || "";
  const langLabel = countryOpt?.dataset.lang || "";
  const lang = countryOpt?.dataset.langCode || "";
  return { platform, platformLabel, country, lang, countryLabel, langLabel };
}

function getEffectiveProductName() {
  return isFreeMode() ? "" : ($("#productName")?.value.trim() || "");
}

function buildAnalysisBody() {
  const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
  const referenceImages = getActiveReferenceImages();
  return {
    base64: getActivePrimaryImage(),
    base64_list: referenceImages,
    platform, platformLabel, country, lang, countryLabel, langLabel,
    analyzer: $("#analyzerSelect").value,
    analyzer_model: $("#analyzerModelSelect").value,
    ratio: $("#ratioSelect").value,
    mode: currentMode,
    text_enabled: $("#textToggle").checked,
    product_name: getEffectiveProductName(),
    image_count: getImageCount(),
    type_counts: getTypeCounts(),
    extra_info: $("#extraInfo").value.trim(),
    listing_keywords: $("#listingTargetKeywords").value.trim(),
    keywords_in_prompts: Boolean($("#keywordsInPromptsToggle")?.checked ?? true),
    generate_listing: Boolean($("#generateListingToggle")?.checked ?? false),
    custom_template: getCustomTemplate()
  };
}

function buildProfessionalPromptBody(designPlan) {
  const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
  const ratio = isProfessionalDetailMode() ? "9:16" : $("#ratioSelect").value;
  return {
    design_plan: designPlan,
    ratio,
    size: SIZE_MAP[ratio] || "1024x1360",
    platform,
    platformLabel,
    country,
    countryLabel,
    lang,
    langLabel,
    mode: currentMode,
    product_name: getEffectiveProductName(),
    image_count: getProfessionalImageCount(),
    type_counts: getProfessionalTypeCounts(),
    text_enabled: $("#textToggle").checked,
    extra_info: $("#extraInfo").value.trim()
  };
}

function buildSpuPromptBody(designPlan) {
  return {
    ...buildProfessionalPromptBody(designPlan),
    spu_id: getSpuId(),
    skus: parseSpuSkus(),
    sku_images: getSpuSkuImageGroups()
  };
}

function buildProfessionalDesignPlanBody() {
  const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
  const ratio = isProfessionalDetailMode() ? "9:16" : $("#ratioSelect").value;
  const referenceImages = getActiveReferenceImages();
  return {
    base64: getActivePrimaryImage(),
    base64_list: referenceImages,
    platform,
    platformLabel,
    country,
    countryLabel,
    lang,
    langLabel,
    analyzer: $("#analyzerSelect").value,
    analyzer_model: $("#analyzerModelSelect").value,
    ratio,
    mode: currentMode,
    text_enabled: $("#textToggle").checked,
    product_name: getEffectiveProductName(),
    image_count: getProfessionalImageCount(),
    type_counts: getProfessionalTypeCounts(),
    extra_info: $("#extraInfo").value.trim()
  };
}

function buildSpuDesignPlanBody() {
  return {
    ...buildProfessionalDesignPlanBody(),
    spu_id: getSpuId(),
    skus: parseSpuSkus(),
    sku_images: getSpuSkuImageGroups(),
    sku_image_policy: "uploaded_images_are_spu_level_references_unless_explicitly_grouped",
    sku_reference_note: "全局上传图作为 SPU 公共结构与风格参考；SKU 上传区图片归属对应 SKU。未分组图片不能自动断定属于某个 SKU。"
  };
}

function ensureProfessionalPlanPanelPlacement() {
  const panel = $("#professionalPlanPanel");
  const mount = $("#professionalPlanMount");
  if (panel && mount && panel.parentElement !== mount) {
    mount.appendChild(panel);
  }
}

function updateProfessionalResultsChrome(stage) {
  const title = $(".results-title");
  if (!title) return;
  if (!isPlanningWorkflow()) {
    title.textContent = "\u751f\u6210\u7ed3\u679c";
    return;
  }
  title.textContent = stage === "plan" ? "\u8bbe\u8ba1\u89c4\u5212\u9884\u89c8" : "\u751f\u6210\u7ed3\u679c";
}

function setProfessionalStage(stage) {
  const order = ["input", "analyzing", "plan", "generating", "done"];
  const current = order.includes(stage) ? stage : "input";
  const currentIndex = order.indexOf(current);
  const previous = document.body.dataset.professionalStage || "";
  document.body.dataset.professionalStage = current;
  if (previous && previous !== current) {
    document.body.classList.remove("professional-stage-transition");
    void document.body.offsetWidth;
    document.body.classList.add("professional-stage-transition");
    window.setTimeout(() => document.body.classList.remove("professional-stage-transition"), 700);
  }
  $$("#professionalStageChips .professional-stage-chip, #professionalTopSteps .professional-top-step").forEach(step => {
    const stepIndex = order.indexOf(step.dataset.stage);
    step.classList.toggle("active", step.dataset.stage === current);
    step.classList.toggle("done", stepIndex >= 0 && stepIndex < currentIndex);
  });
  ensureProfessionalPlanPanelPlacement();
  updateProfessionalResultsChrome(current);
  const planPanel = $("#professionalPlanPanel");
  if (planPanel) {
    planPanel.style.display = isPlanningWorkflow() && current === "plan" && getActiveDesignPlan() ? "block" : "none";
  }
  if (isPlanningWorkflow() && !["generating", "done"].includes(current)) {
    renderProfessionalResultsEmpty(current);
  }
}

function getProfessionalStageFromState() {
  const hasUpload = hasImageInput();
  const hasPrompt = Array.from($$("#promptsGrid textarea")).some(el => el.value.trim());
  const progressVisible = $("#progressBar") && $("#progressBar").style.display !== "none";
  const activePlan = getActiveDesignPlan();
  if (!hasUpload && !activePlan && !hasPrompt) return "input";
  if (currentJobId && progressVisible) return "generating";
  if (latestResultsWorkflow === promptWorkflow && latestResultsData && (latestResultsData.results || []).some(r => r && r.success)) return "done";
  if (activePlan) return "plan";
  return "input";
}

function updateProfessionalUploadCount() {
  const el = $("#professionalUploadCount");
  if (!el) return;
  const uploaded = getActiveReferenceImages().length || (getActivePrimaryImage() ? 1 : 0);
  el.textContent = `${uploaded}/${Math.max(getImageCount(), uploaded || 1)}`;
}

function setProfessionalModeShell() {
  const isProfessional = isProfessionalWorkflow();
  const isSpu = isSpuWorkflow();
  const isPlanning = isPlanningWorkflow();
  document.body.classList.toggle("professional-mode-active", isPlanning);
  document.body.classList.toggle("spu-mode-active", isSpu);
  if (isPlanning) ensureProfessionalPlanPanelPlacement();
  const panel = $("#professionalWorkflowPanel");
  if (panel) panel.style.display = isProfessional ? "block" : "none";
  const spuPanel = $("#spuWorkflowPanel");
  if (spuPanel) spuPanel.style.display = isSpu ? "block" : "none";
  const hero = $("#professionalHeroPanel");
  if (hero) hero.style.display = isPlanning ? "block" : "none";
  if (isPlanning) {
    setProfessionalStage(getProfessionalStageFromState());
  } else {
    updateProfessionalResultsChrome("done");
  }
  const writeBtn = $("#professionalAiWriteBtn");
  if (writeBtn) writeBtn.style.display = isPlanning ? "inline-flex" : "none";
  updateProfessionalUploadCount();
  updatePromptQualityHint();
  renderQualityCheckPanel();
}

function getPlanImages(plan) {
  if (Array.isArray(plan?.images)) return plan.images;
  if (Array.isArray(plan?.image_plans)) return plan.image_plans;
  if (Array.isArray(plan?.items)) return plan.items;
  return [];
}

function valueOrFallback(value, fallback = "未填写") {
  if (Array.isArray(value)) {
    const text = value.map(v => String(v || "").trim()).filter(Boolean).join("；");
    return text || fallback;
  }
  if (value && typeof value === "object") {
    const text = Object.values(value).map(v => String(v || "").trim()).filter(Boolean).join("；");
    return text || fallback;
  }
  const text = String(value || "").trim();
  return text || fallback;
}

function getSpuPreviewSkus() {
  if (!isSpuWorkflow()) return [];
  return latestSpuSkus.length ? latestSpuSkus : parseSpuSkus();
}

function spuPromptMetaForSlot(sku, skuIndex, slotIndex, slotCount) {
  const groups = latestSpuPromptGroups || [];
  const skuId = sku?.sku_id || `sku_${skuIndex + 1}`;
  const group = groups.find(item => item && item.sku_id === skuId) || groups[skuIndex] || null;
  if (group) {
    const indexes = Array.isArray(group.prompt_indexes) ? group.prompt_indexes : [];
    const fallbackStart = Number(group.prompt_start || 0);
    const promptIndex = Number.isFinite(Number(indexes[slotIndex]))
      ? Number(indexes[slotIndex])
      : fallbackStart + slotIndex;
    const promptText = Array.isArray(group.prompts) ? (group.prompts[slotIndex] || "") : "";
    return { promptIndex, promptText, ready: !!promptText || indexes.length > 0 };
  }
  return {
    promptIndex: skuIndex * Math.max(slotCount, 1) + slotIndex,
    promptText: "",
    ready: false
  };
}

function renderSpuSlotSkuRows(slotIndex, slotCount) {
  const skus = getSpuPreviewSkus();
  if (!skus.length) return "";
  const rows = skus.map((sku, skuIndex) => {
    const meta = spuPromptMetaForSlot(sku, skuIndex, slotIndex, slotCount);
    const label = valueOrFallback(sku.sku_label || sku.sku_id, `SKU ${skuIndex + 1}`);
    const delta = valueOrFallback(sku.sku_delta || sku.attributes, "未填写 SKU 差异");
    const excerpt = meta.promptText ? meta.promptText.replace(/\s+/g, " ").slice(0, 180) : "";
    return `
      <div class="spu-slot-sku-row">
        <div class="spu-slot-sku-head">
          <strong>${esc(label)}</strong>
          <em>${meta.ready ? `prompt #${meta.promptIndex + 1}` : `待生成 #${meta.promptIndex + 1}`}</em>
        </div>
        <div class="spu-slot-sku-delta">${esc(delta)}</div>
        ${excerpt ? `<div class="spu-slot-prompt-excerpt">${esc(excerpt)}${meta.promptText.length > 180 ? "..." : ""}</div>` : ""}
      </div>
    `;
  }).join("");
  return `
    <div class="spu-slot-expansion">
      <div class="spu-slot-expansion-title">
        <span>SKU 提示词展开</span>
        <em>${skus.length} 条</em>
      </div>
      ${rows}
    </div>
  `;
}

function renderProfessionalPlanSummary(plan) {
  const summary = $("#professionalPlanSummary");
  if (!summary) return;
  if (!plan) {
    summary.innerHTML = "";
    return;
  }
  const images = getPlanImages(plan);
  const specs = valueOrFallback(
    plan.design_specs || plan.overall_spec || plan.visual_spec || plan.style_guide,
    "未返回整体规范，可通过编辑补充。"
  );
  const anchoring = valueOrFallback(
    plan.design_feature_anchoring || plan.product_restoration || plan.restoration_rules,
    "保持参考图产品主体结构、材质、颜色、比例和关键细节一致。"
  );
  const complex = plan.is_complex_product
    ? "复杂产品：优先保护结构、接口、配件和装配关系。"
    : "标准产品：保持外观、材质和主体比例稳定。";
  const spuCards = [
    ["SPU视觉母版", plan.spu_visual_master || plan.series_visual_master || plan.visual_master],
    ["SKU差分规则", plan.sku_delta_rules || plan.sku_delta || plan.variation_rules],
    ["品类视觉策略", plan.category_visual_strategy || plan.spu_category_strategy || plan.category_strategy]
  ].filter(([, value]) => valueOrFallback(value, "")).map(([label, value]) => `
    <div class="professional-spec-card">
      <div class="professional-summary-label">${esc(label)}</div>
      <div class="professional-spec-text">${esc(valueOrFallback(value))}</div>
    </div>
  `).join("");
  const spuSkus = getSpuPreviewSkus();
  const isSpuPlan = isSpuWorkflow() && spuSkus.length > 0;
  const imageCards = images.length ? images.map((img, i) => {
    const imageType = valueOrFallback(img.image_type || img.type, "未分类");
    const skuRows = isSpuPlan ? renderSpuSlotSkuRows(i, images.length) : "";
    const slotCountBadge = isSpuPlan ? `<em class="spu-slot-count">${spuSkus.length} 条</em>` : "";
    return `
      <details class="professional-image-card" ${i === 0 ? "open" : ""}>
        <summary class="professional-image-card-title">
          <span>${esc(valueOrFallback(img.title, `图${i + 1}`))}</span>
          <span class="professional-image-card-badges">
            <em>${esc(imageType)}</em>
            ${slotCountBadge}
          </span>
        </summary>
        <dl>
          <dt>核心信息</dt><dd>${esc(valueOrFallback(img.primary_message || img.main_message || img.message))}</dd>
          <dt>依据来源</dt><dd>${esc(valueOrFallback(img.evidence_source || img.source || img.information_source))}</dd>
          <dt>画面方案</dt><dd>${esc(valueOrFallback(img.design_content || img.content || img.description))}</dd>
          <dt>禁用宣称</dt><dd>${esc(valueOrFallback(img.must_not_claim || img.avoid_claims || img.unsupported_claims, "未列出，生成前建议人工复核。"))}</dd>
        </dl>
        ${skuRows}
      </details>
    `;
  }).join("") : `
    <div class="professional-empty-summary">未返回图片规划列表，可点“编辑”补充后应用。</div>
  `;
  const imageCountLabel = isSpuPlan
    ? `${images.length || 0} 个图型 / ${(images.length || 0) * spuSkus.length} 条SKU提示词`
    : `${images.length || 0} 张`;

  summary.innerHTML = `
    <div class="professional-plan-overview">
      <div class="professional-spec-card">
        <div class="professional-summary-label">整体规范</div>
        <div class="professional-spec-text">${esc(specs)}</div>
      </div>
      <div class="professional-spec-card">
        <div class="professional-summary-label">产品还原</div>
        <div class="professional-spec-text">${esc(anchoring)}</div>
      </div>
      <div class="professional-spec-card">
        <div class="professional-summary-label">复杂度判断</div>
        <div class="professional-spec-text">${esc(complex)}</div>
      </div>
      ${spuCards}
    </div>
    <div class="professional-plan-section-title">
      <span>图片规划</span>
      <em>${esc(imageCountLabel)}</em>
    </div>
    <div class="professional-image-summary">${imageCards}</div>
  `;
}

function updatePromptQualityHint() {
  const hint = $("#promptQualityHint");
  if (!hint) return;
  const promptCount = Array.from($$("#promptsGrid textarea")).filter(el => el.value.trim()).length;
  const show = isPlanningWorkflow() && promptCount > 0;
  hint.style.display = show ? "" : "none";
  if (show) {
    hint.textContent = isSpuWorkflow()
      ? "已按 SPU 视觉母版拆分 SKU 提示词"
      : (latestProfessionalDesignPlan ? "已按设计方案拆分图像职责" : "专业提示词待绑定设计方案");
  }
}

function setPromptWorkflow(workflow) {
  promptWorkflow = ["quick", "professional", "spu"].includes(workflow) ? workflow : "quick";
  if (promptWorkflow !== "quick" && isFreeMode()) {
    currentMode = "set";
    $$("#modeTabs .mode-tab").forEach(t => {
      t.classList.toggle("active", t.dataset.mode === currentMode);
    });
  }
  if (!isProfessionalWorkflow()) latestProfessionalDesignPlan = null;
  if (!isSpuWorkflow()) {
    latestSpuDesignPlan = null;
    latestSpuPromptGroups = [];
    latestSpuSkus = [];
  }
  if (currentMode === "detail") {
    $("#imageCount").value = isPlanningWorkflow() ? 2 : 1;
    $("#ratioSelect").value = "9:16";
    updateResultAspectRatio();
  } else if (isPlanningWorkflow()) {
    syncImageCountFromTypeCounts();
  }
  if (!isPlanningWorkflow()) setProfessionalPlanEditing(false);
  $$("#workflowTabs .workflow-tab").forEach(t => {
    t.classList.toggle("active", t.dataset.workflow === promptWorkflow);
  });
  const btn = $("#aiPromptsBtn");
  if (btn) {
    btn.textContent = isSpuWorkflow()
      ? "生成SPU视觉方案"
      : (isProfessionalWorkflow() ? "生成专业设计方案" : "AI 分析生成提示词");
  }
  const panel = $("#professionalPlanPanel");
  if (panel && !isPlanningWorkflow()) {
    panel.style.display = "none";
    $("#professionalPlanPreview").textContent = "";
    renderProfessionalPlanSummary(null);
    clearProfessionalPlanError();
    clearProfessionalCopyCheck();
  }
  $("#promptsStatus").textContent = isSpuWorkflow()
    ? "SPU模式会先生成当前商品的视觉母版，再按 SKU 差异分组生图。"
    : (isProfessionalWorkflow() ? "专业模式会先生成设计方案，再通过独立专业任务接口生图。" : "");
  renderSpuSkuUploadGrid();
  setProfessionalModeShell();
  checkGenerateReady();
  updateResultsPlaceholders();
  updateModeUI();
}

const SUCCESS_JOB_STATUSES = new Set(["done", "completed", "success", "succeeded", "finished"]);
const FAILURE_JOB_STATUSES = new Set(["failed", "failure", "error", "cancelled", "canceled", "timeout", "expired"]);

function isTerminalJobStatus(status) {
  const normalized = String(status || "").toLowerCase();
  return SUCCESS_JOB_STATUSES.has(normalized) || FAILURE_JOB_STATUSES.has(normalized);
}

function formatProfessionalPlan(plan) {
  return JSON.stringify(plan || {}, null, 2);
}

function clearProfessionalPlanError() {
  const error = $("#professionalPlanError");
  if (!error) return;
  error.textContent = "";
  error.style.display = "none";
}

function clearProfessionalCopyCheck() {
  const box = $("#professionalCopyCheck");
  if (!box) return;
  box.innerHTML = "";
  box.className = "professional-copy-check";
  box.style.display = "none";
}

function renderProfessionalCopyCheck(report) {
  const box = $("#professionalCopyCheck");
  if (!box) return;
  const issues = Array.isArray(report?.issues) ? report.issues : [];
  const warnings = Number(report?.warning_count || 0);
  const errors = Number(report?.error_count || 0);
  const passed = issues.length === 0 && warnings === 0 && errors === 0;
  box.className = `professional-copy-check ${passed ? "pass" : "warn"}`;
  box.style.display = "";
  if (passed) {
    box.innerHTML = `<div class="professional-copy-check-head">文案校验通过</div>`;
    return;
  }
  const detail = issues.slice(0, 8).map(issue => {
    const location = issue.location ? ` · ${esc(issue.location)}` : "";
    const value = issue.value ? `：${esc(issue.value)}` : "";
    return `<li>${esc(issue.message || issue.code || "copy risk")}${location}${value}</li>`;
  }).join("");
  const hidden = issues.length > 8 ? `<li>另有 ${issues.length - 8} 条风险未展开</li>` : "";
  box.innerHTML = `
    <div class="professional-copy-check-head">文案校验：${warnings} 个警告，${errors} 个错误</div>
    <ul>${detail}${hidden}</ul>
  `;
}

async function runProfessionalCopyCheck(designPlan, prompts) {
  if (!isPlanningWorkflow()) return;
  const body = isSpuWorkflow() ? buildSpuPromptBody(designPlan) : buildProfessionalPromptBody(designPlan);
  body.prompts = prompts || [];
  try {
    const resp = await fetch(isSpuWorkflow() ? "api/spu/copy-check" : "api/professional/copy-check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    const report = await readApiJson(resp, "文件校验失败");
    renderProfessionalCopyCheck(report);
  } catch (e) {
    renderProfessionalCopyCheck({
      warning_count: 1,
      error_count: 0,
      issues: [{ message: "文案校验暂不可用，不影响继续生成", location: "", value: e.message }]
    });
  }
}

function showProfessionalPlanError(message) {
  const error = $("#professionalPlanError");
  if (!error) return;
  error.textContent = message;
  error.style.display = "block";
}

function getJsonParseMessage(raw, err) {
  const match = String(err.message || "").match(/position\s+(\d+)/i);
  if (!match) return err.message || "JSON 格式错误";
  const pos = Number(match[1]);
  const before = raw.slice(0, pos);
  const line = before.split("\n").length;
  const col = before.length - before.lastIndexOf("\n");
  return `${err.message}（第 ${line} 行，第 ${col} 列）`;
}

function parseProfessionalPlanEditor() {
  const editor = $("#professionalPlanEditor");
  const raw = editor ? editor.value.trim() : "";
  if (!raw) throw new Error("JSON 不能为空");
  try {
    return JSON.parse(raw);
  } catch (err) {
    throw new Error(getJsonParseMessage(raw, err));
  }
}

function setProfessionalPlanEditing(editing) {
  isEditingProfessionalPlan = !!editing;
  const summary = $("#professionalPlanSummary");
  const preview = $("#professionalPlanPreview");
  const editor = $("#professionalPlanEditor");
  const editBtn = $("#editDesignPlanBtn");
  const applyBtn = $("#applyDesignPlanBtn");
  const cancelBtn = $("#cancelDesignPlanBtn");
  const confirmBtn = $("#confirmDesignPlanBtn");
  if (editor && editing) editor.value = formatProfessionalPlan(getActiveDesignPlan());
  if (summary) summary.style.display = editing ? "none" : "";
  if (preview) preview.style.display = "none";
  if (editor) editor.style.display = editing ? "block" : "none";
  if (editBtn) editBtn.style.display = editing ? "none" : "";
  if (confirmBtn) confirmBtn.style.display = editing ? "none" : "";
  if (applyBtn) applyBtn.style.display = editing ? "" : "none";
  if (cancelBtn) cancelBtn.style.display = editing ? "" : "none";
  clearProfessionalPlanError();
}

function renderProfessionalPlan(plan) {
  setActiveDesignPlan(plan || null);
  const panel = $("#professionalPlanPanel");
  const preview = $("#professionalPlanPreview");
  if (!panel || !preview || !plan) return;
  panel.style.display = "block";
  renderProfessionalPlanSummary(plan);
  preview.textContent = formatProfessionalPlan(plan);
  const editor = $("#professionalPlanEditor");
  if (editor) editor.value = preview.textContent;
  setProfessionalPlanEditing(false);
  setProfessionalStage("plan");
  renderQualityCheckPanel();
}

async function readApiJson(response, fallbackMessage) {
  let data = {};
  try {
    data = await response.json();
  } catch (e) {
    data = {};
  }
  if (!response.ok) {
    const detail = data.raw_preview ? `: ${data.raw_preview}` : "";
    throw new Error((data.error || fallbackMessage) + detail);
  }
  return data;
}

function delay(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 2500) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function getServerHealth(timeoutMs = 2500) {
  const resp = await fetchWithTimeout(
    `api/system/health?restart_check=${Date.now()}`,
    { cache: "no-store" },
    timeoutMs
  );
  if (!resp.ok) throw new Error("health check failed");
  return resp.json();
}

async function waitForServerReady(timeoutMs = 30000, previousStartedAt = null) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const health = await getServerHealth(1800);
      if (!previousStartedAt || String(health.started_at) !== String(previousStartedAt)) return true;
    } catch (e) {
      // Expected while the backend is restarting.
    }
    await delay(800);
  }
  return false;
}

function sendRestartRequest() {
  return fetchWithTimeout("api/system/restart", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source: "ui" })
  }, 2200).then(resp => {
    return readApiJson(resp, "重启请求失败");
  });
}

// ── LocalStorage ──

let platformUserSelected = false;

function getDefaultPlatformKey() {
  if (platformConfig && platformConfig.ozon) return "ozon";
  return Object.keys(platformConfig || {})[0] || "";
}

function saveState() {
  const state = {
    mode: currentMode,
    platform: $("#platformSelect").value,
    platformUserSelected: Boolean(platformUserSelected),
    country: $("#countrySelect").value,
    ratio: $("#ratioSelect").value,
    textEnabled: $("#textToggle").checked,
    imageCount: $("#imageCount").value,
    freePrompt: $("#freePrompt")?.value || "",
    freeImageCount: $("#freeImageCount")?.value || "1",
    typeCounts: getTypeCounts(),
    productName: $("#productName").value,
    listingKeywords: $("#listingTargetKeywords")?.value || "",
    spuSkuCount: $("#spuSkuCountInput")?.value || getSpuSkuCount(),
    spuId: $("#spuIdInput")?.value || "",
    spuSkuText: $("#spuSkuInput")?.value || "",
    analyzer: $("#analyzerSelect").value,
    analyzer_model: $("#analyzerModelSelect").value,
    provider: $("#providerSelect").value,
    image_model: $("#imageModelSelect").value
  };
  writeWindowState(LS_KEY, JSON.stringify(state));
}

function loadState() {
  try {
    let raw = readWindowState(LS_KEY);
    if (!raw) {
      raw = localStorage.getItem(LS_KEY);
      if (raw) {
        writeWindowState(LS_KEY, raw);
        writeWindowState(STATE_STORAGE_KEY, "session");
      }
    }
    if (!raw) return;
    const s = JSON.parse(raw);
    if (s.mode) {
      currentMode = s.mode;
      $$("#modeTabs .mode-tab").forEach(t => {
        t.classList.toggle("active", t.dataset.mode === s.mode);
      });
    }
    setPromptWorkflow("quick");
    platformUserSelected = Boolean(s.platformUserSelected);
    if (platformUserSelected && s.platform && platformConfig[s.platform]) {
      $("#platformSelect").value = s.platform;
      updateCountrySelect();
      if (s.country) {
        const countrySel = $("#countrySelect");
        if (countrySel.querySelector(`option[value="${s.country}"]`)) {
          countrySel.value = s.country;
          updateLangDisplay();
        }
      }
    } else {
      platformUserSelected = false;
      $("#platformSelect").value = getDefaultPlatformKey();
      updateCountrySelect();
    }
    if (s.ratio) $("#ratioSelect").value = s.ratio;
    if (s.textEnabled !== undefined) {
      $("#textToggle").checked = s.textEnabled;
      $("#toggleHint").textContent = s.textEnabled ? "含文字" : "无文字";
    }
    if (s.imageCount) $("#imageCount").value = s.imageCount;
    if (s.freePrompt !== undefined && $("#freePrompt")) $("#freePrompt").value = s.freePrompt;
    if (s.freeImageCount && $("#freeImageCount")) $("#freeImageCount").value = s.freeImageCount;
    if (s.typeCounts) {
      getTypeCountInputs().forEach(inp => {
        if (s.typeCounts[inp.dataset.type] !== undefined) {
          inp.value = s.typeCounts[inp.dataset.type];
        }
      });
    }
    if (s.productName) $("#productName").value = s.productName;
    if (s.listingKeywords !== undefined && $("#listingTargetKeywords")) $("#listingTargetKeywords").value = s.listingKeywords;
    if (s.spuSkuCount && $("#spuSkuCountInput")) $("#spuSkuCountInput").value = s.spuSkuCount;
    if (s.spuId && $("#spuIdInput")) $("#spuIdInput").value = s.spuId;
    if (s.spuSkuText && $("#spuSkuInput")) $("#spuSkuInput").value = s.spuSkuText;
    if (s.analyzer && $("#analyzerSelect").querySelector(`option[value="${s.analyzer}"]`)) $("#analyzerSelect").value = s.analyzer;
    if (s.provider && selectHasValue("#providerSelect", s.provider)) $("#providerSelect").value = s.provider;
    refreshSelectedModels("#analyzerSelect", "#analyzerModelSelect", s.analyzer_model);
    refreshSelectedModels("#providerSelect", "#imageModelSelect", s.image_model);
    renderSpuSkuUploadGrid();
    syncImageCountFromTypeCounts();
    syncTypeCountUi();
    if (typeof syncQuickSetTemplateUi === "function") syncQuickSetTemplateUi();
    updateModeUI();
    closeTypeCountPopover();
  } catch(e) {}
}

function jobStatusUrl(jobId, statusUrl) {
  if (typeof statusUrl === "function") return statusUrl(jobId);
  if (typeof statusUrl === "string") return statusUrl.replace("{jobId}", encodeURIComponent(jobId));
  return `api/status/${jobId}`;
}

function workflowGenerateUrl(workflow = promptWorkflow) {
  if (workflow === "spu") return "api/spu/generate";
  if (workflow === "professional") return "api/professional/generate";
  return "api/generate";
}

function workflowStatusUrl(workflow = promptWorkflow) {
  if (workflow === "spu") return "api/spu/job/{jobId}";
  if (workflow === "professional") return "api/professional/job/{jobId}";
  return "api/status/{jobId}";
}

function planningGenerateExtraBody() {
  if (isSpuWorkflow()) {
    return {
      design_plan: latestSpuDesignPlan || {},
      spu_id: getSpuId(),
      skus: latestSpuSkus.length ? latestSpuSkus : parseSpuSkus(),
      sku_images: getSpuSkuImageGroups(),
      prompt_groups: latestSpuPromptGroups.length ? latestSpuPromptGroups : getSpuPromptGroupsFromDom()
    };
  }
  if (isProfessionalWorkflow()) {
    return { design_plan: latestProfessionalDesignPlan || {} };
  }
  return {};
}

function findSpuPromptGroupForIndex(index) {
  const groups = latestSpuPromptGroups.length ? latestSpuPromptGroups : getSpuPromptGroupsFromDom();
  return groups.find(group => {
    const indexes = Array.isArray(group.prompt_indexes) ? group.prompt_indexes.map(Number) : [];
    if (indexes.includes(index)) return true;
    const start = Number(group.prompt_start || 0);
    const count = Number(group.prompt_count || 0);
    return count > 0 && index >= start && index < start + count;
  }) || null;
}

function planningGenerateExtraBodyForPrompt(index, promptText) {
  const body = planningGenerateExtraBody();
  if (!isSpuWorkflow()) return body;

  const group = findSpuPromptGroupForIndex(index);
  if (!group) return body;

  body.prompt_groups = [{
    ...group,
    prompt_start: 0,
    prompt_count: 1,
    prompt_indexes: [0],
    prompts: [promptText]
  }];
  return body;
}

function saveCurrentJob(jobId, statusUrl = "api/status/{jobId}") {
  try {
    writeWindowState(CURRENT_JOB_KEY, JSON.stringify({
      jobId,
      statusUrl,
      workflow: promptWorkflow,
      savedAt: Date.now(),
      mode: currentMode,
      productName: getEffectiveProductName(),
      platform: $("#platformSelect").value
    }));
  } catch(e) {}
}

function workflowFromStatusUrl(statusUrl) {
  const text = String(statusUrl || "");
  if (text.includes("api/spu")) return "spu";
  if (text.includes("api/professional")) return "professional";
  return "quick";
}

function selectHasValue(selector, value) {
  const select = $(selector);
  if (!select) return false;
  return Array.from(select.options || []).some(option => option.value === String(value));
}

function applyRestoredJobContext(job, workflow) {
  const mode = String(job?.mode || "").toLowerCase();
  if (["set", "detail", "free"].includes(mode)) {
    currentMode = mode;
    $$("#modeTabs .mode-tab").forEach(tab => {
      tab.classList.toggle("active", tab.dataset.mode === currentMode);
    });
  }

  if (Object.prototype.hasOwnProperty.call(job || {}, "product_name") && $("#productName")) {
    $("#productName").value = job.product_name || "";
  }
  if (currentMode === "free") {
    const restoredPrompt = String(job?.free_prompt || job?.prompts?.[0] || "").trim();
    if ($("#freePrompt")) $("#freePrompt").value = restoredPrompt;
    if ($("#freeImageCount") && job?.free_image_count) {
      $("#freeImageCount").value = Math.max(1, Math.min(Number(job.free_image_count) || 1, MAX_IMAGE_COUNT));
    }
    clearFreeModeCommerceContext();
  }
  if (job?.ratio && selectHasValue("#ratioSelect", job.ratio)) {
    $("#ratioSelect").value = job.ratio;
  }
  if (typeof job?.text_enabled === "boolean" && $("#textToggle")) {
    $("#textToggle").checked = job.text_enabled;
  }
  if (job?.provider && selectHasValue("#providerSelect", job.provider)) {
    $("#providerSelect").value = job.provider;
    refreshSelectedModels("#providerSelect", "#imageModelSelect", job.image_model);
  }
  if (job?.platform && platformConfig?.[job.platform] && $("#platformSelect")) {
    $("#platformSelect").value = job.platform;
    updateCountrySelect();
    if (job.country && selectHasValue("#countrySelect", job.country)) {
      $("#countrySelect").value = job.country;
      updateLangDisplay();
    }
  }

  setPromptWorkflow(workflow);
  updateResultAspectRatio();
  saveState();
}

async function restoreCurrentJobFromStorage() {
  try {
    const raw = readWindowState(CURRENT_JOB_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw);
    if (!saved.jobId) return;
    const statusUrl = saved.statusUrl || "api/status/{jobId}";
    const r = await fetch(jobStatusUrl(saved.jobId, statusUrl));
    if (!r.ok) return;
    const job = await r.json();
    currentJobId = saved.jobId;
    const statusWorkflow = workflowFromStatusUrl(statusUrl);
    const savedWorkflow = statusWorkflow !== "quick"
      ? statusWorkflow
      : (["quick", "professional", "spu"].includes(saved.workflow) ? saved.workflow : "quick");
    if (["set", "detail", "free"].includes(saved.mode)) {
      currentMode = saved.mode;
      $$("#modeTabs .mode-tab").forEach(tab => {
        tab.classList.toggle("active", tab.dataset.mode === currentMode);
      });
    }
    setPromptWorkflow(savedWorkflow);
    applyRestoredJobContext(job, savedWorkflow);
    if (job.results?.length) {
      prepareResultSlots(job.total || job.results.length, savedWorkflow);
      showResults(job, savedWorkflow);
      if (savedWorkflow === promptWorkflow) $("#resultsActions").style.display = "flex";
    }
    const normalizedStatus = String(job.status || "").toLowerCase();
    if (!isTerminalJobStatus(normalizedStatus)) {
      $("#progressBar").style.display = "block";
      $("#generateHint").textContent = `已恢复任务 ${saved.jobId}，继续查询状态...`;
      if (mainPollController) mainPollController.stop();
      mainPollController = pollJob(saved.jobId, {
        statusUrl,
        onProgress(data) {
          const pct = 10 + (data.done + data.failed) / Math.max(data.total, 1) * 80;
          $("#progressFill").style.width = pct + "%";
          $("#generateHint").textContent = `已完成 ${data.done}/${data.total}，失败 ${data.failed}`;
          showResults(data, savedWorkflow);
        },
        onDone(data) {
          currentJobId = null;
          mainPollController = null;
          $("#progressFill").style.width = "100%";
          $("#generateHint").textContent = `任务已恢复并完成（成功 ${data.done}，失败 ${data.failed}）`;
          setTimeout(() => { $("#progressBar").style.display = "none"; }, 1500);
        },
        onFailed(data, error) {
          currentJobId = null;
          mainPollController = null;
          removeWindowState(CURRENT_JOB_KEY);
          $("#generateHint").textContent = "恢复的任务失败: " + error.message;
          $("#progressBar").style.display = "none";
        },
        onError() { currentJobId = null; mainPollController = null; }
      });
    } else {
      currentJobId = null;
      removeWindowState(CURRENT_JOB_KEY);
      if (FAILURE_JOB_STATUSES.has(normalizedStatus)) {
        const failedResult = (job.results || []).find(result => result && !result.success);
        const message = job.error || job.message || failedResult?.error || `任务${normalizedStatus}`;
        $("#generateHint").textContent = "恢复的任务失败: " + message;
      } else {
        $("#generateHint").textContent = `任务已恢复并完成（成功 ${job.done || 0}，失败 ${job.failed || 0}）`;
      }
      $("#progressBar").style.display = "none";
    }
  } catch(e) {}
}

// ── Mode Tabs ──

$$("#modeTabs .mode-tab").forEach(tab => {
  tab.addEventListener("click", () => {
    if (tab.dataset.mode === "translate") { window.ImageTranslation?.open(); return; }
    $$("#modeTabs .mode-tab").forEach(t => t.classList.remove("active"));
    tab.classList.add("active");
    currentMode = tab.dataset.mode;
    if (isFreeMode()) {
      setPromptWorkflow("quick");
    } else if (currentMode === "detail") {
      $("#imageCount").value = isPlanningWorkflow() ? 2 : 1;
    }
    setProfessionalModeShell();
    updateModeUI();
    saveState();
  });
});

$$("#workflowTabs .workflow-tab").forEach(tab => {
  tab.addEventListener("click", () => {
    setPromptWorkflow(tab.dataset.workflow);
  });
});

function updateModeUI() {
  document.body.dataset.imageMode = currentMode;
  clearFreeModeCommerceContext();
  setFreeModeVisibility();
  if (isFreeMode()) {
    closeTypeCountPopover();
    $("#typeCounts").style.display = "none";
    $("#generateHint").textContent = `自由创作 · 共 ${getImageCount()} 张`;
  } else if (currentMode === "detail" && isPlanningWorkflow()) {
    $("#imageCount").value = 2;
  } else if (currentMode === "set") {
    syncImageCountFromTypeCounts();
  }
  const count = getImageCount();
  const labels = getPromptLabels();
  renderPromptFields(Array(labels.length).fill(""));
  if (isFreeMode()) {
    closeTypeCountPopover();
    $("#typeCounts").style.display = "none";
    $("#generateHint").textContent = `自由创作 · 共 ${count} 张`;
  } else if (currentMode === "detail") {
    closeTypeCountPopover();
    $("#typeCounts").style.display = "none";
    $("#ratioSelect").value = "9:16";
    updateResultAspectRatio();
    $("#generateHint").textContent = isPlanningWorkflow()
      ? "预计 2-5 分钟 · 2 张详情页分段图（9:16）"
      : "预计 1-3 分钟 · 1 张详情页长图（9:16）";
  } else {
    $("#typeCounts").style.display = "";
    syncTypeCountUi();
    const skuCount = isSpuWorkflow() ? getSpuSkuCount() : 0;
    $("#generateHint").textContent = isSpuWorkflow() && skuCount
      ? `预计 3-8 分钟 · ${skuCount} 个 SKU × 每 SKU ${Math.max(getTypeCountTotal(), 1)} 张`
      : `预计 3-8 分钟 · 共 ${count} 张`;
  }
  updateResultAspectRatio();
  setGenerateButtons($("#generateBtn").disabled, getGenerateText());
  updateResultsPlaceholders();
}

function updateResultsPlaceholders() {
  if (isPlanningWorkflow()) {
    const stage = getProfessionalStageFromState();
    if (!["generating", "done"].includes(stage)) {
      renderProfessionalResultsEmpty(stage);
      return;
    }
  }
  const labels = getPromptLabels();
  $("#resultsGrid").innerHTML = labels.map((l, i) =>
    `<div class="result-placeholder" id="resultCard${i}">${l}</div>`
  ).join("");
  animateIn($$("#resultsGrid .result-loading"), { y: 16, stagger: 0.045 });
}

function renderProfessionalResultsEmpty(stage = getProfessionalStageFromState()) {
  const grid = $("#resultsGrid");
  if (!grid) return;
  const current = ["input", "analyzing", "plan"].includes(stage) ? stage : "input";
  const copy = {
    input: {
      eyebrow: "STEP 01",
      title: "&#31561;&#24453;&#20135;&#21697;&#22270;",
      desc: "&#19978;&#20256;&#21518;&#20808;&#29983;&#25104;&#19987;&#19994;&#35774;&#35745;&#35268;&#21010;&#12290;"
    },
    analyzing: {
      eyebrow: "ANALYSIS",
      title: "&#27491;&#22312;&#20998;&#26512;&#21830;&#21697;&#20449;&#24687;",
      desc: "&#25972;&#29702;&#25972;&#20307;&#35268;&#33539;&#21644;&#27599;&#24352;&#22270;&#30340;&#35268;&#21010;&#12290;"
    },
    plan: {
      eyebrow: "PLAN READY",
      title: "&#35774;&#35745;&#35268;&#21010;&#24453;&#30830;&#35748;",
      desc: "&#30830;&#35748;&#21518;&#20877;&#36827;&#20837;&#22270;&#29255;&#29983;&#25104;&#12290;"
    }
  };
  const item = copy[current];
  grid.innerHTML = `
    <div class="professional-results-empty" data-stage="${esc(current)}">
      <div class="professional-results-empty-mark"></div>
      <div class="professional-results-empty-eyebrow">${item.eyebrow}</div>
      <div class="professional-results-empty-title">${item.title}</div>
      <div class="professional-results-empty-desc">${item.desc}</div>
    </div>
  `;
  const actions = $("#resultsActions");
  if (actions) actions.style.display = "none";
  renderQualityCheckPanel(null);
  animateIn($$("#resultsGrid .professional-results-empty"), { y: 14, duration: 0.28 });
}

function resetGenerateHint() {
  if (isFreeMode()) {
    $("#generateHint").textContent = `自由创作 · 共 ${getImageCount()} 张`;
  } else if (currentMode === "detail") {
    $("#generateHint").textContent = promptWorkflow === "professional"
      ? "预计 2-5 分钟 · 2 张详情页分段图（9:16），完成后自动拼接长图"
      : "预计 1-3 分钟 · 1 张详情页长图（9:16）";
  } else {
    $("#generateHint").textContent = `预计 3-8 分钟 · 共 ${getImageCount()} 张`;
  }
}

function clearCurrentTask() {
  if (mainPollController) mainPollController.stop();
  mainPollController = null;
  currentJobId = null;
  latestResultsData = null;
  if (visibilityHandler) {
    document.removeEventListener("visibilitychange", visibilityHandler);
    visibilityHandler = null;
  }
  removeWindowState(CURRENT_JOB_KEY);

  imageBase64 = null;
  imageBase64List = [];
  productImageRecords = [];
  activeProductImageId = "";
  uploadBatchId++;
  fileInput.value = "";
  renderProductUploadThumbs();
  $("#aiPromptsBtn").disabled = true;

  $("#productName").value = "";
  $("#extraInfo").value = "";
  autoSpuIdSeed = Date.now().toString(36);
  if ($("#spuSkuCountInput")) $("#spuSkuCountInput").value = 2;
  if ($("#spuIdInput")) $("#spuIdInput").value = "";
  if ($("#spuSkuInput")) $("#spuSkuInput").value = "";
  spuSkuImageGroups = [];
  renderSpuSkuUploadGrid();
  $("#promptsStatus").textContent = "";
  latestProfessionalDesignPlan = null;
  latestSpuDesignPlan = null;
  latestSpuPromptGroups = [];
  latestSpuSkus = [];
  $("#professionalPlanPanel").style.display = "none";
  $("#professionalPlanPreview").textContent = "";
  renderProfessionalPlanSummary(null);
  setProfessionalStage("input");
  renderPromptFields(Array(getPromptLabels().length).fill(""));

  $("#listingPanel").style.display = "none";
  ["#listingTargetKeywords", "#listingZhTitle", "#listingTargetTitle", "#listingZhDescription", "#listingTargetDescription"].forEach(sel => {
    const el = $(sel);
    if (el) el.value = "";
  });
  currentListingTargetLabel = "目标语言";
  currentListingLangCode = "";
  professionalWriteOptions = [];
  professionalWriteSelectedIndex = 0;
  professionalWriteCacheKey = "";

  $("#resultsActions").style.display = "none";
  $("#resultsStatus").textContent = "";
  renderQualityCheckPanel(null);
  $("#progressBar").style.display = "none";
  $("#progressFill").style.width = "0%";
  updateResultsPlaceholders();
  resetGenerateHint();
  setGenerateButtons(true, getGenerateText());
  saveState();
  window.dispatchEvent(new CustomEvent("taskCleared"));
}

function initLoadingCards() {
  const labels = getPromptLabels();
  $("#resultsGrid").innerHTML = labels.map((l, i) =>
    `<div class="result-loading generating" id="resultCard${i}">
      <div class="pulse-img"></div>
      <div class="pulse-label">${l}</div>
      <div class="pulse-status">生成中...</div>
    </div>`
  ).join("");
}

function _updateLoadingProgress(resultsOrCompleted, total) {
  const slotResults = Array.isArray(resultsOrCompleted) ? resultsOrCompleted : null;
  const completedCount = slotResults ? 0 : Number(resultsOrCompleted || 0);
  for (let i = 0; i < total; i++) {
    const el = document.getElementById(`resultCard${i}`);
    if (!el || el.classList.contains("result-card")) continue;
    el.classList.remove("generating");
    const slotResult = slotResults ? slotResults[i] : null;
    if (slotResult && slotResult.success) {
      const statusEl = el.querySelector(".pulse-status");
      if (statusEl) statusEl.textContent = "已完成";
    } else if (slotResult && !slotResult.success) {
      const statusEl = el.querySelector(".pulse-status");
      if (statusEl) statusEl.textContent = "生成失败";
    } else if (!slotResults && i < completedCount) {
      const statusEl = el.querySelector(".pulse-status");
      if (statusEl) statusEl.textContent = "已完成";
    } else {
      el.classList.add("generating");
      const statusEl = el.querySelector(".pulse-status");
      if (statusEl) statusEl.textContent = "生成中...";
    }
  }
}

// ── Text Toggle ──

$("#textToggle").addEventListener("change", () => {
  const on = $("#textToggle").checked;
  $("#toggleHint").textContent = on ? "含文字" : "无文字";
  saveState();
  renderQualityCheckPanel();
});

$("#imageCount").addEventListener("change", () => {
  if (currentMode === "set") {
    syncImageCountFromTypeCounts();
  }
  syncTypeCountUi();
  updateModeUI();
  saveState();
  updateProfessionalUploadCount();
  renderQualityCheckPanel();
});

if ($("#freePrompt")) {
  $("#freePrompt").addEventListener("input", () => {
    checkGenerateReady();
    saveState();
  });
}

if ($("#freeImageCount")) {
  $("#freeImageCount").addEventListener("change", () => {
    getImageCount();
    updateModeUI();
    saveState();
  });
  $("#freeImageCount").addEventListener("input", () => {
    getImageCount();
    checkGenerateReady();
  });
}

// ── Free Creation Templates ──
const freeTemplatesState = { items: [], search: "", editingId: null };
const freeTemplatesModal = $("#freeTemplatesModal");

function freeTemplateMatches(item) {
  const query = freeTemplatesState.search.trim().toLocaleLowerCase();
  if (!query) return true;
  return [item.name, item.prompt, ...(item.tags || [])].join(" ").toLocaleLowerCase().includes(query);
}

function resetFreeTemplateEditor() {
  freeTemplatesState.editingId = null;
  $("#freeTemplateName").value = "";
  $("#freeTemplateTags").value = "";
  $("#freeTemplatePrompt").value = $("#freePrompt")?.value.trim() || "";
  $("#freeTemplateEditor").style.display = "";
}

function editFreeTemplate(item) {
  freeTemplatesState.editingId = item?.id || null;
  $("#freeTemplateName").value = item?.name || "";
  $("#freeTemplateTags").value = (item?.tags || []).join(",");
  $("#freeTemplatePrompt").value = item?.prompt || "";
  $("#freeTemplateEditor").style.display = "";
}

function renderFreeTemplates() {
  const list = $("#freeTemplatesList");
  if (!list) return;
  const items = freeTemplatesState.items.filter(freeTemplateMatches);
  if (!items.length) {
    list.innerHTML = `<div class="free-templates-empty">暂无模板，点击“新建模板”或“保存为模板”开始创建。</div>`;
    return;
  }
  list.innerHTML = items.map(item => `
    <article class="free-template-card" data-free-template-id="${esc(item.id)}">
      <strong>${item.favorite ? "★ " : ""}${esc(item.name)}</strong>
      <div class="free-template-meta">${esc((item.tags || []).join(" · ") || "未分类")} · 使用 ${item.use_count || 0} 次</div>
      <p>${esc(item.prompt)}</p>
      <div class="free-template-actions">
        <button class="btn btn-xs btn-gradient" data-free-template-action="use" type="button">使用</button>
        <button class="btn btn-xs btn-outline" data-free-template-action="edit" type="button">编辑</button>
        <button class="btn btn-xs btn-outline" data-free-template-action="favorite" type="button">${item.favorite ? "取消收藏" : "收藏"}</button>
        <button class="btn btn-xs btn-danger" data-free-template-action="delete" type="button">删除</button>
      </div>
    </article>`).join("");
}

async function loadFreeTemplates() {
  const response = await fetch("api/free-templates");
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "模板加载失败");
  freeTemplatesState.items = Array.isArray(data.items) ? data.items : [];
  renderFreeTemplates();
}

async function openFreeTemplates() {
  if (!isFreeMode()) return;
  showUiModal(freeTemplatesModal);
  $("#freeTemplateEditor").style.display = "none";
  try { await loadFreeTemplates(); } catch (e) { $("#freeTemplatesList").innerHTML = `<div class="free-templates-empty">${esc(e.message)}</div>`; }
}

async function saveFreeTemplate() {
  const payload = {
    name: $("#freeTemplateName").value.trim(),
    tags: $("#freeTemplateTags").value,
    prompt: $("#freeTemplatePrompt").value.trim()
  };
  if (!payload.name || !payload.prompt) { alert("请填写模板名称和 Prompt"); return; }
  const id = freeTemplatesState.editingId;
  const response = await fetch(id ? `api/free-templates/${encodeURIComponent(id)}` : "api/free-templates", {
    method: id ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) { alert(data.error || "保存模板失败"); return; }
  await loadFreeTemplates();
  $("#freeTemplateEditor").style.display = "none";
}

$("#freeTemplatesBtn")?.addEventListener("click", openFreeTemplates);
$("#saveFreeTemplateBtn")?.addEventListener("click", () => {
  if (!isFreeMode()) return;
  showUiModal(freeTemplatesModal);
  resetFreeTemplateEditor();
  loadFreeTemplates().catch(() => {});
});
$("#freeTemplatesClose")?.addEventListener("click", () => hideUiModal(freeTemplatesModal));
freeTemplatesModal?.addEventListener("click", e => { if (e.target === freeTemplatesModal) hideUiModal(freeTemplatesModal); });
$("#freeTemplatesSearch")?.addEventListener("input", e => { freeTemplatesState.search = e.target.value; renderFreeTemplates(); });
$("#freeTemplatesNewBtn")?.addEventListener("click", resetFreeTemplateEditor);
$("#freeTemplateCancelBtn")?.addEventListener("click", () => { $("#freeTemplateEditor").style.display = "none"; });
$("#freeTemplateSaveBtn")?.addEventListener("click", () => saveFreeTemplate().catch(e => alert(e.message)));
$("#freeTemplatesList")?.addEventListener("click", async e => {
  const button = e.target.closest("[data-free-template-action]");
  if (!button) return;
  const card = button.closest("[data-free-template-id]");
  const item = freeTemplatesState.items.find(x => x.id === card?.dataset.freeTemplateId);
  if (!item) return;
  const action = button.dataset.freeTemplateAction;
  if (action === "use") {
    const field = $("#freePrompt");
    if (field && field.value.trim() && !confirm("将覆盖当前自由 Prompt，是否继续？")) return;
    if (field) { field.value = item.prompt; checkGenerateReady(); saveState(); }
    await fetch(`api/free-templates/${encodeURIComponent(item.id)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...item, use_count: (item.use_count || 0) + 1 }) });
    hideUiModal(freeTemplatesModal);
  } else if (action === "edit") {
    editFreeTemplate(item);
  } else if (action === "favorite") {
    await fetch(`api/free-templates/${encodeURIComponent(item.id)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...item, favorite: !item.favorite }) });
    await loadFreeTemplates();
  } else if (action === "delete" && confirm(`确定删除模板“${item.name}”吗？`)) {
    await fetch(`api/free-templates/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    await loadFreeTemplates();
  }
});

// ── Prompt Library (Free Creation) ──

const PROMPT_LIBRARY_PAGE_SIZE = 10;
const PROMPT_LIBRARY_DATA_BASE = new URL("static/data/awesome-gpt-image-2/", APP_ROOT_URL).href;
const promptLibraryState = {
  cases: [],
  templates: [],
  templateIndexCount: 0,
  ready: false,
  loading: null,
  type: "all",
  category: "",
  search: "",
  page: 1,
  selectedKey: "",
  previewVisible: false
};

function promptLibraryText(value) {
  if (Array.isArray(value)) return value.map(promptLibraryText).join(" ");
  if (value && typeof value === "object") return Object.values(value).map(promptLibraryText).join(" ");
  return String(value || "");
}

function parsePromptLibraryTemplates(markdown) {
  const templates = [];
  const fencePattern = /^```([A-Za-z0-9_-]*)[^\r\n]*\r?\n([\s\S]*?)^```[ \t]*\r?$/gm;
  let match;
  let index = 0;

  while ((match = fencePattern.exec(markdown))) {
    const language = match[1].toLowerCase();
    const before = markdown.slice(0, match.index);
    const sectionMatches = Array.from(before.matchAll(/^###\s+(.+)$/gm));
    const section = sectionMatches.length
      ? sectionMatches[sectionMatches.length - 1][1].trim()
      : "通用模板";
    const anchorMatches = Array.from(before.matchAll(/<a name="([^"]+)"><\/a>/g));
    const anchor = anchorMatches.length ? anchorMatches[anchorMatches.length - 1][1] : "section-templates";
    const recentLines = before.trimEnd().split(/\r?\n/).slice(-10).reverse();
    const titleLine = recentLines.find(line => /^\*\*(.+?)\*\*$/.test(line.trim()));
    const variant = titleLine ? titleLine.trim().replace(/^\*\*|\*\*$/g, "") : `模板 ${index + 1}`;
    const prompt = match[2].trim();
    if (!prompt) continue;

    templates.push({
      key: `template-${index + 1}`,
      type: "template",
      title: `${section} · ${variant}`,
      category: section,
      prompt,
      preview: prompt.replace(/\s+/g, " ").slice(0, 220),
      tags: [language === "json" ? "JSON" : "文本模板"],
      sourceUrl: `https://github.com/freestylefly/awesome-gpt-image-2/blob/main/docs/templates.md#${anchor}`
    });
    index += 1;
  }

  return templates;
}

function promptLibraryImageUrl(imagePath) {
  if (!imagePath) return "";
  return new URL(imagePath.replace(/^\/images\//, "images/"), PROMPT_LIBRARY_DATA_BASE).href;
}

function promptLibraryItems() {
  const type = promptLibraryState.type;
  const source = type === "case"
    ? promptLibraryState.cases
    : type === "template"
      ? promptLibraryState.templates
      : promptLibraryState.cases.concat(promptLibraryState.templates);
  const query = promptLibraryState.search.trim().toLocaleLowerCase();

  return source.filter(item => {
    if (promptLibraryState.category && item.category !== promptLibraryState.category) return false;
    if (!query) return true;
    const searchable = [
      item.title,
      item.category,
      item.prompt,
      ...(item.tags || []),
      ...(item.styles || []),
      ...(item.scenes || [])
    ].join(" ").toLocaleLowerCase();
    return searchable.includes(query);
  });
}

function promptLibraryItemByKey(key) {
  return promptLibraryState.templates.concat(promptLibraryState.cases)
    .find(item => item.key === key) || null;
}

function promptLibraryCategories() {
  const type = promptLibraryState.type;
  const items = type === "case"
    ? promptLibraryState.cases
    : type === "template"
      ? promptLibraryState.templates
      : promptLibraryState.templates.concat(promptLibraryState.cases);
  return Array.from(new Set(items.map(item => item.category).filter(Boolean))).sort((a, b) => a.localeCompare(b, "zh"));
}

function refreshPromptLibraryCategories() {
  const select = $("#promptLibraryCategory");
  if (!select) return;
  const categories = promptLibraryCategories();
  if (promptLibraryState.category && !categories.includes(promptLibraryState.category)) {
    promptLibraryState.category = "";
  }
  select.innerHTML = `<option value="">全部分类</option>${categories.map(category =>
    `<option value="${esc(category)}">${esc(category)}</option>`
  ).join("")}`;
  select.value = promptLibraryState.category;
}

function renderPromptLibraryPreview() {
  const preview = $("#promptLibraryPreview");
  const layout = $(".prompt-library-layout");
  if (!preview) return;
  if (layout) layout.classList.toggle("has-preview", Boolean(promptLibraryState.previewVisible && promptLibraryState.selectedKey));
  const item = promptLibraryItemByKey(promptLibraryState.selectedKey);
  if (!item || !promptLibraryState.previewVisible) {
    preview.innerHTML = `<div class="prompt-library-empty">选择一条案例或模板查看完整 Prompt</div>`;
    return;
  }
  const tags = (item.tags || []).concat(item.styles || [], item.scenes || []).slice(0, 6);
  preview.innerHTML = `
    <div class="prompt-library-preview-meta">
      <div class="prompt-library-preview-meta-info">
        <span class="prompt-library-type">${item.type === "template" ? "模板" : `案例 #${item.id}`}</span>
        <span class="prompt-library-preview-category">${esc(item.category)}</span>
      </div>
      <button class="prompt-library-preview-close" type="button" data-library-action="close-preview" aria-label="关闭详情">×</button>
    </div>
    <h4>${esc(item.title)}</h4>
    ${item.image ? `<img class="prompt-library-preview-image" src="${esc(promptLibraryImageUrl(item.image))}" alt="${esc(item.imageAlt || item.title)}">` : ""}
    ${tags.length ? `<div class="prompt-library-tags">${tags.map(tag => `<span class="prompt-library-tag">${esc(tag)}</span>`).join("")}</div>` : ""}
    <textarea class="prompt-library-preview-prompt" readonly aria-label="完整 Prompt">${esc(item.prompt)}</textarea>
    <div class="prompt-library-preview-actions">
      <a class="btn btn-xs btn-outline" href="${esc(item.sourceUrl || "https://github.com/freestylefly/awesome-gpt-image-2")}" target="_blank" rel="noreferrer">查看来源</a>
      <button class="btn btn-xs btn-gradient" type="button" data-library-action="use" data-library-key="${esc(item.key)}">填入自由 Prompt</button>
    </div>
  `;
}

function renderPromptLibrary() {
  const resultsEl = $("#promptLibraryResults");
  const summaryEl = $("#promptLibrarySummary");
  const pageEl = $("#promptLibraryPage");
  const prevBtn = $("#promptLibraryPrev");
  const nextBtn = $("#promptLibraryNext");
  if (!resultsEl || !summaryEl || !pageEl || !prevBtn || !nextBtn) return;
  const layout = document.querySelector(".prompt-library-layout");
  if (layout) layout.classList.toggle("has-preview", Boolean(promptLibraryState.previewVisible && promptLibraryState.selectedKey));

  if (!promptLibraryState.ready) {
    resultsEl.innerHTML = `<div class="prompt-library-no-results">正在加载本地案例与模板...</div>`;
    summaryEl.textContent = "正在加载资源库...";
    return;
  }

  refreshPromptLibraryCategories();
  const items = promptLibraryItems();
  const totalPages = Math.max(Math.ceil(items.length / PROMPT_LIBRARY_PAGE_SIZE), 1);
  promptLibraryState.page = Math.min(Math.max(promptLibraryState.page, 1), totalPages);
  const start = (promptLibraryState.page - 1) * PROMPT_LIBRARY_PAGE_SIZE;
  const pageItems = items.slice(start, start + PROMPT_LIBRARY_PAGE_SIZE);
  const templateLabel = `${promptLibraryState.templates.length} 个模板片段`;
  summaryEl.textContent = `541 条案例 / ${templateLabel} / ${promptLibraryState.templateIndexCount} 个模板索引`;
  pageEl.textContent = items.length ? `第 ${promptLibraryState.page} / ${totalPages} 页 · ${items.length} 条` : "无匹配结果";
  prevBtn.disabled = promptLibraryState.page <= 1 || !items.length;
  nextBtn.disabled = promptLibraryState.page >= totalPages || !items.length;

  if (!pageItems.length) {
    resultsEl.innerHTML = `<div class="prompt-library-no-results">没有找到匹配资源。试试更短的关键词或切换分类。</div>`;
    renderPromptLibraryPreview();
    return;
  }

  resultsEl.innerHTML = pageItems.map(item => {
    const tags = (item.tags || []).concat(item.styles || [], item.scenes || []).slice(0, 3);
    const typeLabel = item.type === "template" ? "模板" : `案例 #${item.id}`;
    return `
      <article class="prompt-library-item${item.image ? " has-image" : ""}${item.key === promptLibraryState.selectedKey ? " is-selected" : ""}">
        ${item.image ? `<button class="prompt-library-image" type="button" data-library-action="preview" data-library-key="${esc(item.key)}" aria-label="查看案例：${esc(item.title)}"><img src="${esc(promptLibraryImageUrl(item.image))}" alt="${esc(item.imageAlt || item.title)}" loading="lazy"></button>` : ""}
        <div class="prompt-library-item-head">
          <span class="prompt-library-type">${esc(typeLabel)}</span>
          <span>${esc(item.category)}</span>
        </div>
        <strong>${esc(item.title)}</strong>
        <p>${esc(item.preview || item.prompt)}</p>
        ${tags.length ? `<div class="prompt-library-tags">${tags.map(tag => `<span class="prompt-library-tag">${esc(tag)}</span>`).join("")}</div>` : ""}
        <div class="prompt-library-item-actions">
          <button class="btn btn-xs btn-outline" type="button" data-library-action="preview" data-library-key="${esc(item.key)}">查看</button>
          <button class="btn btn-xs btn-outline" type="button" data-library-action="use" data-library-key="${esc(item.key)}">使用</button>
        </div>
      </article>
    `;
  }).join("");
  renderPromptLibraryPreview();
}

function applyPromptLibraryItem(item) {
  const field = $("#freePrompt");
  if (!item || !field) return;
  const current = field.value.trim();
  if (current && current !== item.prompt && !confirm("将覆盖当前自由 Prompt，是否继续？")) return;
  field.value = item.prompt;
  checkGenerateReady();
  saveState();
  hideUiModal($("#promptLibraryModal"), () => field.focus());
}

async function loadPromptLibrary() {
  if (promptLibraryState.ready) return;
  if (promptLibraryState.loading) return promptLibraryState.loading;

  promptLibraryState.loading = Promise.all([
    fetch(new URL("cases.json", PROMPT_LIBRARY_DATA_BASE)).then(r => {
      if (!r.ok) throw new Error("案例库加载失败");
      return r.json();
    }),
    fetch(new URL("style-library.json", PROMPT_LIBRARY_DATA_BASE)).then(r => {
      if (!r.ok) throw new Error("模板索引加载失败");
      return r.json();
    }),
    fetch(new URL("templates.md", PROMPT_LIBRARY_DATA_BASE)).then(r => {
      if (!r.ok) throw new Error("模板正文加载失败");
      return r.text();
    })
  ]).then(([caseData, styleData, templateMarkdown]) => {
    const cases = Array.isArray(caseData?.cases) ? caseData.cases : [];
    if (!cases.length) throw new Error("案例库为空");
    promptLibraryState.cases = cases.map(item => ({ ...item, key: `case-${item.id}`, type: "case" }));
    promptLibraryState.templates = parsePromptLibraryTemplates(templateMarkdown);
    promptLibraryState.templateIndexCount = Array.isArray(styleData?.templates) ? styleData.templates.length : 0;
    promptLibraryState.ready = true;
  }).finally(() => {
    promptLibraryState.loading = null;
  });

  return promptLibraryState.loading;
}

const promptLibraryModal = $("#promptLibraryModal");

$("#promptLibraryBtn")?.addEventListener("click", async () => {
  promptLibraryState.previewVisible = false;
  promptLibraryState.selectedKey = "";
  showUiModal(promptLibraryModal);
  renderPromptLibrary();
  try {
    await loadPromptLibrary();
    renderPromptLibrary();
  } catch (e) {
    $("#promptLibraryResults").innerHTML = `<div class="prompt-library-no-results">资源库加载失败：${esc(e.message)}</div>`;
    $("#promptLibrarySummary").textContent = "加载失败";
  }
});

$("#promptLibraryClose")?.addEventListener("click", () => hideUiModal(promptLibraryModal));
promptLibraryModal?.addEventListener("click", e => {
  if (e.target === promptLibraryModal) hideUiModal(promptLibraryModal);
});

$("#promptLibrarySearch")?.addEventListener("input", e => {
  promptLibraryState.search = e.target.value;
  promptLibraryState.page = 1;
  renderPromptLibrary();
});

$("#promptLibraryCategory")?.addEventListener("change", e => {
  promptLibraryState.category = e.target.value;
  promptLibraryState.page = 1;
  renderPromptLibrary();
});

$("#promptLibraryTabs")?.addEventListener("click", e => {
  const tab = e.target.closest("[data-library-type]");
  if (!tab) return;
  promptLibraryState.type = tab.dataset.libraryType;
  promptLibraryState.category = "";
  promptLibraryState.page = 1;
  $$("#promptLibraryTabs [data-library-type]").forEach(button => {
    const active = button === tab;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", String(active));
  });
  renderPromptLibrary();
});

$("#promptLibraryResults")?.addEventListener("click", e => {
  const button = e.target.closest("[data-library-action]");
  if (!button) return;
  const item = promptLibraryItemByKey(button.dataset.libraryKey);
  if (!item) return;
  if (button.dataset.libraryAction === "use") {
    applyPromptLibraryItem(item);
    return;
  }
  if (button.dataset.libraryAction === "close-preview") {
    promptLibraryState.previewVisible = false;
    promptLibraryState.selectedKey = "";
    renderPromptLibrary();
    return;
  }
  promptLibraryState.selectedKey = item.key;
  if (button.dataset.libraryAction === "preview") promptLibraryState.previewVisible = true;
  renderPromptLibrary();
});

$("#promptLibraryPreview")?.addEventListener("click", e => {
  const button = e.target.closest("[data-library-action]");
  if (!button) return;
  if (button.dataset.libraryAction === "close-preview") {
    promptLibraryState.previewVisible = false;
    promptLibraryState.selectedKey = "";
    renderPromptLibrary();
    return;
  }
  if (button.dataset.libraryAction === "use") {
    applyPromptLibraryItem(promptLibraryItemByKey(button.dataset.libraryKey));
  }
});

$("#promptLibraryPrev")?.addEventListener("click", () => {
  promptLibraryState.page -= 1;
  renderPromptLibrary();
});

$("#promptLibraryNext")?.addEventListener("click", () => {
  promptLibraryState.page += 1;
  renderPromptLibrary();
});

// ── Platform / Country / Language Cascade ──

let platformConfig = null;

async function loadPlatformConfig() {
  try {
    const r = await fetch("api/platforms");
    platformConfig = await r.json();
  } catch (e) {
    platformConfig = {};
  }
  initPlatformSelect();
}

function initPlatformSelect() {
  const sel = $("#platformSelect");
  sel.innerHTML = "";
  Object.entries(platformConfig || {}).forEach(([key, cfg]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = `${cfg.label}（${cfg.region}）`;
    sel.appendChild(opt);
  });
  sel.value = getDefaultPlatformKey();
  updateCountrySelect();
}

function updateCountrySelect() {
  const platform = $("#platformSelect").value;
  const cfg = platformConfig[platform];
  if (!cfg) return;

  const sel = $("#countrySelect");
  sel.innerHTML = "";
  Object.entries(cfg.countries).forEach(([key, c]) => {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = c.label;
    opt.dataset.lang = c.lang;
    opt.dataset.langCode = c.lang_code;
    sel.appendChild(opt);
  });

  const countryCount = Object.keys(cfg.countries).length;
  sel.disabled = countryCount <= 1;
  sel.style.opacity = countryCount <= 1 ? "0.6" : "1";
  sel.value = Object.keys(cfg.countries)[0];
  updateLangDisplay();
}

function updateLangDisplay() {
  const opt = $("#countrySelect").selectedOptions[0];
  if (opt) {
    $("#langSelect").innerHTML = `<option>${opt.dataset.lang}</option>`;
  }
}

$("#platformSelect").addEventListener("change", () => { platformUserSelected = true; updateCountrySelect(); saveState(); renderQualityCheckPanel(); });
$("#countrySelect").addEventListener("change", () => { updateLangDisplay(); saveState(); renderQualityCheckPanel(); });
$("#ratioSelect").addEventListener("change", () => {
  updateResultAspectRatio();
  saveState();
  updateResultsPlaceholders();
  renderQualityCheckPanel();
});
$("#analyzerSelect").addEventListener("change", () => { refreshSelectedModels("#analyzerSelect", "#analyzerModelSelect"); saveState(); });
$("#providerSelect").addEventListener("change", () => { refreshSelectedModels("#providerSelect", "#imageModelSelect"); saveState(); });
$("#analyzerModelSelect").addEventListener("change", saveState);
$("#imageModelSelect").addEventListener("change", saveState);
$("#translationAnalyzer").addEventListener("change", () => refreshSelectedModels("#translationAnalyzer", "#translationAnalyzerModel"));
$("#translationProvider").addEventListener("change", () => refreshSelectedModels("#translationProvider", "#translationImageModel"));
$("#productName").addEventListener("input", saveState);
if ($("#themeToggleBtn")) $("#themeToggleBtn").addEventListener("click", () => {
  const next = document.body.dataset.theme === "dark" ? "fresh" : "dark";
  applyTheme(next);
});
if ($("#spuIdInput")) $("#spuIdInput").addEventListener("input", saveState);
if ($("#spuSkuCountInput")) $("#spuSkuCountInput").addEventListener("change", () => {
  const input = $("#spuSkuCountInput");
  input.value = getSpuSkuCount();
  latestSpuPromptGroups = [];
  latestSpuSkus = [];
  resizeSpuSkuImageGroups(getSpuSkuCount());
  renderSpuSkuUploadGrid();
  saveState();
  checkGenerateReady();
  updateSpuCountHint();
  updateResultsPlaceholders();
  updatePromptQualityHint();
});
if ($("#spuSkuInput")) $("#spuSkuInput").addEventListener("input", () => {
  latestSpuPromptGroups = [];
  latestSpuSkus = [];
  const raw = ($("#spuSkuInput")?.value || "").trim();
  const lines = raw ? raw.split(/\r?\n/).map(line => line.trim()).filter(Boolean) : [];
  if ($("#spuSkuCountInput") && lines.length > getSpuSkuCount()) {
    $("#spuSkuCountInput").value = Math.min(lines.length, 12);
  }
  renderSpuSkuUploadGrid();
  saveState();
  checkGenerateReady();
  updateSpuCountHint();
  updateResultsPlaceholders();
  updatePromptQualityHint();
});

// ── Upload ──

function resizeSpuSkuImageGroups(count) {
  const next = Math.min(Math.max(parseInt(count, 10) || 1, 1), 12);
  while (spuSkuImageGroups.length < next) {
    spuSkuImageGroups.push({ images: [], batchId: 0 });
  }
  if (spuSkuImageGroups.length > next) {
    spuSkuImageGroups = spuSkuImageGroups.slice(0, next);
  }
}

function setSpuSkuDirty() {
  latestSpuPromptGroups = [];
  latestSpuSkus = [];
  latestSpuDesignPlan = null;
  professionalWriteOptions = [];
  professionalWriteSelectedIndex = 0;
  professionalWriteCacheKey = "";
  updateProfessionalUploadCount();
  checkGenerateReady();
  updateSpuCountHint();
  updatePromptQualityHint();
  saveState();
}

function renderSpuSkuUploadGrid() {
  const grid = $("#spuSkuUploadGrid");
  if (!grid) return;
  const count = getSpuSkuCount();
  resizeSpuSkuImageGroups(count);
  const labelLines = getSpuSkuNameLines();
  grid.innerHTML = Array.from({ length: count }, (_, index) => {
    const group = spuSkuImageGroups[index] || { images: [] };
    const images = Array.isArray(group.images) ? group.images : [];
    const ready = images.filter(img => img.base64).length;
    const uploading = images.filter(img => img.uploading).length;
    const failed = images.filter(img => img.error).length;
    const statusText = failed
      ? `${ready}/${Math.max(images.length, 1)} 张 · ${failed} 失败`
      : uploading
        ? `${ready}/${Math.max(images.length, 1)} 张 · 上传中`
        : `${ready}/${Math.max(images.length, 1)} 张`;
    const label = labelLines[index] || "";
    const thumbs = images.length
      ? images.map((img, imgIndex) => `
          <div class="spu-sku-thumb ${img.uploading ? "uploading" : ""} ${img.error ? "error" : ""}">
            ${img.preview ? `<img src="${img.preview}" alt="${esc(img.name || `SKU ${index + 1} 图${imgIndex + 1}`)}">` : `<span>上传中</span>`}
            ${img.uploading ? `<small>上传中</small>` : ""}
            ${img.error ? `<small>${esc(img.error)}</small>` : ""}
            <button type="button" class="spu-sku-remove" data-sku-index="${index}" data-image-index="${imgIndex}" title="移除">×</button>
          </div>
        `).join("")
      : `<div class="spu-sku-empty">上传这个 SKU 的颜色、角度、细节参考图</div>`;
    return `
      <section class="spu-sku-card" data-sku-index="${index}">
        <div class="spu-sku-card-head">
          <strong>SKU ${index + 1}</strong>
          <span class="${failed ? "has-error" : ""}">${statusText}</span>
        </div>
        <input type="text" class="input-dark spu-sku-label-input" data-sku-index="${index}" value="${esc(label)}" placeholder="可选名称，如 A / 浅木纹">
        <div class="spu-sku-drop" data-sku-index="${index}" tabindex="0">
          <input type="file" class="spu-sku-file-input" data-sku-index="${index}" accept="image/*" multiple hidden>
          <div class="spu-sku-thumbs">${thumbs}</div>
          <button type="button" class="btn btn-xs btn-outline spu-sku-upload-btn" data-sku-index="${index}">添加图片</button>
        </div>
      </section>
    `;
  }).join("");

  grid.querySelectorAll(".spu-sku-label-input").forEach(input => {
    input.addEventListener("input", () => {
      const labels = Array.from($$("#spuSkuUploadGrid .spu-sku-label-input"))
        .map(el => el.value.trim());
      const textarea = $("#spuSkuInput");
      if (textarea) textarea.value = labels.join("\n").replace(/\n+$/, "");
      setSpuSkuDirty();
    });
  });
  grid.querySelectorAll(".spu-sku-upload-btn").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const index = Number(btn.dataset.skuIndex);
      const input = grid.querySelector(`.spu-sku-file-input[data-sku-index="${index}"]`);
      if (input) input.click();
    });
  });
  grid.querySelectorAll(".spu-sku-drop").forEach(el => {
    el.addEventListener("click", (e) => {
      if (e.target.closest(".spu-sku-remove")) return;
      if (e.target.closest(".spu-sku-upload-btn")) return;
      const index = Number(el.dataset.skuIndex);
      const input = grid.querySelector(`.spu-sku-file-input[data-sku-index="${index}"]`);
      if (input) input.click();
    });
    el.addEventListener("dragover", (e) => {
      e.preventDefault();
      el.closest(".spu-sku-card")?.classList.add("dragover");
    });
    el.addEventListener("dragleave", () => {
      el.closest(".spu-sku-card")?.classList.remove("dragover");
    });
    el.addEventListener("drop", (e) => {
      e.preventDefault();
      el.closest(".spu-sku-card")?.classList.remove("dragover");
      const files = Array.from(e.dataTransfer.files).filter(f => f.type.startsWith("image/"));
      if (files.length) handleSpuSkuFiles(Number(el.dataset.skuIndex), files);
    });
  });
  grid.querySelectorAll(".spu-sku-file-input").forEach(input => {
    input.addEventListener("change", () => {
      const files = Array.from(input.files).filter(f => f.type.startsWith("image/"));
      if (files.length) handleSpuSkuFiles(Number(input.dataset.skuIndex), files);
      input.value = "";
    });
  });
  grid.querySelectorAll(".spu-sku-remove").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const skuIndex = Number(btn.dataset.skuIndex);
      const imageIndex = Number(btn.dataset.imageIndex);
      const group = spuSkuImageGroups[skuIndex];
      if (group && Array.isArray(group.images)) {
        group.images.splice(imageIndex, 1);
        renderSpuSkuUploadGrid();
        setSpuSkuDirty();
      }
    });
  });
}

function handleSpuSkuFiles(skuIndex, files) {
  if (!files.length || !Number.isFinite(skuIndex)) return;
  resizeSpuSkuImageGroups(getSpuSkuCount());
  const group = spuSkuImageGroups[skuIndex];
  if (!group) return;
  group.images = group.images || [];
  professionalWriteOptions = [];
  professionalWriteSelectedIndex = 0;
  professionalWriteCacheKey = "";

  files.forEach(file => {
    const record = { name: file.name, preview: "", base64: "", uploading: true };
    group.images.push(record);
    const reader = new FileReader();
    reader.onload = () => {
      if (!group.images.includes(record)) return;
      record.preview = reader.result;
      renderSpuSkuUploadGrid();
    };
    reader.readAsDataURL(file);

    const fd = new FormData();
    fd.append("image", file);
    fetch("api/upload", { method: "POST", body: fd })
      .then(r => r.json())
      .then(data => {
        if (!group.images.includes(record)) return;
        record.uploading = false;
        if (data.ok) record.base64 = data.base64;
        else record.error = data.error || "上传失败";
        renderSpuSkuUploadGrid();
        setSpuSkuDirty();
      })
      .catch(e => {
        if (!group.images.includes(record)) return;
        record.uploading = false;
        record.error = e.message;
        renderSpuSkuUploadGrid();
        setSpuSkuDirty();
      });
  });
  renderSpuSkuUploadGrid();
  setSpuSkuDirty();
}

function syncProductImageState() {
  imageBase64List = productImageRecords.map(record => record.base64 || "");
  const readyRecords = productImageRecords.filter(record => record.base64);
  if (!readyRecords.some(record => record.id === activeProductImageId)) {
    activeProductImageId = readyRecords[0]?.id || "";
  }
  const active = readyRecords.find(record => record.id === activeProductImageId) || readyRecords[0];
  imageBase64 = active?.base64 || null;
}

function clearAnalysisAfterProductImageChange() {
  latestProfessionalDesignPlan = null;
  latestSpuDesignPlan = null;
  latestSpuPromptGroups = [];
  latestSpuSkus = [];
  professionalWriteOptions = [];
  professionalWriteSelectedIndex = 0;
  professionalWriteCacheKey = "";
  clearProfessionalCopyCheck();
  renderPromptFields(Array(getPromptLabels().length).fill(""));
  if (isPlanningWorkflow()) {
    setProfessionalStage("input");
    const panel = $("#professionalPlanPanel");
    if (panel) panel.style.display = "none";
    $("#professionalPlanPreview").textContent = "";
    renderProfessionalPlanSummary(null);
  }
}

function renderProductUploadThumbs() {
  const thumbs = $("#uploadThumbs");
  if (!thumbs) return;
  syncProductImageState();

  thumbs.innerHTML = productImageRecords.map((record, index) => {
    const active = record.id === activeProductImageId ? " active-thumb" : "";
    const uploading = record.uploading ? " uploading" : "";
    const error = record.error ? " error" : "";
    const body = record.preview
      ? `<img src="${record.preview}" alt="${esc(record.name || `产品图${index + 1}`)}">`
      : `<span>${record.error ? "失败" : "上传中"}</span>`;
    return `
      <div class="product-upload-thumb${active}${uploading}${error}" data-index="${index}" title="${esc(record.name || "")}">
        ${body}
        <button type="button" class="product-upload-remove" data-index="${index}" title="删除这张图片">×</button>
      </div>
    `;
  }).join("");

  thumbs.querySelectorAll(".product-upload-thumb").forEach(item => {
    item.addEventListener("click", (e) => {
      e.stopPropagation();
      if (e.target.closest(".product-upload-remove")) return;
      const record = productImageRecords[Number(item.dataset.index)];
      if (!record || !record.base64) return;
      activeProductImageId = record.id;
      renderProductUploadThumbs();
      checkGenerateReady();
      updateProfessionalUploadCount();
    });
  });
  thumbs.querySelectorAll(".product-upload-remove").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      removeProductImage(Number(btn.dataset.index));
    });
  });

  const done = productImageRecords.filter(record => record.base64).length;
  const total = productImageRecords.length;
  $("#uploadCount").textContent = total ? `已上传 ${done}/${total}` : "";
  $("#uploadPlaceholder").style.display = total ? "none" : "";
  $("#uploadPreview").style.display = total ? "flex" : "none";
  updateProfessionalUploadCount();
}

function removeProductImage(index) {
  if (!Number.isFinite(index) || !productImageRecords[index]) return;
  const [removed] = productImageRecords.splice(index, 1);
  if (removed?.id === activeProductImageId) {
    activeProductImageId = "";
  }
  syncProductImageState();
  renderProductUploadThumbs();
  clearAnalysisAfterProductImageChange();
  fileInput.value = "";
  checkGenerateReady();
  updatePromptQualityHint();
  renderQualityCheckPanel();
  saveState();
}

const uploadZone = $("#uploadZone");
const fileInput = $("#fileInput");

$("#newTaskBtn").addEventListener("click", () => {
  if (document.body.dataset.imageMode === "translate") { $("#translationNew").click(); return; }
  if (currentJobId && !confirm("当前任务还在生成中，确定清空并进入下一批商品？")) return;
  clearCurrentTask();
});

uploadZone.addEventListener("click", (e) => {
  if (e.target.closest(".upload-preview")) return;
  fileInput.click();
});
$("#changeBtn").addEventListener("click", (e) => { e.stopPropagation(); fileInput.click(); });

uploadZone.addEventListener("dragover", (e) => { e.preventDefault(); uploadZone.classList.add("dragover"); });
uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("dragover"));
uploadZone.addEventListener("drop", (e) => {
  e.preventDefault(); uploadZone.classList.remove("dragover");
  const files = Array.from(e.dataTransfer.files).filter(f => f.type.startsWith("image/"));
  if (files.length) handleFiles(files);
});

fileInput.addEventListener("change", () => {
  const files = Array.from(fileInput.files).filter(f => f.type.startsWith("image/"));
  if (files.length) handleFiles(files);
});

function handleFiles(files) {
  if (!files.length) return;
  const batchId = ++uploadBatchId;
  clearAnalysisAfterProductImageChange();

  imageBase64List = [];
  imageBase64 = null;
  activeProductImageId = "";
  productImageRecords = [];

  files.forEach((file, idx) => {
    const record = {
      id: `${batchId}_${idx}_${Date.now()}`,
      name: file.name,
      preview: "",
      base64: "",
      uploading: true,
      error: ""
    };
    productImageRecords.push(record);

    const reader = new FileReader();
    reader.onload = () => {
      if (batchId !== uploadBatchId) return;
      if (!productImageRecords.includes(record)) return;
      record.preview = reader.result;
      renderProductUploadThumbs();
    };
    reader.readAsDataURL(file);

    const fd = new FormData();
    fd.append("image", file);
    fetch("api/upload", { method: "POST", body: fd })
      .then(r => r.json())
      .then(d => {
        if (batchId !== uploadBatchId) return;
        if (!productImageRecords.includes(record)) return;
        record.uploading = false;
        if (d.ok) {
          record.base64 = d.base64;
          if (!activeProductImageId) activeProductImageId = record.id;
        } else {
          record.error = d.error || "上传失败";
        }
        renderProductUploadThumbs();
        checkGenerateReady();
        const done = productImageRecords.filter(record => record.base64).length;
        if (done > 0) $("#aiPromptsBtn").disabled = false;
        saveState();
      })
      .catch(e => {
        if (batchId !== uploadBatchId) return;
        if (!productImageRecords.includes(record)) return;
        record.uploading = false;
        record.error = e.message || "上传失败";
        renderProductUploadThumbs();
        checkGenerateReady();
        saveState();
      });
  });

  renderProductUploadThumbs();
  saveState();
}

// ── AI Prompts ──

async function generateQuickPrompts() {
  if (!ensurePrimaryImageSelected()) return;
  const btn = $("#aiPromptsBtn");
  btn.disabled = true;
  btn.textContent = "AI 分析中...";
  $("#promptsStatus").textContent = "正在分析商品图片...";

  try {
    const body = buildAnalysisBody();

    const r = await fetch("api/prompts", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    const d = await r.json();
    const prompts = d.prompts || [];
    if (d.listing && Object.keys(d.listing).length) {
      renderListing(d.listing, body.langLabel || body.lang || "目标语言", body.lang || "");
    }
    renderPromptFields(prompts);
    if (prompts.length > 0 && !prompts[0].startsWith("(")) {
      $("#promptsStatus").textContent = `已生成 ${prompts.length} 条提示词`;
      checkGenerateReady();
    } else {
      $("#promptsStatus").textContent = "AI分析失败，请手动输入";
    }
  } catch (e) {
    $("#promptsStatus").textContent = "请求失败: " + e.message;
  }
  btn.disabled = false;
  btn.textContent = "AI 分析生成提示词";
}

async function generateProfessionalPrompts() {
  if (!ensurePrimaryImageSelected()) {
    $("#promptsStatus").textContent = "请先上传产品图，再分析产品。";
    checkGenerateReady();
    return;
  }
  if (isSpuWorkflow() && getSpuSkuCount() < 1) {
    $("#promptsStatus").textContent = "请先设置至少 1 个 SKU。";
    checkGenerateReady();
    return;
  }
  const btn = $("#aiPromptsBtn");
  const workflowLabel = getWorkflowLabel();
  const designPlanUrl = isSpuWorkflow() ? "api/spu/design-plan" : "api/professional/design-plan";
  btn.disabled = true;
  btn.textContent = "方案生成中...";
  $("#promptsStatus").textContent = isSpuWorkflow() ? "正在生成 SPU 视觉母版..." : "正在生成专业设计方案...";
  $("#professionalPlanPanel").style.display = "none";
  $("#professionalPlanPreview").textContent = "";
  renderProfessionalPlanSummary(null);
  setProfessionalStage("analyzing");
  setProfessionalPlanEditing(false);
  clearProfessionalPlanError();
  clearProfessionalCopyCheck();
  if (isSpuWorkflow()) {
    latestSpuPromptGroups = [];
    latestSpuSkus = [];
  }

  try {
    const analysisBody = isSpuWorkflow() ? buildSpuDesignPlanBody() : buildProfessionalDesignPlanBody();
    const planResp = await fetch(designPlanUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(analysisBody)
    });
    const planData = await readApiJson(planResp, "设计方案生成失败");

    const designPlan = planData.design_plan;
    if (!designPlan) throw new Error(`${workflowLabel}模式未返回 design_plan`);
    renderProfessionalPlan(designPlan);
    const skuCount = isSpuWorkflow() ? getSpuSkuCount() : 1;
    const plannedCount = (getPlanImages(designPlan).length || getImageCount()) * skuCount;
    renderPromptFields(Array(plannedCount).fill(""));

    if (isSpuWorkflow()) {
      await regenerateProfessionalPromptsFromPlan(
        designPlan,
        "SPU视觉母版已生成，正在拆分每个 SKU 的最终生图提示词..."
      );
    } else {
      setGenerateButtons(false, getGenerateText());
      $("#promptsStatus").textContent = "设计规划已生成，请先检查并确认规划，再进入专业生图。";
    }
  } catch (e) {
    $("#promptsStatus").textContent = `${workflowLabel}模式失败: ${e.message}。可重试或切回快速模式。`;
  }

  btn.disabled = false;
  btn.textContent = isSpuWorkflow() ? "生成SPU视觉方案" : "生成专业设计方案";
}

async function regenerateProfessionalPromptsFromPlan(designPlan, pendingText) {
  if (!designPlan) throw new Error("缺少 design_plan，无法生成提示词");
  $("#promptsStatus").textContent = pendingText || "正在基于设计方案重新生成提示词...";
  const isSpu = isSpuWorkflow();
  if (isSpu && getSpuSkuCount() < 1) {
    throw new Error("SPU模式需要至少 1 个 SKU");
  }
  const promptResp = await fetch(isSpu ? "api/spu/prompts" : "api/professional/prompts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(isSpu ? buildSpuPromptBody(designPlan) : buildProfessionalPromptBody(designPlan))
  });
  const promptData = await readApiJson(promptResp, `${getWorkflowLabel()}提示词生成失败`);

  const prompts = promptData.prompts || [];
  latestSpuPromptGroups = isSpu ? (promptData.prompt_groups || []) : [];
  latestSpuSkus = isSpu ? (promptData.skus || parseSpuSkus()) : [];
  if (isSpu) renderProfessionalPlanSummary(designPlan);
  renderPromptFields(prompts);
  if (prompts.length > 0) {
    setProfessionalStage("plan");
    $("#promptsStatus").textContent = isSpu
      ? `SPU模式已生成 ${prompts.length} 条提示词，覆盖 ${latestSpuPromptGroups.length || latestSpuSkus.length} 个 SKU`
      : `专业模式已生成 ${prompts.length} 条提示词`;
    await runProfessionalCopyCheck(designPlan, prompts);
    checkGenerateReady();
  } else {
    $("#promptsStatus").textContent = `${getWorkflowLabel()}模式未返回提示词，请重试或切回快速模式。`;
    throw new Error(`${getWorkflowLabel()}模式未返回可提交的提示词`);
  }
}

$("#aiPromptsBtn").addEventListener("click", async () => {
  if (isPlanningWorkflow()) {
    await generateProfessionalPrompts();
  } else {
    await generateQuickPrompts();
  }
});

$("#copyDesignPlanBtn").addEventListener("click", async () => {
  const plan = getActiveDesignPlan();
  if (!plan) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify(plan, null, 2));
    $("#promptsStatus").textContent = `已复制${getWorkflowLabel()}设计方案`;
  } catch (e) {
    $("#promptsStatus").textContent = "复制设计方案失败: " + e.message;
  }
});

$("#editDesignPlanBtn").addEventListener("click", () => {
  if (!getActiveDesignPlan()) return;
  setProfessionalPlanEditing(true);
});

$("#cancelDesignPlanBtn").addEventListener("click", () => {
  setProfessionalPlanEditing(false);
});

$("#applyDesignPlanBtn").addEventListener("click", async () => {
  if (!isPlanningWorkflow()) return;
  const btn = $("#applyDesignPlanBtn");
  let editedPlan;
  try {
    clearProfessionalPlanError();
    editedPlan = parseProfessionalPlanEditor();
  } catch (e) {
    showProfessionalPlanError("JSON 解析失败: " + e.message);
    $("#promptsStatus").textContent = "设计方案 JSON 有误，请修正后再应用。快速模式不受影响。";
    setProfessionalPlanEditing(true);
    return;
  }

  try {
    setActiveDesignPlan(editedPlan);
    renderProfessionalPlan(editedPlan);
    const skuCount = isSpuWorkflow() ? Math.max(getSpuSkuCount(), 1) : 1;
    renderPromptFields(Array((getPlanImages(editedPlan).length || getImageCount()) * skuCount).fill(""));
    setGenerateButtons(false, getGenerateText());
    $("#promptsStatus").textContent = `已应用${getWorkflowLabel()}设计规划，请确认规划后再生成提示词。`;
  } catch (e) {
    $("#promptsStatus").textContent = "应用设计规划失败: " + e.message;
  } finally {
    btn.disabled = false;
  }
});

$("#confirmDesignPlanBtn").addEventListener("click", async () => {
  const plan = getActiveDesignPlan();
  if (!isPlanningWorkflow() || !plan) return;
  const btn = $("#confirmDesignPlanBtn");
  btn.disabled = true;
  btn.textContent = "确认中...";
  try {
    await regenerateProfessionalPromptsFromPlan(
      plan,
      isSpuWorkflow() ? "已确认SPU视觉方案，正在按 SKU 拆分生图提示词..." : "已确认设计规划，正在拆分专业生图提示词..."
    );
    $("#promptsStatus").textContent = isSpuWorkflow()
      ? "SPU视觉方案已确认，可提交多 SKU 生图任务。"
      : "设计规划已确认，可提交专业生图任务。";
  } catch (e) {
    $("#promptsStatus").textContent = "确认规划失败: " + e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = "确认规划";
  }
});

function renderProfessionalWriteOptions() {
  const tabs = $("#professionalWriteTabs");
  const preview = $("#professionalWritePreview");
  if (!tabs || !preview) return;
  tabs.innerHTML = professionalWriteOptions.map((option, idx) => `
    <button class="professional-write-tab ${idx === professionalWriteSelectedIndex ? "active" : ""}" type="button" data-index="${idx}">
      ${esc(option.title || `方案${idx + 1}`)}
    </button>
  `).join("");
  const selected = professionalWriteOptions[professionalWriteSelectedIndex] || {};
  preview.value = selected.content || "";
  tabs.querySelectorAll(".professional-write-tab").forEach(btn => {
    btn.addEventListener("click", () => {
      professionalWriteOptions[professionalWriteSelectedIndex] = {
        ...(professionalWriteOptions[professionalWriteSelectedIndex] || {}),
        content: preview.value
      };
      professionalWriteSelectedIndex = Number(btn.dataset.index) || 0;
      renderProfessionalWriteOptions();
    });
  });
}

function getProfessionalWriteCacheKey() {
  const uploaded = getActiveReferenceImages().map(v => String(v || "").length);
  return JSON.stringify({
    workflow: promptWorkflow,
    mode: currentMode,
    platform: $("#platformSelect").value,
    country: $("#countrySelect").value,
    product: getEffectiveProductName(),
    extra: $("#extraInfo").value.trim(),
    spuId: isSpuWorkflow() ? getSpuId() : "",
    skuCount: isSpuWorkflow() ? getSpuSkuCount() : 0,
    skus: isSpuWorkflow() ? parseSpuSkus().map(sku => sku.sku_label || sku.sku_delta || "") : [],
    skuImages: isSpuWorkflow() ? getSpuSkuImageSignature() : [],
    images: uploaded.length ? uploaded : [String(imageBase64 || "").length]
  });
}

function getProfessionalWriteEndpoint() {
  return isSpuWorkflow() ? "api/spu/write-options" : "api/professional/write-options";
}

function buildProfessionalWriteBody() {
  return isSpuWorkflow() ? buildSpuDesignPlanBody() : buildProfessionalDesignPlanBody();
}

function showProfessionalWriteOptionsModal() {
  const modal = $("#professionalWriteModal");
  const status = $("#professionalWriteStatus");
  renderProfessionalWriteOptions();
  if (status) status.textContent = isSpuWorkflow()
    ? "请选择一个 SPU 帮写方案，可直接编辑后确认。"
    : "请选择一个方案，可直接编辑后确认。";
  showUiModal(modal);
}

async function fetchProfessionalWriteOptions(forceRefresh = false) {
  if (!ensurePrimaryImageSelected()) {
    alert("请先上传产品图");
    return;
  }
  const cacheKey = getProfessionalWriteCacheKey();
  if (!forceRefresh && professionalWriteOptions.length && professionalWriteCacheKey === cacheKey) {
    showProfessionalWriteOptionsModal();
    return;
  }
  const modal = $("#professionalWriteModal");
  const status = $("#professionalWriteStatus");
  const preview = $("#professionalWritePreview");
  const btn = $("#professionalAiWriteBtn");
  const regenBtn = $("#professionalWriteRegenerate");
  if (btn) {
    btn.disabled = true;
    btn.textContent = isSpuWorkflow() ? "SPU帮写中..." : "AI帮写中...";
  }
  if (regenBtn) regenBtn.disabled = true;
  professionalWriteOptions = [];
  professionalWriteSelectedIndex = 0;
  renderProfessionalWriteOptions();
  if (status) status.textContent = isSpuWorkflow()
    ? "正在生成 3 套 SPU 视觉母版方案..."
    : "正在生成 3 套可选方案...";
  if (preview) preview.value = "";
  showUiModal(modal);
  try {
    const resp = await fetch(getProfessionalWriteEndpoint(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildProfessionalWriteBody())
    });
    const data = await readApiJson(resp, "AI帮写方案生成失败");
    professionalWriteOptions = (data.options || []).slice(0, 3);
    professionalWriteSelectedIndex = 0;
    professionalWriteCacheKey = cacheKey;
    if (!professionalWriteOptions.length) throw new Error("未返回可用方案");
    renderProfessionalWriteOptions();
    if (status) status.textContent = isSpuWorkflow()
      ? "请选择一个 SPU 帮写方案，可直接编辑后确认。"
      : "请选择一个方案，可直接编辑后确认。";
  } catch (e) {
    if (status) status.textContent = "AI帮写失败: " + e.message;
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "AI 帮写";
    }
    if (regenBtn) regenBtn.disabled = false;
  }
}

$("#professionalAiWriteBtn").addEventListener("click", (e) => {
  if (!isPlanningWorkflow()) return;
  e.preventDefault();
  fetchProfessionalWriteOptions(false);
});

$("#professionalWriteClose").addEventListener("click", () => hideUiModal($("#professionalWriteModal")));
$("#professionalWriteCancel").addEventListener("click", () => hideUiModal($("#professionalWriteModal")));
$("#professionalWriteModal").addEventListener("click", (e) => {
  if (e.target === $("#professionalWriteModal")) hideUiModal($("#professionalWriteModal"));
});
$("#professionalWriteRegenerate").addEventListener("click", () => fetchProfessionalWriteOptions(true));
$("#professionalWriteApply").addEventListener("click", () => {
  const preview = $("#professionalWritePreview");
  if (!preview || !preview.value.trim()) return;
  professionalWriteOptions[professionalWriteSelectedIndex] = {
    ...(professionalWriteOptions[professionalWriteSelectedIndex] || {}),
    content: preview.value
  };
  $("#extraInfo").value = preview.value.trim();
  setActiveDesignPlan(null);
  latestSpuPromptGroups = [];
  latestSpuSkus = [];
  setProfessionalStage("input");
  const planPanel = $("#professionalPlanPanel");
  if (planPanel) planPanel.style.display = "none";
  $("#professionalPlanPreview").textContent = "";
  renderProfessionalPlanSummary(null);
  clearProfessionalCopyCheck();
  saveState();
  hideUiModal($("#professionalWriteModal"));
  $("#promptsStatus").textContent = "已写入所选 AI 帮写方案，可继续编辑后分析产品。";
});

// ── Type Allocation ──

function updateTypeCountInputs(n) {
  const counts = {};
  TYPE_ORDER.forEach(t => counts[t] = 0);
  if (n >= 1) counts["主图"] = 1;
  getTypeCountInputs().forEach(inp => {
    inp.value = counts[inp.dataset.type] || 0;
    inp.max = n;
  });
  syncTypeCountUi();
  if (typeof syncQuickSetTemplateUi === "function") syncQuickSetTemplateUi();
}

const QUICK_SET_TEMPLATES = {
  "1": { "主图": 1, "卖点图": 0, "场景图": 0, "尺寸图": 0, "信息图": 0, "对比图": 0, "配件清单图": 0 },
  "5": { "主图": 1, "卖点图": 2, "场景图": 1, "尺寸图": 0, "信息图": 1, "对比图": 0, "配件清单图": 0 },
  "8": { "主图": 1, "卖点图": 2, "场景图": 2, "尺寸图": 1, "信息图": 1, "对比图": 1, "配件清单图": 0 },
};

function syncQuickSetTemplateUi() {
  const counts = {};
  TYPE_ORDER.forEach(t => { counts[t] = 0; });
  getTypeCountInputs().forEach(inp => {
    counts[inp.dataset.type] = Math.max(0, parseInt(inp.value, 10) || 0);
  });
  const breakdownEl = $("#quickSetBreakdown");
  if (breakdownEl) {
    const parts = TYPE_ORDER.filter(t => counts[t] > 0).map(t => `${t}×${counts[t]}`);
    breakdownEl.textContent = parts.length ? parts.join(" · ") : "主图×1";
  }
  $$(".quick-set-pill[data-quick-tpl]").forEach(btn => {
    const tpl = QUICK_SET_TEMPLATES[btn.dataset.quickTpl];
    const matched = tpl && TYPE_ORDER.every(t => Number(counts[t] || 0) === Number(tpl[t] || 0));
    btn.classList.toggle("active", Boolean(matched));
  });
}

$$(".quick-set-pill[data-quick-tpl]").forEach(btn => {
  btn.addEventListener("click", () => {
    const tpl = QUICK_SET_TEMPLATES[btn.dataset.quickTpl];
    if (!tpl) return;
    getTypeCountInputs().forEach(inp => {
      inp.value = Math.max(0, Number(tpl[inp.dataset.type] || 0));
    });
    applyTypeCountChange();
  });
});

$$("#typeCounts .type-count-btn").forEach(btn => {
  btn.addEventListener("click", (e) => {
    const item = e.currentTarget.closest(".type-count-item");
    const input = item?.querySelector(".type-count-input");
    if (!input) return;
    const step = parseInt(e.currentTarget.dataset.step) || 0;
    setTypeCountValue(input.dataset.type, (parseInt(input.value) || 0) + step);
    syncQuickSetTemplateUi();
  });
});

$("#countPickerToggle").addEventListener("click", (e) => {
  e.preventDefault();
  e.stopPropagation();
  if (!isTypeCountPickerEnabled()) return;
  if ($("#typeCounts").hidden) openTypeCountPopover();
  else closeTypeCountPopover();
});

$("#typeCounts").addEventListener("click", (e) => {
  e.stopPropagation();
});

document.addEventListener("click", (e) => {
  const picker = $("#countPicker");
  if (!picker || picker.contains(e.target)) return;
  closeTypeCountPopover();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeTypeCountPopover();
});

function renderPromptFields(prompts) {
  const grid = $("#promptsGrid");
  const labels = getPromptLabels();

  const sourcePrompts = Array.isArray(prompts) ? prompts : [];
  const firstPrompt = sourcePrompts[0];
  const isError = typeof firstPrompt === "string" && firstPrompt.startsWith("(");
  const slotCount = Math.max(labels.length, 1);
  const rawPrompts = sourcePrompts.map(p => String(p ?? "").trim());
  let effectivePrompts = isError ? Array(slotCount).fill("") : rawPrompts;
  if (effectivePrompts.length > slotCount) {
    effectivePrompts = effectivePrompts.slice(0, slotCount - 1).concat([
      effectivePrompts.slice(slotCount - 1).join("\n")
    ]);
  }
  while (effectivePrompts.length < slotCount) effectivePrompts.push("");

  grid.innerHTML = Array.from({ length: slotCount }, (_, i) => `
    <div class="prompt-item">
      <label>${labels[i] || `图${i + 1}`}</label>
      <div class="prompt-row">
        <textarea id="prompt${i}" placeholder="${isError ? "AI分析失败，请手动输入..." : "AI生成后自动填入..."}">${esc(effectivePrompts[i] || "")}</textarea>
      </div>
      <button class="btn btn-xs btn-outline prompt-expand-btn" data-idx="${i}" title="展开编辑">↗</button>
    </div>
  `).join("");

  grid.querySelectorAll("textarea").forEach(el => el.addEventListener("input", () => {
    checkGenerateReady();
    updatePromptQualityHint();
    renderQualityCheckPanel();
  }));
  grid.querySelectorAll(".prompt-expand-btn").forEach(btn => {
    btn.addEventListener("click", () => openPromptModal(parseInt(btn.dataset.idx)));
  });
  checkGenerateReady();
  updatePromptQualityHint();
  renderQualityCheckPanel();
}

function renderListing(listing, targetLabel, langCode) {
  currentListingTargetLabel = targetLabel || "目标语言";
  currentListingLangCode = langCode || "";
  const data = listing || {};
  const zh = data.zh || {};
  const target = data.target || {};

  $("#listingPanel").style.display = "block";
  const keywordSummary = $("#listingKeywordsSummary");
  const keywordValue = $("#listingTargetKeywords").value.trim();
  if (keywordSummary) {
    keywordSummary.textContent = keywordValue
      ? `本次生成已使用搜索关键词：${keywordValue}`
      : "本次未提供搜索关键词，可在上方输入后点击“重新生成”。";
    keywordSummary.style.display = "block";
  }
  $("#copyListingTargetBtn").textContent = `复制${currentListingTargetLabel}`;
  $("#listingTargetKeywords").placeholder = "手动输入关键词，以“,”分隔，如：壁灯,室内壁灯";
  $("#listingTargetTitle").placeholder = `AI生成${currentListingTargetLabel}标题，可编辑`;
  $("#listingTargetDescription").placeholder = `AI生成${currentListingTargetLabel}描述，可编辑`;

  if (zh.title !== undefined) $("#listingZhTitle").value = zh.title || "";
  if (zh.description !== undefined) $("#listingZhDescription").value = zh.description || "";
  if (target.title !== undefined) $("#listingTargetTitle").value = target.title || "";
  if (target.description !== undefined) $("#listingTargetDescription").value = target.description || "";
}

function getListingValues() {
  return {
    zh: {
      title: $("#listingZhTitle").value.trim(),
      description: $("#listingZhDescription").value.trim()
    },
    target: {
      title: $("#listingTargetTitle").value.trim(),
      description: $("#listingTargetDescription").value.trim(),
      keywords: $("#listingTargetKeywords").value.trim()
    }
  };
}

function formatListing(langKey) {
  const listing = getListingValues();
  if (langKey === "zh") {
    return `商品标题：${listing.zh.title}\n\n商品描述：\n${listing.zh.description}`;
  }

  const labels = TARGET_COPY_LABELS[currentListingLangCode] || ["Product title", "Product description", "Search keywords"];
  return `${labels[0]}: ${listing.target.title}\n\n${labels[1]}:\n${listing.target.description}\n\n${labels[2]}: ${listing.target.keywords}`;
}

async function copyListing(langKey) {
  try {
    await navigator.clipboard.writeText(formatListing(langKey));
    $("#promptsStatus").textContent = langKey === "zh" ? "已复制中文商品简介" : `已复制${currentListingTargetLabel}商品简介`;
  } catch (e) {
    alert("复制失败: " + e.message);
  }
}

$("#copyListingZhBtn").addEventListener("click", () => copyListing("zh"));
$("#copyListingTargetBtn").addEventListener("click", () => copyListing("target"));

$("#listingRegenerateBtn").addEventListener("click", async () => {
  if (!ensurePrimaryImageSelected()) return;
  const btn = $("#listingRegenerateBtn");
  btn.disabled = true;
  btn.textContent = "生成中...";
  $("#promptsStatus").textContent = "正在重新生成商品简介...";
  try {
    const body = buildAnalysisBody();
    const r = await fetch("api/listing", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "重新生成失败");
    renderListing(d.listing, body.langLabel || body.lang || currentListingTargetLabel, body.lang || currentListingLangCode);
    $("#promptsStatus").textContent = "商品简介已重新生成";
  } catch (e) {
    $("#promptsStatus").textContent = "商品简介生成失败，不影响提示词使用";
  }
  btn.disabled = false;
  btn.textContent = "重新生成";
});

let promptModalIdx = -1;
$("#promptModalClose").addEventListener("click", closePromptModal);
$("#promptModalCancel").addEventListener("click", closePromptModal);
$("#promptModalOverlay").addEventListener("click", (e) => { if (e.target === $("#promptModalOverlay")) closePromptModal(); });
$("#promptModalSave").addEventListener("click", () => {
  if (promptModalIdx >= 0) {
    const targetEl = $(`#prompt${promptModalIdx}`);
    if (targetEl) {
      targetEl.value = $("#promptModalText").value;
    }
    checkGenerateReady();
  }
  closePromptModal();
});

function updatePromptModalCharCount() {
  const countEl = $("#promptModalCharCount");
  const textEl = $("#promptModalText");
  if (!countEl || !textEl) return;
  countEl.textContent = `${textEl.value.length} 字`;
}

$("#promptModalText")?.addEventListener("input", updatePromptModalCharCount);

function openPromptModal(idx) {
  promptModalIdx = idx;
  $("#promptModalLabel").textContent = getPromptLabels()[idx] || `图${idx + 1}`;
  const textEl = $("#promptModalText");
  textEl.value = $(`#prompt${idx}`).value;
  textEl.scrollTop = 0;
  updatePromptModalCharCount();
  showUiModal($("#promptModalOverlay"));
}
function closePromptModal() {
  hideUiModal($("#promptModalOverlay"));
  promptModalIdx = -1;
}

// Poll Helper

function pollJob(jobId, { onProgress, onDone, onFailed, onError, interval = 1500, statusUrl = "api/status/{jobId}" }) {
  let timer = null;
  let stopped = false;
  let inFlight = false;

  const controller = {
    stop() {
      stopped = true;
      if (timer) clearTimeout(timer);
      timer = null;
    },
    isActive() {
      return !stopped && (inFlight || !!timer);
    }
  };

  async function check() {
    if (stopped) return;
    timer = null;
    inFlight = true;
    try {
      const sr = await fetch(jobStatusUrl(jobId, statusUrl));
      let job = {};
      try {
        job = await sr.json();
      } catch (e) {
        throw new Error(`状态响应不是有效 JSON（HTTP ${sr.status}）`);
      }
      if (!sr.ok) {
        throw new Error(job.error || `查询任务状态失败（HTTP ${sr.status}）`);
      }
      if (!job || typeof job !== "object") {
        throw new Error("任务状态响应格式错误");
      }

      if (onProgress) onProgress(job);

      const status = String(job.status || "").toLowerCase();
      const successStatuses = SUCCESS_JOB_STATUSES;
      const failureStatuses = FAILURE_JOB_STATUSES;
      if (successStatuses.has(status)) {
        stopped = true;
        if (onDone) onDone(job);
      } else if (failureStatuses.has(status)) {
        stopped = true;
        const failedResult = Array.isArray(job.results)
          ? job.results.find(result => result && !result.success && result.error)
          : null;
        const error = new Error(job.error || job.message || failedResult?.error || `任务${status}`);
        if (onFailed) onFailed(job, error);
        else if (onError) onError(error, job);
      } else {
        timer = setTimeout(check, interval);
      }
    } catch (e) {
      stopped = true;
      if (onError) onError(e);
    } finally {
      inFlight = false;
    }
  }
  check();
  return controller;
}

// Result Card Helper

function createResultCard(result, label, index = null) {
  const el = document.createElement("div");
  el.className = "result-card";
  if (index !== null && index !== undefined) el.dataset.index = String(index);

  if (result.success && result.url) {
    el.innerHTML = `
      <div class="card-check" data-action="check"></div>
      <div class="result-image-frame">
        <img src="${result.url}" alt="${label}" data-action="preview">
        <div class="result-hover-actions" aria-label="图片操作">
          <button class="result-hover-btn" type="button" data-url="${result.url}" data-label="${esc(label)}" data-action="preview" title="查看">查看</button>
          <button class="result-hover-btn" type="button" data-url="${result.url}" data-label="${esc(label)}" data-action="download" title="下载">下载</button>
          <button class="result-hover-btn" type="button" data-url="${result.url}" data-label="${esc(label)}" data-action="secondary-edit" title="编辑">编辑</button>
          <button class="result-hover-btn" type="button" data-index="${index === null || index === undefined ? "" : esc(String(index))}" data-action="regenerate" title="重新生成">重新生成</button>
        </div>
      </div>
      <div class="result-label">${label}</div>
      <div class="result-actions-inline">
        <button class="btn btn-xs btn-outline" data-url="${result.url}" data-label="${esc(label)}" data-action="preview">预览</button>
        <button class="btn btn-xs btn-outline" data-url="${result.url}" data-label="${esc(label)}" data-action="secondary-edit">二次</button>
        <button class="btn btn-xs btn-outline" data-url="${result.url}" data-label="${esc(label)}" data-action="download">下载</button>
      </div>`;

    el.querySelectorAll("button[data-action='preview']").forEach(btn => {
      btn.addEventListener("click", function() { openPreview(this.dataset.url); });
    });
    el.querySelector("img[data-action='preview']").addEventListener("click", function() { openPreview(this.src); });
    el.querySelectorAll("[data-action='secondary-edit']").forEach(btn => {
      btn.addEventListener("click", function() { openSecondaryEdit(this.dataset.url, this.dataset.label); });
    });
    el.querySelectorAll("[data-action='download']").forEach(btn => {
      btn.addEventListener("click", function() { downloadOneImage(el.querySelector("img"), this.dataset.label, index); });
    });
    const regenBtn = el.querySelector("[data-action='regenerate']");
    if (regenBtn) regenBtn.addEventListener("click", function() { regenerateResultCard(el); });
    el.querySelector("[data-action='check']").addEventListener("click", function() { this.classList.toggle("checked"); });
  } else {
    el.classList.add("result-card-failure");
    el.innerHTML = renderFailureCard(result, label, index);
    bindFailureCardActions(el);
  }

  return el;
}

function bindFailureCardActions(card) {
  if (!card) return;
  card.querySelectorAll("[data-action='regenerate']").forEach(btn => {
    btn.addEventListener("click", function() { regenerateResultCard(card); });
  });
}

async function regenerateResultCard(card) {
  if (!card || !ensurePrimaryImageSelected()) return;
  const idx = Number.parseInt(card.dataset.index || "", 10);
  if (!Number.isFinite(idx) || idx < 0) {
    alert("当前图片缺少序号，无法重新生成");
    return;
  }

  const promptEl = $(`#prompt${idx}`);
  const promptText = promptEl ? promptEl.value.trim() : "";
  if (!promptText) {
    alert("当前图片缺少提示词，无法重新生成");
    return;
  }

  const originalResult = (latestResultsData && Array.isArray(latestResultsData.results) && latestResultsData.results[idx])
    || { success: true, url: card.querySelector("img")?.src };
  const label = getPromptLabels()[idx] || `图${idx + 1}`;
  card.classList.add("is-regenerating");
  card.innerHTML = `
    <div class="result-loading generating">
      <div class="pulse-img"></div>
      <span>正在重新生成...</span>
    </div>
    <div class="result-label">${esc(label)}</div>`;

  const restoreOriginalCard = () => {
    const next = createResultCard(originalResult, label, idx);
    next.id = card.id;
    card.replaceWith(next);
    return next;
  };

  try {
    const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
    const submitUrl = workflowGenerateUrl();
    const statusUrl = workflowStatusUrl();
    const resp = await fetch(submitUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base64: getActivePrimaryImage(),
        base64_list: getGenerationReferenceImages(),
        base64_is_public_reference: isPrimaryPublicReference(),
        prompts: [promptText],
        size: SIZE_MAP[$("#ratioSelect").value] || "1024x1360",
        provider: $("#providerSelect").value,
        image_model: $("#imageModelSelect").value,
        platform, platformLabel,
        country, lang, countryLabel, langLabel,
        ratio: $("#ratioSelect").value,
        mode: currentMode,
        text_enabled: $("#textToggle").checked,
        product_name: getEffectiveProductName(),
        image_count: 1,
        ...planningGenerateExtraBodyForPrompt(idx, promptText)
      })
    });
    const init = await resp.json();
    if (!resp.ok || !init.job_id) throw new Error(init.error || "任务提交失败");

    pollJob(init.job_id, {
      statusUrl,
      interval: 1500,
      onDone(job) {
        const result = job.results && job.results[0];
        if (result && result.success && result.url) {
          retryLockedResultIndexes.add(idx);
          const next = createResultCard(result, label, idx);
          next.id = card.id;
          card.replaceWith(next);
          const ratio = getSelectedRatioLabel(latestResultsData);
          bindRatioCheck(next, result, ratio);
          if (latestResultsData && Array.isArray(latestResultsData.results)) {
            latestResultsData.results[idx] = result;
            updateLaunchCheck(latestResultsData);
          }
          animateIn([next], { y: 14, duration: 0.28 });
        } else {
          restoreOriginalCard();
          alert("重新生成失败: " + (result?.error || "未知错误"));
        }
      },
      onFailed(job, error) {
        restoreOriginalCard();
        alert("重新生成失败: " + error.message);
      },
      onError(e) {
        restoreOriginalCard();
        alert("重新生成失败: " + e.message);
      }
    });
  } catch (e) {
    restoreOriginalCard();
    alert("重新生成失败: " + e.message);
  }
}

// Prompt Modal Generate

$("#promptModalGenerate").addEventListener("click", async () => {
  if (promptModalIdx < 0 || !ensurePrimaryImageSelected()) return;

  const targetIdx = promptModalIdx;
  const promptText = $("#promptModalText").value.trim();
  if (!promptText) { alert("提示词不能为空"); return; }

  const sourcePromptEl = $(`#prompt${targetIdx}`);
  if (sourcePromptEl) {
    sourcePromptEl.value = promptText;
    checkGenerateReady();
    updatePromptQualityHint();
    renderQualityCheckPanel();
  }

  const label = getPromptLabels()[targetIdx] || `图${targetIdx + 1}`;
  closePromptModal();

  const grid = $("#resultsGrid");
  const existingSlot = document.getElementById(`resultCard${targetIdx}`);
  const replacePlaceholder = Boolean(existingSlot && existingSlot.classList.contains("result-placeholder"));
  const cardId = replacePlaceholder ? `resultCard${targetIdx}` : `resultCard_extra_${Date.now()}`;
  const loadingCard = document.createElement("div");
  loadingCard.className = "result-loading generating";
  loadingCard.id = cardId;
  loadingCard.innerHTML = `<div class="pulse-img"></div><div class="pulse-label">${esc(label)}</div><div class="pulse-status">生成中...</div>`;
  if (replacePlaceholder && existingSlot) {
    existingSlot.replaceWith(loadingCard);
  } else if (grid) {
    grid.appendChild(loadingCard);
  }
  loadingCard.scrollIntoView({ behavior: "smooth", block: "nearest" });

  const markCardFailed = (msg) => {
    if (replacePlaceholder) {
      const fallback = document.createElement("div");
      fallback.className = "result-placeholder";
      fallback.id = cardId;
      fallback.textContent = label;
      loadingCard.replaceWith(fallback);
    } else {
      loadingCard.classList.remove("generating");
      const statusEl = loadingCard.querySelector(".pulse-status");
      if (statusEl) statusEl.textContent = "生成失败";
    }
    alert(msg);
  };

  try {
    const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
    const submitUrl = workflowGenerateUrl();
    const statusUrl = workflowStatusUrl();

    const r = await fetch(submitUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base64: getActivePrimaryImage(),
        base64_list: getGenerationReferenceImages(),
        base64_is_public_reference: isPrimaryPublicReference(),
        prompts: [promptText],
        size: SIZE_MAP[$("#ratioSelect").value] || "1024x1360",
        provider: $("#providerSelect").value,
        image_model: $("#imageModelSelect").value,
        platform, platformLabel,
        country, lang, countryLabel, langLabel,
        ratio: $("#ratioSelect").value,
        mode: currentMode,
        text_enabled: $("#textToggle").checked,
        product_name: getEffectiveProductName(),
        image_count: 1,
        ...planningGenerateExtraBody()
      })
    });

    const init = await r.json();
    if (!r.ok || !init.job_id) {
      throw new Error(init.error || "任务提交失败");
    }

    pollJob(init.job_id, {
      statusUrl,
      onDone(job) {
        if (job.results?.length > 0 && job.results[0].success) {
          const el = createResultCard(job.results[0], label, replacePlaceholder ? targetIdx : undefined);
          el.id = cardId;
          if (loadingCard.parentNode) {
            loadingCard.replaceWith(el);
          } else if (grid) {
            grid.appendChild(el);
          }
          $("#resultsActions").style.display = "flex";
          animateIn([el], { y: 18, duration: 0.3 });
        } else {
          markCardFailed("生成失败: " + (job.results?.[0]?.error || "未知错误"));
        }
      },
      onFailed(job, error) {
        markCardFailed("生成失败: " + error.message);
      },
      onError(e) {
        markCardFailed("轮询失败: " + e.message);
      }
    });
  } catch (e) {
    markCardFailed("请求失败: " + e.message);
  }
});

function checkGenerateReady() {
  if (isFreeMode()) {
    const hasPrompt = !!$("#freePrompt")?.value.trim();
    setGenerateButtons(!hasPrompt, getGenerateText());
    return;
  }
  const hasBase64 = hasImageInput();
  if (isPlanningWorkflow()) {
    setGenerateButtons(!hasBase64, getGenerateText());
    return;
  }
  const hasPrompts = Array.from($$("#promptsGrid textarea")).some(el => el.value.trim());
  setGenerateButtons(!(hasBase64 && hasPrompts), getGenerateText());
}

// Generate

async function generateCurrentJob(options = {}) {
  const submitUrl = options.submitUrl || "api/generate";
  const statusUrl = options.statusUrl || "api/status/{jobId}";
  const extraBody = options.extraBody || {};
  const isPlanning = isPlanningWorkflow();
  const jobWorkflow = promptWorkflow;
  const targetCount = isPlanning ? (isSpuWorkflow() ? Number.POSITIVE_INFINITY : getProfessionalImageCount()) : getImageCount();
  const oldStitch = $("#stitchCard");
  if (oldStitch) oldStitch.remove();
  let prompts;
  if (isFreeMode()) {
    const freePrompt = $("#freePrompt")?.value.trim() || "";
    prompts = freePrompt ? Array.from({ length: getImageCount() }, () => freePrompt) : [];
  } else {
    const promptValues = Array.from($$("#promptsGrid textarea")).map(el => el.value.trim());
    const limit = Number.isFinite(targetCount) ? targetCount : promptValues.length;
    const bounded = promptValues.slice(0, limit);
    const lastFilled = bounded.reduce((last, value, index) => value ? index : last, -1);
    prompts = lastFilled >= 0 ? bounded.slice(0, lastFilled + 1) : [];
    if (prompts.some(value => !value)) {
      $("#generateHint").textContent = "请补全提示词后再生成。";
      setGenerateButtons(false, getGenerateText());
      return;
    }
  }
  if ((!isFreeMode() && !ensurePrimaryImageSelected()) || prompts.length === 0) {
    $("#generateHint").textContent = !hasImageInput() ? missingImageInputText() : "请先生成或填写提示词。";
    setGenerateButtons(!hasImageInput(), getGenerateText());
    return;
  }

  const selectedRatio = isProfessionalDetailMode() ? "9:16" : $("#ratioSelect").value;
  const size = SIZE_MAP[selectedRatio] || "1024x1360";
  setBusyMotion(true);

  setGenerateButtons(true, "提交中...");
  $("#generateHint").textContent = "正在提交任务...";
  if (isPlanning) setProfessionalStage("generating");
  $("#progressBar").style.display = "block";
  animateProgress("5%");
  if (mainPollController) mainPollController.stop();
  mainPollController = null;
  retryLockedResultIndexes.clear();
  initLoadingCards();
  $("#resultsActions").style.display = "none";
  $("#resultsStatus").textContent = "最小上架检查：等待生成结果...";
  $("#resultsStatus").classList.remove("status-warning");
  latestResultsData = { results: [], total: prompts.length };
  renderQualityCheckPanel(latestResultsData);

  try {
    const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
    const r = await fetch(submitUrl, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base64: getActivePrimaryImage(), prompts, size,
        base64_list: getGenerationReferenceImages(),
        base64_is_public_reference: isPrimaryPublicReference(),
        provider: $("#providerSelect").value,
        image_model: $("#imageModelSelect").value,
        platform, platformLabel,
        country, lang, countryLabel, langLabel,
        ratio: selectedRatio,
        mode: currentMode,
        text_enabled: $("#textToggle").checked,
        product_name: getEffectiveProductName(),
        free_prompt: isFreeMode() ? ($("#freePrompt")?.value.trim() || "") : "",
        free_image_count: isFreeMode() ? getImageCount() : 0,
        image_count: prompts.length,
        ...extraBody
      })
    });
    const init = await r.json();
    if (!r.ok || !init.job_id) {
      throw new Error(init.error || "任务提交失败");
    }
    const jobId = init.job_id;
    currentJobId = jobId;
    const total = init.total || prompts.length;
    saveCurrentJob(jobId, statusUrl);

    animateProgress("10%");
    $("#generateHint").textContent = `任务已提交，0/${total} 完成...`;

    mainPollController = pollJob(jobId, {
      statusUrl,
      onProgress(job) {
        const pct = 10 + (job.done + job.failed) / Math.max(job.total, 1) * 80;
        animateProgress(pct + "%");
        $("#generateHint").textContent = `已完成 ${job.done}/${job.total}，失败 ${job.failed}`;
        if (job.results?.length > 0) showResults({ results: job.results, done: job.done }, jobWorkflow);
      },
      onDone(job) {
        currentJobId = null;
        mainPollController = null;
        animateProgress("100%");
        $("#generateHint").textContent = `生成完成（成功 ${job.done}，失败 ${job.failed}）`;
        if (job.results?.length > 0) showResults({ results: job.results, done: job.done, total: job.total, ratio: job.ratio }, jobWorkflow);
        if (isPlanning) setProfessionalStage("done");
        if (isProfessionalWorkflow() && currentMode === "detail") stitchProfessionalDetailResults(job);
        setTimeout(() => { $("#progressBar").style.display = "none"; }, 1500);
        setGenerateButtons(false, getGenerateText());
        setBusyMotion(false);
      },
      onFailed(job, error) {
        currentJobId = null;
        mainPollController = null;
        removeWindowState(CURRENT_JOB_KEY);
        $("#generateHint").textContent = "生成失败: " + error.message;
        if (job.results?.length > 0) showResults({ results: job.results, done: job.done, total: job.total, ratio: job.ratio }, jobWorkflow);
        if (isPlanning) setProfessionalStage(getActiveDesignPlan() ? "plan" : "input");
        $("#progressBar").style.display = "none";
        setGenerateButtons(false, getGenerateText());
        setBusyMotion(false);
      },
      onError(e) {
        currentJobId = null;
        mainPollController = null;
        $("#generateHint").textContent = "查询状态失败: " + e.message;
        if (isPlanning) setProfessionalStage(getActiveDesignPlan() ? "plan" : "input");
        $("#progressBar").style.display = "none";
        setGenerateButtons(false, getGenerateText());
        setBusyMotion(false);
      }
    });

    if (visibilityHandler) document.removeEventListener("visibilitychange", visibilityHandler);
    visibilityHandler = () => {
      if (!document.hidden && currentJobId && !mainPollController) {
        mainPollController = pollJob(currentJobId, {
          statusUrl,
          onProgress(job) {
            const pct = 10 + (job.done + job.failed) / Math.max(job.total, 1) * 80;
            animateProgress(pct + "%");
            $("#generateHint").textContent = `已完成 ${job.done}/${job.total}，失败 ${job.failed}`;
            if (job.results?.length > 0) showResults({ results: job.results, done: job.done }, jobWorkflow);
          },
          onDone() { currentJobId = null; mainPollController = null; },
          onFailed() {
            currentJobId = null;
            mainPollController = null;
            removeWindowState(CURRENT_JOB_KEY);
          },
          onError() { currentJobId = null; mainPollController = null; }
        });
      }
    };
    document.addEventListener("visibilitychange", visibilityHandler);
  } catch (e) {
    mainPollController = null;
    $("#generateHint").textContent = "提交失败: " + e.message;
    if (isPlanning) setProfessionalStage(getActiveDesignPlan() ? "plan" : "input");
    $("#progressBar").style.display = "none";
    setGenerateButtons(false, getGenerateText());
    setBusyMotion(false);
  }
}

async function generateProfessionalCurrentJob() {
  $("#generateHint").textContent = isSpuWorkflow() ? "正在提交 SPU 多 SKU 生图任务..." : "正在提交专业模式生图任务...";
  await generateCurrentJob({
    submitUrl: workflowGenerateUrl(),
    statusUrl: workflowStatusUrl(),
    extraBody: planningGenerateExtraBody()
  });
}

async function handleGenerateClick() {
  if (isFreeMode()) {
    await generateCurrentJob();
  } else if (isPlanningWorkflow()) {
    const plan = getActiveDesignPlan();
    if (!plan) {
      await generateProfessionalPrompts();
      return;
    }
    const hasPrompts = Array.from($$("#promptsGrid textarea")).some(el => el.value.trim());
    if (!hasPrompts) {
      try {
        setGenerateButtons(true, "正在生成提示词...");
        await regenerateProfessionalPromptsFromPlan(
          plan,
          isSpuWorkflow() ? "正在按 SPU 视觉母版拆分 SKU 生图提示词..." : "正在按设计规划拆分专业生图提示词..."
        );
      } catch (e) {
        $("#promptsStatus").textContent = `${getWorkflowLabel()}提示词生成失败: ${e.message}`;
        setGenerateButtons(false, getGenerateText());
        return;
      }
    }
    const promptCount = Array.from($$("#promptsGrid textarea")).filter(el => el.value.trim()).length;
    if (promptCount === 0) {
      $("#promptsStatus").textContent = `${getWorkflowLabel()}模式没有可提交的提示词，请先确认设计规划或重新生成提示词。`;
      setGenerateButtons(false, getGenerateText());
      return;
    }
    await generateProfessionalCurrentJob();
  } else {
    await generateCurrentJob();
  }
}

$("#generateBtn").addEventListener("click", handleGenerateClick);

function showResults(data, workflow = promptWorkflow) {
  const previousResults = Array.isArray(latestResultsData?.results) ? latestResultsData.results : [];
  if (Array.isArray(data?.results)) {
    data.results = data.results.map((result, index) => {
      if (retryLockedResultIndexes.has(index) && previousResults[index]?.success) {
        return previousResults[index];
      }
      return result;
    });
  }
  latestResultsData = data;
  latestResultsWorkflow = workflow;
  if (workflow !== promptWorkflow) {
    return;
  }
  const labels = getPromptLabels();
  const ratio = getSelectedRatioLabel(data);

  (data.results || []).forEach((r, i) => {
    if (!r) return;
    const label = labels[i] || `图${i + 1}`;
    const el = document.getElementById(`resultCard${i}`);
    if (!el) return;
    if (el.classList.contains("is-regenerating")) return;

    if (r.success && r.url) {
      const existingImg = el.querySelector("img");
      const existingCheck = el.querySelector(".card-check");
      if (existingImg && existingCheck && existingImg.src.includes(r.url.split("/").pop())) return;

      const newEl = createResultCard(r, label, i);
      newEl.id = el.id;
      el.replaceWith(newEl);
      bindRatioCheck(newEl, r, ratio);
      animateIn([newEl], { y: 18, duration: 0.3 });
    } else if (!r.success) {
      el.className = "result-card result-card-failure";
      el.dataset.index = String(i);
      el.innerHTML = renderFailureCard(r, label, i);
      bindFailureCardActions(el);
      animateIn([el], { y: 12, duration: 0.25 });
    }
  });

  const total = data.total || getImageCount();
  _updateLoadingProgress(data.results || [], total);

  const anySuccess = (data.results || []).some(r => r && r.success);
  if (anySuccess) $("#resultsActions").style.display = "flex";
  updateLaunchCheck(data);
}

function prepareResultSlots(total, workflow = promptWorkflow) {
  const n = Math.max(Number(total) || 0, 1);
  latestResultsData = null;
  latestResultsWorkflow = workflow;
  if (workflow !== promptWorkflow) {
    return;
  }
  $("#resultsGrid").innerHTML = Array.from({ length: n }, (_, i) =>
    `<div class="result-placeholder" id="resultCard${i}">图${i + 1}</div>`
  ).join("");
  $("#resultsStatus").textContent = "";
  $("#resultsStatus").classList.remove("status-warning");
  renderQualityCheckPanel(null);
  animateIn($$("#resultsGrid .result-placeholder"), { y: 14 });
}

function showStitchedImage(url) {
  if ($("#stitchCard")) return;
  const card = createResultCard({ success: true, url }, "拼接长图");
  card.id = "stitchCard";
  card.classList.add("result-card-stitch");
  $("#resultsGrid").appendChild(card);
  $("#resultsActions").style.display = "flex";
  animateIn([card], { y: 18, duration: 0.32 });
}

// ── Download ──

function safeDownloadName(name) {
  return String(name || "product").replace(/[\\/:*?"<>|]+/g, "_").trim() || "product";
}

function downloadOneImage(img, label, index = null) {
  if (!img) return;
  const fmt = $("#downloadFormat").value;
  const mime = { jpg: "image/jpeg", png: "image/png", webp: "image/webp" }[fmt];
  const resultIndex = Number.isFinite(Number(index))
    ? Number(index)
    : Number.parseInt(img.closest(".result-card")?.dataset.index || "", 10);
  const baseName = Number.isFinite(resultIndex)
    ? getDownloadBaseName(resultIndex, label)
    : safeDownloadName(label);
  const fallback = () => {
    const a = document.createElement("a");
    a.href = img.currentSrc || img.src;
    a.download = `${baseName}.${fmt}`;
    a.click();
  };

  try {
    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(img, 0, 0);
    canvas.toBlob(blob => {
      if (!blob) { fallback(); return; }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${baseName}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    }, mime, 0.92);
  } catch (_) {
    fallback();
  }
}

$("#downloadAllBtn").addEventListener("click", () => {
  const checkedCards = $$(".result-card .card-check.checked");
  const imgs = checkedCards.length > 0
    ? Array.from(checkedCards).map(c => c.closest(".result-card").querySelector("img"))
    : Array.from($$(".result-card img"));

  imgs.forEach((img, i) => {
    const index = Number.parseInt(img.closest(".result-card")?.dataset.index || "", 10);
    downloadOneImage(img, `product_${i + 1}`, Number.isFinite(index) ? index : i);
  });
});

if ($("#listingTargetKeywords")) $("#listingTargetKeywords").addEventListener("input", () => {
  const summary = $("#listingKeywordsSummary");
  if (summary && $("#listingPanel").style.display !== "none") {
    const value = $("#listingTargetKeywords").value.trim();
    summary.textContent = value
      ? `待重新生成使用搜索关键词：${value}`
      : "已清空搜索关键词，点击“重新生成”后将不再注入关键词。";
  }
  saveState();
});

function getTargetResultImages() {
  const checkedCards = $$(".result-card .card-check.checked");
  const cards = checkedCards.length > 0
    ? Array.from(checkedCards).map(c => c.closest(".result-card"))
    : Array.from($$(".result-card"));
  return cards
    .filter(card => card && card.id !== "stitchCard")
    .map(card => card.querySelector("img"))
    .filter(Boolean);
}

function localGeneratedFilenamesFromResults(results) {
  return (results || [])
    .filter(r => r && r.success && r.url)
    .map(r => localGeneratedFilename(r.url))
    .filter(Boolean);
}

function localGeneratedFilename(src) {
  try {
    const url = new URL(src, APP_ROOT_URL);
    if (url.origin !== window.location.origin) return null;
    const marker = "generated/";
    const index = url.pathname.lastIndexOf(marker);
    return index >= 0 ? decodeURIComponent(url.pathname.slice(index + marker.length)) : null;
  } catch (e) {
    return null;
  }
}

async function stitchProfessionalDetailResults(job) {
  if (!isProfessionalDetailMode()) return;
  const results = job?.results || latestResultsData?.results || [];
  const successCount = results.filter(r => r && r.success && r.url).length;
  if (successCount < 2) return;
  const filenames = localGeneratedFilenamesFromResults(results);
  if (filenames.length < 2) {
    $("#resultsStatus").textContent = "详情页分段图已生成，但部分图片还不是本地文件，暂时无法自动拼接。";
    $("#resultsStatus").classList.add("status-warning");
    return;
  }
  $("#resultsStatus").textContent = "正在自动拼接详情页长图...";
  try {
    const resp = await fetch("api/professional/stitch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filenames })
    });
    const data = await readApiJson(resp, "专业详情页拼接失败");
    if (data.ok && data.stitched_url) {
      const oldStitch = $("#stitchCard");
      if (oldStitch) oldStitch.remove();
      showStitchedImage(data.stitched_url);
      $("#resultsStatus").textContent = "详情页长图已自动拼接完成。";
      $("#resultsStatus").classList.remove("status-warning");
    }
  } catch (e) {
    $("#resultsStatus").textContent = "详情页自动拼接失败: " + e.message;
    $("#resultsStatus").classList.add("status-warning");
  }
}

$("#stitchSelectedBtn").addEventListener("click", async () => {
  const imgs = getTargetResultImages();
  const filenames = imgs.map(img => localGeneratedFilename(img.getAttribute("src")));

  if (filenames.length < 2) {
    alert("至少需要选择2张本地生成图片");
    return;
  }
  if (filenames.some(fn => !fn)) {
    alert("部分图片不是本地生成文件，无法拼接。请等待图片下载到本地后再试。");
    return;
  }

  const btn = $("#stitchSelectedBtn");
  btn.disabled = true;
  btn.textContent = "拼接中...";
  try {
    const r = await fetch(promptWorkflow === "professional" ? "api/professional/stitch" : "api/stitch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filenames })
    });
    const d = await r.json();
    if (d.ok && d.stitched_url) {
      const oldStitch = $("#stitchCard");
      if (oldStitch) oldStitch.remove();
      showStitchedImage(d.stitched_url);
    } else {
      alert("拼接失败: " + (d.error || "未知错误"));
    }
  } catch (e) {
    alert("拼接失败: " + e.message);
  }
  btn.disabled = false;
  btn.textContent = "拼接选中";
});

$("#copyUrlsBtn").addEventListener("click", async () => {
  const urls = getTargetResultImages().map(img =>
    new URL(appUrl(img.getAttribute("src")), APP_ROOT_URL).href
  );
  if (!urls.length) {
    alert("暂无可复制的图片链接");
    return;
  }
  try {
    await navigator.clipboard.writeText(urls.join("\n"));
    $("#resultsStatus").textContent = `已复制 ${urls.length} 个链接`;
  } catch (e) {
    alert("复制失败: " + e.message);
  }
});

$("#clearSelectionBtn").addEventListener("click", () => {
  $$(".result-card .card-check.checked").forEach(el => el.classList.remove("checked"));
  $("#resultsStatus").textContent = "已取消所有勾选";
});

// ── History Modal ──

const historyModal = $("#historyModal");
let historyFilterTimer = null;
let historyMode = "normal";
const PROFESSIONAL_STATUS_URL = "api/professional/job/{jobId}";
const SPU_STATUS_URL = "api/spu/job/{jobId}";

function closeHistoryModal() {
  hideUiModal(historyModal);
}

function historyLabel(item) {
  if (String(item.mode || "").toLowerCase() === "free") return "自由创作";
  const platform = item.platform_label || item.platform || "";
  const country = item.country_label || item.country || "";
  const lang = item.lang_label || item.lang || "";
  return [platform, country, lang].filter(Boolean).join(" / ") || item.job_id;
}

function historyFiltersActive() {
  return [
    "#historyProductFilter",
    "#historyTargetFilter",
    "#historyStatusFilter",
    "#historyKeywordFilter",
    "#historyFromFilter",
    "#historyToFilter"
  ].some(sel => ($(sel)?.value || "").trim());
}

function buildHistoryQuery() {
  const params = new URLSearchParams();
  [
    ["product_name", "#historyProductFilter"],
    ["target", "#historyTargetFilter"],
    ["status", "#historyStatusFilter"],
    ["keyword", "#historyKeywordFilter"],
    ["created_from", "#historyFromFilter"],
    ["created_to", "#historyToFilter"]
  ].forEach(([key, sel]) => {
    const value = ($(sel)?.value || "").trim();
    if (value) params.set(key, value);
  });
  const query = params.toString();
  return query ? `?${query}` : "";
}

function buildProfessionalHistoryQuery() {
  const params = new URLSearchParams();
  [
    ["product_name", "#historyProductFilter"],
    ["target", "#historyTargetFilter"],
    ["status", "#historyStatusFilter"],
    ["keyword", "#historyKeywordFilter"],
    ["created_from", "#historyFromFilter"],
    ["created_to", "#historyToFilter"]
  ].forEach(([key, sel]) => {
    const value = ($(sel)?.value || "").trim();
    if (value) params.set(key, value);
  });
  const query = params.toString();
  return query ? `?${query}` : "";
}

function normalizeHistoryStatus(status) {
  const raw = String(status || "").toLowerCase();
  if (["done", "completed", "success", "succeeded", "finished"].includes(raw)) return "已完成";
  if (["failed", "error", "cancelled", "canceled"].includes(raw)) return "有失败";
  if (["pending", "queued"].includes(raw)) return "排队中";
  if (["generating", "processing", "running", "submitting", "in_progress", "in-progress"].includes(raw)) return "生成中";
  return raw ? status : "生成中";
}

function normalizeProfessionalHistoryPayload(data) {
  if (Array.isArray(data)) return data;
  return data.items || data.history || data.jobs || data.data || [];
}

function normalizeProfessionalJobPayload(data) {
  return data.job || data.item || data.data || data;
}

function professionalHistoryTarget(item) {
  const platform = item.platform_label || item.platform || "";
  const lang = item.lang_label || item.language_label || item.lang || item.language || "";
  return [platform, lang].filter(Boolean).join(" / ") || "-";
}

function historyDoneCount(item) {
  return Number(item.done ?? item.completed ?? item.completed_count ?? item.success_count ?? 0) || 0;
}

function historyTotalCount(item) {
  return Number(item.total ?? item.image_count ?? item.total_count ?? item.count ?? 0) || 0;
}

function setHistoryMode(mode) {
  $(".history-filters").style.display = mode === "translation" ? "none" : "";
  historyMode = ["normal", "professional", "spu", "translation"].includes(mode) ? mode : "normal";
  $$("#historyTabs .history-tab").forEach(tab => {
    tab.classList.toggle("active", tab.dataset.historyMode === historyMode);
  });
  const clearBtn = $("#historyClearBtn");
  if (clearBtn) {
    clearBtn.style.display = historyMode === "translation" ? "none" : "";
    clearBtn.textContent = historyMode === "spu" ? "清空SPU历史" : (historyMode === "professional" ? "清空专业历史" : "清空历史");
  }
}

async function loadHistoryList() {
  const list = $("#historyList");
  list.innerHTML = `<div class="history-meta">加载中...</div>`;
  if (historyMode === "translation") {
    await window.ImageTranslation.history(list);
    return;
  }
  if (historyMode === "spu") {
    await loadSpuHistoryList();
    return;
  }
  if (historyMode === "professional") {
    await loadProfessionalHistoryList();
    return;
  }
  try {
    const r = await fetch(`api/history${buildHistoryQuery()}`);
    const d = await r.json();
    const items = d.items || [];
    if (!items.length) {
      const text = historyFiltersActive() ? "没有匹配的历史任务" : "暂无历史任务";
      list.innerHTML = `<div class="history-meta">${text}</div>`;
      return;
    }
    list.innerHTML = items.map(item => {
      const title = historyLabel(item);
      const state = normalizeHistoryStatus(item.status);
      const product = item.product_name ? `<div class="history-title">${esc(item.product_name)}</div>` : "";
      return `
        <div class="history-item" data-job-id="${esc(item.job_id)}">
          <div>
            ${String(item.mode || "").toLowerCase() === "free" ? "" : product}
            <div class="history-title">${esc(title)}${String(item.mode || "").toLowerCase() === "free" ? '<span class="history-badge">自由</span>' : ""}</div>
            ${String(item.mode || "").toLowerCase() === "free" && item.free_prompt ? `<div class="history-prompt-preview">${esc(item.free_prompt)}</div>` : ""}
            <div class="history-meta">${state} · ${item.done || 0}/${item.total || 0} · ${esc(item.provider || "-")}${String(item.mode || "").toLowerCase() === "free" ? ` · ${item.free_image_count || item.total || 0} 张` : ""} · ${formatTime(item.created_at)}</div>
          </div>
          <div class="modal-toolbar" style="margin:0">
            ${String(item.mode || "").toLowerCase() === "free" && item.free_prompt ? '<button class="btn btn-xs btn-outline history-save-template">存为模板</button>' : ""}
            <button class="btn btn-xs btn-outline history-restore">恢复</button>
            <button class="btn btn-xs btn-danger history-delete">删除</button>
          </div>
        </div>`;
    }).join("");
    animateIn(list.querySelectorAll(".history-item"), { y: 8, stagger: 0.025 });
  } catch (e) {
    list.innerHTML = `<div class="history-meta">历史记录加载失败：${esc(e.message)}</div>`;
  }
}

async function loadProfessionalHistoryList() {
  const list = $("#historyList");
  try {
    const r = await fetch(`api/professional/history${buildProfessionalHistoryQuery()}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "专业历史加载失败");
    const items = normalizeProfessionalHistoryPayload(d);
    if (!items.length) {
      const text = historyFiltersActive() ? "没有匹配的专业历史任务" : "暂无专业历史任务";
      list.innerHTML = `<div class="history-meta">${text}</div>`;
      return;
    }
    list.innerHTML = items.map(item => {
      const jobId = item.job_id || item.id || "";
      const product = item.product_name || item.product || "未命名产品";
      const target = professionalHistoryTarget(item);
      const state = normalizeHistoryStatus(item.status);
      const done = historyDoneCount(item);
      const total = historyTotalCount(item);
      return `
        <div class="history-item history-professional" data-history-kind="professional" data-job-id="${esc(jobId)}">
          <div>
            <div class="history-title">${esc(product)}<span class="history-badge">专业</span></div>
            <div class="history-meta">${esc(target)} · ${esc(state)} · ${done}/${total} · ${formatTime(item.created_at || item.createdAt)}</div>
          </div>
          <div class="modal-toolbar" style="margin:0">
            <button class="btn btn-xs btn-outline history-restore">恢复</button>
            <button class="btn btn-xs btn-danger history-delete">删除</button>
          </div>
        </div>`;
    }).join("");
    animateIn(list.querySelectorAll(".history-item"), { y: 8, stagger: 0.025 });
  } catch (e) {
    list.innerHTML = `<div class="history-meta">专业历史加载失败：${esc(e.message)}</div>`;
  }
}

async function loadSpuHistoryList() {
  const list = $("#historyList");
  try {
    const r = await fetch(`api/spu/history${buildProfessionalHistoryQuery()}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "SPU历史加载失败");
    const items = normalizeProfessionalHistoryPayload(d);
    if (!items.length) {
      const text = historyFiltersActive() ? "没有匹配的SPU历史任务" : "暂无SPU历史任务";
      list.innerHTML = `<div class="history-meta">${text}</div>`;
      return;
    }
    list.innerHTML = items.map(item => {
      const jobId = item.job_id || item.id || "";
      const product = item.product_name || item.product || "未命名SPU";
      const target = professionalHistoryTarget(item);
      const state = normalizeHistoryStatus(item.status);
      const done = historyDoneCount(item);
      const total = historyTotalCount(item);
      const skuCount = Array.isArray(item.skus) ? item.skus.length : 0;
      return `
        <div class="history-item history-professional" data-history-kind="spu" data-job-id="${esc(jobId)}">
          <div>
            <div class="history-title">${esc(product)}<span class="history-badge">SPU</span></div>
            <div class="history-meta">${esc(target)} · ${skuCount ? `${skuCount} SKU · ` : ""}${esc(state)} · ${done}/${total} · ${formatTime(item.created_at || item.createdAt)}</div>
          </div>
          <div class="modal-toolbar" style="margin:0">
            <button class="btn btn-xs btn-outline history-restore">恢复</button>
            <button class="btn btn-xs btn-danger history-delete">删除</button>
          </div>
        </div>`;
    }).join("");
    animateIn(list.querySelectorAll(".history-item"), { y: 8, stagger: 0.025 });
  } catch (e) {
    list.innerHTML = `<div class="history-meta">SPU历史加载失败：${esc(e.message)}</div>`;
  }
}

function scheduleHistoryListReload() {
  clearTimeout(historyFilterTimer);
  historyFilterTimer = setTimeout(loadHistoryList, 250);
}

async function restoreHistoryJob(jobId) {
  const r = await fetch(`api/history/${jobId}`);
  const job = await r.json();
  if (!r.ok) throw new Error(job.error || "历史任务不存在");
  currentJobId = jobId;
  applyRestoredJobContext(job, "quick");
  saveCurrentJob(jobId);
  if (job.results?.length) {
    prepareResultSlots(job.total || job.results.length, "quick");
    showResults(job, "quick");
    if (promptWorkflow === "quick") $("#resultsActions").style.display = "flex";
  }
  if (!isTerminalJobStatus(job.status)) {
    $("#progressBar").style.display = "block";
    if (mainPollController) mainPollController.stop();
    mainPollController = pollJob(jobId, {
      onProgress(data) {
        $("#progressFill").style.width = (10 + (data.done + data.failed) / Math.max(data.total, 1) * 80) + "%";
        $("#generateHint").textContent = `已恢复任务，完成 ${data.done}/${data.total}，失败 ${data.failed}`;
        showResults(data, "quick");
      },
      onDone(data) {
        currentJobId = null;
        mainPollController = null;
        $("#progressFill").style.width = "100%";
        $("#generateHint").textContent = `恢复任务完成（成功 ${data.done}，失败 ${data.failed}）`;
        setTimeout(() => { $("#progressBar").style.display = "none"; }, 1500);
      },
      onFailed(data, error) {
        currentJobId = null;
        mainPollController = null;
        removeWindowState(CURRENT_JOB_KEY);
        $("#generateHint").textContent = "恢复任务失败: " + error.message;
        $("#progressBar").style.display = "none";
      },
      onError(e) {
        currentJobId = null;
        mainPollController = null;
        $("#generateHint").textContent = "恢复任务查询失败: " + e.message;
      }
    });
  } else {
    if (FAILURE_JOB_STATUSES.has(String(job.status || "").toLowerCase())) {
      const failedResult = (job.results || []).find(result => result && !result.success);
      $("#generateHint").textContent = "历史任务失败: " + (job.error || job.message || failedResult?.error || "任务失败");
    } else {
      $("#generateHint").textContent = `已恢复历史任务 ${jobId}`;
    }
  }
  closeHistoryModal();
}

async function restoreProfessionalHistoryJob(jobId) {
  const r = await fetch(`api/professional/history/${encodeURIComponent(jobId)}`);
  const payload = await r.json();
  if (!r.ok) throw new Error(payload.error || "专业历史任务不存在");
  const detailJob = normalizeProfessionalJobPayload(payload);
  let liveJob = {};
  try {
    const liveResp = await fetch(jobStatusUrl(jobId, PROFESSIONAL_STATUS_URL));
    const livePayload = await liveResp.json();
    if (liveResp.ok) liveJob = normalizeProfessionalJobPayload(livePayload);
  } catch (e) {}
  const job = { ...liveJob, ...detailJob, results: detailJob.results || liveJob.results };
  currentJobId = jobId;
  applyRestoredJobContext(job, "professional");
  saveCurrentJob(jobId, PROFESSIONAL_STATUS_URL);
  const results = job.results || job.images || [];
  const total = job.total || job.image_count || results.length || getImageCount();

  const designPlan = job.design_plan || job.designPlan;
  if (designPlan) renderProfessionalPlan(designPlan);

  const prompts = job.prompts || job.prompt_list || [];
  if (Array.isArray(prompts) && prompts.length) {
    renderPromptFields(prompts);
    $("#promptsStatus").textContent = `已恢复专业历史提示词 ${prompts.length} 条`;
  } else if (designPlan) {
    $("#promptsStatus").textContent = "已恢复专业设计方案";
  }

  if (results.length) {
    prepareResultSlots(total || results.length, "professional");
    showResults({ ...job, results, total }, "professional");
    $("#resultsActions").style.display = "flex";
  } else {
    prepareResultSlots(total, "professional");
  }

  if (!isTerminalJobStatus(job.status)) {
    $("#progressBar").style.display = "block";
    if (mainPollController) mainPollController.stop();
    mainPollController = pollJob(jobId, {
      statusUrl: PROFESSIONAL_STATUS_URL,
      onProgress(data) {
        $("#progressFill").style.width = (10 + (data.done + data.failed) / Math.max(data.total, 1) * 80) + "%";
        $("#generateHint").textContent = `已恢复专业任务，完成 ${data.done}/${data.total}，失败 ${data.failed}`;
        showResults(data, "professional");
      },
      onDone(data) {
        currentJobId = null;
        mainPollController = null;
        $("#progressFill").style.width = "100%";
        $("#generateHint").textContent = `专业任务已完成（成功 ${data.done}，失败 ${data.failed}）`;
        setTimeout(() => { $("#progressBar").style.display = "none"; }, 1500);
      },
      onFailed(data, error) {
        currentJobId = null;
        mainPollController = null;
        removeWindowState(CURRENT_JOB_KEY);
        $("#generateHint").textContent = "专业任务失败: " + error.message;
        $("#progressBar").style.display = "none";
      },
      onError(e) {
        currentJobId = null;
        mainPollController = null;
        $("#generateHint").textContent = "专业任务查询失败: " + e.message;
      }
    });
  } else {
    if (FAILURE_JOB_STATUSES.has(String(job.status || "").toLowerCase())) {
      const failedResult = (job.results || []).find(result => result && !result.success);
      $("#generateHint").textContent = "专业历史任务失败: " + (job.error || job.message || failedResult?.error || "任务失败");
    } else {
      $("#generateHint").textContent = `已恢复专业历史任务 ${jobId}`;
    }
  }
  closeHistoryModal();
}

async function restoreSpuHistoryJob(jobId) {
  const r = await fetch(`api/spu/history/${encodeURIComponent(jobId)}`);
  const payload = await r.json();
  if (!r.ok) throw new Error(payload.error || "SPU历史任务不存在");
  const detailJob = normalizeProfessionalJobPayload(payload);
  let liveJob = {};
  try {
    const liveResp = await fetch(jobStatusUrl(jobId, SPU_STATUS_URL));
    const livePayload = await liveResp.json();
    if (liveResp.ok) liveJob = normalizeProfessionalJobPayload(livePayload);
  } catch (e) {}
  const job = { ...liveJob, ...detailJob, results: detailJob.results || liveJob.results };
  currentJobId = jobId;
  applyRestoredJobContext(job, "spu");
  saveCurrentJob(jobId, SPU_STATUS_URL);
  const results = job.results || job.images || [];
  const total = job.total || job.image_count || results.length || getImageCount();

  latestSpuPromptGroups = Array.isArray(job.prompt_groups) ? job.prompt_groups : [];
  latestSpuSkus = Array.isArray(job.skus) ? job.skus : [];
  if ($("#spuIdInput")) $("#spuIdInput").value = job.spu_id || "";
  if ($("#spuSkuInput") && latestSpuSkus.length) {
    $("#spuSkuInput").value = latestSpuSkus.map(sku => sku.sku_label || sku.sku_id || sku.sku_delta || "").filter(Boolean).join("\n");
  }
  if ($("#spuSkuCountInput")) {
    $("#spuSkuCountInput").value = Math.max(latestSpuSkus.length || getSpuSkuCount(), 1);
  }
  spuSkuImageGroups = [];
  renderSpuSkuUploadGrid();

  const designPlan = job.design_plan || job.designPlan;
  if (designPlan) renderProfessionalPlan(designPlan);

  const prompts = job.prompts || job.prompt_list || [];
  if (Array.isArray(prompts) && prompts.length) {
    renderPromptFields(prompts);
    $("#promptsStatus").textContent = `已恢复SPU历史提示词 ${prompts.length} 条`;
  } else if (designPlan) {
    $("#promptsStatus").textContent = "已恢复SPU视觉方案";
  }

  if (results.length) {
    prepareResultSlots(total || results.length, "spu");
    showResults({ ...job, results, total }, "spu");
    $("#resultsActions").style.display = "flex";
  } else {
    prepareResultSlots(total, "spu");
  }

  if (!isTerminalJobStatus(job.status)) {
    $("#progressBar").style.display = "block";
    if (mainPollController) mainPollController.stop();
    mainPollController = pollJob(jobId, {
      statusUrl: SPU_STATUS_URL,
      onProgress(data) {
        $("#progressFill").style.width = (10 + (data.done + data.failed) / Math.max(data.total, 1) * 80) + "%";
        $("#generateHint").textContent = `已恢复SPU任务，完成 ${data.done}/${data.total}，失败 ${data.failed}`;
        showResults(data, "spu");
      },
      onDone(data) {
        currentJobId = null;
        mainPollController = null;
        $("#progressFill").style.width = "100%";
        $("#generateHint").textContent = `SPU任务已完成（成功 ${data.done}，失败 ${data.failed}）`;
        setTimeout(() => { $("#progressBar").style.display = "none"; }, 1500);
      },
      onFailed(data, error) {
        currentJobId = null;
        mainPollController = null;
        removeWindowState(CURRENT_JOB_KEY);
        $("#generateHint").textContent = "SPU任务失败: " + error.message;
        $("#progressBar").style.display = "none";
      },
      onError(e) {
        currentJobId = null;
        mainPollController = null;
        $("#generateHint").textContent = "SPU任务查询失败: " + e.message;
      }
    });
  } else {
    if (FAILURE_JOB_STATUSES.has(String(job.status || "").toLowerCase())) {
      const failedResult = (job.results || []).find(result => result && !result.success);
      $("#generateHint").textContent = "SPU历史任务失败: " + (job.error || job.message || failedResult?.error || "任务失败");
    } else {
      $("#generateHint").textContent = `已恢复SPU历史任务 ${jobId}`;
    }
  }
  closeHistoryModal();
}

$("#historyBtn").addEventListener("click", async () => {
  showUiModal(historyModal);
  await loadHistoryList();
});
$("#historyClose").addEventListener("click", closeHistoryModal);
historyModal.addEventListener("click", e => { if (e.target === historyModal) closeHistoryModal(); });
$("#historyRefreshBtn").addEventListener("click", loadHistoryList);
$("#historyTabs").addEventListener("click", async e => {
  const tab = e.target.closest(".history-tab");
  if (!tab) return;
  setHistoryMode(tab.dataset.historyMode);
  await loadHistoryList();
});
[
  "#historyProductFilter",
  "#historyTargetFilter",
  "#historyKeywordFilter",
  "#historyFromFilter",
  "#historyToFilter"
].forEach(sel => $(sel).addEventListener("input", scheduleHistoryListReload));
$("#historyStatusFilter").addEventListener("change", loadHistoryList);
$("#historyResetFilterBtn").addEventListener("click", () => {
  [
    "#historyProductFilter",
    "#historyTargetFilter",
    "#historyStatusFilter",
    "#historyKeywordFilter",
    "#historyFromFilter",
    "#historyToFilter"
  ].forEach(sel => { $(sel).value = ""; });
  loadHistoryList();
});
$("#historyClearBtn").addEventListener("click", async () => {
  if (historyMode === "translation") return;
  const isProfessional = historyMode === "professional";
  const isSpu = historyMode === "spu";
  const message = isSpu ? "确定清空所有SPU历史记录？" : (isProfessional ? "确定清空所有专业历史记录？" : "确定清空所有历史记录？");
  if (!confirm(message)) return;
  await fetch(isSpu ? "api/spu/history" : (isProfessional ? "api/professional/history" : "api/history"), { method: "DELETE" });
  await loadHistoryList();
});
$("#historyList").addEventListener("click", async e => {
  const item = e.target.closest(".history-item");
  if (!item) return;
  const jobId = item.dataset.jobId;
  const isProfessional = item.dataset.historyKind === "professional" || historyMode === "professional";
  const isSpu = item.dataset.historyKind === "spu" || historyMode === "spu";
  if (e.target.classList.contains("history-save-template")) {
    const preview = item.querySelector(".history-prompt-preview")?.textContent?.trim() || "";
    if (!preview) return;
    showUiModal(freeTemplatesModal);
    resetFreeTemplateEditor();
    $("#freeTemplatePrompt").value = preview;
    $("#freeTemplateName").value = `自由创作模板 ${new Date().toLocaleDateString()}`;
    try { await loadFreeTemplates(); } catch (err) {}
    return;
  }
  if (e.target.classList.contains("history-delete")) {
    const url = isSpu
      ? `api/spu/history/${encodeURIComponent(jobId)}`
      : isProfessional
      ? `api/professional/history/${encodeURIComponent(jobId)}`
      : `api/history/${jobId}`;
    await fetch(url, { method: "DELETE" });
    await loadHistoryList();
    return;
  }
  if (e.target.classList.contains("history-restore") || e.target.closest(".history-item")) {
    try {
      if (isSpu) await restoreSpuHistoryJob(jobId);
      else if (isProfessional) await restoreProfessionalHistoryJob(jobId);
      else await restoreHistoryJob(jobId);
    } catch(err) { alert(err.message); }
  }
});

// Storage Modal

const storageModal = $("#storageModal");
let storageArea = "generated";
let storageSelected = new Set();

function closeStorageModal() {
  hideUiModal(storageModal);
}

async function loadStorage() {
  storageSelected.clear();
  const [statsResp, filesResp] = await Promise.all([
    fetch("api/storage"),
    fetch(`api/storage/${storageArea}?page=1&per_page=${STORAGE_PAGE_SIZE}`)
  ]);
  const stats = await statsResp.json();
  const files = await filesResp.json();
  const currentStats = stats[storageArea] || { count: 0, size: 0 };
  $("#storageSummary").textContent = `${storageArea === "generated" ? "生成图片" : "上传图片"}：${currentStats.count} 个文件，占用 ${formatBytes(currentStats.size)}`;
  renderStorageFiles(files.items || []);
  $("#storageClearOldBtn").style.display = storageArea === "generated" ? "" : "none";
}

function renderStorageFiles(items) {
  const grid = $("#storageGrid");
  if (!items.length) {
    grid.innerHTML = `<div class="history-meta">当前空间暂无文件</div>`;
    return;
  }
  grid.innerHTML = items.map(item => {
    const src = item.url || "";
    const thumb = src ? `<img src="${esc(src)}" alt="">` : `<span class="history-meta">文件</span>`;
    return `
      <div class="storage-card" data-name="${esc(item.name)}">
        <div class="storage-thumb">${thumb}</div>
        <div class="storage-file-name">${esc(item.name)}</div>
        <div class="storage-file-meta">${formatBytes(item.size)} · ${formatTime(item.mtime)}</div>
      </div>`;
  }).join("");
  animateIn(grid.querySelectorAll(".storage-card"), { y: 10, stagger: 0.025 });
}

async function deleteStorageFiles(payload) {
  const r = await fetch(`api/storage/${storageArea}`, {
    method: "DELETE",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || "删除失败");
  await loadStorage();
}

$("#storageBtn").addEventListener("click", async () => {
  showUiModal(storageModal);
  await loadStorage();
});
$("#storageClose").addEventListener("click", closeStorageModal);
storageModal.addEventListener("click", e => { if (e.target === storageModal) closeStorageModal(); });
$("#storageRefreshBtn").addEventListener("click", loadStorage);
$$("[data-storage-area]").forEach(btn => {
  btn.addEventListener("click", async () => {
    $$("[data-storage-area]").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    storageArea = btn.dataset.storageArea;
    await loadStorage();
  });
});
$("#storageGrid").addEventListener("click", e => {
  const card = e.target.closest(".storage-card");
  if (!card) return;
  const name = card.dataset.name;
  if (storageSelected.has(name)) {
    storageSelected.delete(name);
    card.classList.remove("selected");
  } else {
    storageSelected.add(name);
    card.classList.add("selected");
  }
});
$("#storageDeleteBtn").addEventListener("click", async () => {
  if (!storageSelected.size) { alert("请先选择文件"); return; }
  if (!confirm("确定删除选中文件？")) return;
  try { await deleteStorageFiles({ filenames: Array.from(storageSelected) }); } catch(e) { alert(e.message); }
});
$("#storageClearAllBtn").addEventListener("click", async () => {
  if (!confirm("确定清空当前空间？")) return;
  try { await deleteStorageFiles({ all: true }); } catch(e) { alert(e.message); }
});
$("#storageClearOldBtn").addEventListener("click", async () => {
  if (!confirm("确定清理7天前的生成图片？")) return;
  try { await deleteStorageFiles({ older_than_days: 7 }); } catch(e) { alert(e.message); }
});
$("#storageDownloadBtn").addEventListener("click", async () => {
  if (!storageSelected.size) { alert("请先选择文件"); return; }
  try {
    const r = await fetch("api/storage/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ area: storageArea, filenames: Array.from(storageSelected) })
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "打包失败");
    window.location.href = appUrl(d.download_url);
  } catch(e) {
    alert(e.message);
  }
});

// Image preview modal

function openPreview(url) {
  let overlay = document.getElementById("previewOverlay");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "previewOverlay";
    overlay.className = "preview-overlay";
    overlay.innerHTML = `<button class="preview-close" id="previewClose">×</button><img id="previewImg" src="" alt="预览">`;
    document.body.appendChild(overlay);
    overlay.addEventListener("click", (e) => {
      if (e.target === overlay || e.target.id === "previewClose") hideUiModal(overlay);
    });
    document.getElementById("previewClose").addEventListener("click", () => hideUiModal(overlay));
  }
  document.getElementById("previewImg").src = url;
  showUiModal(overlay);
}

// Settings modal

const settingsModal = $("#settingsModal");
const settingsCategoryTabs = Array.from(document.querySelectorAll(".settings-category-tab"));
const settingsCategoryPanels = Array.from(document.querySelectorAll(".settings-category-panel"));

function setSettingsCategory(category) {
  settingsCategoryTabs.forEach((tab) => {
    const isActive = tab.dataset.settingsCategory === category;
    tab.classList.toggle("active", isActive);
    tab.setAttribute("aria-selected", String(isActive));
    tab.tabIndex = isActive ? 0 : -1;
  });
  settingsCategoryPanels.forEach((panel) => {
    panel.hidden = panel.dataset.settingsPanel !== category;
  });
}

settingsCategoryTabs.forEach((tab, index) => {
  tab.addEventListener("click", () => setSettingsCategory(tab.dataset.settingsCategory));
  tab.addEventListener("keydown", (event) => {
    const lastIndex = settingsCategoryTabs.length - 1;
    let nextIndex = null;
    if (event.key === "ArrowRight") nextIndex = index === lastIndex ? 0 : index + 1;
    if (event.key === "ArrowLeft") nextIndex = index === 0 ? lastIndex : index - 1;
    if (event.key === "Home") nextIndex = 0;
    if (event.key === "End") nextIndex = lastIndex;
    if (nextIndex === null) return;
    event.preventDefault();
    const nextTab = settingsCategoryTabs[nextIndex];
    setSettingsCategory(nextTab.dataset.settingsCategory);
    nextTab.focus();
  });
});

// User-defined protocol profiles; keys are write-only.
let customProviders = [];
function customId() {
  const bytes = new Uint8Array(12); crypto.getRandomValues(bytes);
  return "custom_" + Array.from(bytes, x => x.toString(16).padStart(2, "0")).join("");
}
const DEEPSEEK_ID = "custom_0000000000000001";
function refreshSelectedModels(sourceSelector, modelSelector, preferred) {
  const source = $(sourceSelector), select = $(modelSelector); if (!source || !select) return;
  const profile = customProviders.find(p => p.id === source.value);
  const previous = preferred === undefined ? select.value : preferred;
  const enabled = profile && Array.isArray(profile.enabled_models) ? profile.enabled_models : [];
  select.replaceChildren();
  if (!enabled.length) {
    const empty = document.createElement("option"); empty.value = ""; empty.textContent = "请在设置中启用模型";
    empty.disabled = true; empty.selected = true; select.appendChild(empty); return;
  }
  enabled.forEach(id => { const opt = document.createElement("option"); opt.value = id; opt.textContent = id; select.appendChild(opt); });
  if (enabled.includes(previous)) select.value = previous;
  else if (enabled.includes(profile.model)) select.value = profile.model;
}
function refreshCustomSelects() {
  [["#analyzerSelect", "#analyzerModelSelect", "llm"], ["#providerSelect", "#imageModelSelect", "image"],
   ["#translationAnalyzer", "#translationAnalyzerModel", "llm"], ["#translationProvider", "#translationImageModel", "image"]].forEach(([sourceSelector, modelSelector, kind]) => {
    const select = $(sourceSelector); if (!select) return;
    const previous = select.value;
    select.replaceChildren();
    const profiles = customProviders.filter(p => p.kind === kind);
    if (!profiles.length) {
      const empty = document.createElement("option"); empty.value = ""; empty.disabled = true;
      empty.textContent = "请先在设置中添加来源"; select.appendChild(empty);
    }
    profiles.forEach(p => { const option = document.createElement("option"); option.value = p.id; option.textContent = p.name; select.appendChild(option); });
    if (profiles.some(p => p.id === previous)) select.value = previous;
    refreshSelectedModels(sourceSelector, modelSelector);
  });
}
async function requestModels(profile) {
  const response = await fetch("api/custom-providers/models", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({id: profile.id, kind: profile.kind, base_url: profile.base_url, api_key: profile.api_key || ""})});
  let result;
  try { result = await response.json(); }
  catch (_) {
    if (response.status === 404) throw new Error("后台还没有加载获取模型功能，请先重启服务，保留当前页面后再试。");
    throw new Error("后台返回的数据格式异常（HTTP " + response.status + "），请检查服务状态后重试。");
  }
  if (!response.ok) throw new Error(result.error || "获取模型失败（HTTP " + response.status + "）");
  if (!Array.isArray(result.models)) throw new Error("后台未返回有效的模型列表，请检查接口地址。");
  return {
    models: result.models,
    all_models: Array.isArray(result.all_models) ? result.all_models : result.models,
    filtered_count: Number(result.filtered_count || 0),
  };
}
const FIXED_PRESET_IDS = new Set([
  DEEPSEEK_ID,
  "custom_2800000000000001",
  "custom_0800000000000002",
  "custom_2200000000000003",
]);
const FIXED_PRESET_LINKS = {
  [DEEPSEEK_ID]: { url: "https://platform.deepseek.com/", label: "前往充值 ↗" },
  custom_2800000000000001: { url: "https://erchun.youkou.cc/login?invite=850a196c", label: "前往注册 ↗" },
  custom_0800000000000002: { url: "https://synvow.com/?ref=N64346", label: "前往注册 ↗" },
  custom_2200000000000003: { url: "https://jbbt.pages.dev/sign-up?aff=f0vX", label: "前往注册 ↗" },
};

function renderCustomProviders() {
  for (const kind of ["llm", "image"]) {
    const list = $(kind === "llm" ? "#customLlmList" : "#customImageList"); list.replaceChildren();
    customProviders.filter(p => p.kind === kind).forEach(p => {
      const builtin = p.id === DEEPSEEK_ID;
      const isFixedPreset = FIXED_PRESET_IDS.has(p.id);
      p.models = Array.isArray(p.models) ? p.models : (p.model ? [p.model] : []);
      p.enabled_models = Array.isArray(p.enabled_models) ? p.enabled_models : (p.model ? [p.model] : []);
      const row = document.createElement("div"); row.className = "custom-provider-card";
      const header = document.createElement("div"); header.className = "custom-provider-header"; row.appendChild(header);
      const title = document.createElement("strong"); title.textContent = p.name || "新接口"; header.appendChild(title);
      const actions = document.createElement("div"); actions.className = "custom-provider-actions"; header.appendChild(actions);
      const fields = document.createElement("div"); fields.className = "custom-provider-fields"; row.appendChild(fields);
      const addField = (label, name, type = "text") => {
        const wrapper = document.createElement("label"); wrapper.textContent = label;
        const input = document.createElement("input"); input.type = type; input.value = p[name] || "";
        if (name === "api_key") input.placeholder = p.has_key ? "已保存，留空保持不变" : "填写 API Key";
        input.addEventListener("input", () => { p[name] = input.value; if (name === "name") title.textContent = p.name || "新接口"; });
        wrapper.appendChild(input); fields.appendChild(wrapper);
      };
      if (!isFixedPreset) {
        addField("名称", "name");
        const wrapper = document.createElement("label"); wrapper.textContent = "协议";
        const protocol = document.createElement("select");
        (kind === "llm" ? [["chat", "OpenAI Chat Completions"], ["responses", "OpenAI Responses"]] : [["images", "OpenAI Images（同步）"], ["youkou_async", "优口异步 (202+轮询)"], ["synvow_async", "Synvow异步 (POST /tasks)"]]).forEach(([value, label]) => {
          const opt = document.createElement("option"); opt.value = value; opt.textContent = label; protocol.appendChild(opt);
        });
        protocol.value = p.protocol; protocol.addEventListener("change", () => { p.protocol = protocol.value; });
        wrapper.appendChild(protocol); fields.appendChild(wrapper); addField("Base URL（例如 https://服务地址/v1）", "base_url");
      }
      addField("API Key", "api_key", "password");
      const kindDesc = kind === "llm" ? "语言分析模型" : "生图模型";
      const modelLabel = document.createElement("div"); modelLabel.className = "custom-model-label";
      modelLabel.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;";
      row.appendChild(modelLabel);
      const tags = document.createElement("div"); tags.className = "custom-model-tags"; tags.setAttribute("aria-label", "可用模型"); row.appendChild(tags);
      function renderTags() {
        modelLabel.replaceChildren();
        const labelText = document.createElement("span");
        const filteredCount = Number(p._filtered_count || 0);
        labelText.textContent = filteredCount > 0 && !p._show_all
          ? `${kindDesc} · 点击勾选启用（已自动过滤 ${filteredCount} 个非${kindDesc}）`
          : `${kindDesc} · 点击勾选启用，保存设置后生效`;
        modelLabel.appendChild(labelText);
        if (Array.isArray(p._all_models) && p._all_models.length > (p._filtered_models || []).length) {
          const toggleBtn = document.createElement("button");
          toggleBtn.type = "button";
          toggleBtn.className = "btn btn-outline btn-xs";
          toggleBtn.textContent = p._show_all ? `仅看${kindDesc}` : `显示全部 (${p._all_models.length})`;
          toggleBtn.addEventListener("click", () => {
            p._show_all = !p._show_all;
            p.models = p._show_all ? [...p._all_models] : [...(p._filtered_models || [])];
            renderTags();
          });
          modelLabel.appendChild(toggleBtn);
        }
        tags.replaceChildren();
        if (!p.models.length) { const hint = document.createElement("span"); hint.className = "custom-model-empty"; hint.textContent = "点击右上角获取模型"; tags.appendChild(hint); return; }
        p.models.forEach(id => {
          const enabled = p.enabled_models.includes(id);
          const tag = document.createElement("button"); tag.type = "button"; tag.className = "custom-model-tag";
          tag.setAttribute("aria-pressed", enabled ? "true" : "false");
          tag.textContent = (enabled ? "✓ " : "") + id;
          tag.addEventListener("click", () => {
            p.enabled_models = enabled ? p.enabled_models.filter(x => x !== id) : [...p.enabled_models, id];
            if (p.enabled_models.length && !p.enabled_models.includes(p.model)) p.model = p.enabled_models[0];
            renderTags();
          }); tags.appendChild(tag);
        });
      }
      renderTags();
      if (!isFixedPreset) {
        const fetchBtn = document.createElement("button"); fetchBtn.type = "button"; fetchBtn.className = "btn btn-outline btn-xs"; fetchBtn.textContent = "获取模型";
        fetchBtn.addEventListener("click", async () => {
          fetchBtn.disabled = true; fetchBtn.textContent = "获取中…";
          try {
            const fetched = await requestModels(p);
            const filteredIds = fetched.models.map(m => m.id);
            const allIds = fetched.all_models.map(m => m.id);
            p._filtered_models = filteredIds;
            p._all_models = allIds;
            p._filtered_count = fetched.filtered_count;
            p._show_all = false;
            p.models = filteredIds.length ? filteredIds : allIds;
            const visibleSet = new Set(p.models);
            p.enabled_models = p.enabled_models.filter(id => visibleSet.has(id));
            if (p.enabled_models.length && !p.enabled_models.includes(p.model)) p.model = p.enabled_models[0];
            renderTags();
          } catch (e) { alert(e.message); }
          finally { fetchBtn.disabled = false; fetchBtn.textContent = "获取模型"; }
        }); actions.appendChild(fetchBtn);
      }
      if (isFixedPreset || (kind === "llm" && (p.has_key || p.api_key))) {
        const test = document.createElement("button"); test.type = "button"; test.className = "btn btn-outline btn-xs"; test.textContent = "测试连接";
        test.addEventListener("click", async () => {
          test.disabled = true; test.textContent = "测试中…";
          try {
            const response = await fetch("api/custom-providers/" + encodeURIComponent(p.id) + "/test", {
              method: "POST",
              headers: {"Content-Type": "application/json"},
              body: JSON.stringify({api_key: p.api_key || "", base_url: p.base_url || "", protocol: p.protocol || ""}),
            });
            const result = await response.json();
            alert(result.ok ? (result.message || "连接成功") : (result.error || "连接失败"));
          } catch (_) { alert("连接失败，请检查网络和配置"); }
          finally { test.disabled = false; test.textContent = "测试连接"; }
        }); actions.appendChild(test);
      }
      const presetLink = FIXED_PRESET_LINKS[p.id];
      if (presetLink) {
        const regLink = document.createElement("a");
        regLink.className = "btn btn-outline btn-xs";
        regLink.href = presetLink.url;
        regLink.target = "_blank";
        regLink.rel = "noopener noreferrer";
        regLink.textContent = presetLink.label;
        regLink.style.textDecoration = "none";
        actions.appendChild(regLink);
      }
      if (!isFixedPreset) {
        const remove = document.createElement("button"); remove.type = "button"; remove.className = "btn btn-outline btn-xs"; remove.textContent = "删除";
        remove.addEventListener("click", () => { customProviders = customProviders.filter(x => x.id !== p.id); renderCustomProviders(); }); actions.appendChild(remove);
      }
      list.appendChild(row);
    });
  }
}

async function loadCustomProviders() {
  const r = await fetch("api/settings"); if (!r.ok) throw new Error("读取接口配置失败");
  const s = await r.json(); customProviders = Array.isArray(s.custom_providers) ? s.custom_providers : [];
  refreshCustomSelects(); renderCustomProviders();
}
[["#addCustomLlm", "llm", "chat"], ["#addCustomImage", "image", "images"]].forEach(([selector, kind, protocol]) => {
  $(selector).addEventListener("click", () => {
    customProviders.push({id: customId(), kind, protocol, name: "", model: "", base_url: "", api_key: ""}); renderCustomProviders();
  });
});

$("#settingsBtn").addEventListener("click", async () => {
  const r = await fetch("api/settings");
  const s = await r.json();
  customProviders = Array.isArray(s.custom_providers) ? s.custom_providers : [];
  renderCustomProviders();
  setSettingsCategory("llm");
  showUiModal(settingsModal);
});

$("#settingsClose").addEventListener("click", () => hideUiModal(settingsModal));
$("#settingsCancel").addEventListener("click", () => hideUiModal(settingsModal));
settingsModal.addEventListener("click", (e) => { if (e.target === settingsModal) hideUiModal(settingsModal); });

$("#settingsSave").addEventListener("click", async () => {
  const btn = $("#settingsSave");
  btn.disabled = true;
  btn.textContent = "保存中...";

  const body = {
    custom_providers: customProviders
  };

  try {
    const r = await fetch("api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json();
    if (d.ok) {
      await loadCustomProviders();
      btn.disabled = false;
      btn.textContent = "已保存 ✓";
      setTimeout(() => { if (btn.textContent === "已保存 ✓") btn.textContent = "保存设置"; }, 1600);
      return;
    }
    else alert("保存失败：" + (d.error || "请检查配置"));
  } catch (e) {
    alert("保存失败: " + e.message);
  }
  btn.disabled = false;
  btn.textContent = "保存设置";
});

// Template Config Modal

const templateModal = $("#templateModal");
let templateModified = false;

async function loadCustomConfig() {
  try {
    templateModified = false;
    const r = await fetch("api/settings");
    const s = await r.json();
    if (s.doubao_cp_custom_template) {
      $("#customTemplate").value = s.doubao_cp_custom_template;
    } else {
      const tr = await fetch("api/template");
      const d = await tr.json();
      $("#customTemplate").value = (currentMode === "detail" ? d.detail_template : d.template) || "";
    }
  } catch(e) { console.error("加载模板失败:", e); }
}

async function saveCustomConfig() {
  const val = $("#customTemplate").value.trim();
  try { await fetch("api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ doubao_cp: { custom_template: val || "" } }) }); } catch(e) {}
  templateModified = false;
}

function getCustomTemplate() { return $("#customTemplate").value.trim(); }

$("#customTemplate").addEventListener("input", () => { templateModified = true; });

const advancedConfigModal = $("#advancedConfigModal");
if (advancedConfigModal) {
  const advancedConfigBtn = $("#advancedConfigBtn");
  if (advancedConfigBtn) {
    advancedConfigBtn.addEventListener("click", () => showUiModal(advancedConfigModal));
  }
  const closeAdvancedConfig = () => hideUiModal(advancedConfigModal);
  $("#advancedConfigClose")?.addEventListener("click", closeAdvancedConfig);
  $("#advancedConfigDone")?.addEventListener("click", closeAdvancedConfig);
  advancedConfigModal.addEventListener("click", (e) => {
    if (e.target === advancedConfigModal) closeAdvancedConfig();
  });
}

$("#templateConfigBtn").addEventListener("click", async () => {
  if (advancedConfigModal) hideUiModal(advancedConfigModal);
  await loadCustomConfig();
  showUiModal(templateModal);
});
$("#templateClose").addEventListener("click", () => {
  if (templateModified) {
    if (confirm("模板已修改，是否保存？点击确定保存，取消直接退出。")) { saveCustomConfig(); }
  }
  hideUiModal(templateModal);
});
$("#templateCancel").addEventListener("click", () => {
  if (templateModified) {
    if (confirm("模板已修改，是否保存？点击确定保存，取消直接退出。")) { saveCustomConfig(); }
  }
  hideUiModal(templateModal);
});
$("#templateSave").addEventListener("click", () => { saveCustomConfig(); hideUiModal(templateModal); });
templateModal.addEventListener("click", (e) => {
  if (e.target === templateModal) {
    if (templateModified) {
      if (confirm("模板已修改，是否保存？点击确定保存，取消直接退出。")) { saveCustomConfig(); }
    }
    hideUiModal(templateModal);
  }
});

async function resetTemplate() {
  if (!confirm("确定要恢复默认模板吗？当前自定义将被清除。")) return;
  try {
    await fetch("api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ doubao_cp: { custom_template: "" } })
    });
    const r = await fetch("api/template");
    const d = await r.json();
    $("#customTemplate").value = (currentMode === "detail" ? d.detail_template : d.template) || "";
    templateModified = false;
  } catch(e) { console.error("恢复默认模板失败:", e); }
}

$("#templateReset").addEventListener("click", resetTemplate);

// Platform styles config modal

const platformStylesModal = $("#platformStylesModal");
const STYLE_TYPES = ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"];
let platformStylesModified = false;
let platformStylesLoaded = false;

async function loadPlatformStyles() {
  try {
    platformStylesModified = false;
    platformStylesLoaded = false;
    const currentPlatform = $("#platformSelect").value;
    const platformLabel = platformConfig[currentPlatform]?.label || currentPlatform;

    const pr = await fetch("api/platforms");
    const platforms = await pr.json();
    const defaultStyles = platforms[currentPlatform]?.styles || {};

    const sr = await fetch("api/settings");
    const s = await sr.json();
    const customStyles = (s.platform_styles || {})[currentPlatform] || {};

    // 自定义覆盖默认风格。
    const mergedStyles = {};
    for (const key of STYLE_TYPES) {
      mergedStyles[key] = customStyles[key] || defaultStyles[key] || "";
    }

    $("#currentPlatformLabel").textContent = platformLabel;
    renderPlatformStyleFields(mergedStyles);
    platformStylesLoaded = true;
  } catch(e) { console.error("加载风格配置失败:", e); }
}

function renderPlatformStyleFields(customStyles) {
  const fields = $("#platformStyleFields");
  fields.innerHTML = STYLE_TYPES.map(t => `
    <div class="settings-section">
      <h4 class="settings-section-title">${t}</h4>
      <textarea class="input-dark platform-style-textarea"
                data-type="${t}"
                rows="3"
                style="font-size:11px;resize:vertical;width:100%"
                placeholder="留空使用默认风格">${customStyles[t] || ""}</textarea>
    </div>
  `).join("");

  fields.querySelectorAll(".platform-style-textarea").forEach(ta => {
    ta.addEventListener("input", () => { platformStylesModified = true; });
  });
}

async function savePlatformStyles() {
  const currentPlatform = $("#platformSelect").value;
  const styles = {};
  $$(".platform-style-textarea").forEach(ta => {
    const val = ta.value.trim();
    if (val) styles[ta.dataset.type] = val;
  });

  try {
    await fetch("api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform_styles: { [currentPlatform]: styles } })
    });
    platformStylesModified = false;
  } catch(e) { console.error("保存风格配置失败:", e); }
}

async function resetPlatformStyles() {
  if (!confirm("确定要恢复默认风格吗？当前平台的自定义将被清除。")) return;

  const currentPlatform = $("#platformSelect").value;
  try {
    await fetch("api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform_styles: { [currentPlatform]: {} } })
    });
    const r = await fetch("api/platforms");
    const platforms = await r.json();
    const defaultStyles = platforms[currentPlatform]?.styles || {};
    renderPlatformStyleFields(defaultStyles);
    platformStylesModified = false;
  } catch(e) { console.error("恢复默认风格失败:", e); }
}

function closePlatformStylesModal() {
  if (platformStylesModified && platformStylesLoaded) {
    if (confirm("风格已修改，是否保存？点击确定保存，取消直接退出。")) { savePlatformStyles(); }
  }
  hideUiModal(platformStylesModal);
}

$("#platformStylesBtn").addEventListener("click", async () => {
  if (advancedConfigModal) hideUiModal(advancedConfigModal);
  await loadPlatformStyles();
  showUiModal(platformStylesModal);
});
$("#platformStylesClose").addEventListener("click", closePlatformStylesModal);
$("#platformStylesCancel").addEventListener("click", closePlatformStylesModal);
$("#platformStylesSave").addEventListener("click", () => { savePlatformStyles(); hideUiModal(platformStylesModal); });
$("#platformStylesReset").addEventListener("click", resetPlatformStyles);
platformStylesModal.addEventListener("click", (e) => { if (e.target === platformStylesModal) closePlatformStylesModal(); });

$("#platformSelect").addEventListener("change", async () => {
  if (platformStylesModal.style.display === "flex") {
    if (platformStylesModified && platformStylesLoaded) {
      if (confirm("风格已修改，是否保存？点击确定保存，取消不保存并切换。")) { await savePlatformStyles(); }
    }
    await loadPlatformStyles();
  }
});

Promise.all([loadPlatformConfig(), loadCustomProviders().catch(() => {})]).then(() => {
  loadState();
  closeTypeCountPopover();
  renderSpuSkuUploadGrid();
  updateResultAspectRatio();
  restoreCurrentJobFromStorage();
});

// ── Secondary Edit Modal ──

let secondaryEditImageUrl = null;
let secondaryEditLabel = null;
let secondaryEditPollTimer = null;

const secondaryEditModal = $("#secondaryEditModal");

function closeSecondaryEdit() {
  if (secondaryEditPollTimer) clearTimeout(secondaryEditPollTimer);
  hideUiModal(secondaryEditModal);
}

$("#secondaryEditClose").addEventListener("click", closeSecondaryEdit);
$("#secondaryEditCancel").addEventListener("click", closeSecondaryEdit);
secondaryEditModal.addEventListener("click", (e) => { if (e.target === secondaryEditModal) closeSecondaryEdit(); });

function openSecondaryEdit(url, label) {
  secondaryEditImageUrl = url;
  secondaryEditLabel = label;
  $("#secondaryEditText").value = "";
  showUiModal(secondaryEditModal);
}

async function imageToBase64(url) {
  try {
    const response = await fetch(url);
    const blob = await response.blob();
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result);
      reader.readAsDataURL(blob);
    });
  } catch (e) {
    throw new Error("图片转换失败: " + e.message);
  }
}

$("#secondaryEditGenerate").addEventListener("click", async () => {
  const promptText = $("#secondaryEditText").value.trim();
  if (!promptText) { alert("提示词不能为空"); return; }
  if (!secondaryEditImageUrl) { alert("参考图丢失"); return; }

  const btn = $("#secondaryEditGenerate");
  btn.disabled = true;
  btn.textContent = "生成中...";

  if (secondaryEditPollTimer) clearTimeout(secondaryEditPollTimer);

  try {
    const newBase64 = await imageToBase64(secondaryEditImageUrl);
    const { platform, platformLabel, country, lang, countryLabel, langLabel } = _getCountryLang();
    const submitUrl = workflowGenerateUrl();
    const statusUrl = workflowStatusUrl();

    const r = await fetch(submitUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base64: newBase64,
        prompts: [promptText],
        is_secondary_edit: true,
        size: SIZE_MAP[$("#ratioSelect").value] || "1024x1360",
        provider: $("#providerSelect").value,
        image_model: $("#imageModelSelect").value,
        platform, platformLabel,
        country, lang, countryLabel, langLabel,
        ratio: $("#ratioSelect").value,
        mode: currentMode,
        text_enabled: $("#textToggle").checked,
        product_name: getEffectiveProductName(),
        image_count: 1,
        ...planningGenerateExtraBody()
      })
    });

    const init = await r.json();
    if (!r.ok || !init.job_id) {
      throw new Error(init.error || "任务提交失败");
    }

    async function pollSecondary() {
      try {
        const sr = await fetch(jobStatusUrl(init.job_id, statusUrl));
        const job = await sr.json();
        if (!sr.ok) throw new Error(job.error || `查询任务状态失败（HTTP ${sr.status}）`);

        const status = String(job.status || "").toLowerCase();
        if (SUCCESS_JOB_STATUSES.has(status)) {
          btn.disabled = false;
          btn.textContent = "生成";
          if (job.results?.length > 0 && job.results[0].success) {
            const el = createResultCard(job.results[0], secondaryEditLabel + " (二次创作)");
            el.id = `resultCard_extra_${Date.now()}`;
            $("#resultsGrid").appendChild(el);
            $("#resultsActions").style.display = "flex";
            animateIn([el], { y: 18, duration: 0.3 });
            hideUiModal(secondaryEditModal);
          } else {
            alert("生成失败: " + (job.results[0]?.error || "未知错误"));
          }
        } else if (FAILURE_JOB_STATUSES.has(status)) {
          btn.disabled = false;
          btn.textContent = "生成";
          alert("生成失败: " + (job.error || job.message || `任务${status}`));
        } else {
          secondaryEditPollTimer = setTimeout(pollSecondary, 10000);
        }
      } catch (e) {
        btn.disabled = false;
        btn.textContent = "生成";
        alert("轮询失败: " + e.message);
      }
    }

    secondaryEditPollTimer = setTimeout(pollSecondary, 10000);
  } catch (e) {
    if (secondaryEditPollTimer) clearTimeout(secondaryEditPollTimer);
    secondaryEditPollTimer = null;
    btn.disabled = false;
    btn.textContent = "生成";
    alert("请求失败: " + e.message);
  }
});

// ── Theme Toggle ──

bindMotionInteractions();
bindCardDepthMotion();
runIntroMotion();

