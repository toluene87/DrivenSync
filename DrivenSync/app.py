from flask import Flask, render_template, request, redirect, session, send_file
from database import (
    add_member,
    add_members_bulk,
    get_members,
    get_member_count,
    get_member,
    update_member,
    delete_member,
    add_activity,
    get_activities,
    get_activity_count,
    delete_activity,
    get_score_count,
    get_activity_members,
    save_score,
    get_leaderboard,
    get_available_months,
    find_best_match,
    save_attendance,
    validate_member,
    member_exists
)

import pandas as pd
import os
import tempfile
from datetime import datetime

app = Flask(__name__)
app.secret_key = "drivensync-key-12345"


# ==========================================
# DASHBOARD
# ==========================================

@app.route("/")
def dashboard():
    return render_template(
        "dashboard.html",
        member_count=get_member_count(),
        activity_count=get_activity_count(),
        score_count=get_score_count()
    )


@app.route("/download-template")
def download_template():
    columns = [
        "FullName",
        "Gender",
        "DateOfBirth",
        "Email",
        "PhoneNumber",
        "HouseAddress"
    ]

    df = pd.DataFrame(columns=columns)
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    df.to_excel(temp.name, index=False)

    return send_file(
        temp.name,
        as_attachment=True,
        download_name="DrivenSync_Member_Template.xlsx"
    )


# ==========================================
# MEMBERS (A -> Z ALPHABETICAL ORDER)
# ==========================================

@app.route("/members", methods=["GET", "POST"])
def members():
    if request.method == "POST":
        add_member(
            request.form["fullname"],
            request.form["gender"],
            request.form["dob"],
            request.form["email"],
            request.form["phone"],
            request.form["address"]
        )
        return redirect("/members")

    all_members = get_members()
    sorted_members = sorted(all_members, key=lambda m: str(m.get("FullName", "")).lower())

    return render_template(
        "members.html",
        members=sorted_members,
        count=len(sorted_members)
    )


@app.route("/members/edit/<int:member_id>", methods=["GET", "POST"])
def edit_member(member_id):
    if request.method == "POST":
        update_member(
            member_id,
            request.form["fullname"],
            request.form["gender"],
            request.form["dob"],
            request.form["email"],
            request.form["phone"],
            request.form["address"]
        )
        return redirect("/members")

    member = get_member(member_id)
    if not member:
        return redirect("/members")

    return render_template(
        "edit_member.html",
        member=member
    )


@app.route("/delete/<int:member_id>")
def delete(member_id):
    delete_member(member_id)
    return redirect("/members")


# ==========================================
# IMPORT MEMBERS
# ==========================================

@app.route("/import-members", methods=["GET", "POST"])
def import_members():
    if request.method == "POST":
        file = request.files.get("file")

        if not file or file.filename == "":
            return render_template("import_members.html", error="No file selected. Please choose an Excel or CSV file.")

        try:
            filename = file.filename.lower()
            if filename.endswith(".csv"):
                df = pd.read_csv(file, dtype=str)
            elif filename.endswith((".xlsx", ".xls")):
                df = pd.read_excel(file, dtype=str)
            else:
                return render_template("import_members.html", error="Unsupported file type. Please upload a .xlsx or .csv file.")
        except Exception as e:
            return render_template("import_members.html", error=f"Could not read file: {e}")

        df = df.fillna("")

        required_columns = [
            "FullName",
            "Gender",
            "DateOfBirth",
            "Email",
            "PhoneNumber",
            "HouseAddress"
        ]

        existing_cols = {col.lower().strip(): col for col in df.columns}
        missing_columns = [req for req in required_columns if req.lower() not in existing_cols]

        if missing_columns:
            return render_template(
                "import_members.html",
                error=f"Missing required columns: {', '.join(missing_columns)}. Please check header names."
            )

        df.rename(columns={existing_cols[req.lower()]: req for req in required_columns}, inplace=True)

        preview = []
        ready_count = 0
        duplicate_count = 0
        invalid_count = 0
        clean_records = []

        for index, row in df.iterrows():
            fullname = str(row["FullName"]).strip()
            gender = str(row["Gender"]).strip().capitalize()

            dob_raw = str(row["DateOfBirth"]).strip()
            dob_clean = ""
            if dob_raw:
                try:
                    parsed_dob = pd.to_datetime(dob_raw, dayfirst=True, errors="coerce")
                    if pd.notna(parsed_dob):
                        dob_clean = parsed_dob.strftime("%Y-%m-%d")
                    else:
                        dob_clean = dob_raw
                except Exception:
                    dob_clean = dob_raw

            email = str(row["Email"]).strip().lower()

            phone_raw = str(row["PhoneNumber"]).strip().replace(" ", "").replace("-", "")
            if phone_raw.endswith(".0"):
                phone_raw = phone_raw[:-2]
            if len(phone_raw) == 10 and phone_raw.isdigit():
                phone_clean = "0" + phone_raw
            else:
                phone_clean = phone_raw

            address = str(row["HouseAddress"]).strip()

            clean_row = {
                "FullName": fullname,
                "Gender": gender,
                "DateOfBirth": dob_clean,
                "Email": email,
                "PhoneNumber": phone_clean,
                "HouseAddress": address
            }

            errors = validate_member(clean_row)

            is_duplicate = False
            duplicate_reason = ""
            if not errors:
                is_duplicate = member_exists(email, phone_clean)
                if is_duplicate:
                    duplicate_reason = "Already exists in database"

            if errors:
                status = "Invalid"
                invalid_count += 1
            elif is_duplicate:
                status = "Duplicate"
                duplicate_count += 1
            else:
                status = "Ready"
                ready_count += 1
                clean_records.append(clean_row)

            preview.append({
                "row_number": index + 2,
                "fullname": fullname,
                "gender": gender,
                "dob": dob_clean,
                "email": email,
                "phone": phone_clean,
                "address": address,
                "status": status,
                "errors": errors,
                "duplicate_reason": duplicate_reason
            })

        session["import_data"] = clean_records

        return render_template(
            "import_preview.html",
            preview=preview,
            ready_count=ready_count,
            duplicate_count=duplicate_count,
            invalid_count=invalid_count
        )

    return render_template("import_members.html")


# ==========================================
# CONFIRM MEMBER IMPORT
# ==========================================

@app.route("/confirm-import", methods=["POST"])
def confirm_import():
    import_data = session.get("import_data", [])

    if not import_data:
        return redirect("/import-members")

    members_to_insert = [
        (
            r["FullName"],
            r["Gender"],
            r["DateOfBirth"],
            r["Email"],
            r["PhoneNumber"],
            r["HouseAddress"]
        )
        for r in import_data
    ]

    try:
        add_members_bulk(members_to_insert)
        imported_count = len(members_to_insert)
    except Exception as e:
        return f"Database insertion error: {e}", 500

    session.pop("import_data", None)

    return render_template(
        "import_summary.html",
        imported_count=imported_count,
        skipped_count=0
    )


# ==========================================
# ACTIVITIES
# ==========================================

@app.route("/activities", methods=["GET", "POST"])
def activities():
    if request.method == "POST":
        add_activity(
            request.form["activity_name"],
            request.form.get("category", "Meeting"),
            request.form["activity_date"],
            request.form.get("max_score", 10),
            request.form.get("description", "")
        )
        return redirect("/activities")

    return render_template(
        "activities.html",
        activities=get_activities()
    )


@app.route("/activities/delete/<int:activity_id>")
def remove_activity(activity_id):
    delete_activity(activity_id)
    return redirect("/activities")


# ==========================================
# SCORE ENTRY
# ==========================================

@app.route("/activities/<int:activity_id>", methods=["GET", "POST"])
def activity_scores(activity_id):
    if request.method == "POST":
        for key in request.form:
            if key.startswith("member_"):
                member_id = int(key.replace("member_", ""))
                score = request.form[key]
                if score == "":
                    score = 0
                save_score(
                    member_id,
                    activity_id,
                    int(score)
                )

        return redirect(f"/activities/{activity_id}")

    members = get_activity_members(activity_id)

    return render_template(
        "activity_scores.html",
        members=members,
        activity_id=activity_id
    )


# ==========================================
# OCR ATTENDANCE (LAZY-LOADED ON REQUEST)
# ==========================================

@app.route("/ocr", methods=["GET", "POST"])
def ocr():
    if request.method == "POST":
        file = request.files.get("attendance")

        if file and file.filename != "":
            os.makedirs("uploads", exist_ok=True)
            filepath = os.path.join("uploads", file.filename)
            file.save(filepath)

            try:
                from PIL import Image
                with Image.open(filepath) as img:
                    if img.mode != "RGB":
                        img = img.convert("RGB")
                    img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                    img.save(filepath, "JPEG", quality=85, optimize=True)
            except Exception as resize_err:
                print(f"Resize skipped: {resize_err}")

            try:
                import easyocr
                reader = easyocr.Reader(['en'], gpu=False)
                results = reader.readtext(filepath)
            except Exception as ocr_err:
                return render_template("ocr_upload.html", error=f"OCR scan failed: {ocr_err}")

            matches = []

            for result in results:
                text = result[1].strip()
                if len(text) < 3:
                    continue

                match = find_best_match(text)
                matches.append({
                    "ocr_name": text,
                    "match": match
                })

            return render_template(
                "ocr_results.html",
                matches=matches
            )

    return render_template("ocr_upload.html")


# ==========================================
# SAVE OCR ATTENDANCE
# ==========================================

@app.route("/save_attendance", methods=["POST"])
def save_ocr_attendance():
    activity_id = int(request.form["activity_id"])

    for key in request.form:
        if key.startswith("member_"):
            member_id = int(key.replace("member_", ""))
            save_attendance(
                activity_id,
                member_id
            )

    return redirect(f"/activities/{activity_id}")


# ==========================================
# LEADERBOARD & EXPORT (OVERALL & MONTHLY)
# ==========================================

@app.route("/leaderboard")
def leaderboard():
    selected_month = request.args.get("month", "all")
    available_months = get_available_months()
    leaderboard_data = get_leaderboard(selected_month)

    if selected_month == "all":
        month_label = "Overall (All-Time)"
    else:
        try:
            month_label = datetime.strptime(selected_month, "%Y-%m").strftime("%B %Y")
        except Exception:
            month_label = selected_month

    return render_template(
        "leaderboard.html",
        leaderboard=leaderboard_data,
        available_months=available_months,
        selected_month=selected_month,
        month_label=month_label
    )


@app.route("/export-leaderboard")
def export_leaderboard():
    selected_month = request.args.get("month", "all")
    leaderboard_data = get_leaderboard(selected_month)
    
    if selected_month == "all":
        file_suffix = "Overall_Standings"
    else:
        try:
            file_suffix = datetime.strptime(selected_month, "%Y-%m").strftime("%B_%Y")
        except Exception:
            file_suffix = selected_month

    rows = []
    for item in leaderboard_data:
        rows.append({
            "Rank": item.get("Rank", ""),
            "Full Name": item.get("FullName", ""),
            "Gender": item.get("Gender", ""),
            "Phone Number": item.get("PhoneNumber", ""),
            "Email": item.get("Email", ""),
            "Total Score (Pts)": item.get("TotalScore", 0),
            "Activities Count": item.get("ActivitiesCount", 0)
        })
    
    df = pd.DataFrame(rows)
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    df.to_excel(temp.name, index=False)
    
    return send_file(
        temp.name,
        as_attachment=True,
        download_name=f"DrivenSync_Leaderboard_{file_suffix}.xlsx"
    )


# ==========================================
# RUN
# ==========================================

if __name__ == "__main__":
    print("\n=======================================================")
    print(" DrivenSync Server is Ready!")
    print(" Open in your browser: http://127.0.0.1:5000")
    print("=======================================================\n")
    app.run(host="0.0.0.0", port=5000, debug=True)