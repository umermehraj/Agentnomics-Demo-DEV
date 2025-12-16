"use client"

import React, { useState, useRef, useCallback, useEffect } from "react"
import { API_BASE_URL } from "../config/api"
import {
  Plus,
  Play,
  Save,
  Settings,
  Trash2,
  Database,
  Globe,
  Mail,
  MessageSquare,
  Calendar,
  FileText,
  Zap,
  GitBranch,
  Clock,
  CheckCircle,
  Move,
  ArrowRight,
  Link,
  Upload,
  RefreshCw,
  Timer,
  MousePointer,
  Phone,
  ArrowLeft,
  Brain,
  BarChart,
  Bot,
} from "lucide-react"
import { buildApiUrl } from "../config/api"

const TRIGGER_TYPES = [
  {
    id: "manual",
    name: "Manual Trigger",
    icon: MousePointer,
    color: "bg-green-600",
    description: "Manually start this workflow",
  },
  {
    id: "schedule",
    name: "Schedule",
    icon: Timer,
    color: "bg-blue-600",
    description: "Run workflow on a schedule",
  },
  {
    id: "webhook",
    name: "Webhook",
    icon: Zap,
    color: "bg-yellow-500",
    description: "Trigger via HTTP webhook",
  },
  {
    id: "file-upload",
    name: "File Upload",
    icon: Upload,
    color: "bg-purple-600",
    description: "Trigger when files are uploaded",
  },
  {
    id: "database-change",
    name: "Database Change",
    icon: RefreshCw,
    color: "bg-teal-600",
    description: "Trigger on database changes",
  },
]

const ACTION_TYPES = [
  // NEW: Agent-specific block types
  {
    id: "agent",
    name: "Agent",
    icon: Bot,
    color: "bg-emerald-600",
    description: "Query your agent's knowledge base",
    integration_type: "agent",
    category: "agent",
    locked: true, // Cannot be deleted from canvas
    actions: ["query"]
  },
  {
    id: "dashboard_query",
    name: "Dashboard Query",
    icon: BarChart,
    color: "bg-indigo-500",
    description: "Execute a dashboard tile query",
    integration_type: "dashboard_query",
    category: "agent",
    actions: ["execute"]
  },
  {
    id: "llm",
    name: "LLM Processing",
    icon: Brain,
    color: "bg-purple-600",
    description: "Transform data with AI",
    integration_type: "llm",
    category: "processing",
    actions: ["process"]
  },
  // Existing integrations
  {
    id: "email",
    name: "Email",
    icon: Mail,
    color: "bg-red-500",
    description: "Send automated emails via SendGrid",
    integration_type: "email",
    category: "integration",
    actions: ["send_email", "send_bulk_email", "send_templated_email"]
  },
  {
    id: "slack",
    name: "Slack",
    icon: MessageSquare,
    color: "bg-purple-500",
    description: "Send messages to Slack channels",
    integration_type: "slack",
    category: "integration",
    actions: ["send_message", "send_rich_message", "upload_file", "get_channel_info"]
  },
  {
    id: "google_docs",
    name: "Google Docs",
    icon: FileText,
    color: "bg-blue-500",
    description: "Create and manage Google Documents",
    integration_type: "google_docs",
    category: "integration",
    actions: ["create_document", "update_document", "share_document", "export_document"]
  },
  {
    id: "sms",
    name: "SMS",
    icon: Phone,
    color: "bg-green-500",
    description: "Send SMS messages via Twilio",
    integration_type: "sms",
    category: "integration",
    actions: ["send_sms", "send_bulk_sms", "send_mms", "get_message_status"]
  },
  {
    id: "condition",
    name: "Condition",
    icon: GitBranch,
    color: "bg-cyan-500",
    description: "Add conditional logic to workflows",
    integration_type: "condition",
    category: "logic",
    actions: ["evaluate"]
  },
  {
    id: "delay",
    name: "Delay",
    icon: Clock,
    color: "bg-gray-500",
    description: "Add time delays between actions",
    integration_type: "delay",
    category: "logic",
    actions: ["wait"]
  },
]

export default function WorkflowBuilder({ onSave, editingWorkflow = null, onBack }) {
  const [workflows, setWorkflows] = useState([])
  const [integrationConfigs, setIntegrationConfigs] = useState([])
  const [saving, setSaving] = useState(false)
  const [loading, setLoading] = useState(true)

  // NEW: Agent context state
  const [agentContext, setAgentContext] = useState(null)
  const [dashboardTiles, setDashboardTiles] = useState([])
  const [agentDocuments, setAgentDocuments] = useState([])
  const [loadingAgentData, setLoadingAgentData] = useState(false)

  // Convert backend workflow format to frontend format
  const convertBackendToFrontend = (backendWorkflow) => {
    if (!backendWorkflow) {
      return null
    }

    // Check if we have saved visual layout in schema_definition
    const schemaDefinition = backendWorkflow.schema_definition || {}
    if (schemaDefinition.visual_layout && schemaDefinition.visual_layout.nodes) {
      return {
        ...backendWorkflow,
        nodes: schemaDefinition.visual_layout.nodes,
        connections: schemaDefinition.visual_layout.connections || [],
        isNew: false
      }
    }

    // Ensure we have valid steps array
    const steps = Array.isArray(backendWorkflow.steps) ? backendWorkflow.steps : []

    // Convert backend steps to frontend nodes
    const stepNodes = steps.map((step, index) => {
      if (!step) {
        console.warn('Invalid step at index', index, step)
        return null
      }

      return {
        id: `step_${step.id || index}`,
        type: step.integration_type || 'action',
        x: 200 + (index * 300), // Space out horizontally
        y: 100,
        data: {
          name: step.step_name || `Step ${index + 1}`,
          config: step.execution_config || {}
        }
      }
    }).filter(Boolean) // Remove any null nodes

    // Restore trigger nodes if they exist in schema_definition
    const triggerNodes = (schemaDefinition.triggers || []).map(trigger => ({
      id: trigger.id,
      type: trigger.type,
      x: trigger.x,
      y: trigger.y,
      data: trigger.data
    }))

    // Combine trigger nodes and step nodes
    const allNodes = [...triggerNodes, ...stepNodes]

    // Create simple sequential connections
    const connections = []
    for (let i = 0; i < allNodes.length - 1; i++) {
      connections.push({
        from: allNodes[i].id,
        to: allNodes[i + 1].id
      })
    }

    const converted = {
      ...backendWorkflow,
      nodes: allNodes,
      connections,
      status: backendWorkflow.is_active ? 'active' : 'draft',
      schema_definition: backendWorkflow.schema_definition || { input_fields: [] },
      isNew: false
    }

    return converted
  }

  const [selectedWorkflow, setSelectedWorkflow] = useState(
    convertBackendToFrontend(editingWorkflow) || {
      name: "New Workflow",
      description: "Describe your workflow here",
      status: "draft",
      nodes: [],
      connections: [],
      schema_definition: { input_fields: [] },
      isNew: true  // Flag to indicate this is a new workflow
    }
  )
  const [selectedNode, setSelectedNode] = useState(null)
  const [draggedBlock, setDraggedBlock] = useState(null)
  const [sidebarView, setSidebarView] = useState("triggers") // "triggers", "actions", or "workflows"
  const [draggedNode, setDraggedNode] = useState(null)
  const [dragOffset, setDragOffset] = useState({ x: 0, y: 0 })
  const [connectingFrom, setConnectingFrom] = useState(null)
  const [isDraggingConnection, setIsDraggingConnection] = useState(false)
  const canvasRef = useRef(null)

  // Canvas panning state
  const [canvasPan, setCanvasPan] = useState({ x: 0, y: 0 })
  const [isPanningCanvas, setIsPanningCanvas] = useState(false)
  const [panStart, setPanStart] = useState({ x: 0, y: 0 })

  // Fetch workflows and integration configs from backend
  useEffect(() => {
    fetchWorkflows()
    fetchIntegrationConfigs()
  }, [])

  // NEW: Load agent context when workflow has agent_id or from sessionStorage
  useEffect(() => {
    const loadAgentContext = async () => {
      try {
        // Check if we have agent context from the button click
        const agentIdFromStorage = sessionStorage.getItem('workflow_agent_id')
        const workflowIdFromStorage = sessionStorage.getItem('workflow_id')
        const agentLabelFromStorage = sessionStorage.getItem('workflow_agent_label')

        // Check if current workflow has agent_id
        const agentId = selectedWorkflow?.agent_id || agentIdFromStorage

        if (!agentId) {
          return
        }

        setLoadingAgentData(true)

        // Fetch agent documents
        const docsResponse = await fetch(`${API_BASE_URL}/api/workflows/agents/${agentId}/documents`)
        if (docsResponse.ok) {
          const docsData = await docsResponse.json()
          setAgentContext(docsData.agent)
          setAgentDocuments(docsData.documents || [])
        }

        // Fetch dashboard tiles
        const tilesResponse = await fetch(`${API_BASE_URL}/api/workflows/agents/${agentId}/dashboard-tiles`)
        if (tilesResponse.ok) {
          const tiles = await tilesResponse.json()
          setDashboardTiles(tiles || [])
        }

        // If we loaded from sessionStorage, switch to agent sidebar view
        if (agentIdFromStorage) {
          setSidebarView('agent')
        }

      } catch (error) {
        console.error('Error loading agent context:', error)
      } finally {
        setLoadingAgentData(false)
      }
    }

    loadAgentContext()
  }, [selectedWorkflow?.agent_id])

  // Update selectedWorkflow when editingWorkflow prop changes
  useEffect(() => {
    if (editingWorkflow) {
      setSelectedWorkflow(convertBackendToFrontend(editingWorkflow))
    }
  }, [editingWorkflow])

  const fetchWorkflows = async () => {
    try {
      setLoading(true)
      const response = await fetch(buildApiUrl('/api/workflows'))
      if (!response.ok) throw new Error('Failed to fetch workflows')
      const data = await response.json()

      // Convert backend workflows to frontend format for the builder
      const workflowsWithFlags = data.map(workflow => convertBackendToFrontend(workflow))
      setWorkflows(workflowsWithFlags)
    } catch (err) {
      console.error('Error fetching workflows:', err)
    } finally {
      setLoading(false)
    }
  }

  const fetchIntegrationConfigs = async () => {
    try {
      const response = await fetch(buildApiUrl('/api/workflows/integrations'))
      if (!response.ok) throw new Error('Failed to fetch integration configs')
      const data = await response.json()
      setIntegrationConfigs(data)
    } catch (err) {
      console.error('Error fetching integration configs:', err)
    }
  }

  const saveWorkflow = async () => {
    try {
      setSaving(true)

      // Convert workflow format to backend format
      const actionNodes = selectedWorkflow.nodes.filter(node => !isTriggerNode(node.type))
      const triggerNodes = selectedWorkflow.nodes.filter(node => isTriggerNode(node.type))

      // Store trigger information in schema_definition to preserve it
      const schemaDefinition = {
        ...(selectedWorkflow.schema_definition || {}),
        input_fields: selectedWorkflow.schema_definition?.input_fields || [],
        // Store visual workflow layout information
        visual_layout: {
          nodes: selectedWorkflow.nodes,
          connections: selectedWorkflow.connections
        },
        // Store trigger information separately for easy access
        triggers: triggerNodes.map(node => ({
          id: node.id,
          type: node.type,
          x: node.x,
          y: node.y,
          data: node.data
        }))
      }

      const workflowData = {
        name: selectedWorkflow.name,
        description: selectedWorkflow.description,
        schema_definition: schemaDefinition,
        steps: actionNodes.map((node, index) => ({
          step_name: node.data.name,
          step_type: node.type === 'condition' ? 'condition' : 'action',
          order_index: index + 1,
          integration_type: ACTION_TYPES.find(a => a.id === node.type)?.integration_type,
          execution_config: node.data.config || {}
        }))
      }

      // Determine if this is a new workflow or an update
      const isUpdate = selectedWorkflow.id && !selectedWorkflow.isNew
      const url = isUpdate ?
        buildApiUrl(`/api/workflows/${selectedWorkflow.id}`) :
        buildApiUrl('/api/workflows')
      const method = isUpdate ? 'PUT' : 'POST'

      const response = await fetch(url, {
        method,
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(workflowData)
      })

      if (!response.ok) throw new Error('Failed to save workflow')
      const result = await response.json()

      // Extract workflow data from response (backend returns {message, workflow})
      const savedWorkflow = result.workflow || result

      if (onSave) {
        onSave(savedWorkflow)
      }

      // Convert backend response to frontend format and update state
      const convertedWorkflow = convertBackendToFrontend(savedWorkflow)
      setSelectedWorkflow(convertedWorkflow)

    } catch (err) {
      console.error('Error saving workflow:', err)
      alert('Failed to save workflow: ' + err.message)
    } finally {
      setSaving(false)
    }
  }

  const deleteWorkflow = async () => {
    if (!selectedWorkflow || selectedWorkflow.isNew) return

    if (!window.confirm(`Are you sure you want to delete the workflow "${selectedWorkflow.name}"? This action cannot be undone.`)) {
      return
    }

    try {
      setSaving(true)

      const response = await fetch(buildApiUrl(`/api/workflows/${selectedWorkflow.id}`), {
        method: 'DELETE',
        headers: {
          'Content-Type': 'application/json'
        }
      })

      if (!response.ok) throw new Error('Failed to delete workflow')

      // Navigate back to the workflow list
      if (onBack) {
        onBack()
      }

      // Refresh the workflows list
      fetchWorkflows()

    } catch (err) {
      alert('Failed to delete workflow: ' + err.message)
    } finally {
      setSaving(false)
    }
  }

  // Handle dragging new blocks from sidebar
  const handleDragStart = (e, blockType) => {
    setDraggedBlock(blockType)
    e.dataTransfer.effectAllowed = "copy"
  }

  // Handle dragging existing nodes on canvas
  const handleNodeDragStart = useCallback((e, node) => {
    e.stopPropagation()
    setDraggedNode(node)
    const rect = e.currentTarget.getBoundingClientRect()
    const x = e.clientX - rect.left
    const y = e.clientY - rect.top
    setDragOffset({ x, y })
  }, [])

  const handleDragOver = (e) => {
    e.preventDefault()
    e.dataTransfer.dropEffect = draggedBlock ? "copy" : "move"
  }

  const handleDrop = (e) => {
    e.preventDefault()
    if (!canvasRef.current) return

    const rect = canvasRef.current.getBoundingClientRect()
    const x = e.clientX - rect.left - canvasPan.x
    const y = e.clientY - rect.top - canvasPan.y

    if (draggedBlock) {
      // Adding new block from sidebar
      const newNode = {
        id: `node_${Date.now()}`,
        type: draggedBlock.id,
        x: Math.max(0, x - 100),
        y: Math.max(0, y - 50),
        data: {
          name: draggedBlock.name,
          config: (() => {
            switch(draggedBlock.id) {
              case 'email': return { action: 'send_email' }
              case 'slack': return { action: 'send_message' }
              case 'google_docs': return { action: 'create_document' }
              case 'sms': return { action: 'send_sms' }
              default: return {}
            }
          })()
        },
      }

      setSelectedWorkflow((prev) => ({
        ...prev,
        nodes: [...prev.nodes, newNode],
      }))
      setDraggedBlock(null)
    } else if (draggedNode) {
      // Moving existing node
      const newX = Math.max(0, x - dragOffset.x)
      const newY = Math.max(0, y - dragOffset.y)

      setSelectedWorkflow((prev) => ({
        ...prev,
        nodes: prev.nodes.map((n) =>
          n.id === draggedNode.id
            ? { ...n, x: newX, y: newY }
            : n
        ),
      }))
      setDraggedNode(null)
      setDragOffset({ x: 0, y: 0 })
    }
  }

  // Canvas panning handlers
  const handleCanvasMouseDown = (e) => {
    // Only start panning if NOT clicking on interactive elements (nodes, buttons, etc.)
    // Check if click is on a node or its children by looking for node-specific classes
    const clickedElement = e.target
    const isNode = clickedElement.closest('[data-node-id]')
    const isButton = clickedElement.closest('button')
    const isInput = clickedElement.tagName === 'INPUT' || clickedElement.tagName === 'TEXTAREA'

    // Start panning only if we're clicking on the canvas background
    if (!isNode && !isButton && !isInput) {
      setIsPanningCanvas(true)
      setPanStart({ x: e.clientX - canvasPan.x, y: e.clientY - canvasPan.y })
      e.preventDefault()
    }
  }

  const handleCanvasMouseMove = (e) => {
    if (isPanningCanvas) {
      setCanvasPan({
        x: e.clientX - panStart.x,
        y: e.clientY - panStart.y
      })
    }
  }

  const handleCanvasMouseUp = () => {
    setIsPanningCanvas(false)
  }

  // Add mouse leave handler to stop panning when cursor leaves canvas
  const handleCanvasMouseLeave = () => {
    setIsPanningCanvas(false)
  }

  const handleNodeClick = (node) => {
    setSelectedNode(node)
  }

  // Connection handling - click to start, click to connect
  const handleOutputClick = (e, fromNodeId) => {
    e.stopPropagation()
    if (connectingFrom === fromNodeId) {
      // Cancel if clicking the same output
      cancelConnection()
    } else {
      // Start new connection
      setConnectingFrom(fromNodeId)
      setIsDraggingConnection(true)
    }
  }

  const handleInputClick = (e, toNodeId) => {
    e.stopPropagation()
    if (connectingFrom && connectingFrom !== toNodeId) {
      // Complete the connection
      const exists = selectedWorkflow.connections.some(
        (conn) => conn.from === connectingFrom && conn.to === toNodeId
      )

      if (!exists) {
        setSelectedWorkflow((prev) => ({
          ...prev,
          connections: [...prev.connections, { from: connectingFrom, to: toNodeId }],
        }))
      }

      // Reset connection state
      setConnectingFrom(null)
      setIsDraggingConnection(false)
    }
  }

  const cancelConnection = () => {
    setConnectingFrom(null)
    setIsDraggingConnection(false)
  }

  // Delete connection
  const deleteConnection = (from, to) => {
    setSelectedWorkflow((prev) => ({
      ...prev,
      connections: prev.connections.filter(
        (conn) => !(conn.from === from && conn.to === to)
      ),
    }))
  }

  const deleteNode = (nodeId) => {
    setSelectedWorkflow((prev) => ({
      ...prev,
      nodes: prev.nodes.filter((n) => n.id !== nodeId),
      connections: prev.connections.filter((c) => c.from !== nodeId && c.to !== nodeId),
    }))
    setSelectedNode(null)
  }

  const createNewWorkflow = () => {
    const newWorkflow = {
      id: Date.now(),
      name: "New Workflow",
      description: "Describe your workflow here",
      status: "draft",
      nodes: [],
      connections: [],
    }
    setWorkflows((prev) => [...prev, newWorkflow])
    setSelectedWorkflow(newWorkflow)
  }

  const getIntegrationIcon = (type) => {
    const trigger = TRIGGER_TYPES.find((i) => i.id === type)
    const action = ACTION_TYPES.find((i) => i.id === type)
    const integration = trigger || action
    return integration ? integration.icon : CheckCircle
  }

  const getIntegrationColor = (type) => {
    const trigger = TRIGGER_TYPES.find((i) => i.id === type)
    const action = ACTION_TYPES.find((i) => i.id === type)
    const integration = trigger || action
    return integration ? integration.color : "bg-gray-500"
  }

  const isTriggerNode = (type) => {
    return TRIGGER_TYPES.some((t) => t.id === type)
  }

  const getWorkflowType = (workflow) => {
    const hasTriggers = workflow.nodes.some(node => isTriggerNode(node.type))
    const hasManualTrigger = workflow.nodes.some(node => node.type === "manual")

    if (hasManualTrigger) return "manual"
    if (hasTriggers) return "triggered"
    return "manual" // Default to manual if no triggers
  }

  const validateWorkflow = (workflow) => {
    if (!workflow.nodes.length) return { valid: false, message: "Workflow is empty" }

    const triggerNodes = workflow.nodes.filter(node => isTriggerNode(node.type))
    const actionNodes = workflow.nodes.filter(node => !isTriggerNode(node.type))

    if (triggerNodes.length > 1) {
      return { valid: false, message: "Workflow can only have one trigger" }
    }

    if (triggerNodes.length === 0 && actionNodes.length > 0) {
      return { valid: true, message: "Manual workflow - can be started manually", type: "manual" }
    }

    if (triggerNodes.length === 1 && actionNodes.length > 0) {
      return { valid: true, message: "Triggered workflow - will start automatically", type: "triggered" }
    }

    return { valid: true, message: "Workflow ready", type: getWorkflowType(workflow) }
  }

  const updateNodeConfig = (nodeId, configPath, value) => {
    setSelectedWorkflow(prev => ({
      ...prev,
      nodes: prev.nodes.map(n => {
        if (n.id === nodeId) {
          const newNode = { ...n }
          if (!newNode.data.config) newNode.data.config = {}

          // Handle nested config paths like "parameters.to"
          const keys = configPath.split('.')
          let current = newNode.data.config
          for (let i = 0; i < keys.length - 1; i++) {
            if (!current[keys[i]]) current[keys[i]] = {}
            current = current[keys[i]]
          }
          current[keys[keys.length - 1]] = value

          return newNode
        }
        return n
      })
    }))

    // Update selected node if it's the same
    if (selectedNode?.id === nodeId) {
      const updatedNode = selectedWorkflow.nodes.find(n => n.id === nodeId)
      if (updatedNode) {
        setSelectedNode({ ...updatedNode })
      }
    }
  }

  const renderIntegrationConfiguration = (node) => {
    const integration = ACTION_TYPES.find(a => a.id === node.type)
    if (!integration) return null

    const config = node.data.config || {}
    const parameters = config.parameters || {}

    switch (node.type) {
      case 'email':
        // Ensure action is set to default if not present
        if (!config.action) {
          updateNodeConfig(node.id, 'action', 'send_email')
        }

        return (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Action</label>
              <select
                value={config.action || 'send_email'}
                onChange={(e) => updateNodeConfig(node.id, 'action', e.target.value)}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              >
                <option value="send_email">Send Email</option>
                <option value="send_bulk_email">Send Bulk Email</option>
                <option value="send_templated_email">Send Templated Email</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">To Email Address</label>
              <input
                type="email"
                value={parameters.to || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.to', e.target.value)}
                placeholder="recipient@example.com or ${variable_name}"
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Subject</label>
              <input
                type="text"
                value={parameters.subject || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.subject', e.target.value)}
                placeholder="Email subject or ${variable_name}"
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Message Body</label>
              <textarea
                value={parameters.body || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.body', e.target.value)}
                placeholder="Email content or ${variable_name}"
                rows={4}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            {config.action === 'send_templated_email' && (
              <div>
                <label className="block text-sm font-medium mb-2">Template ID</label>
                <input
                  type="text"
                  value={parameters.template_id || ''}
                  onChange={(e) => updateNodeConfig(node.id, 'parameters.template_id', e.target.value)}
                  placeholder="SendGrid template ID"
                  className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                />
              </div>
            )}
          </div>
        )

      case 'slack':
        // Ensure action is set to default if not present
        if (!config.action) {
          updateNodeConfig(node.id, 'action', 'send_message')
        }

        return (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Action</label>
              <select
                value={config.action || 'send_message'}
                onChange={(e) => updateNodeConfig(node.id, 'action', e.target.value)}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              >
                <option value="send_message">Send Message</option>
                <option value="send_rich_message">Send Rich Message</option>
                <option value="upload_file">Upload File</option>
                <option value="get_channel_info">Get Channel Info</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Channel</label>
              <input
                type="text"
                value={parameters.channel || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.channel', e.target.value)}
                placeholder="#channel-name or ${variable_name}"
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Message Text</label>
              <textarea
                value={parameters.text || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.text', e.target.value)}
                placeholder="Message content or ${variable_name}"
                rows={3}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            {config.action === 'send_rich_message' && (
              <div>
                <label className="block text-sm font-medium mb-2">Color</label>
                <select
                  value={parameters.color || 'good'}
                  onChange={(e) => updateNodeConfig(node.id, 'parameters.color', e.target.value)}
                  className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                >
                  <option value="good">Good (Green)</option>
                  <option value="warning">Warning (Yellow)</option>
                  <option value="danger">Danger (Red)</option>
                </select>
              </div>
            )}
          </div>
        )

      case 'google_docs':
        // Ensure action is set to default if not present
        if (!config.action) {
          updateNodeConfig(node.id, 'action', 'create_document')
        }

        return (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Action</label>
              <select
                value={config.action || 'create_document'}
                onChange={(e) => updateNodeConfig(node.id, 'action', e.target.value)}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              >
                <option value="create_document">Create Document</option>
                <option value="update_document">Update Document</option>
                <option value="share_document">Share Document</option>
                <option value="export_document">Export Document</option>
              </select>
            </div>

            {config.action === 'create_document' && (
              <>
                <div>
                  <label className="block text-sm font-medium mb-2">Document Title</label>
                  <input
                    type="text"
                    value={parameters.title || ''}
                    onChange={(e) => updateNodeConfig(node.id, 'parameters.title', e.target.value)}
                    placeholder="Document title or ${variable_name}"
                    className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Content</label>
                  <textarea
                    value={parameters.content || ''}
                    onChange={(e) => updateNodeConfig(node.id, 'parameters.content', e.target.value)}
                    placeholder="Document content or ${variable_name}"
                    rows={4}
                    className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
              </>
            )}

            {config.action === 'share_document' && (
              <>
                <div>
                  <label className="block text-sm font-medium mb-2">Document ID</label>
                  <input
                    type="text"
                    value={parameters.document_id || ''}
                    onChange={(e) => updateNodeConfig(node.id, 'parameters.document_id', e.target.value)}
                    placeholder="Document ID or ${step_1.data.document_id}"
                    className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Email Addresses</label>
                  <input
                    type="text"
                    value={parameters.email_addresses || ''}
                    onChange={(e) => updateNodeConfig(node.id, 'parameters.email_addresses', e.target.value)}
                    placeholder="email1@example.com,email2@example.com"
                    className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-2">Role</label>
                  <select
                    value={parameters.role || 'commenter'}
                    onChange={(e) => updateNodeConfig(node.id, 'parameters.role', e.target.value)}
                    className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                  >
                    <option value="commenter">Commenter</option>
                    <option value="reader">Reader</option>
                    <option value="writer">Writer</option>
                  </select>
                </div>
              </>
            )}
          </div>
        )

      case 'sms':
        // Ensure action is set to default if not present
        if (!config.action) {
          updateNodeConfig(node.id, 'action', 'send_sms')
        }

        return (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Action</label>
              <select
                value={config.action || 'send_sms'}
                onChange={(e) => updateNodeConfig(node.id, 'action', e.target.value)}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              >
                <option value="send_sms">Send SMS</option>
                <option value="send_bulk_sms">Send Bulk SMS</option>
                <option value="send_mms">Send MMS</option>
                <option value="get_message_status">Get Message Status</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">To Phone Number</label>
              <input
                type="tel"
                value={parameters.to || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.to', e.target.value)}
                placeholder="+1234567890 or ${variable_name}"
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Message Body</label>
              <textarea
                value={parameters.body || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.body', e.target.value)}
                placeholder="SMS message content or ${variable_name}"
                rows={3}
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>

            {config.action === 'send_mms' && (
              <div>
                <label className="block text-sm font-medium mb-2">Media URL</label>
                <input
                  type="url"
                  value={parameters.media_url || ''}
                  onChange={(e) => updateNodeConfig(node.id, 'parameters.media_url', e.target.value)}
                  placeholder="https://example.com/image.jpg"
                  className="w-full p-2 border border-gray-300 rounded-lg text-sm"
                />
              </div>
            )}
          </div>
        )

      case 'condition':
        return (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Condition Expression</label>
              <input
                type="text"
                value={config.condition || ''}
                onChange={(e) => updateNodeConfig(node.id, 'condition', e.target.value)}
                placeholder="${variable_name} == 'value' or ${step_1.result} > 10"
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
              <p className="text-xs text-gray-500 mt-1">
                Use ${`{variable_name}`} syntax to reference workflow inputs or previous step results
              </p>
            </div>
          </div>
        )

      case 'delay':
        return (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Delay Duration (seconds)</label>
              <input
                type="number"
                value={parameters.duration || ''}
                onChange={(e) => updateNodeConfig(node.id, 'parameters.duration', parseInt(e.target.value))}
                placeholder="60"
                min="1"
                className="w-full p-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
          </div>
        )

      default:
        return (
          <div>
            <label className="block text-sm font-medium mb-2">Configuration</label>
            <textarea
              value={JSON.stringify(config, null, 2)}
              onChange={(e) => {
                try {
                  const newConfig = JSON.parse(e.target.value)
                  updateNodeConfig(node.id, '', newConfig)
                } catch (err) {
                  // Invalid JSON, ignore
                }
              }}
              placeholder="JSON configuration..."
              rows={6}
              className="w-full p-2 border border-gray-300 rounded-lg text-sm font-mono"
            />
          </div>
        )
    }
  }

  return (
    <div className="flex h-screen bg-white text-gray-900">
      {/* Left Sidebar - Workflows List */}
      <div className="w-80 bg-white border-r border-gray-200 flex flex-col">
        <div className="p-6 border-b border-gray-200">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-xl font-semibold">Workflows</h2>
            <button
              onClick={createNewWorkflow}
              className="p-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
            >
              <Plus className="w-4 h-4" />
            </button>
          </div>
          <div className="flex gap-1">
            <button
              onClick={() => setSidebarView("triggers")}
              className={`px-3 py-1 text-sm rounded-md transition-colors ${
                sidebarView === "triggers" ? "bg-blue-600 text-white" : "bg-gray-200 text-gray-700"
              }`}
            >
              Triggers
            </button>
            <button
              onClick={() => setSidebarView("actions")}
              className={`px-3 py-1 text-sm rounded-md transition-colors ${
                sidebarView === "actions" ? "bg-blue-600 text-white" : "bg-gray-200 text-gray-700"
              }`}
            >
              Actions
            </button>
            <button
              onClick={() => setSidebarView("workflows")}
              className={`px-3 py-1 text-sm rounded-md transition-colors ${
                sidebarView === "workflows" ? "bg-blue-600 text-white" : "bg-gray-200 text-gray-700"
              }`}
            >
              Workflows
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {sidebarView === "triggers" ? (
            <div className="space-y-3">
              <h3 className="text-sm font-medium text-gray-600 mb-3">Workflow Triggers</h3>
              {TRIGGER_TYPES.map((trigger) => {
                const Icon = trigger.icon
                return (
                  <div
                    key={trigger.id}
                    draggable
                    onDragStart={(e) => handleDragStart(e, trigger)}
                    className="p-3 border border-gray-200 rounded-lg cursor-grab hover:shadow-lg hover:border-green-300 transition-all duration-200 group bg-white"
                    title={`Drag to add ${trigger.name} to your workflow`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`p-2.5 rounded-lg ${trigger.color} shadow-sm group-hover:shadow-md transition-shadow`}>
                        <Icon className="w-4 h-4 text-white" />
                      </div>
                      <div className="flex-1">
                        <div className="font-medium text-sm text-gray-800 group-hover:text-green-800 transition-colors">{trigger.name}</div>
                        <div className="text-xs text-gray-600 mt-0.5 leading-relaxed">{trigger.description}</div>
                      </div>
                      <div className="opacity-0 group-hover:opacity-100 transition-opacity">
                        <Plus className="w-4 h-4 text-gray-400" />
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          ) : sidebarView === "actions" ? (
            <div className="space-y-3">
              <h3 className="text-sm font-medium text-gray-600 mb-3">Workflow Actions</h3>
              {ACTION_TYPES.map((action) => {
                const Icon = action.icon
                return (
                  <div
                    key={action.id}
                    draggable
                    onDragStart={(e) => handleDragStart(e, action)}
                    className="p-3 border border-gray-200 rounded-lg cursor-grab hover:shadow-lg hover:border-blue-300 transition-all duration-200 group bg-white"
                    title={`Drag to add ${action.name} to your workflow`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`p-2.5 rounded-lg ${action.color} shadow-sm group-hover:shadow-md transition-shadow`}>
                        <Icon className="w-4 h-4 text-white" />
                      </div>
                      <div className="flex-1">
                        <div className="font-medium text-sm text-gray-800 group-hover:text-blue-800 transition-colors">{action.name}</div>
                        <div className="text-xs text-gray-600 mt-0.5 leading-relaxed">{action.description}</div>
                      </div>
                      <div className="opacity-0 group-hover:opacity-100 transition-opacity">
                        <Plus className="w-4 h-4 text-gray-400" />
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="space-y-3">
              <h3 className="text-sm font-medium text-gray-600 mb-3">Your Workflows</h3>
              {workflows.map((workflow) => (
                <div
                  key={workflow.id}
                  onClick={() => setSelectedWorkflow(workflow)}
                  className={`p-4 rounded-lg border cursor-pointer transition-all ${
                    selectedWorkflow?.id === workflow.id
                      ? "border-blue-500 bg-blue-50"
                      : "border-gray-200 bg-white hover:border-blue-300"
                  }`}
                >
                  <div className="flex items-center justify-between mb-2">
                    <h4 className="font-medium text-sm">{workflow.name}</h4>
                    <span
                      className={`px-2 py-1 text-xs rounded-full ${
                        workflow.status === "active"
                          ? "bg-green-100 text-green-800"
                          : "bg-yellow-100 text-yellow-800"
                      }`}
                    >
                      {workflow.status}
                    </span>
                  </div>
                  <p className="text-xs text-gray-600">{workflow.description}</p>
                  <div className="flex items-center justify-between mt-3">
                    <div className="flex items-center gap-3 text-xs text-gray-500">
                      <div className="flex items-center gap-1">
                        <GitBranch className="w-3 h-3" />
                        <span>{workflow.nodes.length} blocks</span>
                      </div>
                      <div className="flex items-center gap-1">
                        <Link className="w-3 h-3" />
                        <span>{workflow.connections.length} connections</span>
                      </div>
                    </div>
                    <div className="text-xs text-gray-400">
                      Modified 2h ago
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Main Canvas Area */}
      <div className="flex-1 flex flex-col">
        {/* Top Toolbar */}
        <div className="min-h-[80px] bg-white border-b border-gray-200 flex items-center justify-between px-6 py-4">
          <div className="flex items-start gap-4 flex-1">
            <button
              onClick={onBack}
              className="p-2 hover:bg-gray-100 rounded-lg transition-colors mt-2"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <div className="flex-1 max-w-lg">
              {selectedWorkflow ? (
                <div className="space-y-3">
                  <div className="group">
                    <label className="block text-xs font-medium text-gray-500 mb-1">Workflow Name</label>
                    <div className="border border-gray-300 rounded-md px-3 py-2 bg-white hover:border-blue-400 focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-200 transition-all duration-200">
                      <input
                        type="text"
                        value={selectedWorkflow.name}
                        onChange={(e) => setSelectedWorkflow(prev => ({ ...prev, name: e.target.value }))}
                        className="text-lg font-semibold bg-transparent border-none outline-none w-full placeholder-gray-400"
                        placeholder="Enter workflow name..."
                      />
                    </div>
                  </div>
                  <div className="group">
                    <label className="block text-xs font-medium text-gray-500 mb-1">Description</label>
                    <div className="border border-gray-300 rounded-md px-3 py-2 bg-white hover:border-blue-400 focus-within:border-blue-500 focus-within:ring-2 focus-within:ring-blue-200 transition-all duration-200">
                      <input
                        type="text"
                        value={selectedWorkflow.description}
                        onChange={(e) => setSelectedWorkflow(prev => ({ ...prev, description: e.target.value }))}
                        className="text-sm text-gray-700 bg-transparent border-none outline-none w-full placeholder-gray-400"
                        placeholder="Enter workflow description..."
                      />
                    </div>
                  </div>
                </div>
              ) : (
                <h1 className="text-lg font-semibold">Workflow Builder</h1>
              )}
            </div>
            {selectedWorkflow && (
              <span
                className={`px-2 py-1 text-xs rounded-full mt-2 ${
                  selectedWorkflow.status === "active"
                    ? "bg-green-100 text-green-800"
                    : "bg-yellow-100 text-yellow-800"
                }`}
              >
                {selectedWorkflow.status}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            {isDraggingConnection && (
              <div className="text-sm text-green-600 mr-4 flex items-center gap-2">
                <ArrowRight className="w-4 h-4" />
                Click on the next block to create workflow sequence
              </div>
            )}
            {selectedWorkflow && !selectedWorkflow.isNew && (
              <button
                onClick={deleteWorkflow}
                className="p-2 bg-red-600 text-white rounded-lg hover:bg-red-700 transition-colors flex items-center gap-2"
                title="Delete workflow"
              >
                <Trash2 className="w-4 h-4" />
                Delete
              </button>
            )}
            <button
              onClick={saveWorkflow}
              disabled={saving}
              className="p-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 transition-colors flex items-center gap-2"
            >
              <Save className="w-4 h-4" />
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </div>

        {/* Canvas */}
        <div className="flex-1 relative overflow-hidden">
          {selectedWorkflow ? (
            <div
              ref={canvasRef}
              className="w-full h-full bg-gray-50 relative"
              onDragOver={handleDragOver}
              onDrop={handleDrop}
              onClick={isDraggingConnection ? cancelConnection : undefined}
              onMouseDown={handleCanvasMouseDown}
              onMouseMove={handleCanvasMouseMove}
              onMouseUp={handleCanvasMouseUp}
              onMouseLeave={handleCanvasMouseLeave}
              style={{
                backgroundImage: `radial-gradient(circle, #e5e7eb 1px, transparent 1px)`,
                backgroundSize: '20px 20px',
                backgroundPosition: `${canvasPan.x}px ${canvasPan.y}px`,
                cursor: isPanningCanvas ? 'grabbing' : (isDraggingConnection ? 'crosshair' : 'grab')
              }}
            >
              {/* Canvas content wrapper with transform */}
              <div style={{
                transform: `translate(${canvasPan.x}px, ${canvasPan.y}px)`,
                width: '100%',
                height: '100%',
                position: 'relative'
              }}>
              {/* Workflow Nodes */}
              {selectedWorkflow.nodes.map((node) => {
                const Icon = getIntegrationIcon(node.type)
                const colorClass = getIntegrationColor(node.type)
                const isSelected = selectedNode?.id === node.id
                const isConnectingFrom = connectingFrom === node.id
                const isDraggedNode = draggedNode?.id === node.id
                const hasIncoming = selectedWorkflow.connections.some(c => c.to === node.id)
                const hasOutgoing = selectedWorkflow.connections.some(c => c.from === node.id)
                const isTrigger = isTriggerNode(node.type)

                return (
                  <div
                    key={node.id}
                    data-node-id={node.id}
                    className={`absolute bg-white border-2 rounded-lg shadow-md transition-all min-w-[220px] ${
                      isSelected ? "border-blue-500 shadow-lg" :
                      isConnectingFrom ? "border-green-500 shadow-lg" :
                      isDraggedNode ? "border-purple-500 shadow-lg opacity-80" :
                      isTrigger ? "border-green-200 hover:border-green-300 hover:shadow-lg" :
                      "border-gray-200 hover:shadow-lg"
                    } cursor-move`}
                    style={{
                      left: node.x,
                      top: node.y,
                      zIndex: isDraggedNode ? 1000 : isSelected ? 100 : 10
                    }}
                    draggable={!isDraggingConnection && !isPanningCanvas}
                    onDragStart={(e) => handleNodeDragStart(e, node)}
                    onClick={(e) => {
                      e.stopPropagation()
                      handleNodeClick(node)
                    }}
                  >
                    {/* Node Type Badge */}
                    <div className={`absolute -top-2 -right-2 text-white text-xs px-2 py-1 rounded-full shadow-sm z-10 ${
                      isTrigger ? "bg-green-600" : "bg-blue-600"
                    }`}>
                      {isTrigger ? "Trigger" : "Action"}
                    </div>
                    {/* Header with drag handle */}
                    <div className="flex items-center gap-3 p-3 pb-2">
                      <div className="p-1 text-gray-400 cursor-move">
                        <Move className="w-3 h-3" />
                      </div>
                      <div className={`p-2.5 rounded-lg ${colorClass} shadow-sm`}>
                        <Icon className="w-4 h-4 text-white" />
                      </div>
                      <div className="flex-1">
                        <div className="font-semibold text-sm text-gray-800">{node.data.name}</div>
                        <div className="text-xs text-gray-500 capitalize mt-0.5">{node.type}</div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          deleteNode(node.id)
                        }}
                        className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>

                    {/* Connection Points Row */}
                    <div className="flex justify-center items-center px-3 pb-3">
                      {/* Main Connection Point */}
                      <div className="flex items-center gap-4">
                        {/* Left (Previous) Connection */}
                        <div
                          className={`w-4 h-4 rounded-full border-2 border-white shadow-sm transition-all cursor-pointer flex items-center justify-center ${
                            isDraggingConnection && connectingFrom !== node.id
                              ? "bg-green-400 hover:bg-green-500 scale-110 animate-bounce"
                              : hasIncoming
                              ? "bg-blue-500"
                              : "bg-gray-300 hover:bg-blue-300"
                          }`}
                          onClick={(e) => handleInputClick(e, node.id)}
                          title={isDraggingConnection && connectingFrom !== node.id ? "Click to connect here" : "Previous step connects here"}
                        >
                          <div className="w-2 h-2 bg-white rounded-full"></div>
                        </div>

                        {/* Connection Flow Indicator */}
                        <div className="flex items-center gap-2 px-3 py-1 bg-gray-50 rounded-full">
                          <span className="text-xs font-medium text-gray-600">
                            {selectedWorkflow.connections.filter(c => c.to === node.id).length > 0 &&
                             selectedWorkflow.connections.filter(c => c.from === node.id).length > 0 ? "Flow Through" :
                             selectedWorkflow.connections.filter(c => c.to === node.id).length > 0 ? "End Step" :
                             selectedWorkflow.connections.filter(c => c.from === node.id).length > 0 ? "Start Step" : "Isolated"}
                          </span>
                          {selectedWorkflow.connections.filter(c => c.from === node.id || c.to === node.id).length > 0 && (
                            <ArrowRight className="w-3 h-3 text-gray-500" />
                          )}
                        </div>

                        {/* Right (Next) Connection */}
                        <div
                          className={`w-4 h-4 rounded-full border-2 border-white shadow-sm transition-all cursor-pointer flex items-center justify-center ${
                            isConnectingFrom
                              ? "bg-green-500 animate-pulse scale-110"
                              : hasOutgoing
                              ? "bg-blue-500"
                              : "bg-gray-400 hover:bg-blue-400"
                          }`}
                          onClick={(e) => handleOutputClick(e, node.id)}
                          title={isConnectingFrom ? "Click to cancel" : "Click to connect to next step"}
                        >
                          <ArrowRight className="w-2 h-2 text-white" />
                        </div>
                      </div>
                    </div>
                  </div>
                )
              })}

              {/* Connection Lines */}
              <svg
                className="absolute"
                style={{
                  pointerEvents: 'none',
                  zIndex: 5,
                  left: 0,
                  top: 0
                }}
                width="20000"
                height="20000"
              >
                {selectedWorkflow.connections.map((connection, index) => {
                  const fromNode = selectedWorkflow.nodes.find((n) => n.id === connection.from)
                  const toNode = selectedWorkflow.nodes.find((n) => n.id === connection.to)

                  if (!fromNode || !toNode) return null

                  // Connection points - from right side of source block to left side of target block
                  const blockWidth = 220
                  const blockHeight = 120
                  const fromX = fromNode.x + blockWidth // Right edge of block
                  const fromY = fromNode.y + (blockHeight / 2)  // Middle of block vertically
                  const toX = toNode.x           // Left edge of target block
                  const toY = toNode.y + (blockHeight / 2)      // Middle of block vertically

                  // Calculate smooth bezier curve
                  const distance = Math.abs(toX - fromX)
                  const controlOffset = Math.min(120, Math.max(60, distance * 0.4))
                  const controlX1 = fromX + controlOffset
                  const controlX2 = toX - controlOffset

                  const isConnectedToSelected = selectedNode && (selectedNode.id === connection.from || selectedNode.id === connection.to)
                  const strokeColor = isConnectedToSelected ? '#10b981' : '#3b82f6'
                  const strokeWidth = isConnectedToSelected ? '4' : '3'

                  // Calculate the tangent at the end of the bezier curve for proper arrow rotation
                  // For a cubic bezier curve, the tangent at t=1 is the direction from the last control point to the end point
                  const tangentX = toX - controlX2
                  const tangentY = toY - toY // This should be 0 since we keep Y constant in our bezier
                  const angle = Math.atan2(tangentY, tangentX)

                  // Arrow dimensions
                  const arrowLength = 12
                  const arrowWidth = 8

                  // Position arrow tip at the connection point
                  const arrowTipX = toX
                  const arrowTipY = toY

                  // Calculate where the line should end (at the arrow base)
                  const lineEndX = arrowTipX - arrowLength * Math.cos(angle)
                  const lineEndY = arrowTipY - arrowLength * Math.sin(angle)

                  // Calculate arrow base points perpendicular to the tangent
                  const perpAngle = angle + Math.PI / 2
                  const baseX1 = lineEndX + (arrowWidth / 2) * Math.cos(perpAngle)
                  const baseY1 = lineEndY + (arrowWidth / 2) * Math.sin(perpAngle)
                  const baseX2 = lineEndX - (arrowWidth / 2) * Math.cos(perpAngle)
                  const baseY2 = lineEndY - (arrowWidth / 2) * Math.sin(perpAngle)

                  // Adjust the bezier curve to end at the arrow base instead of the tip
                  const adjustedControlX2 = controlX2 - (controlX2 - lineEndX) * 0.1
                  const adjustedToX = lineEndX
                  const adjustedToY = lineEndY

                  return (
                    <g key={index}>
                      {/* Connection line background for better visibility */}
                      <path
                        d={`M ${fromX} ${fromY} C ${controlX1} ${fromY} ${adjustedControlX2} ${adjustedToY} ${adjustedToX} ${adjustedToY}`}
                        stroke="white"
                        strokeWidth={parseInt(strokeWidth) + 2}
                        fill="none"
                        className="transition-all duration-200"
                        strokeLinecap="round"
                      />

                      {/* Main connection line ending at arrow base */}
                      <path
                        d={`M ${fromX} ${fromY} C ${controlX1} ${fromY} ${adjustedControlX2} ${adjustedToY} ${adjustedToX} ${adjustedToY}`}
                        stroke={strokeColor}
                        strokeWidth={strokeWidth}
                        fill="none"
                        className="transition-all duration-200"
                        strokeLinecap="round"
                      />

                      {/* Custom rotated arrow */}
                      <polygon
                        points={`${arrowTipX},${arrowTipY} ${baseX1},${baseY1} ${baseX2},${baseY2}`}
                        fill={strokeColor}
                        className="transition-all duration-200"
                      />


                    </g>
                  )
                })}

              </svg>
              </div> {/* Close canvas content wrapper */}

              {/* Connection Preview - Simple Visual Indicator */}
              {isDraggingConnection && connectingFrom && (
                <div className="absolute top-4 left-1/2 transform -translate-x-1/2 bg-green-500 text-white px-4 py-2 rounded-lg shadow-lg z-50">
                  <div className="text-sm font-medium">Connecting from block...</div>
                  <div className="text-xs">Click another block to connect</div>
                </div>
              )}

              {/* Floating Action Panel */}
              {selectedWorkflow && selectedWorkflow.nodes.length > 0 && (() => {
                const validation = validateWorkflow(selectedWorkflow)
                const workflowType = getWorkflowType(selectedWorkflow)
                const triggerCount = selectedWorkflow.nodes.filter(node => isTriggerNode(node.type)).length
                const actionCount = selectedWorkflow.nodes.filter(node => !isTriggerNode(node.type)).length

                return (
                  <div className="absolute bottom-6 right-6 bg-white rounded-lg shadow-lg border border-gray-200 p-4 backdrop-blur-sm">
                    <div className="text-sm font-medium text-gray-700 mb-2">Workflow Stats</div>
                    <div className="space-y-2 text-xs text-gray-600">
                      <div className="flex justify-between">
                        <span>Triggers:</span>
                        <span className="font-medium text-green-600">{triggerCount}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Actions:</span>
                        <span className="font-medium text-blue-600">{actionCount}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Connections:</span>
                        <span className="font-medium">{selectedWorkflow.connections.length}</span>
                      </div>
                      <div className="flex justify-between">
                        <span>Type:</span>
                        <span className={`font-medium capitalize ${
                          workflowType === 'triggered' ? 'text-green-600' : 'text-blue-600'
                        }`}>
                          {workflowType}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span>Status:</span>
                        <span className={`font-medium ${
                          validation.valid ? 'text-green-600' : 'text-red-600'
                        }`}>
                          {validation.valid ? 'Valid' : 'Invalid'}
                        </span>
                      </div>
                    </div>
                    {validation.message && (
                      <div className="mt-3 pt-3 border-t border-gray-200">
                        <div className={`text-xs font-medium ${
                          validation.valid ? 'text-green-600' : 'text-red-600'
                        }`}>
                          {validation.message}
                        </div>
                      </div>
                    )}
                  </div>
                )
              })()}

              {/* Empty State */}
              {selectedWorkflow.nodes.length === 0 && (
                <div className="absolute inset-0 flex items-center justify-center">
                  <div className="text-center max-w-md">
                    <div className="w-20 h-20 bg-gradient-to-br from-blue-100 to-blue-200 rounded-full flex items-center justify-center mx-auto mb-6">
                      <GitBranch className="w-10 h-10 text-blue-600" />
                    </div>
                    <h3 className="text-xl font-semibold mb-3 text-gray-800">Build Your First Workflow</h3>
                    <p className="text-gray-600 mb-6 leading-relaxed">
                      Create powerful automation by dragging integration blocks from the sidebar to this canvas.
                      Connect them together to define your workflow logic.
                    </p>
                    <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-sm text-blue-800">
                      <div className="font-medium mb-2">💡 Pro Tips:</div>
                      <ul className="text-left space-y-1">
                        <li>• Drag blocks from the left sidebar</li>
                        <li>• Click "Connect" to link blocks together</li>
                        <li>• Click any block to configure it</li>
                        <li>• Drag on the canvas to move around</li>
                      </ul>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="flex items-center justify-center h-full">
              <div className="text-center">
                <div className="w-16 h-16 bg-gray-200 rounded-full flex items-center justify-center mx-auto mb-4">
                  <GitBranch className="w-8 h-8 text-gray-500" />
                </div>
                <h3 className="text-lg font-medium mb-2">No Workflow Selected</h3>
                <p className="text-gray-600">Select a workflow from the sidebar or create a new one</p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Right Properties Panel */}
      {selectedNode && (
        <div className="w-80 bg-white border-l border-gray-200 p-6">
          <div className="flex items-center justify-between mb-6">
            <h3 className="text-lg font-semibold">Properties</h3>
            <button
              onClick={() => setSelectedNode(null)}
              className="p-1 text-gray-500 hover:text-gray-700 transition-colors"
            >
              ×
            </button>
          </div>

          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-2">Name</label>
              <input
                type="text"
                value={selectedNode.data.name}
                onChange={(e) => {
                  const updatedNode = { ...selectedNode, data: { ...selectedNode.data, name: e.target.value } }
                  setSelectedNode(updatedNode)
                  setSelectedWorkflow((prev) => ({
                    ...prev,
                    nodes: prev.nodes.map((n) => (n.id === selectedNode.id ? updatedNode : n)),
                  }))
                }}
                className="w-full p-2 bg-white border border-gray-300 rounded-lg text-sm"
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-2">Type</label>
              <div className="p-2 bg-gray-100 rounded-lg text-sm capitalize">{selectedNode.type}</div>
            </div>

            {/* Dynamic Configuration based on Integration Type */}
            {renderIntegrationConfiguration(selectedNode)}

            <button
              onClick={() => deleteNode(selectedNode.id)}
              className="w-full p-2 bg-red-600 text-white rounded-lg hover:bg-red-700 transition-colors"
            >
              Delete Block
            </button>
          </div>
        </div>
      )}
    </div>
  )
}