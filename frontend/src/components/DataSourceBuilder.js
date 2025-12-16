import React, { useState, useEffect } from "react";
import { Upload, ChevronRight, ChevronLeft, CheckCircle, AlertCircle, Loader, X } from "lucide-react";
import { API_BASE_URL } from "../config/api";

export default function DataSourceBuilder({ onClose }) {
  const [step, setStep] = useState(1);
  const [extensions, setExtensions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [state, setState] = useState({
    selectedExtension: null,
    dataSourceName: "",
    datasetName: "",
    csvFile: null,
    csvPreview: "",
  });

  const totalSteps = 4;

  const handleClose = () => {
    if (onClose) {
      onClose();
    }
  };

  useEffect(() => {
    // Fetch available extensions on mount
    fetchExtensions();
  }, []);

  const fetchExtensions = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/extensions`);
      const data = await response.json();
      setExtensions(data);
      setError("");
    } catch (err) {
      setError(`Failed to load extensions: ${err.message}`);
      console.error(err);
    }
  };

  const next = () => setStep((s) => Math.min(totalSteps, s + 1));
  const back = () => setStep((s) => Math.max(1, s - 1));

  /* ----------- Step 1: Select Extension ----------- */
  const handleSelectExtension = (ext) => {
    setState((prev) => ({
      ...prev,
      selectedExtension: ext,
    }));
  };

  /* ----------- Step 2: Configure DataSource ----------- */
  const handleDataSourceNameChange = (e) => {
    setState((prev) => ({
      ...prev,
      dataSourceName: e.target.value,
    }));
  };

  const handleDatasetNameChange = (e) => {
    setState((prev) => ({
      ...prev,
      datasetName: e.target.value,
    }));
  };

  const handleFileUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setState((prev) => ({
      ...prev,
      csvFile: file,
    }));

    // Read file for preview
    const reader = new FileReader();
    reader.onload = (event) => {
      const content = event.target.result;
      const lines = content.split("\n").slice(0, 5);
      setState((prev) => ({
        ...prev,
        csvPreview: lines.join("\n"),
      }));
    };
    reader.readAsText(file);
  };

  /* ----------- Step 3: Create DataSource & Ingest ----------- */
  const handleFinish = async () => {
    // Validation
    if (!state.selectedExtension) {
      setError("Please select an extension type");
      return;
    }
    if (!state.dataSourceName.trim()) {
      setError("Please provide a DataSource name");
      return;
    }
    if (!state.datasetName.trim()) {
      setError("Please provide a dataset name");
      return;
    }
    if (!state.csvFile && state.selectedExtension.extension_type === "csv") {
      setError("Please upload a CSV file");
      return;
    }

    try {
      setLoading(true);
      setError("");

      // Step 1: Read CSV file
      const fileContent = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (e) => resolve(e.target.result);
        reader.onerror = reject;
        reader.readAsText(state.csvFile);
      });

      // Step 2: Create DataSource
      const createDataSourceResponse = await fetch(`${API_BASE_URL}/api/data-sources`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          extension_type: state.selectedExtension.extension_type,
          display_name: state.dataSourceName,
          config: {
            csv_bytes: fileContent,
            original_filename: state.csvFile.name,
          },
        }),
      });

      if (!createDataSourceResponse.ok) {
        const errorData = await createDataSourceResponse.json();
        throw new Error(errorData.error || "Failed to create DataSource");
      }

      const dataSourceData = await createDataSourceResponse.json();
      if (!dataSourceData.success) {
        throw new Error(`DataSource creation failed: ${dataSourceData.error}`);
      }

      console.log("✓ DataSource created:", dataSourceData);

      // Step 3: Ingest from DataSource
      const ingestResponse = await fetch(
        `${API_BASE_URL}/api/data-sources/${dataSourceData.id}/ingest`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            dataset_name: state.datasetName,
            parent_agent_id: null,
          }),
        }
      );

      if (!ingestResponse.ok) {
        const errorData = await ingestResponse.json();
        throw new Error(errorData.error || "Failed to ingest data");
      }

      const ingestData = await ingestResponse.json();
      if (!ingestData.success) {
        throw new Error(`Ingestion failed: ${ingestData.error}`);
      }

      console.log("✓ Ingestion complete:", ingestData);

      // Success
      setStep(4);
      setLoading(false);
    } catch (err) {
      setError(`${err.message}`);
      setLoading(false);
    }
  };

  const renderStep1 = () => (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold">Select Data Source Type</h3>
      <p className="text-gray-600 text-sm">Choose which type of data source to create</p>

      {extensions.length === 0 ? (
        <div className="text-center py-8">
          <Loader className="w-8 h-8 animate-spin mx-auto mb-2 text-gray-400" />
          <p className="text-gray-500">Loading available extensions...</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {extensions.map((ext) => (
            <button
              key={ext.extension_type}
              onClick={() => handleSelectExtension(ext)}
              className={`p-4 border-2 rounded-lg transition text-left ${
                state.selectedExtension?.extension_type === ext.extension_type
                  ? "border-blue-500 bg-blue-50"
                  : "border-gray-200 bg-white hover:border-blue-300"
              }`}
            >
              <div className="flex items-start gap-3">
                <div className="text-2xl">{ext.icon === "FileUp" ? "📁" : "🗄️"}</div>
                <div className="flex-1">
                  <div className="font-semibold text-gray-900">{ext.display_name}</div>
                  <div className="text-xs text-gray-600">{ext.description}</div>
                  {state.selectedExtension?.extension_type === ext.extension_type && (
                    <div className="mt-2 flex items-center gap-1 text-blue-600 text-xs font-medium">
                      <CheckCircle className="w-3 h-3" />
                      Selected
                    </div>
                  )}
                </div>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );

  const renderStep2 = () => (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold">Configure Data Source</h3>

      {/* DataSource Name */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Data Source Name
        </label>
        <input
          type="text"
          placeholder="e.g., Q4 Sales Data"
          value={state.dataSourceName}
          onChange={handleDataSourceNameChange}
          className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        />
        <p className="mt-1 text-xs text-gray-500">Display name for this data source</p>
      </div>

      {/* Dataset Name */}
      <div>
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Dataset Name
        </label>
        <input
          type="text"
          placeholder="e.g., Q4_Sales"
          value={state.datasetName}
          onChange={handleDatasetNameChange}
          className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        />
        <p className="mt-1 text-xs text-gray-500">Name for the created dataset/report</p>
      </div>

      {/* CSV Upload (for CSV extension) */}
      {state.selectedExtension?.extension_type === "csv" && (
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">
            Upload CSV File
          </label>
          <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-blue-400 transition cursor-pointer">
            <input
              type="file"
              accept=".csv"
              onChange={handleFileUpload}
              className="hidden"
              id="csv-upload"
            />
            <label htmlFor="csv-upload" className="cursor-pointer flex flex-col items-center">
              <Upload className="w-8 h-8 text-gray-400 mb-2" />
              <span className="text-sm font-medium text-gray-700">
                {state.csvFile ? state.csvFile.name : "Click to upload CSV"}
              </span>
              <span className="text-xs text-gray-500">or drag and drop</span>
            </label>
          </div>
        </div>
      )}

      {/* CSV Preview */}
      {state.csvPreview && (
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-2">
            Preview (first 5 rows)
          </label>
          <pre className="bg-gray-50 border border-gray-300 rounded-lg p-3 text-xs overflow-x-auto max-h-32">
            {state.csvPreview}
          </pre>
        </div>
      )}
    </div>
  );

  const renderStep3 = () => (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold">Review & Ingest</h3>

      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 space-y-3">
        <div>
          <div className="text-xs text-gray-600">Extension Type</div>
          <div className="font-semibold text-gray-900">{state.selectedExtension?.display_name}</div>
        </div>
        <div>
          <div className="text-xs text-gray-600">Data Source Name</div>
          <div className="font-semibold text-gray-900">{state.dataSourceName}</div>
        </div>
        <div>
          <div className="text-xs text-gray-600">Dataset Name</div>
          <div className="font-semibold text-gray-900">{state.datasetName}</div>
        </div>
        {state.csvFile && (
          <div>
            <div className="text-xs text-gray-600">File</div>
            <div className="font-semibold text-gray-900">{state.csvFile.name}</div>
          </div>
        )}
      </div>

      <p className="text-sm text-gray-600">
        This will create a DataSource, ingest your CSV file, create a database table, and generate
        an Agent with associated CAQs and dashboards.
      </p>
    </div>
  );

  const renderStep4 = () => (
    <div className="space-y-4 text-center">
      <div className="flex justify-center mb-4">
        <CheckCircle className="w-16 h-16 text-green-500" />
      </div>
      <h3 className="text-2xl font-bold text-gray-900">Success!</h3>
      <p className="text-gray-600">
        Your data source has been created and ingested successfully. The dataset is now available
        in your agent system.
      </p>
      <div className="flex gap-3 justify-center mt-4">
        <button
          onClick={handleClose}
          className="px-4 py-2 bg-gray-200 text-gray-800 rounded-lg hover:bg-gray-300 transition"
        >
          Close
        </button>
        <button
          onClick={() => window.location.href = "/"}
          className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition"
        >
          Go to Dashboard
        </button>
      </div>
    </div>
  );

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50">
      <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4 flex items-start justify-between">
          <div>
            <h2 className="text-xl font-bold text-gray-900">Create Data Source (Phase 3)</h2>
            <p className="text-sm text-gray-600">
              Step {step} of {totalSteps}
            </p>
          </div>
          {step !== 4 && (
            <button
              onClick={handleClose}
              className="p-1 hover:bg-gray-100 rounded-lg transition"
              aria-label="Close"
            >
              <X className="w-5 h-5 text-gray-600" />
            </button>
          )}
        </div>

        {/* Progress Bar */}
        <div className="px-6 py-3 bg-gray-50 border-b border-gray-200">
          <div className="flex gap-2">
            {Array.from({ length: totalSteps }).map((_, i) => (
              <div
                key={i}
                className={`h-2 flex-1 rounded-full transition ${
                  i < step ? "bg-blue-600" : "bg-gray-200"
                }`}
              />
            ))}
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="mx-6 mt-4 p-3 bg-red-50 border border-red-200 rounded-lg flex gap-3">
            <AlertCircle className="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" />
            <div className="text-sm text-red-700">{error}</div>
          </div>
        )}

        {/* Content */}
        <div className="px-6 py-6 min-h-96">
          {step === 1 && renderStep1()}
          {step === 2 && renderStep2()}
          {step === 3 && renderStep3()}
          {step === 4 && renderStep4()}
        </div>

        {/* Footer Buttons */}
        {step !== 4 && (
          <div className="border-t border-gray-200 px-6 py-4 flex justify-between gap-3">
            <button
              onClick={back}
              disabled={step === 1 || loading}
              className="px-4 py-2 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition"
            >
              <ChevronLeft className="w-4 h-4 inline mr-1" />
              Back
            </button>

            {step < 3 ? (
              <button
                onClick={next}
                disabled={
                  (step === 1 && !state.selectedExtension) ||
                  (step === 2 && (!state.dataSourceName || !state.datasetName)) ||
                  loading
                }
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition"
              >
                Next
                <ChevronRight className="w-4 h-4 inline ml-1" />
              </button>
            ) : (
              <button
                onClick={handleFinish}
                disabled={loading}
                className="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed transition flex items-center gap-2"
              >
                {loading && <Loader className="w-4 h-4 animate-spin" />}
                {loading ? "Creating & Ingesting..." : "Finish"}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
