/** Check that uploadCaptureMedia sends the full signed upload contract before completion. */

import { afterEach, describe, expect, it, vi } from "vitest";

import { uploadCaptureMedia } from "@/fieldCaptureCaptureApi";

// The real transport loads the browser auth client, which needs `window`.
const transport = vi.hoisted(() => ({ fieldCaptureJson: vi.fn() }));
vi.mock("@/fieldCaptureTransport", () => transport);

const SIGNED_URL = "https://s3-west.nrp-nautilus.io/signed";

afterEach(() => {
  vi.unstubAllGlobals();
  transport.fieldCaptureJson.mockReset();
});

describe("uploadCaptureMedia", () => {
  it("forwards the server's upload headers to the known S3 host", async () => {
    const headers = {
      "Content-Type": "image/png",
      "x-amz-meta-field-capture-owner": "owner",
      "x-amz-meta-field-capture-media": "media",
    };
    const calls: string[] = [];
    transport.fieldCaptureJson.mockImplementation(
      async (path: string, body: { session_id?: string }) => {
        calls.push(path);
        if (path === "/media/presign") {
          expect(body.session_id).toBeUndefined();
          return { media_id: "media", upload_url: SIGNED_URL, upload_headers: headers };
        }
      },
    );
    vi.stubGlobal(
      "fetch",
      async (url: string, options: { body: Blob; headers: unknown; method: string }) => {
        expect(url).toBe(SIGNED_URL);
        expect(options.headers).toStrictEqual(headers);
        expect(options.method).toBe("PUT");
        expect(await options.body.text()).toBe("image");
        calls.push("PUT");
        return { ok: true };
      },
    );

    await uploadCaptureMedia({
      blob: new Blob(["image"], { type: "image/png" }),
      eventId: "event",
      filename: "photo.png",
      mediaKind: "photo",
    });
    expect(calls).toStrictEqual(["/media/presign", "PUT", "/media/media/complete"]);
  });
});
