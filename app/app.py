from fastapi import FastAPI, HTTPException, File, UploadFile, Form, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from contextlib import asynccontextmanager
from app.db import Post, User, create_db_and_tables, get_async_session
from app.images import imageKit
from imagekitio.models.UploadFileRequestOptions import UploadFileRequestOptions
import shutil
import os
import tempfile
import uuid
from app.shchema import UserCreate, UserRead, UserUpdate
from app.users import auth_backend , current_active_user , fastapi_users


# --- LIFESPAN: initialize DB on startup ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan)

app.include_router(fastapi_users.get_auth_router(auth_backend), prefix='/auth/jwt', tags=["auth"])
app.include_router(fastapi_users.get_register_router(UserRead, UserCreate), prefix="/auth", tags=["auth"])
app.include_router(fastapi_users.get_reset_password_router(), prefix="/auth", tags=["auth"])
app.include_router(fastapi_users.get_verify_router(UserRead), prefix="/auth", tags=["auth"])
app.include_router(fastapi_users.get_users_router(UserRead, UserUpdate), prefix="/users", tags=["users"])

# --- UPLOAD API ---
@app.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    caption: str = Form(""),
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session)
):
    temp_file_path = None
    try:
        #  Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
            temp_file_path = temp_file.name
            with open(temp_file_path, "wb") as f:
                shutil.copyfileobj(file.file, f)

        #  Upload to ImageKit (note: it's `upload_file`)
        upload_result = imageKit.upload_file(
            file=open(temp_file_path, "rb"),
            file_name=file.filename,
            options=UploadFileRequestOptions(
                use_unique_file_name=True,
                tags=["backend-upload"]
            )
        )

        # Check upload success
        if upload_result.response_metadata.http_status_code == 200:
            post = Post(
                user_id = user.id,
                caption=caption,
                url=upload_result.url,
                file_type="video" if file.content_type.startswith("video/") else "image",
                file_name=upload_result.name
            )
            session.add(post)
            await session.commit()
            await session.refresh(post)
            return {"status": "success", "post": {
                "id": str(post.id),
                "caption": post.caption,
                "url": post.url,
                "file_type": post.file_type,
                "file_name": post.file_name,
                "created_at": post.created_at.isoformat()
            }}
        else:
            raise HTTPException(status_code=400, detail="ImageKit upload failed.")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)  )

    finally:
        if temp_file_path and os.path.exists(temp_file_path):
            os.unlink(temp_file_path)
        file.file.close()


# --- FEED API ---
@app.get("/feed")
async def get_feed(session: AsyncSession = Depends(get_async_session) ,user: User = Depends(current_active_user),):
    result = await session.execute(select(Post).order_by(Post.created_at.desc()))
    posts = result.scalars().all()

    post_data = [
        {
            "id": str(post.id),
            "caption": post.caption,
            "url": post.url,
            "file_type": post.file_type,
            "file_name": post.file_name,
            "created_at": post.created_at.isoformat()
        }
        for post in posts
    ]
    return {"posts": post_data}


@app.delete("/delete/{post_id}")
async def delete_post( post_id :str , session: AsyncSession = Depends(get_async_session) ,user: User = Depends(current_active_user),):
    try:
        post_uuid = uuid.UUID(post_id)
        
        result = await session.execute(select(Post).where(Post.id == post_uuid))
        post = result.scalar().first()
        
        if not post:
            raise HTTPException(status_code=404 , detail="Post not found!! ")
        
        await session.delete(post)
        await session.commit()
        
        return {"success":True , "message":"Post Deleted Successfully"}

    except Exception as e:
        raise HTTPException(status_code=500 , detail=str(e)) 