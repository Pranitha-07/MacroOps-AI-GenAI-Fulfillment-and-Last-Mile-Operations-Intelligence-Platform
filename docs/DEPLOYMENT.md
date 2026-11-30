# Deploy to Streamlit Community Cloud

**Live app:** https://macroops-ai-pranitha.streamlit.app/

Use these steps to redeploy or to deploy your own copy. Menu names may differ slightly.

1. Push this repository to GitHub (include `data/`, `models/`, `docs/sops/` and `requirements.txt`).
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Choose **Create app** and then deploy from an existing repository.
4. Set repository to your repo, branch `main`, main file path `frontend/app.py`.
5. Open **Advanced settings** and choose Python **3.11**.
6. Optional: in **Secrets**, add
   ```toml
   GEMINI_API_KEY = "your-key"
   ```
   Skip this to run in rule-based mode.
7. Click **Deploy**. The first start installs packages and may take a few minutes.

## Check after deploying
- Dashboard shows 100,000 orders.
- The copilot answers the inventory discrepancy question.
- Predictive Intelligence returns a probability.

## Notes
- If the saved model cannot be loaded, the app retrains it on first use.
- `data/exception_log.csv` is lost when the app restarts. Use a database for real use.
- A public app has no login: anyone with the link can approve exceptions, and with a key set, can use your Gemini quota. Restrict viewers in the app settings if needed.
- Never commit keys. `.env` and `.streamlit/secrets.toml` are in `.gitignore`.

## Troubleshooting
| Problem | Fix |
|---|---|
| `ModuleNotFoundError` | Check `requirements.txt` is at the repository root |
| Install fails | Confirm Python 3.11 or newer is selected |
| App runs out of memory | Reduce data size or the cache `max_entries` in `frontend/ui.py` |
