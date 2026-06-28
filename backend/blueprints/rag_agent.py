from flask import Blueprint, request
from services.rag_service import agent_answer
from utils.response import ok
from utils.security import login_required, permission_required

bp = Blueprint('rag_agent', __name__, url_prefix='/api/agent')

@bp.post('/chat')
@login_required
@permission_required('agent:chat')
def chat():
    data = request.get_json(force=True, silent=True) or {}
    question = data.get('question', '')
    context = data.get('context', {})
    return ok(agent_answer(question, context))
