import nodemailer from "nodemailer";

import { config } from "./config.js";
import { brokerActionUrl } from "./email_url.js";

const transport = nodemailer.createTransport({
  auth: {
    pass: config.smtp.password,
    user: config.smtp.user,
  },
  host: config.smtp.host,
  port: config.smtp.port,
  secure: config.smtp.secure,
  tls: {
    minVersion: "TLSv1.2",
  },
});

async function sendActionEmail({ actionLabel, subject, to, url }) {
  const actionUrl = brokerActionUrl(url, config.baseURL);
  await transport.sendMail({
    from: config.smtp.from,
    html: `<p>IHV field workspace</p><p><a href="${actionUrl}">${actionLabel}</a></p><p>If you did not request this, you can safely ignore this message.</p>`,
    subject,
    text: `IHV field workspace\n\n${actionLabel}: ${actionUrl}\n\nIf you did not request this, you can safely ignore this message.`,
    to,
  });
}

export function sendPasswordResetEmail({ user, url }) {
  return sendActionEmail({
    actionLabel: "Set a new field-workspace password",
    subject: "Reset your IHV field-workspace password",
    to: user.email,
    url,
  });
}

export function sendVerificationEmail({ user, url }) {
  return sendActionEmail({
    actionLabel: "Verify your IHV field-workspace email",
    subject: "Verify your IHV field-workspace email",
    to: user.email,
    url,
  });
}

export function verifyTransactionalEmailTransport() {
  return transport.verify();
}
