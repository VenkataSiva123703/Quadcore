import json, os, socket, subprocess, sys, time, uuid, shutil, zipfile
from pathlib import Path
from fastapi import FastAPI, Depends, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from database import Base, engine, get_db
from models import Project, Report
from services import ORIGINAL, EXTRACTED, MIGRATED, MAX_ZIP, safe_extract, analyze, migrate

Base.metadata.create_all(bind=engine)
app = FastAPI(title="QUADCORE API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
RUNNING = {}

@app.get("/")
def root(): return {"application": "QUADCORE", "status": "running"}

@app.get("/health")
def health(): return {"status": "healthy", "application": "QUADCORE"}

@app.get("/api/projects")
def list_projects(db: Session = Depends(get_db)):
    return [{"id": p.id, "name": p.name, "upload_id": p.upload_id, "framework": p.source_framework, "status": p.status} for p in db.query(Project).order_by(Project.id.desc()).all()]

@app.post("/api/projects/upload")
async def upload_project(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename.lower().endswith(".zip"): raise HTTPException(400, "Please upload a ZIP file.")
    data = await file.read()
    if len(data) > MAX_ZIP: raise HTTPException(413, "ZIP exceeds 50 MB.")
    uid = str(uuid.uuid4())
    zip_path = ORIGINAL / f"{uid}.zip"
    zip_path.write_bytes(data)
    dest = EXTRACTED / uid
    dest.mkdir(parents=True, exist_ok=True)
    try: safe_extract(zip_path, dest)
    except Exception as exc:
        shutil.rmtree(dest, ignore_errors=True); zip_path.unlink(missing_ok=True)
        raise HTTPException(400, str(exc))
    project = Project(name=Path(file.filename).stem, upload_id=uid, original_filename=file.filename, source_framework="Unknown", status="extracted")
    db.add(project); db.commit(); db.refresh(project)
    return {"message": "Project uploaded and extracted", "upload_id": uid, "project_id": project.id, "status": "completed"}

def get_project(uid, db):
    p = db.query(Project).filter(Project.upload_id == uid).first()
    if not p: raise HTTPException(404, "Project not found")
    return p

@app.post("/api/projects/{uid}/analyze")
def analyze_project(uid: str, db: Session = Depends(get_db)):
    p = get_project(uid, db); folder = EXTRACTED / uid
    result = analyze(folder); p.source_framework = result["framework"]; p.status = "analyzed"
    db.add(Report(upload_id=uid, report_type="analysis", status="completed", details=json.dumps(result)))
    db.commit()
    return result

@app.post("/api/projects/{uid}/migrate")
def migrate_project(uid: str, db: Session = Depends(get_db)):
    p = get_project(uid, db)
    try: result = migrate(EXTRACTED / uid, uid)
    except Exception as exc: raise HTTPException(400, str(exc))
    p.status = "migrated"
    db.add(Report(upload_id=uid, report_type="migration", status="completed", details=json.dumps(result)))
    db.commit()
    return {"message": "Migration completed", "upload_id": uid, **result}

@app.post("/api/projects/{uid}/run")
def run_project(uid: str, db: Session = Depends(get_db)):
    get_project(uid, db)
    if uid in RUNNING and RUNNING[uid]["process"].poll() is None:
        return {"status": "running", "url": RUNNING[uid]["url"], "port": RUNNING[uid]["port"]}
    main_file = MIGRATED / uid / "main.py"
    if not main_file.exists(): raise HTTPException(409, "Migrate the project before running it.")
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]; sock.close()
    log_path = MIGRATED / uid / "run.log"
    log = open(log_path, "w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(main_file.parent), stdout=log, stderr=subprocess.STDOUT)
    RUNNING[uid] = {"process": process, "port": port, "url": f"http://127.0.0.1:{port}", "log": log}
    for _ in range(30):
        if process.poll() is not None: raise HTTPException(500, f"Migrated app failed to start. Check {log_path}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.3): break
        except OSError: time.sleep(.3)
    return {"status": "running", "upload_id": uid, "port": port, "url": RUNNING[uid]["url"], "docs_url": RUNNING[uid]["url"] + "/docs"}

@app.get("/api/projects/{uid}/run-status")
def run_status(uid: str):
    item = RUNNING.get(uid)
    if not item or item["process"].poll() is not None: return {"status": "stopped"}
    return {"status": "running", "url": item["url"], "port": item["port"]}

@app.post("/api/projects/{uid}/stop")
def stop_project(uid: str):
    item = RUNNING.pop(uid, None)
    if not item: return {"status": "stopped"}
    item["process"].terminate()
    try: item["process"].wait(timeout=5)
    except subprocess.TimeoutExpired: item["process"].kill()
    item["log"].close()
    return {"status": "stopped"}

@app.post("/api/projects/{uid}/verify")
def verify_project(uid: str, db: Session = Depends(get_db)):
    item = RUNNING.get(uid)
    if not item or item["process"].poll() is not None: raise HTTPException(409, "Start the migrated application first.")
    report_row = db.query(Report).filter_by(upload_id=uid, report_type="migration").order_by(Report.id.desc()).first()
    if not report_row: raise HTTPException(404, "Migration report not found.")
    info = json.loads(report_row.details); results = []
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
    for route in info["converted_routes"]:
        for method in route["methods"]:
            try:
                req = Request(item["url"] + route["path"], method=method)
                with urlopen(req, timeout=5) as response:
                    status, body = response.status, response.read().decode()
            except HTTPError as e: status, body = e.code, e.read().decode()
            except Exception as e: status, body = None, str(e)
            results.append({"path": route["path"], "method": method, "target_status": status, "target_response": body,
                            "status": "PASS" if status is not None and status < 500 else "FAIL",
                            "note": "Target endpoint smoke test only; source-vs-target parity is not checked."})
    passed = sum(r["status"] == "PASS" for r in results)
    output = {"total_tests": len(results), "passed": passed, "failed": len(results)-passed, "results": results}
    db.add(Report(upload_id=uid, report_type="verification", status="completed", details=json.dumps(output))); db.commit()
    return output

@app.get("/api/projects/{uid}/download")
def download_project(uid: str, db: Session = Depends(get_db)):
    get_project(uid, db)
    folder = MIGRATED / uid
    if not folder.exists(): raise HTTPException(404, "Migrated project not found.")
    zip_path = folder / "migrated_project.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in folder.rglob("*"):
            if path.is_file() and path != zip_path: archive.write(path, path.relative_to(folder))
    return FileResponse(zip_path, filename=f"quadcore_migrated_{uid[:8]}.zip", media_type="application/zip")
