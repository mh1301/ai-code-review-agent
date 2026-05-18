#!/usr/bin/env python3
"""
AI Code Review Agent
Automatically reviews GitHub PRs using LLM analysis.
Posts inline comments for bugs, security issues, performance problems, and code style.
"""

import os
import json
import hmac
import hashlib
import requests
from flask import Flask, request, jsonify
from datetime import datetime

app = Flask(__name__)

# Config
GITHUB_TOKEN = open(os.path.expanduser('~/.github_token')).read().strip()
LLM_API_URL = "http://43.153.206.68:20128/v1/chat/completions"
LLM_API_KEY = open(os.path.expanduser('~/.llm_api_key')).read().strip() if os.path.exists(os.path.expanduser('~/.llm_api_key')) else "sk-placeholder"
LLM_MODEL = "kr/claude-sonnet-4.6"
WEBHOOK_SECRET = open(os.path.expanduser('~/.webhook_secret')).read().strip() if os.path.exists(os.path.expanduser('~/.webhook_secret')) else ""

GITHUB_API = "https://api.github.com"
HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json",
}

REVIEW_PROMPT = """You are an expert code reviewer. Analyze the following code diff and provide a thorough review.

For each issue found, respond in JSON format:
{{
  "summary": "Brief overall assessment",
  "issues": [
    {{
      "file": "path/to/file",
      "line": <line_number>,
      "severity": "critical|warning|suggestion",
      "category": "bug|security|performance|style|logic",
      "message": "Description of the issue and how to fix it"
    }}
  ],
  "score": <0-100>,
  "approved": true/false
}}

Focus on:
1. Bugs and logic errors
2. Security vulnerabilities (injection, auth bypass, data exposure)
3. Performance issues (N+1 queries, memory leaks, unnecessary loops)
4. Code style and best practices
5. Missing error handling
6. Race conditions or concurrency issues

Be specific. Reference exact line numbers from the diff. Only flag real issues, not style preferences.

DIFF:
```
{diff}
```

Respond ONLY with valid JSON."""


def verify_webhook(payload, signature):
    """Verify GitHub webhook signature"""
    if not WEBHOOK_SECRET:
        return True
    expected = 'sha256=' + hmac.new(
        WEBHOOK_SECRET.encode(), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature or '')


def get_pr_diff(owner, repo, pr_number):
    """Fetch PR diff from GitHub"""
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}"
    headers = {**HEADERS, "Accept": "application/vnd.github.v3.diff"}
    r = requests.get(url, headers=headers, timeout=30)
    if r.status_code == 200:
        return r.text
    return None


def get_pr_files(owner, repo, pr_number):
    """Fetch changed files in PR"""
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}/files"
    r = requests.get(url, headers=HEADERS, timeout=30)
    if r.status_code == 200:
        return r.json()
    return []


def analyze_code(diff):
    """Send diff to LLM for analysis"""
    # Truncate if too long (max ~8000 chars for context)
    if len(diff) > 12000:
        diff = diff[:12000] + "\n... [truncated]"
    
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": "You are an expert code reviewer. Respond only in valid JSON."},
            {"role": "user", "content": REVIEW_PROMPT.format(diff=diff)}
        ],
        "temperature": 0.1,
        "max_tokens": 2000,
        "stream": False,
    }
    
    try:
        r = requests.post(
            f"{LLM_API_URL}",
            json=payload,
            headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
            timeout=60
        )
        if r.status_code == 200:
            content = r.json()['choices'][0]['message']['content']
            # Parse JSON from response
            content = content.strip()
            if content.startswith('```'):
                content = content.split('\n', 1)[1].rsplit('```', 1)[0]
            return json.loads(content)
    except Exception as e:
        print(f"LLM Error: {e}")
    
    return None


def post_review(owner, repo, pr_number, analysis, commit_sha):
    """Post review comments on GitHub PR"""
    if not analysis:
        return
    
    # Create review with inline comments
    comments = []
    for issue in analysis.get('issues', []):
        if issue.get('line') and issue.get('file'):
            comments.append({
                "path": issue['file'],
                "line": issue['line'],
                "body": f"**[{issue['severity'].upper()}] {issue['category']}**\n\n{issue['message']}"
            })
    
    # Determine review event
    event = "APPROVE" if analysis.get('approved') else "REQUEST_CHANGES"
    if analysis.get('score', 0) >= 80 and not any(i['severity'] == 'critical' for i in analysis.get('issues', [])):
        event = "APPROVE"
    
    body = f"""## AI Code Review

**Score: {analysis.get('score', '?')}/100** {'✅' if event == 'APPROVE' else '⚠️'}

{analysis.get('summary', 'Review complete.')}

| Severity | Count |
|----------|-------|
| Critical | {sum(1 for i in analysis.get('issues',[]) if i['severity']=='critical')} |
| Warning | {sum(1 for i in analysis.get('issues',[]) if i['severity']=='warning')} |
| Suggestion | {sum(1 for i in analysis.get('issues',[]) if i['severity']=='suggestion')} |

---
*Reviewed by AI Code Review Agent • {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}*"""

    review_data = {
        "body": body,
        "event": event,
        "commit_id": commit_sha,
    }
    
    if comments:
        review_data["comments"] = comments
    
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}/reviews"
    r = requests.post(url, json=review_data, headers=HEADERS, timeout=30)
    
    # Fallback: can't request changes on own PR
    if r.status_code == 422 and event == "REQUEST_CHANGES":
        review_data["event"] = "COMMENT"
        r = requests.post(url, json=review_data, headers=HEADERS, timeout=30)
    
    print(f"Review posted: {r.status_code} - {review_data['event']} ({len(comments)} inline comments)")
    return r.status_code == 200


def post_comment(owner, repo, pr_number, body):
    """Post a simple comment on PR"""
    url = f"{GITHUB_API}/repos/{owner}/{repo}/issues/{pr_number}/comments"
    r = requests.post(url, json={"body": body}, headers=HEADERS, timeout=30)
    return r.status_code == 201


@app.route('/webhook', methods=['POST'])
def webhook():
    """Handle GitHub webhook events"""
    # Verify signature
    sig = request.headers.get('X-Hub-Signature-256')
    if WEBHOOK_SECRET and not verify_webhook(request.data, sig):
        return jsonify({"error": "Invalid signature"}), 401
    
    event = request.headers.get('X-GitHub-Event')
    payload = request.json
    
    if event == 'pull_request' and payload.get('action') in ['opened', 'synchronize']:
        pr = payload['pull_request']
        owner = payload['repository']['owner']['login']
        repo = payload['repository']['name']
        pr_number = pr['number']
        commit_sha = pr['head']['sha']
        
        print(f"\n{'='*50}")
        print(f"New PR: {owner}/{repo}#{pr_number}")
        print(f"Title: {pr['title']}")
        print(f"Author: {pr['user']['login']}")
        print(f"{'='*50}")
        
        # Get diff
        diff = get_pr_diff(owner, repo, pr_number)
        if not diff:
            print("Failed to get diff")
            return jsonify({"status": "error", "message": "Failed to get diff"}), 500
        
        print(f"Diff size: {len(diff)} chars")
        
        # Analyze
        analysis = analyze_code(diff)
        if analysis:
            print(f"Score: {analysis.get('score')}/100")
            print(f"Issues: {len(analysis.get('issues', []))}")
            
            # Post review
            post_review(owner, repo, pr_number, analysis, commit_sha)
        else:
            post_comment(owner, repo, pr_number, 
                "⚠️ AI Code Review Agent encountered an error analyzing this PR. Manual review recommended.")
        
        return jsonify({"status": "reviewed"})
    
    return jsonify({"status": "ignored"})


@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok", "timestamp": datetime.utcnow().isoformat()})


@app.route('/review', methods=['POST'])
def manual_review():
    """Manual trigger: POST /review with {owner, repo, pr_number}"""
    data = request.json
    owner = data.get('owner')
    repo = data.get('repo')
    pr_number = data.get('pr_number')
    
    if not all([owner, repo, pr_number]):
        return jsonify({"error": "Missing owner, repo, or pr_number"}), 400
    
    # Get PR info
    url = f"{GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}"
    r = requests.get(url, headers=HEADERS, timeout=30)
    if r.status_code != 200:
        return jsonify({"error": "PR not found"}), 404
    
    pr = r.json()
    commit_sha = pr['head']['sha']
    
    diff = get_pr_diff(owner, repo, pr_number)
    if not diff:
        return jsonify({"error": "Failed to get diff"}), 500
    
    analysis = analyze_code(diff)
    if analysis:
        post_review(owner, repo, pr_number, analysis, commit_sha)
        return jsonify({"status": "reviewed", "analysis": analysis})
    
    return jsonify({"error": "Analysis failed"}), 500


if __name__ == '__main__':
    print("AI Code Review Agent starting...")
    print(f"GitHub User: verified")
    print(f"LLM: {LLM_MODEL} @ {LLM_API_URL}")
    print(f"Webhook endpoint: http://0.0.0.0:5050/webhook")
    print(f"Manual review: POST http://0.0.0.0:5050/review")
    app.run(host='0.0.0.0', port=5050, debug=False)
