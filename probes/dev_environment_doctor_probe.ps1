$ErrorActionPreference = 'Stop'

$tempDir = [System.IO.Path]::GetTempPath()
$probe = Join-Path $tempDir ('hybrid-doctor-probe-' + [guid]::NewGuid().ToString('N'))
try {
    [System.IO.Directory]::CreateDirectory($probe) | Out-Null
    [System.IO.File]::WriteAllText((Join-Path $probe 'write.txt'), 'probe')
    Remove-Item -LiteralPath $probe -Recurse -Force
    'temp_write_cleanup=PASS'
} catch {
    'temp_write_cleanup=FAIL'
    $_.Exception.GetType().FullName
}

foreach ($name in @('uv', 'python', 'node', 'npm', 'openspec', 'ollama')) {
    if (Get-Command $name -ErrorAction SilentlyContinue) {
        "$name=AVAILABLE"
    } else {
        "$name=MISSING"
    }
}
