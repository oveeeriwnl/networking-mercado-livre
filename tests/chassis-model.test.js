const assert = require("node:assert/strict");
const test = require("node:test");

test("a plaqueta exibe o modelo observado, o perfil explícito ou a falta de identificação", async () => {
  const { chassisIdentity } = await import("../campus/static/scene.js");
  const device = { name: "ACCESS-01", role: "access", platform: "Cisco IOL L2" };
  assert.deepEqual(chassisIdentity(device, { model_observed: "LAB-24T" }),
    { model: "LAB-24T", note: "modelo observado" });

  for (const platform of ["Cisco IOL L2", "Cisco IOL L3", "Cisco IOL"]) {
    assert.deepEqual(chassisIdentity({ ...device, platform }, { hostname: "R1" }),
      { model: platform, note: "modelo declarado" });
  }

  assert.deepEqual(chassisIdentity({ ...device, platform: "Cisco IOS" }, { hostname: "ACCESS-01" }),
    { model: "Modelo não confirmado", note: "" });
});
