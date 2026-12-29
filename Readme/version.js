const fs = require("node:fs");
const config = require("./version.json");

function resolveRelease(settings, tag) {
  const value = settings.autoUpdate && tag !== undefined ? tag : settings.release;
  if (typeof value !== "string" || !/^v?\d+\.\d+\.\d+$/.test(value)) {
    throw new Error("Expected a stable release tag");
  }
  return value.replace(/^v/, "");
}

if (require.main === module && config.autoUpdate) {
  const release = resolveRelease(config, process.argv[2] ?? "");
  if (release !== config.release) {
    fs.writeFileSync(require.resolve("./version.json"), JSON.stringify({ ...config, release }, null, 2) + "\n");
  }
}

module.exports = { resolveRelease, version: "v" + resolveRelease(config) };
