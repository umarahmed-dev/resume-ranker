"""Run from the project folder: python -m unittest discover tests  (needs backend/requirements.txt and boto3)."""
import json, os, sys, unittest
from unittest.mock import MagicMock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ.update(AWS_REGION="ap-south-1", AWS_DEFAULT_REGION="ap-south-1", USERS="u", RESUMES="r",
                  BUCKET="b", JWT_SECRET="x" * 32)
import app, jwt
from analyze import analyze

def call(method, path, body=None, user=None):
    headers = {"authorization": "Bearer " + jwt.encode({"sub": user}, "x" * 32, "HS256")} if user else {}
    res = app.handler({"requestContext": {"http": {"method": method}}, "rawPath": path,
                       "headers": headers, "body": json.dumps(body) if body else None}, None)
    return res["statusCode"], json.loads(res["body"])

class Scoring(unittest.TestCase):
    def test_age_and_plain_rest_are_ignored(self):
        r = analyze("Ravi\nI am 22 years old, with the rest of the team", "REST")
        self.assertEqual((r["years"], r["matched"]), (0, []))

    def test_aliases_and_experience(self):
        r = analyze("Asha\n3 years of experience. NodeJS, PostgreSQL, REST APIs", "node, sql, REST")
        self.assertEqual((r["years"], r["score"]), (3, 92))

class Access(unittest.TestCase):
    def setUp(self):
        app.users, app.resumes = MagicMock(), MagicMock()

    def test_missing_token(self):
        self.assertEqual(call("GET", "/resumes")[0], 401)

    def test_wrong_password(self):
        app.users.get_item.return_value = {}
        self.assertEqual(call("POST", "/login", {"email": "a@b.com", "password": "password1"})[0], 401)

    def test_locked_account(self):
        app.users.get_item.return_value = {"Item": {"locked_until": 9999999999}}
        self.assertEqual(call("POST", "/login", {"email": "a@b.com", "password": "password1"})[0], 429)

    def test_bad_input(self):
        self.assertEqual(call("POST", "/login", {"email": 5, "password": "password1"})[0], 400)

    def test_other_users_file(self):
        self.assertEqual(call("POST", "/analyze", {"key": "b@b.com/1/cv.pdf"}, "a@b.com")[0], 403)

    def test_wrong_file_type(self):
        self.assertEqual(call("POST", "/upload-url", {"filename": "cv.exe"}, "a@b.com")[0], 400)

if __name__ == "__main__":
    unittest.main()
