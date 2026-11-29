import json
import re
from datetime import date, timedelta
from sqlalchemy import func
from app import db
from app.models import Book, Copy, Issue, Fine, Member, User, Reservation
from app.ai import generate_text

MAX_DAYS = 365

QUERY_HELP = {
    "total_books": "Library mein total books aur total copies ki count",
    "total_members": "Total members aur active members ki count",
    "active_issues": "Abhi kitni books issued hain (jo return nahi hui)",
    "issues_in_period": "Pichhle N din mein kitni books issue hui (count)",
    "top_books": "Pichhle N din mein sabse zyada issue hui books",
    "top_members": "Pichhle N din mein sabse zyada books lene wale members",
    "overdue": "Abhi overdue books ki list",
    "unpaid_fines": "Total unpaid fines ka amount",
    "members_with_fines": "Un members ki list jinke unpaid fines hain",
    "reservations_status": "Waiting aur ready reservations ki count",
    "copy_status": "Copies ka status-wise count (available, issued, reserved, damaged, lost)",
    "damaged_lost": "Damaged aur lost copies ki list",
}


# ---------- Query functions ----------

def _since(days):
    return date.today() - timedelta(days=days)


def _q_total_books(days):
    total_books = Book.query.count()
    total_copies = Copy.query.filter(Copy.status != "removed").count()
    return ["Total books", "Total copies (removed chhod kar)"], [[total_books, total_copies]]


def _q_total_members(days):
    total = Member.query.count()
    active = Member.query.filter_by(status="active").count()
    return ["Total members", "Active members"], [[total, active]]


def _q_active_issues(days):
    count = Issue.query.filter(Issue.return_date.is_(None)).count()
    return ["Active issues"], [[count]]


def _q_issues_in_period(days):
    count = Issue.query.filter(Issue.issue_date >= _since(days)).count()
    return [f"Pichhle {days} din mein issues"], [[count]]


def _q_top_books(days):
    rows = (
        db.session.query(Book.title, func.count(Issue.id))
        .join(Copy, Copy.book_id == Book.id)
        .join(Issue, Issue.copy_id == Copy.id)
        .filter(Issue.issue_date >= _since(days))
        .group_by(Book.id, Book.title)
        .order_by(func.count(Issue.id).desc())
        .limit(10)
        .all()
    )
    return ["Book", "Issues"], [[t, c] for t, c in rows]


def _q_top_members(days):
    rows = (
        db.session.query(User.name, func.count(Issue.id))
        .join(Member, Member.user_id == User.id)
        .join(Issue, Issue.member_id == Member.id)
        .filter(Issue.issue_date >= _since(days))
        .group_by(User.id, User.name)
        .order_by(func.count(Issue.id).desc())
        .limit(10)
        .all()
    )
    return ["Member", "Books"], [[n, c] for n, c in rows]


def _q_overdue(days):
    issues = (
        Issue.query.filter(Issue.return_date.is_(None), Issue.due_date < date.today())
        .order_by(Issue.due_date)
        .all()
    )
    return ["Member", "Book", "Due date"], [
        [i.member.user.name, i.copy.book.title, str(i.due_date)] for i in issues
    ]


def _q_unpaid_fines(days):
    total = (
        db.session.query(func.coalesce(func.sum(Fine.amount), 0))
        .filter(Fine.paid == False)
        .scalar()
    )
    return ["Total unpaid fine (Rs)"], [[float(total)]]


def _q_members_with_fines(days):
    rows = (
        db.session.query(
            User.name, User.email, func.sum(Fine.amount), func.count(Fine.id)
        )
        .join(Member, Member.user_id == User.id)
        .join(Issue, Issue.member_id == Member.id)
        .join(Fine, Fine.issue_id == Issue.id)
        .filter(Fine.paid == False)
        .group_by(User.id, User.name, User.email)
        .all()
    )
    return ["Member", "Email", "Unpaid (Rs)", "Fines"], [
        [n, e, float(s), c] for n, e, s, c in rows
    ]


def _q_reservations_status(days):
    waiting = Reservation.query.filter_by(status="waiting").count()
    ready = Reservation.query.filter_by(status="ready").count()
    return ["Waiting", "Ready"], [[waiting, ready]]


def _q_copy_status(days):
    rows = (
        db.session.query(Copy.status, func.count(Copy.id))
        .group_by(Copy.status)
        .all()
    )
    return ["Status", "Copies"], [[s, c] for s, c in rows]


def _q_damaged_lost(days):
    copies = Copy.query.filter(Copy.status.in_(["damaged", "lost"])).all()
    return ["Book", "Copy No.", "Status"], [
        [c.book.title, c.copy_number, c.status] for c in copies
    ]


_HANDLERS = {
    "total_books": _q_total_books,
    "total_members": _q_total_members,
    "active_issues": _q_active_issues,
    "issues_in_period": _q_issues_in_period,
    "top_books": _q_top_books,
    "top_members": _q_top_members,
    "overdue": _q_overdue,
    "unpaid_fines": _q_unpaid_fines,
    "members_with_fines": _q_members_with_fines,
    "reservations_status": _q_reservations_status,
    "copy_status": _q_copy_status,
    "damaged_lost": _q_damaged_lost,
}


def run_query(key, days=30):
    days = max(1, min(int(days or 30), MAX_DAYS))
    handler = _HANDLERS.get(key)
    if not handler:
        return [], []
    return handler(days)


# ---------- AI planner (optional) ----------

def pick_query_with_ai(question):
    """AI se sirf query key aur days maangte hain. Fail hone par None."""
    options = "\n".join(f"- {k}: {v}" for k, v in QUERY_HELP.items())
    prompt = (
        "A library admin asked a question. If the question is related to library data "
        "(books, members, issues, fines, overdue, reservations), choose one query key from "
        "the list and a number of days (1-365) if relevant. If it is not related or is "
        'gibberish, return {"key": null}. Reply ONLY with JSON like '
        '{"key": "top_books", "days": 30}. No other text.\n\n'
        f"Allowed keys:\n{options}\n\nQuestion: {question}"
    )
    text = generate_text(prompt)
    if not text:
        return None
    try:
        cleaned = text.strip().strip("`").replace("json", "", 1).strip()
        data = json.loads(cleaned)
    except (ValueError, TypeError):
        return None
    if data.get("key") not in QUERY_HELP:
        return None
    return data


# ---------- Keyword parser (AI ke bina, quota ki zarurat nahi) ----------

MEMBER_W = {"user", "users", "member", "members", "student", "students", "staff", "log", "logon"}
BOOK_W = {"book", "books", "kitab", "kitaab", "kitabein", "kitaabein", "copy", "copies"}
ISSUE_W = {"issue", "issued", "issues", "borrow", "borrowed", "lee", "li"}
FINE_W = {"fine", "fines", "jurmana", "penalty", "paisa", "paise", "dand"}
OVERDUE_W = {"overdue", "late", "due", "deri"}
RESERVE_W = {"reserve", "reserved", "reservation", "reservations", "waiting", "ready"}
DAMAGE_W = {"damaged", "damage", "lost", "kharab"}
STATUS_W = {"available", "status", "stock"}
COUNT_W = {"kitne", "kitni", "kitna", "total", "count", "many", "kul", "sankhya"}
TOP_W = {"sabse", "top", "zyada", "most", "popular", "highest", "maximum"}


def _tokens(question):
    return re.findall(r"[a-z0-9]+", question.lower())


def _parse_days(words):
    """(days, explicit_period_bataya_ya_nahi)"""
    for w in words:
        if w.isdigit():
            return min(int(w), MAX_DAYS), True
    if words & {"aaj", "today"}:
        return 1, True
    if words & {"hafte", "hafta", "week", "saptah"}:
        return 7, True
    if words & {"mahine", "mahina", "month"}:
        return 30, True
    if words & {"saal", "year", "varsh"}:
        return 365, True
    return 30, False


def pick_query_by_keywords(question):
    words = set(_tokens(question))
    if not words:
        return None

    days, has_period = _parse_days(words)
    is_count = bool(words & COUNT_W)
    is_top = bool(words & TOP_W)

    has_member = bool(words & MEMBER_W)
    has_book = bool(words & BOOK_W)
    has_issue = bool(words & ISSUE_W)
    has_fine = bool(words & FINE_W)
    has_overdue = bool(words & OVERDUE_W)
    has_reserve = bool(words & RESERVE_W)
    has_damage = bool(words & DAMAGE_W)
    has_status = bool(words & STATUS_W)

    if has_overdue:
        return {"key": "overdue", "days": days}

    if has_fine:
        if has_member:
            return {"key": "members_with_fines", "days": days}
        return {"key": "unpaid_fines", "days": days}

    if has_reserve:
        return {"key": "reservations_status", "days": days}

    if has_damage:
        return {"key": "damaged_lost", "days": days}

    if has_status and has_book:
        return {"key": "copy_status", "days": days}

    if has_member:
        if is_top:
            return {"key": "top_members", "days": days}
        return {"key": "total_members", "days": days}

    if has_book:
        if is_top:
            return {"key": "top_books", "days": days}
        if has_issue:
            key = "issues_in_period" if (is_count and has_period) else "active_issues"
            return {"key": key, "days": days}
        return {"key": "total_books", "days": days}

    if has_issue:
        if is_top:
            return {"key": "top_books", "days": days}
        if has_period:
            return {"key": "issues_in_period", "days": days}
        return {"key": "active_issues", "days": days}

    return None