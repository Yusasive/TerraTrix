// Browser test of the dashboard against a running API and dashboard (M1 demo: "a map click
// produces a report"). Signs up, verifies by the emailed link, signs in, clicks the map, scores a
// location, checks the error for a place outside Nigeria, opens the report and the list, and checks
// a phone width.
//
// Needs Playwright (not a project dependency): in a scratch directory run
//   npm i playwright && npx playwright install chromium
// then, with the API running in TT_ENV=local (so the verification link is printed to its log) and
// the dashboard pointing at it:
//   E2E_BASE=http://localhost:3000 E2E_API_CONTAINER=<docker container of the API> \
//     node scripts/e2e/dashboard.mjs ./screenshots
// The published data version must contain rice (any crop works for the first steps).
import { chromium } from "playwright";
import { execSync } from "node:child_process";

const BASE = process.env.E2E_BASE ?? "http://localhost:3000";
const API_CONTAINER = process.env.E2E_API_CONTAINER ?? "tt-api-e2e";
const OUT = process.argv[2] ?? ".";
const email = `browser-${Date.now()}@example.com`;
const password = "a long enough passphrase";
const problems = [];
const step = (m) => console.log("  " + m);

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1360, height: 900 } });
page.on("console", (m) => { if (m.type() === "error") problems.push("console: " + m.text().slice(0, 160)); });
page.on("pageerror", (e) => problems.push("pageerror: " + String(e).slice(0, 160)));
page.on("requestfailed", (r) => { if (!r.url().includes("favicon") && !r.url().includes("_rsc=")) problems.push("request failed: " + r.url().slice(0, 100)); });

// 1. sign up through the real form, verify through the emailed link (console sender prints it in the API log)
await page.goto(`${BASE}/signup`);
await page.fill('input[name="name"]', "Browser Tester");
await page.fill('input[name="email"]', email);
await page.fill('input[name="organization_name"]', "Browser Test MFB");
await page.fill('input[name="password"]', password);
await page.click('button[type="submit"]');
// Password hashing is slow on purpose: wait for the confirmation screen, not a fixed time.
await page.waitForSelector("text=Check your email", { timeout: 30000 });
const logs = execSync(`docker logs ${API_CONTAINER} 2>&1`, { encoding: "utf8", maxBuffer: 1e8 });
const tokens = [...logs.matchAll(/verify-email\?token=([^\s]+)/g)];
if (!tokens.length) throw new Error("no verification link in the API log");
await page.goto(`${BASE}/verify-email?token=${tokens.at(-1)[1]}`);
await page.click('button:has-text("Confirm email")');
await page.waitForSelector("text=Email confirmed", { timeout: 20000 });
step("signed up and verified");

// 2. sign in
await page.goto(`${BASE}/login`);
await page.fill('input[name="email"]', email);
await page.fill('input[name="password"]', password);
await page.click('button[type="submit"]');
try { await page.waitForURL(/overview/, { timeout: 30000, waitUntil: "domcontentloaded" }); }
catch (e) {
  console.log("LOGIN DID NOT NAVIGATE. url:", page.url());
  console.log("page says:", (await page.locator("main").innerText()).replace(/\s+/g, " ").slice(0, 300));
  console.log(execSync(`docker logs --tail 40 ${API_CONTAINER} 2>&1 | grep -E '\"route\": \"/api/v1/auth' | tail -4 | cut -c1-160`, { encoding: "utf8" }));
  throw e;
}
step("signed in, landed on " + new URL(page.url()).pathname);

// 3. the explorer: the map must really render, and a click must fill the coordinates
await page.goto(`${BASE}/explorer`);
await page.waitForSelector("canvas.maplibregl-canvas", { timeout: 20000 });
await page.waitForTimeout(4000); // let tiles arrive
await page.screenshot({ path: `${OUT}/1-explorer-map.png` });
const canvas = await page.locator("canvas.maplibregl-canvas").boundingBox();
step(`map canvas rendered: ${Math.round(canvas.width)}x${Math.round(canvas.height)}`);
await page.mouse.click(canvas.x + canvas.width / 2, canvas.y + canvas.height / 2);
await page.waitForTimeout(800);
const lat = await page.inputValue("#latitude"), lng = await page.inputValue("#longitude");
step(`clicked the map -> latitude ${lat}, longitude ${lng}`);
if (!lat || !lng) problems.push("a map click did not fill the coordinates");
const markers = await page.locator(".maplibregl-marker").count();
step(`marker on the map: ${markers}`);
if (markers !== 1) problems.push("expected one map marker, saw " + markers);

// 4. score it
await page.selectOption("#crop", "rice");
await page.click('button[type="submit"]:has-text("Score this location")');
await page.waitForSelector("text=of 100", { timeout: 20000 });
await page.screenshot({ path: `${OUT}/2-explorer-result.png` });
const panel = await page.locator('[aria-live="polite"]').innerText();
const cropAfter = await page.inputValue("#crop");
step("crop dropdown after scoring: " + cropAfter);
if (cropAfter !== "rice") problems.push("the crop dropdown flipped back to " + cropAfter);
step("result panel: " + panel.replace(/\s+/g, " ").slice(0, 230));

// 5. out-of-coverage coordinates give a clear message
await page.fill("#latitude", "0");
await page.fill("#longitude", "0");
await page.click('button[type="submit"]:has-text("Score this location")');
await page.waitForSelector('p[role="alert"]', { timeout: 15000 });
step("outside Nigeria -> " + (await page.locator('p[role="alert"]').innerText()).slice(0, 110));

// 6. the report detail page and the list
await page.fill("#latitude", lat);
await page.fill("#longitude", lng);
await page.click('button[type="submit"]:has-text("Score this location")');
await page.waitForSelector("text=View full report", { timeout: 20000 });
await page.click("text=View full report");
await page.waitForURL(/\/reports\/rpt_/, { timeout: 30000, waitUntil: "domcontentloaded" });
await page.waitForSelector("text=Evidence");
await page.screenshot({ path: `${OUT}/3-report-detail.png`, fullPage: true });
step("report page: " + (await page.locator("h1").innerText()));
const body = await page.locator("main").innerText();
if (body.includes("neighbouring pixel")) problems.push("a hidden flag is shown on the report page");
if (!body.includes("Main season")) problems.push("the planting window is not labelled");
step("zone/bucket labels: " + /Zone\s+([^\n]+)/.exec(body)?.[1] + " | " + /Planting window\s+([^\n]+)/.exec(body)?.[1]);
await page.goto(`${BASE}/reports`);
await page.waitForSelector("table");
const rows = await page.locator("tbody tr").count();
step(`reports list shows ${rows} report(s)`);
await page.screenshot({ path: `${OUT}/4-reports-list.png` });

// 7. a mobile width still works
await page.setViewportSize({ width: 390, height: 800 });
await page.goto(`${BASE}/explorer`);
await page.waitForSelector("canvas.maplibregl-canvas");
const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
step("no horizontal scroll at 390px: " + !overflow);
if (overflow) problems.push("horizontal scroll at phone width");
await page.screenshot({ path: `${OUT}/5-explorer-mobile.png`, fullPage: true });

await browser.close();
console.log(problems.length ? "PROBLEMS:\n - " + problems.join("\n - ") : "NO PROBLEMS");
