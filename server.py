import json
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import db

HTML_DIR = os.path.dirname(os.path.abspath(__file__))

VALID_STAGE = ('临摹', '半创作', '独立创作')
VALID_SELF_RATING = ('优', '良', '中', '差')
VALID_SUBJECT = ('山水', '花鸟', '人物', '抽象')
VALID_RATING = ('A', 'B', 'C', 'D')
VALID_TARGET_TYPE = ('copy', 'original')

def validate(value, allowed, field_name):
    if value not in allowed:
        raise ValueError(f"{field_name} 必须是 {'/'.join(allowed)} 之一")

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send(self, code, body, content_type="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data, ensure_ascii=False))

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        return {}

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            fp = os.path.join(HTML_DIR, "index.html")
            with open(fp, "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
            return

        if path == "/api/students":
            rows = db.query_all("SELECT * FROM students ORDER BY id DESC")
            self._json(rows)
            return

        m = __import__("re").match(r"^/api/students/(\d+)$", path)
        if m:
            sid = int(m.group(1))
            row = db.query_one("SELECT * FROM students WHERE id=?", (sid,))
            if row:
                self._json(row)
            else:
                self._json({"error": "not found"}, 404)
            return

        m = __import__("re").match(r"^/api/students/(\d+)/stats$", path)
        if m:
            sid = int(m.group(1))
            copies = db.query_all(
                "SELECT c.*, r.teacher_name AS review_teacher, r.comment AS review_comment, r.rating AS review_rating "
                "FROM copy_assignments c LEFT JOIN teacher_reviews r "
                "ON r.target_type='copy' AND r.target_id=c.id "
                "WHERE c.student_id=? ORDER BY c.copy_date DESC", (sid,))
            originals = db.query_all(
                "SELECT o.*, r.teacher_name AS review_teacher, r.comment AS review_comment, r.rating AS review_rating "
                "FROM original_works o LEFT JOIN teacher_reviews r "
                "ON r.target_type='original' AND r.target_id=o.id "
                "WHERE o.student_id=? ORDER BY o.completion_date DESC", (sid,))
            ratings = db.query_all(
                "SELECT r.rating FROM teacher_reviews r "
                "JOIN copy_assignments c ON r.target_type='copy' AND r.target_id=c.id "
                "WHERE c.student_id=? "
                "UNION ALL "
                "SELECT r.rating FROM teacher_reviews r "
                "JOIN original_works o ON r.target_type='original' AND r.target_id=o.id "
                "WHERE o.student_id=?", (sid, sid))
            grade_map = {"A": 4, "B": 3, "C": 2, "D": 1}
            nums = [grade_map.get(r["rating"], 0) for r in ratings]
            avg = round(sum(nums) / len(nums), 2) if nums else None
            count_map = {}
            for r in ratings:
                rt = r["rating"]
                count_map[rt] = count_map.get(rt, 0) + 1
            self._json({
                "copies": copies,
                "originals": originals,
                "total_reviews": len(ratings),
                "average_rating": avg,
                "rating_counts": count_map
            })
            return

        if path == "/api/copies":
            sid = qs.get("student_id", [None])[0]
            if sid:
                rows = db.query_all(
                    "SELECT c.*, s.nickname FROM copy_assignments c "
                    "JOIN students s ON c.student_id=s.id "
                    "WHERE c.student_id=? ORDER BY c.copy_date DESC", (int(sid),))
            else:
                rows = db.query_all(
                    "SELECT c.*, s.nickname FROM copy_assignments c "
                    "JOIN students s ON c.student_id=s.id "
                    "ORDER BY c.copy_date DESC")
            self._json(rows)
            return

        if path == "/api/originals":
            sid = qs.get("student_id", [None])[0]
            if sid:
                rows = db.query_all(
                    "SELECT o.*, s.nickname FROM original_works o "
                    "JOIN students s ON o.student_id=s.id "
                    "WHERE o.student_id=? ORDER BY o.completion_date DESC", (int(sid),))
            else:
                rows = db.query_all(
                    "SELECT o.*, s.nickname FROM original_works o "
                    "JOIN students s ON o.student_id=s.id "
                    "ORDER BY o.completion_date DESC")
            self._json(rows)
            return

        if path == "/api/reviews":
            tt = qs.get("target_type", [None])[0]
            ti = qs.get("target_id", [None])[0]
            sql = "SELECT * FROM teacher_reviews WHERE 1=1"
            params = []
            if tt:
                sql += " AND target_type=?"
                params.append(tt)
            if ti:
                sql += " AND target_id=?"
                params.append(int(ti))
            sql += " ORDER BY created_at DESC"
            self._json(db.query_all(sql, params))
            return

        self._json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        data = self._read_body()

        try:
            if path == "/api/students":
                validate(data["stage"], VALID_STAGE, "学习阶段")
                rid = db.execute(
                    "INSERT INTO students(nickname,stage,join_date) VALUES(?,?,?)",
                    (data["nickname"], data["stage"], data["join_date"]))
                self._json({"id": rid}, 201)
                return

            if path == "/api/copies":
                validate(data["self_rating"], VALID_SELF_RATING, "临摹质量自评")
                rid = db.execute(
                    "INSERT INTO copy_assignments(student_id,reference_name,copy_date,self_rating) VALUES(?,?,?,?)",
                    (data["student_id"], data["reference_name"], data["copy_date"], data["self_rating"]))
                self._json({"id": rid}, 201)
                return

            if path == "/api/originals":
                validate(data["subject"], VALID_SUBJECT, "题材")
                rid = db.execute(
                    "INSERT INTO original_works(student_id,subject,completion_date,image_url) VALUES(?,?,?,?)",
                    (data["student_id"], data["subject"], data["completion_date"], data.get("image_url", "")))
                self._json({"id": rid}, 201)
                return

            if path == "/api/reviews":
                validate(data["target_type"], VALID_TARGET_TYPE, "点评对象类型")
                validate(data["rating"], VALID_RATING, "综合评级")
                teacher_name = data.get("teacher_name", "").strip()
                if not teacher_name:
                    raise ValueError("老师姓名不能为空")
                rid = db.execute(
                    "INSERT OR REPLACE INTO teacher_reviews(teacher_name,target_type,target_id,comment,rating,created_at) "
                    "VALUES(?,?,?,?,?,datetime('now','localtime'))",
                    (teacher_name, data["target_type"], data["target_id"], data["comment"], data["rating"]))
                self._json({"id": rid}, 201)
                return

            self._json({"error": "not found"}, 404)
        except Exception as e:
            self._json({"error": str(e)}, 400)

def main():
    db.init_db()
    server = HTTPServer(("127.0.0.1", 7831), Handler)
    print("水墨画培训班管理系统已启动 → http://localhost:7831")
    server.serve_forever()

if __name__ == "__main__":
    main()
