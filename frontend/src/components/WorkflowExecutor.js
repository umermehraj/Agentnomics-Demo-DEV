"use client"

import { useState, useEffect } from "react"
import { ArrowLeft, Play, Clock, AlertTriangle, CheckCircle, XCircle } from "lucide-react"
import { buildApiUrl } from "../config/api"

export default function WorkflowExecutor({ workflow, onBack, onExecute }) {
  const [parameters, setParameters] = useState({})
  const [executing, setExecuting] = useState(false)
  const [executionResult, setExecutionResult] = useState(null)
  const [error, setError] = useState(null)

  // Initialize parameters with default values from schema
  useEffect(() => {
    if (workflow?.schema_definition?.input_fields) {
      const initialParams = {}
      workflow.schema_definition.input_fields.forEach(field => {
        if (field.default_value !== undefined) {
          initialParams[field.field_name] = field.default_value
        } else {
          initialParams[field.field_name] = field.field_type === 'boolean' ? false : ''
        }
      })
      setParameters(initialParams)
    }
  }, [workflow])

  const handleParameterChange = (fieldName, value) => {
    setParameters(prev => ({
      ...prev,
      [fieldName]: value
    }))
  }

  const handleExecute = async () => {
    try {
      setExecuting(true)
      setError(null)
      const result = await onExecute(workflow.id, parameters)
      setExecutionResult(result)
    } catch (err) {
      setError(err.message)
    } finally {
      setExecuting(false)
    }
  }

  const renderFieldInput = (field) => {
    const value = parameters[field.field_name] || ''

    switch (field.field_type) {
      case 'boolean':
        return (
          <div className="flex items-center">
            <input
              type="checkbox"
              checked={parameters[field.field_name] || false}
              onChange={(e) => handleParameterChange(field.field_name, e.target.checked)}
              className="h-4 w-4 text-blue-600 border-gray-300 rounded focus:ring-blue-500"
            />
            <label className="ml-2 text-sm text-gray-700">{field.label}</label>
          </div>
        )

      case 'dropdown':
        return (
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <select
              value={value}
              onChange={(e) => handleParameterChange(field.field_name, e.target.value)}
              required={field.required}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">Select {field.label}</option>
              {field.options?.map(option => (
                <option key={option} value={option}>{option}</option>
              ))}
            </select>
          </div>
        )

      case 'textarea':
        return (
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <textarea
              value={value}
              onChange={(e) => handleParameterChange(field.field_name, e.target.value)}
              required={field.required}
              rows={4}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              placeholder={field.placeholder}
            />
          </div>
        )

      default: // text, email, number, etc.
        return (
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              {field.label}
              {field.required && <span className="text-red-500 ml-1">*</span>}
            </label>
            <input
              type={field.field_type === 'email' ? 'email' : field.field_type === 'number' ? 'number' : 'text'}
              value={value}
              onChange={(e) => handleParameterChange(field.field_name, e.target.value)}
              required={field.required}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              placeholder={field.placeholder}
            />
          </div>
        )
    }
  }

  const getStatusIcon = (status) => {
    switch (status) {
      case 'completed':
        return <CheckCircle className="w-5 h-5 text-green-600" />
      case 'failed':
        return <XCircle className="w-5 h-5 text-red-600" />
      case 'running':
        return <Clock className="w-5 h-5 text-blue-600 animate-spin" />
      default:
        return <AlertTriangle className="w-5 h-5 text-yellow-600" />
    }
  }

  if (!workflow) {
    return <div>No workflow selected</div>
  }

  return (
    <div className="min-h-screen bg-white">
      {/* Header */}
      <div className="border-b border-gray-200">
        <div className="px-6 py-4">
          <div className="flex items-center gap-4">
            <button
              onClick={onBack}
              className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-2xl font-semibold">Execute Workflow</h1>
              <p className="text-gray-600">{workflow.name}</p>
            </div>
          </div>
        </div>
      </div>

      <div className="p-6">
        <div className="max-w-2xl mx-auto">
          {/* Workflow Description */}
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-6">
            <h2 className="font-medium text-blue-900 mb-2">Workflow Description</h2>
            <p className="text-blue-800">{workflow.description}</p>
          </div>

          {/* Parameters Form */}
          <div className="bg-white border border-gray-200 rounded-lg p-6 mb-6">
            <h2 className="text-lg font-semibold mb-4">Parameters</h2>

            {workflow.schema_definition?.input_fields?.length > 0 ? (
              <div className="space-y-4">
                {workflow.schema_definition.input_fields.map(field => (
                  <div key={field.field_name}>
                    {renderFieldInput(field)}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-gray-500">No parameters required for this workflow.</p>
            )}
          </div>

          {/* Execute Button */}
          <div className="flex justify-end mb-6">
            <button
              onClick={handleExecute}
              disabled={executing}
              className="px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
            >
              {executing ? (
                <>
                  <Clock className="w-4 h-4 animate-spin" />
                  Executing...
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  Execute Workflow
                </>
              )}
            </button>
          </div>

          {/* Error Display */}
          {error && (
            <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-6">
              <div className="flex items-center gap-2">
                <XCircle className="w-5 h-5 text-red-600" />
                <h3 className="font-medium text-red-900">Execution Error</h3>
              </div>
              <p className="text-red-800 mt-2">{error}</p>
            </div>
          )}

          {/* Execution Result */}
          {executionResult && (
            <div className="bg-white border border-gray-200 rounded-lg p-6">
              <div className="flex items-center gap-2 mb-4">
                {getStatusIcon(executionResult.status)}
                <h3 className="text-lg font-semibold">Execution Result</h3>
              </div>

              <div className="space-y-4">
                <div>
                  <span className="font-medium">Status: </span>
                  <span className={`px-2 py-1 rounded-full text-xs ${
                    executionResult.status === 'completed'
                      ? 'bg-green-100 text-green-800'
                      : executionResult.status === 'failed'
                        ? 'bg-red-100 text-red-800'
                        : 'bg-blue-100 text-blue-800'
                  }`}>
                    {executionResult.status}
                  </span>
                </div>

                {executionResult.execution_id && (
                  <div>
                    <span className="font-medium">Execution ID: </span>
                    <span className="font-mono text-sm">{executionResult.execution_id}</span>
                  </div>
                )}

                {executionResult.message && (
                  <div>
                    <span className="font-medium">Message: </span>
                    <span>{executionResult.message}</span>
                  </div>
                )}

                {executionResult.data && (
                  <div>
                    <span className="font-medium">Result Data: </span>
                    <pre className="mt-2 bg-gray-100 p-3 rounded-lg text-sm overflow-auto">
                      {JSON.stringify(executionResult.data, null, 2)}
                    </pre>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}