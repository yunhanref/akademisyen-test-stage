// Sunucuyu ve arayüzü birlikte başlatır. Biri kapanırsa diğerini de kapatır.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { connect } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const python = join(
  root,
  "backend/.venv",
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
);
const vite = join(root, "frontend/node_modules/vite/bin/vite.js");

for (const path of [python, vite]) {
  if (!existsSync(path)) {
    console.error(
      `Bulunamadı: ${path}\nÖnce kurulumu yapın:\n` +
        "  python -m venv backend/.venv\n" +
        "  backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt\n" +
        "  npm ci --prefix frontend",
    );
    process.exit(1);
  }
}

function isPortInUse(port) {
  return new Promise((resolve) => {
    const socket = connect({ host: "127.0.0.1", port });
    socket.once("connect", () => {
      socket.destroy();
      resolve(true);
    });
    socket.once("error", () => resolve(false));
  });
}

async function isAppRunning() {
  try {
    const response = await fetch("http://127.0.0.1:5173/api/status", {
      signal: AbortSignal.timeout(3000),
    });
    return response.ok && "ai_configured" in (await response.json());
  } catch {
    return false;
  }
}

const busyPorts = [];
for (const port of [8000, 5173]) if (await isPortInUse(port)) busyPorts.push(port);

if (busyPorts.length > 0) {
  if (await isAppRunning()) {
    console.log("Uygulama zaten çalışıyor: http://localhost:5173");
    process.exit(0);
  }
  console.error(
    `Kullanımda olan port: ${busyPorts.join(", ")}\n` +
      "Bu portu kullanan programı kapatıp yeniden deneyin.",
  );
  process.exit(1);
}

const children = [
  // Alfada kimlik doğrulama olmadığı için sunucu yalnızca bu bilgisayardan erişilebilir.
  spawn(python, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"], {
    cwd: join(root, "backend"),
    stdio: "inherit",
  }),
  spawn(process.execPath, [vite], { cwd: join(root, "frontend"), stdio: "inherit" }),
];

let stopping = false;
function stop(code) {
  if (stopping) return;
  stopping = true;
  for (const child of children) child.kill();
  process.exitCode = code;
}

for (const child of children) child.on("exit", (code) => stop(code ?? 0));
process.on("SIGINT", () => stop(0));
process.on("SIGTERM", () => stop(0));
