// src/components/ReportUploader.js
import { useState } from "react";
import { createPortal } from "react-dom";
import { Upload } from "lucide-react";
import { buildApiUrl } from "../config/api";

export default function ReportUploader({ category, onClose }) {
  const [files, setFiles] = useState([]);
  const [autoCAQ, setAutoCAQ] = useState(true);
  const [uploading, setUploading] = useState(false);

  const handleFileChange = (e) => {
    setFiles([...e.target.files]);
  };

  const handleUpload = async () => {
    if (!files.length) {
      alert("Please select a file first.");
      return;
    }

    const primary = files[0];
    if (files.length > 1) {
      console.warn("Multiple files selected; only the first will be uploaded via LangGraph ingestion.");
    }

    const datasetName =
      (category?.label || primary.name.replace(/\.[^.]+$/, "") || "dataset").replace(/\s+/g, "_") +
      "_" +
      Date.now();

    const formData = new FormData();
    formData.append("file", primary);
    formData.append("dataset_name", datasetName);

    setUploading(true);
    try {
      const response = await fetch(buildApiUrl("/api/ingest/upload-csv"), {
        method: "POST",
        body: formData,
      });
      const raw = await response.text();
      let payload = {};
      try {
        payload = raw ? JSON.parse(raw) : {};
      } catch (err) {
        console.warn("Could not parse upload response JSON:", err, raw);
      }
      if (!response.ok || payload?.success === false) {
        throw new Error(payload?.error || raw || "Upload failed");
      }

      alert(`Success: ${payload?.message || "Report uploaded for LangGraph queries."}`);
      window.dispatchEvent(new Event("sidebar:refresh"));
      onClose();
    } catch (err) {
      console.error("Upload failed", err);
      alert(`Error: ${err.message || "Upload failed"}`);
    } finally {
      setUploading(false);
    }
  };

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-xl shadow-2xl w-full max-w-lg p-6 relative"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="text-lg font-semibold mb-4">
          Add Report to {category?.label || "Agent"}
        </h2>

        <div className="border-2 border-dashed border-gray-300 rounded-lg p-8 text-center mb-4">
          <Upload className="w-10 h-10 text-gray-400 mx-auto mb-2" />
          <p className="text-gray-500">Drag & drop or select files below</p>
          <input
            type="file"
            multiple
            onChange={handleFileChange}
            className="hidden"
            id="fileInput"
            disabled={uploading}
          />
          <button
            onClick={() => document.getElementById("fileInput")?.click()}
            className="mt-3 px-4 py-2 rounded-md bg-blue-600 text-white hover:bg-blue-700 transition"
            type="button"
            disabled={uploading}
          >
            Select Files
          </button>
        </div>

        {files.length > 0 && (
          <ul className="mb-4 text-sm text-gray-600 max-h-24 overflow-y-auto">
            {files.map((file, idx) => (
              <li key={idx}>{file.name}</li>
            ))}
          </ul>
        )}

        <label className="flex items-center gap-2 mb-4 text-sm text-gray-600 cursor-pointer">
          <input
            type="checkbox"
            checked={autoCAQ}
            onChange={(e) => setAutoCAQ(e.target.checked)}
            className="w-4 h-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
            disabled={uploading}
          />
          Auto-generate Common Prompts (CAQs)
        </label>

        <div className="flex justify-end gap-3">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-md bg-gray-100 text-gray-700 hover:bg-gray-200 transition"
            type="button"
            disabled={uploading}
          >
            Cancel
          </button>
          <button
            onClick={handleUpload}
            className="px-4 py-2 rounded-md bg-gradient-to-r from-blue-600 to-cyan-500 text-white hover:opacity-90 transition"
            disabled={uploading}
            type="button"
          >
            {uploading ? "Uploading..." : "Upload"}
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
}
