from fastapi import FastAPI

from statement_analyzer.api.routes import router

app = FastAPI(
    title="Credit Card Statement Analyzer",
    description="Upload a PDF credit card statement to get an organized JSON overview.",
    version="0.1.0",
)

app.include_router(router)
