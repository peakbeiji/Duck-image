/* Modular Visual Direction Presets (Built-in + User-defined) for All Analysis Modes */
(function () {
  const STORAGE_KEY = "ai_image_analysis_preferences_v1";

  const state = {
    builtin: [],
    custom: [],
    dimensions: {},
    selectedPresetId: "",
    background_lighting: "",
    selling_focus: [],
    copy_density: "",
    creativity: "",
    expanded: false,
    editingPresetId: "",
  };

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function loadSavedState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (!saved || typeof saved !== "object") return;
      state.selectedPresetId = saved.selectedPresetId || "";
      state.background_lighting = saved.background_lighting || "";
      state.selling_focus = Array.isArray(saved.selling_focus) ? saved.selling_focus : [];
      state.copy_density = saved.copy_density || "";
      state.creativity = saved.creativity || "";
    } catch (e) {
      // ignore storage errors
    }
  }

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        selectedPresetId: state.selectedPresetId,
        background_lighting: state.background_lighting,
        selling_focus: state.selling_focus,
        copy_density: state.copy_density,
        creativity: state.creativity,
      }));
    } catch (e) {
      // ignore storage errors
    }
  }

  function allPresets() {
    return [...state.builtin, ...state.custom];
  }

  function findPreset(id) {
    return allPresets().find((item) => item.id === id) || null;
  }

  function getAnalysisPreferences() {
    const prefs = {};
    if (state.selectedPresetId) prefs.preset_id = state.selectedPresetId;
    if (state.background_lighting) prefs.background_lighting = state.background_lighting;
    if (state.selling_focus && state.selling_focus.length) prefs.selling_focus = [...state.selling_focus];
    if (state.copy_density) prefs.copy_density = state.copy_density;
    if (state.creativity) prefs.creativity = state.creativity;
    return Object.keys(prefs).length ? prefs : null;
  }

  window.getAnalysisPreferences = getAnalysisPreferences;

  // Intercept analysis endpoints to attach analysis_preferences without touching app.js
  const prevFetch = window.fetch.bind(window);
  window.fetch = function (resource, options) {
    try {
      const url = typeof resource === "string" ? resource : (resource && resource.url) || "";
      const isAnalysisRoute = /\/api\/(prompts|professional\/design-plan|spu\/design-plan|professional\/rewrite-image|spu\/rewrite-image)(\?|$)/.test(url);
      if (isAnalysisRoute && options && typeof options.body === "string") {
        const prefs = getAnalysisPreferences();
        if (prefs) {
          const parsed = JSON.parse(options.body);
          if (parsed && typeof parsed === "object" && !Array.isArray(parsed) && !parsed.analysis_preferences) {
            parsed.analysis_preferences = prefs;
            options = Object.assign({}, options, { body: JSON.stringify(parsed) });
          }
        }
      }
    } catch (e) {
      // never block request
    }
    return prevFetch(resource, options);
  };

  function ensurePanelMount() {
    let panel = document.getElementById("analysisPresetsPanel");
    if (panel) return panel;
    const extraWrap = document.querySelector(".extra-info-wrap");
    if (!extraWrap || !extraWrap.parentNode) return null;
    panel = document.createElement("div");
    panel.id = "analysisPresetsPanel";
    panel.className = "analysis-presets-panel product-context-field";
    extraWrap.parentNode.insertBefore(panel, extraWrap);
    return panel;
  }

  function ensureModal() {
    let overlay = document.getElementById("analysisPresetModal");
    if (overlay) return overlay;
    overlay = document.createElement("div");
    overlay.id = "analysisPresetModal";
    overlay.className = "modal-overlay";
    overlay.style.display = "none";
    overlay.innerHTML = `
      <div class="modal" style="max-width:520px">
        <div class="modal-header">
          <h3 id="analysisPresetModalTitle">新建自定义视觉预设</h3>
          <button class="modal-close" id="analysisPresetModalClose">&times;</button>
        </div>
        <div class="modal-body">
          <div class="preset-modal-grid">
            <div class="preset-modal-field">
              <label for="presetNameInput">预设名称 *</label>
              <input class="input-dark" id="presetNameInput" type="text" maxlength="40" placeholder="如：北欧原木高级风 / 俄语极简棚拍">
            </div>
            <div class="preset-modal-field">
              <label for="presetStyleInput">视觉风格描述</label>
              <textarea class="input-dark" id="presetStyleInput" rows="3" placeholder="描述色调、质感、布景氛围、镜头语言等..."></textarea>
            </div>
            <div class="preset-modal-row">
              <div class="preset-modal-field">
                <label for="presetBgSelect">背景与光影</label>
                <select class="input-dark" id="presetBgSelect"></select>
              </div>
              <div class="preset-modal-field">
                <label for="presetDensitySelect">文案密度</label>
                <select class="input-dark" id="presetDensitySelect"></select>
              </div>
            </div>
            <div class="preset-modal-row">
              <div class="preset-modal-field">
                <label for="presetCreativitySelect">分析创意度</label>
                <select class="input-dark" id="presetCreativitySelect"></select>
              </div>
              <div class="preset-modal-field">
                <label>卖点侧重（可多选）</label>
                <div class="analysis-dim-chips" id="presetFocusPicker"></div>
              </div>
            </div>
            <div class="preset-modal-field">
              <label for="presetExtraRulesInput">附加规则 / 禁词（可选）</label>
              <textarea class="input-dark" id="presetExtraRulesInput" rows="2" placeholder="如：不加促销爆炸贴、禁止人物出镜、强调金属拉丝纹理"></textarea>
            </div>
            <div id="presetModalError" style="color:#ef4444;font-size:12px;display:none"></div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-danger" id="presetModalDelete" style="display:none;margin-right:auto">删除预设</button>
          <button class="btn btn-outline" id="presetModalCancel">取消</button>
          <button class="btn btn-gradient" id="presetModalSave">保存预设</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);

    const close = () => { overlay.style.display = "none"; };
    overlay.querySelector("#analysisPresetModalClose").addEventListener("click", close);
    overlay.querySelector("#presetModalCancel").addEventListener("click", close);
    overlay.addEventListener("click", (ev) => { if (ev.target === overlay) close(); });
    overlay.querySelector("#presetModalSave").addEventListener("click", saveModalPreset);
    overlay.querySelector("#presetModalDelete").addEventListener("click", deleteModalPreset);
    return overlay;
  }

  function populateModalSelect(sel, options, selectedValue, includeEmpty) {
    sel.innerHTML = "";
    if (includeEmpty) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "由 AI 自动判断";
      sel.appendChild(opt);
    }
    (options || []).forEach((item) => {
      const opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = item.label;
      if (item.id === selectedValue) opt.selected = true;
      sel.appendChild(opt);
    });
  }

  function openPresetModal(preset) {
    const overlay = ensureModal();
    const isEdit = Boolean(preset && !preset.builtin);
    state.editingPresetId = isEdit ? preset.id : "";

    overlay.querySelector("#analysisPresetModalTitle").textContent = isEdit ? "编辑自定义预设" : "新建自定义视觉预设";
    overlay.querySelector("#presetNameInput").value = isEdit ? (preset.name || "") : "";
    overlay.querySelector("#presetStyleInput").value = isEdit ? (preset.style_prompt || "") : "";
    overlay.querySelector("#presetExtraRulesInput").value = isEdit ? (preset.extra_rules || "") : "";

    populateModalSelect(
      overlay.querySelector("#presetBgSelect"),
      state.dimensions.background_lighting,
      isEdit ? preset.background_lighting : state.background_lighting,
      true
    );
    populateModalSelect(
      overlay.querySelector("#presetDensitySelect"),
      state.dimensions.copy_density,
      isEdit ? preset.copy_density : state.copy_density,
      true
    );
    populateModalSelect(
      overlay.querySelector("#presetCreativitySelect"),
      state.dimensions.creativity,
      isEdit ? (preset.creativity || "balanced") : (state.creativity || "balanced"),
      false
    );

    const focusSelected = new Set(isEdit ? (preset.selling_focus || []) : state.selling_focus);
    const picker = overlay.querySelector("#presetFocusPicker");
    picker.innerHTML = (state.dimensions.selling_focus || []).map((item) => (
      `<button type="button" class="analysis-dim-chip ${focusSelected.has(item.id) ? "active" : ""}" data-focus="${esc(item.id)}">${esc(item.label)}</button>`
    )).join("");
    picker.querySelectorAll("button").forEach((btn) => {
      btn.addEventListener("click", () => btn.classList.toggle("active"));
    });

    const delBtn = overlay.querySelector("#presetModalDelete");
    delBtn.style.display = isEdit ? "" : "none";
    const errEl = overlay.querySelector("#presetModalError");
    errEl.style.display = "none";
    overlay.style.display = "flex";
  }

  async function saveModalPreset() {
    const overlay = ensureModal();
    const errEl = overlay.querySelector("#presetModalError");
    errEl.style.display = "none";

    const focus = Array.from(overlay.querySelectorAll("#presetFocusPicker .analysis-dim-chip.active"))
      .map((btn) => btn.dataset.focus);
    const payload = {
      name: overlay.querySelector("#presetNameInput").value.trim(),
      style_prompt: overlay.querySelector("#presetStyleInput").value.trim(),
      background_lighting: overlay.querySelector("#presetBgSelect").value,
      selling_focus: focus,
      copy_density: overlay.querySelector("#presetDensitySelect").value,
      creativity: overlay.querySelector("#presetCreativitySelect").value,
      extra_rules: overlay.querySelector("#presetExtraRulesInput").value.trim(),
    };

    const isEdit = Boolean(state.editingPresetId);
    const url = isEdit ? `api/analysis-presets/${encodeURIComponent(state.editingPresetId)}` : "api/analysis-presets";
    const method = isEdit ? "PUT" : "POST";

    try {
      const resp = await fetch(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "保存预设失败");
      await fetchPresets();
      if (data.item && data.item.id) {
        selectPreset(data.item.id, true);
      }
      overlay.style.display = "none";
    } catch (err) {
      errEl.textContent = err.message || "保存失败";
      errEl.style.display = "block";
    }
  }

  async function deleteModalPreset() {
    if (!state.editingPresetId) return;
    const overlay = ensureModal();
    try {
      const resp = await fetch(`api/analysis-presets/${encodeURIComponent(state.editingPresetId)}`, { method: "DELETE" });
      if (!resp.ok) {
        const data = await resp.json();
        throw new Error(data.error || "删除失败");
      }
      if (state.selectedPresetId === state.editingPresetId) {
        state.selectedPresetId = "";
        saveState();
      }
      await fetchPresets();
      overlay.style.display = "none";
    } catch (err) {
      const errEl = overlay.querySelector("#presetModalError");
      errEl.textContent = err.message || "删除失败";
      errEl.style.display = "block";
    }
  }

  function selectPreset(presetId, forceSelect) {
    if (!forceSelect && state.selectedPresetId === presetId) {
      state.selectedPresetId = "";
      state.background_lighting = "";
      state.selling_focus = [];
      state.copy_density = "";
      state.creativity = "";
    } else {
      state.selectedPresetId = presetId;
      const preset = findPreset(presetId);
      if (preset) {
        state.background_lighting = preset.background_lighting || "";
        state.selling_focus = Array.isArray(preset.selling_focus) ? [...preset.selling_focus] : [];
        state.copy_density = preset.copy_density || "";
        state.creativity = preset.creativity || "";
      }
    }
    saveState();
    renderPanel();
  }

  function renderPanel() {
    const panel = ensurePanelMount();
    if (!panel) return;
    const activePreset = findPreset(state.selectedPresetId);
    const activeCount = [
      state.selectedPresetId,
      state.background_lighting,
      state.selling_focus.length ? "1" : "",
      state.copy_density,
      state.creativity,
    ].filter(Boolean).length;

    const chipsHtml = allPresets().map((item) => {
      const active = item.id === state.selectedPresetId ? "active" : "";
      const editIcon = item.builtin
        ? ""
        : `<span class="chip-edit-btn" data-edit-preset="${esc(item.id)}" title="编辑自定义预设">✎</span>`;
      return `<button type="button" class="analysis-preset-chip ${active}" data-preset-id="${esc(item.id)}" title="${esc(item.summary || item.style_prompt || "")}">${esc(item.name)}${editIcon}</button>`;
    }).join("");

    const dimSection = (groupKey, label, multi) => {
      const items = state.dimensions[groupKey] || [];
      if (!items.length) return "";
      const chips = items.map((opt) => {
        const isActive = multi
          ? state.selling_focus.includes(opt.id)
          : state[groupKey] === opt.id;
        return `<button type="button" class="analysis-dim-chip ${isActive ? "active" : ""}" data-dim-group="${groupKey}" data-dim-id="${esc(opt.id)}" data-dim-multi="${multi ? "1" : "0"}" title="${esc(opt.directive)}">${esc(opt.label)}</button>`;
      }).join("");
      return `<div class="analysis-dim-row"><span class="analysis-dim-label">${label}</span><div class="analysis-dim-chips">${chips}</div></div>`;
    };

    const summaryText = activePreset
      ? `${activePreset.name}：${activePreset.summary || activePreset.style_prompt || ""}`
      : (activeCount ? "已启用自定义视觉维度微调" : "未选预设时由 AI 按平台风格自动分析");

    panel.innerHTML = `
      <div class="analysis-presets-header">
        <div class="analysis-presets-title">
          <span>视觉方向预设</span>
          ${activeCount ? `<span class="analysis-presets-badge">已选</span>` : ""}
        </div>
        <div class="analysis-presets-actions">
          <button type="button" class="btn btn-xs btn-outline" id="toggleAnalysisDimsBtn">${state.expanded ? "收起微调" : "维度微调"}</button>
          <button type="button" class="btn btn-xs btn-outline" id="newAnalysisPresetBtn">+ 自定义</button>
        </div>
      </div>
      <div class="analysis-preset-chips">${chipsHtml}</div>
      <div class="analysis-presets-summary">${esc(summaryText)}</div>
      <div class="analysis-dimensions-box" style="display:${state.expanded ? "flex" : "none"}">
        ${dimSection("background_lighting", "背景与光影", false)}
        ${dimSection("selling_focus", "卖点侧重（可多选）", true)}
        ${dimSection("copy_density", "画面文案密度", false)}
        ${dimSection("creativity", "分析创意度（稳健 / 均衡 / 创意）", false)}
      </div>
    `;

    panel.querySelector("#toggleAnalysisDimsBtn").addEventListener("click", () => {
      state.expanded = !state.expanded;
      renderPanel();
    });
    panel.querySelector("#newAnalysisPresetBtn").addEventListener("click", () => openPresetModal(null));

    panel.querySelectorAll(".analysis-preset-chip").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        const editTrigger = ev.target.closest("[data-edit-preset]");
        if (editTrigger) {
          ev.stopPropagation();
          const preset = findPreset(editTrigger.dataset.editPreset);
          if (preset) openPresetModal(preset);
          return;
        }
        selectPreset(btn.dataset.presetId, false);
      });
    });

    panel.querySelectorAll(".analysis-dim-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const group = btn.dataset.dimGroup;
        const id = btn.dataset.dimId;
        const multi = btn.dataset.dimMulti === "1";
        if (multi) {
          if (state.selling_focus.includes(id)) {
            state.selling_focus = state.selling_focus.filter((x) => x !== id);
          } else {
            state.selling_focus = [...state.selling_focus, id];
          }
        } else {
          state[group] = state[group] === id ? "" : id;
        }
        saveState();
        renderPanel();
      });
    });
  }

  async function fetchPresets() {
    try {
      const resp = await fetch("api/analysis-presets");
      if (!resp.ok) return;
      const data = await resp.json();
      state.builtin = Array.isArray(data.builtin) ? data.builtin : [];
      state.custom = Array.isArray(data.custom) ? data.custom : [];
      state.dimensions = data.dimensions || {};
      if (state.selectedPresetId && !findPreset(state.selectedPresetId)) {
        state.selectedPresetId = "";
        saveState();
      }
      renderPanel();
    } catch (e) {
      // ignore initial load error
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    loadSavedState();
    fetchPresets();
  });
})();
