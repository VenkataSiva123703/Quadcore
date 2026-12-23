import ast, json, shutil, zipfile, uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent
STORAGE = BASE / "storage"
ORIGINAL = STORAGE / "original"
EXTRACTED = STORAGE / "extracted"
MIGRATED = STORAGE / "migrated"
for folder in (ORIGINAL, EXTRACTED, MIGRATED):
    folder.mkdir(parents=True, exist_ok=True)

IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", "site-packages"}
MAX_ZIP = 50 * 1024 * 1024
MAX_EXTRACTED = 200 * 1024 * 1024
MAX_FILES = 5000

def safe_extract(zip_path: Path, destination: Path):
    total = 0
    with zipfile.ZipFile(zip_path) as archive:
        entries = archive.infolist()
        if len(entries) > MAX_FILES:
            raise ValueError("ZIP contains too many files")
        for item in entries:
            target = (destination / item.filename).resolve()
            if destination.resolve() not in target.parents and target != destination.resolve():
                raise ValueError("Unsafe ZIP path detected")
            if item.is_dir():
                continue
            total += item.file_size
            if total > MAX_EXTRACTED:
                raise ValueError("Extracted project exceeds 200 MB")
            if item.flag_bits & 0x1:
                raise ValueError("Encrypted ZIP files are not supported")
        archive.extractall(destination)

def python_files(folder):
    for path in folder.rglob("*.py"):
        if not any(part in IGNORED for part in path.parts):
            try:
                if path.stat().st_size <= 1024 * 1024:
                    yield path
            except OSError:
                pass

def detect_framework(folder):
    text = ""
    for path in list(python_files(folder))[:100]:
        try: text += path.read_text(encoding="utf-8", errors="ignore")[:100000]
        except OSError: pass
    if "from flask" in text or "import flask" in text: return "Flask"
    if "from django" in text or "import django" in text: return "Django"
    if "from fastapi" in text or "import fastapi" in text: return "FastAPI"
    return "Unknown"

def analyze(folder):
    routes, functions, classes, imports, errors = [], [], [], set(), []
    for path in list(python_files(folder))[:1000]:
        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    functions.append({"name": node.name, "file": str(path.relative_to(folder))})
                    for dec in node.decorator_list:
                        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                            if dec.func.attr in {"route", "get", "post", "put", "delete", "patch"}:
                                route = None
                                if dec.args and isinstance(dec.args[0], ast.Constant):
                                    route = dec.args[0].value
                                methods = [dec.func.attr.upper()] if dec.func.attr != "route" else ["GET"]
                                for kw in dec.keywords:
                                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                                        methods = [x.value for x in kw.value.elts if isinstance(x, ast.Constant)]
                                routes.append({"path": route or "/", "methods": methods, "function": node.name, "file": str(path.relative_to(folder))})
                elif isinstance(node, ast.ClassDef):
                    classes.append(node.name)
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    imports.add(ast.unparse(node))
        except Exception as exc:
            errors.append({"file": str(path.relative_to(folder)), "error": str(exc)})
    return {"framework": detect_framework(folder), "total_python_files": len(list(python_files(folder))),
            "functions": functions, "classes": classes, "imports": sorted(imports),
            "routes": routes, "errors": errors}

def _literal_jsonify_return(fn):
    for node in ast.walk(fn):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Name) and call.func.id == "jsonify" and call.args:
                try: return ast.literal_eval(call.args[0])
                except Exception: return None
    return None

def migrate(folder, upload_id):
    report = analyze(folder)
    if report["framework"] != "Flask":
        raise ValueError("This starter migration engine currently supports Flask projects only.")
    generated = ["from fastapi import FastAPI", "", "app = FastAPI(title='QUADCORE Migrated Application')", ""]
    converted, unsupported, seen = [], [], set()
    for path in list(python_files(folder))[:1000]:
        try: tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception: continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)): continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)): continue
                if dec.func.attr not in {"route", "get", "post", "put", "delete", "patch"}: continue
                route_path = dec.args[0].value if dec.args and isinstance(dec.args[0], ast.Constant) else "/"
                methods = [dec.func.attr.upper()] if dec.func.attr != "route" else ["GET"]
                for kw in dec.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                        methods = [x.value.upper() for x in kw.value.elts if isinstance(x, ast.Constant)]
                body = _literal_jsonify_return(node)
                if body is None:
                    unsupported.append({"path": route_path, "methods": methods, "function": node.name, "reason": "Only literal jsonify(...) responses are supported in this starter version."})
                    continue
                for method in methods:
                    if method not in {"GET", "POST", "PUT", "DELETE"}:
                        unsupported.append({"path": route_path, "methods": [method], "function": node.name, "reason": "HTTP method not supported."})
                        continue
                    key = (route_path, method)
                    if key in seen:
                        unsupported.append({"path": route_path, "methods": [method], "function": node.name, "reason": "Duplicate path and method."})
                        continue
                    seen.add(key)
                    generated.append(f"@app.{method.lower()}({route_path!r})")
                    generated.append(f"def {node.name}_{method.lower()}():")
                    generated.append(f"    return {json.dumps(body, ensure_ascii=False)}")
                    generated.append("")
                    converted.append({"path": route_path, "methods": [method], "function": node.name})
    if not converted:
        raise ValueError("No supported static Flask routes were found.")
    output = MIGRATED / upload_id
    output.mkdir(parents=True, exist_ok=True)
    (output / "main.py").write_text("\n".join(generated), encoding="utf-8")
    ast.parse((output / "main.py").read_text(encoding="utf-8"))
    return {"output_directory": str(output), "converted_routes": converted, "unsupported_routes": unsupported,
            "generated_file": "main.py", "limitations": ["Request parameters and JSON bodies are not translated.", "Dynamic application logic and database operations are not translated.", "Only literal jsonify(...) route responses are converted."]}
