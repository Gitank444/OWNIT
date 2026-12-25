# Campus Q&A bot

Ask questions about hostel, library and exam rules. FastAPI + LangGraph + RAG.

    pip install -r requirements.txt
    uvicorn app.main:app --reload

Then open http://localhost:8000/docs and try POST /ask.
The model is a small offline stub, so no API key is needed.
