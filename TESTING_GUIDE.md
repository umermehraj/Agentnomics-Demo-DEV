# Testing Guide - Agent-Centric Workflows

## 🎯 What You Can Test Now

### ✅ Working Features (Ready to test!)

#### 1. **Build Workflow Button on Agent Page**
**Location:** When viewing any agent

**Steps to test:**
1. Open http://localhost:3000
2. Click on any agent in the sidebar (e.g., "Procurement Manager")
3. You should see the agent page with dashboard tiles
4. **Look for the "Build Workflow" button** in the top context bar (next to "Agent: [Name]")
5. Click the button

**Expected Result:**
- Alert: "✅ Workflow created! Switching to workflow builder..."
- Browser console shows: `✅ Created workflow for [Agent Name]:`
- You'll be taken to the Workflows view
- New workflow is created with prepopulated agent block

**To verify in backend:**
```bash
curl -s http://localhost:5001/api/workflows | jq '.[-1] | {name, agent_label, has_agent_block: (.schema_definition.visual_layout.nodes[0].type == "agent")}'
```

---

#### 2. **Backend API Endpoints**
All 4 agent-specific endpoints are working!

**Test GET workflows for agent:**
```bash
curl http://localhost:5001/api/workflows/agents/34/workflows | jq '.'
```

**Test GET documents for agent:**
```bash
curl http://localhost:5001/api/workflows/agents/34/documents | jq '{agent: .agent.label, doc_count: (.documents | length)}'
```

**Test GET dashboard tiles:**
```bash
curl http://localhost:5001/api/workflows/agents/34/dashboard-tiles | jq 'length'
```

**Test CREATE workflow:**
```bash
curl -X POST http://localhost:5001/api/workflows/agents/34/workflows \
  -H "Content-Type: application/json" \
  -d '{"name": "Test Workflow", "description": "Testing"}' \
  | jq '{name: .workflow.name, agent_id: .workflow.agent_id, has_agent_block: (.workflow.schema_definition.visual_layout.nodes[0].type == "agent")}'
```

---

#### 3. **Workflow Builder - New Block Types**
**Location:** Workflows page > Actions tab

**Steps to test:**
1. Navigate to Workflows (click "Workflows" in sidebar)
2. Open any workflow or create new one
3. Click "Actions" tab in the left sidebar
4. **Look for 3 new block types at the top:**
   - 🤖 **Agent** (green/emerald) - "Query your agent's knowledge base"
   - 📊 **Dashboard Query** (indigo) - "Execute a dashboard tile query"
   - 🧠 **LLM Processing** (purple) - "Transform data with AI"

**Expected Result:**
- New blocks appear with distinct colors
- They can be dragged onto the canvas
- They show appropriate icons (Bot, BarChart, Brain)

---

#### 4. **Agent Context Loading** (Partial)
**Location:** Workflow Builder when opened from agent button

**Steps to test:**
1. From an agent page, click "Build Workflow"
2. Open browser console (F12)
3. Look for logs:

**Expected Console Output:**
```
Loading agent context for agent: 34
✅ Loaded agent documents: 1
✅ Loaded dashboard tiles: 0
```

**Current Status:**
- ✅ Agent context loads correctly
- ✅ Documents fetched from API
- ✅ Dashboard tiles fetched from API
- ⏳ Agent tab in sidebar (partially implemented)
- ⏳ Dashboard tiles not yet draggable

---

## 🚧 Features In Progress (Not Yet Testable)

### ⏳ Agent-Specific Sidebar in Workflow Builder
**Status:** Partially implemented

**What's missing:**
- Agent tab button in workflow builder sidebar
- Display of dashboard tiles as draggable blocks
- LLM block in sidebar

**ETA:** Next 2-3 hours of work

---

### ⏳ Properties Panels for New Blocks
**Status:** Not yet implemented

**What's needed:**
- Click on Agent block → show documents, retrieval config
- Click on Dashboard Query → show variables, query text
- Click on LLM block → editable prompt field

**ETA:** 3-4 hours of work

---

### ⏳ Block Execution (Backend)
**Status:** Not yet implemented

**What's needed:**
- `execute_agent_block()` in engine.py
- `execute_dashboard_query_block()` in engine.py
- `execute_llm_block()` in engine.py

**ETA:** 3-4 hours of work

---

## 🎬 Quick Demo Script

### **Demo: End-to-End Workflow Creation**

1. **Start:** Open http://localhost:3000

2. **Select Agent:**
   - Click "Procurement Manager" in sidebar
   - See the agent dashboard with tiles

3. **Create Workflow:**
   - Click "Build Workflow" button (top bar)
   - Watch alert confirm creation
   - Switch to Workflows view

4. **View Workflow Builder:**
   - Click on the newly created workflow
   - See the canvas with prepopulated agent block (if visual layout is working)
   - Explore Actions tab to see new block types

5. **Check Console:**
   - Open browser console (F12)
   - Look for agent context loading logs
   - Verify documents and tiles were fetched

---

## 📊 Current Completion Status

| Phase | Feature | Status | Testable? |
|-------|---------|--------|-----------|
| **Phase 1** | Database Schema | ✅ 100% | ✅ Yes (via API) |
| **Phase 2** | Backend API | ✅ 100% | ✅ Yes (curl commands) |
| **Phase 3** | Frontend Block Types | ✅ 50% | ✅ Yes (visible in Actions) |
| **Phase 4** | Agent Page Button | ✅ 100% | ✅ Yes (click to test) |
| **Phase 4** | Agent Sidebar in Builder | ⏳ 25% | ❌ Not yet |
| **Phase 3** | Properties Panels | ⏳ 0% | ❌ Not yet |
| **Phase 2** | Execution Engine | ⏳ 0% | ❌ Not yet |
| **Phase 5** | Data Flow | ⏳ 0% | ❌ Not yet |

**Overall Progress: ~40%**

---

## 🐛 Known Issues

### Issue 1: Workflow doesn't auto-open after creation
**Symptom:** Clicking "Build Workflow" creates workflow but doesn't navigate to it
**Workaround:** Manually click on the new workflow in the Workflows list
**Fix planned:** Add proper navigation handler

### Issue 2: Agent block may not render correctly
**Symptom:** Prepopulated agent block might not show on canvas
**Cause:** Visual layout rendering needs testing
**Fix planned:** Debug `convertBackendToFrontend` function

---

## 🔍 Debugging Tips

### Check if workflow was created:
```bash
python3 -c "
from server import app, db
from models import WorkflowDefinition

with app.app_context():
    latest = WorkflowDefinition.query.order_by(WorkflowDefinition.created_at.desc()).first()
    print(f'Latest workflow: {latest.name}')
    print(f'Agent ID: {latest.agent_id}')
    print(f'Agent Label: {latest.agent_label}')
    print(f'Has agent block: {\"agent_block\" in str(latest.schema_definition)}')
"
```

### Check agent context in sessionStorage:
Open browser console and run:
```javascript
console.log('Agent ID:', sessionStorage.getItem('workflow_agent_id'))
console.log('Workflow ID:', sessionStorage.getItem('workflow_id'))
console.log('Agent Label:', sessionStorage.getItem('workflow_agent_label'))
```

### Monitor API calls:
Open browser DevTools > Network tab > Filter: "workflows"
- Look for POST to `/api/workflows/agents/[id]/workflows`
- Verify response includes agent block in schema_definition

---

## ✅ Success Criteria

You'll know it's working when:
1. ✅ Clicking "Build Workflow" shows success alert
2. ✅ New workflow appears in Workflows list
3. ✅ Workflow has agent_id and agent_label set
4. ✅ Agent block visible in Actions tab (green, Bot icon)
5. ⏳ Agent tab appears in workflow builder sidebar
6. ⏳ Dashboard tiles appear as draggable items
7. ⏳ Can connect blocks and execute workflow

---

## 📞 Need Help?

If something doesn't work:
1. Check browser console for errors
2. Check backend logs: `tail -f /tmp/backend.log`
3. Verify services are running:
   - Backend: http://localhost:5001/api/workflows
   - Frontend: http://localhost:3000
4. Try refreshing the page (Ctrl+R / Cmd+R)
5. Clear sessionStorage: `sessionStorage.clear()` in console

---

**Last Updated:** 2025-09-29 17:05
**Next Milestone:** Complete agent-specific sidebar with draggable dashboard tiles