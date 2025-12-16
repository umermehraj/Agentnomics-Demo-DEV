import * as LucideIcons from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronDown, ChevronRight, Settings, Home, Plus, Trash, GitBranch, Workflow } from "lucide-react";
import ReportUploader from "./ReportUploader";
import { API_BASE_URL, SHOW_WORKFLOWS } from "../config/api";
import logo from "../assets/logo.png";
import applyServiceGrouping from "../utils/serviceGrouping";

function Sidebar({
  sidebarOpen,
  toggleSidebar,
  selectedReport,
  handleReportSelection,
  handleSectionSelection,
  onSelectAgent,
  onSelectReport,
  selection,
  onSelectGroup,
  sections: externalSections,
  currentView,
  setCurrentView
}) {
  const [sections, setSections] = useState([]);
  const [expandedSections, setExpandedSections] = useState({});
  const [uploaderOpen, setUploaderOpen] = useState({ open: false });
  const navigate = useNavigate();

  useEffect(() => {
    const initializeSections = (data) => {
      const grouped = applyServiceGrouping(data);
      setSections(grouped);

      const initialExpanded = {};
      grouped.forEach((section) => {
        initialExpanded[section.label] = true;
      });
      setExpandedSections(initialExpanded);
    };

    if (externalSections) {
      initializeSections(externalSections);
      return;
    }

    const loadSidebar = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/agents`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const agents = await res.json();

        const transformedSections = agents.map((agent) => {
          const section = {
            id: agent.id,
            label: agent.name,
            icon: agent.icon || "FileChartColumn",
            description: agent.description,
            items: agent.items || [],
            children: []
          };

          if (agent.children && agent.children.length > 0) {
            section.children = agent.children.map((child) => ({
              id: child.id,
              label: child.name,
              icon: child.icon || "FileChartColumn",
              description: child.description,
              items: child.items || []
            }));
          }

          return section;
        });

        initializeSections(transformedSections);
      } catch {
        try {
          const res = await fetch(`${API_BASE_URL}/api/sidebar`);
          const data = await res.json();
          initializeSections(data);
        } catch {
          const res = await fetch("/config/sidebar_config.json");
          const data = await res.json();
          initializeSections(data);
        }
      }
    };

    loadSidebar();
    window.addEventListener("sidebar:refresh", loadSidebar);
    return () => window.removeEventListener("sidebar:refresh", loadSidebar);
  }, [externalSections]);

  const renderIcon = (iconName, props = {}) => {
    const Icon = LucideIcons[iconName] || LucideIcons.FileChartColumn;
    return (
      <div className="p-2 rounded-lg bg-gradient-to-br from-blue-500 to-cyan-500 text-white">
        <Icon {...props} className="w-4 h-4" />
      </div>
    );
  };

  const toggleSection = (label) => {
    setExpandedSections((prev) => ({
      ...prev,
      [label]: !prev[label]
    }));
  };

  const renderItems = (items = []) => (
    <div className="ml-6 mt-2 space-y-1">
      {items.map((item) => {
        const isServiceGroup = Boolean(item?.isServiceGroup);
        const isSelected = selectedReport?.id === item.id;
        const entitySetCount = item?.entity_set_count || (item?.reports?.length ?? 0);

        return (
          <div
            key={item.id}
            className={`group flex items-center justify-between text-sm px-3 py-2 rounded-lg cursor-pointer transition ${
              isSelected
                ? "border-l-4 border-blue-500 bg-blue-50 text-blue-700 font-medium"
                : "hover:bg-gray-100 text-gray-700"
            }`}
            onClick={() => {
              handleReportSelection(item);
              if (isServiceGroup) {
                if (onSelectGroup) onSelectGroup(item.id, item.title);
              } else if (onSelectReport) {
                onSelectReport(item.id, item.title);
              }
            }}
          >
            <div className="flex items-center gap-2 flex-1">
              {renderIcon(item.icon)}
              <span className="truncate">{item.title}</span>
              {isServiceGroup && entitySetCount > 0 && (
                <span className="ml-2 text-xs font-semibold text-blue-600 bg-blue-100 rounded-full px-2 py-0.5">
                  {entitySetCount} set{entitySetCount === 1 ? "" : "s"}
                </span>
              )}
            </div>

            {!isServiceGroup && (
              <button
                className="p-1.5 rounded-lg bg-red-50 hover:bg-red-100 transition-colors duration-200 opacity-0 group-hover:opacity-100"
                onClick={async (e) => {
                  e.stopPropagation();
                  if (!window.confirm(`Delete report "${item.title}"?`)) return;

                  try {
                    const res = await fetch(
                      `${API_BASE_URL}/api/sidebar/items/${item.id}`,
                      { method: "DELETE" }
                    );
                    const data = await res.json();
                    if (!res.ok) throw new Error(data?.error || "Failed to delete report");

                    alert(`Report removed: ${data.message}`);
                    window.dispatchEvent(new Event("sidebar:refresh"));
                  } catch (err) {
                    alert("Error: " + err.message);
                  }
                }}
                title="Delete Report"
              >
                <Trash className="w-4 h-4 text-red-600" />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );

  const renderSection = (section) => {
    const allItems =
      section.children && section.children.length > 0
        ? section.children.flatMap((child) => child.items || [])
        : section.items || [];

    return (
      <div key={section.label} className="mb-3">
        <div className="flex justify-between items-center px-3 py-2 rounded-lg hover:bg-gray-100 transition group">
          <button
            type="button"
            className="flex items-center gap-2"
            title="Use all reports under this agent"
            onClick={() => {
              handleSectionSelection({ ...section, items: allItems });
              if (onSelectAgent) onSelectAgent(section.id, section.label);
            }}
          >
            {renderIcon(section.icon)}
            <span className="text-sm font-semibold text-gray-800 tracking-wide">
              {section.label}
            </span>
          </button>

          <div className="flex items-center gap-1">
            <button
              type="button"
              className="p-1 rounded hover:bg-gray-200"
              aria-label={expandedSections[section.label] ? "Collapse" : "Expand"}
              onClick={() => toggleSection(section.label)}
            >
              {expandedSections[section.label] ? (
                <ChevronDown className="w-4 h-4 text-gray-500" />
              ) : (
                <ChevronRight className="w-4 h-4 text-gray-500" />
              )}
            </button>
          </div>
        </div>

        {expandedSections[section.label] && (
          <div className="ml-4 mt-1 space-y-2">
            {section.children && section.children.length > 0
              ? section.children.map((child) => (
                  <div key={child.label}>
                    <div
                      className={`text-xs font-semibold uppercase px-3 py-1 rounded cursor-pointer transition ${
                        selection?.label === child.label
                          ? "bg-blue-50 text-blue-700"
                          : "hover:bg-gray-100 text-gray-600"
                      }`}
                      onClick={() => {
                        handleSectionSelection({
                          ...child,
                          items: child.items || []
                        });
                        if (onSelectGroup) onSelectGroup(child.id || child.label, child.label);
                      }}
                    >
                      {child.label}
                    </div>
                    {renderItems(child.items)}
                  </div>
                ))
              : renderItems(section.items)}

            <button
              type="button"
              className="flex items-center gap-1 text-xs font-medium px-2.5 py-1.5 rounded-full border border-dashed border-blue-400 text-blue-600 hover:bg-blue-50 transition"
              onClick={() => setUploaderOpen({ open: true, category: section })}
            >
              <Plus className="w-3 h-3" />
              Ingest Data
            </button>
            {uploaderOpen.open && (
              <ReportUploader
                category={uploaderOpen.category}
                onClose={() => setUploaderOpen({ open: false })}
              />
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="w-full md:w-64 bg-gradient-to-b from-gray-50 to-gray-100 border-r border-gray-200 flex flex-col h-screen relative overflow-hidden">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_1px_1px,#d1d5db_1px,transparent_0)] [background-size:20px_20px] opacity-5 pointer-events-none"></div>

      <div className="px-4 py-4 border-b bg-white/80 backdrop-blur-sm relative z-10">
        <div className="flex items-center justify-between gap-2">
          <img src={logo} alt="Agentnomics Logo" className="h-10 w-auto drop-shadow-md" />
          <button
            onClick={() => navigate("/home")}
            className="flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-full bg-blue-600 text-white shadow hover:bg-blue-700 transition"
          >
            <Home className="w-4 h-4" />
            Home Screen
          </button>
        </div>
      </div>

      <div className="px-3 py-3 border-b">
        <div className="space-y-1">
          <button
            onClick={() => setCurrentView("dashboard")}
            className={`w-full flex items-center gap-2 px-3 py-2 text-sm rounded-lg transition-colors ${
              currentView === "dashboard"
                ? "bg-blue-100 text-blue-700"
                : "text-gray-700 hover:bg-gray-100"
            }`}
          >
            <Home className="w-4 h-4" />
            Dashboard
          </button>
          {SHOW_WORKFLOWS && (
            <button
              onClick={() => setCurrentView("workflows")}
              className={`w-full flex items-center gap-2 px-3 py-2 text-sm rounded-lg transition-colors ${
                currentView === "workflows"
                  ? "bg-blue-100 text-blue-700"
                  : "text-gray-700 hover:bg-gray-100"
              }`}
            >
              <GitBranch className="w-4 h-4" />
              Workflows
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-4 relative z-10">
        {sections.map(renderSection)}
      </div>

      <div className="border-t px-4 py-3 flex items-center justify-between text-sm text-gray-700 bg-white/80 backdrop-blur-sm relative z-10">
        <div>
          <div className="font-medium">Javed Sikander</div>
          <div className="text-gray-500 text-xs">javed@agentnomics.ai</div>
        </div>
        <div className="p-2 rounded-full bg-gradient-to-br from-blue-500 to-cyan-500 text-white">
          <Settings className="w-5 h-5" />
        </div>
      </div>
    </div>
  );
}

export default Sidebar;
