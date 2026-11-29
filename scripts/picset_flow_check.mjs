import { chromium } from "../.codex-playwright-runner/node_modules/playwright/index.mjs";
import { mkdir, writeFile } from "node:fs/promises";

const email = process.env.PICSET_EMAIL || "";
const password = process.env.PICSET_PASSWORD || "";
const files = (process.env.PICSET_FILES || "").split("|").filter(Boolean);
const outDir = process.env.PICSET_OUT_DIR || "output/playwright";

async function safeText(page) {
  try {
    return await page.locator("body").innerText({ timeout: 8000 });
  } catch {
    return "";
  }
}

async function screenshot(page, name) {
  await mkdir(outDir, { recursive: true });
  await page.screenshot({ path: `${outDir}/${name}.png`, fullPage: false });
}

async function clickByText(page, texts, timeout = 5000) {
  for (const text of texts) {
    const loc = page.getByText(text, { exact: false }).first();
    try {
      if (await loc.isVisible({ timeout })) {
        await loc.click({ timeout });
        return text;
      }
    } catch {}
  }
  return "";
}

async function main() {
  const browser = await chromium.launch({ channel: "chrome", headless: false });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  const observations = [];

  await page.goto("https://picsetai.cn/studio-genesis", { waitUntil: "domcontentloaded", timeout: 45000 });
  await page.waitForTimeout(2500);
  observations.push({ step: "open", url: page.url(), text: (await safeText(page)).slice(0, 3000) });
  await screenshot(page, "picset-01-open");

  let text = await safeText(page);
  const hasWorkbenchUpload = await page.locator('input[type="file"]').count();
  const hasVisiblePassword = await page.locator('input[type="password"]').first().isVisible({ timeout: 1500 }).catch(() => false);
  if (!hasWorkbenchUpload && hasVisiblePassword && /登录|密码|手机号|邮箱|账户|账号/.test(text) && email && password) {
    const emailInput = page.locator('input[type="email"], input[placeholder*="邮箱"], input[placeholder*="账号"], input[placeholder*="手机号"]').first();
    await emailInput.fill(email, { timeout: 8000 });
    const pwdInput = page.locator('input[type="password"]').first();
    await pwdInput.fill(password, { timeout: 8000 });
    await clickByText(page, ["登录", "立即登录", "登 录"], 8000);
    await page.waitForTimeout(4000);
    observations.push({ step: "login", url: page.url(), text: (await safeText(page)).slice(0, 3000) });
    await screenshot(page, "picset-02-login");
  }

  const fileInput = page.locator('input[type="file"]').first();
  if (files.length && await fileInput.count()) {
    await fileInput.setInputFiles(files);
    await page.waitForTimeout(2500);
    observations.push({ step: "upload", url: page.url(), text: (await safeText(page)).slice(0, 4000) });
    await screenshot(page, "picset-03-upload");
  }

  const productFields = page.locator('input, textarea');
  const count = await productFields.count();
  for (let i = 0; i < Math.min(count, 8); i++) {
    const field = productFields.nth(i);
    const type = await field.getAttribute("type").catch(() => "");
    const value = await field.inputValue().catch(() => "");
    const placeholder = await field.getAttribute("placeholder").catch(() => "");
    if (!value && type !== "file" && !/password|email/.test(type || "") && /产品|商品|名称|描述|要求|信息|品类|请输入|输入/.test(placeholder || "")) {
      await field.fill(i === 0 ? "美黑灯" : "目标平台 Wildberries，俄语，3:4，生成主图、卖点图、场景图");
    }
  }
  await page.waitForTimeout(800);
  observations.push({ step: "fill", url: page.url(), text: (await safeText(page)).slice(0, 4000) });
  await screenshot(page, "picset-04-fill");

  const analyzeClicked = await clickByText(page, ["生成设计方案", "生成专业设计方案", "开始分析", "AI分析", "分析"], 10000);
  observations.push({ step: "click_analyze", clicked: analyzeClicked, url: page.url(), text: (await safeText(page)).slice(0, 4000) });
  await screenshot(page, "picset-05-after-analyze-click");

  for (let i = 0; i < 18; i++) {
    await page.waitForTimeout(5000);
    const currentText = await safeText(page);
    observations.push({ step: `wait_plan_${i + 1}`, url: page.url(), text: currentText.slice(0, 3000) });
    if (/设计规划预览|整体设计规范|图片规划|确认规划|生成图片|开始生成|确认/.test(currentText) && !/分析中|生成中/.test(currentText.slice(0, 1000))) {
      await screenshot(page, "picset-06-plan-ready");
      break;
    }
  }

  const confirmClicked = await clickByText(page, ["确认规划", "确认并生成", "开始生成", "生成图片", "立即生成"], 10000);
  observations.push({ step: "click_confirm_or_generate", clicked: confirmClicked, url: page.url(), text: (await safeText(page)).slice(0, 4000) });
  await screenshot(page, "picset-07-after-confirm");

  for (let i = 0; i < 36; i++) {
    await page.waitForTimeout(5000);
    const currentText = await safeText(page);
    observations.push({ step: `wait_generate_${i + 1}`, url: page.url(), text: currentText.slice(0, 3000) });
    if (/完成|下载|重新生成|生成结果/.test(currentText) && !/生成中/.test(currentText.slice(0, 1200))) {
      await screenshot(page, "picset-08-done");
      break;
    }
  }

  await mkdir(outDir, { recursive: true });
  await writeFile(`${outDir}/picset-flow-observations.json`, JSON.stringify(observations, null, 2), "utf-8");
  console.log(JSON.stringify({
    observations: observations.length,
    lastStep: observations.at(-1)?.step,
    lastUrl: observations.at(-1)?.url,
    artifact: `${outDir}/picset-flow-observations.json`
  }, null, 2));
  await context.close();
  await browser.close();
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
