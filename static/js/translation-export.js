/* Save translated images into a chosen directory without creating an archive. */
(function(root) {
  function safeName(value) {
    let name = String(value || '').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').replace(/[. ]+$/g, '').slice(0, 120).replace(/[. ]+$/g, '');
    if (!name || name === '.' || name === '..') name = '_';
    if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)/i.test(name)) name = '_' + name;
    return name;
  }
  function exportPaths(items) {
    const used = new Set();
    return items.filter(item => item.result?.url).map(item => {
      const parts = String(item.name || '图片').split(/[\\/]/).filter(Boolean).map(safeName);
      const original = parts.pop() || '图片';
      const base = safeName(original.replace(/\.[^.]+$/, '')) + '_' + safeName(item.result.target || 'translated');
      let name = base + '.png', index = 2;
      while (used.has([...parts, name].join('/').toLowerCase())) name = `${base}_${index++}.png`;
      used.add([...parts, name].join('/').toLowerCase());
      return {parts, name, url:item.result.url, source:item.name};
    });
  }
  async function createOutputDirectory(parent, requestedName) {
    const base = safeName(requestedName);
    for (let i=1; ; i++) {
      const name = i === 1 ? base : `${base}_${i}`;
      try { await parent.getDirectoryHandle(name); }
      catch (error) {
        if (error.name === 'NotFoundError') return {name, handle:await parent.getDirectoryHandle(name, {create:true})};
        if (error.name !== 'TypeMismatchError') throw error;
      }
    }
  }
  async function saveToDirectory(parent, items, folderName, progress = ()=>{}, fetchImage = fetch) {
    const files = exportPaths(items);
    if (!files.length) throw new Error('当前没有可保存的翻译图片');
    const output = await createOutputDirectory(parent, folderName);
    let saved = 0;
    const failures = [];
    for (const [index, file] of files.entries()) {
      progress({index:index+1,total:files.length,name:file.source,saved});
      let writable;
      try {
        const response = await fetchImage(file.url);
        if (!response.ok) throw new Error(`读取图片失败（HTTP ${response.status}）`);
        const blob = await response.blob();
        if (!blob.size || !blob.type.startsWith('image/')) throw new Error('返回内容不是有效图片');
        let directory = output.handle;
        for (const part of file.parts) directory = await directory.getDirectoryHandle(part, {create:true});
        const handle = await directory.getFileHandle(file.name, {create:true});
        writable = await handle.createWritable();
        await writable.write(blob);
        await writable.close();
        writable = null;
        saved++;
      } catch(error) {
        if (writable) { try { await writable.abort(); } catch (_) {} }
        failures.push({name:file.source,error:error.message});
      }
    }
    return {folder:output.name, saved, total:files.length, failures};
  }
  const api = {exportPaths, saveToDirectory};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TranslationExport = api;
})(typeof window === 'undefined' ? {} : window);
