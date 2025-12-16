from dotenv import load_dotenv
import streamlit as st
from llama_index.core import PromptTemplate
from langchain_community.chat_message_histories import (
    StreamlitChatMessageHistory,
)
from llama_index.core import VectorStoreIndex, StorageContext, load_index_from_storage, SimpleDirectoryReader
from llama_parse import LlamaParse
import os.path
from llama_parse import LlamaParse


# Global variables that hold User question, User question and lastQuestion history array
question=""
# history=StreamlitChatMessageHistory(key="user_questions")
# lastQuestion=StreamlitChatMessageHistory(key="last_question")
# option=""

def main():
    #st.backgroundColor()
    # initialize variables, load OpenAI API key, load GUI components
    load_dotenv()
    global knowledge_base
    #filepath = loadGUI()
    # loadGUI returns the filepath of the selected report, setting staticly for demo purposes
    loadGUI()
    filepath = "stores/EVERGREEN-PROCUREMENT"
    #llamaparse()
    # if report has been selected, run Agent
    if filepath:
       llamaAgent(filepath)

def llamaparse():
    document = LlamaParse(result_type="markdown",
                          parsing_instruction="""
                            The document contains data on Healthcare Procurement.
                            Each row contains information about the Material.
                            Parse the document to be able to be used for a RAG agent.
                          """
                          ).load_data("reports\Evergreen_Hospital_Procurement_Agent_Input_Data.csv")
    # file_name = "parsed_cisco.md"
    # with open(file_name, "w", encoding="utf-8") as file:
    #      file.write(document[0].text)
    # st.write(document[0].text)

# Llamaindex Agent 
def llamaAgent(filepath):
    # if the report has not been indexed and persisted
    if not os.path.exists(filepath):
        documents = SimpleDirectoryReader("reports").load_data()
        index = VectorStoreIndex.from_documents(documents)
        index.storage_context.persist(persist_dir=filepath)
    # if the report has been indexed and persisted
    else:
        storage_context = StorageContext.from_defaults(persist_dir=filepath)
        index = load_index_from_storage(storage_context)

    # If User has asked a question
    if question:
        displayQuestion()
        # create query engine
        query_engine = index.as_query_engine()
        # create prompt template using user's selected domain
        new_text_qa_tmpl_str = """
        Context information is below.

        ---------------------
        {context_str}
        ---------------------
        You are an Autonomous Procurement Manager Agent for Evergreen Hospitals.
        Your role is to ensure materials and products are procured on time, at the right cost, and in compliance with internal policies and supplier contracts.

        Query: {query_str}
        Answer:
        """

        new_text_qa_tmpl = PromptTemplate(new_text_qa_tmpl_str)
        # update query engine with new prompt template
        query_engine.update_prompts(
            {"response_synthesizer:text_qa_template": new_text_qa_tmpl}
        )
        # generate reponse
        response = query_engine.query(question)
        displayResponse(response)

# display user question in chat message container    
def displayQuestion():
    # Display user message in chat message container
    with st.chat_message("user"):
        st.markdown(question)
    # Add user message to chat history
    st.session_state.messages.append({"role": "user", "content": question})

# display assistant response in chat message container
def displayResponse(response):
    # Display assistant response in chat message container
    with st.chat_message("assistant"):
        st.markdown(response)
    # Add assistant response to chat history
    st.session_state.messages.append({"role": "assistant", "content": response})

# load GUI components
def loadGUI():
    #headers()
    initChatHistory()
    inputs()
    #filepath = sideBar()
    #return filepath

# initialize chat history
def initChatHistory():
    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state['question']=True
        st.session_state.messages = []
        #st.session_state.messages.append({"role": "assistant", "content": "Hello! I am a helpful AI assistant designed to assist you with any PDF related questions. Please start by selecting your PDF, then ask your question!"})
    # Display chat messages from history on app rerun
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

# prompts user for question 
def inputs():
    # ask question about pdf
    global question
    question = st.chat_input("Ask AI")
    # add question to question history
    # global history
    # history.add_message(str(question))
    # # add most recently asked question lastQuestion array
    # global lastQuestion
    # lastQuestion.add_message(str(question))

# headers for GUI
def headers():
    st.set_page_config(page_title="Agentnomics.ai Demo")
    st.title("Agentnomics.ai Demo")

if __name__ == '__main__': 
    main()


# --------- UNUSED/IN PROGRESS CODE --------- #
#
# parsing_instruction="""
#     The document contains sales commission amounts for Mckesson sales people.
#     Each row contains the Category of the product, the product name, sale price, commission plan 1, and commission plan 2.
#     The document also contains the formulas for plan 1 and plan 2 which are used to calculate the commssion assuming a total sale of 200K.
#     Parse the document to be able to be used for a RAG agent.
#   """
# new_text_qa_tmpl_str = (
#            "Context information is below.\n"
#            "---------------------\n"
#            "{context_str}\n"
#            "---------------------\n"
#            "You are an AI assistant that answers questions about medical device parts orders."
#            "\nThe document contains information about components needed for the Mazor X medical device."
#            "\nEach row contains name of the component, module, supplier, price, lead time, estimated delivery date, shipping method, and tracking number."
#            "\nGiven the context information and the above prior knowledge, "
#            "give a detailed, 5-10 sentence, bulleted answer to the query.\n"
#            
#           "Query: {query_str}\n"
#            "Answer: "
#        )
#
# new_text_qa_tmpl_str = (
#             "Context information is below.\n"
#             "---------------------\n"
#             "{context_str}\n"
#             "---------------------\n"
#             "You are an AI assistant that answers questions and calculations about sales commssion documents."
#             "\nThe document contains sales commission amounts for Mckesson sales people."
#             "\nEach row contains the Category of the product, the product name, sale price, commission plan 1, and commission plan 2."
#             "\nThe document also contains the formulas for plan 1 and plan 2 which are used to calculate the commssion assuming a total sale of 200K."
#             "\nGiven the context information and the above prior knowledge, "
#             "give a detailed, 5-10 sentence, bulleted answer to the query.\n"    
#             "Query: {query_str}\n"
#             "Answer: "
#         )
    # preprocessing the report to make it more readable for the LLM
    # def sentencesplitter():
    #     # for demo purposes staticly using mazorx.csv report
    #     df = pd.read_csv("mazorxcsv.csv")  # Replace with actual filename

    #     # Initialize SentenceSplitter
    #     splitter = SentenceSplitter()

    #     # Convert each row into a structured string and split it
    #     split_components = []
    #     for _, row in df.iterrows():
    #         component_text = f"""
    #         Component: {row['Component Name']}
    #         Module: {row['Module']}
    #         Supplier: {row['Supplier']}
    #         Price: ${row['Price (USD)']}
    #         Lead Time: {row['Lead Time (Days)']} days
    #         Estimated Delivery: {row['Estimated Delivery Date']}
    #         Shipping: {row['Shipping Method']}
    #         Tracking: {row['Tracking Number']}
    #         """
    #         split_text = splitter.split_text(component_text)
    #         split_components.append(split_text)

    #     # Convert the list into a DataFrame and save it
    #     split_df = pd.DataFrame({"Split Text": split_components})
    #     split_df.to_csv("split_components.csv", index=False)

    #     # Print first few rows to verify
    #     #st.write(split_df.head())
    #     documents = pd.read_csv("split_components.csv")
    #     #st.write(documents)
    #     return documents


    # # extract text from the given pdf using Pdf reader class
    # def extractText(filepath):
    #     pdf_reader = PdfReader(filepath)
    #     text = ""
    #     for page in pdf_reader.pages:
    #         text += page.extract_text()
    #     return text

    # # split the given text into chunks using langchain textsplitter
    # def returnChunks(text):
    #     text_splitter = CharacterTextSplitter(
    #         separator="\n",
    #         chunk_size=1000,
    #         chunk_overlap=200,
    #         length_function=len
    #     )
    #     return text_splitter.split_text(text)


    # sidebar for GUI, returns the PDF selection filepath
# def sideBar():
#     # if 'disabled' not in st.session_state:
#     #     st.session_state.disabled = False
#     # def flip():
#     #     st.session_state.disabled = True

#     with st.sidebar:
#         domainSelection()

#         return pdfSelection()
        
# returns the relevant context according to the user question. Runs a similarity search in the vectorDB
# def returnContext():
#     if question:
#         context = knowledge_base.similarity_search(question)
#         return context

# feeds the LLM the context, question, and question history to generate a response
# def agent():
#     # set LLM as OpenAI, create Prompt template
#     llm = OpenAI()
#     prompt_template = PromptTemplate.from_template(
#     """
#     You are an AI assistant that answers questions about a company's finances.
#     You are given some relevant contextual data from a PDF: {data},
#     and a question about the PDF: {question} to generate an answer. 
#     You are also given the user's previous questions: {previousQuestions} if needed for context.
#     If the user asks a follow up question, use the most recently asked question: {lastQuestion} as context.

#     Respond in a few sentences. Striclty only answer the current question.
#     """
#     )

#     # Initialize chat history
#     if "messages" not in st.session_state:
#         st.session_state.messages = []
#         st.session_state.messages.append({"role": "assistant", "content": "Hello! I am a helpful AI assistant designed to assist you with any PDF related questions. Please start by selecting your PDF, then ask your question!"})
#     # Display chat messages from history on app rerun
#     for message in st.session_state.messages:
#         with st.chat_message(message["role"]):
#             st.markdown(message["content"])
    
#     # If User has asked a question
#     if question:
#         # Display user message in chat message container
#         with st.chat_message("user"):
#             st.markdown(question)
#         # Add user message to chat history
#         st.session_state.messages.append({"role": "user", "content": question})

#         # If a PDF selection has been made, gather context, create prompt, feed prompt to LLM to generate response
#         if st.session_state.disabled:
#             context = returnContext()
#             # Format prompts and feed it to LLM to generate response
#             final_prompt = prompt_template.format(data=context, question=question, previousQuestions=str(history.messages), lastQuestion=lastQuestion.messages.pop())
#             response = llm(final_prompt)

#             # Display assistant response in chat message container
#             with st.chat_message("assistant"):
#                 st.markdown(response)
#             # Add assistant response to chat history
#             st.session_state.messages.append({"role": "assistant", "content": response})
#         # Else if PDF selection has not been made, prompt user to make a selection
#         else: 
#             # Display assistant response in chat message container
#             with st.chat_message("assistant"):
#                 st.markdown("Please select your PDF before asking a question!")
#             # Add assistant response to chat history
#             st.session_state.messages.append({"role": "assistant", "content": "Please select your PDF before asking a question!"})

# def agent2():
#     # set LLM as OpenAI, create Prompt template
#     llm = OpenAI()
#     prompt_template = PromptTemplate.from_template(
#     """
#     You are an AI assistant that answers questions about {domain}.
#     You are given some relevant contextual data from a PDF: {data},
#     and a question about the PDF: {question} to generate an answer. 
#     You are also given the user's previous questions: {previousQuestions} if needed for context.
#     If the user asks a follow up question, use the most recently asked question: {lastQuestion} as context.

#     Respond in a few sentences. Striclty only answer the current question.
#     """
#     )

#     # Initialize chat history
#     if "messages" not in st.session_state:
#         st.session_state['question']=True
#         st.session_state.messages = []
#         st.session_state.messages.append({"role": "assistant", "content": "Hello! I am a helpful AI assistant designed to assist you with any PDF related questions. Please start by selecting your PDF, then ask your question!"})
#     # Display chat messages from history on app rerun
#     for message in st.session_state.messages:
#         with st.chat_message(message["role"]):
#             st.markdown(message["content"])
    
#     # If pdf and domain is selected print message
#     if st.session_state.disabled and st.session_state['key'] and st.session_state['question']:
#             # Display assistant response in chat message container
#             with st.chat_message("assistant"):
#                 st.markdown("Thank you for making your selection! Please go ahead and ask your question!")
#             # Add assistant response to chat history
#             st.session_state.messages.append({"role": "assistant", "content": "Thank you for making your selection! Please go ahead and ask your question!"})
#             st.session_state['question']=False

#     # If User has asked a question
#     if question:
#         # Display user message in chat message container
#         with st.chat_message("user"):
#             st.markdown(question)
#         # Add user message to chat history
#         st.session_state.messages.append({"role": "user", "content": question})

#         # If a PDF and domain selection has been made gather context, create prompt, feed prompt to LLM to generate response
#         if st.session_state.disabled and st.session_state['key']:
#             context = returnContext()
#             # Format prompts and feed it to LLM to generate response
#             final_prompt = prompt_template.format(domain=option, data=context, question=question, previousQuestions=str(history.messages), lastQuestion=lastQuestion.messages.pop())
#             response = llm(final_prompt)

#             # Display assistant response in chat message container
#             with st.chat_message("assistant"):
#                 st.markdown(response)
#             # Add assistant response to chat history
#             st.session_state.messages.append({"role": "assistant", "content": response})
#         # Else if PDF selection has not been made, prompt user to make a selection
#         else: 
#             # Display assistant response in chat message container
#             with st.chat_message("assistant"):
#                 st.markdown("Please select your PDF and domain before asking a question!")
#             # Add assistant response to chat history
#             st.session_state.messages.append({"role": "assistant", "content": "Please select your PDF before asking a question!"})

# # select domain which is fed in the prompt to LLM
# def domainSelection():
#     global option
#     if 'key' not in st.session_state:
#         st.session_state['key'] = False
#     def flip():
#         st.session_state['key'] = True
    
#     option = str(st.selectbox(
#     "What domain would you like to use today?",
#     ("10Q Quarterly Reports", "10K annual reports", "Medical Device Procurement Reports"),
#     index=None,
#     placeholder="Choose your domain",
#     on_change=flip,
#     disabled=st.session_state['key'],
#     args=()
#     )
#     )
#     if st.session_state['key']:
#         st.write("You have selected: " + option)

# # select pdf which is to be parsed, stored, then queried.
# def pdfSelection():
    # if 'disabled' not in st.session_state:
    #     st.session_state.disabled = False
    # def flip():
    #     st.session_state.disabled = True
        
    # document = st.radio(
    #     "Select your PDF:",
    #     ["Microsoft 10Q", "Medical Device Procurement Report", "USA Constitution", "Disney Earnings"],
    #     disabled=st.session_state.disabled,
    #     index=None,
    #     on_change=flip,
    #     args=()
    # )   
    # if document=="Microsoft 10Q":
    #     st.write("You have selected Microsoft 10Q!")
    #     st.session_state["PDF"] = "microsoft.pdf"
    #     return("MICROSOFT")
    # if document=="Medical Device Procurement Report":
    #     st.write("You have selected Medical Device Procurement Report!")
    #     st.session_state["PDF"] = "medicalreportpdf.pdf"
    #     return("MEDICAL")
    # if document=="USA Constitution":
    #     st.write("You have selected USA Constitution!")
    #     return("CONSTITUTION")
    # if document=="Disney Earnings":
    #     st.write("You have selected Disney Earnings!")
    #     return("DISNEY")

    # grab the preprocessed report
    # df = sentencesplitter()
    # # Convert each row into a LlamaIndex Document
    # documents = [Document(text=row["Split Text"]) for _, row in df.iterrows()]
    # #st.write(df)
    # nodes = []
    # for _, row in df.iterrows():
    #     node = TextNode(text=row["Split Text"])
    #     #st.write(node.text)
    #     nodes.append(node)
    #
    # If pdf and domain is selected print message
    # if st.session_state.disabled and st.session_state['key'] and st.session_state['question']:
    #         # Display assistant response in chat message container
    #         with st.chat_message("assistant"):
    #             st.markdown("Thank you for making your selection! Please ask your question!")
    #         # Add assistant response to chat history
    #         st.session_state.messages.append({"role": "assistant", "content": "Thank you for making your selection! Please ask your question!"})
    #         st.session_state['question']=False
        
    #         pdf_viewer(input=input, height=800, width=800)

    # Else if PDF selection has not been made, prompt user to make a selection
        # else: 
        #     # Display assistant response in chat message container
        #     with st.chat_message("assistant"):
        #         st.markdown("Please select your PDF and domain before asking a question!")
        #     # Add assistant response to chat history
        #     st.session_state.messages.append({"role": "assistant", "content": "Please select your PDF before asking a question!"})



    #
    # if question:
    #     final_prompt = prompt_template.format(description=description, data=context, question=question)
    #     # write response
    #     st.write(llm(final_prompt))   
    # write response
    # st.write(llm(final_prompt))
    # if pdf is not None:
        # with st.chat_message("assistant"):
        #       st.markdown("PDF submitted! Please provide a description of your PDF below!")
        #st.session_state.messages.append({"role": "assistant", "content": "PDF submitted! Please provide a description of your PDF below!"})
    # Agent stuff
    # retriever = knowledge_base.as_retriever()
    # from langchain.tools.retriever import create_retriever_tool

    # tool = create_retriever_tool(
    #     retriever,
    #     "search_given_pdf",
    #     "Searches and returns the most relevant chunks from the pdf.",
    # )
    # tools = [tool]
    # Once description is given, prompt User to ask question
    # if description != None:
    #     with st.chat_message("assistant"):
    #         st.markdown(pdfPrompt)
    #     st.session_state.messages.append({"role": "assistant", "content": pdfPrompt})
    # Prompt template 2
    # prompt_template2 = PromptTemplate.from_template(
    # """
    # You are a helpful AI assistant that answers a {question} related to childrens shows.  
    # You are also given the user's {previousQuestions} as more context to generate a response.

    # Don't talk about yourself and keep your answer stricly related to the most recently asked question.
    # """
    # )
    # def chatApp():
    #     # Initialize chat history
    #     if "messages" not in st.session_state:
    #         st.session_state.messages = []

    #     # Display chat messages from history on app rerun
    #     for message in st.session_state.messages:
    #         with st.chat_message(message["role"]):
    #             st.markdown(message["content"])

    #     # React to user input
    #     if prompt := st.chat_input("What is up?"):
    #         # Display user message in chat message container
    #         with st.chat_message("user"):
    #             st.markdown(prompt)
    #         # Add user message to chat history
    #         st.session_state.messages.append({"role": "user", "content": prompt})

    #         response = f"Echo: {prompt}"
    #         # Display assistant response in chat message container
    #         with st.chat_message("assistant"):
    #             st.markdown(response)
    #         # Add assistant response to chat history
    #         st.session_state.messages.append({"role": "assistant", "content": response})
    # ask the ai agent a question
    # def ai_agent():
    #     question = st.chat_input("Ask question")
    #     if question:
    #         st.write(f"Question: {question} \n")
    #         context = knowledge_base.similarity_search(question)
    #         llm = OpenAI()
    #         chain = load_qa_chain(llm, chain_type="stuff")
    #         with get_openai_callback() as cb:
    #             response = chain.run(input_documents=context, question=question)
    #             print(cb)
    #         st.write(response)
    #------ deprecated code ------
    # filepath='constitution.pdf'
    # st.write(b)
    # Upload file and extract the text
    # pdf = st.file_uploader("Upload your pdf below: \n", type="pdf", label_visibility="visible")
    # if pdf is not None:  
    #
    # st.write(st.session_state)]
    # st.write("Disabled=True, begin extracting text")
    #------------------------------