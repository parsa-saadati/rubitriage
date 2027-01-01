# Stage the hosted application only. Keep the Vercel link in this directory,
# away from the local database, credentials, test images and GitHub Pages demo.
$ErrorActionPreference = 'Stop'
$previous = $env:VITE_HOSTED
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $env:VITE_HOSTED = '1'
    npm --prefix web run build
    if ($LASTEXITCODE) { throw 'Frontend build failed' }

    $stage = '.local/vercel-app'
    foreach ($folder in 'api','public/assets','snaptriage','knowledge_base') {
        New-Item -ItemType Directory -Force -Path "$stage/$folder" | Out-Null
    }
    Get-ChildItem -LiteralPath "$stage/public/assets" -File | Remove-Item
    Copy-Item -Path 'web/dist/assets/*' -Destination "$stage/public/assets/" -Force
    Copy-Item -LiteralPath 'web/dist/index.html' -Destination "$stage/public/" -Force
    Copy-Item -Path 'snaptriage/*.py','snaptriage/*.sql' -Destination "$stage/snaptriage/" -Force
    Copy-Item -Path 'knowledge_base/*.md','knowledge_base/catalog.json' -Destination "$stage/knowledge_base/" -Force
    Copy-Item -LiteralPath 'requirements.txt','deploy/vercel/vercel.json','deploy/vercel/build_encoder.py' -Destination "$stage/" -Force
    Copy-Item -LiteralPath 'deploy/vercel/api/index.py' -Destination "$stage/api/" -Force
    Set-Content "$stage/.python-version" '3.13' -Encoding ascii
    Set-Content "$stage/.vercelignore" ".env*`n.git*`n**/__pycache__/`n**/*.pyc" -Encoding ascii
    Write-Host "Staged $stage. Deploy from this directory after checking the linked project."
} finally {
    $env:VITE_HOSTED = $previous
    Pop-Location
}
