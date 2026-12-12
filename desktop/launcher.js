"use strict";
// Pure helpers (no Electron) so they can be unit-tested with `node --test`.
const net = require("node:net");
const http = require("node:http");
const path = require("node:path");

function isPortOpen(port, host = "127.0.0.1", timeoutMs = 400) {
  return new Promise((resolve) => {
    const socket = net.connect({ port, host });
    const done = (value) => {
      socket.destroy();
      resolve(value);
    };
    socket.setTimeout(timeoutMs, () => done(false));
    socket.once("connect", () => done(true));
    socket.once("error", () => done(false));
  });
}

function httpOk(url, timeoutMs = 1500) {
  return new Promise((resolve) => {
    const request = http.get(url, { timeout: timeoutMs }, (response) => {
      response.resume();
      resolve(response.statusCode >= 200 && response.statusCode < 400);
    });
    request.on("timeout", () => {
      request.destroy();
      resolve(false);
    });
    request.on("error", () => resolve(false));
  });
}

async function waitFor(check, { tries = 120, delayMs = 500 } = {}) {
  for (let i = 0; i < tries; i += 1) {
    if (await check()) return true;
    await new Promise((r) => setTimeout(r, delayMs));
  }
  return false;
}

/** Commands to start the stack from the project root; each only if its port is free. */
function plan(root, { apiPort = 8000, webPort = 3000 } = {}) {
  return [
    {
      name: "api",
      port: apiPort,
      health: `http://127.0.0.1:${apiPort}/health`,
      command: path.join(root, ".venv", "bin", "uvicorn"),
      args: ["backend.app.main:app", "--host", "127.0.0.1", "--port", String(apiPort)],
      cwd: root,
    },
    {
      name: "web",
      port: webPort,
      health: `http://127.0.0.1:${webPort}/`,
      command: "npm",
      args: ["run", "start", "--", "--port", String(webPort)],
      cwd: path.join(root, "web"),
    },
  ];
}

module.exports = { isPortOpen, httpOk, waitFor, plan };
