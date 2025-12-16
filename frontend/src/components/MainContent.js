// src/components/MainContent.js
import ReportTable from "./ReportTable";
import ChartComponent from "./ChartComponent";
import WorkflowViewer from "./WorkflowViewer";
import AIAssistant from "./AIAssistant";
import * as LucideIcons from "lucide-react";
import BenefitBox from "./BenefitBox";
import { useState, useEffect } from "react";
import DashTiles from "./DashTiles";

function MainContent({
  selection = { type: "none", id: null, label: "" },
  selectedReport,
  csvData,
  columns,
  askAI,
  currentLabel,
  currentAgentId,
  labelDescription = "",
  workflowFileUsed,
  labelTasks,
  aiQuestion,
  setAiQuestion,
  executeAction,
  aiConversation,
  setAiConversation,
  aiLoading,
  setAiLoading,
  workflowViewer,
  isMobileWorkflow,
  agentReady,
  agentLoading,
  groupTables = [],
  dashboardTiles = [],
  toggleRightPane,
  rightPaneVisible
}) {
  const { type, id, label } = selection;
  const scope = { type, id };
  const { ChevronLeft, ChevronRight, BarChart2, Table, MessageSquare } =
    LucideIcons;

  const showDataBlocks =
    type === "report" && Array.isArray(csvData) && csvData.length > 0;

  const renderIcon = (iconName, props = {}) => {
    const IconComponent = LucideIcons[iconName];
    return IconComponent ? <IconComponent {...props} /> : null;
  };

  function GroupTablesTabs({ tables = [] }) {
    const [activeId, setActiveId] = useState(() => tables[0]?.id || null);

    useEffect(() => {
      if (!tables.some((t) => t.id === activeId)) {
        setActiveId(tables[0]?.id || null);
      }
    }, [tables, activeId]);

    if (!tables || tables.length === 0) {
      return (
        <div className="p-4 text-sm text-gray-500">
          No tables available for this analysis.
        </div>
      );
    }

    const active = tables.find((t) => t.id === activeId) || tables[0];

    return (
      <div className="bg-white rounded-xl shadow-md overflow-hidden">
        {/* Tabs */}
        <div className="border-b bg-gray-50 px-2">
          <div className="flex items-stretch gap-1 overflow-x-auto no-scrollbar">
            {tables.map((t) => {
              const isActive = t.id === activeId;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveId(t.id)}
                  className={`whitespace-nowrap px-4 py-2 text-sm font-medium rounded-t-md transition ${
                    isActive
                      ? "bg-white border-b-2 border-blue-500 text-blue-600"
                      : "text-gray-600 hover:text-gray-800 hover:bg-white"
                  }`}
                  title={t.title || "Table"}
                >
                  {t.title || "Table"}
                </button>
              );
            })}
          </div>
        </div>

        {/* Active table */}
        <div className="max-h-[28rem] overflow-auto p-4">
          <ReportTable columns={active.columns} data={active.data} />
        </div>
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col bg-gradient-to-b from-gray-50 to-gray-100 overflow-y-auto max-h-screen">
      {/* Context Bar */}
      <div className="px-4 py-3 flex items-center justify-between bg-white/80 backdrop-blur-sm border-b shadow-sm">
        <div className="flex items-center gap-2 text-sm">
          {type === "agent" && (
            <div className="font-medium">
              <span className="font-semibold text-blue-600">{label}</span>
            </div>
          )}
          {type === "group" && (
            <div className="font-medium">
              Group:{" "}
              <span className="font-semibold text-blue-600">{label}</span> (All
              analyses)
            </div>
          )}
          {type === "report" && (
            <div className="font-medium">
              Analysis:{" "}
              <span className="font-semibold text-blue-600">{label}</span>
            </div>
          )}
          {type === "none" && (
            <div className="text-gray-500">Select an agent or analysis</div>
          )}
        </div>

        {/* Right pane toggle */}
        <button
          type="button"
          onClick={toggleRightPane}
          className="inline-flex items-center justify-center w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-cyan-500 text-white shadow hover:opacity-90 transition"
          aria-label={
            rightPaneVisible ? "Hide Common Prompts" : "Show Common Prompts"
          }
          title={
            rightPaneVisible ? "Hide Common Prompts" : "Show Common Prompts"
          }
        >
          {rightPaneVisible ? (
            <ChevronRight className="w-4 h-4" />
          ) : (
            <ChevronLeft className="w-4 h-4" />
          )}
        </button>
      </div>

      {/* Content */}
      <div className="pt-6 px-4 md:px-6 flex-1 space-y-6">
        {/* Agent-level dashboard */}
        {type === "agent" && agentReady && (
          <div className="bg-white rounded-xl shadow-md p-6">
            <h2 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
              <BarChart2 className="w-5 h-5 text-blue-500" />
              {currentLabel || label} Dashboard
            </h2>
            <DashTiles currentLabel={currentLabel || label} dashboardTiles={dashboardTiles} currentAgentId={currentAgentId} />
          </div>
        )}

        {/* Group-level tables */}
        {type === "group" &&
          Array.isArray(groupTables) &&
          groupTables.length > 0 && (
            <div className="bg-white rounded-xl shadow-md p-6">
              <h2 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
                <Table className="w-5 h-5 text-blue-500" />
                {label} Tables
              </h2>
              <GroupTablesTabs tables={groupTables} />
            </div>
          )}

        {/* Report-level single table */}
        {type === "report" &&
          Array.isArray(csvData) &&
          csvData.length > 0 && (
            <div className="bg-white rounded-xl shadow-md p-6">
              <h2 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
                <Table className="w-5 h-5 text-blue-500" />
                {label} Data
              </h2>
              <div className="max-h-96 overflow-y-auto border rounded-lg">
                <ReportTable columns={columns} data={csvData} />
              </div>
            </div>
          )}

        {/* Mobile Workflow Viewer */}
        {isMobileWorkflow && workflowViewer}

        {/* AI Assistant */}
        <div className="bg-white rounded-xl shadow-md p-6 flex flex-col h-[600px]">
          <h2 className="text-lg font-semibold text-gray-800 mb-4 flex items-center gap-2">
            <MessageSquare className="w-5 h-5 text-blue-500" />
            AI Agent
          </h2>
          <div className="flex-1 overflow-hidden">
            <AIAssistant
              aiQuestion={aiQuestion}
              setAiQuestion={setAiQuestion}
              askAI={askAI}
              executeAction={executeAction}
              aiConversation={aiConversation}
              setAiConversation={setAiConversation}
              aiLoading={aiLoading}
              setAiLoading={setAiLoading}
              scope={scope}
              agentReady={agentReady}
              agentLoading={agentLoading}
              currentAgentId={currentAgentId}
              currentLabel={currentLabel || label}
              workflowFileUsed={workflowFileUsed}
              selectedReport={selectedReport}
            />
          </div>
        </div>

        {type === "none" && (
          <div className="text-center py-20 text-gray-500">
            <LucideIcons.Search className="w-10 h-10 mx-auto mb-3 text-gray-400" />
            <p>Select an analysis or agent to begin.</p>
          </div>
        )}
      </div>
    </div>
  );
}

export default MainContent;
