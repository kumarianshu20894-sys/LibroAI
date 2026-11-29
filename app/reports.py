from flask import Blueprint, render_template, request
from app.routes import role_required
from app.nlsearch import run_query, pick_query_with_ai, pick_query_by_keywords, QUERY_HELP

reports_bp = Blueprint("reports_bp", __name__, url_prefix="/reports")


@reports_bp.route("/ask", methods=["GET", "POST"])
@role_required("admin")
def ask():
    question = ""
    answer = None
    source = ""
    headers, rows = [], []

    if request.method == "POST":
        question = request.form.get("question", "").strip()
        if question:
            plan = pick_query_with_ai(question)
            if plan:
                source = "AI"
            else:
                plan = pick_query_by_keywords(question)
                source = "Keyword fallback"

            if plan and plan.get("key") not in QUERY_HELP:
                plan = None

            if plan:
                headers, rows = run_query(plan["key"], plan.get("days", 30))
                answer = QUERY_HELP[plan["key"]]
            else:
                answer = "Ye sawaal samajh nahi aaya. Jaise: 'pichle 30 din mein sabse zyada issue hui books' ya 'overdue books'."

    return render_template("reports_ask.html", question=question, answer=answer,
                           source=source, headers=headers, rows=rows)