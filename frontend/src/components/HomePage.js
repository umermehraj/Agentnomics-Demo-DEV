import { API_BASE_URL } from "../config/api";
import { authFetch } from "../utils/authClient";
// src/components/HomePage.js
import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Trash, Pencil } from "lucide-react";
import * as LucideIcons from "lucide-react";
import AgentBuilder from "./AgentBuilder";
import SapIngestionChat from "./SapIngestionChat";
import logo from "../assets/logo.png";
import bg from "../assets/bg.png";

const ENTITY_SET_VALIDATION_ROW_LIMIT = 25;
const ROLE_SERVICE_RESOURCE_PATH =
  "sap/opu/odata/sap/ZXI_ROLE_AUTH_TEST;v=0001/ZXI_Role_Auth";
const ROLE_SERVICE_CLIENT = "100";
const RESERVED_TAB_NAME = "General";
const DEFAULT_TAB_NAME = "Untitled Tab";
const SAP_SERVICES_PAGE_SIZE = 10;
const SAP_SERVER_OPTIONS = [
  {
    id: "demo",
    name: "Demo Server",
    description:
      "Live SAP server with sample data for testing and demonstration purposes.",
    note: "Recommended for prototyping and workshops.",
    badge: "Live",
    badgeColor: "emerald",
    baseUrl: process.env.REACT_APP_SAP_DEMO_BASE_URL || "",
  },
  {
    id: "placeholder",
    name: "Placeholder Server",
    description: "Lorem ipsum dolor sit amet, consectetur adipiscing elit.",
    note: "Currently empty. Connect a server to get started.",
    badge: "Empty",
    badgeColor: "gray",
    disabled: true,
  },
];

export default function HomePage() {
  const [agents, setAgents] = useState([]);
  const [homeTabs, setHomeTabs] = useState([]);
  const [activeTab, setActiveTab] = useState("All Agents");
  const [builderOpen, setBuilderOpen] = useState(false);
  const handleAgentBuilderClose = () => setBuilderOpen(false);
  const handleAgentBuilderSuccess = () => {
    setBuilderOpen(false);
  };
  const [editingAgent, setEditingAgent] = useState(null);
  const [tabModalOpen, setTabModalOpen] = useState(false);
  const [newTabName, setNewTabName] = useState("");
  const [newTabAgents, setNewTabAgents] = useState(() => new Set());
  const [isSavingTab, setIsSavingTab] = useState(false);
  const [tabModalMode, setTabModalMode] = useState("create");
  const [tabModalTabId, setTabModalTabId] = useState(null);
  const [tabModalOriginalName, setTabModalOriginalName] = useState(
    DEFAULT_TAB_NAME
  );
  const [sapResourcePath, setSapResourcePath] = useState(
    "sap/opu/odata/sap/ZXI_ROLE_VALID_SRV/ZXI_ROLE_VALID"
  );
  const [sapAgentLabel, setSapAgentLabel] = useState("SAP Role Explorer");
  const [sapLimit, setSapLimit] = useState(5);
  const [sapPreview, setSapPreview] = useState(null);
  const [sapIngestResult, setSapIngestResult] = useState(null);
  const [sapIngestLogs, setSapIngestLogs] = useState([]);
  const [sapError, setSapError] = useState("");
  const [isSapLoading, setIsSapLoading] = useState(false);
  const [isSapIngesting, setIsSapIngesting] = useState(false);
  const [sapRoles, setSapRoles] = useState([]);
  const [sapRolesCount, setSapRolesCount] = useState(0);
  const [isSapRolesLoading, setIsSapRolesLoading] = useState(false);
  const [sapRoleError, setSapRoleError] = useState("");
  const [selectedRole, setSelectedRole] = useState("");
  const [sapRoleSearch, setSapRoleSearch] = useState("");
  const [sapServicePath, setSapServicePath] = useState(
    "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ScopedServiceCollection"
  );
  const [sapServiceLimit, setSapServiceLimit] = useState(100);
  const [sapServices, setSapServices] = useState([]);
  const [sapServicesCount, setSapServicesCount] = useState(0);
  const [sapServicePage, setSapServicePage] = useState(0);
  const [isSapServicesLoading, setIsSapServicesLoading] = useState(false);
  const [sapServiceError, setSapServiceError] = useState("");
  const [sapSelectedServer, setSapSelectedServer] = useState(null);
  const [selectedService, setSelectedService] = useState("");
  const [sapEntitySets, setSapEntitySets] = useState([]);
  const [isSapEntitySetsLoading, setIsSapEntitySetsLoading] = useState(false);
  const [sapEntitySetError, setSapEntitySetError] = useState("");
  const [sapEntitySetWarning, setSapEntitySetWarning] = useState("");
  const [queuedServices, setQueuedServices] = useState([]);
  const [serviceEntitySetCache, setServiceEntitySetCache] = useState({});
  const [manualServiceId, setManualServiceId] = useState("");
  const [manualServiceUrl, setManualServiceUrl] = useState("");
  const [manualMetadataUrl, setManualMetadataUrl] = useState("");
  const [currentUser, setCurrentUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState("");
  const [showAdminPanel, setShowAdminPanel] = useState(false);
  const [adminAgents, setAdminAgents] = useState([]);
  const [adminUsers, setAdminUsers] = useState([]);
  const [adminTagsCatalog, setAdminTagsCatalog] = useState([]);
  const [adminPanelLoading, setAdminPanelLoading] = useState(false);
  const [adminPanelError, setAdminPanelError] = useState("");
  const [adminAccessDrafts, setAdminAccessDrafts] = useState({});
  const [userAccessDrafts, setUserAccessDrafts] = useState({});
  const [adminSavingId, setAdminSavingId] = useState(null);
  const [userSavingId, setUserSavingId] = useState(null);
  const [showSapModal, setShowSapModal] = useState(false);
  const [sapModalView, setSapModalView] = useState("assistant");
  const navigate = useNavigate();
  const isAdmin = currentUser?.role === "admin";
  const canManageAgents = currentUser?.can_manage_agents || isAdmin;

  const sapServerOverrides = useMemo(() => {
    if (!sapSelectedServer) {
      return {};
    }
    const overrides = {};
    if (sapSelectedServer.baseUrl) {
      overrides.base_url = sapSelectedServer.baseUrl;
    }
    if (sapSelectedServer.username) {
      overrides.username = sapSelectedServer.username;
    }
    if (sapSelectedServer.password) {
      overrides.password = sapSelectedServer.password;
    }
    if (sapSelectedServer.client) {
      overrides.client = sapSelectedServer.client;
    }
    return overrides;
  }, [sapSelectedServer]);

  const applySapServerOverrides = useCallback(
    (payload = {}) => ({ ...payload, ...sapServerOverrides }),
    [sapServerOverrides]
  );

  const ensureBuilderAccess = useCallback(() => {
    if (!canManageAgents) {
      const message = "Agent builder access required to manage SAP agents.";
      setSapError(message);
      setSapServiceError(message);
      setSapRoleError(message);
      return false;
    }
    return true;
  }, [canManageAgents]);

  const appendSapLog = useCallback((message) => {
    setSapIngestLogs((prev) => [...prev, message]);
  }, []);

  const resetSapWorkspace = useCallback(() => {
    setSapRoles([]);
    setSapRolesCount(0);
    setSapRoleError("");
    setSelectedRole("");
    setSapRoleSearch("");
    setSapServices([]);
    setSapServicesCount(0);
    setSapServicePage(0);
    setSapServiceError("");
    setSelectedService("");
    setSapEntitySets([]);
    setSapEntitySetError("");
    setSapEntitySetWarning("");
    setQueuedServices([]);
    setServiceEntitySetCache({});
    setSapIngestLogs([]);
    setSapIngestResult(null);
    setSapPreview(null);
    setSapError("");
  }, []);

  const handleOpenSapModal = () => {
    setSapSelectedServer(null);
    setSapModalView("assistant");
    setShowSapModal(true);
  };

  const handleCloseSapModal = () => {
    setShowSapModal(false);
    setSapModalView("assistant");
    setSapSelectedServer(null);
  };

  const handleSapServerSelect = (server) => {
    if (!server || server.disabled) return;
    setSapSelectedServer(server);
  };

  useEffect(() => {
    let cancelled = false;
    const loadCurrentUser = async () => {
      try {
        setAuthLoading(true);
        const res = await authFetch(`${API_BASE_URL}/api/auth/me`);
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const data = await res.json();
        if (!cancelled) {
          setCurrentUser(data.user);
          setAuthError("");
        }
      } catch (err) {
        if (!cancelled) {
          setCurrentUser(null);
          setAuthError("Please sign in to continue.");
        }
      } finally {
        if (!cancelled) {
          setAuthLoading(false);
        }
      }
    };
    loadCurrentUser();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!showAdminPanel || !isAdmin) {
      return;
    }
    let cancelled = false;
    const loadAdminData = async () => {
      setAdminPanelLoading(true);
      try {
        const [agentsRes, usersRes] = await Promise.all([
          authFetch(`${API_BASE_URL}/api/admin/agents`),
          authFetch(`${API_BASE_URL}/api/admin/users`),
        ]);
        if (!agentsRes.ok) {
          throw new Error(`Agents request failed (${agentsRes.status})`);
        }
        if (!usersRes.ok) {
          throw new Error(`Users request failed (${usersRes.status})`);
        }
        const [agentsData, usersData] = await Promise.all([
          agentsRes.json(),
          usersRes.json(),
        ]);
        if (cancelled) return;

        const agentsPayload = agentsData.agents || [];
        const usersPayload = usersData.users || [];

        setAdminAgents(agentsPayload);
        setAdminUsers(usersPayload);

        const agentDrafts = {};
        agentsPayload.forEach((agent) => {
          agentDrafts[agent.id] = (agent.access_tags || []).join(", ");
        });
        setAdminAccessDrafts(agentDrafts);

        const userDrafts = {};
        usersPayload.forEach((user) => {
          userDrafts[user.id] = (user.access_tags || []).join(", ");
        });
        setUserAccessDrafts(userDrafts);

        const tagPool = new Set();
        (agentsPayload || []).forEach((agent) => {
          (agent.access_tags || []).forEach((tag) =>
            tagPool.add((tag || "").trim().toLowerCase())
          );
        });
        (usersPayload || []).forEach((user) => {
          (user.access_tags || []).forEach((tag) =>
            tagPool.add((tag || "").trim().toLowerCase())
          );
        });
        if (agentsData.available_tags) {
          agentsData.available_tags.forEach((tag) =>
            tagPool.add((tag || "").trim().toLowerCase())
          );
        }
        tagPool.delete("");
        setAdminTagsCatalog(Array.from(tagPool).sort());
        setAdminPanelError("");
      } catch (err) {
        if (!cancelled) {
          setAdminPanelError(
            err instanceof Error ? err.message : "Failed to load admin data."
          );
        }
      } finally {
        if (!cancelled) {
          setAdminPanelLoading(false);
        }
      }
    };
    loadAdminData();
    return () => {
      cancelled = true;
    };
  }, [showAdminPanel, isAdmin]);

  const parseBoolish = (value) => {
    if (value === null || value === undefined) return null;
    if (typeof value === "boolean") return value;
    const normalized = String(value).trim().toLowerCase();
    if (!normalized) return null;
    if (["1", "true", "yes", "y"].includes(normalized)) return true;
    if (["0", "false", "no", "n"].includes(normalized)) return false;
    return null;
  };

  const normalizeTabName = (tabName) => {
    if (tabName === null || tabName === undefined) return DEFAULT_TAB_NAME;
    const trimmed = String(tabName).trim();
    return trimmed.length === 0 ? DEFAULT_TAB_NAME : trimmed;
  };

  const normalizeRoleServiceEntry = (entry, roleName) => {
    const resolvedRoleName =
      roleName ||
      entry.Role_Name ||
      entry.role_name ||
      entry.RoleName ||
      entry.roleName ||
      "Unknown Role";
    const serviceId =
      entry.ID ||
      entry.id ||
      entry.service_id ||
      entry.service ||
      entry.Service ||
      entry.service_title ||
      entry.service_name ||
      "";
    const title =
      entry.Title ||
      entry.title ||
      entry.service_title ||
      entry.service ||
      entry.Service ||
      serviceId ||
      "Service";
    return {
      ...entry,
      id: entry.id || serviceId || title,
      ID: serviceId || title,
      Title: title,
      Description: entry.Description || entry.role_description || entry.Role_Desc || "",
      ServiceUrl: entry.ServiceUrl || entry.service_url || "",
      MetadataUrl: entry.MetadataUrl || entry.metadata_url || "",
      __roleName: resolvedRoleName,
    };
  };

  const normalizeEntitySetEntries = (rawEntries = []) => {
    return rawEntries
      .map((entry, index) => {
        const canonicalId =
          typeof entry?.CanonicalID === "string"
            ? entry.CanonicalID.trim()
            : typeof entry?.Href === "string"
            ? entry.Href.trim()
            : "";
        const sourceId =
          typeof entry?.SourceID === "string" ? entry.SourceID.trim() : "";
        const fallbackId =
          typeof entry?.ID === "string"
            ? entry.ID.trim()
            : typeof entry?.Href === "string"
            ? entry.Href.trim()
            : "";

        const effectiveId = canonicalId || fallbackId || sourceId;
        if (!effectiveId) {
          return null;
        }

        const descriptionCandidates = [
          entry?.Description,
          entry?.Title,
          entry?.MemberTitle,
          entry?.SrvIdentifier,
          fallbackId,
          sourceId,
        ];

        let description = "";
        for (const candidate of descriptionCandidates) {
          if (typeof candidate === "string" && candidate.trim()) {
            description = candidate.trim();
            break;
          }
        }

        const requiresFilterValue = parseBoolish(
          entry?.RequiresFilter ?? entry?.requiresFilter
        );
        const requiresFilter =
          requiresFilterValue === null ? false : requiresFilterValue;

        const normalizedEntry = {
          ...entry,
          ID: effectiveId,
          Description: description || effectiveId,
          canonicalName: canonicalId || effectiveId,
          sourceId,
          requiresFilter,
          selectionKey:
            canonicalId ||
            effectiveId ||
            sourceId ||
            fallbackId ||
            (entry?.Href ? String(entry.Href).trim() : "") ||
            `entity-${index}`,
        };
        if (requiresFilterValue !== null) {
          normalizedEntry.RequiresFilter = requiresFilterValue;
        }
        return normalizedEntry;
      })
      .filter(Boolean);
  };

  const handleAdminDraftChange = (agentId, value) => {
    setAdminAccessDrafts((prev) => ({ ...prev, [agentId]: value }));
  };

  const handleAdminAccessSave = async (agentId) => {
    if (!isAdmin) return;
    const draft = adminAccessDrafts[agentId] ?? "";
    const tags = draft
      .split(",")
      .map((tag) => tag.trim().toLowerCase())
      .filter((tag, index, arr) => tag && arr.indexOf(tag) === index);
    setAdminSavingId(agentId);
    try {
      const res = await authFetch(
        `${API_BASE_URL}/api/admin/agents/${agentId}/access`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ access_tags: tags }),
        }
      );
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const data = await res.json();
      const updatedTags = data.access_tags || [];
      setAdminAccessDrafts((prev) => ({
        ...prev,
        [agentId]: updatedTags.join(", "),
      }));
      setAdminAgents((prev) =>
        prev.map((agent) =>
          agent.id === agentId ? { ...agent, access_tags: updatedTags } : agent
        )
      );
    } catch (err) {
      alert(
        `Failed to update access: ${
          err instanceof Error ? err.message : "Unknown error"
        }`
      );
    } finally {
      setAdminSavingId(null);
    }
  };

  const handleUserDraftChange = (userId, value) => {
    setUserAccessDrafts((prev) => ({ ...prev, [userId]: value }));
  };

  const handleUserAccessSave = async (userId) => {
    if (!isAdmin) return;
    const draft = userAccessDrafts[userId] ?? "";
    const tags = draft
      .split(",")
      .map((tag) => tag.trim().toLowerCase())
      .filter((tag, index, arr) => tag && arr.indexOf(tag) === index);
    setUserSavingId(userId);
    try {
      const res = await authFetch(
        `${API_BASE_URL}/api/admin/users/${userId}/access`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ access_tags: tags }),
        }
      );
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const data = await res.json();
      const updatedUser = data.user;
      setAdminUsers((prev) =>
        prev.map((user) => (user.id === userId ? updatedUser : user))
      );
      setUserAccessDrafts((prev) => ({
        ...prev,
        [userId]: (updatedUser.access_tags || []).join(", "),
      }));
    } catch (err) {
      alert(
        `Failed to update user access: ${
          err instanceof Error ? err.message : "Unknown error"
        }`
      );
    } finally {
      setUserSavingId(null);
    }
  };

  const loadAllSapServices = async () => {
    if (!ensureBuilderAccess()) return;
    if (!sapSelectedServer) {
      setSapServiceError("Select a server before loading services.");
      return;
    }

    const trimmedServicePath = sapServicePath.trim();
    const defaultPath =
      "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ScopedServiceCollection";
    let resourcePath = (trimmedServicePath || defaultPath)
      .replace(/\s/g, "%20")
      .replace(/\{\{[^}]+\}\}/g, "");

    setSelectedRole("");
    setIsSapServicesLoading(true);
    setSapServiceError("");
    setSapServices([]);
    setSapServicesCount(0);
    setSapServicePage(0);
    setSelectedService("");
    setSapEntitySetWarning("");
    setSapEntitySets([]);

    try {
      const params = { $format: "xml" };
      if (!params["sap-client"]) {
        params["sap-client"] = ROLE_SERVICE_CLIENT;
      }

      const payload = applySapServerOverrides({
        resource_path: resourcePath,
        params,
        return_full_dataset: true,
      });

      const res = await authFetch(
        `${API_BASE_URL}/api/integrations/sap/odata/fetch`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );

      const data = await res.json();
      if (!res.ok || data?.success === false) {
        throw new Error(data?.error || "Failed to load services.");
      }

      const rawEntries = Array.isArray(data.entries) ? data.entries : [];
      const entriesWithRole = rawEntries.map((entry) =>
        normalizeRoleServiceEntry(
          entry,
          entry?.Role_Name || entry?.role_name || entry?.RoleName || entry?.roleName
        )
      );

      if (entriesWithRole.length === 0) {
        setSapServiceError(
          "SAP returned zero services. Confirm the service endpoint has data."
        );
      } else {
        setSapServiceError("");
      }

      setSapServices(entriesWithRole);
      setSapServicePage(0);
      setSapServicesCount(data.count ?? entriesWithRole.length);
      setSapEntitySetWarning("Showing all services without role filtering.");
    } catch (err) {
      setSapServiceError(err.message || "Failed to load services.");
    } finally {
      setIsSapServicesLoading(false);
    }
  };

  const deriveServiceRoleLabel = (service, fallbackRole = "") => {
    if (service?.__roleName) {
      return service.__roleName;
    }
    if (fallbackRole) {
      return fallbackRole;
    }
    return "Unassigned";
  };

  const ensureEntitySetsForService = async (
    service,
    { forceRefresh = false } = {}
  ) => {
    if (!ensureBuilderAccess()) return;
    if (!sapSelectedServer) {
      setSapEntitySetError("Select a server before loading entity sets.");
      return;
    }
    const serviceId = service?.ID || service?.id;
    if (!serviceId) {
      throw new Error("Service ID is required before loading entity sets.");
    }

    if (!forceRefresh) {
      const cached = serviceEntitySetCache[serviceId];
      if (cached && Array.isArray(cached.entries)) {
        return cached;
      }
    }

    const payload = applySapServerOverrides({
      service_id: serviceId,
      service_url: service?.ServiceUrl || service?.serviceUrl || "",
      metadata_url: service?.MetadataUrl || service?.metadataUrl || "",
    });

    if (serviceId === selectedService) {
      setIsSapEntitySetsLoading(true);
      setSapEntitySetError("");
      setSapEntitySetWarning("");
      setSapEntitySets([]);
    }

    setServiceEntitySetCache((prev) => ({
      ...prev,
      [serviceId]: {
        ...(prev[serviceId] || {}),
        loading: true,
        error: "",
      },
    }));

    try {
      const res = await fetch(
        `${API_BASE_URL}/api/integrations/sap/odata/service-entity-sets`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );

      const data = await res.json();
      if (!res.ok || data?.success === false) {
        throw new Error(data?.error || "Failed to load entity sets.");
      }

      const entries = normalizeEntitySetEntries(
        Array.isArray(data.entries) ? data.entries : []
      );
      const warnings = [];
      if (
        typeof data.catalog_warning === "string" &&
        data.catalog_warning.trim()
      ) {
        warnings.push(data.catalog_warning.trim());
      }
      if (
        typeof data.service_document_warning === "string" &&
        data.service_document_warning.trim()
      ) {
        warnings.push(data.service_document_warning.trim());
      }

      const warningText = warnings.join(" ");
      const resolvedServiceUrl =
        (data?.service_url || payload.service_url || "").trim();
      const resolvedMetadataUrl =
        (data?.metadata_url || payload.metadata_url || "").trim();

      setServiceEntitySetCache((prev) => ({
        ...prev,
        [serviceId]: {
          entries,
          warnings: warningText,
          loading: false,
          error: "",
          serviceUrl: resolvedServiceUrl,
          metadataUrl: resolvedMetadataUrl,
        },
      }));

      setSapServices((prev) =>
        prev.map((entry) => {
          if (entry.ID !== serviceId) return entry;
          return {
            ...entry,
            ServiceUrl:
              resolvedServiceUrl || entry.ServiceUrl || payload.service_url || "",
            MetadataUrl:
              resolvedMetadataUrl ||
              entry.MetadataUrl ||
              payload.metadata_url ||
              "",
          };
        })
      );

      setQueuedServices((prev) =>
        prev.map((entry) => {
          if (entry.id !== serviceId) return entry;
          return {
            ...entry,
            serviceUrl:
              resolvedServiceUrl || entry.serviceUrl || payload.service_url || "",
            metadataUrl:
              resolvedMetadataUrl ||
              entry.metadataUrl ||
              payload.metadata_url ||
              "",
            title: entry.title || service?.Title || serviceId,
            description:
              entry.description ||
              service?.Description ||
              entry.title ||
              serviceId,
          };
        })
      );

      if (serviceId === selectedService) {
        setSapEntitySets(entries);
        setSapEntitySetWarning(warningText);
        setSapEntitySetError("");
      }

      return {
        entries,
        warnings: warningText,
        serviceUrl: resolvedServiceUrl,
        metadataUrl: resolvedMetadataUrl,
      };
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : typeof err === "string"
          ? err
          : "Failed to load entity sets.";

      setServiceEntitySetCache((prev) => ({
        ...prev,
        [serviceId]: {
          ...(prev[serviceId] || {}),
          loading: false,
          error: message,
        },
      }));

      if (serviceId === selectedService) {
        setSapEntitySetError(message);
        setSapEntitySets([]);
      }

      throw new Error(message);
    } finally {
      if (serviceId === selectedService) {
        setIsSapEntitySetsLoading(false);
      }
    }
  };

  const validateEntitySetData = async ({ resourcePath, params }) => {
    if (!sapSelectedServer) {
      return { valid: false, reason: "Select a server before validation." };
    }
    if (!resourcePath) {
      return { valid: false, reason: "Missing resource path." };
    }

    const validationParams = { ...(params || {}) };
    const requestedTop =
      typeof validationParams.$top === "number"
        ? validationParams.$top
        : ENTITY_SET_VALIDATION_ROW_LIMIT;
    validationParams.$top = Math.min(
      ENTITY_SET_VALIDATION_ROW_LIMIT,
      Math.max(1, requestedTop)
    );

    const payload = applySapServerOverrides({
      resource_path: resourcePath,
      params: validationParams,
      limit: validationParams.$top,
    });

    try {
      const res = await fetch(`${API_BASE_URL}/api/integrations/sap/odata/fetch`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await res.json();
      if (!res.ok || data?.success === false) {
        return {
          valid: false,
          reason: data?.error || "Failed to preview entity set.",
        };
      }

      const entries = Array.isArray(data.entries) ? data.entries : [];
      if (entries.length === 0) {
        return { valid: false, reason: "Entity set returned no rows." };
      }

      const firstRow = entries.find(
        (row) => row && typeof row === "object" && !Array.isArray(row)
      );
      if (!firstRow || Object.keys(firstRow).length === 0) {
        return { valid: false, reason: "Entity set rows are not tabular." };
      }

      return {
        valid: true,
        sample: entries,
        columns: Array.isArray(data.columns) ? data.columns : [],
      };
    } catch (err) {
      return {
        valid: false,
        reason:
          err instanceof Error
            ? err.message
            : typeof err === "string"
            ? err
            : "Failed to validate entity set.",
      };
    }
  };

  useEffect(() => {
    const service = sapServices.find((svc) => svc.ID === selectedService);
    if (
      service &&
      service.Title &&
      (!sapAgentLabel || sapAgentLabel === "SAP Role Explorer")
    ) {
      setSapAgentLabel(service.Title);
    }
  }, [selectedService, sapServices, sapAgentLabel]);

  useEffect(() => {
    const service = sapServices.find((svc) => svc.ID === selectedService);

    if (!selectedService || !service) {
      setSapEntitySets([]);
      setSapEntitySetError("");
      setSapEntitySetWarning("");
      return;
    }

    const cached = serviceEntitySetCache[selectedService];
    if (cached && Array.isArray(cached.entries) && cached.entries.length > 0) {
      setSapEntitySets(cached.entries);
      setSapEntitySetWarning(cached.warnings || "");
      setSapEntitySetError("");
      return;
    }

    let cancelled = false;

    const load = async () => {
      try {
        await ensureEntitySetsForService(service);
      } catch (err) {
        if (!cancelled) {
          const message =
            err instanceof Error
              ? err.message
              : typeof err === "string"
              ? err
              : "Failed to load entity sets.";
          setSapEntitySetError(message);
        }
      }
    };

    load();

    return () => {
      cancelled = true;
    };
  }, [selectedService, sapServices, serviceEntitySetCache]);

  const normalizeTabRecord = (tab) => {
    if (!tab) return null;
    const normalizedName = normalizeTabName(tab.name);
    const rawIds = Array.isArray(tab.agent_ids) ? tab.agent_ids : [];
    const agentIds = rawIds
      .map((value) => {
        const numeric = Number(value);
        return Number.isFinite(numeric) ? numeric : null;
      })
      .filter((value) => value != null);

    const explicitCount =
      typeof tab.agent_count === "number" ? tab.agent_count : null;
    const rawOrder = tab.tab_order;
    const numericOrder =
      rawOrder === null || rawOrder === undefined
        ? null
        : Number(rawOrder);
    const tabOrder =
      numericOrder !== null && Number.isFinite(numericOrder)
        ? numericOrder
        : null;

    return {
      id: tab.id ?? null,
      name: normalizedName,
      agent_count: explicitCount != null ? explicitCount : agentIds.length,
      tab_order: tabOrder,
      agent_ids: agentIds,
    };
  };

  const normalizeTabs = (tabs = []) => {
    return tabs
      .map((tab) => normalizeTabRecord(tab))
      .filter((tab) => tab && tab.name && tab.name !== RESERVED_TAB_NAME);
  };

  const openNewTabModal = () => {
    setTabModalMode("create");
    setTabModalTabId(null);
    setTabModalOriginalName(DEFAULT_TAB_NAME);
    setNewTabName("");
    setNewTabAgents(() => new Set());
    setIsSavingTab(false);
    setTabModalOpen(true);
  };

  const closeNewTabModal = () => {
    setTabModalOpen(false);
    setNewTabName("");
    setNewTabAgents(() => new Set());
    setTabModalMode("create");
    setTabModalTabId(null);
    setTabModalOriginalName(DEFAULT_TAB_NAME);
  };

  const openEditTabModal = (tab) => {
    if (!tab || tab.id == null) return;
    setTabModalMode("edit");
    setTabModalTabId(tab.id);
    const normalized = normalizeTabName(tab.name);
    setTabModalOriginalName(normalized);
    setNewTabName(tab.name || normalized);
    const initialIds = Array.isArray(tab.agent_ids) ? tab.agent_ids : [];
    setNewTabAgents(new Set(initialIds.map((id) => Number(id)).filter((id) => Number.isFinite(id))));
    setIsSavingTab(false);
    setTabModalOpen(true);
  };

  const toggleAgentInNewTab = (agentId) => {
    const numericId = Number(agentId);
    if (!Number.isFinite(numericId)) return;
    setNewTabAgents((prev) => {
      const next = new Set(prev);
      if (next.has(numericId)) {
        next.delete(numericId);
      } else {
        next.add(numericId);
      }
      return next;
    });
  };

  const handleSaveTab = async () => {
    const trimmedName = newTabName.trim();
    if (!trimmedName) {
      alert("Tab name cannot be empty.");
      return;
    }

    const normalizedInputName = normalizeTabName(trimmedName);
    const agentIds = Array.from(newTabAgents)
      .map((id) => Number(id))
      .filter((id) => Number.isFinite(id));

    try {
      setIsSavingTab(true);
      let res;
      if (tabModalMode === "edit" && tabModalTabId != null) {
        res = await fetch(`${API_BASE_URL}/api/home-tabs/${tabModalTabId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: trimmedName,
            agent_ids: agentIds,
          }),
        });
      } else {
        res = await fetch(`${API_BASE_URL}/api/home-tabs`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: trimmedName,
            agent_ids: agentIds,
          }),
        });
      }

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.error || "Failed to save tab");
      }

      const tabPayload = data.tab || {};
      const normalizedTab = normalizeTabRecord({
        ...tabPayload,
        name: tabPayload.name ?? trimmedName,
        agent_ids: tabPayload.agent_ids ?? agentIds,
      });

      const memberIdSet = new Set(
        (normalizedTab?.agent_ids || agentIds).map((id) => Number(id)).filter((id) => Number.isFinite(id))
      );
      const effectiveName = normalizedTab ? normalizedTab.name : normalizedInputName;
      const originalNameNormalized = normalizeTabName(tabModalOriginalName);

      if (normalizedTab) {
        if (tabModalMode === "edit" && tabModalTabId != null) {
          setHomeTabs((prev) =>
            normalizeTabs(
              prev
                .filter((tab) => {
                  if (tab.id != null && normalizedTab.id != null) {
                    return tab.id !== normalizedTab.id;
                  }
                  const existingName = normalizeTabName(tab.name);
                  return existingName !== originalNameNormalized;
                })
                .concat(normalizedTab)
            )
          );
        } else {
          setHomeTabs((prev) =>
            normalizeTabs(
              prev
                .filter((tab) => normalizeTabName(tab.name) !== normalizedTab.name)
                .concat(normalizedTab)
            )
          );
        }
      }

      if (tabModalMode === "edit" && tabModalTabId != null) {
        setAgents((prev) =>
          prev.map((agent) => {
            const agentIdNum = Number(agent.id);
            if (!Number.isFinite(agentIdNum)) {
              return agent;
            }
            const tabsSet = new Set(
              [
                ...((Array.isArray(agent.home_tabs) ? agent.home_tabs : []) || []),
                agent.home_tab,
              ].map((tab) => normalizeTabName(tab)).filter(Boolean)
            );
            const currentPrimary = normalizeTabName(agent.home_tab);

            if (tabsSet.has(originalNameNormalized) && effectiveName !== originalNameNormalized) {
              tabsSet.delete(originalNameNormalized);
            }

            if (memberIdSet.has(agentIdNum)) {
              tabsSet.add(effectiveName);
            } else {
              tabsSet.delete(effectiveName);
            }

            const updatedTabs = Array.from(tabsSet).sort((a, b) => a.localeCompare(b));
            const newPrimary = updatedTabs.length
              ? (updatedTabs.includes(currentPrimary) ? currentPrimary : updatedTabs[0])
              : "";
            return {
              ...agent,
              home_tab: newPrimary,
              home_tabs: updatedTabs,
            };
          })
        );
      } else if (normalizedTab) {
        setAgents((prev) =>
          prev.map((agent) => {
            const agentIdNum = Number(agent.id);
            if (!Number.isFinite(agentIdNum)) {
              return agent;
            }
            const tabsSet = new Set(
              [
                ...((Array.isArray(agent.home_tabs) ? agent.home_tabs : []) || []),
                agent.home_tab,
              ].map((tab) => normalizeTabName(tab)).filter(Boolean)
            );
            const currentPrimary = normalizeTabName(agent.home_tab);

            if (memberIdSet.has(agentIdNum)) {
              tabsSet.add(effectiveName);
            }

            const updatedTabs = Array.from(tabsSet).sort((a, b) => a.localeCompare(b));
            const newPrimary = updatedTabs.length
              ? (updatedTabs.includes(currentPrimary) ? currentPrimary : updatedTabs[0])
              : "";
            return {
              ...agent,
              home_tab: newPrimary,
              home_tabs: updatedTabs,
            };
          })
        );
      }

      setActiveTab(effectiveName);
      closeNewTabModal();
      window.dispatchEvent(new Event("dashboard:refresh"));
      window.dispatchEvent(new Event("sidebar:refresh"));
    } catch (err) {
      alert(err.message);
    } finally {
      setIsSavingTab(false);
    }
  };

  const handleDeleteTab = async () => {
    if (tabModalTabId == null) return;
    const normalizedName = normalizeTabName(tabModalOriginalName);
    const confirmed = window.confirm(
      `Are you sure you want to delete the "${normalizedName}" tab? Agents will remain available under other tabs.`
    );
    if (!confirmed) return;

    try {
      setIsSavingTab(true);
      const res = await fetch(`${API_BASE_URL}/api/home-tabs/${tabModalTabId}`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.error || "Failed to delete tab");
      }

      setHomeTabs((prev) =>
        normalizeTabs(
          prev.filter((tab) => {
            if (tab.id != null && tabModalTabId != null) {
              return tab.id !== tabModalTabId;
            }
            return normalizeTabName(tab.name) !== normalizedName;
          })
        )
      );

      setAgents((prev) =>
        prev.map((agent) => {
          const tabsSet = new Set(
            [
              ...((Array.isArray(agent.home_tabs) ? agent.home_tabs : []) || []),
              agent.home_tab,
            ].map((tab) => normalizeTabName(tab)).filter(Boolean)
          );
          const currentPrimary = normalizeTabName(agent.home_tab);
          tabsSet.delete(normalizedName);
          const updatedTabs = Array.from(tabsSet).sort((a, b) => a.localeCompare(b));
          const newPrimary = updatedTabs.length
            ? (updatedTabs.includes(currentPrimary) ? currentPrimary : updatedTabs[0])
            : "";
          return {
            ...agent,
            home_tab: newPrimary,
            home_tabs: updatedTabs,
          };
        })
      );

      if (normalizeTabName(activeTab) === normalizedName) {
        setActiveTab("All Agents");
      }

      closeNewTabModal();
      window.dispatchEvent(new Event("dashboard:refresh"));
      window.dispatchEvent(new Event("sidebar:refresh"));
    } catch (err) {
      alert(err.message);
    } finally {
      setIsSavingTab(false);
    }
  };


  useEffect(() => {
    let isMounted = true;

    const normalizeAgent = (agent, isLegacy = false) => {
      const source = agent || {};
      const derivedName = source.name || source.label || "Untitled Agent";

      const tabCandidates = Array.isArray(source.home_tabs)
        ? source.home_tabs
        : source.home_tab
        ? [source.home_tab]
        : [];

      const normalizedTabs = tabCandidates
        .map((tab) => normalizeTabName(tab))
        .filter((value, index, self) => value && self.indexOf(value) === index);

      const primaryTab =
        normalizedTabs.length > 0
          ? normalizedTabs[0]
          : normalizeTabName(source.home_tab);

      const safeTabs =
        normalizedTabs.length > 0 ? normalizedTabs : [primaryTab].filter(Boolean);

      return {
        id: source.id ?? (isLegacy ? derivedName : undefined),
        name: derivedName,
        slug: source.label || derivedName.toLowerCase().replace(/\s+/g, "-"),
        icon: source.icon || "FileChartColumn",
        description: source.description || "",
        home_tab: primaryTab,
        home_tabs: safeTabs,
        children: source.children || [],
      };
    };

    const loadAgents = async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/agents`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        const normalized = Array.isArray(data)
          ? data.map((agent) => normalizeAgent(agent))
          : [];
        if (isMounted) setAgents(normalized);
        return normalized;
      } catch (err) {
        console.warn("Phase 1 API fetch failed, falling back to old API:", err);
        try {
          const res = await fetch(`${API_BASE_URL}/api/sidebar`);
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const data = await res.json();
          const normalized = Array.isArray(data)
            ? data.map((agent) => normalizeAgent(agent, true))
            : [];
          if (isMounted) setAgents(normalized);
          return normalized;
        } catch (fallbackErr) {
          console.error("Failed to load agents from all sources:", fallbackErr);
          if (isMounted) setAgents([]);
          return [];
        }
      }
    };

    const loadTabs = async (fallbackAgents = []) => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/home-tabs`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (Array.isArray(data) && isMounted) {
          setHomeTabs(normalizeTabs(data));
        }
      } catch (err) {
        const tally = fallbackAgents.reduce((acc, agent) => {
          const tabs = Array.isArray(agent.home_tabs) && agent.home_tabs.length
            ? agent.home_tabs
            : [agent.home_tab];

          const agentId = Number(agent.id);
          const usableId = Number.isFinite(agentId) ? agentId : null;

          tabs.forEach((tabName) => {
            const normalized = normalizeTabName(tabName);
            if (!acc[normalized]) {
              acc[normalized] = new Set();
            }
            if (usableId != null) {
              acc[normalized].add(usableId);
            }
          });

          return acc;
        }, {});

        const derivedTabs = Object.entries(tally).map(([name, idSet]) => ({
          name: normalizeTabName(name),
          agent_count: idSet.size,
          tab_order: null,
          agent_ids: Array.from(idSet),
        }));

        if (isMounted) {
          setHomeTabs(normalizeTabs(derivedTabs));
        }
      }
    };

    const refreshAll = async () => {
      const agentList = await loadAgents();
      await loadTabs(agentList);
    };

    refreshAll();

    const handleRefresh = () => {
      refreshAll();
    };

    window.addEventListener("sidebar:refresh", handleRefresh);
    window.addEventListener("dashboard:refresh", handleRefresh);

    return () => {
      isMounted = false;
      window.removeEventListener("sidebar:refresh", handleRefresh);
      window.removeEventListener("dashboard:refresh", handleRefresh);
    };
  }, []);

  useEffect(() => {
    if (!showSapModal) {
      setSapModalView("assistant");
    }
  }, [showSapModal]);

  useEffect(() => {
    resetSapWorkspace();
  }, [sapSelectedServer, resetSapWorkspace]);

  const handleDelete = async (id) => {
    if (
      !window.confirm(
        "Are you sure you want to delete this agent? This will permanently delete all reports, dashboards, and data. This cannot be undone."
      )
    )
      return;

    try {
      // Use new Phase 1 API endpoint
      const res = await fetch(
        `${API_BASE_URL}/api/agents/${id}`,
        { method: "DELETE" }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || "Failed to delete agent");

      alert(`${data.message}`);
      setAgents((prev) => prev.filter((a) => a.id !== id));
      window.dispatchEvent(new Event("sidebar:refresh"));
    } catch (err) {
      alert(err.message);
    }
  };

  const resolveSapLimit = () => {
    const numeric = Number(sapLimit);
    if (!Number.isFinite(numeric) || numeric <= 0) {
      return 5;
    }
    return Math.min(Math.floor(numeric), 500);
  };

  const promptForAgentName = (initialValue) => {
    const suggested =
      (initialValue || sapAgentLabel || "").trim() || "New SAP Agent";
    const userInput = window.prompt(
      "Enter a name for the agent created from this SAP ingest:",
      suggested
    );
    if (userInput === null) {
      return null;
    }
    const trimmed = userInput.trim();
    if (!trimmed) {
      alert("Agent name cannot be blank. Please enter a value.");
      return promptForAgentName(suggested);
    }
    return trimmed;
  };

  const handleSapFetch = async () => {
    if (!ensureBuilderAccess()) return;
    if (!sapSelectedServer) {
      setSapError("Select a server before previewing data.");
      return;
    }
    const trimmedPath = sapResourcePath.trim();
    if (!trimmedPath) {
      setSapError("Resource path is required.");
      return;
    }

    setIsSapLoading(true);
    setSapError("");
    setSapPreview(null);

    try {
      const res = await fetch(
        `${API_BASE_URL}/api/integrations/sap/odata/fetch`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            applySapServerOverrides({
              resource_path: trimmedPath,
              params: { $format: "xml" },
              limit: resolveSapLimit(),
            })
          ),
        }
      );

      const data = await res.json();
      if (!res.ok || data?.success === false) {
        throw new Error(data?.error || "Failed to fetch SAP feed.");
      }

      setSapPreview(data);
      setSapIngestResult(null);
    } catch (err) {
      setSapError(err.message || "Failed to fetch SAP feed.");
    } finally {
      setIsSapLoading(false);
    }
  };

  const handleSapIngest = async () => {
    if (!ensureBuilderAccess()) return;
    if (!sapSelectedServer) {
      setSapError("Select a server before ingesting.");
      return;
    }
    const trimmedPath = sapResourcePath.trim();

    if (!trimmedPath) {
      setSapError("Resource path is required.");
      return;
    }

    const chosenLabel = promptForAgentName(sapAgentLabel);
    if (!chosenLabel) {
      setSapError("SAP ingest cancelled.");
      return;
    }

    setSapAgentLabel(chosenLabel);
    const trimmedLabel = chosenLabel.trim();

    let createdAgentId = null;
    let reuseAgentLog = null;
    const normalizedTargetLabel = trimmedLabel.toLowerCase();
    const existingAgentMatch = agents.find((agent) => {
      if (!agent) return false;
      const name = typeof agent.name === "string" ? agent.name.trim().toLowerCase() : "";
      const label = typeof agent.label === "string" ? agent.label.trim().toLowerCase() : "";
      return name === normalizedTargetLabel || label === normalizedTargetLabel;
    });
    if (existingAgentMatch) {
      const parsedId = Number(existingAgentMatch.id);
      if (Number.isFinite(parsedId) && parsedId > 0) {
        createdAgentId = parsedId;
        reuseAgentLog = `Using existing agent "${existingAgentMatch.name || trimmedLabel}" (id=${parsedId}) for this ingestion run.`;
      }
    }

    setIsSapIngesting(true);
    setSapError("");

    try {
      const res = await fetch(
        `${API_BASE_URL}/api/integrations/sap/odata/ingest`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            applySapServerOverrides({
              agent_label: trimmedLabel,
              resource_path: trimmedPath,
              params: { $format: "xml" },
              row_limit: resolveSapLimit(),
              chunk_size: 3,
              create_new_agent: true,
              replace_existing: false,
              home_tab: RESERVED_TAB_NAME,
            })
          ),
        }
      );

      const data = await res.json();
      if (!res.ok || data?.success === false) {
        throw new Error(data?.error || "Failed to ingest SAP feed.");
      }

      const aggregatedResult = {
        agent: data.agent,
        reports: data.report
          ? [
              {
                ...data.report,
                entity_set_id: trimmedPath,
                entity_set_description:
                  data.report?.description || trimmedPath,
              },
            ]
          : [],
        sap: {
          resource_path: data.sap?.resource_path || trimmedPath,
          total_rows: data.sap?.total_rows ?? null,
          total_requested: 1,
          total_succeeded: data.report ? 1 : 0,
          total_failed: data.report ? 0 : 1,
        },
        raw: [data],
        failures: data.report ? [] : [{ entitySetId: trimmedPath, message: "No report returned from ingestion." }],
      };
      const primaryReport = aggregatedResult.reports[0] || null;
      aggregatedResult.primary_report = primaryReport;
      if (!aggregatedResult.report) {
        aggregatedResult.report = primaryReport;
      }

      setSapIngestResult(aggregatedResult);
      window.dispatchEvent(new Event("sidebar:refresh"));
      window.dispatchEvent(new Event("dashboard:refresh"));
  } catch (err) {
    setSapError(err.message || "Failed to ingest SAP feed.");
  } finally {
    setIsSapIngesting(false);
  }
};

  const handleLoadSapRoles = async ({ throwOnError = false } = {}) => {
    if (!ensureBuilderAccess()) return;
    if (!sapSelectedServer) {
      setSapRoleError("Select a server before loading roles.");
      return;
    }
    const trimmedPath = sapResourcePath.trim();
    if (!trimmedPath) {
      setSapRoleError("Resource path is required to load roles.");
      return;
    }

    setIsSapRolesLoading(true);
    setSapRoleError("");
    setSapRoles([]);
    setSapRolesCount(0);
    setSelectedRole("");
    setSapServices([]);
    setSapServicesCount(0);
    setSapServicePage(0);
    setSelectedService("");

    try {
      const res = await fetch(
        `${API_BASE_URL}/api/integrations/sap/odata/fetch`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            applySapServerOverrides({
              resource_path: trimmedPath,
              return_full_dataset: true,
              params: { $format: "xml" },
            })
          ),
        }
      );

      const data = await res.json();
      if (!res.ok || data?.success === false) {
        throw new Error(data?.error || "Failed to load roles.");
      }

      const entries = Array.isArray(data.entries) ? data.entries : [];
      const uniqueRoles = [];
      const seen = new Set();

      for (const entry of entries) {
        const name =
          entry?.Role_Name ||
          entry?.ROLE_NAME ||
          entry?.role_name ||
          entry?.RoleName;
        if (!name) continue;

        const normalized = String(name).trim();
        if (!normalized || seen.has(normalized)) continue;
        seen.add(normalized);

        const description =
          entry?.Role_Desc ||
          entry?.ROLE_DESC ||
          entry?.role_desc ||
          entry?.RoleDesc ||
          "";

        uniqueRoles.push({
          name: normalized,
          description: description || "",
          raw: entry,
        });
      }

      setSapRoles(uniqueRoles);
      setSapRolesCount(data.count ?? uniqueRoles.length);
      return uniqueRoles;
    } catch (err) {
      const message = err?.message || "Failed to load roles.";
      setSapRoleError(message);
      if (throwOnError) {
        throw err instanceof Error ? err : new Error(message);
      }
      return [];
    } finally {
      setIsSapRolesLoading(false);
    }
  };

  const fetchSapServicesForRole = async (
    roleName,
    { throwOnError = false } = {}
  ) => {
    if (!ensureBuilderAccess()) return;
    if (!sapSelectedServer) {
      setSapServiceError("Select a server before browsing services.");
      return [];
    }
    if (!roleName) {
      setSapServices([]);
      setSapServicesCount(0);
      setSapServicePage(0);
      setSelectedService("");
      return;
    }

    const trimmedServicePath = sapServicePath.trim();
    const defaultPath =
      "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ScopedServiceCollection";
    const encodedRole = encodeURIComponent(roleName);
    const odataLiteral = `'${roleName.replace(/'/g, "''")}'`;
    const odataLiteralEncoded = encodeURIComponent(odataLiteral);
    const baseServicePath = trimmedServicePath || defaultPath;

    let resourcePath = baseServicePath
      .replaceAll("{{role_literal_url}}", odataLiteralEncoded)
      .replaceAll("{{role_literal}}", odataLiteral)
      .replaceAll("{{role_url}}", encodedRole)
      .replaceAll("{{role_encoded}}", encodedRole)
      .replaceAll("{{role}}", roleName);

    resourcePath = resourcePath.replace(/\s/g, "%20");

    setIsSapServicesLoading(true);
    setSapServiceError("");
    setSapServices([]);
    setSapServicesCount(0);
    setSapServicePage(0);
    setSelectedService("");
    setSapEntitySetWarning("");

    try {
      const params = { $format: "xml" };
      if (!params["sap-client"]) {
        params["sap-client"] = ROLE_SERVICE_CLIENT;
      }
      const limitValue = Number(sapServiceLimit);
      const topValue =
        Number.isFinite(limitValue) && limitValue > 0
          ? Math.floor(limitValue)
          : undefined;

      const payload = applySapServerOverrides({
        role_name: roleName,
        resource_path: resourcePath,
        params,
        role_service_resource_path: ROLE_SERVICE_RESOURCE_PATH,
        role_column: "Role_Name",
        service_column: "service",
        role_desc_column: "Role_Desc",
      });
      if (topValue) {
        payload.top = topValue;
      }

      let entries = [];
      let totalCount = null;
      let fallbackUsed = false;

      const fetchUnscopedServices = async () => {
        const fallbackRes = await authFetch(
          `${API_BASE_URL}/api/integrations/sap/odata/fetch`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(
              applySapServerOverrides({
                resource_path: resourcePath,
                return_full_dataset: true,
                params,
              })
            ),
          }
        );

        const fallbackData = await fallbackRes.json();
        if (!fallbackRes.ok || fallbackData?.success === false) {
          throw new Error(
            fallbackData?.error ||
              "Failed to load services for role (fallback request)."
          );
        }

        const rawEntries = Array.isArray(fallbackData.entries)
          ? fallbackData.entries
          : [];
        const normalizedRole = roleName.trim().toLowerCase();
        const candidateFields = [
          "RoleName",
          "roleName",
          "ROLENAME",
          "ROLE_NAME",
          "Role_Name",
          "role_name",
          "Role",
          "role",
        ];
        const filtered = rawEntries.filter((entry) =>
          candidateFields.some((field) => {
            const value = entry?.[field];
            if (value === undefined || value === null) return false;
            return String(value).trim().toLowerCase() === normalizedRole;
          })
        );

        const derivedCount =
          filtered.length ||
          (typeof fallbackData.count === "number" ? fallbackData.count : null);

        return { entries: filtered, count: derivedCount };
      };

      const hydrateFromFallback = async () => {
        fallbackUsed = true;
        const { entries: fallbackEntries, count: fallbackCount } =
          await fetchUnscopedServices();
        entries = fallbackEntries;
        totalCount = fallbackCount;
      };

      try {
        const res = await authFetch(
          `${API_BASE_URL}/api/integrations/sap/odata/role-services`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          }
        );

        const data = await res.json();
        if (!res.ok || data?.success === false) {
          throw new Error(data?.error || "Failed to load services for role.");
        }
        entries = Array.isArray(data.entries) ? data.entries : [];
        totalCount = data.count ?? entries.length;
      } catch (roleErr) {
        const message = roleErr?.message || "";
        const shouldFallback =
          /Property\s+Role/i.test(message) ||
          /RoleName/i.test(message) ||
          /Invalid URI segment/i.test(message);
        if (!shouldFallback) {
          throw roleErr;
        }
        await hydrateFromFallback();
      }

      if (
        !fallbackUsed &&
        entries.length === 0 &&
        payload.role_service_resource_path
      ) {
        await hydrateFromFallback();
      }

      let entriesWithRole = entries.map((entry) =>
        normalizeRoleServiceEntry(entry, roleName)
      );
      if (entriesWithRole.length === 0) {
        setSapServiceError(
          "No services reported for this role. Confirm the role/service endpoint has data."
        );
      } else {
        setSapServiceError("");
      }
      setSapServices(entriesWithRole);
      setSapServicePage(0);
      setSapServicesCount(totalCount ?? entriesWithRole.length);
      if (fallbackUsed) {
        setSapEntitySetWarning(
          "SAP gateway does not support role-scoped filtering for this path; showing locally filtered services instead."
        );
      }
      return entriesWithRole;
    } catch (err) {
      const message = err?.message || "Failed to load services for role.";
      setSapServiceError(message);
      if (throwOnError) {
        throw err instanceof Error ? err : new Error(message);
      }
      return [];
    } finally {
      setIsSapServicesLoading(false);
    }
  };

  const handleRoleChange = async (event) => {
    const value = event.target.value;
    setSelectedRole(value);
    setSapIngestResult(null);
    try {
      await fetchSapServicesForRole(value);
    } catch (err) {
      console.error("Failed to load services for selected role", err);
    }
  };

  const handleServiceChange = (event) => {
    setSelectedService(event.target.value);
    setSapServiceError("");
    setSapEntitySetError("");
    setSapEntitySetWarning("");
    setSapEntitySets([]);
    setSapIngestResult(null);
  };

  const handleSapServicesPrevPage = () => {
    setSapServicePage((prev) => Math.max(prev - 1, 0));
  };

  const handleSapServicesNextPage = () => {
    setSapServicePage((prev) => {
      const maxPage = Math.max(
        Math.ceil(sapServices.length / SAP_SERVICES_PAGE_SIZE) - 1,
        0
      );
      return Math.min(prev + 1, maxPage);
    });
  };

  const handleLoadManualService = () => {
    if (!ensureBuilderAccess()) return;
    const trimmedId = manualServiceId.trim();
    if (!trimmedId) {
      setSapServiceError("Service ID is required before loading entity sets.");
      return;
    }

    const trimmedServiceUrl = manualServiceUrl.trim();
    const trimmedMetadataUrl = manualMetadataUrl.trim();

    const manualEntry = {
      ID: trimmedId,
      Title: trimmedId,
      Description: "Manual service entry",
      ServiceUrl: trimmedServiceUrl,
      MetadataUrl: trimmedMetadataUrl,
      __roleName: "Manual",
    };

    setSapServices([manualEntry]);
    setSapServicesCount(1);
    setSapServicePage(0);
    setSelectedRole("");
    setSapServiceError("");
    setSapRoleError("");
    setSapEntitySetError("");
    setSapEntitySetWarning("");
    setSelectedService(trimmedId);
    setSapEntitySets([]);
    setSapIngestResult(null);
  };

  const resolveServiceReference = (serviceId) => {
    if (!serviceId) return null;
    const fromCatalog = sapServices.find((svc) => svc.ID === serviceId);
    if (fromCatalog) {
      return fromCatalog;
    }
    const fromQueue = queuedServices.find((entry) => entry.id === serviceId);
    if (fromQueue) {
      return {
        ID: fromQueue.id,
        Title: fromQueue.title,
        Description: fromQueue.description,
        ServiceUrl: fromQueue.serviceUrl,
        MetadataUrl: fromQueue.metadataUrl,
        __roleName: fromQueue.roleName,
      };
    }
    return null;
  };

  const handleQueueService = async (service, roleNameOverride = "") => {
    if (!service || !service.ID) {
      setSapServiceError("Select a service before adding it to the agent.");
      return false;
    }

    const roleLabel = deriveServiceRoleLabel(
      service,
      roleNameOverride || selectedRole
    );

    setSapServiceError("");
    setQueuedServices((prev) => {
      if (prev.some((entry) => entry.id === service.ID)) {
        return prev;
      }
      return [
        ...prev,
        {
          id: service.ID,
          title: service.Title || service.ID,
          description: service.Description || service.ID,
          roleName: roleLabel,
          serviceUrl: service.ServiceUrl || "",
          metadataUrl: service.MetadataUrl || "",
        },
      ];
    });

    try {
      await ensureEntitySetsForService(service);
      return true;
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : typeof err === "string"
          ? err
          : "Failed to load entity sets for the queued service.";
      setSapServiceError(message);
      return false;
    }
  };

  const removeQueuedService = (serviceId) => {
    setQueuedServices((prev) => prev.filter((entry) => entry.id !== serviceId));
  };

  const refreshQueuedService = async (serviceId) => {
    const reference = resolveServiceReference(serviceId);
    if (!reference) {
      setSapServiceError("Unable to resolve service metadata for refresh.");
      return;
    }

    try {
      await ensureEntitySetsForService(reference, { forceRefresh: true });
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : typeof err === "string"
          ? err
          : "Failed to refresh entity sets.";
      setSapServiceError(message);
    }
  };

  const handleAddSelectedService = () => {
    if (!ensureBuilderAccess()) return;
    if (!selectedService) {
      setSapServiceError("Select a service before adding it to the agent.");
      return;
    }
    const service = sapServices.find((svc) => svc.ID === selectedService);
    if (!service) {
      setSapServiceError("Unable to resolve the selected service.");
      return;
    }
    handleQueueService(
      service,
      deriveServiceRoleLabel(service, selectedRole)
    );
  };

  const handleIngestQueuedServices = async ({ agentLabelOverride } = {}) => {
    if (!ensureBuilderAccess()) return null;
    if (!sapSelectedServer) {
      setSapServiceError("Select a server before ingesting services.");
      return null;
    }
    if (queuedServices.length === 0) {
      setSapServiceError(
        "Add at least one service to the queue before ingesting."
      );
      return null;
    }

    const baseLabel =
      (sapAgentLabel ||
        queuedServices[0]?.title ||
        queuedServices[0]?.id ||
        "").trim() || "SAP Service Agent";

    let chosenLabel = null;
    if (typeof agentLabelOverride === "string") {
      const trimmedOverride = agentLabelOverride.trim();
      if (!trimmedOverride) {
        setSapServiceError("Agent name cannot be blank.");
        return null;
      }
      chosenLabel = trimmedOverride;
    } else {
      const promptedLabel = promptForAgentName(baseLabel);
      if (!promptedLabel) {
        setSapServiceError("SAP ingest cancelled.");
        return null;
      }
      chosenLabel = promptedLabel.trim();
    }

    setSapAgentLabel(chosenLabel);
    const trimmedLabel = chosenLabel;
    const normalizedTargetLabel = trimmedLabel.toLowerCase();

    let createdAgentId = null;
    let reuseAgentLog = null;
    const existingAgentMatch = agents.find((agent) => {
      if (!agent) return false;
      const name =
        typeof agent.name === "string" ? agent.name.trim().toLowerCase() : "";
      const label =
        typeof agent.label === "string" ? agent.label.trim().toLowerCase() : "";
      return name === normalizedTargetLabel || label === normalizedTargetLabel;
    });
    if (existingAgentMatch) {
      const parsedId = Number(existingAgentMatch.id);
      if (Number.isFinite(parsedId)) {
        createdAgentId = parsedId;
        reuseAgentLog = `Using existing agent "${existingAgentMatch.name || trimmedLabel}" (id=${parsedId}) for this ingestion run.`;
      }
    }

    setIsSapIngesting(true);
    let aggregatedResult = null;

    try {
      const manifestFailures = [];
      const manifests = [];
      for (const queued of queuedServices) {
        const reference =
          resolveServiceReference(queued.id) || {
            ID: queued.id,
            Title: queued.title,
            Description: queued.description,
            ServiceUrl: queued.serviceUrl,
            MetadataUrl: queued.metadataUrl,
            __roleName: queued.roleName,
          };
        try {
          const manifest = await ensureEntitySetsForService(reference);
          manifests.push({
            queue: queued,
            reference,
            entitySets: Array.isArray(manifest.entries) ? manifest.entries : [],
            serviceUrl:
              manifest.serviceUrl ||
              reference.ServiceUrl ||
              queued.serviceUrl ||
              "",
            metadataUrl:
              manifest.metadataUrl ||
              reference.MetadataUrl ||
              queued.metadataUrl ||
              "",
          });
        } catch (err) {
          const message =
            err instanceof Error
              ? err.message
              : typeof err === "string"
              ? err
              : "Unable to load entity sets.";
          manifestFailures.push({
            serviceId: queued.id,
            title: queued.title,
            message,
          });
          appendSapLog(
            `Skipping ${queued.title || queued.id}: ${message}`
          );
        }
      }

      manifests
        .filter((manifest) => !(manifest.serviceUrl || "").trim().length)
        .forEach((manifest) => {
          manifestFailures.push({
            serviceId: manifest.queue.id,
            title: manifest.queue.title,
            message: "Service URL is missing for this service.",
          });
          appendSapLog(
            `Skipping ${manifest.queue.title || manifest.queue.id}: missing ServiceUrl.`
          );
        });

      const servicesReady = manifests.filter(
        (manifest) => (manifest.serviceUrl || "").trim().length > 0
      );
      const totalEntitySets = servicesReady.reduce(
        (sum, manifest) => sum + manifest.entitySets.length,
        0
      );

      if (!servicesReady.length) {
        setSapServiceError(
          "Unable to ingest because none of the queued services could be loaded."
        );
        setSapIngestLogs([
          "Ingestion aborted: no services with available entity sets.",
        ]);
        return null;
      }

      const ingestLabel = trimmedLabel || "SAP Agent";
      const initialLogs = [
        `Preparing to ingest ${servicesReady.length} service${
          servicesReady.length === 1 ? "" : "s"
        } (${totalEntitySets} entity set${
          totalEntitySets === 1 ? "" : "s"
        } total) for ${ingestLabel}.`,
        "Backend is organizing the data and preparing the agent. This may take a minute.",
      ];
      if (reuseAgentLog) {
        initialLogs.push(reuseAgentLog);
      }
      if (manifestFailures.length > 0) {
        initialLogs.push(
          `Warning: ${manifestFailures.length} service${
            manifestFailures.length === 1 ? "" : "s"
          } skipped due to metadata issues.`
        );
      }
      setSapIngestLogs(initialLogs);

      setSapServiceError("");
      setSapEntitySetError("");
      setSapIngestResult(null);

      const limitValue = Number(sapServiceLimit);
      const baseParams = { $format: "xml" };
      if (Number.isFinite(limitValue) && limitValue > 0) {
        baseParams.$top = Math.floor(limitValue);
      }

      const ingestionSummaries = [];
      const ingestionFailures = [...manifestFailures];
      const serviceRollups = [];
      let datasetIndex = 0;

      for (let serviceIdx = 0; serviceIdx < servicesReady.length; serviceIdx += 1) {
        const manifest = servicesReady[serviceIdx];
        const { queue, entitySets, serviceUrl } = manifest;
        const trimmedServiceUrl = serviceUrl.replace(/\/$/, "");

        const serviceStats = {
          id: queue.id,
          title: queue.title,
          roleName: queue.roleName,
          total_entity_sets: entitySets.length,
          ingested_entity_sets: 0,
          entity_sets: [],
          failures: [],
        };

        if (!entitySets.length) {
          appendSapLog(
            `Service ${queue.title || queue.id} has no entity sets to ingest.`
          );
          serviceRollups.push(serviceStats);
          continue;
        }

        appendSapLog(
          `Service ${queue.title || queue.id}: ingesting ${entitySets.length} entity set${
            entitySets.length === 1 ? "" : "s"
          }.`
        );

        for (let setIdx = 0; setIdx < entitySets.length; setIdx += 1) {
          const entitySet = entitySets[setIdx];
          const canonicalEntitySet = (
            entitySet.canonicalName ||
            entitySet.Description ||
            entitySet.ID ||
            ""
          ).trim();

          if (!canonicalEntitySet) {
            const message = "Missing a valid collection name.";
            ingestionFailures.push({
              entitySetId: entitySet.ID,
              message,
            });
            serviceStats.failures.push({
              entitySetId: entitySet.ID,
              message,
            });
            appendSapLog(
              `Skipping ${queue.title || queue.id} / ${
                entitySet.ID || `entity-${setIdx + 1}`
              }: ${message}`
            );
            continue;
          }

          const resourcePath = `${trimmedServiceUrl}/${canonicalEntitySet}`;
          const params = { ...baseParams };

          const validation = await validateEntitySetData({
            resourcePath,
            params,
          });
          if (!validation.valid) {
            const message =
              validation.reason || "Failed to validate entity set data.";
            ingestionFailures.push({
              entitySetId: entitySet.ID,
              serviceId: queue.id,
              message,
            });
            serviceStats.failures.push({
              entitySetId: entitySet.ID,
              message,
            });
            appendSapLog(
              `Skipping ${canonicalEntitySet} (${queue.title || queue.id}): ${message}`
            );
            continue;
          }

          let agentIdForRequest = null;
          if (createdAgentId != null) {
            const parsedId = Number(createdAgentId);
            if (Number.isFinite(parsedId) && parsedId > 0) {
              agentIdForRequest = parsedId;
            }
          }
          const isFirstIngest = agentIdForRequest == null;

          const body = applySapServerOverrides({
            agent_label: trimmedLabel,
            agent_id: agentIdForRequest ?? undefined,
            resource_path: resourcePath,
            params,
            row_limit: Number.isFinite(limitValue)
              ? Math.floor(limitValue)
              : undefined,
            chunk_size: 3,
            create_new_agent: isFirstIngest,
            replace_existing: false,
            display_order: datasetIndex,
            home_tab: isFirstIngest ? RESERVED_TAB_NAME : undefined,
            agent_description: isFirstIngest
              ? `${trimmedLabel} ingest`
              : undefined,
            report_title: queue.title || queue.id,
            report_description:
              `Service ${queue.title || queue.id} - entity set ${
                entitySet.Description || canonicalEntitySet
              }`,
            metadata: {
              service_id: queue.id,
              service_title: queue.title,
              service_role: queue.roleName,
              entity_set_id: entitySet.ID,
              entity_set_label: entitySet.Description || canonicalEntitySet,
              entity_set_description: entitySet.Description || canonicalEntitySet,
              service_url: manifest.serviceUrl || queue.serviceUrl || "",
            },
          });

          appendSapLog(
            `(${datasetIndex + 1}) Fetching ${canonicalEntitySet} from ${queue.title || queue.id}...`
          );

          try {
            const res = await fetch(
              `${API_BASE_URL}/api/integrations/sap/odata/ingest`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
              }
            );

            const data = await res.json();
            if (!res.ok || data?.success === false) {
              throw new Error(
                data?.error || "Failed to ingest selected entity set."
              );
            }

            let newAgentId = null;
            if (data?.agent?.id != null) {
              const parsedId = Number(data.agent.id);
              if (Number.isFinite(parsedId) && parsedId > 0) {
                newAgentId = parsedId;
              }
            }
            if (newAgentId != null) {
              createdAgentId = newAgentId;
            }

            const summary = data?.processing_summary || {};
            const rows = summary.row_count ?? data?.report?.row_count;
            const totalSeconds =
              typeof summary.total_ms === "number"
                ? (summary.total_ms / 1000).toFixed(1)
                : null;
            const storedChunks =
              summary.stored_documents ??
              data?.vector_store?.stored_documents ??
              null;

            let completionLine = `Completed ${canonicalEntitySet}`;
            if (rows != null) {
              completionLine += ` (${rows} row${rows === 1 ? "" : "s"})`;
            }
            if (totalSeconds) {
              completionLine += ` in ${totalSeconds}s`;
            }
            if (storedChunks != null) {
              completionLine += `; stored ${storedChunks} chunk${
                storedChunks === 1 ? "" : "s"
              }`;
            }
            appendSapLog(`${completionLine}.`);

            serviceStats.ingested_entity_sets += 1;
            serviceStats.entity_sets.push({
              entitySetId: entitySet.ID,
              description: entitySet.Description || canonicalEntitySet,
              reportId: data?.report?.id ?? null,
            });

            ingestionSummaries.push({
              entitySetId: entitySet.ID,
              serviceId: queue.id,
              serviceTitle: queue.title,
              details: entitySet,
              data,
            });
          } catch (err) {
            const errorMessage =
              err instanceof Error
                ? err.message
                : typeof err === "string"
                ? err
                : "Failed to ingest selected entity set.";
            ingestionFailures.push({
              entitySetId: entitySet.ID,
              serviceId: queue.id,
              message: errorMessage,
            });
            serviceStats.failures.push({
              entitySetId: entitySet.ID,
              message: errorMessage,
            });
            appendSapLog(
              `Failed to ingest ${canonicalEntitySet} (${queue.title || queue.id}): ${errorMessage}`
            );
          }

          datasetIndex += 1;
        }

        serviceRollups.push(serviceStats);
      }

      appendSapLog(
        `Ingestion run finished: ${ingestionSummaries.length}/${datasetIndex} datasets succeeded, ${ingestionFailures.length} failures.`
      );

      if (ingestionSummaries.length > 0) {
        const totalRows = ingestionSummaries.reduce(
          (sum, item) => sum + (item.data?.report?.row_count || 0),
          0
        );

        const aggregated = {
          agent: ingestionSummaries[0].data.agent,
          reports: ingestionSummaries
            .map((item) =>
              item.data?.report
                ? {
                    ...item.data.report,
                    entity_set_id: item.entitySetId,
                    entity_set_description:
                      item.details?.Description || item.entitySetId,
                    service_id: item.serviceId,
                    service_title: item.serviceTitle,
                  }
                : null
            )
            .filter(Boolean),
          sap: {
            services: serviceRollups,
            total_requested: datasetIndex,
            total_succeeded: ingestionSummaries.length,
            total_failed: ingestionFailures.length,
            total_rows: totalRows,
          },
          raw: ingestionSummaries.map((item) => item.data),
          failures: ingestionFailures,
        };

        const primaryReport = aggregated.reports[0] || null;
        aggregated.primary_report = primaryReport;
        if (!aggregated.report && primaryReport) {
          aggregated.report = primaryReport;
        }

        const agentName =
          aggregated.agent?.name || aggregated.agent?.label || ingestLabel;
        appendSapLog(
          `Agent ${agentName} now has ${aggregated.reports.length} dataset${
            aggregated.reports.length === 1 ? "" : "s"
          } linked.`
        );

        setSapIngestResult(aggregated);
        window.dispatchEvent(new Event("sidebar:refresh"));
        window.dispatchEvent(new Event("dashboard:refresh"));
        setQueuedServices([]);
        aggregatedResult = aggregated;
      } else {
        setSapIngestResult(null);
        setSapServiceError(
          "Failed to ingest the queued services. Verify filters and try again."
        );
        appendSapLog("No datasets were ingested. Verify filters and try again.");
        aggregatedResult = null;
      }

      if (ingestionFailures.length > 0) {
        const failureMessage = ingestionFailures
          .map((failure) => {
            const scope = failure.serviceId
              ? `${failure.serviceId}/${failure.entitySetId || "unknown"}`
              : failure.entitySetId || failure.serviceId || "Unknown";
            return `${scope}: ${failure.message || "Unknown failure"}`;
          })
          .join(" | ");
        setSapEntitySetError(
          `Some services failed to ingest: ${failureMessage}`
        );
        if (ingestionSummaries.length > 0) {
          setSapServiceError(
            "Ingestion completed with partial failures. Review details below."
          );
        }
        appendSapLog(
          "Some services failed to ingest. Check the error details below."
        );
      } else {
        setSapEntitySetError("");
        if (ingestionSummaries.length > 0) {
          setSapServiceError("");
        }
      }
      return aggregatedResult;
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : typeof err === "string"
          ? err
          : "Unexpected error during ingestion.";
      setSapServiceError(message);
      appendSapLog(`Ingestion aborted: ${message}`);
      return null;
    } finally {
      setIsSapIngesting(false);
    }
  };

  const renderIcon = (iconName) => {
    const Icon = LucideIcons[iconName] || LucideIcons.Cpu;
    return <Icon className="w-6 h-6" />;
  };

  const agentsByTab = useMemo(() => {
    const counts = new Map();
    const addCount = (tabName) => {
      const normalized = normalizeTabName(tabName);
      if (!normalized) return;
      counts.set(normalized, (counts.get(normalized) || 0) + 1);
    };

    agents.forEach((agent) => {
      const tabs =
        Array.isArray(agent.home_tabs) && agent.home_tabs.length
          ? agent.home_tabs
          : [agent.home_tab || RESERVED_TAB_NAME];
      Array.from(new Set(tabs.map((t) => normalizeTabName(t)).filter(Boolean))).forEach(
        addCount
      );
    });

    counts.set("All Agents", agents.length);
    return counts;
  }, [agents]);

  const tabOptions = useMemo(() => {
    const normalizedTabs = homeTabs.map((tab) => {
      const normalizedName = normalizeTabName(tab.name);
      const agentIds = Array.isArray(tab.agent_ids)
        ? tab.agent_ids
            .map((id) => Number(id))
            .filter((id) => Number.isFinite(id))
        : [];
      const computedCount = agentsByTab.get(normalizedName) || 0;

      return {
        id: tab.id ?? null,
        name: normalizedName,
        agent_count: computedCount ?? 0,
        tab_order: tab.tab_order ?? null,
        agent_ids: agentIds,
      };
    });

    const sortedTabs = normalizedTabs.sort((a, b) => {
      const orderA = a.tab_order;
      const orderB = b.tab_order;
      if (orderA == null && orderB == null) {
        return a.name.localeCompare(b.name);
      }
      if (orderA == null) return 1;
      if (orderB == null) return -1;
      if (orderA === orderB) {
        return a.name.localeCompare(b.name);
      }
      return orderA - orderB;
    });

    const visibleTabs = sortedTabs.filter(
      (tab) => tab.agent_count > 0 && tab.name !== RESERVED_TAB_NAME
    );

    const allAgentsTab = {
      id: null,
      name: "All Agents",
      agent_count: agentsByTab.get("All Agents") || 0,
      tab_order: -1,
      agent_ids: [],
    };

    return [
      {
        ...allAgentsTab,
      },
      ...visibleTabs,
    ];
  }, [homeTabs, agents, agentsByTab]);

  useEffect(() => {
    const tabNames = tabOptions.map((tab) => tab.name);
    if (!tabNames.includes(activeTab)) {
      setActiveTab(tabNames[0] || "All Agents");
    }
  }, [tabOptions, activeTab]);

  const existingTabNames = useMemo(() => {
    const names = homeTabs.map((tab) => normalizeTabName(tab.name));
    return Array.from(new Set(names)).filter(
      (name) => name !== "All Agents" && name !== RESERVED_TAB_NAME
    );
  }, [homeTabs]);

  const filteredAgents = useMemo(() => {
    if (activeTab === "All Agents") {
      return agents;
    }
    const normalizedActive = normalizeTabName(activeTab);
    return agents.filter((agent) => {
      const tabs =
        Array.isArray(agent.home_tabs) && agent.home_tabs.length
          ? agent.home_tabs
          : [agent.home_tab];
      return tabs.some(
        (tab) => normalizeTabName(tab) === normalizedActive
      );
    });
  }, [agents, activeTab]);

  const selectableAgents = useMemo(
    () =>
      agents
        .filter((agent) => Number.isFinite(Number(agent.id)))
        .map((agent) => ({
          id: Number(agent.id),
          name: agent.name,
          home_tabs: Array.isArray(agent.home_tabs)
            ? agent.home_tabs.map((tab) => normalizeTabName(tab))
            : [normalizeTabName(agent.home_tab)],
        }))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [agents]
  );

  const sapPreviewEntries = useMemo(() => {
    if (!sapPreview || !Array.isArray(sapPreview.entries)) return [];
    return sapPreview.entries.slice(0, 5);
  }, [sapPreview]);

  const sapPreviewColumns = useMemo(() => {
    if (!sapPreview) return [];
    if (Array.isArray(sapPreview.columns) && sapPreview.columns.length > 0) {
      return sapPreview.columns;
    }
    if (sapPreview.entries && sapPreview.entries.length > 0) {
      return Object.keys(sapPreview.entries[0]);
    }
    return [];
  }, [sapPreview]);

  const sapRoleOptions = useMemo(() => {
    if (!sapRoles || sapRoles.length === 0) return [];
    return sapRoles.map((role) => ({
      value: role.name,
      label: role.name,
      description: role.description,
    }));
  }, [sapRoles]);

  const filteredSapRoleOptions = useMemo(() => {
    const query = sapRoleSearch.trim().toLowerCase();
    if (!query) return sapRoleOptions;
    return sapRoleOptions.filter((role) => {
      const haystack = `${role.label} ${role.description || ""}`.toLowerCase();
      return haystack.includes(query);
    });
  }, [sapRoleOptions, sapRoleSearch]);

  const totalSapServicePages = Math.ceil(
    Math.max(sapServices.length, 1) / SAP_SERVICES_PAGE_SIZE
  );
  const maxSapServicePageIndex = Math.max(totalSapServicePages - 1, 0);
  const effectiveSapServicePage = Math.min(
    sapServicePage,
    maxSapServicePageIndex
  );
  const sapServicePreviewEntries = useMemo(() => {
    const start = effectiveSapServicePage * SAP_SERVICES_PAGE_SIZE;
    return sapServices.slice(start, start + SAP_SERVICES_PAGE_SIZE);
  }, [sapServices, effectiveSapServicePage]);
  useEffect(() => {
    setSapServicePage((prev) => Math.min(prev, maxSapServicePageIndex));
  }, [maxSapServicePageIndex]);
  const sapServicePageStartIndex =
    sapServices.length === 0
      ? 0
      : effectiveSapServicePage * SAP_SERVICES_PAGE_SIZE + 1;
  const sapServicePageEndIndex =
    sapServices.length === 0
      ? 0
      : Math.min(
          sapServices.length,
          (effectiveSapServicePage + 1) * SAP_SERVICES_PAGE_SIZE
        );
  const totalSapServicesDisplay =
    sapServicesCount || sapServices.length;

  const selectedServiceDetails = useMemo(() => {
    if (!selectedService) return null;
    return (
      sapServices.find((service) => service.ID === selectedService) || null
    );
  }, [selectedService, sapServices]);

  const isEditMode = tabModalMode === "edit";

  return (
    <div className="min-h-screen bg-gradient-to-b from-gray-50 to-gray-100 relative overflow-hidden">
      {/* subtle grid pattern */}
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_1px_1px,#d1d5db_1px,transparent_0)] [background-size:20px_20px] opacity-5 pointer-events-none"></div>

        {/* Hero Banner */}
        <div className="relative bg-[#0b1120] text-white overflow-hidden">
          {/* Background image */}
          <img
            src={bg}
            alt=""
            className="absolute inset-0 w-full h-full object-cover opacity-70"
          />

          {/* Layout container */}
          <div className="relative flex flex-col md:flex-row items-center justify-between py-16 px-6 md:px-16 z-10 w-full">

            {/* LEFT: Logo + Brand (flush left) */}
            <div className="flex flex-col items-start text-left md:w-1/3 md:pl-10 lg:pl-0">
              <div className="flex items-center gap-2">
                <img
                  src={logo}
                  alt="Agentnomics Logo"
                  className="w-14 h-14 md:w-16 md:h-16 object-contain drop-shadow-lg"
                />
                <h1 className="text-4xl md:text-5xl font-extrabold bg-gradient-to-r from-cyan-300 to-blue-400 bg-clip-text text-transparent">
                  Agentnomics
                </h1>
              </div>
            </div>

            {/* CENTER: Headline + tagline */}
            <div className="flex flex-col items-center text-center md:w-1/3 mt-10 md:mt-0 mx-auto">
              <h2 className="text-10xl md:text-3xl font-semibold text-white mb-2">
                Enterprise AI Agents
              </h2>
              <div className="w-20 h-[2px] bg-gradient-to-r from-cyan-400 to-blue-400 mb-3 rounded-full"></div>
              <p className="text-white/80 text-xl md:text-base max-w-md leading-relaxed">
                Smarter Decisions. Faster Outcomes. Powered by AI.
              </p>
            </div>

            {/* RIGHT: User info / admin controls */}
            <div className="mt-10 md:mt-0 md:w-1/3 flex flex-col items-center md:items-end text-center md:text-right gap-3">
              {currentUser && (
                <div className="text-sm text-white/80">
                  Signed in as{" "}
                  <span className="font-semibold text-white">
                    {currentUser.full_name || currentUser.email}
                  </span>
                  {isAdmin && (
                    <span className="ml-2 inline-flex items-center rounded-full bg-white/20 px-2 py-0.5 text-xs font-semibold text-white">
                      Admin
                    </span>
                  )}
                </div>
              )}
              {authLoading && (
                <div className="text-xs text-white/70">Checking access…</div>
              )}
              {authError && !authLoading && (
                <div className="text-xs text-rose-100 bg-white/10 rounded-lg px-3 py-1">
                  {authError}
                </div>
              )}
              {isAdmin && (
                <button
                  type="button"
                  onClick={() => setShowAdminPanel(true)}
                  className="inline-flex items-center rounded-lg bg-white/20 px-4 py-2 text-sm font-semibold text-white shadow hover:bg-white/30 transition disabled:opacity-60"
                >
                  Open Admin Panel
                </button>
              )}
            </div>
          </div>

          {/* Optional bottom fade overlay */}
          <div className="absolute bottom-0 left-0 w-full h-16 bg-gradient-to-t from-[#0b1120] to-transparent"></div>
        </div>




      {showSapModal && canManageAgents && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center px-4 py-6">
          <div className="max-w-5xl w-full bg-white border border-gray-200 shadow-2xl rounded-2xl p-6 overflow-y-auto max-h-[90vh]">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 mb-6">
              <div>
                <h3 className="text-xl font-semibold text-gray-800">
                  SAP OData Ingestion
                </h3>
              </div>
              <button
                type="button"
                onClick={handleCloseSapModal}
                className="inline-flex items-center rounded-lg border border-gray-200 px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-100"
              >
                Close
              </button>
            </div>

          {!sapSelectedServer && (
            <div className="space-y-6">
              <div className="text-center space-y-2">
                <p className="text-sm font-semibold text-indigo-600 uppercase tracking-wide">
                  Select SAP Server
                </p>
                <h4 className="text-2xl font-semibold text-gray-900">
                  Choose the environment to ingest from
                </h4>
                <p className="text-sm text-gray-500 max-w-2xl mx-auto">
                  Each server maps to a different SAP base URL. Pick the system you want to
                  explore, then continue into the conversational ingestion flow.
                </p>
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                {SAP_SERVER_OPTIONS.map((server) => (
                  <button
                    type="button"
                    key={server.id}
                    onClick={() => handleSapServerSelect(server)}
                    disabled={server.disabled}
                    className={`rounded-2xl border text-left p-5 transition-all ${
                      server.disabled
                        ? "border-gray-200 bg-gray-50 cursor-not-allowed opacity-70"
                        : "border-gray-200 bg-white hover:border-indigo-400 hover:shadow-lg"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-3">
                      <div>
                        <p className="text-lg font-semibold text-gray-900">
                          {server.name}
                        </p>
                        <p className="text-sm text-gray-500">
                          {server.description}
                        </p>
                      </div>
                      {server.badge && (
                        <span
                          className={`inline-flex items-center rounded-full px-3 py-1 text-xs font-semibold ${
                            server.badgeColor === "emerald"
                              ? "bg-emerald-100 text-emerald-700"
                              : "bg-gray-200 text-gray-700"
                          }`}
                        >
                          {server.badge}
                        </span>
                      )}
                    </div>
                    {server.note && (
                      <p className="text-xs text-gray-500 mb-4">{server.note}</p>
                    )}
                    <div className="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold text-white bg-indigo-600 shadow hover:bg-indigo-700 disabled:bg-gray-300 disabled:text-gray-600">
                      {server.disabled ? "Unavailable" : "Use this server"}
                      {!server.disabled && (
                        <LucideIcons.ArrowRight className="w-4 h-4" />
                      )}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {sapSelectedServer && (
            <>
              <div className="mb-6 flex flex-col gap-3 rounded-2xl border border-indigo-100 bg-indigo-50/70 p-4 md:flex-row md:items-center md:justify-between">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-indigo-500">
                    Connected Server
                  </p>
                  <p className="text-lg font-semibold text-gray-900">
                    {sapSelectedServer.name}
                  </p>
                  <p className="text-sm text-gray-600">
                    {sapSelectedServer.description}
                  </p>
                  {sapSelectedServer.note && (
                    <p className="text-xs text-gray-500 mt-1">
                      {sapSelectedServer.note}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setSapSelectedServer(null)}
                  className="inline-flex items-center justify-center rounded-xl border border-indigo-200 px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-white transition"
                >
                  Change Server
                </button>
              </div>

          <div className="flex flex-wrap gap-2 rounded-2xl bg-gray-100 p-1 mb-6">
            {[
              { id: "assistant", label: "Assistant" },
              { id: "manual", label: "Manual Tools" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setSapModalView(tab.id)}
                className={`flex-1 rounded-xl px-3 py-2 text-sm font-semibold transition ${
                  sapModalView === tab.id
                    ? "bg-white text-indigo-600 shadow"
                    : "text-gray-600 hover:text-gray-900"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className={sapModalView === "assistant" ? "block" : "hidden"}>
            <SapIngestionChat
              isOpen={showSapModal}
              canManageAgents={canManageAgents}
              sapRoles={sapRoles}
              sapRolesCount={sapRolesCount}
              loadRoles={handleLoadSapRoles}
              rolesLoading={isSapRolesLoading}
              fetchServicesForRole={fetchSapServicesForRole}
              onSelectRole={setSelectedRole}
              onQueueService={handleQueueService}
              queuedServices={queuedServices}
              sapAgentLabel={sapAgentLabel}
              onAgentLabelChange={setSapAgentLabel}
              onIngestQueuedServices={handleIngestQueuedServices}
              isSapIngesting={isSapIngesting}
              selectedServer={sapSelectedServer}
            />
          </div>

          <div className={sapModalView === "manual" ? "block" : "hidden"}>

          {/* <div className="grid gap-4 md:grid-cols-[minmax(0,3fr)_minmax(0,1.2fr)]">
            <label className="flex flex-col">
              <span className="text-sm font-medium text-gray-700 mb-2">
                Resource Path
              </span>
              <input
                type="text"
                className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                value={sapResourcePath}
                onChange={(e) => setSapResourcePath(e.target.value)}
                placeholder="sap/opu/odata/sap/ZXI_ROLE_VALID_SRV/ZXI_ROLE_VALID"
                spellCheck={false}
              />
            </label>

            <label className="flex flex-col">
              <span className="text-sm font-medium text-gray-700 mb-2">
                Row Limit
              </span>
              <input
                type="number"
                min={1}
                max={500}
                className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                value={sapLimit}
                onChange={(e) => setSapLimit(e.target.value)}
              />
            </label>
          </div> */}

          {/* <div className="mt-4 grid gap-4 md:grid-cols-[minmax(0,3fr)_minmax(0,1.2fr)] md:items-end">
            <label className="flex flex-col">
              <span className="text-sm font-medium text-gray-700 mb-2">
                Agent Label (for ingestion)
              </span>
              <input
                type="text"
                className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                value={sapAgentLabel}
                onChange={(e) => setSapAgentLabel(e.target.value)}
                placeholder="SAP Role Explorer"
              />
            </label>

            <div className="flex flex-col md:flex-row gap-3">
              <button
                type="button"
                onClick={handleSapFetch}
                disabled={isSapLoading || isSapIngesting}
                className="flex-1 inline-flex justify-center items-center rounded-lg border border-blue-600 text-blue-600 px-4 py-2 text-sm font-medium hover:bg-blue-50 disabled:opacity-60 disabled:cursor-not-allowed"
              >
                {isSapLoading ? "Fetching..." : "Preview Feed"}
              </button>
              <button
                type="button"
                onClick={handleSapIngest}
                disabled={isSapLoading || isSapIngesting}
                className="flex-1 inline-flex justify-center items-center rounded-lg bg-blue-600 text-white px-4 py-2 text-sm font-medium hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
              >
                {isSapIngesting ? "Ingesting..." : "Ingest & Register"}
              </button>
            </div>
          </div> */}

          <div className="mt-6 border-t border-gray-100 pt-6 space-y-4">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
              <div>
                <h4 className="text-sm font-semibold text-gray-700">
                  Role → Service Explorer
                </h4>
                <p className="text-xs text-gray-500">
                  Load SAP roles from the feed above, then inspect the scoped
                  services made available to each role.
                </p>
              </div>
              <button
                type="button"
                onClick={handleLoadSapRoles}
                disabled={isSapRolesLoading || isSapLoading || isSapIngesting}
                className="inline-flex justify-center items-center rounded-lg border border-indigo-500 text-indigo-600 px-4 py-2 text-sm font-medium hover:bg-indigo-50 disabled:opacity-60 disabled:cursor-not-allowed"
              >
                {isSapRolesLoading ? "Loading Roles..." : "Load Roles"}
              </button>
            </div>

            <div className="grid gap-4 md:grid-cols-[minmax(0,3fr)_minmax(0,1.2fr)]">
              <label className="flex flex-col">
                <span className="text-sm font-medium text-gray-700 mb-2">
                  Scoped Service Path
                </span>
                <input
                  type="text"
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  value={sapServicePath}
                  onChange={(e) => setSapServicePath(e.target.value)}
                  placeholder="sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ScopedServiceCollection"
                  spellCheck={false}
                />
                <span className="text-xs text-gray-500 mt-1">
                  Use placeholders like {"{{"}role{"}}"}, {"{{"}role_url{"}}"},
                  {"{{"}role_literal{"}}"}, or {"{{"}role_literal_url{"}}"} to
                  inject the selected role into the path.
                </span>
              </label>

              <label className="flex flex-col">
                <span className="text-sm font-medium text-gray-700 mb-2">
                  Service Limit
                </span>
                <input
                  type="number"
                  min={1}
                  max={500}
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  value={sapServiceLimit}
                  onChange={(e) => setSapServiceLimit(e.target.value)}
                />
              </label>
            </div>

            <div className="mt-4 border border-gray-200 rounded-lg p-4 bg-gray-50">
              <h4 className="text-sm font-semibold text-gray-700">
                Manual Service Loader
              </h4>
              <p className="text-xs text-gray-500 mt-1">
                Use this when role-based service discovery is unavailable. Supply a service ID
                and optional URLs, then load entity sets directly.
              </p>
              <div className="mt-3 grid gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)_minmax(0,3fr)_auto]">
                <label className="flex flex-col">
                  <span className="text-xs font-medium text-gray-600 mb-1">
                    Service ID
                  </span>
                  <input
                    type="text"
                    className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    placeholder="ZAPI_PURCHASEORDER_PROCESS_SRV_0001"
                    value={manualServiceId}
                    onChange={(e) => setManualServiceId(e.target.value)}
                    spellCheck={false}
                  />
                </label>
                <label className="flex flex-col">
                  <span className="text-xs font-medium text-gray-600 mb-1">
                    Service URL (optional)
                  </span>
                  <input
                    type="text"
                    className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    placeholder="https://host:port/sap/opu/odata/sap/…"
                    value={manualServiceUrl}
                    onChange={(e) => setManualServiceUrl(e.target.value)}
                    spellCheck={false}
                  />
                </label>
                <label className="flex flex-col">
                  <span className="text-xs font-medium text-gray-600 mb-1">
                    Metadata URL (optional)
                  </span>
                  <input
                    type="text"
                    className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    placeholder="https://host:port/sap/opu/odata/sap/.../$metadata"
                    value={manualMetadataUrl}
                    onChange={(e) => setManualMetadataUrl(e.target.value)}
                    spellCheck={false}
                  />
                </label>
                <div className="flex items-end">
                  <button
                    type="button"
                    onClick={handleLoadManualService}
                    disabled={
                      isSapServicesLoading ||
                      isSapEntitySetsLoading ||
                      isSapIngesting ||
                      isSapLoading
                    }
                    className="inline-flex justify-center items-center rounded-lg border border-indigo-500 text-indigo-600 px-4 py-2 text-sm font-medium hover:bg-indigo-50 disabled:opacity-60 disabled:cursor-not-allowed"
                  >
                    Use Service
                  </button>
                </div>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,2fr)] md:items-end">
              <label className="flex flex-col">
                <span className="text-sm font-medium text-gray-700 mb-2">
                  Roles ({filteredSapRoleOptions.length}/{sapRolesCount})
                </span>
                <input
                  type="text"
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 mb-2"
                  placeholder={
                    sapRoles.length === 0
                      ? "Load roles to search"
                      : "Search roles..."
                  }
                  value={sapRoleSearch}
                  onChange={(e) => setSapRoleSearch(e.target.value)}
                  disabled={isSapRolesLoading || sapRoles.length === 0}
                  spellCheck={false}
                />
                <select
                  className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  value={selectedRole}
                  onChange={handleRoleChange}
                  disabled={
                    isSapRolesLoading ||
                    sapRoles.length === 0 ||
                    filteredSapRoleOptions.length === 0
                  }
                >
                  <option value="">
                    {filteredSapRoleOptions.length === 0
                      ? "No roles match search"
                      : "Select a role"}
                  </option>
                  {filteredSapRoleOptions.map((role) => (
                    <option key={role.value} value={role.value}>
                      {role.label}
                      {role.description ? `  ${role.description}` : ""}
                    </option>
                  ))}
                </select>
              </label>

              <div className="flex flex-col">
                <label className="flex flex-col">
                  <span className="text-sm font-medium text-gray-700 mb-2">
                    Services ({sapServicesCount})
                  </span>
                  <select
                    className="border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                    value={selectedService}
                    onChange={handleServiceChange}
                    disabled={
                      isSapServicesLoading || sapServices.length === 0
                    }
                  >
                    <option value="">
                      {sapServices.length === 0
                        ? "Load services first"
                        : "Select a service…"}
                    </option>
                    {sapServices.map((service) => (
                      <option key={service.ID} value={service.ID}>
                        {service.ID}
                        {service.Description
                          ? ` — ${service.Description}`
                          : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  onClick={loadAllSapServices}
                  disabled={isSapServicesLoading}
                  className="mt-2 inline-flex items-center justify-center rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Load All Services
                </button>
                <button
                  type="button"
                  onClick={handleAddSelectedService}
                  disabled={
                    !selectedService ||
                    isSapServicesLoading ||
                    isSapEntitySetsLoading
                  }
                  className="mt-2 inline-flex items-center justify-center rounded-lg border border-indigo-500 px-3 py-2 text-sm font-medium text-indigo-600 transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Add Selected Service
                </button>
              </div>
            </div>

            {sapRoleError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
                {sapRoleError}
              </div>
            )}

            {sapServiceError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
                {sapServiceError}
              </div>
            )}
            {sapEntitySetError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
                {sapEntitySetError}
              </div>
            )}
            {sapEntitySetWarning && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
                {sapEntitySetWarning}
              </div>
            )}

            {selectedRole && (
              <div className="text-xs text-gray-500">
                Showing services for <span className="font-medium">{selectedRole}</span>
              </div>
            )}
            {isSapServicesLoading && (
              <div className="text-sm text-gray-500">
                Loading services for the selected role…
              </div>
            )}
            {isSapEntitySetsLoading && (
              <div className="text-sm text-gray-500">
                Loading entity sets for the selected service…
              </div>
            )}

            {sapServices.length > 0 && (
              <div className="mt-2">
                <div className="flex items-center justify-between gap-4">
                  <h4 className="text-sm font-semibold text-gray-700">
                    Services ({sapServicesCount})
                  </h4>
                  <span className="text-xs text-gray-400">
                    ScopedServiceCollection filter executed in backend
                  </span>
                </div>
                <div className="mt-3 overflow-x-auto">
                  <table className="min-w-full divide-y divide-gray-200 text-xs">
                    <thead className="bg-gray-50">
                      <tr>
                        <th className="px-3 py-2 text-left font-medium text-gray-600">
                          #
                        </th>
                        <th className="px-3 py-2 text-left font-medium text-gray-600">
                          ID
                        </th>
                        <th className="px-3 py-2 text-left font-medium text-gray-600">
                          Description
                        </th>
                        <th className="px-3 py-2 text-left font-medium text-gray-600">
                          Service URL
                        </th>
                        <th className="px-3 py-2 text-left font-medium text-gray-600">
                          Add
                        </th>
                      </tr>
                    </thead>
                    <tbody className="bg-white divide-y divide-gray-200">
                      {sapServicePreviewEntries.map((service, index) => {
                        const alreadyQueued = queuedServices.some(
                          (entry) => entry.id === service.ID
                        );
                        const rowNumber =
                          effectiveSapServicePage * SAP_SERVICES_PAGE_SIZE +
                          index +
                          1;
                        return (
                          <tr key={`sap-service-${service.ID}-${index}`}>
                            <td className="px-3 py-2 text-gray-500 align-top">
                              {rowNumber}
                            </td>
                            <td className="px-3 py-2 text-gray-700 align-top">
                              {service.ID}
                            </td>
                            <td className="px-3 py-2 text-gray-700 align-top">
                              {service.Description || "—"}
                            </td>
                            <td className="px-3 py-2 text-blue-600 align-top break-all">
                              {service.ServiceUrl || "—"}
                            </td>
                            <td className="px-3 py-2 text-right align-top">
                              <button
                                type="button"
                                onClick={() =>
                                  handleQueueService(
                                    service,
                                    deriveServiceRoleLabel(service, selectedRole)
                                  )
                                }
                                disabled={alreadyQueued}
                                className={`inline-flex items-center rounded-lg border px-3 py-1 text-xs font-medium transition ${
                                  alreadyQueued
                                    ? "border-gray-200 text-gray-400 cursor-not-allowed"
                                    : "border-indigo-500 text-indigo-600 hover:bg-indigo-50"
                                }`}
                              >
                                {alreadyQueued ? "Added" : "Add"}
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <div className="mt-3 flex flex-col gap-2 text-xs text-gray-500 md:flex-row md:items-center md:justify-between">
                  <span>
                    Showing {sapServicePageStartIndex}-
                    {sapServicePageEndIndex} of {totalSapServicesDisplay} services.
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleSapServicesPrevPage}
                      disabled={effectiveSapServicePage === 0}
                      className="inline-flex items-center rounded-lg border border-gray-200 px-3 py-1 font-medium text-gray-600 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      Previous 10
                    </button>
                    <span className="font-medium text-gray-600">
                      Page {effectiveSapServicePage + 1} of {totalSapServicePages}
                    </span>
                    <button
                      type="button"
                      onClick={handleSapServicesNextPage}
                      disabled={sapServicePageEndIndex >= sapServices.length}
                      className="inline-flex items-center rounded-lg border border-gray-200 px-3 py-1 font-medium text-gray-600 transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      Next 10
                    </button>
                  </div>
                </div>

                {queuedServices.length > 0 && (
                  <div className="mt-4 rounded-lg border border-indigo-100 bg-white shadow-sm">
                    <div className="flex flex-col gap-1 border-b border-indigo-50 px-4 py-3 text-sm text-gray-700 md:flex-row md:items-center md:justify-between">
                      <span className="font-semibold">
                        Selected Services ({queuedServices.length})
                      </span>
                      <span className="text-xs text-gray-500">
                        Each service ingests all of its entity sets during the next run.
                      </span>
                    </div>
                    <div className="divide-y divide-indigo-50">
                      {queuedServices.map((entry) => {
                        const cacheEntry = serviceEntitySetCache[entry.id] || {};
                        const entityCount = Array.isArray(cacheEntry.entries)
                          ? cacheEntry.entries.length
                          : 0;
                        const isLoading = Boolean(cacheEntry.loading);
                        const errorText = cacheEntry.error;
                        const warningText = cacheEntry.warnings;
                        return (
                          <div
                            key={`queued-${entry.id}`}
                            className="flex flex-col gap-3 px-4 py-3 text-sm text-gray-700 md:flex-row md:items-center md:justify-between"
                          >
                            <div>
                              <p className="font-semibold text-gray-900">
                                {entry.title}
                              </p>
                              <p className="text-xs text-gray-500">
                                {entry.id} - Role: {entry.roleName}
                              </p>
                            </div>
                            <div className="flex-1 text-xs text-gray-600 md:px-4">
                              {isLoading ? (
                                <span>Loading entity sets…</span>
                              ) : (
                                <span>
                                  {entityCount} entity set{entityCount === 1 ? "" : "s"}
                                </span>
                              )}
                              {warningText && (
                                <p className="mt-1 text-amber-600">{warningText}</p>
                              )}
                              {errorText && (
                                <p className="mt-1 text-red-600">{errorText}</p>
                              )}
                            </div>
                            <div className="flex gap-2">
                              <button
                                type="button"
                                onClick={() => refreshQueuedService(entry.id)}
                                disabled={isLoading}
                                className="inline-flex items-center rounded-lg border border-gray-200 px-3 py-1 text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-60"
                              >
                                {isLoading ? "Refreshing..." : "Refresh"}
                              </button>
                              <button
                                type="button"
                                onClick={() => removeQueuedService(entry.id)}
                                className="inline-flex items-center rounded-lg border border-red-100 px-3 py-1 text-xs font-medium text-red-600 hover:bg-red-50"
                              >
                                Remove
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {selectedServiceDetails && (
                  <div className="mt-4 rounded-lg border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-700">
                    <p className="font-semibold">
                      {selectedServiceDetails.ID}
                    </p>
                    {selectedServiceDetails.Description && (
                      <p className="mt-1">{selectedServiceDetails.Description}</p>
                    )}
                    {selectedServiceDetails.ServiceUrl && (
                      <p className="mt-2">
                        <span className="font-medium">Service URL:</span>{" "}
                        {selectedServiceDetails.ServiceUrl}
                      </p>
                    )}
                    {selectedServiceDetails.MetadataUrl && (
                      <p className="mt-1">
                        <span className="font-medium">Metadata:</span>{" "}
                        {selectedServiceDetails.MetadataUrl}
                      </p>
                    )}
                  </div>
                )}

            {sapEntitySets.length > 0 && (
              <div className="mt-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-gray-700">
                    Entity Sets ({sapEntitySets.length})
                  </span>
                  <span className="text-xs text-gray-500">
                    Preview only — all entity sets will be ingested per service.
                  </span>
                </div>
                <div className="mt-2 max-h-64 overflow-y-auto rounded-lg border border-gray-200 bg-white divide-y divide-gray-100">
                  {sapEntitySets.map((entity, index) => {
                    const label =
                      entity?.Description ||
                      entity?.ID ||
                      `Entity Set ${index + 1}`;
                    return (
                      <div
                        key={`${entity?.ID || "entity"}-${index}`}
                        className="px-3 py-2 text-sm"
                      >
                        <div className="font-medium text-gray-800">{label}</div>
                        <p className="text-xs text-gray-500 break-all">
                          {entity?.ID || entity?.canonicalName || "n/a"}
                        </p>
                        {parseBoolish(
                          entity?.requiresFilter ?? entity?.RequiresFilter
                        ) && (
                          <p className="mt-1 text-xs text-amber-600">
                            Requires filter parameter
                          </p>
                        )}
                        {entity?.SourceID &&
                          entity.SourceID !== entity?.ID && (
                            <p className="mt-1 text-xs text-gray-500">
                              Normalized from catalog ID{" "}
                              <span className="font-medium">
                                {entity.SourceID}
                              </span>
                            </p>
                          )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

                <div className="mt-4 flex justify-end">
                  <button
                    type="button"
                    onClick={handleIngestQueuedServices}
                    disabled={
                      isSapIngesting ||
                      isSapServicesLoading ||
                      queuedServices.length === 0
                    }
                    className="inline-flex items-center rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {isSapIngesting
                      ? "Ingesting services..."
                      : queuedServices.length > 0
                      ? `Ingest ${queuedServices.length} Service${
                          queuedServices.length === 1 ? "" : "s"
                        }`
                      : "Ingest Selected Services"}
                  </button>
                </div>
                {sapIngestLogs.length > 0 && (
                  <div className="mt-3 rounded-lg border border-indigo-100 bg-indigo-50 px-4 py-3 text-xs text-indigo-700">
                    <p className="font-semibold">Ingestion progress</p>
                    <ul className="mt-2 space-y-1">
                      {sapIngestLogs.map((entry, idx) => (
                        <li key={`sap-ingest-log-${idx}`}>{entry}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>

          {sapError && (
            <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-600">
              {sapError}
            </div>
          )}

          {sapPreview && (
            <div className="mt-6">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <h4 className="text-sm font-semibold text-gray-700">
                    Preview ({sapPreview.count ?? 0} rows, showing{" "}
                    {sapPreviewEntries.length} sample
                    {sapPreviewEntries.length === 1 ? "" : "s"})
                  </h4>
                  <p className="text-xs text-gray-500">
                    Truncated: {sapPreview.truncated ? "Yes" : "No"} · Columns:{" "}
                    {sapPreviewColumns.length > 0
                      ? sapPreviewColumns.join(", ")
                      : "n/a"}
                  </p>
                </div>
                <span className="text-xs text-gray-400">
                  Endpoint ran in your backend
                </span>
              </div>

              <div className="mt-3 overflow-x-auto">
                <table className="min-w-full divide-y divide-gray-200 text-xs">
                  <thead className="bg-gray-50">
                    <tr>
                      <th className="px-3 py-2 text-left font-medium text-gray-600">
                        #
                      </th>
                      {sapPreviewColumns.map((col) => (
                        <th
                          key={col}
                          className="px-3 py-2 text-left font-medium text-gray-600"
                        >
                          {col}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="bg-white divide-y divide-gray-200">
                    {sapPreviewEntries.length === 0 ? (
                      <tr>
                        <td
                          colSpan={sapPreviewColumns.length + 1}
                          className="px-3 py-4 text-center text-gray-500"
                        >
                          No sample rows returned.
                        </td>
                      </tr>
                    ) : (
                      sapPreviewEntries.map((row, rowIdx) => (
                        <tr key={`sap-preview-${rowIdx}`}>
                          <td className="px-3 py-2 text-gray-500 align-top">
                            {rowIdx + 1}
                          </td>
                          {sapPreviewColumns.map((col) => (
                            <td
                              key={`${col}-${rowIdx}`}
                              className="px-3 py-2 text-gray-700 align-top"
                            >
                              {row?.[col] != null && row[col] !== ""
                                ? String(row[col])
                                : "—"}
                            </td>
                          ))}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {sapIngestResult && (
            <div className="mt-6 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-4 text-sm text-emerald-700">
              <div className="flex items-center justify-between gap-4">
                <h4 className="font-semibold">
                  Ingest completed for {sapIngestResult.agent?.name || "agent"}
                </h4>
                <span className="text-xs text-emerald-600">
                  {(sapIngestResult.sap?.total_succeeded ?? sapIngestResult.reports?.length ?? 0)}{" "}
                  of {sapIngestResult.sap?.total_requested ?? sapIngestResult.reports?.length ?? 0} tables stored
                </span>
              </div>

              {sapIngestResult.reports && sapIngestResult.reports.length > 0 ? (
                <ul className="mt-3 space-y-2">
                  {sapIngestResult.reports.map((report) => (
                    <li
                      key={report.id || report.vector_collection_name || report.original_filename}
                      className="rounded-lg border border-emerald-100 bg-white/70 px-3 py-2 text-emerald-800"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <span className="font-medium">
                          {report.title || report.original_filename || "Unnamed Report"}
                        </span>
                        <span className="text-xs">
                          {report.row_count ?? 0} rows •{" "}
                          {report.vector_collection_name || "no vector name"}
                        </span>
                      </div>
                      {report.entity_set_description && (
                        <p className="mt-1 text-xs text-emerald-700">
                          Entity set: {report.entity_set_description} ({report.entity_set_id})
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-3 text-emerald-800">
                  No reports were stored for this ingest request.
                </p>
              )}

              {sapIngestResult.sap?.services &&
                sapIngestResult.sap.services.length > 0 && (
                  <div className="mt-3 text-xs text-emerald-700">
                    <p className="font-semibold">Service summary</p>
                    <ul className="mt-1 space-y-1">
                      {sapIngestResult.sap.services.map((service) => (
                        <li key={`sap-ingest-service-${service.id}`}>
                          <span className="font-medium">
                            {service.title || service.id}
                          </span>
                          {service.roleName && (
                            <span className="text-emerald-600">
                              {" "}
                              ({service.roleName})
                            </span>
                          )}
                          : {service.ingested_entity_sets}/
                          {service.total_entity_sets} entity sets
                          {service.failures && service.failures.length > 0 && (
                            <span className="text-amber-700">
                              {" "}
                              ({service.failures.length} failed)
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

              <div className="mt-4 flex justify-end">
                <button
                  type="button"
                  onClick={() => {
                    const agentSlug =
                      sapIngestResult.agent?.label ||
                      sapIngestResult.agent?.slug ||
                      sapIngestResult.agent?.name;
                    const reportIds = (sapIngestResult.reports || [])
                      .map((report) => report.id)
                      .filter((id) => id != null);

                    if (!agentSlug) {
                      return;
                    }

                    navigate("/app", {
                      state: {
                        selectedAgent: agentSlug,
                        selectedReportIds: reportIds,
                      },
                    });
                  }}
                  disabled={
                    !sapIngestResult.agent ||
                    !sapIngestResult.reports ||
                    sapIngestResult.reports.length === 0
                  }
                  className="inline-flex items-center rounded-lg border border-emerald-500 px-4 py-2 text-sm font-medium text-emerald-700 transition hover:bg-emerald-100 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Open in Workspace
                </button>
              </div>

              {sapIngestResult.failures && sapIngestResult.failures.length > 0 && (
                <div className="mt-3 rounded-lg border border-amber-200 bg-amber-100 px-3 py-2 text-xs text-amber-800">
                  Partial failures:{" "}
                  {sapIngestResult.failures
                    .map(
                      (failure) =>
                        `${failure.entitySetId || "Unknown"} (${failure.message || "Reason unavailable"})`
                    )
                    .join("; ")}
                </div>
              )}
            </div>
          )}
        </div> {/* End manual tools view */}
            </>
          )}
        </div>
        </div>
      )}

      {/* Agents Grid */}
      <div id="agents-grid" className="py-16 px-6 relative z-10">


        <div className="flex flex-wrap items-center justify-center gap-3 mb-10">
          {tabOptions.map((tab) => {
            const isActiveTab = tab.name === activeTab;
            const isAllAgentsTab = tab.name === "All Agents";
            const isEditableTab = isActiveTab && !isAllAgentsTab && tab.id != null;
            const tabKey =
              tab.id != null ? `tab-${tab.id}` : `tab-${tab.name}`;

            return (
              <div
                key={tabKey}
                className="flex items-center gap-1"
              >
                <button
                  onClick={() => setActiveTab(tab.name)}
                  className={`px-4 py-2 rounded-full border transition-all text-sm font-medium flex items-center gap-2 ${
                    isActiveTab
                      ? "bg-gradient-to-r from-blue-600 to-cyan-500 text-white shadow"
                      : "bg-white text-gray-700 border-gray-200 hover:border-blue-300 hover:text-blue-600"
                  }`}
                >
                  <span>{tab.name}</span>
                  <span
                    className={`text-xs px-2 py-0.5 rounded-full ${
                      isActiveTab ? "bg-white/20 text-white" : "bg-gray-100 text-gray-600"
                    }`}
                  >
                    {tab.agent_count}
                  </span>
                </button>
                {isEditableTab && (
                  <button
                    type="button"
                    onClick={(event) => {
                      event.stopPropagation();
                      openEditTabModal(tab);
                    }}
                    className="p-1.5 rounded-full border border-transparent text-blue-600 hover:border-blue-300 hover:bg-blue-50 transition-colors"
                    title={`Edit ${tab.name}`}
                  >
                    <LucideIcons.Settings className="w-4 h-4" />
                  </button>
                )}
              </div>
            );
          })}
          <button
            type="button"
            onClick={openNewTabModal}
            className="px-4 py-2 rounded-full border border-dashed border-blue-300 text-blue-600 hover:bg-blue-50 transition-all text-sm font-medium flex items-center gap-2"
          >
            <LucideIcons.Plus className="w-4 h-4" />
            <span>Add Tab</span>
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-8 max-w-6xl mx-auto">
          {filteredAgents.length === 0 && (
            <div className="col-span-full text-center text-gray-500 py-12 border border-dashed border-gray-200 rounded-2xl bg-white/70">
              {activeTab === "All Agents"
                ? "No agents yet. Create your first agent to get started."
                : `No agents in the "${activeTab}" tab yet.`}
            </div>
          )}

          {filteredAgents.map((agent) => {
            const displayTabs = Array.from(
              new Set(
                (
                  Array.isArray(agent.home_tabs) && agent.home_tabs.length
                    ? agent.home_tabs
                    : [agent.home_tab]
                )
                  .map((tab) => normalizeTabName(tab))
                  .filter(Boolean)
              )
            );

            return (
              <div
              key={agent.id || agent.slug}
              className="bg-white rounded-2xl shadow-md hover:shadow-xl hover:-translate-y-1 hover:ring-2 hover:ring-blue-400/40 transition-all duration-300 cursor-pointer p-6 relative border border-gray-100"
              onClick={() =>
                navigate("/app", {
                  state: { selectedAgent: agent.slug || agent.name },
                })
              }
            >
              <div className="flex items-center gap-3 mb-4">
                <div className="p-3 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 text-white">
                  {renderIcon(agent.icon)}
                </div>
                <div>
                  <h3 className="text-lg font-semibold text-gray-800">
                    {agent.name}
                  </h3>
                  <p className="text-xs text-gray-500">
                    {displayTabs.join(", ")}
                  </p>
                </div>
              </div>

              <p className="text-gray-600 text-sm line-clamp-4">
                {agent.description}
              </p>

              {/* Edit and Delete */}
              <button
                className="absolute top-4 right-16 p-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 transition-colors duration-200"
                onClick={(e) => {
                  e.stopPropagation();
                  setEditingAgent({ ...agent });
                }}
                title="Edit Agent"
              >
                <Pencil className="w-4 h-4 text-blue-600" />
              </button>
              <button
                className="absolute top-4 right-4 p-1.5 rounded-lg bg-red-50 hover:bg-red-100 transition-colors duration-200"
                onClick={(e) => {
                  e.stopPropagation();
                  handleDelete(agent.id);
                }}
                title="Delete Agent"
              >
                <Trash className="w-4 h-4 text-red-600" />
              </button>
            </div>
            );
          })}

          {/* Create New Agent Tile */}
          {canManageAgents && (
            <div
              key="create-new-agent"
              className="border-2 border-dashed rounded-2xl p-6 flex flex-col items-center justify-center cursor-pointer hover:border-blue-500 hover:shadow-md transition bg-white/80 backdrop-blur-sm"
              onClick={() => setBuilderOpen(true)}
            >
              <LucideIcons.PlusCircle className="w-12 h-12 text-blue-500 animate-pulse mb-3" />
              <h3 className="text-lg font-semibold text-gray-800">
                Create New Agent
              </h3>
              <p className="text-gray-500 text-sm mt-2 text-center">
                Upload your data & auto-generate dashboards.
              </p>
            </div>
          )}
          {canManageAgents && (
            <div
              key="create-sap-agent"
              className="border-2 border-dashed rounded-2xl p-6 flex flex-col items-center justify-center cursor-pointer hover:border-purple-500 hover:shadow-md transition bg-white/80 backdrop-blur-sm"
              onClick={handleOpenSapModal}
            >
              <LucideIcons.CloudCog className="w-12 h-12 text-purple-500 mb-3" />
              <h3 className="text-lg font-semibold text-gray-800">
                Create SAP Agent
              </h3>
              <p className="text-gray-500 text-sm mt-2 text-center">
                Launch the SAP Role → Service explorer and ingestion flow.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* Agent Builder Overlay */}
      {builderOpen && canManageAgents && (
        <div className="fixed inset-0 bg-white z-50 overflow-y-auto">
          <div className="p-4">
            <button
              onClick={handleAgentBuilderClose}
              className="text-sm text-red-600 mb-4 hover:underline"
            >
              Cancel Agent Creation
            </button>
            <AgentBuilder
              onClose={handleAgentBuilderClose}
              onSuccess={handleAgentBuilderSuccess}
            />
          </div>
        </div>
      )}

      {tabModalOpen && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl shadow-lg p-6 w-full max-w-lg">
            <h2 className="text-lg font-semibold mb-4">
              {isEditMode ? "Edit Tab" : "Create New Tab"}
            </h2>

            <label className="block text-sm font-medium text-gray-700 mb-1">
              Tab Name
            </label>
            <input
              type="text"
              className="w-full border rounded p-2 mb-3"
              value={newTabName}
              onChange={(e) => setNewTabName(e.target.value)}
              placeholder="e.g., Sales Ops"
              disabled={isSavingTab}
            />

            <div className="mt-4">
              <div className="flex items-center justify-between mb-2">
                <label className="text-sm font-medium text-gray-700">
                  Assign Agents
                </label>
                <span className="text-xs text-gray-500">
                  {newTabAgents.size} selected
                </span>
              </div>
              <div className="max-h-60 overflow-y-auto border rounded-lg p-3 space-y-2 bg-gray-50/60">
                {selectableAgents.length === 0 ? (
                  <p className="text-sm text-gray-500">
                    No agents available to assign yet.
                  </p>
                ) : (
                  selectableAgents.map((agent) => {
                    const checked = newTabAgents.has(agent.id);
                    return (
                      <label
                        key={agent.id}
                        className="flex items-start gap-2 text-sm text-gray-700"
                      >
                        <input
                          type="checkbox"
                          className="mt-1 rounded"
                          checked={checked}
                          onChange={() => toggleAgentInNewTab(agent.id)}
                          disabled={isSavingTab}
                        />
                        <div>
                          <span className="font-medium">{agent.name}</span>
                          {agent.home_tabs && agent.home_tabs.length > 0 && (
                            <span className="ml-2 text-xs text-gray-400">
                              ({agent.home_tabs.join(", ")})
                            </span>
                          )}
                        </div>
                      </label>
                    );
                  })
                )}
              </div>
            </div>

            <div className="flex justify-end gap-2 mt-6">
              {isEditMode && (
                <button
                  type="button"
                  onClick={handleDeleteTab}
                  className="px-4 py-2 rounded bg-red-50 text-red-600 hover:bg-red-100 disabled:opacity-60"
                  disabled={isSavingTab}
                >
                  Delete Tab
                </button>
              )}
              <button
                type="button"
                onClick={closeNewTabModal}
                className="px-4 py-2 rounded bg-gray-200 hover:bg-gray-300"
                disabled={isSavingTab}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSaveTab}
                className="px-4 py-2 rounded bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-60"
                disabled={isSavingTab || !newTabName.trim()}
              >
                {isSavingTab
                  ? "Saving..."
                  : isEditMode
                  ? "Save Changes"
                  : "Create Tab"}
              </button>
            </div>
          </div>
        </div>
      )}

      {editingAgent && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl shadow-lg p-6 w-full max-w-md">
            <h2 className="text-lg font-semibold mb-4">Edit Agent</h2>

            <label className="block text-sm font-medium text-gray-700 mb-1">
              Agent Name
            </label>
            <input
              type="text"
              className="w-full border rounded p-2 mb-3"
              value={editingAgent.name || ""}
              onChange={(e) =>
                setEditingAgent({ ...editingAgent, name: e.target.value })
              }
            />

            <label className="block text-sm font-medium text-gray-700 mb-1">
              Home Tab
            </label>
            <input
              type="text"
              list="home-tab-options"
              className="w-full border rounded p-2 mb-3"
              value={editingAgent.home_tab || ""}
              onChange={(e) =>
                setEditingAgent({
                  ...editingAgent,
                  home_tab: normalizeTabName(e.target.value),
                })
              }
              placeholder="Tab name (e.g., Sales Ops)"
            />
            <datalist id="home-tab-options">
              {existingTabNames.map((tab) => (
                <option key={tab} value={tab} />
              ))}
            </datalist>

            <label className="block text-sm font-medium text-gray-700 mb-1">
              Description
            </label>
            <textarea
              className="w-full border rounded p-2 mb-4"
              value={editingAgent.description || ""}
              onChange={(e) =>
                setEditingAgent({ ...editingAgent, description: e.target.value })
              }
              rows={4}
            />

            <div className="flex justify-end gap-2">
              <button
                onClick={() => setEditingAgent(null)}
                className="px-4 py-2 rounded bg-gray-200 hover:bg-gray-300"
              >
                Cancel
              </button>
              <button
                onClick={async () => {
                  try {
                    const trimmedName = (editingAgent.name || "").trim();
                    if (!trimmedName) {
                      alert("Agent name cannot be empty.");
                      return;
                    }
                    if (!editingAgent.id) {
                      alert(
                        "This agent was loaded from a legacy source and cannot be updated."
                      );
                      return;
                    }

                    const payload = {
                      name: trimmedName,
                      description: editingAgent.description || "",
                      home_tab: normalizeTabName(editingAgent.home_tab),
                    };

                    const res = await fetch(
                      `${API_BASE_URL}/api/agents/${editingAgent.id}`,
                      {
                        method: "PATCH",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify(payload),
                      }
                    );

                    const data = await res.json();
                    if (!res.ok) {
                      throw new Error(data?.error || "Failed to update agent");
                    }

                    const updated = data.agent || {};
                    const normalizedHomeTab = normalizeTabName(updated.home_tab);
                    const newSlug =
                      updated.label ||
                      updated.slug ||
                      editingAgent.slug ||
                      trimmedName.toLowerCase().replace(/\s+/g, "-");
                    const updatedDescription =
                      updated.description != null
                        ? updated.description
                        : editingAgent.description || "";
                    const updatedHomeTabs = Array.isArray(updated.home_tabs)
                      ? Array.from(
                          new Set(
                            updated.home_tabs
                              .map((tab) => normalizeTabName(tab))
                              .filter(Boolean)
                          )
                        )
                      : [normalizedHomeTab].filter(Boolean);

                    setAgents((prev) =>
                      prev.map((agent) => {
                        const matchesId = agent.id === editingAgent.id;
                        const matchesSlug =
                          (agent.slug || "").toLowerCase() ===
                          (editingAgent.slug || "").toLowerCase();

                        if (!matchesId && !matchesSlug) {
                          return agent;
                        }

                        return {
                          ...agent,
                          id: updated.id ?? agent.id,
                          name: updated.name || trimmedName,
                          slug: newSlug,
                          description: updatedDescription,
                          home_tab: normalizedHomeTab,
                          home_tabs: updatedHomeTabs,
                        };
                      })
                    );

                    window.dispatchEvent(new Event("sidebar:refresh"));
                    setEditingAgent(null);
                    alert("Agent updated.");
                  } catch (err) {
                    alert(err.message);
                  }
                }}
                className="px-4 py-2 rounded bg-blue-600 text-white hover:bg-blue-700"
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}

      {showAdminPanel && isAdmin && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center px-4 py-6">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl max-h-[85vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-xl font-semibold text-gray-900">
                  Agent Access Controls
                </h2>
                <p className="text-sm text-gray-500">
                  Assign which roles or cohorts may view each agent. Separate
                  multiple tags with commas.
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
              <div className="text-sm text-gray-500">Loading agents…</div>
            ) : (
              <div className="space-y-4">
                {adminAgents.length === 0 && (
                  <div className="text-sm text-gray-500">
                    No agents found. Ingest or register agents to manage access.
                  </div>
                )}
                {adminAgents.map((agent) => (
                  <div
                    key={agent.id}
                    className="border border-gray-200 rounded-xl p-4 space-y-3"
                  >
                    <div className="flex items-start justify-between">
                      <div>
                        <p className="font-semibold text-gray-900">
                          {agent.name}
                        </p>
                        <p className="text-xs text-gray-500">
                          Reports: {agent.report_count} · CAQs:{" "}
                          {agent.caq_count} · Tiles: {agent.tile_count}
                        </p>
                        {agent.last_ingested_at && (
                          <p className="text-xs text-gray-400">
                            Last ingest:{" "}
                            {new Date(
                              agent.last_ingested_at
                            ).toLocaleDateString()}
                          </p>
                        )}
                      </div>
                      <span className="text-xs text-gray-400">
                        ID #{agent.id}
                      </span>
                    </div>
                    <label className="text-sm text-gray-600">
                      Access tags
                      <input
                        type="text"
                        value={
                          adminAccessDrafts[agent.id] ??
                          (agent.access_tags || []).join(", ")
                        }
                        onChange={(e) =>
                          handleAdminDraftChange(agent.id, e.target.value)
                        }
                        className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        placeholder="finance, sales"
                      />
                    </label>
                    <div className="flex justify-between text-xs text-gray-500 flex-wrap gap-2">
                      <span>
                        Current tags:{" "}
                        {(agent.access_tags || []).length > 0
                          ? agent.access_tags.join(", ")
                          : "none"}
                      </span>
                      {adminTagsCatalog.length > 0 && (
                        <span>
                          Known tags: {adminTagsCatalog.join(", ")}
                        </span>
                      )}
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={() => handleAdminAccessSave(agent.id)}
                        disabled={adminSavingId === agent.id}
                        className="inline-flex items-center rounded-lg bg-blue-600 text-white px-3 py-1.5 text-sm font-medium hover:bg-blue-700 disabled:opacity-60"
                      >
                        {adminSavingId === agent.id ? "Saving…" : "Save"}
                      </button>
                    </div>
                  </div>
                ))}
                <div className="pt-4 border-t border-gray-200 space-y-3">
                  <div>
                    <h3 className="text-lg font-semibold text-gray-900">
                      Users &amp; Cohorts
                    </h3>
                    <p className="text-sm text-gray-500">
                      Adjust each user&apos;s access tags to control which agents
                      appear in their sidebar.
                    </p>
                  </div>
                  {adminUsers.length === 0 && (
                    <div className="text-sm text-gray-500">
                      No users found. Add users in the database or via future
                      provisioning tools.
                    </div>
                  )}
                  {adminUsers.map((user) => (
                    <div
                      key={user.id}
                      className="border border-gray-200 rounded-xl p-4 space-y-2"
                    >
                      <div className="flex items-start justify-between">
                        <div>
                          <p className="font-semibold text-gray-900">
                            {user.full_name || user.email}
                          </p>
                          <p className="text-xs text-gray-500">
                            {user.email} · Role:{" "}
                            <span className="uppercase tracking-wide">
                              {user.role}
                            </span>
                          </p>
                        </div>
                        <span className="text-xs text-gray-400">
                          ID #{user.id}
                        </span>
                      </div>
                      <label className="text-sm text-gray-600">
                        Access tags
                        <input
                          type="text"
                          value={
                            userAccessDrafts[user.id] ??
                            (user.access_tags || []).join(", ")
                          }
                          onChange={(e) =>
                            handleUserDraftChange(user.id, e.target.value)
                          }
                          className="mt-1 w-full border border-gray-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
                          placeholder="finance, sales"
                        />
                      </label>
                      <div className="flex justify-between text-xs text-gray-500 flex-wrap gap-2">
                        <span>
                          Current tags:{" "}
                          {(user.access_tags || []).length > 0
                            ? user.access_tags.join(", ")
                            : "none"}
                        </span>
                        {adminTagsCatalog.length > 0 && (
                          <span>
                            Known tags: {adminTagsCatalog.join(", ")}
                          </span>
                        )}
                      </div>
                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={() => handleUserAccessSave(user.id)}
                          disabled={userSavingId === user.id}
                          className="inline-flex items-center rounded-lg bg-indigo-600 text-white px-3 py-1.5 text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
                        >
                          {userSavingId === user.id ? "Saving…" : "Save Tags"}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
