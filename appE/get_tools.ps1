# CZT、TLC、Dafny を tools フォルダにダウンロードし、本書で使ったバージョンのファイルと同じ内容かをハッシュ値で確認する
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force tools | Out-Null

function Get-Tool($url, $file, $algorithm, $hash) {
    curl.exe --fail --silent --show-error --location --output $file $url
    if ($LASTEXITCODE -ne 0) { throw "ダウンロードに失敗した: $url" }
    if ((Get-FileHash $file -Algorithm $algorithm).Hash -ne $hash) {
        Remove-Item $file
        throw "ダウンロードしたファイルのハッシュ値が、本書で使ったファイルのハッシュ値と違うので削除した: $file"
    }
}

Get-Tool "https://sourceforge.net/projects/czt/files/czt/nightly/201604090020/czt.jar/download" `
    "tools\czt.jar" MD5 "EDF3CD98F9423BC0263D1FDEF4A7B0F0"
Get-Tool "https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar" `
    "tools\tla2tools.jar" SHA1 "BEE4A54F3EE3D4AFC347C3240EC2D9E93B075104"
Get-Tool "https://github.com/dafny-lang/dafny/releases/download/v4.11.0/dafny-4.11.0-x64-windows-2022.zip" `
    "tools\dafny.zip" SHA256 "3653F05A111CA21E234709EA7B25CE96083FD6C6F10484256BA54110DBC0654D"
Expand-Archive tools\dafny.zip tools -Force
