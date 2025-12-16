import { useEffect, useMemo, useRef, useState } from "react";
import {
  Loader2,
  MessageCircle,
  Sparkles,
  ShoppingCart,
  Target,
} from "lucide-react";

const STOPWORDS = new Set([
  "a",
  "an",
  "and",
  "at",
  "be",
  "by",
  "for",
  "from",
  "how",
  "in",
  "is",
  "it",
  "need",
  "of",
  "on",
  "or",
  "show",
  "tell",
  "that",
  "the",
  "to",
  "want",
  "with",
  "you",
  "me",
  "data",
  "agent",
  "help",
]);

const KEYWORD_SYNONYMS = [
  {
    canonical: "purchase order",
    variants: [
      "purchase order",
      "purchase-order",
      "po",
      "p.o",
      "procurement",
      "ordering",
      "purchasing",
    ],
  },
  {
    canonical: "invoice",
    variants: ["invoice", "billing", "bill", "accounts payable"],
  },
  {
    canonical: "inventory",
    variants: ["inventory", "stock", "warehouse", "materials"],
  },
  {
    canonical: "delivery",
    variants: ["delivery", "logistics", "shipment", "shipping"],
  },
  {
    canonical: "supplier",
    variants: ["supplier", "vendor", "third party", "vendor management"],
  },
  {
    canonical: "rebate",
    variants: ["rebate", "discount", "credit"],
  },
  {
    canonical: "quote",
    variants: ["quote", "quotation", "rfq", "pricing"],
  },
];

const INITIAL_MESSAGE = {
  id: "sap-assistant-init",
  author: "assistant",
  type: "text",
  text: "Describe the SAP scenario you're targeting and I'll shortlist the most relevant roles. You can then inspect services, add them to the cart, and ingest when you're ready.",
};

const uniqueId = () =>
  `sap-chat-${Date.now().toString(36)}-${Math.random()
    .toString(36)
    .slice(2, 8)}`;

const normalizeSearchText = (value = "") =>
  value.toLowerCase().replace(/[_-]/g, " ").trim();

const extractKeywords = (rawInput = "") => {
  const normalized = rawInput.toLowerCase();
  const keywords = new Set();

  KEYWORD_SYNONYMS.forEach(({ canonical, variants }) => {
    if (variants.some((variant) => normalized.includes(variant))) {
      keywords.add(canonical);
      variants.forEach((variant) => keywords.add(variant));
    }
  });

  normalized
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter(
      (token) =>
        token.length > 2 && !STOPWORDS.has(token) && token.trim().length > 0
    )
    .forEach((token) => keywords.add(token));

  return Array.from(keywords);
};

const rankRoles = (roles, keywords) => {
  if (!Array.isArray(roles) || roles.length === 0) {
    return [];
  }
  const normalizedKeywords = keywords?.length ? keywords : [];

  const scored = roles.map((role) => {
    const haystack = `${role?.name || ""} ${role?.description || ""}`.toLowerCase();
    let score = 0;
    const matched = new Set();

    if (normalizedKeywords.length === 0) {
      score = role.description ? 0.5 : 0.1;
    } else {
      normalizedKeywords.forEach((keyword) => {
        if (!keyword) return;
        if (haystack.includes(keyword)) {
          score += keyword.includes(" ") ? 3 : 1;
          matched.add(keyword);
        }
      });
    }

    return {
      ...role,
      score,
      matches: Array.from(matched),
    };
  });

  const filtered =
    normalizedKeywords.length === 0
      ? scored
      : scored.filter((entry) => entry.score > 0);

  return filtered
    .sort((a, b) => b.score - a.score)
    .slice(0, 5);
};

const rankServices = (services, keywords, roleName = "") => {
  if (!Array.isArray(services) || services.length === 0) {
    return [];
  }

  const normalizedKeywords = keywords?.length ? keywords : [];
  const scored = services.map((service) => {
    const haystack = `${service?.ID || ""} ${
      service?.Title || ""
    } ${service?.Description || ""}`.toLowerCase();
    let score = 0;
    const matched = new Set();

    if (normalizedKeywords.length === 0) {
      score = service.Description ? 0.5 : 0.1;
    } else {
      normalizedKeywords.forEach((keyword) => {
        if (!keyword) return;
        if (haystack.includes(keyword)) {
          score += keyword.includes(" ") ? 3 : 1;
          matched.add(keyword);
        }
      });
    }

    return {
      ...service,
      roleName,
      score,
      matches: Array.from(matched),
    };
  });

  const filtered =
    normalizedKeywords.length === 0
      ? scored
      : scored.filter((entry) => entry.score > 0);

  return filtered
    .sort((a, b) => b.score - a.score)
    .slice(0, 5);
};

const MessageBubble = ({ message }) => {
  const isUser = message.author === "user";
  return (
    <div
      className={`rounded-2xl px-4 py-2 text-sm shadow-sm ${
        isUser
          ? "bg-indigo-600 text-white self-end rounded-br-none"
          : "bg-white text-gray-800 border border-gray-100 rounded-bl-none"
      }`}
    >
      {message.text}
    </div>
  );
};

const RoleSuggestions = ({ message, onShowServices, onShortlist, disabled }) => {
  return (
    <div className="rounded-2xl border border-indigo-100 bg-white/70 p-3 space-y-3 shadow-sm">
      <p className="text-sm text-gray-700">{message.text}</p>
      <div className="grid gap-3 md:grid-cols-2">
        {message.roles.map((role) => (
          <div
            key={`${role.name}-${role.score}`}
            className="rounded-xl border border-gray-100 bg-white p-3 shadow-sm flex flex-col gap-2"
          >
            <div>
              <p className="font-semibold text-gray-900 text-sm">
                {role.name}
              </p>
              {role.description && (
                <p className="text-xs text-gray-500 mt-1 line-clamp-2">
                  {role.description}
                </p>
              )}
            </div>
            {role.matches?.length > 0 && (
              <p className="text-[11px] uppercase tracking-wide text-indigo-600">
                Matched: {role.matches.join(", ")}
              </p>
            )}
            <div className="flex flex-col gap-2 text-xs">
              <button
                type="button"
                onClick={() => onShowServices(role)}
                disabled={disabled}
                className="inline-flex items-center justify-center rounded-lg bg-indigo-600 px-3 py-1.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                Inspect Services
              </button>
              <button
                type="button"
                onClick={() => onShortlist(role)}
                disabled={disabled}
                className="inline-flex items-center justify-center rounded-lg border border-gray-200 px-3 py-1.5 font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-60"
              >
                Shortlist Role
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

const ServiceSuggestions = ({ message, onQueueService, disabled }) => {
  return (
    <div className="rounded-2xl border border-emerald-100 bg-white/70 p-3 space-y-3 shadow-sm">
      <div className="flex items-center gap-2 text-sm text-emerald-700 font-medium">
        <Target className="w-4 h-4" />
        <span>{message.text}</span>
      </div>
      <div className="space-y-2">
        {message.services.map((service) => (
          <div
            key={`${service.ID}-${service.roleName}`}
            className="rounded-xl border border-gray-100 bg-white p-3 flex flex-col gap-2 text-sm"
          >
            <div className="flex flex-col gap-1">
              <p className="font-semibold text-gray-900">{service.ID}</p>
              {service.Description && (
                <p className="text-xs text-gray-600 line-clamp-2">
                  {service.Description}
                </p>
              )}
              <p className="text-[11px] uppercase tracking-wide text-gray-400">
                Role: {service.roleName || "Unassigned"}
              </p>
            </div>
            {service.matches?.length > 0 && (
              <p className="text-[11px] uppercase tracking-wide text-emerald-600">
                Matched: {service.matches.join(", ")}
              </p>
            )}
            <button
              type="button"
              onClick={() => onQueueService(service, service.roleName)}
              disabled={disabled}
              className="inline-flex items-center justify-center rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              Add to Cart
            </button>
          </div>
        ))}
      </div>
    </div>
  );
};

const CartMessage = ({ message }) => (
  <div className="rounded-2xl border border-gray-100 bg-white/90 p-3 space-y-2 shadow-sm">
    <p className="text-sm text-gray-700">{message.text}</p>
    <ul className="text-xs text-gray-600 list-disc pl-4 space-y-1">
      {message.items.map((item) => (
        <li key={item.id}>
          <span className="font-semibold">{item.title || item.id}</span>{" "}
          <span className="text-gray-400">({item.roleName || "Unassigned"})</span>
        </li>
      ))}
    </ul>
  </div>
);

const MessageRenderer = (props) => {
  const { message } = props;

  if (message.type === "roles") {
    return <RoleSuggestions {...props} />;
  }
  if (message.type === "services") {
    return <ServiceSuggestions {...props} />;
  }
  if (message.type === "cart") {
    return <CartMessage message={message} />;
  }
  return <MessageBubble message={message} />;
};

const ensurePromise = async (value) => {
  if (value && typeof value.then === "function") {
    return value;
  }
  return null;
};

const cleanRoleDisplay = (roleName = "") =>
  roleName.replace(/\s+/g, " ").trim();

const findRoleByReference = (roles, text) => {
  const normalizedText = normalizeSearchText(text);
  return (
    roles.find((role) => {
      const cleanName = normalizeSearchText(role?.name || "");
      if (!cleanName) return false;
      if (normalizedText.includes(cleanName)) return true;
      const shortName = cleanName.split("/").pop();
      return shortName && normalizedText.includes(shortName);
    }) || null
  );
};

export default function SapIngestionChat({
  isOpen,
  canManageAgents,
  sapRoles,
  sapRolesCount,
  loadRoles,
  rolesLoading,
  fetchServicesForRole,
  onSelectRole,
  onQueueService,
  queuedServices,
  sapAgentLabel,
  onAgentLabelChange,
  onIngestQueuedServices,
  isSapIngesting,
  selectedServer,
}) {
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const lastMessageRef = useRef(null);
  const [input, setInput] = useState("");
  const [assistantBusy, setAssistantBusy] = useState(false);
  const [trackedRoles, setTrackedRoles] = useState([]);
  const [lastKeywords, setLastKeywords] = useState([]);
  const [autoRequestedRoles, setAutoRequestedRoles] = useState(false);

  const loadRolesRef = useRef(loadRoles);
  const fetchServicesRef = useRef(fetchServicesForRole);
  const selectRoleRef = useRef(onSelectRole);
  const queueServiceRef = useRef(onQueueService);
  const ingestRef = useRef(onIngestQueuedServices);

  useEffect(() => {
    loadRolesRef.current = loadRoles;
  }, [loadRoles]);
  useEffect(() => {
    fetchServicesRef.current = fetchServicesForRole;
  }, [fetchServicesForRole]);
  useEffect(() => {
    selectRoleRef.current = onSelectRole;
  }, [onSelectRole]);
  useEffect(() => {
    queueServiceRef.current = onQueueService;
  }, [onQueueService]);
  useEffect(() => {
    ingestRef.current = onIngestQueuedServices;
  }, [onIngestQueuedServices]);

  useEffect(() => {
    if (isOpen) {
      setMessages([INITIAL_MESSAGE]);
      setTrackedRoles([]);
      setLastKeywords([]);
      setInput("");
      setAutoRequestedRoles(false);
    }
  }, [isOpen]);

  useEffect(() => {
    if (
      !isOpen ||
      !canManageAgents ||
      rolesLoading ||
      autoRequestedRoles ||
      sapRoles.length > 0
    ) {
      return;
    }
    setAutoRequestedRoles(true);
    ensurePromise(loadRolesRef.current?.()).catch(() => {});
  }, [
    isOpen,
    canManageAgents,
    rolesLoading,
    autoRequestedRoles,
    sapRoles.length,
  ]);

  const rolesLoadPromiseRef = useRef(null);
  const rolesLoadingAnnouncementRef = useRef(false);

  const chatDisabled = assistantBusy || isSapIngesting || rolesLoading;

  const appendMessage = (message) => {
    setMessages((prev) => {
      const next = [...prev, message];
      return next.length > 40 ? next.slice(-40) : next;
    });
  };

  useEffect(() => {
    if (lastMessageRef.current) {
      lastMessageRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [messages]);

  const handleShortlist = (role) => {
    if (!role?.name) return;
    setTrackedRoles((prev) => {
      if (prev.some((entry) => entry.name === role.name)) {
        return prev;
      }
      return [
        ...prev,
        {
          name: role.name,
          description: role.description,
        },
      ];
    });
    appendMessage({
      id: uniqueId(),
      author: "assistant",
      type: "text",
      text: `Added ${role.name} to your shortlist. I can now pull services for it or keep searching.`,
    });
  };

  const ensureRolesAvailable = async () => {
    if (sapRoles.length > 0) {
      return sapRoles;
    }

    if (!rolesLoadPromiseRef.current) {
      if (!rolesLoadingAnnouncementRef.current) {
        rolesLoadingAnnouncementRef.current = true;
        appendMessage({
          id: uniqueId(),
          author: "assistant",
          type: "text",
          text: "Loading SAP role catalog…",
        });
      }
      rolesLoadPromiseRef.current = ensurePromise(
        loadRolesRef.current?.({ throwOnError: true })
      ).finally(() => {
        rolesLoadPromiseRef.current = null;
        rolesLoadingAnnouncementRef.current = false;
      });
    }

    const loaded = (await rolesLoadPromiseRef.current) || [];
    return loaded.length > 0 ? loaded : sapRoles;
  };

  const handleShowServices = async (role, keywordsOverride) => {
    if (!role?.name) return;
    if (!canManageAgents) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "You need agent builder access to inspect SAP services.",
      });
      return;
    }
    setAssistantBusy(true);
    appendMessage({
      id: uniqueId(),
      author: "assistant",
      type: "text",
      text: `Fetching services for ${role.name}…`,
    });
    try {
      selectRoleRef.current?.(role.name);
      const result =
        (await fetchServicesRef.current?.(role.name, {
          throwOnError: true,
        })) || [];
      const keywordsToUse =
        keywordsOverride?.length > 0
          ? keywordsOverride
          : lastKeywords.length > 0
          ? lastKeywords
          : extractKeywords(`${role.name} ${role.description || ""}`);
      const ranked = rankServices(result, keywordsToUse, role.name);
      if (ranked.length === 0) {
        appendMessage({
          id: uniqueId(),
          author: "assistant",
          type: "text",
          text: `I couldn't find services containing ${keywordsToUse.join(
            ", "
          ) || "your keywords"}. Scroll through the catalog on the right or try another description.`,
        });
        return;
      }
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "services",
        text: `Top matches for ${role.name}`,
        services: ranked,
      });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to load services.";
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: `I hit an error while loading services: ${message}`,
      });
    } finally {
      setAssistantBusy(false);
    }
  };

  const handleQueueFromChat = async (service, roleName) => {
    if (!canManageAgents) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "You need agent builder access before adding services to the cart.",
      });
      return;
    }
    const success = await queueServiceRef.current?.(service, roleName);
    if (success) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: `Queued ${service.ID}. Cart now has ${
          queuedServices.length + 1
        } service${queuedServices.length + 1 === 1 ? "" : "s"}.`,
      });
    }
  };

  const handleCheckout = async () => {
    if (queuedServices.length === 0) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "Your cart is empty. Add at least one service first.",
      });
      return;
    }
    if (!sapAgentLabel.trim()) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "Give your agent a name in the field above before ingesting.",
      });
      return;
    }
    setAssistantBusy(true);
    appendMessage({
      id: uniqueId(),
      author: "assistant",
      type: "text",
      text: `Starting ingestion for ${sapAgentLabel.trim()}…`,
    });
    try {
      await ingestRef.current?.({
        agentLabelOverride: sapAgentLabel.trim(),
      });
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "Ingestion kicked off. Watch the progress log on the right for details.",
      });
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Unable to start ingestion.";
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: `I couldn't start the ingestion: ${message}`,
      });
    } finally {
      setAssistantBusy(false);
    }
  };

  const handleCartSummary = () => {
    if (queuedServices.length === 0) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "Your cart is empty right now.",
      });
      return;
    }
    appendMessage({
      id: uniqueId(),
      author: "assistant",
      type: "cart",
      text: "Here's everything queued so far:",
      items: queuedServices,
    });
  };

  const handleSend = async () => {
    const trimmed = input.trim();
    if (!trimmed || assistantBusy || isSapIngesting || rolesLoading) return;
    if (!selectedServer) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "Select a server before starting the conversation.",
      });
      return;
    }

    appendMessage({
      id: uniqueId(),
      author: "user",
      type: "text",
      text: trimmed,
    });
    setInput("");

    if (!canManageAgents) {
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: "You need agent builder permissions to use this workflow.",
      });
      return;
    }

    setAssistantBusy(true);
    const keywords = extractKeywords(trimmed);
    setLastKeywords(keywords);
    const normalized = trimmed.toLowerCase();
    const wantsCheckout = /ingest|checkout|create agent|build agent/.test(
      normalized
    );
    const wantsCart = /cart|queue|what.*added|list services/.test(normalized);
    const wantsServices =
      /service|dataset|table|entity|sub-agent|report/.test(normalized);

    try {
      const currentRoles = await ensureRolesAvailable();

      if (wantsCheckout) {
        await handleCheckout();
        return;
      }

      if (wantsCart) {
        handleCartSummary();
        return;
      }

      if (wantsServices) {
        const targetRole =
          findRoleByReference(trackedRoles, trimmed) ||
          findRoleByReference(currentRoles, trimmed) ||
          trackedRoles[trackedRoles.length - 1] ||
          null;
        if (!targetRole) {
          appendMessage({
            id: uniqueId(),
            author: "assistant",
            type: "text",
            text: "Let me know which role you'd like me to inspect or tap \"Inspect Services\" on one of the suggested roles.",
          });
          return;
        }
        await handleShowServices(targetRole, keywords);
        return;
      }

      const ranked = rankRoles(currentRoles, keywords);
      if (ranked.length === 0) {
        appendMessage({
          id: uniqueId(),
          author: "assistant",
          type: "text",
          text: "I couldn't find any obvious role matches. Try describing the business process or key SAP transaction names.",
        });
        return;
      }
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "roles",
        text: "Here are the closest matching roles. Inspect services or add them to your shortlist.",
        roles: ranked,
      });
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message || "Failed to load SAP roles."
          : "Failed to load SAP roles.";
      appendMessage({
        id: uniqueId(),
        author: "assistant",
        type: "text",
        text: `I couldn't load the SAP role catalog: ${message}`,
      });
    } finally {
      setAssistantBusy(false);
    }
  };

  const queueSummary = useMemo(() => {
    if (queuedServices.length === 0) return "Cart is empty";
    return `${queuedServices.length} service${
      queuedServices.length === 1 ? "" : "s"
    } queued`;
  }, [queuedServices.length]);

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-2xl bg-gradient-to-br from-indigo-600 via-indigo-500 to-indigo-400 text-white p-4 shadow-lg flex flex-col gap-2">
        <div className="flex items-center gap-2 text-sm uppercase tracking-wide text-white/80">
          <Sparkles className="w-4 h-4" />
          Conversational SAP Intake
        </div>
        <p className="text-lg font-semibold">
          Shop for SAP roles & services through guided chat
        </p>
        <p className="text-sm text-white/90">
          I'll search the role catalog ({sapRolesCount || sapRoles.length} roles
          loaded) and keep a running cart of services to ingest.
        </p>
        {selectedServer && (
          <p className="text-xs text-white/80">
            Connected to{" "}
            <span className="font-semibold text-white">{selectedServer.name}</span>
          </p>
        )}
      </div>

      <div className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm space-y-3">
        <label className="flex flex-col gap-1 text-sm text-gray-700">
          <span className="font-medium">Agent Name</span>
          <input
            type="text"
            value={sapAgentLabel}
            onChange={(e) => onAgentLabelChange(e.target.value)}
            placeholder="Purchase Order Copilot"
            className="rounded-xl border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          />
        </label>
        {trackedRoles.length > 0 && (
          <div className="flex flex-wrap gap-2 text-xs">
            {trackedRoles.map((role) => (
              <span
                key={role.name}
                className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-indigo-700 border border-indigo-100"
              >
                {cleanRoleDisplay(role.name)}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-gray-100 bg-slate-50/80 p-3 shadow-inner flex flex-col gap-3 max-h-[420px]">
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <MessageCircle className="w-4 h-4" />
          Live assistant
        </div>
        <div className="flex-1 overflow-y-auto pr-2 space-y-3">
          {messages.map((message, index) => {
            const isLast = index === messages.length - 1;
            return (
              <div
                key={message.id}
                ref={isLast ? lastMessageRef : null}
                className="scroll-m-6"
              >
                <MessageRenderer
                  message={message}
                  onShowServices={handleShowServices}
                  onShortlist={handleShortlist}
                  onQueueService={handleQueueFromChat}
                  disabled={assistantBusy || isSapIngesting}
                />
              </div>
            );
          })}
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            disabled={!canManageAgents || chatDisabled}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder={
              canManageAgents
                ? "e.g. I need an agent for purchase order performance"
                : "Agent builder access required"
            }
            className="flex-1 rounded-2xl border border-gray-200 bg-white px-4 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none disabled:bg-gray-100 disabled:text-gray-400"
          />
          <button
            type="button"
            onClick={handleSend}
            disabled={!canManageAgents || chatDisabled}
            className="inline-flex items-center gap-2 rounded-2xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow hover:bg-indigo-700 disabled:opacity-60"
          >
            {assistantBusy || isSapIngesting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Thinking…
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Ask
              </>
            )}
          </button>
        </div>
        {rolesLoading && (
          <div className="flex items-center gap-2 text-xs text-indigo-600 px-1">
            <Loader2 className="w-3 h-3 animate-spin" />
            <span>Loading SAP roles…</span>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm flex flex-col gap-3">
        <div className="flex items-center justify-between text-sm text-gray-700">
          <div className="flex items-center gap-2">
            <ShoppingCart className="w-4 h-4 text-indigo-500" />
            <span className="font-semibold">Cart</span>
          </div>
          <span className="text-xs text-gray-500">{queueSummary}</span>
        </div>
        {queuedServices.length > 0 && (
          <div className="text-xs text-gray-600 space-y-1">
            {queuedServices.slice(0, 3).map((entry) => (
              <p key={entry.id}>
                <span className="font-semibold">
                  {entry.title || entry.id}
                </span>{" "}
                <span className="text-gray-400">
                  ({entry.roleName || "Unassigned"})
                </span>
              </p>
            ))}
            {queuedServices.length > 3 && (
              <p className="text-[11px] uppercase tracking-wide text-gray-400">
                +{queuedServices.length - 3} more…
              </p>
            )}
          </div>
        )}
        <div className="flex gap-2">
          <button
            type="button"
            onClick={handleCartSummary}
            className="flex-1 rounded-xl border border-gray-200 px-3 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50"
          >
            Review Cart
          </button>
          <button
            type="button"
            onClick={handleCheckout}
            disabled={
              queuedServices.length === 0 ||
              !sapAgentLabel.trim() ||
              assistantBusy ||
              isSapIngesting
            }
            className="flex-1 rounded-xl bg-emerald-600 px-3 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            {isSapIngesting ? "Ingesting…" : "Ingest Cart"}
          </button>
        </div>
      </div>
    </div>
  );
}
