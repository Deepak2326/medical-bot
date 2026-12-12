# Medical Chatbot

A medical question-answering chatbot built with Flask, Gemini, LangChain, and Pinecone. It retrieves information from a PDF knowledge base first, then uses Tavily web search when the retrieved evidence is insufficient or the question requires current information.

Answers are organized around the question, with relevant sections, source references, and explicit limitations when evidence is incomplete.

> This project is an educational medical information assistant. It is not a diagnostic tool or a substitute for professional medical advice, diagnosis, treatment, or emergency care.
>
> ## Live Demo

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Try%20Now-brightgreen?style=for-the-badge)](https://medical-bot-rah5.onrender.com)

Experience the AI-powered Medical Chatbot directly in your browser.

> Note: The application is hosted on Render's free tier. The initial response may take longer due to cold starts.

## Features

- **PDF-based retrieval:** Loads medical documents, splits them into chunks, and stores their embeddings in Pinecone.
- **Evidence assessment:** Uses Gemini to assess whether retrieved passages cover the question before generating an answer.
- **Conditional web search:** Calls Tavily when evidence is missing, insufficient, or needs current information.
- **Selected medical sources:** Restricts web results to WHO, CDC, NIH, NHS, FDA, and MedlinePlus domains and their subdomains.
- **Question-specific answers:** Produces a direct answer followed by useful sections, such as key details, comparisons, or precautions.
- **Source references:** Identifies knowledge-base sources and links to cited web pages.
- **Graceful failure handling:** Displays limitations or retry messages when search, assessment, or generation fails.
- **Simple chat interface:** Uses HTML, CSS, Bootstrap, and jQuery, served by Flask.

## How it works

```mermaid
flowchart TD
    A[User question] --> B[Retrieve up to 3 Pinecone passages]
    B --> C[Assess evidence with Gemini]
    C -->|Question is ambiguous| D[Ask for clarification]
    C -->|Evidence is sufficient| E[Generate structured answer]
    C -->|Evidence is insufficient or current information is needed| F[Tavily search]
    F --> G[Filter results to selected medical domains]
    G --> E
    E --> H[Render answer, citations, and limitations]
```

If retrieval fails, the service can attempt web search. If the assessment itself fails, it returns a retry message. If neither retrieval nor search provides usable evidence, it returns an insufficient-evidence response instead of generating an answer from an empty context.

The evidence assessment is an LLM judgment, not a calibrated confidence score. Domain filtering and citations improve traceability but do not guarantee correctness.

## Technology stack

| Component | Technology |
| --- | --- |
| Backend | Python 3.11, Flask |
| Language model | Google Gemini through `langchain-google-genai` |
| Retrieval integration | LangChain |
| Vector database | Pinecone |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Web search | Tavily Search API |
| Structured responses | Pydantic schemas |
| Frontend | HTML, CSS, Bootstrap, jQuery |
| Deployment | Render, Gunicorn |

The configured Gemini model is `gemini-3.5-flash-lite` in `app.py`. Model access depends on the Google API account used to run the project.

## Project structure

```text
medical-bot/
├── app.py                    # Flask routes and service initialization
├── store_index.py            # PDF ingestion and Pinecone indexing
├── requirements.txt          # Python dependencies
├── render.yaml               # Render Blueprint configuration
├── .python-version           # Python runtime version
├── data/
│   └── Medical_book.pdf       # Local knowledge-base document
├── src/
│   ├── helper.py             # PDF loading, splitting, and embeddings
│   ├── answering.py          # Evidence assessment, search, and rendering
│   └── prompt.py             # Assessment and answer instructions
├── templates/
│   └── chat.html             # Chat interface
├── static/
│   └── style.css             # Chat styling
└── tests/
    └── test_answering.py      # Routing, failure, and rendering tests
```

## Run locally

### 1. Clone the repository

```bash
git clone https://github.com/Deepak2326/medical-bot.git
cd medical-bot
```

### 2. Create a Python 3.11 environment

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

### 3. Configure API keys

Create a `.env` file in the project root:

```dotenv
PINECONE_API_KEY=your_pinecone_api_key
GOOGLE_API_KEY=your_google_api_key
TAVILY_API_KEY=your_tavily_api_key
```

Pinecone and Google credentials are required to initialize the app. The Tavily key enables the web fallback; without it, the app reports that web verification is unavailable when a search is needed.

Keep `.env` out of version control. Use environment variables for credentials on hosted deployments.

### 4. Prepare the knowledge base

Place PDFs you are authorized to use in `data/`, then run:

```bash
python store_index.py
```

The script creates the `medical-chatbot` index if it does not exist, using 384-dimensional embeddings, cosine similarity, and Pinecone serverless on AWS in `us-east-1`. It then uploads document chunks to the index.

Skip this step if the index is already populated. The current ingestion script does not implement deduplication; repeated runs can create duplicate records. Indexing is a separate preparation step, not part of normal application startup.

### 5. Start the app

```bash
python app.py
```

Open **http://localhost:8080**. The first run may take longer while the embedding model downloads. The `PORT` environment variable can override the default port.

## Example questions

- What is asthma? Explain it briefly.
- How do type 1 and type 2 diabetes differ?
- What does the knowledge base say about anemia?
- What are the latest published recommendations on this topic?

Web search is conditional: a question triggers it based on the evidence assessment, not simply because it matches one of these examples. Each request is processed independently; conversation history is not currently passed to the model.

## Deploy on Render

1. Push the project, including `render.yaml`, to GitHub.
2. Create a Render Blueprint connected to the repository, or sync the existing Blueprint.
3. Set `PINECONE_API_KEY`, `GOOGLE_API_KEY`, and `TAVILY_API_KEY` in Render's environment settings. A local `.env` file is not automatically uploaded to Render.
4. Ensure the `medical-chatbot` Pinecone index is populated before starting the service.
5. Deploy and check the build and runtime logs, then test both knowledge-base answers and the web fallback.

The supplied Blueprint selects the free plan, installs CPU-only PyTorch, caches the embedding model during the build, and runs:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 2 --timeout 180
```

Runtime resource needs should be checked against the selected instance. The free-plan configuration does not guarantee that every workload will fit within its resource limits.

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests use mocked external services and do not require API credentials. They cover knowledge-base-only routing, web fallback, current-information requests, retrieval failures, missing keys, search timeouts, clarification, malformed model output, citation filtering, and HTML escaping.

These tests check application behavior; they do not establish clinical accuracy. Live integrations also depend on valid credentials, provider availability, and account quotas.

## Limitations and data handling

- Medical answers can be incomplete or incorrect. Consult the cited sources and a qualified healthcare professional for decisions about care.
- Gemini receives the question and retrieved evidence. PDF chunks are stored in Pinecone. When web fallback runs, a rewritten search query is sent to Tavily.
- The app instructs Gemini to create a generic clinical query and removes some contact and numeric patterns before search. This is best-effort filtering, not guaranteed anonymization. Do not submit confidential patient information.
- Source IDs are checked against retrieved evidence, but whether a citation actually supports a claim is still model-dependent.
- Web fallback adds latency and may consume paid API usage. The app currently has no user authentication or request rate limiting.
- The source allowlist is intentionally limited and may omit relevant evidence. Search results may also be stale or insufficient.

## Acknowledgment

The initial PDF retrieval and Flask chatbot foundation follows the medical chatbot tutorial by [Boktiar Ahmed Bappy](https://github.com/entbappy/Build-a-Complete-Medical-Chatbot-with-LLMs-LangChain-Pinecone-Flask-AWS). This project extends that foundation with evidence assessment, conditional Tavily search, structured answers, and Render deployment configuration.
