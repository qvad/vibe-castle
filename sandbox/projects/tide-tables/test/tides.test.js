const test = require("node:test");
const assert = require("node:assert");
const { nextHighWater, PERIOD } = require("../tides.js");

test("the next high water is one period later", () => {
  assert.strictEqual(nextHighWater(0, 10), PERIOD);
});
