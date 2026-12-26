import sys, os
site_pkgs = os.path.abspath('.venv/Lib/site-packages')
if site_pkgs not in sys.path:
    sys.path.insert(0, site_pkgs)
# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules

# The package as data (skills/*/SKILL.md included), minus bytecode and backups.
_pkg_datas = [
    (os.path.join(root, f), os.path.join('handbrake_mcp', os.path.relpath(root, 'src/handbrake_mcp')))
    for root, dirs, files in os.walk('src/handbrake_mcp')
    if '__pycache__' not in root
    for f in files
    if not f.endswith(('.pyc', '.bak')) and '.bak.' not in f
]
_ca_datas, _ca_bins, _ca_hidden = collect_all('cachetools')

a = Analysis(
    ['run_server.py'],
    pathex=['src'],
    datas=_pkg_datas + _ca_datas,
    binaries=_ca_bins,
    hiddenimports=[
        'uvicorn.logging', 'uvicorn.loops', 'uvicorn.loops.asyncio',
        'uvicorn.protocols', 'uvicorn.protocols.http',
        'uvicorn.protocols.http.httptools_impl',
        'uvicorn.protocols.http.h11_impl',
        'uvicorn.lifespan', 'uvicorn.lifespan.on',
        # TAURI_PRODUCTION_PITFALLS.md section E
        '_strptime', '_datetime', 'httpx',
        'joserfc', 'joserfc.jwk', 'joserfc.jwt',
        'jaraco.text', 'jaraco.context', 'jaraco.functools',
    ] + _ca_hidden + collect_submodules('handbrake_mcp') + collect_submodules('key_value'),
    excludes=[
        'tkinter', 'setuptools', 'pip', 'wheel', 'test', 'tests',
        'unittest', '_distutils_hack',
        # Dev-only (CUA smoke test); PIL alone added 7 MB to the 1.2.1 installer.
        'PIL', 'pywinauto', 'pytesseract', 'comtypes',
    ],
    noarchive=True,
)
# Strip .dist-info but preserve metadata for packages that need it at runtime
_keep_dist = [
    'fastmcp-', 'mcp-', 'prefab_ui-', 'opentelemetry-', 'opentelemetry_api',
    'email_validator-', 'fastapi-', 'pydantic-', 'handbrake_mcp-',
]
_saved = [
    e for e in a.datas
    if isinstance(e, tuple) and any(k in str(e[0]) for k in _keep_dist)
    and '.dist-info' in str(e[0])
]
for _list in [a.datas, a.binaries, a.zipfiles, a.scripts]:
    _list[:] = [
        e for e in _list
        if not (isinstance(e, tuple) and '.dist-info' in str(e[0]))
    ]
a.datas.extend(_saved)

SKIP = [
    'torch', 'playwright', 'bitsandbytes', 'llvmlite', 'pyarrow', 'pymupdf',
    'grpc', 'numba', 'Cython', 'google', 'azure', 'boto3', 'botocore',
    'matplotlib', 'PIL', 'pandas', 'scipy', 'sklearn', 'onnxruntime',
]
a.binaries = [b for b in a.binaries if not any(s in b[0].lower() for s in SKIP)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.zipfiles, a.datas,
    name='handbrake-mcp-backend',
    debug=False, strip=False, upx=False, upx_exclude=[],
    runtime_tmpdir=None, console=False,
)
