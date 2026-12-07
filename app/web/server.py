"""Serve the browser workspace on the existing allowed UI origin (8501).
Local only. The original API and all write guards remain intact.
"""
from pathlib import Path
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from app.api.main import create_app
from app import db

from app.web.workspace import router

app = create_app(include_root=False)
app.include_router(router, prefix="/api/v1")
assets = Path(__file__).parent / 'static'
landing = Path(__file__).parent / 'landing'
app.mount('/site', StaticFiles(directory=landing), name='site')
app.mount('/workspace', StaticFiles(directory=assets, html=True), name='workspace')

@app.get('/ui', include_in_schema=False)
def workspace():
    return RedirectResponse('/workspace/')

@app.get('/invitation-template.csv', include_in_schema=False)
def template():
    return FileResponse(db.PROJECT_ROOT / 'data/demo/invitations_200.csv', media_type='text/csv', filename='invitations_200.csv')

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(landing / "index.html", media_type="text/html")
