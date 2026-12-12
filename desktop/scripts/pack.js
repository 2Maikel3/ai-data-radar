"use strict";
// Builds "AI & Data Radar.app" into desktop/dist and records which project folder it launches.
const path = require("node:path");
const fs = require("node:fs");
const { packager } = require("@electron/packager");

(async () => {
  const root = path.resolve(__dirname, "..", "..");
  const [appPath] = await packager({
    dir: path.resolve(__dirname, ".."),
    out: path.resolve(__dirname, "..", "dist"),
    name: "AI & Data Radar",
    platform: "darwin",
    arch: process.arch === "x64" ? "x64" : "arm64",
    overwrite: true,
    prune: true,
    ignore: [/^\/dist/, /^\/scripts/, /^\/test/],
  });
  const resources = path.join(appPath, "AI & Data Radar.app", "Contents", "Resources");
  fs.writeFileSync(path.join(resources, "radar-home.txt"), root);
  console.log(`Listo: ${path.join(appPath, "AI & Data Radar.app")} (abre el proyecto en ${root})`);
})();
