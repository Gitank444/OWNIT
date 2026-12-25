// Starts OwnIt with an empty database for the browser tests.
import { spawn } from "node:child_process";
import { rmSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "../..");
const data = resolve(import.meta.dirname, "..", process.env.OWNIT_DATA_DIR);
rmSync(data, { recursive: true, force: true });
const python = resolve(root, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const child = spawn(python, ["-m", "ownit", "--no-browser"], {
  stdio: "inherit", env: { ...process.env, PYTHONPATH: resolve(root, "backend"), OWNIT_DATA_DIR: data },
});
child.on("exit", (code) => process.exit(code ?? 0));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill());
