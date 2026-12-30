// 割引の計算を fast-check で調べる（第5章の例）
import assert from "node:assert";
import { test } from "node:test";
import * as fc from "fast-check";

function pay(total, coupon) {
  return Math.max(0, total - Math.floor(total / 10) - coupon);
}

test("example", () => {
  assert.strictEqual(pay(3000, 500), 2200);
});

test("never negative", async () => {
  await fc.assert(
    fc.property(
      fc.integer({ min: 0, max: 100000 }),
      fc.integer({ min: 0, max: 1000 }),
      (total, coupon) => pay(total, coupon) >= 0,
    ),
  );
});
