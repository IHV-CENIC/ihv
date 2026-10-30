import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { once } from "node:events";
import { createServer } from "node:net";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import test from "node:test";

const databaseUrl = process.env.IHV_AUTH_MIGRATION_TEST_DATABASE_URL;
test(
  "real broker flows after fresh and legacy schema migrations",
  { skip: !databaseUrl },
  async (t) => {
    const url = new URL(databaseUrl);
    assert.ok(["127.0.0.1", "localhost"].includes(url.hostname));
    assert.ok(url.pathname.startsWith("/ihv_auth_migration_control"));
    const sourceRoot = resolve(process.env.IHV_AUTH_TEST_SOURCE_ROOT || "src");
    const require = createRequire(`${sourceRoot}/../package.json`);
    const { createLocalJWKSet, jwtVerify } = await import(require.resolve("jose"));
    const messages = [];
    const sockets = new Set();
    const smtp = createServer((socket) => {
      sockets.add(socket);
      socket.on("close", () => sockets.delete(socket));
      socket.setEncoding("utf8");
      socket.setTimeout(5000, () => socket.destroy());
      socket.write("220 localhost ESMTP synthetic-control\r\n");
      let buffer = "";
      let data = null;
      socket.on("data", (chunk) => {
        buffer += chunk;
        while (buffer.includes("\r\n")) {
          const end = buffer.indexOf("\r\n");
          const line = buffer.slice(0, end);
          buffer = buffer.slice(end + 2);
          if (data !== null) {
            if (line === ".") {
              messages.push(data.join("\r\n"));
              data = null;
              socket.write("250 queued\r\n");
            } else data.push(line);
          } else if (line.startsWith("EHLO"))
            socket.write("250-localhost\r\n250 AUTH PLAIN\r\n");
          else if (line.startsWith("AUTH PLAIN")) socket.write("235 authenticated\r\n");
          else if (line.startsWith("MAIL FROM:")) socket.write("250 sender\r\n");
          else if (line.startsWith("RCPT TO:")) {
            assert.match(line, /@invalid\.example>$/);
            socket.write("250 recipient\r\n");
          } else if (line === "DATA") {
            data = [];
            socket.write("354 data\r\n");
          } else if (line === "QUIT") socket.end("221 goodbye\r\n");
          else socket.write("500 unsupported\r\n");
        }
      });
    });
    t.after(async () => {
      for (const socket of sockets) socket.destroy();
      await new Promise((done) => smtp.close(done));
    });
    smtp.listen(0, "127.0.0.1");
    await once(smtp, "listening");
    Object.assign(process.env, {
      BETTER_AUTH_URL: "https://control.invalid",
      BETTER_AUTH_SECRET: "synthetic-control-secret-that-is-not-a-credential",
      BETTER_AUTH_CILOGON_CLIENT_ID: "synthetic-control",
      BETTER_AUTH_CILOGON_CLIENT_SECRET: "synthetic-control",
      BETTER_AUTH_EMAIL_FROM: "IHV Control <sender@invalid.example>",
      BETTER_AUTH_SMTP_HOST: "127.0.0.1",
      BETTER_AUTH_SMTP_PORT: String(smtp.address().port),
      BETTER_AUTH_SMTP_SECURE: "false",
      BETTER_AUTH_SMTP_USER: "synthetic-control",
      BETTER_AUTH_SMTP_PASSWORD: "synthetic-control",
      POSTGRES_DB: url.pathname.slice(1),
      POSTGRES_HOST: url.hostname,
      POSTGRES_USER: decodeURIComponent(url.username),
      POSTGRES_PASSWORD: decodeURIComponent(url.password),
      PGPORT: url.port || "5432",
    });
    const { pool } = await import(pathToFileURL(`${sourceRoot}/config.js`).href);
    t.after(async () => {
      await pool.end();
    });
    const migrate = () => {
      const result = spawnSync(process.execPath, [`${sourceRoot}/migrate.js`], {
        encoding: "utf8",
        timeout: 45000,
      });
      assert.equal(result.status, 0, result.stderr || result.stdout);
      assert.doesNotMatch(result.stderr, /error|warn/i);
    };
    let auth;
    let clientIp = "198.51.100.1";
    const request = (path, body, cookie) =>
      auth.handler(
        new Request(`https://control.invalid/api/auth/${path}`, {
          method: body ? "POST" : "GET",
          headers: {
            origin: "https://control.invalid",
            "x-forwarded-for": `${clientIp}, 10.0.0.10`,
            ...(body ? { "content-type": "application/json" } : {}),
            ...(cookie ? { cookie } : {}),
          },
          ...(body ? { body: JSON.stringify(body) } : {}),
        }),
      );
    const signup = async (email) => {
      const sent = messages.length;
      const response = await request("sign-up/email", {
        email,
        password: "synthetic-password-123",
        name: "Control",
      });
      assert.equal(response.status, 200, await response.text());
      assert.equal(messages.length, sent + 1);
      const message = messages.at(-1).replace(/=\r\n/g, "").replace(/=3D/g, "=");
      const link = message.match(
        /https:\/\/control\.invalid\/api\/auth\/verify-email\?[^\s"<>]+/,
      )?.[0];
      assert.ok(link, "Verification mail must contain a same-origin action URL");
      const verified = await auth.handler(
        new Request(link.replace(/&amp;/g, "&"), {
          headers: { "x-forwarded-for": `${clientIp}, 10.0.0.10` },
        }),
      );
      assert.ok([200, 302].includes(verified.status));
      assert.equal(
        (await pool.query('select "emailVerified" from auth."user" where email=$1', [email]))
          .rows[0].emailVerified,
        true,
      );
    };
    const signin = async (email) => {
      const response = await request("sign-in/email", {
        email,
        password: "synthetic-password-123",
      });
      assert.equal(response.status, 200, await response.text());
      const cookie = response.headers
        .getSetCookie()
        .map((value) => value.split(";")[0])
        .join("; ");
      assert.ok(cookie);
      const session = await request("get-session", null, cookie);
      assert.equal(session.status, 200);
      const user = (await session.json()).user;
      assert.equal(user.email, email);
      const tokenResponse = await request("token", null, cookie);
      assert.equal(tokenResponse.status, 200);
      const { token } = await tokenResponse.json();
      const jwksResponse = await request("jwks");
      assert.equal(jwksResponse.status, 200);
      const jwks = await jwksResponse.json();
      assert.ok(jwks.keys.length);
      assert.ok(jwks.keys.every((key) => !("d" in key)));
      const { payload } = await jwtVerify(token, createLocalJWKSet(jwks), {
        algorithms: ["EdDSA"],
        audience: "field-capture-api",
        issuer: "https://control.invalid",
      });
      assert.equal(payload.sub, user.id);
      assert.equal(payload.email, email);
    };

    for (const legacy of [false, true]) {
      clientIp = legacy ? "198.51.100.2" : "198.51.100.1";
      await t.test(
        legacy
          ? "legacy account survives migration and new signup"
          : "fresh schema supports verified signup and session",
        async () => {
          await pool.query("drop schema if exists auth cascade; create schema auth");
          migrate();
          auth ||= (await import(pathToFileURL(`${sourceRoot}/auth.js`).href)).auth;
          await signup("existing@invalid.example");
          if (legacy) {
            await pool.query(`alter table auth.account add column issuer text;
          update auth.account set issuer='local:credential';
          alter table auth.account alter column issuer set not null;
          drop index auth."account_providerId_accountId_uidx";
          create unique index "account_issuer_accountId_uidx" on auth.account (issuer,"accountId")`);
          }
          const before = (await pool.query("select * from auth.account order by id")).rows;
          migrate();
          assert.deepEqual(
            (await pool.query("select * from auth.account order by id")).rows,
            before,
          );
          await signin("existing@invalid.example");
          await signup("new@invalid.example");
          await signin("new@invalid.example");
          migrate();
          await signin("existing@invalid.example");
          assert.equal(
            (await pool.query("select count(*)::int as count from auth.account")).rows[0]
              .count,
            2,
          );
        },
      );
    }
  },
);
