// src/components/TileDetailModal.js
import { X } from "lucide-react";
import EChartRenderer from "./EChartRenderer";

export default function TileDetailModal({
  open,
  onClose,
  title,
  text,
  table,
  chartOption,   // NEW
  chartTitle,    // optional
}) {
  if (!open) return null;

  const cols = table && table.length ? Object.keys(table[0]) : [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      role="dialog"
      aria-modal="true"
      aria-label={`${title} details`}
      onClick={onClose}
    >
      <div
        className="bg-white dark:bg-zinc-900 rounded-2xl shadow-2xl w-[95vw] max-w-5xl max-h-[85vh] overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-zinc-200 dark:border-zinc-800">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button
            onClick={onClose}
            className="p-2 rounded-lg hover:bg-zinc-100 dark:hover:bg-zinc-800"
            aria-label="Close details"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-5 overflow-y-auto max-h-[calc(85vh-4rem)]">
          {/* NEW: Chart (same as tile) */}
          {chartOption && (
            <div className="h-80 md:h-96 border border-zinc-200 dark:border-zinc-800 rounded-xl overflow-hidden">
              <EChartRenderer option={chartOption} title={chartTitle || ""} />
            </div>
          )}

          {/* Text / narrative */}
          {text && (
            <div className="prose dark:prose-invert max-w-none whitespace-pre-wrap">
              {text}
            </div>
          )}

          {/* Table (optional) */}
          {table && table.length > 0 && (
            <div className="border border-zinc-200 dark:border-zinc-800 rounded-xl overflow-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-zinc-50 dark:bg-zinc-900 sticky top-0 z-10">
                  <tr>
                    {cols.map((c) => (
                      <th key={c} className="px-3 py-2 font-medium border-b border-zinc-200 dark:border-zinc-800">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                  {table.map((row, i) => (
                    <tr key={i} className="hover:bg-zinc-50/60 dark:hover:bg-zinc-800/40">
                      {cols.map((c) => (
                        <td key={c} className="px-3 py-2 align-top">
                          {String(row[c] ?? "")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!text && (!table || table.length === 0) && !chartOption && (
            <div className="text-sm text-zinc-500">No additional details for this tile.</div>
          )}
        </div>
      </div>
    </div>
  );
}
