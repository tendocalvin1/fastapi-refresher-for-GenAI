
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

# Import Pydantic schemas.
# These define the structure of incoming request data and outgoing responses.
from .schemas import (
    PostCreate,
    PostResponse,
    UserResponse,
    UserCreate,
    PostUpdate,
    UserUpdate,
)

# Annotated allows us to combine Python type hints with FastAPI dependency
# injection information.
from typing import Annotated

# select is SQLAlchemy's modern query-building function.
# We use it to construct database SELECT statements.
from sqlalchemy import select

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


# ---------------------------------------------------------------------------
# APPLICATION LIFESPAN: DATABASE STARTUP AND SHUTDOWN
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """
    Manages resources throughout the application's lifecycle.

    Startup:
        Creates database tables that do not already exist.

    Shutdown:
        Disposes of the database engine and releases its connections.

    Lifespan is preferred over older startup and shutdown event decorators.
    """

    # STARTUP:
    # Open a connection using the asynchronous database engine.
    async with engine.begin() as conn:

        # Base.metadata.create_all is a synchronous SQLAlchemy operation.
        # run_sync executes it using the connection managed by the async engine.
        # It creates missing tables based on the registered SQLAlchemy models.
        await conn.run_sync(Base.metadata.create_all)

    # The application runs while execution is paused at yield.
    yield

    # SHUTDOWN:
    # Dispose of the database engine when the application stops.
    # This releases the connection pool's resources.
    await engine.dispose()


# Create the FastAPI application and register the lifespan manager.
app = FastAPI(lifespan=lifespan)


# ---------------------------------------------------------------------------
# STATIC FILES AND HTML TEMPLATE CONFIGURATION
# ---------------------------------------------------------------------------

# Mount the static directory.
# Files inside this directory can be accessed through URLs beginning with /static.
# Example: /static/css/style.css
app.mount("/static", StaticFiles(directory="static"), name="static")

# Mount the media directory.
# This directory stores user-uploaded media such as profile pictures.
# Example: /media/profile_pics/user.jpg
app.mount("/media", StaticFiles(directory="media"), name="media")

# Tell FastAPI where our Jinja2 HTML templates are stored.
# This allows routes to render templates such as home.html and post.html.
templates = Jinja2Templates(directory="templates")


# ---------------------------------------------------------------------------
# HTML ROUTES: RENDERING WEB PAGES
# ---------------------------------------------------------------------------

# Both "/" and "/posts" display the home page.
# include_in_schema=False prevents these HTML routes from appearing in
# the automatically generated OpenAPI documentation.
@app.get("/", include_in_schema=False, name="home")
@app.get("/posts", include_in_schema=False, name="posts")
async def home(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """
    Retrieve all posts from the database and render the home page.

    Args:
        request: The incoming HTTP request required by Jinja2.
        db: An asynchronous SQLAlchemy session injected by FastAPI.

    Returns:
        An HTML response containing all available posts.
    """

    # Build and execute a SELECT query to retrieve all posts.
    # selectinload(Post.author) also loads the user associated with each post.
    # This is necessary because home.html accesses post.author.username,
    # post.author.image_path and other author properties.
    result = await db.execute(
        select(models.Post).options(selectinload(models.Post.author)),
    )

    # scalars() extracts Post objects from the SQLAlchemy result.
    # all() retrieves all matching Post objects as a list.
    posts = result.scalars().all()

    # Render home.html and pass the retrieved posts to the template.
    # Jinja2 can then loop through the posts and display their information.
    return templates.TemplateResponse(
        request,
        "home.html",
        {"posts": posts, "title": "Home"},
    )


# Retrieve and display an individual post.
# The post_id is extracted from the URL.
@app.get("/posts/{post_id}", include_in_schema=False)
async def post_page(
    request: Request,
    post_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Display a single post and its associated author."""

    # Retrieve the requested post.
    # Eagerly load its author because the HTML template may access
    # properties such as post.author.username.
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.id == post_id),
    )

    # Retrieve the first matching post.
    # Returns None if no post with the supplied ID exists.
    post = result.scalars().first()

    if post:
        # Limit the page title to 50 characters for display purposes.
        title = post.title[:50]

        # Pass the post object to post.html for rendering.
        return templates.TemplateResponse(
            request,
            "post.html",
            {"post": post, "title": title},
        )

    # Return HTTP 404 when the requested post does not exist.
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Post not found",
    )


# Display all posts belonging to a particular user.
# Example URL: /users/1/posts
@app.get("/users/{user_id}/posts", include_in_schema=False, name="user_posts")
async def user_posts_page(
    request: Request,
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Display a user's profile and their published posts."""

    # First, retrieve the user using their unique database ID.
    result = await db.execute(
        select(models.User).where(models.User.id == user_id)
    )
    user = result.scalars().first()

    # A user must exist before we can display their posts.
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Retrieve all posts associated with this user.
    # user_id is the foreign key connecting posts to users.
    # selectinload also loads each post's author relationship.
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.user_id == user_id),
    )

    posts = result.scalars().all()

    # Render the user_posts.html template.
    # We pass both the user and their posts so the template can display
    # the user's information and their published content.
    return templates.TemplateResponse(
        request,
        "user_posts.html",
        {
            "posts": posts,
            "user": user,
            "title": f"{user.username}'s Posts",
        },
    )


# ---------------------------------------------------------------------------
# USER API ROUTES: CREATE, READ, UPDATE AND DELETE
# ---------------------------------------------------------------------------

# CREATE USER
@app.post(
    "/api/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    user: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """
    Create a new user account.

    UserCreate validates the incoming JSON request.
    UserResponse defines the structure of the successful response.
    """

    # Check whether the requested username is already registered.
    result = await db.execute(
        select(models.User).where(models.User.username == user.username),
    )
    existing_user = result.scalars().first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already exists",
        )

    # Check whether the email address is already registered.
    result = await db.execute(
        select(models.User).where(models.User.email == user.email),
    )
    existing_email = result.scalars().first()

    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Create a new SQLAlchemy User object using validated request data.
    new_user = models.User(
        username=user.username,
        email=user.email,
    )

    # Stage the new user for insertion into the database.
    db.add(new_user)

    # Commit permanently saves the transaction to the database.
    await db.commit()

    # Refresh retrieves the latest database state of the object.
    # This is useful for retrieving generated values such as the new ID.
    await db.refresh(new_user)

    # FastAPI serializes the returned SQLAlchemy object using UserResponse.
    return new_user


# READ USER
@app.get("/api/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Retrieve a user using their unique ID."""

    result = await db.execute(
        select(models.User).where(models.User.id == user_id)
    )

    user = result.scalars().first()

    if user:
        return user

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="User not found",
    )


# READ A USER'S POSTS
@app.get("/api/users/{user_id}/posts", response_model=list[PostResponse])
async def get_user_posts(
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Retrieve all posts created by a particular user."""

    # Confirm that the requested user exists.
    result = await db.execute(
        select(models.User).where(models.User.id == user_id)
    )
    user = result.scalars().first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Retrieve the posts belonging to the user.
    # Eager-load the author relationship because PostResponse includes
    # nested author information.
    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.user_id == user_id),
    )

    posts = result.scalars().all()

    return posts


# UPDATE USER
@app.patch("/api/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_update: UserUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Partially update an existing user's information.

    PATCH allows clients to send only the fields they want to change.
    """

    # Find the user whose details need to be updated.
    result = await db.execute(
        select(models.User).where(models.User.id == user_id)
    )
    user = result.scalars().first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # If a new username was supplied, check that another user
    # is not already using it.
    if user_update.username is not None and user_update.username != user.username:
        result = await db.execute(
            select(models.User).where(models.User.username == user_update.username),
        )
        existing_user = result.scalars().first()

        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already exists",
            )

    # If a new email was supplied, ensure it is not already registered.
    if user_update.email is not None and user_update.email != user.email:
        result = await db.execute(
            select(models.User).where(models.User.email == user_update.email),
        )
        existing_email = result.scalars().first()

        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

    # Only update fields that were supplied in the request.
    # Fields omitted from the request retain their existing values.
    if user_update.username is not None:
        user.username = user_update.username

    if user_update.email is not None:
        user.email = user_update.email

    if user_update.image_file is not None:
        user.image_file = user_update.image_file

    # Persist the changes to the database.
    await db.commit()

    # Reload the updated user from the database.
    await db.refresh(user)

    return user


# DELETE USER
@app.delete("/api/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Delete a user account using their unique ID."""

    result = await db.execute(
        select(models.User).where(models.User.id == user_id)
    )
    user = result.scalars().first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Mark the user for deletion within the current transaction.
    await db.delete(user)

    # Commit the deletion to the database.
    await db.commit()


# ---------------------------------------------------------------------------
# POST API ROUTES: CREATE, READ, UPDATE AND DELETE
# ---------------------------------------------------------------------------

# READ ALL POSTS
@app.get("/api/posts", response_model=list[PostResponse])
async def get_posts(
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Retrieve all posts, including their associated author information."""

    # selectinload loads the related author objects.
    # This is important because PostResponse contains an author field.
    result = await db.execute(
        select(models.Post).options(selectinload(models.Post.author)),
    )

    posts = result.scalars().all()

    return posts


# CREATE POST
@app.post(
    "/api/posts",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_post(
    post: PostCreate,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """
    Create a new post.

    The request must contain a valid user_id referencing an existing user.
    """

    # Verify that the user associated with the new post exists.
    result = await db.execute(
        select(models.User).where(models.User.id == post.user_id),
    )
    user = result.scalars().first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Create a new Post object using the validated request data.
    new_post = models.Post(
        title=post.title,
        content=post.content,
        user_id=post.user_id,
    )

    # Stage the new post for insertion.
    db.add(new_post)

    # Save the post to the database.
    await db.commit()

    # Refresh the post and explicitly load its author relationship.
    # The API response requires nested author information.
    await db.refresh(new_post, attribute_names=["author"])

    return new_post


# READ A SINGLE POST
@app.get("/api/posts/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: int,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Retrieve one post using its unique ID."""

    result = await db.execute(
        select(models.Post)
        .options(selectinload(models.Post.author))
        .where(models.Post.id == post_id),
    )

    post = result.scalars().first()

    if post:
        return post

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Post not found",
    )


# FULL POST UPDATE
@app.put("/api/posts/{post_id}", response_model=PostResponse)
async def update_post_full(
    post_id: int,
    post_data: PostCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Replace the editable fields of an existing post.

    PUT represents a full update. The request must provide all required
    PostCreate fields, including title, content and user_id.
    """

    # Find the post that needs to be updated.
    result = await db.execute(
        select(models.Post).where(models.Post.id == post_id)
    )
    post = result.scalars().first()

    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # If the post is being reassigned to a different user,
    # verify that the new user exists first.
    if post_data.user_id != post.user_id:
        result = await db.execute(
            select(models.User).where(models.User.id == post_data.user_id),
        )
        user = result.scalars().first()

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

    # Replace the post's existing values with the new request values.
    post.title = post_data.title
    post.content = post_data.content
    post.user_id = post_data.user_id

    # Save the updated values.
    await db.commit()

    # Refresh the object and load its author relationship for serialization.
    await db.refresh(post, attribute_names=["author"])

    return post


# PARTIAL POST UPDATE
@app.patch("/api/posts/{post_id}", response_model=PostResponse)
async def update_post_partial(
    post_id: int,
    post_data: PostUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Partially update an existing post.

    Unlike PUT, PATCH allows the client to send only the fields
    it wants to change.
    """

    # Find the post using its ID.
    result = await db.execute(
        select(models.Post).where(models.Post.id == post_id)
    )
    post = result.scalars().first()

    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # Convert the Pydantic model into a dictionary.
    # exclude_unset=True ensures that fields not provided by the client
    # are excluded instead of being overwritten with None.
    update_data = post_data.model_dump(exclude_unset=True)

    # Apply each supplied field to the SQLAlchemy Post object.
    # setattr(object, field, value) dynamically updates the given attribute.
    for field, value in update_data.items():
        setattr(post, field, value)

    # Save the changes to the database.
    await db.commit()

    # Reload the updated post and its author relationship.
    await db.refresh(post, attribute_names=["author"])

    return post


# DELETE POST
@app.delete("/api/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: int,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    """Delete a post using its unique ID."""

    result = await db.execute(
        select(models.Post).where(models.Post.id == post_id)
    )
    post = result.scalars().first()

    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )

    # Mark the post for deletion and commit the transaction.
    await db.delete(post)
    await db.commit()


# ---------------------------------------------------------------------------
# GLOBAL EXCEPTION HANDLERS
# ---------------------------------------------------------------------------

# This handler catches HTTP exceptions raised throughout the application.
# It allows us to return JSON errors for API routes while displaying
# an HTML error page for browser-based routes.
@app.exception_handler(StarletteHTTPException)
async def general_http_exception_handler(
    request: Request,
    exception: StarletteHTTPException,
):
    """
    Handle HTTP errors such as 400, 401, 403 and 404.

    API requests receive JSON responses.
    Browser requests receive an HTML error page.
    """

    # API clients generally expect structured JSON errors.
    # Reuse FastAPI's built-in HTTP exception handler.
    if request.url.path.startswith("/api"):
        return await http_exception_handler(request, exception)

    # Extract the exception message.
    # Use a fallback message if no detail was provided.
    message = (
        exception.detail
        if exception.detail
        else "An error occurred. Please check your request and try again."
    )

    # Render an HTML error page for browser requests.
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


# Handle request validation errors raised by Pydantic/FastAPI.
# Examples include missing required fields, invalid email addresses
# and values that violate schema constraints.
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exception: RequestValidationError,
):
    """
    Handle invalid incoming request data.

    API requests receive FastAPI's standard JSON validation response.
    Browser requests receive a user-friendly HTML error page.
    """

    # Preserve FastAPI's standard JSON validation response for API clients.
    if request.url.path.startswith("/api"):
        return await request_validation_exception_handler(request, exception)

    # Return an HTML error page for invalid browser requests.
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
