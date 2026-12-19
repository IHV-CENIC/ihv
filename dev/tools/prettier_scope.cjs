// Print how Prettier treats each tracked file when it reads only `.prettierignore`.
//
// Usage: node dev/tools/prettier_scope.cjs LIST_FILE
// Run it from the top folder of a checkout. LIST_FILE holds paths separated by NUL bytes.
// Each output line is "<state>\t<path>": "checked", "ignored", or "noparser". "ignored"
// means `.prettierignore` skips a file that Prettier can format. The Prettier package comes
// from the IHV checkout, so each repository is checked with the same version.
const fs = require("node:fs");
const path = require("node:path");

const prettier = require(
  require.resolve("prettier", { paths: [path.join(__dirname, "../..")] }),
);
const ignorePath = path.join(process.cwd(), ".prettierignore");

async function main() {
  const files = fs.readFileSync(process.argv[2], "utf8").split("\0").filter(Boolean);
  const lines = [];
  for (const file of files) {
    const plain = await prettier.getFileInfo(file, { ignorePath: [] });
    if (!plain.inferredParser) {
      lines.push(`noparser\t${file}`);
      continue;
    }
    const info = await prettier.getFileInfo(file, { ignorePath: [ignorePath] });
    lines.push(`${info.ignored ? "ignored" : "checked"}\t${file}`);
  }
  // process.stdout waits for a full pipe. fs.writeSync would stop at the pipe buffer.
  process.stdout.write(lines.length ? `${lines.join("\n")}\n` : "");
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
