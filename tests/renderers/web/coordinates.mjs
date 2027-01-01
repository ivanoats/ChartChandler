import assert from "node:assert/strict";
import {test} from "node:test";
import {formatCoordinates, stopPosition} from "../../../apps/map-export/src/coordinates.ts";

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

test("the poles and antimeridian are within WGS84 bounds", () => {
  assert.equal(formatCoordinates(180, 90), "90.000° N   180.000° E");
  assert.equal(formatCoordinates(-180, -90), "90.000° S   180.000° W");
});

test("invalid points have no usable map position and show a neutral label", () => {
  for (const value of [Number.NaN, Infinity, -Infinity, "1", "", null, undefined, true, {}]) {
    for (const pair of [[value, 0], [0, value]]) {
      assert.equal(stopPosition(pair), null);
      assert.equal(formatCoordinates(...pair), "Coordinates unavailable");
    }
  }
  for (const pair of [[-180.0001, 0], [180.0001, 0], [0, -90.0001], [0, 90.0001]]) {
    assert.equal(stopPosition(pair), null);
    assert.equal(formatCoordinates(...pair), "Coordinates unavailable");
  }
  for (const malformed of [undefined, null, "12", [], [12]]) assert.equal(stopPosition(malformed), null);
  assert.deepEqual(stopPosition([12, -34, 15]), [12, -34]);
});
