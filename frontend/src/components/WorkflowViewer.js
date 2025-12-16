import { useRef, useState } from "react";
import { buildApiUrl } from "../config/api";

export default function WorkflowViewer({
  reportTitle,
  setUserQuestion,
  tasks,
  askAI,
  groupByCategory = false,
  disabled = false,
  workflowFileUsed
}) {
  const [selectedDescription, setSelectedDescription] = useState("");
  const clickTimer = useRef(null);

  const handleClick = (task, description) => {
    if (disabled) return;
    if (clickTimer.current) {
      clearTimeout(clickTimer.current);
      clickTimer.current = null;
      setSelectedDescription(description);
      askAI(description);
    } else {
      clickTimer.current = setTimeout(() => {
        setSelectedDescription(description);
        clickTimer.current = null;
      }, 250);
    }
  };

  const handleDeletePrompt = async (task) => {
    try {
      if ((task.source === "caq" || task.caqId) && (task.agentId || task.agent_id)) {
        const agentId = task.agentId || task.agent_id;
        const caqId = task.caqId || task.id;
        const res = await fetch(buildApiUrl(`/api/agents/${agentId}/caqs/${caqId}`), {
          method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data?.error || "Unknown error");
        window.dispatchEvent(new Event("workflow:refresh"));
        return;
      }

      if (task.id) {
        const res = await fetch(buildApiUrl(`/api/common-prompts/${task.id}`), {
          method: "DELETE"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data?.error || "Unknown error");
      } else {
        const res = await fetch(buildApiUrl("/common/delete_prompt"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            workflow_file: workflowFileUsed,
            task: task.Task
          })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data?.error || "Unknown error");
      }

      window.dispatchEvent(new Event("workflow:refresh"));
    } catch (err) {
      alert("Failed to delete prompt: " + err.message);
    }
  };

  const groupedTasks = groupByCategory
    ? Object.entries(
        tasks.reduce((acc, task) => {
          const category = task.Category || "Uncategorized";
          acc[category] = acc[category] || [];
          acc[category].push(task);
          return acc;
        }, {})
      )
    : [["", tasks]];

  return (
    <div
      className={`h-full w-full bg-white text-sm sm:text-base overflow-y-auto border-l border-gray-200 ${disabled ? "opacity-60 pointer-events-none" : ""}`}
    >
      <div className="sticky top-0 z-10 bg-white border-b px-4 py-3">
        <h3 className="text-lg sm:text-xl font-bold text-primary">{reportTitle}</h3>
        {disabled && <div className="text-xs text-gray-500 mt-1">Busy... please wait.</div>}
      </div>

      <div className="p-4 space-y-6">
        {groupedTasks.map(([category, group], idx) => (
          <div key={idx}>
            {category && (
              <h4 className="text-base font-semibold mb-3 text-gray-700">{category}</h4>
            )}

            <div className="flex flex-col space-y-3">
              {Array.isArray(group) &&
                group.map((task, i) => {
                  const safeTask = task.Task || "(Unnamed Task)";
                  const safeDescription = task.Description || "";

                  return (
                    <div
                      key={task.id || i}
                      onClick={() => handleClick(safeTask, safeDescription)}
                      className="border rounded-lg p-4 shadow-sm relative group transition cursor-pointer bg-gray-50 hover:shadow-md hover:bg-blue-50"
                    >
                      <div className="font-medium text-gray-800">{safeTask}</div>
                      <div className="text-gray-500 text-sm mt-1 line-clamp-2">
                        {safeDescription.split(".")[0]}.
                      </div>

                      <button
                        className="absolute top-2 right-2 text-red-500 text-xs hidden group-hover:block"
                        title="Delete this prompt"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeletePrompt(task);
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  );
                })}
            </div>
          </div>
        ))}

        <div className="mt-6">
          <h4 className="text-base font-semibold mb-2">Details</h4>
          <div className="p-3 min-h-[100px] max-h-40 overflow-y-auto bg-white border rounded">
            {selectedDescription || (
              <span className="text-gray-400 italic">
                Click a task to view its full description
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
