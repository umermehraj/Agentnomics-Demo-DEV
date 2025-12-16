// DashTiles.js
import React, { useEffect, useState, useRef } from "react";
import EChartRenderer from "./EChartRenderer";
import { Pencil, Trash, RotateCcw } from "lucide-react";
import { API_BASE_URL } from "../config/api";
import { authFetch } from "../utils/authClient";

/* ------------------------------- Utilities ------------------------------- */

function slugify(s = "") {
  return s.toLowerCase().replace(/\s+/g, "-").replace(/[^a-z0-9\-]/g, "");
}

function parseVariableList(raw) {
  if (!raw) return [];
  return String(raw)
    .split(/[,|]/)
    .map((v) => v.trim())
    .filter(Boolean);
}

function extractDefaultsFromTemplate(template) {
  const defaults = {};
  const re = /\$(\w+)\s*:\s*(["'])(.*?)\2/g;
  let m;
  while ((m = re.exec(template))) {
    defaults[m[1]] = m[3];
  }
  return defaults;
}

function compilePrompt(template, values) {
  let out = template || "";
  for (const [k, v] of Object.entries(values)) {
    const reKV = new RegExp(`\\$${k}\\s*:\\s*([\"'])(.*?)\\1`, "g");
    out = out.replace(reKV, (_match, q) => `$${k}: ${q}${v}${q}`);
  }
  for (const [k, v] of Object.entries(values)) {
    const reBare = new RegExp(`\\$${k}(?![\\w:])`, "g");
    out = out.replace(reBare, v);
  }
  return out;
}

/* --------------------------- Tile response cache -------------------------- */
const TILE_CACHE = new Map();

function stableStringify(value) {
  const seen = new WeakSet();
  const enc = (v) => {
    if (v && typeof v === "object") {
      if (seen.has(v)) return '"[Circular]"';
      seen.add(v);
      if (Array.isArray(v)) return `[${v.map(enc).join(",")}]`;
      const keys = Object.keys(v).sort();
      return `{${keys.map((k) => `${JSON.stringify(k)}:${enc(v[k])}`).join(",")}}`;
    }
    return JSON.stringify(v);
  };
  return enc(value);
}

function normalizeSignature(sig) {
  const {
    reportId = null,
    tileId = null,
    prompt = null,
    vars = {},
  } = sig || {};
  const cleanedVars = {};
  Object.entries(vars).forEach(([k, v]) => {
    const t = (v ?? "").toString().trim();
    if (t !== "") cleanedVars[k] = t;
  });

  return {
    reportId,
    tileId,
    prompt: (prompt ?? "").trim().replace(/\s+/g, " ").toLowerCase(),
    vars: cleanedVars, 
  };
}

function cacheKeyFrom(sig) {
  return "tile:" + stableStringify(normalizeSignature(sig));
}

function getCached(key) {
  const rec = TILE_CACHE.get(key);
  if (!rec) return null;
  return rec.data;
}

function putCache(key, data) {
  TILE_CACHE.set(key, { data, savedAt: Date.now() });
}

function bustCache(key) {
  TILE_CACHE.delete(key);
}

/* ------------------------------- Modal UI -------------------------------- */
function Modal({ open, onClose, title, children }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-black/40"
        onClick={onClose}
        aria-hidden="true"
      />
      {/* Panel */}
      <div
        className="relative bg-white w-[95%] md:w-[900px] max-h-[85vh] rounded-xl shadow-xl border overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-label={title || "Details"}
      >
        <div className="px-4 md:px-6 py-3 border-b flex items-center justify-between">
          <h3 className="text-lg md:text-xl font-semibold text-gray-800">
            {title || "Details"}
          </h3>
          <button
            className="text-sm px-3 py-1.5 rounded-md bg-gray-100 hover:bg-gray-200 border"
            onClick={onClose}
          >
            Close
          </button>
        </div>
        <div className="p-4 md:p-6 overflow-y-auto max-h-[calc(85vh-4rem)]">
          {children}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------- Helpers --------------------------------- */
function splitDetails(responses = []) {
  if (!Array.isArray(responses)) return { texts: [], tables: [], charts: [] };
  const texts = responses.filter((r) => r?.type === "text");
  const tables = responses.filter((r) => r?.type === "table");
  const charts = responses.filter((r) => r?.type === "echart");
  return { texts, tables, charts };
}

/* ------------------------------ Edit Modal -------------------------------- */

function EditTileModal({
  open,
  onClose,
  initial,
  onSave,
}) {
  const [name, setName] = useState(initial.Name || "");
  const [description, setDescription] = useState(initial.Description || "");
  const [variables, setVariables] = useState(initial.Variables || "");
  const [query, setQuery] = useState(initial.Query || "");

  useEffect(() => {
    if (!open) return;
    setName(initial.Name || "");
    setDescription(initial.Description || "");
    setVariables(initial.Variables || "");
    setQuery(initial.Query || "");
  }, [open, initial]);

  return (
    <Modal open={open} onClose={onClose} title="Edit Tile">
      <div className="space-y-3">
        <div>
          <label className="block text-sm font-medium text-gray-700">Name</label>
          <input
            className="mt-1 w-full border rounded px-3 py-2 text-sm"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Tile name"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700">Description</label>
          <textarea
            className="mt-1 w-full border rounded px-3 py-2 text-sm"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Optional description"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700">Variables</label>
          <input
            className="mt-1 w-full border rounded px-3 py-2 text-sm"
            value={variables}
            onChange={(e) => setVariables(e.target.value)}
            placeholder='Comma-separated (e.g., "from,to,sku")'
          />
          <p className="text-xs text-gray-500 mt-1">
            Variables you expect to use like <code>$from</code> or <code>$sku</code> in the prompt.
          </p>
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700">Prompt / Query</label>
          <textarea
            className="mt-1 w-full border rounded px-3 py-2 text-sm font-mono"
            rows={6}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g., Top 10 SKUs by margin between $from:'2024-01-01' and $to:'2024-06-01'"
          />
        </div>

        <div className="pt-2 flex items-center justify-end gap-2">
          <button className="px-3 py-1.5 text-sm rounded-md border" onClick={onClose}>
            Cancel
          </button>
          <button
            className="px-3 py-1.5 text-sm rounded-md bg-gray-900 text-white"
            onClick={() => onSave({ Name: name, Description: description, Variables: variables, Query: query })}
          >
            Save
          </button>
        </div>
      </div>
    </Modal>
  );
}


/* ------------------------------- Tile Card ------------------------------- */
function Tile({ row, initialValues, rowIndex, dashboardSlug, onTileDeleted }) {
  const [vars, setVars] = useState(initialValues || {});
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [responses, setResponses] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [rowState, setRowState] = useState(row);

  const name = rowState["Name"] || "Tile";
  const description = rowState["Description"] || "";
  const query = rowState["Query"] || "";
  const variablesDecl = parseVariableList(rowState["Variables"]);

  const cacheKeyForVars = (varsForKey = vars) =>
    cacheKeyFrom({
      reportId: dashboardSlug,
      tileId: rowState["UUID"] || `${dashboardSlug}#${rowIndex}`,
      prompt: query,
      vars: varsForKey,
    });

  const didRun = useRef(false);

  useEffect(() => {
    // Sync vars when the tile variables or defaults change
    const next = {};
    variablesDecl.forEach((k) => {
      const existing = vars[k];
      const defaultVal = initialValues?.[k] ?? "";
      next[k] = existing ?? defaultVal ?? "";
    });
    setVars(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rowState.Variables, rowState.Query]);

  useEffect(() => {
    if (didRun.current) return;
    didRun.current = true;

    // Auto-load: stored content if available, otherwise auto-execute
    // Handle both old (stored_content as JSON string) and new (cached_result as object)
    const cachedData = rowState.cached_result || rowState.stored_content;
    if (cachedData) {
      try {
        // If it's already an object (from JSONB), use it directly; otherwise parse
        const storedResponses = typeof cachedData === 'string' ? JSON.parse(cachedData) : cachedData;

        // Handle different response formats and detect malformed data
        let normalizedResponses = [];
        let isMalformed = false;

        if (Array.isArray(storedResponses)) {
          // Check for various malformed formats
          if (storedResponses.length > 0) {
            const firstItem = storedResponses[0];

            // Format 1: [{"content": "{...}"}] - nested JSON string
            if (firstItem.content && typeof firstItem.content === 'string') {
              console.warn("Detected malformed format: nested JSON string");
              try {
                const nestedData = JSON.parse(firstItem.content);
                if (nestedData.response_type === "multi" && Array.isArray(nestedData.responses)) {
                  normalizedResponses = nestedData.responses;
                } else {
                  isMalformed = true;
                }
              } catch (nestedParseError) {
                isMalformed = true;
              }
            }
            // Format 2: [{"headers": ...}] - missing type field
            else if (firstItem.headers && !firstItem.type) {
              console.warn("Detected malformed format: missing type field in table data");
              isMalformed = true;
            }
            // Format 3: [{"option": ...}] - missing type field for chart
            else if (firstItem.option && !firstItem.type) {
              console.warn("Detected malformed format: missing type field in chart data");
              isMalformed = true;
            }
            // Format 4: Error messages stored as content
            else if (firstItem.type === "text" && firstItem.content && firstItem.content.includes("Error:")) {
              console.warn("Detected error in stored content:", firstItem.content);
              isMalformed = true;
            }
            // Format 5: Valid format
            else if (firstItem.type && ["text", "table", "echart"].includes(firstItem.type)) {
              normalizedResponses = storedResponses;
            }
            // Format 6: Unknown format
            else {
              console.warn("Detected unknown format in stored content:", firstItem);
              isMalformed = true;
            }
          } else {
            // Empty array
            isMalformed = true;
          }
        } else if (storedResponses && typeof storedResponses === 'object') {
          // Single response object - wrap in array if valid
          if (storedResponses.type && ["text", "table", "echart"].includes(storedResponses.type)) {
            normalizedResponses = [storedResponses];
          } else {
            isMalformed = true;
          }
        } else {
          // Invalid type
          isMalformed = true;
        }

        if (isMalformed) {
          console.warn("Malformed stored content detected, clearing and re-executing...");
          // Auto-clear malformed content and re-execute
          setErr("Detected corrupted data, refreshing content...");
          runQuery({ force: false });
          return;
        }

        setResponses(normalizedResponses);
      } catch (parseError) {
        console.warn("Failed to parse stored content:", parseError);
        // If parsing fails, auto-execute to get fresh content
        runQuery({ force: false });
      }
    } else {
      // No stored content - auto-execute to populate the tile
      runQuery({ force: false });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const effectiveVars = (source = vars) => {
    const out = {};
    for (const [k, v] of Object.entries(source || {})) {
      const t = (v ?? "").toString().trim();
      if (t !== "") out[k] = t;
    }
    return out;
  };

  const runQuery = async ({ force = false, variablesOverride = null } = {}) => {
    const varsForExecution = variablesOverride ?? vars;
    const key = cacheKeyForVars(varsForExecution);

    try {
      setLoading(true);
      setErr("");

      // Check if tile has stored content and we're not forcing a refresh
      // Handle both old (stored_content as JSON string) and new (cached_result as object)
      const cachedData = rowState.cached_result || rowState.stored_content;
      if (!force && cachedData) {
        try {
          // If it's already an object (from JSONB), use it directly; otherwise parse
          const storedResponses = typeof cachedData === 'string' ? JSON.parse(cachedData) : cachedData;

          // Handle different response formats
          let normalizedResponses = [];

          if (Array.isArray(storedResponses)) {
            // Check if this is the malformed format: [{"content": "{...}"}]
            if (storedResponses.length > 0 && storedResponses[0].content && typeof storedResponses[0].content === 'string') {
              // This is malformed - try to parse the nested JSON
              try {
                const nestedData = JSON.parse(storedResponses[0].content);
                if (nestedData.response_type === "multi" && Array.isArray(nestedData.responses)) {
                  normalizedResponses = nestedData.responses;
                } else {
                  // Fallback to original if nested parse fails
                  normalizedResponses = storedResponses;
                }
              } catch (nestedParseError) {
                console.warn("Failed to parse nested JSON content:", nestedParseError);
                normalizedResponses = storedResponses;
              }
            } else {
              // This is the correct format: direct array of responses
              normalizedResponses = storedResponses;
            }
          } else {
            // Single response object - wrap in array
            normalizedResponses = [storedResponses];
          }

          setResponses(normalizedResponses);
          setLoading(false);
          return;
        } catch (parseError) {
          console.warn("Failed to parse stored content:", parseError);
        }
      }

      // Check cache if not forcing
      if (!force) {
        const cached = getCached(key);
        if (cached) {
          setResponses(cached);
          setLoading(false);
          return;
        }
      }

      // Execute and store the tile content using the new API
      const res = await authFetch(`${API_BASE_URL}/api/dashboard/tiles/${rowState["UUID"] || rowState["uuid"]}/execute`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ variables: effectiveVars(varsForExecution), force: force })
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || "Execution error");

      let normalized = [];

      if (data.chart) {
        const rawOption = data.chart.option;
        const chartResponse = {
          type: "echart",
          title: data.chart.title || name || "Chart",
          option: rawOption || {}
        };
        normalized = [chartResponse];
      } else {
        normalized = Array.isArray(data?.responses) ? data.responses : [];
      }

      setResponses(normalized);
      putCache(key, normalized);

      // Update the row state with the new stored content
      // Support both old and new field names
      if (data.tile) {
        setRowState(prev => ({
          ...prev,
          stored_content: data.tile.stored_content,
          cached_result: data.tile.cached_result,
          content_type: data.tile.content_type,
          last_executed: data.tile.last_executed
        }));
      }
    } catch (e) {
      setErr(e?.message || String(e));
    } finally {
      setLoading(false);
    }
  };

  const { texts, tables, charts } = splitDetails(responses);
  const hasAny = charts.length > 0 || tables.length > 0 || texts.length > 0;

  const saveEdits = async (updated) => {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/dashboard/tiles/${rowState["UUID"] || rowState["uuid"]}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: updated.Name,
          description: updated.Description,
          variables: updated.Variables,
          query: updated.Query
        })
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || "Update failed");

      setRowState({
        UUID: rowState["UUID"] || rowState["uuid"],
        Name: updated.Name,
        Description: updated.Description,
        Variables: updated.Variables,
        Query: updated.Query
      });
      window.dispatchEvent(new Event("dashboard:refresh"));
      bustCache(cacheKeyForVars());
      setEditOpen(false);
    } catch (e) {
      alert(`Failed to save: ${e.message}`);
    }
  };

  const deleteTile = async () => {
    if (!window.confirm(`Delete tile "${name}"?`)) return;
    try {
      const res = await authFetch(`${API_BASE_URL}/api/dashboard/tiles/${rowState["UUID"] || rowState["uuid"]}`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" }
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || "Delete failed");

      window.dispatchEvent(new Event("dashboard:refresh"));
      if (typeof onTileDeleted === "function") {
        onTileDeleted(rowState["UUID"] || rowState["uuid"]);
      }
    } catch (e) {
      alert(`Failed to delete: ${e.message}`);
    }
  };

  const handleVariableKeyDown = (event, variableName) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const nextValue = event.target.value;
    const nextVars = { ...vars, [variableName]: nextValue };
    setVars(nextVars);
    runQuery({ force: true, variablesOverride: nextVars });
  };


  return (
    <>
      <div className="bg-white border rounded-lg shadow p-4 flex flex-col gap-3">
        {/* Header */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1">
            <div className="text-base font-semibold text-gray-800">{name}</div>
            {loading && (
              <div className="text-xs text-blue-600 mt-1">Loading content...</div>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setEditOpen(true)}
              className="p-2 rounded-md border bg-white hover:bg-gray-50"
              title="Edit tile"
            >
              <Pencil className="w-4 h-4 text-gray-600" />
            </button>

            <button
              onClick={deleteTile}
              className="p-2 rounded-md border bg-red-50 hover:bg-red-100"
              title="Delete tile"
            >
              <Trash className="w-4 h-4 text-red-600" />
            </button>


            {hasAny && (
              <button
                onClick={() => setModalOpen(true)}
                className="px-3 py-1.5 text-sm rounded-md border bg-white hover:bg-gray-50"
                title="View details"
              >
                Open details
              </button>
            )}

            <button
              onClick={() => runQuery({ force: true })}
              className="px-3 py-1.5 text-sm rounded-md border bg-white hover:bg-gray-50 disabled:opacity-50"
              disabled={loading}
            title="Execute query and update stored content"
          >
            {loading ? "Executing..." : "Refresh"}
          </button>

          </div>
        </div>

        {err && (
          <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-2">
            {err}
          </div>
        )}

        {variablesDecl.length > 0 && (
          <div className="grid gap-2 md:grid-cols-2">
            {variablesDecl.map((v) => (
              <label key={v} className="text-sm text-gray-700">
                <span className="text-xs font-semibold uppercase text-gray-500">
                  {v}
                </span>
                <input
                  className="mt-1 w-full border rounded px-3 py-2 text-sm"
                  value={vars[v] ?? ""}
                  onChange={(e) =>
                    setVars((prev) => ({ ...prev, [v]: e.target.value }))
                  }
                  onKeyDown={(e) => handleVariableKeyDown(e, v)}
                  placeholder={`Enter ${v}`}
                  disabled={loading}
                />
              </label>
            ))}
          </div>
        )}

        {/* ------------------ Hierarchical tile content ------------------ */}
        {!err && charts.length > 0 ? (
          <EChartRenderer option={charts[0].option} title={charts[0].title || ""} />
        ) : !err && tables.length > 0 ? (
          <div className="overflow-auto bg-white border rounded p-3 shadow-sm">
            {tables[0].title && <div className="font-medium mb-2">{tables[0].title}</div>}
            <table className="w-full text-sm text-left border-collapse">
              <thead className="bg-gray-100 border-b">
                <tr>
                  {(tables[0].headers || []).map((h, i) => (
                    <th key={i} className="px-3 py-2 border">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(tables[0].rows || []).slice(0, 5).map((row, rIdx) => (
                  <tr key={rIdx}>
                    {row.map((cell, cIdx) => (
                      <td key={cIdx} className="px-3 py-2 border">{String(cell)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : !err && texts.length > 0 ? (
          <div className="text-sm text-gray-800 bg-white border rounded p-3 shadow-sm whitespace-pre-wrap">
            {texts[0].content || texts[0].text || ""}
          </div>
        ) : !err && responses.length > 0 ? (
          <div className="text-sm text-gray-600 bg-gray-50 border rounded p-3">
            No chart/table/text could be shown.
          </div>
        ) : null}
      </div>

      {/* Details Modal */}
      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={name}>
        <div className="flex items-center gap-2 mb-4">
          <button
            onClick={runQuery}
            className="px-3 py-1.5 text-sm rounded-md bg-gray-900 text-white disabled:opacity-50"
            disabled={loading}
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
          {description && <span className="text-xs text-gray-500 italic">{description}</span>}
        </div>

        {/* Text */}
        {texts.length > 0 && (
          <section className="mb-6">
            <h4 className="text-base font-semibold mb-2 text-gray-800">Summary</h4>
            <div className="space-y-3">
              {texts.map((t, i) => (
                <div key={`text-${i}`} className="text-sm text-gray-800 bg-white border rounded p-3 shadow-sm whitespace-pre-wrap">
                  {t.content || t.text || ""}
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Tables */}
        {tables.length > 0 && (
          <section className="mb-6">
            <h4 className="text-base font-semibold mb-2 text-gray-800">Tables</h4>
            <div className="space-y-4">
              {tables.map((tbl, idx) => (
                <div key={`table-${idx}`} className="overflow-auto bg-white border rounded p-3 shadow-sm">
                  {tbl.title && <div className="font-medium mb-2">{tbl.title}</div>}
                  <table className="w-full text-sm text-left border-collapse">
                    <thead className="bg-gray-100 border-b">
                      <tr>
                        {(tbl.headers || []).map((h, i) => (
                          <th key={i} className="px-3 py-2 border">{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {(tbl.rows || []).map((row, rIdx) => (
                        <tr key={rIdx}>
                          {row.map((cell, cIdx) => (
                            <td key={cIdx} className="px-3 py-2 border">{String(cell)}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Charts */}
        {charts.length > 0 && (
          <section className="mb-2">
            <h4 className="text-base font-semibold mb-2 text-gray-800">Charts</h4>
            <div className="space-y-4">
              {charts.map((c, i) => (
                <EChartRenderer key={`modal-chart-${i}`} option={c.option} title={c.title || ""} />
              ))}
            </div>
          </section>
        )}

        {!texts.length && !tables.length && !charts.length && (
          <div className="text-sm text-gray-500">No additional details available for this tile.</div>
        )}
      </Modal>

      {/* Edit Modal */}
      <EditTileModal
        open={editOpen}
        onClose={() => setEditOpen(false)}
        initial={rowState}
        onSave={saveEdits}
      />
    </>
  );
}

/* ------------------------------ DashTiles Root ---------------------------- */
export default function DashTiles({ currentLabel, dashboardTiles = null, currentAgentId = null }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [bulkResetLoading, setBulkResetLoading] = useState(false);

  const dashboardSlug = slugify(currentLabel || "");

  const handleTileRemovedLocally = (tileId) => {
    if (!tileId) return;
    setRows((prev) =>
      prev.filter((row) => (row["UUID"] || row["uuid"]) !== tileId)
    );
  };

  const resetAllTiles = async () => {
    if (!window.confirm(`Reset all tiles for "${currentLabel}"? This will clear all stored content and re-execute all queries.`)) return;

    try {
      setBulkResetLoading(true);
      setErr("");

      const res = await authFetch(`${API_BASE_URL}/api/dashboard/tiles/reset-all`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_label: currentLabel })
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || "Bulk reset failed");

      // Trigger reload of tiles
      window.dispatchEvent(new Event("dashboard:refresh"));

      alert(`Successfully reset ${data.reset_count} tiles`);

    } catch (e) {
      setErr(e?.message || String(e));
      alert(`Failed to reset tiles: ${e.message}`);
    } finally {
      setBulkResetLoading(false);
    }
  };

  useEffect(() => {
    const handler = () => setReloadKey((k) => k + 1);
    window.addEventListener("dashboard:refresh", handler);
    return () => window.removeEventListener("dashboard:refresh", handler);
  }, []);

  const lastSelectionRef = useRef({ agentId: null, label: null });
  useEffect(() => {
    const last = lastSelectionRef.current;
    if (last.agentId === currentAgentId && last.label === currentLabel) {
      return;
    }
    lastSelectionRef.current = { agentId: currentAgentId, label: currentLabel };
    setRows([]);
    setErr("");
    setLoading(true);
    setReloadKey(0);
  }, [currentAgentId, currentLabel]);

  useEffect(() => {
    let cancelled = false;

    async function loadTiles() {
      const hasPropTiles = Array.isArray(dashboardTiles) && dashboardTiles.length > 0;
      const shouldUsePropTiles = hasPropTiles && reloadKey === 0;

      if (shouldUsePropTiles) {
        console.log("Prefilling dashboard tiles from Phase 1 context API");
        setRows(dashboardTiles);
        setLoading(false);
        return;
      }

      if (!currentAgentId) {
        setErr("No agent ID provided - cannot load dashboard tiles");
        setRows([]);
        setLoading(false);
        return;
      }

      console.log(`Fetching tiles using new API: /api/agents/${currentAgentId}/tiles`);
      setLoading(true);
      setErr("");

      try {
        const apiUrl = `${API_BASE_URL}/api/agents/${currentAgentId}/tiles`;
        const res = await authFetch(apiUrl);

        if (!res.ok) {
          throw new Error(`Failed to load dashboard tiles: ${res.status} ${res.statusText}`);
        }

        const tiles = await res.json();
        if (!cancelled) {
          setRows(tiles);
          setLoading(false);
          console.log(`Loaded ${tiles.length} tiles from new API`);
        }
      } catch (error) {
        console.error("Failed to load dashboard tiles:", error);
        if (!cancelled) {
          setErr(error.message || "Failed to load dashboard tiles");
          setRows([]);
          setLoading(false);
        }
      }
    }

    loadTiles();
    return () => {
      cancelled = true;
    };
  }, [dashboardSlug, currentLabel, currentAgentId, reloadKey, dashboardTiles]);

  if (loading) return <div className="p-4 text-sm text-gray-500">Loading dashboard...</div>;
  if (err) return <div className="p-4 text-sm text-red-600">{err}</div>;

  if (rows.length === 0) {
    return (
      <div className="p-6 border rounded-lg bg-gray-50 text-sm text-gray-600">
        No tiles for this agent yet.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Dashboard Header with Bulk Actions */}
      <div className="flex items-center justify-between">
        <button
          onClick={resetAllTiles}
          className="px-3 py-1.5 text-sm rounded-md border bg-yellow-50 hover:bg-yellow-100 text-yellow-700 disabled:opacity-50"
          disabled={bulkResetLoading || loading}
          title="Reset all tiles for this agent"
        >
          <RotateCcw className="w-4 h-4 inline mr-1" />
          {bulkResetLoading ? "Resetting..." : "Reset All Tiles"}
        </button>
      </div>

      {/* Error Display */}
      {err && (
        <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded p-3">
          {err}
        </div>
      )}

      {/* Tiles Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {rows.map((row, i) => {
          const defaults = extractDefaultsFromTemplate(row["Query"] || "");
          const variables = parseVariableList(row["Variables"]);
          variables.forEach((k) => {
            if (!(k in defaults)) defaults[k] = "";
          });

          const normalizedRow = {
            UUID: row["UUID"] || row["uuid"] || `${dashboardSlug}#${i}`,
            Name: row["Name"] || row["name"] || row["Data Analytics Dashboard Stuff"],
            Description: row["Description"] || row["description"],
            Variables: row["Variables"] || row["variables"],
            Query: row["Query"] || row["query"],
            stored_content: row["stored_content"],
            cached_result: row["cached_result"],
            content_type: row["content_type"],
            last_executed: row["last_executed"]
          };

          return (
            <Tile
              key={normalizedRow.UUID || i}
              row={normalizedRow}
              initialValues={defaults}
              rowIndex={i}
              dashboardSlug={dashboardSlug}
              onTileDeleted={handleTileRemovedLocally}
            />
          );
        })}
      </div>
    </div>
  );
}
