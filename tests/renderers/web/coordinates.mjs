import assert from "node:assert/strict";
import {test} from "node:test";
import {formatCoordinates} from "../../../apps/map-export/src/coordinates.ts";

test("GeoJSON longitude and latitude display in reading order in every quadrant", () => {
  assert.equal(formatCoordinates(-123.4567, 45.125), "45.125° N   123.457° W");
  assert.equal(formatCoordinates(123.4567, 45.125), "45.125° N   123.457° E");
  assert.equal(formatCoordinates(-123.4567, -45.125), "45.125° S   123.457° W");
  assert.equal(formatCoordinates(123.4567, -45.125), "45.125° S   123.457° E");
});

test("zero belongs to neither hemisphere, and rounding preserves a nonzero sign", () => {
  assert.equal(formatCoordinates(0, -0), "0.000°   0.000°");
  assert.equal(formatCoordinates(-0.0001, 0), "0.000°   0.000° W");
  assert.equal(formatCoordinates(-0, -0.0001), "0.000° S   0.000°");
  assert.equal(formatCoordinates(0.0001, 0.0001), "0.000° N   0.000° E");
});
