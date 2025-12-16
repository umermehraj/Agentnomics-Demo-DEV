"use client"

import { useState, useEffect } from "react"
import WorkflowBuilder from "./WorkflowBuilder"
import WorkflowExecutor from "./WorkflowExecutor"
import { GitBranch, Plus, Search, Filter, Play, Pause, Settings, MoreHorizontal, Clock, CheckCircle, XCircle, AlertCircle, Edit3, Trash2, ChevronLeft } from "lucide-react"
import { buildApiUrl } from "../config/api"

export default function WorkflowsPage({ onBackToDashboard }) {
  const [view, setView] = useState("list") // 'list', 'builder', or 'executor'
  const [searchTerm, setSearchTerm] = useState("")
  const [workflows, setWorkflows] = useState([])
  const [executions, setExecutions] = useState([])
  const [selectedWorkflow, setSelectedWorkflow] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [openDropdown, setOpenDropdown] = useState(null)
  const [navigationSource, setNavigationSource] = useState("dashboard") // 'dashboard' or 'agent'

  // Fetch workflows from backend
  useEffect(() => {
    fetchWorkflows()
    fetchExecutions()
  }, [])

  // Auto-open workflow if workflow_id is in sessionStorage
  useEffect(() => {
    const workflowId = sessionStorage.getItem('workflow_id');
    const agentLabel = sessionStorage.getItem('workflow_agent_label');

    // Determine navigation source
    if (agentLabel) {
      setNavigationSource('agent');
    }

    if (workflowId && workflows.length > 0) {
      const workflow = workflows.find(w => w.id === parseInt(workflowId));
      if (workflow) {

        setSelectedWorkflow(workflow);
        setView('builder');
        // Clear the workflow_id flag after use (but keep workflow_agent_label for back navigation)
        sessionStorage.removeItem('workflow_id');
      }
    }
  }, [workflows])

  // Close dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = () => {
      setOpenDropdown(null)
    }

    if (openDropdown) {
      document.addEventListener('click', handleClickOutside)
      return () => document.removeEventListener('click', handleClickOutside)
    }
  }, [openDropdown])

  const fetchWorkflows = async () => {
    try {
      setLoading(true)
      const response = await fetch(buildApiUrl('/api/workflows'))
      if (!response.ok) throw new Error('Failed to fetch workflows')
      const data = await response.json()
      

      // Store workflows in backend format - conversion happens in WorkflowBuilder
      setWorkflows(data)
    } catch (err) {
      setError(err.message)
      console.error('Error fetching workflows:', err)
    } finally {
      setLoading(false)
    }
  }

  const fetchExecutions = async () => {
    try {
      const response = await fetch(buildApiUrl('/api/workflows/executions?limit=20'))
      if (!response.ok) throw new Error('Failed to fetch executions')
      const data = await response.json()
      setExecutions(data)
    } catch (err) {
      console.error('Error fetching executions:', err)
    }
  }

  const executeWorkflow = async (workflowId, parameters = {}) => {
    try {
      const response = await fetch(buildApiUrl(`/api/workflows/${workflowId}/execute`), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          input_parameters: parameters,
          executed_by: 'frontend_user'
        })
      })

      if (!response.ok) throw new Error('Failed to execute workflow')
      const result = await response.json()

      // Refresh executions list
      fetchExecutions()

      return result
    } catch (err) {
      console.error('Error executing workflow:', err)
      throw err
    }
  }

  const deleteWorkflow = async (workflowId, workflowName) => {
    if (!window.confirm(`Are you sure you want to delete the workflow "${workflowName}"? This action cannot be undone.`)) {
      return
    }

    try {
      const response = await fetch(buildApiUrl(`/api/workflows/${workflowId}`), {
        method: 'DELETE',
        headers: {
          'Content-Type': 'application/json'
        }
      })

      if (!response.ok) throw new Error('Failed to delete workflow')

      // Refresh workflows list
      fetchWorkflows()
      setOpenDropdown(null)

    } catch (err) {
      console.error('Error deleting workflow:', err)
      alert('Failed to delete workflow: ' + err.message)
    }
  }

  const getStatusIcon = (status) => {
    switch (status) {
      case 'completed':
        return <CheckCircle className="w-4 h-4 text-green-600" />
      case 'failed':
        return <XCircle className="w-4 h-4 text-red-600" />
      case 'running':
        return <Clock className="w-4 h-4 text-blue-600 animate-spin" />
      default:
        return <AlertCircle className="w-4 h-4 text-yellow-600" />
    }
  }

  const getSuccessRate = (workflow) => {
    const workflowExecutions = executions.filter(e => e.workflow_id === workflow.id)
    if (workflowExecutions.length === 0) return 0

    const successful = workflowExecutions.filter(e => e.execution_status === 'completed').length
    return Math.round((successful / workflowExecutions.length) * 100)
  }

  const getLastRun = (workflow) => {
    const workflowExecutions = executions.filter(e => e.workflow_id === workflow.id)
    if (workflowExecutions.length === 0) return 'Never'

    const latest = workflowExecutions.sort((a, b) => new Date(b.created_at) - new Date(a.created_at))[0]
    const date = new Date(latest.created_at)
    const now = new Date()
    const diffMs = now - date
    const diffMins = Math.floor(diffMs / 60000)
    const diffHours = Math.floor(diffMins / 60)
    const diffDays = Math.floor(diffHours / 24)

    if (diffMins < 60) return `${diffMins} minutes ago`
    if (diffHours < 24) return `${diffHours} hours ago`
    return `${diffDays} days ago`
  }

  if (view === "builder") {
    return (
      <WorkflowBuilder
        onSave={(savedWorkflow) => {
          fetchWorkflows()
        }}
        editingWorkflow={selectedWorkflow}
        onBack={() => {
          if (navigationSource === 'agent') {
            // Clear agent context and navigate back to dashboard (which will show the agent)
            sessionStorage.removeItem('workflow_agent_label');
            sessionStorage.removeItem('workflow_agent_id');
            setNavigationSource('dashboard');
            onBackToDashboard();
          } else {
            // Navigate back to workflow list
            setView("list");
          }
        }}
      />
    )
  }

  if (view === "executor" && selectedWorkflow) {
    return (
      <WorkflowExecutor
        workflow={selectedWorkflow}
        onBack={() => setView("list")}
        onExecute={executeWorkflow}
      />
    )
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-white flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin w-8 h-8 border-4 border-blue-600 border-t-transparent rounded-full mx-auto mb-4"></div>
          <p className="text-gray-600">Loading workflows...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="min-h-screen bg-white flex items-center justify-center">
        <div className="text-center">
          <XCircle className="w-16 h-16 text-red-600 mx-auto mb-4" />
          <h2 className="text-xl font-semibold mb-2">Error Loading Workflows</h2>
          <p className="text-gray-600 mb-4">{error}</p>
          <button
            onClick={fetchWorkflows}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700"
          >
            Try Again
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-white text-gray-900">
      {/* Header */}
      <div className="border-b border-gray-200 bg-white">
        <div className="px-6 py-4">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <button
                onClick={onBackToDashboard}
                className="p-2 rounded-md hover:bg-gray-100"
              >
                <ChevronLeft className="w-5 h-5 text-gray-500" />
              </button>
              <GitBranch className="w-6 h-6" />
              <h1 className="text-2xl font-semibold">Workflows</h1>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setView("builder")}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors flex items-center gap-2"
              >
                <Plus className="w-4 h-4" />
                Create Workflow
              </button>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-500" />
              <input
                type="text"
                placeholder="Search workflows..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-10 pr-4 py-2 bg-white border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <button className="p-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 transition-colors">
              <Filter className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Workflows Grid */}
      <div className="p-6">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {workflows
            .filter(
              (workflow) =>
                workflow.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
                workflow.description.toLowerCase().includes(searchTerm.toLowerCase()),
            )
            .map((workflow) => (
              <div
                key={workflow.id}
                className="bg-white border border-gray-200 rounded-lg p-6 hover:border-blue-300 transition-all cursor-pointer group"
                onClick={() => {
                  setSelectedWorkflow(workflow)
                  setView("builder")
                }}
              >
                <div className="flex items-start justify-between mb-4">
                  <div className="flex-1">
                    <h3 className="font-semibold mb-2 group-hover:text-blue-600 transition-colors">{workflow.name}</h3>
                    <p className="text-sm text-gray-600 mb-3">{workflow.description}</p>
                  </div>
                  <div className="relative">
                    <button
                      className="p-1 text-gray-500 hover:text-gray-700 transition-colors"
                      onClick={(e) => {
                        e.stopPropagation()
                        setOpenDropdown(openDropdown === workflow.id ? null : workflow.id)
                      }}
                    >
                      <MoreHorizontal className="w-4 h-4" />
                    </button>
                    {openDropdown === workflow.id && (
                      <div className="absolute right-0 top-8 bg-white border border-gray-200 rounded-lg shadow-lg z-10 min-w-[150px]">
                        <button
                          className="w-full text-left px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 flex items-center gap-2"
                          onClick={(e) => {
                            e.stopPropagation()
                            setSelectedWorkflow(workflow)
                            setView("builder")
                            setOpenDropdown(null)
                          }}
                        >
                          <Edit3 className="w-4 h-4" />
                          Rename
                        </button>
                        <button
                          className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2 border-t border-gray-100"
                          onClick={(e) => {
                            e.stopPropagation()
                            deleteWorkflow(workflow.id, workflow.name)
                          }}
                        >
                          <Trash2 className="w-4 h-4" />
                          Delete
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-between mb-4">
                  <span
                    className={`px-2 py-1 text-xs rounded-full ${
                      workflow.status === "active"
                        ? "bg-green-100 text-green-800"
                        : workflow.status === "paused"
                          ? "bg-yellow-100 text-yellow-800"
                          : "bg-gray-100 text-gray-700"
                    }`}
                  >
                    {workflow.status}
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={(e) => {
                        e.stopPropagation()
                        setSelectedWorkflow(workflow)
                        setView("executor")
                      }}
                      className="p-1 text-green-600 hover:text-green-700 transition-colors"
                      title="Execute workflow"
                    >
                      <Play className="w-4 h-4" />
                    </button>
                    <button className="p-1 text-gray-500 hover:text-gray-700 transition-colors">
                      <Settings className="w-4 h-4" />
                    </button>
                  </div>
                </div>

                <div className="space-y-2 text-sm">
                  <div className="flex justify-between">
                    <span className="text-gray-600">Last run:</span>
                    <span>{getLastRun(workflow)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">Total runs:</span>
                    <span>{executions.filter(e => e.workflow_id === workflow.id).length}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-600">Success rate:</span>
                    <span className={getSuccessRate(workflow) > 95 ? "text-green-600" : "text-yellow-600"}>
                      {getSuccessRate(workflow)}%
                    </span>
                  </div>
                </div>
              </div>
            ))}
        </div>

        {/* Empty State */}
        {workflows.length === 0 && (
          <div className="text-center py-12">
            <div className="w-16 h-16 bg-gray-200 rounded-full flex items-center justify-center mx-auto mb-4">
              <GitBranch className="w-8 h-8 text-gray-500" />
            </div>
            <h3 className="text-lg font-medium mb-2">No workflows found</h3>
            <p className="text-gray-600 mb-4">
              Create your first workflow to automate your supply chain processes
            </p>
            <button
              onClick={() => setView("builder")}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            >
              Create Workflow
            </button>
          </div>
        )}
      </div>
    </div>
  )
}