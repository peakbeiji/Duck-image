/* Card-based visual editor + single-image rewrite for Professional & SPU design plans */
(function () {
  const IMAGE_TYPES = [
    { value: "main", label: "主图" },
    { value: "selling_point", label: "卖点图" },
    { value: "scene", label: "场景图" },
    { value: "size", label: "尺寸图" },
    { value: "info", label: "信息图" },
    { value: "detail", label: "详情图" },
  ];

  let jsonMode = false;
  let currentPlan = null;

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function ensureCardContainer() {
    let box = document.getElementById("planCardEditor");
    if (box) return box;
    const editor = document.getElementById("professionalPlanEditor");
    if (!editor || !editor.parentNode) return null;
    box = document.createElement("div");
    box.id = "planCardEditor";
    box.className = "plan-card-editor";
    box.style.display = "none";
    editor.parentNode.insertBefore(box, editor);
    return box;
  }

  function syncToJsonTextarea() {
    const editor = document.getElementById("professionalPlanEditor");
    if (editor && currentPlan) {
      editor.value = JSON.stringify(currentPlan, null, 2);
    }
  }

  function activeWorkflowPrefix() {
    return document.body.classList.contains("spu-mode-active") ? "api/spu" : "api/professional";
  }

  async function rewriteSingleImage(index, direction, triggerBtn) {
    if (!currentPlan || !Array.isArray(currentPlan.images)) return;
    const analyzerSel = document.getElementById("analyzerSelect");
    const analyzerModelSel = document.getElementById("analyzerModelSelect");
    const langSel = document.getElementById("langSelect");
    const textToggle = document.getElementById("textToggle");
    const activeModeBtn = document.querySelector("#modeTabs .mode-tab.active");

    const origText = triggerBtn.textContent;
    triggerBtn.disabled = true;
    triggerBtn.textContent = "重写中...";
    try {
      const payload = {
        design_plan: currentPlan,
        image_index: index,
        direction: direction || "",
        analyzer: analyzerSel ? analyzerSel.value : "doubao_cp",
        analyzer_model: analyzerModelSel ? analyzerModelSel.value : "",
        langLabel: langSel && langSel.selectedOptions[0] ? langSel.selectedOptions[0].textContent : "",
        text_enabled: textToggle ? textToggle.checked : true,
        mode: activeModeBtn ? activeModeBtn.dataset.mode : "set",
      };
      if (typeof window.getAnalysisPreferences === "function") {
        const prefs = window.getAnalysisPreferences();
        if (prefs) payload.analysis_preferences = prefs;
      }
      const resp = await fetch(`${activeWorkflowPrefix()}/rewrite-image`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok || !data.design_plan) {
        throw new Error(data.error || "重写失败");
      }
      currentPlan = data.design_plan;
      syncToJsonTextarea();
      renderCards();
    } catch (err) {
      const errBox = document.getElementById("professionalPlanError");
      if (errBox) {
        errBox.textContent = err.message || "单图重写失败";
        errBox.style.display = "block";
      }
    } finally {
      triggerBtn.disabled = false;
      triggerBtn.textContent = origText;
    }
  }

  function renderCards() {
    const box = ensureCardContainer();
    const editor = document.getElementById("professionalPlanEditor");
    if (!box || !editor) return;

    if (jsonMode) {
      box.style.display = "block";
      editor.style.display = "block";
      box.innerHTML = `
        <div class="plan-card-toolbar">
          <span>当前为 JSON 高级模式</span>
          <button type="button" class="btn btn-xs btn-outline" id="togglePlanEditorModeBtn">切回卡片编辑</button>
        </div>
      `;
      box.querySelector("#togglePlanEditorModeBtn").addEventListener("click", () => {
        try {
          currentPlan = JSON.parse(editor.value);
          jsonMode = false;
          renderCards();
        } catch (err) {
          const errBox = document.getElementById("professionalPlanError");
          if (errBox) {
            errBox.textContent = "JSON 格式有误，请修正后再切回卡片编辑";
            errBox.style.display = "block";
          }
        }
      });
      return;
    }

    if (!currentPlan || typeof currentPlan !== "object") return;
    const images = Array.isArray(currentPlan.images) ? currentPlan.images : [];
    editor.style.display = "none";
    box.style.display = "flex";

    const cardsHtml = images.map((img, idx) => {
      const tc = img.text_content || {};
      const typeOptions = IMAGE_TYPES.map((t) => (
        `<option value="${t.value}" ${img.image_type === t.value ? "selected" : ""}>${t.label}</option>`
      )).join("");
      return `
        <div class="plan-card-item" data-card-index="${idx}">
          <div class="plan-card-item-header">
            <span class="plan-card-item-index">第 ${idx + 1} 张</span>
          </div>
          <div class="plan-card-row">
            <input class="input-dark" data-field="title" value="${esc(img.title)}" placeholder="图片标题">
            <select class="input-dark" data-field="image_type">${typeOptions}</select>
          </div>
          <textarea class="input-dark" data-field="design_content" rows="3" placeholder="画面方案（机位、光影、背景、卖点元素）">${esc(img.design_content)}</textarea>
          <div class="plan-card-text-grid">
            <input class="input-dark" data-tc="headline" value="${esc(tc.headline)}" placeholder="主标题文案（可选）">
            <input class="input-dark" data-tc="subtitle" value="${esc(tc.subtitle)}" placeholder="副标题文案（可选）">
          </div>
          <div class="plan-card-rewrite-row">
            <input class="input-dark" data-rewrite-input="${idx}" placeholder="想怎么改这张？（留空则换个更有冲击力的构图）">
            <button type="button" class="btn btn-xs btn-outline" data-rewrite-btn="${idx}">✨ 换个思路</button>
          </div>
        </div>
      `;
    }).join("");

    box.innerHTML = `
      <div class="plan-card-toolbar">
        <span>可视化卡片编辑（改完点上方「应用」生效）</span>
        <button type="button" class="btn btn-xs btn-outline" id="togglePlanEditorModeBtn">JSON 高级模式</button>
      </div>
      <div class="plan-card-item">
        <span class="plan-card-item-index">整体视觉规范</span>
        <textarea class="input-dark" id="planSpecsInput" rows="2" placeholder="整体视觉、色调、光影、材质规范">${esc(currentPlan.design_specs)}</textarea>
      </div>
      ${cardsHtml}
    `;

    box.querySelector("#togglePlanEditorModeBtn").addEventListener("click", () => {
      syncToJsonTextarea();
      jsonMode = true;
      renderCards();
    });

    const specsInput = box.querySelector("#planSpecsInput");
    if (specsInput) {
      specsInput.addEventListener("input", () => {
        currentPlan.design_specs = specsInput.value;
        syncToJsonTextarea();
      });
    }

    box.querySelectorAll(".plan-card-item[data-card-index]").forEach((card) => {
      const idx = Number(card.dataset.cardIndex);
      card.querySelectorAll("[data-field]").forEach((el) => {
        const eventName = el.tagName === "SELECT" ? "change" : "input";
        el.addEventListener(eventName, () => {
          currentPlan.images[idx][el.dataset.field] = el.value;
          syncToJsonTextarea();
        });
      });
      card.querySelectorAll("[data-tc]").forEach((el) => {
        el.addEventListener("input", () => {
          if (!currentPlan.images[idx].text_content || typeof currentPlan.images[idx].text_content !== "object") {
            currentPlan.images[idx].text_content = { headline: "", subtitle: "", body: "" };
          }
          currentPlan.images[idx].text_content[el.dataset.tc] = el.value;
          syncToJsonTextarea();
        });
      });
      const rewriteBtn = card.querySelector(`[data-rewrite-btn="${idx}"]`);
      const rewriteInput = card.querySelector(`[data-rewrite-input="${idx}"]`);
      if (rewriteBtn) {
        rewriteBtn.addEventListener("click", () => {
          rewriteSingleImage(idx, rewriteInput ? rewriteInput.value.trim() : "", rewriteBtn);
        });
      }
    });
  }

  function enterCardEditMode() {
    const editor = document.getElementById("professionalPlanEditor");
    if (!editor) return;
    try {
      currentPlan = JSON.parse(editor.value);
      jsonMode = false;
      renderCards();
    } catch (e) {
      jsonMode = true;
      renderCards();
    }
  }

  function exitCardEditMode() {
    const box = document.getElementById("planCardEditor");
    if (box) box.style.display = "none";
  }

  document.addEventListener("DOMContentLoaded", () => {
    const editBtn = document.getElementById("editDesignPlanBtn");
    const applyBtn = document.getElementById("applyDesignPlanBtn");
    const cancelBtn = document.getElementById("cancelDesignPlanBtn");
    if (editBtn) {
      editBtn.addEventListener("click", () => {
        setTimeout(enterCardEditMode, 0);
      });
    }
    if (applyBtn) {
      applyBtn.addEventListener("click", () => {
        if (!jsonMode) syncToJsonTextarea();
        setTimeout(() => {
          const editor = document.getElementById("professionalPlanEditor");
          if (editor && editor.style.display === "none") exitCardEditMode();
        }, 0);
      });
    }
    if (cancelBtn) {
      cancelBtn.addEventListener("click", () => setTimeout(exitCardEditMode, 0));
    }
  });
})();
