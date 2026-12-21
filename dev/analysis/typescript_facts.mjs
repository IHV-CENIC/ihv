/**
 * Print the declarations, imports, exports, and name uses of TypeScript files as JSON.
 *
 * Usage: node dev/analysis/typescript_facts.mjs <root> < files.json
 *
 * Standard input holds a JSON list of file paths relative to <root>. Standard output holds a
 * JSON list with one record for each file, in the same order. `dev/analysis/typescript_symbols.py`
 * runs this script and resolves the facts to symbol IDs. The parser is the TypeScript parser
 * that Prettier bundles, so the script needs only the `node_modules` of this repository.
 *
 * A record holds the file, the JSDoc of the module, the hash of the module code, and these lists:
 * - declarations: each top-level function, class, variable, type, interface, and enum, with
 *   its name, kind, lines, first line, JSDoc, and code hash
 * - imports: the local name, the imported name (`default`, `*`, or a name), and the source
 * - exports: the exported name with its local name, or with its source and imported name
 * - uses: each name that the code of a declaration or of the module uses, with the member
 *   name after it, such as `math.double`, and the kind `call` or `read`
 * - dynamic: each `import("./x")` with a literal source
 * A file that does not parse has an `error` and no lists.
 */

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import path from "node:path";
import { parsers } from "prettier/plugins/typescript";

const SKIPPED_KEYS = new Set(["loc", "range", "parent", "comments", "tokens"]);
const FUNCTIONS = new Set([
  "FunctionDeclaration",
  "FunctionExpression",
  "ArrowFunctionExpression",
  "TSDeclareFunction",
  "TSEmptyBodyFunctionExpression",
]);
// Function types: their parameter names name nothing outside the type.
const FUNCTION_TYPES = new Set([
  "TSFunctionType",
  "TSConstructorType",
  "TSMethodSignature",
  "TSCallSignatureDeclaration",
  "TSConstructSignatureDeclaration",
  "TSIndexSignature",
]);
const TYPES = new Set([
  "TSTypeAliasDeclaration",
  "TSInterfaceDeclaration",
  "TSEnumDeclaration",
]);
// A key that names a property, not a variable, unless the property is computed.
const PROPERTY_PARENTS = new Set([
  "Property",
  "PropertyDefinition",
  "MethodDefinition",
  "TSPropertySignature",
  "TSMethodSignature",
  "TSAbstractPropertyDefinition",
  "TSAbstractMethodDefinition",
  "AccessorProperty",
]);

/**
 * Return the hash of a node without its positions, comments, and empty or false fields.
 * The hash also leaves out the source text of literals ("raw"), because the value stays,
 * and the parser notes whose names start with "__".
 */
function codeHash(node) {
  const text = JSON.stringify(node, (key, value) => {
    if (SKIPPED_KEYS.has(key) || key === "raw" || key.startsWith("__")) return undefined;
    if (typeof value === "bigint") return String(value);
    if (value === null || value === false) return undefined;
    if (Array.isArray(value) && value.length === 0) return undefined;
    return value;
  });
  return createHash("sha256").update(text).digest("hex").slice(0, 16);
}

/** Return the text of a JSDoc comment without its stars. */
function jsdocText(comment) {
  return comment.value
    .slice(1)
    .split("\n")
    .map((line) => line.replace(/^\s*\*?\s?/, "").trimEnd())
    .join("\n")
    .trim();
}

/** Return whether a comment is a JSDoc comment. */
function isJsdoc(comment) {
  return comment?.type === "Block" && comment.value.startsWith("*");
}

/**
 * Return the JSDoc that ends right before a position, with only white space between.
 * The JSDoc of the module is not the JSDoc of its first declaration.
 */
function jsdocBefore(text, comments, start, moduleComment) {
  const comment = comments.findLast((item) => item.range[1] <= start);
  if (!isJsdoc(comment) || comment === moduleComment) return "";
  return text.slice(comment.range[1], start).trim() ? "" : jsdocText(comment);
}

/** Yield the child nodes of a node with the key that holds each one. */
function* children(node) {
  for (const [key, value] of Object.entries(node)) {
    if (SKIPPED_KEYS.has(key)) continue;
    if (Array.isArray(value)) {
      for (const item of value) if (item && typeof item.type === "string") yield [key, item];
    } else if (value && typeof value.type === "string") {
      yield [key, value];
    }
  }
}

/** Return whether an identifier in this place names a variable, not a property or a label. */
function namesVariable(parent, key) {
  if (parent.type === "MemberExpression" && key === "property") return parent.computed;
  if (key === "key" && PROPERTY_PARENTS.has(parent.type)) return parent.computed;
  if (key === "label") return false;
  if (parent.type === "TSQualifiedName" && key === "right") return false;
  if (parent.type === "TSEnumMember" && key === "id") return false;
  return true;
}

/** Collect the names that one declaration or the module code uses. */
class UseCollector {
  constructor(uses, dynamic) {
    this.uses = uses;
    this.dynamic = dynamic;
  }

  visit(node, parent, key, caller, binding, outer = null) {
    if (node.type === "Identifier" || node.type === "JSXIdentifier") {
      this.identifier(node, parent, key, caller, binding, outer);
    } else if (node.type === "ImportExpression" && node.source.type === "Literal") {
      this.dynamic.push({ caller, source: node.source.value, line: node.loc.start.line });
    }
    for (const [childKey, child] of children(node)) {
      this.visit(child, node, childKey, caller, this.binds(node, childKey, binding), {
        node: parent,
        key,
      });
    }
  }

  /** Return whether a child names a new variable, as a parameter or a declared name does. */
  binds(node, key, binding) {
    if (key === "typeAnnotation" || key === "returnType" || key === "decorators") return false;
    if (FUNCTIONS.has(node.type)) return key === "params" || key === "id";
    if (FUNCTION_TYPES.has(node.type)) return key === "params" || key === "parameters";
    if (node.type === "VariableDeclarator") return key === "id";
    if (node.type === "CatchClause") return key === "param";
    if (node.type === "ClassDeclaration" || node.type === "ClassExpression")
      return key === "id";
    if (node.type === "TSTypeParameter") return key === "name";
    if (TYPES.has(node.type)) return key === "id";
    if (node.type === "AssignmentPattern") return key === "left" ? binding : false;
    if (node.type === "Property" && binding) return key === "value";
    return binding;
  }

  /** Record one identifier. `outer` holds the parent of `parent` and its key there. */
  identifier(node, parent, key, caller, binding, outer) {
    if (binding || !namesVariable(parent, key)) return;
    if (node.type === "JSXIdentifier") {
      const element = parent.type === "JSXOpeningElement" && key === "name";
      const object = parent.type === "JSXMemberExpression" && key === "object";
      if (!(element || object) || !/^[A-Z]/.test(node.name)) return;
    }
    const member =
      (parent.type === "MemberExpression" && key === "object" && !parent.computed) ||
      (parent.type === "JSXMemberExpression" && key === "object") ||
      (parent.type === "TSQualifiedName" && key === "left")
        ? (parent.property ?? parent.right).name
        : null;
    const calls = (holder, holderKey) =>
      (holder?.type === "CallExpression" || holder?.type === "NewExpression") &&
      holderKey === "callee";
    const call =
      calls(parent, key) ||
      (member !== null && calls(outer?.node, outer?.key)) ||
      (parent.type === "JSXOpeningElement" && key === "name") ||
      (parent.type === "JSXMemberExpression" && key === "object");
    this.uses.push({
      caller,
      name: node.name,
      member,
      kind: call ? "call" : "read",
      line: node.loc.start.line,
    });
  }
}

/** Return the declared items of one top-level statement, each with its name and node. */
function declaredItems(statement) {
  const inner =
    statement.type === "ExportNamedDeclaration" ||
    statement.type === "ExportDefaultDeclaration"
      ? statement.declaration
      : statement;
  if (!inner) return [];
  const isDefault = statement.type === "ExportDefaultDeclaration";
  if (FUNCTIONS.has(inner.type)) {
    return [{ name: inner.id?.name ?? "default", kind: "function", node: inner }];
  }
  if (inner.type === "ClassDeclaration") {
    return [{ name: inner.id?.name ?? "default", kind: "class", node: inner }];
  }
  if (TYPES.has(inner.type)) return [{ name: inner.id.name, kind: "type", node: inner }];
  if (inner.type === "VariableDeclaration") {
    return inner.declarations
      .filter((item) => item.id.type === "Identifier")
      .map((item) => ({
        name: item.id.name,
        kind:
          item.init && FUNCTIONS.has(item.init.type) && item.init.type !== "TSDeclareFunction"
            ? "function"
            : "variable",
        node: item,
      }));
  }
  if (isDefault && inner.type !== "Identifier") {
    return [{ name: "default", kind: "variable", node: inner }];
  }
  return [];
}

/** Return the exports of one top-level statement. */
function exportsOf(statement, declared) {
  const source = statement.source?.value;
  if (statement.type === "ExportAllDeclaration") {
    return [{ exported: statement.exported?.name ?? "*", source }];
  }
  if (statement.type === "ExportDefaultDeclaration") {
    const local =
      statement.declaration.type === "Identifier"
        ? statement.declaration.name
        : (declared[0]?.name ?? "default");
    return [{ exported: "default", local }];
  }
  if (statement.type !== "ExportNamedDeclaration") return [];
  if (statement.declaration)
    return declared.map((item) => ({ exported: item.name, local: item.name }));
  return statement.specifiers.map((specifier) =>
    source === undefined
      ? { exported: specifier.exported.name, local: specifier.local.name }
      : { exported: specifier.exported.name, imported: specifier.local.name, source },
  );
}

/** Return the imports of one import statement. */
function importsOf(statement) {
  const source = statement.source.value;
  const line = statement.loc.start.line;
  if (statement.specifiers.length === 0)
    return [{ local: null, imported: null, source, line }];
  return statement.specifiers.map((specifier) => ({
    local: specifier.local.name,
    imported:
      specifier.type === "ImportDefaultSpecifier"
        ? "default"
        : specifier.type === "ImportNamespaceSpecifier"
          ? "*"
          : specifier.imported.name,
    source,
    line,
  }));
}

/** Return the facts of one file. */
async function fileFacts(root, file) {
  const text = readFileSync(path.join(root, file), "utf8");
  let program;
  try {
    program = await parsers.typescript.parse(text, { filepath: file });
  } catch (error) {
    return { file, error: String(error.message ?? error).split("\n")[0] };
  }
  const comments = program.comments ?? [];
  const lines = text.split("\n");
  // The JSDoc of the module comes first in the file.
  const moduleComment =
    isJsdoc(comments[0]) && !text.slice(0, comments[0].range[0]).trim() ? comments[0] : null;
  const record = {
    file,
    error: null,
    docstring: moduleComment ? jsdocText(moduleComment) : "",
    code_hash: codeHash(program),
    declarations: [],
    imports: [],
    exports: [],
    uses: [],
    dynamic: [],
  };
  const collector = new UseCollector(record.uses, record.dynamic);
  for (const statement of program.body) {
    if (statement.type === "ImportDeclaration") {
      record.imports.push(...importsOf(statement));
      continue;
    }
    const declared = declaredItems(statement);
    record.exports.push(...exportsOf(statement, declared));
    if (statement.source) {
      record.imports.push({
        local: null,
        imported: null,
        source: statement.source.value,
        line: statement.loc.start.line,
      });
    }
    for (const item of declared) {
      const start = statement.loc.start.line;
      record.declarations.push({
        name: item.name,
        kind: item.kind,
        start_line: start,
        end_line: statement.loc.end.line,
        signature: lines[start - 1].trim(),
        docstring: jsdocBefore(text, comments, statement.range[0], moduleComment),
        code_hash: codeHash(item.node),
      });
      collector.visit(item.node, statement, "declaration", item.name, false);
    }
    if (declared.length === 0 && !statement.type.startsWith("Export")) {
      collector.visit(statement, program, "body", "", false);
    }
  }
  return record;
}

const root = process.argv[2];
const files = JSON.parse(readFileSync(0, "utf8"));
const records = [];
for (const file of files) records.push(await fileFacts(root, file));
process.stdout.write(JSON.stringify(records));
