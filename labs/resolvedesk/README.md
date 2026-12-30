# ResolveDesk course code

Needs Python 3.11 or newer.

    python3 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    pytest                           # runs offline, spends nothing

Run the local enterprise mocks:

    uvicorn mock_enterprise:app --port 9000

Real Claude calls need `ANTHROPIC_API_KEY` and are billed. Set a spend limit first.
`agent_sdk_demo.py` also needs `pip install claude-agent-sdk`.

These files are the building blocks. Joining them into one service is the course project.
