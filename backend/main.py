import os
import string
import secrets
import html
import time
import mimetypes
import json
import math
import shutil
import logging
import uuid
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from pydantic import BaseModel
from fastapi.responses import HTMLResponse, FileResponse
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi.middleware.cors import CORSMiddleware
from typing import List

# Initialize the app only ONCE.
app = FastAPI()

# Updated origins list as requested.
# This tells the browser which frontend URLs are allowed to make requests to this backend.
origins = [
    "http://localhost:5500",          # For local testing
    "http://127.0.0.1:5500",         # For local testing
    "https://qshareio.vercel.app",   # Added as requested
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
UPLOAD_DIRECTORY = "uploads"
CHUNK_DIRECTORY = os.path.join(UPLOAD_DIRECTORY, ".chunked")
CHUNK_SIZE = 8 * 1024 * 1024
UPLOAD_STREAM_SIZE = 1024 * 1024
MAX_CHUNKED_FILES = 100
CODE_LENGTH = 6
EXPIRATION_SECONDS = 12 * 60 * 60  # 12 hours

# Create the upload directory if it doesn't exist
os.makedirs(UPLOAD_DIRECTORY, exist_ok=True)
os.makedirs(CHUNK_DIRECTORY, exist_ok=True)
logger = logging.getLogger(__name__)

# This was the duplicate app = FastAPI() line that has been removed.

class TextItem(BaseModel):
    content: str


class ChunkedFile(BaseModel):
    name: str
    size: int


class ChunkedUploadRequest(BaseModel):
    files: List[ChunkedFile]

# ✨ --- START: BACKGROUND CLEANUP LOGIC --- ✨

def cleanup_old_files():
    """Remove expired shared files and abandoned chunked upload sessions."""
    logger.info("Running scheduled cleanup of old files...")
    current_time = time.time()
    for filename in os.listdir(UPLOAD_DIRECTORY):
        file_path = os.path.join(UPLOAD_DIRECTORY, filename)
        try:
            if filename == os.path.basename(CHUNK_DIRECTORY):
                for upload_id in os.listdir(file_path):
                    session_path = os.path.join(file_path, upload_id)
                    if current_time - os.path.getmtime(session_path) > EXPIRATION_SECONDS:
                        if os.path.isdir(session_path):
                            shutil.rmtree(session_path)
                        else:
                            os.remove(session_path)
                continue

            file_mod_time = os.path.getmtime(file_path)
            if (current_time - file_mod_time) > EXPIRATION_SECONDS:
                if os.path.isdir(file_path):
                    shutil.rmtree(file_path)
                else:
                    os.remove(file_path)
                logger.info("Deleted expired upload: %s", filename)
        except FileNotFoundError:
            continue
        except OSError:
            logger.exception("Error cleaning up upload %s", filename)

@app.get("/health")
async def health():
    return {"status": "alive"}

@app.on_event("startup")
async def startup_event():
    """Initializes and starts the background scheduler on server startup."""
    scheduler = AsyncIOScheduler()
    scheduler.add_job(cleanup_old_files, 'interval', hours=1)
    scheduler.start()
    print("Background scheduler for file cleanup has been started.")

# ✨ ---  END: BACKGROUND CLEANUP LOGIC  --- ✨

def generate_unique_code():
    """Generates a unique uppercase alphabetic code."""
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase) for _ in range(CODE_LENGTH))
        if not any(filename.startswith(code) for filename in os.listdir(UPLOAD_DIRECTORY)):
            return code


def safe_filename(filename: str) -> str:
    """Keep uploaded names portable and prevent path traversal."""
    name = os.path.basename(filename.replace("\\", "/"))
    if not name or name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid file name.")
    return name


async def save_upload_stream(file: UploadFile, destination: str):
    """Copy an UploadFile to disk without loading the complete file into memory."""
    with open(destination, "wb") as buffer:
        while True:
            data = await file.read(UPLOAD_STREAM_SIZE)
            if not data:
                break
            buffer.write(data)


def chunk_count(size: int) -> int:
    return max(1, math.ceil(size / CHUNK_SIZE))


def get_chunk_session(upload_id: str):
    if len(upload_id) != 32 or any(char not in string.hexdigits for char in upload_id):
        raise HTTPException(status_code=404, detail="Upload session not found.")
    session_path = os.path.join(CHUNK_DIRECTORY, upload_id)
    manifest_path = os.path.join(session_path, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise HTTPException(status_code=404, detail="Upload session not found.")
    try:
        with open(manifest_path, "r", encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
    except (OSError, ValueError):
        raise HTTPException(status_code=500, detail="Could not read upload session.")
    return session_path, manifest


def chunk_path(session_path: str, file_index: int, part_index: int) -> str:
    return os.path.join(session_path, f"chunk_{file_index}_{part_index}.part")

@app.get("/", response_class=HTMLResponse)
async def read_root():
    """Serve the main HTML page."""
    # This assumes an index.html file exists in the same directory.
    # On Render, you may need to ensure this file is present.
    try:
        with open("index.html", "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Welcome to Quick Share</h1><p>index.html not found.</p>", status_code=404)


@app.post("/upload")
async def create_upload(text_content: str = Form(None), file: UploadFile = File(None)):
    """Handle upload and generate a short code."""
    if not text_content and (not file or not file.filename):
        raise HTTPException(status_code=400, detail="No text or file provided.")

    code = generate_unique_code()

    if file and file.filename:
        filename = safe_filename(file.filename)
        file_extension = os.path.splitext(filename)[1]
        file_path = os.path.join(UPLOAD_DIRECTORY, f"{code}{file_extension}")
        await save_upload_stream(file, file_path)
        return {"message": "File uploaded successfully!", "code": code}

    if text_content:
        normalized_content = text_content.replace('\r\n', '\n').replace('\r', '\n')
        file_path = os.path.join(UPLOAD_DIRECTORY, f"{code}.txt")
        with open(file_path, "w", encoding="utf-8") as buffer:
            buffer.write(normalized_content)
        return {"message": "Text shared successfully!", "code": code}

    raise HTTPException(status_code=400, detail="Invalid request.")


@app.post("/upload/chunked")
async def initialize_chunked_upload(request: ChunkedUploadRequest):
    """Create a disk-backed session for parallel chunk uploads."""
    if not request.files:
        raise HTTPException(status_code=400, detail="No files provided.")
    if len(request.files) > MAX_CHUNKED_FILES:
        raise HTTPException(status_code=400, detail="Too many files in one upload.")

    filenames = []
    for uploaded_file in request.files:
        if uploaded_file.size < 0:
            raise HTTPException(status_code=400, detail="Invalid file size.")
        name = safe_filename(uploaded_file.name)
        if name.casefold() in {filename.casefold() for filename in filenames}:
            raise HTTPException(status_code=400, detail="File names must be unique.")
        filenames.append(name)

    upload_id = secrets.token_hex(16)
    session_path = os.path.join(CHUNK_DIRECTORY, upload_id)
    os.makedirs(session_path)
    manifest = {
        "files": [
            {"name": name, "size": uploaded_file.size}
            for name, uploaded_file in zip(filenames, request.files)
        ]
    }
    manifest_path = os.path.join(session_path, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as manifest_file:
        json.dump(manifest, manifest_file)

    return {
        "upload_id": upload_id,
        "chunk_size": CHUNK_SIZE,
        "max_parallel_chunks": 4,
    }


@app.post("/upload/chunked/{upload_id}/{file_index}/{part_index}")
async def upload_chunk(
    upload_id: str,
    file_index: int,
    part_index: int,
    chunk: UploadFile = File(...),
):
    """Persist one chunk to disk; chunks may arrive in any order."""
    session_path, manifest = get_chunk_session(upload_id)
    files = manifest["files"]
    if file_index < 0 or file_index >= len(files):
        raise HTTPException(status_code=400, detail="Invalid file index.")

    file_info = files[file_index]
    parts = chunk_count(file_info["size"])
    if part_index < 0 or part_index >= parts:
        raise HTTPException(status_code=400, detail="Invalid chunk index.")

    expected_size = min(CHUNK_SIZE, file_info["size"] - part_index * CHUNK_SIZE)
    final_path = chunk_path(session_path, file_index, part_index)
    temporary_path = f"{final_path}.{uuid.uuid4().hex}.tmp"
    written = 0
    try:
        with open(temporary_path, "wb") as buffer:
            while True:
                data = await chunk.read(UPLOAD_STREAM_SIZE)
                if not data:
                    break
                written += len(data)
                if written > expected_size:
                    raise HTTPException(status_code=400, detail="Chunk exceeds expected size.")
                buffer.write(data)
        if written != expected_size:
            raise HTTPException(status_code=400, detail="Chunk size does not match expected size.")
        os.replace(temporary_path, final_path)
        os.utime(session_path, None)
    finally:
        if os.path.exists(temporary_path):
            os.remove(temporary_path)

    return {"message": "Chunk uploaded successfully."}


@app.post("/upload/chunked/{upload_id}/complete")
async def complete_chunked_upload(upload_id: str):
    """Assemble verified chunks in order and publish the completed upload."""
    session_path, manifest = get_chunk_session(upload_id)
    files = manifest["files"]
    assembly_path = os.path.join(UPLOAD_DIRECTORY, f".assembling-{upload_id}")
    if os.path.exists(assembly_path):
        shutil.rmtree(assembly_path)
    os.makedirs(assembly_path)

    for file_index, file_info in enumerate(files):
        parts = chunk_count(file_info["size"])
        part_paths = [chunk_path(session_path, file_index, part) for part in range(parts)]
        if any(not os.path.isfile(path) for path in part_paths):
            shutil.rmtree(assembly_path)
            raise HTTPException(status_code=409, detail="Upload is missing one or more chunks.")
        assembled_path = os.path.join(assembly_path, file_info["name"])
        with open(assembled_path, "wb") as assembled_file:
            for part_path in part_paths:
                with open(part_path, "rb") as part_file:
                    shutil.copyfileobj(part_file, assembled_file, UPLOAD_STREAM_SIZE)

    code = generate_unique_code()
    if len(files) == 1:
        filename = files[0]["name"]
        extension = os.path.splitext(filename)[1]
        destination = os.path.join(UPLOAD_DIRECTORY, f"{code}{extension}")
        os.replace(os.path.join(assembly_path, filename), destination)
        os.rmdir(assembly_path)
        response = {"message": "File uploaded successfully!", "code": code}
    else:
        destination = os.path.join(UPLOAD_DIRECTORY, code)
        os.replace(assembly_path, destination)
        response = {
            "message": "Files uploaded successfully!",
            "code": code,
            "files": [file_info["name"] for file_info in files],
        }

    shutil.rmtree(session_path)
    return response


@app.delete("/upload/chunked/{upload_id}")
async def cancel_chunked_upload(upload_id: str):
    """Discard an incomplete chunked upload."""
    session_path, _ = get_chunk_session(upload_id)
    shutil.rmtree(session_path)
    return {"message": "Upload session cancelled."}


@app.post("/upload_multiple")
async def upload_multiple(files: List[UploadFile] = File(...)):
    """
    Handles uploading multiple files.
    Each batch of uploads is stored in a unique folder named after the generated code.
    """
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    code = generate_unique_code()
    folder_path = os.path.join(UPLOAD_DIRECTORY, code)
    os.makedirs(folder_path, exist_ok=True)

    saved_files = []

    for file in files:
        if not file.filename:
            continue  # skip empty inputs

        safe_name = safe_filename(file.filename)
        file_path = os.path.join(folder_path, safe_name)
        await save_upload_stream(file, file_path)

        saved_files.append(safe_name)

    if not saved_files:
        raise HTTPException(status_code=400, detail="No valid files uploaded.")

    return {
        "message": "Files uploaded successfully!",
        "code": code,
        "files": saved_files
    }


@app.put("/update/{code}")
async def update_text(code: str, item: TextItem):
    """Finds a text file by its code and updates its content."""
    code = code.upper()
    filename = f"{code}.txt"
    file_path = os.path.join(UPLOAD_DIRECTORY, filename)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Code not found or is not a text snippet.")

    normalized_content = item.content.replace('\r\n', '\n').replace('\r', '\n')

    with open(file_path, "w", encoding="utf-8") as buffer:
        buffer.write(normalized_content)

    return {"message": "Text updated successfully!"}


@app.get("/find_file/{code}")
async def find_file_by_code(code: str):
    """
    Finds a single file or a folder by code. 
    If it's a folder, returns list of files.
    """
    code = code.upper()
    folder_path = os.path.join(UPLOAD_DIRECTORY, code)

    # --- Multiple files case ---
    if os.path.isdir(folder_path):
        files = os.listdir(folder_path)
        if not files:
            raise HTTPException(status_code=404, detail="No files found for this code.")
        return {"type": "multiple", "files": files, "folder": code}

    # --- Single file case ---
    found_filename = None
    for filename in os.listdir(UPLOAD_DIRECTORY):
        if filename.startswith(code):
            found_filename = filename
            break

    if not found_filename:
        raise HTTPException(status_code=404, detail="Code not found.")

    file_path = os.path.join(UPLOAD_DIRECTORY, found_filename)

    if found_filename.endswith(".txt"):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            return {"type": "text", "content": content, "filename": found_filename}
        except Exception:
            pass

    return {"type": "file", "filename": found_filename}

@app.get("/view/{code}", response_class=HTMLResponse)
async def view_shared_content(code: str):
    code = code.upper()
    folder_path = os.path.join(UPLOAD_DIRECTORY, code)

    # ✅ Multiple file case
    if os.path.isdir(folder_path):
        files = os.listdir(folder_path)
        if not files:
            raise HTTPException(status_code=404, detail="No files in folder.")

        # --- Preview different file types ---
        def is_text(f): return any(f.endswith(ext) for ext in [".txt", ".py", ".js", ".html", ".css", ".json", ".md"])
        def is_image(f): return any(f.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp"])
        def is_pdf(f): return f.endswith(".pdf")

        previews = ""
        for f in files:
            file_url = f"/get_multiple/{code}/{f}"
            download_url = f"/get_multiple/{code}/{f}?download=true"
            safe_name = html.escape(f)

            if is_text(f):
                with open(os.path.join(folder_path, f), "r", encoding="utf-8", errors="ignore") as file_data:
                    content = html.escape(file_data.read()[:5000])  # limit preview size
                previews += f"<h3>📄 {safe_name}</h3><pre style='background:#f8f9fa;padding:10px;border-radius:8px;'>{content}</pre><a href='{download_url}' download='{safe_name}'>Download</a><hr>"
            elif is_image(f):
                previews += f"<h3>🖼️ {safe_name}</h3><img src='{file_url}' alt='{safe_name}' style='max-width:100%;border-radius:10px;'/><br><br><a href='{download_url}' download='{safe_name}'>Download</a><hr>"
            elif is_pdf(f):
                previews += f"<h3>📘 {safe_name}</h3><iframe src='{file_url}' width='100%' height='550px' style='border:none;border-radius:8px;'></iframe><br><br><a href='{download_url}' download='{safe_name}'>Download</a><hr>"
            else:
                previews += f"<h3>📦 {safe_name}</h3><a href='{download_url}' download='{safe_name}'>Download</a><hr>"

        html_content = f"""
        <html>
        <head>
            <title>Quick Share - {code}</title>
            <style>
                body {{ max-width: 1000px; margin: 30px auto !important; padding: 0 20px; color: #e5e7eb; background: #111827; }}
                .share-code-copy {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; max-width: 420px; box-sizing: border-box; margin-bottom: 18px; padding: 8px 8px 8px 14px; border: 1px solid rgba(255,255,255,.14); border-radius: 12px; background: linear-gradient(135deg, rgba(255,255,255,.08), rgba(112,144,204,.12)); box-shadow: 0 8px 24px rgba(0,0,0,.18); }}
                .share-code-copy h2 {{ display: flex; align-items: baseline; gap: 8px; margin: 0; color: #94a3b8; font-size: .72rem; text-transform: uppercase; letter-spacing: .7px; }}
                .share-code-copy code {{ color: #7090cc; font-size: 1.05rem; letter-spacing: 2px; }}
                .share-code-copy button {{ min-width: 68px; padding: 7px 12px; border: 0; border-radius: 9px; color: #fff; background: linear-gradient(120deg, #7090cc, #8b5cf6); cursor: pointer; font-weight: 700; }}
            </style>
        </head>
        <body style="font-family:Arial;margin:30px;">
            <div class="share-code-copy">
                <h2>Share code: <code>{html.escape(code)}</code></h2>
                <button type="button" onclick="navigator.clipboard.writeText(this.dataset.code);this.textContent='Copied!';setTimeout(() => this.textContent='Copy', 2000)" data-code="{html.escape(code)}">Copy</button>
            </div>
            {previews}
        </body>
        </html>
        """
        return HTMLResponse(content=html_content)

    # ✅ Single file or text case
    found_filename = None
    for filename in os.listdir(UPLOAD_DIRECTORY):
        if filename.startswith(code):
            found_filename = filename
            break

    if not found_filename:
        raise HTTPException(status_code=404, detail="Code not found.")

    file_path = os.path.join(UPLOAD_DIRECTORY, found_filename)

    # Display text file content
    if found_filename.endswith(".txt"):
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            content = html.escape(f.read())
        return HTMLResponse(f"<html><head><style>body{{max-width:1000px;margin:30px auto;padding:0 20px;font-family:Arial;background:#111827;color:#e5e7eb}}.code-card{{display:flex;align-items:center;justify-content:space-between;gap:12px;max-width:420px;padding:8px 8px 8px 14px;border:1px solid rgba(255,255,255,.14);border-radius:12px;background:linear-gradient(135deg,rgba(255,255,255,.08),rgba(112,144,204,.12));box-shadow:0 8px 24px rgba(0,0,0,.18)}}.code-card strong{{font-size:.72rem;color:#94a3b8;text-transform:uppercase;letter-spacing:.7px}}.code-card code{{color:#7090cc;font-size:1.05rem;letter-spacing:2px}}.code-card button{{min-width:68px;padding:7px 12px;border:0;border-radius:9px;color:#fff;background:linear-gradient(120deg,#7090cc,#8b5cf6);font-weight:700;cursor:pointer}}pre{{white-space:pre-wrap}}</style></head><body><div class='code-card'><strong>Share code <code>{html.escape(code)}</code></strong><button type='button' onclick=\"navigator.clipboard.writeText(this.dataset.code);this.textContent='Copied';setTimeout(() => this.textContent='Copy',2000)\" data-code='{html.escape(code)}'>Copy</button></div><pre>{content}</pre><br><a href='/get/{found_filename}?download=true' style='color:#7090cc'>Download</a></body></html>")

    # Other files: preview and download link
    file_url = f"/get/{found_filename}"
    download_url = f"/get/{found_filename}?download=true"
    ext = os.path.splitext(found_filename)[1].lower()
    if ext in [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp"]:
        return HTMLResponse(f"<html><head><style>body{{font-family:Arial;background:#111827;color:#e5e7eb;padding:30px}}.code-card{{display:flex;align-items:center;justify-content:space-between;gap:12px;max-width:420px;padding:8px 8px 8px 14px;border:1px solid rgba(255,255,255,.14);border-radius:12px;background:linear-gradient(135deg,rgba(255,255,255,.08),rgba(112,144,204,.12));box-shadow:0 8px 24px rgba(0,0,0,.18)}}.code-card strong{{font-size:.72rem;color:#94a3b8;text-transform:uppercase;letter-spacing:.7px}}.code-card code{{color:#7090cc;font-size:1.05rem;letter-spacing:2px}}.code-card button{{min-width:68px;padding:7px 12px;border:0;border-radius:9px;color:#fff;background:linear-gradient(120deg,#7090cc,#8b5cf6);font-weight:700;cursor:pointer}}</style></head><body><div class='code-card'><strong>Share code <code>{html.escape(code)}</code></strong><button type='button' onclick=\"navigator.clipboard.writeText(this.dataset.code);this.textContent='Copied';setTimeout(() => this.textContent='Copy',2000)\" data-code='{html.escape(code)}'>Copy</button></div><h3>🖼️ {found_filename}</h3><img src='{file_url}' style='max-width:100%;border-radius:10px;'><br><br><a href='{download_url}' style='color:#7090cc'>Download {found_filename}</a></body></html>")
    elif ext == ".pdf":
        return HTMLResponse(f"<html><head><style>body{{font-family:Arial;background:#111827;color:#e5e7eb;padding:30px}}.code-card{{display:flex;align-items:center;justify-content:space-between;gap:12px;max-width:420px;padding:8px 8px 8px 14px;border:1px solid rgba(255,255,255,.14);border-radius:12px;background:linear-gradient(135deg,rgba(255,255,255,.08),rgba(112,144,204,.12));box-shadow:0 8px 24px rgba(0,0,0,.18)}}.code-card strong{{font-size:.72rem;color:#94a3b8;text-transform:uppercase;letter-spacing:.7px}}.code-card code{{color:#7090cc;font-size:1.05rem;letter-spacing:2px}}.code-card button{{min-width:68px;padding:7px 12px;border:0;border-radius:9px;color:#fff;background:linear-gradient(120deg,#7090cc,#8b5cf6);font-weight:700;cursor:pointer}}</style></head><body><div class='code-card'><strong>Share code <code>{html.escape(code)}</code></strong><button type='button' onclick=\"navigator.clipboard.writeText(this.dataset.code);this.textContent='Copied';setTimeout(() => this.textContent='Copy',2000)\" data-code='{html.escape(code)}'>Copy</button></div><h3>📘 {found_filename}</h3><iframe src='{file_url}' width='100%' height='600px' style='border:none;'></iframe><br><br><a href='{download_url}' style='color:#7090cc'>Download {found_filename}</a></body></html>")

    return HTMLResponse(f"<h2 style='font-size:1rem;'>Share code: <code>{html.escape(code)}</code> <button type='button' onclick=\"navigator.clipboard.writeText(this.dataset.code);this.textContent='Copied!';setTimeout(() => this.textContent='Copy', 2000)\" data-code='{html.escape(code)}'>Copy</button></h2><p>{html.escape(found_filename)}</p><a href='{download_url}'>Download {html.escape(found_filename)}</a>")


@app.get("/get/{file_id}")
async def get_shared_content(file_id: str, download: bool = False):
    """Serve the shared file for downloading or inline preview."""
    file_path = os.path.join(UPLOAD_DIRECTORY, file_id)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Content not found.")

    media_type, _ = mimetypes.guess_type(file_path)
    disp_type = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        filename=file_id,
        media_type=media_type,
        content_disposition_type=disp_type
    )

@app.get("/get_multiple/{code}/{filename}")
async def get_file_from_folder(code: str, filename: str, download: bool = False):
    """Serve multiple shared files for downloading or inline preview."""
    folder_path = os.path.join(UPLOAD_DIRECTORY, code)
    file_path = os.path.join(folder_path, filename)

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found.")

    media_type, _ = mimetypes.guess_type(file_path)
    disp_type = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=media_type,
        content_disposition_type=disp_type
    )