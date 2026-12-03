$ErrorActionPreference = 'Stop'
$previousIds = @(Get-Process -Name WINWORD -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$word = $null
$document = $null
$ownsInstance = $false
$discard = 0

try {
    $word = New-Object -ComObject Word.Application
    $newInstances = @(Get-Process -Name WINWORD -ErrorAction SilentlyContinue | Where-Object { $_.Id -notin $previousIds })
    if ($newInstances.Count -ne 1 -or $word.Documents.Count -ne 0) {
        throw 'Word did not open a distinct empty automation instance.'
    }
    $ownsInstance = $true
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $document = $word.Documents.Open($env:DOCGEN_WORD_INPUT, $false, $true, $false)
    $document.ExportAsFixedFormat($env:DOCGEN_WORD_OUTPUT, 17)
} finally {
    try {
        if ($null -ne $document) {
            $document.Close([ref]$discard)
            [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document)
        }
    } finally {
        if ($null -ne $word) {
            if ($ownsInstance -and $word.Documents.Count -eq 0) {
                $word.Quit([ref]$discard)
            }
            [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
        }
    }
}
