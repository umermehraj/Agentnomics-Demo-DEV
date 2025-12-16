#!/usr/bin/env python3
"""
Log Chart Rendering Issue Diagnostic

Logs the chart format mismatch issue that was discovered:
- Backend returns columns+data format
- Frontend (ECharts) expects xAxis+yAxis+series format
- This causes silent rendering failure
"""

from datetime import datetime
import json

ERROR_LOG_FILE = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/sqlgeneration_errors.txt"

diagnostic_content = """
ISSUE 4: CHART RENDERING FAILURE - Format Mismatch Between Backend and Frontend
================================================================================
DATE: 2025-11-30
SEVERITY: High - Users experience silent failures (no error message, no chart display)

SYMPTOM:
--------
- User uploads CSV files and creates agents with autoDashboard=true
- Tiles are created and execute successfully (HTTP 200)
- API returns valid JSON response with chart data
- BUT: Nothing displays on the dashboard UI (no error, no chart, blank space)

ROOT CAUSE: DATA FORMAT MISMATCH
--------------------------------
The backend API returns chart data in THIS format:
{
  "chart": {
    "option": {
      "columns": ["average_qty_espresso_shots"],
      "data": [{"average_qty_espresso_shots": "2.0000000000000000"}],
      "title": {"text": "Average Quantity..."}
    }
  }
}

But ECharts (the frontend charting library) EXPECTS this format:
{
  "xAxis": { "type": "category", "data": [...] },
  "yAxis": { "type": "value" },
  "series": [{ "type": "bar", "data": [...] }],
  "title": { "text": "..." },
  "tooltip": {...},
  "legend": {...}
}

These formats are INCOMPATIBLE. The frontend silently ignores the malformed option.

AFFECTED COMPONENTS:
--------------------
Backend (backend/server.py):
  - Line ~1230-1271: Tile execution endpoint (/api/dashboard/tiles/{uuid}/execute)
  - Current code wraps raw query results in chart object without transformation
  - Returns { "chart": { "option": { "columns": [...], "data": [...] } } }

Frontend (frontend/src/components/DashTiles.js):
  - Line ~508-514: V3 tile handling code
  - Receives columns+data format but passes directly to ECharts
  - ECharts renderer rejects it silently (no error thrown)

ECharts Renderer (frontend/src/components/EChartRenderer.js):
  - Line ~19: Passes option to ReactECharts component
  - No validation of option structure
  - ReactECharts silently fails if option format is wrong

IMPACT:
-------
- All V3 tiles with chart type show blank/no visualization
- User sees "Nothing shows up" but no error message
- Data IS being returned by API (confirmed in network tab)
- Only rendering fails silently

EXAMPLE FAILURES:
-----------------
1. Average Quantity tiles: return data but don't display
2. Any aggregation (SUM, AVG, COUNT) tiles: data returned, nothing shown
3. All chart-type tiles fail with this format mismatch

SOLUTION APPROACHES:
--------------------

APPROACH 1 (Backend - RECOMMENDED):
  Transform query results into proper ECharts format BEFORE returning
  - Backend gets raw data: [{"col1": val1, "col2": val2}, ...]
  - Transform into: { "xAxis": {...}, "yAxis": {...}, "series": [...] }
  - Include proper chart configuration (title, tooltip, legend, etc.)
  - Return properly formatted ECharts option object

  Code location: backend/server.py, tile execution endpoint
  Benefits: One-time fix, frontend doesn't need changes

APPROACH 2 (Frontend):
  Add transformation layer in DashTiles.js to convert columns+data → ECharts format
  - Check if option has columns+data format
  - Transform to proper ECharts structure
  - Pass to ECharts renderer

  Code location: frontend/src/components/DashTiles.js, runQuery function
  Benefits: Frontend-only change, no backend dependency
  Downside: Duplicates logic, harder to maintain

APPROACH 3 (Both):
  Add format detection + transformation on both sides
  - Backend returns properly formatted data
  - Frontend validates format and applies fallback transformation if needed
  - Best resilience but more complex

FRONTEND LOGGING ADDED:
-----------------------
Enhanced DashTiles.js with diagnostic logging that:
1. Logs received chart structure to console
2. Detects columns+data format (format mismatch)
3. Displays user-friendly error message
4. Stores error details in window.__lastChartFormatError for debugging

User can now see error in browser console:
  ⚠️ FORMAT MISMATCH DETECTED:
     Backend returned: { columns, data, title } format
     ECharts expects: { xAxis, yAxis, series, ... } format
     This format cannot be rendered by ECharts directly!

NEXT STEPS:
-----------
1. Decide on solution approach (backend vs frontend transformation)
2. Implement data transformation logic
3. Test with various chart types (bar, line, pie, etc.)
4. Verify proper ECharts configuration (legend, tooltip, colors, etc.)
5. Remove format mismatch error once transformation is working

EXAMPLE: BACKEND TRANSFORMATION
--------------------------------
# Current code (broken):
chart_data = [
    {"menu_item": "Espresso", "qty": 10},
    {"menu_item": "Latte", "qty": 15}
]
return {"chart": {"option": {"columns": [...], "data": chart_data}}}

# Should be (fixed):
return {
    "chart": {
        "option": {
            "xAxis": {"type": "category", "data": ["Espresso", "Latte"]},
            "yAxis": {"type": "value"},
            "series": [{"type": "bar", "data": [10, 15]}],
            "title": {"text": "Quantity by Item"},
            "tooltip": {"trigger": "axis"},
            "legend": {"data": ["Quantity"]}
        }
    }
}

DATABASE/CODE REFERENCES:
-------------------------
File: backend/server.py
Line range: ~1230-1271 (tile execution endpoint)

File: frontend/src/components/DashTiles.js
Line range: ~508-514 (V3 tile handling), ~667 (chart renderer call)

File: frontend/src/components/EChartRenderer.js
Line range: ~19 (ReactECharts component)

RELATED ERRORS:
---------------
This is distinct from:
- SQL GENERATION ERRORS (queries with special chars, type casting issues)
- HIERARCHICAL RESOLUTION ERRORS (agent table access issues) - FIXED
- DATA FORMAT ERRORS (numeric fields stored as VARCHAR with units)

This is purely a RENDERING ISSUE - data is correct, format is wrong.

TESTING INSTRUCTIONS:
---------------------
1. Create multi-file agent with CSV files
2. Click "Refresh" on a chart tile
3. Open browser Developer Tools (F12)
4. Look for console messages:
   - "🎯 V3 Chart Response Received:" - shows what was returned
   - "⚠️ FORMAT MISMATCH DETECTED:" - shows the problem
5. Check Network tab to confirm HTTP 200 and valid JSON response
6. Confirm error message appears in tile UI
7. Check window.__lastChartFormatError in console for full diagnostic data
"""

def log_diagnostic():
    """Append diagnostic info to error log file"""
    try:
        with open(ERROR_LOG_FILE, 'a') as f:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"\n\n{'='*80}\n")
            f.write(diagnostic_content)
            f.write(f"\n{'='*80}\n")
            f.write(f"[{timestamp}] FRONTEND LOGGING ADDED\n")
            f.write("- Enhanced DashTiles.js with chart format validation\n")
            f.write("- Added console logging for format mismatch detection\n")
            f.write("- Error details stored in window.__lastChartFormatError\n")
            f.write(f"{'='*80}\n")

        print("✅ Chart rendering issue logged to error file")
        print(f"   Location: {ERROR_LOG_FILE}")
        return True
    except Exception as e:
        print(f"❌ Failed to log: {e}")
        return False

if __name__ == "__main__":
    log_diagnostic()
