# Open the generated report in Word, update the table of contents and page fields, save, and export a PDF.
#   powershell -ExecutionPolicy Bypass -File report\finalize_word.ps1 "final docs\NP_AAT_Report_Hybrid_FEC_ARQ.docx"
param([Parameter(Mandatory = $true)][string]$Docx)

$path = (Resolve-Path $Docx).Path
$pdf = [System.IO.Path]::ChangeExtension($path, ".pdf")
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($path)
    $doc.Fields.Update() | Out-Null
    foreach ($t in $doc.TablesOfContents) { $t.Update() }
    $doc.Repaginate()
    $pages = $doc.ComputeStatistics(2)      # wdStatisticPages
    $words = $doc.ComputeStatistics(0)      # wdStatisticWords
    $doc.Save()
    $doc.SaveAs2([ref]$pdf, [ref]17)        # wdFormatPDF
    $doc.Close([ref]0)
    if (-not (Test-Path $pdf)) { throw "PDF was not written: $pdf" }
    "pages=$pages words=$words pdf=$pdf"
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
