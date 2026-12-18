import io, re, zipfile

SKILLS = ["python","java","javascript","typescript","react","node","sql","aws","lambda","s3","dynamodb",
          "docker","kubernetes","terraform","git","linux","rest","flask","django","html","css",
          "machine learning","nlp","pandas","excel","communication","leadership"]

def text_of(data, name):
    if name.lower().endswith(".pdf"):
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode()
    return re.sub(r"<[^>]+>", "", xml.replace("</w:p>", "\n"))

ALIASES = {"node": ["node", "nodejs"], "react": ["react", "reactjs"], "sql": ["sql", "mysql", "postgresql", "sqlite"],
           "javascript": ["javascript", "js"], "kubernetes": ["kubernetes", "k8s"]}

def has(word, low):
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", low)

def skills_in(text):
    low = text.lower()
    found = []
    for s in SKILLS:
        if s == "rest":  # the everyday word "rest" is not a skill
            hit = has("REST", text) or re.search(r"\brest(ful\b|[ -]apis?\b)", low)
        else:
            hit = any(has(w, low) for w in ALIASES.get(s, [s]))
        if hit: found.append(s)
    return found

def years_in(text):
    """Only counts years that are stated as experience, so ages and dates are ignored."""
    low = text.lower()
    n = r"(\d{1,2})(?:\.\d)?\+?\s*(?:years?|yrs?)"
    hits = re.findall(n + r"(?:\s+of)?(?:[ \t]+[\w-]+){0,3}?[ \t]+experience", low)
    hits += re.findall(r"experience[ \t]*(?:of|:|-)?[ \t]*" + n, low)
    return max(map(int, hits), default=0)

def rank(found, years, job):
    wanted = skills_in(job)
    matched = [s for s in wanted if s in found]
    fit = len(matched) / len(wanted) if wanted else 0
    return {"matched": matched, "missing": [s for s in wanted if s not in found],
            "score": round(80 * fit + 20 * min(years, 5) / 5)}

def analyze(text, job):
    found = skills_in(text)
    years = years_in(text)
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phone = re.search(r"\+?\d[\d \-]{8,13}\d", text)
    first = next((l.strip() for l in text.splitlines() if l.strip()), "Unknown")
    return {"name": first[:60], "email": email.group() if email else "",
            "phone": phone.group() if phone else "", "skills": found, "years": years, **rank(found, years, job)}
