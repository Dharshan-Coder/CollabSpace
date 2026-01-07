from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = "collabspace_secret"

# ---------- Database Setup ----------
def init_db():
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    # Users table
    c.execute('''CREATE TABLE IF NOT EXISTS users(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT)''')
    # Projects table
    c.execute('''CREATE TABLE IF NOT EXISTS projects(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                description TEXT,
                skills TEXT,
                owner_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    # Project members table
    c.execute('''CREATE TABLE IF NOT EXISTS project_members(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER,
                    user_id INTEGER)''')
    conn.commit()
    conn.close()

init_db()

# ---------- Routes ----------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(request.form["password"])
        try:
            conn = sqlite3.connect("database.db")
            c = conn.cursor()
            c.execute("INSERT INTO users(username, password) VALUES (?, ?)", (username, password))
            conn.commit()
            conn.close()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))
        except:
            flash("Username already exists!", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=?", (username,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            session["user_id"] = user[0]
            session["username"] = user[1]
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid credentials!", "danger")
    return render_template("login.html")

@app.route("/dashboard", methods=["GET", "POST"])
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    # ✅ Post new project
    if request.method == "POST" and "title" in request.form:
        title = request.form["title"]
        description = request.form["description"]
        skills = request.form["skills"]
        c.execute("INSERT INTO projects(title, description, skills, owner_id) VALUES (?, ?, ?, ?)",
                  (title, description, skills, session["user_id"]))
        conn.commit()

    # ✅ Search + Sort newest + Member count
    search_query = request.args.get("search", "")
    if search_query:
        c.execute("""
            SELECT p.*, COUNT(pm.id) as member_count
            FROM projects p
            LEFT JOIN project_members pm ON p.id = pm.project_id
            WHERE p.title LIKE ? OR p.skills LIKE ?
            GROUP BY p.id
            ORDER BY p.created_at DESC
        """, (f"%{search_query}%", f"%{search_query}%"))
    else:
        c.execute("""
            SELECT p.*, COUNT(pm.id) as member_count
            FROM projects p
            LEFT JOIN project_members pm ON p.id = pm.project_id
            GROUP BY p.id
            ORDER BY p.created_at DESC
        """)

    projects = c.fetchall()

    # ✅ Fetch your projects
    c.execute("""
        SELECT p.*, COUNT(pm.id) as member_count
        FROM projects p
        LEFT JOIN project_members pm ON p.id = pm.project_id
        WHERE p.owner_id=?
        GROUP BY p.id
        ORDER BY p.created_at DESC
    """, (session["user_id"],))
    my_projects = c.fetchall()

    # ✅ Format timestamps nicely
    def format_time(data):
        formatted = []
        for p in data:
            try:
                ts = datetime.strptime(p[5], "%Y-%m-%d %H:%M:%S")
                formatted_time = ts.strftime("%b %d, %Y – %I:%M %p")
                formatted.append(list(p[:6]) + [p[6], formatted_time])
            except:
                formatted.append(p)
        return formatted

    projects = format_time(projects)
    my_projects = format_time(my_projects)

    conn.close()
    return render_template("dashboard.html", projects=projects, my_projects=my_projects, 
                           username=session["username"], search_query=search_query)

# 🧩 EDIT PROJECT
@app.route("/edit/<int:project_id>", methods=["GET", "POST"])
def edit_project(project_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    # ✅ Ensure ownership
    c.execute("SELECT * FROM projects WHERE id=? AND owner_id=?", (project_id, session["user_id"]))
    project = c.fetchone()
    if not project:
        conn.close()
        flash("You can only edit your own projects.", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        title = request.form["title"]
        description = request.form["description"]
        skills = request.form["skills"]
        c.execute("UPDATE projects SET title=?, description=?, skills=? WHERE id=?",
                  (title, description, skills, project_id))
        conn.commit()
        conn.close()
        flash("Project updated successfully!", "success")
        return redirect(url_for("dashboard"))

    conn.close()
    return render_template("edit_project.html", project=project)

# 🗑️ DELETE PROJECT
@app.route("/delete/<int:project_id>")
def delete_project(project_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT * FROM projects WHERE id=? AND owner_id=?", (project_id, session["user_id"]))
    project = c.fetchone()
    if not project:
        conn.close()
        flash("You can only delete your own projects.", "danger")
        return redirect(url_for("dashboard"))

    c.execute("DELETE FROM projects WHERE id=?", (project_id,))
    conn.commit()
    conn.close()
    flash("Project deleted successfully!", "success")
    return redirect(url_for("dashboard"))

# 🔍 PROJECT DETAIL
@app.route("/project/<int:project_id>")
def project_detail(project_id):
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT * FROM projects WHERE id=?", (project_id,))
    project = c.fetchone()

    # ✅ Fetch members
    c.execute("SELECT u.username FROM project_members pm JOIN users u ON pm.user_id=u.id WHERE pm.project_id=?", (project_id,))
    members = c.fetchall()

    # ✅ Check if logged user joined
    joined = False
    if "user_id" in session:
        c.execute("SELECT * FROM project_members WHERE project_id=? AND user_id=?",
                  (project_id, session["user_id"]))
        joined = bool(c.fetchone())

    conn.close()
    return render_template("project.html", project=project, members=members, joined=joined)

# 🚀 JOIN PROJECT
@app.route("/join/<int:project_id>")
def join_project(project_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("SELECT * FROM project_members WHERE project_id=? AND user_id=?", 
              (project_id, session["user_id"]))
    existing = c.fetchone()

    if existing:
        flash("You have already joined this project!", "warning")
    else:
        c.execute("INSERT INTO project_members(project_id, user_id) VALUES (?, ?)", 
                  (project_id, session["user_id"]))
        conn.commit()
        flash("You joined the project successfully!", "success")

    conn.close()
    return redirect(url_for("project_detail", project_id=project_id))

# 🚪 LEAVE PROJECT
@app.route("/leave/<int:project_id>")
def leave_project(project_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("DELETE FROM project_members WHERE project_id=? AND user_id=?",
              (project_id, session["user_id"]))
    conn.commit()
    conn.close()
    flash("You left the project.", "info")
    return redirect(url_for("project_detail", project_id=project_id))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(debug=True)
