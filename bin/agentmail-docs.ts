import { spawnSync } from "child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "fs";
import { tmpdir } from "os";
import { dirname, join } from "path";
import { fileURLToPath } from "url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const instances = [
  "https://agentmail-production.docs.buildwithfern.com",
  "https://agentmail-production.docs.buildwithfern.com/docs",
] as const;

// Docs and SDKs share a schema. Only filter the disposable docs inputs, including
// the OpenAPI copy used by the CLI workspace. Fail if the schema shape changes.
function omitPermission(file: string, property: string) {
  const source = readFileSync(file, "utf8");
  const filtered = source.replace(property, "");
  if (source === filtered || filtered.includes("agent_armor_release")) {
    throw new Error(`Check the SDK-only permission in ${file}`);
  }
  writeFileSync(file, filtered);
}

const [, , cmd, ...rest] = process.argv;
if (cmd !== "publish" && cmd !== "preview") {
  console.error("usage: agentmail-docs preview|publish");
  process.exit(1);
}

const stage = mkdtempSync(join(tmpdir(), "agentmail-docs-"));
try {
  const fernDir = join(stage, "fern");
  cpSync(join(root, "fern"), fernDir, { recursive: true });
  cpSync(join(root, "openapi"), join(stage, "openapi"), { recursive: true });
  omitPermission(
    join(fernDir, "apis/api/definition/api-keys.yml"),
    "      agent_armor_release: optional<boolean>\n",
  );
  omitPermission(
    join(stage, "openapi/openapi.yml"),
    "        agent_armor_release:\n          type: boolean\n          nullable: true\n",
  );

  const preview = cmd === "preview";
  for (const url of preview ? [instances[0]] : instances) {
    const args = [
      "generate",
      "--docs",
      ...(preview ? ["--preview"] : []),
      "--instance",
      url,
      ...rest,
    ];
    const r = spawnSync("fern", args, {
      cwd: fernDir,
      stdio: "inherit",
      shell: process.platform === "win32",
    });
    if (r.error) throw r.error;
    if (r.status !== 0) {
      process.exitCode = r.status ?? 1;
      break;
    }
  }
} finally {
  rmSync(stage, { recursive: true, force: true });
}
