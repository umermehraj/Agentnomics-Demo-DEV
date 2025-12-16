import { API_BASE_URL, buildApiUrl } from "../config/api";
import { useRef, useEffect } from "react";
import EChartRenderer from "./EChartRenderer";
import { authFetch } from "../utils/authClient";
import { Send, Plus, LayoutDashboard, BookmarkPlus } from "lucide-react";

function isReactElement(obj) {
  return typeof obj === "object" && obj !== null && "$$typeof" in obj && "props" in obj && "type" in obj;
}

function deepClean(obj, path = "") {
  if (Array.isArray(obj)) return obj.map((item, i) => deepClean(item, `${path}[${i}]`));
  if (typeof obj === "object" && obj !== null) {
    if (isReactElement(obj)) {
      console.warn("Removed invalid React element at:", path, obj);
      return "[Invalid Element]";
    }
    const clean = {};
    for (const key in obj) clean[key] = deepClean(obj[key], `${path}.${key}`);
    return clean;
  }
  return obj;
}

function TypingDots() {
  return (
    <div className="flex gap-1 px-1">
      <span className="w-1.5 h-1.5 rounded-full bg-gray-400 animate-bounce" style={{ animationDelay: "0ms" }} />
      <span className="w-1.5 h-1.5 rounded-full bg-gray-400 animate-bounce" style={{ animationDelay: "150ms" }} />
      <span className="w-1.5 h-1.5 rounded-full bg-gray-400 animate-bounce" style={{ animationDelay: "300ms" }} />
    </div>
  );
}

export default function AIAssistant({
  aiQuestion,
  setAiQuestion,
  aiConversation = [],
  setAiConversation,
  aiLoading,
  setAiLoading,
  askAI,
  scope,
  agentReady,
  agentLoading,
  currentLabel,
  currentAgentId,
  workflowFileUsed,
  selectedReport
}) {
  const chatEndRef = useRef(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [aiConversation, aiLoading, agentLoading]);

  const handleAsk = async () => {
    const question = aiQuestion.trim();
    if (!question || aiLoading || agentLoading || !agentReady) return;
    await askAI(question);
  };

  const getCurrentQuery = () => {
    const fromInput = aiQuestion.trim();
    if (fromInput) return fromInput;
    const lastUserMsg = [...aiConversation].reverse().find((m) => m.sender === "user");
    return (lastUserMsg?.text || lastUserMsg?.content || "").trim();
  };

  const handleSaveAsTile = async () => {
    const query = getCurrentQuery();
    if (!query) return alert("Type a question first to save it.");

    const name =
      window.prompt("Tile name:", query.slice(0, 40).replace(/\s+/g, " ").trim()) || "Custom Tile";
    const description = window.prompt("Optional description:", "") || "";
    const variables = window.prompt("Variables (comma-separated, e.g. from,to):", "") || "";

    try {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/dashboard/tiles`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            agent_label: currentLabel,
            agent_id: currentAgentId || null,
            report_file: selectedReport?.file || null,
            report_path: selectedReport?.path || null,
            name,
            description,
            query,
            variables
          })
        });
        const data = await res.json();
        if (res.ok) {
          setAiConversation((prev) => [
            ...prev,
            { sender: "ai", text: `Saved tile "${name}" to ${currentLabel}.` }
          ]);
          window.dispatchEvent(new Event("dashboard:refresh"));
          return;
        }
      } catch (dbError) {
        console.warn("Database API failed, falling back to original:", dbError);
      }

      const res = await authFetch(buildApiUrl("/dashboard/add_tile"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          agent_label: currentLabel,
          name,
          description,
          query,
          variables
        })
      });
      const data = await res.json();
      if (!res.ok) return alert("Failed to save tile: " + (data?.error || "Unknown error"));

      setAiConversation((prev) => [
        ...prev,
        { sender: "ai", text: `Saved tile "${name}" to ${currentLabel}.` }
      ]);
      window.dispatchEvent(new Event("dashboard:refresh"));
    } catch (e) {
      alert("Failed to save tile: " + e.message);
    }
  };

  const handleAddToCommonPrompts = async () => {
    const query = getCurrentQuery();
    if (!query) return alert("Ask something first to add it to common prompts.");

    const name = window.prompt("Prompt name (optional):", query.slice(0, 40).replace(/\s+/g, " ").trim()) || "";

    try {
      if (currentAgentId) {
        try {
          const res = await authFetch(`${API_BASE_URL}/api/agents/${currentAgentId}/caqs`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              name: name || query.slice(0, 60),
              prompt: query,
              category: selectedReport?.title || "General",
              report_id: selectedReport?.id || null
            })
          });
          const data = await res.json();
          if (res.ok) {
            setAiConversation((prev) => [...prev, { sender: "ai", text: "Added to Common Prompts." }]);
            window.dispatchEvent(new Event("workflow:refresh"));
            return;
          }
          console.warn("CAQ API error:", data);
        } catch (caqError) {
          console.warn("CAQ API failed:", caqError);
        }
      }

      try {
        const res = await authFetch(`${API_BASE_URL}/api/common-prompts`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            agent_label: currentLabel,
            prompt_text: query,
            report_title: selectedReport?.title || null,
            name,
            workflow_file: workflowFileUsed
          })
        });
        const data = await res.json();
        if (res.ok) {
          setAiConversation((prev) => [...prev, { sender: "ai", text: "Added to Common Prompts." }]);
          window.dispatchEvent(new Event("workflow:refresh"));
          return;
        }
      } catch (dbError) {
        console.warn("Database API failed, falling back to original:", dbError);
      }

      const res = await authFetch(buildApiUrl("/common/add_prompt"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          label: currentLabel,
          prompt: query,
          name,
          workflow_file: workflowFileUsed
        })
      });
      const data = await res.json();
      if (!res.ok) return alert("Failed to add to Common Prompts: " + (data?.error || "Unknown error"));

      setAiConversation((prev) => [...prev, { sender: "ai", text: "Added to Common Prompts." }]);
      setTimeout(() => window.dispatchEvent(new Event("workflow:refresh")), 500);
    } catch (e) {
      alert("Failed to add to Common Prompts: " + e.message);
    }
  };

  return (
    <div className="flex flex-col h-full bg-transparent">
      {agentLoading && (
        <div className="px-4 py-2 text-sm bg-amber-50 text-amber-700 border-b">
          Setting up agent context... please wait.
        </div>
      )}

      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        {aiConversation.map((msg, i) => {
          if (msg.type === "echart") {
            try {
              JSON.stringify(msg.option);
            } catch {
              return (
                <div key={i} className="p-4 bg-red-100 text-red-700 border rounded">
                  Chart skipped: invalid configuration from AI.
                </div>
              );
            }
            const cleanOption = deepClean(msg.option);
            return (
              <div key={i} className="flex w-full justify-start">
                <div className="w-full">
                  <EChartRenderer option={cleanOption} title={msg.title || ""} />
                </div>
              </div>
            );
          }

          if (msg.type === "image") {
            return (
              <div key={i} className="flex w-full justify-start">
                <img src={msg.src} alt={msg.alt || "Image"} className="max-w-full rounded-2xl shadow-md border" />
              </div>
            );
          }

          if (msg.type === "table") {
            const headers = Array.isArray(msg.headers) ? msg.headers : [];
            const rows = Array.isArray(msg.rows) ? msg.rows : [];
            if (!headers.length || !rows.length) {
              return (
                <div key={i} className="p-3 bg-yellow-50 text-yellow-700 border rounded">
                  Table response missing data to render.
                </div>
              );
            }

            return (
              <div key={i} className="flex w-full justify-start">
                <div className="overflow-auto bg-white border rounded-xl p-3 shadow-sm">
                  <h4 className="font-semibold mb-2">{msg.title || "Table"}</h4>
                  <table className="w-full text-sm text-left border-collapse">
                    <thead className="bg-gray-100 border-b">
                      <tr>
                        {headers.map((header, j) => (
                          <th key={j} className="px-3 py-2 border">
                            {header}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((row, rIdx) => {
                        const cells = Array.isArray(row) ? row : [];
                        return (
                          <tr key={rIdx}>
                            {cells.map((cell, cIdx) => (
                              <td key={cIdx} className="px-3 py-2 border">
                                {cell}
                              </td>
                            ))}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          }

          const messageContent = (msg.text || msg.content || "").trim();
          if (!messageContent) return null;

          const isUser = msg.sender === "user";
          return (
            <div key={i} className={`flex w-full ${isUser ? "justify-end" : "justify-start"}`}>
              <div
                className={`px-4 py-3 rounded-2xl shadow-sm max-w-[75%] whitespace-pre-wrap ${
                  isUser ? "bg-blue-50 text-blue-700" : "bg-gray-50 border text-gray-800"
                }`}
              >
                {messageContent}
              </div>
            </div>
          );
        })}

        {aiLoading && (
          <div className="flex w-full justify-start">
            <div className="max-w-[75%] px-4 py-3 rounded-2xl bg-gray-50 border text-gray-600 inline-flex items-center gap-2">
              <span>Agent is thinking</span>
              <TypingDots />
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      <div className="border-t p-3 flex items-center gap-2 bg-gray-50 rounded-b-xl">
        <button
          type="button"
          className="inline-flex items-center justify-center w-9 h-9 rounded-full border bg-white hover:bg-gray-100 transition"
          title="More actions (coming soon)"
        >
          <Plus className="w-4 h-4 text-gray-600" />
        </button>

        <textarea
          className="flex-1 h-16 p-3 border rounded-full text-sm resize-none focus:outline-none focus:ring-2 focus:ring-blue-500 shadow-sm"
          placeholder="Ask Agentnomics about the selected report..."
          value={aiQuestion}
          onChange={(e) => setAiQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleAsk();
            }
          }}
          disabled={aiLoading || agentLoading || !agentReady}
        />

        <button
          onClick={handleAsk}
          disabled={aiLoading || agentLoading || !agentReady}
          className={`inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-full text-white shadow transition
            ${aiLoading || agentLoading || !agentReady ? "bg-gray-400 cursor-not-allowed" : "bg-gradient-to-r from-blue-600 to-cyan-500 hover:opacity-90"}
          `}
          title="Send"
        >
          <Send className="w-4 h-4" />
          {agentLoading ? "Setting up..." : aiLoading ? "Thinking..." : "Ask Agent"}
        </button>

        {scope?.type === "agent" ? (
          <button
            onClick={handleSaveAsTile}
            disabled={!agentReady || aiLoading || agentLoading}
            className="inline-flex items-center gap-2 px-3 py-2 text-sm font-medium rounded-full border bg-white hover:bg-gray-100 transition"
            title="Save the current query as a dashboard tile"
          >
            <LayoutDashboard className="w-4 h-4 text-blue-600" />
            Add to Dashboard
          </button>
        ) : (
          <button
            onClick={handleAddToCommonPrompts}
            disabled={!agentReady || aiLoading || agentLoading}
            className="inline-flex items-center gap-2 px-3 py-2 text-sm font-medium rounded-full border bg-white hover:bg-gray-100 transition"
            title="Add current query to Common Prompts"
          >
            <BookmarkPlus className="w-4 h-4 text-blue-600" />
            Add to Common Prompts
          </button>
        )}
      </div>
    </div>
  );
}
