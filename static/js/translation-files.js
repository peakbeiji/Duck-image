/* File collection shared by picker and drag/drop; keeps File blobs until upload. */
(function(root) {
  const imageName = /\.(png|jpe?g|webp|bmp|gif|tiff?)$/i;
  function selectImages(entries, existingNames = []) {
    const known = new Set(existingNames), accepted = [], skipped = [];
    for (const entry of entries) {
      const file = entry.file || entry;
      const name = entry.path || file.webkitRelativePath || file.name;
      let reason = '';
      if (!imageName.test(name)) reason = '非支持的图片格式';
      else if (name.length > 600) reason = '文件路径超过 600 字';
      else if (file.size === 0) reason = '空文件';
      else if (file.size > 15 * 1024 * 1024) reason = '超过 15 MB';
      else if (known.has(name)) reason = '重复的文件路径';
      if (reason) skipped.push({name, reason});
      else { known.add(name); accepted.push({name, file}); }
    }
    accepted.sort((a,b) => a.name.localeCompare(b.name, 'zh-CN', {numeric:true}));
    return {accepted, skipped};
  }
  async function walk(entry, prefix, output) {
    const path = prefix + entry.name;
    if (entry.isFile) {
      const file = await new Promise((resolve,reject) => entry.file(resolve,reject));
      output.push({file,path});
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      while (true) {
        const children = await new Promise((resolve,reject) => reader.readEntries(resolve,reject));
        if (!children.length) break;
        for (const child of children) await walk(child, path + '/', output);
      }
    }
  }
  async function collectDrop(dataTransfer) {
    // Read handles synchronously while the drop event still grants access.
    const entries = Array.from(dataTransfer.items || []).filter(i=>i.kind==='file').map(i=>({
      entry: typeof i.webkitGetAsEntry === 'function' ? i.webkitGetAsEntry() : null,
      file: typeof i.getAsFile === 'function' ? i.getAsFile() : null
    }));
    const fallback = Array.from(dataTransfer.files || []);
    const output = [];
    if (!entries.length) return fallback;
    for (const item of entries) {
      if (item.entry) await walk(item.entry, '', output);
      else if (item.file) output.push(item.file);
    }
    return output;
  }
  const api = {selectImages, collectDrop};
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.TranslationFiles = api;
})(typeof window === 'undefined' ? {} : window);
