
"""
Main application module for FastAPI-Refresher.

This module is responsible for:
1. Initialising the FastAPI application.
2. Managing database startup and shutdown.
3. Serving HTML pages using Jinja2 templates.
4. Exposing REST API endpoints for users and posts.
5. Handling HTTP errors and request validation errors.

The application uses:
- FastAPI for routing and request handling.
- SQLAlchemy AsyncSession for asynchronous database operations.
- Pydantic schemas for request validation and response serialization.
- Jinja2 for rendering HTML templates.
"""

# asynccontextmanager allows us to define application startup and shutdown logic
# using a single asynchronous context manager.
from contextlib import asynccontextmanager

# Import FastAPI's default exception handlers.
# We reuse these handlers for API requests so that API errors retain
# FastAPI's standard JSON error response format.
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)

# Core FastAPI classes and utilities:
# FastAPI: creates the application.
# HTTPException: raises HTTP errors such as 404 and 400.
# Request: provides access to the incoming HTTP request.
# status: provides readable HTTP status code constants.
# Depends: injects dependencies such as database sessions.
from fastapi import FastAPI, HTTPException, Request, status, Depends

# RequestValidationError is raised when incoming request data
# fails Pydantic validation.
from fastapi.exceptions import RequestValidationError

# JSONResponse allows us to return JSON-formatted HTTP responses.
from fastapi.responses import JSONResponse

# StaticFiles serves files that do not change dynamically,
# such as CSS, JavaScript, and default profile images.
from fastapi.staticfiles import StaticFiles

# Jinja2Templates allows FastAPI to render HTML pages using Jinja2 templates.
from fastapi.templating import Jinja2Templates

# StarletteHTTPException is the base HTTP exception class used by Starlette.
# We import it separately to register a handler that catches HTTP exceptions
# raised by both FastAPI and Starlette.
from starlette.exceptions import HTTPException as StarletteHTTPException

from .routers import users
from .routers import posts

# Import Pydantic schemas.
# These define the structure of incoming request data and outgoing responses.
from .schemas import (
    PostCreate,
    PostResponse,
    Token,
    UserCreate,
    PostUpdate,
    UserUpdate,
)

# Annotated allows us to combine Python type hints with FastAPI dependency
# injection information.
from typing import Annotated

# select is SQLAlchemy's modern query-building function.
# We use it to construct database SELECT statements.
from sqlalchemy import select, func

# Import the SQLAlchemy asynchronous database session.
# AsyncSession allows database operations to be awaited without blocking
# the application's event loop while waiting for database I/O.
from sqlalchemy.ext.asyncio import AsyncSession

# selectinload is an eager-loading strategy.
# It loads related database objects in an additional SELECT query,
# helping prevent unnecessary queries when accessing relationships.
from sqlalchemy.orm import selectinload

# Import the database models.
# User and Post represent the database tables and their relationships.
from .models import User, Post

# Import the models module so we can reference models.User and models.Post.
from fastapi_refresher import models

# Import the SQLAlchemy Base, database engine and get_db dependency.
# Base contains registered database models.
# engine manages database connections.
# get_db provides a database session to each request.
from .database import Base, engine, get_db

from fastapi_refresher.config import settings




@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Startup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    # Shutdown
    await engine.dispose()


app = FastAPI(lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/media", StaticFiles(directory="media"), name="media")

templates = Jinja2Templates(directory="templates")

# routers we have created 
# app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(posts.router, prefix="/api")
app.include_router(users.router, prefix="/api")

# # Register user-related endpoints and post-related endpoints
# app.include_router(posts.router)
# app.include_router(users.router) 


@app.get("/", include_in_schema=False, name="home")
@app.get("/posts", include_in_schema=False, name="posts")
async def home(request: Request, db: Annotated[AsyncSession, Depends(get_db)]):
    count_result = await db.execute(select(func.count()).select_from(models.Post))
    total = count_result.scalar() or 0

    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .order_by(models.Post.date_posted.desc())
        .limit(settings.posts_per_page),
    )
    posts = result.scalars().all()

    has_more = len(posts) < total

    return templates.TemplateResponse(
        request,
        "home.html",
        {
            "posts": posts,
            "title": "Home",
            "limit": settings.posts_per_page,
            "has_more": has_more,
        },
    )


@app.get("/posts/{post_id}", include_in_schema=False)
async def post_page(
    request: Request,
    post_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.id == post_id),
    )
    post = result.scalars().first()
    if post:
        title = post.title[:50]
        return templates.TemplateResponse(
            request,
            "post.html",
            {"post": post, "title": title},
        )
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")


@app.get("/users/{user_id}/posts", include_in_schema=False, name="user_posts")
async def user_posts_page(
    request: Request,
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    count_result = await db.execute(
        select(func.count())
        .select_from(models.Post)
        .where(models.Post.user_id == user_id),
    )
    total = count_result.scalar() or 0

    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.user_id == user_id)
        .order_by(models.Post.date_posted.desc())
        .limit(settings.posts_per_page),
    )
    posts = result.scalars().all()

    has_more = len(posts) < total

    return templates.TemplateResponse(
        request,
        "user_posts.html",
        {
            "posts": posts,
            "user": user,
            "title": f"{user.username}'s Posts",
            "limit": settings.posts_per_page,
            "has_more": has_more,
        },
    )


@app.get("/login", include_in_schema=False)
async def login_page(request: Request):
    return templates.TemplateResponse(
        request,
        "login.html",
        {"title": "Login"},
    )


@app.get("/register", include_in_schema=False)
async def register_page(request: Request):
    return templates.TemplateResponse(
        request,
        "register.html",
        {"title": "Register"},
    )


@app.get("/account", include_in_schema=False)
async def account_page(request: Request):
    return templates.TemplateResponse(
        request,
        "account.html",
        {"title": "Account"},
    )


@app.get("/forgot-password", include_in_schema=False)
async def forgot_password_page(request: Request):
    return templates.TemplateResponse(
        request,
        "forgot_password.html",
        {"title": "Forgot Password"},
    )


@app.get("/reset-password", include_in_schema=False)
async def reset_password_page(request: Request):
    response = templates.TemplateResponse(
        request,
        "reset_password.html",
        {"title": "Reset Password"},
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(StarletteHTTPException)
async def general_http_exception_handler(
    request: Request,
    exception: StarletteHTTPException,
):
    if request.url.path.startswith("/api"):
        return await http_exception_handler(request, exception)

    message = (
        exception.detail
        or "An error occurred. Please check your request and try again."
    )

    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code": exception.status_code,
            "title": exception.status_code,
            "message": message,
        },
        status_code=exception.status_code,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exception: RequestValidationError,
):
    if request.url.path.startswith("/api"):
        return await request_validation_exception_handler(request, exception)

    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code": status.HTTP_422_UNPROCESSABLE_CONTENT,
            "title": status.HTTP_422_UNPROCESSABLE_CONTENT,
            "message": "Invalid request. Please check your input and try again.",
        },
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    )