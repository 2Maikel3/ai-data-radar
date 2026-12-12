"use strict";
const { app, BrowserWindow, Menu, shell, dialog } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const { isPortOpen, httpOk, waitFor, plan } = require("./launcher");

const children = []; // only processes this app started; the rest are never touched

function projectRoot() {
  if (process.env.RADAR_HOME) return process.env.RADAR_HOME;
  const bundled = path.join(process.resourcesPath || "", "radar-home.txt");
  if (fs.existsSync(bundled)) return fs.readFileSync(bundled, "utf8").trim();
  return path.resolve(__dirname, "..");
}

function start(step) {
  const child = spawn(step.command, step.args, {
    cwd: step.cwd,
    env: { ...process.env, PATH: `${process.env.PATH}:/opt/homebrew/bin:/usr/local/bin:${path.dirname(process.execPath)}` },
    stdio: "ignore",
  });
  children.push(child);
  return child;
}

async function ensureStack(root) {
  for (const step of plan(root)) {
    if (await isPortOpen(step.port)) continue; // already running (e.g. started from a terminal)
    if (step.name === "web" && !fs.existsSync(path.join(root, "web", ".next"))) {
      throw new Error("El panel no está compilado. Ejecuta una vez: cd web && npm run build");
    }
    start(step);
    const ok = await waitFor(() => httpOk(step.health));
    if (!ok) throw new Error(`No arrancó ${step.name} en el puerto ${step.port}`);
  }
}

function stopChildren() {
  for (const child of children.splice(0)) {
    try {
      child.kill("SIGTERM");
    } catch {
      /* already gone */
    }
  }
}

async function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 420,
    title: "AI & Data Radar",
    backgroundColor: "#fafaf9",
    webPreferences: { contextIsolation: true, sandbox: true },
  });
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url) && !url.startsWith("http://127.0.0.1:3000")) {
      shell.openExternal(url); // links to papers and posts open in the real browser
    }
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (event, url) => {
    if (!url.startsWith("http://127.0.0.1:3000")) {
      event.preventDefault();
      if (/^https?:\/\//.test(url)) shell.openExternal(url);
    }
  });
  await win.loadURL("http://127.0.0.1:3000");
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    const [win] = BrowserWindow.getAllWindows();
    if (win) {
      if (win.isMinimized()) win.restore();
      win.focus();
    }
  });

  app.whenReady().then(async () => {
    Menu.setApplicationMenu(
      Menu.buildFromTemplate([
        { role: "appMenu" },
        { role: "editMenu" },
        { role: "viewMenu" },
        { role: "windowMenu" },
      ]),
    );
    try {
      await ensureStack(projectRoot());
      await createWindow();
    } catch (error) {
      dialog.showErrorBox("AI & Data Radar", String(error.message || error));
      app.quit();
    }
  });

  app.on("window-all-closed", () => app.quit());
  app.on("before-quit", stopChildren);
  app.on("activate", async () => {
    if (BrowserWindow.getAllWindows().length === 0 && (await isPortOpen(3000))) await createWindow();
  });
}
