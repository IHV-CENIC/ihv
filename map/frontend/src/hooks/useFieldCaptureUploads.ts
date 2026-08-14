/** Own Field Capture attachment selection, upload, and per-file status state. */

import { useState } from "react";

import { uploadCaptureMedia } from "../fieldCaptureCaptureApi";

type UploadStatus = "pending" | "uploading" | "queued" | "failed";
type UploadItem = { file: File; message: string; status: UploadStatus };

function mediaKind(file: File) {
  if (file.type.startsWith("image/")) return "photo";
  if (file.type.startsWith("audio/")) return "audio";
  if (file.type.startsWith("video/")) return "video";
  return null;
}

/** Track selected attachments and send supported media through the signed-upload owner. */
export function useFieldCaptureUploads(sessionId: string | null) {
  const [files, setFiles] = useState<UploadItem[]>([]);

  function updateUpload(file: File, status: UploadStatus, message: string) {
    setFiles((current) =>
      current.map((item) => (item.file === file ? { ...item, status, message } : item)),
    );
  }

  function selectFiles(fileList: FileList | null) {
    setFiles(
      Array.from(fileList || []).map((file) => ({
        file,
        message: "Ready to upload.",
        status: "pending",
      })),
    );
  }

  async function uploadFile(file: File, eventId: string) {
    const kind = mediaKind(file);
    if (!kind) {
      updateUpload(file, "failed", "Only photo, audio, and video files are supported.");
      return;
    }
    try {
      updateUpload(file, "uploading", "Requesting secure upload…");
      await uploadCaptureMedia({
        blob: file,
        eventId,
        filename: file.name,
        mediaKind: kind,
        sessionId,
      });
      updateUpload(file, "queued", "Uploaded and queued for processing.");
    } catch (error) {
      updateUpload(file, "failed", error instanceof Error ? error.message : "Upload failed.");
    }
  }

  async function uploadFiles(eventId: string) {
    await Promise.all(files.map(({ file }) => uploadFile(file, eventId)));
  }

  return { files, selectFiles, uploadFiles };
}
