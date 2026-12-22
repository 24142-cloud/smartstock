/**
 * pre-commit hook: formats the staged frontend files with the frontend's own Prettier
 * (same version and plugins as `npm run format`). pre-commit runs it from the repository
 * root with the file paths as arguments; it exits 1 when it changed a file, so the commit
 * stops and the reformatted files can be reviewed and staged.
 */
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import * as prettier from "prettier";

const frontendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const ignorePath = path.join(frontendDir, ".prettierignore");

// Paths arrive relative to the repository root; resolve them first, then work from the
// frontend folder so Prettier finds its plugins in frontend/node_modules.
const files = process.argv.slice(2).map((file) => [file, path.resolve(file)]);
process.chdir(frontendDir);

let changed = 0;
for (const [file, absolute] of files) {
  const info = await prettier.getFileInfo(absolute, { ignorePath });
  if (info.ignored || info.inferredParser === null) continue;

  const source = await readFile(absolute, "utf8");
  const options = await prettier.resolveConfig(absolute);
  const formatted = await prettier.format(source, { ...options, filepath: absolute });
  if (formatted !== source) {
    await writeFile(absolute, formatted);
    process.stdout.write(`prettier: reformatted ${file}\n`);
    changed += 1;
  }
}
process.exitCode = changed > 0 ? 1 : 0;
