from fastapi import FastAPI, HTTPException, Request, status, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from .schemas import PostCreate, PostResponse, UserResponse, UserCreate
from typing import Annotated
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import User, Post
from fastapi_refresher import models
from .database import Base, engine, get_db

# Tells SQLAlchemy to create the database tables defined by your models if they don't already exist.
Base.metadata.create_all(bind=engine)

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount('/media', StaticFiles(directory="media"), name="media")

templates = Jinja2Templates(directory="templates")


# Home rooute or the home end point including the dataabse
@app.get("/", include_in_schema=False, name="Home")
@app.get("/posts", include_in_schema=False, name="posts")
def home(request: Request, db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.Post))
    posts = result.scalars().all()
    return templates.TemplateResponse(request,"home.html",{"posts": posts, "title": "Home"})


# end point for Post Page route
@app.get("/posts/{post_id}", include_in_schema=False)
def post_page(request: Request, post_id: int, db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.Post).where(models.Post.id == post_id))
    post = result.scalars().first()
    if post:
        title = post.title[:50]
        return templates.TemplateResponse(request, "post.html", {"posts": post, "title": title})
    
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post Not Found")


# user post page
@app.get("/users/{user_id}/posts", include_in_schema=False, name="user_posts")
async def user_posts_page(request: Request, user_id: int, db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not Found")
    
    result = db.execute(select(models.Post).where(models.Post.user.id == user_id))
    posts = result.scalars().all()
    return templates.TemplateResponse(
        request, 
        "user_post.html", 
        {"posts": posts, "user": user, "title": f"{user.username}'s Posts"})
    
    

# end point for creating a user
@app.post("/api/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)

def create_user(user: UserCreate, db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.User).where(models.User.username == user.username))

    existing_user = result.scalars().first()
    
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists")
    
    
    result = db.execute(select(models.User).where(models.User.email == user.email))
    
    existing_email = result.scalars().first()
    
    if existing_email:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already exists")
        
    new_user = models.User(
        username=user.username,
        email =user.email
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return new_user
    

# Get User 
@app.get("/api/users/{user_id}", response_model=UserResponse)
def get_post(user_id: int, db: Annotated[Session, Depends(get_db)]): 
    result = db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    
    if user:
        return user
    
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User Not Found")

# get_user_posts or get 
@app.get("/api/users/{user_id}/posts", response_model=list[PostResponse])
async def get_user_post(user_id: int, db:Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.User).where(models.User.id == user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User Not Found")
    
    result = db.execute(select(models.Post).where(models.Post.user_id == user_id))
    posts = result.scalars()
    return posts
    
    


# getting the posts being created
# get posts
@app.get("/api/posts", response_model=list[PostResponse])
async def get_posts(db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.Post))
    posts = result.scalars().all()
    return posts


# end point for creating a Post
@app.post("/api/posts", response_model=PostResponse, status_code=status.HTTP_201_CREATED)

async def create_post(post: PostCreate, db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.User).where(models.User.id == post.user_id))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User Not found")
    
    new_post = models.Post(title=post.title, content=post.content, user_id=post.user_id)
    
    db.add(new_post)
    db.commit()
    db.refresh(new_post)
    return new_post



## get post
@app.get("/api/posts/{post_id}", response_model=PostResponse)
async def get_post(post_id: int, db: Annotated[Session, Depends(get_db)]):
    result = db.execute(select(models.Post).where(models.Post.id == post_id))
    post = result.scalars().first()
    if post:
        return post
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, details="Post Not Found")


@app.exception_handler(StarletteHTTPException)
def general_http_exception_handler(request: Request, exception: StarletteHTTPException):
    message = (
        exception.detail
        if exception.detail
        else "An error occurred. Please check your request and try again."
    )

    if request.url.path.startswith("/api"):
        return JSONResponse(status_code=exception.status_code,content={"detail": message})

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
def validation_exception_handler(request: Request, exception: RequestValidationError):
    if request.url.path.startswith("/api"):
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,content={"detail": exception.errors()})

    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "status_code": status.HTTP_422_UNPROCESSABLE_CONTENT,
            "title": status.HTTP_422_UNPROCESSABLE_CONTENT,
            "message": "Invalid request. Please check your input and try again.",
        },
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)