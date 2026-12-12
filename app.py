import os
from flask import Flask, render_template, request
from dotenv import load_dotenv
from langchain_pinecone import PineconeVectorStore
from langchain_google_genai import ChatGoogleGenerativeAI
from src.helper import download_hugging_face_embeddings
from src.answering import MedicalAnswerService

load_dotenv()
app = Flask(__name__)
PINECONE_API_KEY = os.environ.get('PINECONE_API_KEY')
GOOGLE_API_KEY = os.environ.get('GOOGLE_API_KEY')
if not PINECONE_API_KEY or not GOOGLE_API_KEY:
    raise RuntimeError('Set PINECONE_API_KEY and GOOGLE_API_KEY in the service environment.')

embeddings = download_hugging_face_embeddings()
docsearch = PineconeVectorStore.from_existing_index(index_name='medical-chatbot', embedding=embeddings)
retriever = docsearch.as_retriever(search_type='similarity', search_kwargs={'k': 3})
chatModel = ChatGoogleGenerativeAI(model='gemini-3.5-flash-lite', google_api_key=GOOGLE_API_KEY,
                                 timeout=30, max_retries=1)
answer_service = MedicalAnswerService(retriever, chatModel, os.environ.get('TAVILY_API_KEY'))

@app.route('/')
def index():
    return render_template('chat.html')

@app.route('/get', methods=['GET', 'POST'])
def chat():
    msg = request.values.get('msg', '').strip()
    if not msg:
        return 'Please enter a medical question.', 400
    if len(msg) > 4000:
        return 'Please shorten your question to 4,000 characters.', 400
    return answer_service.answer(msg)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
