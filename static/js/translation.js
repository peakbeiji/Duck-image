/* Independent image translation UI; no product/keyword state is read. */
(() => {
  const $ = s => document.querySelector(s);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[ch]));
  const labels = {awaiting_upload:'等待上传', upload_error:'图片导入失败', draft:'待处理', queued:'排队中', recognizing:'识别及翻译文字中', ready:'译文待确认', translating:'生图翻译中', done:'已完成', failed:'失败', interrupted:'已中断'};
  let files = [], job = null, busy = false, timer = null, loading = false;
  let exporting = false;
  const languages = {auto:'自动识别', ru:'俄语', en:'英语', zh:'中文', es:'西班牙语', pt:'葡萄牙语', de:'德语', fr:'法语', ja:'日语', ko:'韩语', th:'泰语', vi:'越南语', id:'印尼语', ar:'阿拉伯语'};
  for (const id of ['Source', 'Target']) {
    $('#translation' + id).innerHTML = Object.entries(languages).filter(([k]) => id === 'Source' || k !== 'auto').map(([k,v]) => `<option value="${k}">${v}</option>`).join('');
  }
  $('#translationTarget').value = 'ru';
  async function api(path, body) {
    const response = await fetch('/api/translation/' + path, body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await response.json().catch(()=>({error:`请求失败（${response.status}）`}));
    if (!response.ok) throw new Error(data.error || `请求失败（${response.status}）`);
    return data;
  }
  function options() {
    return {source:$('#translationSource').value, target:$('#translationTarget').value, provider:$('#translationProvider').value,
      analyzer:$('#translationAnalyzer').value, analyzer_model:$('#translationAnalyzerModel').value, image_model:$('#translationImageModel').value, requirements:$('#translationRequirements').value.trim(), direct:$('#translationDirect').checked};
  }
  function message(text) { $('#translationStatus').textContent = text; }
  function controls() {
    $('#translationControls').querySelectorAll('input,select,textarea,button').forEach(el => { el.disabled = busy; });
    $('#translationRecognize').disabled = busy || !(files.length || job);
    $('#translationRun').disabled = busy || !(files.length || job);
    $('#translationResults').querySelectorAll('textarea,input,button').forEach(el => { el.disabled = busy || el.hasAttribute('data-unavailable'); });
    $('#translationDownload').disabled = exporting;
  }
  function renderFiles() {
    $('#translationFileList').innerHTML = job ? `<p class="translation-muted">当前任务：${job.items.length} 张，已上传 ${job.items.filter(i=>i.original).length} 张。${job.items.some(i=>!i.original) ? '上传中断后可重新选择原文件夹补齐图片。' : '添加其他图片请新建翻译。'}</p>` : files.map((f,i) => `<div><span title="${escape(f.name)}">${escape(f.name)}</span><button class="btn btn-xs btn-outline" data-remove="${i}">移除</button></div>`).join('');
    controls();
  }
  function render() {
    if (!job) {
      $('#translationCards').innerHTML = '<div class="translation-placeholder">上传图片并选择目标语言，开始翻译。原图和结果会在这里并排显示。</div>';
      $('#translationDownload').hidden = true;
      return;
    }
    $('#translationDownload').hidden = !job.items.some(i => i.result);
    $('#translationCards').innerHTML = job.items.map((item, index) => {
      const result = item.result;
      const lines = item.lines === null ? '<p class="translation-muted">尚未识别文字。直接翻译时不生成文字对照。</p>' : !item.lines.length ? '<p class="translation-muted">未识别到文字，请核对原图；也可选择直接翻译。</p>' : item.lines.map((line,i) => `<div class="translation-line">
        <label>${escape(line.position || '原文')}<textarea class="input-dark" data-index="${index}" data-line="${i}" data-field="source" rows="2">${escape(line.source)}</textarea></label>
        <label>译文<textarea class="input-dark" data-index="${index}" data-line="${i}" data-field="target" rows="2">${escape(line.target)}</textarea></label>
        ${line.uncertain ? `<label class="translation-inline"><input type="checkbox" data-index="${index}" data-line="${i}" data-confirm>已核对这条模糊文字</label>` : ''}</div>`).join('');
      return `<article class="translation-card"><h3>${index + 1}. ${escape(item.name)} · ${escape(labels[item.status] || item.status)}</h3>
        <div class="translation-compare"><figure>${item.original ? `<a href="${item.original}" target="_blank" rel="noopener"><img loading="lazy" src="${item.original}" alt="原图"></a><figcaption>原图 · ${item.width} × ${item.height} · 点击放大</figcaption>` : '<div class="translation-placeholder">等待有效图片上传</div>'}</figure>
        <figure>${result ? `<a href="${result.url}" target="_blank" rel="noopener"><img loading="lazy" src="${result.url}" alt="翻译结果"></a><figcaption>${escape(languages[result.target])} · ${result.width} × ${result.height}${item.status !== 'done' ? ' · 上次成功结果' : ''}</figcaption>` : `<div class="translation-placeholder">${escape(labels[item.status] || '等待翻译')}</div>`}</figure></div>
        ${item.error ? `<p class="translation-error">${escape(item.error)}</p>` : ''}
        <details ${item.status === 'ready' || item.status === 'failed' ? 'open' : ''}><summary>原文 / 译文（可修改）</summary><div class="translation-lines">${lines}</div></details>
        <div class="translation-card-actions"><button class="btn btn-outline" ${item.original ? '' : 'data-unavailable'} data-action="recognize" data-index="${index}">重新识别</button><button class="btn btn-gradient" ${item.original ? '' : 'data-unavailable'} data-action="translate" data-index="${index}">${result ? '重新翻译此图' : '翻译此图'}</button>${result ? `<a class="btn btn-outline" href="${result.url}" download>下载图片</a>` : ''}</div>
        ${item.versions.length > 1 ? `<details><summary>先前结果（${item.versions.length}）</summary>${item.versions.map((v,i) => `<a class="btn btn-xs btn-outline" href="${v.url}" target="_blank" rel="noopener">版本 ${i+1} · ${escape(languages[v.target])}</a>`).join('')}</details>` : ''}
      </article>`;
    }).join('');
    renderFiles(); controls();
  }
  async function poll() {
    clearTimeout(timer);
    if (!job) return;
    const id = job.job_id;
    try {
      const data = await api('jobs/' + id);
      if (job?.job_id !== id) return;
      job = data; busy = job.status === 'running'; render();
      const pending = job.items.filter(i => ['queued','recognizing','translating'].includes(i.status)).length;
      message(busy ? `处理中，还剩 ${pending} 张。可切换页面，任务会继续。` : `处理结束：${job.items.filter(i=>i.status==='done').length} 张完成，${job.items.filter(i=>i.status==='ready').length} 张译文待确认，${job.items.filter(i=>['failed','interrupted','upload_error'].includes(i.status)).length} 张失败或中断。`);
      if (busy) timer = setTimeout(poll, 2000);
    } catch (e) {
      message('任务查询失败：' + e.message + '。继续查询中，请勿重复提交。');
      timer = setTimeout(poll, 5000);
    }
  }
  async function run(action, indexes) {
    if (busy) return;
    busy = true; controls(); message('正在提交…');
    try {
      if (!job) {
        job = await api('imports', {...options(), names:files.map(f=>f.name)});
        sessionStorage.setItem('imageTranslationJob', job.job_id);
      }
      const localFiles = new Map(files.map(f=>[f.name, f.file]));
      for (let i=0; i<job.items.length; i++) {
        const item = job.items[i];
        if (item.original) continue;
        const file = localFiles.get(item.name);
        if (!file) {
          if (item.status === 'awaiting_upload') throw new Error(`请重新选择原文件夹补齐图片：${item.name}`);
          continue;
        }
        message(`正在上传 ${i+1}/${job.items.length}：${item.name}`);
        const body = new FormData(); body.append('image',file);
        const response = await fetch(`/api/translation/jobs/${job.job_id}/images/${i}`, {method:'POST',body});
        const data = await response.json().catch(()=>({error:`上传失败（${response.status}）`}));
        if (!response.ok) throw new Error(data.error || '上传失败');
        job.items[i] = data.item;
      }
      files = [];
      const selected = indexes || job.items.map((_,i)=>i).filter(i => job.items[i].original && (action === 'recognize' || job.items[i].status !== 'done' || job.items[i].result?.target !== options().target));
      if (!job.items.some(i=>i.original)) { busy=false; render(); message('没有成功导入的图片，请查看错误并重新选择图片。'); return; }
      if (!selected.length) { message('所有图片均已完成。如需重做，请点击单张“重新翻译此图”。'); busy=false; controls(); return; }
      const edits = {};
      job.items.forEach((item,i) => { if (item.lines !== null) edits[i] = item.lines; });
      job = await api(`jobs/${job.job_id}/run`, {action, indexes:selected, options:options(), edits});
      render(); poll();
    } catch (e) {
      message(e.message);
      // A lost submit response can still represent an accepted background task.
      if (job) {
        try { job = await api('jobs/' + job.job_id); } catch (_) {
          busy = true; controls();
          message(e.message + '；提交状态未知，继续查询中，请勿重复提交。');
          timer = setTimeout(poll, 5000);
          return;
        }
      }
      busy = job?.status === 'running'; render(); controls();
      if (busy) poll();
    }
  }
  async function restore(id) {
    if (busy || loading) throw new Error('当前任务正在处理，请完成后再切换历史任务');
    loading = true;
    try {
      clearTimeout(timer); job = await api('jobs/' + id); files = [];
      for (const key of ['source','target','provider','analyzer','requirements']) $('#translation' + key[0].toUpperCase() + key.slice(1)).value = job.options[key];
      $('#translationProvider').dispatchEvent(new Event('change'));
      $('#translationAnalyzer').dispatchEvent(new Event('change'));
      if (job.options.image_model) $('#translationImageModel').value = job.options.image_model;
      if (job.options.analyzer_model) $('#translationAnalyzerModel').value = job.options.analyzer_model;
      $('#translationDirect').checked = job.options.direct;
      sessionStorage.setItem('imageTranslationJob', id);
      open(); busy = job.status === 'running'; render();
      if (busy) poll(); else message('已恢复翻译任务，可修改译文或单独重新翻译。');
    } finally { loading=false; }
  }
  function open() {
    document.body.dataset.imageMode = 'translate';
    $('#modeTabs').querySelectorAll('.mode-tab').forEach(el => el.classList.toggle('active', el.dataset.mode === 'translate'));
    document.body.classList.remove('professional-mode-active','spu-mode-active');
    render();
  }
  async function history(list) {
    try {
      const data = await api('jobs');
      list.innerHTML = data.items.length ? data.items.map(j => `<div class="translation-card"><h3>图片翻译 · ${escape(languages[j.options.target])} · ${j.total} 张</h3><p class="translation-muted">${escape(j.status === 'running' ? '处理中' : j.status === 'finished' ? '处理结束' : j.status === 'interrupted' ? '已中断' : '待处理')} · ${new Date(j.created_at*1000).toLocaleString()}</p><button class="btn btn-outline" data-translation-restore="${j.job_id}">查看 / 继续</button></div>`).join('') : '<p>暂无图片翻译历史</p>';
    } catch (e) { list.textContent = e.message; }
  }
  function canImport() {
    if (busy || loading) { message('当前任务正在处理中，请稍候。'); return false; }
    if (job && job.items.every(i=>i.original)) { message('请先点击“新建翻译”，再添加其他图片。'); return false; }
    return true;
  }
  function addSelection(entries) {
    const {accepted, skipped} = window.TranslationFiles.selectImages(entries, files.map(f=>f.name));
    const missingNames = job ? new Set(job.items.filter(i=>!i.original).map(i=>i.name)) : null;
    for (const entry of accepted) {
      if (missingNames && !missingNames.has(entry.name)) skipped.push({name:entry.name, reason:'不属于当前任务缺少的图片'});
      else files.push(entry);
    }
    $('#translationImportSummary').textContent = `待导入 ${files.length} 张图片；本次跳过 ${skipped.length} 个文件。点击“开始翻译”处理全部有效图片。`;
    $('#translationSkipped').hidden = !skipped.length;
    $('#translationSkippedList').innerHTML = skipped.map(f=>`<li>${escape(f.name)}：${escape(f.reason)}</li>`).join('');
    message(files.length ? `已选择 ${files.length} 张图片，点击开始翻译。` : '没有新增有效图片，请查看跳过原因。');
    renderFiles();
  }
  for (const id of ['translationFiles','translationFolder']) {
    $('#' + id).addEventListener('change', e => {
      if (canImport()) addSelection(Array.from(e.target.files));
      e.target.value='';
    });
  }
  $('#translationChooseFiles').addEventListener('click', ()=>{ if(canImport()) $('#translationFiles').click(); });
  $('#translationChooseFolder').addEventListener('click', ()=>{ if(canImport()) $('#translationFolder').click(); });
  const dropZone = $('#translationDropZone');
  for (const name of ['dragenter','dragover']) dropZone.addEventListener(name, e=>{
    e.preventDefault(); e.stopPropagation();
    if (!busy) { dropZone.classList.add('is-dragging'); e.dataTransfer.dropEffect='copy'; }
  });
  dropZone.addEventListener('dragleave', e=>{
    if (!dropZone.contains(e.relatedTarget)) dropZone.classList.remove('is-dragging');
  });
  dropZone.addEventListener('drop', async e=>{
    e.preventDefault(); e.stopPropagation(); dropZone.classList.remove('is-dragging');
    if(!canImport()) return;
    busy=true; controls(); message('正在读取拖入的图片和文件夹…');
    try { addSelection(await window.TranslationFiles.collectDrop(e.dataTransfer)); }
    catch(error) { message('读取文件夹失败：' + error.message + '。请改用“选择文件夹”重新导入。'); }
    finally { busy=false; controls(); }
  });
  // Prevent dropping files outside the upload area from navigating away and losing a task.
  for (const name of ['dragover','drop']) document.addEventListener(name, e=>{
    if(document.body.dataset.imageMode==='translate' && Array.from(e.dataTransfer?.types || []).includes('Files')) e.preventDefault();
  });
  $('#translationFileList').addEventListener('click', e => { const i=e.target.dataset.remove; if(i!==undefined && !busy){files.splice(Number(i),1);$('#translationImportSummary').textContent=`待导入 ${files.length} 张图片`;renderFiles();} });
  $('#translationCards').addEventListener('input', e => {
    const {index,line,field} = e.target.dataset;
    if (field && job) job.items[Number(index)].lines[Number(line)][field] = e.target.value;
  });
  $('#translationCards').addEventListener('change', e => { if(e.target.hasAttribute('data-confirm')) job.items[Number(e.target.dataset.index)].lines[Number(e.target.dataset.line)].uncertain = !e.target.checked; });
  $('#translationCards').addEventListener('click', e => { if(e.target.dataset.action) run(e.target.dataset.action,[Number(e.target.dataset.index)]); });
  $('#translationRecognize').addEventListener('click', ()=>run('recognize'));
  $('#translationRun').addEventListener('click', ()=>run('translate'));
  $('#translationDownload').addEventListener('click', async()=> {
    if (exporting || !job) return;
    const items = JSON.parse(JSON.stringify(job.items));
    const jobId = job.job_id;
    const status = $('#translationExportStatus');
    if (!window.showDirectoryPicker) {
      status.textContent = '当前浏览器尚不支持选择保存文件夹，请使用 Chrome 或 Edge 打开本页面后保存。';
      return;
    }
    exporting = true; controls();
    try {
      // Keep the picker in the click's user activation; do not fetch before it.
      const directory = await window.showDirectoryPicker({mode:'readwrite',id:'image-translation-export'});
      const result = await window.TranslationExport.saveToDirectory(directory, items, '图片翻译_' + jobId,
        p => { status.textContent = `正在保存 ${p.index}/${p.total}：${p.name}`; });
      status.replaceChildren();
      const summary = document.createElement('p');
      summary.textContent = `已保存 ${result.saved}/${result.total} 张图片至“${directory.name}/${result.folder}”` + (result.failures.length ? `，${result.failures.length} 张失败。` : '。');
      status.appendChild(summary);
      if (result.failures.length) {
        const list = document.createElement('ul');
        for (const failure of result.failures) {
          const item = document.createElement('li'); item.textContent = `${failure.name}：${failure.error}`; list.appendChild(item);
        }
        status.appendChild(list);
      }
    } catch(error) {
      status.textContent = error.name === 'AbortError' ? '已取消选择保存文件夹。' : '保存失败：' + error.message;
    } finally { exporting=false; controls(); }
  });
  $('#translationNew').addEventListener('click', ()=> { if(busy)return; clearTimeout(timer); files=[];job=null;$('#translationImportSummary').textContent='';$('#translationSkipped').hidden=true;sessionStorage.removeItem('imageTranslationJob');renderFiles();render();message('请添加图片'); });
  $('#translationHistory').addEventListener('click', ()=> { setHistoryMode('translation'); $('#historyBtn').click(); });
  $('#historyList').addEventListener('click', async e => { if(e.target.dataset.translationRestore){try {await restore(e.target.dataset.translationRestore);closeHistoryModal();}catch(err){alert(err.message);}} });
  window.ImageTranslation = {open, history};
  renderFiles(); render();
  const saved = sessionStorage.getItem('imageTranslationJob');
  if(saved) restore(saved).catch(e=>message(e.message));
})();
