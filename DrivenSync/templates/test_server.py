from flask import Flask
from database import get_member_count

app = Flask(__name__)

@app.route("/")
def home():
    try:
        count = get_member_count()
        return f"<h1 style='color:green; font-family:sans-serif;'>DrivenSync is Live! Total Members: {count}</h1>"
    except Exception as e:
        return f"<h1 style='color:red;'>Database error: {e}</h1>"

if __name__ == "__main__":
    print("Testing server on http://127.0.0.1:5050 ...")
    app.run(host="127.0.0.1", port=5050, debug=False)