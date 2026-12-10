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
    perImage: {},
    activeAccordionKey: "",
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
      state.perImage = saved.perImage && typeof saved.perImage === "object" ? saved.perImage : {};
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
        perImage: state.perImage,
      }));
    } catch (e) {
      // ignore storage errors
    }
  }

  function getCurrentImageSlots() {
    const mode = document.body.dataset.imageMode || "set";
    if (mode === "detail") {
      return [
        { key: "detail_1", slot_label: "模块 1 · 首屏海报", image_type: "detail" },
        { key: "detail_2", slot_label: "模块 2 · 功能卖点", image_type: "detail" },
        { key: "detail_3", slot_label: "模块 3 · 细节/场景", image_type: "detail" },
        { key: "detail_4", slot_label: "模块 4 · 对比升级/参数", image_type: "detail" },
      ];
    }
    const order = ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"];
    const slots = [];
    order.forEach((type) => {
      const inp = document.querySelector(`.type-count-input[data-type="${type}"]`);
      const count = Math.max(0, Number(inp ? inp.value : 0) || 0);
      for (let i = 1; i <= count; i++) {
        slots.push({
          key: `${type}_${i}`,
          slot_label: `${type} ${i}`,
          image_type: type,
        });
      }
    });
    if (!slots.length) {
      slots.push({ key: "主图_1", slot_label: "主图 1", image_type: "主图" });
    }
    return slots;
  }

  const SLOT_TYPE_CONFIG = {
    主图: [
      { key: "main_bg", label: "背景取向", multi: false, options: [
        { id: "bg_white", label: "纯白棚拍" },
        { id: "bg_solid", label: "质感纯色" },
        { id: "bg_table", label: "微场景台面" },
        { id: "bg_dark", label: "高级暗调" },
      ]},
      { key: "main_copy", label: "画面文案", multi: false, options: [
        { id: "copy_none", label: "不要文字" },
        { id: "copy_headline", label: "极简大标题" },
        { id: "copy_badge", label: "标题+卖点徽章" },
      ]},
    ],
    卖点图: [
      { key: "selling_focus", label: "卖点侧重（可多选）", multi: true, fromDim: "selling_focus" },
      { key: "copy_density", label: "文案密度", multi: false, fromDim: "copy_density" },
    ],
    场景图: [
      { key: "scene_deco", label: "装修 / 环境风格", multi: false, options: [
        { id: "deco_nordic", label: "北欧极简" },
        { id: "deco_cream", label: "奶油温馨" },
        { id: "deco_wood", label: "原木日系" },
        { id: "deco_luxury", label: "现代轻奢" },
        { id: "deco_industrial", label: "工业科技" },
        { id: "deco_outdoor", label: "户外自然" },
      ]},
      { key: "scene_text", label: "画面文字", multi: false, options: [
        { id: "scene_no_text", label: "不要文字" },
        { id: "scene_light_text", label: "允许少量氛围字" },
      ]},
    ],
    尺寸图: [
      { key: "size_style", label: "展示方式", multi: false, options: [
        { id: "size_outline", label: "外轮廓标注线" },
        { id: "size_multi_view", label: "多视角尺寸" },
        { id: "size_ref_prop", label: "实物比例参照" },
      ]},
      { key: "size_density", label: "标注密度", multi: false, options: [
        { id: "size_core_only", label: "仅核心长宽高" },
        { id: "size_full_detail", label: "含细节与配件尺寸" },
      ]},
    ],
    信息图: [
      { key: "info_focus", label: "信息侧重（可多选）", multi: true, options: [
        { id: "info_material", label: "材质用料" },
        { id: "info_specs", label: "规格参数" },
        { id: "info_steps", label: "使用步骤" },
        { id: "info_accessories", label: "配件清单" },
      ]},
      { key: "info_layout", label: "排版密度", multi: false, options: [
        { id: "info_light", label: "轻量信息卡" },
        { id: "info_matrix", label: "丰富参数矩阵" },
      ]},
    ],
    对比图: [
      { key: "cmp_focus", label: "对比焦点（可多选）", multi: true, options: [
        { id: "cmp_material", label: "材质用料" },
        { id: "cmp_craft", label: "做工细节" },
        { id: "cmp_experience", label: "使用体验" },
        { id: "cmp_durability", label: "耐用度" },
      ]},
      { key: "cmp_split", label: "分屏方式", multi: false, options: [
        { id: "split_lr", label: "左右分屏" },
        { id: "split_tb", label: "上下分屏" },
      ]},
      { key: "cmp_badge", label: "对比标识", multi: false, options: [
        { id: "cmp_badge_only", label: "简洁 ❌ vs ✓" },
        { id: "cmp_badge_short", label: "带短句对比说明" },
      ]},
    ],
    配件清单图: [
      { key: "acc_layout", label: "构图方式", multi: false, options: [
        { id: "acc_flatlay", label: "平铺俯拍全家福" },
        { id: "acc_grid", label: "分格编号展示" },
      ]},
      { key: "acc_scope", label: "展示范围", multi: false, options: [
        { id: "acc_with_main", label: "含主体+配件" },
        { id: "acc_only", label: "仅展示配件" },
      ]},
      { key: "acc_label", label: "标注方式", multi: false, options: [
        { id: "acc_qty_name", label: "标清名称与数量" },
        { id: "acc_name_only", label: "仅标名称" },
      ]},
    ],
  };

  function slotConfigKey(slot) {
    if (slot.key === "detail_1") return "主图";
    if (slot.key === "detail_2") return "卖点图";
    if (slot.key === "detail_3") return "场景图";
    if (slot.key === "detail_4") return "对比图";
    return slot.image_type || "主图";
  }

  function getSlotPrefs(key) {
    const existing = state.perImage[key];
    if (existing && typeof existing === "object") {
      return existing;
    }
    return {};
  }

  function setSlotPrefs(key, patch) {
    const cur = getSlotPrefs(key);
    state.perImage[key] = { ...cur, ...patch };
    saveState();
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
    const slots = getCurrentImageSlots();
    const perItems = slots.map((slot) => {
      const sp = getSlotPrefs(slot.key);
      const custom_options = {};
      const rows = SLOT_TYPE_CONFIG[slotConfigKey(slot)] || [];
      rows.forEach((r) => {
        if (r.fromDim) return;
        const val = sp[r.key];
        if ((Array.isArray(val) && val.length) || (!Array.isArray(val) && val)) {
          custom_options[r.key] = val;
        }
      });
      return {
        slot_label: slot.slot_label,
        image_type: slot.image_type,
        selling_focus: Array.isArray(sp.selling_focus) ? sp.selling_focus : [],
        copy_density: sp.copy_density || "",
        custom_options,
      };
    }).filter((x) => (x.selling_focus && x.selling_focus.length) || x.copy_density || Object.keys(x.custom_options || {}).length);
    if (perItems.length) prefs.per_image_preferences = perItems;
    return Object.keys(prefs).length ? prefs : null;
  }

  window.getAnalysisPreferences = getAnalysisPreferences;

  // Intercept analysis endpoints to attach analysis_preferences without touching app.js
  const prevFetch = window.fetch.bind(window);
  window.fetch = function (resource, options) {
    try {
      const url = typeof resource === "string" ? resource : (resource && resource.url) || "";
      const isAnalysisRoute = /(?:^|\/)api\/(prompts|professional\/design-plan|spu\/design-plan|professional\/rewrite-image|spu\/rewrite-image)(?:\?|$)/.test(url);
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
    const anchor = document.querySelector(".listing-keywords-input-wrap") || document.querySelector(".extra-info-wrap");
    if (!anchor || !anchor.parentNode) return null;
    panel = document.createElement("div");
    panel.id = "analysisPresetsPanel";
    panel.className = "analysis-presets-panel product-context-field";
    anchor.parentNode.insertBefore(panel, anchor);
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

    const dimSection = (groupKey, label, multi, slotKey, slotVal) => {
      const items = state.dimensions[groupKey] || [];
      if (!items.length) return "";
      const chips = items.map((opt) => {
        const isActive = slotKey
          ? (multi ? (slotVal || []).includes(opt.id) : slotVal === opt.id)
          : (multi ? state.selling_focus.includes(opt.id) : state[groupKey] === opt.id);
        return `<button type="button" class="analysis-dim-chip ${isActive ? "active" : ""}" data-dim-group="${groupKey}" data-dim-id="${esc(opt.id)}" data-dim-multi="${multi ? "1" : "0"}" ${slotKey ? `data-slot-key="${esc(slotKey)}"` : ""} title="${esc(opt.directive)}">${esc(opt.label)}</button>`;
      }).join("");
      return `<div class="analysis-dim-row"><span class="analysis-dim-label">${label}</span><div class="analysis-dim-chips">${chips}</div></div>`;
    };

    const labelOfDim = (groupKey, id) => {
      const found = (state.dimensions[groupKey] || []).find((x) => x.id === id);
      return found ? found.label : id;
    };

    const slots = getCurrentImageSlots();
    if (!slots.some((s) => s.key === state.activeAccordionKey)) {
      state.activeAccordionKey = slots[0] ? slots[0].key : "";
    }

    const accordionHtml = slots.map((slot) => {
      const sp = getSlotPrefs(slot.key);
      const isOpen = state.activeAccordionKey === slot.key;
      const rows = SLOT_TYPE_CONFIG[slotConfigKey(slot)] || [];
      const summaryParts = [];
      rows.forEach((r) => {
        const opts = r.fromDim ? (state.dimensions[r.fromDim] || []) : (r.options || []);
        const val = sp[r.key];
        const vals = Array.isArray(val) ? val : (val ? [val] : []);
        vals.forEach((vid) => {
          const found = opts.find((o) => o.id === vid);
          if (found) summaryParts.push(found.label);
        });
      });
      const summaryLabel = summaryParts.length ? summaryParts.join(" · ") : "默认";
      const bodyRowsHtml = rows.map((r) => {
        const opts = r.fromDim ? (state.dimensions[r.fromDim] || []) : (r.options || []);
        if (!opts.length) return "";
        const val = sp[r.key];
        const chips = opts.map((opt) => {
          const isActive = r.multi
            ? (Array.isArray(val) && val.includes(opt.id))
            : val === opt.id;
          return `<button type="button" class="analysis-dim-chip ${isActive ? "active" : ""}" data-slot-key="${esc(slot.key)}" data-dim-group="${esc(r.key)}" data-dim-id="${esc(opt.id)}" data-dim-multi="${r.multi ? "1" : "0"}" title="${esc(opt.directive || opt.label)}">${esc(opt.label)}</button>`;
        }).join("");
        return `<div class="analysis-dim-row"><span class="analysis-dim-label">${esc(r.label)}</span><div class="analysis-dim-chips">${chips}</div></div>`;
      }).join("");
      return `
        <div class="per-image-card ${isOpen ? "is-open" : ""}">
          <button type="button" class="per-image-card-head" data-acc-key="${esc(slot.key)}">
            <span class="per-image-card-title">${esc(slot.slot_label)}</span>
            <span class="per-image-card-meta">${esc(summaryLabel)} ${isOpen ? "▾" : "▸"}</span>
          </button>
          <div class="per-image-card-body" style="display:${isOpen ? "flex" : "none"}">
            ${bodyRowsHtml}
          </div>
        </div>
      `;
    }).join("");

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
        ${dimSection("background_lighting", "全局背景与光影", false, "", "")}
        ${dimSection("creativity", "分析创意度（稳健 / 均衡 / 创意）", false, "", "")}
        <div class="per-image-accordion">
          <div class="analysis-dim-label" style="margin-bottom:4px">按图 / 模块独立微调（点选展开）</div>
          ${accordionHtml}
        </div>
      </div>
    `;

    panel.querySelector("#toggleAnalysisDimsBtn").addEventListener("click", () => {
      state.expanded = !state.expanded;
      renderPanel();
    });
    panel.querySelector("#newAnalysisPresetBtn").addEventListener("click", () => openPresetModal(null));

    panel.querySelectorAll(".per-image-card-head").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.accKey;
        state.activeAccordionKey = state.activeAccordionKey === key ? "" : key;
        renderPanel();
      });
    });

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
        const slotKey = btn.dataset.slotKey || "";
        if (slotKey) {
          const cur = getSlotPrefs(slotKey);
          if (multi) {
            const arr = Array.isArray(cur[group]) ? cur[group] : [];
            const nextArr = arr.includes(id) ? arr.filter((x) => x !== id) : [...arr, id];
            setSlotPrefs(slotKey, { [group]: nextArr });
          } else {
            setSlotPrefs(slotKey, { [group]: cur[group] === id ? "" : id });
          }
        } else if (multi) {
          if (state.selling_focus.includes(id)) {
            state.selling_focus = state.selling_focus.filter((x) => x !== id);
          } else {
            state.selling_focus = [...state.selling_focus, id];
          }
          saveState();
        } else {
          state[group] = state[group] === id ? "" : id;
          saveState();
        }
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
    window.addEventListener("imageSlotsChanged", () => renderPanel());
    document.addEventListener("click", (ev) => {
      if (ev.target.closest(".type-count-btn") || ev.target.closest("#modeTabs .mode-tab")) {
        setTimeout(renderPanel, 20);
      }
    });
  });
})();
