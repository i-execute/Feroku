const test = require("node:test");
const assert = require("node:assert/strict");
const { resolveRelease, version } = require("./version");
const config = require("./version.json");
const auto = { autoUpdate: true, release: "3.0.0" };

test("stable release with either tag format", () => {
  for (const tag of ["v3.1.0", "3.1.0"]) assert.equal(resolveRelease(auto, tag), "3.1.0");
});

test("offline generation and pinned releases", () => {
  assert.equal(resolveRelease(auto), auto.release);
  assert.equal(resolveRelease({ ...auto, autoUpdate: false }, "3.1.0"), auto.release);
});

test("invalid responses never replace the release", () => {
  for (const tag of ["", null, "3.1.0-rc1", "unknown"]) assert.throws(() => resolveRelease(auto, tag));
});

test("release in both generated headers matches configuration and optional API tag", () => {
  assert.equal(version, "v" + resolveRelease(config, process.env.RELEASE_TAG));
  for (const theme of ["light", "dark"]) {
    const svg = require("node:fs").readFileSync(__dirname + "/../Storage/Readme/feroku-hero-" + theme + ".svg", "utf8");
    assert.ok(svg.includes(">" + version + "</text>"));
  }
});
