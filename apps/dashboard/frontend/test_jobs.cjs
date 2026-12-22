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
    if (file === "/api/v2/threads") return route.fulfill({json:req.method() === "GET"
      ? [{id:"th_test",updated:1700000000}] : {id:"th_test"}});
    if (file === "/api/v2/threads/th_test") return route.fulfill({json:{turns:[
      {id:1,role:"user",text:"Remember a red glider"}],cursor:0}});
    if (file === "/api/v2/threads/th_test/turns") {
      assert.equal(req.postDataJSON().text,"Recall");
      return route.fulfill({json:{state:"running"}});
    }
    if (file === "/api/v2/memory") return route.fulfill({json:[
      {id:"example",ts:"2026-01-01",text:"Flight training",topics:["Projects"],history:[],evidence:[]}]});
    if (file === "/api/v2/usage") return route.fulfill({json:{models:{text:"fixture"},budget:{month_usd:1},calls:[]}});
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
  await work.getByRole("button",{name:"Text",exact:true}).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByText("Remember a red glider").waitFor();
  await dialog.getByPlaceholder("Message NOVA").fill("Recall");
  await Promise.all([page.waitForResponse(r=>r.url().endsWith("/turns")), dialog.getByText("Send").click()]);
  await dialog.getByText("Close").click();
  await work.getByText("Memory",{exact:true}).click();
  await dialog.getByText("Flight training").waitFor();
  await dialog.getByText("Close").click();
  await work.getByText("Usage",{exact:true}).click();
  await dialog.getByText(/Voice estimate/).waitFor();
  await dialog.getByText("Close").click();
  assert.deepEqual(errors, []);
  await page.close();
  console.log("Home job checks passed at width", width);
}

(async () => {
  const browser = await chromium.launch();
  try { for (const width of [390, 1440]) await check(browser, width); }
  finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
