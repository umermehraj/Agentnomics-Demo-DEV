import { useState } from "react";
import { buildApiUrl } from "../config/api";

export default function IngestionUploader() {
  const [formData, setFormData] = useState({
    data_file: null,
    workflow_file: null,
    filename: "",
    agent_label: "",
    report_title: "",
    report_description: "",
    parsing_instructions: "",
    user_prompt: "",
  });
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");

  const handleChange = (e) => {
    const { name, value, files } = e.target;
    if (files) {
      setFormData({ ...formData, [name]: files[0] });
    } else {
      setFormData({ ...formData, [name]: value });
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setUploading(true);
    setMessage("");

    const payload = new FormData();
    if (formData.data_file) {
      payload.append("file", formData.data_file);
    }
    const datasetName =
      formData.filename?.replace(/\s+/g, "_")?.replace(/\.[^.]+$/, "") ||
      formData.agent_label ||
      `dataset_${Date.now()}`;
    payload.append("dataset_name", datasetName);

    try {
      const res = await fetch(buildApiUrl("/api/ingest/upload-csv"), {
        method: "POST",
        body: payload,
      });
      const raw = await res.text();
      let data = {};
      try {
        data = raw ? JSON.parse(raw) : {};
      } catch (err) {
        console.warn("Could not parse upload response JSON:", err, raw);
      }
      if (res.ok && data?.success !== false) {
        setMessage("Upload successful: " + (data.message || "Ingested for LangGraph"));
      } else {
        setMessage("Error: " + (data.error || raw || "Unknown error"));
      }
    } catch (err) {
      setMessage("Failed to upload: " + err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="max-w-2xl mx-auto p-4 bg-white rounded shadow border">
      <h2 className="text-xl font-semibold mb-4">Create New Agent</h2>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block font-medium mb-1">Data File (CSV)</label>
          <input type="file" name="data_file" onChange={handleChange} required />
        </div>

        <div>
          <label className="block font-medium mb-1">Workflow Tasks File (CSV)</label>
          <input type="file" name="workflow_file" onChange={handleChange} required />
        </div>

        <input
          type="text"
          name="filename"
          placeholder="Filename (e.g., new_report.csv)"
          value={formData.filename}
          onChange={handleChange}
          required
          className="w-full p-2 border rounded"
        />

        <input
          type="text"
          name="agent_label"
          placeholder="Agent Label (e.g., Compliance Manager Agent)"
          value={formData.agent_label}
          onChange={handleChange}
          required
          className="w-full p-2 border rounded"
        />

        <input
          type="text"
          name="report_title"
          placeholder="Report Title (e.g., New Compliance Summary)"
          value={formData.report_title}
          onChange={handleChange}
          required
          className="w-full p-2 border rounded"
        />

        <textarea
          name="report_description"
          placeholder="Report Description"
          value={formData.report_description}
          onChange={handleChange}
          required
          className="w-full p-2 border rounded"
        />

        <textarea
          name="parsing_instructions"
          placeholder="Parsing Instructions (for LlamaParse)"
          value={formData.parsing_instructions}
          onChange={handleChange}
          required
          className="w-full p-2 border rounded"
        />

        <textarea
          name="user_prompt"
          placeholder="Prompt Template"
          value={formData.user_prompt}
          onChange={handleChange}
          required
          className="w-full p-2 border rounded"
        />

        <button
          type="submit"
          disabled={uploading}
          className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700"
        >
          {uploading ? "Uploading..." : "Submit"}
        </button>
      </form>
      {message && <p className="mt-4 text-sm text-gray-700">{message}</p>}
    </div>
  );
}
