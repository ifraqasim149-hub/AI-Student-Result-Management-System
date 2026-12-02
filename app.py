 
from flask import Flask, render_template, request
import pandas as pd
import sqlite3
import joblib

app = Flask(__name__)

# Load trained AI model
model = joblib.load("student_result_model.pkl")


# Create database
def create_database():
    conn = sqlite3.connect("students.db")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            roll_no TEXT,
            marks1 REAL,
            marks2 REAL,
            predicted_marks REAL,
            grade TEXT
        )
    """)

    conn.commit()
    conn.close()


create_database()


# Calculate grade
def get_grade(marks):
    if marks >= 16:
        return "A"
    elif marks >= 14:
        return "B"
    elif marks >= 12:
        return "C"
    elif marks >= 10:
        return "D"
    else:
        return "F"


# Dashboard statistics
def get_dashboard_stats():
    conn = sqlite3.connect("students.db")

    stats = conn.execute("""
        SELECT
            COUNT(*) AS total_students,
            COALESCE(AVG(predicted_marks), 0) AS average_marks,
            COALESCE(SUM(
                CASE WHEN predicted_marks >= 10 THEN 1 ELSE 0 END
            ), 0) AS passed_students
        FROM students
    """).fetchone()

    conn.close()

    return {
        "total_students": stats[0],
        "average_marks": round(stats[1], 2),
        "passed_students": stats[2]
    }


# Home page and AI prediction
@app.route("/", methods=["GET", "POST"])
def home():

    prediction = None
    error = None

    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            roll_no = request.form["roll_no"].strip()
            marks1 = float(request.form["marks1"])
            marks2 = float(request.form["marks2"])

            if not name or not roll_no:
                raise ValueError("Name and roll number are required.")

            if not (0 <= marks1 <= 20 and 0 <= marks2 <= 20):
                raise ValueError("Marks must be between 0 and 20.")

            conn = sqlite3.connect("students.db")

            existing = conn.execute(
                "SELECT id FROM students WHERE roll_no = ?",
                (roll_no,)
            ).fetchone()

            if existing:
                conn.close()
                raise ValueError("This roll number already exists.")

            student_data = pd.DataFrame({
                "Previous_Marks_1": [marks1],
                "Previous_Marks_2": [marks2]
            })

            predicted = float(model.predict(student_data)[0])
            predicted = max(0, min(20, predicted))

            grade = get_grade(predicted)

            conn.execute("""
                INSERT INTO students
                (name, roll_no, marks1, marks2,
                 predicted_marks, grade)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                name, roll_no, marks1, marks2,
                predicted, grade
            ))

            conn.commit()
            conn.close()

            prediction = {
                "name": name,
                "roll_no": roll_no,
                "marks": round(predicted, 2),
                "grade": grade
            }

        except ValueError as e:
            error = str(e)

        except Exception as e:
            error = "Something went wrong: " + str(e)

    stats = get_dashboard_stats()

    return render_template(
        "index.html",
        prediction=prediction,
        error=error,
        stats=stats
    )


# View all students
@app.route("/students")
def view_students():

    conn = sqlite3.connect("students.db")
    conn.row_factory = sqlite3.Row

    students = conn.execute(
        "SELECT * FROM students ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "students.html",
        students=students
    )


# Search student
@app.route("/search", methods=["GET", "POST"])
def search_student():

    student = None
    error = None

    if request.method == "POST":

        search_value = request.form["search"].strip()

        conn = sqlite3.connect("students.db")
        conn.row_factory = sqlite3.Row

        student = conn.execute("""
            SELECT * FROM students
            WHERE roll_no = ? OR name LIKE ?
            ORDER BY id DESC
            LIMIT 1
        """, (
            search_value,
            "%" + search_value + "%"
        )).fetchone()

        conn.close()

        if student is None:
            error = "Student not found!"

    return render_template(
        "search.html",
        student=student,
        error=error
    )


# Edit student
@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit_student(id):

    conn = sqlite3.connect("students.db")
    conn.row_factory = sqlite3.Row

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (id,)
    ).fetchone()

    if student is None:
        conn.close()
        return "Student not found!"

    if request.method == "POST":

        try:
            name = request.form["name"].strip()
            roll_no = request.form["roll_no"].strip()
            marks1 = float(request.form["marks1"])
            marks2 = float(request.form["marks2"])

            if not name or not roll_no:
                raise ValueError("Name and roll number are required.")

            if not (0 <= marks1 <= 20 and 0 <= marks2 <= 20):
                raise ValueError("Marks must be between 0 and 20.")

            duplicate = conn.execute("""
                SELECT id FROM students
                WHERE roll_no = ? AND id != ?
            """, (roll_no, id)).fetchone()

            if duplicate:
                raise ValueError("This roll number already exists.")

            data = pd.DataFrame({
                "Previous_Marks_1": [marks1],
                "Previous_Marks_2": [marks2]
            })

            predicted = float(model.predict(data)[0])
            predicted = max(0, min(20, predicted))

            grade = get_grade(predicted)

            conn.execute("""
                UPDATE students
                SET name = ?,
                    roll_no = ?,
                    marks1 = ?,
                    marks2 = ?,
                    predicted_marks = ?,
                    grade = ?
                WHERE id = ?
            """, (
                name, roll_no, marks1, marks2,
                predicted, grade, id
            ))

            conn.commit()
            conn.close()

            return """
                <script>
                    alert('Student updated successfully!');
                    window.location='/students';
                </script>
            """

        except ValueError as e:
            conn.close()
            return str(e)

        except Exception as e:
            conn.close()
            return "Something went wrong: " + str(e)

    conn.close()

    return render_template(
        "edit.html",
        student=student
    )


# Delete student
@app.route("/delete/<int:id>", methods=["POST"])
def delete_student(id):

    conn = sqlite3.connect("students.db")

    conn.execute(
        "DELETE FROM students WHERE id = ?",
        (id,)
    )

    conn.commit()
    conn.close()

    return """
        <script>
            alert('Student deleted successfully!');
            window.location='/students';
        </script>
    """


# Result Analytics
@app.route("/analytics")
def analytics():

    conn = sqlite3.connect("students.db")

    grade_data = conn.execute("""
        SELECT grade, COUNT(*)
        FROM students
        GROUP BY grade
    """).fetchall()

    pass_fail = conn.execute("""
        SELECT
            SUM(CASE WHEN predicted_marks >= 10 THEN 1 ELSE 0 END),
            SUM(CASE WHEN predicted_marks < 10 THEN 1 ELSE 0 END)
        FROM students
    """).fetchone()

    conn.close()

    grades = {
        "A": 0,
        "B": 0,
        "C": 0,
        "D": 0,
        "F": 0
    }

    for grade, count in grade_data:
        if grade in grades:
            grades[grade] = count

    return render_template(
        "analytics.html",
        grades=grades,
        passed=pass_fail[0] or 0,
        failed=pass_fail[1] or 0
    )

# Run application
if __name__ == "__main__":
    app.run(debug=True)
