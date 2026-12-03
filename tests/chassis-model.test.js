const assert = require("node:assert/strict");
const test = require("node:test");

test("a plaqueta exibe o modelo observado, o perfil explícito ou a falta de identificação", async () => {
  const { chassisIdentity } = await import("../campus/static/scene.js");
  const device = { name: "ACCESS-01", role: "access", platform: "Cisco IOL L2" };
  assert.deepEqual(chassisIdentity(device, { model_observed: "LAB-24T" }),
    { model: "LAB-24T", note: "modelo observado" });

  const pending = {...device,profile:"cisco-ios",enrollment:"unavailable"};
  assert.deepEqual(chassisIdentity(pending, {model_observed:"MODELO EM CACHE"}),
    {model:"Cisco IOL L2", note:"modelo previsto", image:"Imagem não verificada"});
  assert.deepEqual(chassisIdentity({...pending,enrollment:"enrolled"}, null),
    {model:"Cisco IOL L2", note:"modelo previsto", image:"Imagem não verificada"});
  assert.deepEqual(chassisIdentity({...pending,enrollment:"enrolled"}, {model_observed:"LAB-24T",evidence_type:"cisco_ios",version:"Cisco IOS versão de teste"}),
    {model:"LAB-24T",note:"modelo observado"});
  for (const platform of ["Cisco IOL L2", "Cisco IOL L3", "Cisco IOL"]) {
    assert.deepEqual(chassisIdentity({ ...device, platform }, { hostname: "R1" }),
      { model: platform, note: "modelo declarado" });
  }

  assert.deepEqual(chassisIdentity({ ...device, platform: "Cisco IOS" }, { hostname: "ACCESS-01" }),
    { model: "Modelo não confirmado", note: "" });
});
