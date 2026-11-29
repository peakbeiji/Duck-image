const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const {exportPaths,saveToDirectory} = require('../static/js/translation-export.js');
const item = (name,url='/image.png') => ({name,result:{url,target:'ru'}});
function directory(root) {
  return {
    async getDirectoryHandle(name, options={}) {
      const target=path.join(root,name);
      if(options.create) await fs.mkdir(target,{recursive:true});
      try {
        if(!(await fs.stat(target)).isDirectory()) throw Object.assign(new Error('file exists'),{name:'TypeMismatchError'});
      } catch(error) {
        if(error.code==='ENOENT') error.name='NotFoundError';
        throw error;
      }
      return directory(target);
    },
    async getFileHandle(name) {
      return {async createWritable() {
        let content;
        return {
          async write(blob) {content=Buffer.from(await blob.arrayBuffer());},
          async close() {await fs.writeFile(path.join(root,name),content);},
          async abort() {content=null;}
        };
      }};
    }
  };
}
const fetchImage = async () => new Response(new Blob(['image-test-bytes'],{type:'image/png'}));
test('export retains subfolders, normalizes names and avoids case-insensitive collisions',()=> {
  const files=exportPaths([item('folder/sub/a.jpg'),item('folder/sub/a.png'),item('folder/sub/A.PNG'),item('../CON.png'),{name:'failed.png'}]);
  assert.equal(files.length,4);
  assert.deepEqual(files[0].parts,['folder','sub']);
  assert.equal(files[0].name,'a_ru.png');
  assert.equal(files[1].name,'a_ru_2.png');
  assert.equal(files[2].name,'A_ru_3.png');
  assert.deepEqual(files[3].parts,['_']);
  assert.equal(files[3].name,'_CON_ru.png');
});
test('save writes separate files and a new task directory without overwriting earlier exports',async()=> {
  const root=await fs.mkdtemp(path.join(os.tmpdir(),'translation-export-'));
  try {
    const files=[item('产品/主图.jpg'),item('产品/详情/说明.png')];
    const first=await saveToDirectory(directory(root),files,'翻译结果',()=>{},fetchImage);
    const second=await saveToDirectory(directory(root),files,'翻译结果',()=>{},fetchImage);
    assert.equal(first.saved,2);assert.equal(first.failures.length,0);
    assert.equal(second.folder,'翻译结果_2');
    assert.equal(await fs.readFile(path.join(root,'翻译结果/产品/详情/说明_ru.png'),'utf8'),'image-test-bytes');
    assert.deepEqual((await fs.readdir(root)).sort(),['翻译结果','翻译结果_2']);
  } finally {await fs.rm(root,{recursive:true,force:true});}
});
test('failed fetch is reported while the next picture is saved',async()=> {
  const root=await fs.mkdtemp(path.join(os.tmpdir(),'translation-export-'));
  try {
    const result=await saveToDirectory(directory(root),[item('bad.png','/bad'),item('good.png')],'results',()=>{},async url=>url==='/bad'?new Response('missing',{status:404}):fetchImage());
    assert.equal(result.saved,1);assert.equal(result.total,2);
    assert.equal(result.failures[0].name,'bad.png');
    assert.deepEqual(await fs.readdir(path.join(root,'results')),['good_ru.png']);
  } finally {await fs.rm(root,{recursive:true,force:true});}
});
