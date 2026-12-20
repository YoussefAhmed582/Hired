from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from backend.api_proxy import router as api_router

app = FastAPI(
    title="Hired Platform",
    description="Job search and recruitment platform"
)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates
templates = Jinja2Templates(directory="templates")

# Include API proxy routes
app.include_router(api_router)

# ========== HTML ROUTES ==========

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {})

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {})

@app.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    return templates.TemplateResponse(request, "signup.html", {})

@app.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    return templates.TemplateResponse(request, "profile.html", {})

@app.get("/browse-jobs", response_class=HTMLResponse)
async def browse_jobs_page(request: Request):
    return templates.TemplateResponse(request, "browse-jobs.html", {})

@app.get("/job-details", response_class=HTMLResponse)
async def job_details_page(request: Request):
    return templates.TemplateResponse(request, "job-details.html", {})

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request):
    return templates.TemplateResponse(request, "dashboard.html", {})

@app.get("/wishlist", response_class=HTMLResponse)
async def wishlist_page(request: Request):
    return templates.TemplateResponse(request, "wishlist.html", {})

@app.get("/about-us", response_class=HTMLResponse)
async def about_page(request: Request):
    return templates.TemplateResponse(request, "about-us.html", {})

# Health check
@app.get("/health")
async def health():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=5000, reload=True)
