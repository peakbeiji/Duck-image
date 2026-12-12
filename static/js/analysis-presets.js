/* Unified Category Template Library & Template-Bound Per-Image Clickable Tag Pools */
(function () {
  const STORAGE_KEY = "ai_image_analysis_preferences_v2";
  const IMAGE_TYPES = ["主图", "卖点图", "场景图", "尺寸图", "信息图", "对比图", "配件清单图"];

  const state = {
    builtin: [],
    custom: [],
    categories: [],
    hiddenCategories: [],
    defaultSlotTags: {},
    imageTypeGroups: {},
    dimensions: {},
    selectedPresetId: "",
    background_lighting: "",
    creativity: "",
    // perImage[slotKey] = { selected_tags: string[] | null, custom_note: string, <fixed-row option ids> }
    perImage: {},
    activeAccordionKey: "",
    addingTag: { slotKey: "", group: "", newRow: false, multi: true },
    expanded: false,
    editingPresetId: "",
    draftSlotTags: {},
    modalActiveType: "主图",
    libraryCategory: "__all__",
    librarySearch: "",
    addingCategory: false,
    renamingCategory: "",
  };

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function cloneSlotTags(src) {
    const out = {};
    IMAGE_TYPES.forEach((t) => {
      const list = src && Array.isArray(src[t]) ? src[t] : [];
      out[t] = list.map((x) => ({
        label: String(x && x.label ? x.label : "").trim(),
        default: Boolean(x && x.default),
        custom: Boolean(x && x.custom),
        group: String(x && x.group ? x.group : "").trim(),
        multi: x && x.multi !== undefined ? Boolean(x.multi) : undefined,
      })).filter((x) => x.label);
    });
    return out;
  }

  function loadSavedState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY) || localStorage.getItem("ai_image_analysis_preferences_v1");
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (!saved || typeof saved !== "object") return;
      state.selectedPresetId = saved.selectedPresetId || "";
      state.background_lighting = saved.background_lighting || "";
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
        { key: "detail_1", slot_label: "模块 1 · 首屏海报", image_type: "主图" },
        { key: "detail_2", slot_label: "模块 2 · 功能卖点", image_type: "卖点图" },
        { key: "detail_3", slot_label: "模块 3 · 细节/场景", image_type: "场景图" },
        { key: "detail_4", slot_label: "模块 4 · 对比升级/参数", image_type: "对比图" },
      ];
    }
    const slots = [];
    IMAGE_TYPES.forEach((type) => {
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

  function allPresets() {
    return [...state.custom, ...state.builtin];
  }

  function findPreset(id) {
    return allPresets().find((item) => item.id === id) || null;
  }

  function getActiveTagPool(imageType) {
    const activePreset = findPreset(state.selectedPresetId);
    if (activePreset) {
      return (activePreset.slot_tags && Array.isArray(activePreset.slot_tags[imageType]))
        ? activePreset.slot_tags[imageType]
        : [];
    }
    return (state.defaultSlotTags && state.defaultSlotTags[imageType]) || [];
  }

  function getSlotState(slotKey) {
    const cur = state.perImage[slotKey];
    return cur && typeof cur === "object" ? cur : {};
  }

  function dedupeSingleGroups(labels, pool) {
    const byLabel = new Map(pool.map((x) => [x.label, x]));
    const seenSingle = new Set();
    const out = [];
    labels.forEach((lbl) => {
      const t = byLabel.get(lbl);
      if (!t) return;
      if (t.multi === false) {
        if (seenSingle.has(t.group)) return;
        seenSingle.add(t.group);
      }
      out.push(lbl);
    });
    return out;
  }

  function getEffectiveSelectedTags(slotKey, imageType) {
    const pool = getActiveTagPool(imageType);
    const validLabels = new Set(pool.map((x) => x.label));
    const sp = getSlotState(slotKey);
    if (Array.isArray(sp.selected_tags)) {
      return sp.selected_tags.filter((lbl) => validLabels.has(lbl));
    }
    // Untouched slot starts with this template's default-selected tags (one per single-select row)
    return dedupeSingleGroups(pool.filter((x) => x.default).map((x) => x.label), pool);
  }

  function computeNextSelection(slotKey, imageType, tag, forceOn) {
    const pool = getActiveTagPool(imageType);
    const t = pool.find((x) => x.label === tag);
    const cur = getEffectiveSelectedTags(slotKey, imageType);
    if (cur.includes(tag) && !forceOn) return cur.filter((x) => x !== tag);
    let next = cur.includes(tag) ? cur : [...cur, tag];
    if (t && t.multi === false) {
      const siblings = pool.filter((x) => x.group === t.group && x.label !== tag).map((x) => x.label);
      next = next.filter((l) => !siblings.includes(l));
    }
    return next;
  }

  function groupPool(imageType) {
    const pool = getActiveTagPool(imageType);
    const schema = state.imageTypeGroups[imageType] || [];
    const groups = [];
    const index = new Map();
    pool.forEach((t) => {
      const name = t.group || (schema[0] ? schema[0].name : "快捷标签");
      if (!index.has(name)) {
        const schemaItem = schema.find((g) => g.name === name);
        index.set(name, groups.length);
        groups.push({ name, multi: schemaItem ? schemaItem.multi : t.multi !== false, tags: [] });
      }
      groups[index.get(name)].tags.push(t);
    });
    const order = schema.map((g) => g.name);
    groups.sort((a, b) => {
      const ia = order.indexOf(a.name);
      const ib = order.indexOf(b.name);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
    });
    return groups;
  }

  function setSlotState(slotKey, patch) {
    state.perImage[slotKey] = { ...getSlotState(slotKey), ...patch };
    saveState();
  }

  function getCategoriesList() {
    const cats = [];
    const pushUnique = (name) => {
      const clean = String(name || "").trim();
      if (clean && !cats.includes(clean)) cats.push(clean);
    };
    (state.categories || []).forEach(pushUnique);
    allPresets().forEach((p) => pushUnique(p.category || "通用风格"));
    return cats;
  }

  function slotSummaryParts(slot) {
    const parts = [...getEffectiveSelectedTags(slot.key, slot.image_type)];
    const sp = getSlotState(slot.key);
    if (sp.custom_note && String(sp.custom_note).trim()) parts.push("临时补充");
    return parts;
  }

  function getAnalysisPreferences() {
    const prefs = {};
    if (state.selectedPresetId) {
      prefs.preset_id = state.selectedPresetId;
      // Always pass explicit global lighting/creativity when a template is active so turning them off takes effect
      prefs.background_lighting = state.background_lighting || "";
      prefs.creativity = state.creativity || "";
    } else {
      if (state.background_lighting) prefs.background_lighting = state.background_lighting;
      if (state.creativity) prefs.creativity = state.creativity;
    }
    const slots = getCurrentImageSlots();
    const perItems = slots.map((slot) => ({
      slot_label: slot.slot_label,
      image_type: slot.image_type,
      selected_tags: getEffectiveSelectedTags(slot.key, slot.image_type),
      custom_note: String(getSlotState(slot.key).custom_note || "").trim(),
    })).filter((x) => x.selected_tags.length || x.custom_note);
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

  // ── 1. Big Template Library Modal (Custom Category Sidebar + 2-Column Cards) ──
  function ensureLibraryModal() {
    let overlay = document.getElementById("templateLibraryModal");
    if (overlay) return overlay;
    overlay = document.createElement("div");
    overlay.id = "templateLibraryModal";
    overlay.className = "modal-overlay";
    overlay.style.display = "none";
    overlay.innerHTML = `
      <div class="modal template-library-modal">
        <div class="modal-header">
          <div class="tpl-lib-head-left">
            <h3>类目模板库</h3>
            <span class="tpl-lib-subtitle">每个模板自带专属 7 大图类型小卡片；切换模板时左侧微调标签自动联动替换</span>
          </div>
          <button class="modal-close" id="templateLibraryClose">&times;</button>
        </div>
        <div class="tpl-lib-toolbar">
          <input class="input-dark tpl-lib-search" id="templateLibrarySearch" type="search" placeholder="搜索类目、模板名称、风格或小卡片标签..." autocomplete="off">
          <button type="button" class="btn btn-sm btn-gradient" id="templateLibraryNewBtn">+ 新建模板</button>
        </div>
        <div class="tpl-lib-body">
          <aside class="tpl-lib-sidebar" id="templateLibraryCategories"></aside>
          <div class="tpl-lib-content" id="templateLibraryGrid"></div>
        </div>
        <div class="modal-footer">
          <span class="tpl-lib-footer-status" id="templateLibraryStatus"></span>
          <button type="button" class="btn btn-outline" id="templateLibraryClearBtn" style="display:none">切回默认通用</button>
          <button type="button" class="btn btn-outline" id="templateLibraryDoneBtn">关闭</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);

    const close = () => { overlay.style.display = "none"; };
    overlay.querySelector("#templateLibraryClose").addEventListener("click", close);
    overlay.querySelector("#templateLibraryDoneBtn").addEventListener("click", close);
    overlay.addEventListener("click", (ev) => { if (ev.target === overlay) close(); });
    overlay.querySelector("#templateLibraryNewBtn").addEventListener("click", () => {
      const presetCat = (state.libraryCategory && !state.libraryCategory.startsWith("__"))
        ? state.libraryCategory
        : "";
      openPresetModal(null, { defaultCategory: presetCat });
    });
    overlay.querySelector("#templateLibraryClearBtn").addEventListener("click", () => {
      if (state.selectedPresetId) {
        selectPreset(state.selectedPresetId, false);
        renderLibraryModal();
      }
    });
    overlay.querySelector("#templateLibrarySearch").addEventListener("input", (ev) => {
      state.librarySearch = (ev.target.value || "").trim().toLowerCase();
      renderLibraryModal();
    });
    return overlay;
  }

  function openLibraryModal() {
    const overlay = ensureLibraryModal();
    const searchInput = overlay.querySelector("#templateLibrarySearch");
    if (searchInput) searchInput.value = state.librarySearch || "";
    renderLibraryModal();
    overlay.style.display = "flex";
  }

  function renderLibraryModal() {
    const overlay = document.getElementById("templateLibraryModal");
    if (!overlay) return;
    const all = allPresets();
    const categories = getCategoriesList();

    if (
      state.libraryCategory !== "__all__" &&
      state.libraryCategory !== "__custom__" &&
      !categories.includes(state.libraryCategory)
    ) {
      state.libraryCategory = "__all__";
    }

    const catSidebar = overlay.querySelector("#templateLibraryCategories");
    const fixedHtml = [
      { key: "__all__", label: "全部模板", count: all.length },
      { key: "__custom__", label: "我的模板", count: state.custom.length },
    ].map((item) => {
      const active = state.libraryCategory === item.key ? "active" : "";
      return `
        <button type="button" class="tpl-lib-cat-btn ${active}" data-lib-cat="${esc(item.key)}">
          <span class="tpl-lib-cat-name">${esc(item.label)}</span>
          <span class="tpl-lib-cat-count">${item.count}</span>
        </button>
      `;
    }).join("");

    const addInputHtml = state.addingCategory
      ? `<div class="tpl-lib-cat-inline-form">
           <input type="text" class="input-dark tpl-lib-cat-inline-input" id="tplLibNewCatInput" maxlength="20" placeholder="输入类目名，回车保存">
           <div class="tpl-lib-cat-inline-btns">
             <button type="button" class="btn btn-xs btn-gradient" id="tplLibNewCatSave">保存</button>
             <button type="button" class="btn btn-xs btn-outline" id="tplLibNewCatCancel">取消</button>
           </div>
         </div>`
      : "";

    const catItemsHtml = categories.map((cat) => {
      const count = all.filter((p) => (p.category || "未分类") === cat).length;
      if (state.renamingCategory === cat) {
        return `
          <div class="tpl-lib-cat-inline-form">
            <input type="text" class="input-dark tpl-lib-cat-inline-input" id="tplLibRenameCatInput" maxlength="20" value="${esc(cat)}">
            <div class="tpl-lib-cat-inline-btns">
              <button type="button" class="btn btn-xs btn-gradient" id="tplLibRenameCatSave">确定</button>
              <button type="button" class="btn btn-xs btn-outline" id="tplLibRenameCatCancel">取消</button>
            </div>
          </div>
        `;
      }
      const active = state.libraryCategory === cat ? "active" : "";
      return `
        <div class="tpl-lib-cat-row ${active}">
          <button type="button" class="tpl-lib-cat-btn ${active}" data-lib-cat="${esc(cat)}">
            <span class="tpl-lib-cat-name">${esc(cat)}</span>
            <span class="tpl-lib-cat-count">${count}</span>
          </button>
          <span class="tpl-lib-cat-ops">
            <button type="button" class="tpl-lib-cat-op" data-cat-rename="${esc(cat)}" title="重命名类目">✎</button>
            <button type="button" class="tpl-lib-cat-op is-danger" data-cat-delete="${esc(cat)}" title="删除此分类">&times;</button>
          </span>
        </div>
      `;
    }).join("");

    const restoreHtml = state.hiddenCategories.length
      ? `<button type="button" class="tpl-lib-restore-btn" id="tplLibRestoreCatsBtn" title="恢复已隐藏的官方默认类目">↺ 恢复默认类目 (${state.hiddenCategories.length})</button>`
      : "";

    catSidebar.innerHTML = `
      ${fixedHtml}
      <div class="tpl-lib-cat-divider"></div>
      <div class="tpl-lib-cat-section-head">
        <span>类目分类</span>
        <button type="button" class="tpl-lib-cat-add-btn" id="tplLibAddCatBtn">+ 分类</button>
      </div>
      ${addInputHtml}
      <div class="tpl-lib-cat-list">${catItemsHtml || `<div class="tpl-lib-cat-empty">暂无类目，点右上角「+ 分类」添加</div>`}</div>
      ${restoreHtml}
    `;

    catSidebar.querySelectorAll(".tpl-lib-cat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.libraryCategory = btn.dataset.libCat || "__all__";
        renderLibraryModal();
      });
    });

    catSidebar.querySelector("#tplLibAddCatBtn")?.addEventListener("click", () => {
      state.addingCategory = !state.addingCategory;
      state.renamingCategory = "";
      renderLibraryModal();
      catSidebar.querySelector("#tplLibNewCatInput")?.focus();
    });

    const submitNewCategory = async () => {
      const inp = catSidebar.querySelector("#tplLibNewCatInput");
      const name = (inp ? inp.value : "").trim();
      if (!name) return;
      try {
        const resp = await fetch("api/analysis-presets/categories", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "新增类目失败");
        state.addingCategory = false;
        state.libraryCategory = name;
        await fetchPresets();
        renderLibraryModal();
      } catch (err) {
        alert(err.message || "新增类目失败");
      }
    };
    catSidebar.querySelector("#tplLibNewCatSave")?.addEventListener("click", submitNewCategory);
    catSidebar.querySelector("#tplLibNewCatCancel")?.addEventListener("click", () => { state.addingCategory = false; renderLibraryModal(); });
    catSidebar.querySelector("#tplLibNewCatInput")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); submitNewCategory(); }
      if (ev.key === "Escape") { state.addingCategory = false; renderLibraryModal(); }
    });

    const submitRenameCategory = async () => {
      const oldName = state.renamingCategory;
      const inp = catSidebar.querySelector("#tplLibRenameCatInput");
      const newName = (inp ? inp.value : "").trim();
      if (!oldName || !newName) return;
      try {
        const resp = await fetch("api/analysis-presets/categories", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ old_name: oldName, new_name: newName }),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "重命名失败");
        if (state.libraryCategory === oldName) state.libraryCategory = newName;
        state.renamingCategory = "";
        await fetchPresets();
        renderLibraryModal();
      } catch (err) {
        alert(err.message || "重命名失败");
      }
    };
    catSidebar.querySelector("#tplLibRenameCatSave")?.addEventListener("click", submitRenameCategory);
    catSidebar.querySelector("#tplLibRenameCatCancel")?.addEventListener("click", () => { state.renamingCategory = ""; renderLibraryModal(); });
    catSidebar.querySelector("#tplLibRenameCatInput")?.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); submitRenameCategory(); }
      if (ev.key === "Escape") { state.renamingCategory = ""; renderLibraryModal(); }
    });

    catSidebar.querySelectorAll("[data-cat-rename]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        state.addingCategory = false;
        state.renamingCategory = btn.dataset.catRename || "";
        renderLibraryModal();
        const inp = catSidebar.querySelector("#tplLibRenameCatInput");
        if (inp) { inp.focus(); inp.select(); }
      });
    });

    catSidebar.querySelectorAll("[data-cat-delete]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const targetCat = btn.dataset.catDelete || "";
        if (!targetCat) return;
        const customInCat = state.custom.filter((p) => (p.category || "未分类") === targetCat).length;
        const msg = customInCat > 0
          ? `确定删除分类「${targetCat}」吗？该分类下 ${customInCat} 个自建模板会自动移到「未分类」，不会丢失。`
          : `确定删除分类「${targetCat}」吗？（官方类目后续可从底部一键恢复）`;
        if (!confirm(msg)) return;
        try {
          const resp = await fetch("api/analysis-presets/categories/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: targetCat }),
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.error || "删除分类失败");
          if (state.libraryCategory === targetCat) state.libraryCategory = "__all__";
          await fetchPresets();
          renderLibraryModal();
        } catch (err) {
          alert(err.message || "删除分类失败");
        }
      });
    });

    catSidebar.querySelector("#tplLibRestoreCatsBtn")?.addEventListener("click", async () => {
      try {
        const resp = await fetch("api/analysis-presets/categories/restore", { method: "POST" });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "恢复失败");
        await fetchPresets();
        renderLibraryModal();
      } catch (err) {
        alert(err.message || "恢复失败");
      }
    });

    const q = state.librarySearch || "";
    const filtered = all.filter((p) => {
      if (state.libraryCategory === "__custom__" && p.builtin) return false;
      if (!state.libraryCategory.startsWith("__") && (p.category || "未分类") !== state.libraryCategory) return false;
      if (!q) return true;
      const tagTexts = Object.values(p.slot_tags || {}).flat().map((x) => x.label || "").join(" ");
      const hay = `${p.name || ""} ${p.category || ""} ${p.summary || ""} ${p.style_prompt || ""} ${p.extra_rules || ""} ${tagTexts}`.toLowerCase();
      return hay.includes(q);
    });

    const grid = overlay.querySelector("#templateLibraryGrid");
    if (!filtered.length) {
      const isCustomEmpty = state.libraryCategory === "__custom__" && !q;
      grid.innerHTML = `
        <div class="tpl-lib-empty">
          <div class="tpl-lib-empty-title">${isCustomEmpty ? "还没有自定义模板" : "没有找到匹配的模板"}</div>
          <div class="tpl-lib-empty-desc">${isCustomEmpty
            ? "点右上角「+ 新建模板」从零配置，或在任意类目下点击官方模板的「复制」直接改造出自己的专属小卡片池。"
            : "换个关键词搜索，或直接新建一个专属类目模板。"}</div>
          <button type="button" class="btn btn-sm btn-gradient" id="tplLibEmptyNewBtn">+ 新建模板</button>
        </div>
      `;
      grid.querySelector("#tplLibEmptyNewBtn")?.addEventListener("click", () => {
        const presetCat = !state.libraryCategory.startsWith("__") ? state.libraryCategory : "";
        openPresetModal(null, { defaultCategory: presetCat });
      });
    } else {
      grid.innerHTML = `<div class="tpl-lib-cards">${filtered.map((item) => {
        const isActive = item.id === state.selectedPresetId;
        const catName = item.category || "通用风格";
        const slotTagsObj = item.slot_tags || {};
        const totalTags = IMAGE_TYPES.reduce((acc, t) => acc + (Array.isArray(slotTagsObj[t]) ? slotTagsObj[t].length : 0), 0);
        const previewTags = [];
        ["主图", "场景图", "卖点图"].forEach((t) => {
          const list = Array.isArray(slotTagsObj[t]) ? slotTagsObj[t] : [];
          const picked = list.filter((x) => x.default).slice(0, 2);
          (picked.length ? picked : list.slice(0, 1)).forEach((x) => {
            if (previewTags.length < 5 && !previewTags.includes(x.label)) previewTags.push(x.label);
          });
        });
        return `
          <div class="tpl-card ${isActive ? "is-selected" : ""}" data-card-id="${esc(item.id)}">
            <div class="tpl-card-head">
              <div class="tpl-card-title-row">
                <span class="tpl-card-name">${esc(item.name)}</span>
                ${isActive ? `<span class="tpl-card-selected-badge">✓ 当前选用</span>` : ""}
              </div>
              <div class="tpl-card-meta-badges">
                <span class="tpl-card-cat-badge">${esc(catName)}</span>
                <span class="tpl-card-origin-badge ${item.builtin ? "is-builtin" : "is-custom"}">${item.builtin ? (item.edited ? "官方·已改" : "官方") : "自建"}</span>
                ${totalTags ? `<span class="tpl-card-types-badge">含 ${totalTags} 张小卡片</span>` : ""}
              </div>
            </div>
            <div class="tpl-card-summary">${esc(item.summary || item.style_prompt || "")}</div>
            ${previewTags.length ? `<div class="tpl-card-tags">${previewTags.map((t) => `<span class="tpl-card-tag">${esc(t)}</span>`).join("")}</div>` : ""}
            <div class="tpl-card-actions">
              <button type="button" class="btn btn-xs ${isActive ? "btn-outline" : "btn-gradient"}" data-act="select" data-id="${esc(item.id)}">${isActive ? "切回默认" : "选用此模板"}</button>
              <button type="button" class="btn btn-xs btn-outline" data-act="clone" data-id="${esc(item.id)}">复制</button>
              <button type="button" class="btn btn-xs btn-outline" data-act="edit" data-id="${esc(item.id)}">编辑</button>
              ${item.builtin && item.edited ? `<button type="button" class="btn btn-xs btn-outline" data-act="reset" data-id="${esc(item.id)}">恢复官方</button>` : ""}
              ${!item.builtin ? `<button type="button" class="btn btn-xs btn-danger" data-act="delete" data-id="${esc(item.id)}">删除</button>` : ""}
            </div>
          </div>
        `;
      }).join("")}</div>`;

      grid.querySelectorAll("[data-act]").forEach((btn) => {
        btn.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const act = btn.dataset.act;
          const id = btn.dataset.id;
          const target = findPreset(id);
          if (!target) return;
          if (act === "select") {
            const wasActive = state.selectedPresetId === id;
            selectPreset(id, false);
            if (!wasActive) {
              overlay.style.display = "none";
            } else {
              renderLibraryModal();
            }
          } else if (act === "clone") {
            openPresetModal(target, { clone: true });
          } else if (act === "edit") {
            openPresetModal(target);
          } else if (act === "reset") {
            if (!confirm(`确定把官方模板「${target.name}」恢复为出厂默认吗？你对它的修改将被清除。`)) return;
            try {
              await resetBuiltinPreset(id);
              renderLibraryModal();
            } catch (err) {
              alert(err.message || "恢复失败");
            }
          } else if (act === "delete") {
            if (!confirm(`确定删除自建模板「${target.name}」吗？`)) return;
            await deletePresetById(id);
            renderLibraryModal();
          }
        });
      });
    }

    const active = findPreset(state.selectedPresetId);
    const statusEl = overlay.querySelector("#templateLibraryStatus");
    const clearBtn = overlay.querySelector("#templateLibraryClearBtn");
    if (statusEl) {
      statusEl.textContent = active
        ? `当前已选：【${active.category || "通用风格"}】${active.name}`
        : "当前使用默认通用标签（未选特定类目模板）";
    }
    if (clearBtn) {
      clearBtn.style.display = active ? "" : "none";
    }
  }

  // ── 2. Create / Edit / Clone Template Modal (with Visual 7-Type Chip Pool Editor) ──
  function ensureModal() {
    let overlay = document.getElementById("analysisPresetModal");
    if (overlay) return overlay;
    overlay = document.createElement("div");
    overlay.id = "analysisPresetModal";
    overlay.className = "modal-overlay preset-form-overlay";
    overlay.style.display = "none";
    overlay.innerHTML = `
      <div class="modal" style="max-width:600px">
        <div class="modal-header">
          <h3 id="analysisPresetModalTitle">新建类目模板</h3>
          <button class="modal-close" id="analysisPresetModalClose">&times;</button>
        </div>
        <div class="modal-body">
          <div class="preset-modal-grid">
            <div class="preset-modal-row">
              <div class="preset-modal-field">
                <label for="presetNameInput">模板名称 *</label>
                <input class="input-dark" id="presetNameInput" type="text" maxlength="40" placeholder="如：北欧原木吊灯 / 电竞鼠标垫">
              </div>
              <div class="preset-modal-field">
                <label for="presetCategoryInput">所属类目 *（可选或自填）</label>
                <input class="input-dark" id="presetCategoryInput" type="text" maxlength="20" list="presetCategoryOptions" placeholder="如：3C数码 / 家居灯具 / 汽配">
                <datalist id="presetCategoryOptions"></datalist>
              </div>
            </div>
            <div class="preset-modal-field">
              <label for="presetStyleInput">整体画风定位（1 句话定调）</label>
              <textarea class="input-dark" id="presetStyleInput" rows="2" placeholder="描述该类目的整体色调、光影质感与镜头风格..."></textarea>
            </div>
            <div class="preset-modal-row">
              <div class="preset-modal-field">
                <label for="presetBgSelect">默认背景与光影</label>
                <select class="input-dark" id="presetBgSelect"></select>
              </div>
              <div class="preset-modal-field">
                <label for="presetCreativitySelect">分析创意度</label>
                <select class="input-dark" id="presetCreativitySelect"></select>
              </div>
            </div>
            <div class="preset-modal-field">
              <label for="presetExtraRulesInput">专属禁词 / 规范（可选）</label>
              <input class="input-dark" id="presetExtraRulesInput" type="text" maxlength="200" placeholder="如：严格忠实原图花纹与接口、禁用廉价促销贴纸">
            </div>
            <div class="preset-tag-pool-editor">
              <div class="preset-tag-pool-head">
                <span>各图类型小卡片配置（左侧展开直接呈现这里配的卡片）</span>
                <button type="button" class="btn btn-xs btn-outline" id="presetLoadDefaultTagsBtn" title="将通用默认卡片载入当前模板方便修改">载入默认卡片</button>
              </div>
              <div class="preset-tag-pool-tabs" id="presetTagPoolTabs"></div>
              <div class="preset-tag-pool-tip">点击卡片可切换「★ 默认点亮」；点 × 删除；底部输入回车新增</div>
              <div class="preset-tag-pool-chips" id="presetTagPoolChips"></div>
              <div class="preset-tag-pool-add-row">
                <input type="text" class="input-dark preset-tag-pool-group-input" id="presetTagPoolGroupInput" list="presetTagPoolGroupOptions" maxlength="12" placeholder="选项行（可选，如 色调取向）">
                <datalist id="presetTagPoolGroupOptions"></datalist>
                <input type="text" class="input-dark" id="presetTagPoolInput" maxlength="30" placeholder="新标签名（如：3000K暖光），回车添加">
                <button type="button" class="btn btn-xs btn-gradient" id="presetTagPoolAddBtn">添加</button>
              </div>
            </div>
            <div id="presetModalError" style="color:#ef4444;font-size:12px;display:none"></div>
          </div>
        </div>
        <div class="modal-footer">
          <button class="btn btn-danger" id="presetModalDelete" style="display:none;margin-right:auto">删除模板</button>
          <button class="btn btn-outline" id="presetModalReset" style="display:none;margin-right:auto">恢复官方默认</button>
          <button class="btn btn-outline" id="presetModalCancel">取消</button>
          <button class="btn btn-gradient" id="presetModalSave">保存并选用</button>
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
    overlay.querySelector("#presetModalReset").addEventListener("click", async () => {
      if (!state.editingPresetId) return;
      if (!confirm("确定恢复为官方出厂默认吗？你对该官方模板的修改将被清除。")) return;
      try {
        await resetBuiltinPreset(state.editingPresetId);
        overlay.style.display = "none";
        renderLibraryModal();
      } catch (err) {
        const errEl = overlay.querySelector("#presetModalError");
        errEl.textContent = err.message || "恢复失败";
        errEl.style.display = "block";
      }
    });

    const addDraftTag = () => {
      const inp = overlay.querySelector("#presetTagPoolInput");
      const grpInp = overlay.querySelector("#presetTagPoolGroupInput");
      const label = (inp ? inp.value : "").trim();
      if (!label) return;
      const curType = state.modalActiveType || "主图";
      const schema = state.imageTypeGroups[curType] || [];
      const group = ((grpInp ? grpInp.value : "").trim() || (schema[0] ? schema[0].name : "快捷标签")).slice(0, 12);
      const schemaItem = schema.find((g) => g.name === group);
      const list = state.draftSlotTags[curType] || (state.draftSlotTags[curType] = []);
      const existingInGroup = list.find((x) => (x.group || "") === group);
      const multi = schemaItem
        ? schemaItem.multi
        : (existingInGroup && existingInGroup.multi !== undefined ? existingInGroup.multi : true);
      if (!list.some((x) => x.label === label)) {
        list.push({ label: label.slice(0, 30), default: false, group, multi });
      }
      inp.value = "";
      renderModalTagPool(overlay);
      inp.focus();
    };
    overlay.querySelector("#presetTagPoolAddBtn").addEventListener("click", addDraftTag);
    overlay.querySelector("#presetTagPoolInput").addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); addDraftTag(); }
    });
    overlay.querySelector("#presetLoadDefaultTagsBtn").addEventListener("click", () => {
      state.draftSlotTags = cloneSlotTags(state.defaultSlotTags);
      renderModalTagPool(overlay);
    });
    return overlay;
  }

  function renderModalTagPool(overlay) {
    const tabsEl = overlay.querySelector("#presetTagPoolTabs");
    const chipsEl = overlay.querySelector("#presetTagPoolChips");
    const curType = state.modalActiveType || "主图";
    const schema = state.imageTypeGroups[curType] || [];

    tabsEl.innerHTML = IMAGE_TYPES.map((t) => {
      const cnt = (state.draftSlotTags[t] || []).length;
      const active = t === curType ? "active" : "";
      return `<button type="button" class="preset-tag-pool-tab ${active}" data-pool-type="${esc(t)}">${esc(t)}${cnt ? ` (${cnt})` : ""}</button>`;
    }).join("");

    tabsEl.querySelectorAll(".preset-tag-pool-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.modalActiveType = btn.dataset.poolType || "主图";
        const grpInp = overlay.querySelector("#presetTagPoolGroupInput");
        if (grpInp) grpInp.value = "";
        renderModalTagPool(overlay);
      });
    });

    const dl = overlay.querySelector("#presetTagPoolGroupOptions");
    const defaultGroup = schema[0] ? schema[0].name : "快捷标签";
    const list = state.draftSlotTags[curType] || [];
    const names = schema.map((g) => g.name);
    list.forEach((t) => {
      const n = t.group || defaultGroup;
      if (!names.includes(n)) names.push(n);
    });
    if (dl) dl.innerHTML = names.map((n) => `<option value="${esc(n)}"></option>`).join("");

    if (!list.length) {
      chipsEl.innerHTML = `<span class="preset-tag-pool-empty">「${esc(curType)}」暂无标签（该图类型不加专属限定）；在下方输入即可添加，可指定所属选项行</span>`;
      return;
    }

    const isGroupMulti = (groupName) => {
      const schemaItem = schema.find((g) => g.name === groupName);
      if (schemaItem) return Boolean(schemaItem.multi);
      const sample = list.find((t) => (t.group || defaultGroup) === groupName);
      return sample ? sample.multi !== false : true;
    };

    chipsEl.innerHTML = names.map((name) => {
      const rowTags = list.map((t, i) => ({ t, i })).filter((x) => (x.t.group || defaultGroup) === name);
      if (!rowTags.length) return "";
      const multi = isGroupMulti(name);
      const chips = rowTags.map(({ t, i }) => `
        <button type="button" class="analysis-dim-chip custom-slot-tag-chip ${t.default ? "active" : ""}" data-draft-toggle="${i}" title="点击切换是否默认点亮">
          <span>${t.default ? "★ " : ""}${esc(t.label)}</span>
          <span class="slot-tag-del" data-draft-del="${i}" title="移除此标签">&times;</span>
        </button>`).join("");
      return `
        <div class="preset-tag-pool-group">
          <button type="button" class="preset-tag-pool-group-label" data-fill-group="${esc(name)}" title="点击填入下方选项行输入框，向此行添加标签">
            ${esc(name)}<span class="preset-tag-pool-group-mode">${multi ? "（可多选）" : "（单选）"}</span>
          </button>
          <div class="preset-tag-pool-group-chips">${chips}</div>
        </div>`;
    }).join("");

    chipsEl.querySelectorAll("[data-fill-group]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const grpInp = overlay.querySelector("#presetTagPoolGroupInput");
        const tagInp = overlay.querySelector("#presetTagPoolInput");
        if (grpInp) grpInp.value = btn.dataset.fillGroup || "";
        if (tagInp) tagInp.focus();
      });
    });

    chipsEl.querySelectorAll("[data-draft-toggle]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        const del = ev.target.closest("[data-draft-del]");
        const idx = Number(del ? del.dataset.draftDel : btn.dataset.draftToggle);
        if (Number.isNaN(idx) || !list[idx]) return;
        if (del) {
          ev.stopPropagation();
          list.splice(idx, 1);
        } else {
          const target = list[idx];
          const nextDefault = !target.default;
          const groupName = target.group || defaultGroup;
          if (nextDefault && !isGroupMulti(groupName)) {
            list.forEach((item) => {
              if ((item.group || defaultGroup) === groupName) item.default = false;
            });
          }
          target.default = nextDefault;
        }
        renderModalTagPool(overlay);
      });
    });
  }

  function openPresetModal(preset, opts) {
    const overlay = ensureModal();
    const cloneMode = Boolean(opts && opts.clone);
    const isEdit = Boolean(preset && !cloneMode);
    const editingBuiltin = Boolean(isEdit && preset.builtin);
    const source = preset || null;
    state.editingPresetId = isEdit ? preset.id : "";

    overlay.querySelector("#analysisPresetModalTitle").textContent = isEdit
      ? (editingBuiltin ? "编辑官方模板（可随时恢复官方默认）" : "编辑自建模板")
      : (cloneMode && source ? `复制并改造「${source.name}」` : "新建类目模板");
    overlay.querySelector("#presetNameInput").value = isEdit
      ? (source.name || "")
      : (cloneMode && source ? `${source.name}（副本）`.slice(0, 40) : "");

    const datalist = overlay.querySelector("#presetCategoryOptions");
    datalist.innerHTML = getCategoriesList().map((c) => `<option value="${esc(c)}"></option>`).join("");
    overlay.querySelector("#presetCategoryInput").value = (source && source.category) || (opts && opts.defaultCategory) || "通用风格";
    overlay.querySelector("#presetStyleInput").value = source ? (source.style_prompt || "") : "";
    overlay.querySelector("#presetExtraRulesInput").value = source ? (source.extra_rules || "") : "";

    const bgSel = overlay.querySelector("#presetBgSelect");
    bgSel.innerHTML = "";
    const emptyBgOpt = document.createElement("option");
    emptyBgOpt.value = "";
    emptyBgOpt.textContent = "不限定（按图类型卡片控制）";
    bgSel.appendChild(emptyBgOpt);
    (state.dimensions.background_lighting || []).forEach((item) => {
      const opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = item.label;
      if (item.id === (source ? (source.background_lighting || "") : "")) opt.selected = true;
      bgSel.appendChild(opt);
    });

    const creaSel = overlay.querySelector("#presetCreativitySelect");
    creaSel.innerHTML = "";
    (state.dimensions.creativity || [
      { id: "conservative", label: "稳健" },
      { id: "balanced", label: "均衡" },
      { id: "creative", label: "创意" },
    ]).forEach((item) => {
      const opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = item.label;
      if (item.id === (source ? (source.creativity || "balanced") : "balanced")) opt.selected = true;
      creaSel.appendChild(opt);
    });

    state.draftSlotTags = source ? cloneSlotTags(source.slot_tags || {}) : cloneSlotTags({});
    state.modalActiveType = "主图";
    const grpInp = overlay.querySelector("#presetTagPoolGroupInput");
    if (grpInp) grpInp.value = "";
    renderModalTagPool(overlay);

    overlay.querySelector("#presetModalDelete").style.display = (isEdit && !editingBuiltin) ? "" : "none";
    overlay.querySelector("#presetModalReset").style.display = (editingBuiltin && preset.edited) ? "" : "none";
    const catInp = overlay.querySelector("#presetCategoryInput");
    catInp.readOnly = editingBuiltin;
    catInp.title = editingBuiltin ? "官方模板所属类目固定，如需换类目请先点「复制」" : "";
    overlay.querySelector("#presetModalError").style.display = "none";
    overlay.style.display = "flex";
  }

  async function saveModalPreset() {
    const overlay = ensureModal();
    const errEl = overlay.querySelector("#presetModalError");
    errEl.style.display = "none";

    const cleanSlotTags = {};
    IMAGE_TYPES.forEach((t) => {
      const list = (state.draftSlotTags[t] || [])
        .map((x) => ({
          label: String(x.label || "").trim(),
          default: Boolean(x.default),
          group: String(x.group || "").trim(),
          multi: x.multi,
        }))
        .filter((x) => x.label);
      if (list.length) cleanSlotTags[t] = list;
    });

    const payload = {
      name: overlay.querySelector("#presetNameInput").value.trim(),
      category: overlay.querySelector("#presetCategoryInput").value.trim() || "通用风格",
      style_prompt: overlay.querySelector("#presetStyleInput").value.trim(),
      background_lighting: overlay.querySelector("#presetBgSelect").value,
      creativity: overlay.querySelector("#presetCreativitySelect").value,
      extra_rules: overlay.querySelector("#presetExtraRulesInput").value.trim(),
      slot_tags: cleanSlotTags,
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
      if (!resp.ok) throw new Error(data.error || "保存模板失败");
      await fetchPresets();
      if (data.item && data.item.id) {
        selectPreset(data.item.id, true);
        if (data.item.category) state.libraryCategory = data.item.category;
      }
      overlay.style.display = "none";
      renderLibraryModal();
    } catch (err) {
      errEl.textContent = err.message || "保存失败";
      errEl.style.display = "block";
    }
  }

  async function resetBuiltinPreset(id) {
    const resp = await fetch(`api/analysis-presets/${encodeURIComponent(id)}/reset`, { method: "POST" });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.error || "恢复失败");
    await fetchPresets();
    if (state.selectedPresetId === id) {
      selectPreset(id, true);
    }
  }

  async function deletePresetById(id) {
    const resp = await fetch(`api/analysis-presets/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (!resp.ok) {
      const data = await resp.json().catch(() => ({}));
      throw new Error(data.error || "删除失败");
    }
    if (state.selectedPresetId === id) {
      state.selectedPresetId = "";
      state.perImage = {};
      saveState();
    }
    await fetchPresets();
  }

  async function deleteModalPreset() {
    if (!state.editingPresetId) return;
    const overlay = ensureModal();
    try {
      await deletePresetById(state.editingPresetId);
      overlay.style.display = "none";
      renderLibraryModal();
    } catch (err) {
      const errEl = overlay.querySelector("#presetModalError");
      errEl.textContent = err.message || "删除失败";
      errEl.style.display = "block";
    }
  }

  function selectPreset(presetId, forceSelect) {
    if (!forceSelect && state.selectedPresetId === presetId) {
      state.selectedPresetId = "";
    } else {
      state.selectedPresetId = presetId;
    }
    // Switching templates resets per-slot selections; global lighting/creativity are seeded from the template (still editable)
    const pickedPreset = findPreset(state.selectedPresetId);
    state.background_lighting = pickedPreset ? (pickedPreset.background_lighting || "") : "";
    state.creativity = pickedPreset ? (pickedPreset.creativity || "") : "";
    state.perImage = {};
    state.addingTag = { slotKey: "", group: "", newRow: false, multi: true };
    saveState();
    renderPanel();
  }

  // ── 3. Left Sidebar Panel: global lighting/creativity + per-image grouped option rows ──
  function renderPanel() {
    const panel = ensurePanelMount();
    if (!panel) return;
    const activePreset = findPreset(state.selectedPresetId);
    const activePresetId = activePreset ? activePreset.id : "__default__";

    const dimSection = (groupKey, label) => {
      const items = state.dimensions[groupKey] || [];
      if (!items.length) return "";
      const chips = items.map((opt) => (
        `<button type="button" class="analysis-dim-chip ${state[groupKey] === opt.id ? "active" : ""}" data-global-dim="${groupKey}" data-dim-id="${esc(opt.id)}" title="${esc(opt.directive)}">${esc(opt.label)}</button>`
      )).join("");
      return `<div class="analysis-dim-row"><span class="analysis-dim-label">${label}</span><div class="analysis-dim-chips">${chips}</div></div>`;
    };

    const slots = getCurrentImageSlots();
    if (!slots.some((s) => s.key === state.activeAccordionKey)) {
      state.activeAccordionKey = slots[0] ? slots[0].key : "";
    }
    const adding = state.addingTag || { slotKey: "", group: "", newRow: false, multi: true };

    const allGroupNames = [];
    IMAGE_TYPES.forEach((t) => {
      (state.imageTypeGroups[t] || []).forEach((g) => { if (!allGroupNames.includes(g.name)) allGroupNames.push(g.name); });
      groupPool(t).forEach((g) => { if (!allGroupNames.includes(g.name)) allGroupNames.push(g.name); });
    });

    const accordionHtml = slots.map((slot) => {
      const isOpen = state.activeAccordionKey === slot.key;
      const selectedLabels = getEffectiveSelectedTags(slot.key, slot.image_type);
      const sp = getSlotState(slot.key);
      const summaryParts = slotSummaryParts(slot);
      const summaryLabel = summaryParts.length ? summaryParts.join(" · ") : "默认";
      const groups = groupPool(slot.image_type);

      const inlineForm = (group, newRow) => {
        if (!newRow) {
          return `
            <div class="slot-tag-inline-form">
              <input type="text" class="input-dark slot-tag-inline-input" data-slot-tag-input="${esc(slot.key)}" data-slot-type="${esc(slot.image_type)}" data-slot-group="${esc(group)}" data-new-row="0" maxlength="30" placeholder="新标签，回车保存">
              <button type="button" class="btn btn-xs btn-gradient" data-slot-tag-save="${esc(slot.key)}" data-slot-type="${esc(slot.image_type)}" data-slot-group="${esc(group)}" data-new-row="0">添加</button>
              <button type="button" class="btn btn-xs btn-outline" data-slot-tag-cancel="1">取消</button>
            </div>`;
        }
        const isMulti = adding.multi !== false;
        return `
          <div class="slot-tag-inline-form is-new-row">
            <div class="slot-tag-inline-row">
              <input type="text" class="input-dark slot-tag-inline-input slot-tag-group-input" data-tag-group-input="${esc(slot.key)}" list="slotTagGroupOptions" maxlength="12" placeholder="选项行名（如 色调取向）">
              <input type="text" class="input-dark slot-tag-inline-input" data-slot-tag-input="${esc(slot.key)}" data-slot-type="${esc(slot.image_type)}" data-slot-group="" data-new-row="1" maxlength="30" placeholder="第一个标签，回车保存">
            </div>
            <div class="slot-tag-inline-row slot-tag-inline-foot">
              <button type="button" class="slot-tag-mode-toggle" data-newrow-multi-toggle="1" title="切换该选项行是单选还是多选">${isMulti ? "模式：可多选 ⇄" : "模式：单选 ⇄"}</button>
              <button type="button" class="btn btn-xs btn-gradient" data-slot-tag-save="${esc(slot.key)}" data-slot-type="${esc(slot.image_type)}" data-slot-group="" data-new-row="1">添加</button>
              <button type="button" class="btn btn-xs btn-outline" data-slot-tag-cancel="1">取消</button>
            </div>
          </div>`;
      };

      const rowsHtml = groups.map((g) => {
        const chips = g.tags.map((tag) => `
          <button type="button" class="analysis-dim-chip custom-slot-tag-chip ${selectedLabels.includes(tag.label) ? "active" : ""}" data-slot-tag-toggle="${esc(tag.label)}" data-slot-key="${esc(slot.key)}" data-slot-type="${esc(slot.image_type)}">
            <span>${esc(tag.label)}</span>
            <span class="slot-tag-del" data-slot-tag-del="${esc(tag.label)}" data-slot-type="${esc(slot.image_type)}" title="删除此标签">&times;</span>
          </button>`).join("");
        const showForm = adding.slotKey === slot.key && !adding.newRow && adding.group === g.name;
        return `
          <div class="analysis-dim-row">
            <span class="analysis-dim-label">${esc(g.name)}${g.multi ? "（可多选）" : ""}</span>
            <div class="analysis-dim-chips">
              ${chips}
              <button type="button" class="analysis-dim-chip slot-tag-add-chip" data-slot-tag-open="${esc(slot.key)}" data-slot-group="${esc(g.name)}">+ 添加</button>
            </div>
            ${showForm ? inlineForm(g.name, false) : ""}
          </div>`;
      }).join("");

      const emptyHint = groups.length ? "" : `<div class="analysis-presets-summary">该模板未配置「${esc(slot.image_type)}」的选项，可点下方「+ 新增选项行」自建</div>`;
      const newRowForm = adding.slotKey === slot.key && adding.newRow ? inlineForm("", true) : "";

      return `
        <div class="per-image-card ${isOpen ? "is-open" : ""}" data-slot-card="${esc(slot.key)}">
          <button type="button" class="per-image-card-head" data-acc-key="${esc(slot.key)}">
            <span class="per-image-card-title">${esc(slot.slot_label)}</span>
            <span class="per-image-card-meta">${esc(summaryLabel)} ${isOpen ? "▾" : "▸"}</span>
          </button>
          <div class="per-image-card-body" style="display:${isOpen ? "flex" : "none"}">
            ${rowsHtml}
            ${emptyHint}
            <div class="analysis-dim-row">
              <button type="button" class="slot-tag-newrow-btn" data-slot-newrow="${esc(slot.key)}">+ 新增选项行</button>
              ${newRowForm}
            </div>
            <div class="analysis-dim-row">
              <span class="analysis-dim-label">临时补充（仅本次生效，可选）</span>
              <input type="text" class="input-dark per-image-note-input" data-slot-note="${esc(slot.key)}" maxlength="200" value="${esc(sp.custom_note || "")}" placeholder="如：偏暖色调、带木质茶几、突出拉丝细节...">
            </div>
          </div>
        </div>`;
    }).join("");

    const activeCardHtml = activePreset
      ? `<div class="analysis-selected-bar">
           <button type="button" class="analysis-selected-pill" id="openSelectedTemplateBtn" title="点击切换或管理类目模板">
             <span class="analysis-selected-cat">${esc(activePreset.category || "通用风格")}</span>
             <span class="analysis-selected-name">${esc(activePreset.name)}</span>
           </button>
           <button type="button" class="analysis-selected-clear" id="clearSelectedPresetBtn" title="切回默认通用">&times;</button>
         </div>
         <div class="analysis-presets-summary">${esc(activePreset.summary || activePreset.style_prompt || "")}</div>`
      : `<div class="analysis-presets-summary">当前：默认通用选项；点「选择模板」可按商品类目切换专属选项行与小标签</div>`;

    panel.innerHTML = `
      <div class="analysis-presets-header">
        <div class="analysis-presets-title">
          <span>类目模板</span>
          ${activePreset ? `<span class="analysis-presets-badge">已选</span>` : ""}
        </div>
        <div class="analysis-presets-actions">
          <button type="button" class="btn btn-xs btn-outline" id="openTemplateLibraryBtn">选择模板</button>
          <button type="button" class="btn btn-xs btn-outline" id="toggleAnalysisDimsBtn">${state.expanded ? "收起微调" : "维度微调"}</button>
        </div>
      </div>
      ${activeCardHtml}
      <div class="analysis-dimensions-box" style="display:${state.expanded ? "flex" : "none"}">
        ${dimSection("background_lighting", "全局背景与光影")}
        ${dimSection("creativity", "分析创意度（稳健 / 均衡 / 创意）")}
        <div class="per-image-accordion">
          <div class="analysis-dim-label" style="margin-bottom:2px">${activePreset ? `按图 / 模块微调（当前【${esc(activePreset.name)}】专属选项）` : "按图 / 模块独立微调（点选展开）"}</div>
          ${accordionHtml}
        </div>
        <datalist id="slotTagGroupOptions">${allGroupNames.map((n) => `<option value="${esc(n)}"></option>`).join("")}</datalist>
      </div>
    `;

    panel.querySelector("#openTemplateLibraryBtn").addEventListener("click", openLibraryModal);
    panel.querySelector("#openSelectedTemplateBtn")?.addEventListener("click", openLibraryModal);
    panel.querySelector("#clearSelectedPresetBtn")?.addEventListener("click", () => {
      if (activePreset) selectPreset(activePreset.id, false);
    });
    panel.querySelector("#toggleAnalysisDimsBtn").addEventListener("click", () => {
      state.expanded = !state.expanded;
      renderPanel();
    });

    panel.querySelectorAll("[data-global-dim]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const group = btn.dataset.globalDim;
        const id = btn.dataset.dimId;
        state[group] = state[group] === id ? "" : id;
        saveState();
        renderPanel();
      });
    });

    panel.querySelectorAll(".per-image-card-head").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.accKey;
        state.activeAccordionKey = state.activeAccordionKey === key ? "" : key;
        state.addingTag = { slotKey: "", group: "", newRow: false };
        renderPanel();
      });
    });

    const focusInlineInput = (key) => {
      panel.querySelector(`[data-slot-tag-input="${CSS.escape(key)}"]`)?.focus();
    };

    panel.querySelectorAll("[data-slot-tag-open]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.slotTagOpen || "";
        const group = btn.dataset.slotGroup || "";
        const same = adding.slotKey === key && !adding.newRow && adding.group === group;
        state.addingTag = same ? { slotKey: "", group: "", newRow: false, multi: true } : { slotKey: key, group, newRow: false, multi: true };
        renderPanel();
        focusInlineInput(key);
      });
    });

    panel.querySelectorAll("[data-slot-newrow]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.slotNewrow || "";
        const same = adding.slotKey === key && adding.newRow;
        state.addingTag = same ? { slotKey: "", group: "", newRow: false, multi: true } : { slotKey: key, group: "", newRow: true, multi: true };
        renderPanel();
        panel.querySelector(`[data-tag-group-input="${CSS.escape(key)}"]`)?.focus();
      });
    });

    panel.querySelectorAll("[data-newrow-multi-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const curKey = state.addingTag.slotKey;
        const gVal = curKey ? (panel.querySelector(`[data-tag-group-input="${CSS.escape(curKey)}"]`)?.value || "") : "";
        const tVal = curKey ? (panel.querySelector(`[data-slot-tag-input="${CSS.escape(curKey)}"]`)?.value || "") : "";
        state.addingTag = { ...state.addingTag, multi: state.addingTag.multi === false };
        renderPanel();
        if (curKey) {
          const gInp = panel.querySelector(`[data-tag-group-input="${CSS.escape(curKey)}"]`);
          const tInp = panel.querySelector(`[data-slot-tag-input="${CSS.escape(curKey)}"]`);
          if (gInp) gInp.value = gVal;
          if (tInp) tInp.value = tVal;
        }
      });
    });

    const submitNewSlotTag = async (slotKey, imageType, group, newRow) => {
      const inp = panel.querySelector(`[data-slot-tag-input="${CSS.escape(slotKey)}"]`);
      const label = (inp ? inp.value : "").trim();
      if (!label) return;
      let targetGroup = group;
      if (newRow) {
        const gInp = panel.querySelector(`[data-tag-group-input="${CSS.escape(slotKey)}"]`);
        targetGroup = (gInp ? gInp.value : "").trim();
        if (!targetGroup) { alert("请先填写选项行名称，例如：色调取向"); return; }
      }
      try {
        const body = { preset_id: activePresetId, image_type: imageType, label, group: targetGroup };
        if (newRow) {
          body.multi = state.addingTag.multi !== false;
        } else {
          const existingRow = groupPool(imageType).find((g) => g.name === targetGroup);
          if (existingRow) body.multi = existingRow.multi;
        }
        const resp = await fetch("api/analysis-presets/slot-tags", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || "添加标签失败");
        applyFetchedData(data);
        setSlotState(slotKey, { selected_tags: computeNextSelection(slotKey, imageType, label, true) });
        state.addingTag = { slotKey: "", group: "", newRow: false, multi: true };
        renderPanel();
      } catch (err) {
        alert(err.message || "添加标签失败");
      }
    };

    panel.querySelectorAll("[data-slot-tag-save]").forEach((btn) => {
      btn.addEventListener("click", () => submitNewSlotTag(
        btn.dataset.slotTagSave, btn.dataset.slotType, btn.dataset.slotGroup || "", btn.dataset.newRow === "1",
      ));
    });
    panel.querySelectorAll("[data-slot-tag-cancel]").forEach((btn) => {
      btn.addEventListener("click", () => { state.addingTag = { slotKey: "", group: "", newRow: false }; renderPanel(); });
    });
    panel.querySelectorAll("[data-slot-tag-input], [data-tag-group-input]").forEach((inp) => {
      inp.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter") {
          ev.preventDefault();
          const key = inp.dataset.slotTagInput || inp.dataset.tagGroupInput;
          const labelInp = panel.querySelector(`[data-slot-tag-input="${CSS.escape(key)}"]`);
          if (labelInp) {
            submitNewSlotTag(key, labelInp.dataset.slotType, labelInp.dataset.slotGroup || "", labelInp.dataset.newRow === "1");
          }
        }
        if (ev.key === "Escape") { state.addingTag = { slotKey: "", group: "", newRow: false }; renderPanel(); }
      });
    });

    panel.querySelectorAll("[data-slot-tag-toggle]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        const delTrigger = ev.target.closest("[data-slot-tag-del]");
        if (delTrigger) {
          ev.stopPropagation();
          const delTag = delTrigger.dataset.slotTagDel || "";
          const delType = delTrigger.dataset.slotType || "";
          if (!delTag || !delType) return;
          try {
            const resp = await fetch("api/analysis-presets/slot-tags/delete", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ preset_id: activePresetId, image_type: delType, label: delTag }),
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.error || "删除标签失败");
            applyFetchedData(data);
            Object.keys(state.perImage || {}).forEach((k) => {
              const item = state.perImage[k];
              if (item && Array.isArray(item.selected_tags)) {
                item.selected_tags = item.selected_tags.filter((x) => x !== delTag);
              }
            });
            saveState();
            renderPanel();
          } catch (err) {
            alert(err.message || "删除标签失败");
          }
          return;
        }
        const tag = btn.dataset.slotTagToggle || "";
        const key = btn.dataset.slotKey || "";
        const imageType = btn.dataset.slotType || "主图";
        if (!tag || !key) return;
        setSlotState(key, { selected_tags: computeNextSelection(key, imageType, tag, false) });
        renderPanel();
      });
    });

    panel.querySelectorAll(".per-image-note-input").forEach((inp) => {
      inp.addEventListener("input", () => {
        const key = inp.dataset.slotNote || "";
        if (!key) return;
        setSlotState(key, { custom_note: inp.value });
        const card = inp.closest(".per-image-card");
        const meta = card && card.querySelector(".per-image-card-meta");
        const slot = slots.find((s) => s.key === key);
        if (meta && slot) {
          const parts = slotSummaryParts(slot);
          meta.textContent = `${parts.length ? parts.join(" · ") : "默认"} ▾`;
        }
      });
    });
  }

  function applyFetchedData(data) {
    state.builtin = Array.isArray(data.builtin) ? data.builtin : [];
    state.custom = Array.isArray(data.custom) ? data.custom : [];
    state.categories = Array.isArray(data.categories) ? data.categories : [];
    state.hiddenCategories = Array.isArray(data.hidden_categories) ? data.hidden_categories : [];
    state.defaultSlotTags = (data.default_slot_tags && typeof data.default_slot_tags === "object") ? data.default_slot_tags : {};
    state.imageTypeGroups = (data.image_type_groups && typeof data.image_type_groups === "object") ? data.image_type_groups : {};
    state.dimensions = data.dimensions || {};
    if (state.selectedPresetId && !findPreset(state.selectedPresetId)) {
      state.selectedPresetId = "";
      state.perImage = {};
      saveState();
    }
  }

  async function fetchPresets() {
    try {
      const resp = await fetch("api/analysis-presets");
      if (!resp.ok) return;
      const data = await resp.json();
      applyFetchedData(data);
      renderPanel();
    } catch (e) {
      // ignore initial load error
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    loadSavedState();
    fetchPresets();
    window.addEventListener("imageSlotsChanged", () => renderPanel());
    window.addEventListener("taskCleared", () => {
      // Clear transient per-product notes when starting a new product task; keep category template & tag picks
      let changed = false;
      Object.keys(state.perImage || {}).forEach((k) => {
        if (state.perImage[k] && state.perImage[k].custom_note) {
          state.perImage[k].custom_note = "";
          changed = true;
        }
      });
      if (changed) {
        saveState();
        renderPanel();
      }
    });
    document.addEventListener("click", (ev) => {
      if (ev.target.closest(".type-count-btn") || ev.target.closest("#modeTabs .mode-tab")) {
        setTimeout(renderPanel, 20);
      }
    });
  });
})();
