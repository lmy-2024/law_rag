# 一键启动：后端 uvicorn(8000) + 前端 Vite dev(5173+)
# 用法: powershell -ExecutionPolicy Bypass -File start.ps1
$root = $PSScriptRoot
$py = Join-Path $root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "[init] 创建后端虚拟环境并安装依赖（清华镜像）..." -ForegroundColor Cyan
    python -m pip install uv --quiet
    Push-Location (Join-Path $root "backend")
    python -m uv sync
    Pop-Location
}
if (-not (Test-Path (Join-Path $root ".env"))) {
    Copy-Item (Join-Path $root ".env.example") (Join-Path $root ".env")
    Write-Host "[init] 已生成 .env（默认 mock 演示模式，可编辑切换真实模型）" -ForegroundColor Yellow
}
if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) {
    Push-Location (Join-Path $root "frontend")
    npm install --registry=https://registry.npmmirror.com
    Pop-Location
}

Write-Host "[run] 启动后端 http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process -FilePath $py -ArgumentList "-m","uvicorn","app.main:app","--app-dir",(Join-Path $root "backend"),"--host","127.0.0.1","--port","8000" -WorkingDirectory (Join-Path $root "backend")

Write-Host "[run] 启动前端（Ctrl+C 结束）..." -ForegroundColor Cyan
Push-Location (Join-Path $root "frontend")
npm run dev
Pop-Location