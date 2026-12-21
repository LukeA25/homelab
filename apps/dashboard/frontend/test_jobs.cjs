// Run with Playwright installed and the dashboard build directory as argv[2].
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");

async function check(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 844 }, serviceWorkers: "block" });
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  let requests = 0;
  let cancels = 0;
  let job = { id: "fixture", title: "Demo work", revision: 1, status: "awaiting_approval",
    progress: null, cancelable: true, created: Date.now()/1000, updated: Date.now()/1000 };
  await page.addInitScript(() => {
    window.EventSource = class extends EventTarget {
      constructor(url) { super(); window.testStream = this; this.url = url; }
      close() {}
    };
  });
  await page.route("**/*", async route => {
    const req = route.request();
    const file = new URL(req.url()).pathname;
    if (file === "/" || /^\/assets\/[\w.-]+$/.test(file))
      return route.fulfill({ path: path.join(process.argv[2], file === "/" ? "index.html" : file) });
    if (file === "/api/v2/jobs") {
      requests++;
      return route.fulfill({ json: { jobs: [job], cursor: requests } });
    }
    if (file === "/api/v2/jobs/fixture/cancel") {
      assert.equal(req.method(), "POST");
      assert.ok(req.headers()["idempotency-key"]);
      assert.deepEqual(req.postDataJSON(), { revision: 1 });
      cancels++;
      job = { ...job, revision: 2, status: "canceled", cancelable: false };
      return route.fulfill({ json: { status: "success" } });
    }
    return route.abort();
  });
  await page.goto("https://nova.home.arpa/");
  const work = page.locator("#nova-jobs");
  await work.getByText("Waiting for approval").waitFor();
  assert.ok(await page.locator("#talk").isVisible());
  assert.ok(!((await work.innerText()).includes("%")));
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const before = requests;
  await page.evaluate(() => window.testStream.onerror());
  await work.getByText(/Reconnecting/).waitFor();
  await page.evaluate(() => window.dispatchEvent(new Event("pageshow")));
  await work.getByText("Waiting for approval").waitFor();
  assert.ok(requests > before);
  await work.locator(".job-line summary").click();
  await work.getByText("Cancel request").click();
  await work.locator(".job-history summary").first().click();
  await work.getByText("Canceled").waitFor();
  assert.equal(cancels, 1);
  await page.evaluate(j => window.testStream.dispatchEvent(new MessageEvent("job", {
    data: JSON.stringify({ ...j, id: "next", status: "running" })
  })), job);
  await work.getByText("In progress").waitFor();
  assert.deepEqual(errors, []);
  await page.close();
  console.log("Home job checks passed at width", width);
}

(async () => {
  const browser = await chromium.launch();
  try { for (const width of [390, 1440]) await check(browser, width); }
  finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
