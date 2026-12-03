import assert from "node:assert/strict";
import { join } from "node:path";
import { tmpdir } from "node:os";

const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.argv[2] || "http://127.0.0.1:8765";
const capture = name => page.screenshot({ path: join(tmpdir(), name) });

const browser = await chromium.launch({
  executablePath: process.env.CHROME_EXECUTABLE,
  headless: true,
  args: ["--no-sandbox"],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on("pageerror", error => errors.push(error.message));
page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
await page.clock.install();
await page.goto(base);
const read = id => page.locator("#" + id).textContent();
const click = id => page.locator("#" + id).click();
const advance = seconds => page.clock.runFor(seconds * 1000);
const active = id => page.locator("#" + id).getAttribute("aria-disabled");
const layout = () => page.evaluate(() => ({
  width: document.documentElement.scrollWidth,
  height: document.documentElement.scrollHeight,
  chart: document.querySelector("canvas").getBoundingClientRect().height,
  overlaps: [...document.querySelectorAll(".panel, .incident")].filter(panel => panel.scrollWidth > panel.clientWidth || panel.scrollHeight > panel.clientHeight).map(panel => panel.className),
}));
assert.equal(await page.locator("video, [role=tab]").count(), 0);
await page.keyboard.press("Tab");
assert.equal(await page.locator(":focus").getAttribute("id"), "pause");
assert.equal(await page.locator("#pause").evaluate(node => getComputedStyle(node).outlineStyle), "solid");
await page.keyboard.press("Space");
const pausedTime = await read("clock");
await advance(3);
assert.equal(await read("clock"), pausedTime);
await page.keyboard.press("Space");
await advance(4);
assert.notEqual(await read("clock"), pausedTime);
await capture("vodo-desktop.png");
assert.deepEqual((await layout()).overlaps, []);
assert.equal((await layout()).height, 900);

const cases = [
  ["access", 3, "М4", ["dispatcher", "engineer", "dispatcher"], 2],
  ["change", 2, "М2", ["dispatcher", "worker", "engineer"], 2],
  ["trust", 2, "Стоп", ["dispatcher", "worker", "engineer", "dispatcher"], 1],
  ["supply", 2, "Выпуск остановлен", ["dispatcher", "engineer"], 1],
  ["office", 2, "F7", ["dispatcher", "engineer", "engineer"], 1],
  ["reserve", 5, "Резервный канал выбран", ["dispatcher", "engineer"], 0],
  ["outage", 4, "М3", ["dispatcher", "worker", "engineer", "dispatcher"], 1]
];
for (const [id, seconds, signal, actors, alarms] of cases) {
  await click("reset");
  await page.selectOption("#scenario", id);
  await click("run");
  await advance(seconds);
  assert.match((await read("events")) + (await read("incident")), new RegExp(signal));
  assert.equal(await read("alarm-count"), "Тревог: " + alarms);
  if (id === "trust") {
    assert.equal(await read("packet"), "Свежий");
    assert.equal(await read("station-state"), "Местный режим");
    assert.equal(await page.locator(".pump[data-on=true]").count(), 1);
    await capture("vodo-protection.png");
  }
  if (id === "outage") {
    assert.match(await read("packet"), /Старый/);
    assert.equal(await read("station-state"), "Местный режим");
    const snapshot = await read("flow");
    await advance(12);
    assert.equal(await read("flow"), snapshot);
    await capture("vodo-outage.png");
  }
  for (const actor of actors) {
    assert.equal(await active(actor), "false", id + "/" + actor);
    await click(actor);
    if (actor === "engineer" && ["reserve", "outage"].includes(id)) {
      assert.match(await read("packet"), /Ожидание|Старый/);
      assert.equal(await active("dispatcher"), "true");
      await advance(2);
      assert.equal(await read("packet"), "Свежий");
    }
  }
  await page.getByText("Учение завершено", { exact: true }).waitFor();
}
await click("reset");
await page.selectOption("#scenario", "office");
await click("run");
await advance(2);
await click("dispatcher");
await click("engineer");
await page.route("**/api/resilience", route => route.fulfill({ json: [] }), { times: 1 });
await click("engineer");
await page.getByText("Проверка не подтверждена", { exact: true }).waitFor();
assert.equal(await active("engineer"), "false");
await click("engineer");
await page.getByText("Учение завершено", { exact: true }).waitFor();

await click("reset");
for (const [width, height] of [[1280, 720], [900, 675], [390, 844], [360, 720], [320, 690]]) {
  await page.setViewportSize({ width, height });
  const result = await layout();
  assert.equal(result.width, width, JSON.stringify(result));
  assert.equal(result.height, height, JSON.stringify(result));
  assert.deepEqual(result.overlaps, [], JSON.stringify(result));
  assert.ok(result.chart >= 30, JSON.stringify(result));
}
await page.selectOption("#scenario", "trust");
await click("run");
await advance(2);
assert.deepEqual((await layout()).overlaps, []);
await page.setViewportSize({ width: 390, height: 844 });
await page.reload();
await page.selectOption("#scenario", "trust");
await click("run");
await advance(2);
assert.equal((await layout()).height, 844);
await capture("vodo-mobile.png");
assert.deepEqual(errors, []);
console.log("7 scenarios, role handoffs, safety states, pause, keyboard, 6 viewport sizes and browser console passed.");
await browser.close();
