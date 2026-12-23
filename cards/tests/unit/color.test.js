import assert from "node:assert/strict";
import { test } from "node:test";
import { contrastRatio, ensureContrast } from "../../shared/color.js";

test("contrast ratio", () => {
  assert.equal(Math.round(contrastRatio("#000000", "#ffffff")), 21);
  assert.equal(contrastRatio("#777777", "#777777"), 1);
});

test("ensureContrast keeps good colours and fixes weak ones", () => {
  assert.equal(ensureContrast("#1f3a5f", "#fffdf8"), "#1f3a5f");
  for (const weak of ["#f2a900", "#e8a33d", "#ffff00"]) {
    const fixed = ensureContrast(weak, "#fffdf8");
    assert.ok(contrastRatio(fixed, "#fffdf8") >= 4.5, `${weak} → ${fixed}`);
  }
  const onDark = ensureContrast("#1f2937", "#111827");
  assert.ok(contrastRatio(onDark, "#111827") >= 4.5);
});
