from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.ai_engine.concierge.llm_provider import (
    BaseConciergeSynthesizer,
    get_concierge_synthesizer,
)
from app.ai_engine.concierge.service import (
    ask_trip_concierge,
    build_ai_suggestion_ws_payload,
)
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.concierge import AIConciergeAskRequest, AIConciergeAskResponse
from app.websocket.manager import ws_manager

router = APIRouter(tags=["AI Concierge & Grounded Q&A"])


def get_active_concierge_synthesizer() -> BaseConciergeSynthesizer:
    """FastAPI dependency resolving the active grounded concierge synthesizer."""
    return get_concierge_synthesizer()


@router.post(
    "/trips/{trip_id}/ai/ask",
    response_model=AIConciergeAskResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask the grounded AI Concierge for hard-constraint-verified trip recommendations",
)
async def ask_ai_concierge_endpoint(
    trip_id: str,
    payload: AIConciergeAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    synthesizer: BaseConciergeSynthesizer = Depends(get_active_concierge_synthesizer),
) -> AIConciergeAskResponse:
    """Execute the deterministic RAG -> Hard-Constraint Filter -> 40/30/30 Ranker -> Grounded Synthesis pipeline.

    - Enforces authenticated Trip Room membership and cross-trip isolation.
    - Persists the grounded AI answer into `chat_messages` (`msg_type="ai_answer"`).
    - Never allows an LLM to bypass hard constraints or introduce unapproved venues.
    """
    response = await ask_trip_concierge(
        db=db,
        trip_id=trip_id,
        current_user=current_user,
        request=payload,
        synthesizer=synthesizer,
        persist_message=True,
    )
    # Broadcast only AFTER successful persistence & commit inside ask_trip_concierge()
    if response.message_id is not None:
        await ws_manager.broadcast_to_room(
            trip_id=trip_id,
            event_name="trip.ai.suggestion",
            payload=build_ai_suggestion_ws_payload(
                response,
                asked_by_user_id=current_user.id,
                asked_by_display_name=current_user.display_name,
                question=payload.question,
            ),
        )
    return response
