import json, os, time, uuid, re
import boto3, bcrypt, jwt
from botocore.config import Config
from boto3.dynamodb.conditions import Key
from analyze import analyze, text_of, rank, skills_in

REGION = os.environ["AWS_REGION"]
db = boto3.resource("dynamodb")
users, resumes = db.Table(os.environ["USERS"]), db.Table(os.environ["RESUMES"])
s3 = boto3.client("s3", endpoint_url=f"https://s3.{REGION}.amazonaws.com",
                  config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
BUCKET, SECRET = os.environ["BUCKET"], os.environ["JWT_SECRET"]
DEFAULT_JOB = "Python, AWS, Lambda, DynamoDB, React, Git"
MAX_FAILS, LOCK_SECONDS = 5, 900

class Fail(Exception):
    def __init__(self, code, msg): self.code, self.msg = code, msg

def out(code, body):
    return {"statusCode": code, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, default=int)}

def auth(event, path, body):
    email, pw = body.get("email"), body.get("password")
    if not isinstance(email, str) or not isinstance(pw, str):
        raise Fail(400, "Enter an email and a password.")
    email, pw = email.strip().lower(), pw.encode()
    if "@" not in email or not 8 <= len(pw) <= 72:
        raise Fail(400, "Enter a valid email and a password of 8 to 72 characters.")
    if path == "/register":
        try:
            users.put_item(Item={"email": email, "hash": bcrypt.hashpw(pw, bcrypt.gensalt()).decode()},
                           ConditionExpression="attribute_not_exists(email)")
        except users.meta.client.exceptions.ConditionalCheckFailedException:
            raise Fail(409, "That email is already registered. Log in instead.")
    else:
        user = users.get_item(Key={"email": email}).get("Item")
        if user and int(user.get("locked_until", 0)) > time.time():
            raise Fail(429, "Too many failed logins. Try again in 15 minutes.")
        if not user or not bcrypt.checkpw(pw, user["hash"].encode()):
            if user:
                fails = int(user.get("fails", 0)) + 1
                locked = int(time.time()) + LOCK_SECONDS if fails >= MAX_FAILS else 0
                users.update_item(Key={"email": email}, UpdateExpression="SET fails = :f, locked_until = :l",
                                  ExpressionAttributeValues={":f": 0 if locked else fails, ":l": locked})
            raise Fail(401, "Wrong email or password.")
        if user.get("fails") or user.get("locked_until"):
            users.update_item(Key={"email": email}, UpdateExpression="REMOVE fails, locked_until")
    return {"token": jwt.encode({"sub": email, "exp": int(time.time()) + 28800}, SECRET, "HS256")}

def history(owner):
    items, args = [], {"KeyConditionExpression": Key("owner").eq(owner)}
    while True:
        page = resumes.query(**args)
        items += page["Items"]
        if "LastEvaluatedKey" not in page: break
        args["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    return sorted(items, key=lambda r: r["score"], reverse=True)

def saved_job(owner):
    return users.get_item(Key={"email": owner}).get("Item", {}).get("job") or DEFAULT_JOB

def chat(q, rows):
    if not rows: return "Upload a resume first."
    q = q.lower()
    skills = skills_in(q)
    if skills:
        hits = [r["name"] for r in rows if all(s in r["skills"] for s in skills)]
        return f"With {', '.join(skills)}: {', '.join(hits) or 'no one yet'}."
    if re.search(r"top|best|rank", q):
        return "Top candidates: " + ", ".join(f"{r['name']} ({r['score']})" for r in rows[:3])
    return "Ask for the top candidates, or who knows a skill such as Python or AWS."

def route(event):
    method = event["requestContext"]["http"]["method"]
    path = event["rawPath"]
    if method == "OPTIONS": return {}  # browser preflight check, no login needed
    body = json.loads(event.get("body") or "{}")
    if not isinstance(body, dict) or any(not isinstance(v, str) for v in body.values()):
        raise Fail(400, "Invalid request.")
    if method == "POST" and path in ("/register", "/login"):
        return auth(event, path, body)
    try:
        token = event["headers"].get("authorization", "").removeprefix("Bearer ")
        owner = jwt.decode(token, SECRET, algorithms=["HS256"])["sub"]
    except jwt.PyJWTError:
        raise Fail(401, "Your session expired. Log in again.")
    if method == "POST" and path == "/upload-url":
        name = re.sub(r"[^\w.\-]", "_", body.get("filename", ""))[-80:]
        if not name.lower().endswith((".pdf", ".docx")): raise Fail(400, "Upload a PDF or DOCX file.")
        key = f"{owner}/{uuid.uuid4().hex}/{name}"
        return {"key": key, **s3.generate_presigned_post(BUCKET, key,
                Conditions=[["content-length-range", 1, 5_000_000]], ExpiresIn=300)}
    if method == "POST" and path == "/analyze":
        key = body.get("key", "")
        if not key.startswith(owner + "/"): raise Fail(403, "Not your file.")
        try: data = s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()
        except s3.exceptions.NoSuchKey: raise Fail(404, "Upload the file first.")
        try: text = text_of(data, key)
        except Exception: raise Fail(422, "Could not read that file.")
        if not text.strip(): raise Fail(422, "No text found. Scanned resumes are not supported.")
        item = {"owner": owner, "id": key.split("/")[1], "key": key, "file": key.split("/")[-1],
                "uploaded": int(time.time()), **analyze(text, saved_job(owner))}
        resumes.put_item(Item=item)
        return item
    if method == "GET" and path == "/job": return {"job": saved_job(owner)}
    if method == "POST" and path == "/rescore":
        job = body.get("job", "")[:2000]
        if not skills_in(job): raise Fail(400, "No recognised skills found. Try names such as Python or AWS.")
        users.update_item(Key={"email": owner}, UpdateExpression="SET job = :j", ExpressionAttributeValues={":j": job})
        for r in history(owner):
            r.update(rank(r["skills"], int(r["years"]), job))
            resumes.put_item(Item=r)
        return history(owner)
    if method == "GET" and path == "/resumes": return history(owner)
    if method == "POST" and path == "/chat": return {"reply": chat(body.get("message", ""), history(owner))}
    if method == "DELETE" and path.startswith("/resumes/"):
        k = {"owner": owner, "id": path.split("/")[-1]}
        item = resumes.get_item(Key=k).get("Item")
        if item:
            s3.delete_object(Bucket=BUCKET, Key=item["key"])
            resumes.delete_item(Key=k)
        return {"ok": True}
    raise Fail(404, "Not found.")

def handler(event, context):
    start = time.time()
    try: res = out(200, route(event))
    except Fail as e: res = out(e.code, {"error": e.msg})
    except json.JSONDecodeError: res = out(400, {"error": "Invalid request."})
    http = event["requestContext"]["http"]
    # One line per request for CloudWatch Logs Insights. No personal data.
    print(json.dumps({"method": http["method"], "route": "/" + event["rawPath"].split("/")[1],
                      "status": res["statusCode"], "ms": int((time.time() - start) * 1000)}))
    return res