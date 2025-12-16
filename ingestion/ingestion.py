from dotenv import load_dotenv
import streamlit as st

from llama_parse import LlamaParse
from llama_index.core import PromptTemplate

from llama_index.core import SimpleDirectoryReader, StorageContext, VectorStoreIndex
import os

def main():
    load_dotenv()
    st.set_page_config(page_title="Upload file")
    st.header("Upload csv file")

    if "disabled" not in st.session_state:
        st.session_state["disabled"] = False
    if "disabled2" not in st.session_state:
        st.session_state["disabled2"] = False
    if "disabled3" not in st.session_state:
        st.session_state["disabled3"] = False
    
    # upload file
    csv = st.file_uploader("Upload your CSV file", type="csv")
    # store it in temp folder
    if csv is not None:
        with open("temp/temp.csv", "wb") as f:
            f.write(csv.getbuffer())
        st.success("File uploaded successfully!")
    else:
        st.warning("Please upload a CSV file.")

    # extract the text
    if csv is not None:
        # ask user what the file is about
        parsing_instructions = st.text_input("Parsing instructions - for llamaparse", disabled=st.session_state["disabled"], on_change=disable) + "\n Parse the document to be able to be used for a RAG agent."

        # ask user for the prompt 
        userprompt = st.text_input("What is your prompt for this file?", disabled=st.session_state["disabled2"], on_change=disable2)

        # ask user for the filepath
        global filepath
        filepath = st.text_input("Enter the folder name in ALLCAPS to store the data under", disabled=st.session_state["disabled3"], on_change=disable3)

        # if parsing instructions, userprompt and filepath have been received
        if st.session_state["disabled"] and st.session_state["disabled2"] and st.session_state["disabled3"]:
            # writhe the prompt to textfile
            writePrompt(userprompt)
            # feed parsing instructions to llamaparse for preprocessing
            #st.write("Parsing instructions received!")
            llamaparse(parsing_instructions)

def writePrompt(userprompt):
    finalPrompt = (
        filepath + 
        """
        Context information is below.\n
        ---------------------\n
        {context_str}\n
        ---------------------\n
        """
        + userprompt +
        """
        \nGiven the context information and the above prior knowledge, 
        give a detailed, 5-10 sentence, bulleted answer to the query.\n
        Query: {query_str}\n
        Answer: 
        """
    )
    with open("prompts.txt", "a") as file:
        file.write(finalPrompt + "\n")

def disable():
        st.session_state["disabled"] = True
    
def disable2():
        st.session_state["disabled2"] = True

def disable3():
        st.session_state["disabled3"] = True

# preprocess the data
def llamaparse(parsing_instructions):
    document = LlamaParse(result_type="markdown",
                          parsing_instruction=parsing_instructions
                          ).load_data(file_path="temp/temp.csv")
    
    # send the document to be indexed and stored in cloud
    index_data(document)

def index_data(document):
    # index the data using llamaindex and store it
    index = VectorStoreIndex.from_documents(document)
    # Persist the index
    if index:
        index.storage_context.persist(persist_dir=filepath)
        #st.write("Indexing successful!")
    # store in cloud vectorDB
    

    # delete temp.csv file
    os.remove("temp/temp.csv")

if __name__ == '__main__': 
    main()



# OLD PINECONE CODE
# initialize pinecone
    # pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
    # index_name = "MyIndex"

    # pc.create_index(
    #     name="example-index1",
    #     dimension=1536,
    #     metric="cosine",
    #     spec=ServerlessSpec(
    #         cloud="aws",
    #         region="us-east-1"
    #     ),
    # )
    #pc.delete_index(name="example-index1")
    #index=pc.Index(host="example-index1")
    
    # Read and parse the file
    # documents = SimpleDirectoryReader(input_files=["data/parsed_mazorx.md"]).load_data()
    # parser = SimpleNodeParser()
    # nodes = parser.get_nodes_from_documents(documents)

    #index.upsert(nodes)

    # vector_store = PineconeVectorStore(pinecone_index=index)
    # StorageContext = StorageContext.from_defaults(vector_store=vector_store)

    #index2 = VectorStoreIndex.from_documents()
    #Set up Pinecone as vector store with the namespace
    # vector_store = PineconeVectorStore(pinecone_index=index, namespace="example-namespace")
    # storage_context = StorageContext.from_defaults(vector_store=vector_store)

    # # Create and persist the index
    #index = VectorStoreIndex(nodes, storage_context=storage_context)