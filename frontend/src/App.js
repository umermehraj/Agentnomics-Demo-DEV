import { API_BASE_URL, SHOW_WORKFLOWS } from "./config/api";
import { useState, useEffect, useMemo } from "react";
import Sidebar from "./components/Sidebar";
import MainContent from "./components/MainContent";
import Papa from "papaparse";
import WorkflowViewer from "./components/WorkflowViewer";
import LoginPage from "./components/LoginPage";
import { buildApiUrl } from "./config/api";
import { useLocation, useNavigate } from "react-router-dom";
import applyServiceGrouping from "./utils/serviceGrouping";
import { authFetch, setAuthToken as setAuthTokenUtil, clearAuthToken } from "./utils/authClient";

function App() {
  const [selectedReport, setSelectedReport] = useState(null);
  const [csvData, setCsvData] = useState([]);
  const [columns, setColumns] = useState([]);
  const [chartData, setChartData] = useState([]);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [currentLabel, setCurrentLabel] = useState(null);
  const [currentAgentId, setCurrentAgentId] = useState(null); // NEW: Track current agent ID
  const [labelDescription, setLabelDescription] = useState("");
  const [labelTasks, setLabelTasks] = useState({ agent: [], report: [] });
  const [selection, setSelection] = useState({ type: "none", id: null, label: "" });
  const visibleTasks = useMemo(() => {
    if (selection?.type === "report") {
      if (labelTasks.report.length > 0) return labelTasks.report;
      if (labelTasks.agent.length > 0) return labelTasks.agent;
      return [];
    }
    return labelTasks.agent;
  }, [selection, labelTasks]);
  const [aiQuestion, setAiQuestion] = useState("");
  const [aiConversation, setAiConversation] = useState([]);
  const [aiMemory, setAiMemory] = useState([]);
  const [aiLoading, setAiLoading] = useState(false);
  const [agentLoading, setAgentLoading] = useState(false);
  const [showCategories, setShowCategories] = useState(false);
  const [sidebarSections, setSidebarSections] = useState([]);
  const [agentReady, setAgentReady] = useState(false);
  const [groupTables, setGroupTables] = useState([]);
  const [showRightPane, setShowRightPane] = useState(true);
  const [workflowFileUsed, setWorkflowFileUsed] = useState(null);
  const [dashboardTiles, setDashboardTiles] = useState([]);
  const [focusedAgentSlug, setFocusedAgentSlug] = useState(null);
  const [pendingReportIds, setPendingReportIds] = useState([]);
  const [authToken, setAuthToken] = useState(() => localStorage.getItem("authToken"));
  const [currentUser, setCurrentUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState("");
  const [showAdminPanel, setShowAdminPanel] = useState(false);
  const [adminAgents, setAdminAgents] = useState([]);
  const [adminTagsCatalog, setAdminTagsCatalog] = useState([]);
  const [adminPanelLoading, setAdminPanelLoading] = useState(false);
  const [adminPanelError, setAdminPanelError] = useState("");
  const [adminAccessDrafts, setAdminAccessDrafts] = useState({});
  const [adminSavingId, setAdminSavingId] = useState(null);
  const location = useLocation();
  const navigate = useNavigate();
  const slugify = (str) =>
    (str || "").toLowerCase().replace(/\s+/g, "-").replace(/[^\w\-]/g, "");
  const filteredSections = useMemo(() => {
    if (!focusedAgentSlug) {
      return sidebarSections;
    }
    const filtered = sidebarSections.filter((sec) => {
      const label = sec?.label || "";
      if (!label) return false;
      const sectionSlug = slugify(label);
      return sectionSlug === focusedAgentSlug || label === focusedAgentSlug;
    });
    return filtered.length > 0 ? filtered : sidebarSections;
  }, [sidebarSections, focusedAgentSlug]);
  const [currentView, setCurrentView] = useState("dashboard"); // "dashboard" or "workflows"
  const MAX_MEMORY_MESSAGES = 12;
  const shouldKeepForHistory = (entry) => {
    if (!entry || !entry.content) return false;
    const text = String(entry.content).toLowerCase();
    // Drop noisy/error lines so stale failures (e.g., missing credentials) don't pollute new turns.
    const errorHints = [
      "error",
      "credential",
      "unable to locate",
      "failed to fetch",
      "could not load",
    ];
    if (errorHints.some((hint) => text.includes(hint))) return false;
    return true;
  };

  const trimMemory = (entries = []) =>
    entries
      .map((entry) => ({
        role: entry.role,
        content: typeof entry.content === "string" ? entry.content.trim() : "",
      }))
      .filter((entry) => entry.role && entry.content && shouldKeepForHistory(entry))
      .slice(-MAX_MEMORY_MESSAGES);

  const buildHistoryPayload = (previous = [], nextUserMessage = "") => {
    const base = trimMemory(previous);
    if (!nextUserMessage.trim()) return base;
    return trimMemory([...base, { role: "user", content: nextUserMessage.trim() }]);
  };

  const buildAssistantMemoryEntry = (responses = []) => {
    if (!Array.isArray(responses)) return null;
    const textParts = responses
      .map((r) => {
        if (!r) return "";
        if (typeof r === "string") return r;
        if (r.text) return r.text;
        if (r.content) return r.content;
        if (r.type === "table" && r.title) return `Table: ${r.title}`;
        if (r.type === "echart" && r.title) return `Chart: ${r.title}`;
        return "";
      })
      .filter((part) => typeof part === "string" && part.trim().length > 0);
    if (textParts.length === 0) return null;
    return { role: "assistant", content: textParts.join("\n") };
  };

  // Normalize dashboard tile variables coming from various backend shapes (dict, list, string).
  const normalizeTileVariables = (rawVars) => {
    if (!rawVars) return "";
    if (Array.isArray(rawVars)) {
      return rawVars.map((v) => String(v).trim()).filter(Boolean).join(", ");
    }
    if (typeof rawVars === "string") {
      const trimmed = rawVars.trim();
      if (!trimmed) return "";
      try {
        const parsed = JSON.parse(trimmed);
        return normalizeTileVariables(parsed);
      } catch (_) {
        return trimmed
          .split(/[,|]/)
          .map((v) => v.trim())
          .filter(Boolean)
          .join(", ");
      }
    }
    if (typeof rawVars === "object") {
      return Object.keys(rawVars)
        .map((k) => String(k).trim())
        .filter(Boolean)
        .join(", ");
    }
    return "";
  };

  // Always clear conversational memory when switching agents so contexts do not leak.
  useEffect(() => {
    setAiMemory([]);
  }, [currentAgentId]);

  useEffect(() => {
    setAuthTokenUtil(authToken);
  }, [authToken]);

  useEffect(() => {
    const loadCurrentUser = async () => {
      if (!authToken) {
        setCurrentUser(null);
        setAuthLoading(false);
        return;
      }
      try {
        setAuthLoading(true);
        const res = await authFetch(`${API_BASE_URL}/api/auth/me`);
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const data = await res.json();
        setCurrentUser(data.user);
        setAuthError("");
      } catch (err) {
        console.error("Auth me failed:", err);
        setCurrentUser(null);
        setAuthError("Please sign in to continue.");
        localStorage.removeItem("authToken");
        setAuthToken(null);
      } finally {
        setAuthLoading(false);
      }
    };
    loadCurrentUser();
  }, [authToken]);

  useEffect(() => {
    if (!showAdminPanel || !currentUser || currentUser.role !== "admin") {
      return;
    }
    const loadAdminAgents = async () => {
      setAdminPanelLoading(true);
      try {
        const res = await authFetch(`${API_BASE_URL}/api/admin/agents`);
        if (!res.ok) {
            throw new Error(`HTTP ${res.status}`);
        }
        const data = await res.json();
        setAdminAgents(data.agents || []);
        setAdminTagsCatalog(data.available_tags || []);
        const drafts = {};
        (data.agents || []).forEach((agent) => {
          drafts[agent.id] = (agent.access_tags || []).join(", ");
        });
        setAdminAccessDrafts(drafts);
        setAdminPanelError("");
      } catch (err) {
        setAdminPanelError(err.message || "Failed to load admin data");
      } finally {
        setAdminPanelLoading(false);
      }
    };
    loadAdminAgents();
  }, [showAdminPanel, currentUser]);


  useEffect(() => {
    if (!currentUser || !authToken) {
      return;
    }
    const loadSidebar = async () => {
      try {
        // Use new Phase 1 API endpoint
        const res = await authFetch(`${API_BASE_URL}/api/agents`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const agents = await res.json();

        // Transform Phase 1 hierarchical structure to sidebar format
        const transformedSections = agents.map(agent => {
          const section = {
            id: agent.id,
            label: agent.name,
            icon: agent.icon || "FileChartColumn",
            description: agent.description,
            items: agent.items || [], // Preserve items from API response
            children: []
          };

          // Map children (level 1 agents)
          if (agent.children && agent.children.length > 0) {
            section.children = agent.children.map(child => ({
              id: child.id,
              label: child.name,
              icon: child.icon || "FileChartColumn",
              description: child.description,
              items: child.items || [] // Preserve items from API response
            }));
          }

          return section;
        });

        setSidebarSections(applyServiceGrouping(transformedSections));
      } catch (err) {
        const message = String(err || "");
        if (message.includes("401")) {
          console.warn("Agents request unauthorized, retrying shortly");
          setTimeout(() => {
            window.dispatchEvent(new Event("sidebar:refresh"));
          }, 300);
          return;
        }
        console.warn("Phase 1 API fetch failed, falling back to old API:", err);
        try {
          const res = await authFetch(`${API_BASE_URL}/api/sidebar`);
          const data = await res.json();
          setSidebarSections(applyServiceGrouping(data));
        } catch (fallbackErr) {
          console.warn("Old API failed, falling back to JSON:", fallbackErr);
          try {
            const res = await fetch("/config/sidebar_config.json");
            const data = await res.json();
            setSidebarSections(applyServiceGrouping(data));
          } catch (jsonErr) {
            console.error("Failed to load sidebar from all sources:", jsonErr);
            setSidebarSections([]);
          }
        }
      }
    };

    loadSidebar();
    window.addEventListener("sidebar:refresh", loadSidebar);
    return () => window.removeEventListener("sidebar:refresh", loadSidebar);
  }, [currentUser, authToken]);


  useEffect(() => {
    const handler = async () => {
      const activeReportId =
        selection?.type === "report" ? selection.id : selectedReport?.id ?? null;

      if (currentAgentId) {
        const caqs = await loadCaqTasks(currentAgentId, {
          reportId: activeReportId,
        });
        if (caqs.length) {
          setLabelTasks(splitTasksByScope(caqs, activeReportId ? "report" : "agent"));
          setWorkflowFileUsed(null);
          return;
        }
      }

      if (!currentLabel) return;

      const fallbackOrder = [
        slugify(currentLabel),
        slugify(selection?.label || ""),
      ];

      const { data, file } = await fetchWorkflowFile(fallbackOrder);
      setLabelTasks(splitTasksByScope(Array.isArray(data) ? data : [], activeReportId ? "report" : "agent"));
      setWorkflowFileUsed(file || null);
    };

    window.addEventListener("workflow:refresh", handler);
    return () => window.removeEventListener("workflow:refresh", handler);
  }, [currentAgentId, currentLabel, selection, selectedReport]);

  // Listen for navigate:workflows event
  useEffect(() => {
    const handler = (event) => {
      setCurrentView("workflows");
    };

    window.addEventListener("navigate:workflows", handler);
    return () => window.removeEventListener("navigate:workflows", handler);
  }, []);


  useEffect(() => {
    if (csvData.length > 0) {
      const formattedData = csvData.map((row, index) => ({
        name: `Item ${index + 1}`,
        price: parseFloat(row["Price (USD)"]) || 0,
        leadTime: parseInt(row["Lead Time (Days)"]) || 0
      }));
      setChartData(formattedData);
    }
  }, [csvData]);


  useEffect(() => {
    const { selectedAgent, selectedReportIds } = location.state || {};
    if (!selectedAgent && !selectedReportIds) {
      return;
    }

    if (selectedAgent) {
      const normalizedSlug = slugify(selectedAgent);
      setFocusedAgentSlug((prev) =>
        prev === normalizedSlug ? prev : normalizedSlug
      );
    }

    if (selectedReportIds) {
      const normalizedIds = (Array.isArray(selectedReportIds)
        ? selectedReportIds
        : [selectedReportIds]
      ).filter((id) => id !== null && id !== undefined);
      setPendingReportIds(normalizedIds);
    } else {
      setPendingReportIds([]);
    }

    navigate(".", { replace: true, state: {} });
  }, [location.state, navigate]);

  useEffect(() => {
    if (!focusedAgentSlug || sidebarSections.length === 0) {
      return;
    }

    const found = sidebarSections.find((sec) => {
      if (!sec) return false;
      const label = sec.label || "";
      if (!label) return false;
      const sectionSlug = slugify(label);
      return sectionSlug === focusedAgentSlug || label === focusedAgentSlug;
    });

    if (!found) {
      return;
    }

    const run = async () => {
      const needsContext =
        selection.type !== "agent" || selection.id !== found.id;

      if (needsContext) {
        setSelection({ type: "agent", id: found.id, label: found.label });
        await handleSectionSelection(found);
      }

      if (pendingReportIds.length === 0) {
        return;
      }

      const availableReports = extractAllReportItems(found);
      const normalizedIds = pendingReportIds
        .map((id) => (Number.isFinite(Number(id)) ? Number(id) : id))
        .filter((id) => id !== null && id !== undefined);

      let targetReport = null;
      for (const candidate of normalizedIds) {
        targetReport = availableReports.find((item) => item.id === candidate);
        if (targetReport) break;
      }

      if (!targetReport) {
        targetReport = availableReports.find((item) =>
          pendingReportIds.some((raw) => String(item.id) === String(raw))
        );
      }

      if (targetReport) {
        await handleReportSelection(targetReport);
      }

      setPendingReportIds([]);
    };

    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusedAgentSlug, sidebarSections, pendingReportIds]);



const generateSafeColumns = (rawHeaders = [], fallbackRow = []) => {
    const headers = [];
    const seen = {};
    rawHeaders.forEach((h, i) => {
      let key = h?.trim();
      if (!key) key = `col_${i}`;
      if (seen[key]) {
        seen[key]++;
        key = `${key}_${seen[key]}`;
      } else {
        seen[key] = 1;
      }
      headers.push({ Header: h?.trim() || "", accessor: key });
    });
    if (headers.length === 0 && fallbackRow.length > 0) {
      fallbackRow.forEach((_, i) => {
        headers.push({ Header: "", accessor: `col_${i}` });
      });
    }
  return headers;
};

const mapCaqResponseToTasks = (payload = []) => {
  const tasks = [];

  const appendFromCategories = (categoryList = [], scope = "agent") => {
    if (!Array.isArray(categoryList)) return;
    categoryList.forEach((categoryObj = {}) => {
      const normalizedCategory =
        categoryObj.category || categoryObj.Category || "General";
      if (!Array.isArray(categoryObj.caqs)) {
        return;
      }

      categoryObj.caqs.forEach((caq) => {
        if (!caq) return;
        tasks.push({
          id: caq.id,
          caqId: caq.id,
          Task: caq.name || "(Untitled Question)",
          Description: caq.prompt || "",
          Category: caq.category || normalizedCategory || "General",
          source: "caq",
          scope,
          agentId: caq.agent_id ?? null,
          reportId: caq.report_id ?? null,
          order_index:
            typeof caq.order_index === "number" ? caq.order_index : null,
          variables: caq.variables || {},
        });
      });
    });
  };

  if (Array.isArray(payload)) {
    appendFromCategories(payload, "agent");
    return tasks;
  }

  if (payload && typeof payload === "object") {
    appendFromCategories(payload.agent, "agent");
    appendFromCategories(payload.report, "report");
  }

  return tasks;
};

const splitTasksByScope = (tasks = [], defaultScope = "agent") => {
  const buckets = { agent: [], report: [] };
  tasks.forEach((task) => {
    const scope =
      task.scope === "report"
        ? "report"
        : task.scope === "agent"
        ? "agent"
        : defaultScope;
    buckets[scope].push({ ...task, scope });
  });
  return buckets;
};
const fetchWorkflowFile = async (agentLabel, reportTitle = null) => {
    try {
      let dbUrl = `${API_BASE_URL}/api/common-prompts?agent_label=${encodeURIComponent(agentLabel)}`;
      if (reportTitle) {
        dbUrl += `&report_title=${encodeURIComponent(reportTitle)}`;
      }

      const dbRes = await authFetch(dbUrl);
      if (dbRes.ok) {
        const prompts = await dbRes.json();
        if (prompts && prompts.length > 0) {
          const data = prompts.map((p) => ({
            id: p.id,
            Task: p.name || "(Untitled)",
            Description: p.prompt_text,
            source: "common-prompt",
            promptId: p.id,
            workflowSource: "database",
            workflowFile: p.workflow_file || null,
          }));
          return { data, file: null, source: "database" };
        }
      }
    } catch (err) {
      console.warn("DB common prompts fetch failed:", err);
    }

    // Fallback to original CSV file approach
    const candidates = Array.isArray(agentLabel) ? agentLabel : [agentLabel];
    for (const name of candidates) {
      const url = `/workflows/${name}.csv`;
      try {
        const res = await fetch(url);
        if (!res.ok) continue;

        const text = await res.text();
        if (text.startsWith("<!DOCTYPE html") || text.trim().length === 0) continue;

        const parsed = Papa.parse(text, { header: true, skipEmptyLines: true });

        const hasValidData = parsed?.data?.some(
          (row) => Object.values(row).some((val) => val && String(val).trim() !== "")
        );

          if (hasValidData) {
            const workflowPath = `workflows/${name}.csv`;
            const normalizedData = parsed.data.map((row) => ({
              ...row,
              source: "csv",
              workflowFile: workflowPath,
            }));
            return {
              data: normalizedData,
              file: workflowPath,
              source: 'csv'
            };
          }
      } catch {}
  }
  return { data: [], file: null, source: 'none' };
};

const loadCaqTasks = async (agentId, options = {}) => {
  if (!agentId) return [];
  try {
    const params = new URLSearchParams();
    if (options.reportId) {
      params.append("report_id", options.reportId);
    }
    if (options.includeAgent === false) {
      params.append("include_agent", "false");
    }

    const query = params.toString() ? `?${params.toString()}` : "";
    const res = await authFetch(`${API_BASE_URL}/api/agents/${agentId}/caqs${query}`);
    if (!res.ok) {
      console.warn(" CAQs fetch failed:", res.status);
      return [];
    }
    const payload = await res.json();
    return mapCaqResponseToTasks(payload);
  } catch (err) {
    console.warn(" CAQs fetch error:", err);
    return [];
  }
};

  const handleAdminDraftChange = (agentId, value) => {
    setAdminAccessDrafts((prev) => ({ ...prev, [agentId]: value }));
  };

  const handleLoginSuccess = (payload) => {
    if (!payload?.token || !payload?.user) {
      setAuthError("Unexpected login response. Please try again.");
      return;
    }
    setAuthTokenUtil(payload.token);
    localStorage.setItem("authToken", payload.token);
    setAuthToken(payload.token);
    setCurrentUser(payload.user);
    setAuthError("");
  };

  const handleLogout = async () => {
    try {
      await authFetch(`${API_BASE_URL}/api/auth/logout`, {
        method: "POST",
      });
    } catch (err) {
      console.warn("Logout warning:", err);
    } finally {
      clearAuthToken();
      localStorage.removeItem("authToken");
      localStorage.removeItem("authenticated");
      setAuthToken(null);
      setCurrentUser(null);
      setAuthError("");
      setShowAdminPanel(false);
      setAdminAgents([]);
      setAdminTagsCatalog([]);
      setAdminAccessDrafts({});
      setAdminPanelError("");
    }
  };

  const isAdmin = currentUser?.role === "admin";


const handleReportSelection = async (report) => {
  setAgentReady(false);
  setAgentLoading(true);
  const isServiceGroup =
    Boolean(report?.isServiceGroup) &&
    Array.isArray(report?.reports) &&
    report.reports.length > 0;
  const targetReports = isServiceGroup ? report.reports : [report];

  const buildPreviewTable = (previewEntry, childItem) => {
    if (!previewEntry?.preview_data) {
      return null;
    }
    const rawColumns = previewEntry.preview_data.columns || [];
    const firstRow = previewEntry.preview_data.rows?.[0]
      ? Object.values(previewEntry.preview_data.rows[0])
      : [];
    const cols = generateSafeColumns(rawColumns, firstRow);
    const normalizedRows = (previewEntry.preview_data.rows || []).map((row) => {
      if (Array.isArray(row)) {
        return row.reduce((acc, value, idx) => {
          const accessor = cols[idx]?.accessor || `col_${idx}`;
          acc[accessor] = value;
          return acc;
        }, {});
      }
      const normalizedRow = {};
      rawColumns.forEach((originalName, idx) => {
        const accessor = cols[idx]?.accessor || originalName?.trim() || `col_${idx}`;
        if (row && Object.prototype.hasOwnProperty.call(row, originalName)) {
          normalizedRow[accessor] = row[originalName];
        } else if (originalName) {
          const trimmed = originalName.trim();
          if (row && Object.prototype.hasOwnProperty.call(row, trimmed)) {
            normalizedRow[accessor] = row[trimmed];
          } else if (row && Object.prototype.hasOwnProperty.call(row, cols[idx]?.Header)) {
            normalizedRow[accessor] = row[cols[idx].Header];
          } else {
            normalizedRow[accessor] = null;
          }
        } else {
          normalizedRow[accessor] = null;
        }
      });
      return normalizedRow;
    });

    return {
      id: previewEntry.id,
      title:
        childItem?.sap_context?.entity_set_label ||
        childItem?.title ||
        previewEntry.title,
      columns: cols,
      data: normalizedRows,
      sapContext: childItem?.sap_context || previewEntry.sap_context || null,
    };
  };

  const buildFallbackTableFromFile = async (childItem) => {
    const filePath = childItem?.file;
    if (!filePath) {
      return null;
    }

    try {
      const normalizedPath = filePath.startsWith("http")
        ? filePath
        : `${API_BASE_URL}${
            filePath.startsWith("/") ? filePath : `/${filePath}`
          }`;
      const response = await fetch(normalizedPath, { credentials: "include" });
      if (!response.ok) {
        console.warn(
          ` CSV fallback request failed (${response.status}) for ${childItem.title}`
        );
        return null;
      }

      const csvText = await response.text();
      const parsed = Papa.parse(csvText, {
        header: true,
        skipEmptyLines: true,
        preview: 200,
      });

      const rows = Array.isArray(parsed.data)
        ? parsed.data.filter((row) => row && Object.keys(row).length > 0)
        : [];
      const rawColumns =
        (parsed.meta?.fields && parsed.meta.fields.length > 0 && parsed.meta.fields) ||
        (rows.length > 0 ? Object.keys(rows[0]) : []);

      if (!rawColumns || rawColumns.length === 0) {
        return null;
      }

      const firstRow = rows.length > 0 ? rawColumns.map((col) => rows[0][col]) : [];
      const cols = generateSafeColumns(rawColumns, firstRow);
      const normalizedRows = rows.map((row) => {
        const normalized = {};
        rawColumns.forEach((originalName, idx) => {
          const accessor = cols[idx]?.accessor || originalName || `col_${idx}`;
          if (row && Object.prototype.hasOwnProperty.call(row, originalName)) {
            normalized[accessor] = row[originalName];
          } else if (
            cols[idx]?.Header &&
            row &&
            Object.prototype.hasOwnProperty.call(row, cols[idx].Header)
          ) {
            normalized[accessor] = row[cols[idx].Header];
          } else if (row && Object.prototype.hasOwnProperty.call(row, accessor)) {
            normalized[accessor] = row[accessor];
          } else {
            normalized[accessor] = null;
          }
        });
        return normalized;
      });

      return {
        id: childItem.id,
        title:
          childItem?.sap_context?.entity_set_label ||
          childItem?.title ||
          childItem?.name ||
          "Dataset",
        columns: cols,
        data: normalizedRows,
        sapContext: childItem?.sap_context || null,
        source: "csv-fallback",
      };
    } catch (error) {
      console.warn(
        ` CSV fallback failed for ${childItem?.title || "report"}:`,
        error
      );
      return null;
    }
  };

  const applyFallbackOnly = async () => {
    if (isServiceGroup) {
      const tables = [];
      for (const child of targetReports) {
        const table = await buildFallbackTableFromFile(child);
        if (table) {
          tables.push(table);
        }
      }
      setGroupTables(tables);
      setCsvData([]);
      setColumns([]);
      return tables.length > 0;
    }

    const table = await buildFallbackTableFromFile(report);
    if (table) {
      setCsvData(table.data);
      setColumns(table.columns);
      setGroupTables([table]);
      return true;
    }

    setCsvData([]);
    setColumns([]);
    return false;
  };

  // Find agent_id for this report
  let foundAgentId = null;
  let foundLabel = null;

    for (const section of sidebarSections) {
      if (section.items?.some((item) => item.id === report.id)) {
        foundAgentId = section.id;
        foundLabel = section.label;
        break;
      }
      if (section.children) {
        for (const child of section.children) {
          if (child.items?.some((item) => item.id === report.id)) {
            foundAgentId = child.id;
            foundLabel = child.label;
            break;
          }
        }
      }
    }

    if (!foundAgentId) {
      console.error(` Could not find agent_id for report ${report.title}`);
      setAgentReady(true);
    setAgentLoading(false);
    return;
  }

    const reportAgentSlug = slugify(foundLabel || "");
    if (reportAgentSlug) {
      setFocusedAgentSlug((prev) =>
        prev === reportAgentSlug ? prev : reportAgentSlug
      );
    }

  setSelectedReport(report);
  setCurrentLabel(foundLabel);
  setCurrentAgentId(foundAgentId);
  setAiConversation([]);
  setAiMemory([]);
  setGroupTables([]);
  if (isServiceGroup) {
    setSelection({ type: "group", id: report.id, label: report.title });
  } else {
    setSelection({ type: "report", id: report.id, label: report.title });
  }

    try {
      //  USE NEW SPLIT API ENDPOINTS - context + preview + CAQs for sub-agents
      console.log(` Calling Phase 1 split APIs for report agent: ${foundAgentId}`);

      // 1. Get basic agent context (agent + reports metadata)
      const contextRes = await authFetch(`${API_BASE_URL}/api/agents/${foundAgentId}/context`);
      if (!contextRes.ok) {
        throw new Error(`Failed to load agent context: ${contextRes.status}`);
      }
      const context = await contextRes.json();
      console.log(' Phase 1 context received for report:', context);

      // Extract agent info
      setLabelDescription(context.agent.description || "");

      // 2. Get preview data for sub-agents (level > 0)
      console.log(` Fetching preview data for agent: ${foundAgentId}`);
      const previewRes = await authFetch(`${API_BASE_URL}/api/agents/${foundAgentId}/preview`);
      if (previewRes.ok) {
        const previewData = await previewRes.json();
        console.log(' Preview data received:', previewData);

        const previewReports = Array.isArray(previewData)
          ? previewData
          : Array.isArray(previewData?.reports)
            ? previewData.reports
            : [];

        const resolveTableForReport = async (childItem) => {
          const previewEntry = previewReports.find((r) => r.id === childItem.id);
          const previewTable = buildPreviewTable(previewEntry, childItem);
          if (previewTable) {
            return previewTable;
          }
          return await buildFallbackTableFromFile(childItem);
        };

        if (isServiceGroup) {
          const tables = [];
          for (const child of targetReports) {
            const table = await resolveTableForReport(child);
            if (table) {
              tables.push(table);
            }
          }

          if (tables.length === 0) {
            console.warn(` No preview data found for service ${report.title}`);
          }

          setGroupTables(tables);
          setCsvData([]);
          setColumns([]);
        } else {
          const table = await resolveTableForReport(report);
          if (table) {
            setCsvData(table.data);
            setColumns(table.columns);
            setGroupTables([table]);
          } else {
            console.warn(` No preview data found for report ${report.title}`);
            setCsvData([]);
            setColumns([]);
          }
        }
    } else if (previewRes.status === 404) {
      console.log(' No preview data available (main agent - level 0)');
      await applyFallbackOnly();
      } else {
        console.warn(' Preview fetch failed:', previewRes.status);
        await applyFallbackOnly();
      }

      // 3. Get CAQs for this agent
      const caqs = await loadCaqTasks(foundAgentId, { reportId: report.id });
      if (caqs.length > 0) {
        setLabelTasks(splitTasksByScope(caqs, "report"));
        setWorkflowFileUsed(null);
      } else {
        const fallbackOrder = [
          slugify(foundLabel || ""),
          slugify(report.title || ""),
        ];
        const { data, file } = await fetchWorkflowFile(fallbackOrder);
        setLabelTasks(splitTasksByScope(Array.isArray(data) ? data : [], "report"));
        setWorkflowFileUsed(file || null);
      }

      console.log(` Loaded report ${report.title} with ${caqs.length} CAQs using split APIs`);

    } catch (err) {
      console.error(" Error loading report context:", err);
      setAiConversation([{
        sender: "ai",
        text: ` Failed to load report context: ${err.message}. Please try again.`
      }]);
    } finally {
      setTimeout(() => {
        setAgentReady(true);
        setAgentLoading(false);
      }, 1000);
    }
  };

  const handleAdminAccessSave = async (agentId) => {
    const draft = adminAccessDrafts[agentId] ?? "";
    const tags = draft
      .split(",")
      .map((tag) => tag.trim().toLowerCase())
      .filter((tag, index, arr) => tag && arr.indexOf(tag) === index);
    setAdminSavingId(agentId);
    try {
      const res = await authFetch(`${API_BASE_URL}/api/admin/agents/${agentId}/access`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ access_tags: tags }),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const data = await res.json();
      const updatedTags = data.access_tags || [];
      setAdminAccessDrafts((prev) => ({ ...prev, [agentId]: updatedTags.join(", ") }));
      setAdminAgents((prev) =>
        prev.map((agent) => (agent.id === agentId ? { ...agent, access_tags: updatedTags } : agent))
      );
    } catch (err) {
      alert(`Failed to update access: ${err.message}`);
    } finally {
      setAdminSavingId(null);
    }
  };


  const askAIWithStructuredResponse = async (question) => {
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion) return;

    // Check if we have an agent_id set
    if (!currentAgentId) {
      setAiConversation((prev) => [...prev,
        { sender: "user", text: trimmedQuestion },
        { sender: "ai", text: " Please select an agent first." }
      ]);
      setAiQuestion("");
      return;
    }

    const historyForRequest = buildHistoryPayload(aiMemory, trimmedQuestion);
    setAiConversation((prev) => [...prev, { sender: "user", text: trimmedQuestion }]);
    setAiQuestion("");
    setAiLoading(true);
    setAiMemory(historyForRequest);

    try {
      const res = await authFetch(buildApiUrl("/user_query"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: trimmedQuestion,
          agent_id: currentAgentId,  // NEW: Pass agent_id
          history: historyForRequest,
        })
      });
      const data = await res.json();
      if (data.responses && Array.isArray(data.responses)) {
        for (const r of data.responses) {
          setAiConversation((prev) => [...prev, { sender: "ai", ...r }]);
        }
        const assistantMemory = buildAssistantMemoryEntry(data.responses);
        if (assistantMemory) {
          setAiMemory((prev) => trimMemory([...prev, assistantMemory]));
        }
      } else if (data.error) {
        setAiConversation((prev) => [...prev, { sender: "ai", text: `Error: ${data.error}` }]);
      }
    } catch (err) {
      setAiConversation((prev) => [...prev, { sender: "ai", text: "Error contacting organizer." }]);
    } finally {
      setAiLoading(false);
    }
  };

const extractAllReportItems = (sectionOrGroup) => {
  const collected = [];

  if (Array.isArray(sectionOrGroup?.items)) {
    sectionOrGroup.items.forEach((item) => {
      collected.push(item);
      if (item?.isServiceGroup && Array.isArray(item.reports)) {
        collected.push(...item.reports);
      }
    });
  }

  if (Array.isArray(sectionOrGroup?.children)) {
    for (const child of sectionOrGroup.children) {
      collected.push(...extractAllReportItems(child));
    }
  }

  return collected;
};

  const handleAgentFocus = (agentId, agentName) => {
    const agentSlug = slugify(agentName || "");
    if (agentSlug) {
      setFocusedAgentSlug((prev) =>
        prev === agentSlug ? prev : agentSlug
      );
    }
    setPendingReportIds([]);
    setSelection({ type: "agent", id: agentId, label: agentName });
  };

  const handleSectionSelection = async (section) => {
    setAgentReady(false);
    setAgentLoading(true);

    const agentId = section.id;
    const label = section.label;
    const sectionSlug = slugify(label || "");
    if (sectionSlug) {
      setFocusedAgentSlug((prev) =>
        prev === sectionSlug ? prev : sectionSlug
      );
    }

    setSelectedReport(null);
    setCurrentLabel(label);
    setCurrentAgentId(agentId);  // NEW: Set current agent ID
    setLabelDescription(section.description || "");
    setCsvData([]);
    setColumns([]);
    setChartData([]);
    setAiConversation([]);
    setAiMemory([]);

    try {
      //  USE NEW SPLIT API ENDPOINTS - context + dashboards + CAQs
      console.log(' Calling Phase 1 split APIs for agent:', agentId);

      // 1. Get basic agent context (agent + reports)
      const contextRes = await authFetch(`${API_BASE_URL}/api/agents/${agentId}/context`);
      if (!contextRes.ok) {
        throw new Error(`Failed to load agent context: ${contextRes.status}`);
      }
      const context = await contextRes.json();
      console.log(' Phase 1 context received:', context);

      // Extract agent info
      setLabelDescription(context.agent.description || "");

      // Extract and process reports
      const tables = [];
      if (context.reports && context.reports.length > 0) {
        for (const report of context.reports) {
          // Note: Context API no longer includes preview_data
          // Preview data will be loaded separately for sub-agents
        }
      }
      setGroupTables(tables);

      // 2. Get CAQs for this agent (all agent levels)
      const caqs = await loadCaqTasks(agentId);
      if (caqs.length > 0) {
        setLabelTasks(splitTasksByScope(caqs, "agent"));
        setWorkflowFileUsed(null);
      } else {
        const fallbackOrder = [
          slugify(label || ""),
          slugify(selection?.label || "")
        ];
        const { data, file } = await fetchWorkflowFile(fallbackOrder);
        setLabelTasks(splitTasksByScope(Array.isArray(data) ? data : [], "agent"));
        setWorkflowFileUsed(file || null);
      }

      // 3. Get dashboards for main agents only (level 0)
      console.log(' Fetching dashboards for agent:', agentId);
      const dashboardsRes = await authFetch(`${API_BASE_URL}/api/agents/${agentId}/dashboards`);
      const tiles = [];
      if (dashboardsRes.ok) {
        const dashboardsData = await dashboardsRes.json();
        console.log(' Dashboards received:', dashboardsData);

        // FIXED: Backend returns { tabs: [...] } directly, not { dashboards: { tabs: [...] } }
        if (dashboardsData.tabs && Array.isArray(dashboardsData.tabs)) {
          for (const tab of dashboardsData.tabs) {
            if (tab.groups && Array.isArray(tab.groups)) {
              for (const group of tab.groups) {
                if (group.tiles && Array.isArray(group.tiles)) {
                  for (const tile of group.tiles) {
                    tiles.push({
                      UUID: tile.uuid,
                      Name: tile.name,
                      Description: tile.description || '',
                      Variables: normalizeTileVariables(tile.variables),
                      Query: tile.query_text || tile.query || '',
                      stored_content: tile.cached_result || null,
                      content_type: tile.chart_type || tile.content_type || null,
                      last_executed: tile.last_executed || tile.cache_expires_at || null
                    });
                  }
                }
              }
            }
          }
        }
      } else if (dashboardsRes.status === 404) {
        console.log(' No dashboards available (sub-agent or no dashboards)');
      } else {
        console.warn(' Dashboards fetch failed:', dashboardsRes.status);
      }
      setDashboardTiles(tiles);
      console.log(' Extracted', tiles.length, 'dashboard tiles from split APIs');

    } catch (err) {
      console.error(" Error loading agent context:", err);
      console.error(" Error stack:", err.stack);

      // Show error to user
      setAiConversation([{
        sender: "ai",
        text: ` Failed to load agent context: ${err.message}. Please try again.`
      }]);
    } finally {
      setTimeout(() => {
        setAgentReady(true);
        setAgentLoading(false);
      }, 1000);
    }
  };


  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 text-gray-600">
        Checking your workspace access
      </div>
    );
  }

  if (!currentUser) {
    return <LoginPage onSuccess={handleLoginSuccess} infoMessage={authError} />;
  }

  if (SHOW_WORKFLOWS && currentView === "workflows") {
    const WorkflowsPage = require("./components/WorkflowsPage").default;
    return <WorkflowsPage onBackToDashboard={() => setCurrentView("dashboard")} />;
  }

  const middleWidthClass = showRightPane ? "md:w-[60%]" : "md:w-[85%]";

  return (
    <div className="min-h-screen flex flex-col bg-white">
      <header className="flex items-center justify-between px-4 py-3 border-b border-gray-200 bg-white">
        <div>
          <p className="text-xs text-gray-500">Signed in as</p>
          <p className="text-base font-semibold text-gray-900">
            {currentUser.full_name || currentUser.email}
            {isAdmin && (
              <span className="ml-2 text-xs font-semibold text-blue-600 bg-blue-50 px-2 py-0.5 rounded-full">
                Admin
              </span>
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {isAdmin && (
            <button
              onClick={() => setShowAdminPanel(true)}
              className="inline-flex items-center rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-100"
            >
              Admin Panel
            </button>
          )}
          <button
            onClick={handleLogout}
            className="inline-flex items-center rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-100"
          >
            Logout
          </button>
        </div>
      </header>
      <div className="flex flex-1">
        <Sidebar
          sections={filteredSections}
          sidebarOpen={sidebarOpen}
          toggleSidebar={() => setSidebarOpen(!sidebarOpen)}
          selectedReport={selectedReport}
          handleReportSelection={handleReportSelection}
          handleSectionSelection={handleSectionSelection}
          onSelectAgent={handleAgentFocus}
          onSelectGroup={(groupId, groupName) => setSelection({ type: "group", id: groupId, label: groupName })}
          onSelectReport={(reportId, reportName) => setSelection({ type: "report", id: reportId, label: reportName })}
          currentView={currentView}
          setCurrentView={setCurrentView}
          currentUser={currentUser}
          isAdmin={isAdmin}
        />

        <div className={"flex-1 w-full " + middleWidthClass + " border-r border-gray-200 overflow-y-auto transition-all duration-200"}>
          <MainContent
            agentReady={agentReady}
            agentLoading={agentLoading}
            sidebarOpen={sidebarOpen}
            selectedReport={selectedReport}
            csvData={csvData}
            columns={columns}
            chartData={chartData}
            setAiQuestion={setAiQuestion}
            currentLabel={currentLabel}
            currentAgentId={currentAgentId}
            labelDescription={labelDescription}
            labelTasks={visibleTasks}
            aiQuestion={aiQuestion}
            askAI={askAIWithStructuredResponse}
            aiConversation={aiConversation}
            setAiConversation={setAiConversation}
            aiLoading={aiLoading}
            setAiLoading={setAiLoading}
            workflowFileUsed={workflowFileUsed}
            isMobileWorkflow={true}
            workflowViewer={
              <div className="block md:hidden mt-4">
                <WorkflowViewer
                  reportTitle="Common Prompts"
                  setUserQuestion={setAiQuestion}
                  askAI={askAIWithStructuredResponse}
                  tasks={visibleTasks}
                  disabled={aiLoading || agentLoading || !agentReady}
                  groupByCategory={showCategories}
                  workflowFileUsed={workflowFileUsed}
                />
              </div>
            }
            selection={selection}
            groupTables={groupTables}
            dashboardTiles={dashboardTiles}
            toggleRightPane={() => setShowRightPane((v) => !v)}
            rightPaneVisible={showRightPane}
            currentUser={currentUser}
            isAdmin={isAdmin}
          />
        </div>

        {showRightPane && (
          <div className="hidden md:flex md:flex-col md:w-[25%] h-screen overflow-hidden p-0 m-0">
            <div className="flex-1 overflow-y-auto">
              {console.log(' Rendering WorkflowViewer with labelTasks:', labelTasks)}
              <WorkflowViewer
                reportTitle="Common Prompts"
                setUserQuestion={setAiQuestion}
                sendMessageToAgent={askAIWithStructuredResponse}
                 tasks={visibleTasks}
                askAI={askAIWithStructuredResponse}
                disabled={aiLoading || agentLoading || !agentReady}
                groupByCategory={showCategories}
                workflowFileUsed={workflowFileUsed}
              />
            </div>
          </div>
        )}
      </div>
      {showAdminPanel && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center px-4 py-6">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl max-h-[85vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-xl font-semibold text-gray-900">Agent Access Controls</h2>
                <p className="text-sm text-gray-500">
                  Assign which roles or cohorts may view each agent. Separate multiple tags with commas.
                </p>
              </div>
              <button
                onClick={() => setShowAdminPanel(false)}
                className="text-sm text-gray-500 hover:text-gray-800"
              >
                Close
              </button>
            </div>
            {adminPanelError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
                {adminPanelError}
              </div>
            )}
            {adminPanelLoading ? (
              <div className="text-sm text-gray-500">Loading agents</div>
            ) : (
              <div className="space-y-4">
                {adminAgents.map((agent) => (
                  <div key={agent.id} className="border border-gray-200 rounded-xl p-4 space-y-3">
                    <div className="flex items-start justify-between">
                      <div>
                        <p className="font-semibold text-gray-900">{agent.name}</p>
                        <p className="text-xs text-gray-500">
                          Reports: {agent.report_count}  CAQs: {agent.caq_count}  Tiles: {agent.tile_count}
                        </p>
                        {agent.last_ingested_at && (
                          <p className="text-xs text-gray-400">
                            Last ingest: {new Date(agent.last_ingested_at).toLocaleDateString()}
                          </p>
                        )}
                      </div>
                      <span className="text-xs text-gray-400">ID #{agent.id}</span>
                    </div>
                    <label className="text-sm text-gray-600">
                      Access tags
                      <input
                        type="text"
                        value={adminAccessDrafts[agent.id] ?? (agent.access_tags || []).join(", ")}
                        onChange={(e) => handleAdminDraftChange(agent.id, e.target.value)}
                        className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        placeholder="finance, sales"
                      />
                    </label>
                    <div className="flex justify-between text-xs text-gray-500">
                      <span>
                        Current tags: {(agent.access_tags || []).length > 0 ? agent.access_tags.join(", ") : "none"}
                      </span>
                      {adminTagsCatalog.length > 0 && (
                        <span>Known tags: {adminTagsCatalog.join(", ")}</span>
                      )}
                    </div>
                    <div className="flex justify-end">
                      <button
                        onClick={() => handleAdminAccessSave(agent.id)}
                        disabled={adminSavingId === agent.id}
                        className="inline-flex items-center rounded-lg bg-blue-600 text-white text-sm font-medium px-4 py-2 hover:bg-blue-700 disabled:opacity-60"
                      >
                        {adminSavingId === agent.id ? "Saving" : "Save Access"}
                      </button>
                    </div>
                  </div>
                ))}
                {adminAgents.length === 0 && (
                  <div className="text-sm text-gray-500">No agents found.</div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
