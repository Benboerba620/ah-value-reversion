# 一键安装（Windows）。在 PowerShell 里粘贴运行：
#
#   irm https://raw.githubusercontent.com/Benboerba620/strategy-visualizer/main/install.ps1 | iex
#
# 也可以在下载好的项目文件夹里双击 install.bat。
# 做的事：找 Python 3.9+（没有就用 winget 装 Python 3.12）→ 下载项目（已在项目里就跳过）
#        → 建独立的 Python 环境 .venv → 装依赖 → 检查配置 → 用真实数据跑 20 家典型公司 → 打开看板。
# 不想最后自动打开看板（例如让 AI 代装时）：先运行 $env:AVR_NO_SERVE = "1"。
# 卸载：删掉整个项目文件夹即可，不会改动系统里的其他东西（winget 装的 Python 除外）。

function Install-AhValueReversion {
    $ErrorActionPreference = 'Continue'
    $ProgressPreference = 'SilentlyContinue'
    $Repo = 'Benboerba620/strategy-visualizer'
    $Name = 'strategy-visualizer'
    $Mirror = 'https://pypi.tuna.tsinghua.edu.cn/simple'
    $env:PYTHONUTF8 = '1'
    try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}

    function Say($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
    function Fail($m) { Write-Host "`n[没装好] $m" -ForegroundColor Red; throw 'AVR_INSTALL_FAILED' }

    # 返回能用的 Python（命令 + 前置参数），找不到返回 $null。
    # 注意：Windows 自带的 python.exe 可能只是「去应用商店安装」的占位程序，必须真的运行一次才知道能不能用。
    function Find-Python {
        $candidates = @(
            @{ Exe = 'py'; Pre = @('-3') },
            @{ Exe = 'python'; Pre = @() },
            @{ Exe = 'python3'; Pre = @() },
            @{ Exe = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"; Pre = @() },
            @{ Exe = "$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe"; Pre = @('-3') }
        )
        foreach ($c in $candidates) {
            try {
                $out = & $c.Exe @($c.Pre) -c "import sys; print('ok'); sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
                if ($LASTEXITCODE -eq 0 -and "$out" -match 'ok') { return $c }
            } catch {}
        }
        return $null
    }

    try {
        Say '第 1 步：找 Python 3.9+'
        $py = Find-Python
        if (-not $py) {
            if (Get-Command winget -ErrorAction SilentlyContinue) {
                Write-Host '没找到可用的 Python，用 winget 安装 Python 3.12（只装给当前用户，不需要管理员）'
                winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
                $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
                $py = Find-Python
            }
            if (-not $py) {
                Fail '没找到 Python。请到 https://www.python.org/downloads/ 下载 Python 3.12，安装时勾选「Add python.exe to PATH」，装完关掉这个窗口，开一个新的 PowerShell 再运行一次。'
            }
        }
        $ver = & $py.Exe @($py.Pre) --version 2>&1
        Write-Host "用 $ver"

        Say '第 2 步：准备项目文件'
        $here = $null
        if (Test-Path '.\avr\__init__.py') {
            $here = (Get-Location).Path
        } elseif ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'avr\__init__.py'))) {
            $here = $PSScriptRoot
        } elseif (Test-Path ".\$Name\avr\__init__.py") {
            $here = Join-Path (Get-Location).Path $Name
            Write-Host "已有 $here，直接用它"
        } else {
            $target = Join-Path (Get-Location).Path $Name
            $git = Get-Command git -ErrorAction SilentlyContinue
            if ($git) {
                git clone --depth 1 "https://github.com/$Repo.git" $target
                if ($LASTEXITCODE -ne 0) { Fail '下载失败（git clone）。检查网络后再运行一次；连不上 GitHub 可以挂代理。' }
            } else {
                Write-Host '没有 git，改为下载压缩包'
                $zip = Join-Path $env:TEMP "$Name-main.zip"
                $tmp = Join-Path $env:TEMP "$Name-unzip"
                try {
                    Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/$Repo/zip/refs/heads/main" -OutFile $zip
                } catch {
                    Fail '下载失败。检查网络后再运行一次；连不上 GitHub 可以挂代理。'
                }
                if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
                Expand-Archive -Path $zip -DestinationPath $tmp -Force
                Move-Item -Path (Join-Path $tmp "$Name-main") -Destination $target
                Remove-Item -Force $zip
                Remove-Item -Recurse -Force $tmp
            }
            $here = $target
        }
        Set-Location $here
        Write-Host "项目在：$here"

        Say '第 3 步：建立独立的 Python 环境（.venv）'
        $vpy = Join-Path $here '.venv\Scripts\python.exe'
        if (-not (Test-Path $vpy)) {
            & $py.Exe @($py.Pre) -m venv .venv
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path $vpy)) { Fail '建不了 Python 环境（python -m venv 失败）。把上面的报错发给你的 AI 或提 issue。' }
        }

        Say '第 4 步：安装依赖（第一次约 1~3 分钟）'
        & $vpy -m pip install -q --upgrade pip 2>$null | Out-Null
        & $vpy -m pip install -q -r requirements.txt
        if ($LASTEXITCODE -ne 0) {
            Write-Host '从默认源安装失败，换清华镜像再试一次'
            & $vpy -m pip install -q -r requirements.txt -i $Mirror
            if ($LASTEXITCODE -ne 0) { Fail '依赖装不上。把上面的报错发给你的 AI 或提 issue。' }
        }

        Say '第 5 步：检查配置，装入随项目附带的数据快照（完整股票池的真实结果）'
        & $vpy -m avr check
        if ($LASTEXITCODE -ne 0) { Fail '配置检查没通过，看上面的说明。' }
        & $vpy -m avr snapshot
        $sampleOk = ($LASTEXITCODE -eq 0)
        # 快照缺失或损坏时：现取 20 家典型公司；再不行才用虚构演示
        if (-not $sampleOk -and $env:AVR_NO_SAMPLE -ne '1') { & $vpy -m avr run --sample; $sampleOk = ($LASTEXITCODE -eq 0) }
        if (-not $sampleOk) {
            Say '真实数据没取到，先生成一份虚构公司的演示结果；网络好了再运行 .\avr.bat run --sample'
            & $vpy -m avr demo
            if ($LASTEXITCODE -ne 0) { Fail '生成演示结果失败，看上面的报错。' }
        }

        Write-Host ''
        Write-Host '装好了。以后打开项目文件夹，这样用：' -ForegroundColor Green
        Write-Host "  项目文件夹：$here"
        Write-Host '  双击 avr.bat               打开看板'
        Write-Host '  .\avr.bat run              用最新数据重跑完整股票池（快照里没过期的数据接着用）'
        Write-Host '  .\avr.bat run --sample     只跑 20 家典型公司（约 1~3 分钟）'
        Write-Host '  .\avr.bat check            改完规则后检查'

        if ($env:AVR_NO_SERVE -ne '1') {
            Say '打开看板（按 Ctrl+C 关闭）'
            & $vpy -m avr serve --open
        }
    } catch {
        if ("$_" -ne 'AVR_INSTALL_FAILED') {
            Write-Host "`n[没装好] 出了意外：$_" -ForegroundColor Red
            Write-Host '把上面的内容发给你的 AI 或提 issue：https://github.com/Benboerba620/strategy-visualizer/issues'
        }
        $global:LASTEXITCODE = 1
    }
}

Install-AhValueReversion
