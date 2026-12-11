from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import current_user
from app import db
from app.models import User, Member, Book, ContactMessage
from app.routes import role_required
from datetime import date
from app.models import User, Member, Book, ContactMessage, Issue

public = Blueprint("public", __name__)


@public.route("/")
def home():
    total_books = Book.query.count()
    total_members = Member.query.count()
    issued_today = Issue.query.filter_by(issue_date=date.today()).count()
    return render_template("public/home.html", total_books=total_books, total_members=total_members, issued_today=issued_today)

@public.route("/about")
def about():
    return render_template("public/about.html")

@public.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        subject = request.form.get("subject", "general")
        message = request.form.get("message", "").strip()

        if not name or not email or not message:
            flash("Naam, email aur message zaroori hain.")
            return redirect(url_for("public.contact"))

        db.session.add(ContactMessage(
            name=name, email=email, phone=phone or None,
            subject=subject, message=message,
        ))
        db.session.commit()
        flash("Aapka message mil gaya. Hum jald hi sampark karenge.")
        return redirect(url_for("public.contact"))

    return render_template("public/contact.html")


@public.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Naam, email aur password zaroori hain.")
            return render_template("public/register.html")
        if len(password) < 6:
            flash("Password kam se kam 6 characters ka hona chahiye.")
            return render_template("public/register.html")
        if password != confirm:
            flash("Password aur confirm password match nahi karte.")
            return render_template("public/register.html")
        if User.query.filter_by(email=email).first():
            flash("Is email se account pehle se bana hai. Login karein.")
            return render_template("public/register.html")

        user = User(name=name, email=email, role="member")
        user.set_password(password)
        db.session.add(user)
        db.session.flush()

        db.session.add(Member(user_id=user.id, membership_type="general", status="active"))
        db.session.commit()

        flash("Account ban gaya. Ab login karein.")
        return redirect(url_for("auth.login"))

    return render_template("public/register.html")


@public.route("/admin/messages")
@role_required("admin")
def contact_messages():
    msgs = ContactMessage.query.order_by(ContactMessage.created_at.desc()).all()
    return render_template("public/admin_messages.html", msgs=msgs)

