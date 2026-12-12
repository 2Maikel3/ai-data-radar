"use strict";
const test = require("node:test");
const assert = require("node:assert");
const net = require("node:net");
const { isPortOpen, waitFor, plan } = require("../launcher");

test("isPortOpen sees a listening port and a closed one", async () => {
  const server = net.createServer().listen(0, "127.0.0.1");
  await new Promise((r) => server.once("listening", r));
  const { port } = server.address();
  assert.equal(await isPortOpen(port), true);
  server.close();
  await new Promise((r) => server.once("close", r));
  assert.equal(await isPortOpen(port), false);
});

test("waitFor gives up after the tries", async () => {
  assert.equal(await waitFor(async () => false, { tries: 2, delayMs: 1 }), false);
  let n = 0;
  assert.equal(await waitFor(async () => ++n === 3, { tries: 5, delayMs: 1 }), true);
});

test("plan starts the API from the project venv and the panel from web/", () => {
  const [api, web] = plan("/x/radar");
  assert.equal(api.command, "/x/radar/.venv/bin/uvicorn");
  assert.deepEqual(api.args.slice(-2), ["--port", "8000"]);
  assert.equal(web.cwd, "/x/radar/web");
});
