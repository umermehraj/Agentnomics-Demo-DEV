# from flask import Flask, request, jsonify
# from dotenv import load_dotenv
# from langchain_core.prompts import PromptTemplate
# from langchain.chat_models import ChatOpenAI as OpenAI
# import json
# from flask_cors import CORS
# import os
# import sendgrid
# from sendgrid.helpers.mail import Mail
# import requests


# load_dotenv()
# llm = OpenAI()
# app = Flask(__name__)
# CORS(app)


# @app.route("/execute", methods=["POST"])
# def execute():
#     data = request.get_json()
#     user_input = data.get("question", "").strip()

#     if not user_input:
#         return jsonify({"response": "No input provided."}), 400

#     latest_context = get_latest_ai_response()
#     print("Latest context loaded:", latest_context) 

#     prompt_template = PromptTemplate.from_template("""
#     You are a helpful assistant that performs actions based on user input and context.
#     Your job is to produce a JSON array of the correct command based on the user input

#     User context: "{latest_context}"
#     User input: "{user_input}"

#     Respond ONLY with a JSON array.
        
#     If the user input explicitly says to send an email, generate a JSON which should always have the action "send_email" and always have the following params:
#         - "to": the recipient's name   
#         - "subject": the email subject
#         - "body": the email body


#     A command for pushing ABAP code should always have the action "push_abap" and always have the following parameter:
#     - "code": the ABAP code to be executed

#     A command for sending a Slack message should always have the action "send_slack" and must include:
#     - "text": the message to be posted

#     Always respond with a singular JSON action, or **array** of actions.
#     Each action must include an "action" key and a "params" dictionary.

#     """)


#     try:
#         response = llm.invoke(prompt_template.format(latest_context=latest_context, user_input=user_input))
#         response_text = response.content if hasattr(response, "content") else str(response)
#         result_text = handle_actions(response_text)
#         return jsonify({"response": result_text})
#     except Exception as e:
#         return jsonify({"response": f"Error processing action: {str(e)}"}), 500


# def get_latest_ai_response():
#     try:
#         # Go to the file created by server.py, and read the latest AI response
#         project_root = os.path.dirname(os.path.abspath(__file__)) 
#         backend_dir = os.path.join(project_root, "backend")
#         file_path = os.path.join(backend_dir, "shared_response.txt")
        
#         print("[actions.py] Reading from file path:", file_path)

#         with open(file_path, "r", encoding="utf-8") as f:
#             data = f.read()
#             # print("[actions.py] latest context", data[:100]) printing out a few characters for debugging
#             return data
#     except FileNotFoundError:
#         print("[actions.py] File not found")
#         return ""
#     except Exception as e:
#         print("[actions.py] Error reading file:", e)
#         return ""


# # Route manager for handling actions
# def handle_actions(output):
#     try:
#         actions = json.loads(output)
#     except json.JSONDecodeError as e:
#         print("[actions.py] JSON decode error:", e)
#         print("[actions.py] Raw output:", output)
#         return "Invalid JSON format returned by model."
#     logs = []

#     for action in actions:
#         name = action["action"]
#         params = action["params"]

#         func = action_map.get(name)
#         if func:
#             result = func(**params)
#             logs.append(result)
#         else:
#             logs.append(f"Unknown action: {name}")

#     return "\n\n".join(logs)




# # Actual action functions
# def send_email(to, subject, body):
#     api_key = os.getenv("SENDGRID_API_KEY")
#     if not api_key:
#         return "Error: SENDGRID_API_KEY not set in environment."

#     sg = sendgrid.SendGridAPIClient(api_key=api_key)

#     email = Mail(
#         from_email='anas@agentnomics.ai',  # right now this is the only email that works
#         to_emails=to,
#         subject=subject,
#         plain_text_content=body
#     )

#     try:
#         response = sg.send(email)
#         return f"Email sent to {to}. Status code: {response.status_code}"
#     except Exception as e:
#         return f"Failed to send email: {str(e)}"


# def push_abap(code):
#     # abap_prompt = PromptTemplate.from_template("""
#     #     You are a helpful assistant that generates ABAP code based on this input:

#     #     Description: "{input}"
#     # """)
#     # abap_code = llm.invoke(abap_prompt.format(input=description))
#     return f"ABAP Code Executed:\n{code}"


# def send_slack_message(text):
#     webhook_url = os.getenv("SLACK_WEBHOOK_URL")
#     if not webhook_url:
#         return "Error: SLACK_WEBHOOK_URL not set in environment."

#     payload = {
#         "text": text
#     }

#     try:
#         response = requests.post(webhook_url, json=payload)
#         if response.status_code == 200:
#             return f"Slack message sent to the #demo-testing channel."
#         else:
#             return f"Slack message failed. Status code: {response.status_code}, Response: {response.text}"
#     except Exception as e:
#         return f"Error sending Slack message: {str(e)}"

# def generate_chart(type, title, **kwargs):
#     """
#     Handles chart generation requests by reformatting them into the frontend-ready structure.
#     This function doesn't generate a real chart image — it formats metadata for frontend rendering.
#     """
#     x = kwargs.get("x-axis") or kwargs.get("x") or []
#     y = kwargs.get("y-axis") or kwargs.get("y") or []

#     return json.dumps({
#         "type": "chart",
#         "chartType": type,
#         "title": title,
#         "x": x,
#         "y": y,
#         "xlabel": "x",
#         "ylabel": "y"
#     })



# # Mapping action strings to functions
# action_map = {
#     "send_email": send_email,
#     "push_abap": push_abap,
#     "send_slack": send_slack_message,
#     "generate_chart": generate_chart
# }

# if __name__ == "__main__":
#     app.run(port=5001, debug=True)


# # Each action should follow this format:

# #         ```json
# #         {
# #             "action": "<action_name>",
# #             "params": {
# #                 "<key1>": "<value1>",
# #                 "<key2>": "<value2>"
# #             }
# #         }                                             
# #         An action for sending an email should look like this:
# #         {
# #             "action": "send_email",
# #             "params": {
# #                 "to": "Sarah",
# #                 "subject": "Final Draft",
# #                 "body": "The updated proposal is ready for review."
# #             }
# #         }

# #         An action for generating ABAP code should look like this:
# #         {
# #             "action": "generate_abap",
# #             "params": {
# #                 "description": "fetch sales order data from table VBAK where the order date is after 2023-01-01"
# #             }
# #         }        