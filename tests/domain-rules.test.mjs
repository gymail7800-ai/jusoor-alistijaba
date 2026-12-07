import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const html = fs.readFileSync(new URL("../index.html", import.meta.url), "utf8");

function extractFunction(name) {
  const start = html.indexOf(`function ${name}(`);
  assert.notEqual(start, -1, `Missing function ${name} in index.html`);
  const candidates = [
    html.indexOf("\nfunction ", start + 1),
    html.indexOf("\nasync function ", start + 1),
    html.indexOf("\n/*", start + 1),
  ].filter((n) => n !== -1);
  const end = candidates.length ? Math.min(...candidates) : html.length;
  return html.slice(start, end).trim();
}

const feeRate = html.match(/const FEE_RATE\s*=\s*([0-9.]+)\s*;/);
const radius = html.match(/const DUP_RADIUS_M\s*=\s*([0-9.]+)\s*;/);
assert.ok(feeRate, "FEE_RATE constant must exist");
assert.ok(radius, "DUP_RADIUS_M constant must exist");

const context = vm.createContext({ state: { gaps: [] } });
vm.runInContext(
  `const FEE_RATE = ${feeRate[1]};
   const DUP_RADIUS_M = ${radius[1]};
   ${["round2", "norm", "durText", "durHours", "feeOf", "haversine", "checkDuplicate"].map(extractFunction).join("\n")}
   globalThis.rules = { round2, norm, durText, durHours, feeOf, haversine, checkDuplicate };`,
  context
);
const rules = context.rules;

test("رسوم التشغيل والتوثيق تساوي 7% مع التقريب إلى منزلتين", () => {
  assert.equal(rules.feeOf(1000), 70);
  assert.equal(rules.feeOf(19.99), 1.4);
  assert.equal(rules.feeOf(0), 0);
});

test("تقريب المبالغ إلى منزلتين عشريتين", () => {
  assert.equal(rules.round2(12.345), 12.35);
  assert.equal(rules.round2(12.344), 12.34);
});

test("تحويل مدة العروض بين الساعات والأيام", () => {
  assert.equal(rules.durHours({ unit: "h", duration: 6 }), 6);
  assert.equal(rules.durHours({ unit: "d", duration: 2 }), 48);
  assert.equal(rules.durText(3, "d"), "3 أيام");
});

test("تطبيع أسماء المواقع العربية قبل المقارنة", () => {
  assert.equal(rules.norm("  مأرب   الجفينة "), rules.norm("مارب الجفينه"));
});

test("كشف التكرار عند تطابق الموقع ونوع الاحتياج", () => {
  const existing = { id: "gap-1", need: "مياه", governorate: "مأرب", district: "مدينة مأرب", site: "مخيم الجفينة", status: "verified" };
  context.state.gaps = [existing];
  const duplicate = rules.checkDuplicate({ need: "مياه", governorate: "مأرب", district: "مدينة مأرب", site: "مخيم الجفينة" });
  assert.equal(duplicate.g.gapId || duplicate.g.id, "gap-1");
});

test("تجاهل الفجوات المسلّمة عند كشف التكرار", () => {
  context.state.gaps = [{ id: "gap-old", need: "مياه", governorate: "مأرب", district: "مدينة مأرب", site: "مخيم الجفينة", status: "delivered" }];
  assert.equal(rules.checkDuplicate({ need: "مياه", governorate: "مأرب", district: "مدينة مأرب", site: "مخيم الجفينة" }), null);
});

test("كشف التكرار الجغرافي ضمن 300 متر", () => {
  context.state.gaps = [{ id: "gap-gps", need: "مياه", governorate: "مأرب", district: "بعيد", site: "موقع أ", gps: { lat: 15.4298, lng: 45.3127 }, status: "verified" }];
  const near = rules.checkDuplicate({ need: "مياه", governorate: "مأرب", district: "بعيد", site: "موقع ب", gps: { lat: 15.4300, lng: 45.3127 } });
  assert.equal(near.g.id, "gap-gps");
});

test("عدم كشف التكرار خارج نصف القطر", () => {
  context.state.gaps = [{ id: "gap-gps", need: "مياه", governorate: "مأرب", district: "بعيد", site: "موقع أ", gps: { lat: 15.4298, lng: 45.3127 }, status: "verified" }];
  const far = rules.checkDuplicate({ need: "مياه", governorate: "مأرب", district: "بعيد", site: "موقع ب", gps: { lat: 15.4400, lng: 45.3127 } });
  assert.equal(far, null);
});
