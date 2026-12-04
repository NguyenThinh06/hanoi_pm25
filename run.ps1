<#
.SYNOPSIS
    Script khởi động toàn bộ hệ thống PM2.5 Hà Nội bằng 1-chạm (Docker Compose).
.DESCRIPTION
    Tự động:
    1. Kiểm tra Docker Desktop đã bật hay chưa.
    2. Chuẩn bị file cấu hình .env.
    3. Tự động tải (GitHub Release) và giải nén gói dữ liệu bàn giao nếu chưa có.
    4. Khởi động PostGIS, trình nạp dữ liệu, FastAPI và dashboard.
    5. Tự động nạp dữ liệu vào Database bằng container importer.
    6. Mở dashboard trên cổng đã cấu hình.
.EXAMPLE
    .\run.ps1
#>

[CmdletBinding()]
param(
    [switch]$Build,
    [switch]$FullData,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$oldSmokeMonth = $env:IMPORT_SMOKE_MONTH
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($FullData) {
        $env:IMPORT_SMOKE_MONTH = "all"
        Write-Host "  [Cấu hình] Chế độ nạp toàn bộ 15,15 triệu bản ghi." -ForegroundColor Cyan
    }

    Write-Host "================================================================================" -ForegroundColor Cyan
    Write-Host "     PM2.5 HÀ NỘI — KHỞI ĐỘNG TOÀN BỘ HỆ THỐNG 1-CHẠM (DOCKER COMPOSE)          " -ForegroundColor Cyan
    Write-Host "================================================================================" -ForegroundColor Cyan

    # 1. Kiểm tra Docker Engine
    Write-Host "`n[1/5] Kiểm tra Docker Engine..." -ForegroundColor Yellow
    try {
        $dockerCheck = docker info 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host "LỖI: Docker Desktop chưa được bật!" -ForegroundColor Red
            Write-Host "Vui lòng mở ứng dụng Docker Desktop trên máy và đợi biểu tượng cá voi chuyển sang màu xanh, sau đó chạy lại script này." -ForegroundColor White
            exit 1
        }
    } catch {
        Write-Host "LỖI: Không tìm thấy lệnh docker. Vui lòng cài đặt Docker Desktop." -ForegroundColor Red
        exit 1
    }
    Write-Host "  -> Docker Engine đang hoạt động tốt." -ForegroundColor Green

    # 2. Chuẩn bị file .env
    Write-Host "`n[2/5] Kiểm tra file cấu hình .env..." -ForegroundColor Yellow
    if (-not (Test-Path .env)) {
        Copy-Item .env.example .env
        Write-Host "  -> Đã tự động tạo file .env từ .env.example." -ForegroundColor Green
    } else {
        Write-Host "  -> File .env đã tồn tại." -ForegroundColor Green
    }

    # 3. Kiểm tra / tự động tải gói dữ liệu bàn giao
    Write-Host "`n[3/5] Kiểm tra gói dữ liệu bàn giao (Parquet & Geometry)..." -ForegroundColor Yellow
    $bundleName   = "pm25-handover-2026-11-04.tar.gz"
    $bundleTar    = "handover_bundles/$bundleName"
    $bundleUrl    = "https://github.com/NguyenThinh06/hanoi_pm25/releases/download/v1.0.0/$bundleName"
    $bundleSha256 = "0013bae87171042c3822347ff0fc4509ea9da2d95108b41296adc0069dc2b8f0"

    if (-not (Test-Path "HANDOVER_MANIFEST.json")) {
        if (-not (Test-Path $bundleTar)) {
            Write-Host "  -> Chưa có gói dữ liệu. Đang tự động tải từ GitHub Release (~86MB)..." -ForegroundColor White
            Write-Host "     $bundleUrl" -ForegroundColor DarkGray
            New-Item -ItemType Directory -Force -Path "handover_bundles" | Out-Null
            try {
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                $oldProgress = $ProgressPreference
                $ProgressPreference = "SilentlyContinue"   # tăng tốc Invoke-WebRequest trên PowerShell 5.1
                Invoke-WebRequest -Uri $bundleUrl -OutFile "$bundleTar.part" -UseBasicParsing
                $ProgressPreference = $oldProgress
                Move-Item -Force "$bundleTar.part" $bundleTar
            } catch {
                Remove-Item -Force -ErrorAction SilentlyContinue "$bundleTar.part"
                Write-Host "  [LỖI] Không tải được gói dữ liệu: $($_.Exception.Message)" -ForegroundColor Red
                Write-Host "  Vui lòng tải thủ công file $bundleName từ:" -ForegroundColor Yellow
                Write-Host "    $bundleUrl" -ForegroundColor Cyan
                Write-Host "  rồi đặt vào thư mục 'handover_bundles/' và chạy lại .\run.ps1" -ForegroundColor White
                exit 1
            }
        }

        $actualSha = (Get-FileHash $bundleTar -Algorithm SHA256).Hash.ToLower()
        if ($actualSha -ne $bundleSha256) {
            Write-Host "  [LỖI] Checksum SHA256 của $bundleTar không khớp (file hỏng hoặc tải dở)." -ForegroundColor Red
            Write-Host "  Hãy xóa file này rồi chạy lại .\run.ps1" -ForegroundColor White
            exit 1
        }

        Write-Host "  -> Đang giải nén gói dữ liệu bàn giao ($bundleTar)..." -ForegroundColor White
        tar -xzf $bundleTar
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path "HANDOVER_MANIFEST.json")) {
            Write-Host "  [LỖI] Giải nén thất bại." -ForegroundColor Red
            exit 1
        }
        Write-Host "  -> Giải nén hoàn tất." -ForegroundColor Green
    } else {
        Write-Host "  -> Dữ liệu bàn giao đã sẵn sàng." -ForegroundColor Green
    }

    # 4. Khởi động và chờ PostGIS, importer, API và dashboard.
    Write-Host "`n[4/5] Khởi động Docker Compose và chờ nạp dữ liệu..." -ForegroundColor Yellow
    $waitTimeout = if ($env:PM25_WAIT_TIMEOUT) { $env:PM25_WAIT_TIMEOUT } else { "900" }
    $composeArgs = @("compose", "up", "-d", "--wait", "--wait-timeout", $waitTimeout)
    if ($Build) {
        $composeArgs += "--build"
    }
    docker @composeArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Hệ thống chưa sẵn sàng. Kiểm tra bằng: docker compose logs importer api frontend" -ForegroundColor Red
        exit 1
    }

    # 5. Lấy cổng thực tế, kể cả khi đã đổi trong .env.
    $frontendAddress = docker compose port frontend 80 | Select-Object -First 1
    if ($LASTEXITCODE -ne 0 -or -not $frontendAddress) { exit 1 }
    $apiAddress = docker compose port api 8000 | Select-Object -First 1
    if ($LASTEXITCODE -ne 0 -or -not $apiAddress) { exit 1 }

    $dashboardUrl = "http://localhost:" + ($frontendAddress -split ":")[-1].Trim()
    $apiPort = ($apiAddress -split ":")[-1].Trim()
    Write-Host "`n[5/5] Hệ thống đã sẵn sàng." -ForegroundColor Green
    Write-Host "  Giao diện Dashboard : $dashboardUrl" -ForegroundColor Cyan
    Write-Host "  Tài liệu API Swagger: http://localhost:${apiPort}/docs" -ForegroundColor Cyan
    Write-Host "  Kiểm tra sức khỏe   : $dashboardUrl/health" -ForegroundColor Cyan
    if (-not $NoBrowser) {
        Start-Process $dashboardUrl
    }
} finally {
    if ($FullData) { $env:IMPORT_SMOKE_MONTH = $oldSmokeMonth }
    Pop-Location
}
