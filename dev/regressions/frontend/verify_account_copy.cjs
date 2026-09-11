/** Compare account-card markup across all modes and submission states. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { execFileSync } = require("node:child_process");

const frontendRequire = createRequire(path.resolve("map/frontend/package.json"));
const { build } = frontendRequire("rolldown");
const React = frontendRequire("react");
const { renderToStaticMarkup } = frontendRequire("react-dom/server");
const sourcePath = "map/frontend/src/components/FieldCaptureAccountCard.tsx";
const baseline = fs.readFileSync("tmp/account-copy-baseline.txt", "utf8").trim();
const original = execFileSync("git", ["show", `${baseline}:${sourcePath}`], {
  encoding: "utf8",
});
let accountState;
const element =
  (tag) =>
  ({ children, ...props }) =>
    React.createElement(tag, props, children);

async function load(source) {
  const result = await build({
    input: "account-copy.tsx",
    external: (id) => id !== "account-copy.tsx",
    plugins: [
      {
        name: "account-copy-source",
        resolveId: (id) => (id === "account-copy.tsx" ? id : null),
        load: (id) => (id === "account-copy.tsx" ? source : null),
      },
    ],
    transform: { jsx: "react-jsx" },
    output: { format: "cjs" },
    write: false,
  });
  const output = result.output[0].code;
  const module = { exports: {} };
  const requireDependency = (name) => {
    if (name === "@/components/ui/button") return { Button: element("button") };
    if (name === "@/components/ui/card")
      return {
        Card: element("section"),
        CardContent: element("div"),
        CardHeader: element("header"),
        CardTitle: element("h2"),
        CardDescription: element("p"),
      };
    if (name === "../hooks/useFieldCaptureAccount")
      return { useFieldCaptureAccount: () => accountState };
    return frontendRequire(name);
  };
  new Function("require", "module", "exports", output)(
    requireDependency,
    module,
    module.exports,
  );
  return module.exports.FieldCaptureAccountCard;
}

async function main() {
  const before = await load(original);
  const after = await load(fs.readFileSync(sourcePath, "utf8"));
  for (const accountMode of ["sign-in", "sign-up", "recover", "reset", "verify-email"]) {
    for (const isSubmittingAccount of [false, true]) {
      accountState = {
        accountMode,
        isSubmittingAccount,
        email: "user@example.test",
        name: "Test user",
        password: "example-password",
        passwordConfirmation: "example-password",
        actionError: "Existing error",
        actionMessage: "Existing message",
      };
      for (const name of [
        "setEmail",
        "setName",
        "setPassword",
        "setPasswordConfirmation",
        "signInWithCilogon",
        "submitAccount",
        "switchAccountMode",
      ]) {
        accountState[name] = () => {};
      }
      const render = (component) =>
        renderToStaticMarkup(
          React.createElement(component, { onAuthenticated: async () => {} }),
        );
      assert.equal(
        render(after),
        render(before),
        `${accountMode}, submitting=${isSubmittingAccount}`,
      );
    }
  }
  console.log(
    "All 10 account mode/submission combinations render identical markup with mocked account state and UI primitives.",
  );
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
