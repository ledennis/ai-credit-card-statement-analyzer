from statement_analyzer.models.overview import StatementOverview
from statement_analyzer.services.llm_client import LLMClient, parse_and_validate
from statement_analyzer.services.pdf_processor import pdf_to_page_images


class AnalyzerError(Exception):
    pass


class ParseError(AnalyzerError):
    pass


def analyze_statement(pdf_content: bytes, llm_client: LLMClient) -> StatementOverview:
    try:
        images = pdf_to_page_images(pdf_content)
    except ValueError as e:
        raise ParseError(str(e)) from e

    try:
        return parse_and_validate(llm_client, images)
    except Exception as e:
        raise ParseError(f"Failed to extract statement data: {e}") from e
