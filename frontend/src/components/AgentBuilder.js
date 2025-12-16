import { API_BASE_URL } from "../config/api";
import { authFetch } from "../utils/authClient";
// AgentBuilder.js
import React, { useEffect, useState } from "react";
import { Upload, ChevronRight, ChevronLeft, CheckCircle } from "lucide-react";

const MIN_DASHBOARD_TILE_COUNT = 1;
const MAX_DASHBOARD_TILE_COUNT = 10;
const DEFAULT_DASHBOARD_TILE_COUNT = 10;

const clampDashboardTileCount = (value) => {
  const parsed = parseInt(value, 10);
  if (Number.isNaN(parsed)) {
    return DEFAULT_DASHBOARD_TILE_COUNT;
  }
  return Math.min(
    MAX_DASHBOARD_TILE_COUNT,
    Math.max(MIN_DASHBOARD_TILE_COUNT, parsed)
  );
};

const createInitialAgentState = () => ({
  name: "",
  description: "",
  prompt: "",
  homeTab: "General",
  dataFiles: [],
  autoCAQ: true,
  autoDashboard: true,
  dashboardTileCount: DEFAULT_DASHBOARD_TILE_COUNT,
  customCAQFile: null,
  customTileFile: null,
});

export default function AgentBuilder({ onClose, onSuccess } = {}) {
  const [step, setStep] = useState(1);
  const [agent, setAgent] = useState(() => createInitialAgentState());

  const totalSteps = 4;
  const ALLOWED_EXTENSIONS = [".csv", ".json", ".xlsx"];
  const [fileError, setFileError] = useState("");
  const [loading, setLoading] = useState(false);
  const [availableTabs, setAvailableTabs] = useState(["General"]);
  // Optional: build agent from SAP instead of file uploads
  const [useSap, setUseSap] = useState(false);
  const [sapServiceUrl, setSapServiceUrl] = useState("");
  const [sapEntitySets, setSapEntitySets] = useState([]);
  const [sapEntityError, setSapEntityError] = useState("");
  const [sapLoadingEntities, setSapLoadingEntities] = useState(false);
  const [selectedEntitySets, setSelectedEntitySets] = useState([]);
  const effectiveDashboardTileCount = clampDashboardTileCount(
    agent.dashboardTileCount
  );

  const closeBuilder = () => {
    if (typeof onClose === "function") {
      onClose();
    }
  };

  const resetBuilderState = () => {
    setAgent(createInitialAgentState());
    setStep(1);
    setFileError("");
    setUseSap(false);
    setSapServiceUrl("");
    setSapEntitySets([]);
    setSapEntityError("");
    setSapLoadingEntities(false);
    setSelectedEntitySets([]);
  };

  const notifySuccess = (details = {}) => {
    const agentName = details.agentName || agent.name || "Agent";
    const reportCount =
      typeof details.reportCount === "number"
        ? details.reportCount
        : agent.dataFiles.length;
    const message =
      details.message ||
      `Agent "${agentName}" created with ${reportCount} report${
        reportCount === 1 ? "" : "s"
      }.`;

    alert(message);
    window.dispatchEvent(new Event("sidebar:refresh"));
    window.dispatchEvent(new Event("dashboard:refresh"));

    if (typeof onSuccess === "function") {
      onSuccess({
        ...details,
        agentName,
        reportCount,
      });
    }

    resetBuilderState();
    closeBuilder();
  };

  const next = () => setStep((s) => Math.min(totalSteps, s + 1));
  const back = () => setStep((s) => Math.max(1, s - 1));

  const normalizeTabName = (tabName) => {
    if (!tabName) return "General";
    const trimmed = String(tabName).trim();
    return trimmed.length === 0 ? "General" : trimmed;
  };

  useEffect(() => {
    let cancelled = false;

    const fetchTabs = async () => {
      try {
    const res = await authFetch(`${API_BASE_URL}/api/home-tabs`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (cancelled) return;

        if (Array.isArray(data) && data.length > 0) {
          const names = Array.from(
            new Set(["General", ...data.map((tab) => normalizeTabName(tab?.name))])
          );
          setAvailableTabs(names);
        } else if (!cancelled) {
          setAvailableTabs((prev) => (prev.length ? prev : ["General"]));
        }
      } catch (err) {
        if (!cancelled) {
          setAvailableTabs((prev) => (prev.length ? prev : ["General"]));
        }
      }
    };

    fetchTabs();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!useSap) return;
    setAgent((prev) => {
      if (!prev.customCAQFile && !prev.customTileFile) {
        return prev;
      }
      return { ...prev, customCAQFile: null, customTileFile: null };
    });
  }, [useSap]);

  /* ------------------ File Upload ------------------ */
  const handleFileUpload = (fileList) => {
    const files = Array.from(fileList);
    const validFiles = [];
    const rejected = [];

    files.forEach((f) => {
      const ext = f.name.substring(f.name.lastIndexOf(".")).toLowerCase();
      if (ALLOWED_EXTENSIONS.includes(ext)) {
        validFiles.push({
          name: f.name,
          relativePath: f.webkitRelativePath || f.name,
          file: f,
        });
      } else {
        rejected.push(f.name);
      }
    });

    if (rejected.length > 0) {
      setFileError(`Unsupported files skipped: ${rejected.join(", ")}`);
    } else {
      setFileError("");
    }

    setAgent((prev) => {
      const existingPaths = new Set(prev.dataFiles.map((f) => f.relativePath));
      const deduped = validFiles.filter((f) => !existingPaths.has(f.relativePath));
      return { ...prev, dataFiles: [...prev.dataFiles, ...deduped] };
    });
  };

  const handleCustomCaqFile = (file) => {
    setAgent((prev) => ({
      ...prev,
      customCAQFile: file || null,
      autoCAQ: file ? false : prev.autoCAQ,
    }));
  };

  const handleCustomTileFile = (file) => {
    setAgent((prev) => ({
      ...prev,
      customTileFile: file || null,
      autoDashboard: file ? false : prev.autoDashboard,
    }));
  };

  /* ------------------ Finish ------------------ */
  const handleFinish = async () => {
    if (!agent.name.trim()) {
      alert("? Please give your agent a name.");
      return;
    }
    if (!useSap && agent.dataFiles.length === 0) {
      alert("? Please upload at least one data file.");
      return;
    }

    const desiredTileCount = effectiveDashboardTileCount;

    if (useSap) {
      try {
        setLoading(true);
        let createdAgentId = null;
        const rawService = (sapServiceUrl || "").trim();
        const isServiceUrl = /^https?:/i.test(rawService) || rawService.includes("/sap/opu/odata/");
        for (let i = 0; i < selectedEntitySets.length; i++) {
          const entity = selectedEntitySets[i];
          const resourcePath = isServiceUrl
            ? `${rawService.replace(/\/$/, "")}/${entity}`
            : `sap/opu/odata/sap/${rawService}/${entity}`;
          const metadata = isServiceUrl
            ? { service_url: rawService, entity_set_id: entity }
            : { entity_set_id: entity };
          const allowAutoDashboard = !!agent.autoDashboard && i === 0;
          const body = {
            agent_label: agent.name.trim(),
            agent_id: createdAgentId ?? undefined,
            create_new_agent: createdAgentId == null,
            replace_existing: false,
            home_tab: normalizeTabName(agent.homeTab),
            resource_path: resourcePath,
            params: { $format: "xml" },
            chunk_size: 3,
            report_title: entity,
            report_description: agent.description || entity,
            metadata,
            auto_caq: !!agent.autoCAQ,
            auto_dashboard: allowAutoDashboard,
            dashboard_tile_count: allowAutoDashboard ? desiredTileCount : 0,
          };
      const res = await authFetch(`${API_BASE_URL}/api/integrations/sap/odata/ingest`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          });
          const data = await res.json();
          if (!res.ok || data?.success === false) {
            throw new Error(data?.error || `Failed to ingest ${entity}`);
          }
          if (createdAgentId == null && data?.agent?.id != null) {
            createdAgentId = data.agent.id;
          }
        }
        notifySuccess({
          agentId: createdAgentId,
          agentName: agent.name.trim(),
          reportCount: selectedEntitySets.length,
          message: `Agent "${agent.name}" created from SAP with ${selectedEntitySets.length} datasets.`,
        });
      } catch (err) {
        console.error("Agent creation error:", err);
        alert("Error: " + (err.message || "Unexpected error occurred"));
      } finally {
        setLoading(false);
      }
      return;
    }

    try {
      setLoading(true);

      const primary = agent.dataFiles[0];
      if (!primary) {
        alert("No file selected.");
        return;
      }
      if (agent.dataFiles.length > 1) {
        console.warn("Multiple files detected; only the first file will be ingested via LangGraph pipeline.");
      }

      const datasetName =
        agent.name.trim() ||
        primary.name.replace(/\.[^.]+$/, "") ||
        `dataset_${Date.now()}`;

      const formData = new FormData();
      formData.append("file", primary.file);
      formData.append("dataset_name", datasetName);

      const res = await fetch(`${API_BASE_URL}/api/ingest/upload-csv`, {
        method: "POST",
        body: formData,
      });

      const rawText = await res.text();
      let data = {};
      try {
        data = rawText ? JSON.parse(rawText) : {};
      } catch (parseErr) {
        console.warn("Could not parse upload response JSON:", parseErr, rawText);
      }
      if (!res.ok || data?.success === false) {
        const msg =
          data?.error ||
          (rawText || "").trim() ||
          `Upload failed (HTTP ${res.status})`;
        throw new Error(msg);
      }

      notifySuccess({
        agentId: data?.agent_id,
        agentLabel: data?.agent_label,
        agentName: datasetName,
        reportCount: 1,
        message: data?.message || "Agent created via LangGraph ingestion.",
      });
    } catch (err) {
      console.error("Agent creation error:", err);
      const errorMessage = err.message || "Unexpected error occurred";
      alert("Error: " + errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    handleFileUpload(e.dataTransfer.files);
  };

  const handleDragOver = (e) => e.preventDefault();

  const normalizePath = (path) => {
    return path.startsWith("Uploaded Files/")
      ? path.replace("Uploaded Files/", "")
      : path;
  };

  const removeFile = (path) => {
    const realPath = normalizePath(path);
    setAgent((prev) => ({
      ...prev,
      dataFiles: prev.dataFiles.filter((f) => f.relativePath !== realPath),
    }));
  };

  const moveFileOrFolder = (sourcePath, targetFolder, isFolder) => {
    const realSource = normalizePath(sourcePath);
    const realTarget = normalizePath(targetFolder);

    setAgent((prev) => {
      const updated = prev.dataFiles.map((f) => {
        if (f.relativePath === realSource) {
          const filename = realSource.split("/").pop();
          return { ...f, relativePath: `${realTarget}/${filename}` };
        } else if (isFolder && f.relativePath.startsWith(realSource + "/")) {
          const newPrefix = `${realTarget}/${realSource.split("/").pop()}`;
          return {
            ...f,
            relativePath: f.relativePath.replace(realSource, newPrefix),
          };
        }
        return f;
      });
      return { ...prev, dataFiles: updated };
    });
  };

  const clearFiles = () => setAgent((prev) => ({ ...prev, dataFiles: [] }));

  /* ------------------ File Tree ------------------ */
  function buildTree(files) {
    const root = {};
    const looseFiles = [];

    files.forEach(({ relativePath }) => {
      const parts = relativePath.split("/");
      if (parts.length === 1) {
        looseFiles.push(relativePath); // keep original name
      } else {
        let current = root;
        parts.forEach((part, idx) => {
          if (!current[part]) {
            current[part] = idx === parts.length - 1 ? null : {};
          }
          current = current[part];
        });
      }
    });

    if (looseFiles.length > 0) {
      root["Uploaded Files"] = {};
      looseFiles.forEach((fname) => {
        // mark that these came from uploaded root
        root["Uploaded Files"][fname] = { __uploaded: true };
      });
    }

    return root;
  }


  function FileTree({ tree, onRemove, onMove, prefix = "" }) {
    const handleDragStart = (e, fullPath, isFolder) => {
      e.dataTransfer.setData(
        "application/json",
        JSON.stringify({ path: fullPath, isFolder })
      );
    };

    const handleDrop = (e, targetPath, isTargetFolder) => {
      e.preventDefault();
      const data = e.dataTransfer.getData("application/json");
      if (!data) return;

      const { path: sourcePath, isFolder: sourceIsFolder } = JSON.parse(data);
      if (!isTargetFolder || sourcePath === targetPath) return;

      onMove(sourcePath, targetPath, sourceIsFolder);
    };

    const handleDragOver = (e) => e.preventDefault();

    return (
      <ul className="ml-4 space-y-1">
        {Object.entries(tree).map(([name, children]) => {
          const fullPath = prefix ? `${prefix}/${name}` : name;
          const isFolder = children && children !== null && !children.__uploaded;

          return (
            <li
              key={fullPath}
              draggable={!isFolder}
              onDragStart={(e) => !isFolder && handleDragStart(e, fullPath, false)}
              onDragOver={isFolder ? handleDragOver : undefined}
              onDrop={(e) => handleDrop(e, fullPath, isFolder)}
            >
              <div className="flex justify-between items-center">
                <span className={isFolder ? "font-medium text-gray-800" : "text-gray-600"}>
                  {isFolder ? "[Folder]" : "[File]"} {name}
                </span>
                {!isFolder && onRemove && (
                  <button
                    onClick={() => onRemove(fullPath)}
                    className="text-xs text-red-600 hover:underline ml-2"
                  >
                    Remove
                  </button>
                )}
              </div>
              {isFolder && (
                <FileTree
                  tree={children}
                  onRemove={onRemove}
                  onMove={onMove}
                  prefix={fullPath}
                />
              )}
            </li>
          );
        })}
      </ul>
    );
  }

  function treeFromFiles(files) {
    const root = {};
    files.forEach(({ relativePath, name, file }) => {
      const parts = relativePath.split("/");
      let current = root;
      parts.forEach((part, idx) => {
        if (!current[part]) {
          current[part] = idx === parts.length - 1 ? { __file: true, name, relativePath } : {};
        }
        current = current[part];
      });
    });
    return root;
  }

  /* ------------------ Render ------------------ */
  return (
    <>
      {loading && (
        <div className="fixed inset-0 bg-white/70 flex items-center justify-center z-50">
          <div className="bg-white p-6 rounded shadow-lg flex flex-col items-center gap-3">
            <span className="animate-spin h-6 w-6 border-4 border-blue-500 border-t-transparent rounded-full"></span>
            <span className="text-gray-700 font-medium">Creating agent...</span>
            {agent.autoCAQ && (
              <span className="text-gray-500 text-sm">-> Generating Common Prompts (CAQs)</span>
            )}
            {agent.customCAQFile && !agent.autoCAQ && (
              <span className="text-gray-500 text-sm">
                -> Uploading CAQs from {agent.customCAQFile.name}
              </span>
            )}
            {agent.autoDashboard && (
              <span className="text-gray-500 text-sm">
                -> Generating Dashboard Tiles ({effectiveDashboardTileCount})
              </span>
            )}
            {agent.customTileFile && !agent.autoDashboard && (
              <span className="text-gray-500 text-sm">
                -> Uploading dashboard tiles from {agent.customTileFile.name}
              </span>
            )}
          </div>
        </div>
      )}
      <div className="max-w-3xl mx-auto py-8 px-4">
        {/* Progress */}
        <div className="flex items-center mb-8">
          {[...Array(totalSteps)].map((_, i) => {
            const active = step === i + 1;
            const complete = step > i + 1;
            return (
              <div key={i} className="flex-1 flex items-center">
                <div
                  className={`flex items-center justify-center w-8 h-8 rounded-full text-sm font-bold border ${
                    complete
                      ? "bg-green-500 text-white border-green-500"
                      : active
                      ? "bg-indigo-600 text-white border-indigo-600"
                      : "bg-white text-gray-400 border-gray-300"
                  }`}
                >
                  {complete ? <CheckCircle className="w-5 h-5" /> : i + 1}
                </div>
                {i < totalSteps - 1 && (
                  <div className={`flex-1 h-0.5 ${complete ? "bg-green-500" : "bg-gray-200"}`} />
                )}
              </div>
            );
          })}
        </div>

        {/* Step card */}
        <div className="bg-white rounded-2xl shadow-xl p-6 border">
          {step === 1 && (
            <>
              <h2 className="text-xl font-semibold mb-2">1. What is your Agent?</h2>
              <p className="text-gray-500 mb-4">Give your agent a name and describe its purpose.</p>
              <input
                type="text"
                placeholder="Agent name"
                value={agent.name}
                onChange={(e) => setAgent({ ...agent, name: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 mb-3"
              />
              <label className="block text-sm font-medium text-gray-600 mb-1">
                Home Tab
              </label>
              <input
                type="text"
                list="builder-home-tabs"
                placeholder="Group this agent under..."
                value={agent.homeTab || ""}
                onChange={(e) =>
                  setAgent({ ...agent, homeTab: normalizeTabName(e.target.value) })
                }
                className="w-full rounded-lg border px-3 py-2 mb-3"
              />
              <datalist id="builder-home-tabs">
                {availableTabs.map((tab) => (
                  <option key={tab} value={tab} />
                ))}
              </datalist>
              <textarea
                placeholder="Short description of what this agent does..."
                value={agent.description}
                onChange={(e) => setAgent({ ...agent, description: e.target.value })}
                className="w-full rounded-lg border px-3 py-2 mb-3"
              />
              <textarea
                placeholder="Custom system prompt (how should this agent behave?)"
                value={agent.prompt}
                onChange={(e) => setAgent({ ...agent, prompt: e.target.value })}
                className="w-full rounded-lg border px-3 py-2"
              />
            </>
          )}


          {step === 2 && (
            <>
              <h2 className="text-xl font-semibold mb-2">2. Upload Your Data</h2>
              <p className="text-gray-500 mb-4">
                Upload files or folders. Folder/subfolder structure will be preserved.
              </p>
              <div
                onDrop={handleDrop}
                onDragOver={handleDragOver}
                className="flex flex-col items-center justify-center border-2 border-dashed rounded-xl p-6 hover:bg-gray-50"
              >
                <Upload className="w-8 h-8 text-gray-500 mb-2" />
                <span className="text-gray-600 text-sm mb-4">
                  Drag & drop files/folders here, or use the buttons below
                </span>

                <div className="flex gap-3">
                  {/* File picker */}
                  <label className="px-4 py-2 bg-white border rounded-md shadow-sm text-sm cursor-pointer hover:bg-gray-100">
                    Select Files
                    <input
                      type="file"
                      multiple
                      accept=".csv,.json,.xlsx"
                      className="hidden"
                      onChange={(e) => handleFileUpload(e.target.files)}
                    />
                  </label>

                  {/* Folder picker */}
                  <label className="px-4 py-2 bg-white border rounded-md shadow-sm text-sm cursor-pointer hover:bg-gray-100">
                    Select Folder
                    <input
                      type="file"
                      multiple
                      webkitdirectory="true"
                      mozdirectory="true"
                      directory="true"
                      accept=".csv,.json,.xlsx"
                      className="hidden"
                      onChange={(e) => handleFileUpload(e.target.files)}
                    />
                  </label>
                </div>
              </div>


              {agent.dataFiles.length > 0 && (
                <div className="mt-4">
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="text-sm font-semibold text-gray-700">Detected hierarchy:</h4>
                    <button onClick={clearFiles} className="text-xs text-red-600 hover:underline">
                      Remove all
                    </button>
                  </div>
                  <FileTree
                    tree={buildTree(agent.dataFiles)}
                    onRemove={removeFile}
                    onMove={moveFileOrFolder}
                  />
                </div>
              )}

                            <hr className="my-6" />
              <div className="space-y-3">
                <label className="inline-flex items-center gap-2">
                  <input type="checkbox" checked={useSap} onChange={(e)=> setUseSap(e.target.checked)} />
                  <span>Use SAP Service instead of uploading files</span>
                </label>
                {useSap && (
                  <div className="space-y-3 border rounded-lg p-3 bg-white">
                    <input
                      type="text"
                      className="w-full border rounded px-3 py-2"
                      placeholder="Service ID (e.g., ZAPI_PURCHASEORDER_PROCESS_SRV_0001) or full URL"
                      value={sapServiceUrl}
                      onChange={(e)=> setSapServiceUrl(e.target.value)}
                    />
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={async () => {
                          const raw = (sapServiceUrl || "").trim();
                          if (!raw) {
                            setSapEntityError("Service ID or URL is required");
                            return;
                          }
                          setSapEntityError("");
                          setSapLoadingEntities(true);
                          setSapEntitySets([]);
                          try {
                            const isUrl = /^https?:/i.test(raw) || raw.includes("/sap/opu/odata/");
                            let payload;
                            if (isUrl) {
                              let serviceId = raw;
                              const marker = "/sap/opu/odata/sap/";
                              const idx = raw.indexOf(marker);
                              if (idx !== -1) {
                                const rest = raw.substring(idx + marker.length);
                                const seg = rest.split("/")[0];
                                if (seg) serviceId = seg;
                              }
                              payload = { service_url: raw, service_id: serviceId };
                            } else {
                              payload = { service_id: raw };
                            }
                          const res = await authFetch(`${API_BASE_URL}/api/integrations/sap/odata/service-entity-sets`, {
                              method: "POST",
                              headers: { "Content-Type": "application/json" },
                              body: JSON.stringify(payload),
                            });
                            const data = await res.json();
                            if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
                            const list = Array.isArray(data)
                              ? data
                              : Array.isArray(data?.entries)
                              ? data.entries
                              : Array.isArray(data?.entity_sets)
                              ? data.entity_sets
                              : [];
                            const names = list
                              .map((entry) =>
                                (
                                  entry?.canonicalName ||
                                  entry?.CanonicalID ||
                                  entry?.ID ||
                                  entry?.Title ||
                                  entry?.EntitySet ||
                                  entry?.Name ||
                                  ""
                                ).trim()
                              )
                              .filter(Boolean);
                            setSapEntitySets(names);
                            if (!isUrl && data?.service_url) {
                              setSapServiceUrl(data.service_url);
                            }
                          } catch (err) {
                            setSapEntityError(
                              err.message || "Failed to load entity sets. You can still type them manually."
                            );
                          } finally {
                            setSapLoadingEntities(false);
                          }
                        }}
                        className="px-4 py-2 rounded bg-indigo-600 text-white"
                        disabled={sapLoadingEntities}
                      >{sapLoadingEntities ? 'Loading...' : 'Load Entity Sets'}</button>
                      {sapEntityError && <span className="text-sm text-red-600">{sapEntityError}</span>}
                    </div>
                    {sapEntitySets.length > 0 ? (
                      <div className="max-h-40 overflow-y-auto border rounded p-2 space-y-1">
                        {sapEntitySets.map((name)=> (
                          <label key={name} className="flex items-center gap-2 text-sm">
                            <input type="checkbox" checked={selectedEntitySets.includes(name)}
                              onChange={(e)=> setSelectedEntitySets((prev)=> e.target.checked ? [...prev, name] : prev.filter((n)=> n!==name))} />
                            <span>{name}</span>
                          </label>
                        ))}
                      </div>
                    ) : (
                      <div className="text-xs text-gray-500">No entity sets loaded yet.</div>
                    )}
                  </div>
                )}
              </div>{fileError && <div className="mt-2 text-sm text-red-600">{fileError}</div>}
            </>
          )}

          {step === 3 && (
            <>
              <h2 className="text-xl font-semibold mb-2">3. Questions & Dashboards</h2>
              <p className="text-gray-500 mb-4">
                Auto-generate starter content or upload CSV files with your curated CAQs and dashboard tiles.
              </p>
              <div className="space-y-6">
                <div className="border rounded-2xl p-4 bg-gray-50/80">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-lg font-semibold text-gray-800">Common Asked Questions (CAQs)</h3>
                      <p className="text-sm text-gray-500">
                        Provide a CSV to bypass auto-generation for this agent&apos;s starter questions.
                      </p>
                    </div>
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={agent.autoCAQ}
                        onChange={(e) => setAgent({ ...agent, autoCAQ: e.target.checked })}
                        className="rounded"
                        disabled={!!agent.customCAQFile}
                      />
                      <span>
                        Auto-generate up to 10 CAQs
                        {agent.customCAQFile && " (disabled while CSV is attached)"}
                      </span>
                    </label>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <label
                      className={`px-4 py-2 border rounded-md shadow-sm text-sm ${
                        useSap ? "bg-gray-100 text-gray-400 cursor-not-allowed" : "bg-white cursor-pointer hover:bg-gray-100"
                      }`}
                    >
                      Upload CAQ CSV
                      <input
                        type="file"
                        accept=".csv"
                        className="hidden"
                        disabled={useSap}
                        onChange={(e) => {
                          const file = e.target.files?.[0] || null;
                          handleCustomCaqFile(file);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    {agent.customCAQFile && (
                      <>
                        <span className="text-sm text-gray-700">{agent.customCAQFile.name}</span>
                        <button
                          type="button"
                          className="text-xs text-red-600 hover:underline"
                          onClick={() => handleCustomCaqFile(null)}
                        >
                          Remove file
                        </button>
                      </>
                    )}
                    {useSap && (
                      <span className="text-xs text-gray-500">
                        CSV uploads are available for file-based ingestions only.
                      </span>
                    )}
                  </div>
                  {!useSap && (
                    <p className="text-xs text-gray-500 mt-3 space-y-1">
                      <span>
                        Simple format: <code>Your Question,Your prompt or CAQ</code>. A header row is optional.
                      </span>
                      <br />
                      <span>
                        Optional columns: <code>category</code>, <code>report_title</code>/<code>report_filename</code>,{" "}
                        <code>order_index</code>, <code>variables</code> (JSON object).
                      </span>
                    </p>
                  )}
                </div>

                <div className="border rounded-2xl p-4 bg-gray-50/80">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-lg font-semibold text-gray-800">Dashboard Tiles</h3>
                      <p className="text-sm text-gray-500">
                        Upload a CSV with tile definitions or let AgentBuilder suggest dashboard queries.
                      </p>
                    </div>
                    <label className="flex items-center gap-2 text-sm text-gray-700">
                      <input
                        type="checkbox"
                        checked={agent.autoDashboard}
                        onChange={(e) =>
                          setAgent({ ...agent, autoDashboard: e.target.checked })
                        }
                        className="rounded"
                        disabled={!!agent.customTileFile}
                      />
                      <span>
                        Auto-generate dashboard tiles
                        {agent.customTileFile && " (disabled while CSV is attached)"}
                      </span>
                    </label>
                  </div>
                  {agent.autoDashboard && !agent.customTileFile && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-gray-600">
                      <label
                        htmlFor="dashboard-tile-count-input"
                        className="font-medium text-gray-700"
                      >
                        Tiles
                      </label>
                      <input
                        id="dashboard-tile-count-input"
                        type="number"
                        min={MIN_DASHBOARD_TILE_COUNT}
                        max={MAX_DASHBOARD_TILE_COUNT}
                        step={1}
                        value={effectiveDashboardTileCount}
                        onChange={(e) =>
                          setAgent((prev) => ({
                            ...prev,
                            dashboardTileCount: clampDashboardTileCount(
                              e.target.value
                            ),
                          }))
                        }
                        className="w-20 rounded border border-gray-300 px-2 py-1 focus:border-indigo-500 focus:outline-none"
                      />
                      <span className="text-xs text-gray-500">
                        Up to {MAX_DASHBOARD_TILE_COUNT} tiles can be auto-generated (default 10).
                      </span>
                    </div>
                  )}
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <label
                      className={`px-4 py-2 border rounded-md shadow-sm text-sm ${
                        useSap ? "bg-gray-100 text-gray-400 cursor-not-allowed" : "bg-white cursor-pointer hover:bg-gray-100"
                      }`}
                    >
                      Upload Tile CSV
                      <input
                        type="file"
                        accept=".csv"
                        className="hidden"
                        disabled={useSap}
                        onChange={(e) => {
                          const file = e.target.files?.[0] || null;
                          handleCustomTileFile(file);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    {agent.customTileFile && (
                      <>
                        <span className="text-sm text-gray-700">{agent.customTileFile.name}</span>
                        <button
                          type="button"
                          className="text-xs text-red-600 hover:underline"
                          onClick={() => handleCustomTileFile(null)}
                        >
                          Remove file
                        </button>
                      </>
                    )}
                    {useSap && (
                      <span className="text-xs text-gray-500">
                        CSV uploads are available for file-based ingestions only.
                      </span>
                    )}
                  </div>
                  {!useSap && (
                    <p className="text-xs text-gray-500 mt-3 space-y-1">
                      <span>
                        Simple format: <code>Tile Name,Query text</code>. Header rows are optional.
                      </span>
                      <br />
                      <span>
                        Optional columns: <code>tab_name</code>, <code>description</code>, <code>tab_number</code>,{" "}
                        <code>group_number</code>, <code>order_index</code>, <code>query_type</code>,{" "}
                        <code>chart_type</code>, <code>variables</code> (JSON), <code>chart_config</code> (JSON).
                      </span>
                    </p>
                  )}
                </div>
              </div>
            </>
          )}

          {step === 4 && (
            <>
              <h2 className="text-xl font-semibold mb-2">5. Review & Create</h2>
              <p className="text-gray-500 mb-4">Confirm your agent's details before creating it.</p>
              <div className="bg-gray-50 border rounded-lg p-4 text-sm space-y-4">
                <div>
                  <span className="font-medium">Name:</span> {agent.name || "(Not set)"}
                </div>
                <div>
                  <span className="font-medium">Home Tab:</span> {agent.homeTab || "General"}
                </div>
                <div>
                  <span className="font-medium">Description:</span> {agent.description || "(None)"}
                </div>
                <div>
                  <span className="font-medium">Files & Hierarchy:</span>
                  {agent.dataFiles.length > 0 ? (
                    <FileTree
                      tree={buildTree(agent.dataFiles)}
                      onRemove={removeFile}
                      onMove={moveFileOrFolder}
                    />
                  ) : (
                    <span className="ml-2 text-gray-500">None</span>
                  )}
                </div>
                <div>
                  <span className="font-medium">CAQs:</span>{" "}
                  {agent.customCAQFile
                    ? `Uploading ${agent.customCAQFile.name}`
                    : agent.autoCAQ
                    ? "Auto-generated"
                    : "Not auto-generated"}
                </div>
                <div>
                  <span className="font-medium">Dashboard Tiles:</span>{" "}
                  {agent.customTileFile
                    ? `Uploading ${agent.customTileFile.name}`
                    : agent.autoDashboard
                    ? `Auto-generated (${effectiveDashboardTileCount} tile${
                        effectiveDashboardTileCount === 1 ? "" : "s"
                      })`
                    : "Not auto-generated"}
                </div>
              </div>
            </>
          )}
        </div>

        {/* Navigation */}
        <div className="flex justify-between mt-6">
          <button
            onClick={back}
            disabled={step === 1}
            className="flex items-center gap-1 px-4 py-2 rounded-lg border bg-white text-gray-700 hover:bg-gray-50 disabled:opacity-50"
          >
            <ChevronLeft className="w-4 h-4" /> Back
          </button>
          {step < totalSteps ? (
            <button
              onClick={next}
              className="flex items-center gap-1 px-4 py-2 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
            >
              Next <ChevronRight className="w-4 h-4" />
            </button>
          ) : (
            <button
              onClick={handleFinish}
              disabled={loading}
              className={`px-6 py-2 rounded-lg text-white ${
                loading ? "bg-gray-400 cursor-not-allowed" : "bg-green-600 hover:bg-green-700"
              }`}
            >
              {loading ? "Creating and Publishing..." : "Create and Publish"}
            </button>
          )}
        </div>
      </div>
    </>
  );
}











