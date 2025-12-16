# import os
# from dotenv import load_dotenv
# project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

# from flask import Flask, request, jsonify
# from flask_cors import CORS, cross_origin
# import json
# from llama_index.core import VectorStoreIndex, StorageContext, load_index_from_storage, PromptTemplate
# from llama_index.core.schema import Document
# from langchain_openai import ChatOpenAI
# llm = ChatOpenAI(model="gpt-4", temperature=0)


# app = Flask(__name__)
# CORS(app, supports_credentials=True)

# current_report_path = None
# current_prompt_template = None

# @app.route('/set_prompt', methods=['POST'])
# @cross_origin(origin='http://localhost:3000', supports_credentials=True)
# def set_prompt():
#     global current_report_path, current_prompt_template

#     data = request.json
#     print("Incoming /set_prompt data:", data)
#     label = data.get('label')
#     report_paths = data.get('report_paths') or [data.get('report_path')]
#     print("Label:", label)
#     print("Report paths:", report_paths)


#     if label not in label_configs:
#         return jsonify({"error": "Invalid label."}), 400
#     if not report_paths:
#         return jsonify({"error": "Missing report path(s)."}), 400

#     # Combine all documents into one index
#     all_docs = []

#     for rel_path in report_paths:
#         abs_path = os.path.join(project_root, rel_path)
#         if not os.path.exists(abs_path):
#             print(f"Path not found: {abs_path}")
#             continue

#         storage_context = StorageContext.from_defaults(persist_dir=abs_path)
#         index = load_index_from_storage(storage_context)

#         try:
#             nodes = list(index.docstore.docs.values())
#             for node in nodes:
#                 all_docs.append(Document(text=node.text, metadata=node.metadata or {}))
#         except Exception as e:
#             print(f"Error loading documents from {rel_path}: {e}")

#     # Create a new in-memory index with combined documents
#     index = VectorStoreIndex.from_documents(all_docs)
#     current_prompt_template = label_configs[label]["prompt"]
#     current_report_path = index  # Store index object directly in memory

#     return jsonify({"message": f"Prompt and combined data set for '{label}'."}), 200


# @app.route('/query', methods=['POST'])
# @cross_origin(origin='http://localhost:3000', supports_credentials=True)
# def query():
#     global current_report_path, current_prompt_template

#     if not current_report_path or not current_prompt_template:
#         return jsonify({"error": "No report selected yet."}), 400

#     data = request.json
#     question = data.get('question')

#     try:
#         # Determine whether we're using an in-memory index or stored index
#         if isinstance(current_report_path, VectorStoreIndex):
#             index = current_report_path
#         else:
#             storage_context = StorageContext.from_defaults(persist_dir=current_report_path)
#             index = load_index_from_storage(storage_context)

#         query_engine = index.as_query_engine()

#         # Apply custom prompt
#         custom_prompt = PromptTemplate(current_prompt_template)
#         query_engine.update_prompts({
#             "response_synthesizer:text_qa_template": custom_prompt
#         })

#         response = query_engine.query(question)

#         # Save context to file for action agent
#         base_dir = os.path.dirname(os.path.abspath(__file__))
#         file_path = os.path.join(base_dir, "shared_response.txt")
#         with open(file_path, "w", encoding="utf-8") as f:
#             f.write(str(response))
#         print("[server.py] file created at:", file_path)

#         return jsonify({"response": str(response)})

#     except Exception as e:
#         print("Error during query:", str(e))
#         return jsonify({"error": str(e)}), 500



# @app.route('/organize', methods=['POST'])
# @cross_origin(origin='http://localhost:3000', supports_credentials=True)
# def organize():
#     global current_report_path, current_prompt_template

#     if not current_report_path or not current_prompt_template:
#         return jsonify({"error": "No report selected yet."}), 400

#     data = request.json
#     question = data.get("question")
#     if not question:
#         return jsonify({"error": "No question provided."}), 400

#     try:
#         # Load index (in-memory or from storage)
#         if isinstance(current_report_path, VectorStoreIndex):
#             index = current_report_path
#         else:
#             storage_context = StorageContext.from_defaults(persist_dir=current_report_path)
#             index = load_index_from_storage(storage_context)

#         query_engine = index.as_query_engine()
#         context = query_engine.query(question).response.strip()
#     except Exception as e:
#         return jsonify({"error": f"Error loading context: {str(e)}"}), 500

#     try:
#         organized = organize_response_with_llm(question, context)
#         return jsonify(organized)
#     except Exception as e:
#         return jsonify({"error": f"Orchestration failed: {str(e)}"}), 500


# def organize_response_with_llm(question, context):
#     try:
#         summary_prompt = f"""
#             Context:
#             {context}

#             User question:
#             {question}

#             Instructions:
#             You are a structured response generator. Return a JSON object with this format:
#             - Only include `type: chart` or `type: table` **if the user explicitly asks** for a chart or table.

#             {{
#             "response_type": "multi",
#             "responses": [
#                 {{ "type": "text", "content": "..." }},
#                 {{ "type": "chart", "chartType": "bar", "title": "...", "x": [...], "y": [...], "xlabel": "...", "ylabel": "..." }},
#                 {{ "type": "table", "headers": [...], "rows": [[...], [...]] }}
#             ]
#             }}

#             Rules:
#             - Only include `type: chart` or `type: table` **if the user explicitly asks** for a chart or table.
#             - Do NOT include `action`. Actions will be handled elsewhere.
#             - Respond ONLY with the JSON object. No markdown or extra explanations.
#             - DO NOT AUTOMATICALLY INCLUDE a chart if a table is present. Prioritize tables over charts. Only if the user asks for both, then return both
#             """

#         response = llm.invoke(summary_prompt)
#         response_text = response.content if hasattr(response, "content") else str(response)
#         structured = json.loads(response_text)

#         # --- Detect action keywords ---
#         user_lower = question.lower()
#         triggers = ["send email", "email", "notify", "slack", "push abap", "generate code", "execute"]

#         if any(trigger in user_lower for trigger in triggers):
#             print("[server.py] Action intent detected. Forwarding to /execute")
#             action_res = forward_to_actions_execute(question)
#             structured["responses"].append({
#                 "type": "text",
#                 "content": action_res
#             })

#         return structured

#     except Exception as e:
#         print("[server.py] Error during organize:", e)
#         return {
#             "response_type": "multi",
#             "responses": [
#                 {
#                     "type": "text",
#                     "content": f"⚠️ Failed to generate structured response: {str(e)}"
#                 }
#             ]
#         }


# def forward_to_actions_execute(question):
#     import requests
#     try:
#         res = requests.post("http://localhost:5001/execute", json={"question": question})
#         return res.json().get("response", "⚠️ No response from actions agent.")
#     except Exception as e:
#         return f"⚠️ Failed to contact actions agent: {str(e)}"


#     except Exception as e:
#         print("[organize_response_with_llm] Exception:", e)
#         return {
#             "response_type": "multi",
#             "responses": [
#                 {
#                     "type": "text",
#                     "content": f"Failed to generate response: {str(e)}"
#                 }
#             ]
#         }



# if __name__ == '__main__':
#     app.run(port=5000, debug=True, use_reloader=False)