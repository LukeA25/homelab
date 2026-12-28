const vm = require("node:vm");
const fs = require("node:fs");
const assert = require("node:assert/strict");

async function check(standalone, expected) {
  const navigator = Object.create({ standalone });
  navigator.serviceWorker = {};
  const window = { navigator, isSecureContext: true, PushManager: {}, Notification: {},
    matchMedia: () => ({ matches: false }) };
  const context = { window, navigator, location: { hostname: "nova.home.arpa" },
    Notification: { requestPermission: async () => "denied" } };
  vm.runInNewContext(fs.readFileSync(__dirname + "/app/static/client.js", "utf8"), context);
  const result = await window.HomelabNotify.enable();
  assert.match(result.reason, expected);
}

(async () => {
  await check(true, /Notifications are blocked/);
  await check(false, /installed NOVA Home app/);
  console.log("iPhone installation checks passed");
})();
