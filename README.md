# AI-Based Resume Ranking and Candidate Filtering Platform

## Project overview
A cloud-based, AI-driven platform that automates resume screening and candidate evaluation on AWS.
Users register and log in (JWT and bcrypt) and upload resumes from a React (Vite, Tailwind) app directly
to Amazon S3 using pre-signed URLs. AWS Lambda functions behind API Gateway parse each resume, extract
skills and candidate details, and store the results with upload history in DynamoDB. The results appear
on an interactive dashboard with a chatbot assistant. CloudWatch monitors the system and AWS SAM deploys
the serverless backend.

> In this version the "AI" part and the chatbot are rule-based text matching, not a trained model.

## Problem statement
Recruiters receive thousands of resumes, and screening them by hand is slow, repetitive and error prone.
Many hiring systems also lack real-time processing, secure document storage, centralized candidate history
and intelligent assistance. This project is a scalable, secure, serverless platform that uploads, parses
and analyzes resumes, stores candidate data safely and gives recruiters fast insights.

## Objective 1: AWS services in the platform
| Service | Role |
|---|---|
| S3 | Private, encrypted storage for resume files |
| Lambda | Python code for login, parsing, scoring and chat (one function, routed by path) |
| API Gateway (HTTP API) | Public HTTPS entry point, CORS and request throttling |
| DynamoDB | Users, saved job requirements, candidate results and upload history |
| IAM | The Lambda role can access only this project's tables, bucket and logs |
| CloudWatch | Request logs (14 days), error alarm and slow-response alarm |
| AWS SAM | Defines and deploys the backend from `template.yaml` |

## Objective 2: Serverless resume processing flow
```mermaid
flowchart LR
  U[React app] -->|HTTPS and JWT| G[API Gateway] --> L[Lambda]
  U -->|pre-signed POST| S[(S3)]
  L -->|read file| S
  L --> D[(DynamoDB)]
  L --> C[CloudWatch]
  L -. permissions .- I[IAM role]
```
1. The app asks `/upload-url` for a pre-signed URL, valid for 5 minutes.
2. The browser uploads the PDF or DOCX straight to S3.
3. The app calls `/analyze`. Lambda reads the file and extracts text.
4. Lambda finds name, email, phone, skills and years of experience, then scores them.
5. The result is saved in DynamoDB and shown on the dashboard.

## Objective 3: Secure upload and authentication
- Passwords are hashed with bcrypt; sessions use JWTs that expire after 8 hours.
- Five wrong passwords lock an account for 15 minutes.
- The bucket blocks public access; uploads are limited to PDF/DOCX names and 5 MB.
- Each user's files and results are kept separate.

## Objective 4: Candidate insights
- Score: 80 points for required skills matched, 20 for experience (capped at 5 years).
- Experience counts only when stated, for example "3 years of experience".
- Tabs: Candidates, Compare (up to 3 side by side), Upload history, Add resume, Job requirements, Assistant.
- Type REST in capitals (or "REST API") in job requirements. Edit the skill list in `backend/analyze.py`.

## Objective 5: Performance, security and reliability
Automated tests (no AWS account needed), after installing `backend/requirements.txt` and `boto3`:

    python -m unittest discover tests

Checks to run after deployment (record your own results):

| Check | Expected | Result |
|---|---|---|
| Request without token; wrong password | 401 | |
| Sixth login attempt after five wrong ones | 429 | |
| Non-PDF/DOCX file, or over 5 MB | Rejected | |
| User B opens user A's data | Not possible | |
| Response time of `/analyze` (first and later calls) | Under 5 s | |
| Force a Lambda error | Error alarm changes state | |

Logs Insights query for response times:

    filter ispresent(ms) | stats avg(ms), pct(ms, 95), count() by route

**Production readiness: not yet.** It is suitable for a demo or project submission. Before real use, move
the JWT secret to Secrets Manager, verify email addresses, send alarm notifications, add a data retention
policy, support scanned resumes (for example with Amazon Textract) and have scoring reviewed by a person,
since keyword matching can miss good candidates.

## Objective 6: Build and deploy
Needs AWS CLI, SAM CLI, Docker and Node 20+.

    aws configure                      # region: ap-south-1
    sam build --use-container
    sam deploy --guided                # set JwtSecret to 32+ random characters
    cd frontend
    cp .env.example .env               # paste the ApiUrl output
    npm install && npm run dev         # http://localhost:5173

To host the site, run `npm run build`, upload the contents of `dist` to AWS Amplify Hosting, then run
`sam deploy --guided` again with AllowedOrigin set to the Amplify URL.

## API
POST /register, /login, /upload-url, /analyze, /rescore, /chat; GET /resumes, /job; DELETE /resumes/{id}

## Cost
Services bill by usage. Set an AWS Budgets alert. To clean up, empty the S3 bucket, then run `sam delete`.
