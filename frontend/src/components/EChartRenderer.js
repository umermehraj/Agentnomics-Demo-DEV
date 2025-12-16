import React from "react";
import ReactECharts from "echarts-for-react";

export default function EChartRenderer({ option, title = "" }) {
  if (!option || typeof option !== "object") {
    console.warn("EChartRenderer received invalid option:", option);
    return (
      <div className="p-4 text-red-600 bg-red-100 border border-red-300 rounded">
        ⚠️ Invalid chart configuration
      </div>
    );
  }

  const { title: _ignored, ...cleanOption } = option;

  return (
    <div className="w-full max-w-5xl p-4 bg-white border rounded shadow">
      {title && <h3 className="text-base font-semibold mb-3">{title}</h3>}
      <ReactECharts
        option={cleanOption}
        style={{ height: 400, width: "100%" }}
        notMerge
        lazyUpdate
        theme="light"
      />
    </div>
  );
}
