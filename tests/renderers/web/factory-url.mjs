import assert from "node:assert/strict";
import {test} from "node:test";
import {factoryUrl} from "../../../apps/studio/app/factory.ts";

test("the factory is local even with an explicit server setting", () => {
  delete process.env.CHART_CHANDLER_API_URL;
  assert.equal(factoryUrl("recent"), "http://127.0.0.1:8000/v1/recent");
  for (const origin of ["http://127.0.0.1:9000", "http://localhost", "http://[::1]:8050"]) {
    process.env.CHART_CHANDLER_API_URL = origin + "/";
    assert.equal(factoryUrl("drafts"), origin + "/v1/drafts");
  }
  for (const invalid of ["", "https://localhost", "http://0.0.0.0", "http://127.0.0.1.example.org",
    "http://localhost@remote.invalid", "http://user@127.0.0.1", "http://localhost:0", "http://[::1]:65536",
    "http://localhost/path", "http://localhost?url", "http://localhost#fragment", "http://127.1"]) {
    process.env.CHART_CHANDLER_API_URL = invalid;
    assert.throws(() => factoryUrl("recent"), /loopback/);
  }
});
