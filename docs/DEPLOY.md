# Publishing the dashboard

The project currently contains a runnable Streamlit app, but it has **not** been deployed publicly.

## Deploy with Streamlit Community Cloud

1. Create a GitHub repository and upload the contents of this project folder (not the ZIP file itself).
2. Confirm `app.py`, `requirements.txt`, and `data/processed/orders_dashboard.csv` are in the repository.
3. Open https://share.streamlit.io/ and sign in with the GitHub account that owns the repository.
4. Choose **Create app**, select the repository, branch, and `app.py` as the main file.
5. Deploy. Streamlit will provide the public app URL after a successful build.

## Important privacy choice

The repository includes raw and cleaned project data. Before making the GitHub repository public, confirm that the dataset is permitted to be shared publicly. If not, remove `data/raw/` and use a private repository / access-controlled hosting arrangement.

## Local preview

```bash
pip install -r requirements.txt
streamlit run app.py
```

No GitHub or Streamlit account was connected during this build, so no public URL has been created or claimed.
