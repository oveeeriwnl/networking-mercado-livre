const assert = require("node:assert/strict");
const test = require("node:test");

test("as duas vistas usam bocas de tamanho fixo e alvos de seleção separados", async () => {
  const { faceLayout } = await import("../campus/static/scene.js");
  const shapes = ["core", "access", "router"].map(faceLayout);
  function overlaps(a, b) {
    return a.x < b.x + b.width && a.x + a.width > b.x
        && a.y < b.y + b.height && a.y + a.height > b.y;
  }
  for (const [index, shape] of shapes.entries()) {
    const copper = shape.ports.filter(port => port.kind === "rj45");
    const fiber = shape.ports.filter(port => port.kind === "sfp");
    assert.equal(copper.length, index === 2 ? 4 : 24);
    assert.equal(fiber.length, index === 2 ? 0 : 4);
    assert.ok(fiber.every(port => port.index === null && port.width / port.height > 2));
    assert.ok(copper.every(port => port.width === 14.4 && port.height === 10.7));
    assert.deepEqual(copper.map(port => port.index), Array.from({length:copper.length}, (_, i) => i));
    for (const [i, port] of shape.ports.entries()) {
      const hit = port.hit;
      assert.ok(hit.x < port.x && hit.y < port.y);
      assert.ok(hit.x + hit.width > port.x + port.width);
      assert.ok(hit.y + hit.height > port.y + port.height);
      assert.ok(hit.x >= 0 && hit.y >= 0 && hit.x + hit.width <= shape.width && hit.y + hit.height <= shape.height);
      assert.ok(shape.ports.slice(i + 1).every(other => !overlaps(hit, other.hit)));
    }
  }
  assert.equal(new Set(shapes[2].ports.map(port => port.y)).size, 1);
  assert.equal(shapes[2].panels.filter(panel => panel.kind === "module").length, 2);
});
