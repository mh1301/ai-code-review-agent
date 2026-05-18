# AI Code Review Agent

Autonomous AI-powered code review agent that automatically analyzes GitHub Pull Requests and posts detailed review comments.

## Features

- **Automatic PR Review**: Triggered via GitHub webhook on PR open/update
- **Multi-Category Analysis**: Bugs, security vulnerabilities, performance issues, code style
- **Inline Comments**: Posts comments directly on the problematic lines
- **Severity Scoring**: 0-100 score with critical/warning/suggestion levels
- **Manual Trigger**: API endpoint for on-demand review of any PR
- **LLM-Powered**: Uses local LLM (configurable) for deep code understanding

## Architecture

```
GitHub PR → Webhook → Agent (Flask) → LLM Analysis → GitHub Review Comments
```

## Setup

1. Set GitHub PAT in `~/.github_token`
2. Set LLM API key in `~/.llm_api_key`
3. Install dependencies: `pip install -r requirements.txt`
4. Run: `python main.py` (or `gunicorn main:app -b 0.0.0.0:5050`)
5. Configure GitHub webhook URL: `http://<server>:5050/webhook`

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/webhook` | POST | GitHub webhook receiver |
| `/review` | POST | Manual review trigger |
| `/health` | GET | Health check |

## Manual Review

```bash
curl -X POST http://localhost:5050/review \
  -H "Content-Type: application/json" \
  -d '{"owner": "user", "repo": "myrepo", "pr_number": 1}'
```

## Review Output

The agent posts a structured review on the PR:
- Overall score (0-100)
- Summary assessment
- Inline comments on specific lines with severity tags
- Approve or Request Changes decision

## Tech Stack

- Python + Flask (webhook server)
- LLM API (configurable - local or cloud)
- GitHub REST API v3
- Gunicorn (production server)

## Token Usage

~50K-200K tokens per PR review depending on diff size.
Average: ~100 reviews/day = ~10M tokens/day for active team.

## License

MIT
