/**
 * Records which sources produced `dist/`, so a stale build cannot be deployed.
 *
 * The studio is built locally and committed (Render's Python runtime has no
 * Node). That makes one mistake very easy and very confusing: change a
 * component, commit, deploy, and watch production serve the old interface with
 * no error anywhere. This writes a fingerprint of the sources next to the
 * build; `backend/scripts/check_frontend_stamp.py` recomputes it during the
 * Render build and fails if they disagree.
 *
 * Runs automatically as part of `npm run build`.
 */

import { createHash } from "node:crypto";
import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const FRONTEND = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const NUL = Buffer.from([0]);

/** Everything that can change what `vite build` emits. */
const ROOTS = ["src", "index.html", "vite.config.ts", "package.json", "tsconfig.app.json"];

function collect(target, found = []) {
  const absolute = join(FRONTEND, target);
  let info;
  try {
    info = statSync(absolute);
  } catch {
    return found; // optional file
  }
  if (info.isDirectory()) {
    for (const entry of readdirSync(absolute).sort()) {
      collect(join(target, entry), found);
    }
  } else {
    found.push(target);
  }
  return found;
}

export function fingerprint() {
  const files = ROOTS.flatMap((root) => collect(root)).sort();
  const hash = createHash("sha256");
  for (const file of files) {
    // Hash bytes, not decoded text: `src/` holds image assets, which decode
    // lossily here and not at all in Python -- the two sides would disagree.
    // CRLF is normalised because the repository stores LF while a Windows
    // working tree has CRLF.
    const raw = readFileSync(join(FRONTEND, file));
    const bytes = Buffer.from(raw.toString("latin1").split("\r\n").join("\n"), "latin1");
    hash.update(Buffer.from(file.split("\\").join("/"), "utf8"));
    hash.update(NUL);
    hash.update(bytes);
    hash.update(NUL);
  }
  return { digest: hash.digest("hex"), count: files.length };
}

const { digest, count } = fingerprint();
writeFileSync(
  join(FRONTEND, "dist", ".buildstamp"),
  `${digest}\n${count} source files\n`,
  "utf8",
);
console.log(`stamped dist/.buildstamp  ${digest.slice(0, 12)}…  (${count} files)`);
