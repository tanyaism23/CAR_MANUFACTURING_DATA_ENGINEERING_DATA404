$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
New-Item -ItemType Directory -Path .build -Force | Out-Null
foreach ($lib in @('iceberg-spark-runtime-3.5_2.12','iceberg-aws-bundle')) {
    $url = "https://repo.maven.apache.org/maven2/org/apache/iceberg/$lib/1.7.1/$lib-1.7.1.jar"
    $file = ".build/$lib.jar"
    if (!(Test-Path -LiteralPath $file)) {
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $file
    }
    $expected = (Invoke-RestMethod -Uri "$url.sha512").Trim().Split(' ')[0]
    if ((Get-FileHash -Algorithm SHA512 $file).Hash -ne $expected) {
        throw "Checksum mismatch for $lib"
    }
    Write-Output "$lib verified"
}
