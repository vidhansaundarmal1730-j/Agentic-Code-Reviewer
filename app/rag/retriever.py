from sqlalchemy.orm import Session

from app.rag.embedding_service import EmbeddingService
from app.rag.vector_store import RetrievedChunk, VectorStore


class CodeRetriever:
    """Retrieve relevant repository code using vector similarity."""

    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStore | None = None,
    ) -> None:
        self.embedding_service = (
            embedding_service or EmbeddingService()
        )
        self.vector_store = vector_store or VectorStore()

    async def retrieve(
        self,
        db: Session,
        repository: str,
        commit_sha: str,
        query: str,
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        """Embed a query and retrieve matching code chunks."""

        if not query or not query.strip():
            raise ValueError("Retrieval query cannot be empty.")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        query_embedding = await self.embedding_service.embed_query(
            query.strip()
        )

        return self.vector_store.search(
            db=db,
            repository=repository,
            commit_sha=commit_sha,
            query_embedding=query_embedding,
            top_k=top_k,
        )
